"""The locked test: the frozen live models scored ONCE on issue weeks they never saw (2025 onwards).

    python scripts/locked_test.py --features data/processed/features.parquet --end 2026-07-06

Rules, fixed in code before the run (proposal Section 9):
  * Models: the live bundle exactly as deployed (A + B, stacker, CQR; trained through issue week 2024-12-28)
    and the +1-2 week bundle (same cut-off). No refitting, no tuning, thresholds 0.40 / 0.60 / 0.70 unchanged.
  * Weeks: issue weeks from 2025-01-18 (the first week whose target window starts after the last training
    target window ends, so no reported case used in training is scored) to --end, the last issue week whose
    3-5 week target is fully reported in the case table at the time of the freeze.
  * Baselines on the same weeks: B0 (same weeks last year), B1 (seasonal average), B2 (rainfall-only NB, the
    published approach), all fitted on pre-2025 rows only.
  * Measures: MAE and weighted interval score vs baselines (95% interval by resampling districts), 80% range
    coverage, Brier score vs climatology, Watch recall / precision / false alarms, tiers with C and D, surges
    flagged by onset and lead time, by climate zone; the +1-2 week forecast the same way.
  * It runs once. A lock file with SHA-256 hashes of this script, the model files, the feature table and the
    predictions is written; a second run refuses. Results are reported whatever they show.

--rehearse 2024 runs the same code on 2024 (in-sample for the bundle, so meaningless as evidence) to check the
code without touching 2025; it writes to /tmp and no lock.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pickle
import subprocess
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

from evaluation_pack import ZONE_OF, alert_stats, episodes, rain_proxy_d  # noqa: E402

OUT = ROOT / "data" / "staging" / "locked_test"
LOCK = OUT / "LOCKED_TEST_DONE.json"
BUNDLE = ROOT / "data" / "staging" / "model_readiness" / "leptowatch_bundle_experimental_staging.pkl"
BUNDLE12 = ROOT / "data" / "staging" / "model_readiness" / "bundle_h12.pkl"
TRAIN_END = pd.Timestamp("2024-12-28")
TEST_FROM = pd.Timestamp("2025-01-18")
TH = {"tau_watch": 0.40, "tau_advisory": 0.60, "tau_warning": 0.70}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def wis(y, q):
    tot = 0.5 * np.abs(y - q["q0.5"])
    for a, lo, hi in ((0.05, "q0.025", "q0.975"), (0.1, "q0.05", "q0.95"), (0.2, "q0.1", "q0.9"), (0.5, "q0.25", "q0.75")):
        tot = tot + (a / 2) * ((q[hi] - q[lo]) + (2 / a) * np.clip(q[lo] - y, 0, None) + (2 / a) * np.clip(y - q[hi], 0, None))
    return tot / 4.5


def boot_diff(e: pd.DataFrame, a: str, b: str, n: int = 2000, seed: int = 7) -> dict:
    """Mean of (b - a) with a 95% interval from resampling whole districts."""
    per = e.groupby("rdhs")[[a, b]].sum()
    cnt = e.groupby("rdhs").size()
    rng = np.random.default_rng(seed)
    ids = np.arange(len(per))
    est = (per[b].sum() - per[a].sum()) / cnt.sum()
    bs = []
    for _ in range(n):
        s = rng.choice(ids, len(ids))
        bs.append((per[b].values[s].sum() - per[a].values[s].sum()) / cnt.values[s].sum())
    return {"estimate": round(float(est), 3), "ci95": [round(float(np.quantile(bs, 0.025)), 3), round(float(np.quantile(bs, 0.975)), 3)]}


def lead_weeks(e: pd.DataFrame, flag: pd.Series) -> float | None:
    d = e.assign(_f=flag.values).sort_values(["rdhs", "t"])
    d["onset"] = (d.surgeE == 1) & (d.groupby("rdhs").surgeE.shift(fill_value=0) == 0)
    leads = []
    for s in d[d.onset].itertuples():
        w = d[(d.rdhs == s.rdhs) & (d.t <= s.t) & (d.t >= s.t - 8)]
        if w._f.any():
            leads.append(int(s.t - w[w._f].t.min()) + 3)       # +3: the forecast is for weeks 3-5 after issue
    return float(np.median(leads)) if leads else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data" / "processed" / "features.parquet"))
    ap.add_argument("--end", required=True, help="last issue week to score (frozen before the run)")
    ap.add_argument("--rehearse", type=int, default=None)
    a = ap.parse_args()
    if a.rehearse is None and LOCK.exists():
        raise SystemExit(f"The locked test was already run; it is never re-run.\n{LOCK.read_text()}")
    from leptowatch.alerts.engine import decide
    from leptowatch.models import detectors as D
    from leptowatch.pipeline import forecast_latest

    f = pd.read_parquet(a.features)
    f["issue_start"] = pd.to_datetime(f.issue_start)
    f = f.sort_values(["t", "rdhs"]).reset_index(drop=True)
    if a.rehearse:
        t0, t1 = pd.Timestamp(f"{a.rehearse}-01-01"), pd.Timestamp(f"{a.rehearse}-12-31")
    else:
        t0, t1 = TEST_FROM, pd.Timestamp(a.end)
    if t1 >= pd.Timestamp("2025-01-01") and a.rehearse:
        raise SystemExit("rehearsal must stay before 2025")
    bundle = pickle.load(open(BUNDLE, "rb"))
    b12 = pickle.load(open(BUNDLE12, "rb")) if BUNDLE12.exists() else None
    train = f[(f.issue_start <= TRAIN_END)]

    test = f[(f.issue_start >= t0) & (f.issue_start <= t1)].copy()
    if test.y35.isna().any():
        bad = test[test.y35.isna()].issue_start.max().date()
        raise SystemExit(f"Target not fully reported for some weeks up to {bad}: choose an earlier --end.")
    # main forecast, week by week, exactly as the live service does
    rows = []
    for t in sorted(test.t.unique()):
        fc = forecast_latest(f[f.t == t].copy(), bundle, issue_t=int(t))
        rows.append(fc.drop(columns=["reasons"], errors="ignore"))
    P = pd.concat(rows, ignore_index=True)
    P = P.merge(test[["t", "rdhs", "year", "y35", "surgeE", "surgeH", "y12", "thrE12", "thrH12"]], on=["t", "rdhs"])
    P["C_fire"] = D.DetectorC().predict(test.set_index(["t", "rdhs"]).reset_index())["fire"].values if len(test) else 0
    dflag = rain_proxy_d(f).reset_index()
    P = P.merge(dflag, on=["t", "rdhs"], how="left")
    P["D_fire"] = P.Drain_fire.fillna(0).astype(int)
    P["tier"] = [decide(r, TH, True)[0] for r in P.to_dict("records")]
    # baselines fitted on pre-2025 rows only
    for n, mk in (("B0", D.B0), ("B1", D.B1), ("B2", D.B2)):
        m = mk().fit(train)
        pb = m.predict(test).reset_index(drop=True)
        P[f"mu_{n}"], P[f"pE_{n}"] = pb.mu.values, pb.pE.values
        if n == "B2":
            for c in [c for c in pb.columns if c.startswith("q0.")]:
                P[f"{c}_B2"] = pb[c].values
    P["zone"] = P.rdhs.map(ZONE_OF)
    e = P[P.surgeE.notna()].copy()
    qcols = [c for c in P.columns if c.startswith("q0.") and not c.endswith("_B2")]
    e["ae"] = (e.y35 - e.mu).abs()
    for n in ("B0", "B1", "B2"):
        e[f"ae_{n}"] = (e.y35 - e[f"mu_{n}"]).abs()
    e["wis"] = wis(e.y35, e[qcols])
    e["wis_B2"] = wis(e.y35, e[[f"{c}_B2" for c in qcols]].rename(columns=lambda c: c[:-3]))
    base = float(train.surgeE.mean())
    e["brier"], e["brier_clim"] = (e.pE - e.surgeE) ** 2, (base - e.surgeE) ** 2
    watch = e.pE >= TH["tau_watch"]
    tiers = e.tier != "None"
    res = {
        "period": {"issue_from": str(t0.date()), "issue_to": str(t1.date()), "issue_weeks": int(e.t.nunique()),
                   "forecasts": len(e), "surge_weeks": int(e.surgeE.sum()), "surge_rate": round(float(e.surgeE.mean()), 3)},
        "mae": {"LeptoWatch": round(float(e.ae.mean()), 3), **{n: round(float(e[f"ae_{n}"].mean()), 3) for n in ("B0", "B1", "B2")}},
        "mae_gain_vs": {n: boot_diff(e, "ae", f"ae_{n}") for n in ("B0", "B1", "B2")},
        "wis": {"LeptoWatch": round(float(e.wis.mean()), 3), "B2": round(float(e.wis_B2.mean()), 3)},
        "wis_gain_vs_B2": boot_diff(e, "wis", "wis_B2"),
        "coverage_80": round(float(((e.y35 >= e.lo) & (e.y35 <= e.hi)).mean()), 3),
        "brier": {"LeptoWatch": round(float(e.brier.mean()), 4), "climatology": round(float(e.brier_clim.mean()), 4),
                  "B2": round(float(((e.pE_B2 - e.surgeE) ** 2).mean()), 4)},
        "watch": {**alert_stats(e, watch), **episodes(e, watch)},
        "tiers_in_use": {**alert_stats(e, tiers), **episodes(e, tiers), "median_lead_weeks": lead_weeks(e, tiers)},
        "b2_as_alert": alert_stats(e, e.pE_B2 >= TH["tau_watch"]),
        "tier_counts": e.tier.value_counts().to_dict(),
        "by_zone": {z: {"mae": round(float(g.ae.mean()), 3), "mae_B2": round(float(g.ae_B2.mean()), 3),
                        "coverage_80": round(float(((g.y35 >= g.lo) & (g.y35 <= g.hi)).mean()), 3),
                        **{k: v for k, v in alert_stats(g, g.tier != "None").items() if k in ("recall", "precision", "false_alarms_per_area_year")}}
                    for z, g in e.groupby("zone")},
        "by_district": {r: {"mae": round(float(g.ae.mean()), 2), "mae_B2": round(float(g.ae_B2.mean()), 2),
                            "coverage_80": round(float(((g.y35 >= g.lo) & (g.y35 <= g.hi)).mean()), 3),
                            "surge_weeks": int(g.surgeE.sum()), "recall": alert_stats(g, g.tier != "None")["recall"]}
                        for r, g in e.groupby("rdhs")},
    }
    # +1-2 weeks
    if b12 is not None:
        h = test.copy()
        h["thrE35"], h["thrH35"] = h["thrE12"], h["thrH12"]
        pa, pb = b12["A"].predict(h), b12["B"].predict(h)
        mu = 0.5 * (pa.mu.values + pb.mu.values)
        lo = np.clip(0.5 * (pa["q0.1"].values + pb["q0.1"].values) - b12["cqr_Q"], 0, None)
        hi = 0.5 * (pa["q0.9"].values + pb["q0.9"].values) + b12["cqr_Q"]
        pE = 0.5 * (pa.pE.values + pb.pE.values)
        y = h.y12.values
        sE = np.where(~np.isnan(y) & h.thrE12.notna().values, (y > h.thrE12.values).astype(float), np.nan)
        ok = ~np.isnan(y) & ~np.isnan(sE)
        hh = pd.DataFrame({"rdhs": h.rdhs.values, "year": h.year.values, "t": h.t.values, "surgeE": sE})[ok]
        from horizon12 import baselines as h12_baselines
        bl = h12_baselines(f[f.y12.notna() | (f.issue_start >= t0)]).set_index(["t", "rdhs"])
        bl = bl.reindex(list(zip(h.t, h.rdhs)))
        clim = float((train.y12 > train.thrE12)[train.y12.notna() & train.thrE12.notna()].mean())
        res["horizon12"] = {"mae": round(float(np.abs(y - mu)[ok].mean()), 3),
                            "mae_B0": round(float(np.nanmean(np.abs(y - bl.B0.values)[ok])), 3),
                            "mae_B1": round(float(np.nanmean(np.abs(y - bl.B1.values)[ok])), 3),
                            "coverage_80": round(float(((y >= lo) & (y <= hi))[ok].mean()), 3),
                            "brier": round(float(((pE - sE) ** 2)[ok].mean()), 4),
                            "brier_climatology": round(float(((clim - sE[ok]) ** 2).mean()), 4),
                            "watch": alert_stats(hh, pd.Series(pE[ok] >= TH["tau_watch"], index=hh.index))}
    meta = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "rehearsal": a.rehearse,
            "design": __doc__.split("Rules, fixed in code before the run (proposal Section 9):")[1].split("--rehearse")[0].strip(),
            "sha256": {"script": sha(Path(__file__)), "bundle": sha(BUNDLE), "bundle_h12": sha(BUNDLE12) if BUNDLE12.exists() else None,
                       "features": sha(Path(a.features))}}
    try:
        meta["git_commit"] = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception:  # noqa: BLE001
        meta["git_commit"] = None
    preds = P[["t", "rdhs", "issue_start", "y35", "mu", "lo", "hi", "pE", "pH", "tier", "C_fire", "D_fire"]].copy()
    meta["sha256"]["predictions"] = hashlib.sha256(preds.to_csv(index=False).encode()).hexdigest()
    out = {**meta, "results": res}
    if a.rehearse:
        Path("/tmp/locked_rehearsal.json").write_text(json.dumps(out, indent=1, default=str))
        print(json.dumps(res, indent=1, default=str)[:3000])
        return
    OUT.mkdir(parents=True, exist_ok=True)
    preds.to_parquet(OUT / "locked_predictions.parquet", index=False)
    (OUT / "locked_test_results.json").write_text(json.dumps(out, indent=1, default=str))
    LOCK.write_text(json.dumps({k: meta[k] for k in ("run_at", "git_commit", "sha256")}, indent=1))
    print(json.dumps(res, indent=1, default=str))
    print("LOCKED TEST DONE. Predictions hash:", meta["sha256"]["predictions"])


if __name__ == "__main__":
    main()
