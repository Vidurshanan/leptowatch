"""Cross-check the model's rainfall (Open-Meteo ERA5, one point per RDHS) against satellite rainfall
(CHIRPS and/or NASA IMERG, area means from Earth Engine exports) at the weekly scale the model uses.

    # in Colab / with earthengine-api:  gee.export_rain(2007); gee.export_imerg(2007)  -> Drive LeptoWatch_ee
    # copy lw_rain_*.csv and lw_imerg_*.csv into data/raw/ee/, then:
    python scripts/rain_crosscheck.py

For each district: Pearson and Spearman correlation of weekly totals, ratio of means, and how often the
three sources agree that a week is in the top 10% for that district. Writes
data/staging/model_experiments/rain_crosscheck.json. This answers "how good is your rainfall?" with numbers;
it does not change the model (which was trained on ERA5 and must keep getting ERA5).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))


EE_DIR = ROOT / "data" / "raw" / "ee"
VALUE_COLS = ("mean", "precipitation", "value", "rain_mm", "mm")


def weekly_from_ee(pattern: str) -> pd.DataFrame:
    from app.live.calendar import week_of
    files = sorted(glob.glob(str(EE_DIR / pattern)))
    if not files:
        return pd.DataFrame()
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    vc = next((c for c in VALUE_COLS if c in d.columns), None)
    if vc is None or "rdhs" not in d or "date" not in d:
        print(f"  {pattern}: columns {list(d.columns)} not recognised (need rdhs, date and one of {VALUE_COLS})")
        return pd.DataFrame()
    print(f"  {pattern}: {len(files)} files, {len(d)} rows, value column '{vc}'")
    d = d.rename(columns={vc: "mm"})
    d["date"] = pd.to_datetime(d.date)
    d["week_start"] = week_of(d.date)
    g = d.groupby(["rdhs", "week_start"]).mm
    w = pd.DataFrame({"mm": g.sum(min_count=1), "n": g.count()}).reset_index()
    return w[w.n == 7].drop(columns="n")


def main() -> None:
    import argparse
    global EE_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--ee-dir", default=str(EE_DIR), help="folder holding lw_rain_*.csv / lw_imerg_*.csv")
    ap.add_argument("--rain-glob", default="lw_rain_*.csv")
    ap.add_argument("--imerg-glob", default="lw_imerg_*.csv")
    ap.add_argument("--env", default=str(ROOT / "data" / "processed" / "env_weekly.csv"))
    ap.add_argument("--out", default=str(ROOT / "data" / "staging" / "model_experiments" / "rain_crosscheck.json"))
    a = ap.parse_args()
    EE_DIR = Path(a.ee_dir)
    era = pd.read_csv(a.env, parse_dates=["week_start"])[["rdhs", "week_start", "rain_mm"]]
    out = {"reference": "Open-Meteo ERA5 (model input)", "sources": {}}
    for name, pat in (("CHIRPS", a.rain_glob), ("IMERG", a.imerg_glob)):
        w = weekly_from_ee(pat)
        if w.empty:
            out["sources"][name] = {"status": f"no usable files {EE_DIR / pat}"}
            continue
        m = era.merge(w, on=["rdhs", "week_start"]).dropna()
        per = {}
        for r, g in m.groupby("rdhs"):
            if len(g) < 52:
                continue
            t1 = g.rain_mm >= g.rain_mm.quantile(0.9)
            t2 = g.mm >= g.mm.quantile(0.9)
            per[r] = {"weeks": len(g), "pearson": round(float(g.rain_mm.corr(g.mm)), 3),
                      "spearman": round(float(g.rain_mm.corr(g.mm, method="spearman")), 3),
                      "ratio_of_means": round(float(g.mm.mean() / max(g.rain_mm.mean(), 1e-9)), 2),
                      "top10_agreement": round(float((t1 & t2).sum() / max(t1.sum(), 1)), 3)}
        vals = pd.DataFrame(per).T
        out["sources"][name] = {"status": "done", "weeks": int(len(m)), "first": str(m.week_start.min().date()),
                                "last": str(m.week_start.max().date()),
                                "median_pearson": round(float(vals.pearson.median()), 3),
                                "median_top10_agreement": round(float(vals.top10_agreement.median()), 3),
                                "by_district": per}
    p = Path(a.out)
    p.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "by_district"} for k, v in out["sources"].items()}, indent=1))


if __name__ == "__main__":
    main()
