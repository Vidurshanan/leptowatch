"""One command to bring every input up to date before a demo.

    cd apps/api
    python -m app.live.refresh env              # last 70 days of rain + soil, and the 7-day forecast (~10 s)
    python -m app.live.refresh env-backfill     # one-off: daily history since 2016 for all 26 areas (~1 h)
    python -m app.live.refresh wer              # download new WER PDFs, parse all diseases, rebuild case tables
    python -m app.live.refresh features         # rebuild the model's feature table up to the current week
    python -m app.live.refresh all              # env + wer + features (skips steps that cannot run)

Every step writes what it did to data/live/refresh_log.json, which the Data tab shows.
If a step fails, the previous files stay in place and the failure is reported, never hidden.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from app import pkgpath  # noqa: F401  (makes the research package importable)
from app.config import settings
from app.live import openmeteo_env as om
from app.live.calendar import current_week_start, week_starts

ROOT = settings.leptowatch_root
LOG = ROOT / "data" / "live" / "refresh_log.json"


def _log_step(step: str, ok: bool, detail: dict | str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    log[step] = {"ok": ok, "at": dt.datetime.now().isoformat(timespec="seconds"), "detail": detail}
    LOG.write_text(json.dumps(log, indent=1, default=str))


# ----------------------------------------------------------------------------- environment
def step_env() -> dict:
    print("Environment: fetching the last 70 days and the 7-day forecast from Open-Meteo ...")
    st = om.refresh_live()
    print(json.dumps(st, indent=1))
    _log_step("env", st.get("ok", False), st)
    return st


def step_env_backfill(since: str) -> None:
    print(f"Environment history since {since} (resumable; safe to stop and re-run) ...")
    om.backfill(since)
    factors = om.rain_scaling()
    _log_step("env_backfill", True, {"since": since, **om.describe(om.load_cache()),
                                     "chirps_scaling_areas": len(factors)})


# ----------------------------------------------------------------------------- case data
def step_wer(pdf_dir: str | None) -> None:
    """Download new WER issues and rebuild the case tables with the audited research pipeline."""
    env = dict(os.environ)
    data_root = Path(env.get("LW_DATA_ROOT", ROOT / "data" / "pipeline"))
    env["LW_DATA_ROOT"] = str(data_root)
    env["PYTHONPATH"] = str(ROOT / "packages" / "leptowatch" / "src") + os.pathsep + env.get("PYTHONPATH", "")
    pdfs = Path(pdf_dir) if pdf_dir else data_root / "raw" / "wer_pdfs"
    pdfs.mkdir(parents=True, exist_ok=True)
    interim = data_root / "interim"

    def run(*args):
        print("  $", " ".join(args))
        subprocess.run([sys.executable, *args], check=True, env=env)

    if not any(pdfs.glob("*.pdf")):
        print("No WER PDFs on disk yet: fetching the public archive copy first (one-off).")
        run("-m", "leptowatch.data.wer_download", "archive")
    try:
        run("-m", "leptowatch.data.wer_download", "update")
    except subprocess.CalledProcessError as e:
        print("WARNING: could not reach the Epidemiology Unit site; parsing what is on disk.", e)
    run("-m", "leptowatch.data.wer_parse", str(pdfs), str(interim))
    run("-m", "leptowatch.data.wer_audit", str(interim))
    new_cases = data_root / "processed" / "cases_weekly.csv"
    run("-m", "leptowatch.data.cases", str(interim), str(new_cases))
    run("-m", "leptowatch.data.wer_parse_all", str(pdfs), str(ROOT / "data" / "interim" / "wer_rows_all_diseases.csv"),
        "--since-volume", "47")
    # adopt the new leptospirosis table only if it is at least as complete as the current one
    cur = pd.read_csv(settings.cases_processed_path)
    new = pd.read_csv(new_cases)
    cur_ok, new_ok = (cur.status == "ok").sum(), (new.status == "ok").sum()
    latest_new = new[new.status == "ok"].week_start.max()
    if new_ok >= cur_ok:
        backup = settings.cases_processed_path.with_suffix(".previous.csv")
        shutil.copy2(settings.cases_processed_path, backup)
        shutil.copy2(new_cases, settings.cases_processed_path)
        print(f"cases_weekly.csv updated: {cur_ok:,} -> {new_ok:,} accepted area-weeks; newest {latest_new}")
    else:
        print(f"NOT adopted: new table has fewer accepted rows ({new_ok:,} < {cur_ok:,}). Review the audit.")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_disease_panel.py")], check=True)
    _log_step("wer", True, {"accepted_rows": int(max(cur_ok, new_ok)), "newest_accepted_week": latest_new})


# ----------------------------------------------------------------------------- features
def extend_calendar(cases: pd.DataFrame, until: dt.date) -> pd.DataFrame:
    """Add empty 'not_yet_published' rows up to the current week so a forecast can be issued today."""
    cases = cases.copy()
    cases["week_start"] = pd.to_datetime(cases.week_start)
    last = cases.week_start.max().date()
    new_weeks = [w for w in week_starts(last.year, until) if w > last]
    if not new_weeks:
        return cases
    t0 = int(cases.t.max()) + 1
    areas = sorted(cases.rdhs.unique())
    rows = []
    for i, w in enumerate(new_weeks):
        iso = dt.date.fromisoformat(str(w))
        year, week = iso.isocalendar()[0], iso.isocalendar()[1]   # weeks are ISO from 2026
        for a in areas:
            rows.append({"week_start": pd.Timestamp(w), "rdhs": a, "year": year, "week": week,
                         "end": (pd.Timestamp(w) + pd.Timedelta(days=6)).strftime("%Y-%m-%d"),
                         "t": t0 + i, "cases": np.nan, "cases_ytd": np.nan, "pdf": np.nan,
                         "status": "not_yet_published"})
    return pd.concat([cases, pd.DataFrame(rows)], ignore_index=True)


def step_features() -> dict:
    from leptowatch.features.build import build_features

    cases = pd.read_csv(settings.cases_processed_path)
    cases = extend_calendar(cases, current_week_start())
    env = om.weekly()
    fc = om.forecast_total()
    if not env.empty and not fc.empty:            # the 7-day forecast belongs to the current issue week
        cw = pd.Timestamp(current_week_start())
        env = env.merge(fc.assign(week_start=cw), on=["rdhs", "week_start"], how="outer")
    env_used = not env.empty
    if env_used:
        env.to_csv(ROOT / "data" / "processed" / "env_weekly.csv", index=False)
    df = build_features(cases, env if env_used else None)
    out = settings.features_path
    if out.exists():
        shutil.copy2(out, out.with_suffix(".previous.parquet"))
    df.to_parquet(out, index=False)
    info = {"rows": len(df), "latest_issue_week": str(pd.to_datetime(df.issue_start).max().date()),
            "env_used": env_used,
            "rain_feature_coverage": round(float(df.rain_4w.notna().mean()), 3) if "rain_4w" in df else 0,
            "soil_feature_coverage": round(float(df.soil_4w.notna().mean()), 3) if "soil_4w" in df else 0}
    print(json.dumps(info, indent=1))
    _log_step("features", True, info)
    return info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["env", "env-backfill", "wer", "features", "all"])
    ap.add_argument("--since", default="2016-01-01", help="env-backfill start date")
    ap.add_argument("--pdf-dir", default=None, help="folder that already holds the WER PDFs")
    a = ap.parse_args()
    if a.step == "env":
        step_env()
    elif a.step == "env-backfill":
        step_env_backfill(a.since)
    elif a.step == "wer":
        step_wer(a.pdf_dir)
    elif a.step == "features":
        step_features()
    else:
        for name, fn in (("env", step_env), ("wer", lambda: step_wer(a.pdf_dir)), ("features", step_features)):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                print(f"STEP {name} FAILED: {e}")
                _log_step(name, False, str(e))


if __name__ == "__main__":
    main()
