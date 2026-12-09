"""Forecast Simulator (v16): one district at a time, three modes.

history  - what the system would have said at a past issue week (out-of-fold, pre-2025 only) beside what happened
latest   - the live forecast for the latest issue week: 3-6 week outlook, +1-2 safety net, +1..+5 week-by-week
whatif   - the live models re-run with recent rainfall scaled: a what-if, not a model prediction

The 2025+ locked test period is never served here.
"""
from __future__ import annotations

import pickle
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.config import settings
from app.services.finals_service import LOCKED_FROM, THRESHOLDS, _f, finals_service as fs

WHATIF_LABEL = "What-if, not a model prediction: recent rainfall changed by hand, everything else as observed."


def _root() -> Path:
    return settings.leptowatch_root


@lru_cache(maxsize=1)
def weekly_bundle():
    p = _root() / "data" / "staging" / "model_readiness" / "bundle_weekly.pkl"
    if not p.exists():
        return None
    with open(p, "rb") as fh:
        return pickle.load(fh)


@lru_cache(maxsize=1)
def weekly_oof() -> pd.DataFrame | None:
    p = _root() / "data" / "staging" / "model_experiments" / "oof_weekly.parquet"
    if not p.exists():
        return None
    d = pd.read_parquet(p, columns=["rdhs", "issue_start", "h", "mu", "lo_roll", "hi_roll", "y35"])
    d = d.rename(columns={"lo_roll": "lo", "hi_roll": "hi"})
    d["rdhs"] = d.rdhs.astype("category")
    d["issue_start"] = pd.to_datetime(d.issue_start)
    return d[d.issue_start < pd.Timestamp(LOCKED_FROM)]


def _rdhs(name: str) -> str:
    names = fs.features().rdhs.unique()
    hit = next((r for r in names if r.lower() == name.lower()), None)
    if hit is None:
        raise HTTPException(404, f"Unknown RDHS area '{name}'")
    return hit


def weekly_fan(rows: pd.DataFrame, issue: pd.Timestamp) -> dict[str, list[dict]]:
    """+1..+5 week-by-week forecast for the given feature rows (one row per district)."""
    b = weekly_bundle()
    if b is None or rows.empty:
        return {}
    x = rows.copy()
    x["thrE35"], x["thrH35"] = np.nan, np.nan
    out: dict[str, list[dict]] = {r: [] for r in x.rdhs}
    for h in sorted(b["models"]):
        m = b["models"][h]
        try:
            p = m["B"].predict(x)
        except Exception:                                   # noqa: BLE001 - never break the page
            return {}
        lo = np.clip(p["q0.1"].values - m["Q"], 0, None)
        hi = p["q0.9"].values + m["Q"]
        wk = str((issue + pd.Timedelta(weeks=h)).date())
        for r, mu, l_, h_ in zip(x.rdhs, p.mu.values, lo, hi):
            out[r].append({"h": int(h), "week": wk, "mu": _f(mu, 1), "lo": _f(l_, 1), "hi": _f(h_, 1)})
    return out


