# DisasterX AI: requirement map and honest readiness

This document distinguishes implemented software from services, data and models that must still be supplied. The dashboard's training scenario is synthetic. Only a completed local inference job is represented as model-analyzed evidence.

## Requirement-by-requirement status

| Challenge requirement | Current implementation | Remaining evidence or work |
|---|---|---|
| Satellite and UAV, multi-source uploads | Private bounded API intake for UAV JPG/PNG/MP4, satellite JPG/PNG/TIFF, WGS84 GeoJSON and CSV flight logs; SHA-256 recorded | TIFF currently imports but requires a raster tiling/model pipeline; pre/post temporal image registration and SAR/hyperspectral analysis are not implemented |
| People, vehicles, buildings, roads and affected areas | Optional local ONNX model wrapper, image inference, sampled video inference, annotated JPG/MP4 and class/confidence/box/frame/time records; missing runtime/model is explicit | Supply a trusted overhead/UAV model trained for the needed classes; generic pretrained models may omit buildings, roads and damage-related classes |
| Damage assessment | Agent passes through supplied damage labels with provenance and reports unassessed when labels/model are absent | Train/evaluate a distinct pre/post damage model with labeled imagery; no damage model is shipped |
| GNSS/camera georeferencing | Pinhole camera projection supports image dimensions, focal/principal point, UAV coordinate, AGL altitude, yaw, pitch and roll; output is explicitly APPROXIMATE | Flat-ground model does not use DEM/DSM or distortion correction; video frames need synchronized pose logs; use independent surveyed GCPs |
| <= 10 m positional error | Independent WGS84 GCP evaluator reports mean, RMSE, p90 and sample count; no accuracy claim without measurements | Collect independent reference points and demonstrate mean horizontal error <= 10 m for the tested collection conditions |
| GIS and spatial analysis | Offline SVG map renders imported bounded GeoJSON; response planning joins completed detections with uploaded Point facility and LineString road features and records layer hashes/timestamps | Add authoritative road/facility/population and closure data; current map has no route graph or routing, and uploaded layers are not independently verified |
| Connected specialist agents | Six deterministic stages share typed JSON-shaped outputs: image, damage, geospatial, risk, response and report; the explicitly synthetic training scenario can consume uploaded GIS context; per-agent failures are recorded | Tune and validate priorities with emergency professionals; no LLM is needed or called |
| Resources and response planning | Planner combines completed detections, selected GeoJSON layers and team/vehicle counts; saves plans and explains each suggestion | Add validated equipment/supplies, team locations, availability times and road-aware allocation |
| Annotated video | MP4 upload pipeline samples bounded frames and writes an annotated MP4 when the model/runtime are available | Requires OpenCV/Ultralytics/FFmpeg-capable runtime and compatible model weights; validate timestamps and codec on target hardware |
| GeoJSON, CSV, JSON and report | Download routes create JSON, CSV, GeoJSON and structured report; geospatial detections only export when coordinates exist | Verify each exported dataset against field truth before operational use |
| Edge-aware inference | ONNX path is constrained to the local model directory; no automatic downloads; sampled video bounds work | Benchmark model latency, memory, accuracy and runtime provider on the actual edge device; no model weights are included |
| Security | Production login with PBKDF2 password hash, signed HttpOnly/SameSite session, env-supplied secrets, auth middleware, same-origin checks, host allowlisting, size/type/decode validation, per-IP throttles, safe filenames, private storage and security headers | Single-admin prototype, process-local throttles, local filesystem and SQLite; add durable encrypted object storage, audit trail, identity provider/RBAC, retention policy and deployment review before real incident data |
| Accessibility and responsive interface | Semantic forms, status live regions, keyboard-operable SVG map markers, responsive layout, focus styling and dark/light themes | Perform assistive-technology and contrast verification on target browsers |
| Deployment | Dockerfile and Cloud Run instructions use `PORT`, one worker and production auth config | Image build/deployment not run here; Cloud Run local filesystem is ephemeral; use durable storage/database integration before retaining important evidence |

