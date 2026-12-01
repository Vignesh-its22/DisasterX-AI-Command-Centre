# DisasterX AI

**Intelligent Disaster Assessment. Faster Emergency Response.**

DisasterX AI is a secure, edge-conscious disaster assessment prototype built on the existing AgriTwin FastAPI project. The command centre is at `/`; the AgriTwin soil and farm workspace remains at `/index.html`.

## Run locally (Windows)

1. Double-click `run_agritwin.bat` and keep its console open.
2. Open the browser URL printed by the launcher (normally `http://127.0.0.1:8000`).
3. The dashboard marks the fixed training scenario as synthetic. Upload images/videos to validate and queue them; they are analyzed only when a compatible model and runtime are configured.

Create a fresh Python environment in this separate project folder:

```powershell
cd deep-learning
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

For real image/video inference, install the optional dependencies in that environment with `python -m pip install -r requirements-disaster.txt`, then place a trusted ONNX detector at `deep-learning/models/disaster/uav_detector.onnx` (or configure `DISASTER_MODEL_PATH` inside that directory). The model is deliberately not downloaded automatically or committed. Install only a model whose class set and license fit your use. Without the model, uploads receive a clear `NEEDS_MODEL` status and no fake inference output.

## Main features

- Evidence intake for UAV JPG/PNG/MP4, satellite JPG/PNG/TIFF, WGS84 GeoJSON and flight-log CSV, with streaming size caps, content checks, image decoding limits and private storage.
- Local ONNX detection adapter for images and sampled UAV video; creates annotated image/video plus JSON, CSV, GeoJSON and a structured report when inference runs.
- Six connected deterministic analysis stages: image intelligence, damage assessment, geospatial intelligence, risk prioritisation, emergency response and report generation.
- The training scenario can use imported GIS facility/road layers to demonstrate the same geospatial and response stages; every observation in that scenario stays marked synthetic.
- Camera-pose pixel projection marked `APPROXIMATE`, with explicit limitations; GCP evaluator computes mean, RMSE and p90 without implying future accuracy.
- Offline illustrative map for synthetic training scenarios, local GeoJSON overlays and available georeferenced detections. It is not a basemap or a navigation tool.
- Explainable capacity-aware response recommendations with dispatcher confirmation required.
- GIS-aware planning joins completed detections with operator-supplied facility/road GeoJSON and team/vehicle counts, stores plan history, and reports nearest facility distances. It does not claim route safety.
- Production sign-in, PBKDF2 password hashes, signed secure session cookies, host/origin/body checks, throttles and security headers.
- Responsive dark/light command centre. Existing AgriTwin remains available.

## Tests

Run the repository tests with the local venv:

```powershell
.\deep-learning\venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

Tests cover georeferencing and GCP metrics, the six-stage agent workflow, GIS-aware response planning and plan persistence, assessment/health handlers, session security and file/GeoJSON validation. The async HTTP upload integration test is skipped in the current Windows sandbox because its restricted environment blocks the socketpair needed to start asyncio's event loop; run it in a normal development shell before release.

## Production configuration and Cloud Run

Production mode requires `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` and `SESSION_SECRET` (minimum 32 bytes). Generate the password hash and random session secret interactively:

```powershell
.\deep-learning\venv\Scripts\python.exe .\tools\generate_admin_credentials.py
```

Store the output in Google Secret Manager; do not commit it or put it in a Docker build argument. Then deploy from the repository root (substitute your project, region and secret names):

```powershell
gcloud run deploy disasterx-ai --source . --project PROJECT_ID --region REGION --allow-unauthenticated --set-env-vars APP_ENV=production,ADMIN_USERNAME=dispatcher --set-secrets ADMIN_PASSWORD_HASH=disasterx-admin-hash:latest,SESSION_SECRET=disasterx-session-secret:latest
```

The Dockerfile listens on Cloud Run's `PORT` and uses one worker so the in-process detector and throttles behave consistently. The service is not deployed or tested from this workspace. Cloud Run's local filesystem and SQLite database are ephemeral; before retaining evidence, replace them with a durable database and private object storage, configure access/retention, and plan CPU/memory for the selected model. Keep inference weights out of the Git repo and supply them through a controlled deployment artifact or runtime-mounted storage.

## GitHub submission preparation

- `.gitignore` excludes virtual environments, model weights, datasets, local media, database files, caches and generated results.
- `.dockerignore` and `.gcloudignore` keep those artifacts out of builds.
- This separate folder has its own single `main` branch. Its staged source size is verified below 10 MB. No remote is configured; no repository has been published.
- Use one public repository and verify the actual Cloud Run URL before using a submission attempt.
- Do not add satellite/UAV data unless its license and access terms allow redistribution.

## Limitations and official checklist

This repo does not ship an aerial detector or damage model, real satellite/UAV imagery, calibration/flight log, independent GCPs, authoritative roads/facilities/population, route solver, or durable cloud media store. Uploaded GeoJSON is operator-supplied and not independently verified. GeoTIFF is accepted and identified but its raster inference pipeline is not implemented. Actual <=10 m positional error is unverified. The synthetic fixture must remain labeled synthetic.

The full requirement matrix, resources, evaluation-readiness notes and data provenance guidance are in [documentation/DISASTER_REQUIREMENTS.md](documentation/DISASTER_REQUIREMENTS.md).
Road/facility GeoJSON properties and the response-planning API are documented in [documentation/GIS_LAYER_SCHEMA.md](documentation/GIS_LAYER_SCHEMA.md).
Use [documentation/TEST_GUIDE.md](documentation/TEST_GUIDE.md) with the bundled, explicitly synthetic image and GIS fixtures in `documentation/samples/` to walk through the end-to-end local workflow.

## Retained AgriTwin functions

The existing AgriTwin API, soil analytics, sample store and frontend are preserved. Its main web interface remains `/index.html`; local records are stored under `database/` and should be backed up separately if needed.
