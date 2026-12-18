from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.schemas import (
    TelemetryHistoryResponse,
    TelemetryPoint,
    TelemetryStatsResponse,
)
from app.services import telemetry_service
from app.utils.time_utils import utcnow

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.get("/history", response_model=TelemetryHistoryResponse, summary="Downsampled telemetry")
def history(
    hours: int = Query(default=6, ge=1, le=720),
    limit: int = Query(default=300, ge=10, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> TelemetryHistoryResponse:
    end = utcnow()
    start = end - timedelta(hours=hours)
    rows, total = telemetry_service.query_history(db, start, end, limit=limit, offset=offset)

    # For long ranges, sample every Nth stored row instead of returning the first
    # page. This keeps the payload bounded and the chart representative.
    if total > limit * 2 and offset == 0:
        rows = telemetry_service.query_downsampled(db, start, end, target=limit)
    return TelemetryHistoryResponse(
        items=[
            TelemetryPoint(
                timestamp=row.timestamp,
                cpu_percent=row.cpu_percent,
                memory_percent=row.memory_percent,
                disk_percent=row.disk_percent,
                net_total_kb_s=(
                    (row.net_sent_kb_s or 0.0) + (row.net_recv_kb_s or 0.0)
                    if row.net_sent_kb_s is not None or row.net_recv_kb_s is not None
                    else None
                ),
                uptime_seconds=row.uptime_seconds,
                collection_status=row.collection_status,
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
        hours=hours,
        start=start,
        end=end,
    )


@router.get("/stats", response_model=TelemetryStatsResponse, summary="Telemetry summary")
def stats(
    hours: int = Query(default=24, ge=1, le=720),
    db: Session = Depends(get_db),
) -> TelemetryStatsResponse:
    return TelemetryStatsResponse(**telemetry_service.stats(db, hours))
