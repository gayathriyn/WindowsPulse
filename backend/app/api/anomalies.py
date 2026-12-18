from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.schemas import (
    AnomalyEvaluateRequest,
    AnomalyEvaluateResponse,
    AnomalyListResponse,
    AnomalyOut,
    PlatformSupport,
)
from app.services import telemetry_service
from app.services.anomaly_service import evaluate_and_store, query_anomalies
from app.services.settings_service import get_thresholds
from app.utils.platform_info import feature_support

router = APIRouter(prefix="/anomalies", tags=["anomalies"])

AnomalyType = Literal[
    "sustained_high_cpu", "unusual_memory_consumption", "cpu_spike",
    "low_available_memory", "low_disk_space", "network_activity_change",
    "disk_activity_spike",
]


@router.get("", response_model=AnomalyListResponse, summary="Detected anomalies")
def list_anomalies(
    hours: int = Query(default=24, ge=1, le=720),
    severity: Literal["info", "warning", "critical"] | None = None,
    anomaly_type: AnomalyType | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AnomalyListResponse:
    rows, total = query_anomalies(db, hours, severity, anomaly_type, limit, offset)
    return AnomalyListResponse(
        items=[AnomalyOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
        hours=hours,
        active_thresholds=get_thresholds(db),
        platform=PlatformSupport(**feature_support()),
    )


@router.post("/evaluate", response_model=AnomalyEvaluateResponse, summary="Run detection now")
def evaluate(
    payload: AnomalyEvaluateRequest | None = None,
    db: Session = Depends(get_db),
) -> AnomalyEvaluateResponse:
    samples = telemetry_service.recent_samples(db, limit=40)
    if len(samples) < 2:
        return AnomalyEvaluateResponse(
            evaluated_samples=len(samples),
            new_anomalies=[],
            message="Not enough stored samples yet. Let the monitor collect more data.",
        )
    force = bool(payload and payload.force)
    created = evaluate_and_store(db, samples, get_thresholds(db), bypass_cooldown=force)
    return AnomalyEvaluateResponse(
        evaluated_samples=len(samples),
        new_anomalies=[AnomalyOut.model_validate(row) for row in created],
        message=(
            f"Evaluated {len(samples)} samples; {len(created)} new anomaly finding(s)."
        ),
    )


@router.get("/{anomaly_id}", response_model=AnomalyOut, summary="Anomaly details")
def get_anomaly(anomaly_id: int, db: Session = Depends(get_db)) -> AnomalyOut:
    from app.models.models import Anomaly

    row = db.get(Anomaly, anomaly_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Anomaly not found.")
    return AnomalyOut.model_validate(row)
