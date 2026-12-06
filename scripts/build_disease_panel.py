"""Build one weekly RDHS x disease panel from three sources.

    python scripts/build_disease_panel.py

Sources (all aggregated public counts from the Ministry of Health Weekly Epidemiological Report):
  1. Leptospirosis: our own WER parser (data/processed/cases_weekly.csv), status == "ok" only.
  2. Dengue: denguedatahub R package, `srilanka_weekly_data` (T. S. Talagala, GPL-3),
     data/external/denguedatahub_srilanka_weekly_data.rda. Scraped from the same WER tables.
  3. Seven other notifiable diseases: DISC R package, `Data_Counts` (Talagala & Madushani, GPL-3),
     data/external/DISC_Data_Counts.rda, 2006 week 52 to 2020 week 43.
     Newer weeks come from our parser once `wer_parse --all-diseases` has been run
     (data/interim/wer_rows_all_diseases.csv), which this script merges in automatically.

Output: data/diseases/disease_weekly.csv.gz  (disease, rdhs, week_start, cases, source)
        data/diseases/sources.json        (coverage per disease and the leptospirosis cross-check)
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "diseases"

NAME_FIX = {
    "NuwaraEliya": "Nuwara Eliya", "Hambanthota": "Hambantota", "Kurunagala": "Kurunegala",
    "Kalmune": "Kalmunai", "Moneragala": "Monaragala", "Mullativu": "Mullaitivu",
    "Mullattivu": "Mullaitivu", "Nuwara eliya": "Nuwara Eliya",
}

# key, label, DISC column
DISEASES = [
    ("leptospirosis", "Leptospirosis", "Leptospirosis"),
    ("dengue", "Dengue", "Dengue"),
    ("enteric_fever", "Enteric fever", "Enteric Fever"),
    ("typhus", "Typhus fever", "Typhus Fever"),
    ("viral_hepatitis", "Viral hepatitis", "Viral Hepatistis"),
    ("dysentery", "Dysentery", "Dysentery"),
    ("encephalitis", "Encephalitis", "Encephalitis"),
    ("food_poisoning", "Food poisoning", "Food Poisioning"),
]


def _rda(path: Path, name: str) -> pd.DataFrame:
    import rdata  # pip install rdata
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.DataFrame(rdata.conversion.convert(rdata.parser.parse_file(str(path)))[name])


def _r_date(s: pd.Series) -> pd.Series:
    """R dates arrive either as day numbers since 1970 or as m/d/Y / Y-m-d strings."""
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().all():
        return pd.to_datetime(num, unit="D")
    out = pd.to_datetime(s.astype(str), format="%m/%d/%Y", errors="coerce")
    return out.fillna(pd.to_datetime(s.astype(str), format="%Y-%m-%d", errors="coerce"))


def quality_checks(panel: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Watchdog for third-party series. Suspect values are set to missing (never guessed) and listed.

    1. Repeated week: every district's count identical to the previous week (a copy, not new data).
    2. Isolated spike: a count >= 30 that is over 8x the median of the 4 weeks either side, with both
       neighbouring weeks under a quarter of it (typically a year-to-date figure in the weekly column).
       Not applied to food poisoning, whose genuine outbreaks look exactly like this.
    """
    panel = panel.copy()
    flagged = []
    for dis, g in panel.groupby("disease"):
        if dis == "leptospirosis":          # our own series is already audited report by report
            continue
        wide = g.pivot_table(index="week_start", columns="rdhs", values="cases").sort_index().astype(float)
        same = (wide.diff().abs().sum(axis=1) == 0) & (wide.sum(axis=1) > 0) & wide.notna().all(axis=1)
        for w in wide.index[same]:
            flagged.append({"disease": dis, "week_start": str(w.date()), "rdhs": "all", "reason": "identical to previous week"})
            panel.loc[(panel.disease == dis) & (panel.week_start == w), "cases"] = np.nan
        wide.loc[same] = np.nan
        if dis == "food_poisoning":         # single-week spikes are how real food-poisoning outbreaks look
            continue
        med = wide.rolling(9, center=True, min_periods=5).median()
        prev, nxt = wide.shift(1), wide.shift(-1)
        spike = ((wide >= 30) & (wide > 8 * med.clip(lower=1)) & (prev < wide / 4) & (nxt < wide / 4)).fillna(False).astype(bool)
        for w, a in zip(*np.where(spike.values)):
            wk, area = wide.index[w], wide.columns[a]
            flagged.append({"disease": dis, "week_start": str(wk.date()), "rdhs": area,
                            "value": float(wide.iat[w, a]), "reason": "isolated spike"})
            panel.loc[(panel.disease == dis) & (panel.week_start == wk) & (panel.rdhs == area), "cases"] = np.nan
    summary = pd.DataFrame(flagged).groupby(["disease", "reason"]).size().to_dict() if flagged else {}
    return panel, {"summary": {f"{k[0]}: {k[1]}": int(v) for k, v in summary.items()}, "flagged": flagged[:500]}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lw = pd.read_csv(ROOT / "data" / "processed" / "cases_weekly.csv", parse_dates=["week_start"])
    calendar = np.sort(lw.week_start.unique())
    areas = sorted(lw.rdhs.unique())

    def snap(dates: pd.Series) -> pd.Series:
        """Snap a source's week start to our reporting calendar (same week if within 3 days)."""
        idx = np.clip(np.searchsorted(calendar, dates.values), 1, len(calendar) - 1)
        left, right = calendar[idx - 1], calendar[idx]
        best = np.where(np.abs(dates.values - left) <= np.abs(right - dates.values), left, right)
        ok = np.abs(best - dates.values) <= np.timedelta64(3, "D")
        return pd.Series(np.where(ok, best, np.datetime64("NaT", "ns")), index=dates.index)

    frames, coverage = [], {}

    # 1) leptospirosis from our own parser (accepted reports only; non-reporting stays missing)
    lep = lw[lw.status.astype(str).str.lower() == "ok"][["rdhs", "week_start", "cases"]].copy()
    lep["disease"], lep["source"] = "leptospirosis", "LeptoWatch WER parser v0.3"
    frames.append(lep)

    # 2) dengue from denguedatahub (to the latest scraped week)
    dg = _rda(ROOT / "data" / "external" / "denguedatahub_srilanka_weekly_data.rda", "srilanka_weekly_data")
    dg = pd.DataFrame({"rdhs": dg["district"].astype(str).replace(NAME_FIX),
                       "week_start": snap(_r_date(dg["start.date"])), "cases": pd.to_numeric(dg["cases"], errors="coerce")})
    dg["disease"], dg["source"] = "dengue", "denguedatahub (GPL-3)"
    frames.append(dg)

    # 3) seven other diseases from DISC
    disc = _rda(ROOT / "data" / "external" / "DISC_Data_Counts.rda", "Data_Counts")
    disc["rdhs"] = disc["Division"].astype(str).replace(NAME_FIX)
    disc["week_start"] = snap(_r_date(disc["StartDate"]))
    for key, _label, col in DISEASES:
        if key in ("leptospirosis", "dengue") or col not in disc:
            continue
        d = disc[["rdhs", "week_start"]].copy()
        d["cases"] = pd.to_numeric(disc[col], errors="coerce")
        d["disease"], d["source"] = key, "DISC (GPL-3)"
        frames.append(d)

    # 4) newer weeks from our own all-disease parser run, if present
    own = ROOT / "data" / "interim" / "wer_rows_all_diseases.csv"
    if own.exists():
        o = pd.read_csv(own, parse_dates=["week_start"])
        o = o[o.status.astype(str).isin(["pass", "ok"])] if "status" in o else o
        o = o[["disease", "rdhs", "week_start", "cases"]].copy()
        o["source"] = "LeptoWatch WER parser (all diseases)"
        frames.append(o)

    panel = pd.concat(frames, ignore_index=True)
    panel = panel[panel.rdhs.isin(areas) & panel.week_start.notna()]
    # our own parser wins where sources overlap (it is the newest and is audited)
    rank = panel.source.map(lambda s: 0 if s.startswith("LeptoWatch") else 1)
    panel = (panel.assign(_r=rank).sort_values("_r")
             .drop_duplicates(["disease", "rdhs", "week_start"]).drop(columns="_r")
             .sort_values(["disease", "week_start", "rdhs"]))
    panel, qc = quality_checks(panel)
    panel.to_csv(OUT / "disease_weekly.csv.gz", index=False)

    for key, label, _ in DISEASES:
        p = panel[panel.disease == key]
        if p.empty:
            continue
        coverage[key] = {"label": label, "first_week": str(p.week_start.min().date()),
                         "last_week": str(p.week_start.max().date()), "rows": int(len(p)),
                         "sources": sorted(p.source.unique().tolist())}

    # independent cross-check of our leptospirosis parser against DISC (same weeks, same areas)
    d = disc[["rdhs", "week_start"]].assign(disc=pd.to_numeric(disc["Leptospirosis"], errors="coerce"))
    m = lep.merge(d, on=["rdhs", "week_start"])
    m = m[m.cases.notna() & m.disc.notna()]
    check = {"rows_compared": int(len(m)),
             "exact_agreement": round(float((m.cases == m.disc).mean()), 4) if len(m) else None,
             "within_1_case": round(float(((m.cases - m.disc).abs() <= 1).mean()), 4) if len(m) else None,
             "period": [str(m.week_start.min().date()), str(m.week_start.max().date())] if len(m) else None}
    (OUT / "sources.json").write_text(json.dumps({"coverage": coverage, "leptospirosis_cross_check_vs_DISC": check,
                                                  "quality_checks": qc}, indent=1, default=str))
    print(json.dumps({"coverage": coverage, "cross_check": check, "quality_checks": qc["summary"]}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
