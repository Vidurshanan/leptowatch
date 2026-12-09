"""Main FastAPI application entrypoint for LeptoWatch Staging API."""

from app.services.memory import configure_low_memory

configure_low_memory()        # must run before pandas/LightGBM load

from contextlib import asynccontextmanager  # noqa: E402
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.services.data_loader import data_loader
from app.routers import (
    health_router,
    dashboard_router,
    rdhs_router,
    forecasts_router,
    alerts_router,
    environment_router,
    history_router,
    model_router,
    data_quality_router,
    geo_router,
    historical_validation_router,
    simulator_router,
)
from app.routers.finals import router as finals_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: preload staging datasets and model bundle into memory cache."""
    from app.config import low_memory
    if low_memory():
        # 512 MB hosts: the finals pages (/api/v2) load what they need on first use; the legacy staging
        # datasets and the old simulator bundle load only if a legacy endpoint is called.
        print("LeptoWatch low-memory mode: legacy preload and in-process data rebuild are off")
    else:
        try:
            data_loader.load_all()
            from app.services.simulator_service import simulator_service
            simulator_service.preload_bundle_safe()
        except Exception as e:
            print(f"Warning during staging dataset preload: {e}")
    from app.live import auto
    auto.start()          # background refresh of weather (6 h) and WER (daily, where Poppler exists); off in low-memory mode
    yield


app = FastAPI(
    title="LeptoWatch Staging API",
    description=(
        "Read-only backend API for the LeptoWatch demonstration dashboard. "
        "Serves reproducible staging demonstration datasets across 26 RDHS areas. "
        "NOT APPROVED FOR OPERATIONAL PUBLIC-HEALTH USE."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    """API root informational banner."""
    return {
        "service": "LeptoWatch Read-Only Staging API",
        "mode": "STAGING_DEMONSTRATION_NOT_OPERATIONAL",
        "operational_approval": False,
        "docs_url": "/docs",
        "banner": (
            "Staging demonstration — not approved for operational public-health use. "
            "Watch + UNVERIFIED means freshness or verification requirements were not met; "
            "it is not evidence of elevated disease activity."
        ),
    }


@app.middleware("http")
async def _release_memory(request: Request, call_next):
    """Hand freed memory back to the system after each request (glibc keeps it otherwise), so peaks from
    one request do not add up on a 512 MB host."""
    from app.services.memory import gate, trim
    if request.url.path.endswith("/ping"):
        return await call_next(request)
    async with gate():            # low-memory mode: one data request at a time, so peaks never stack
        response = await call_next(request)
    trim()
    return response


# Include Routers under /api
api_prefix = "/api"
app.include_router(health_router, prefix=api_prefix)
app.include_router(dashboard_router, prefix=api_prefix)
app.include_router(rdhs_router, prefix=api_prefix)
app.include_router(forecasts_router, prefix=api_prefix)
app.include_router(alerts_router, prefix=api_prefix)
app.include_router(environment_router, prefix=api_prefix)
app.include_router(history_router, prefix=api_prefix)
app.include_router(historical_validation_router, prefix=api_prefix)
app.include_router(model_router, prefix=api_prefix)
app.include_router(data_quality_router, prefix=api_prefix)
app.include_router(geo_router, prefix=api_prefix)
app.include_router(simulator_router, prefix=api_prefix)
app.include_router(finals_router, prefix=api_prefix)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
