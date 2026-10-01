from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.analytics import router as analytics_router
from backend.api.emergency import router as emergency_router
from backend.api.facilities import router as facilities_router
from backend.api.reports import router as reports_router
from backend.api.routes import router as routes_router
from backend.api.safety import router as safety_router
from backend.services.store import store
from sheroute.config import get_settings
from sheroute.logutil import configure_logging


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    # Try real OSM data first; falls back to synthetic if cache files are absent
    store.load_real()
    yield


app = FastAPI(
    title="SheRoute API",
    version="0.1.0",
    description=(
        "Decision-support API for relative urban road risk and route comparison. "
        "Scores are estimates from available data and do not guarantee safety."
    ),
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_router)
app.include_router(safety_router)
app.include_router(facilities_router)
app.include_router(reports_router)
app.include_router(emergency_router)
app.include_router(analytics_router)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "data_mode": store.data_mode,
        "road_count": len(store.roads),
    }
