
import pandas as pd
from pathlib import Path

# ==========================================================
# AGRITWIN AR - MIR SOIL DATASET PREPARATION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
RESULTS_DIR = BASE_DIR / "results"

WETCHEM_FILE = DATASET_DIR / "wetchem.csv"
METADATA_FILE = DATASET_DIR / "sample_identifier.csv"
DRYCHEM_FILE = DATASET_DIR / "drychem.csv"

OUTPUT_FILE = RESULTS_DIR / "agritwin_mir_prepared.csv"

print("=" * 65)
print("AGRITWIN AR - MIR DATASET PREPARATION")
print("=" * 65)


# ==========================================================
# 1. CHECK INPUT FILES
# ==========================================================

for file_path in [WETCHEM_FILE, METADATA_FILE, DRYCHEM_FILE]:
    if not file_path.exists():
        raise FileNotFoundError(
            f"Required dataset file not found: {file_path}"
        )

print("\n[1] All three input files found.")


# ==========================================================
# 2. LOAD DATASETS
# ==========================================================

print("\n[2] Loading datasets...")

wet = pd.read_csv(WETCHEM_FILE)
metadata = pd.read_csv(METADATA_FILE)
spectra = pd.read_csv(DRYCHEM_FILE)

print("Wet chemistry shape:", wet.shape)
print("Metadata shape:", metadata.shape)
print("MIR spectral shape:", spectra.shape)


# ==========================================================
# 3. VALIDATE REQUIRED COLUMNS
# ==========================================================

required_wet = {
    "id", "pH", "EC", "OC", "N", "P", "K",
    "Zn", "Cu", "Fe", "Mn", "Sulphur", "Boron"
}

required_metadata = {
    "id", "original_id", "Year",
    "District", "Latitude", "Longitude"
}

required_spectra = {"id", "version"}

if not required_wet.issubset(wet.columns):
    raise ValueError("Required wet chemistry columns are missing.")

if not required_metadata.issubset(metadata.columns):
    raise ValueError("Required metadata columns are missing.")

if not required_spectra.issubset(spectra.columns):
    raise ValueError("Required MIR spectral columns are missing.")

spectral_columns = [
    column for column in spectra.columns
    if column not in ["id", "version"]
]

if len(spectral_columns) != 1701:
    raise ValueError(
        f"Expected 1701 spectral features, found {len(spectral_columns)}."
    )

print("\n[3] Required columns verified.")
print("Number of MIR spectral features:", len(spectral_columns))


# ==========================================================
# 4. CHECK SAMPLE ID UNIQUENESS
# ==========================================================

if wet["id"].duplicated().any():
    raise ValueError("Duplicate IDs found in wet chemistry data.")

if metadata["id"].duplicated().any():
    raise ValueError("Duplicate IDs found in metadata.")

print("\n[4] Wet chemistry and metadata IDs are unique.")


# ==========================================================
# 5. CHECK MIR VERSION RECORDS
# ==========================================================

if spectra.duplicated(["id", "version"]).any():
    raise ValueError(
        "Duplicate id-version combinations found in MIR data."
    )

version_counts = spectra.groupby("id")["version"].agg(
    lambda values: tuple(sorted(values.tolist()))
)

# Retain only samples having exactly versions 0 and 1.
valid_ids = version_counts[
    version_counts.apply(lambda versions: versions == (0, 1))
].index

print("\n[5] MIR scan verification")
print("Total unique MIR samples:", len(version_counts))
print("Samples with exactly versions 0 and 1:", len(valid_ids))
print(
    "Samples excluded from initial experiment:",
    len(version_counts) - len(valid_ids)
)


# ==========================================================
# 6. FILTER VALID MIR RECORDS
# ==========================================================

valid_spectra = spectra[
    spectra["id"].isin(valid_ids)
].copy()

# Sort scans consistently before averaging.
valid_spectra = valid_spectra.sort_values(
    ["id", "version"]
)

print("Selected spectral records:", len(valid_spectra))


# ==========================================================
# 7. AVERAGE VERSION 0 AND VERSION 1
# ==========================================================

print("\n[6] Averaging the two standard scans...")

# Each sample will have one averaged spectrum.
averaged_spectra = (
    valid_spectra
    .groupby("id", as_index=False)[spectral_columns]
    .mean()
)

print("Averaged MIR dataset shape:", averaged_spectra.shape)


# ==========================================================
# 8. MERGE WITH WET CHEMISTRY
# ==========================================================

print("\n[7] Matching laboratory soil measurements...")

combined = averaged_spectra.merge(
    wet,
    on="id",
    how="inner",
    validate="one_to_one"
)

if len(combined) != len(averaged_spectra):
    raise ValueError(
        "Some MIR samples did not match wet chemistry records."
    )

print("After wet chemistry merge:", combined.shape)


# ==========================================================
# 9. MERGE WITH GEOGRAPHICAL METADATA
# ==========================================================

print("\n[8] Matching geographical metadata...")

combined = combined.merge(
    metadata,
    on="id",
    how="inner",
    validate="one_to_one"
)

if len(combined) != len(averaged_spectra):
    raise ValueError(
        "Some MIR samples did not match metadata records."
    )

print("After metadata merge:", combined.shape)


# ==========================================================
# 10. DATA QUALITY CHECKS
# ==========================================================

print("\n[9] Final data quality checks")

if combined["id"].duplicated().any():
    raise ValueError("Duplicate sample IDs in final dataset.")

missing_values = combined.isnull().sum().sum()

print("Final sample count:", len(combined))
print("Final column count:", len(combined.columns))
print("Missing values:", missing_values)

if missing_values > 0:
    print("Warning: Missing values require investigation.")


# ==========================================================
# 11. SAVE PREPARED DATASET
# ==========================================================

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

combined.to_csv(OUTPUT_FILE, index=False)

print("\n[10] Dataset saved successfully.")
print("Output location:", OUTPUT_FILE)

print("\nFinal dataset structure:")
print(combined.head(3).iloc[:, :10].to_string(index=False))

print("\n" + "=" * 65)
print("AGRITWIN AR - DATASET PREPARATION COMPLETED")
print("=" * 65)