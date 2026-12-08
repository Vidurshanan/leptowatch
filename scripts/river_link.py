"""Does GloFAS river discharge earn a place? Pre-specified test, pre-2025 only (the locked test is not read).

    cd apps/api && python -m app.live.refresh river-backfill      # once, on a machine with internet
    cd ../.. && python scripts/river_link.py [--ablation]

1. River trigger (candidate arm of Detector D): the district's river peak in the week before the issue week is
   at or above its own 95th percentile (from earlier weeks only, at least 2 years); the flag holds 3 weeks.
   Scored alone and added to the tiers in use, on the same out-of-fold forecasts as the Proof tab.
   Rule fixed before looking: it joins Detector D only if, 2013-2024, (a) its precision alone is at least the
   tiers' precision and (b) it adds at least 1 point of surge-week recall with at most 0.5 extra false alarms
   per area-year. Otherwise it stays context on the screen.
2. --ablation: Detector B refitted with and without river features (river_max4w, its anomaly) in a rolling-origin
   backtest 2019-2024, as in scripts/h1_ablation.py. Reported, never used to change the frozen model.

Writes data/staging/model_experiments/river_link.json, which the Evidence and Proof tabs read.
Honest limit: one point per district snapped to the largest river within ~5 km (GloFAS 0.05 degree grid).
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
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("LW_AUTO_REFRESH", "0")
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from evaluation_pack import LOCK, TAU_WATCH, alert_stats, episodes  # noqa: E402

EXP = ROOT / "data" / "staging" / "model_experiments"


def river_flags(rw: pd.DataFrame) -> pd.DataFrame:
    rw = rw.sort_values(["rdhs", "week_start"]).copy()
    rw["p95"] = rw.groupby("rdhs").river_max.transform(lambda s: s.expanding(min_periods=104).quantile(0.95).shift(1))
    rw["high"] = (rw.river_max >= rw.p95).astype(int)
    rw["river_fire"] = rw.groupby("rdhs").high.transform(lambda s: s.rolling(3, min_periods=1).max())
    rw["issue_start"] = rw.week_start + pd.Timedelta(days=7)          # inputs lag the issue week by one week
    return rw[["rdhs", "issue_start", "river_max", "p95", "high", "river_fire"]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--river", default=str(ROOT / "data" / "processed" / "river_weekly.csv"))
    ap.add_argument("--ablation", action="store_true")
    a = ap.parse_args()
    if not Path(a.river).exists():
        sys.exit("No river_weekly.csv: run `python -m app.live.refresh river-backfill` in apps/api first.")
    rw = pd.read_csv(a.river, parse_dates=["week_start"])
    from app.services.finals_service import finals_service

    m = finals_service._oof().copy()
    m["issue_start"] = pd.to_datetime(m.issue_start)
    m = m[m.issue_start < LOCK]
    m = m.merge(river_flags(rw), on=["rdhs", "issue_start"], how="left")
    cover = round(float(m.river_max.notna().mean()), 3)
    out: dict = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "coverage": cover,
                 "rule": "river peak >= own 95th percentile (earlier weeks only), held 3 weeks",
                 "decision_rule": "join D if precision alone >= tiers' precision AND recall +1 pt AND <= 0.5 extra FA/area-yr (2013-2024)",
                 "source": "GloFAS v4 via Open-Meteo Flood API, one point per RDHS"}
    res = {}
    for per, y0 in (("2013-2024", 2013), ("2019-2024", 2019)):
        e = m[(m.year >= y0) & m.surgeE.notna() & m.pE.notna() & m.river_fire.notna()].copy()
        if e.empty:
            continue
        tiers = (e.pE >= TAU_WATCH) | (e.C_fire == 1) | (e.get("D_fire", 0) == 1)
        riv = e.river_fire == 1
        res[per] = {"weeks": len(e), "base_rate": round(float(e.surgeE.mean()), 3),
                    "river_alone": {**alert_stats(e, riv), **episodes(e, riv)},
                    "tiers": {**alert_stats(e, tiers), **episodes(e, tiers)},
                    "tiers_plus_river": {**alert_stats(e, tiers | riv), **episodes(e, tiers | riv)},
                    "surge_rate_when_high": round(float(e[riv].surgeE.mean()), 3) if riv.any() else None,
                    "surge_rate_otherwise": round(float(e[~riv].surgeE.mean()), 3)}
    out["trigger"] = res
    r = res.get("2013-2024")
    if r is None or cover < 0.5:
        out["verdict"] = "not_tested"
    else:
        ok = (r["river_alone"]["precision"] >= r["tiers"]["precision"]
              and r["tiers_plus_river"]["recall"] - r["tiers"]["recall"] >= 0.01
              and r["tiers_plus_river"]["false_alarms_per_area_year"] - r["tiers"]["false_alarms_per_area_year"] <= 0.5)
        out["verdict"] = "use_in_D" if ok else "context_only"

    if a.ablation:
        from leptowatch.eval import metrics as M
        from leptowatch.eval.backtest import run_backtest
        from leptowatch.features.build import build_features, feature_groups
        from leptowatch.models import detectors as D
        from app.config import settings
        from app.live.calendar import current_week_start
        from app.live.refresh import extend_calendar

        env = pd.read_csv(ROOT / "data" / "processed" / "env_weekly.csv", parse_dates=["week_start"])
        env = env.merge(rw, on=["rdhs", "week_start"], how="left")
        cases = extend_calendar(pd.read_csv(settings.cases_processed_path), current_week_start())
        df = build_features(cases, env)
        df["issue_start"] = pd.to_datetime(df.issue_start)
        g = feature_groups(df)
        heads = ("count", "clf")
        variants = {"cases_rain": lambda: D.DetectorB(heads=heads, drop=g["soil"] + g["flood"] + g["river"]),
                    "cases_rain_river": lambda: D.DetectorB(heads=heads, drop=g["soil"] + g["flood"])}
        preds, _ = run_backtest(df, variants, first_year=2019, refit_every=26)
        A_ = preds["cases_rain_river"][preds["cases_rain_river"].y35.notna()]
        B_ = preds["cases_rain"][preds["cases_rain"].y35.notna()]
        mae = M.season_bootstrap_diff(B_, A_, "year", lambda x: M.mae(x.y35, x.mu))
        out["ablation"] = {"mae_without": round(M.mae(B_.y35, B_.mu), 3), "mae_with": round(M.mae(A_.y35, A_.mu), 3),
                           "mae_gain": mae, "verdict": "helps" if mae["ci95"][0] > 0 else "hurts" if mae["ci95"][1] < 0 else "no clear difference",
                           "note": "Reported only: the frozen model is not changed before the finals."}
    p = EXP / "river_link.json"
    p.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
