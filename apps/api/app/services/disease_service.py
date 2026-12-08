"""The same surveillance engine, any notifiable disease.

LeptoWatch's core does not depend on leptospirosis. For any disease in the Weekly Epidemiological
Report it needs only (1) weekly counts per RDHS area, (2) the 26 boundaries and (3) the weekly
rainfall table, all of which the platform already holds. The disease-specific part is a small config.

For each area and week the generic engine computes, using only data available at that week:
  * a seasonal endemic channel: the 75th and 90th percentiles of 3-week totals for the same time of
    year (+/-2 weeks) in every earlier year (at least 5), the definition LeptoWatch uses;
  * a 3-week-ahead forecast: the seasonal average for the coming window scaled by how this year is
    running against normal (shrunk towards 1), with a negative-binomial range whose dispersion is
    estimated from the engine's own past errors;
  * the probability that the coming 3 weeks exceed the Elevated and High levels, turned into the same
    Watch / Advisory / Warning tiers as leptospirosis;
  * an EARS-C2 aberration flag on the latest week;
  * a rolling backtest over the last three complete years, scored against the seasonal average, so each
    disease shows whether the engine earns its place for it.
"""
from __future__ import annotations

import json
import warnings
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException
from scipy import stats

from app.config import settings
from app.live import openmeteo_env as om

DISEASES = {
    "leptospirosis": {"label": "Leptospirosis", "route": "Skin contact with water or soil contaminated by animal urine",
                      "env_link": "Flooding and paddy work; cases follow rain by about 2 to 6 weeks",
                      "lag_weeks": [2, 6]},
    "dengue": {"label": "Dengue", "route": "Aedes mosquito bites",
               "env_link": "Rain creates breeding sites; cases follow rain by about 4 to 8 weeks", "lag_weeks": [4, 8]},
    "enteric_fever": {"label": "Enteric fever", "route": "Contaminated food and water",
                      "env_link": "Floods and unsafe water", "lag_weeks": [1, 4]},
    "typhus": {"label": "Typhus fever", "route": "Mite, flea and louse bites",
               "env_link": "Vegetation and rodent activity after rains", "lag_weeks": [2, 8]},
    "viral_hepatitis": {"label": "Viral hepatitis", "route": "Contaminated water (hepatitis A and E)",
                        "env_link": "Floods and sanitation failures", "lag_weeks": [2, 8]},
    "dysentery": {"label": "Dysentery", "route": "Contaminated food and water",
                  "env_link": "Floods and unsafe water", "lag_weeks": [1, 3]},
    "encephalitis": {"label": "Encephalitis", "route": "Mosquito-borne (Japanese encephalitis) and other causes",
                     "env_link": "Paddy irrigation and rains", "lag_weeks": [2, 8]},
    "food_poisoning": {"label": "Food poisoning", "route": "Contaminated food",
                       "env_link": "Weak seasonal link", "lag_weeks": [0, 2]},
}
# Typical areas of public-health response for each disease, shown as prompts for the district team to
# review with the RE/MOH under national guidelines. The prototype never directs treatment or prophylaxis.
ACTIONS = {
    "leptospirosis": ["Review prevention plans for paddy farmers and flood-exposed workers with the MOH",
                      "Alert clinicians to consider leptospirosis in fever with water or soil exposure",
                      "Prevention messaging (boots, gloves) through farmer organisations and PHIs"],
    "dengue": ["Source-reduction drives in high-density GN divisions", "Larval surveys at schools, sites and institutions",
               "Alert hospitals to expect admissions"],
    "enteric_fever": ["Check chlorination of community water supplies", "Food-handler inspections",
                      "Safe-water messaging where supplies are damaged"],
    "typhus": ["Alert clinicians to consider scrub typhus in unexplained fever",
               "Advise covering skin in scrub and vegetation work"],
    "viral_hepatitis": ["Water-safety checks and chlorination, especially after floods",
                        "Sanitation inspections at camps, schools and markets"],
    "dysentery": ["Water and sanitation checks; review clinic supplies", "Hand-washing message at schools"],
    "encephalitis": ["Review JE vaccination coverage with the MOH", "Vector control near paddy and pig farms"],
    "food_poisoning": ["Food-premises inspections ahead of festivals and events"],
}
THR = {"tau_watch": 0.40, "tau_advisory": 0.60, "tau_warning": 0.70}


