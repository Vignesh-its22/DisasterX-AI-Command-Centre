"""Core API and domain tests; run: python -m unittest discover -s tests -v"""
from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = Path(tempfile.mkdtemp(prefix="disasterx-tests-"))
os.environ["APP_ENV"] = "development"
os.environ["DATABASE_PATH"] = str(TEMP_ROOT / "agritwin.sqlite3")
os.environ["DISASTER_MEDIA_DIR"] = str(TEMP_ROOT / "media")
sys.path.insert(0, str(ROOT / "deep-learning"))

from disaster_agents import orchestrate_incident  # noqa: E402
from disaster_response import IncidentRequest, build_assessment  # noqa: E402
from georeferencing import evaluate_gcp_errors, georeference_pixel  # noqa: E402
from media_store import ASSET_ROOT, _connect, _safe_display_name, _validate_geojson, get_response_plan, init_media_store, list_response_plans  # noqa: E402
from planning_api import ResponsePlanRequest, create_response_plan  # noqa: E402
from security import create_session, hash_password, verify_password, verify_session  # noqa: E402


class ASGIClient:
    """Small stdlib ASGI harness so API tests do not require HTTPX."""
    def __init__(self, app):
        self.app = app

    async def request(self, method: str, target: str, body: bytes = b"", headers: dict[str, str] | None = None):
        from urllib.parse import urlsplit
        parsed = urlsplit(target)
        raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1", "method": method, "scheme": "http",
            "path": parsed.path, "raw_path": parsed.path.encode(), "query_string": parsed.query.encode(),
            "root_path": "", "headers": raw_headers, "client": ("127.0.0.1", 41000),
            "server": ("testserver", 80),
        }
        sent = False
        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.Future()
        messages = []
        async def send(message):
            messages.append(message)
        await self.app(scope, receive, send)
        start = next(m for m in messages if m["type"] == "http.response.start")
        response_body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return start["status"], dict(start.get("headers", [])), response_body


class SecurityTests(unittest.TestCase):
    def test_password_hash_and_signed_session(self):
        encoded = hash_password("correct horse battery")
        self.assertTrue(verify_password("correct horse battery", encoded))
        self.assertFalse(verify_password("incorrect password", encoded))
        token = create_session("dispatcher", "s" * 40, now=1000)
        self.assertEqual(verify_session(token, "s" * 40, now=1001), "dispatcher")
        self.assertIsNone(verify_session(token, "x" * 40, now=1001))
        self.assertIsNone(verify_session(token, "s" * 40, now=1000 + 12 * 60 * 60))


class GeoreferencingTests(unittest.TestCase):
    def test_nadir_center_maps_to_camera_position(self):
        point = georeference_pixel(pixel_x=500, pixel_y=400, image_width=1000, image_height=800,
            latitude=13, longitude=80, altitude_agl_m=80, yaw_deg=0, pitch_down_deg=90,
            roll_deg=0, focal_x_px=800, focal_y_px=800, principal_x_px=500, principal_y_px=400)
        self.assertAlmostEqual(point["latitude"], 13, places=8)
        self.assertAlmostEqual(point["longitude"], 80, places=8)
        self.assertEqual(point["quality"], "APPROXIMATE")

    def test_accuracy_metric_reports_target_without_claiming(self):
        report = evaluate_gcp_errors([{"estimated_latitude": 13, "estimated_longitude": 80, "reference_latitude": 13, "reference_longitude": 80}])
        self.assertEqual(report["mean_horizontal_error_m"], 0)
        self.assertTrue(report["meets_10m_target"])
        self.assertEqual(report["sample_count"], 1)


class AgentWorkflowTests(unittest.TestCase):
    def test_all_six_stages_share_results_and_resource_constraints(self):
        result = orchestrate_incident([{"id": "d1", "class": "person", "confidence": .9}], resources={"teams": 1, "vehicles": 1})
        self.assertEqual(len(result["agents"]), 6)
        self.assertEqual(result["observations"][0]["priority"], "HIGH")
        self.assertEqual(len(result["assignments"]), 1)
        self.assertTrue(result["assignments"][0]["human_confirmation_required"])
        self.assertEqual(result["agents"][0]["detection_count"], 1)

    def test_synthetic_demo_uses_six_agents(self):
        result = build_assessment(IncidentRequest())
        self.assertEqual(len(result["agents"]), 6)
        self.assertEqual(result["evidence_mode"], "SYNTHETIC_DEMO")
        self.assertTrue(all(a["human_confirmation_required"] for a in result["assignments"]))
        self.assertEqual(len(result["geojson"]["features"]), len(result["observations"]))


