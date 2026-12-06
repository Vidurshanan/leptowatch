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
import pickle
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
                            "limit_days": MAX_AGE["cases"], "ok": age <= MAX_AGE["cases"], "used_by_model": True}
        else:
            out["cases"] = {"last": None, "age_days": None, "limit_days": MAX_AGE["cases"], "ok": False,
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
        fc["D_fire"] = 0
        fc["c_last4"] = rows["c_last4"].values
        fc["rain_4w_anom"] = rows["rain_4w_anom"].values
        return fc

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
                "thrE35": _f(r.get("thrE35"), 1), "thrH35": _f(r.get("thrH35"), 1),
                "c_last4": _f(r.get("c_last4"), 0), "rule_layer_fired": bool(r.get("C_fire", 0)),
                "reasons": reasons[:3],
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
            caught = []
            for s in dd[dd.onset].itertuples():
                prev = dd[(dd.rdhs == s.rdhs) & (dd.t >= s.t - 2) & (dd.t <= s.t)]
                caught.append(bool((prev.tier != "None").any()))
            res["interval_80_coverage"] = round(cov, 3)
            res["surge_episodes"] = len(caught)
            res["episodes_flagged_by_onset"] = round(float(np.mean(caught)), 3) if caught else None
            res["base_rate"] = round(float(d.surgeE.mean()), 3)
            out[label_] = res
        h1 = settings.leptowatch_root / "data" / "live" / "h1_ablation.json"
        out["h1"] = json.loads(h1.read_text()) if h1.exists() else {
            "status": "pending",
            "note": "Run scripts/h1_ablation.py after the environmental history is downloaded."}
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
             "source": "Open-Meteo archive API (ERA5 reanalysis), rescaled per district to CHIRPS",
             "url": om.ARCHIVE,
             "how": "One request returns daily totals for one interior point per RDHS; summed to reporting weeks "
                    "and rescaled so each district's 2023 total matches CHIRPS 2023.",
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
            a, lim = it.get("age_days"), MAX_AGE.get(it["key"])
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
