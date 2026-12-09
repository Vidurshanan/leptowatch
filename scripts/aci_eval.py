"""Backtest of adaptive (ACI) 80% ranges against the fixed conformal ranges, pre-2025 weeks only.

    python scripts/aci_eval.py [--features PATH]

Compares, on the published out-of-fold forecasts (historical_oof_for_website.csv, issue weeks to 2024-12-28):
  static   - 10-90% quantiles widened by one fixed conformal margin (what the site shows today)
  pooled   - adaptive conformal inference (Gibbs & Candes 2021) with one shared miss-rate tracker for all
             26 districts (blend.aci, gamma from config; feedback arrives 13 weeks late, as it would live)
  district - the same rule run separately for each district (its own tracker and its own past errors)
Scores: coverage (target 80%) for 2013-2024 and 2019-2024, coverage per district, worst 52-week stretch,
average width. Writes data/staging/model_experiments/aci_eval.json. Live ranges are not changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))
warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = ROOT / "data" / "staging" / "model_experiments" / "aci_eval.json"
CUT = pd.Timestamp("2025-01-01")


def aci_track(t, lo_q, hi_q, y, gamma, delay, window, min_scores, target=0.2):
    """ACI on one stream of forecasts ordered by t (several rows may share a t)."""
    n = len(t)
    lo, hi = np.full(n, np.nan), np.full(n, np.nan)
    a_t, scores, pending = target, [], []
    for tt in np.unique(t):
        ready = [p for p in pending if p[0] <= tt - delay]
        pending = [p for p in pending if p[0] > tt - delay]
        for t_i, s_i, miss in ready:
            scores.append((t_i, s_i))
            a_t = float(np.clip(a_t + gamma * (target - miss), 0.005, 0.5))
        rec = [s for ti, s in scores if ti >= tt - window]
        Q = max(0.0, float(np.quantile(rec, 1 - a_t))) if len(rec) >= min_scores else 0.0
        idx = np.where(t == tt)[0]
        lo[idx] = np.maximum(lo_q[idx] - Q, 0)
        hi[idx] = hi_q[idx] + Q
        for i in idx:
            if not np.isnan(y[i]):
                pending.append((tt, max(lo_q[i] - y[i], y[i] - hi_q[i]), float(y[i] < lo[i] or y[i] > hi[i])))
    return lo, hi


def score(d, lo, hi):
    cov = (d.y35 >= d[lo]) & (d.y35 <= d[hi])
    out = {}
    for per, y0 in (("2013-2024", 2013), ("2019-2024", 2019)):
        m = d.year >= y0
        bd = cov[m].groupby(d.rdhs[m]).mean()
        wk = cov[m].groupby(d.t[m]).mean().rolling(52).mean().dropna()
        out[per] = {"coverage": round(float(cov[m].mean()), 3),
                    "mean_width": round(float((d[hi] - d[lo])[m].mean()), 2),
                    "districts_70_90": int(((bd >= 0.70) & (bd <= 0.90)).sum()),
                    "district_min": round(float(bd.min()), 3), "district_max": round(float(bd.max()), 3),
                    "worst_52wk": round(float(wk.min()), 3), "best_52wk": round(float(wk.max()), 3)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "staging" / "locked_test" / "features_at_freeze.parquet"))
    a = ap.parse_args()
    from app.config import settings
    from leptowatch.config import load_config

    cfg = load_config()
    gamma, delay = cfg["models"]["aci_gamma"], cfg["forecast"]["case_lag_weeks"] + 5
    window = int(cfg["models"]["calibration_years"] * 52)
    o = pd.read_csv(settings.historical_oof_path)
    o["issue_start"] = pd.to_datetime(o.issue_start)
    f = pd.read_parquet(a.features, columns=["t", "rdhs", "y35"])
    d = o.merge(f, on=["t", "rdhs"], how="left")
    d = d[(d.issue_start < CUT) & d.y35.notna() & d["q0.1"].notna()].sort_values(["t", "rdhs"]).reset_index(drop=True)
    d = d[d.year >= 2012]
    res = {"static (shown today)": score(d, "lo", "hi"), "pooled ACI": score(d, "lo_aci", "hi_aci")}
    for g in (0.005, 0.01, 0.02):
        d[f"lo_d{g}"], d[f"hi_d{g}"] = np.nan, np.nan
        for r, gi in d.groupby("rdhs"):
            lo, hi = aci_track(gi.t.values, gi["q0.1"].values, gi["q0.9"].values, gi.y35.values,
                               g, delay, window, min_scores=30)
            d.loc[gi.index, f"lo_d{g}"], d.loc[gi.index, f"hi_d{g}"] = lo, hi
        res[f"district ACI (gamma {g})"] = score(d[d.year >= 2013], f"lo_d{g}", f"hi_d{g}")
    res["static (shown today)"] = score(d[d.year >= 2013], "lo", "hi")
    res["pooled ACI"] = score(d[d.year >= 2013], "lo_aci", "hi_aci")
    out = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "target": 0.80,
           "feedback_delay_weeks": delay, "window_weeks": window, "pooled_gamma": gamma,
           "scope": "pre-2025 out-of-fold forecasts only; 2025+ locked test not read; live ranges unchanged",
           "n": int((d.year >= 2013).sum()), "results": res}
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
