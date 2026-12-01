# DisasterX-AI-Command-Centre

## DisasterX AI

**Intelligent Disaster Assessment. Faster Emergency Response.**

DisasterX AI is a security-conscious disaster-response prototype. It combines validated UAV/satellite evidence intake, optional local object detection, approximate camera-pose georeferencing, GIS context and a coordinated six-stage decision-support workflow. The dashboard clearly separates the synthetic training scenario from model-processed evidence.

> **Operational notice:** This is a hackathon prototype. Do not use synthetic observations, approximate coordinates or unverified GIS layers for dispatch or navigation. Human responders must verify recommendations, access and current conditions.

## Problem statement

After a flood, cyclone, earthquake or landslide, responders need to understand people, vehicles, buildings, damage and access constraints from imagery and geographic data. DisasterX AI provides an integrated prototype for organizing that evidence, prioritizing observations and preparing explainable response suggestions.

## Objectives

- Accept and validate multiple UAV, satellite and geospatial evidence formats.
- Run on-device/server-local vision inference only when a compatible model is explicitly installed.
- Preserve detection provenance, confidence and image coordinates; georeference only when camera/GNSS metadata is supplied.
- Coordinate specialist analysis stages and explain response priorities.
- Keep humans responsible for safety checks and dispatch decisions.

## Current features

- Responsive dark/light command-centre interface with overview, evidence intake, analysis, map, response and export sections.
- Streaming, size-limited uploads for UAV JPG/PNG/MP4, satellite JPG/PNG/TIFF, WGS84 GeoJSON and flight-log CSV; content signatures and image decoding are validated before private storage.
- Optional local ONNX detection for images and sampled UAV video. When configured and successful, it can produce annotated media and JSON, CSV, GeoJSON and report outputs. Model weights are not included.
- Six connected deterministic analysis stages: image intelligence, damage assessment, geospatial intelligence, risk prioritisation, emergency response and report generation.
- A clearly synthetic fixed scenario for demonstrating the coordinated agents, prioritisation and resource-capacity rules without claiming uploaded imagery was analyzed.
- Offline illustrative SVG map, local GeoJSON overlays and selection of georeferenced observations. The schematic is not a basemap or navigation map.
- Approximate pixel-to-ground projection from supplied UAV pose/intrinsics, with limitations retained in output; a ground-control-point evaluator reports measured mean, RMSE and p90 error.
- GIS-aware response planning for completed detections and operator-supplied facility/road GeoJSON, with team/vehicle capacity, saved plan records and explainable suggestions.
- PBKDF2 password hashes, signed HTTP-only session cookies, production authentication, request/host/origin checks, upload limits, safe filenames, rate limits and security headers.

### Not present in this repository

There is no pretrained disaster detector, damage-classification model, real satellite/UAV dataset, verified road/facility feed, route solver, or measured <=10 m accuracy result. GeoTIFF is accepted, but raster tiling/inference is not implemented. If a model is missing, image/video uploads report `NEEDS_MODEL`; the application does not generate pretend detections. See [the requirement and readiness matrix](documentation/DISASTER_REQUIREMENTS.md).

## Technology stack

- **Backend/API:** Python 3.11, FastAPI, Uvicorn, SQLite.
- **Frontend:** HTML, CSS and JavaScript; inline SVG for the offline tactical map.
- **Core analysis:** deterministic Python agents, NumPy/Pandas and georeferencing utilities.
- **Optional vision/geospatial runtime:** OpenCV, ONNX Runtime, ONNX, Ultralytics, Rasterio, PyProj, NetworkX and Pillow (see `deep-learning/requirements-disaster.txt`).
- **Deployment:** Docker-compatible image and Google Cloud Run configuration using the platform-provided `PORT`.

## Architecture

```mermaid
flowchart LR
  U[Operator] --> W[DisasterX dashboard]
  W --> A[FastAPI API]
  A --> V[Validation and private evidence storage]
  V --> I[Optional local ONNX inference]
  I --> O[Detection records and artifacts]
  O --> G[Six-stage agent orchestrator]
  L[Operator GeoJSON layers] --> G
  G --> R[Priorities and response suggestions]
  O --> M[GIS map and exports]
  R --> H[Human review]
```

The local command centre is served at `/`; the backend entry point is `deep-learning/main.py`. `run_agritwin.bat` starts the local API on Windows. The browser frontend is served by FastAPI, so no separate frontend build or dev server is required. The existing soil/farm workspace remains under `/index.html` in this copied project checkout.

## AI and agent workflow

The inference adapter in `deep-learning/inference_pipeline.py` checks for a trusted local ONNX file and runtime. It does not download weights. It records object class, confidence, bounding box and frame metadata. A detection model is not a damage model; absent verified damage labels/model, damage status remains unassessed or source-labeled.

The deterministic orchestrator in `deep-learning/disaster_agents.py` passes structured outputs between six roles:

1. **Image intelligence** summarizes supplied detections.
2. **Damage assessment** carries source labels and reports when damage is unassessed.
3. **Geospatial intelligence** joins located observations to supplied GIS context.
4. **Risk prioritisation** scores vulnerability, severity/access labels and confidence with stated reasons.
5. **Emergency response** matches suggestions to available team/vehicle capacity and flags unknown access.
6. **Report generation** composes upstream findings and the human-review disclaimer.

