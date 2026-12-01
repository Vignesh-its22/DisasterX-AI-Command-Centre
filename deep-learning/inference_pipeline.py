"""Optional local ONNX object-detection pipeline for images and UAV video."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import threading
import time

from disaster_agents import orchestrate_incident
from georeferencing import georeference_bbox
from media_store import ASSET_ROOT, RESULT_ROOT, get_asset, internal_asset_path, update_asset


MODEL_DIR = (Path(__file__).resolve().parent / "models" / "disaster").resolve()
_MODEL = None
_MODEL_PATH = None
_MODEL_LOCK = threading.Lock()
FRAME_STRIDE = max(1, min(10, int(os.getenv("VIDEO_FRAME_STRIDE", "3"))))
MAX_VIDEO_FRAMES = 1800
CONFIDENCE_THRESHOLD = 0.25


def model_status() -> dict:
    requested = Path(os.getenv("DISASTER_MODEL_PATH", MODEL_DIR / "uav_detector.onnx")).expanduser().resolve()
    if not requested.is_relative_to(MODEL_DIR) or requested.suffix.lower() != ".onnx":
        return {"available": False, "status": "INVALID_CONFIGURATION", "detail": "DISASTER_MODEL_PATH must point to an ONNX model inside deep-learning/models/disaster/."}
    if not requested.is_file():
        return {"available": False, "status": "MODEL_NOT_CONFIGURED", "detail": "Place a trusted, task-appropriate ONNX detector at the configured path; no model will be downloaded automatically."}
    try:
        import cv2  # noqa: F401
        from ultralytics import YOLO  # noqa: F401
    except ImportError:
        return {"available": False, "status": "RUNTIME_NOT_INSTALLED", "detail": "Install deep-learning/requirements-disaster.txt to enable local ONNX inference."}
    return {"available": True, "status": "READY", "detail": "Local ONNX detector configured; inference stays on this server."}


def _get_model():
    global _MODEL, _MODEL_PATH
    status = model_status()
    if not status["available"]:
        raise RuntimeError(status["status"])
    path = Path(os.getenv("DISASTER_MODEL_PATH", MODEL_DIR / "uav_detector.onnx")).expanduser().resolve()
    with _MODEL_LOCK:
        if _MODEL is None or _MODEL_PATH != path:
            from ultralytics import YOLO
            _MODEL = YOLO(str(path), task="detect")
            _MODEL_PATH = path
    return _MODEL, path


def _camera_kwargs(metadata: dict, width: int, height: int) -> dict | None:
    required = {"latitude", "longitude", "altitude_agl_m", "yaw_deg", "pitch_down_deg", "roll_deg", "focal_x_px", "focal_y_px", "principal_x_px", "principal_y_px"}
    if not required.issubset(metadata):
        return None
    return {"image_width": width, "image_height": height, **{key: metadata[key] for key in required}}


def _detection_payload(box, names, width: int, height: int, *, frame_index: int | None, frame_timestamp: str | None, asset_id: str, metadata: dict, georeference_allowed: bool) -> dict:
    class_id = int(box.cls.item())
    confidence = float(box.conf.item())
    xyxy = [float(value) for value in box.xyxy[0].tolist()]
    x1, y1, x2, y2 = xyxy
    item = {
        "id": f"{asset_id[:8]}-{(frame_index or 0):06d}-{time.time_ns() % 1000000:06d}",
        "class": str(names.get(class_id, class_id) if isinstance(names, dict) else names[class_id]),
        "confidence": round(confidence, 5),
        "bounding_box_px": {"x_min": round(x1, 2), "y_min": round(y1, 2), "x_max": round(x2, 2), "y_max": round(y2, 2), "image_width": width, "image_height": height},
        "frame_index": frame_index,
        "frame_timestamp": frame_timestamp,
        "source_asset_id": asset_id,
        "damage_class": None,
        "georeference_status": "METADATA_REQUIRED",
        "latitude": None,
        "longitude": None,
        "altitude_m": None,
        "georeference_method": None,
        "georeference_uncertainty_m": None,
    }
    camera = _camera_kwargs(metadata, width, height) if georeference_allowed else None
    if camera:
        try:
            location = georeference_bbox(bbox=item["bounding_box_px"], **camera)
            item.update({
                "georeference_status": location["quality"], "latitude": location["latitude"],
                "longitude": location["longitude"], "altitude_m": location["altitude_m"],
                "georeference_method": location["method"], "georeference_uncertainty_m": location["uncertainty_m"],
                "georeference_limitations": location["limitations"],
            })
        except ValueError as error:
            item["georeference_status"] = "PROJECTION_FAILED"
            item["georeference_message"] = str(error)
    return item


def _write_exports(result_dir: Path, detections: list[dict], assessment: dict) -> None:
    (result_dir / "detections.json").write_text(json.dumps({"detections": detections, "assessment": assessment}, indent=2), encoding="utf-8")
    fields = ["id", "class", "confidence", "priority", "priority_score", "latitude", "longitude", "altitude_m", "frame_index", "frame_timestamp", "source_asset_id", "georeference_status", "georeference_method", "georeference_uncertainty_m", "damage_class", "bbox_x_min", "bbox_y_min", "bbox_x_max", "bbox_y_max", "image_width", "image_height"]
    with (result_dir / "detections.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for detection in detections:
            row = dict(detection)
            box = row.pop("bounding_box_px", {})
            row.update({f"bbox_{key}": value for key, value in box.items()})
            writer.writerow(row)
    features = []
    for item in detections:
        if item.get("latitude") is None or item.get("longitude") is None:
            continue
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [item["longitude"], item["latitude"]]}, "properties": {k: v for k, v in item.items() if k not in {"latitude", "longitude"}}})
    geojson = {"type": "FeatureCollection", "features": features, "properties": {"crs": "OGC:CRS84", "note": "Only detections with a projected point are included. Flat-ground projections remain approximate."}}
    (result_dir / "detections.geojson").write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    (result_dir / "report.json").write_text(json.dumps({"assessment": assessment, "detection_count": len(detections)}, indent=2), encoding="utf-8")


def _frame_time(capture_time: str | None, frame_index: int, fps: float) -> str | None:
    if not capture_time:
        return None
    try:
        base = datetime.fromisoformat(capture_time.replace("Z", "+00:00"))
        return (base + timedelta(seconds=frame_index / fps)).isoformat()
    except (ValueError, TypeError):
        return None


def _process_image(asset: dict, source: Path, output_dir: Path, model, metadata: dict) -> tuple[list[dict], str]:
    import cv2
    image = cv2.imread(str(source), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("IMAGE_DECODE_FAILED")
    height, width = image.shape[:2]
    if width <= 0 or height <= 0 or width * height > 40_000_000:
        raise ValueError("IMAGE_DIMENSIONS_EXCEED_INFERENCE_LIMIT")
    result = model.predict(image, conf=CONFIDENCE_THRESHOLD, verbose=False)[0]
    detections = [_detection_payload(box, result.names, width, height, frame_index=None, frame_timestamp=metadata.get("capture_time"), asset_id=asset["asset_id"], metadata=metadata, georeference_allowed=asset["asset_kind"] == "uav_image") for box in result.boxes]
    if len(detections) > 50_000:
        raise ValueError("DETECTION_LIMIT_EXCEEDED")
    annotated = result.plot()
    output = output_dir / "annotated.jpg"
    if not cv2.imwrite(str(output), annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 88]):
        raise ValueError("ANNOTATED_IMAGE_WRITE_FAILED")
    return detections, output.name


def _process_video(asset: dict, source: Path, output_dir: Path, model, metadata: dict) -> tuple[list[dict], str]:
    import cv2
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError("VIDEO_DECODE_FAILED")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    if not 0.1 <= fps <= 240:
        capture.release()
        raise ValueError("INVALID_VIDEO_FRAME_RATE")
    width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width <= 0 or height <= 0 or width * height > 40_000_000:
        capture.release()
        raise ValueError("INVALID_VIDEO_DIMENSIONS")
    output = output_dir / "annotated.mp4"
    writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*"mp4v"), fps / FRAME_STRIDE, (width, height))
    if not writer.isOpened():
        capture.release()
        raise ValueError("VIDEO_ENCODER_UNAVAILABLE")
    detections = []
    frame_index = 0
    try:
        while frame_index < MAX_VIDEO_FRAMES:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_index % FRAME_STRIDE == 0:
                result = model.predict(frame, conf=CONFIDENCE_THRESHOLD, verbose=False)[0]
                timestamp = _frame_time(metadata.get("capture_time"), frame_index, fps)
                detections.extend(_detection_payload(box, result.names, width, height, frame_index=frame_index, frame_timestamp=timestamp, asset_id=asset["asset_id"], metadata=metadata, georeference_allowed=False) for box in result.boxes)
                if len(detections) > 50_000:
                    raise ValueError("DETECTION_LIMIT_EXCEEDED")
                writer.write(result.plot())
                if frame_index % (FRAME_STRIDE * 30) == 0 and output.exists() and output.stat().st_size > 500 * 1024 * 1024:
                    raise ValueError("ANNOTATED_VIDEO_SIZE_LIMIT_EXCEEDED")
            frame_index += 1
    finally:
        capture.release()
        writer.release()
    if frame_index == 0 or not output.is_file() or output.stat().st_size == 0:
        raise ValueError("VIDEO_PROCESSING_FAILED")
    return detections, output.name, frame_index >= MAX_VIDEO_FRAMES


def process_asset(asset_id: str) -> None:
    """Background job entry point. Every failure is stored without a traceback."""
    asset = get_asset(asset_id)
    if not asset:
        return
    source = internal_asset_path(asset_id)
    if not source:
        update_asset(asset_id, status="FAILED", error_code="ASSET_MISSING")
        return
    if asset["asset_kind"] == "satellite_image" and source.suffix.lower() in {".tif", ".tiff"}:
        update_asset(asset_id, status="NEEDS_GEOSPATIAL_RUNTIME", result={"message": "GeoTIFF model tiling requires the optional Rasterio/GDAL pipeline. The uploaded raster was not analyzed."}, error_code="RASTER_RUNTIME_REQUIRED")
        return
    status = model_status()
    if not status["available"]:
        update_asset(asset_id, status="NEEDS_MODEL", result={"model_status": status["status"], "message": status["detail"], "inference_performed": False}, error_code=status["status"])
        return
    output_dir = RESULT_ROOT / asset_id
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        model, model_path = _get_model()
        metadata = asset.get("metadata") or {}
        truncated = False
        if asset["asset_kind"] == "uav_video":
            detections, annotated_name, truncated = _process_video(asset, source, output_dir, model, metadata)
        elif asset["asset_kind"] in {"uav_image", "satellite_image"}:
            detections, annotated_name = _process_image(asset, source, output_dir, model, metadata)
        else:
            update_asset(asset_id, status="IMPORTED", result={"inference_performed": False, "message": "Geospatial data stored and validated; it is not a vision-model input."})
            return
        if len(detections) > 50_000:
            raise ValueError("DETECTION_LIMIT_EXCEEDED")
        digest = hashlib.sha256()
        with model_path.open("rb") as model_file:
            for block in iter(lambda: model_file.read(1024 * 1024), b""):
                digest.update(block)
        model_hash = digest.hexdigest()
        model_name = model_path.name
        assessment = orchestrate_incident(detections, evidence_mode="MODEL_INFERENCE", model_name=model_name)
        _write_exports(output_dir, assessment["observations"], assessment)
        result = {"inference_performed": True, "model_name": model_name, "model_sha256": model_hash, "confidence_threshold": CONFIDENCE_THRESHOLD, "frame_stride": FRAME_STRIDE if asset["asset_kind"] == "uav_video" else None, "video_truncated_at_frame_limit": truncated, "annotated_artifact": annotated_name, "detection_count": len(assessment["observations"]), "damage_assessment_status": "UNAVAILABLE", "georeferenced_count": sum(1 for d in assessment["observations"] if d.get("latitude") is not None), "assessment": assessment}
        update_asset(asset_id, status="COMPLETE", result=result)
    except Exception as error:
        safe_code = str(error) if str(error).isupper() and len(str(error)) < 80 else "INFERENCE_FAILED"
        update_asset(asset_id, status="FAILED", error_code=safe_code, result={"inference_performed": False, "message": "Local inference failed. Check the server log using the asset ID."})
