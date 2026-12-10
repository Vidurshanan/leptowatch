"""v15: +1-2 week forecast, post-flood trigger, evaluation pack, MOH ranking, GloFAS module, team-group sending."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.live import glofas
from app.live import openmeteo_env as om
from app.main import app
from app.services.finals_service import finals_service

client = TestClient(app)


def test_evaluation_endpoint_has_detectors_zones_and_miss_log():
    r = client.get("/api/v2/evaluation").json()
    assert r["status"] == "done"
    assert r["horizon12"] is not None
    assert len(r["miss_log_rows"]) > 0
    assert set(r["zones"]) == {"wet", "intermediate", "dry"}


def test_now_has_next2_post_flood_and_river_keys():
    n = client.get("/api/v2/now").json()
    a = n["areas"][0]
    for k in ("next2", "post_flood", "post_flood_fired", "river"):
        assert k in a
    with_n2 = [x for x in n["areas"] if x["next2"]]
    assert with_n2, "the +1-2 bundle should give a forecast for the latest week"
    x = with_n2[0]["next2"]
    assert 0 <= x["pE"] <= 1 and x["lo"] <= x["hi"]


def test_moh_ranking_pending_and_ranked(tmp_path, monkeypatch):
    r = client.get("/api/v2/moh/Kurunegala").json()
    assert r["status"] in ("pending", "ranked") and r["n"] >= 20
    # ranked path with a small exposure table
    import shutil
    from app.config import settings
    base = tmp_path / "data" / "moh"
    base.mkdir(parents=True)
    shutil.copy(settings.leptowatch_root / "data" / "moh" / "moh_boundaries.geojson", base)
    pd.DataFrame({"moh": ["A", "B"], "rdhs": ["Kurunegala"] * 2, "population": [1000, 5000], "cropland_ha": [10, 200],
                  "pop_on_cropland": [100, 3000], "soil_anom_z": [2.0, 0.0], "computed_at": "x",
                  "wetness_window": "w"}).to_csv(base / "moh_exposure.csv", index=False)
    monkeypatch.setattr(settings, "leptowatch_root", tmp_path)
    if hasattr(finals_service, "_moh_geo"):
        monkeypatch.delattr(finals_service, "_moh_geo")
    out = finals_service.moh_ranking("Kurunegala")
    assert out["status"] == "ranked" and out["areas"][0]["moh"] == "B"
    # a missing own value falls back (nearby cells, then district) and is labelled, never silently zero
    pd.DataFrame({"moh": ["A", "B", "C"], "rdhs": ["Kurunegala"] * 3, "population": [1000, 5000, 800], "cropland_ha": [10, 200, 5],
                  "pop_on_cropland": [100, 3000, 50], "soil_anom_z": [2.0, None, None], "soil_anom_z_nearby": [2.0, 1.5, None],
                  "computed_at": "x", "wetness_window": "w"}).to_csv(base / "moh_exposure.csv", index=False)
    out = finals_service.moh_ranking("Kurunegala")
    src = {a["moh"]: a["soil_source"] for a in out["areas"]}
    assert src["A"] == "MOH area" and src["B"] == "nearby cells"
    assert src["C"] in ("district value", "not available (treated as usual)")
    assert out["soil_fallbacks"] == 2


def test_glofas_weekly_and_status(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "live_dir", lambda: tmp_path)
    days = pd.date_range("2018-01-01", "2026-12-20")
    rng = np.random.default_rng(0)
    d = pd.DataFrame({"rdhs": "Kandy", "date": days, "discharge_m3s": rng.gamma(2, 20, len(days)), "kind": "observed"})
    d.loc[d.date >= "2026-12-08", "kind"] = "forecast"
    d.loc[(d.date >= "2026-11-28") & (d.date <= "2026-12-04"), "discharge_m3s"] = 900.0
    d.to_csv(tmp_path / "river_daily.csv.gz", index=False, compression="gzip")
    w = glofas.weekly()
    assert {"rdhs", "week_start", "river_max"} <= set(w.columns) and w.river_max.notna().mean() > 0.9
    s = glofas.status(pd.Timestamp("2026-11-28"))
    assert s["Kandy"]["high_now"] is True and s["Kandy"]["week_pctile"] > 95


def test_glofas_refresh_failure_keeps_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "live_dir", lambda: tmp_path)
    import shutil
    from app.config import settings
    shutil.copy(settings.leptowatch_root / "data" / "live" / "rdhs_points.json", tmp_path / "rdhs_points.json")
    monkeypatch.setattr(om, "_get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    st = glofas.refresh_live()
    assert st["ok"] is False and "offline" in st["errors"][0]


def test_team_send_disabled_without_config(monkeypatch):
    for k in ("LW_TEAM_TELEGRAM_TOKEN", "LW_TEAM_TELEGRAM_CHAT_ID", "LW_TEAM_EMAIL_TO", "LW_SMTP_HOST"):
        monkeypatch.delenv(k, raising=False)
    d = client.get("/api/v2/respond").json()
    assert d["sending"]["enabled"] is False
    if d["rows"]:
        r = client.post("/api/v2/respond/send", json={"rdhs": d["rows"][0]["rdhs"]}).json()
        assert r["ok"] is False and r["sent"] == []


def test_team_send_ack_and_escalation(tmp_path, monkeypatch):
    from app.services import respond_service as rs
    from app.services import team_notify as tn
    monkeypatch.setattr(rs, "LIVE", tmp_path)
    monkeypatch.setattr(tn, "LIVE", tmp_path)
    monkeypatch.setenv("LW_TEAM_TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("LW_TEAM_TELEGRAM_CHAT_ID", "-100")
    monkeypatch.delenv("LW_DRY_RUN", raising=False)
    calls = []

    def fake_tg(method, payload):
        calls.append((method, payload))
        if method == "sendMessage":
            return {"message_id": 7}
        if method == "getUpdates":
            return [{"update_id": 5, "callback_query": {"id": "q", "from": {"first_name": "Ana"},
                                                        "data": payload.get("_d", calls[0][1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"])}}]
        return True
    monkeypatch.setattr(tn, "_tg", fake_tg)
    d = rs.desk()
    if not d["rows"]:
        pytest.skip("no alerts this week")
    row = d["rows"][0]
    out = tn.send(row["rdhs"], d["issue_week"], row["message"]["subject"], row["message"]["body"], ["telegram"])
    assert out["ok"] and calls[0][1]["text"].startswith(tn.TAG)
    assert calls[0][1]["chat_id"] == "-100"
    assert tn.poll_acks() == 1
    st = {r["rdhs"]: r["state"] for r in rs.desk()["rows"]}
    assert st[row["rdhs"]] == "acknowledged"
    # a second alert sent and never acknowledged escalates once after 48 h
    if len(d["rows"]) > 1:
        r2 = d["rows"][1]
        tn.send(r2["rdhs"], d["issue_week"], "s", "b", ["telegram"])
        real = rs.desk
        monkeypatch.setattr(rs, "desk", lambda: {**real(), "overdue": True})
        assert tn.escalate_overdue() == [r2["rdhs"]]
        monkeypatch.setattr(rs, "desk", real)
        assert {r["rdhs"]: r["state"] for r in rs.desk()["rows"]}[r2["rdhs"]] == "escalated"


def test_locked_endpoint_reports_status():
    r = client.get("/api/v2/locked").json()
    assert r["status"] in ("not_run", "done")
    if r["status"] == "done":
        assert r["sha256"]["predictions"] and r["results"]["period"]["issue_from"] >= "2025-01-18"


# ---------------------------------------------------------------- v16
def test_v16_dry_run_sends_nothing(monkeypatch):
    from app.services import respond_service as rs, team_notify as tn
    for k in ("LW_TEAM_TELEGRAM_TOKEN", "LW_TEAM_TELEGRAM_CHAT_ID", "LW_TEAM_EMAIL_TO", "LW_SMTP_HOST"):
        monkeypatch.delenv(k, raising=False)
    called = []
    monkeypatch.setattr(tn, "_tg", lambda *a, **k: called.append(a))
    monkeypatch.setattr(tn, "_email", lambda *a, **k: called.append(a))
    monkeypatch.setattr(rs, "act", lambda body: {"ok": True})
    out = tn.dry_run("Kandy", "2026-11-30", "subj", "body text")
    assert out["sent"] is False and out["network_calls"] == 0 and not called
    assert all(c["text"].startswith(tn.TAG) for c in out["channels"])
    assert "health office" in out["audience"]


def test_v16_sim_refuses_locked_period():
    from fastapi import HTTPException
    from app.services import sim_service
    import pytest
    with pytest.raises(HTTPException) as e:
        sim_service.history("Kandy", "2025-03-01")
    assert e.value.status_code == 400
    with pytest.raises(HTTPException):
        sim_service.whatif("Kandy", 150, "2025-06-07")


def test_v16_sim_history_is_out_of_fold_pre_2025():
    from app.services import sim_service
    d = sim_service.history("Kandy", "2024-10-05")
    assert d["mode"] == "history" and d["issue_week"] == "2024-10-05"
    assert d["weeks_available"]["last"] < "2025-01-01"
    assert d["outlook"]["lo"] <= d["outlook"]["mu"] <= d["outlook"]["hi"]
    assert all(w["week"] < "2025-01-01" or w.get("actual") is None for w in d["weekly"])


# ---------------------------------------------------------------- v16.1 low-memory mode
def test_v16_1_low_memory_switches(monkeypatch):
    from app.config import low_memory
    from app.live import auto
    monkeypatch.delenv("LW_LOW_MEMORY", raising=False)
    monkeypatch.delenv("LW_AUTO_REFRESH", raising=False)
    monkeypatch.setenv("RENDER", "true")
    assert low_memory() and not auto.enabled()          # Render: no in-process rebuild unless asked
    monkeypatch.setenv("LW_AUTO_REFRESH", "1")
    assert auto.enabled()
    monkeypatch.setenv("LW_LOW_MEMORY", "0")
    assert not low_memory()
    monkeypatch.delenv("RENDER")
    monkeypatch.delenv("LW_LOW_MEMORY")
    assert not low_memory()


def test_v16_1_ping_is_light():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).get("/api/v2/ping")
    assert r.status_code == 200 and r.json()["ok"] is True


# ---------------------------------------------------------------- v16.2 same rules online and on the laptop
def test_v16_2_case_limit_uses_committed_snapshot(tmp_path, monkeypatch):
    import json
    from app.config import settings
    from app.services import finals_service as F
    monkeypatch.setenv("LW_DATA_ROOT", str(tmp_path / "no_pipeline"))          # like Render: no WER audit
    live = tmp_path / "data" / "live"
    live.mkdir(parents=True)
    monkeypatch.setattr(settings, "leptowatch_root", tmp_path)
    assert F.case_age_limit()[0] == 63                                         # nothing at all: old default
    (live / "case_freshness.json").write_text(json.dumps({"median_upload_lag_weeks_last_2_years": 9.3,
                                                          "written_at": "2026-12-10T08:00:00"}))
    lim, basis = F.case_age_limit()
    assert lim == 80 and "snapshot" in basis


def test_v16_2_contacts_from_private_setting(tmp_path, monkeypatch):
    import json
    from app.services import respond_service as rs
    f = tmp_path / "rdhs_contacts.json"
    f.write_text(json.dumps({"checked_on": "2026-12-08", "national": [], "areas": [{"rdhs": "Kandy", "office": "RDHS Kandy"}]}))
    monkeypatch.setattr(rs, "CONTACTS", tmp_path / "absent.json")
    monkeypatch.setenv("LW_CONTACTS_PATH", str(f))
    b = rs.contacts()
    assert b["areas"][0]["phones"] == [] and b["areas"][0]["sources"] == []
    assert b["source"] == "private setting on the server"
    monkeypatch.setenv("LW_CONTACTS_PATH", str(tmp_path / "nope.json"))
    if not __import__("pathlib").Path("/etc/secrets/rdhs_contacts.json").exists():
        assert rs.contacts()["status"] == "contacts file missing"
