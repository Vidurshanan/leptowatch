"""Rainfall and soil moisture for the 26 RDHS areas from Open-Meteo (free, no key, CC BY 4.0).

Why Open-Meteo: it serves ERA5 / ERA5-Land reanalysis and ECMWF forecasts through one keyless HTTP
API, so the dashboard can refresh environmental inputs live, in front of an audience, from any laptop.
The deployed model bundle was trained on this same source (Open-Meteo ERA5 archive at one
representative point per RDHS), so the model is fed the values UNSCALED: rescaling would shift its
inputs away from what it learned. CHIRPS 2023 (LeptoWatch_E3_rainfall_2023.csv) is used only as an
independent cross-check: the per-district CHIRPS / ERA5 ratio is stored and shown, never applied.

One sample point per RDHS area (its representative interior point, data/live/rdhs_points.json) is
used for history, live updates and forecasts alike, so anomalies always compare like with like.

Files (data/live/):
  env_daily.csv.gz     rdhs, date, rain_mm, soil_m3m3, kind (observed | forecast)
  env_meta.json        what was fetched, when, from where, newest observed day, errors
  rain_scaling.json    per-district CHIRPS / Open-Meteo factors (2023 overlap)
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.config import settings

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
LICENCE = "Open-Meteo (CC BY 4.0); ERA5 / ERA5-Land reanalysis (Copernicus); 7-day forecast from the Open-Meteo forecast API, best-match model blend (no single model pinned)"
TZ = "Asia/Colombo"


def live_dir() -> Path:
    p = settings.leptowatch_root / "data" / "live"
    p.mkdir(parents=True, exist_ok=True)
    return p


def points() -> dict[str, dict[str, float]]:
    d = json.loads((live_dir() / "rdhs_points.json").read_text())
    return {k: v[0] for k, v in d["points"].items()}


# ----------------------------------------------------------------------------- HTTP
def _get(url: str, params: dict, timeout: float = 60, retries: int = 4) -> Any:
    import httpx

    wait = 20.0
    for attempt in range(retries):
        try:
            r = httpx.get(url, params=params, timeout=timeout)
        except httpx.HTTPError as e:
            if attempt == retries - 1:
                raise RuntimeError(f"network error: {e}") from e
            time.sleep(3)
            continue
        if r.status_code == 429:                       # rate limit: back off and retry
            if attempt == retries - 1:
                raise RuntimeError("Open-Meteo rate limit reached; try again later")
            time.sleep(wait)
            wait *= 2
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        return r.json()
    raise RuntimeError("unreachable")


def _as_list(js: Any) -> list[dict]:
    return js if isinstance(js, list) else [js]


def _frame(js: dict, rdhs: str, kind: str) -> pd.DataFrame:
    """Daily rain (sum) and soil moisture (mean of hourly values) for one location."""
    d = js.get("daily") or {}
    out = pd.DataFrame({"date": pd.to_datetime(d.get("time", [])),
                        "rain_mm": pd.to_numeric(pd.Series(d.get("precipitation_sum", [])), errors="coerce")})
    h = js.get("hourly") or {}
    if h.get("time"):
        sm_key = next((k for k in h if k.startswith("soil_moisture")), None)
        if sm_key:
            hh = pd.DataFrame({"t": pd.to_datetime(h["time"]), "v": pd.to_numeric(pd.Series(h[sm_key]), errors="coerce")})
            daily = hh.groupby(hh.t.dt.normalize()).v.agg(["mean", "count"])
            daily = daily[daily["count"] >= 18]["mean"].rename("soil_m3m3")
            out = out.merge(daily, left_on="date", right_index=True, how="left")
    if "soil_m3m3" not in out:
        out["soil_m3m3"] = np.nan
    out["rdhs"], out["kind"] = rdhs, kind
    return out[["rdhs", "date", "rain_mm", "soil_m3m3", "kind"]]


def fetch_observed(start: dt.date, end: dt.date, areas: list[str] | None = None,
                   per_request: int = 26, pause: float = 1.0, log=print) -> pd.DataFrame:
    """Reanalysis (ERA5 / ERA5-Land via 'best match') for [start, end], one point per area."""
    pts = points()
    areas = areas or sorted(pts)
    frames = []
    for i in range(0, len(areas), per_request):
        chunk = areas[i:i + per_request]
        js = _get(ARCHIVE, {
            "latitude": ",".join(str(pts[a]["lat"]) for a in chunk),
            "longitude": ",".join(str(pts[a]["lon"]) for a in chunk),
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "daily": "precipitation_sum", "hourly": "soil_moisture_0_to_7cm", "timezone": TZ,
        }, timeout=180)
        for a, item in zip(chunk, _as_list(js)):
            frames.append(_frame(item, a, "observed"))
        log(f"  observed {start}..{end}: {len(chunk)} areas")
        time.sleep(pause)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def fetch_forecast(days: int = 7) -> pd.DataFrame:
    """ECMWF / best-match daily rainfall forecast for the next `days` days."""
    pts = points()
    areas = sorted(pts)
    js = _get(FORECAST, {
        "latitude": ",".join(str(pts[a]["lat"]) for a in areas),
        "longitude": ",".join(str(pts[a]["lon"]) for a in areas),
        "daily": "precipitation_sum", "forecast_days": days, "timezone": TZ,
    })
    return pd.concat([_frame(item, a, "forecast") for a, item in zip(areas, _as_list(js))], ignore_index=True)


# ----------------------------------------------------------------------------- cache
def _cache_path() -> Path:
    return live_dir() / "env_daily.csv.gz"


def _meta_path() -> Path:
    return live_dir() / "env_meta.json"


def load_cache() -> pd.DataFrame:
    p = _cache_path()
    if not p.exists():
        return pd.DataFrame(columns=["rdhs", "date", "rain_mm", "soil_m3m3", "kind"])
    df = pd.read_csv(p, parse_dates=["date"])
    return df


def load_meta() -> dict:
    p = _meta_path()
    return json.loads(p.read_text()) if p.exists() else {}


def _save(df: pd.DataFrame, meta: dict) -> None:
    df = df.sort_values(["rdhs", "kind", "date"])
    df.to_csv(_cache_path(), index=False, float_format="%.4f")
    _meta_path().write_text(json.dumps(meta, indent=1, default=str))


def merge_observed(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """New observed values replace old ones for the same day (reanalysis gets revised)."""
    obs = pd.concat([old[old.kind == "observed"], new], ignore_index=True)
    obs = obs.dropna(subset=["rain_mm", "soil_m3m3"], how="all")
    return obs.drop_duplicates(["rdhs", "date"], keep="last")


def refresh_live(days_back: int = 70, log=print) -> dict:
    """Update the last `days_back` days and the 7-day forecast. Never deletes the cache on failure."""
    today = dt.date.today()
    meta = load_meta()
    cache = load_cache()
    status: dict[str, Any] = {"attempted_at": dt.datetime.now().isoformat(timespec="seconds"), "errors": []}
    obs_new = fc_new = None
    try:
        obs_new = fetch_observed(today - dt.timedelta(days=days_back), today - dt.timedelta(days=1), log=log)
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"observed: {e}")
    try:
        fc_new = fetch_forecast(7)
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"forecast: {e}")
    obs = merge_observed(cache, obs_new) if obs_new is not None else cache[cache.kind == "observed"]
    fc = fc_new if fc_new is not None else cache[cache.kind == "forecast"]
    df = pd.concat([obs, fc], ignore_index=True)
    if obs_new is not None:
        meta["observed_fetched_at"] = status["attempted_at"]
    if fc_new is not None:
        meta["forecast_fetched_at"] = status["attempted_at"]
        meta["forecast_issued_for"] = today.isoformat()
    meta.update(describe(df))
    meta["last_attempt"] = status
    meta["source"] = {"observed": ARCHIVE, "forecast": FORECAST, "licence": LICENCE,
                      "points": "data/live/rdhs_points.json (one interior point per RDHS)"}
    _save(df, meta)
    status["ok"] = not status["errors"]
    status.update(describe(df))
    return status


def backfill(since: str = "2016-01-01", log=print) -> None:
    """One-off history download, one area at a time, resumable, gentle on the free rate limit.

    Each location-year counts as ~26 'calls' on Open-Meteo's fair-use meter (600/min, 5000/h,
    10000/day), so the full 26-area history is fetched area by area with pauses. Re-running skips
    areas already complete.
    """
    start = dt.date.fromisoformat(since)
    end = dt.date.today() - dt.timedelta(days=1)
    cache = load_cache()
    pts = points()
    used_this_hour, hour_started = 0.0, time.time()
    for k, area in enumerate(sorted(pts), start=1):
        have = cache[(cache.rdhs == area) & (cache.kind == "observed")]
        if len(have) and have.date.min().date() <= start + dt.timedelta(days=3) and \
                have.date.max().date() >= end - dt.timedelta(days=10):
            log(f"[{k}/26] {area}: already complete")
            continue
        # only download what is missing: earlier history and/or recent days
        spans = []
        if len(have):
            lo, hi = have.date.min().date(), have.date.max().date()
            if start < lo - dt.timedelta(days=3):
                spans.append((start, lo - dt.timedelta(days=1)))
            if hi < end - dt.timedelta(days=10):
                spans.append((hi + dt.timedelta(days=1), end))
        else:
            spans.append((start, end))
        cost = sum((b - a).days + 1 for a, b in spans) / 14.0
        if used_this_hour + cost > 4800:
            wait = max(0, 3600 - (time.time() - hour_started)) + 30
            log(f"  pausing {wait / 60:.0f} min for Open-Meteo's hourly fair-use limit")
            time.sleep(wait)
            used_this_hour, hour_started = 0.0, time.time()
        parts = []
        for a, b in spans:
            log(f"[{k}/26] {area}: downloading {a}..{b}")
            parts.append(fetch_observed(a, b, areas=[area], log=lambda *_: None))
        new = pd.concat(parts, ignore_index=True)
        keep = cache[~((cache.rdhs == area) & (cache.kind == "observed") & cache.date.isin(new.date))]
        cache = pd.concat([keep, new], ignore_index=True).sort_values(["rdhs", "kind", "date"]).reset_index(drop=True)
        meta = load_meta()
        meta.update(describe(cache))
        meta["backfill"] = {"since": since, "updated_at": dt.datetime.now().isoformat(timespec="seconds")}
        _save(cache, meta)
        used_this_hour += cost
        time.sleep(max(1.0, cost / 10))               # ~600 calls/min ceiling
    log("backfill complete")


def describe(df: pd.DataFrame) -> dict:
    obs = df[df.kind == "observed"]
    out = {"areas": int(obs.rdhs.nunique()) if len(obs) else 0}
    for col in ("rain_mm", "soil_m3m3"):
        o = obs[obs[col].notna()]
        out[f"{col}_first_day"] = str(o.date.min().date()) if len(o) else None
        out[f"{col}_last_day"] = str(o.date.max().date()) if len(o) else None
    f = df[df.kind == "forecast"]
    out["forecast_days"] = [str(f.date.min().date()), str(f.date.max().date())] if len(f) else None
    return out


# ----------------------------------------------------------------------------- CHIRPS consistency
def rain_scaling(cache: pd.DataFrame | None = None) -> dict[str, float]:
    """Cross-check only: CHIRPS 2023 total / Open-Meteo 2023 total per area (clipped to 0.5-2). Not applied to model inputs."""
    p = live_dir() / "rain_scaling.json"
    cache = load_cache() if cache is None else cache
    obs = cache[(cache.kind == "observed") & (cache.date.dt.year == 2023)]
    chirps_csv = settings.rainfall_2023_path
    if obs.empty or not chirps_csv.exists():
        return json.loads(p.read_text())["factors"] if p.exists() else {}
    ch = pd.read_csv(chirps_csv)
    wk = [c for c in ch.columns if c.startswith("w_")]
    ch["total"] = ch[wk].sum(axis=1)
    name = {"Mullattivu": "Mullaitivu", "Moneragala": "Monaragala"}
    tot = dict(zip(ch.ADM2_NAME.replace(name), ch.total))
    tot.setdefault("Kalmunai", tot.get("Ampara"))       # Kalmunai sits inside Ampara district
    om = obs.groupby("rdhs").rain_mm.sum()
    days = obs.groupby("rdhs").rain_mm.count()
    factors = {}
    for a, v in om.items():
        if a in tot and v > 0 and days[a] >= 360:
            factors[a] = float(np.clip(tot[a] / v, 0.5, 2.0))
    p.write_text(json.dumps({"method": "CHIRPS 2023 total / Open-Meteo 2023 total, clipped to [0.5, 2]",
                             "factors": factors}, indent=1))
    return factors


# ----------------------------------------------------------------------------- weekly table
def weekly(cache: pd.DataFrame | None = None, scaled: bool = False) -> pd.DataFrame:
    """Weekly table in the research pipeline's env_weekly.csv format, plus a 7-day forecast total."""
    from app.live.calendar import week_of

    cache = load_cache() if cache is None else cache
    obs = cache[cache.kind == "observed"].copy()
    if obs.empty:
        return pd.DataFrame(columns=["rdhs", "week_start", "rain_mm", "rain_days", "soil_m3m3", "soil_days"])
    if scaled:
        f = rain_scaling(cache)
        obs["rain_mm"] = obs.rain_mm * obs.rdhs.map(f).fillna(1.0)
    obs["week_start"] = week_of(obs.date)
    g = obs.dropna(subset=["week_start"]).groupby(["rdhs", "week_start"])
    out = pd.DataFrame({"rain_mm": g.rain_mm.sum(min_count=1), "rain_days": g.rain_mm.count(),
                        "soil_m3m3": g.soil_m3m3.mean(), "soil_days": g.soil_m3m3.count()}).reset_index()
    # a partial week is not a weekly total: drop rain totals with fewer than 7 days
    out.loc[out.rain_days < 7, "rain_mm"] = np.nan
    out.loc[out.soil_days < 4, "soil_m3m3"] = np.nan
    return out


def forecast_total(cache: pd.DataFrame | None = None) -> pd.DataFrame:
    cache = load_cache() if cache is None else cache
    fc = cache[cache.kind == "forecast"].copy()
    if fc.empty:
        return pd.DataFrame(columns=["rdhs", "rain_fcst_7d"])
    return fc.groupby("rdhs").rain_mm.sum(min_count=1).rename("rain_fcst_7d").reset_index()
