"""SQLAlchemy ORM models for WindowsPulse."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.utils.time_utils import UTCDateTime


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SystemMetric(Base):
    __tablename__ = "system_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    memory_percent: Mapped[float | None] = mapped_column(Float)
    memory_used_mb: Mapped[float | None] = mapped_column(Float)
    memory_available_mb: Mapped[float | None] = mapped_column(Float)
    disk_percent: Mapped[float | None] = mapped_column(Float)
    disk_read_mb_s: Mapped[float | None] = mapped_column(Float)
    disk_write_mb_s: Mapped[float | None] = mapped_column(Float)
    net_sent_kb_s: Mapped[float | None] = mapped_column(Float)
    net_recv_kb_s: Mapped[float | None] = mapped_column(Float)
    disk_total_gb: Mapped[float | None] = mapped_column(Float)
    disk_free_gb: Mapped[float | None] = mapped_column(Float)
    uptime_seconds: Mapped[float | None] = mapped_column(Float)
    collection_status: Mapped[str] = mapped_column(String(32), default="ok")
    missing_metrics: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("timestamp", name="uq_system_metrics_timestamp"),
        Index("ix_system_metrics_timestamp_desc", timestamp.desc()),
        Index("ix_system_metrics_created_at", "created_at"),
    )


class ProcessSnapshot(Base):
    __tablename__ = "process_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    pid: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(260), nullable=False)
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    memory_mb: Mapped[float | None] = mapped_column(Float)
    memory_percent: Mapped[float | None] = mapped_column(Float)
    num_threads: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(String(32))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    username: Mapped[str | None] = mapped_column(String(128))
    access_denied: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        Index("ix_process_snapshots_timestamp", "timestamp"),
        Index("ix_process_snapshots_pid_timestamp", "pid", "timestamp"),
    )


class Anomaly(Base):
    __tablename__ = "anomalies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anomaly_type: Mapped[str] = mapped_column(String(64), nullable=False)
    detected_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_value: Mapped[float | None] = mapped_column(Float)
    threshold_value: Mapped[float | None] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        Index("ix_anomalies_detected_at", "detected_at"),
        Index("ix_anomalies_type_detected_at", "anomaly_type", "detected_at"),
        Index("ix_anomalies_severity", "severity"),
    )


class ReliabilityEvent(Base):
    __tablename__ = "reliability_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    log_name: Mapped[str] = mapped_column(String(64), nullable=False)
    record_number: Mapped[int | None] = mapped_column(Integer)
    event_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(260), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="System")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("log_name", "record_number", name="uq_reliability_record"),
        Index("ix_reliability_timestamp", "timestamp"),
        Index("ix_reliability_severity", "severity"),
    )


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_name: Mapped[str] = mapped_column(String(64), nullable=False)
    configuration: Mapped[str] = mapped_column(Text, default="{}")
    environment: Mapped[str] = mapped_column(Text, default="{}")
    metrics: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_benchmarks_started_at", "started_at"),)


class ApplicationSetting(Base):
    __tablename__ = "application_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )


class DiagnosticReport(Base):
    __tablename__ = "diagnostic_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    format: Mapped[str] = mapped_column(String(8), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(1024))
    summary: Mapped[str] = mapped_column(Text, default="{}")
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (Index("ix_reports_created_at", "created_at"),)


ANOMALY_TYPES: dict[str, Any] = {
    "sustained_high_cpu": "Sustained high CPU utilization",
    "unusual_memory_consumption": "Unusual memory consumption",
    "cpu_spike": "Sudden CPU spike",
    "low_available_memory": "Low available memory",
    "low_disk_space": "Low disk space",
    "network_activity_change": "Sudden network activity change",
    "disk_activity_spike": "Disk activity spike",
}
