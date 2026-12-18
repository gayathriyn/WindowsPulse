from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import ReliabilityEvent
from app.schemas.schemas import (
    PlatformSupport,
    ReliabilityEventOut,
    ReliabilityListResponse,
    ReliabilityRefreshResponse,
    ReliabilityStatusResponse,
)
from app.services.reliability_service import (
    query_events,
    refresh_from_windows,
    reliability_status,
)
from app.utils.platform_info import feature_support

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reliability", tags=["reliability"])


@router.get("/status", response_model=ReliabilityStatusResponse, summary="Event Log availability")
def status(db: Session = Depends(get_db)) -> ReliabilityStatusResponse:
    return ReliabilityStatusResponse(**reliability_status(db))


@router.get("/events", response_model=ReliabilityListResponse, summary="Stored reliability events")
def events(
    severity: Literal["critical", "error", "warning", "information"] | None = None,
    search: str | None = Query(default=None, max_length=200),
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ReliabilityListResponse:
    rows, total, stored_total = query_events(db, severity, search, start, end, limit, offset)
    support = feature_support()
    note = None
    if not support["windows_features"]:
        note = (
            "This host is not Windows. The Windows Event Log cannot be read here. "
            "Any events shown were stored earlier on a Windows host."
        )
    return ReliabilityListResponse(
        items=[ReliabilityEventOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
        platform=PlatformSupport(**support),
        stored_total=stored_total,
        note=note,
    )


@router.post("/refresh", response_model=ReliabilityRefreshResponse, summary="Import from Event Log")
def refresh(db: Session = Depends(get_db)) -> ReliabilityRefreshResponse:
    try:
        result = refresh_from_windows(db)
    except Exception as exc:
        logger.exception("reliability_refresh_failed")
        raise HTTPException(
            status_code=503,
            detail="Event import failed. Check the server logs for details.",
        ) from exc
    return ReliabilityRefreshResponse(**result)


@router.get("/events/{event_db_id}", response_model=ReliabilityEventOut, summary="Event details")
def event_detail(event_db_id: int, db: Session = Depends(get_db)) -> ReliabilityEventOut:
    row = db.get(ReliabilityEvent, event_db_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Reliability event not found.")
    return ReliabilityEventOut.model_validate(row)
