"""Deterministic disaster-response demo workflow for the hackathon prototype.

The sample observations below are synthetic. They demonstrate how specialist
agents exchange structured evidence; they are not computer-vision predictions.
"""

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field
from disaster_agents import orchestrate_incident
from planning_api import load_geospatial_context

router = APIRouter(prefix="/api/disaster", tags=["disaster-response"])


class IncidentRequest(BaseModel):
    name: str = Field(default="Cyclone Varuna - Coastal Response", min_length=3, max_length=100)
    latitude: float = Field(default=11.0168, ge=-90, le=90)
    longitude: float = Field(default=76.9558, ge=-180, le=180)
    hazard: Literal["flood", "cyclone", "earthquake", "landslide"] = "flood"
    available_teams: int = Field(default=4, ge=0, le=100)
    available_vehicles: int = Field(default=3, ge=0, le=100)
    geojson_asset_ids: list[str] = Field(default_factory=list, max_length=5)


def build_assessment(request: IncidentRequest) -> dict:
    """Run transparent, deterministic specialists over a synthetic evidence set."""
    incident_id = f"INC-{uuid4().hex[:8].upper()}"
    facilities, roads, source_layers = load_geospatial_context(request.geojson_asset_ids)
    # Relative offsets keep the demonstration observations near the incident.
    observations = [
        {"id": "OBS-001", "class": "person", "offset_n": 0.012, "offset_e": 0.004, "bbox": [532, 210, 614, 344], "frame": 125, "confidence": 0.93, "damage": "people_need_assistance", "severity": 5, "access": "blocked", "note": "Synthetic observation: two people on an elevated rooftop."},
        {"id": "OBS-002", "class": "building", "offset_n": 0.006, "offset_e": -0.008, "bbox": [242, 188, 506, 441], "frame": 125, "confidence": 0.89, "damage": "major_structural_damage", "severity": 4, "access": "limited", "note": "Synthetic observation: severe roof and wall damage."},
        {"id": "OBS-003", "class": "road", "offset_n": -0.004, "offset_e": 0.010, "bbox": [775, 342, 1102, 488], "frame": 130, "confidence": 0.86, "damage": "road_flooding", "severity": 3, "access": "blocked", "note": "Synthetic observation: road segment appears inundated."},
        {"id": "OBS-004", "class": "critical_facility", "offset_n": -0.010, "offset_e": -0.006, "bbox": [102, 370, 338, 601], "frame": 130, "confidence": 0.91, "damage": "power_outage_risk", "severity": 3, "access": "open", "note": "Synthetic observation: clinic reported operational; power status unverified."},
        {"id": "OBS-005", "class": "vehicle", "offset_n": 0.002, "offset_e": 0.014, "bbox": [900, 282, 1020, 356], "frame": 134, "confidence": 0.78, "damage": "stranded_vehicle", "severity": 2, "access": "limited", "note": "Synthetic observation: vehicle may be stranded near flood water."},
    ]
    capture_time = datetime.now(timezone.utc).isoformat()

    for item in observations:
        item["source_asset"] = "SYNTHETIC-DEMO-FIXTURE"
        item["frame_timestamp"] = capture_time
        bbox = item.pop("bbox")
        item["bounding_box_px"] = {"x_min": bbox[0], "y_min": bbox[1], "x_max": bbox[2], "y_max": bbox[3], "image_width": 1280, "image_height": 720}
        item["frame_index"] = item.pop("frame")
        item["latitude"] = round(request.latitude + item.pop("offset_n"), 6)
        item["longitude"] = round(request.longitude + item.pop("offset_e"), 6)
        # The simple priority score is deterministic and fully explainable.
        item["priority_score"] = min(100, item["severity"] * 14 + (25 if item["class"] == "person" else 0) + (12 if item["access"] == "blocked" else 0) + (12 if item["damage"] == "major_structural_damage" else 0))
        item["priority"] = "CRITICAL" if item["priority_score"] >= 85 else "HIGH" if item["priority_score"] >= 65 else "MODERATE"

    sorted_observations = sorted(observations, key=lambda x: x["priority_score"], reverse=True)
    teams = request.available_teams
    vehicles = request.available_vehicles
    assignments = []
    for item in sorted_observations:
        if item["priority"] == "CRITICAL" and teams > 0 and vehicles > 0:
            action = "Dispatch search-and-rescue team with high-clearance vehicle; verify safe approach before entry."
            teams -= 1
            vehicles -= 1
        elif item["class"] == "road":
            action = "Confirm closure with field team and route responders around the flooded segment."
        elif item["class"] == "critical_facility":
            action = "Contact facility lead to verify power, patient status and supply needs."
        elif item["priority"] == "HIGH" and teams > 0:
            action = "Send an assessment team; request structural safety confirmation before access."
            teams -= 1
        else:
            action = "Queue for dispatcher review and monitor for new evidence."
        assignments.append({"observation_id": item["id"], "priority": item["priority"], "action": action, "human_confirmation_required": True})

    agent_input = []
    for item in sorted_observations:
        agent_input.append({
            **item,
            "damage_class": "severe" if item["severity"] >= 4 else "moderate" if item["severity"] >= 3 else "minor",
        })
    workflow = orchestrate_incident(
        agent_input, evidence_mode="SYNTHETIC_DEMO",
        facilities=facilities, roads=roads,
        resources={"teams": request.available_teams, "vehicles": request.available_vehicles},
    )
    workflow_by_id = {item["id"]: item for item in workflow["observations"]}
    sorted_observations = [{**item, **workflow_by_id.get(item["id"], {})} for item in sorted_observations]
    assignments = [{
        "observation_id": item["detection_id"], "priority": item.get("priority"),
        "action": item["action"], "human_confirmation_required": True,
        "access_verified": item.get("access_verified", False),
    } for item in workflow["assignments"]]
    agents = workflow["agents"]
    remaining = workflow["resources_remaining"]

    return {
        "incident_id": incident_id,
        "name": request.name,
        "hazard": request.hazard,
        "status": "ASSESSMENT_READY",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "incident_location": {"latitude": request.latitude, "longitude": request.longitude},
        "evidence_mode": "SYNTHETIC_DEMO",
        "disclaimer": "All observations are synthetic demonstration data. No uploaded imagery or live sensor feed was analyzed. Verify conditions with responders before deployment.",
        "gis_context": {"facility_count": len(facilities), "road_segment_count": len(roads), "source_layers": source_layers, "verification_status": "OPERATOR_SUPPLIED_UNVERIFIED"},
        "agents": agents,
        "agent_report": workflow["report"],
        "resource_summary": {"teams_available": request.available_teams, "vehicles_available": request.available_vehicles, "teams_unassigned": remaining.get("teams", teams), "vehicles_unassigned": remaining.get("vehicles", vehicles)},
        "observations": sorted_observations,
        "assignments": assignments,
        "geojson": {
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [o["longitude"], o["latitude"]]}, "properties": {k: v for k, v in o.items() if k not in ("latitude", "longitude")}} for o in sorted_observations],
        },
    }


@router.post("/assess")
def assess_incident(request: IncidentRequest):
    return build_assessment(request)
