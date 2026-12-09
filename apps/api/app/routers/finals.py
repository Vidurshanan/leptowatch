"""Endpoints for the finals dashboard (This week / Proof / Data / Other diseases)."""
from typing import Optional

from fastapi import APIRouter, Body, HTTPException, Query

from app.services.disease_service import disease_engine
from app.services.finals_service import finals_service

router = APIRouter(prefix="/v2", tags=["Finals dashboard"])


@router.get("/ping")
def ping():
    """Light liveness check for the site header: loads no data."""
    from app.config import low_memory
    from app.services.memory import rss_mb
    return {"ok": True, "low_memory": low_memory(), "rss_mb": rss_mb()}


@router.get("/weeks")
def weeks():
    return finals_service.issue_weeks()


@router.get("/now")
def now(issue: Optional[str] = Query(None, description="Issue week start (YYYY-MM-DD); default latest")):
    return finals_service.now(issue)


@router.get("/district/{rdhs}")
def district(rdhs: str, issue: Optional[str] = None):
    return finals_service.district(rdhs, issue)


@router.get("/proof")
def proof():
    return finals_service.proof()


@router.get("/replay/{year}")
def replay(year: int):
    return finals_service.replay(year)


@router.get("/sources")
def sources():
    return finals_service.sources()


@router.post("/refresh/env")
def refresh_env():
    """Fetch the latest rainfall, soil moisture and 7-day forecast now (falls back to the cache)."""
    return finals_service.refresh_env()


@router.get("/whatif")
def whatif(rain_pct: float = Query(150, ge=0, le=300, description="Recent rainfall as % of observed"),
           issue: Optional[str] = None):
    """Re-run the live model with recent rainfall scaled (a sensitivity test)."""
    return finals_service.whatif(rain_pct, issue)


@router.get("/drivers")
def drivers():
    return finals_service.drivers()


@router.get("/quality")
def quality():
    return finals_service.quality()


@router.get("/auto")
def auto_status():
    from app.live import auto
    return auto.status()


@router.get("/moh/{rdhs}")
def moh_ranking(rdhs: str):
    """MOH areas inside a district, ranked by exposure (population on cropland x current wetness)."""
    return finals_service.moh_ranking(rdhs)


@router.get("/evaluation")
def evaluation():
    """Section 9 evaluation pack: detectors alone and combined, zones, districts, abstention, miss log, +1-2 horizon."""
    return finals_service.evaluation()


@router.get("/mitigations")
def mitigations():
    """Weak spots and what was done about them: WIS, matched-recall false alarms, Watch options, tail, stale data."""
    return finals_service.mitigations()


@router.get("/evidence")
def evidence(rdhs: Optional[str] = None):
    """Collection funnel, input coverage, calibration and rain/soil evidence for the Evidence page."""
    return finals_service.evidence(rdhs)


@router.get("/respond")
def respond_desk():
    """Monday response desk: alerted districts, contacts, alert states, message drafts, audit log, ledger."""
    from app.services import respond_service
    return respond_service.desk()


@router.post("/respond/act")
def respond_act(body: dict = Body(...)):
    """Record an action (acknowledge, escalate, message drafted/shared, checklist, outcome). Never sends anything."""
    from app.services import respond_service
    return respond_service.act(body)


@router.get("/locked")
def locked():
    """Results of the one-time locked test on 2025+ weeks (frozen models, no refits)."""
    return finals_service.locked()


@router.post("/respond/send")
def respond_send(body: dict = Body(...)):
    """Send one district's alert to the TEAM test group (Telegram and/or team mailbox) configured on this machine."""
    from app.services import respond_service, team_notify
    rdhs = str(body.get("rdhs") or "")
    d = respond_service.desk()
    row = next((r for r in d["rows"] if r["rdhs"] == rdhs), None)
    if row is None:
        raise HTTPException(404, f"No alert for {rdhs} this week")
    ch = [c for c in (body.get("channels") or ["telegram", "email"]) if c in ("telegram", "email")]
    return team_notify.send(rdhs, d["issue_week"], row["message"]["subject"], row["message"]["body"], ch)


@router.post("/respond/dryrun")
def respond_dryrun(body: dict = Body(...)):
    """Notification dry run (T4): shows exactly what a team-group send would post. Sends nothing, ever."""
    from app.services import respond_service, team_notify
    rdhs = str(body.get("rdhs") or "")
    d = respond_service.desk()
    row = next((r for r in d["rows"] if r["rdhs"] == rdhs), None)
    if row is None:
        raise HTTPException(404, f"No alert for {rdhs} this week")
    return team_notify.dry_run(rdhs, d["issue_week"], row["message"]["subject"], row["message"]["body"],
                               int(d.get("ack_hours") or 48))


@router.post("/respond/ledger/commit")
def ledger_commit():
    from app.services import respond_service
    return respond_service.commit_forecast()


@router.get("/respond/ledger/verify")
def ledger_verify():
    from app.services import respond_service
    return respond_service.verify()


@router.get("/matrix")
def matrix():
    """Every disease x every RDHS area on the same data and tiers."""
    return disease_engine.matrix()


@router.get("/profile/{rdhs}")
def profile(rdhs: str):
    return disease_engine.profile(rdhs)


@router.get("/diseases")
def diseases():
    return disease_engine.catalogue()


@router.get("/diseases/{key}")
def disease_latest(key: str, as_of: Optional[str] = None):
    return disease_engine.latest(key, as_of)


@router.get("/diseases/{key}/{rdhs}")
def disease_series(key: str, rdhs: str):
    return disease_engine.series(key, rdhs)


# ------------------------------------------------------------------ Forecast Simulator (v16)
@router.get("/sim/history/{rdhs}")
def sim_history(rdhs: str, issue: Optional[str] = Query(None, description="Past issue week (before 2025)")):
    """What the system said at a past issue week (out-of-fold), beside what happened."""
    from app.services import sim_service
    return sim_service.history(rdhs, issue)


@router.get("/sim/latest/{rdhs}")
def sim_latest(rdhs: str):
    """Latest live forecast for one district, with the +1..+5 week-by-week fan."""
    from app.services import sim_service
    return sim_service.latest(rdhs)


@router.get("/sim/whatif/{rdhs}")
def sim_whatif(rdhs: str, rain_pct: float = Query(150, ge=0, le=300),
               issue: Optional[str] = Query(None, description="Latest week (default) or a week before 2025")):
    """What-if, not a model prediction: live models re-run with recent rainfall scaled."""
    from app.services import sim_service
    return sim_service.whatif(rdhs, rain_pct, issue)


@router.get("/experiments")
def experiments():
    """v16 backtests (pre-2025 only): week-by-week +1..+5 forecasts and adaptive (ACI) ranges."""
    import json
    from app.config import settings
    d = settings.leptowatch_root / "data" / "staging" / "model_experiments"
    out = {}
    for k, fn in (("weekly", "weekly_horizons.json"), ("aci", "aci_eval.json")):
        p = d / fn
        out[k] = json.loads(p.read_text()) if p.exists() else None
    return out
