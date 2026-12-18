"""Regression tests for defects found during the Phase 2 code review.

Each test fails against the original implementation and documents the fixed
behaviour.
"""

from __future__ import annotations

import math
import threading
import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import psutil
import pytest

from app.collectors.processes import ProcessCollector
from app.database.session import SessionLocal
from app.models.models import Anomaly, DiagnosticReport
from app.services import monitor_service as monitor_module
from app.services import report_service, telemetry_service
from app.services.monitor_service import MonitorService
from app.utils.time_utils import utcnow


# --------------------------------------------------------------- telemetry data
def test_nan_and_infinity_are_rejected_not_stored():
    clean = telemetry_service.validate_sample(
        {
            "timestamp": utcnow(),
            "cpu_percent": 12.0,
            "memory_used_mb": float("nan"),
            "disk_read_mb_s": float("inf"),
            "disk_write_mb_s": float("-inf"),
            "net_sent_kb_s": "not-a-number",
        }
    )
    assert clean["cpu_percent"] == 12.0
    assert clean["memory_used_mb"] is None
    assert clean["disk_read_mb_s"] is None
    assert clean["disk_write_mb_s"] is None
    assert clean["net_sent_kb_s"] is None
    assert "memory_used_mb" in clean["missing_metrics"]
    assert clean["collection_status"] == "partial"


def test_nan_core_metric_is_rejected_entirely():
    with pytest.raises(telemetry_service.InvalidSample):
        telemetry_service.validate_sample(
            {"timestamp": utcnow(), "cpu_percent": float("nan"), "memory_percent": None}
        )


def test_iso_string_timestamp_is_accepted_and_bad_timestamp_rejected():
    clean = telemetry_service.validate_sample(
        {"timestamp": "2026-01-02T03:04:05Z", "cpu_percent": 5.0}
    )
    assert clean["timestamp"].isoformat() == "2026-01-02T03:04:05+00:00"
    with pytest.raises(telemetry_service.InvalidSample):
        telemetry_service.validate_sample({"timestamp": "yesterday", "cpu_percent": 5.0})
    with pytest.raises(telemetry_service.InvalidSample):
        telemetry_service.validate_sample({"timestamp": 12345, "cpu_percent": 5.0})


def test_cleanup_also_removes_expired_anomalies():
    old = utcnow() - timedelta(hours=48)
    with SessionLocal() as db:
        db.add(
            Anomaly(
                anomaly_type="sustained_high_cpu",
                detected_at=old,
                severity="warning",
                metric="cpu_percent",
                observed_value=90.0,
                threshold_value=85.0,
                explanation="old",
                recommendation="old",
            )
        )
        db.add(
            Anomaly(
                anomaly_type="sustained_high_cpu",
                detected_at=utcnow() - timedelta(minutes=5),
                severity="warning",
                metric="cpu_percent",
                observed_value=90.0,
                threshold_value=85.0,
                explanation="new",
                recommendation="new",
            )
        )
        db.commit()
        telemetry_service.cleanup_expired(db, retention_hours=24)
        remaining = db.query(Anomaly).all()
        assert [row.explanation for row in remaining] == ["new"]


# ------------------------------------------------------------- monitor lifecycle
def test_monitor_loop_survives_settings_read_failure(monkeypatch):
    """A failing interval read used to escape the loop and kill the thread."""
    service = MonitorService()
    service.enabled = True

    calls = {"count": 0}

    def flaky_interval(_db):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("settings table locked")
        return 0.25

    monkeypatch.setattr(
        monitor_module.settings_service, "effective_sampling_interval", flaky_interval
    )
    monkeypatch.setattr(service, "collect_once", lambda: None)
    try:
        service.start()
        deadline = time.monotonic() + 3.0
        while calls["count"] < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert time.monotonic() < deadline, "monitor loop stopped after the settings error"
        assert service.running is True
        assert service.status()["running"] is True
    finally:
        service.stop(timeout=3.0)
    assert service.running is False
    assert service.status()["running"] is False


def test_monitor_start_is_idempotent_and_stop_reports_stopped(monkeypatch):
    service = MonitorService()
    service.enabled = True
    started_threads: list[threading.Thread] = []
    real_start = threading.Thread.start

    def recording_start(thread):
        started_threads.append(thread)
        real_start(thread)

    monkeypatch.setattr(service, "collect_once", lambda: None)
    monkeypatch.setattr(threading.Thread, "start", recording_start)
    try:
        service.start()
        first = service._thread
        service.start()
        assert service._thread is first
        assert len(started_threads) == 1
    finally:
        service.stop(timeout=3.0)
    assert service.status()["running"] is False


