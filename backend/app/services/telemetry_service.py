"""Telemetry persistence, validation, history queries and retention cleanup."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.models import Anomaly, ProcessSnapshot, SystemMetric
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)

_CORE_FIELDS = ("cpu_percent", "memory_percent", "disk_percent")
_PERCENT_FIELDS = ("cpu_percent", "memory_percent", "disk_percent")
_NON_NEGATIVE = (
    "memory_used_mb", "memory_available_mb", "disk_read_mb_s", "disk_write_mb_s",
    "net_sent_kb_s", "net_recv_kb_s", "disk_total_gb", "disk_free_gb", "uptime_seconds",
)


class InvalidSample(ValueError):
    """Raised when a sample cannot be stored safely."""


def _finite_number(value: Any) -> float | None:
    """Return a finite float, or None for invalid input (including NaN and inf)."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def validate_sample(sample: dict[str, Any]) -> dict[str, Any]:
    """Clean a sample, drop impossible values and require one usable metric."""
    clean = dict(sample)
    dropped: list[str] = []
    for field in _PERCENT_FIELDS:
        value = clean.get(field)
        if value is None:
            continue
        number = _finite_number(value)
        if number is None or not 0.0 <= number <= 100.0:
            clean[field] = None
            dropped.append(field)
        else:
            clean[field] = round(number, 2)

    for field in _NON_NEGATIVE:
        value = clean.get(field)
        if value is None:
            continue
        number = _finite_number(value)
        if number is None or number < 0:
            clean[field] = None
            dropped.append(field)
        else:
            clean[field] = round(number, 2)

    if all(clean.get(field) is None for field in _CORE_FIELDS):
        raise InvalidSample("Sample has no valid core metric (CPU, memory or disk).")

    timestamp = clean.get("timestamp") or utcnow()
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise InvalidSample("Sample timestamp is not a valid ISO-8601 date.") from exc
    if not isinstance(timestamp, datetime):
        raise InvalidSample("Sample timestamp must be a datetime.")
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    clean["timestamp"] = timestamp.astimezone(timezone.utc)
    clean["collection_status"] = clean.get("collection_status") or ("partial" if dropped else "ok")
    clean["missing_metrics"] = list(dict.fromkeys(list(clean.get("missing_metrics") or []) + dropped))
    return clean


def store_sample(db: Session, sample: dict[str, Any], commit: bool = True) -> SystemMetric:
    """Persist one validated sample. Duplicate timestamps are rejected."""
    clean = validate_sample(sample)
    exists = db.scalar(
        select(SystemMetric.id).where(SystemMetric.timestamp == clean["timestamp"])
    )
    if exists is not None:
        raise InvalidSample("Duplicate sample timestamp rejected.")
    metric = SystemMetric(
        timestamp=clean["timestamp"],
        cpu_percent=clean.get("cpu_percent"),
        memory_percent=clean.get("memory_percent"),
        memory_used_mb=clean.get("memory_used_mb"),
        memory_available_mb=clean.get("memory_available_mb"),
        disk_percent=clean.get("disk_percent"),
        disk_read_mb_s=clean.get("disk_read_mb_s"),
        disk_write_mb_s=clean.get("disk_write_mb_s"),
        net_sent_kb_s=clean.get("net_sent_kb_s"),
        net_recv_kb_s=clean.get("net_recv_kb_s"),
        disk_total_gb=clean.get("disk_total_gb"),
        disk_free_gb=clean.get("disk_free_gb"),
        uptime_seconds=clean.get("uptime_seconds"),
        collection_status=clean.get("collection_status") or "ok",
        missing_metrics="; ".join(clean.get("missing_metrics") or []) or None,
    )
    db.add(metric)
    try:
        if commit:
            db.commit()
            db.refresh(metric)
        else:
            db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise InvalidSample("Duplicate sample timestamp rejected.") from exc
    except Exception:
        db.rollback()
        raise
    return metric


def recent_samples(db: Session, limit: int = 60) -> list[SystemMetric]:
    rows = db.scalars(
        select(SystemMetric).order_by(SystemMetric.timestamp.desc()).limit(limit)
    ).all()
    return list(reversed(rows))


def query_history(
    db: Session,
    start: datetime,
    end: datetime,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[SystemMetric], int]:
    base = select(SystemMetric).where(
        SystemMetric.timestamp >= start, SystemMetric.timestamp <= end
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(SystemMetric.timestamp.asc()).limit(limit).offset(offset)
    ).all()
    return list(rows), int(total)


