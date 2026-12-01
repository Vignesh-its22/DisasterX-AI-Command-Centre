"""Response-planning API that joins processed detections with supplied GIS layers."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from disaster_agents import orchestrate_incident
from media_store import (
    _validate_geojson,
    get_asset,
    get_response_plan,
    internal_asset_path,
    list_response_plans,
    save_response_plan,
)


router = APIRouter(prefix="/api/disaster", tags=["response-planning"])


class ResponsePlanRequest(BaseModel):
    geojson_asset_ids: list[str] = Field(default_factory=list, max_length=5)
    available_teams: int = Field(default=0, ge=0, le=500)
    available_vehicles: int = Field(default=0, ge=0, le=500)


FACILITY_TYPES = {
    "hospital", "clinic", "healthcare", "shelter", "relief_hub",
    "relief centre", "relief_center", "fire_station", "emergency_service",
}
ROAD_GEOMETRIES = {"LineString", "MultiLineString"}


def _properties(feature: dict) -> dict:
    value = feature.get("properties")
    return value if isinstance(value, dict) else {}


def _feature_id(feature: dict, properties: dict, fallback: str) -> str:
    value = feature.get("id", properties.get("id", fallback))
    result = str(value).strip()
    return result[:120] if result else fallback


def _facility_category(properties: dict) -> str:
    for key in ("facility_type", "amenity", "healthcare", "category", "kind", "type"):
        value = properties.get(key)
        if isinstance(value, str) and value.strip():
            normalized = value.strip().lower().replace("-", "_")
            if normalized in FACILITY_TYPES:
                return normalized
    return ""


def _parse_layer(layer: dict, source: dict) -> tuple[list[dict], list[dict]]:
    facilities: list[dict] = []
    roads: list[dict] = []
    for index, feature in enumerate(layer["features"], start=1):
        geometry = feature["geometry"]
        properties = _properties(feature)
        identifier = _feature_id(feature, properties, f"{source['asset_id'][:8]}-{index}")
        geometry_type = geometry["type"]
        coordinates = geometry["coordinates"]
        category = _facility_category(properties)
        if geometry_type == "Point" and category:
            longitude, latitude = coordinates[:2]
            facilities.append({
                "id": identifier,
                "facility_type": category,
                "latitude": float(latitude),
                "longitude": float(longitude),
                "source_asset_id": source["asset_id"],
                "source_layer_name": source["display_name"],
                "source_uploaded_at": source["created_at"],
                "source_sha256": source["sha256"],
                "verification_status": "OPERATOR_SUPPLIED_UNVERIFIED",
            })
        road_status = properties.get("access_status", properties.get("road_status"))
        if geometry_type in ROAD_GEOMETRIES and isinstance(road_status, str):
            normalized_status = road_status.strip().lower()
            if normalized_status in {"blocked", "restricted", "open", "unknown"}:
                roads.append({
                    "id": identifier,
                    "access_status": normalized_status,
                    "source_asset_id": source["asset_id"],
                    "source_layer_name": source["display_name"],
                    "source_uploaded_at": source["created_at"],
                    "source_sha256": source["sha256"],
                    "verification_status": "OPERATOR_SUPPLIED_UNVERIFIED",
                })
    return facilities, roads


def load_geospatial_context(asset_ids: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Load only validated imported layers and preserve source provenance."""
    if len(asset_ids) > 5 or len(set(asset_ids)) != len(asset_ids):
        raise HTTPException(status_code=422, detail="Choose up to five unique GeoJSON layer assets.")
    facilities: list[dict] = []
    roads: list[dict] = []
    source_layers = []
    for layer_id in asset_ids:
        layer_asset = get_asset(layer_id)
        if not layer_asset:
            raise HTTPException(status_code=404, detail="A selected GIS layer was not found.")
        if layer_asset["asset_kind"] != "geospatial_layer" or layer_asset["status"] != "IMPORTED":
            raise HTTPException(status_code=422, detail="GIS context accepts only validated, imported GeoJSON layers.")
        layer_path = internal_asset_path(layer_id)
        if not layer_path:
            raise HTTPException(status_code=404, detail="A selected GIS source file is unavailable.")
        try:
            layer_data = json.loads(layer_path.read_text(encoding="utf-8-sig"))
            _validate_geojson(layer_data)
        except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
            raise HTTPException(status_code=422, detail="A selected GIS layer could not be safely re-read.") from error
        parsed_facilities, parsed_roads = _parse_layer(layer_data, layer_asset)
        facilities.extend(parsed_facilities)
        roads.extend(parsed_roads)
        source_layers.append({
            "asset_id": layer_id,
            "display_name": layer_asset["display_name"],
            "sha256": layer_asset["sha256"],
            "uploaded_at": layer_asset["created_at"],
            "accepted_facilities": len(parsed_facilities),
            "accepted_road_segments": len(parsed_roads),
        })
    return facilities, roads, source_layers


