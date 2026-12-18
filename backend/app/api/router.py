from fastapi import APIRouter

from app.api import (
    anomalies,
    benchmarks,
    health,
    processes,
    reliability,
    reports,
    settings,
    system,
    telemetry,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(system.router)
api_router.include_router(processes.router)
api_router.include_router(telemetry.router)
api_router.include_router(anomalies.router)
api_router.include_router(reliability.router)
api_router.include_router(benchmarks.router)
api_router.include_router(reports.router)
api_router.include_router(settings.router)
