"""Read-only inspection of the LeptoWatch processed feature matrix.

Run from any working directory with:
    python inspect_features.py

The script expects the repository layout: data/processed/features.parquet.
It never modifies the feature matrix or any model artifacts.
"""

from pathlib import Path
import sys

import pandas as pd

REPOSITORY_ROOT = Path(__file__).resolve().parent
FEATURE_FILE = REPOSITORY_ROOT / "data" / "processed" / "features.parquet"


def main() -> int:
    print(f"Feature file: {FEATURE_FILE}")
    if not FEATURE_FILE.is_file():
        print("Feature matrix not found. Check that this script is in the repository root.")
        return 1

    try:
        df = pd.read_parquet(FEATURE_FILE)
    except Exception as exc:  # Surface useful diagnostics without changing any files.
        print(f"Unable to read Parquet file: {exc}")
        return 2

    print(f"Rows: {len(df):,}")
    print(f"Columns: {len(df.columns):,}")
    print("First 20 columns:", df.columns[:20].tolist())

    soil_cols = [str(col) for col in df.columns if "swvl" in str(col).lower()]
    print(f"Soil-moisture columns: {len(soil_cols)}")
    print("Soil-moisture column sample:", soil_cols[:10])

    key_cols = [col for col in ("t", "rdhs") if col in df.columns]
    if len(key_cols) != 2:
        missing = [col for col in ("t", "rdhs") if col not in df.columns]
        print(f"Warning: expected key column(s) missing: {missing}")

    if soil_cols:
        display_cols = key_cols + soil_cols[:2]
        print("Sample rows:")
        print(df.loc[:, display_cols].head().to_string(index=False))
    else:
        print("No columns containing 'swvl' were found.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
