"""Pixel-to-ground georeferencing and independent accuracy metrics.

This pinhole projection assumes a rectified camera and a locally flat ground
plane. It is an estimate, not a DEM/orthomosaic solution or a 10 m guarantee.
"""

from __future__ import annotations

import math
from statistics import mean
from typing import Iterable


EARTH_RADIUS_M = 6_378_137.0


def georeference_pixel(
    *,
    pixel_x: float,
    pixel_y: float,
    image_width: int,
    image_height: int,
    latitude: float,
    longitude: float,
    altitude_agl_m: float,
    yaw_deg: float,
    pitch_down_deg: float,
    roll_deg: float,
    focal_x_px: float,
    focal_y_px: float,
    principal_x_px: float,
    principal_y_px: float,
) -> dict:
    """Project an image pixel onto a flat ground plane using camera pose.

    Yaw is clockwise from north, pitch is positive downward from the horizon,
    and roll rotates the image axes around the optical axis.
    """
    numbers = (pixel_x, pixel_y, latitude, longitude, altitude_agl_m, yaw_deg,
               pitch_down_deg, roll_deg, focal_x_px, focal_y_px,
               principal_x_px, principal_y_px)
    if not all(math.isfinite(float(value)) for value in numbers):
        raise ValueError("Camera and pixel values must be finite numbers.")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Camera GNSS coordinates are out of range.")
    if not 0 < altitude_agl_m <= 10_000:
        raise ValueError("Altitude above ground must be between 0 and 10,000 m.")
    if image_width <= 0 or image_height <= 0 or not (0 <= pixel_x <= image_width and 0 <= pixel_y <= image_height):
        raise ValueError("Pixel coordinates must lie inside the source image.")
    if focal_x_px <= 0 or focal_y_px <= 0:
        raise ValueError("Camera focal lengths must be positive pixels.")
    if not 0 < pitch_down_deg <= 180:
        raise ValueError("Camera ray must point downward (pitch in (0, 180]).")

    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_down_deg)
    roll = math.radians(roll_deg)
    x = (pixel_x - principal_x_px) / focal_x_px
    y = (pixel_y - principal_y_px) / focal_y_px

    # Local ENU basis vectors for a camera whose yaw is measured from north.
    forward = (math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), -math.sin(pitch))
    right0 = (math.cos(yaw), -math.sin(yaw), 0.0)
    up0 = (math.sin(yaw) * math.sin(pitch), math.cos(yaw) * math.sin(pitch), math.cos(pitch))
    right = tuple(right0[i] * math.cos(roll) + up0[i] * math.sin(roll) for i in range(3))
    up = tuple(up0[i] * math.cos(roll) - right0[i] * math.sin(roll) for i in range(3))
    ray = tuple(forward[i] + x * right[i] - y * up[i] for i in range(3))
    if ray[2] >= -1e-9:
        raise ValueError("This pixel ray does not intersect the assumed ground plane.")

    distance = altitude_agl_m / -ray[2]
    east_m = ray[0] * distance
    north_m = ray[1] * distance
    latitude_out = latitude + math.degrees(north_m / EARTH_RADIUS_M)
    cos_lat = math.cos(math.radians(latitude))
    if abs(cos_lat) < 1e-9:
        raise ValueError("Longitude projection is unstable at the poles.")
    longitude_out = longitude + math.degrees(east_m / (EARTH_RADIUS_M * cos_lat))
    return {
        "latitude": latitude_out,
        "longitude": longitude_out,
        "altitude_m": 0.0,
        "method": "pinhole_flat_ground_enu",
        "quality": "APPROXIMATE",
        "uncertainty_m": None,
        "limitations": ["Flat ground assumed", "No DEM/DSM intersection", "Lens distortion assumed corrected", "Accuracy not independently validated"],
    }


def georeference_bbox(*, bbox: dict, **camera: float | int) -> dict:
    """Project a detection's center pixel and retain its pixel box."""
    x = (float(bbox["x_min"]) + float(bbox["x_max"])) / 2
    y = (float(bbox["y_min"]) + float(bbox["y_max"])) / 2
    point = georeference_pixel(pixel_x=x, pixel_y=y, **camera)
    point["image_pixel"] = {"x": x, "y": y}
    point["bounding_box_px"] = dict(bbox)
    return point


def evaluate_gcp_errors(pairs: Iterable[dict]) -> dict:
    """Report horizontal mean/RMSE/p90 from independent estimate/GCP pairs."""
    errors = []
    for pair in pairs:
        lat1, lon1 = float(pair["estimated_latitude"]), float(pair["estimated_longitude"])
        lat2, lon2 = float(pair["reference_latitude"]), float(pair["reference_longitude"])
        values = (lat1, lon1, lat2, lon2)
        if not all(math.isfinite(v) for v in values) or not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90 and -180 <= lon1 <= 180 and -180 <= lon2 <= 180):
            raise ValueError("GCP coordinates must be valid finite WGS84 latitude/longitude values.")
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = p2 - p1
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        errors.append(2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a))))
    if not errors:
        raise ValueError("At least one independent GCP pair is required.")
    ordered = sorted(errors)
    p90 = ordered[max(0, math.ceil(.9 * len(ordered)) - 1)]
    return {
        "sample_count": len(errors),
        "mean_horizontal_error_m": mean(errors),
        "rmse_horizontal_error_m": math.sqrt(mean(e * e for e in errors)),
        "p90_horizontal_error_m": p90,
        "meets_10m_target": mean(errors) <= 10.0,
        "metric": "haversine horizontal distance on WGS84",
        "warning": "Valid only for the supplied independent reference points; does not guarantee future accuracy.",
    }
