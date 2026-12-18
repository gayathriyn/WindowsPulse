"""Long-duration monitoring tests.

The simulated soak feeds a controlled metric source through the real
MonitorService, database and anomaly pipeline. It exercises the same code paths
as a multi-hour live run (validation, duplicate protection, anomaly cooldowns,
retention cleanup and counters) in a short, deterministic test. The threaded
soak runs the real background thread with the real psutil collector.
"""

from __future__ import annotations

import time
from datetime import timedelta

from sqlalchemy import func, select

from app.database.session import SessionLocal
from app.models.models import SystemMetric
from app.services import monitor_service as monitor_module
from app.services import telemetry_service
from app.services.monitor_service import MonitorService
from app.utils.time_utils import utcnow


class _SimulatedCollector:
    """Produces one sample every two simulated seconds."""

    def __init__(self, start, cycles: int) -> None:
        self.start = start
        self.cycles = cycles
        self.index = 0

    def collect(self) -> dict:
        timestamp = self.start + timedelta(seconds=2 * self.index)
        self.index += 1
        return {
            "timestamp": timestamp,
            "cpu_percent": 92.0 if self.index > 3 else 20.0,
            "memory_percent": 55.0,
            "memory_used_mb": 8192.0,
            "memory_available_mb": 4096.0,
            "disk_percent": 50.0,
            "disk_read_mb_s": 1.0,
            "disk_write_mb_s": 2.0,
            "net_sent_kb_s": 10.0,
            "net_recv_kb_s": 20.0,
            "disk_total_gb": 500.0,
            "disk_free_gb": 250.0,
            "uptime_seconds": 1000.0 + self.index * 2,
            "collection_status": "ok",
            "missing_metrics": [],
        }


class _NoProcessCollector:
    def list_processes(self) -> list:
        return []

    def get_process(self, pid: int):
        return None, []


def test_simulated_long_run_keeps_data_consistent():
    cycles = 1200  # 2400 simulated seconds (40 minutes) at a 2 second interval
    service = MonitorService()
    start = utcnow() - timedelta(seconds=2 * cycles)
    service.metric_collector = _SimulatedCollector(start, cycles)
    service.process_collector = _NoProcessCollector()

    for _ in range(cycles):
        service.collect_once()

    assert service.consecutive_errors == 0
    assert service.last_error is None
    assert service.samples_collected == cycles

    with SessionLocal() as db:
        stats = telemetry_service.stats(db, hours=1)
        assert stats["sample_count"] == cycles
        assert stats["cpu_max"] == 92.0
        distinct = db.scalar(select(func.count(func.distinct(SystemMetric.timestamp))))
        assert distinct == cycles
        assert telemetry_service.recent_samples(db, limit=1)
        # Retention: keep one hour. The simulated run spans 40 minutes ending now,
        # so nothing is older than one hour yet.
        assert telemetry_service.cleanup_expired(db, retention_hours=1) == 0
        assert telemetry_service.stats(db, hours=24)["sample_count"] == cycles


def test_simulated_long_run_respects_anomaly_cooldown():
    cycles = 1200
    service = MonitorService()
    start = utcnow() - timedelta(seconds=2 * cycles)
    service.metric_collector = _SimulatedCollector(start, cycles)
    service.process_collector = _NoProcessCollector()

    for _ in range(cycles):
        service.collect_once()

    from app.models.models import Anomaly

    with SessionLocal() as db:
        count = db.scalar(
            select(func.count(Anomaly.id)).where(Anomaly.anomaly_type == "sustained_high_cpu")
        )
        # 40 minutes with a 10 minute cooldown gives at most five findings.
        assert count is not None and 2 <= count <= 6


def test_real_monitor_thread_stays_stable_and_stops_cleanly(monkeypatch):
    service = MonitorService()
    service.enabled = True
    monkeypatch.setattr(
        monitor_module.settings_service,
        "effective_sampling_interval",
        lambda _db: 0.25,
    )
    try:
        service.start()
        deadline = time.monotonic() + 5.0
        while service.samples_collected < 4 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert service.samples_collected >= 4, service.status()
        assert service.consecutive_errors == 0
        assert service.last_error is None
        assert service.status()["running"] is True
        assert service.status()["last_sample_at"] is not None
    finally:
        service.stop(timeout=3.0)
    assert service.status()["running"] is False
    assert service._thread is None
    with SessionLocal() as db:
        stats = telemetry_service.stats(db, hours=1)
        assert stats["sample_count"] >= 4
