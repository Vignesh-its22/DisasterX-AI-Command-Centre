
import pandas as pd
import numpy as np
import joblib

from pathlib import Path

from sklearn.model_selection import train_test_split, KFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.cross_decomposition import PLSRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.svm import SVR
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error


# ==========================================================
# AGRITWIN AR - MIR SOIL ORGANIC CARBON PREDICTION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_FILE = BASE_DIR / "results" / "agritwin_mir_prepared.csv"
MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"

TARGET = "OC"
RANDOM_STATE = 42

MODEL_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================================
# 1. LOAD PREPARED DATASET
# ==========================================================

print("=" * 65)
print("AGRITWIN AR - MIR MACHINE LEARNING")
print("SOIL ORGANIC CARBON PREDICTION")
print("=" * 65)

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

df = pd.read_csv(DATA_FILE)

print("\n[1] Dataset loaded")
print("Dataset shape:", df.shape)


# ==========================================================
# 2. SELECT SPECTRAL FEATURES AND TARGET
# ==========================================================

non_spectral_columns = [
    "id",
    "pH", "EC", "OC", "N", "P", "K",
    "Zn", "Cu", "Fe", "Mn", "Sulphur", "Boron",
    "original_id", "Year", "District",
    "Latitude", "Longitude"
]

feature_columns = [
    col for col in df.columns
    if col not in non_spectral_columns
]

if len(feature_columns) != 1701:
    raise ValueError(
        f"Expected 1701 spectral features, "
        f"found {len(feature_columns)}."
    )

if TARGET not in df.columns:
    raise ValueError(f"Target column {TARGET} not found.")

X = df[feature_columns].apply(pd.to_numeric, errors="coerce")
y = pd.to_numeric(df[TARGET], errors="coerce")

if X.isnull().any().any() or y.isnull().any():
    raise ValueError("Missing or non-numeric model values detected.")

if not np.isfinite(X.to_numpy()).all():
    raise ValueError("Infinite spectral values detected.")

if not np.isfinite(y.to_numpy()).all():
    raise ValueError("Infinite target values detected.")

print("\n[2] Features and target selected")
print("Spectral input features:", X.shape[1])
print("Target variable:", TARGET)
print("Samples:", len(y))


# ==========================================================
# 3. TRAIN AND TEST SPLIT
# ==========================================================

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=RANDOM_STATE
)

print("\n[3] Training and testing split")
print("Training samples:", len(X_train))
print("Testing samples:", len(X_test))


# ==========================================================
# 4. DEFINE MACHINE LEARNING MODELS
# ==========================================================

models = {

    "PLS Regression": Pipeline([
        ("model", PLSRegression(
            n_components=10,
            scale=True
        ))
    ]),

    "Random Forest": RandomForestRegressor(
        n_estimators=200,
        max_features=0.5,
        min_samples_leaf=2,
        random_state=RANDOM_STATE,
        n_jobs=-1
    ),

    "Gradient Boosting": GradientBoostingRegressor(
        n_estimators=100,
        learning_rate=0.05,
        max_depth=2,
        random_state=RANDOM_STATE
    ),

    "Support Vector Regression": Pipeline([
        ("scaler", StandardScaler()),
        ("model", SVR(
            kernel="rbf",
            C=10,
            epsilon=0.05
        ))
    ])
}


# ==========================================================
# 5. FIVE-FOLD CROSS-VALIDATION
# ==========================================================

print("\n[4] Starting five-fold cross-validation")
print("Please wait. Some models may take several minutes.")

cv = KFold(
    n_splits=5,
    shuffle=True,
    random_state=RANDOM_STATE
)

scoring = {
    "r2": "r2",
    "mae": "neg_mean_absolute_error",
    "rmse": "neg_root_mean_squared_error"
}

results = []
trained_candidates = {}

for name, model in models.items():

    print("\nTraining:", name)

    scores = cross_validate(
        model,
        X_train,
        y_train,
        cv=cv,
        scoring=scoring,
        n_jobs=1,
        error_score="raise"
    )

    mean_r2 = scores["test_r2"].mean()
    mean_mae = -scores["test_mae"].mean()
    mean_rmse = -scores["test_rmse"].mean()

    results.append({
        "Model": name,
        "CV_R2": mean_r2,
        "CV_MAE": mean_mae,
        "CV_RMSE": mean_rmse
    })

    trained_candidates[name] = model

    print("CV R2:", round(mean_r2, 4))
    print("CV MAE:", round(mean_mae, 4))
    print("CV RMSE:", round(mean_rmse, 4))


# ==========================================================
# 6. COMPARE MODELS
# ==========================================================

results_df = pd.DataFrame(results)

results_df = results_df.sort_values(
    by="CV_RMSE",
    ascending=True
)

print("\n[5] MODEL COMPARISON")
print(results_df.to_string(index=False))

results_df.to_csv(
    RESULTS_DIR / "oc_model_comparison.csv",
    index=False
)


# ==========================================================
# 7. SELECT BEST MODEL
# ==========================================================

best_name = results_df.iloc[0]["Model"]
best_model = trained_candidates[best_name]

print("\nBest model based on cross-validation:", best_name)


# ==========================================================
# 8. TRAIN BEST MODEL
# ==========================================================

print("\n[6] Training selected model...")

best_model.fit(X_train, y_train)

y_pred = np.asarray(best_model.predict(X_test)).reshape(-1)

test_r2 = r2_score(y_test, y_pred)
test_mae = mean_absolute_error(y_test, y_pred)
test_rmse = np.sqrt(mean_squared_error(y_test, y_pred))


# ==========================================================
# 9. TEST PERFORMANCE
# ==========================================================

print("\n[7] FINAL TEST PERFORMANCE")
print("Selected model:", best_name)
print("Test R2:", round(test_r2, 4))
print("Test MAE:", round(test_mae, 4))
print("Test RMSE:", round(test_rmse, 4))


# ==========================================================
# 10. SAVE PREDICTIONS
# ==========================================================

prediction_results = pd.DataFrame({
    "Actual_OC": np.asarray(y_test),
    "Predicted_OC": y_pred,
    "Prediction_Error": np.asarray(y_test) - y_pred
})

prediction_results.to_csv(
    RESULTS_DIR / "oc_test_predictions.csv",
    index=False
)


# ==========================================================
# 11. SAVE TRAINED MODEL
# ==========================================================

model_bundle = {
    "model": best_model,
    "feature_columns": feature_columns,
    "target": TARGET,
    "model_name": best_name,
    "test_r2": test_r2,
    "test_mae": test_mae,
    "test_rmse": test_rmse
}

model_path = MODEL_DIR / "oc_best_model.joblib"

joblib.dump(model_bundle, model_path)


# ==========================================================
# 12. COMPLETION SUMMARY
# ==========================================================

print("\n" + "=" * 65)
print("AGRITWIN AR - ML TRAINING COMPLETED")
print("=" * 65)

print("Target:", TARGET)
print("Best model:", best_name)
print("Test R2:", round(test_r2, 4))
print("Test MAE:", round(test_mae, 4))
print("Test RMSE:", round(test_rmse, 4))

print("\nSaved model:", model_path)
print("Model comparison:", RESULTS_DIR / "oc_model_comparison.csv")
print("Test predictions:", RESULTS_DIR / "oc_test_predictions.csv")

print("\nAll operations completed successfully.")
print("=" * 65)