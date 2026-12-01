"""
=====================================================
AGRITWIN AR - AI SOIL INTELLIGENCE & RECOMMENDATION API
Intelligent Soil Fertility Mapping, AI Diagnostics & Fertilizer Engine
=====================================================
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Literal, Optional, Any
import os
import sqlite3
import csv
import io
import numpy as np
import pandas as pd

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from auth_api import AUTH_REQUIRED, SESSION_COOKIE, router as auth_router, validate_auth_configuration
from security import WindowRateLimiter, verify_session

# =====================================================
# APP INITIALIZATION
# =====================================================

APP_ENV = os.getenv("APP_ENV", "development").lower()
validate_auth_configuration()

app = FastAPI(
    title="DisasterX AI - Disaster Intelligence and Response API",
    description=(
        "Secure evidence intake, local vision inference, explainable disaster-agent orchestration "
        "and the retained AgriTwin soil diagnostics API."
    ),
    version="3.0.0",
    docs_url=None if APP_ENV == "production" else "/docs",
    redoc_url=None if APP_ENV == "production" else "/redoc",
    openapi_url=None if APP_ENV == "production" else "/openapi.json",
)

api_limiter = WindowRateLimiter(limit=300, window_seconds=60)
upload_limiter = WindowRateLimiter(limit=20, window_seconds=3600)

@app.middleware("http")
async def apply_local_security(request: Request, call_next):
    host = (request.url.hostname or "").lower()
    if APP_ENV == "production":
        configured_hosts = {item.strip().lower() for item in os.getenv("ALLOWED_HOSTS", "").split(",") if item.strip()}
        if host not in configured_hosts and not host.endswith(".run.app"):
            return JSONResponse({"detail": "Host is not configured for this service."}, status_code=403)
    elif host not in {"localhost", "127.0.0.1", "::1", "testserver"}:
        return JSONResponse({"detail": "Development mode accepts local connections only."}, status_code=403)

    origin = request.headers.get("origin")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",", 1)[0].strip().lower()
    if origin and origin != f"{scheme}://{request.headers.get('host', '')}" and origin != "null":
        return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
    if origin == "null":
        return JSONResponse({"detail": "Opaque origins are not allowed."}, status_code=403)

    content_length = request.headers.get("content-length")
    request_limit = 200 * 1024 * 1024 if request.url.path == "/api/disaster/assets" else 5 * 1024 * 1024
    if content_length and content_length.isdigit() and int(content_length) > request_limit:
        return JSONResponse({"detail": f"Request body exceeds the {request_limit // (1024 * 1024)} MB limit."}, status_code=413)

    path = request.url.path
    protected = path.startswith(("/api/", "/soil/")) or path == "/api"
    if AUTH_REQUIRED and protected and not verify_session(request.cookies.get(SESSION_COOKIE), os.environ["SESSION_SECRET"]):
        return JSONResponse({"detail": "Authentication required.", "login": "/login"}, status_code=401)
    if path.startswith("/api/"):
        address = request.client.host if request.client else "unknown"
        if not api_limiter.allow(address):
            return JSONResponse({"detail": "Request limit reached. Try again shortly."}, status_code=429)
        if path == "/api/disaster/assets" and request.method == "POST" and not upload_limiter.allow(address):
            return JSONResponse({"detail": "Evidence upload limit reached. Try again later."}, status_code=429)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if APP_ENV == "production" and scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    if path in {"/", "/disaster", "/login", "/login.html"}:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' data:; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
    return response

# =====================================================
# LOAD TRAINED MACHINE LEARNING MODEL
# =====================================================

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "oc_best_model.joblib"

ml_model_bundle = None
ml_model_loaded = False

try:
    import joblib
    if MODEL_PATH.exists():
        ml_model_bundle = joblib.load(MODEL_PATH)
        ml_model_loaded = True
        print(f"[AgriTwin AI] Successfully loaded trained ML Model from {MODEL_PATH}")
    else:
        print(f"[AgriTwin AI] Note: Model file not found at {MODEL_PATH}. Running in hybrid heuristic/ML mode.")
except Exception as e:
    print(f"[AgriTwin AI] Warning: Failed to load joblib model: {e}")


# =====================================================
# SOIL DATA MODEL (WITH RESILIENT DEFAULTS)
# =====================================================

class SoilSample(BaseModel):
    field_name: str = Field(default="Agricultural Field", max_length=100)
    sample_id: str = Field(default="ATS-001", max_length=100)
    crop: str = Field(default="Paddy (Rice)", max_length=100)
    soil_type: str = Field(default="Clay Loam", max_length=100)
    ph: float = Field(ge=0, le=14)
    nitrogen: float = Field(default=140.0, ge=0)
    phosphorus: float = Field(default=20.0, ge=0)
    potassium: float = Field(default=180.0, ge=0)
    moisture: float = Field(default=25.0, ge=0, le=100)
    organic_carbon: float = Field(default=0.75, ge=0, le=100)
    ec: float = Field(default=0.6, ge=0)
    temperature: float = Field(default=28.0)
    sample_depth: float = Field(default=15.0, gt=0)
    nitrogen_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    phosphorus_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    potassium_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    ec_unit: Literal["dS/m"] = "dS/m"


class MIRPredictionRequest(BaseModel):
    feature_names: List[str]
    feature_values: List[str]
    sample_id: Optional[str] = None


# =====================================================
# AGRONOMIC CONSTANTS & BENCHMARKS (ICAR / FAO STANDARDS)
# =====================================================

CROP_FERTILIZER_TARGETS = {
    "rice": {"N": 120, "P": 60, "K": 40, "fym": 4.0},
    "paddy": {"N": 120, "P": 60, "K": 40, "fym": 4.0},
    "wheat": {"N": 120, "P": 60, "K": 40, "fym": 3.0},
    "maize": {"N": 150, "P": 75, "K": 50, "fym": 4.0},
    "corn": {"N": 150, "P": 75, "K": 50, "fym": 4.0},
    "cotton": {"N": 120, "P": 60, "K": 60, "fym": 3.5},
    "sugarcane": {"N": 250, "P": 100, "K": 120, "fym": 5.0},
    "tomato": {"N": 100, "P": 80, "K": 60, "fym": 4.5},
    "potato": {"N": 120, "P": 100, "K": 100, "fym": 5.0},
    "groundnut": {"N": 25, "P": 50, "K": 75, "fym": 2.5},
    "banana": {"N": 200, "P": 80, "K": 250, "fym": 5.0},
    "pulses": {"N": 20, "P": 40, "K": 20, "fym": 2.0},
    "default": {"N": 100, "P": 50, "K": 50, "fym": 3.0}
}


def compute_soil_fertility(sample: SoilSample) -> Dict[str, Any]:
    score = 0.0
    deficiencies = []
    diagnostics = {}

    # 1. pH Evaluation
    ph = sample.ph
    if 6.2 <= ph <= 7.8:
        ph_score = 20.0
        ph_status = "Optimal"
        ph_desc = "Optimal soil reaction for maximum nutrient availability."
    elif 5.5 <= ph < 6.2:
        ph_score = 14.0
        ph_status = "Moderately Acidic"
        ph_desc = "Mild acidity; minor phosphate fixation may occur."
    elif 7.8 < ph <= 8.5:
        ph_score = 14.0
        ph_status = "Moderately Alkaline"
        ph_desc = "Mild alkalinity; micronutrient availability may be restricted."
    elif ph < 5.5:
        ph_score = 7.0
        ph_status = "Strongly Acidic"
        ph_desc = "Acidic stress; risk of aluminum/manganese toxicity."
        deficiencies.append("Soil pH (Excessive Acidity)")
    else:
        ph_score = 7.0
        ph_status = "Strongly Alkaline / Sodic"
        ph_desc = "Alkaline stress; phosphorus and zinc availability severely reduced."
        deficiencies.append("Soil pH (Excessive Alkalinity)")
    score += ph_score
    diagnostics["ph"] = {"score": ph_score, "status": ph_status, "description": ph_desc}

    # 2. Nitrogen Evaluation
    n_equiv = sample.nitrogen * 2.0 if sample.nitrogen_unit == "mg/kg" else sample.nitrogen
    if n_equiv >= 280:
        n_score = 20.0
        n_status = "High"
    elif n_equiv >= 140:
        n_score = 14.0
        n_status = "Moderate / Sufficient"
    else:
        n_score = 6.0
        n_status = "Deficient"
        deficiencies.append("Nitrogen (N)")
    score += n_score
    diagnostics["nitrogen"] = {"score": n_score, "status": n_status, "kg_ha_equiv": round(n_equiv, 1)}

    # 3. Phosphorus Evaluation
    p_equiv = sample.phosphorus * 2.0 if sample.phosphorus_unit == "mg/kg" else sample.phosphorus
    if p_equiv >= 25:
        p_score = 18.0
        p_status = "High"
    elif p_equiv >= 11:
        p_score = 13.0
        p_status = "Moderate"
    else:
        p_score = 5.0
        p_status = "Deficient"
        deficiencies.append("Phosphorus (P)")
    score += p_score
    diagnostics["phosphorus"] = {"score": p_score, "status": p_status, "kg_ha_equiv": round(p_equiv, 1)}

    # 4. Potassium Evaluation
    k_equiv = sample.potassium * 2.0 if sample.potassium_unit == "mg/kg" else sample.potassium
    if k_equiv >= 280:
        k_score = 17.0
        k_status = "High"
    elif k_equiv >= 120:
        k_score = 12.0
        k_status = "Moderate"
    else:
        k_score = 4.0
        k_status = "Deficient"
        deficiencies.append("Potassium (K)")
    score += k_score
    diagnostics["potassium"] = {"score": k_score, "status": k_status, "kg_ha_equiv": round(k_equiv, 1)}

    # 5. Organic Carbon (OC %)
    oc = sample.organic_carbon
    if oc >= 0.75:
        oc_score = 15.0
        oc_status = "High (Rich in Humus)"
    elif oc >= 0.50:
        oc_score = 10.0
        oc_status = "Medium"
    else:
        oc_score = 4.0
        oc_status = "Low (Depleted Organic Matter)"
        deficiencies.append("Soil Organic Carbon (OC)")
    score += oc_score
    diagnostics["organic_carbon"] = {"score": oc_score, "status": oc_status}

    # 6. Electrical Conductivity (EC)
    ec = sample.ec
    if ec < 1.0:
        ec_score = 10.0
        ec_status = "Non-Saline (Safe)"
    elif ec <= 2.0:
        ec_score = 6.0
        ec_status = "Slightly Saline (Sensitive crops affected)"
    else:
        ec_score = 2.0
        ec_status = "Saline / Injurious"
        deficiencies.append("High Salinity (Excess Electrical Conductivity)")
    score += ec_score
    diagnostics["electrical_conductivity"] = {"score": ec_score, "status": ec_status}

    total_score = round(min(100.0, score), 1)
    if total_score >= 80:
        fertility_class = "High Fertility (Grade A)"
        health_color = "#2e7d32"
        health_badge = "Excellent"
    elif total_score >= 60:
        fertility_class = "Moderate Fertility (Grade B)"
        health_color = "#f9a825"
        health_badge = "Good"
    elif total_score >= 40:
        fertility_class = "Low Fertility (Grade C)"
        health_color = "#e65100"
        health_badge = "Needs Attention"
    else:
        fertility_class = "Degraded / Poor Soil (Grade D)"
        health_color = "#c62828"
        health_badge = "Critical"

    return {
        "fertility_score": total_score,
        "fertility_class": fertility_class,
        "health_badge": health_badge,
        "health_color": health_color,
        "deficiencies": deficiencies,
        "diagnostics": diagnostics
    }


def compute_fertilizer_plan(sample: SoilSample, fertility: Dict[str, Any]) -> Dict[str, Any]:
    crop_clean = sample.crop.strip().lower()
    crop_match = "default"
    for k in CROP_FERTILIZER_TARGETS:
        if k in crop_clean:
            crop_match = k
            break
    targets = CROP_FERTILIZER_TARGETS.get(crop_match, CROP_FERTILIZER_TARGETS["default"])

    ha_to_acre = 0.4047
    target_n_acre = targets["N"] * ha_to_acre
    target_p_acre = targets["P"] * ha_to_acre
    target_k_acre = targets["K"] * ha_to_acre

    n_status = fertility["diagnostics"]["nitrogen"]["status"]
    p_status = fertility["diagnostics"]["phosphorus"]["status"]
    k_status = fertility["diagnostics"]["potassium"]["status"]

    n_factor = 1.25 if n_status == "Deficient" else (0.9 if n_status == "High" else 1.0)
    p_factor = 1.30 if p_status == "Deficient" else (0.8 if p_status == "High" else 1.0)
    k_factor = 1.25 if k_status == "Deficient" else (0.8 if k_status == "High" else 1.0)

    req_n = target_n_acre * n_factor
    req_p = target_p_acre * p_factor
    req_k = target_k_acre * k_factor

    dap_kg = req_p / 0.46
    n_from_dap = dap_kg * 0.18
    rem_n = max(0.0, req_n - n_from_dap)
    urea_kg = rem_n / 0.46
    mop_kg = req_k / 0.60

    fym_tons = targets["fym"]
    if sample.organic_carbon < 0.5:
        fym_tons += 1.5
    elif sample.organic_carbon > 0.8:
        fym_tons = max(1.5, fym_tons - 1.0)

    if sample.ph < 6.0:
        amendment = "Apply Agricultural Lime (CaCO3) @ 400 - 800 kg/acre to neutralize soil acidity."
    elif sample.ph > 8.2:
        amendment = "Apply Agricultural Gypsum (CaSO4·2H2O) @ 500 - 900 kg/acre to reduce sodicity and alkalinity."
    elif sample.ec > 2.0:
        amendment = "Apply leaching with good quality irrigation water and install field drainage tiles to wash excess salts."
    else:
        amendment = "Soil pH and salinity are in favorable range. No chemical soil conditioner needed."

    schedule = [
        f"Basal Dressing (at planting/sowing): 100% of DAP ({round(dap_kg, 1)} kg/acre) + 50% of MOP ({round(mop_kg * 0.5, 1)} kg/acre) + 25% of Urea ({round(urea_kg * 0.25, 1)} kg/acre) + Well decomposed FYM ({round(fym_tons, 1)} tons/acre).",
        f"First Top Dressing (Vegetative Stage, 25-35 days): 50% of Urea ({round(urea_kg * 0.5, 1)} kg/acre).",
        f"Second Top Dressing (Flowering/Panicle Stage): Remaining 25% Urea ({round(urea_kg * 0.25, 1)} kg/acre) + Remaining 50% MOP ({round(mop_kg * 0.5, 1)} kg/acre)."
    ]

    return {
        "urea_kg_per_acre": round(urea_kg, 1),
        "dap_kg_per_acre": round(dap_kg, 1),
        "mop_kg_per_acre": round(mop_kg, 1),
        "fym_tons_per_acre": round(fym_tons, 1),
        "soil_amendment": amendment,
        "application_schedule": schedule
    }


def find_suitable_crops(ph: float, fertility_score: float, moisture: float) -> List[str]:
    crops = []
    if 5.5 <= ph <= 7.2 and moisture >= 25:
        crops.append("Paddy / Rice")
    if 6.0 <= ph <= 7.5:
        crops.append("Wheat")
        crops.append("Maize (Corn)")
    if 6.0 <= ph <= 8.2:
        crops.append("Cotton")
        crops.append("Millets / Sorghum")
    if 6.2 <= ph <= 7.8 and fertility_score >= 50:
        crops.append("Sugarcane")
        crops.append("Tomato / Chilli")
    if 5.8 <= ph <= 7.0:
        crops.append("Groundnut / Peanuts")
    if ph < 5.8:
        crops.append("Tea / Coffee")
        crops.append("Potato")
    if not crops:
        crops = ["Hardy Millets", "Pulses / Legumes", "Cover Crops"]
    return crops[:5]


@app.get("/api")
def home():
    return {
        "project": "AgriTwin AR",
        "module": "AI Soil Intelligence & Recommendation Engine",
        "status": "Running",
        "version": "2.0.0",
        "ml_model_loaded": ml_model_loaded,
        "message": "Welcome to AgriTwin AR AI Service"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "DisasterX AI API",
        "version": "3.0.0",
        "ml_model_status": "ready" if ml_model_loaded else "standby",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/soil/analyze")
def analyze_soil(sample: SoilSample):
    fertility = compute_soil_fertility(sample)
    fertilizer_plan = compute_fertilizer_plan(sample, fertility)
    suitable_crops = find_suitable_crops(sample.ph, fertility["fertility_score"], sample.moisture)

    soil_summary = {
        "pH": {"value": sample.ph, "status": fertility["diagnostics"]["ph"]["status"]},
        "nitrogen": {"value": sample.nitrogen, "unit": sample.nitrogen_unit, "status": fertility["diagnostics"]["nitrogen"]["status"]},
        "phosphorus": {"value": sample.phosphorus, "unit": sample.phosphorus_unit, "status": fertility["diagnostics"]["phosphorus"]["status"]},
        "potassium": {"value": sample.potassium, "unit": sample.potassium_unit, "status": fertility["diagnostics"]["potassium"]["status"]},
        "organic_carbon": {"value": sample.organic_carbon, "unit": "%", "status": fertility["diagnostics"]["organic_carbon"]["status"]},
        "moisture": {"value": sample.moisture, "unit": "%"},
        "electrical_conductivity": {"value": sample.ec, "unit": sample.ec_unit, "status": fertility["diagnostics"]["electrical_conductivity"]["status"]},
        "temperature": {"value": sample.temperature, "unit": "°C"},
        "sample_depth": {"value": sample.sample_depth, "unit": "cm"}
    }

    return {
        "success": True,
        "project": "AgriTwin AR",
        "analysis_type": "Soil diagnostics and nutrient recommendations",
        "analysis_method": "Rule-based soil diagnostics",
        "sample_information": {
            "sample_id": sample.sample_id,
            "field_name": sample.field_name,
            "crop": sample.crop,
            "soil_type": sample.soil_type
        },
        "soil_analysis": soil_summary,
        "fertility_index": {
            "score": fertility["fertility_score"],
            "classification": fertility["fertility_class"],
            "badge": fertility["health_badge"],
            "color": fertility["health_color"]
        },
        "nutrient_deficiency_assessment": {
            "has_deficiencies": len(fertility["deficiencies"]) > 0,
            "deficiencies": fertility["deficiencies"] if fertility["deficiencies"] else ["No acute nutrient deficiency detected."]
        },
        "fertilizer_recommendation": fertilizer_plan,
        "suitable_crops": suitable_crops,
        "ml_insights": None,
        "model_prediction": False,
        "message": f"Soil analysis completed. Fertility Score: {fertility['fertility_score']}/100 ({fertility['fertility_class']}).",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/soil/predict")
def prediction_status():
    metrics = {}
    if ml_model_loaded and isinstance(ml_model_bundle, dict):
        metrics = {
            "model_name": ml_model_bundle.get("model_name"),
            "test_r2": float(ml_model_bundle["test_r2"]) if ml_model_bundle.get("test_r2") is not None else None,
            "test_mae": float(ml_model_bundle["test_mae"]) if ml_model_bundle.get("test_mae") is not None else None,
            "test_rmse": float(ml_model_bundle["test_rmse"]) if ml_model_bundle.get("test_rmse") is not None else None,
            "input_feature_count": len(ml_model_bundle.get("feature_columns", []))
        }
    return {
        "success": True,
        "status": "ready" if ml_model_loaded else "standby",
        "model": metrics.get("model_name", "MIR spectroscopy organic-carbon model"),
        "target": "Soil organic carbon (%)",
        "test_metrics": metrics,
        "message": "The trained model predicts organic carbon from MIR spectral features. It is not used by the lab-value diagnostic endpoint."
    }


@app.get("/soil/predict/template.csv")
def mir_spectrum_template():
    if not ml_model_loaded or not isinstance(ml_model_bundle, dict):
        raise HTTPException(status_code=503, detail="The MIR model feature template is unavailable.")
    feature_columns = ml_model_bundle.get("feature_columns") or []
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(feature_columns)
    writer.writerow([""] * len(feature_columns))
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=agritwin-mir-spectrum-template.csv"}
    )


@app.post("/soil/predict/organic-carbon")
def predict_organic_carbon(request: MIRPredictionRequest):
    if not ml_model_loaded or not isinstance(ml_model_bundle, dict):
        raise HTTPException(status_code=503, detail="The MIR organic-carbon model is not available on this server.")

    feature_columns = ml_model_bundle.get("feature_columns") or []
    model = ml_model_bundle.get("model")
    if not model or not feature_columns:
        raise HTTPException(status_code=503, detail="The loaded model bundle is incomplete.")
    if len(request.feature_names) != len(request.feature_values):
        raise HTTPException(status_code=422, detail="The spectrum header and value counts do not match.")

    supplied = dict(zip(request.feature_names, request.feature_values))
    missing = [name for name in feature_columns if name not in supplied]
    if missing:
        raise HTTPException(status_code=422, detail=f"Spectrum is missing {len(missing)} model features; first missing: {missing[:5]}.")
    try:
        spectral_values = {name: float(supplied[name]) for name in feature_columns}
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail="Every MIR wavelength value must be numeric.") from error
    if not np.isfinite(np.asarray(list(spectral_values.values()), dtype=float)).all():
        raise HTTPException(status_code=422, detail="Spectrum values must all be finite numbers.")

    spectral_frame = pd.DataFrame(
        [spectral_values],
        columns=feature_columns
    )
    try:
        prediction = float(np.asarray(model.predict(spectral_frame)).reshape(-1)[0])
    except Exception as error:
        raise HTTPException(status_code=422, detail=f"The uploaded spectrum could not be processed: {error}") from error

    return {
        "success": True,
        "sample_id": request.sample_id,
        "predicted_organic_carbon_percent": round(prediction, 4),
        "model_name": ml_model_bundle.get("model_name", "MIR regression model"),
        "input_feature_count": len(feature_columns),
        "test_metrics": {
            "r2": float(ml_model_bundle["test_r2"]) if ml_model_bundle.get("test_r2") is not None else None,
            "mae": float(ml_model_bundle["test_mae"]) if ml_model_bundle.get("test_mae") is not None else None,
            "rmse": float(ml_model_bundle["test_rmse"]) if ml_model_bundle.get("test_rmse") is not None else None
        },
        "message": "Predicted from MIR spectral features using the saved organic-carbon model."
    }


# =====================================================
# SQLITE DATABASE PERSISTENCE MODULE
# =====================================================

DB_DIR = BASE_DIR.parent / "database"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.getenv("DATABASE_PATH", DB_DIR / "agritwin.db")).expanduser().resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS fields (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        village TEXT,
        area REAL DEFAULT 1.0,
        soil_type TEXT,
        crop TEXT,
        latitude TEXT,
        longitude TEXT,
        created_at TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS soil_samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sample_id TEXT NOT NULL,
        field_id INTEGER,
        field_name TEXT,
        date TEXT,
        depth REAL DEFAULT 15.0,
        source TEXT,
        ph REAL,
        nitrogen REAL,
        nitrogen_unit TEXT DEFAULT 'mg/kg',
        phosphorus REAL,
        phosphorus_unit TEXT DEFAULT 'mg/kg',
        potassium REAL,
        potassium_unit TEXT DEFAULT 'mg/kg',
        moisture REAL,
        organic_carbon REAL,
        ec REAL,
        temperature REAL,
        fertility_score REAL,
        fertility_class TEXT,
        created_at TEXT
    );
    """)

    cursor.execute("SELECT COUNT(*) FROM fields")
    if cursor.fetchone()[0] == 0:
        now_str = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
        INSERT INTO fields (id, name, village, area, soil_type, crop, latitude, longitude, created_at)
        VALUES (1, 'North Agro Plot A', 'Thanjavur Delta', 2.5, 'Alluvial Loam', 'Paddy (Rice)', '11.4001', '79.6901', ?)
        """, (now_str,))
        cursor.execute("""
        INSERT INTO fields (id, name, village, area, soil_type, crop, latitude, longitude, created_at)
        VALUES (2, 'South Farm B', 'Cauvery Basin', 1.8, 'Clay Loam', 'Sugarcane', '11.4085', '79.6955', ?)
        """, (now_str,))

    cursor.execute("SELECT COUNT(*) FROM soil_samples")
    if cursor.fetchone()[0] == 0:
        now_str = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
        INSERT INTO soil_samples (
            id, sample_id, field_id, field_name, date, depth, source,
            ph, nitrogen, nitrogen_unit, phosphorus, phosphorus_unit, potassium, potassium_unit,
            moisture, organic_carbon, ec, temperature, fertility_score, fertility_class, created_at
        ) VALUES (
            101, 'ATS-101', 1, 'North Agro Plot A', '2026-11-30', 15.0, 'Laboratory Report',
            6.8, 180.0, 'mg/kg', 24.0, 'mg/kg', 210.0, 'mg/kg',
            32.0, 0.76, 0.65, 27.0, 89.0, 'High Fertility (Grade A)', ?
        )""", (now_str,))
        cursor.execute("""
        INSERT INTO soil_samples (
            id, sample_id, field_id, field_name, date, depth, source,
            ph, nitrogen, nitrogen_unit, phosphorus, phosphorus_unit, potassium, potassium_unit,
            moisture, organic_carbon, ec, temperature, fertility_score, fertility_class, created_at
        ) VALUES (
            102, 'ATS-102', 2, 'South Farm B', '2026-11-30', 20.0, 'Demonstration Data',
            7.2, 155.0, 'mg/kg', 19.0, 'mg/kg', 195.0, 'mg/kg',
            28.0, 0.68, 0.72, 28.0, 78.0, 'Moderate Fertility (Grade B)', ?
        )""", (now_str,))

    conn.commit()
    conn.close()
    print(f"[AgriTwin DB] SQLite Database initialized at {DB_PATH}")

