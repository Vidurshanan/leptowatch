"""Services behind the three-screen finals dashboard: This week, Proof, Data.

* now()      live forecast for every RDHS area for an issue week, computed on request with the frozen
             model bundle, the ordered alert rules and the input-age watchdog.
* district() one area in depth: case history against its seasonal threshold, the forecast, the
             reasons, rainfall against normal, and how old each input is.
* proof()    what the backtest shows (out-of-fold, pre-2025 only; the locked test is never read).
* replay()   week-by-week alerts in a past season next to what actually happened.
* sources()  where each input comes from, how it is gathered, how fresh it is.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pickle
from pathlib import Path
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app import pkgpath  # noqa: F401
from app.config import settings
from app.live import openmeteo_env as om
from app.live.calendar import current_week_start

# Alert thresholds documented in docs/MODEL_STATUS.md (tuned on the pre-2025 backtest, frozen).
THRESHOLDS = {"tau_watch": 0.40, "tau_advisory": 0.60, "tau_warning": 0.70}
MAX_AGE = {"cases": 63, "rain": 10, "soil": 14, "radar": 16}
CASE_LAG_WEEKS = 8
LOCKED_FROM = "2025-01-01"
TIER_ORDER = ["None", "Watch", "Advisory", "Warning"]
CASE_SLACK_DAYS = 14  # reports are uploaded in bursts, often 2-3 weeks apart


def case_age_limit() -> tuple[int, str]:
    """Oldest acceptable case data, in days, measured from how late the WER is actually published.

    The audit records the median upload lag of the last two years (end of data week -> PDF upload).
    A system that is fully up to date can never be fresher than that, so the limit is that lag plus
    two weeks of slack for irregular uploads; never tighter than the original 63 days."""
    import math
    import os
    p = Path(os.environ.get("LW_DATA_ROOT", settings.leptowatch_root / "data" / "pipeline")) / "interim" / "audit_summary.json"
    basis = ""
    try:
        lag_w = float(json.loads(p.read_text())["median_upload_lag_weeks_last_2_years"])
        if math.isnan(lag_w):
            raise ValueError
    except Exception:  # noqa: BLE001
        # hosts without the PDF pipeline (Render) use the committed snapshot of the same audit figure
        snap = settings.leptowatch_root / "data" / "live" / "case_freshness.json"
        try:
            js = json.loads(snap.read_text())
            lag_w = float(js["median_upload_lag_weeks_last_2_years"])
            if math.isnan(lag_w):
                raise ValueError
            basis = f" (WER audit snapshot of {str(js.get('written_at', ''))[:10]})"
        except Exception:  # noqa: BLE001
            return MAX_AGE["cases"], "default 63 days (no WER audit on disk)"
    lim = max(MAX_AGE["cases"], math.ceil(lag_w * 7) + CASE_SLACK_DAYS)
    return lim, f"median WER publication lag {lag_w:g} weeks + {CASE_SLACK_DAYS} days slack{basis}"


def _limit(src: str) -> int:
    return case_age_limit()[0] if src == "cases" else MAX_AGE[src]


def _f(x: Any, nd: int = 3) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if (np.isnan(v) or np.isinf(v)) else round(v, nd)


def _date(x: Any) -> str | None:
    if x is None or (isinstance(x, float) and np.isnan(x)) or pd.isna(x):
        return None
    return str(pd.Timestamp(x).date())


class FinalsService:
    def __init__(self) -> None:
        self._features: pd.DataFrame | None = None
        self._features_mtime: float | None = None
        self._cases: pd.DataFrame | None = None
        self._bundle: dict | None = None
        self._now_cache: dict[tuple, dict] = {}

    # ------------------------------------------------------------------ loading
    def features(self) -> pd.DataFrame:
        p = settings.features_path
        m = p.stat().st_mtime if p.exists() else None
        if self._features is None or m != self._features_mtime:
            df = pd.read_parquet(p)
            df["issue_start"] = pd.to_datetime(df["issue_start"])
            self._features, self._features_mtime = df, m
            self._now_cache.clear()
        return self._features

    def cases(self) -> pd.DataFrame:
        if self._cases is None:
            c = pd.read_csv(settings.cases_processed_path)
            c["week_start"] = pd.to_datetime(c["week_start"])
            self._cases = c
        return self._cases

    def bundle(self) -> dict:
        if self._bundle is None:
            with open(settings.bundle_path, "rb") as fh:
                self._bundle = pickle.load(fh)
        return self._bundle

    def reload(self) -> None:
        self._features = self._cases = None
        self._now_cache.clear()

    # ------------------------------------------------------------------ calendar
    def issue_weeks(self) -> dict:
        f = self.features()
        weeks = sorted(f.issue_start.dt.date.unique())
        cur = current_week_start()
        latest = max(w for w in weeks if w <= cur) if any(w <= cur for w in weeks) else weeks[-1]
        last_case = self.latest_case_week()
        return {"current_week": str(cur), "latest_issue_week": str(latest),
                "latest_accepted_case_week": _date(last_case),
                "replay_seasons": list(range(2012, 2025)),
                "locked_test_from": LOCKED_FROM}

    def latest_case_week(self, as_of: pd.Timestamp | None = None) -> pd.Timestamp | None:
        c = self.cases()
        ok = c[c.status.astype(str).str.lower() == "ok"]
        if as_of is not None:
            ok = ok[ok.week_start + pd.Timedelta(days=6) < as_of]
        return ok.week_start.max() if len(ok) else None

    # ------------------------------------------------------------------ freshness
    def input_ages(self, issue: pd.Timestamp) -> dict[str, dict]:
        """Age of each input on the issue date (days since the end of the newest observation)."""
        out: dict[str, dict] = {}
        # what a forecaster could see on the issue date: accepted reports for weeks that ended before it,
        # and (for past issue weeks) nothing newer than the typical publication lag
        lc = self.latest_case_week(as_of=issue + pd.Timedelta(days=1))
        lag_cut = issue - pd.Timedelta(weeks=CASE_LAG_WEEKS)
        if lc is not None and lc > lag_cut:
            c = self.cases()
            ok = c[(c.status.astype(str).str.lower() == "ok") & (c.week_start <= lag_cut)]
            lc = ok.week_start.max() if len(ok) else lc
        if lc is not None:
            age = (issue - (lc + pd.Timedelta(days=6))).days
            out["cases"] = {"last": _date(lc + pd.Timedelta(days=6)), "age_days": int(age),
                            "limit_days": _limit("cases"), "ok": age <= _limit("cases"), "used_by_model": True,
                            "limit_basis": case_age_limit()[1],
                            "note": (f"Newest accepted week in the published WER reports: {_date(lc)} to "
                                     f"{_date(lc + pd.Timedelta(days=6))}. The WER appears about 9 weeks after the "
                                     "week it covers, so this is the latest available, not a missed update.")}
        else:
            out["cases"] = {"last": None, "age_days": None, "limit_days": _limit("cases"), "ok": False,
                            "used_by_model": True}
        env = om.load_cache()
        obs = env[(env.kind == "observed")]
        for src, col, used in (("rain", "rain_mm", True), ("soil", "soil_m3m3", False)):
            o = obs[obs[col].notna() & (obs.date <= issue)]
            if len(o):
                last = o.date.max()
                age = (issue - last).days
                out[src] = {"last": _date(last), "age_days": int(age), "limit_days": MAX_AGE[src],
                            "ok": age <= MAX_AGE[src], "used_by_model": used}
            else:
                out[src] = {"last": None, "age_days": None, "limit_days": MAX_AGE[src], "ok": False,
                            "used_by_model": used}
        fl = self.flood_series()
        if fl is not None and len(fl):
            f2 = fl[fl.date <= issue]
            last = f2.date.max() if len(f2) else None
            age = (issue - last).days if last is not None else None
            out["radar"] = {"last": _date(last), "age_days": age, "limit_days": MAX_AGE["radar"],
                            "ok": bool(age is not None and age <= MAX_AGE["radar"]), "used_by_model": False,
                            "note": "pilot districts only (Kurunegala, Ratnapura)"}
        return out

    @lru_cache(maxsize=1)
    def flood_series(self) -> pd.DataFrame | None:
        p = settings.flood_series_path
        if not p.exists():
            return None
        fl = pd.read_csv(p, usecols=["district", "date", "paddy_z15_t16", "paddy_obs"])
        fl["date"] = pd.to_datetime(fl["date"])
        return fl

    # ------------------------------------------------------------------ forecasting
    def _forecast_rows(self, issue: pd.Timestamp) -> pd.DataFrame:
        from leptowatch.models import detectors as D
        from leptowatch.pipeline import forecast_latest

        f = self.features()
        rows = f[f.issue_start == issue]
        if rows.empty:
            raise HTTPException(404, f"No feature rows for issue week {issue.date()}")
        t = int(rows.t.iloc[0])
        fc = forecast_latest(rows.copy(), self.bundle(), issue_t=t)
        c = D.DetectorC().predict(rows)
        fc["C_fire"] = c["fire"].values
        dflag = self.post_flood(issue)
        fc["D_fire"] = fc.rdhs.map(lambda r: int(dflag.get(r, {}).get("fire", False))).values
        fc["c_last4"] = rows["c_last4"].values
        fc["rain_4w_anom"] = rows["rain_4w_anom"].values
        return fc

    def post_flood(self, issue: pd.Timestamp) -> dict:
        """Detector D, national version (proposal Section 6): in paddy cultivation weeks, 4-week rain at least
        2 SD above the district's usual level for the time of year (SD from earlier weeks only) puts the district
        at Watch for 3 weeks. A rainfall-extreme proxy for flooding, because the radar index covers 2 pilot
        districts only. Pre-specified, not tuned; scored in scripts/evaluation_pack.py."""
        f = self.features()
        if "rain_4w_anom" not in f or f.rain_4w_anom.notna().sum() == 0:
            return {}
        hist = f[(f.issue_start < issue) & f.rain_4w_anom.notna()]
        sd = hist.groupby("rdhs").rain_4w_anom.std()
        n = hist.groupby("rdhs").rain_4w_anom.count()
        recent = f[(f.issue_start <= issue) & (f.issue_start > issue - pd.Timedelta(weeks=3))]
        out = {}
        for r, g in recent.groupby("rdhs"):
            if n.get(r, 0) < 104 or not sd.get(r):
                continue
            z = g.rain_4w_anom / sd[r]
            hit = g[(g.cultivation_window == 1) & (z >= 2.0)]
            cur = g[g.issue_start == issue]
            out[r] = {"fire": bool(len(hit)), "by": "rain" if len(hit) else None, "rain_z": _f(float(z[cur.index].iloc[0]), 2) if len(cur) and cur.rain_4w_anom.notna().iloc[0] else None,
                      "since": str(hit.issue_start.min().date()) if len(hit) else None}
        # River arm: only if its test said use_in_D AND the team switches it on (LW_RIVER_IN_D=1). Off by default:
        # the 2013-24 result was borderline (recall +2.2 pts, combined precision 61.1% -> 60.4%, +0.5 false alarms).
        if os.environ.get("LW_RIVER_IN_D") == "1" and self.river_verdict().get("verdict") == "use_in_D":
            for r, v in self.river(issue).items():
                if v.get("high_now") and r in out and not out[r]["fire"]:
                    out[r].update(fire=True, by="river", since=str(issue.date()))
        return out

    def river(self, issue: pd.Timestamp) -> dict:
        """GloFAS river discharge near each district (app/live/glofas.py): context, plus a trigger only if
        scripts/river_link.py found it adds surges at acceptable precision (verdict 'use_in_D')."""
        try:
            from app.live import glofas
            return glofas.status(issue)
        except Exception:                                   # noqa: BLE001
            return {}

    def river_verdict(self) -> dict:
        p = settings.leptowatch_root / "data" / "staging" / "model_experiments" / "river_link.json"
        return json.loads(p.read_text()) if p.exists() else {"verdict": "not_tested"}

    def _h12_bundle(self):
        if not hasattr(self, "_h12"):
            p = settings.leptowatch_root / "data" / "staging" / "model_readiness" / "bundle_h12.pkl"
            self._h12 = None
            if p.exists():
                import pickle
                with open(p, "rb") as fh:
                    self._h12 = pickle.load(fh)
        return self._h12

    def imminent(self, issue: pd.Timestamp) -> dict:
        """Safety-net forecast for weeks +1 to +2 (scripts/horizon12.py): same detectors on the two-week target."""
        b = self._h12_bundle()
        if b is None or os.environ.get("LW_HIDE_H12") == "1":     # switch off if the laptop's soil scale differs from training
            return {}
        f = self.features()
        rows = f[f.issue_start == issue].copy()
        if rows.empty or "thrE12" not in rows:
            return {}
        rows["thrE35"], rows["thrH35"] = rows["thrE12"], rows["thrH12"]
        try:
            pa, pb = b["A"].predict(rows), b["B"].predict(rows)
        except Exception:                                   # noqa: BLE001 - never break the main forecast
            return {}
        mu = 0.5 * (pa.mu.values + pb.mu.values)
        lo = np.clip(0.5 * (pa["q0.1"].values + pb["q0.1"].values) - b["cqr_Q"], 0, None)
        hi = 0.5 * (pa["q0.9"].values + pb["q0.9"].values) + b["cqr_Q"]
        pE = 0.5 * (pa.pE.values + pb.pE.values)
        return {r: {"pE": _f(pe), "mu": _f(m_, 1), "lo": _f(l_, 1), "hi": _f(h_, 1), "thrE12": _f(t_, 1),
                    "weeks": [str((issue + pd.Timedelta(weeks=1)).date()), str((issue + pd.Timedelta(weeks=3) - pd.Timedelta(days=1)).date())]}
                for r, pe, m_, l_, h_, t_ in zip(rows.rdhs, pE, mu, lo, hi, rows.thrE12)}

    def moh_ranking(self, rdhs: str) -> dict:
        """Where to go first inside a district: MOH areas ranked by population on cropland x current wetness
        (proposal Sections 4 and 7.3). An exposure ranking, not a case forecast for each MOH area.
        Needs data/moh/moh_exposure.csv from scripts/gee_moh_exposure.py; otherwise lists the official MOH areas."""
        base = settings.leptowatch_root / "data" / "moh"
        geo = base / "moh_boundaries.geojson"
        if not geo.exists():
            return {"rdhs": rdhs, "status": "missing", "areas": []}
        if not hasattr(self, "_moh_geo"):
            self._moh_geo = json.loads(geo.read_text())
        mohs = [f["properties"] for f in self._moh_geo["features"] if f["properties"]["rdhs"] == rdhs]
        exp = base / "moh_exposure.csv"
        if not exp.exists():
            return {"rdhs": rdhs, "status": "pending", "n": len(mohs),
                    "areas": sorted(({"moh": m["moh"], "area_km2": m.get("area_km2")} for m in mohs), key=lambda x: x["moh"]),
                    "note": "Run scripts/gee_moh_exposure.py (Earth Engine: WorldCover cropland, WorldPop, ERA5-Land) to rank these areas."}
        e = pd.read_csv(exp)
        e = e[e.rdhs == rdhs].copy()
        fld = None
        try:
            fld = self.field_conditions(pd.Timestamp(self.issue_weeks()["latest_issue_week"])).get(rdhs)
        except Exception:                                   # noqa: BLE001
            pass
        # Soil wetness per MOH area: its own ERA5-Land value; if none (no land cell of the ~11 km grid inside a small
        # coastal or lagoon-side MOH area), a value from neighbouring cells (soil_anom_z_nearby, if the export has it);
        # else the district's own reading from This week. Never silently zero: the source is shown per row.
        own = e.soil_anom_z if "soil_anom_z" in e else pd.Series(np.nan, index=e.index)
        near = e.soil_anom_z_nearby if "soil_anom_z_nearby" in e else pd.Series(np.nan, index=e.index)
        dist_z = (fld or {}).get("z")
        z = own.copy()
        src = pd.Series(np.where(own.notna(), "MOH area", ""), index=e.index, dtype=object)
        m = z.isna() & near.notna()
        z[m], src[m] = near[m], "nearby cells"
        m = z.isna()
        if dist_z is not None:
            z[m], src[m] = float(dist_z), "district value"
        else:
            src[m] = "not available (treated as usual)"
        e["soil_source"] = src
        e["soil_used_z"] = z
        e["wetness"] = np.exp(0.5 * z.fillna(0).clip(-2, 3))          # 1 = usual; about 2.7 at +2 SD
        tot = e.pop_on_cropland.sum() or 1.0
        e["exposure_share"] = e.pop_on_cropland / tot
        e["score"] = e.exposure_share * e.wetness
        e = e.sort_values("score", ascending=False)
        return {"rdhs": rdhs, "status": "ranked", "n": len(e), "computed_at": str(e.computed_at.iloc[0]) if len(e) else None,
                "wetness_window": str(e.wetness_window.iloc[0]) if len(e) and "wetness_window" in e else None,
                "areas": [{"moh": r.moh, "population": int(r.population), "cropland_ha": round(float(r.cropland_ha)),
                           "pop_on_cropland": int(r.pop_on_cropland), "soil_anom_z": _f(r.soil_used_z, 2), "soil_source": r.soil_source,
                           "score": round(float(r.score), 4)} for r in e.itertuples()],
                "soil_fallbacks": int((e.soil_source != "MOH area").sum()),
                "note": "Exposure ranking: people living on farmland x how wet the soil is now. Not a forecast of cases per MOH area."}

    def locked(self) -> dict:
        """The one-time locked test on 2025+ issue weeks (scripts/locked_test.py), or 'not run'."""
        base = settings.leptowatch_root / "data" / "staging" / "locked_test"
        p = base / "locked_test_results.json"
        if not p.exists():
            return {"status": "not_run", "note": "Run once: python scripts/locked_test.py --end <last fully reported issue week>"}
        out = json.loads(p.read_text())
        out["status"] = "done"
        return out

    def evaluation(self) -> dict:
        """scripts/evaluation_pack.py + scripts/horizon12.py results, and the miss log."""
        base = settings.leptowatch_root / "data" / "staging" / "model_experiments"
        p = base / "evaluation_pack.json"
        if not p.exists():
            return {"status": "pending", "note": "Run python scripts/evaluation_pack.py"}
        out = json.loads(p.read_text())
        out["status"] = "done"
        h = base / "horizon12.json"
        out["horizon12"] = json.loads(h.read_text()) if h.exists() else None
        ml = base / "miss_log.csv"
        out["miss_log_rows"] = pd.read_csv(ml).fillna("").to_dict("records") if ml.exists() else []
        return out

    def field_conditions(self, issue: pd.Timestamp) -> dict:
        """Soil wetness for the week before the issue week, in SD units against that district's usual level
        for the time of year (SD from earlier weeks only). Context for exposure: it does not change the
        forecast, because the full 2007-2024 test found no forecasting gain (scripts/soil_link.py)."""
        f = self.features()
        if "soil_4w_anom" not in f:
            return {}
        hist = f[(f.issue_start < issue) & f.soil_4w_anom.notna()]
        sd = hist.groupby("rdhs").soil_4w_anom.agg(["std", "count"])
        rows = f[f.issue_start == issue]
        out = {}
        for r in rows.itertuples():
            if r.rdhs not in sd.index or sd.loc[r.rdhs, "count"] < 52 or pd.isna(r.soil_4w_anom) or not sd.loc[r.rdhs, "std"]:
                continue
            z = float(r.soil_4w_anom / sd.loc[r.rdhs, "std"])
            state = "saturated" if z >= 1 else "wetter than usual" if z >= 0.5 else "dry" if z <= -1 else "usual"
            out[r.rdhs] = {"state": state, "z": round(z, 2), "cultivation_window": bool(getattr(r, "cultivation_window", 0)),
                           "soil_4w": _f(r.soil_4w, 3)}
        return out

    def now(self, issue_date: str | None = None) -> dict:
        from leptowatch.alerts.engine import decide

        info = self.issue_weeks()
        issue = pd.Timestamp(issue_date or info["latest_issue_week"])
        key = (str(issue.date()), om._meta_path().stat().st_mtime if om._meta_path().exists() else 0)
        if key in self._now_cache:
            return self._now_cache[key]
        fc = self._forecast_rows(issue)
        ages = self.input_ages(issue)
        data_ok = all(v["ok"] for k, v in ages.items() if v.get("used_by_model"))
        problems = [f"{k}: {'no data' if v['age_days'] is None else str(v['age_days']) + ' days old'} "
                    f"(limit {v['limit_days']})" for k, v in ages.items() if v.get("used_by_model") and not v["ok"]]
        fields = self.field_conditions(issue)
        near = self.imminent(issue)
        dflag = self.post_flood(issue)
        river = self.river(issue)
        areas = []
        for r in fc.to_dict("records"):
            model_tier, model_rule = decide(r, THRESHOLDS, True)
            tier, rule = (model_tier, model_rule) if data_ok else ("Unverified", "Inputs too old: treat as Elevated")
            reasons = [s.strip() for s in str(r.get("reasons", "")).split("|") if s.strip()]
            areas.append({
                "rdhs": r["rdhs"], "tier": tier, "rule": rule,
                "model_tier": model_tier, "model_rule": model_rule,
                "pE": _f(r.get("pE")), "pH": _f(r.get("pH")),
                "mu": _f(r.get("mu"), 1), "lo": _f(r.get("lo"), 1), "hi": _f(r.get("hi"), 1),
                "plan_hi": _f(max(r.get("q0.975") or 0.0, r.get("hi") or 0.0), 1) if r.get("q0.975") is not None else None,
                "thrE35": _f(r.get("thrE35"), 1), "thrH35": _f(r.get("thrH35"), 1),
                "c_last4": _f(r.get("c_last4"), 0), "rule_layer_fired": bool(r.get("C_fire", 0)),
                "reasons": reasons[:3],
                "field": fields.get(r["rdhs"]),
                "next2": near.get(r["rdhs"]),
                "post_flood": dflag.get(r["rdhs"]),
                "post_flood_fired": bool(r.get("D_fire", 0)),
                "river": river.get(r["rdhs"]),
            })
        order = {t: i for i, t in enumerate(["Warning", "Advisory", "Watch", "Unverified", "None"])}
        areas.sort(key=lambda a: (order.get(a["model_tier"], 9), -(a["pE"] or 0)))
        counts = pd.Series([a["model_tier"] for a in areas]).value_counts().to_dict()
        out = {
            "issue_week": str(issue.date()),
            "target_window": {"start": str((issue + pd.Timedelta(weeks=3)).date()),
                              "end": str((issue + pd.Timedelta(weeks=6) - pd.Timedelta(days=1)).date())},
            "data_ok": data_ok, "problems": problems, "inputs": ages,
            "thresholds": THRESHOLDS, "tier_counts": {t: int(counts.get(t, 0)) for t in TIER_ORDER},
            "areas": areas,
            "model": {"version": self.bundle().get("version"), "trained_through": str(self.bundle().get("training_end", ""))[:10],
                      "status": "Research prototype: not approved for operational use"},
            **info,
        }
        self._now_cache[key] = out
        return out

    # ------------------------------------------------------------------ district
    def district(self, rdhs: str, issue_date: str | None = None) -> dict:
        now = self.now(issue_date)
        area = next((a for a in now["areas"] if a["rdhs"].lower() == rdhs.lower()), None)
        if area is None:
            raise HTTPException(404, f"Unknown RDHS area '{rdhs}'")
        rdhs = area["rdhs"]
        issue = pd.Timestamp(now["issue_week"])
        c = self.cases()
        c = c[(c.rdhs == rdhs) & (c.week_start >= issue - pd.Timedelta(weeks=78)) & (c.week_start < issue)]
        f = self.features()
        fr = f[(f.rdhs == rdhs) & (f.issue_start >= issue - pd.Timedelta(weeks=78)) & (f.issue_start <= issue)]
        # seasonal 3-week thresholds, re-expressed per week so they can sit beside weekly counts
        thr = {str(d.date()): (_f(e / 3, 2), _f(h / 3, 2)) for d, e, h in
               zip(fr.issue_start + pd.Timedelta(weeks=3), fr.thrE35, fr.thrH35)}
        history = []
        for r in c.sort_values("week_start").itertuples():
            k = str(r.week_start.date())
            history.append({"week": k, "cases": _f(r.cases, 0),
                            "status": r.status if r.status == "ok" else ("not published yet" if r.status in ("no_accepted_report", "not_yet_published") else r.status),
                            "elevated_per_week": thr.get(k, (None, None))[0],
                            "high_per_week": thr.get(k, (None, None))[1]})
        env = om.weekly()
        e = env[(env.rdhs == rdhs)].copy() if len(env) else env
        rain = []
        if len(e):
            e["week_start"] = pd.to_datetime(e["week_start"])
            e["woy"] = e.week_start.dt.isocalendar().week.astype(int).clip(upper=52)
            hist = e[e.week_start < pd.Timestamp("2025-01-01")]
            normal = hist.groupby("woy").rain_mm.mean()
            recent = e[(e.week_start <= issue) & (e.week_start > issue - pd.Timedelta(weeks=16))]
            for r in recent.itertuples():
                rain.append({"week": str(r.week_start.date()), "rain_mm": _f(r.rain_mm, 1),
                             "normal_mm": _f(normal.get(r.woy), 1), "soil": _f(r.soil_m3m3, 3)})
        fcst = om.forecast_total()
        rf = fcst[fcst.rdhs == rdhs].rain_fcst_7d
        return {"issue_week": now["issue_week"], "target_window": now["target_window"], "area": area,
                "inputs": now["inputs"], "data_ok": now["data_ok"], "history": history, "rain": rain,
                "rain_forecast_7d_mm": _f(rf.iloc[0], 1) if len(rf) else None,
                "publication_lag_weeks": CASE_LAG_WEEKS}

    # ------------------------------------------------------------------ proof
    @lru_cache(maxsize=1)
    def _oof(self) -> pd.DataFrame:
        from leptowatch.alerts.engine import apply_rules
        from leptowatch.models import detectors as D

        o = pd.read_csv(settings.historical_oof_path)
        f = self.features()
        f = f[f.issue_start < pd.Timestamp(LOCKED_FROM)]
        keep = ["t", "rdhs", "y35", "surgeE", "surgeH", "thrE35", "thrH35", "nowcast_last3", "thrE_now"]
        m = o.merge(f[keep + [c for c in f.columns if c.startswith("c_l") or c == "farr_upper"]], on=["t", "rdhs"])
        m["C_fire"] = D.DetectorC().predict(m)["fire"].values
        dp = settings.leptowatch_root / "data" / "staging" / "model_experiments" / "oof" / "d_proxy_flags.parquet"
        if dp.exists():
            m = m.merge(pd.read_parquet(dp).rename(columns={"Drain_fire": "D_fire"}), on=["t", "rdhs"], how="left")
            m["D_fire"] = m.D_fire.fillna(0).astype(int)
        else:
            m["D_fire"] = 0
        m = apply_rules(m, THRESHOLDS)
        m["issue_start"] = pd.to_datetime(m["issue_start"])
        return m.drop(columns=[c for c in m.columns if c.startswith("c_l")])

    def proof(self) -> dict:
        m = self._oof()
        sc = pd.read_csv(settings.metrics_path)
        label = {"oof_blend.parquet": "LeptoWatch blend", "oof_A.parquet": "Detector A (NB-GLM)",
                 "oof_B.parquet": "Detector B (LightGBM)", "oof_B2.parquet": "B2 rainfall-only model (published approach)",
                 "oof_B1.parquet": "B1 seasonal average", "oof_B0.parquet": "B0 same weeks last year"}
        models = [{"model": label.get(r.file, r.file), "mae": round(float(r.MAE), 2), "n": int(r.n)}
                  for r in sc.itertuples()]
        # the live bundle's detectors were refitted WITH rainfall; show their own out-of-fold error too
        for fname, lab in (("oof_A_rainfall_staging.parquet", "Detector A + rainfall (live model)"),
                           ("oof_B_rainfall_staging.parquet", "Detector B + rainfall (live model)")):
            p = settings.bundle_path.parent / fname
            if p.exists():
                r = pd.read_parquet(p, columns=["y35", "mu", "issue_start"])
                r = r[r.y35.notna() & r.mu.notna() & (pd.to_datetime(r.issue_start) < pd.Timestamp(LOCKED_FROM))]
                models.append({"model": lab, "mae": round(float((r.mu - r.y35).abs().mean()), 2), "n": int(len(r))})
        models.sort(key=lambda x: x["mae"])
        out: dict[str, Any] = {"models": models, "period": "2012-2024 issue weeks, out-of-fold (rolling origin)",
                               "locked_test": "2025 onwards is locked and not shown"}
        for label_, years in (("2012-2024", (2012, 2024)), ("2019-2024", (2019, 2024))):
            d = m[(m.year >= years[0]) & (m.year <= years[1]) & m.surgeE.notna()]
            area_years = d.groupby("rdhs").year.nunique().sum()
            rank = d.tier.map({t: i for i, t in enumerate(TIER_ORDER)})
            res = {}
            for name, mask in (("Watch or higher", rank >= 1), ("Advisory or higher", rank >= 2), ("Warning", rank >= 3)):
                tp = int((mask & (d.surgeE == 1)).sum())
                fp = int((mask & (d.surgeE == 0)).sum())
                fn = int((~mask & (d.surgeE == 1)).sum())
                res[name] = {"recall": round(tp / max(tp + fn, 1), 3), "precision": round(tp / max(tp + fp, 1), 3),
                             "false_alarms_per_area_year": round(fp / max(area_years, 1), 1)}
            k = d.y35.notna() & d.lo.notna() & d.hi.notna()
            cov = float(((d.loc[k, "lo"] <= d.loc[k, "y35"]) & (d.loc[k, "y35"] <= d.loc[k, "hi"])).mean())
            # surge episodes: was Watch+ raised at or before the first surge issue week?
            dd = d.sort_values(["rdhs", "t"]).copy()
            dd["onset"] = (dd.surgeE == 1) & (dd.groupby("rdhs").surgeE.shift(fill_value=0) == 0)
            caught, leads = [], []
            for s in dd[dd.onset].itertuples():
                prev = dd[(dd.rdhs == s.rdhs) & (dd.t >= s.t - 2) & (dd.t <= s.t)].set_index("t").tier
                hit = [t for t in range(s.t - 2, s.t + 1) if prev.get(t, "None") != "None"]
                caught.append(bool(hit))
                if hit:   # earliest alert in the three issue weeks up to the onset -> 3 to 5 weeks of warning
                    leads.append((s.t + 3) - hit[0])
            res["interval_80_coverage"] = round(cov, 3)
            res["surge_episodes"] = len(caught)
            res["episodes_flagged_by_onset"] = round(float(np.mean(caught)), 3) if caught else None
            res["base_rate"] = round(float(d.surgeE.mean()), 3)
            res["median_lead_weeks"] = float(np.median(leads)) if leads else None
            res["lead_3w_or_more_share"] = round(float(np.mean([x >= 3 for x in leads])), 3) if leads else None
            out[label_] = res
        h1 = settings.leptowatch_root / "data" / "live" / "h1_ablation.json"
        out["h1"] = json.loads(h1.read_text()) if h1.exists() else {
            "status": "pending",
            "note": "Run scripts/h1_ablation.py after the environmental history is downloaded."}
        return out

    # ------------------------------------------------------------------ weak spots and mitigations
    def mitigations(self) -> dict:
        """Numbers from scripts/mitigations.py (out-of-fold 2012-2024; the locked test is not read)."""
        p = settings.leptowatch_root / "data" / "staging" / "model_experiments" / "mitigations.json"
        if not p.exists():
            return {"status": "pending", "note": "Run python scripts/mitigations.py to compute the weak-spot analysis."}
        out = json.loads(p.read_text())
        out["status"] = "done"
        return out

    def replay(self, year: int, rdhs: str | None = None) -> dict:
        if year >= 2025:
            raise HTTPException(400, "2025 onwards is the locked test period and cannot be replayed")
        m = self._oof()
        d = m[m.issue_start.dt.year == year].sort_values(["t", "rdhs"])
        if d.empty:
            raise HTTPException(404, f"No backtest weeks for {year}")
        weeks = []
        for t, g in d.groupby("t"):
            weeks.append({
                "issue_week": str(g.issue_start.iloc[0].date()),
                "areas": {r.rdhs: {"tier": r.tier, "pE": _f(r.pE, 2), "surge": None if pd.isna(r.surgeE) else bool(r.surgeE),
                                   "actual": _f(r.y35, 0), "mu": _f(r.mu, 1), "lo": _f(r.lo, 1), "hi": _f(r.hi, 1),
                                   "thrE35": _f(r.thrE35, 1)} for r in g.itertuples()},
                "n_alert": int((g.tier != "None").sum()), "n_surge": int((g.surgeE == 1).sum()),
                "n_known": int(g.surgeE.notna().sum()),
            })
        return {"year": year, "weeks": weeks, "thresholds": THRESHOLDS,
                "note": "Every forecast here was made out-of-fold, using only data available at its issue date."}

    # ------------------------------------------------------------------ what-if rainfall
    RAIN_SCALED = [f"rain_l{i}" for i in range(12)] + ["rain_2w", "rain_4w", "rain_8w", "rain_12w", "rain_fcst_7d"]

    def scale_rain(self, rows: pd.DataFrame, k: float) -> pd.DataFrame:
        """Recent rainfall (last 12 weeks + 7-day forecast) multiplied by k; anomalies shifted to match."""
        d4, d12 = (k - 1) * rows.rain_4w, (k - 1) * rows.rain_12w
        for c in self.RAIN_SCALED:
            if c in rows:
                rows[c] = rows[c] * k
        rows["rain_4w_anom"] = rows["rain_4w_anom"] + d4.fillna(0)
        rows["rain_12w_anom"] = rows["rain_12w_anom"] + d12.fillna(0)
        return rows

    def whatif(self, rain_pct: float, issue_date: str | None = None) -> dict:
        """Re-run the live model with the recent rainfall scaled to rain_pct % of what was observed.

        A sensitivity test, not a forecast of the weather: it shows how much of each area's outlook
        rests on rain. Case history, season and district are left exactly as observed."""
        from leptowatch.alerts.engine import decide
        from leptowatch.models import detectors as D
        from leptowatch.pipeline import forecast_latest

        k = float(rain_pct) / 100.0
        if not 0.0 <= k <= 3.0:
            raise HTTPException(400, "rain_pct must be between 0 and 300")
        base = self.now(issue_date)
        issue = pd.Timestamp(base["issue_week"])
        f = self.features()
        rows = f[f.issue_start == issue].copy()
        if rows.rain_4w.notna().sum() == 0:
            raise HTTPException(409, "Rainfall is not loaded for this week yet: press Fetch latest rainfall (or run refresh env), then try again")
        rows = self.scale_rain(rows, k)
        fc = forecast_latest(rows, self.bundle(), issue_t=int(rows.t.iloc[0]))
        fc["C_fire"] = D.DetectorC().predict(rows)["fire"].values
        dflag = self.post_flood(issue)
        fc["D_fire"] = fc.rdhs.map(lambda r: int(dflag.get(r, {}).get("fire", False))).values
        old = {a["rdhs"]: a for a in base["areas"]}
        areas = []
        for r in fc.to_dict("records"):
            tier, rule = decide(r, THRESHOLDS, True)
            o = old.get(r["rdhs"], {})
            areas.append({"rdhs": r["rdhs"], "tier": tier, "rule": rule, "pE": _f(r.get("pE")),
                          "mu": _f(r.get("mu"), 1), "base_tier": o.get("model_tier"), "base_pE": o.get("pE"),
                          "base_mu": o.get("mu"),
                          "changed": tier != o.get("model_tier")})
        rank = {t: i for i, t in enumerate(TIER_ORDER)}
        areas.sort(key=lambda a: (-rank.get(a["tier"], 0), -(a["pE"] or 0)))
        return {"issue_week": base["issue_week"], "rain_pct": rain_pct, "areas": areas,
                "changed": sum(a["changed"] for a in areas),
                "tier_counts": {t: sum(a["tier"] == t for a in areas) for t in TIER_ORDER},
                "base_tier_counts": base["tier_counts"],
                "note": "Recent rainfall (last 12 weeks and the 7-day forecast) multiplied by the chosen factor; "
                        "everything else as observed. Model tiers only (before the data-age check)."}

    # ------------------------------------------------------------------ what drives the model
    @lru_cache(maxsize=1)
    def drivers(self) -> dict:
        """Share of Detector B's split gain by input group (the count head and the surge head)."""
        B = self.bundle()["B"]

        def group(c: str) -> str:
            if c.startswith("rain"):
                return "Rainfall"
            if c.startswith("soil"):
                return "Soil moisture"
            if "flood" in c:
                return "Radar flooding"
            if c.startswith("river"):
                return "River level"
            if c.startswith(("sin", "cos")) or c == "cultivation_window":
                return "Season and paddy calendar"
            if c == "rdhs_code":
                return "District"
            if c.startswith("thr") or c == "n_ref_years":
                return "Seasonal baseline"
            return "Recent cases"

        out = {}
        for head in ("count", "surgeE"):
            m = B.models_.get(head)
            if m is None:
                continue
            g = pd.Series(m.feature_importance(importance_type="gain"), index=m.feature_name())
            tot = g.sum() or 1.0
            by = g.groupby(g.index.map(group)).sum().sort_values(ascending=False) / tot
            top = (g / tot).sort_values(ascending=False).head(8)
            out[head] = {"groups": [{"group": k, "share": round(float(v), 3)} for k, v in by.items()],
                         "top_features": [{"feature": k, "share": round(float(v), 3)} for k, v in top.items()]}
        return {"detector": "B (LightGBM)", "heads": out,
                "note": "Share of total split gain. Gain shows what the trees lean on, not cause and effect."}

    # ------------------------------------------------------------------ report quality
    def quality(self) -> dict:
        import os
        root = Path(os.environ.get("LW_DATA_ROOT", settings.leptowatch_root / "data" / "pipeline")) / "interim"
        p = root / "audit_summary.json"
        if not p.exists():
            return {"available": False, "note": "Run `python -m app.live.refresh wer` to audit the WER PDFs."}
        s = json.loads(p.read_text())
        q = root / "review_queue.csv"
        queue = []
        if q.exists():
            r = pd.read_csv(q)
            queue = r.tail(8).fillna("").astype(str).to_dict("records")
        c = self.cases()
        ok = c[c.status == "ok"]
        recent = ok[ok.week_start >= ok.week_start.max() - pd.Timedelta(weeks=52)]
        complete = recent.groupby("week_start").rdhs.nunique()
        return {"available": True, "pdfs": s.get("n_pdfs"), "accepted": s.get("accepted"),
                "held_for_review": s.get("held_out_for_review"), "categories": s.get("categories", {}),
                "week_anomalies": s.get("week_anomalies"), "duplicates": s.get("duplicate_week_reports"),
                "ytd_exact_share": s.get("ytd_exact_share"),
                "median_upload_lag_weeks": s.get("median_upload_lag_weeks_last_2_years"),
                "latest_week_start": s.get("latest_week_start"),
                "weeks_last_year_with_all_26": int((complete == 26).sum()), "weeks_last_year": int(len(complete)),
                "review_queue_tail": queue, "review_queue_rows": int(len(pd.read_csv(q))) if q.exists() else 0}

    # ------------------------------------------------------------------ evidence page
    @staticmethod
    def _anom(M: pd.DataFrame) -> pd.DataFrame:
        woy = M.index.isocalendar().week.values.astype(int).clip(max=52)
        L = np.log1p(M.clip(lower=0))
        return L - L.groupby(woy).transform("mean")

    def _lag_corr(self, E: pd.DataFrame, C: pd.DataFrame, max_lag: int = 12) -> list[dict]:
        common = [a for a in C.columns if a in E.columns]
        Ca, Ea = self._anom(C[common]), self._anom(E[common].reindex(C.index))
        out = []
        for lag in range(0, max_lag + 1):
            a, b = Ea.shift(lag).values.ravel(), Ca.values.ravel()
            ok = ~np.isnan(a) & ~np.isnan(b)
            r = float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 200 else None
            out.append({"lag_weeks": lag, "r": _f(r, 3), "n": int(ok.sum())})
        return out

    def evidence(self, rdhs: str | None = None) -> dict:
        """Everything the Evidence page draws: how the data were collected and checked, how much of each
        input exists, how honest the probabilities are, and what rain and soil moisture add."""
        c = self.cases()
        ok = c[c.status.astype(str).str.lower() == "ok"]
        q = self.quality()
        src = self.sources()
        f = self.features()
        out: dict[str, Any] = {}
        # 1. collection funnel
        out["funnel"] = [
            {"step": "Weekly report PDFs read", "value": q.get("pdfs")},
            {"step": "Reports accepted (26 rows add up)", "value": q.get("accepted")},
            {"step": "District-weeks of accepted counts", "value": int(len(ok))},
            {"step": "Rows in the forecast table", "value": int(len(f))},
            {"step": "Backtest forecasts scored (2012-2024)", "value": int((self._oof().y35.notna() & self._oof().mu.notna()).sum())},
        ]
        out["held_for_review"] = q.get("held_for_review")
        out["cross_check"] = (src.get("diseases") or {}).get("leptospirosis_cross_check_vs_DISC")
        # 2. coverage of every input
        out["coverage"] = []
        for it in src["items"]:
            cov = it.get("coverage") or ""
            parts = [p.strip() for p in cov.split(" to ")] if " to " in cov else []
            out["coverage"].append({"key": it["key"], "name": it["name"], "used_by_model": it["used_by_model"],
                                    "start": parts[0] if len(parts) == 2 else None,
                                    "end": parts[1] if len(parts) == 2 else None, "status": it["status"]})
        # 3. honesty of probabilities and ranges (out-of-fold, pre-2025)
        m = self._oof()
        k = m.y35.notna() & m.lo.notna() & m.hi.notna()
        inside = (m.lo <= m.y35) & (m.y35 <= m.hi)
        out["coverage_by_year"] = [{"year": int(y), "coverage": _f(g.mean(), 3), "n": int(len(g))}
                                   for y, g in inside[k].groupby(m.loc[k, "year"])]
        r = m[m.pE.notna() & m.surgeE.notna()]
        bins = pd.cut(r.pE, np.linspace(0, 1, 11), include_lowest=True)
        out["reliability"] = [{"p_mid": _f(b.mid, 2), "predicted": _f(g.pE.mean(), 3), "observed": _f(g.surgeE.mean(), 3),
                               "n": int(len(g))} for b, g in r.groupby(bins, observed=True) if len(g) >= 30]
        out["brier"] = _f(float(((r.pE - r.surgeE) ** 2).mean()), 4)
        out["brier_climatology"] = _f(float(((r.surgeE.mean() - r.surgeE) ** 2).mean()), 4)
        # 4. rain and soil against cases
        env = om.weekly()
        out["env_available"] = bool(len(env) and env.rain_mm.notna().sum() > 26 * 104)
        areas = sorted(ok.rdhs.unique())
        out["areas"] = areas
        if out["env_available"]:
            e = env.copy()
            e["week_start"] = pd.to_datetime(e.week_start)
            C = ok.pivot_table(index="week_start", columns="rdhs", values="cases").sort_index()
            R = e.pivot_table(index="week_start", columns="rdhs", values="rain_mm")
            S = e.pivot_table(index="week_start", columns="rdhs", values="soil_m3m3")
            idx = C.index[(C.index >= R.index.min())]
            out["rain_vs_cases"] = self._lag_corr(R, C.loc[idx])
            out["soil_vs_cases"] = self._lag_corr(S, C.loc[idx]) if S.notna().sum().sum() > 26 * 104 else []
            rs = pd.concat([self._anom(R).stack(), self._anom(S).stack()], axis=1).dropna()
            out["rain_soil_r"] = _f(float(rs.corr().iloc[0, 1]), 3) if len(rs) > 200 else None
            # weekly series for one area (or the island average) vs normal
            sel = rdhs if rdhs in R.columns else None
            ser = pd.DataFrame({"rain_mm": R[sel] if sel else R.mean(1), "soil": S[sel] if sel else S.mean(1)})
            ser["cases"] = (C[sel] if sel else C.sum(1)).reindex(ser.index)
            woy = ser.index.isocalendar().week.values.astype(int).clip(max=52)
            hist = ser.index < pd.Timestamp(LOCKED_FROM)
            for col in ("rain_mm", "soil"):
                normal = ser[col][hist].groupby(woy[hist]).mean()
                ser[f"{col}_normal"] = normal.reindex(woy).values
            ser = ser[ser.index > ser.index.max() - pd.Timedelta(weeks=104)]
            out["series_area"] = sel or "All 26 areas (rain and soil: average; cases: total)"
            out["series"] = [{"week": str(i.date()), "rain_mm": _f(v.rain_mm, 1), "rain_normal": _f(v.rain_mm_normal, 1),
                              "soil": _f(v.soil, 3), "soil_normal": _f(v.soil_normal, 3), "cases": _f(v.cases, 0)}
                             for i, v in ser.iterrows()]
        out["feature_coverage"] = {k2: _f(float(f[c2].notna().mean()), 3) for k2, c2 in
                                   (("rain", "rain_4w"), ("soil", "soil_4w"), ("radar", "pflood_max4w"))
                                   if c2 in f}
        out["h1"] = self.proof()["h1"]
        sl = settings.leptowatch_root / "data" / "staging" / "model_experiments" / "soil_link.json"
        out["soil_link"] = json.loads(sl.read_text()) if sl.exists() else None
        out["drivers"] = self.drivers()
        out["asof"] = {"case_lag_weeks": CASE_LAG_WEEKS, "env_lag_weeks": 1, "horizon": [3, 5],
                       "leakage_test": "packages/leptowatch/tests/test_core.py::test_time_travel_no_leakage"}
        return out

    # ------------------------------------------------------------------ provenance
    def sources(self) -> dict:
        meta = om.load_meta()
        today = pd.Timestamp(dt.date.today())
        lc = self.latest_case_week()
        c = self.cases()
        ok = c[c.status == "ok"]
        log_p = settings.leptowatch_root / "data" / "live" / "refresh_log.json"
        dis_p = settings.leptowatch_root / "data" / "diseases" / "sources.json"
        scaling_p = settings.leptowatch_root / "data" / "live" / "rain_scaling.json"

        def age(d):
            return None if d is None else int((today - pd.Timestamp(d)).days)

        case_end = lc + pd.Timedelta(days=6) if lc is not None else None
        fl = self.flood_series()
        items = [
            {"key": "cases", "name": "Leptospirosis cases by RDHS", "used_by_model": True,
             "source": "Epidemiology Unit, Ministry of Health: Weekly Epidemiological Report, Table 1",
             "url": "https://www.epid.gov.lk/weekly-epidemiological-report",
             "how": "Polite crawler downloads each weekly PDF; our parser reads Table 1 and accepts a report only if "
                    "the 26 district rows add up to the national row.",
             "coverage": f"{_date(ok.week_start.min())} to {_date(case_end)}",
             "rows": int(len(ok)), "last_observation": _date(case_end), "age_days": age(case_end),
             "typical_delay": f"~{CASE_LAG_WEEKS} weeks from the end of a week to its public report",
             "licence": "Public government publication (aggregate counts, no personal data)"},
            {"key": "rain", "name": "Daily rainfall", "used_by_model": True,
             "source": "Open-Meteo archive API (ERA5 reanalysis), the same source the model was trained on",
             "url": om.ARCHIVE,
             "how": "One request returns daily totals for one interior point per RDHS; summed to reporting weeks "
                    "and fed to the model unscaled. CHIRPS 2023 totals are an independent cross-check (ratio shown).",
             "coverage": f"{meta.get('rain_mm_first_day')} to {meta.get('rain_mm_last_day')}" if meta.get("rain_mm_last_day") else "not downloaded yet",
             "last_observation": meta.get("rain_mm_last_day"), "age_days": age(meta.get("rain_mm_last_day")),
             "fetched_at": meta.get("observed_fetched_at"), "typical_delay": "about 2 to 6 days",
             "licence": "CC BY 4.0 (Open-Meteo); Copernicus ERA5", "scaling": json.loads(scaling_p.read_text()) if scaling_p.exists() else None},
            {"key": "rain_forecast", "name": "7-day rainfall forecast", "used_by_model": True,
             "source": "Open-Meteo forecast API (ECMWF IFS and best-match models)", "url": om.FORECAST,
             "how": "Next seven days of rainfall per RDHS, fetched at refresh time.",
             "coverage": " to ".join(meta["forecast_days"]) if meta.get("forecast_days") else "not downloaded yet",
             "last_observation": meta.get("forecast_issued_for"), "age_days": age(meta.get("forecast_issued_for")),
             "fetched_at": meta.get("forecast_fetched_at"), "licence": "CC BY 4.0 (Open-Meteo)"},
            {"key": "soil", "name": "Soil moisture (0-7 cm)", "used_by_model": False,
             "source": "Open-Meteo archive API (ERA5-Land)", "url": om.ARCHIVE,
             "how": "Hourly values averaged to days and weeks. Shown as context; kept out of the model until a "
                    "time-respecting test shows it helps.",
             "coverage": f"{meta.get('soil_m3m3_first_day')} to {meta.get('soil_m3m3_last_day')}" if meta.get("soil_m3m3_last_day") else "not downloaded yet",
             "last_observation": meta.get("soil_m3m3_last_day"), "age_days": age(meta.get("soil_m3m3_last_day")),
             "licence": "CC BY 4.0 (Open-Meteo); Copernicus ERA5-Land"},
            {"key": "radar", "name": "Sentinel-1 radar wetness of paddy land", "used_by_model": False,
             "source": "Copernicus Sentinel-1 GRD via Google Earth Engine",
             "url": "https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S1_GRD",
             "how": "Each radar pass is compared with the same pixel's dry-season normal; a pixel is wet when it is "
                    "both unusually dark (z <= -1.5) and water-dark (VV <= -16 dB). Pilot districts only.",
             "coverage": f"{_date(fl.date.min())} to {_date(fl.date.max())}" if fl is not None else "n/a",
             "last_observation": _date(fl.date.max()) if fl is not None else None,
             "age_days": age(fl.date.max()) if fl is not None else None,
             "licence": "Copernicus free and open data policy"},
            {"key": "boundaries", "name": "RDHS boundaries", "used_by_model": False,
             "source": "HDX district polygons checked against NSDI; provisional Kalmunai split from NSDI DS divisions",
             "url": "https://data.humdata.org/dataset/cod-ab-lka", "how": "Static layer, 26 areas.",
             "coverage": "static", "last_observation": None, "age_days": None, "licence": "CC BY / NSDI terms"},
        ]
        for it in items:
            a, lim = it.get("age_days"), (_limit(it["key"]) if it["key"] in MAX_AGE else None)
            if it["key"] == "rain_forecast":
                lim = 2
            it["status"] = ("static" if it["coverage"] == "static" else "missing" if it.get("last_observation") is None
                            else "fresh" if (lim is None or a is None or a <= lim) else "stale")
        return {"generated_at": dt.datetime.now().isoformat(timespec="seconds"), "items": items,
                "refresh_log": json.loads(log_p.read_text()) if log_p.exists() else {},
                "diseases": json.loads(dis_p.read_text()) if dis_p.exists() else {},
                "last_refresh_attempt": meta.get("last_attempt")}

    def refresh_env(self) -> dict:
        """Fetch new rainfall/soil/forecast, then rebuild the feature table so forecasts use them."""
        st = om.refresh_live(log=lambda *_: None)
        try:                                        # river discharge is context only; its failure never blocks the forecast
            from app.live.refresh import step_river
            st["river"] = {k: v for k, v in step_river().items() if k in ("ok", "errors", "newest_observed", "forecast_to")}
        except Exception as e:  # noqa: BLE001
            st["river"] = {"ok": False, "errors": [str(e)]}
        if st.get("ok"):
            try:
                from app.live.refresh import step_features
                st["features"] = step_features()
            except Exception as e:  # noqa: BLE001
                st["errors"] = [*st.get("errors", []), f"features: {e}"]
        self._now_cache.clear()
        self._features = None
        return st


finals_service = FinalsService()
