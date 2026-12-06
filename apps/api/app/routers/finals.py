"""Endpoints for the finals dashboard (This week / Proof / Data / Other diseases)."""
from typing import Optional

from fastapi import APIRouter, Query

from app.services.disease_service import disease_engine
from app.services.finals_service import finals_service

router = APIRouter(prefix="/v2", tags=["Finals dashboard"])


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


@router.get("/diseases")
def diseases():
    return disease_engine.catalogue()


@router.get("/diseases/{key}")
def disease_latest(key: str, as_of: Optional[str] = None):
    return disease_engine.latest(key, as_of)


@router.get("/diseases/{key}/{rdhs}")
def disease_series(key: str, rdhs: str):
    return disease_engine.series(key, rdhs)