This is rule-based decision support; it does not call an external LLM or independently verify observations.

## Georeferencing

For UAV image detections, camera pose and intrinsic parameters can project a bounding-box centre from image pixels to an approximate WGS84 point. Required metadata includes image dimensions, camera focal/principal values, UAV latitude/longitude, altitude above ground, yaw, pitch and roll. Projection assumes a locally flat ground plane and is labeled approximate; terrain, buildings, lens distortion, pose and GNSS errors affect results. Video pose synchronization is not implemented. The target mean error of 10 m is **not claimed**; use independent surveyed ground-control points to measure accuracy.

## GIS visualisation and response planning

The local SVG map shows synthetic scenario observations or uploaded WGS84 GeoJSON. The response planner can join completed model detections with operator-supplied Point facilities and LineString roads and reports the source layer and distance context. It does not calculate a routable/safe path, and road/facility freshness is not independently checked. Recommendations require dispatcher confirmation. The layer schema is documented in [GIS_LAYER_SCHEMA.md](documentation/GIS_LAYER_SCHEMA.md).

## Installation and configuration (Windows)

From the DisasterX repository root:

```powershell
cd deep-learning
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..
```

Copy `.env.example` to a local `.env` only if you are manually exporting its values into your shell; the app does not automatically load `.env`. Never commit real secrets. Local development defaults to no login. Production requires `APP_ENV=production`, `ADMIN_USERNAME`, a PBKDF2 `ADMIN_PASSWORD_HASH`, and a random `SESSION_SECRET` of at least 32 bytes. Generate credentials with:

```powershell
.\deep-learning\venv\Scripts\python.exe .\tools\generate_admin_credentials.py
```

Store production values in Google Secret Manager, not source control, command history or Docker build arguments.

### Optional image/video inference

Install the optional runtime in the same virtual environment:

```powershell
.\deep-learning\venv\Scripts\python.exe -m pip install -r .\deep-learning\requirements-disaster.txt
```

Place a legally usable, task-appropriate ONNX detector at `deep-learning/models/disaster/uav_detector.onnx`. Alternatively set `DISASTER_MODEL_PATH` to a path within `deep-learning/models/disaster/`. Review model classes, performance and license before use. Weights and datasets are intentionally excluded from Git.

## Run the application

**Windows launcher:** double-click `run_agritwin.bat`. Keep its window open and browse to the printed address, normally `http://127.0.0.1:8000`.

**Backend directly:**

```powershell
cd deep-learning
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The FastAPI service also serves the HTML/CSS/JavaScript frontend at `/`. Check `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/api/disaster/model-status` for service and detector readiness.

## Testing

```powershell
.\deep-learning\venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

Tests cover agent orchestration, georeferencing/GCP metrics, response planning, health/assessment handlers, session security and file/GeoJSON validation. The HTTP upload integration test is skipped in the current Windows sandbox because its restricted socketpair support prevents starting the async client; run it in a normal development environment before release. The click-through workflow and current model limitation are in [documentation/TEST_GUIDE.md](documentation/TEST_GUIDE.md). Bundled image/GIS samples are explicitly synthetic.

## Google Cloud Run deployment

The Dockerfile uses one Uvicorn worker, listens on Cloud Run's `PORT`, and writes runtime data under `/tmp/disasterx`. Configure Google Cloud CLI, a project with billing and Cloud Run/Cloud Build/Secret Manager APIs, and secrets before deploying. The following is a template; replace every placeholder and create the two secrets first:

```powershell
gcloud run deploy disasterx-ai `
  --source . `
  --project PROJECT_ID `
  --region REGION `
  --allow-unauthenticated `
  --set-env-vars APP_ENV=production,ADMIN_USERNAME=dispatcher `
  --set-secrets ADMIN_PASSWORD_HASH=disasterx-admin-hash:latest,SESSION_SECRET=disasterx-session-secret:latest
```

The public service still requires the application login; share any evaluator credentials privately. Grant the Cloud Run service identity Secret Manager access. Verify `/health`, the login flow and model status at the deployed URL. This repository has **not** been deployed from this checkout. Cloud Run's local filesystem and SQLite are ephemeral: the deployment is suitable only for a non-critical prototype unless durable database/object storage, retention, access controls and operational monitoring are configured.

## Limitations and future enhancements

Current limitations include no bundled detector/damage model, real evidence, validated road/facility data, video-pose synchronization, raster inference, route graph, durable cloud storage or ground-truth accuracy results. The optional ONNX pipeline must be validated on target hardware before claiming edge performance.

Planned work includes a licensed UAV model and benchmark, a separate before/after damage model, synchronized flight telemetry, DEM-aware georeferencing with independent GCP evaluation, authoritative time-stamped GIS feeds, road-network routing, durable job/storage services, audit logs and accessibility testing with assistive technology.

## Competition repository checks

- Keep exactly one branch: `main`.
- Keep the repository, including history, below 10 MB.
- Do not commit model weights, datasets, real uploaded evidence, secrets, local databases, logs or generated results.
- Confirm the public GitHub contents, branch count and repository size before submission.

See [documentation/DISASTER_REQUIREMENTS.md](documentation/DISASTER_REQUIREMENTS.md) for the requirement-by-requirement status and data provenance notes.