def _weekly_cases(rdhs: str, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    c = fs.cases()
    c = c[(c.rdhs == rdhs) & (c.week_start >= start) & (c.week_start <= end)].sort_values("week_start")
    return [{"week": str(r.week_start.date()), "cases": _f(r.cases, 0) if r.status == "ok" else None}
            for r in c.itertuples()]


# ------------------------------------------------------------------ history
def history(rdhs: str, issue: str | None = None) -> dict:
    rdhs = _rdhs(rdhs)
    m = fs._oof()
    d = m[(m.rdhs == rdhs) & (m.issue_start < pd.Timestamp(LOCKED_FROM))].sort_values("t")
    weeks = [str(x.date()) for x in d.issue_start]
    if not weeks:
        raise HTTPException(404, "No backtest weeks")
    if issue is None:
        issue = weeks[-1]
    it = pd.Timestamp(issue)
    if it >= pd.Timestamp(LOCKED_FROM):
        raise HTTPException(400, "2025 onwards is the locked test period and cannot be replayed")
    row = d[d.issue_start == it]
    if row.empty:
        raise HTTPException(404, f"No backtest forecast for {rdhs} at {issue}")
    r = row.iloc[0]
    wo = weekly_oof()
    fan = []
    if wo is not None:
        w = wo[(wo.rdhs == rdhs) & (wo.issue_start == it)].sort_values("h")
        fan = [{"h": int(x.h), "week": str((it + pd.Timedelta(weeks=int(x.h))).date()), "mu": _f(x.mu, 1),
                "lo": _f(x.lo, 1), "hi": _f(x.hi, 1), "actual": _f(x.y35, 0)} for x in w.itertuples()]
    return {
        "mode": "history", "rdhs": rdhs, "issue_week": str(it.date()),
        "weeks_available": {"first": weeks[0], "last": weeks[-1]},
        "target_window": {"start": str((it + pd.Timedelta(weeks=3)).date()),
                          "end": str((it + pd.Timedelta(weeks=6) - pd.Timedelta(days=1)).date())},
        "outlook": {"tier": r.tier, "pE": _f(r.pE, 3), "mu": _f(r.mu, 1), "lo": _f(r.lo, 1), "hi": _f(r.hi, 1),
                    "lo_aci": _f(r.get("lo_aci"), 1), "hi_aci": _f(r.get("hi_aci"), 1),
                    "thrE35": _f(r.thrE35, 1), "actual": _f(r.y35, 0),
                    "surge": None if pd.isna(r.surgeE) else bool(r.surgeE),
                    "inside_range": None if pd.isna(r.y35) else bool(r.lo <= r.y35 <= r.hi)},
        "weekly": fan,
        "cases": _weekly_cases(rdhs, it - pd.Timedelta(weeks=26), it + pd.Timedelta(weeks=6)),
        "thresholds": THRESHOLDS,
        "note": "Out-of-fold: this forecast was made by a model that had not seen this week or anything after it. "
                "Only weeks before 2025 can be replayed; 2025 onwards is the locked test.",
    }


# ------------------------------------------------------------------ latest
def latest(rdhs: str) -> dict:
    rdhs = _rdhs(rdhs)
    now = fs.now()
    a = next(x for x in now["areas"] if x["rdhs"] == rdhs)
    issue = pd.Timestamp(now["issue_week"])
    f = fs.features()
    rows = f[f.issue_start == issue]
    fan = weekly_fan(rows, issue).get(rdhs, [])
    return {
        "mode": "latest", "rdhs": rdhs, "issue_week": now["issue_week"], "target_window": now["target_window"],
        "data_ok": now["data_ok"], "problems": now["problems"],
        "outlook": {k: a.get(k) for k in ("tier", "model_tier", "rule", "pE", "pH", "mu", "lo", "hi", "plan_hi", "thrE35", "reasons")},
        "next2": a.get("next2"), "weekly": fan,
        "cases": _weekly_cases(rdhs, issue - pd.Timedelta(weeks=26), issue),
        "weekly_note": _weekly_note(),
        "model": now["model"],
    }


def _weekly_note() -> str | None:
    b = weekly_bundle()
    if b is None:
        return None
    return (f"Week-by-week models (one per week ahead), trained to issue week {b['trained_through']}; "
            "inputs: case history, rainfall, season, district. Backtested on 2013-2024 only.")


# ------------------------------------------------------------------ what-if
def whatif(rdhs: str, rain_pct: float, issue: str | None = None) -> dict:
    rdhs = _rdhs(rdhs)
    if issue is not None:
        latest_wk = fs.issue_weeks()["latest_issue_week"]
        if pd.Timestamp(issue) >= pd.Timestamp(LOCKED_FROM) and str(pd.Timestamp(issue).date()) != str(pd.Timestamp(latest_wk).date()):
            raise HTTPException(400, "2025 onwards is the locked test period: what-if runs on the latest week or weeks before 2025")
    w = fs.whatif(rain_pct, issue)
    a = next(x for x in w["areas"] if x["rdhs"] == rdhs)
    issue = pd.Timestamp(w["issue_week"])
    f = fs.features()
    base_rows = f[f.issue_start == issue]
    rows = fs.scale_rain(base_rows.copy(), rain_pct / 100.0)
    fan = weekly_fan(rows, issue).get(rdhs, [])
    base_fan = weekly_fan(base_rows, issue).get(rdhs, [])
    return {"mode": "whatif", "label": WHATIF_LABEL, "rdhs": rdhs, "issue_week": w["issue_week"], "rain_pct": rain_pct,
            "outlook": a, "weekly": fan, "weekly_as_observed": base_fan,
            "island": {"changed": w["changed"], "tier_counts": w["tier_counts"], "base_tier_counts": w["base_tier_counts"]},
            "note": w["note"] + ("" if issue is None else " Past week: the live model saw this week in training, so this is in-sample, unlike the Past week replay.")}
