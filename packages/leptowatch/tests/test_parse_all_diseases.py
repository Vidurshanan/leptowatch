"""The all-disease parser must reproduce the national row for every disease on the hand-checked fixtures."""
import os
import shutil
from pathlib import Path

import pytest

from leptowatch.data.wer_parse_all import DISEASES, parse_pdf_all

FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="needs poppler-utils")


@pytest.mark.parametrize("pdf,week,dengue_total", [
    ("vol_51_no_15_english.pdf", "2024-03-30", 614),
    ("vol_53_no_25_english.pdf", "2026-06-08", 3973),
])
def test_all_diseases_add_up(pdf, week, dengue_total):
    if not (FIX / pdf).exists():
        pytest.skip("fixture not present")
    rows = parse_pdf_all(str(FIX / pdf))
    assert {r["disease"] for r in rows} == set(DISEASES)
    assert all(str(r["week_start"]) == week for r in rows)
    for d in DISEASES:
        rr = [r for r in rows if r["disease"] == d]
        assert len(rr) == 26
        assert all(r["status"] == "pass" for r in rr), d
    assert sum(r["cases"] for r in rows if r["disease"] == "dengue") == dengue_total
