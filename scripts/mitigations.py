"""Weak spots and mitigations: the numbers behind the "What we did about our weak spots" panel on Proof.

    python scripts/mitigations.py

Everything is computed from saved out-of-fold (rolling-origin) backtest forecasts, issue weeks 2012-2024.
The locked test (2025 onwards) is never read. Nothing here retrains or changes the live model.

Inputs
  * the blended LeptoWatch OOF forecasts (the same file the Proof tab uses)
  * data/staging/model_experiments/oof/oof_B0|B1|B2.parquet   baselines, same rows and same rolling origins
  * data/staging/model_experiments/oof/backtest_A|B_lag_13w.parquet   detectors re-run with case data 5 weeks staler
  * data/staging/model_readiness/oof_A|B_rainfall_staging.parquet     the live detectors (8-week lag)

Writes data/staging/model_experiments/mitigations.json. Bootstrap intervals resample whole issue weeks
(all 26 areas of a week together), because areas in the same week are not independent evidence.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
os.environ.setdefault("LW_AUTO_REFRESH", "0")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.linear_model import PoissonRegressor  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

OOF = ROOT / "data" / "staging" / "model_experiments" / "oof"
STAGE = ROOT / "data" / "staging" / "model_readiness"
OUT = ROOT / "data" / "staging" / "model_experiments" / "mitigations.json"
LOCK = pd.Timestamp("2024-12-28")      # epi-year 2025 week 1 starts 28 Dec 2024
RNG = np.random.default_rng(20261208)
N_BOOT = 2000


def wis(x: pd.DataFrame) -> np.ndarray:
    """Weighted interval score with the median and the 50/80/90/95% intervals (lower is better)."""
    y = x.y35.to_numpy(float)
    tot = 0.5 * np.abs(y - x["q0.5"].to_numpy(float))
    for a, lo, hi in ((0.05, "q0.025", "q0.975"), (0.1, "q0.05", "q0.95"), (0.2, "q0.1", "q0.9"), (0.5, "q0.25", "q0.75")):
        lo_, hi_ = x[lo].to_numpy(float), x[hi].to_numpy(float)
        tot += (a / 2) * ((hi_ - lo_) + (2 / a) * np.clip(lo_ - y, 0, None) + (2 / a) * np.clip(y - hi_, 0, None))
    return tot / 4.5


def boot_ratio(num: pd.Series, den: pd.Series, by: pd.Series) -> list[float]:
    g = pd.DataFrame({"n": num, "d": den}).groupby(by.values).sum()
    idx = RNG.integers(0, len(g), (N_BOOT, len(g)))
    n, d = g.n.to_numpy()[idx].sum(1), g.d.to_numpy()[idx].sum(1)
    return [round(float(v), 3) for v in np.percentile(n / d, [2.5, 97.5])]


def boot_mean_diff(diff: pd.Series, by: pd.Series) -> list[float]:
    g = pd.DataFrame({"s": diff, "c": 1.0}).groupby(by.values).sum()
    idx = RNG.integers(0, len(g), (N_BOOT, len(g)))
    v = g.s.to_numpy()[idx].sum(1) / g.c.to_numpy()[idx].sum(1)
    return [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]


def load() -> pd.DataFrame:
    from app.services.finals_service import finals_service
    m = finals_service._oof().copy()
    m = m[pd.to_datetime(m.issue_start) < LOCK]
    for n in ("B0", "B1", "B2"):
        b = pd.read_parquet(OOF / f"oof_{n}.parquet")
        m = m.merge(b[["t", "rdhs", "pE", "mu"]].rename(columns={"pE": f"pE_{n}", "mu": f"mu_{n}"}), on=["t", "rdhs"], how="left")
    return m


def section_wis(m: pd.DataFrame) -> dict:
    bl = m[m.y35.notna() & m.mu.notna() & m["q0.5"].notna()][["t", "rdhs", "year", "y35"] + [c for c in m.columns if c.startswith("q0.")]].copy()
    bl["w"] = wis(bl)
    rows = [{"model": "LeptoWatch blend", "wis": round(float(bl.w.mean()), 3), "wis_2019_2024": round(float(bl.w[bl.year >= 2019].mean()), 3)}]
    vs = {}
    for n, lab in (("B2", "B2 rainfall-only model"), ("B1", "B1 seasonal average"), ("B0", "B0 same weeks last year")):
        b = pd.read_parquet(OOF / f"oof_{n}.parquet")
        b = b[b.y35.notna() & b.mu.notna()].copy()
        b["wb"] = wis(b)
        x = bl.merge(b[["t", "rdhs", "wb"]], on=["t", "rdhs"])
        rows.append({"model": lab, "wis": round(float(x.wb.mean()), 3), "wis_2019_2024": round(float(x.wb[x.year >= 2019].mean()), 3)})
        vs[n] = {"gain": round(float((x.wb - x.w).mean()), 3), "gain_ci95": boot_mean_diff(x.wb - x.w, x.t),
                 "relative": round(float(1 - x.w.mean() / x.wb.mean()), 3), "n": int(len(x))}
    for fname, lab in (("oof_A_rainfall_staging.parquet", "Detector A + rainfall (live)"), ("oof_B_rainfall_staging.parquet", "Detector B + rainfall (live)")):
        p = STAGE / fname
        if p.exists():
            r = pd.read_parquet(p)
            r = r[r.y35.notna() & r.mu.notna() & (pd.to_datetime(r.issue_start) < LOCK)]
            rows.append({"model": lab, "wis": round(float(wis(r).mean()), 3), "wis_2019_2024": round(float(wis(r[r.year >= 2019]).mean()), 3)})
    return {"rows": sorted(rows, key=lambda r: r["wis"]), "blend_vs": vs, "n": int(len(bl))}


def section_matched(m: pd.DataFrame) -> dict:
    out = {}
    for lab, y0 in (("2012-2024", 2012), ("2019-2024", 2019)):
        e = m[(m.year >= y0) & m.surgeE.notna() & m.pE.notna() & m.pE_B2.notna()].copy()
        y = e.surgeE == 1
        ay = int(e.groupby("rdhs").year.nunique().sum())
        w = e.tier_rank >= 1
        rec = float((w & y).sum() / y.sum())
        res = {"recall": round(rec, 3), "area_years": ay, "base_rate": round(float(y.mean()), 3),
               "LeptoWatch Watch+": {"precision": round(float((w & y).sum() / w.sum()), 3), "false_alarms_per_area_year": round(float((w & ~y).sum() / ay), 1)}}
        fa = {"LeptoWatch": (w & ~y).astype(int)}
        for n, name in (("B2", "B2 rainfall-only"), ("B1", "B1 seasonal average"), ("B0", "B0 same weeks last year")):
            thr = float(np.quantile(e.loc[y, f"pE_{n}"], 1 - rec))
            wb = e[f"pE_{n}"] >= thr
            res[name] = {"precision": round(float((wb & y).sum() / wb.sum()), 3), "false_alarms_per_area_year": round(float((wb & ~y).sum() / ay), 1)}
            fa[n] = (wb & ~y).astype(int)
        red = 1 - fa["LeptoWatch"].sum() / fa["B2"].sum()
        lo, hi = boot_ratio(fa["LeptoWatch"], fa["B2"], e.t)
        res["false_alarm_reduction_vs_B2"] = round(float(red), 3)
        res["false_alarm_reduction_vs_B2_ci95"] = [round(1 - hi, 3), round(1 - lo, 3)]
        res["auc"] = {k: round(float(roc_auc_score(y, e[c])), 3) for k, c in (("LeptoWatch", "pE"), ("B2", "pE_B2"), ("B1", "pE_B1"), ("B0", "pE_B0"))}
        res["brier"] = {k: round(float(((e[c] - y) ** 2).mean()), 4) for k, c in (("LeptoWatch", "pE"), ("B2", "pE_B2"))}
        out[lab] = res
    return out


def section_watch(m: pd.DataFrame) -> dict:
    e = m[(m.year >= 2019) & m.surgeE.notna() & m.pE.notna()].copy()
    y = e.surgeE == 1
    ay = int(e.groupby("rdhs").year.nunique().sum())

    def row(name, w):
        tp = int((w & y).sum())
        return {"option": name, "recall": round(tp / int(y.sum()), 3), "precision": round(tp / max(int(w.sum()), 1), 3),
                "false_alarms_per_area_year": round(float((w & ~y).sum() / ay), 1)}

    curve = [row("Watch (now: P >= 0.40 or rule layer)", e.tier_rank >= 1)]
    curve += [row(f"P >= {t:.2f}", e.pE >= t) for t in (0.45, 0.50, 0.55)]
    curve.append(row("Advisory (P >= 0.60)", e.tier_rank >= 2))
    e = e.sort_values(["rdhs", "t"])
    prev = e.groupby("rdhs").pE.shift(1)
    persist = row("Watch two weeks running", (e.pE >= 0.40) & (prev >= 0.40))
    e["rk"] = e.groupby("t").pE.rank(ascending=False, method="first")
    top = [{"top_k": k, "precision": round(float(e.loc[e.rk <= k, "surgeE"].mean()), 3)} for k in (3, 5, 8)]
    fa = e[(e.tier_rank >= 1) & (e.surgeE == 0)]
    r = fa.y35 / fa.thrE35
    # rolling recalibration (Platt on earlier years), threshold re-chosen on the 3 years before: tried and rejected
    from sklearn.linear_model import LogisticRegression
    d = m[m.pE.notna() & m.surgeE.notna()].copy()
    d["lp"] = np.log(d.pE.clip(1e-4, 1 - 1e-4) / (1 - d.pE.clip(1e-4, 1 - 1e-4)))
    parts = []
    for yr in range(2019, 2025):
        tr, te = d[(d.year < yr) & (d.year >= 2012)], d[d.year == yr].copy()
        lr = LogisticRegression().fit(tr[["lp"]], tr.surgeE, sample_weight=np.where(tr.year >= yr - 3, 3.0, 1.0))
        te["pc"] = lr.predict_proba(te[["lp"]])[:, 1]
        parts.append(te)
    pc = pd.concat(parts)
    return {"period": "2019-2024", "base_rate": round(float(y.mean()), 3), "curve": curve, "persistence": persist,
            "queue_top_k": top,
            "false_alarms_near_miss": {"n": int(len(fa)), "share_at_least_half_of_surge_level": round(float((r >= 0.5).mean()), 3),
                                       "share_at_least_75pct": round(float((r >= 0.75).mean()), 3)},
            "recalibration_tried": {"brier_raw": round(float(((pc.pE - pc.surgeE) ** 2).mean()), 4),
                                    "brier_recalibrated": round(float(((pc.pc - pc.surgeE) ** 2).mean()), 4),
                                    "verdict": "rejected: no better than the current probabilities"}}


def section_tail(m: pd.DataFrame) -> dict:
    d = m[m.y35.notna() & m.mu.notna() & (m.year >= 2012)].copy()
    e = d[d.year >= 2013].copy()
    cut = float(e.y35.quantile(0.9))
    top = e.y35 >= cut
    # tail fix 1 tried: rolling Poisson recalibration of the mean (fitted on earlier years only)
    d["lmu"], d["lnow"], d["pEf"] = np.log1p(d.mu), np.log1p(d.nowcast_last3.fillna(0)), d.pE.fillna(d.pE.mean())
    for yr in range(2013, 2025):
        tr, te = d[d.year < yr], d.year == yr
        pr = PoissonRegressor(alpha=1e-4, max_iter=500).fit(tr[["lmu", "lnow", "pEf"]], tr.y35, sample_weight=np.where(tr.year >= yr - 4, 2.0, 1.0))
        d.loc[te, "mu_recal"] = pr.predict(d.loc[te, ["lmu", "lnow", "pEf"]])
    # tail fix 2 tried: upper bound widened per forecast level (Mondrian conformal, earlier years only)
    d["lvl"] = pd.qcut(np.log1p(d.mu), 5, labels=False)
    for yr in range(2013, 2025):
        tr, te = d[d.year < yr], d.year == yr
        adj = (np.log1p(tr.y35) - np.log1p(tr["q0.9"])).groupby(tr.lvl).quantile(0.9).clip(lower=0)
        d.loc[te, "hi_lvl"] = np.expm1(np.log1p(d.loc[te, "q0.9"]) + d.loc[te, "lvl"].map(adj).fillna(0))
    e = d[d.year >= 2013]
    top = e.y35 >= cut
    return {
        "top_decile_cut": cut, "n_top": int(top.sum()), "years": "2013-2024",
        "mean_actual_top": round(float(e.loc[top, "y35"].mean()), 1), "mean_forecast_top": round(float(e.loc[top, "mu"].mean()), 1),
        "flagged_watch_or_higher_top": round(float((e.loc[top, "tier_rank"] >= 1).mean()), 3),
        "flagged_advisory_or_higher_top": round(float((e.loc[top, "tier_rank"] >= 2).mean()), 3),
        "flagged_watch_or_higher_all": round(float((e.tier_rank >= 1).mean()), 3),
        "upper_975_covers_top": round(float((e.loc[top, "q0.975"] >= e.loc[top, "y35"]).mean()), 3),
        "upper_975_covers_all": round(float((e["q0.975"] >= e.y35).mean()), 3),
        "range_hi_covers_top": round(float((e.loc[top, "hi"] >= e.loc[top, "y35"]).mean()), 3),
        "recalibrated_mean": {"mae_before": round(float((e.mu - e.y35).abs().mean()), 3), "mae_after": round(float((e.mu_recal - e.y35).abs().mean()), 3),
                              "top_forecast_after": round(float(e.loc[top, "mu_recal"].mean()), 1),
                              "verdict": "rejected: raises the big weeks a little but makes the overall error worse"},
        "level_conformal_upper": {"cover_all_before": round(float((e["q0.9"] >= e.y35).mean()), 3), "cover_all_after": round(float((e.hi_lvl >= e.y35).mean()), 3),
                                  "cover_top_before": round(float((e.loc[top, "q0.9"] >= e.loc[top, "y35"]).mean()), 3),
                                  "cover_top_after": round(float((e.loc[top, "hi_lvl"] >= e.loc[top, "y35"]).mean()), 3),
                                  "extra_width_cases": round(float((e.hi_lvl - e["q0.9"]).mean()), 2),
                                  "verdict": "small gain; not switched on before the finals so the live ranges stay as validated"},
    }


def section_stale() -> dict:
    out = {}
    for det in ("A", "B"):
        a = pd.read_parquet(STAGE / f"oof_{det}_rainfall_staging.parquet")
        b = pd.read_parquet(OOF / f"backtest_{det}_lag_13w.parquet")
        x = a.merge(b[["t", "rdhs", "mu", "pE"]], on=["t", "rdhs"], suffixes=("", "_13"))
        x = x[x.y35.notna() & x.mu.notna() & x.mu_13.notna() & (pd.to_datetime(x.issue_start) < LOCK)]
        s = x[x.surgeE.notna()]
        out[det] = {"mae_fresh": round(float((x.mu - x.y35).abs().mean()), 3), "mae_5w_staler": round(float((x.mu_13 - x.y35).abs().mean()), 3),
                    "auc_fresh": round(float(roc_auc_score(s.surgeE, s.pE.fillna(0))), 3), "auc_5w_staler": round(float(roc_auc_score(s.surgeE, s.pE_13.fillna(0))), 3),
                    "n": int(len(x))}
    return {"what": "Case data 13 weeks old instead of the usual 8 (5 weeks staler), same issue weeks 2012-2024", **out}


def main() -> None:
    m = load()
    res = {"generated": dt.datetime.now().isoformat(timespec="seconds"),
           "scope": "Out-of-fold (rolling-origin) forecasts, issue weeks 2012-2024. The 2025+ locked test is not read.",
           "wis": section_wis(m), "matched_recall": section_matched(m), "watch": section_watch(m),
           "tail": section_tail(m), "stale": section_stale()}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    print("saved", OUT)


if __name__ == "__main__":
    main()