def query_downsampled(
    db: Session, start: datetime, end: datetime, target: int = 300
) -> list[SystemMetric]:
    """Return evenly spaced samples for long ranges.

    Stored rows have monotonic IDs, so an ID modulo step gives a predictable
    sample count without loading every row into memory.
    """
    total = db.scalar(
        select(func.count(SystemMetric.id)).where(
            SystemMetric.timestamp >= start, SystemMetric.timestamp <= end
        )
    ) or 0
    step = max(1, int(total // max(1, target)))
    rows = db.scalars(
        select(SystemMetric)
        .where(
            SystemMetric.timestamp >= start,
            SystemMetric.timestamp <= end,
            SystemMetric.id % step == 0,
        )
        .order_by(SystemMetric.timestamp.asc())
        .limit(target)
    ).all()
    return list(rows)


def latest_sample(db: Session) -> SystemMetric | None:
    return db.scalars(
        select(SystemMetric).order_by(SystemMetric.timestamp.desc()).limit(1)
    ).first()


def stats(db: Session, hours: int = 24) -> dict[str, Any]:
    start = utcnow() - timedelta(hours=hours)
    row = db.execute(
        select(
            func.count(SystemMetric.id),
            func.min(SystemMetric.timestamp),
            func.max(SystemMetric.timestamp),
            func.avg(SystemMetric.cpu_percent),
            func.max(SystemMetric.cpu_percent),
            func.avg(SystemMetric.memory_percent),
            func.max(SystemMetric.memory_percent),
            func.avg(SystemMetric.disk_percent),
        ).where(SystemMetric.timestamp >= start)
    ).one()
    count = int(row[0] or 0)
    interval = None
    if count > 1 and row[1] and row[2]:
        interval = round((row[2] - row[1]).total_seconds() / (count - 1), 2)
    return {
        "sample_count": count,
        "start": row[1],
        "end": row[2],
        "cpu_avg": round(row[3], 2) if row[3] is not None else None,
        "cpu_max": round(row[4], 2) if row[4] is not None else None,
        "memory_avg": round(row[5], 2) if row[5] is not None else None,
        "memory_max": round(row[6], 2) if row[6] is not None else None,
        "disk_avg": round(row[7], 2) if row[7] is not None else None,
        "sample_interval_seconds": interval,
    }


def store_process_snapshots(db: Session, processes: list[dict[str, Any]], limit: int = 40) -> int:
    """Store the heaviest processes for historical context."""
    top = sorted(
        processes,
        key=lambda item: (item.get("cpu_percent") or 0.0, item.get("memory_mb") or 0.0),
        reverse=True,
    )[:limit]
    stamp = utcnow()
    added = 0
    for item in top:
        db.add(
            ProcessSnapshot(
                timestamp=stamp,
                pid=item["pid"],
                name=item["name"][:260],
                cpu_percent=item.get("cpu_percent"),
                memory_mb=item.get("memory_mb"),
                memory_percent=item.get("memory_percent"),
                num_threads=item.get("num_threads"),
                status=item.get("status"),
                started_at=item.get("started_at"),
                username=(item.get("username") or None) and item["username"][:128],
                access_denied=bool(item.get("access_denied")),
            )
        )
        added += 1
    db.commit()
    return added


def cleanup_expired(db: Session, retention_hours: int) -> int:
    """Delete expired telemetry, process snapshots and anomaly findings."""
    cutoff = utcnow() - timedelta(hours=retention_hours)
    try:
        result = db.execute(delete(SystemMetric).where(SystemMetric.timestamp < cutoff))
        snapshots = db.execute(delete(ProcessSnapshot).where(ProcessSnapshot.timestamp < cutoff))
        anomalies = db.execute(delete(Anomaly).where(Anomaly.detected_at < cutoff))
        db.commit()
        removed = int(result.rowcount or 0)
        if removed or snapshots.rowcount or anomalies.rowcount:
            logger.info(
                "telemetry_cleanup",
                extra={
                    "removed": removed,
                    "snapshots_removed": int(snapshots.rowcount or 0),
                    "anomalies_removed": int(anomalies.rowcount or 0),
                    "retention_hours": retention_hours,
                },
            )
        return removed
    except SQLAlchemyError:
        db.rollback()
        logger.exception("telemetry_cleanup_failed")
        return 0
