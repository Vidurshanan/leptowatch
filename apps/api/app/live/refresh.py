"""One command to bring every input up to date before a demo.

    cd apps/api
    python -m app.live.refresh env              # last 70 days of rain + soil, and the 7-day forecast (~10 s)
    python -m app.live.refresh env-backfill     # one-off: daily history since 2016 for all 26 areas (~1 h)
    python -m app.live.refresh wer              # download new WER PDFs, parse all diseases, rebuild case tables
    python -m app.live.refresh river-backfill   # one-off: GloFAS river discharge since 2007 (~1 min)
    python -m app.live.refresh river            # last 60 days of river discharge + 30-day GloFAS forecast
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


def step_river(backfill_since: str | None = None) -> dict:
    from app.live import glofas

    if backfill_since:
        print(f"River discharge (GloFAS) since {backfill_since} ...")
        st = {"ok": True, **glofas.backfill(backfill_since)}
    else:
        print("River discharge (GloFAS): last 60 days + 30-day forecast ...")
        st = glofas.refresh_live()
    print(json.dumps(st, indent=1))
    _log_step("river", st.get("ok", False), st)
    # weekly table for scripts/river_link.py; NOT merged into the model's features (the frozen model never saw river data)
    w = glofas.weekly()
    if not w.empty:
        w.to_csv(ROOT / "data" / "processed" / "river_weekly.csv", index=False)
    return st


# ----------------------------------------------------------------------------- case data
def step_wer(pdf_dir: str | None) -> None:
    """Download new WER issues and rebuild the case tables with the audited research pipeline."""
    env = dict(os.environ)
    data_root = Path(env.get("LW_DATA_ROOT", ROOT / "data" / "pipeline"))
    env["LW_DATA_ROOT"] = str(data_root)
    env["PYTHONUTF8"] = "1"  # child processes read and write UTF-8 on Windows too
    env["PYTHONPATH"] = str(ROOT / "packages" / "leptowatch" / "src") + os.pathsep + env.get("PYTHONPATH", "")
    pdfs = Path(pdf_dir) if pdf_dir else data_root / "raw" / "wer_pdfs"
    pdfs.mkdir(parents=True, exist_ok=True)
    interim = data_root / "interim"

    def run(*args):
        print("  $", " ".join(args))
        subprocess.run([sys.executable, *args], check=True, env=env)

    sys.path.insert(0, str(ROOT / "packages" / "leptowatch" / "src"))
    from leptowatch.data import poppler  # noqa: E402
    print("WER refresh v3 | PDF tools:", poppler.require())  # stops here with install help if Poppler is missing

    if not any(pdfs.glob("*.pdf")):
        print("No WER PDFs on disk yet: fetching the public archive copy first (one-off).")
        run("-m", "leptowatch.data.wer_download", "archive")
    try:
        run("-m", "leptowatch.data.wer_download", "update")
    except subprocess.CalledProcessError as e:
        print("WARNING: could not reach the Epidemiology Unit site; parsing what is on disk.", e)
    try:
        run("-m", "leptowatch.data.wer_parse", str(pdfs), str(interim))
        run("-m", "leptowatch.data.wer_audit", str(interim))
    except subprocess.CalledProcessError:
        raise SystemExit("Case refresh stopped (see the message above). The current case table is unchanged, "
                         "and `refresh features` still works with it.")
    new_cases = data_root / "processed" / "cases_weekly.csv"
    run("-m", "leptowatch.data.cases", str(interim), str(new_cases))
    run("-m", "leptowatch.data.wer_parse_all", str(pdfs), str(ROOT / "data" / "interim" / "wer_rows_all_diseases.csv"),
        "--since-volume", "47")
    # adopt the new leptospirosis table only if it is at least as complete as the current one;
    # otherwise merge: keep every current accepted value and add only what the new parse adds
    cur = pd.read_csv(settings.cases_processed_path)
    new = pd.read_csv(new_cases)
    cur_ok, new_ok = (cur.status == "ok").sum(), (new.status == "ok").sum()
    if new_ok < cur_ok:
        key = ["week_start", "rdhs"]
        merged = cur.set_index(key)
        add = new.set_index(key)
        add = add[add.status == "ok"]
        fill = add.index.difference(merged.index[merged.status == "ok"])
        merged = pd.concat([merged.drop(index=fill.intersection(merged.index)), add.loc[fill]]).reset_index()
        merged = merged.sort_values(["week_start", "rdhs"])[cur.columns]
        merged.to_csv(new_cases, index=False)
        new = merged
        new_ok = int((new.status == "ok").sum())
        print(f"merged: kept all {cur_ok:,} current accepted area-weeks and added {len(fill):,} new ones")
    latest_new = new[new.status == "ok"].week_start.max()
    if new_ok > cur_ok or (new_ok == cur_ok and latest_new >= cur[cur.status == "ok"].week_start.max()):
        backup = settings.cases_processed_path.with_suffix(".previous.csv")
        shutil.copy2(settings.cases_processed_path, backup)
        shutil.copy2(new_cases, settings.cases_processed_path)
        print(f"cases_weekly.csv updated: {cur_ok:,} -> {new_ok:,} accepted area-weeks; newest {latest_new}")
    else:
        print(f"cases_weekly.csv unchanged ({cur_ok:,} accepted area-weeks; nothing new parsed).")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_disease_panel.py")], check=True)
    export_case_freshness()
    _log_step("wer", True, {"accepted_rows": int(max(cur_ok, new_ok)), "newest_accepted_week": latest_new})


def export_case_freshness() -> dict | None:
    """Copy the WER audit's publication-lag figure into data/live/case_freshness.json (small, committed),
    so a host without the PDF pipeline applies the same case age limit as this machine."""
    data_root = Path(os.environ.get("LW_DATA_ROOT", ROOT / "data" / "pipeline"))
    src = data_root / "interim" / "audit_summary.json"
    if not src.exists():
        return None
    a = json.loads(src.read_text())
    lag = a.get("median_upload_lag_weeks_last_2_years")
    if lag is None:
        return None
    c = pd.read_csv(settings.cases_processed_path)
    ok = c[c.status.astype(str) == "ok"]
    out = {"median_upload_lag_weeks_last_2_years": lag,
           "latest_accepted_week": str(ok.week_start.max()) if len(ok) else None,
           "written_at": dt.datetime.now().isoformat(timespec="seconds"),
           "source": "data/pipeline/interim/audit_summary.json (WER audit on the team laptop)"}
    for k in ("pdfs", "accepted", "held_for_review"):
        if k in a:
            out[k] = a[k]
    (ROOT / "data" / "live").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "live" / "case_freshness.json").write_text(json.dumps(out, indent=1))
    return out


# ----------------------------------------------------------------------------- features
def step_wer_if_new() -> dict:
    """Used by the automatic refresh: download new WER issues and rebuild only if a new PDF arrived."""
    env = dict(os.environ)
    data_root = Path(env.get("LW_DATA_ROOT", ROOT / "data" / "pipeline"))
    env.update(LW_DATA_ROOT=str(data_root), PYTHONUTF8="1",
               PYTHONPATH=str(ROOT / "packages" / "leptowatch" / "src") + os.pathsep + env.get("PYTHONPATH", ""))
    pdfs = data_root / "raw" / "wer_pdfs"
    before = len(list(pdfs.glob("*.pdf"))) if pdfs.exists() else 0
    if before == 0:
        return {"new_pdfs": 0, "rebuilt": False, "note": "no WER archive on this machine; run `refresh wer` once"}
    subprocess.run([sys.executable, "-m", "leptowatch.data.wer_download", "update"], check=True, env=env)
    new = len(list(pdfs.glob("*.pdf"))) - before
    if new <= 0:
        return {"new_pdfs": 0, "rebuilt": False}
    step_wer(None)
    step_features()
    return {"new_pdfs": new, "rebuilt": True}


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
    try:
        export_case_freshness()                  # keeps the committed snapshot in step with the case table
    except Exception as e:  # noqa: BLE001
        print("case_freshness.json not updated:", e)
    info = {"rows": len(df), "latest_issue_week": str(pd.to_datetime(df.issue_start).max().date()),
            "env_used": env_used,
            "rain_feature_coverage": round(float(df.rain_4w.notna().mean()), 3) if "rain_4w" in df else 0,
            "soil_feature_coverage": round(float(df.soil_4w.notna().mean()), 3) if "soil_4w" in df else 0}
    print(json.dumps(info, indent=1))
    _log_step("features", True, info)
    return info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["env", "env-backfill", "river", "river-backfill", "wer", "features", "freshness", "all"])
    ap.add_argument("--since", default="2016-01-01", help="env-backfill start date")
    ap.add_argument("--pdf-dir", default=None, help="folder that already holds the WER PDFs")
    a = ap.parse_args()
    if a.step == "env":
        if not step_env().get("ok"):
            print("Open-Meteo could not be reached: the saved copy was kept.")
            sys.exit(2)          # lets scripts (weekly_update.ps1) stop instead of publishing stale data
    elif a.step == "env-backfill":
        step_env_backfill(a.since)
    elif a.step == "river":
        if not step_river().get("ok"):
            print("GloFAS (Open-Meteo Flood API) could not be reached: the saved copy was kept.")
            sys.exit(2)
    elif a.step == "river-backfill":
        step_river(a.since if a.since != "2016-01-01" else "2007-01-01")
    elif a.step == "wer":
        step_wer(a.pdf_dir)
    elif a.step == "features":
        step_features()
    elif a.step == "freshness":
        r = export_case_freshness()
        print(json.dumps(r, indent=1) if r else "No WER audit on this machine (data/pipeline/interim/audit_summary.json): nothing written.")
        if not r:
            sys.exit(2)
    else:
        for name, fn in (("env", step_env), ("river", step_river), ("wer", lambda: step_wer(a.pdf_dir)), ("features", step_features)):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                print(f"STEP {name} FAILED: {e}")
                _log_step(name, False, str(e))


if __name__ == "__main__":
    main()
