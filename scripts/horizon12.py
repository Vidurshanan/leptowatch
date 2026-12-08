"""The imminent safety-net forecast: total reported cases over weeks +1 to +2 (proposal Sections 4 and 6).

    python scripts/horizon12.py [--features data/processed/features.parquet] [--first-year 2013] [--fit-final]

Same detectors as the main forecast (A: NB-GLM, B: LightGBM), same features and the same as-of rule,
trained on the two-week target y12 with its own seasonal endemic channel (thrE12 / thrH12: 75th and 90th
percentiles of two-week totals at the same time of year in earlier years). Blend: equal weights (the
proposal's fallback when a fitted blend is unstable), conformal 80% interval from the out-of-fold errors.

1. Rolling-origin backtest 2013-2024 (refit every 26 weeks, pre-2025 only; the locked test is not read),
   scored against two baselines for the same two-week window: same weeks last year (B0) and the average
   of the same weeks in all earlier years (B1).
2. --fit-final: refit both detectors on the same training cut as the live bundle (issue weeks whose
   two-week window was published by 28 Dec 2024) and save data/staging/model_readiness/bundle_h12.pkl.

Writes data/staging/model_experiments/horizon12.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from leptowatch.config import load_config  # noqa: E402
from leptowatch.eval.backtest import run_backtest  # noqa: E402
from leptowatch.models import detectors as D  # noqa: E402

OUT = ROOT / "data" / "staging" / "model_experiments" / "horizon12.json"
BUNDLE = ROOT / "data" / "staging" / "model_readiness" / "bundle_h12.pkl"
LIVE_CUT = pd.Timestamp("2024-12-28")       # the live bundle's last training issue week
LEVEL = 0.8


def to_h12(df: pd.DataFrame) -> pd.DataFrame:
    """Swap the target and its endemic channel to the two-week horizon. Features are unchanged."""
    h = df.copy()
    h["y35"] = h["y12"]
    h["thrE35"], h["thrH35"] = h["thrE12"], h["thrH12"]
    h["surgeE"] = np.where(h.y12.notna() & h.thrE12.notna(), (h.y12 > h.thrE12).astype(float), np.nan)
    h["surgeH"] = np.where(h.y12.notna() & h.thrH12.notna(), (h.y12 > h.thrH12).astype(float), np.nan)
    return h


def baselines(df: pd.DataFrame) -> pd.DataFrame:
    """B0: same two weeks last year; B1: mean of the same two weeks (+/- 2 weeks) in all earlier years."""
    d = df[["t", "rdhs", "issue_start", "y12"]].copy()
    d["doy"] = d.issue_start.dt.dayofyear
    d["yr"] = d.issue_start.dt.year
    out = []
    for a, g in d.groupby("rdhs"):
        g = g.sort_values("t").reset_index(drop=True)
        starts = g.issue_start.values
        y = g.y12.values
        b0 = np.full(len(g), np.nan)
        b1 = np.full(len(g), np.nan)
        for i in range(len(g)):
            j = np.searchsorted(starts, starts[i] - np.timedelta64(364, "D"))
            if 0 <= j < len(g) and abs((starts[i] - starts[j]) / np.timedelta64(1, "D") - 364) <= 4:
                b0[i] = y[j]
            dd = np.abs(g.doy.values - g.doy.values[i])
            dd = np.minimum(dd, 366 - dd)
            m = (g.yr.values < g.yr.values[i]) & (dd <= 10) & ~np.isnan(y)
            if m.sum() >= 3:
                b1[i] = y[m].mean()
        out.append(pd.DataFrame({"t": g.t, "rdhs": a, "B0": b0, "B1": b1}))
    return pd.concat(out)


def wis(y, q):
    tot = 0.5 * np.abs(y - q["q0.5"])
    for a, lo, hi in ((0.05, "q0.025", "q0.975"), (0.1, "q0.05", "q0.95"), (0.2, "q0.1", "q0.9"), (0.5, "q0.25", "q0.75")):
        tot += (a / 2) * ((q[hi] - q[lo]) + (2 / a) * np.clip(q[lo] - y, 0, None) + (2 / a) * np.clip(y - q[hi], 0, None))
    return tot / 4.5


def blend(pa: pd.DataFrame, pb: pd.DataFrame) -> pd.DataFrame:
    keep = ["t", "rdhs", "issue_start", "year", "y35", "surgeE", "surgeH", "thrE35", "thrH35"]
    out = pa[keep].copy()
    qcols = [c for c in pa.columns if c.startswith("q0.")]
    for c in ["mu"] + qcols:
        out[c] = 0.5 * (pa[c].values + pb[c].values)
    for c in ("pE", "pH"):
        out[c] = 0.5 * (pa[c].values + pb[c].values)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    ap.add_argument("--first-year", type=int, default=2013)
    ap.add_argument("--refit-every", type=int, default=26)
    ap.add_argument("--fit-final", action="store_true")
    a = ap.parse_args()
    df = pd.read_parquet(a.features)
    df["issue_start"] = pd.to_datetime(df.issue_start)
    h = to_h12(df)
    preds, _ = run_backtest(h, {"A": D.DetectorA, "B": D.DetectorB}, first_year=a.first_year, refit_every=a.refit_every)
    pa, pb = (preds[k].sort_values(["t", "rdhs"]).reset_index(drop=True) for k in ("A", "B"))
    bl = blend(pa, pb)
    lo, hi = "q0.1", "q0.9"
    k = bl.y35.notna()
    s = np.maximum(bl.loc[k, lo] - bl.loc[k, "y35"], bl.loc[k, "y35"] - bl.loc[k, hi])
    Q = float(np.quantile(s, min(1, LEVEL * (1 + 1 / len(s)))))
    bl["lo"], bl["hi"] = (bl[lo] - Q).clip(lower=0), bl[hi] + Q
    bl = bl.merge(baselines(df), on=["t", "rdhs"], how="left")
    bl.to_parquet(ROOT / "data" / "staging" / "model_experiments" / "oof_h12.parquet")
    e = bl[bl.y35.notna() & bl.B0.notna() & bl.B1.notna()]
    y = e.y35.values
    res = {"n": int(len(e)), "mae": {"LeptoWatch +1-2": round(float(np.abs(e.mu - y).mean()), 3),
                                     "Detector A": round(float(np.abs(pa.set_index(['t', 'rdhs']).loc[list(zip(e.t, e.rdhs)), 'mu'].values - y).mean()), 3),
                                     "Detector B": round(float(np.abs(pb.set_index(['t', 'rdhs']).loc[list(zip(e.t, e.rdhs)), 'mu'].values - y).mean()), 3),
                                     "B0 same weeks last year": round(float(np.abs(e.B0 - y).mean()), 3),
                                     "B1 seasonal average": round(float(np.abs(e.B1 - y).mean()), 3)},
           "wis": round(float(wis(y, e).mean()), 3),
           "interval_80_coverage": round(float(((e.lo <= y) & (y <= e.hi)).mean()), 3), "conformal_Q": round(Q, 3)}
    s = e[e.surgeE.notna() & e.pE.notna()]
    res["surge_base_rate"] = round(float(s.surgeE.mean()), 3)
    res["brier"] = round(float(((s.pE - s.surgeE) ** 2).mean()), 4)
    res["brier_climatology"] = round(float(((s.surgeE.mean() - s.surgeE) ** 2).mean()), 4)
    for tau in (0.4, 0.5, 0.6):
        w, yy = s.pE >= tau, s.surgeE == 1
        res[f"at_{tau}"] = {"recall": round(float((w & yy).sum() / yy.sum()), 3), "precision": round(float((w & yy).sum() / max(w.sum(), 1)), 3)}
    r19 = e[e.year >= 2019]
    res["mae_2019_2024"] = {"LeptoWatch +1-2": round(float(np.abs(r19.mu - r19.y35).mean()), 3),
                            "B1 seasonal average": round(float(np.abs(r19.B1 - r19.y35).mean()), 3),
                            "B0 same weeks last year": round(float(np.abs(r19.B0 - r19.y35).mean()), 3)}
    out = {"status": "done", "run_at": dt.datetime.now().isoformat(timespec="seconds"),
           "design": f"Detectors A and B on the two-week target, rolling origin {a.first_year}-2024, refit every "
                     f"{a.refit_every} weeks, equal-weight blend, conformal 80% interval; 2025+ locked test not read",
           "horizon": "weeks +1 to +2 after the issue week", "results": res}
    if a.fit_final:
        tr = h[(h.issue_start <= LIVE_CUT) & h.y35.notna()]
        L = load_config()["forecast"]["case_lag_weeks"]
        t_cut = int(h.loc[h.issue_start <= LIVE_CUT, "t"].max())
        tr = tr[tr.t + 5 <= t_cut]          # same eligibility rule as the backtest (conservative for +1-2)
        A, B = D.DetectorA().fit(tr), D.DetectorB().fit(tr)
        with open(BUNDLE, "wb") as fh:
            pickle.dump({"A": A, "B": B, "cqr_Q": Q, "trained_through_t": t_cut, "case_lag": L,
                         "trained_at": dt.datetime.now().isoformat(timespec="seconds"), "horizon": "+1 to +2 weeks",
                         "training_rows": int(len(tr))}, fh)
        out["bundle"] = {"path": str(BUNDLE.relative_to(ROOT)), "training_rows": int(len(tr)), "trained_through": str(LIVE_CUT.date())}
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
