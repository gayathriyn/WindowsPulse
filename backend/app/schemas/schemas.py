"""Pydantic response and request schemas (API contract)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- health/system
class DatabaseStatus(BaseModel):
    status: Literal["ok", "error"]
    message: str | None = None


class MonitorStatus(BaseModel):
    running: bool
    enabled: bool
    sampling_interval_seconds: float
    started_at: datetime | None = None
    last_sample_at: datetime | None = None
    samples_collected: int = 0
    consecutive_errors: int = 0
    last_error: str | None = None


class PlatformSupport(BaseModel):
    platform: str
    windows_features: bool
    event_log: bool
    process_termination: bool
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    platform: PlatformSupport
    database: DatabaseStatus
    monitor: MonitorStatus
    server_time: datetime


class DiskPartition(BaseModel):
    device: str
    mountpoint: str
    filesystem: str
    total_gb: float | None = None
    used_gb: float | None = None
    free_gb: float | None = None
    percent: float | None = None
    accessible: bool = True
    error: str | None = None


class NetworkInterface(BaseModel):
    name: str
    addresses: list[str] = Field(default_factory=list)
    is_up: bool = False
    speed_mbps: int | None = None


class CpuInfo(BaseModel):
    model: str
    architecture: str
    logical_count: int | None = None
    physical_count: int | None = None
    max_frequency_mhz: float | None = None
    current_frequency_mhz: float | None = None


class MemoryInfo(BaseModel):
    total_gb: float | None = None
    available_gb: float | None = None
    used_gb: float | None = None
    percent: float | None = None
    swap_total_gb: float | None = None
    swap_used_gb: float | None = None


class OsInfo(BaseModel):
    name: str
    version: str
    release: str
    build: str | None = None
    display_version: str | None = None
    architecture: str
    hostname: str
    is_windows: bool


class SystemInfoResponse(BaseModel):
    os: OsInfo
    cpu: CpuInfo
    memory: MemoryInfo
    disks: list[DiskPartition]
    network: list[NetworkInterface]
    uptime_seconds: float | None = None
    boot_time: datetime | None = None
    platform: PlatformSupport
    collected_at: datetime
    warnings: list[str] = Field(default_factory=list)


class MetricSample(BaseModel):
    timestamp: datetime
    cpu_percent: float | None = None
    memory_percent: float | None = None
    memory_used_mb: float | None = None
    memory_available_mb: float | None = None
    disk_percent: float | None = None
    disk_read_mb_s: float | None = None
    disk_write_mb_s: float | None = None
    net_sent_kb_s: float | None = None
    net_recv_kb_s: float | None = None
    disk_total_gb: float | None = None
    disk_free_gb: float | None = None
    uptime_seconds: float | None = None
    collection_status: str = "ok"
    missing_metrics: list[str] = Field(default_factory=list)


class MetricsCurrentResponse(BaseModel):
    sample: MetricSample
    source: Literal["live", "last_stored"] = "live"
    platform: PlatformSupport


class MetricsHistoryResponse(BaseModel):
    items: list[MetricSample]
    total: int
    start: datetime | None = None
    end: datetime | None = None
    resolution_seconds: float | None = None


class UptimeResponse(BaseModel):
    uptime_seconds: float
    boot_time: datetime
    collected_at: datetime


# -------------------------------------------------------------------- processes
class ProcessInfo(BaseModel):
    pid: int
    name: str
    cpu_percent: float | None = None
    memory_mb: float | None = None
    memory_percent: float | None = None
    num_threads: int | None = None
    status: str | None = None
    started_at: datetime | None = None
    username: str | None = None
    exe: str | None = None
    access_denied: bool = False
    is_critical: bool = False


class ProcessListResponse(BaseModel):
    items: list[ProcessInfo]
    total: int
    limit: int
    offset: int
    sort_by: str
    order: str
    platform: PlatformSupport
    access_denied_count: int = 0


class ProcessDetailResponse(BaseModel):
    process: ProcessInfo
    notes: list[str] = Field(default_factory=list)
    platform: PlatformSupport


# ------------------------------------------------------------------- telemetry
class TelemetryPoint(BaseModel):
    timestamp: datetime
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    net_total_kb_s: float | None = None
    uptime_seconds: float | None = None
    collection_status: str | None = None


class TelemetryHistoryResponse(BaseModel):
    items: list[TelemetryPoint]
    total: int
    limit: int
    offset: int
    hours: int
    start: datetime
    end: datetime


class TelemetryStatsResponse(BaseModel):
    sample_count: int
    start: datetime | None = None
    end: datetime | None = None
    cpu_avg: float | None = None
    cpu_max: float | None = None
    memory_avg: float | None = None
    memory_max: float | None = None
    disk_avg: float | None = None
    sample_interval_seconds: float | None = None


# -------------------------------------------------------------------- anomalies
class AnomalyOut(ORMModel):
    id: int
    anomaly_type: str
    detected_at: datetime
    severity: Literal["info", "warning", "critical"]
    metric: str
    observed_value: float | None
    threshold_value: float | None
    explanation: str
    recommendation: str
    sample_count: int


class AnomalyListResponse(BaseModel):
    items: list[AnomalyOut]
    total: int
    limit: int
    offset: int
    hours: int
    active_thresholds: dict[str, float]
    platform: PlatformSupport


class AnomalyEvaluateRequest(BaseModel):
    force: bool = False


class AnomalyEvaluateResponse(BaseModel):
    evaluated_samples: int
    new_anomalies: list[AnomalyOut]
    message: str


# ------------------------------------------------------------------ reliability
class ReliabilityEventOut(ORMModel):
    id: int
    log_name: str
    record_number: int | None
    event_id: int
    source: str
    timestamp: datetime
    severity: Literal["critical", "error", "warning", "information"]
    category: str
    description: str
    explanation: str | None


class ReliabilityListResponse(BaseModel):
    items: list[ReliabilityEventOut]
    total: int
    limit: int
    offset: int
    platform: PlatformSupport
    stored_total: int
    note: str | None = None


class ReliabilityRefreshResponse(BaseModel):
    imported: int
    skipped: int
    scanned: int
    platform: PlatformSupport
    messages: list[str]


class ReliabilityStatusResponse(BaseModel):
    supported: bool
    stored_events: int
    last_import_at: datetime | None = None
    platform: PlatformSupport
    message: str


# ------------------------------------------------------------------- benchmarks
class BenchmarkRunRequest(BaseModel):
    tests: list[Literal["cpu", "memory", "file_io", "api_latency"]] = Field(
        default_factory=lambda: ["cpu", "memory", "file_io", "api_latency"]
    )
    scale: int = Field(default=1, ge=1, le=5)
    label: str = Field(default="", max_length=120)

    @field_validator("tests")
    @classmethod
    def _non_empty(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one benchmark test is required")
        return value


class BenchmarkRunOut(BaseModel):
    id: int
    test_name: str
    configuration: dict[str, Any]
    environment: dict[str, Any]
    metrics: dict[str, Any]
    started_at: datetime
    finished_at: datetime | None
    duration_seconds: float | None
    status: str
    error_message: str | None


class BenchmarkListResponse(BaseModel):
    items: list[BenchmarkRunOut]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------- reports
class ReportGenerateRequest(BaseModel):
    format: Literal["pdf", "json"] = "pdf"
    title: str = Field(default="WindowsPulse Diagnostic Report", max_length=200)
    hours: int = Field(default=24, ge=1, le=720)


class ReportOut(ORMModel):
    id: int
    title: str
    format: str
    size_bytes: int | None
    created_at: datetime
    summary: dict[str, Any]


class ReportListResponse(BaseModel):
    items: list[ReportOut]
    total: int


# --------------------------------------------------------------------- settings
class AppSettingsOut(BaseModel):
    sampling_interval_seconds: float
    retention_hours: int
    thresholds: dict[str, float]
    platform: PlatformSupport


class AppSettingsUpdate(BaseModel):
    sampling_interval_seconds: float | None = Field(default=None, ge=0.5, le=60)
    retention_hours: int | None = Field(default=None, ge=1, le=8760)
    thresholds: dict[str, float] | None = None

    @field_validator("thresholds")
    @classmethod
    def _known_thresholds(cls, value: dict[str, float] | None) -> dict[str, float] | None:
        if value is None:
            return None
        # (minimum, maximum) per threshold. Percent limits are inclusive.
        limits: dict[str, tuple[float, float]] = {
            "cpu_high_percent": (0.0, 100.0),
            "cpu_sustained_samples": (1.0, 1000.0),
            "cpu_spike_delta": (0.0, 100.0),
            "memory_high_percent": (0.0, 100.0),
            "low_memory_mb": (1.0, 10_000_000.0),
            "low_disk_percent": (0.0, 100.0),
            "network_change_ratio": (1.0, 10_000.0),
            "anomaly_cooldown_minutes": (0.0, 10_000.0),
        }
        unknown = set(value) - set(limits)
        if unknown:
            raise ValueError(f"Unknown threshold keys: {sorted(unknown)}")
        for key, item in value.items():
            if not math.isfinite(item):
                raise ValueError(f"Threshold {key} must be a finite number")
            low, high = limits[key]
            if not low <= item <= high:
                raise ValueError(
                    f"Threshold {key} must be between {low:g} and {high:g}"
                )
        return value