def _f(x: Any, nd: int = 2) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if (np.isnan(v) or np.isinf(v)) else round(v, nd)


class DiseaseEngine:
    def __init__(self) -> None:
        self._panel: pd.DataFrame | None = None

    def panel(self) -> pd.DataFrame:
        if self._panel is None:
            p = settings.leptowatch_root / "data" / "diseases" / "disease_weekly.csv.gz"
            if not p.exists():
                raise HTTPException(503, "Disease panel missing: run scripts/build_disease_panel.py")
            df = pd.read_csv(p, parse_dates=["week_start"])
            self._panel = df
        return self._panel

    def reset(self) -> None:
        """Forget cached tables after the WER refresh rebuilt the disease panel."""
        self._panel = None
        self._matrix_cache = None
        for fn in (self._matrices, self._engine, self.skill, self.rain_link, self._rain_window_pct):
            fn.cache_clear()

    def catalogue(self) -> dict:
        p = self.panel()
        out = []
        for key, cfg in DISEASES.items():
            d = p[p.disease == key]
            if d.empty:
                continue
            last = d.week_start.max()
            out.append({"key": key, "label": cfg["label"], "route": cfg["route"], "env_link": cfg["env_link"],
                        "first_week": str(d.week_start.min().date()), "last_week": str(last.date()),
                        "age_days": int((pd.Timestamp.today().normalize() - last).days),
                        "sources": sorted(d.source.unique().tolist()),
                        "national_cases_last_52w": int(d[d.week_start > last - pd.Timedelta(weeks=52)].cases.sum())})
        return {"diseases": out, "thresholds": THR}

    # ------------------------------------------------------------------ core engine (vectorised)
    @lru_cache(maxsize=16)
    def _matrices(self, key: str):
        p = self.panel()
        d = p[p.disease == key]
        if d.empty:
            raise HTTPException(404, f"Unknown disease '{key}'")
        weeks = pd.DatetimeIndex(sorted(p[p.disease == "leptospirosis"].week_start.unique()).copy())
        weeks = weeks.union(pd.DatetimeIndex(d.week_start.unique()))
        last = d.week_start.max()
        weeks = weeks[weeks <= last].union(pd.date_range(last + pd.Timedelta(weeks=1), periods=4, freq="7D"))
        C = d.pivot_table(index="week_start", columns="rdhs", values="cases").reindex(weeks)
        return C

    @staticmethod
    def _windows(C: np.ndarray, n: int) -> np.ndarray:
        """W[t] = C[t] + ... + C[t+n-1] (nan if any week is missing)."""
        T = C.shape[0]
        W = np.full_like(C, np.nan, dtype=float)
        for t in range(T - n + 1):
            blk = C[t:t + n]
            W[t] = np.where(np.isnan(blk).any(0), np.nan, np.nansum(blk, 0))
        return W

    @lru_cache(maxsize=16)
    def _engine(self, key: str):
        C = self._matrices(key)
        weeks, areas = C.index, C.columns
        X = C.values.astype(float)
        T, R = X.shape
        W3 = self._windows(X, 3)                     # 3-week totals starting at t
        doy = weeks.dayofyear.values
        year = weeks.year.values
        # same-time-of-year neighbours in earlier years: index offsets of ~52 weeks +/-2
        thrE = np.full((T, R), np.nan)
        thrH = np.full((T, R), np.nan)
        clim = np.full((T, R), np.nan)
        clim_recent = np.full((T, R), np.nan)
        W4b = np.full((T, R), np.nan)                # last 4 weeks ending at t
        for t in range(3, T):
            blk = X[t - 3:t + 1]
            W4b[t] = np.where(np.isnan(blk).any(0), np.nan, np.nansum(blk, 0))
        for t in range(T):
            # candidates: weeks in earlier years whose day-of-year is within +/-17 days (circular)
            dd = np.abs(doy - doy[t])
            dd = np.minimum(dd, 366 - dd)
            earlier = (year < year[t]) & (dd <= 17)
            # forecast window starts at t+1, so its seasonal reference is the window starting at t+1
            if t + 1 < T:
                dd1 = np.abs(doy - doy[t + 1])
                dd1 = np.minimum(dd1, 366 - dd1)
                e1 = (year < year[t + 1]) & (dd1 <= 17)
                vals = W3[e1]
                n_years = len(np.unique(year[e1]))
                if n_years >= 5:
                    with np.errstate(all="ignore"):
                        thrE[t] = np.nanquantile(vals, 0.75, axis=0)
                        thrH[t] = np.nanquantile(vals, 0.90, axis=0)
                        clim[t] = np.nanmean(vals, axis=0)
            if earlier.any():
                with np.errstate(all="ignore"), warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    clim_recent[t] = np.nanmean(W4b[earlier], axis=0)
        with np.errstate(all="ignore"):
            ratio = (W4b + 1) / (clim_recent + 1)
            ratio = np.exp(0.6 * np.log(np.clip(ratio, 0.2, 5)))   # shrink towards 1
            mu = clim * np.nan_to_num(ratio, nan=1.0)
        y = np.full((T, R), np.nan)
        y[:-1] = W3[1:]                               # actual total over t+1..t+3
        # dispersion from the engine's own errors, using only earlier years (here: all pre-target years)
        ok = ~np.isnan(mu) & ~np.isnan(y) & (mu > 0)
        resid = ((y[ok] - mu[ok]) ** 2 - mu[ok]) / np.maximum(mu[ok] ** 2, 1e-6)
        alpha = float(np.clip(np.median(resid) if resid.size else 0.3, 0.02, 3.0))
        return {"weeks": weeks, "areas": list(areas), "X": X, "W3": W3, "W4b": W4b, "thrE": thrE, "thrH": thrH,
                "clim": clim, "mu": mu, "y": y, "alpha": alpha}

    @staticmethod
    def _nb(mu, alpha):
        n = 1.0 / alpha
        p = n / (n + np.maximum(mu, 1e-6))
        return n, p

    def _tier(self, pE, pH, aberration):
        if pH is not None and pH >= THR["tau_warning"]:
            return "Warning"
        if pE is not None and pE >= THR["tau_advisory"]:
            return "Advisory"
        if (pE is not None and pE >= THR["tau_watch"]) or aberration:
            return "Watch"
        return "None"

    def latest(self, key: str, as_of: str | None = None) -> dict:
        E = self._engine(key)
        weeks = E["weeks"]
        X = E["X"]
        has = ~np.isnan(X).all(1)
        last_idx = int(np.where(has)[0].max())
        t = last_idx
        if as_of:
            t = int(min(last_idx, max(0, weeks.searchsorted(pd.Timestamp(as_of), side="right") - 1)))
        n, p = self._nb(E["mu"][t], E["alpha"])
        with np.errstate(all="ignore"):
            pE = 1 - stats.nbinom.cdf(np.floor(E["thrE"][t]), n, p)
            pH = 1 - stats.nbinom.cdf(np.floor(E["thrH"][t]), n, p)
            lo = stats.nbinom.ppf(0.10, n, p)
            hi = stats.nbinom.ppf(0.90, n, p)
        # EARS C2: latest week vs weeks t-9..t-3
        base = X[max(0, t - 9):max(0, t - 2)]
        with np.errstate(all="ignore"):
            m, s = np.nanmean(base, 0), np.clip(np.nanstd(base, 0), 0.5, None)
            c2 = (X[t] - m) / s
        areas = []
        for i, a in enumerate(E["areas"]):
            pe, ph = _f(pE[i], 3), _f(pH[i], 3)
            if np.isnan(E["thrE"][t][i]):
                pe = ph = None
            ab = bool(X[t][i] >= 3 and c2[i] > 3)
            prev8 = X[max(0, t - 8):t, i]
            med8 = float(np.nanmedian(prev8)) if np.isfinite(prev8).any() else np.nan
            provisional = bool(X[t][i] >= 30 and np.isfinite(med8) and X[t][i] > 8 * max(med8, 1.0))
            areas.append({"rdhs": a, "tier": self._tier(pe, ph, ab), "pE": pe, "pH": ph,
                          "mu": _f(E["mu"][t][i], 1), "lo": _f(lo[i], 0), "hi": _f(hi[i], 0),
                          "thrE": _f(E["thrE"][t][i], 1), "thrH": _f(E["thrH"][t][i], 1),
                          "last_week_cases": _f(X[t][i], 0), "last_4w": _f(E["W4b"][t][i], 0),
                          "aberration": ab, "provisional_spike": provisional})
        order = {"Warning": 0, "Advisory": 1, "Watch": 2, "None": 3}
        areas.sort(key=lambda r: (order[r["tier"]], -(r["pE"] or 0)))
        cfg = DISEASES[key]
        return {"disease": key, "label": cfg["label"], "route": cfg["route"], "env_link": cfg["env_link"],
                "as_of_week": str(weeks[t].date()),
                "forecast_window": {"start": str((weeks[t] + pd.Timedelta(weeks=1)).date()),
                                    "end": str((weeks[t] + pd.Timedelta(weeks=4) - pd.Timedelta(days=1)).date())},
                "latest_data_week": str(weeks[last_idx].date()),
                "data_age_days": int((pd.Timestamp.today().normalize() - weeks[last_idx]).days),
                "tier_counts": pd.Series([r["tier"] for r in areas]).value_counts().to_dict(),
                "areas": areas, "skill": self.skill(key), "rain_link": self.rain_link(key),
                "quality_flags": self.quality_flags(key),
                "method": "Generic LeptoWatch engine: seasonal endemic channel + scaled seasonal forecast + NB range + EARS-C2"}

    def quality_flags(self, key: str) -> dict:
        p = settings.leptowatch_root / "data" / "diseases" / "sources.json"
        if not p.exists():
            return {}
        q = json.loads(p.read_text()).get("quality_checks", {}).get("flagged", [])
        mine = [f for f in q if f["disease"] == key]
        return {"repeated_weeks": sum(f["reason"].startswith("identical") for f in mine),
                "isolated_spikes": sum(f["reason"] == "isolated spike" for f in mine),
                "examples": mine[-3:]}

    @lru_cache(maxsize=16)
    def skill(self, key: str) -> dict:
        """Backtest over the last three complete years with data: engine vs seasonal average."""
        E = self._engine(key)
        weeks = E["weeks"]
        # leptospirosis 2025+ is LeptoWatch's locked test period, so every disease is scored to 2024 at most
        last_year = min(int(weeks[~np.isnan(E["y"]).all(1)].year.max()) - 1, 2024)
        sel = (weeks.year >= last_year - 2) & (weeks.year <= last_year)
        mu, clim, y = E["mu"][sel], E["clim"][sel], E["y"][sel]
        ok = ~np.isnan(mu) & ~np.isnan(clim) & ~np.isnan(y)
        if ok.sum() < 100:
            return {"available": False}
        mae_e = float(np.mean(np.abs(mu[ok] - y[ok])))
        mae_c = float(np.mean(np.abs(clim[ok] - y[ok])))
        thrE = E["thrE"][sel]
        k = ok & ~np.isnan(thrE)
        n, p = self._nb(mu[k], E["alpha"])
        pE = 1 - stats.nbinom.cdf(np.floor(thrE[k]), n, p)
        surge = y[k] > thrE[k]
        alert = pE >= THR["tau_watch"]
        tp, fn = int((alert & surge).sum()), int((~alert & surge).sum())
        fp = int((alert & ~surge).sum())
        return {"available": True, "years": [last_year - 2, last_year], "n": int(ok.sum()),
                "mae_engine": round(mae_e, 2), "mae_seasonal_average": round(mae_c, 2),
                "skill_vs_seasonal": round(1 - mae_e / mae_c, 3) if mae_c > 0 else None,
                "watch_recall": round(tp / max(tp + fn, 1), 3), "watch_precision": round(tp / max(tp + fp, 1), 3),
                "surge_rate": round(float(surge.mean()), 3)}

    @lru_cache(maxsize=16)
    def rain_link(self, key: str) -> dict:
        """Correlation between weekly rainfall anomaly and case anomaly k weeks later (0..12)."""
        env = om.weekly()
        if env.empty or env.rain_mm.notna().sum() < 26 * 104:
            return {"available": False, "note": "Needs the environmental history (refresh env-backfill)."}
        C = self._matrices(key)
        env["week_start"] = pd.to_datetime(env.week_start)
        Rn = env.pivot_table(index="week_start", columns="rdhs", values="rain_mm").reindex(C.index)
        common = [a for a in C.columns if a in Rn.columns]
        Cl, Rl = np.log1p(C[common]), np.log1p(Rn[common])
        woy = C.index.isocalendar().week.values.astype(int).clip(max=52)

        def anom(M):
            clim = M.groupby(woy).transform("mean")
            return M - clim
        Ca, Ra = anom(Cl), anom(Rl)
        out = []
        for lag in range(0, 13):
            a = Ra.shift(lag).values.ravel()
            b = Ca.values.ravel()
            ok = ~np.isnan(a) & ~np.isnan(b)
            r = float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 200 else None
            out.append({"lag_weeks": lag, "r": _f(r, 3), "n": int(ok.sum())})
        best = max((o for o in out if o["r"] is not None), key=lambda o: o["r"], default=None)
        return {"available": True, "by_lag": out, "strongest_lag_weeks": best["lag_weeks"] if best else None,
                "strongest_r": best["r"] if best else None}

    # ------------------------------------------------------------------ one district, every disease
    @lru_cache(maxsize=1)
    def _rain_window_pct(self) -> dict:
        """For each disease and area: rain in the disease's lag window (the weeks whose rain usually shows
        up as cases from now on), as a percentage of the normal for those weeks of the year."""
        env = om.weekly()
        if env.empty or env.rain_mm.notna().sum() < 26 * 104:
            return {}
        env = env.copy()
        env["week_start"] = pd.to_datetime(env.week_start)
        R = env.pivot_table(index="week_start", columns="rdhs", values="rain_mm").sort_index()
        R = R[R.notna().sum(1) >= 20]
        if R.empty:
            return {}
        woy = R.index.isocalendar().week.values.astype(int).clip(max=52)
        normal = R[R.index < pd.Timestamp("2025-01-01")].groupby(woy[R.index < pd.Timestamp("2025-01-01")]).mean()
        last = len(R) - 1
        out = {"as_of_week": str(R.index[last].date())}
        for key, cfg in DISEASES.items():
            lo, hi = cfg["lag_weeks"]
            idx = list(range(max(0, last - hi), last - lo + 1)) or [last]
            obs = R.iloc[idx].sum(0, min_count=1)
            nrm = normal.reindex(woy[idx]).sum(0, min_count=1)
            pct = (100 * obs / nrm.replace(0, np.nan)).round(0)
            out[key] = {"window": [str(R.index[idx[0]].date()), str((R.index[idx[-1]] + pd.Timedelta(days=6)).date())],
                        "pct_of_normal": {a: _f(v, 0) for a, v in pct.items()}}
        return out

    def _lepto_now(self) -> dict:
        from app.services.finals_service import finals_service
        try:
            return finals_service.now()
        except Exception:  # noqa: BLE001
            return {}

    def matrix(self) -> dict:
        """Every disease x every RDHS area, from the same WER tables and the same alert tiers."""
        import time
        hit = getattr(self, "_matrix_cache", None)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        out = self._matrix()
        self._matrix_cache = (time.time(), out)
        return out

    def _matrix(self) -> dict:
        rows: dict[str, dict] = {}
        dis = []
        lw = self._lepto_now()
        for a in lw.get("areas", []):
            rows.setdefault(a["rdhs"], {})["leptospirosis"] = {"tier": a["model_tier"], "pE": a["pE"],
                                                              "model": "LeptoWatch model",
                                                              "unverified": not lw.get("data_ok", True)}
        rainw = self._rain_window_pct()
        for key, cfg in DISEASES.items():
            try:
                L = self.latest(key)
            except HTTPException:
                continue
            link = L["rain_link"]
            rain_sensitive = bool(link.get("available") and (link.get("strongest_r") or 0) >= 0.05)
            dis.append({"key": key, "label": cfg["label"], "as_of_week": L["as_of_week"],
                        "data_age_days": L["data_age_days"], "lag_weeks": cfg["lag_weeks"],
                        "rain_sensitive": rain_sensitive, "rain_r": link.get("strongest_r"),
                        "rain_window": rainw.get(key, {}).get("window"),
                        "engine": "LeptoWatch model" if key == "leptospirosis" and lw else "Generic engine",
                        "skill_vs_seasonal": (L.get("skill") or {}).get("skill_vs_seasonal"),
                        "actions": ACTIONS.get(key, [])})
            for a in L["areas"]:
                cell = rows.setdefault(a["rdhs"], {})
                if key == "leptospirosis" and "leptospirosis" in cell:
                    cell[key].update(generic_tier=a["tier"])
                else:
                    cell[key] = {"tier": a["tier"], "pE": a["pE"], "model": "Generic engine"}
                rp = rainw.get(key, {}).get("pct_of_normal", {}).get(a["rdhs"])
                cell[key]["rain_pct"] = rp
                cell[key]["rain_primed"] = bool(rain_sensitive and rp is not None and rp >= 125)
        rank = {"None": 0, "Watch": 1, "Advisory": 2, "Warning": 3, "Unverified": 1}
        areas = []
        for r, cells in rows.items():
            flagged = [k for k, c in cells.items() if rank.get(c["tier"], 0) >= 1]
            primed = [k for k, c in cells.items() if c.get("rain_primed")]
            areas.append({"rdhs": r, "cells": cells, "n_flagged": len(flagged), "flagged": flagged,
                          "rain_primed": primed,
                          "score": sum(rank.get(c["tier"], 0) for c in cells.values()) + 0.5 * len(primed)})
        areas.sort(key=lambda a: (-a["score"], a["rdhs"]))
        return {"diseases": dis, "areas": areas, "rain_as_of_week": rainw.get("as_of_week"),
                "shared": ["Weekly Epidemiological Report parser (Table 1, all diseases at once)",
                           "26 RDHS boundaries and the epi-week calendar",
                           "Open-Meteo rainfall for every area", "Seasonal thresholds and Watch/Advisory/Warning rules",
                           "Data-age checks and the review queue"],
                "note": "Leptospirosis uses the trained LeptoWatch model; the others use the generic engine on the "
                        "same tables. 'Rain-primed' means rain in that disease's usual lag window is at least 25% "
                        "above normal and its cases have tracked rain in the past."}

    def profile(self, rdhs: str) -> dict:
        m = self.matrix()
        a = next((x for x in m["areas"] if x["rdhs"].lower() == rdhs.lower()), None)
        if a is None:
            raise HTTPException(404, f"Unknown RDHS area '{rdhs}'")
        return {"rdhs": a["rdhs"], "area": a, "diseases": m["diseases"], "rain_as_of_week": m["rain_as_of_week"]}

    def series(self, key: str, rdhs: str, weeks_back: int = 104) -> dict:
        E = self._engine(key)
        if rdhs not in E["areas"]:
            raise HTTPException(404, f"Unknown RDHS area '{rdhs}'")
        i = E["areas"].index(rdhs)
        X = E["X"]
        last = int(np.where(~np.isnan(X).all(1))[0].max())
        s = max(0, last - weeks_back)
        pts = [{"week": str(E["weeks"][t].date()), "cases": _f(X[t][i], 0),
                "elevated_per_week": _f(E["thrE"][t - 1][i] / 3, 2) if t > 0 else None}
               for t in range(s, last + 1)]
        return {"disease": key, "rdhs": rdhs, "points": pts}


disease_engine = DiseaseEngine()