init_db()


class FieldCreate(BaseModel):
    id: Optional[int] = None
    name: str
    village: Optional[str] = "Farm Zone"
    area: float = Field(default=1.0, gt=0)
    soil_type: Optional[str] = "Loam"
    crop: Optional[str] = "Paddy"
    latitude: Optional[float] = Field(default=11.4001, ge=-90, le=90)
    longitude: Optional[float] = Field(default=79.6901, ge=-180, le=180)


class SampleCreate(BaseModel):
    id: Optional[int] = None
    sample_id: Optional[str] = None
    field_id: int
    field_name: Optional[str] = "Registered Field"
    date: Optional[str] = None
    depth: float = Field(default=15.0, gt=0)
    source: Optional[str] = "Laboratory Report"
    ph: float = Field(ge=0, le=14)
    nitrogen: float = Field(default=140.0, ge=0)
    nitrogen_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    phosphorus: float = Field(default=20.0, ge=0)
    phosphorus_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    potassium: float = Field(default=180.0, ge=0)
    potassium_unit: Literal["mg/kg", "kg/ha"] = "mg/kg"
    moisture: float = Field(default=25.0, ge=0, le=100)
    organic_carbon: float = Field(default=0.75, ge=0, le=100)
    ec: float = Field(default=0.6, ge=0)
    temperature: float = 28.0


