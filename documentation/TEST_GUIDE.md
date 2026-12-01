# DisasterX local test guide

All bundled sample evidence is synthetic. It is for interface and workflow testing only; its coordinates, facilities, roads, people, and conditions are not verified and must not guide real emergency operations.

## 1. Start the local application

1. In Windows Explorer, open the separate `DisasterX-AI` folder and double-click `run_agritwin.bat`.
2. Keep the launcher window open. Open the URL it prints, normally `http://127.0.0.1:8000`.
3. Check `http://127.0.0.1:8000/health`; the API should report `healthy` and `DisasterX AI API`.
4. The dashboard's Evidence Intake badge reports model readiness. In this checkout it should say `MODEL NOT CONFIGURED`. That is a real readiness status, not an upload failure.

## 2. Test evidence upload and honest model status

1. In **Secure Evidence Intake**, choose **UAV image · JPG/PNG**.
2. Select `documentation/samples/synthetic-flood-uav-training.png`.
3. Leave **Optional UAV camera and GNSS metadata** empty. The fixture has no real camera calibration or GPS metadata.
4. Select **Upload securely** and wait for the status. The expected current result is `NEEDS MODEL`, with `MODEL_NOT_CONFIGURED` and a message that inference was not performed.
5. Confirm the image appears in the Evidence queue. Use **Preview** to inspect it. The dashboard should say `RECEIVED`, not `ANALYZED`.

This confirms file validation, private storage, queue status and model-readiness reporting. It does not test object detection. No detections, damage labels, georeferenced positions or annotated output should appear without a compatible local model.

## 3. Test GIS import and the six-agent workflow

1. In Evidence Intake, choose **GIS layer · GeoJSON**.
2. Upload `documentation/samples/synthetic-response-context.geojson`.
3. Confirm it becomes `IMPORTED`. Select **Show on map** to view its clearly labeled illustrative features.
4. In **Assessment parameters**, select the imported layer under **Optional GIS context**. Set teams/vehicles as desired; the defaults are fine.
5. Click **Run multi-agent assessment**.
6. Confirm the six agent cards complete: image intelligence, damage assessment, geospatial intelligence, risk prioritisation, emergency response and report generation.
7. Inspect the numbered observations, priorities, explanatory actions and map. The page must continue to identify this as synthetic training data.
8. Click the GeoJSON and CSV export buttons and open the downloaded files. They should contain the generated synthetic assessment records.

The response recommendations are decision support. The sample GIS layer has no verified facilities or road accessibility.

## 4. Check input validation

- Try uploading the PNG while **GIS layer · GeoJSON** is selected. The API should reject the mismatched format and show a useful error.
- Try an unsupported file extension. It should be rejected rather than stored as evidence.
- Refresh the page and use **Refresh** in Evidence Intake to confirm stored assets persist locally.
- Delete disposable sample uploads from the Evidence queue when finished.

## 5. What requires an actual detector

For real local image/video inference, install the optional packages from `deep-learning/requirements-disaster.txt`, then provide a trusted task-appropriate ONNX detector at `deep-learning/models/disaster/uav_detector.onnx` or set `DISASTER_MODEL_PATH`. Do not use arbitrary model weights: verify the model's class labels, suitability and license first. Restart the API and confirm `/api/disaster/model-status` reports `available: true` before testing detections. A compatible model is not included in this repository.

Only when inference completes should an uploaded image/video show a completed analysis and offer annotated media plus JSON, CSV and GeoJSON outputs. Add truthful UAV pose metadata to test approximate georeferencing; compare it with independent ground-control points to measure error. The sample image and GIS layer cannot validate positional accuracy.

## 6. Local checks

From PowerShell in the project folder:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/disaster/model-status
```

To run the existing automated suite:

```powershell
.\deep-learning\venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

See the repository README for the current Windows sandbox note about the async upload integration test.
