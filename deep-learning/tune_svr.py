
import pandas as pd
import numpy as np
import joblib

from pathlib import Path

from sklearn.model_selection import train_test_split, KFold, GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from sklearn.metrics import (
    r2_score,
    mean_absolute_error,
    mean_squared_error
)


# ==========================================================
# AGRITWIN AR - FAST SVR HYPERPARAMETER OPTIMIZATION
# Soil Organic Carbon Prediction using MIR Spectra
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_FILE = BASE_DIR / "results" / "agritwin_mir_prepared.csv"
BASELINE_FILE = BASE_DIR / "models" / "oc_best_model.joblib"

MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"

TARGET = "OC"
RANDOM_STATE = 42

MODEL_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


print("=" * 65)
print("AGRITWIN AR - FAST SVR OPTIMIZATION")
print("MIR-BASED ORGANIC CARBON PREDICTION")
print("=" * 65)


# ==========================================================
# 1. LOAD DATASET
# ==========================================================

print("\n[1] Loading prepared dataset...")

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

df = pd.read_csv(DATA_FILE)

print("Dataset shape:", df.shape)
print("Total samples:", len(df))


# ==========================================================
# 2. SELECT MIR SPECTRAL FEATURES AND TARGET
# ==========================================================

non_spectral_columns = [
    "id",
    "pH", "EC", "OC", "N", "P", "K",
    "Zn", "Cu", "Fe", "Mn", "Sulphur", "Boron",
    "original_id", "Year", "District",
    "Latitude", "Longitude"
]

feature_columns = [
    column for column in df.columns
    if column not in non_spectral_columns
]

if len(feature_columns) != 1701:
    raise ValueError(
        f"Expected 1701 spectral features, found {len(feature_columns)}"
    )

X = df[feature_columns].apply(pd.to_numeric, errors="coerce")
y = pd.to_numeric(df[TARGET], errors="coerce")

if X.isnull().any().any() or y.isnull().any():
    raise ValueError("Missing values detected.")

if not np.isfinite(X.to_numpy()).all():
    raise ValueError("Infinite spectral values detected.")

if not np.isfinite(y.to_numpy()).all():
    raise ValueError("Infinite target values detected.")

print("MIR spectral features:", len(feature_columns))
print("Target variable:", TARGET)


# ==========================================================
# 3. RECREATE BASELINE TRAIN/TEST SPLIT
# ==========================================================

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=RANDOM_STATE
)

print("\n[2] Data split completed")
print("Training samples:", len(X_train))
print("Testing samples:", len(X_test))


# ==========================================================
# 4. DEFINE SVR PIPELINE
# ==========================================================

svr_pipeline = Pipeline([
    ("scaler", StandardScaler()),
    ("svr", SVR())
])


# ==========================================================
# 5. FAST HYPERPARAMETER GRID
# ==========================================================

parameter_grid = {
    "svr__kernel": ["rbf"],
    "svr__C": [1, 10, 50],
    "svr__epsilon": [0.05, 0.1],
    "svr__gamma": ["scale"]
}

total_candidates = 6
total_fits = total_candidates * 5

print("\n[3] Optimization configuration")
print("Kernel: RBF")
print("C values: 1, 10, 50")
print("Epsilon values: 0.05, 0.1")
print("Gamma: scale")
print("Cross-validation: 5 folds")
print("Total candidates:", total_candidates)
print("Total model fits:", total_fits)


# ==========================================================
# 6. GRID SEARCH CROSS-VALIDATION
# ==========================================================

cv = KFold(
    n_splits=5,
    shuffle=True,
    random_state=RANDOM_STATE
)

grid_search = GridSearchCV(
    estimator=svr_pipeline,
    param_grid=parameter_grid,
    scoring="neg_root_mean_squared_error",
    cv=cv,
    n_jobs=1,
    verbose=2,
    refit=True,
    error_score="raise"
)

print("\n[4] Starting fast SVR optimization...")
print("Please wait for 30 model fits to complete.")

grid_search.fit(X_train, y_train)

best_model = grid_search.best_estimator_
best_cv_rmse = -grid_search.best_score_


# ==========================================================
# 7. DISPLAY OPTIMAL PARAMETERS
# ==========================================================

print("\n[5] BEST SVR PARAMETERS")