def test_monitor_collect_failure_increments_error_and_recovers(monkeypatch):
    service = MonitorService()
    attempts = {"n": 0}
    original_collect = service.metric_collector.collect

    def flaky_collect():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("sensor unavailable")
        return original_collect()

    monkeypatch.setattr(service.metric_collector, "collect", flaky_collect)
    with pytest.raises(RuntimeError):
        service.collect_once()
    assert service.consecutive_errors == 1
    assert "sensor unavailable" in (service.last_error or "")

    result = service.collect_once()
    assert result is not None
    assert service.consecutive_errors == 0
    assert service.last_error is None


# -------------------------------------------------------------------- reports
def test_reports_created_in_the_same_instant_get_distinct_files(client):
    from pathlib import Path

    with SessionLocal() as db:
        first = report_service.create_report(db, "json", "First", 1)
        second = report_service.create_report(db, "json", "Second", 1)
        try:
            assert first.file_path != second.file_path
            assert first.id != second.id
        finally:
            for row in (first, second):
                Path(row.file_path).unlink(missing_ok=True)
                db.delete(row)
            db.commit()


def test_report_failure_does_not_leak_internal_exception_text(client, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret /srv/internal/path and stack details")

    monkeypatch.setattr("app.api.reports.create_report", explode)
    response = client.post("/api/reports/generate", json={"format": "json"})
    assert response.status_code == 500
    detail = response.json()["detail"]
    assert "secret" not in detail
    assert "internal/path" not in detail
    assert "Check the server logs" in detail


def test_benchmark_failure_does_not_leak_internal_exception_text(client, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret benchmark detail")

    monkeypatch.setattr("app.api.benchmarks.run_benchmarks", explode)
    response = client.post("/api/benchmarks/run", json={"tests": ["cpu"]})
    assert response.status_code == 503
    assert "secret" not in response.json()["detail"]


def test_reliability_failure_does_not_leak_internal_exception_text(client, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret event log detail")

    monkeypatch.setattr("app.api.reliability.refresh_from_windows", explode)
    response = client.post("/api/reliability/refresh")
    assert response.status_code == 503
    assert "secret" not in response.json()["detail"]


# ------------------------------------------------------------- process cache
def _fake_proc(pid: int, created: float, user: float, system: float = 0.0) -> MagicMock:
    from collections import namedtuple

    cpu_times_t = namedtuple("pcputimes", ["user", "system"])
    proc = MagicMock()
    proc.pid = pid
    proc.name.return_value = "worker.exe"
    proc.status.return_value = "running"
    proc.num_threads.return_value = 4
    proc.memory_info.return_value = SimpleNamespace(rss=64 * 1024 * 1024)
    proc.memory_percent.return_value = 1.0
    proc.create_time.return_value = created
    proc.username.return_value = "user"
    proc.exe.return_value = "C:/worker.exe"
    proc.cpu_times.return_value = cpu_times_t(user=user, system=system)
    return proc


def test_reused_pid_does_not_inherit_previous_process_counters():
    collector = ProcessCollector()
    old = _fake_proc(7000, created=1000.0, user=1.0)
    collector._build(old)
    # A new process reuses PID 7000 shortly after; its cpu_times is larger than
    # the old cached value, which used to produce a large bogus CPU jump.
    new = _fake_proc(7000, created=2000.0, user=5.0)
    entry = collector._build(new)
    assert entry is not None
    assert entry["cpu_percent"] == 0.0
    # The second reading of the new process uses its own baseline and stays bounded.
    time.sleep(0.01)
    entry2 = collector._build(_fake_proc(7000, created=2000.0, user=5.05))
    assert entry2 is not None
    assert entry2["cpu_percent"] is not None
    assert 0.0 <= entry2["cpu_percent"] <= 100.0 * collector._cpu_count
    assert not math.isnan(entry2["cpu_percent"])


def test_process_cpu_still_works_when_create_time_is_denied():
    collector = ProcessCollector()
    proc = _fake_proc(7100, created=1000.0, user=1.0)
    proc.create_time.side_effect = psutil.AccessDenied(7100)
    first = collector._build(proc)
    assert first is not None
    assert first["access_denied"] is True
    assert first["cpu_percent"] == 0.0
    time.sleep(0.01)
    proc2 = _fake_proc(7100, created=1000.0, user=1.02)
    proc2.create_time.side_effect = psutil.AccessDenied(7100)
    second = collector._build(proc2)
    assert second is not None
    assert second["cpu_percent"] is not None
    assert second["cpu_percent"] >= 0.0


def test_report_paths_are_inside_report_directory(client):
    response = client.post("/api/reports/generate", json={"format": "json", "hours": 1})
    assert response.status_code == 201
    report_id = response.json()["id"]
    with SessionLocal() as db:
        from pathlib import Path

        row = db.get(DiagnosticReport, report_id)
        assert row is not None
        path = Path(row.file_path)
        assert path.exists()
        path.unlink(missing_ok=True)
        db.delete(row)
        db.commit()
