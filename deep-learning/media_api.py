"""Authenticated API routes for bounded local evidence intake and outputs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import FileResponse

from georeferencing import evaluate_gcp_errors
from inference_pipeline import model_status, process_asset
from media_store import ASSET_ROOT, JOB_DB, RESULT_ROOT, _connect, artifact_path, get_asset, init_media_store, internal_asset_path, list_assets, store_request_body


router = APIRouter(prefix="/api/disaster", tags=["disaster-evidence"])


@router.get("/model-status")
def get_model_status():
    return model_status()


@router.post("/assets", status_code=202)
async def upload_asset(
    request: Request,
    background_tasks: BackgroundTasks,
    filename: str = Query(min_length=1, max_length=200),
    source_type: str = Query(default="uav_image"),
):
    raw_metadata = request.headers.get("x-capture-metadata", "{}")
    if len(raw_metadata) > 4096:
        raise HTTPException(status_code=413, detail="Capture metadata exceeds the 4 KB limit.")
    try:
        metadata = json.loads(raw_metadata)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=400, detail="Capture metadata must be valid JSON.") from error
    record = await store_request_body(request, filename, metadata=metadata, source_type=source_type)
    if record["status"] == "QUEUED":
        background_tasks.add_task(process_asset, record["asset_id"])
    return {
        **record,
        "message": "Upload stored in private local storage. Inference will run only if a compatible local model is configured.",
        "poll_url": f"/api/disaster/assets/{record['asset_id']}",
    }


@router.get("/assets")
def get_assets(limit: int = Query(default=50, ge=1, le=100)):
    return {"assets": list_assets(limit)}


@router.get("/assets/{asset_id}")
def get_asset_status(asset_id: str):
    asset = get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    return asset


@router.get("/assets/{asset_id}/source")
def preview_asset(asset_id: str):
    asset = get_asset(asset_id)
    path = internal_asset_path(asset_id)
    if not asset or not path:
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    if asset["media_type"] not in {"image/jpeg", "image/png"}:
        raise HTTPException(status_code=415, detail="Inline preview is available for validated JPEG/PNG evidence only.")
    return FileResponse(path, media_type=asset["media_type"], filename=f"{asset_id}{path.suffix}", content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.get("/assets/{asset_id}/geojson")
def read_geojson_layer(asset_id: str):
    asset = get_asset(asset_id)
    path = internal_asset_path(asset_id)
    if not asset or not path:
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    if asset["asset_kind"] != "geospatial_layer":
        raise HTTPException(status_code=415, detail="This asset is not a GeoJSON layer.")
    try:
        layer = json.loads(path.read_text(encoding="utf-8-sig"))
        from media_store import _validate_geojson
        _validate_geojson(layer)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=422, detail="Stored GeoJSON could not be read safely.") from error
    return layer


@router.get("/assets/{asset_id}/artifacts/{artifact}")
def download_artifact(asset_id: str, artifact: str):
    path = artifact_path(asset_id, artifact)
    if not path:
        raise HTTPException(status_code=404, detail="Requested output is not available.")
    media_type = {"annotated.jpg": "image/jpeg", "annotated.mp4": "video/mp4", "detections.json": "application/json", "detections.csv": "text/csv", "detections.geojson": "application/geo+json", "report.json": "application/json"}[artifact]
    return FileResponse(path, media_type=media_type, filename=f"{asset_id}-{artifact}", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: str):
    asset = get_asset(asset_id)
    path = internal_asset_path(asset_id)
    if not asset or not path:
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    path.unlink(missing_ok=True)
    shutil.rmtree(RESULT_ROOT / asset_id, ignore_errors=True)
    conn = _connect()
    conn.execute("DELETE FROM disaster_response_plans WHERE asset_id=?", (asset_id,))
    conn.execute("DELETE FROM disaster_assets WHERE asset_id=?", (asset_id,))
    conn.commit()
    conn.close()


@router.post("/georeference/evaluate")
def evaluate_georeferencing(payload: dict):
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 10000:
        raise HTTPException(status_code=422, detail="Supply between 1 and 10,000 independent estimate/reference coordinate pairs.")
    try:
        return evaluate_gcp_errors(pairs)
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
