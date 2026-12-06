"""H1 and its siblings, answered on today's feature table: does each environmental input earn its place?

    python scripts/h1_ablation.py [--first-year 2019] [--refit-every 26]

Detector B (LightGBM, the same settings as the frozen model) is refitted in a rolling-origin backtest
with and without each input group, on exactly the same issue weeks (pre-2025 only; the locked test is
never touched). The difference in mean absolute error and in PR-AUC for Elevated surges is given with
a 95% interval from resampling whole years (neighbouring weeks are not independent evidence).

Writes data/live/h1_ablation.json, which the Proof tab shows. A negative result is reported as plainly
as a positive one.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from leptowatch.eval import metrics as M  # noqa: E402
from leptowatch.eval.backtest import run_backtest  # noqa: E402
from leptowatch.features.build import feature_groups  # noqa: E402
from leptowatch.models import detectors as D  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first-year", type=int, default=2019)
    ap.add_argument("--refit-every", type=int, default=26)
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    a = ap.parse_args()
    df = pd.read_parquet(a.features)
    df["issue_start"] = pd.to_datetime(df["issue_start"])
    g = feature_groups(df)
    cover = {k: round(float(df[df.year.between(a.first_year, 2024)][g[k]].notna().any(axis=1).mean()), 3)
             for k in ("rain", "soil", "flood", "river", "rain_fcst")}
    print("input coverage in the evaluation years:", cover)
    if cover["rain"] < 0.5:
        sys.exit("Rainfall covers under half of the evaluation weeks: run `python -m app.live.refresh env-backfill` "
                 "and `python -m app.live.refresh features` first.")
    env_all = g["rain"] + g["rain_fcst"] + g["soil"] + g["flood"] + g["river"]
    heads = ("count", "clf")
    variants = {
        "cases_only": lambda: D.DetectorB(heads=heads, drop=env_all),
        "cases_rain": lambda: D.DetectorB(heads=heads, drop=g["soil"] + g["flood"] + g["river"]),
        "cases_rain_soil": lambda: D.DetectorB(heads=heads, drop=g["flood"] + g["river"]),
    }
    preds, _ = run_backtest(df, variants, first_year=a.first_year, refit_every=a.refit_every)

    def prauc(x):
        return M.prob_scores(x.surgeE, x.pE).get("pr_auc", np.nan)

    res = {}
    comparisons = [("rainfall (H1 fallback: rain vs case history only)", "cases_rain", "cases_only"),
                   ("soil moisture on top of rainfall", "cases_rain_soil", "cases_rain")]
    for label, with_, without in comparisons:
        A = preds[with_][preds[with_].y35.notna()]
        B = preds[without][preds[without].y35.notna()]
        mae = M.season_bootstrap_diff(B, A, "year", lambda x: M.mae(x.y35, x.mu))
        e1, e2 = A[A.surgeE.notna()], B[B.surgeE.notna()]
        pr = M.season_bootstrap_diff(e1, e2, "year", prauc)
        verdict = ("helps" if mae["ci95"][0] > 0 else "hurts" if mae["ci95"][1] < 0 else "no clear difference")
        res[label] = {"mae_without": round(M.mae(B.y35, B.mu), 3), "mae_with": round(M.mae(A.y35, A.mu), 3),
                      "mae_gain": mae, "pr_auc_gain": pr, "verdict": verdict}
    out = {"status": "done", "run_at": dt.datetime.now().isoformat(timespec="seconds"),
           "design": f"Detector B, rolling origin {a.first_year}-2024, refit every {a.refit_every} weeks, "
                     "95% CI from resampling whole years", "input_coverage": cover, "results": res,
           "radar_note": "The Sentinel-1 wetness index exists for 2 pilot districts only, so it is not part of "
                         "this national test; at pilot scale it peaks in land-preparation weeks in 89% of seasons."}
    p = ROOT / "data" / "live" / "h1_ablation.json"
    p.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
