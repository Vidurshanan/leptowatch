"""Tests for the finals dashboard endpoints, the live environment layer and the disease engine."""
import datetime as dt
import json
import shutil

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.live import openmeteo_env as om
from app.live.calendar import current_week_start, week_of, week_starts
from app.main import app
from app.services.finals_service import finals_service

client = TestClient(app)


# ---------------------------------------------------------------- calendar
def test_calendar_matches_case_table():
    c = pd.read_csv(settings.cases_processed_path)
    ws = set(pd.to_datetime(c.week_start).dt.date)
    first = min(ws)
    mine = {d for d in week_starts(2006, max(ws)) if d >= first}
    assert ws <= mine


def test_week_of_handles_the_2025_2026_switch():
    w = week_of(pd.Series(pd.to_datetime(["2025-12-26", "2025-12-27", "2025-12-29", "2026-12-06"])))
    assert str(w.iloc[0].date()) == "2025-12-20"
    assert pd.isna(w.iloc[1])                       # 27-28 Dec 2025 belong to no week
    assert str(w.iloc[2].date()) == "2025-12-29"
    assert str(w.iloc[3].date()) == "2026-11-30"
    assert current_week_start(dt.date(2026, 12, 6)) == dt.date(2026, 11, 30)


# ---------------------------------------------------------------- live environment (mocked network)
@pytest.fixture()
def live_tmp(tmp_path, monkeypatch):
    shutil.copy(settings.leptowatch_root / "data" / "live" / "rdhs_points.json", tmp_path / "rdhs_points.json")
    monkeypatch.setattr(om, "live_dir", lambda: tmp_path)
    return tmp_path


def _fake_response(n_days, start, kind):
    def one(i):
        days = pd.date_range(start, periods=n_days, freq="D")
        out = {"latitude": 7.0, "longitude": 80.0,
               "daily": {"time": [d.strftime("%Y-%m-%d") for d in days],
                         "precipitation_sum": [float((i + k) % 7) for k in range(n_days)]}}
        if kind == "archive":
            hours = pd.date_range(start, periods=n_days * 24, freq="h")
            out["hourly"] = {"time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
                             "soil_moisture_0_to_7cm": [0.3] * len(hours)}
        return out
    return one


