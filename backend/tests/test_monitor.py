from __future__ import annotations

from app.database.session import SessionLocal
from app.services import telemetry_service
from app.services.monitor_service import MonitorService, monitor_service


def test_monitor_is_disabled_in_tests():
    assert monitor_service.enabled is False
    monitor_service.start()
    assert monitor_service.running is False
    assert monitor_service.status()["running"] is False


def test_collect_once_stores_a_sample():
    service = MonitorService()
    result = service.collect_once()
    assert service.samples_collected == 1
    assert service.last_error is None
    assert result is not None
    assert result["collection_status"] in ("ok", "partial")
    with SessionLocal() as db:
        assert telemetry_service.stats(db, hours=1)["sample_count"] >= 1
        stored = telemetry_service.latest_sample(db)
        assert stored is not None
        assert stored.timestamp.tzinfo is not None


def test_database_check():
    service = MonitorService()
    ok, error = service.check_database()
    assert ok is True
    assert error is None
