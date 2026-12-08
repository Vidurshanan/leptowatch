"""River discharge for the 26 RDHS areas from GloFAS v4 (Copernicus EMS), served keyless by the
Open-Meteo Flood API (https://flood-api.open-meteo.com/v1/flood, CC BY 4.0, data from 1984 plus a
forecast of up to 7 months).

What it is used for (proposal Section 5, "GloFAS river discharge"):
  * context on This week and the Response desk: is the river near this district high for the time of year,
    and does the GloFAS forecast expect it to be high in the next 2 weeks?
  * a candidate trigger and model input that is TESTED before use (scripts/river_link.py). It is not fed to
    the frozen forecasting model, which was trained without river data; feeding it now would push the model
    outside what it learned.

Honest limit: GloFAS is a 0.05 degree (about 5 km) grid and the API returns the largest river within about
5 km of the point. One representative point per RDHS (data/live/rdhs_points.json, or a river point in
data/live/river_points.json if the team adds one) is a rough proxy for the district's main river, not a
flood map.

Files (data/live/): river_daily.csv.gz (rdhs, date, discharge_m3s, kind observed|forecast), river_meta.json.

    cd apps/api
    python -m app.live.refresh river-backfill      # one-off, daily discharge since 2007 (about 1 minute)
    python -m app.live.refresh river               # last 60 days + 30-day forecast (seconds)
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.live import openmeteo_env as om

URL = "https://flood-api.open-meteo.com/v1/flood"
LICENCE = "GloFAS v4 (Copernicus Emergency Management Service) via Open-Meteo Flood API (CC BY 4.0)"


def _cache_path() -> Path:
    return om.live_dir() / "river_daily.csv.gz"


def _meta_path() -> Path:
    return om.live_dir() / "river_meta.json"


def points() -> dict[str, dict[str, float]]:
    custom = om.live_dir() / "river_points.json"
    pts = om.points()
    if custom.exists():                       # optional: a point on the district's main river, chosen by the team
        pts.update(json.loads(custom.read_text()))
    return pts


def load_cache() -> pd.DataFrame:
    p = _cache_path()
    if not p.exists():
        return pd.DataFrame(columns=["rdhs", "date", "discharge_m3s", "kind"])
    d = pd.read_csv(p, parse_dates=["date"])
    return d


def _fetch(names: list[str], pts: dict, **params) -> pd.DataFrame:
    js = om._get(URL, {"latitude": ",".join(str(pts[n]["lat"]) for n in names),
                       "longitude": ",".join(str(pts[n]["lon"]) for n in names),
                       "daily": "river_discharge", **params}, timeout=120)
    out = []
    for n, j in zip(names, om._as_list(js)):
        d = j.get("daily") or {}
        out.append(pd.DataFrame({"rdhs": n, "date": pd.to_datetime(d.get("time", [])),
                                 "discharge_m3s": pd.to_numeric(pd.Series(d.get("river_discharge", [])), errors="coerce")}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def _save(new: pd.DataFrame, note: dict) -> None:
    old = load_cache()
    # observed values win over earlier forecasts for the same day
    allv = pd.concat([old, new], ignore_index=True)
    allv["_o"] = (allv.kind == "observed").astype(int)
    allv = allv.sort_values(["rdhs", "date", "_o"]).drop_duplicates(["rdhs", "date"], keep="last").drop(columns="_o")
    allv.to_csv(_cache_path(), index=False, compression="gzip")
    meta = json.loads(_meta_path().read_text()) if _meta_path().exists() else {}
    meta.update(note, source=LICENCE, rows=len(allv),
                newest_observed=str(allv[allv.kind == "observed"].date.max().date()) if (allv.kind == "observed").any() else None)
    _meta_path().write_text(json.dumps(meta, indent=1, default=str))


def backfill(since: str = "2007-01-01") -> dict:
    pts = points()
    names = sorted(pts)
    end = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    frames = []
    for i in range(0, len(names), 6):        # a few points per call keeps responses small
        part = _fetch(names[i:i + 6], pts, start_date=since, end_date=end)
        frames.append(part.assign(kind="observed"))
        print(f"  river discharge: {', '.join(names[i:i + 6])} done")
    new = pd.concat(frames, ignore_index=True)
    _save(new, {"backfill_since": since, "backfill_at": dt.datetime.now().isoformat(timespec="seconds")})
    return describe()


def refresh_live(past_days: int = 60, forecast_days: int = 30) -> dict:
    try:
        pts = points()
        names = sorted(pts)
        d = _fetch(names, pts, past_days=past_days, forecast_days=forecast_days)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "errors": [str(e)]}
    today = pd.Timestamp(dt.date.today())
    d["kind"] = np.where(d.date < today, "observed", "forecast")
    _save(d, {"live_at": dt.datetime.now().isoformat(timespec="seconds")})
    return {"ok": True, "errors": [], **describe()}


def describe() -> dict:
    c = load_cache()
    if c.empty:
        return {"rows": 0}
    o = c[c.kind == "observed"]
    return {"rows": len(c), "areas": int(c.rdhs.nunique()), "first": str(c.date.min().date()),
            "newest_observed": str(o.date.max().date()) if len(o) else None,
            "forecast_to": str(c[c.kind == "forecast"].date.max().date()) if (c.kind == "forecast").any() else None}


def weekly(cache: pd.DataFrame | None = None) -> pd.DataFrame:
    """rdhs, week_start, river_max (largest daily discharge of the issue week), observed days only."""
    from app.live.calendar import week_of

    c = load_cache() if cache is None else cache
    o = c[c.kind == "observed"].copy()
    if o.empty:
        return pd.DataFrame(columns=["rdhs", "week_start", "river_max"])
    o["week_start"] = week_of(o.date)
    g = o.dropna(subset=["week_start"]).groupby(["rdhs", "week_start"]).discharge_m3s
    w = pd.DataFrame({"river_max": g.max(), "n": g.count()}).reset_index()
    w.loc[w.n < 5, "river_max"] = np.nan
    return w.drop(columns="n")


def status(issue: pd.Timestamp) -> dict:
    """Per district: this week's peak as a percentile of the same district's history for the same months
    (earlier years only), and the GloFAS forecast peak for the next 14 days on the same scale."""
    c = load_cache()
    if c.empty:
        return {}
    out = {}
    end = issue + pd.Timedelta(days=6)
    for r, g in c.groupby("rdhs"):
        hist = g[(g.kind == "observed") & (g.date < issue - pd.Timedelta(days=365 // 2))]
        season = hist[hist.date.dt.month.isin({(issue.month - 2) % 12 + 1, issue.month, issue.month % 12 + 1})].discharge_m3s.dropna()
        if len(season) < 365:
            continue
        p95 = float(season.quantile(0.95))
        wk = g[(g.date >= issue) & (g.date <= end) & (g.kind == "observed")].discharge_m3s
        fc = g[(g.kind == "forecast") & (g.date > g[g.kind == "observed"].date.max()) &
               (g.date <= g[g.kind == "observed"].date.max() + pd.Timedelta(days=14))].discharge_m3s
        now = float(wk.max()) if wk.notna().any() else None
        fpk = float(fc.max()) if fc.notna().any() else None
        pct = lambda v: None if v is None else round(float((season < v).mean()) * 100, 1)  # noqa: E731
        out[r] = {"week_peak_m3s": None if now is None else round(now, 1), "week_pctile": pct(now),
                  "fcst14_peak_m3s": None if fpk is None else round(fpk, 1), "fcst14_pctile": pct(fpk),
                  "p95_m3s": round(p95, 1), "high_now": bool(now is not None and now >= p95),
                  "high_forecast": bool(fpk is not None and fpk >= p95)}
    return out
