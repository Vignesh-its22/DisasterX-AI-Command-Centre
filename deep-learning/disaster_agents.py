"""Structured, deterministic disaster-assessment agent orchestration.

Agents exchange typed JSON-shaped records. No LLM is required, and no stage
claims an inference that the perception/model stage did not actually produce.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any


AGENT_ORDER = (
    "Image Intelligence Agent",
    "Damage Assessment Agent",
    "Geospatial Intelligence Agent",
    "Risk Prioritisation Agent",
    "Emergency Response Agent",
    "Report Generation Agent",
)


def _distance_m(a: dict, b: dict) -> float:
    lat1, lon1 = math.radians(float(a["latitude"])), math.radians(float(a["longitude"]))
    lat2, lon2 = math.radians(float(b["latitude"])), math.radians(float(b["longitude"]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 12_742_000 * math.asin(min(1.0, math.sqrt(h)))


def image_intelligence(detections: list[dict], *, evidence_mode: str, model_name: str | None) -> dict:
    counts: dict[str, int] = {}
    for item in detections:
        label = str(item.get("class", "unknown"))
        counts[label] = counts.get(label, 0) + 1
    return {
        "name": AGENT_ORDER[0],
        "status": "MODEL_INFERENCE" if evidence_mode == "MODEL_INFERENCE" else "SYNTHETIC_FIXTURE" if evidence_mode == "SYNTHETIC_DEMO" else "NO_MODEL",
        "model": model_name,
        "detection_count": len(detections),
        "class_counts": counts,
        "finding": f"Received {len(detections)} detections from {evidence_mode.lower().replace('_', ' ')} evidence.",
    }


def damage_assessment(detections: list[dict], *, damage_model_available: bool = False) -> dict:
    assessed = [d for d in detections if d.get("damage_class")]
    if assessed:
        return {
            "name": AGENT_ORDER[1], "status": "MODEL_OR_REVIEW_LABELS",
            "assessed_count": len(assessed),
            "classes": {label: sum(1 for d in assessed if d.get("damage_class") == label) for label in sorted({str(d.get("damage_class")) for d in assessed})},
            "finding": "Damage classes are carried with their source labels; inspect provenance before treating them as verified ground truth.",
        }
    return {
        "name": AGENT_ORDER[1], "status": "READY" if damage_model_available else "UNAVAILABLE",
        "assessed_count": 0,
        "classes": {},
        "finding": "No building-damage model or verified pre/post label was supplied; damage remains unassessed.",
    }


def geospatial_intelligence(detections: list[dict], facilities: list[dict] | None = None, roads: list[dict] | None = None) -> dict:
    facilities = facilities or []
    roads = roads or []
    located = [d for d in detections if d.get("latitude") is not None and d.get("longitude") is not None]
    access = sum(1 for road in roads if road.get("access_status") in {"blocked", "restricted"})
    nearest = []
    for item in located:
        valid = [f for f in facilities if f.get("latitude") is not None and f.get("longitude") is not None]
        if valid:
            facility = min(valid, key=lambda f: _distance_m(item, f))
            nearest.append({
                "detection_id": item.get("id"),
                "facility_id": facility.get("id"),
                "facility_type": facility.get("facility_type"),
                "distance_m": round(_distance_m(item, facility), 1),
                "source_asset_id": facility.get("source_asset_id"),
                "verification_status": facility.get("verification_status", "UNSPECIFIED"),
            })
    return {
        "name": AGENT_ORDER[2],
        "status": "ANALYSED" if facilities or roads else "COORDINATES_ONLY",
        "located_count": len(located),
        "facility_count": len(facilities),
        "road_segment_count": len(roads),
        "blocked_or_restricted_roads": access,
        "nearest_facilities": nearest,
        "finding": "Distances are computed from supplied WGS84 coordinates." if facilities else "No verified facilities or road network were supplied; route accessibility is unknown.",
    }


def prioritize(detections: list[dict]) -> tuple[list[dict], dict]:
    ranked = []
    for source in detections:
        item = dict(source)
        label = str(item.get("class", "unknown")).lower()
        confidence = float(item.get("confidence", 0.0))
        confidence = min(1.0, max(0.0, confidence))
        reasons = []
        base = {"person": 70, "building": 35, "road": 30, "vehicle": 25}.get(label, 15)
        reasons.append(f"{label} base {base}")
        damage = str(item.get("damage_class", "")).lower()
        damage_points = {"minor": 5, "moderate": 15, "severe": 30, "destroyed": 40, "destroyed_or_inaccessible": 40}.get(damage, 0)
        if damage_points:
            base += damage_points
            reasons.append(f"damage class {damage} +{damage_points}")
        if item.get("access") == "blocked":
            base += 10
            reasons.append("access reported blocked +10")
        score = round(min(100.0, base * (.5 + .5 * confidence)), 1)
        item["priority_score"] = score
        item["priority"] = "CRITICAL" if score >= 80 else "HIGH" if score >= 60 else "MODERATE" if score >= 35 else "LOW"
        item["priority_reasons"] = reasons + [f"model/detection confidence {confidence:.2f}"]
        ranked.append(item)
    ranked.sort(key=lambda d: d["priority_score"], reverse=True)
    return ranked, {
        "name": AGENT_ORDER[3], "status": "RULE_BASED",
        "finding": "Priority uses class vulnerability, supplied damage/access labels and detection confidence. It does not infer population exposure.",
        "formula": "min(100, (class base + known damage/access modifiers) × (0.5 + 0.5 × confidence))",
    }


def plan_response(detections: list[dict], resources: dict, geo: dict) -> dict:
    teams = max(0, int(resources.get("teams", 0)))
    vehicles = max(0, int(resources.get("vehicles", 0)))
    assignments = []
    for item in detections:
        class_name = str(item.get("class", "unknown")).lower()
        score = float(item.get("priority_score", 0))
        if score >= 80 and teams and vehicles:
            action = "Recommend dispatch of a search-and-rescue team and vehicle; dispatcher must confirm safe access."
            teams -= 1
            vehicles -= 1
        elif score >= 60 and teams:
            action = "Recommend a field assessment team; verify site safety and route first."
            teams -= 1
        elif class_name == "road":
            action = "Request a road-status check and consider a closure; no alternate route computed without a road graph."
        elif class_name == "building":
            action = "Request structural damage verification; do not enter until cleared by responders."
        else:
            action = "Queue for dispatcher review; monitor for additional evidence."
        assignments.append({"detection_id": item.get("id"), "priority": item.get("priority"), "action": action, "human_confirmation_required": True, "access_verified": False, "road_layer_supplied": bool(geo.get("road_segment_count"))})
    return {
        "name": AGENT_ORDER[4], "status": "RULE_BASED",
        "assignments": assignments,
        "resources_remaining": {"teams": teams, "vehicles": vehicles},
        "finding": "Capacity-aware suggestions only. No route is labeled safe unless an authoritative road/access layer is supplied.",
    }


def orchestrate_incident(
    detections: list[dict], *, evidence_mode: str = "MODEL_INFERENCE",
    model_name: str | None = None, facilities: list[dict] | None = None,
    roads: list[dict] | None = None, resources: dict | None = None,
) -> dict:
    """Run six connected stages and isolate/report per-agent failures."""
    resources = resources or {}
    observations = [dict(d) for d in detections]
    agent_results: list[dict] = []
    errors = []

    stages = [
        lambda: image_intelligence(observations, evidence_mode=evidence_mode, model_name=model_name),
        lambda: damage_assessment(observations),
        lambda: geospatial_intelligence(observations, facilities, roads),
    ]
    for name, stage in zip(AGENT_ORDER[:3], stages):
        try:
            agent_results.append(stage())
        except Exception:
            errors.append(name)
            agent_results.append({"name": name, "status": "ERROR", "finding": "Stage failed; downstream results may be incomplete."})

    try:
        ranked, prioritization = prioritize(observations)
        agent_results.append(prioritization)
    except Exception:
        errors.append(AGENT_ORDER[3])
        ranked = observations
        agent_results.append({"name": AGENT_ORDER[3], "status": "ERROR", "finding": "Priority could not be calculated."})

    geo = next((a for a in agent_results if a["name"] == AGENT_ORDER[2] and a["status"] != "ERROR"), {})
    try:
        plan = plan_response(ranked, resources, geo)
        agent_results.append({k: v for k, v in plan.items() if k != "assignments"})
    except Exception:
        errors.append(AGENT_ORDER[4])
        plan = {"assignments": [], "resources_remaining": resources}
        agent_results.append({"name": AGENT_ORDER[4], "status": "ERROR", "finding": "Response suggestions could not be generated."})

    report = {
        "name": AGENT_ORDER[5], "status": "COMPOSED",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "detection_count": len(ranked),
        "critical_count": sum(1 for d in ranked if d.get("priority") == "CRITICAL"),
        "high_count": sum(1 for d in ranked if d.get("priority") == "HIGH"),
        "agent_failures": errors,
        "finding": "Assessment assembled from the upstream structured results. Human review is required before action.",
    }
    agent_results.append(report)
    return {
        "evidence_mode": evidence_mode,
        "model_name": model_name,
        "agents": agent_results,
        "observations": ranked,
        "assignments": plan.get("assignments", []),
        "resources_remaining": plan.get("resources_remaining", resources),
        "report": report,
        "requires_human_review": True,
    }
