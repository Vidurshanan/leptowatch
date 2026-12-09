"""Week-by-week forecasts for weeks +1, +2, +3, +4 and +5 after the issue week (proposal Section 4: "forecasts
at +1 to +5 weeks"), backtested on pre-2025 weeks only.

    python scripts/weekly_horizons.py [--features PATH] [--first-year 2013] [--fit-final]

One LightGBM model per horizon (Detector B settings: count head + 10/50/90% quantile heads), inputs = case
history, rainfall, season and district. Soil, radar, river and forecast-rain inputs are left out, as in the
live model (soil gave no gain in three tests). Rolling origin from 2013, refit every 26 weeks, each model trained
only on rows whose outcome week had been published at the time (t + 5 <= t0 - case lag).
80% ranges: the 10-90% quantiles widened by a conformal margin re-estimated each year from the previous 3 years'
published errors (no look-ahead), scored on 2019-2024 (the fixed 2013-2018 margin is reported too). Baselines per horizon: B0 = same week last year; B1 = average of the same week +/- 2 weeks in all
earlier years.

Writes data/staging/model_experiments/weekly_horizons.json and oof_weekly.parquet. --fit-final saves
data/staging/model_readiness/bundle_weekly.pkl (trained to issue week 2024-12-28, like the live bundle).
The 2025+ locked test is not read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pickle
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

EXP = ROOT / "data" / "staging" / "model_experiments"
BUNDLE = ROOT / "data" / "staging" / "model_readiness" / "bundle_weekly.pkl"
CUT = pd.Timestamp("2024-12-28")
H = (1, 2, 3, 4, 5)


def weekly_targets(f: pd.DataFrame, cases: pd.DataFrame) -> pd.DataFrame:
    c = cases[["t", "rdhs", "cases"]].dropna(subset=["t"]).copy()
    c["t"] = c.t.astype(int)
    out = f[["t", "rdhs"]].copy()
    for h in H:
        out = out.merge(c.assign(t=c.t - h).rename(columns={"cases": f"y_h{h}"}), on=["t", "rdhs"], how="left")
    return out


def baselines(cases: pd.DataFrame) -> pd.DataFrame:
    """B0/B1 for the single week t (to be shifted by h by the caller)."""
    c = cases[["t", "rdhs", "year", "week", "cases"]].dropna(subset=["t"]).copy()
    c["t"] = c.t.astype(int)
    out = []
    for r, g in c.groupby("rdhs"):
        g = g.sort_values("t").reset_index(drop=True)
        y = g.cases.values.astype(float)
        wk, yr = g.week.values, g.year.values
        b0 = np.full(len(g), np.nan)
        b1 = np.full(len(g), np.nan)
        for i in range(len(g)):
            if i >= 52:
                b0[i] = y[i - 52]
            dw = np.abs(wk - wk[i])
            dw = np.minimum(dw, 53 - dw)
            m = (yr < yr[i]) & (dw <= 2) & ~np.isnan(y)
            if m.sum() >= 3:
                b1[i] = y[m].mean()
        out.append(pd.DataFrame({"t": g.t, "rdhs": r, "B0": b0, "B1": b1}))
    return pd.concat(out, ignore_index=True)


def conformal_q(s: pd.Series, level: float = 0.8) -> float:
    s = s.dropna()
    n = len(s)
    return float(np.quantile(s, min(1.0, np.ceil((n + 1) * level) / n))) if n else 0.0


def rolling_ranges(p: pd.DataFrame, h: int, lag: int, years: int = 3) -> pd.DataFrame:
    """Margin for issue year Y from the scores of the previous `years` years whose outcome was already
    published at the start of Y (issue week t <= t_start(Y) - lag - h). No look-ahead."""
    p = p.copy()
    p["score"] = np.maximum(p["q0.1"] - p.y35, p.y35 - p["q0.9"])
    p["Qroll"] = np.nan
    for y in sorted(p.year.unique()):
        t0 = int(p.loc[p.year == y, "t"].min())
        past = p[(p.t <= t0 - lag - h) & (p.year >= y - years)]
        if len(past) >= 500:
            p.loc[p.year == y, "Qroll"] = conformal_q(past.score)
    p["lo_roll"] = (p["q0.1"] - p.Qroll).clip(lower=0)
    p["hi_roll"] = p["q0.9"] + p.Qroll
    return p


def score_h(p: pd.DataFrame) -> dict:
    r = {}
    for per, y0 in (("2013-2024", 2013), ("2019-2024", 2019)):
        e = p[(p.year >= y0) & p.B0.notna() & p.B1.notna()]
        r[per] = {"n": len(e), "mae": round(float((e.y35 - e.mu).abs().mean()), 3),
                  "mae_B0_last_year": round(float((e.y35 - e.B0).abs().mean()), 3),
                  "mae_B1_seasonal": round(float((e.y35 - e.B1).abs().mean()), 3)}
    t = p[p.year >= 2019]
    r["coverage80_2019_2024"] = round(float(((t.y35 >= t.lo_roll) & (t.y35 <= t.hi_roll)).mean()), 3)
    r["coverage80_fixed_2013_2018_margin"] = round(float(((t.y35 >= t.lo) & (t.y35 <= t.hi)).mean()), 3)
    r["coverage80_raw_quantiles_2019_2024"] = round(float(((t.y35 >= t["q0.1"]) & (t.y35 <= t["q0.9"])).mean()), 3)
    r["mean_width_2019_2024"] = round(float((t.hi_roll - t.lo_roll).mean()), 2)
    return r


def rescore(lag: int) -> None:
    """Recompute scores and the bundle's margins from oof_weekly.parquet without refitting anything."""
    o = pd.read_parquet(EXP / "oof_weekly.parquet")
    out = json.loads((EXP / "weekly_horizons.json").read_text())
    b = pickle.load(open(BUNDLE, "rb")) if BUNDLE.exists() else None
    parts = []
    for h in H:
        p = rolling_ranges(o[o.h == h].drop(columns=[c for c in ("score", "Qroll", "lo_roll", "hi_roll") if c in o]), h, lag)
        parts.append(p)
        out["results"][f"+{h}"] = score_h(p)
        last = p[p.year >= 2022]
        if b is not None:
            b["models"][h]["Q"] = conformal_q(np.maximum(last["q0.1"] - last.y35, last.y35 - last["q0.9"]))
            b["models"][h]["Q_rule"] = "80% conformal margin from 2022-2024 out-of-fold errors"
    pd.concat(parts, ignore_index=True).to_parquet(EXP / "oof_weekly.parquet", index=False)
    out["ranges"] = ("80% ranges: 10-90% quantiles widened by a conformal margin re-estimated each year from the previous "
                     "3 years' published errors (no look-ahead); the live fan uses the margin from 2022-2024.")
    out["rescored_at"] = dt.datetime.now().isoformat(timespec="seconds")
    if b is not None:
        with open(BUNDLE, "wb") as fh:
            pickle.dump(b, fh)
    (EXP / "weekly_horizons.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out["results"], indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    ap.add_argument("--cases", default=None)
    ap.add_argument("--first-year", type=int, default=2013)
    ap.add_argument("--refit-every", type=int, default=26)
    ap.add_argument("--fit-final", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="recompute scores and range margins from oof_weekly.parquet only")
    a = ap.parse_args()
    lag = 8
    if a.rescore:
        rescore(lag)
        return
    from leptowatch.eval.backtest import run_backtest
    from leptowatch.features.build import feature_groups
    from leptowatch.models import detectors as D
    from app.config import settings

    f = pd.read_parquet(a.features)
    f["issue_start"] = pd.to_datetime(f.issue_start)
    cases = pd.read_csv(a.cases or settings.cases_processed_path)
    tg = weekly_targets(f, cases)
    bl = baselines(cases)
    g = feature_groups(f)
    drop = g["soil"] + g["flood"] + g["river"] + g["rain_fcst"]
    res, oofs, finals = {}, [], {}
    for h in H:
        df = f.copy()
        df["y35"] = tg[f"y_h{h}"].values
        df["thrE35"], df["thrH35"], df["surgeE"], df["surgeH"] = np.nan, np.nan, np.nan, np.nan
        tcut = int(f.loc[f.issue_start <= CUT, "t"].max())
        df = df[(df.issue_start <= CUT) & (df.t + h <= tcut)]          # outcome week also pre-2025: locked test never read
        print(f"horizon +{h}: backtest ...")
        preds, _ = run_backtest(df, {"B": lambda: D.DetectorB(heads=("count", "quantile"), drop=drop)},
                                first_year=a.first_year, refit_every=a.refit_every, verbose=False)
        p = preds["B"][["t", "rdhs", "issue_start", "year", "y35", "mu", "q0.1", "q0.5", "q0.9"]].copy()
        p = p[p.y35.notna()]
        b = bl.assign(t=bl.t - h)
        p = p.merge(b, on=["t", "rdhs"], how="left")
        p["h"] = h
        cal = p[p.year <= 2018]
        s = np.maximum(cal["q0.1"] - cal.y35, cal.y35 - cal["q0.9"])
        n = len(s)
        Q = float(np.quantile(s, min(1.0, np.ceil((n + 1) * 0.8) / n)))
        p["lo"], p["hi"] = (p["q0.1"] - Q).clip(lower=0), p["q0.9"] + Q
        oofs.append(p)
        r = {}
        for per, y0 in (("2013-2024", 2013), ("2019-2024", 2019)):
            e = p[(p.year >= y0) & p.B0.notna() & p.B1.notna()]
            r[per] = {"n": len(e), "mae": round(float((e.y35 - e.mu).abs().mean()), 3),
                      "mae_B0_last_year": round(float((e.y35 - e.B0).abs().mean()), 3),
                      "mae_B1_seasonal": round(float((e.y35 - e.B1).abs().mean()), 3)}
        t = p[p.year >= 2019]
        r["coverage80_2019_2024"] = round(float(((t.y35 >= t.lo) & (t.y35 <= t.hi)).mean()), 3)
        r["coverage80_raw_quantiles_2019_2024"] = round(float(((t.y35 >= t["q0.1"]) & (t.y35 <= t["q0.9"])).mean()), 3)
        r["conformal_margin"] = round(Q, 3)
        res[f"+{h}"] = r
        print(json.dumps(r))
        if a.fit_final:
            tr = df[df.y35.notna()]
            m = D.DetectorB(heads=("count", "quantile"), drop=drop).fit(tr)
            allq = p
            s2 = np.maximum(allq["q0.1"] - allq.y35, allq.y35 - allq["q0.9"])
            Q2 = float(np.quantile(s2, min(1.0, np.ceil((len(s2) + 1) * 0.8) / len(s2))))
            finals[h] = {"B": m, "Q": Q2, "training_rows": int(len(tr))}
    out = {"status": "done", "run_at": dt.datetime.now().isoformat(timespec="seconds"),
           "design": __doc__.split("\n\n")[1].replace("\n", " "), "results": res,
           "scope": "pre-2025 out-of-fold only; 2025+ locked test not read"}
    pd.concat(oofs, ignore_index=True).to_parquet(EXP / "oof_weekly.parquet", index=False)
    if a.fit_final:
        with open(BUNDLE, "wb") as fh:
            pickle.dump({"models": finals, "trained_through": str(CUT.date()), "horizons": list(H),
                         "trained_at": dt.datetime.now().isoformat(timespec="seconds"),
                         "inputs": "case history, rainfall, season, district (no soil, radar, river, forecast rain)"}, fh)
        out["bundle"] = {"path": str(BUNDLE.relative_to(ROOT)), "training_rows": {h: v["training_rows"] for h, v in finals.items()}}
    (EXP / "weekly_horizons.json").write_text(json.dumps(out, indent=1))
    rescore(lag)                                  # final scores use the rolling (no look-ahead) margins


if __name__ == "__main__":
    main()
