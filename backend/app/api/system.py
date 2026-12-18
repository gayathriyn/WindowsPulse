
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.serializers import metric_to_sample
from app.collectors.metrics import MetricCollector, uptime_info
from app.collectors.system_info import collect_system_info
from app.database.session import get_db
from app.schemas.schemas import (
    MetricsCurrentResponse,
    MetricsHistoryResponse,
    PlatformSupport,
    SystemInfoResponse,
    UptimeResponse,
)
from app.services import telemetry_service
from app.services.monitor_service import monitor_service
from app.utils.platform_info import feature_support
from app.utils.time_utils import utcnow

router = APIRouter(prefix="/system", tags=["system"])
_live_collector = MetricCollector()


@router.get("/info", response_model=SystemInfoResponse, summary="Static system information")
def system_info() -> SystemInfoResponse:
    return SystemInfoResponse(**collect_system_info())


@router.get("/metrics", response_model=MetricsCurrentResponse, summary="Current live metrics")
def current_metrics(db: Session = Depends(get_db)) -> MetricsCurrentResponse:
    try:
        sample = _live_collector.collect()
        source = "live"
    except Exception:
        stored = telemetry_service.latest_sample(db)
        if stored is None:
            raise
        sample = metric_to_sample(stored)
        source = "last_stored"
    return MetricsCurrentResponse(
        sample=sample,
        source=source,
        platform=PlatformSupport(**feature_support()),
    )


@router.get(
    "/metrics/history",
    response_model=MetricsHistoryResponse,
    summary="Stored metric history",
)
def metrics_history(
    hours: int = Query(default=1, ge=1, le=720),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> MetricsHistoryResponse:
    end = utcnow()
    start = end - timedelta(hours=hours)
    rows, total = telemetry_service.query_history(db, start, end, limit, offset)
    return MetricsHistoryResponse(
        items=[metric_to_sample(row) for row in rows],
        total=total,
        start=start,
        end=end,
        resolution_seconds=monitor_service.interval,
    )


@router.get("/uptime", response_model=UptimeResponse, summary="System uptime")
def uptime() -> UptimeResponse:
    try:
        return UptimeResponse(**uptime_info())
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Uptime is unavailable on this host.") from exc


@router.get("/overview", summary="Dashboard overview payload")
def overview(
    history_minutes: int = Query(default=15, ge=1, le=120),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.anomaly_service import recent_anomalies
    from app.services.reliability_service import recent_events

    sample = _live_collector.collect()
    end = utcnow()
    start = end - timedelta(minutes=history_minutes)
    rows, _ = telemetry_service.query_history(db, start, end, limit=300, offset=0)

    # Reuse the process snapshot collected by the background monitor.
    processes = monitor_service.get_process_snapshot()
    top_cpu = sorted(processes, key=lambda p: p.get("cpu_percent") or 0.0, reverse=True)[:5]
    top_memory = sorted(processes, key=lambda p: p.get("memory_mb") or 0.0, reverse=True)[:5]
    anomalies = recent_anomalies(db, limit=5)
    events = recent_events(db, limit=5)
    uptime_seconds = sample.get("uptime_seconds")
    boot_time = None
    if uptime_seconds:
        boot_time = (datetime.now(timezone.utc) - timedelta(seconds=uptime_seconds)).isoformat()

    return {
        "sample": sample,
        "history": [metric_to_sample(row) for row in rows],
        "top_cpu": top_cpu,
        "top_memory": top_memory,
        "anomalies": [
            {
                "id": row.id,
                "anomaly_type": row.anomaly_type,
                "severity": row.severity,
                "detected_at": row.detected_at,
                "explanation": row.explanation,
                "recommendation": row.recommendation,
                "observed_value": row.observed_value,
                "threshold_value": row.threshold_value,
                "metric": row.metric,
            }
            for row in anomalies
        ],
        "reliability_events": [
            {
                "id": row.id,
                "event_id": row.event_id,
                "source": row.source,
                "severity": row.severity,
                "timestamp": row.timestamp,
                "description": row.description,
            }
            for row in events
        ],
        "monitor": monitor_service.status(),
        "platform": feature_support(),
        "process_count": len(processes),
        "access_denied_count": monitor_service.process_collector.last_access_denied,
        "boot_time": boot_time,
    }