class ResponsePlanningTests(unittest.TestCase):
    def test_processed_detection_joins_operator_geojson_and_capacity(self):
        from media_api import delete_asset
        from uuid import uuid4

        init_media_store()
        evidence_id = uuid4().hex
        layer_id = uuid4().hex
        ASSET_ROOT.mkdir(parents=True, exist_ok=True)
        evidence_path = ASSET_ROOT / f"{evidence_id}.png"
        layer_path = ASSET_ROOT / f"{layer_id}.geojson"
        evidence_path.write_bytes(b"test-evidence")
        layer = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "id": "hospital-1", "geometry": {"type": "Point", "coordinates": [80.001, 13]}, "properties": {"amenity": "hospital"}},
            {"type": "Feature", "id": "road-1", "geometry": {"type": "LineString", "coordinates": [[79.99, 13], [80.01, 13]]}, "properties": {"access_status": "blocked"}},
        ]}
        layer_bytes = json.dumps(layer).encode()
        layer_path.write_bytes(layer_bytes)
        now = "2026-12-01T00:00:00+00:00"
        detection = {"id": "person-1", "class": "person", "confidence": 0.9, "latitude": 13.0, "longitude": 80.0, "georeference_status": "APPROXIMATE"}
        result = {"inference_performed": True, "model_name": "local-test-model.onnx", "assessment": {"observations": [detection]}}
        conn = _connect()
        conn.execute("INSERT INTO disaster_assets(asset_id,display_name,stored_name,asset_kind,media_type,size_bytes,sha256,created_at,status,metadata_json,result_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (evidence_id, "processed.png", evidence_path.name, "uav_image", "image/png", evidence_path.stat().st_size, "a" * 64, now, "COMPLETE", "{}", json.dumps(result)))
        conn.execute("INSERT INTO disaster_assets(asset_id,display_name,stored_name,asset_kind,media_type,size_bytes,sha256,created_at,status,metadata_json) VALUES(?,?,?,?,?,?,?,?,?,?)", (layer_id, "roads-and-hospitals.geojson", layer_path.name, "geospatial_layer", "application/geo+json", len(layer_bytes), "b" * 64, now, "IMPORTED", "{}"))
        conn.commit(); conn.close()

        plan = create_response_plan(evidence_id, ResponsePlanRequest(geojson_asset_ids=[layer_id], available_teams=1, available_vehicles=1))
        self.assertEqual(plan["facility_count"], 1)
        self.assertEqual(plan["road_segment_count"], 1)
        self.assertEqual(plan["blocked_or_restricted_road_count"], 1)
        self.assertEqual(len(plan["workflow"]["agents"]), 6)
        self.assertEqual(plan["workflow"]["agents"][2]["nearest_facilities"][0]["facility_id"], "hospital-1")
        self.assertEqual(plan["workflow"]["agents"][2]["nearest_facilities"][0]["verification_status"], "OPERATOR_SUPPLIED_UNVERIFIED")
        self.assertFalse(plan["workflow"]["assignments"][0]["access_verified"])
        self.assertEqual(list_response_plans(evidence_id)[0]["plan_id"], plan["plan_id"])
        self.assertEqual(get_response_plan(plan["plan_id"], evidence_id)["facility_count"], 1)
        synthetic_demo = build_assessment(IncidentRequest(geojson_asset_ids=[layer_id]))
        self.assertEqual(synthetic_demo["evidence_mode"], "SYNTHETIC_DEMO")
        self.assertEqual(synthetic_demo["gis_context"]["facility_count"], 1)
        self.assertEqual(synthetic_demo["agents"][2]["nearest_facilities"][0]["facility_id"], "hospital-1")
        delete_asset(evidence_id)
        delete_asset(layer_id)


class MediaValidationTests(unittest.TestCase):
    def test_filename_path_is_reduced_to_display_basename(self):
        self.assertEqual(_safe_display_name(r"..\..\secret.png"), "secret.png")

    def test_geojson_validates_wgs84_and_rejects_invalid(self):
        _validate_geojson({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [80, 13]}, "properties": {}}]})
        with self.assertRaises(Exception):
            _validate_geojson({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [181, 13]}, "properties": {}}]})

    def test_signature_check_rejects_extension_mismatch(self):
        from media_store import _verify_signature
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.png"
            path.write_bytes(b"MZ" + b"0" * 50)
            with self.assertRaises(Exception):
                _verify_signature(path, ".png", path.stat().st_size)


class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main
        cls.main = main

    def test_health_and_assessment_api(self):
        from disaster_response import assess_incident
        self.assertEqual(self.main.health_check()["service"], "DisasterX AI API")
        paths = set(self.main.app.openapi()["paths"])
        self.assertIn("/api/disaster/assets/{asset_id}/response-plans", paths)
        result = assess_incident(IncidentRequest(name="API flood test", latitude=13, longitude=80, hazard="flood", available_teams=1, available_vehicles=1))
        self.assertEqual(len(result["agents"]), 6)

    @unittest.skip("Async HTTP upload integration is unavailable: this Windows sandbox blocks asyncio's required socketpair; upload validation is covered separately.")
    def test_api_file_upload_and_delete(self):
        from PIL import Image
        from fastapi import BackgroundTasks
        from starlette.requests import Request
        from media_api import delete_asset, get_asset_status, upload_asset
        buffer = io.BytesIO(); Image.new("RGB", (8, 8), "blue").save(buffer, format="PNG")
        raw = buffer.getvalue()
        headers = [(b"content-length", str(len(raw)).encode()), (b"x-capture-metadata", b"{}")]
        scope = {"type": "http", "method": "POST", "scheme": "http", "path": "/api/disaster/assets", "raw_path": b"/api/disaster/assets", "query_string": b"", "headers": headers, "client": ("127.0.0.1", 1), "server": ("testserver", 80)}
        sent = False
        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": raw, "more_body": False}
            await asyncio.Future()
        request = Request(scope, receive)
        background = BackgroundTasks()
        record = asyncio.run(upload_asset(request, background, "api.png", "uav_image"))
        asyncio.run(background())
        asset = get_asset_status(record["asset_id"])
        self.assertIn(asset["status"], {"NEEDS_MODEL", "COMPLETE"})
        self.assertEqual(asset["media_type"], "image/png")
        delete_asset(record["asset_id"])
        self.assertIsNone(__import__("media_store").get_asset(record["asset_id"]))


if __name__ == "__main__":
    unittest.main()
