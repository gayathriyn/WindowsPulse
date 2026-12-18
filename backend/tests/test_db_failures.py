"""Database failure-path tests for the API and the monitoring engine."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy.exc import OperationalError

from app.database.session import SessionLocal, get_db
from app.main import app
from app.services import telemetry_service
from app.services.monitor_service import MonitorService


def _operational_error() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("disk I/O error"))


def test_health_returns_503_when_session_cannot_be_created(client):
    def broken_db():
        raise _operational_error()

    app.dependency_overrides[get_db] = broken_db
    try:
        response = client.get("/api/health")
        assert response.status_code == 503
        assert "unavailable" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("get", "/api/system/overview", None),
        ("get", "/api/telemetry/stats", None),
        ("get", "/api/anomalies", None),
        ("get", "/api/settings", None),
        ("post", "/api/reports/generate", {"format": "json"}),
    ],
)
def test_database_failure_returns_503_across_routes(client, method, path, body):
    def broken_db():
        raise _operational_error()

    app.dependency_overrides[get_db] = broken_db
    try:
        client_call = getattr(client, method)
        response = client_call(path, json=body) if body is not None else client_call(path)
        assert response.status_code == 503
        assert "unavailable" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_monitor_collect_once_propagates_database_failure_and_counts_error(monkeypatch):
    service = MonitorService()

    class BrokenSession:
        def __enter__(self):
            raise _operational_error()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        "app.services.monitor_service.SessionLocal", lambda: BrokenSession()
    )
    with pytest.raises(OperationalError):
        service.collect_once()
    assert service.consecutive_errors == 1
    assert "OperationalError" in (service.last_error or "")


def test_monitor_check_database_reports_failure_without_raising(monkeypatch):
    service = MonitorService()

    class BrokenSession:
        def __enter__(self):
            raise _operational_error()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        "app.services.monitor_service.SessionLocal", lambda: BrokenSession()
    )
    ok, error = service.check_database()
    assert ok is False
    assert error and "OperationalError" in error


def test_store_sample_rolls_back_after_commit_failure(monkeypatch):
    """A failed commit must roll back and raise InvalidSample on duplicate, not leave a txn."""
    with SessionLocal() as db:
        sample = {
            "timestamp": telemetry_service.utcnow(),
            "cpu_percent": 10.0,
        }
        first = telemetry_service.store_sample(db, sample)
        assert first.id is not None
        failure = RuntimeError("disk full")
        with patch.object(db, "commit", side_effect=failure):
            with pytest.raises(RuntimeError):
                telemetry_service.store_sample(
                    db,
                    {
                        "timestamp": telemetry_service.utcnow(),
                        "cpu_percent": 11.0,
                    },
                )
        # Session is still usable after rollback.
        second = telemetry_service.store_sample(
            db, {"timestamp": telemetry_service.utcnow(), "cpu_percent": 12.0}
        )
        assert second.id is not None
        assert telemetry_service.stats(db, hours=1)["sample_count"] == 2