@app.get("/api/fields")
def get_fields():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM fields ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "village": r["village"],
            "area": r["area"],
            "soilType": r["soil_type"],
            "crop": r["crop"],
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "createdAt": r["created_at"]
        }
        for r in rows
    ]


@app.post("/api/fields")
def save_field(item: FieldCreate):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now(timezone.utc).isoformat()

    if item.id:
        cursor.execute("SELECT id FROM fields WHERE id = ?", (item.id,))
        if cursor.fetchone() is None:
            conn.close()
            raise HTTPException(status_code=404, detail="Field not found.")
        cursor.execute("""
        UPDATE fields SET name=?, village=?, area=?, soil_type=?, crop=?, latitude=?, longitude=?
        WHERE id=?
        """, (item.name, item.village, item.area, item.soil_type, item.crop, item.latitude, item.longitude, item.id))
        field_id = item.id
    else:
        cursor.execute("""
        INSERT INTO fields (name, village, area, soil_type, crop, latitude, longitude, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (item.name, item.village, item.area, item.soil_type, item.crop, item.latitude, item.longitude, now_str))
        field_id = cursor.lastrowid

    conn.commit()
    conn.close()
    return {"success": True, "id": field_id, "message": "Field saved to database."}


@app.delete("/api/fields/{field_id}")
def delete_field(field_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM fields WHERE id = ?", (field_id,))
    cursor.execute("DELETE FROM soil_samples WHERE field_id = ?", (field_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": f"Field #{field_id} and associated samples deleted."}


@app.get("/api/samples")
def get_samples():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM soil_samples ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "sampleId": r["sample_id"],
            "fieldId": r["field_id"],
            "fieldName": r["field_name"],
            "date": r["date"],
            "depth": r["depth"],
            "source": r["source"],
            "ph": r["ph"],
            "nitrogen": r["nitrogen"],
            "nitrogenUnit": r["nitrogen_unit"],
            "phosphorus": r["phosphorus"],
            "phosphorusUnit": r["phosphorus_unit"],
            "potassium": r["potassium"],
            "potassiumUnit": r["potassium_unit"],
            "moisture": r["moisture"],
            "organicCarbon": r["organic_carbon"],
            "ec": r["ec"],
            "temperature": r["temperature"],
            "fertilityScore": r["fertility_score"],
            "fertilityClass": r["fertility_class"]
        }
        for r in rows
    ]


@app.post("/api/samples")
def save_sample(item: SampleCreate):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now(timezone.utc).isoformat()
    s_id = item.sample_id or f"ATS-{int(datetime.now().timestamp())}"

    cursor.execute("SELECT id FROM fields WHERE id = ?", (item.field_id,))
    if cursor.fetchone() is None:
        conn.close()
        raise HTTPException(status_code=404, detail="The selected field does not exist.")

    cursor.execute("SELECT id FROM soil_samples WHERE sample_id = ?", (s_id,))
    existing_sample = cursor.fetchone()
    if existing_sample is not None:
        conn.close()
        return {"success": True, "id": existing_sample["id"], "sample_id": s_id, "duplicate": True}

    calc_sample = SoilSample(
        field_name=item.field_name or "Field",
        sample_id=s_id,
        ph=item.ph,
        nitrogen=item.nitrogen,
        nitrogen_unit=item.nitrogen_unit,
        phosphorus=item.phosphorus,
        phosphorus_unit=item.phosphorus_unit,
        potassium=item.potassium,
        potassium_unit=item.potassium_unit,
        moisture=item.moisture,
        organic_carbon=item.organic_carbon,
        ec=item.ec,
        temperature=item.temperature,
        sample_depth=item.depth
    )
    fert = compute_soil_fertility(calc_sample)

    cursor.execute("""
    INSERT INTO soil_samples (
        sample_id, field_id, field_name, date, depth, source,
        ph, nitrogen, nitrogen_unit, phosphorus, phosphorus_unit, potassium, potassium_unit,
        moisture, organic_carbon, ec, temperature, fertility_score, fertility_class, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        s_id, item.field_id, item.field_name, item.date or now_str[:10], item.depth, item.source,
        item.ph, item.nitrogen, item.nitrogen_unit, item.phosphorus, item.phosphorus_unit, item.potassium, item.potassium_unit,
        item.moisture, item.organic_carbon, item.ec, item.temperature, fert["fertility_score"], fert["fertility_class"], now_str
    ))
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"success": True, "id": new_id, "sample_id": s_id, "fertility": fert}


@app.delete("/api/samples/{sample_id}")
def delete_sample(sample_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM soil_samples WHERE id = ?", (sample_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": f"Sample #{sample_id} deleted."}


FRONTEND_DIR = BASE_DIR.parent / "frontend"
from disaster_response import router as disaster_router
from media_api import router as media_router
from planning_api import router as planning_router
app.include_router(disaster_router)
app.include_router(media_router)
app.include_router(planning_router)
app.include_router(auth_router)
from media_store import init_media_store
init_media_store()

@app.get("/", include_in_schema=False)
def disaster_dashboard():
    return FileResponse(FRONTEND_DIR / "disaster.html")

@app.get("/disaster", include_in_schema=False)
def disaster_dashboard_alias():
    return FileResponse(FRONTEND_DIR / "disaster.html")

@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse(FRONTEND_DIR / "login.html")

if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0" if APP_ENV == "production" else "127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        reload=False
    )
