"""Anomaly persistence with de-duplication and cooldown."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analyzers.anomaly_rules import AnomalyCandidate, detect_anomalies
from app.models.models import Anomaly
from app.services.settings_service import get_thresholds
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)


def _last_detected(db: Session, anomaly_type: str) -> datetime | None:
    value = db.scalar(
        select(func.max(Anomaly.detected_at)).where(Anomaly.anomaly_type == anomaly_type)
    )
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def evaluate_and_store(
    db: Session,
    samples: list[Any],
    thresholds: dict[str, float] | None = None,
    now: datetime | None = None,
    bypass_cooldown: bool = False,
) -> list[Anomaly]:
    """Run rules and persist findings that are outside their cooldown."""
    threshold = thresholds or get_thresholds(db)
    when = now or utcnow()
    cooldown = timedelta(0) if bypass_cooldown else timedelta(
        minutes=threshold.get("anomaly_cooldown_minutes", 10.0)
    )
    try:
        candidates = detect_anomalies(samples, threshold, now=when)
    except Exception:
        logger.exception("anomaly_detection_failed")
        return []

    created: list[Anomaly] = []
    for candidate in candidates:
        last = _last_detected(db, candidate.anomaly_type)
        if last is not None and when - last < cooldown:
            continue
        row = Anomaly(
            anomaly_type=candidate.anomaly_type,
            detected_at=candidate.detected_at or when,
            severity=candidate.severity,
            metric=candidate.metric,
            observed_value=candidate.observed_value,
            threshold_value=candidate.threshold_value,
            explanation=candidate.explanation,
            recommendation=candidate.recommendation,
            sample_count=candidate.sample_count,
        )
        db.add(row)
        created.append(row)
    if created:
        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("anomaly_store_failed")
            return []
        for row in created:
            db.refresh(row)
        logger.info("anomalies_created", extra={"count": len(created), "types": [r.anomaly_type for r in created]})
    return created


def query_anomalies(
    db: Session,
    hours: int,
    severity: str | None,
    anomaly_type: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Anomaly], int]:
    start = utcnow() - timedelta(hours=hours)
    stmt = select(Anomaly).where(Anomaly.detected_at >= start)
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    if anomaly_type:
        stmt = stmt.where(Anomaly.anomaly_type == anomaly_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Anomaly.detected_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), int(total)


def recent_anomalies(db: Session, limit: int = 5) -> list[Anomaly]:
    return list(
        db.scalars(select(Anomaly).order_by(Anomaly.detected_at.desc()).limit(limit)).all()
    )


def candidate_to_dict(candidate: AnomalyCandidate) -> dict[str, Any]:
    return {
        "anomaly_type": candidate.anomaly_type,
        "severity": candidate.severity,
        "metric": candidate.metric,
        "observed_value": candidate.observed_value,
        "threshold_value": candidate.threshold_value,
        "explanation": candidate.explanation,
        "recommendation": candidate.recommendation,
    }