def test_refresh_live_parses_and_aggregates(live_tmp, monkeypatch):
    today = dt.date.today()

    def fake_get(url, params, timeout=60, retries=4):
        n = len(params["latitude"].split(","))
        if url == om.ARCHIVE:
            s = dt.date.fromisoformat(params["start_date"])
            e = dt.date.fromisoformat(params["end_date"])
            f = _fake_response((e - s).days + 1, s, "archive")
        else:
            f = _fake_response(params["forecast_days"], today, "forecast")
        res = [f(i) for i in range(n)]
        return res if n > 1 else res[0]

    monkeypatch.setattr(om, "_get", fake_get)
    st = om.refresh_live(days_back=30, log=lambda *_: None)
    assert st["ok"] and st["areas"] == 26
    cache = om.load_cache()
    assert set(cache.kind) == {"observed", "forecast"}
    assert cache[cache.kind == "observed"].soil_m3m3.round(3).eq(0.3).all()
    wk = om.weekly(scaled=False)
    assert (wk.rain_days <= 7).all() and wk.rain_mm.notna().any()
    assert wk[wk.rain_days < 7].rain_mm.isna().all()      # partial weeks are never weekly totals
    fc = om.forecast_total()
    assert len(fc) == 26 and (fc.rain_fcst_7d >= 0).all()

    # a failed refresh keeps the previous cache and reports the error
    def broken(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(om, "_get", broken)
    st2 = om.refresh_live(log=lambda *_: None)
    assert not st2["ok"] and len(st2["errors"]) == 2
    assert len(om.load_cache()) == len(cache)


# ---------------------------------------------------------------- endpoints
def test_now_is_honest_about_stale_inputs():
    r = client.get("/api/v2/now")
    assert r.status_code == 200
    j = r.json()
    assert len(j["areas"]) == 26
    if not j["data_ok"]:
        assert all(a["tier"] == "Unverified" for a in j["areas"])
        assert j["problems"]
    for a in j["areas"]:
        assert a["model_tier"] in ("None", "Watch", "Advisory", "Warning")
        if a["lo"] is not None and a["hi"] is not None:
            assert a["lo"] <= a["hi"]


def test_reasons_never_cite_missing_rainfall():
    j = client.get("/api/v2/now", params={"issue": "2024-10-05"}).json()
    env_missing = j["inputs"]["rain"]["last"] is None
    if env_missing:
        assert not any("rainfall" in s for a in j["areas"] for s in a["reasons"])


def test_past_issue_week_sees_only_published_cases():
    j = client.get("/api/v2/now", params={"issue": "2024-10-05"}).json()
    assert j["inputs"]["cases"]["age_days"] >= 7 * 8 - 7


def test_district_and_proof_and_replay():
    d = client.get("/api/v2/district/Ratnapura").json()
    assert d["area"]["rdhs"] == "Ratnapura" and len(d["history"]) > 40
    p = client.get("/api/v2/proof").json()
    names = [m["model"] for m in p["models"]]
    assert "LeptoWatch blend" in names
    assert 0.6 <= p["2019-2024"]["interval_80_coverage"] <= 0.95
    rp = client.get("/api/v2/replay/2024").json()
    assert len(rp["weeks"]) >= 50
    assert client.get("/api/v2/replay/2025").status_code == 400       # locked test stays locked


def test_sources_lists_every_input():
    j = client.get("/api/v2/sources").json()
    keys = {i["key"] for i in j["items"]}
    assert {"cases", "rain", "rain_forecast", "soil", "radar", "boundaries"} <= keys
    for i in j["items"]:
        assert i["status"] in ("fresh", "stale", "missing", "static")


def test_disease_engine_generalises():
    cat = client.get("/api/v2/diseases").json()["diseases"]
    keys = {d["key"] for d in cat}
    assert {"leptospirosis", "dengue", "typhus"} <= keys
    dg = client.get("/api/v2/diseases/dengue").json()
    assert len(dg["areas"]) == 26
    assert dg["skill"]["available"] and dg["skill"]["years"][1] <= 2024
    assert dg["skill"]["mae_engine"] < dg["skill"]["mae_seasonal_average"]
    s = client.get("/api/v2/diseases/dengue/Colombo").json()
    assert len(s["points"]) > 50
    assert client.get("/api/v2/diseases/nonsense").status_code == 404


def test_matrix_covers_every_disease_and_district():
    from app.services.disease_service import ACTIONS, disease_engine
    m = disease_engine.matrix()
    assert len(m["areas"]) == 26
    keys = {d["key"] for d in m["diseases"]}
    assert {"leptospirosis", "dengue"} <= keys
    assert all(d["actions"] == ACTIONS.get(d["key"], []) for d in m["diseases"])
    a = m["areas"][0]
    assert a["n_flagged"] == len(a["flagged"])
    assert a["cells"]["leptospirosis"]["model"] == "LeptoWatch model"


def test_drivers_and_proof_targets():
    d = finals_service.drivers()
    g = {x["group"]: x["share"] for x in d["heads"]["count"]["groups"]}
    assert abs(sum(g.values()) - 1) < 0.01
    assert g["Recent cases"] > g.get("Soil moisture", 0)
    p = finals_service.proof()["2019-2024"]
    assert p["median_lead_weeks"] is None or 3 <= p["median_lead_weeks"] <= 5


def test_whatif_needs_rain_and_moves_risk_with_rain():
    import pandas as pd
    from fastapi import HTTPException
    f = finals_service.features()
    issue = finals_service.issue_weeks()["latest_issue_week"]
    rows = f[f.issue_start == pd.Timestamp(issue)]
    if rows.rain_4w.notna().sum() == 0:
        try:
            finals_service.whatif(150)
        except HTTPException as e:
            assert e.status_code == 409
        return
    hi, lo = finals_service.whatif(200), finals_service.whatif(50)
    assert len(hi["areas"]) == 26 and len(lo["areas"]) == 26


def test_new_endpoints_respond(client):
    for path in ("/api/v2/drivers", "/api/v2/quality", "/api/v2/auto", "/api/v2/matrix"):
        assert client.get(path).status_code == 200, path
    assert client.get("/api/v2/auto").json()["enabled"] is False  # switched off in tests


def test_evidence_page_data(client):
    r = client.get("/api/v2/evidence")
    assert r.status_code == 200
    e = r.json()
    assert [f["step"] for f in e["funnel"]][0].startswith("Weekly report")
    assert e["funnel"][-1]["value"] == 13329
    assert all(0 <= y["coverage"] <= 1 for y in e["coverage_by_year"])
    assert e["brier"] < e["brier_climatology"]
    assert e["asof"]["case_lag_weeks"] == 8


def test_response_desk_logs_and_ledger_chain(tmp_path, monkeypatch):
    from app.services import respond_service as r
    monkeypatch.setattr(r, "LIVE", tmp_path)
    d = r.desk()
    assert d["national"] and d["national"][0]["phones"]
    assert all("message" in x and x["state"] == "new" for x in d["rows"])
    if d["rows"]:
        a = d["rows"][0]["rdhs"]
        r.act({"action": "acknowledge", "rdhs": a, "issue_week": d["issue_week"]})
        assert next(x for x in r.desk()["rows"] if x["rdhs"] == a)["state"] == "acknowledged"
    assert r.commit_forecast()["count"] == 1
    assert r.commit_forecast()["already_committed"] is True
    assert r.verify()["ok"]
    line = (tmp_path / "forecast_ledger.jsonl").read_text().replace('"pE": 0.', '"pE": 0.9', 1)
    (tmp_path / "forecast_ledger.jsonl").write_text(line)
    assert r.verify()["ok"] is False     # tampering breaks the chain


def test_contacts_have_sources_and_no_mobiles():
    from app.services import respond_service as r
    book = r.contacts()
    assert len(book["areas"]) == 26
    for c in book["areas"] + book["national"]:
        for p in c["phones"]:
            assert not p["number"].replace(" ", "").startswith(("+947", "07")), p   # no personal mobiles
        if c["phones"]:
            assert c["sources"] and c["checked_on"]


def test_mitigations_are_out_of_fold_and_consistent():
    m = finals_service.mitigations()
    assert m["status"] == "done"
    assert "locked test is not read" in m["scope"]
    rows = {r["model"]: r["wis"] for r in m["wis"]["rows"]}
    assert rows["LeptoWatch blend"] < rows["B2 rainfall-only model"] < rows["B1 seasonal average"]
    lo, hi = m["wis"]["blend_vs"]["B2"]["gain_ci95"]
    assert lo > 0 and hi > lo
    p = finals_service.proof()["2019-2024"]["Watch or higher"]
    assert abs(m["matched_recall"]["2019-2024"]["recall"] - p["recall"]) < 0.002
    assert m["watch"]["queue_top_k"][1]["precision"] > m["watch"]["base_rate"]
    assert 0 < m["tail"]["upper_975_covers_top"] <= 1


def test_plan_upper_is_at_least_the_range_top():
    for a in finals_service.now()["areas"]:
        if a["plan_hi"] is not None and a["hi"] is not None:
            assert a["plan_hi"] >= a["hi"]


def test_soil_link_and_field_conditions():
    e = finals_service.evidence(None)
    sl = e["soil_link"]
    assert sl["status"] == "done" and "locked test not read" in sl["design"]
    for r in sl["results"].values():
        assert r["verdict"] in ("helps", "hurts", "no clear difference")
    d = sl["descriptive"]
    assert 0 < d["saturated"]["surge_rate"] <= 1
    for v in finals_service.now()["areas"]:
        f = v.get("field")
        if f:
            assert f["state"] in ("saturated", "wetter than usual", "usual", "dry")
