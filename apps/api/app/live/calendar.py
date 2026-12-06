"""Reporting-week calendar for the Weekly Epidemiological Report (WER).

Weeks run Saturday-Friday up to 2025 and Monday-Sunday (ISO) from 2026. 27-28 Dec 2025 belong to no
week. Every week is identified by its start date.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

MONDAY_FROM = 2026


def _sat_week1(year: int) -> dt.date:
    jan2 = dt.date(year, 1, 2)
    return jan2 - dt.timedelta(days=(jan2.weekday() - 5) % 7)


def week_starts(first_year: int, until: dt.date) -> list[dt.date]:
    out = []
    for y in range(first_year, until.year + 2):
        if y >= MONDAY_FROM:
            d = dt.date.fromisocalendar(y, 1, 1)
            n = dt.date(y, 12, 28).isocalendar()[1]
        else:
            d = _sat_week1(y)
            n = 53 if (_sat_week1(y + 1) - d).days > 364 else 52
        for k in range(n):
            s = d + dt.timedelta(weeks=k)
            if s <= until:
                out.append(s)
    return sorted(set(out))


def week_of(dates: pd.Series) -> pd.Series:
    """Map each date to the start date of its reporting week (NaT for 27-28 Dec 2025)."""
    dates = pd.to_datetime(dates)
    if dates.empty:
        return dates
    starts = pd.to_datetime(pd.Series(week_starts(dates.min().year - 1, dates.max().date())))
    idx = starts.searchsorted(dates, side="right") - 1
    idx = idx.clip(0, len(starts) - 1)
    ws = pd.Series(starts.values[idx], index=dates.index)
    ws[(dates - ws).dt.days > 6] = pd.NaT
    ws[dates < starts.iloc[0]] = pd.NaT
    return ws


def current_week_start(today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    ws = week_of(pd.Series([pd.Timestamp(today)])).iloc[0]
    return ws.date() if pd.notna(ws) else today
