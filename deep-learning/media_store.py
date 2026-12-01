"""Private media intake, validation and job metadata persistence."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import warnings
from uuid import uuid4

from fastapi import HTTPException, Request


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEDIA_ROOT = Path(os.environ.get("DISASTER_MEDIA_DIR", PROJECT_ROOT / "storage" / "disaster")).expanduser().resolve()
ASSET_ROOT = MEDIA_ROOT / "assets"
RESULT_ROOT = MEDIA_ROOT / "results"
JOB_DB = Path(os.environ.get("DISASTER_JOBS_DB", MEDIA_ROOT / "jobs.sqlite3")).expanduser().resolve()
MAX_BYTES = {"image": 25 * 1024 * 1024, "video": 200 * 1024 * 1024, "geospatial": 10 * 1024 * 1024}
EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".mp4", ".geojson", ".json", ".csv"}
DISPLAY_NAME_RE = re.compile(r"[^\w.() -]+", re.UNICODE)


def _connect() -> sqlite3.Connection:
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(JOB_DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_media_store() -> None:
    conn = _connect()
    conn.execute("""CREATE TABLE IF NOT EXISTS disaster_assets (
        asset_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, stored_name TEXT NOT NULL,
        asset_kind TEXT NOT NULL, media_type TEXT NOT NULL, size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL,
        metadata_json TEXT NOT NULL DEFAULT '{}', result_json TEXT, error_code TEXT
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS disaster_response_plans (
        plan_id TEXT PRIMARY KEY, asset_id TEXT NOT NULL, created_at TEXT NOT NULL,
        result_json TEXT NOT NULL
    )""")
    conn.commit()
    conn.close()


def _safe_display_name(filename: str) -> str:
    basename = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = DISPLAY_NAME_RE.sub("_", basename)[:120]
    if not cleaned or cleaned in {".", ".."}:
        raise HTTPException(status_code=400, detail="A valid filename is required.")
    return cleaned


def _media_group(suffix: str) -> str:
    if suffix in {".jpg", ".jpeg", ".png", ".tif", ".tiff"}:
        return "image"
    if suffix == ".mp4":
        return "video"
    if suffix in {".geojson", ".json", ".csv"}:
        return "geospatial"
    raise HTTPException(status_code=415, detail="Supported formats are JPG, PNG, TIFF, MP4, GeoJSON and CSV.")


def _verify_signature(path: Path, suffix: str, size: int) -> str:
    with path.open("rb") as handle:
        head = handle.read(32)
    if suffix in {".jpg", ".jpeg"} and head.startswith(b"\xff\xd8\xff"):
        media = "image/jpeg"
    elif suffix == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n"):
        media = "image/png"
    elif suffix in {".tif", ".tiff"} and head[:4] in {b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"}:
        media = "image/tiff"
    elif suffix == ".mp4" and len(head) >= 12 and head[4:8] == b"ftyp":
        media = "video/mp4"
    elif suffix in {".geojson", ".json"}:
        try:
            payload = path.read_text(encoding="utf-8-sig")
            parsed = json.loads(payload)
        except (UnicodeError, json.JSONDecodeError):
            raise HTTPException(status_code=400, detail="GeoJSON must be a UTF-8 JSON FeatureCollection.")
        _validate_geojson(parsed)
        media = "application/geo+json"
    elif suffix == ".csv":
        try:
            sample = path.read_text(encoding="utf-8-sig")
            if "\x00" in sample:
                raise ValueError
            rows = csv.reader(sample.splitlines())
            header = next(rows, None)
            if not header or len(header) > 256 or any(len(str(value)) > 512 for value in header):
                raise ValueError
        except (UnicodeError, ValueError, csv.Error):
            raise HTTPException(status_code=400, detail="CSV must be valid UTF-8 with a non-empty header row.")
        media = "text/csv"
    else:
        raise HTTPException(status_code=415, detail="The file extension and content signature do not match a supported format.")
    cap = MAX_BYTES[_media_group(suffix)]
    if size > cap:
        raise HTTPException(status_code=413, detail=f"File exceeds the {cap // (1024 * 1024)} MB limit for this format.")
    return media


def _validate_geojson(data: object) -> None:
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise HTTPException(status_code=400, detail="GeoJSON must be a FeatureCollection.")
    if len(data["features"]) > 5000:
        raise HTTPException(status_code=413, detail="GeoJSON is limited to 5,000 features.")
    crs = data.get("crs")
    if crs and isinstance(crs, dict):
        name = str((crs.get("properties") or {}).get("name", ""))
        if name and not re.search(r"4326|crs84|wgs84", name, re.I):
            raise HTTPException(status_code=400, detail="GeoJSON coordinates must use WGS84 longitude/latitude (EPSG:4326).")
    positions = 0
    def walk(coordinates):
        nonlocal positions
        stack = [(coordinates, 0)]
        while stack:
            node, depth = stack.pop()
            if depth > 16 or not isinstance(node, list) or not node:
                raise HTTPException(status_code=400, detail="GeoJSON contains an invalid or excessively nested coordinate array.")
            if len(node) >= 2 and isinstance(node[0], (int, float)) and isinstance(node[1], (int, float)):
                lon, lat = float(node[0]), float(node[1])
                if not math.isfinite(lon) or not math.isfinite(lat) or not -180 <= lon <= 180 or not -90 <= lat <= 90:
                    raise HTTPException(status_code=400, detail="GeoJSON contains invalid WGS84 coordinates.")
                positions += 1
                if positions > 100_000:
                    raise HTTPException(status_code=413, detail="GeoJSON is limited to 100,000 coordinate positions.")
                continue
            stack.extend((item, depth + 1) for item in node)
    supported = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}
    for feature in data["features"]:
        geometry = feature.get("geometry") if isinstance(feature, dict) else None
        if not isinstance(geometry, dict) or geometry.get("type") not in supported:
            raise HTTPException(status_code=400, detail="GeoJSON has an unsupported or missing geometry.")
        walk(geometry.get("coordinates"))


def validate_capture_metadata(metadata: dict | None) -> dict:
    if metadata is None:
        return {}
    if not isinstance(metadata, dict) or len(metadata) > 32:
        raise HTTPException(status_code=400, detail="Capture metadata must be a small JSON object.")
    allowed = {"latitude", "longitude", "altitude_agl_m", "yaw_deg", "pitch_down_deg", "roll_deg", "focal_x_px", "focal_y_px", "principal_x_px", "principal_y_px", "capture_time", "source_crs", "gnss_accuracy_m", "image_width", "image_height"}
    if set(metadata) - allowed:
        raise HTTPException(status_code=400, detail="Capture metadata contains unsupported fields.")
    numeric_ranges = {
        "latitude": (-90, 90), "longitude": (-180, 180), "altitude_agl_m": (0, 10000),
        "yaw_deg": (-360, 360), "pitch_down_deg": (-180, 180), "roll_deg": (-180, 180),
        "focal_x_px": (0.000001, 1_000_000), "focal_y_px": (0.000001, 1_000_000),
        "principal_x_px": (-1_000_000, 1_000_000), "principal_y_px": (-1_000_000, 1_000_000),
        "gnss_accuracy_m": (0, 100000), "image_width": (1, 100000), "image_height": (1, 100000),
    }
    result = {}
    for key, (low, high) in numeric_ranges.items():
        if key in metadata and metadata[key] is not None:
            value = metadata[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise HTTPException(status_code=400, detail=f"Capture metadata field '{key}' is outside its valid range.")
            result[key] = value
    capture_time = metadata.get("capture_time")
    if capture_time is not None:
        if not isinstance(capture_time, str) or len(capture_time) > 64:
            raise HTTPException(status_code=400, detail="Capture time must be an ISO-8601 string.")
        try:
            datetime.fromisoformat(capture_time.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="Capture time must be an ISO-8601 string.")
        result["capture_time"] = capture_time
    crs = metadata.get("source_crs")
    if crs is not None:
        if crs not in {"EPSG:4326", "CRS84", "WGS84"}:
            raise HTTPException(status_code=400, detail="Only WGS84 source coordinates are accepted by this prototype.")
        result["source_crs"] = crs
    return result


def _verify_decodable_image(path: Path, suffix: str) -> None:
    try:
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                expected = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF"}[suffix]
                if image.format != expected or image.width < 1 or image.height < 1 or image.width * image.height > 60_000_000:
                    raise ValueError
                image.verify()
    except Exception as error:
        raise HTTPException(status_code=400, detail="Image is corrupt, unsafe, or exceeds the decoded pixel limit.") from error


async def store_request_body(request: Request, filename: str, metadata: dict | None = None, source_type: str | None = None) -> dict:
    display_name = _safe_display_name(filename)
    suffix = Path(display_name).suffix.lower()
    if suffix not in EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file extension.")
    media_group = _media_group(suffix)
    source_type = source_type or {"image": "uav_image", "video": "uav_video", "geospatial": "geospatial_layer"}[media_group]
    allowed_extensions = {
        "uav_image": {".jpg", ".jpeg", ".png"},
        "satellite_image": {".jpg", ".jpeg", ".png", ".tif", ".tiff"},
        "uav_video": {".mp4"},
        "geospatial_layer": {".geojson", ".json"},
        "flight_log": {".csv"},
    }
    if source_type not in allowed_extensions or suffix not in allowed_extensions[source_type]:
        raise HTTPException(status_code=415, detail="The selected data source and file format do not match.")
    limit = MAX_BYTES[media_group]
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > limit:
        raise HTTPException(status_code=413, detail=f"File exceeds the {limit // (1024 * 1024)} MB limit for this format.")

    asset_id = uuid4().hex
    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    temporary = ASSET_ROOT / f".{asset_id}.upload"
    stored_name = f"{asset_id}{suffix}"
    destination = ASSET_ROOT / stored_name
    digest = hashlib.sha256()
    total = 0
    try:
        with temporary.open("xb") as handle:
            async for chunk in request.stream():
                if not chunk:
                    continue
                total += len(chunk)
                if total > limit:
                    raise HTTPException(status_code=413, detail=f"File exceeds the {limit // (1024 * 1024)} MB limit for this format.")
                digest.update(chunk)
                handle.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        media_type = _verify_signature(temporary, suffix, total)
        if media_group == "image":
            _verify_decodable_image(temporary, suffix)
        metadata = validate_capture_metadata(metadata)
        os.replace(temporary, destination)
        created = datetime.now(timezone.utc).isoformat()
        status = "QUEUED" if source_type in {"uav_image", "satellite_image", "uav_video"} else "IMPORTED"
        record = {
            "asset_id": asset_id, "display_name": display_name, "asset_kind": source_type,
            "media_type": media_type, "size_bytes": total, "sha256": digest.hexdigest(),
            "created_at": created, "status": status, "metadata": metadata,
            "model_status": "PENDING" if media_group in {"image", "video"} else "NOT_REQUIRED",
        }
        conn = _connect()
        conn.execute("INSERT INTO disaster_assets(asset_id,display_name,stored_name,asset_kind,media_type,size_bytes,sha256,created_at,status,metadata_json) VALUES(?,?,?,?,?,?,?,?,?,?)", (
            asset_id, display_name, stored_name, source_type, media_type, total, digest.hexdigest(), created, status, json.dumps(metadata),
        ))
        conn.commit()
        conn.close()
        return record
    except Exception:
        temporary.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise


def get_asset(asset_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{32}", asset_id):
        return None
    init_media_store()
    conn = _connect()
    row = conn.execute("SELECT * FROM disaster_assets WHERE asset_id=?", (asset_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    result = {"asset_id": row["asset_id"], "display_name": row["display_name"], "asset_kind": row["asset_kind"], "media_type": row["media_type"], "size_bytes": row["size_bytes"], "sha256": row["sha256"], "created_at": row["created_at"], "status": row["status"], "metadata": json.loads(row["metadata_json"]), "error_code": row["error_code"]}
    if row["result_json"]:
        result["result"] = json.loads(row["result_json"])
    return result


def update_asset(asset_id: str, *, status: str, result: dict | None = None, error_code: str | None = None) -> None:
    init_media_store()
    conn = _connect()
    conn.execute("UPDATE disaster_assets SET status=?,result_json=?,error_code=? WHERE asset_id=?", (status, json.dumps(result) if result is not None else None, error_code, asset_id))
    conn.commit()
    conn.close()


def list_assets(limit: int = 50) -> list[dict]:
    init_media_store()
    conn = _connect()
    rows = conn.execute("SELECT asset_id FROM disaster_assets ORDER BY created_at DESC LIMIT ?", (min(100, max(1, int(limit))),)).fetchall()
    conn.close()
    return [get_asset(row["asset_id"]) for row in rows]


def save_response_plan(plan_id: str, asset_id: str, created_at: str, result: dict) -> None:
    init_media_store()
    conn = _connect()
    conn.execute("INSERT INTO disaster_response_plans(plan_id,asset_id,created_at,result_json) VALUES(?,?,?,?)", (plan_id, asset_id, created_at, json.dumps(result)))
    conn.commit()
    conn.close()


def get_response_plan(plan_id: str, asset_id: str) -> dict | None:
    init_media_store()
    conn = _connect()
    row = conn.execute("SELECT result_json FROM disaster_response_plans WHERE plan_id=? AND asset_id=?", (plan_id, asset_id)).fetchone()
    conn.close()
    return json.loads(row["result_json"]) if row else None


def list_response_plans(asset_id: str) -> list[dict]:
    init_media_store()
    conn = _connect()
    rows = conn.execute("SELECT plan_id,created_at FROM disaster_response_plans WHERE asset_id=? ORDER BY created_at DESC LIMIT 50", (asset_id,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def internal_asset_path(asset_id: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{32}", asset_id):
        return None
    init_media_store()
    conn = _connect()
    row = conn.execute("SELECT stored_name FROM disaster_assets WHERE asset_id=?", (asset_id,)).fetchone()
    conn.close()
    if not row:
        return None
    path = (ASSET_ROOT / row["stored_name"]).resolve()
    return path if path.is_relative_to(ASSET_ROOT.resolve()) and path.is_file() else None


def artifact_path(asset_id: str, artifact: str) -> Path | None:
    allowed = {"annotated.jpg", "annotated.mp4", "detections.json", "detections.csv", "detections.geojson", "report.json"}
    if artifact not in allowed or not re.fullmatch(r"[0-9a-f]{32}", asset_id):
        return None
    path = (RESULT_ROOT / asset_id / artifact).resolve()
    return path if path.is_relative_to(RESULT_ROOT.resolve()) and path.is_file() else None
