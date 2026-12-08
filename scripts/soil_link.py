"""Soil moisture and leptospirosis: does field wetness add anything beyond rainfall and case history?

    python scripts/soil_link.py [--features data/processed/features.parquet] [--first-year 2013]

Why this exists: the frozen live model was trained when soil moisture was missing (all NaN), so it could
never learn from it. This script gives soil a fair chance on a full history:
  1. Detector B, rolling origin (refit every 26 weeks), pre-2025 only, four variants on identical weeks:
       cases + rain                     (the reference)
       + topsoil moisture 0-7 cm        (lags, 4-week mean, anomaly)
       + root-zone moisture 7-28 cm     (only if soil2_* columns are present)
       + field-saturation signals       (soil anomaly in SD units, weeks of saturated soil in the last 8,
                                         saturation x cultivation window, rain falling on wet soil)
     Gains in error and in PR-AUC with 95% intervals from resampling whole years.
  2. A descriptive check on the reference forecasts: in weeks with saturated (or dry) soil, were surges
     more (or less) common, and did the forecast already rise, or was it systematically too low?

Every soil value used for an issue week is from the week before it or earlier (the as-of rule), and the
saturation scale uses earlier weeks only. Writes data/staging/model_experiments/soil_link.json. A negative
result is written as plainly as a positive one.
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

OUT = ROOT / "data" / "staging" / "model_experiments" / "soil_link.json"
SAT_Z = 1.0


def add_saturation(df: pd.DataFrame) -> pd.DataFrame:
    """Field-saturation signals from soil and rain known by t-1; scales from earlier weeks only."""
    df = df.drop(columns=[c for c in df.columns if c.startswith("soilx")]).sort_values(["rdhs", "t"]).reset_index(drop=True)
    g = df.groupby("rdhs")
    sd = g.soil_4w_anom.transform(lambda s: s.expanding(min_periods=104).std().shift(1))
    df["soilx_sat_z"] = df.soil_4w_anom / sd
    clim4 = df.soil_4w - df.soil_4w_anom
    wet = sum(((df[f"soil_l{k}"] - clim4) > 0.5 * sd).astype(float) for k in range(8))
    df["soilx_wet_weeks8"] = wet.where(sd.notna())
    df["soilx_sat_cult"] = df.soilx_sat_z * df.cultivation_window
    rsd = g.rain_4w_anom.transform(lambda s: s.expanding(min_periods=104).std().shift(1))
    df["soilx_rain_on_wet"] = (df.rain_4w_anom / rsd) * df.soilx_sat_z.clip(lower=0)
    return df


def descriptive(ref: pd.DataFrame, df: pd.DataFrame, rng) -> dict:
    x = ref.merge(df[["t", "rdhs", "soilx_sat_z", "cultivation_window"]], on=["t", "rdhs"])
    x = x[x.y35.notna() & x.soilx_sat_z.notna()].copy()
    x["res"] = np.log1p(x.y35) - np.log1p(x.mu)
    yrs = x.year.unique()
    groups = {"saturated": x.soilx_sat_z >= SAT_Z,
              "saturated_in_cultivation_window": (x.soilx_sat_z >= SAT_Z) & (x.cultivation_window == 1),
              "dry": x.soilx_sat_z <= -SAT_Z}
    out = {"n": int(len(x))}
    for name, m in groups.items():
        bs = []
        for _ in range(1000):
            s = rng.choice(yrs, len(yrs))
            xx = pd.concat([x[x.year == y].assign(_m=m[x.year == y].values) for y in s])
            bs.append(xx[xx._m].res.mean() - xx[~xx._m].res.mean())
        e = x[x.surgeE.notna()]
        me = m[x.surgeE.notna()]
        out[name] = {"weeks": int(m.sum()), "share": round(float(m.mean()), 3),
                     "surge_rate": round(float(e[me].surgeE.mean()), 3), "surge_rate_other": round(float(e[~me].surgeE.mean()), 3),
                     "mean_forecast_chance": round(float(x[m].pE.mean()), 3), "mean_forecast_chance_other": round(float(x[~m].pE.mean()), 3),
                     "forecast_bias_log": round(float(x[m].res.mean() - x[~m].res.mean()), 3),
                     "forecast_bias_log_ci95": [round(float(v), 3) for v in np.percentile(bs, [2.5, 97.5])]}
    out["by_district_corr_soil_vs_forecast_miss"] = {k: round(float(v), 3) for k, v in
                                                      x.groupby("rdhs").apply(lambda g: np.corrcoef(g.soilx_sat_z, g.res)[0, 1]).sort_values().items()}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    ap.add_argument("--first-year", type=int, default=2013)
    ap.add_argument("--refit-every", type=int, default=26)
    ap.add_argument("--source", default="Open-Meteo ERA5 / ERA5-Land (refresh env-backfill)")
    a = ap.parse_args()
    df = pd.read_parquet(a.features)
    df["issue_start"] = pd.to_datetime(df["issue_start"])
    ev = df[df.year.between(a.first_year, 2024)]
    cover = {"rain": round(float(ev.rain_4w.notna().mean()), 3), "soil": round(float(ev.soil_4w.notna().mean()), 3)}
    print("coverage in the evaluation years:", cover)
    if cover["soil"] < 0.8 or cover["rain"] < 0.8:
        sys.exit("Soil or rain covers under 80% of the evaluation weeks. Run\n"
                 "  python -m app.live.refresh env-backfill --since 2007-01-01\n"
                 "  python -m app.live.refresh features\n(from apps/api), or pass --first-year 2017.")
    df = add_saturation(df)
    G = feature_groups(df)
    soil1 = [c for c in df.columns if c.startswith("soil_")]
    soil2 = [c for c in df.columns if c.startswith("soil2")]
    soilx = [c for c in df.columns if c.startswith("soilx")]
    other = G["flood"] + G["river"]
    heads = ("count", "clf")
    variants = {
        "cases_rain": lambda: D.DetectorB(heads=heads, drop=soil1 + soil2 + soilx + other),
        "plus_topsoil_0_7cm": lambda: D.DetectorB(heads=heads, drop=soil2 + soilx + other),
        "plus_field_saturation": lambda: D.DetectorB(heads=heads, drop=soil1 + soil2 + other),
    }
    if soil2:
        variants["plus_rootzone_7_28cm"] = lambda: D.DetectorB(heads=heads, drop=soil1 + soilx + other)
    preds, _ = run_backtest(df, variants, first_year=a.first_year, refit_every=a.refit_every)

    def prauc(x):
        return M.prob_scores(x.surgeE, x.pE).get("pr_auc", np.nan)

    ref = preds["cases_rain"][preds["cases_rain"].y35.notna()]
    res = {}
    for k in [v for v in variants if v != "cases_rain"]:
        A = preds[k][preds[k].y35.notna()]
        mae = M.season_bootstrap_diff(ref, A, "year", lambda x: M.mae(x.y35, x.mu))
        pr = M.season_bootstrap_diff(A[A.surgeE.notna()], ref[ref.surgeE.notna()], "year", prauc)
        x = A.merge(ref[["t", "rdhs", "mu"]], on=["t", "rdhs"], suffixes=("", "_ref"))
        yrs = x.groupby("year").apply(lambda g: (g.mu_ref - g.y35).abs().mean() - (g.mu - g.y35).abs().mean())
        verdict = "helps" if mae["ci95"][0] > 0 else "hurts" if mae["ci95"][1] < 0 else "no clear difference"
        res[k] = {"mae_without": round(M.mae(ref.y35, ref.mu), 3), "mae_with": round(M.mae(A.y35, A.mu), 3), "mae_gain": mae,
                  "pr_auc_gain": pr, "years_improved": int((yrs > 0).sum()), "years": int(len(yrs)), "verdict": verdict}
    out = {"status": "done", "run_at": dt.datetime.now().isoformat(timespec="seconds"), "source": a.source,
           "design": f"Detector B, rolling origin {a.first_year}-2024, refit every {a.refit_every} weeks; "
                     "95% intervals from resampling whole years; 2025+ locked test not read",
           "coverage": cover, "n_forecasts": int(len(ref)), "results": res,
           "saturation_rule": f"saturated = 4-week soil moisture at least {SAT_Z} SD above that district's usual level "
                              "for the time of year (SD from earlier weeks only); dry = at least 1 SD below",
           "descriptive": descriptive(ref, df, np.random.default_rng(20261208))}
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    print("saved", OUT)


if __name__ == "__main__":
    main()
