"""All-disease extension of the WER parser (v0.3 logic, generalised).

Table 1 of every Weekly Epidemiological Report lists the same eight diseases first, in the same order,
each with an A (this week) and B (year to date) column:

    0 Dengue  1 Dysentery  2 Encephalitis  3 Enteric fever  4 Food poisoning
    5 Leptospirosis  6 Typhus  7 Viral hepatitis

The leptospirosis parser (wer_parse.py) reads columns 10 and 11. This module reads columns 2k and 2k+1
for each disease k with exactly the same two methods (column position under the A/B header, then
token count as a fallback) and the same check: the 26 RDHS rows must add up to the national row.
A disease is accepted for a report only if its A and B columns both add up.

Run:  python -m leptowatch.data.wer_parse_all <pdf_dir> <out_csv> [--workers 4] [--since-volume 47]
Out:  one row per report x RDHS x disease: pdf, year, epi_week, week_start, disease, rdhs, cases,
      cases_ytd, status (pass | check)
"""
from __future__ import annotations

import argparse
import csv
import os
import re
from concurrent.futures import ProcessPoolExecutor

from leptowatch import epicalendar
from leptowatch.data.wer_parse import (NATIONAL, NUM, RDHS, _row_match, _volume, n_pages, page_text,
                                       parse_page)

DISEASES = ["dengue", "dysentery", "encephalitis", "enteric_fever", "food_poisoning",
            "leptospirosis", "typhus", "viral_hepatitis"]


def _position(line, m, cols, k):
    if not cols or len(cols) < 2 * k + 2:
        return None
    gap = min((b - a for a, b in zip(cols, cols[1:]) if b > a), default=4)
    got = {}
    for t in re.finditer(r"\d+", line):
        if t.start() < m.end():
            continue
        c = (t.start() + t.end() - 1) / 2
        j = min(range(len(cols)), key=lambda i: abs(cols[i] - c))
        d = abs(cols[j] - c)
        if d <= max(gap * 0.75, 3) and (j not in got or d < got[j][1]):
            got[j] = (int(t.group()), d)
    a, b = 2 * k, 2 * k + 1
    if a in got and b in got:
        return got[a][0], got[b][0]
    if b in got and a not in got:
        return 0, got[b][0]
    return None


def _tokens(line, m, k):
    toks = [t for t in line[m.end():].split() if NUM.match(t)]
    return (int(toks[2 * k]), int(toks[2 * k + 1])) if len(toks) >= 16 else None


def _table(txt):
    if not txt:
        return None
    lines = txt.splitlines()
    hdr = next((i for i, l in enumerate(lines) if re.search(r"Lepto", l, re.I) and re.search(r"Dengue", l, re.I)), None)
    if hdr is None:
        return None
    cols = None
    for l in lines[hdr + 1:hdr + 6]:
        ab = [mm.start() for mm in re.finditer(r"(?<![A-Za-z])[AB](?![A-Za-z])", l)]
        if len(ab) >= 16:
            cols = ab
            break
    rows, national = {}, None
    for l in lines[hdr + 1:]:
        mn = _row_match(l, NATIONAL)
        if mn:
            national = (l, mn)
            break
        for name, pat in RDHS:
            m = _row_match(l, pat)
            if m:
                rows[name] = (l, m)
                break
    return rows, national, cols


def parse_pdf_all(path):
    f = os.path.basename(path)
    try:
        texts = {p: page_text(path, p) for p in range(1, n_pages(path) + 1)}
    except Exception:  # noqa: BLE001
        return []
    best = None
    for p, t in texts.items():
        res = parse_page(t)                      # reuse the audited week/title logic
        if res and len(res[0]) >= 15 and (best is None or len(res[0]) > len(best[1][0])):
            best = (p, res, t)
    if not best:
        return []
    p, (_rows, _nat, _d, week, _te), txt = best
    vol, no = _volume(path, texts.get(1, ""))
    year = (vol + 1973) if vol else None
    if year and week and no and week >= 50 and no <= 3:
        year -= 1
    try:
        ws = epicalendar.week_start(year, week) if (year and week) else None
    except ValueError:
        ws = None
    tab = _table(txt)
    if not tab or ws is None:
        return []
    rows, national, cols = tab
    out = []
    for k, dis in enumerate(DISEASES):
        best_vals, status = None, "check"
        for meth in ("position", "token"):
            fn = (lambda l, m: _position(l, m, cols, k)) if meth == "position" else (lambda l, m: _tokens(l, m, k))
            vals = {n: fn(l, m) for n, (l, m) in rows.items()}
            nat = fn(*national) if national else None
            if nat is None or any(v is None for v in vals.values()):
                continue
            ok = sum(v[0] for v in vals.values()) == nat[0] and sum(v[1] for v in vals.values()) == nat[1]
            if best_vals is None or ok:
                best_vals, status = vals, ("pass" if ok and len(vals) == 26 else "check")
            if ok:
                break
        if best_vals is None:
            continue
        for name, v in best_vals.items():
            out.append({"pdf": f, "year": year, "epi_week": week, "week_start": ws, "disease": dis,
                        "rdhs": name, "cases": v[0], "cases_ytd": v[1], "status": status})
    return out


def main():
    from leptowatch.data import poppler
    poppler.require()
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf_dir")
    ap.add_argument("out_csv")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--since-volume", type=int, default=0, help="only parse volumes >= this (e.g. 47 = 2020)")
    a = ap.parse_args()
    vol_re = re.compile(r"vol[._\s]*(\d{2})", re.I)
    pdfs = []
    for fn in sorted(os.listdir(a.pdf_dir)):
        if not fn.lower().endswith(".pdf"):
            continue
        m = vol_re.search(fn)
        if a.since_volume and m and int(m.group(1)) < a.since_volume:
            continue
        pdfs.append(os.path.join(a.pdf_dir, fn))
    rows = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for i, out in enumerate(ex.map(parse_pdf_all, pdfs, chunksize=4), 1):
            rows.extend(out)
            if i % 100 == 0:
                print(f"  parsed {i}/{len(pdfs)}")
    os.makedirs(os.path.dirname(os.path.abspath(a.out_csv)), exist_ok=True)
    keys = ["pdf", "year", "epi_week", "week_start", "disease", "rdhs", "cases", "cases_ytd", "status"]
    with open(a.out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    passed = sum(r["status"] == "pass" for r in rows)
    print(f"{len(pdfs)} PDFs -> {len(rows):,} rows; {passed:,} in disease-reports that add up exactly")


if __name__ == "__main__":
    main()
