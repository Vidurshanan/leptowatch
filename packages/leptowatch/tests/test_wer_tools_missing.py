"""The WER steps must stop with a clear message, not a traceback, when Poppler is missing
or when nothing could be parsed."""
import pandas as pd
import pytest

from leptowatch.data import poppler, wer_audit


def test_require_explains_missing_poppler(monkeypatch):
    poppler.tool.cache_clear()
    monkeypatch.setattr(poppler, 'tool', lambda name: None)
    with pytest.raises(SystemExit) as e:
        poppler.require()
    assert 'winget install oschwartz10612.Poppler' in str(e.value)


def test_audit_handles_zero_parsed_rows(tmp_path):
    pd.DataFrame({'pdf': ['a.pdf', 'b.pdf'], 'status': ['unreadable', 'unreadable'],
                  'year': [None, None], 'epi_week': [None, None]}).to_csv(tmp_path / 'wer_reports.csv', index=False)
    pd.DataFrame(columns=['pdf', 'page', 'year', 'epi_week', 'week_start', 'rdhs', 'cases_week',
                          'cases_ytd', 'method', 'raw_line']).to_csv(tmp_path / 'wer_rows.csv', index=False)
    with pytest.raises(SystemExit) as e:
        wer_audit.audit(str(tmp_path))
    assert 'no table rows' in str(e.value)
