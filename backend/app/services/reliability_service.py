"""Store and query Windows reliability events."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.collectors.windows_events import EventRecord, collect_windows_events, explain_event
from app.config import get_settings
from app.models.models import ReliabilityEvent
from app.utils.platform_info import feature_support
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)


def refresh_from_windows(db: Session) -> dict[str, Any]:
    result = collect_windows_events(limit_per_log=get_settings().event_import_limit)
    if not result["supported"]:
        return {
            "imported": 0,
            "skipped": 0,
            "scanned": 0,
            "platform": feature_support(),
            "messages": list(result["messages"]),
        }
    imported = 0
    skipped = 0
    records: list[EventRecord] = result["events"]
    # One query for existing keys instead of one query per event.
    log_names = {record.log_name for record in records}
    existing: set[tuple[str, int]] = set()
    if log_names:
        existing = {
            (log_name, int(record_number))
            for log_name, record_number in db.execute(
                select(ReliabilityEvent.log_name, ReliabilityEvent.record_number).where(
                    ReliabilityEvent.log_name.in_(log_names)
                )
            ).all()
            if record_number is not None
        }
    for record in records:
        if record.record_number is None:
            skipped += 1
            continue
        key = (record.log_name, int(record.record_number))
        if key in existing:
            skipped += 1
            continue
        existing.add(key)
        timestamp = record.timestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        db.add(
            ReliabilityEvent(
                log_name=record.log_name,
                record_number=record.record_number,
                event_id=record.event_id,
                source=record.source[:260],
                timestamp=timestamp.astimezone(timezone.utc),
                severity=record.severity,
                category=record.category,
                description=record.description,
                explanation=explain_event(record.event_id, record.source),
            )
        )
        imported += 1
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("reliability_import_failed")
        raise
    return {
        "imported": imported,
        "skipped": skipped,
        "scanned": len(records),
        "platform": feature_support(),
        "messages": list(result["messages"]) + [f"Imported {imported} new event(s)."],
    }


def query_events(
    db: Session,
    severity: str | None,
    search: str | None,
    start: datetime | None,
    end: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[ReliabilityEvent], int, int]:
    stmt = select(ReliabilityEvent)
    if severity:
        stmt = stmt.where(ReliabilityEvent.severity == severity)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                ReliabilityEvent.description.ilike(pattern),
                ReliabilityEvent.source.ilike(pattern),
                ReliabilityEvent.explanation.ilike(pattern),
            )
        )
    if start is not None:
        stmt = stmt.where(ReliabilityEvent.timestamp >= start)
    if end is not None:
        stmt = stmt.where(ReliabilityEvent.timestamp <= end)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ReliabilityEvent.timestamp.desc()).limit(limit).offset(offset)
    ).all()
    stored_total = db.scalar(select(func.count(ReliabilityEvent.id))) or 0
    return list(rows), int(total), int(stored_total)


def recent_events(db: Session, limit: int = 5) -> list[ReliabilityEvent]:
    return list(
        db.scalars(
            select(ReliabilityEvent).order_by(ReliabilityEvent.timestamp.desc()).limit(limit)
        ).all()
    )


def reliability_status(db: Session) -> dict[str, Any]:
    support = feature_support()
    count = db.scalar(select(func.count(ReliabilityEvent.id))) or 0
    last = db.scalar(select(func.max(ReliabilityEvent.imported_at)))
    if not support["windows_features"]:
        message = (
            "Windows Event Log is not available on this host. Stored events are shown "
            "when they exist. Run WindowsPulse on Windows 10 or 11 to import events."
        )
    elif count == 0:
        message = "The Event Log is available. Use Refresh to import recent events."
    else:
        message = f"{count} event(s) are stored from the Windows Event Log."
    return {
        "supported": bool(support["event_log"]),
        "stored_events": int(count),
        "last_import_at": last,
        "platform": support,
        "message": message,
    }


def events_since(db: Session, hours: int, limit: int = 200) -> list[ReliabilityEvent]:
    start = utcnow() - timedelta(hours=hours)
    return list(
        db.scalars(
            select(ReliabilityEvent)
            .where(ReliabilityEvent.timestamp >= start)
            .order_by(ReliabilityEvent.timestamp.desc())
            .limit(limit)
        ).all()
    )
