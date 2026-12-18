"""Application settings and anomaly threshold persistence."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.anomaly_rules import DEFAULT_THRESHOLDS
from app.config import get_settings as get_app_config
from app.models.models import ApplicationSetting

logger = logging.getLogger(__name__)

SAMPLING_KEY = "sampling_interval_seconds"
RETENTION_KEY = "retention_hours"
THRESHOLD_PREFIX = "threshold."

_DESCRIPTIONS = {
    SAMPLING_KEY: "Seconds between telemetry samples (0.5 - 60).",
    RETENTION_KEY: "Hours of telemetry kept before cleanup.",
    "threshold.cpu_high_percent": "Sustained CPU utilization percentage.",
    "threshold.cpu_sustained_samples": "Samples required before sustained CPU fires.",
    "threshold.cpu_spike_delta": "CPU percentage-point jump for a spike.",
    "threshold.memory_high_percent": "Sustained memory utilization percentage.",
    "threshold.low_memory_mb": "Available memory floor in MB.",
    "threshold.low_disk_percent": "Free disk percentage floor.",
    "threshold.network_change_ratio": "Network increase ratio for a change alert.",
    "threshold.anomaly_cooldown_minutes": "Minutes before the same rule can fire again.",
}


def seed_default_settings(db: Session) -> None:
    defaults = {
        SAMPLING_KEY: str(get_app_config().sampling_interval_seconds),
        RETENTION_KEY: str(get_app_config().retention_hours),
        **{f"{THRESHOLD_PREFIX}{k}": str(v) for k, v in DEFAULT_THRESHOLDS.items()},
    }
    existing = {row.key for row in db.scalars(select(ApplicationSetting)).all()}
    for key, value in defaults.items():
        if key not in existing:
            db.add(ApplicationSetting(key=key, value=value, description=_DESCRIPTIONS.get(key)))
    db.commit()


def get_all(db: Session) -> dict[str, str]:
    return {row.key: row.value for row in db.scalars(select(ApplicationSetting)).all()}


def get_float(db: Session, key: str, fallback: float) -> float:
    row = db.get(ApplicationSetting, key)
    if row is None:
        return fallback
    try:
        return float(row.value)
    except (TypeError, ValueError):
        logger.warning("invalid_setting_value", extra={"key": key, "value": row.value})
        return fallback


def get_int(db: Session, key: str, fallback: int) -> int:
    return int(get_float(db, key, float(fallback)))


def effective_sampling_interval(db: Session) -> float:
    return max(0.5, min(60.0, get_float(db, SAMPLING_KEY, get_app_config().sampling_interval_seconds)))


def effective_retention_hours(db: Session) -> int:
    return max(1, get_int(db, RETENTION_KEY, get_app_config().retention_hours))


def get_thresholds(db: Session) -> dict[str, float]:
    thresholds: dict[str, float] = {}
    for key, default in DEFAULT_THRESHOLDS.items():
        thresholds[key] = get_float(db, f"{THRESHOLD_PREFIX}{key}", default)
    return thresholds


def update_settings(db: Session, payload: Any) -> dict[str, Any]:
    changed: dict[str, str] = {}
    if payload.sampling_interval_seconds is not None:
        changed[SAMPLING_KEY] = str(payload.sampling_interval_seconds)
    if payload.retention_hours is not None:
        changed[RETENTION_KEY] = str(payload.retention_hours)
    for key, value in (payload.thresholds or {}).items():
        changed[f"{THRESHOLD_PREFIX}{key}"] = str(value)

    for key, value in changed.items():
        row = db.get(ApplicationSetting, key)
        if row is None:
            db.add(ApplicationSetting(key=key, value=value, description=_DESCRIPTIONS.get(key)))
        else:
            row.value = value
    db.commit()
    return {
        "sampling_interval_seconds": effective_sampling_interval(db),
        "retention_hours": effective_retention_hours(db),
        "thresholds": get_thresholds(db),
        "updated_keys": sorted(changed),
    }
