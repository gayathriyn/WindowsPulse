from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.schemas.schemas import (
    DatabaseStatus,
    HealthResponse,
    MonitorStatus,
    PlatformSupport,
)
from app.services.monitor_service import monitor_service
from app.utils.platform_info import feature_support

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service health")
def health(db: Session = Depends(get_db)) -> HealthResponse:
    db_status = DatabaseStatus(status="ok")
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.exception("health_database_check_failed")
        db_status = DatabaseStatus(status="error", message=f"{type(exc).__name__}: {exc}")

    monitor = MonitorStatus(**monitor_service.status())
    status = "ok" if db_status.status == "ok" and monitor.consecutive_errors == 0 else "degraded"
    settings = get_settings()
    return HealthResponse(
        status=status,
        app=settings.app_name,
        version=settings.version,
        environment=settings.environment,
        platform=PlatformSupport(**feature_support()),
        database=db_status,
        monitor=monitor,
        server_time=datetime.now(timezone.utc),
    )
