"""Read-only provenance audit of the model bundles and the forecast-rain feature. Changes nothing.

    python scripts/provenance_audit.py [--features data/processed/features.parquet]

Prints: bundle metadata and SHA-256; which rows each bundle was trained on (reconstructed from the feature
table and checked against the stored row count); how many training rows have a non-null rain_fcst_7d;
how often each LightGBM head splits on rain_fcst_7d, rain, soil, river and radar features; and whether
predictions change at all when rain_fcst_7d is filled with random values (if it has no splits, they cannot).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import pickle
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))
warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

MR = ROOT / "data" / "staging" / "model_readiness"
CUT = pd.Timestamp("2024-12-28")
WATCH = ("rain_fcst_7d", "rain_4w", "rain_4w_anom", "soil_4w", "soil_4w_anom", "river_max4w", "pflood_max4w")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    ap.add_argument("--compare-env", default=str(ROOT / "data" / "processed" / "env_weekly.csv"),
                    help="this machine's weekly rain/soil (Open-Meteo), compared with the table the +1-2 model was trained on")
    a = ap.parse_args()
    import sklearn
    print("python", sys.version.split()[0], "| scikit-learn", sklearn.__version__)
    f = pd.read_parquet(a.features)
    f["issue_start"] = pd.to_datetime(f.issue_start)
    print(f"\nfeature table {a.features}: {f.shape[0]} rows x {f.shape[1]} cols, issue weeks to {f.issue_start.max().date()}")
    nn = f[f.rain_fcst_7d.notna()] if "rain_fcst_7d" in f else f.iloc[:0]
    print(f"rain_fcst_7d non-null: {len(nn)} rows, issue weeks {sorted(nn.issue_start.dt.date.astype(str).unique())}")
    print("  (step_features in app/live/refresh.py writes the Open-Meteo 7-day forecast into the CURRENT issue week only)")

    from horizon12 import to_h12
    hh = to_h12(f)
    recon = {
        "live (leptowatch_bundle_experimental_staging.pkl)": (MR / "leptowatch_bundle_experimental_staging.pkl",
                                                               f[(f.issue_start <= CUT) & f.y35.notna()]),
        "h12 (bundle_h12.pkl)": (MR / "bundle_h12.pkl",
                                 hh[(hh.issue_start <= CUT) & hh.y35.notna() & (hh.t + 5 <= 939)]),
    }
    rows = f[f.t == f.t.max()].copy()
    rnd = rows.copy()
    rnd["rain_fcst_7d"] = np.random.default_rng(0).uniform(0, 300, len(rnd))
    for name, (p, tr) in recon.items():
        if not p.exists():
            print(f"\n{name}: missing")
            continue
        b = pickle.load(open(p, "rb"))
        meta = {k: v for k, v in b.items() if k not in ("A", "B", "stack", "cqr_Q")}
        print(f"\n== {name}\nsha256 {hashlib.sha256(p.read_bytes()).hexdigest()}\nmetadata {meta}")
        print(f"reconstructed training rows: {len(tr)} ({tr.issue_start.min().date()} to {tr.issue_start.max().date()}); "
              f"stored {meta.get('training_rows')} -> {'MATCH' if len(tr) == meta.get('training_rows') else 'DIFFERENT'}")
        print("training rows with non-null:", {c: int(tr[c].notna().sum()) for c in WATCH if c in tr})
        B = b["B"]
        print(f"Detector B: {len(B.cols_)} input columns; rain_fcst_7d in schema: {'rain_fcst_7d' in B.cols_}")
        sp = {}
        for head, bst in B.models_.items():
            names, imp = bst.feature_name(), bst.feature_importance("split")
            sp[head] = {c: int(imp[names.index(c)]) for c in WATCH if c in names}
        print("LightGBM splits per head:", sp)
        try:
            p0, p1 = B.predict(rows), B.predict(rnd)
            print(f"latest week, rain_fcst_7d -> random 0-300 mm: max change in expected cases {float((p0.mu - p1.mu).abs().max()):.6f}, "
                  f"in surge probability {float((p0.pE - p1.pE).abs().max()):.6f}")
        except Exception as e:  # noqa: BLE001
            print("prediction check failed:", e)
        st = b.get("stack")
        if st:
            rng = np.random.default_rng(1)
            pa, pb = rng.uniform(0.01, 0.99, 1000), rng.uniform(0.01, 0.99, 1000)
            from leptowatch.models.blend import _feats
            for k, m in st.items():
                if m.lr is None:
                    continue
                z = _feats(pa, pb, m.form) @ m.lr.coef_.ravel() + m.lr.intercept_[0]
                d = np.abs(1 / (1 + np.exp(-z)) - m.predict(pa, pb)).max()
                print(f"stacker {k} ({m.form}): installed scikit-learn vs plain logistic formula, max difference {d:.2e}")
        A = b["A"]
        acols = getattr(A, "cols_", None) or getattr(getattr(A, "design_", None), "cols", None)
        if acols is not None:
            print("Detector A uses rain_fcst_7d:", "rain_fcst_7d" in list(acols))
    compare_env(a.compare_env)


def compare_env(path: str) -> None:
    ref = ROOT / "data" / "staging" / "locked_test" / "env_weekly_at_freeze.csv"
    if not (Path(path).exists() and ref.exists()):
        print("\nenv comparison skipped (need", path, "and", ref, ")")
        return
    me = pd.read_csv(path, parse_dates=["week_start"])
    tr = pd.read_csv(ref, parse_dates=["week_start"])
    m = me.merge(tr, on=["rdhs", "week_start"], suffixes=("_here", "_train")).dropna(subset=["rain_mm_here", "rain_mm_train"])
    print(f"\n== inputs here vs the table the +1-2 model was trained on ({len(m)} district-weeks overlap)")
    for c in ("rain_mm", "soil_m3m3"):
        x = m[[f"{c}_here", f"{c}_train"]].dropna()
        if len(x) < 52:
            print(c, ": too little overlap")
            continue
        r = x.corr().iloc[0, 1]
        ratio = x[f"{c}_here"].mean() / x[f"{c}_train"].mean()
        ok = r >= 0.9 and 0.9 <= ratio <= 1.1
        print(f"{c}: correlation {r:.3f}, mean here / training {ratio:.3f} -> {'CONSISTENT' if ok else 'CHECK: scales differ'}")


if __name__ == "__main__":
    main()