print(grid_search.best_params_)
print("Best CV RMSE:", round(best_cv_rmse, 6))


# ==========================================================
# 8. TEST OPTIMIZED MODEL
# ==========================================================

print("\n[6] Evaluating optimized model...")

optimized_predictions = np.asarray(
    best_model.predict(X_test)
).reshape(-1)

optimized_r2 = r2_score(
    y_test,
    optimized_predictions
)

optimized_mae = mean_absolute_error(
    y_test,
    optimized_predictions
)

optimized_rmse = np.sqrt(
    mean_squared_error(
        y_test,
        optimized_predictions
    )
)


# ==========================================================
# 9. EVALUATE ORIGINAL BASELINE MODEL
# ==========================================================

print("\n[7] Evaluating original baseline model...")

if not BASELINE_FILE.exists():
    raise FileNotFoundError(
        f"Baseline model not found: {BASELINE_FILE}"
    )

baseline_bundle = joblib.load(BASELINE_FILE)

baseline_model = baseline_bundle["model"]

baseline_predictions = np.asarray(
    baseline_model.predict(X_test)
).reshape(-1)

baseline_r2 = r2_score(
    y_test,
    baseline_predictions
)

baseline_mae = mean_absolute_error(
    y_test,
    baseline_predictions
)

baseline_rmse = np.sqrt(
    mean_squared_error(
        y_test,
        baseline_predictions
    )
)


# ==========================================================
# 10. MODEL COMPARISON
# ==========================================================

comparison = pd.DataFrame([
    {
        "Model": "Baseline SVR",
        "CV_RMSE": 0.155266,
        "Test_R2": baseline_r2,
        "Test_MAE": baseline_mae,
        "Test_RMSE": baseline_rmse
    },
    {
        "Model": "Optimized SVR",
        "CV_RMSE": best_cv_rmse,
        "Test_R2": optimized_r2,
        "Test_MAE": optimized_mae,
        "Test_RMSE": optimized_rmse
    }
])

print("\n[8] BASELINE VS OPTIMIZED SVR")
print(comparison.to_string(index=False))

comparison.to_csv(
    RESULTS_DIR / "oc_svr_optimization_comparison.csv",
    index=False
)


# ==========================================================
# 11. SAVE THE BEST OPTIMIZED MODEL
# ==========================================================

model_bundle = {
    "model": best_model,
    "feature_columns": feature_columns,
    "target": TARGET,
    "model_name": "Optimized Support Vector Regression",
    "best_parameters": grid_search.best_params_,
    "cv_rmse": best_cv_rmse,
    "test_r2": optimized_r2,
    "test_mae": optimized_mae,
    "test_rmse": optimized_rmse
}

model_path = MODEL_DIR / "oc_svr_tuned_model.joblib"

joblib.dump(model_bundle, model_path)


# ==========================================================
# 12. SAVE OPTIMIZED TEST PREDICTIONS
# ==========================================================

prediction_results = pd.DataFrame({
    "Actual_OC": np.asarray(y_test),
    "Predicted_OC": optimized_predictions,
    "Prediction_Error": (
        np.asarray(y_test) - optimized_predictions
    )
})

prediction_results.to_csv(
    RESULTS_DIR / "oc_svr_tuned_predictions.csv",
    index=False
)


# ==========================================================
# 13. FINAL SUMMARY
# ==========================================================

print("\n" + "=" * 65)
print("AGRITWIN AR - SVR OPTIMIZATION COMPLETED")
print("=" * 65)

print("\nBEST PARAMETERS:")
print(grid_search.best_params_)

print("\nOPTIMIZED MODEL PERFORMANCE")
print("CV RMSE:", round(best_cv_rmse, 6))
print("Test R2:", round(optimized_r2, 6))
print("Test MAE:", round(optimized_mae, 6))
print("Test RMSE:", round(optimized_rmse, 6))

print("\nSAVED FILES:")
print("Optimized model:", model_path)

print(
    "Comparison:",
    RESULTS_DIR / "oc_svr_optimization_comparison.csv"
)

print(
    "Predictions:",
    RESULTS_DIR / "oc_svr_tuned_predictions.csv"
)

print("\nOriginal baseline model remains unchanged.")
print("\nAll operations completed successfully.")

print("=" * 65)