@router.post("/assets/{asset_id}/response-plans", status_code=201)
def create_response_plan(asset_id: str, request: ResponsePlanRequest):
    source = get_asset(asset_id)
    if not source:
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    if source["status"] != "COMPLETE" or not (source.get("result") or {}).get("inference_performed"):
        raise HTTPException(status_code=409, detail="Response planning requires a completed model-inference asset.")
    assessment = (source.get("result") or {}).get("assessment")
    if not isinstance(assessment, dict) or not isinstance(assessment.get("observations"), list):
        raise HTTPException(status_code=409, detail="Processed detections are unavailable for this evidence asset.")
    facilities, roads, source_layers = load_geospatial_context(request.geojson_asset_ids)

    workflow = orchestrate_incident(
        assessment["observations"],
        evidence_mode="MODEL_INFERENCE",
        model_name=(source.get("result") or {}).get("model_name"),
        facilities=facilities,
        roads=roads,
        resources={"teams": request.available_teams, "vehicles": request.available_vehicles},
    )
    warnings = [
        "Facilities and road statuses came from operator-supplied GeoJSON and were not independently verified.",
        "No safe route is computed. Road accessibility remains unverified until a current road graph and routing engine are connected.",
        "Review every recommendation and coordinate with responders before dispatch.",
    ]
    if not facilities:
        warnings.append("No supported Point facilities were found. Add Point features with a facility_type, amenity, healthcare, category, kind or type property.")
    if not roads:
        warnings.append("No road access segments were found. Add LineString/MultiLineString features with access_status or road_status properties.")

    created_at = datetime.now(timezone.utc).isoformat()
    plan_id = uuid4().hex
    plan = {
        "plan_id": plan_id,
        "created_at": created_at,
        "evidence_asset_id": asset_id,
        "evidence_name": source["display_name"],
        "source_layers": source_layers,
        "facility_count": len(facilities),
        "road_segment_count": len(roads),
        "blocked_or_restricted_road_count": sum(1 for road in roads if road["access_status"] in {"blocked", "restricted"}),
        "resource_input": {"teams": request.available_teams, "vehicles": request.available_vehicles},
        "workflow": workflow,
        "warnings": warnings,
        "requires_human_review": True,
    }
    save_response_plan(plan_id, asset_id, created_at, plan)
    return plan


@router.get("/assets/{asset_id}/response-plans")
def response_plan_history(asset_id: str):
    if not get_asset(asset_id):
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    return {"plans": list_response_plans(asset_id)}


@router.get("/assets/{asset_id}/response-plans/{plan_id}")
def read_response_plan(asset_id: str, plan_id: str):
    if not re.fullmatch(r"[0-9a-f]{32}", plan_id):
        raise HTTPException(status_code=404, detail="Response plan not found.")
    plan = get_response_plan(plan_id, asset_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Response plan not found.")
    return plan
