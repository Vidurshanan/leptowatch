"""Evaluation pack: the Section 9 measures of the proposal that the Proof tab did not yet show.

    python scripts/evaluation_pack.py [--flood-features PATH]

All from out-of-fold (rolling-origin) backtest forecasts, issue weeks 2012/13-2024; the 2025+ locked
test is not read. Writes data/staging/model_experiments/evaluation_pack.json and miss_log.csv.

  1. Each detector alone and in combination (A, B, C rule layer, D post-flood trigger, the blend, tiers)
  2. Recall, precision and false alarms per district, and by climate zone (wet / intermediate / dry)
  3. Interval coverage by district and by horizon (+3-5 and, if run, +1-2)
  4. Abstention: error on weeks the system would have marked Unverified against weeks it forecast
  5. Miss log: every surge episode not flagged by its onset, with a rule-based cause
  6. Detector D (post-flood trigger): radar version in the two pilot districts, and a national
     rainfall-extreme proxy, each scored alone and added to the tiers

Climate zones are fixed a priori from Sri Lanka's standard agro-climatic zones (district level,
approximate), not chosen from the results.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
os.environ.setdefault("LW_AUTO_REFRESH", "0")
os.environ.setdefault("LW_DATA_ROOT", str(ROOT / "data" / "pipeline"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

EXP = ROOT / "data" / "staging" / "model_experiments"
LOCK = pd.Timestamp("2024-12-28")
ZONES = {
    "wet": ["Colombo", "Gampaha", "Kalutara", "Galle", "Matara", "Ratnapura", "Kegalle"],
    "intermediate": ["Kandy", "Nuwara Eliya", "Matale", "Badulla", "Kurunegala"],
    "dry": ["Anuradhapura", "Polonnaruwa", "Jaffna", "Kilinochchi", "Mannar", "Mullaitivu", "Vavuniya",
            "Trincomalee", "Batticaloa", "Ampara", "Kalmunai", "Hambantota", "Monaragala", "Puttalam"],
}
ZONE_OF = {d: z for z, ds in ZONES.items() for d in ds}
TAU_WATCH = 0.40


def alert_stats(e: pd.DataFrame, flag: pd.Series) -> dict:
    y = e.surgeE == 1
    ay = max(int(e.groupby("rdhs").year.nunique().sum()), 1)
    tp, fp = int((flag & y).sum()), int((flag & ~y).sum())
    return {"recall": round(tp / max(int(y.sum()), 1), 3), "precision": round(tp / max(tp + fp, 1), 3),
            "false_alarms_per_area_year": round(fp / ay, 1), "alerts_per_area_year": round(float(flag.sum()) / ay, 1),
            "surge_weeks": int(y.sum())}


def episodes(e: pd.DataFrame, flag: pd.Series) -> dict:
    d = e.assign(_f=flag.values).sort_values(["rdhs", "t"])
    d["onset"] = (d.surgeE == 1) & (d.groupby("rdhs").surgeE.shift(fill_value=0) == 0)
    caught = []
    for s in d[d.onset].itertuples():
        w = d[(d.rdhs == s.rdhs) & (d.t >= s.t - 2) & (d.t <= s.t)]
        caught.append(bool(w._f.any()))
    return {"episodes": len(caught), "caught_by_onset": round(float(np.mean(caught)), 3) if caught else None}


def wis(x: pd.DataFrame) -> np.ndarray:
    y = x.y35.to_numpy(float)
    tot = 0.5 * np.abs(y - x["q0.5"].to_numpy(float))
    for a, lo, hi in ((0.05, "q0.025", "q0.975"), (0.1, "q0.05", "q0.95"), (0.2, "q0.1", "q0.9"), (0.5, "q0.25", "q0.75")):
        l_, h_ = x[lo].to_numpy(float), x[hi].to_numpy(float)
        tot += (a / 2) * ((h_ - l_) + (2 / a) * np.clip(l_ - y, 0, None) + (2 / a) * np.clip(y - h_, 0, None))
    return tot / 4.5


def rain_proxy_d(f: pd.DataFrame) -> pd.Series:
    """National post-flood proxy: in cultivation weeks, 4-week rain at least 2 SD above that district's
    usual level for the time of year (SD from earlier weeks only); holds for 3 weeks. Pre-specified, not tuned."""
    f = f.sort_values(["rdhs", "t"])
    sd = f.groupby("rdhs").rain_4w_anom.transform(lambda s: s.expanding(min_periods=104).std().shift(1))
    z = f.rain_4w_anom / sd
    fire = ((f.cultivation_window == 1) & (z >= 2.0)).astype(int)
    held = fire.groupby(f.rdhs).transform(lambda s: s.rolling(3, min_periods=1).max())
    return pd.Series(held.values, index=f.set_index(["t", "rdhs"]).index, name="Drain_fire")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--flood-features", default=None,
                    help="feature table with rain and the pilot radar flood columns (pflood_*); default: data/processed/features.parquet")
    a = ap.parse_args()
    from app.services.finals_service import finals_service
    from leptowatch.models import detectors as D

    m = finals_service._oof().copy()
    m = m[pd.to_datetime(m.issue_start) < LOCK]
    m["zone"] = m.rdhs.map(ZONE_OF)
    oof = EXP / "oof"
    for n in ("B2",):
        b = pd.read_parquet(oof / f"oof_{n}.parquet")
        m = m.merge(b[["t", "rdhs", "mu", "pE"]].rename(columns={"mu": f"mu_{n}", "pE": f"pE_{n}"}), on=["t", "rdhs"], how="left")
    for n, p in (("A", ROOT / "data/staging/model_readiness/oof_A_rainfall_staging.parquet"),
                 ("B", ROOT / "data/staging/model_readiness/oof_B_rainfall_staging.parquet")):
        b = pd.read_parquet(p)
        m = m.merge(b[["t", "rdhs", "pE"]].rename(columns={"pE": f"pE_{n}"}), on=["t", "rdhs"], how="left")

    ff = pd.read_parquet(a.flood_features or ROOT / "data" / "processed" / "features.parquet")
    have_rain = ff.rain_4w_anom.notna().mean() > 0.5
    if "pflood_max2w_ratio" in ff and ff.pflood_max2w_ratio.notna().any():
        ff["Dradar_fire"] = D.DetectorD().predict(ff)["fire"].values
    else:
        ff["Dradar_fire"] = 0
    extra = ff[["t", "rdhs", "Dradar_fire", "rain_4w_anom", "c_l0", "c_l1", "c_l2", "c_l3", "n_ref_years", "c_last4", "thrE_now"]].copy()
    if have_rain:
        extra = extra.merge(rain_proxy_d(ff).reset_index(), on=["t", "rdhs"], how="left")
        sd = ff.sort_values(["rdhs", "t"]).groupby("rdhs").rain_4w_anom.transform(lambda s: s.expanding(min_periods=104).std().shift(1))
        extra["rain_z"] = (ff.sort_values(["rdhs", "t"]).rain_4w_anom / sd).reindex(extra.index)
    else:
        extra["Drain_fire"], extra["rain_z"] = 0, np.nan
    m = m.merge(extra.rename(columns={c: f"f_{c}" for c in ("c_last4", "thrE_now", "c_l0", "c_l1", "c_l2", "c_l3")}), on=["t", "rdhs"], how="left")

    out: dict = {"scope": "Out-of-fold (rolling-origin) forecasts, pre-2025 only; the 2025+ locked test is not read.",
                 "zones": ZONES, "tau_watch": TAU_WATCH, "rain_available": bool(have_rain)}

    # 1. detectors alone and combined
    det = {}
    for per, y0 in (("2013-2024", 2013), ("2019-2024", 2019)):
        e = m[(m.year >= y0) & m.surgeE.notna() & m.pE.notna()].copy()
        flags = {
            "Detector A alone (P >= 0.40)": e.pE_A >= TAU_WATCH,
            "Detector B alone (P >= 0.40)": e.pE_B >= TAU_WATCH,
            "Blend alone (P >= 0.40)": e.pE >= TAU_WATCH,
            "Rule layer C alone": e.C_fire == 1,
            "Post-flood proxy D (rainfall extreme) alone": e.Drain_fire == 1,
            "B2 rainfall-only as alert rule (P >= 0.40)": e.pE_B2 >= TAU_WATCH,
            "Tiers without D: blend + C (Watch or higher)": (e.pE >= TAU_WATCH) | (e.C_fire == 1),
            "Tiers in use: blend + C + D (Watch or higher)": e.tier_rank >= 1,
        }
        det[per] = {k: {**alert_stats(e, v.fillna(False)), **episodes(e, v.fillna(False))} for k, v in flags.items()}
    out["detectors"] = det
    pil = m[m.rdhs.isin(["Kurunegala", "Ratnapura"]) & (m.year >= 2019) & m.surgeE.notna()]
    out["detector_D_radar_pilot"] = {
        "districts": ["Kurunegala", "Ratnapura"], "years": "2019-2024",
        "weeks_fired": int(pil.Dradar_fire.sum()), "weeks": int(len(pil)),
        "alone": alert_stats(pil, pil.Dradar_fire == 1),
        "tiers": {**alert_stats(pil, pil.tier_rank >= 1), **episodes(pil, pil.tier_rank >= 1)},
        "tiers_plus_radar_D": {**alert_stats(pil, (pil.tier_rank >= 1) | (pil.Dradar_fire == 1)),
                               **episodes(pil, (pil.tier_rank >= 1) | (pil.Dradar_fire == 1))},
        "note": "Radar exists for these two districts only (frozen rule z <= -1.5, VV <= -16 dB); "
                "D fires in cultivation weeks when 2-week paddy wetness is at least 2x its usual level."}

    # 2. per district and per zone (2019-2024 for alerts; 2012-2024 for error)
    e = m[(m.year >= 2019) & m.surgeE.notna()]
    out["by_district"] = {r: {**alert_stats(g, g.tier_rank >= 1), "zone": ZONE_OF.get(r)} for r, g in e.groupby("rdhs")}
    k = m[m.y35.notna() & m["q0.5"].notna()].copy()
    k["wis"] = wis(k)
    zone = {}
    for z, g in k.groupby("zone"):
        gs = e[e.zone == z]
        zone[z] = {"districts": len(ZONES[z]), "forecasts": int(len(g)),
                   "mae": round(float((g.mu - g.y35).abs().mean()), 3),
                   "mae_B2": round(float((g.mu_B2 - g.y35).abs().mean()), 3),
                   "wis": round(float(g.wis.mean()), 3),
                   "coverage_80": round(float(((g.lo <= g.y35) & (g.y35 <= g.hi)).mean()), 3),
                   "brier": round(float(((gs.pE - gs.surgeE) ** 2).mean()), 4),
                   "watch_2019_2024": alert_stats(gs, gs.tier_rank >= 1)}
    out["by_zone"] = zone

    # 3. coverage by district and horizon
    cov = {r: round(float(((g.lo <= g.y35) & (g.y35 <= g.hi)).mean()), 3) for r, g in k.groupby("rdhs")}
    out["coverage_by_district"] = cov
    out["coverage_by_district_outside_70_90"] = {r: v for r, v in cov.items() if v < 0.70 or v > 0.90}
    hz = {"+3 to +5": round(float(((k.lo <= k.y35) & (k.y35 <= k.hi)).mean()), 3)}
    h12 = EXP / "oof_h12.parquet"
    if h12.exists():
        h = pd.read_parquet(h12)
        h = h[h.y35.notna()]
        hz["+1 to +2"] = round(float(((h.lo <= h.y35) & (h.y35 <= h.hi)).mean()), 3)
    out["coverage_by_horizon"] = hz

    # 4. abstention: weeks whose two latest published case weeks were missing (reports held or not
    #    reported) would have had inputs older than the lag + 2-week limit -> Unverified.
    k["stale"] = k.f_c_l0.isna() & k.f_c_l1.isna()
    st, fr = k[k.stale], k[~k.stale]
    out["abstention"] = {
        "rule": "Unverified if the two newest published case weeks are missing (inputs older than the publication lag + 2 weeks)",
        "weeks_unverified": int(len(st)), "weeks_forecast": int(len(fr)),
        "mae_unverified": round(float((st.mu - st.y35).abs().mean()), 3) if len(st) else None,
        "mae_forecast": round(float((fr.mu - fr.y35).abs().mean()), 3),
        "relative_error_unverified": round(float(((st.mu - st.y35).abs() / (st.y35 + 1)).mean()), 3) if len(st) else None,
        "relative_error_forecast": round(float(((fr.mu - fr.y35).abs() / (fr.y35 + 1)).mean()), 3),
        "wis_unverified": round(float(st.wis.mean()), 3) if len(st) else None, "wis_forecast": round(float(fr.wis.mean()), 3)}
    stale_json = EXP / "mitigations.json"
    if stale_json.exists():
        out["abstention"]["five_weeks_staler_case_data"] = json.loads(stale_json.read_text()).get("stale")

    # 5. miss log (2013-2024): surge episodes with no Watch or higher in the 3 issue weeks up to onset
    d = m[(m.year >= 2013) & m.surgeE.notna()].sort_values(["rdhs", "t"]).copy()
    d["onset"] = (d.surgeE == 1) & (d.groupby("rdhs").surgeE.shift(fill_value=0) == 0)
    rows = []
    for s in d[d.onset].itertuples():
        w = d[(d.rdhs == s.rdhs) & (d.t >= s.t - 2) & (d.t <= s.t)]
        if (w.tier_rank >= 1).any():
            continue
        late = d[(d.rdhs == s.rdhs) & (d.t > s.t) & (d.t <= s.t + 3)]
        caught_late = bool((late.tier_rank >= 1).any())
        miss_c = int(np.sum([pd.isna(getattr(s, f"f_c_l{i}")) for i in range(4)]))
        if miss_c >= 2:
            cause = "data failure: 2 or more of the 4 newest published case weeks missing (held or unreported)"
        elif pd.notna(s.thrE35) and s.thrE35 < 3:
            cause = "small numbers: surge level under 3 cases, so one or two extra cases make a surge"
        elif pd.notna(s.y35) and pd.notna(s.thrE35) and s.y35 <= 1.2 * s.thrE35:
            cause = "borderline: cases ended within 20% of the surge level"
        elif pd.notna(s.f_c_last4) and pd.notna(s.f_thrE_now) and s.f_c_last4 < 0.5 * s.f_thrE_now and (s.pE or 0) < 0.25:
            cause = "abrupt rise from a quiet baseline: unmeasured driver (no signal in cases or inputs beforehand)"
        elif pd.notna(getattr(s, "rain_z", np.nan)) and s.rain_z >= 1.0:
            cause = "model error: heavy rain beforehand that the model under-weighted"
        else:
            cause = "model error: probability stayed below the Watch threshold"
        rows.append({"rdhs": s.rdhs, "zone": ZONE_OF.get(s.rdhs), "onset_issue_week": str(pd.Timestamp(s.issue_start).date()),
                     "year": int(s.year), "actual_3wk": float(s.y35), "surge_level": round(float(s.thrE35), 1),
                     "max_probability_before_onset": round(float(w.pE.max()), 3) if w.pE.notna().any() else None,
                     "caught_late_within_3_weeks": caught_late, "cause": cause})
    ml = pd.DataFrame(rows)
    ml.to_csv(EXP / "miss_log.csv", index=False)
    n_ep = int(d.onset.sum())
    out["miss_log"] = {"episodes": n_ep, "missed": int(len(ml)), "missed_share": round(len(ml) / max(n_ep, 1), 3),
                       "caught_late_within_3_weeks": int(ml.caught_late_within_3_weeks.sum()) if len(ml) else 0,
                       "by_cause": ml.cause.value_counts().to_dict() if len(ml) else {},
                       "by_zone": ml.zone.value_counts().to_dict() if len(ml) else {}, "file": "data/staging/model_experiments/miss_log.csv"}
    (EXP / "evaluation_pack.json").write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
