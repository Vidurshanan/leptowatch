"""Automatic refresh while the API is running.

Every LW_ENV_REFRESH_HOURS (default 6) the API fetches the latest rainfall, soil moisture and the
7-day forecast and rebuilds the feature table, so This week always uses the newest weather without
anyone running a command. Once a day (LW_WER_CHECK_HOURS, default 24, first check one hour after start) it also checks the
Ministry site for a new Weekly Epidemiological Report and rebuilds the case tables only if a new PDF
arrived, but only when the PDF tools (Poppler) are installed on
the machine; hosts without them (for example Render's free tier) skip that step and say so, and the
weekly case update is then run with `python -m app.live.refresh wer` (or a scheduled task).

Switch it off with LW_AUTO_REFRESH=0. LW_AUTO_ENV=0 / LW_AUTO_WER=0 skip only the data refreshes (for example
to test team-group acknowledgements without touching any data file). A failed step keeps the previous files and is logged; it never
takes the API down. The Data tab shows the last and next run from status().
"""
from __future__ import annotations

import datetime as dt
import os
import threading
import time

from app import pkgpath  # noqa: F401

_state: dict = {"enabled": False, "env": {}, "wer": {}, "started_at": None}
_lock = threading.Lock()


def _hours(name: str, default: float) -> float:
    try:
        return max(0.25, float(os.environ.get(name, default)))
    except ValueError:
        return default


def _pdf_tools() -> bool:
    try:
        from leptowatch.data import poppler
        return bool(poppler.tool("pdftotext"))
    except Exception:  # noqa: BLE001
        return False


def enabled() -> bool:
    from app.config import low_memory
    v = os.environ.get("LW_AUTO_REFRESH")
    if v is None or v.strip() == "":
        return not low_memory()       # a 512 MB host cannot rebuild the feature table in-process; data comes by git push
    return v.strip().lower() not in ("0", "false", "no", "off")


def _now() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


def _run_env() -> None:
    from app.services.finals_service import finals_service

    st = {"last_run": _now().isoformat()}
    try:
        r = finals_service.refresh_env()
        st.update(ok=bool(r.get("ok")), errors=r.get("errors", []), rain_last_day=r.get("rain_mm_last_day"))
    except Exception as e:  # noqa: BLE001
        st.update(ok=False, errors=[str(e)])
    st["next_run"] = (_now() + dt.timedelta(hours=_hours("LW_ENV_REFRESH_HOURS", 6))).isoformat()
    with _lock:
        _state["env"] = st


def _run_wer() -> None:
    st = {"last_run": _now().isoformat()}
    if not _pdf_tools():
        st.update(ok=None, skipped=True,
                  note="PDF tools (Poppler) are not installed on this server, so new WER issues are added "
                       "by running `python -m app.live.refresh wer` on a machine that has them.")
    else:
        try:
            from app.live.refresh import step_wer_if_new
            from app.services.disease_service import disease_engine
            from app.services.finals_service import finals_service

            r = step_wer_if_new()
            if r.get("rebuilt"):
                finals_service.reload()
                disease_engine.reset()
            st.update(ok=True, **r)
        except BaseException as e:  # noqa: BLE001  (step_wer raises SystemExit on a failed parse)
            st.update(ok=False, errors=[str(e) or type(e).__name__])
    st["next_run"] = (_now() + dt.timedelta(hours=_hours("LW_WER_CHECK_HOURS", 24))).isoformat()
    with _lock:
        _state["wer"] = st


def _run_team() -> None:
    """Team-group rehearsal only: log Acknowledge presses and send one escalation when 48 h pass."""
    try:
        from app.services import team_notify as tn
        if not tn.config()["enabled"]:
            return
        n = tn.poll_acks()
        esc = tn.escalate_overdue()
        with _lock:
            _state["team"] = {"last_run": _now().isoformat(), "acks_logged": n, "escalated": esc}
    except Exception as e:  # noqa: BLE001
        with _lock:
            _state["team"] = {"last_run": _now().isoformat(), "error": str(e)}


def _loop() -> None:
    time.sleep(float(os.environ.get("LW_AUTO_FIRST_DELAY_S", 20)))   # let the API finish starting
    next_env = 0.0
    next_team = 0.0
    # the first WER check waits (default 1 h) so a fresh start, such as a live demo, stays quick
    next_wer = time.time() + _hours("LW_WER_FIRST_DELAY_HOURS", 1) * 3600
    while True:
        t = time.time()
        if t >= next_env and os.environ.get("LW_AUTO_ENV", "1") != "0":
            _run_env()
            next_env = t + _hours("LW_ENV_REFRESH_HOURS", 6) * 3600
        if t >= next_team:
            _run_team()
            next_team = t + 60
        if t >= next_wer and os.environ.get("LW_AUTO_WER", "1") != "0":
            _run_wer()
            next_wer = t + _hours("LW_WER_CHECK_HOURS", 24) * 3600
        time.sleep(60)


def start() -> None:
    if not enabled() or _state["started_at"]:
        return
    _state.update(enabled=True, started_at=_now().isoformat())
    threading.Thread(target=_loop, name="lw-auto-refresh", daemon=True).start()


def status() -> dict:
    with _lock:
        return {
            "enabled": _state["enabled"],
            "started_at": _state["started_at"],
            "env_every_hours": _hours("LW_ENV_REFRESH_HOURS", 6),
            "wer_every_hours": _hours("LW_WER_CHECK_HOURS", 24),
            "pdf_tools_available": _pdf_tools(),
            "env": dict(_state["env"]), "wer": dict(_state["wer"]), "team": dict(_state.get("team", {})),
            "how_to_disable": "set LW_AUTO_REFRESH=0",
        }