## Architecture

- **Frontend:** static HTML/CSS/JavaScript in `frontend/`; DisasterX command centre at `/`, retained AgriTwin workspace at `/index.html`.
- **API:** FastAPI in `deep-learning/main.py`; existing AgriTwin routes remain available; disaster routes are grouped under `/api/disaster`.
- **Evidence:** bounded raw-body upload, validation and SQLite metadata in `media_store.py`; files and outputs stay outside the static web root.
- **Inference:** optional local ONNX detector adapter in `inference_pipeline.py`; no model download or fabricated detections.
- **Decision support:** six connected deterministic stages in `disaster_agents.py`; one consistent workflow powers real model results and the explicitly synthetic training scenario.
- **GIS:** flat-ground camera projection and GCP evaluation in `georeferencing.py`; local WGS84 GeoJSON display and export.
- **Security:** PBKDF2 credentials and signed sessions in `security.py` / `auth_api.py`; production secrets come from environment/Secret Manager.
- **Persistence:** SQLite and local private media paths by default. Cloud Run filesystem is temporary unless deliberately replaced with a durable storage design.

## Required resources for a real demo

1. A small legal UAV MP4, plus a compatible exported ONNX detector and documented class labels.
2. A pre-event/post-event satellite image pair if demonstrating change or damage classification.
3. UAV GNSS/RTK and timestamp-synchronized camera/gimbal pose, AGL altitude, intrinsics and calibration information.
4. Independent surveyed GCPs with matching image pixels for georeference evaluation.
5. A WGS84 GeoJSON of roads/facilities and verified blocked segments; include source, date, license and freshness.
6. A separate labeled damage dataset and model before presenting damage outputs as predictions.

The xBD dataset/paper is a damage-assessment research resource; VisDrone contains UAV detection/tracking data. Confirm terms and model licenses before using them. ISRO's Disaster Management Support Programme links space observations and disaster support; this prototype does not connect to ISRO portals. OpenStreetMap data has ODbL attribution/share-alike obligations. Sources: [ISRO DMS](https://www.isro.gov.in/DisasterManagementSupport.html), [xBD paper](https://arxiv.org/abs/1911.09296), [VisDrone dataset repository](https://github.com/VisDrone/VisDrone-Dataset), [ONNX Runtime execution providers](https://onnxruntime.ai/docs/execution-providers/), [Ultralytics export](https://docs.ultralytics.com/modes/export), [OpenStreetMap copyright](https://www.openstreetmap.org/copyright/en?locale=en-GB).

## Georeference interpretation

The output point is the projection of a detection's bounding-box center using a calibrated pinhole camera and a locally flat ground plane. Buildings, terrain, off-nadir viewpoints, uncorrected lens distortion and GNSS/attitude error can move the result. Metadata completeness does not itself prove positional accuracy. The GCP metric is meaningful only when reference points are independent of calibration/tuning points. Never use the approximate output as navigation or a dispatch coordinate.

## Evaluation readiness

| Criterion | Readiness | Evidence in this repository |
|---|---|---|
| Code quality | Prototype-ready | Modular API, validation, inference, georeferencing and agent modules; Python unit tests |
| Security | Prototype-ready for controlled evaluation | Production auth configuration and bounded file handling; not a multi-tenant/operational security certification |
| Efficiency | Partially ready | Local ONNX path, cached model object, sampled video, upload caps; no target-device benchmark or durable job queue |
| Testing | Partially ready | Domain/security/API-handler tests run; HTTP upload end-to-end test is skipped in current sandbox due blocked asyncio socketpair |
| Accessibility | Partially ready | Semantic controls/live status, keyboard map markers, responsive and theme support; no external accessibility audit |
| Problem alignment | Prototype scaffold implemented | All data paths and workflow modules connected; actual overhead model, damage labels, GCPs and authoritative GIS are missing |

Do not submit claims of real detections, verified damage, safe routes, live data, or <=10 m accuracy until the required inputs and field validation exist.
