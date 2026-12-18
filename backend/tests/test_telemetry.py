from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.exc import OperationalError

from app.database.session import SessionLocal, get_db
from app.main import app
from app.services import telemetry_service
from app.utils.time_utils import utcnow
from tests.test_api_system import _sample


def test_validate_rejects_all_missing():
    with pytest.raises(telemetry_service.InvalidSample):
        telemetry_service.validate_sample(
            {"timestamp": utcnow(), "cpu_percent": None, "memory_percent": None, "disk_percent": None}
        )


def test_validate_drops_out_of_range_values():
    clean = telemetry_service.validate_sample(
        {"timestamp": utcnow(), "cpu_percent": 250, "memory_percent": 40, "disk_percent": -3}
    )
    assert clean["cpu_percent"] is None
    assert clean["disk_percent"] is None
    assert clean["memory_percent"] == 40
    assert clean["collection_status"] == "partial"
    assert "cpu_percent" in clean["missing_metrics"]


def test_store_and_reject_duplicate_timestamp():
    sample = _sample()
    with SessionLocal() as db:
        row = telemetry_service.store_sample(db, sample)
        assert row.id is not None
        with pytest.raises(telemetry_service.InvalidSample):
            telemetry_service.store_sample(db, sample)
        count = telemetry_service.stats(db, hours=1)["sample_count"]
        assert count == 1


def test_history_query_and_stats():
    base = utcnow()
    with SessionLocal() as db:
        for index, cpu in enumerate((10.0, 20.0, 30.0)):
            telemetry_service.store_sample(
                db,
                _sample(cpu_percent=cpu, timestamp=base - timedelta(minutes=10 - index)),
            )
        rows, total = telemetry_service.query_history(
            db, base - timedelta(hours=1), base + timedelta(minutes=1), limit=10, offset=0
        )
        assert total == 3
        assert [row.cpu_percent for row in rows] == [10.0, 20.0, 30.0]
        stats = telemetry_service.stats(db, hours=1)
        assert stats["sample_count"] == 3
        assert stats["cpu_max"] == 30.0
        assert stats["cpu_avg"] == 20.0


def test_downsampling_is_bounded():
    base = utcnow()
    with SessionLocal() as db:
        for index in range(60):
            telemetry_service.store_sample(
                db,
                _sample(timestamp=base - timedelta(seconds=(60 - index) * 2), cpu_percent=index % 100),
            )
        rows = telemetry_service.query_downsampled(
            db, base - timedelta(hours=1), base + timedelta(minutes=1), target=20
        )
        assert 0 < len(rows) <= 20


def test_cleanup_removes_expired_rows_only():
    now = utcnow()
    with SessionLocal() as db:
        telemetry_service.store_sample(db, _sample(timestamp=now - timedelta(hours=48)))
        telemetry_service.store_sample(db, _sample(timestamp=now - timedelta(minutes=5), cpu_percent=12.0))
        removed = telemetry_service.cleanup_expired(db, retention_hours=24)
        assert removed == 1
        remaining, _ = telemetry_service.query_history(
            db, now - timedelta(hours=72), now + timedelta(minutes=1), limit=10, offset=0
        )
        assert len(remaining) == 1


def test_database_failure_returns_503(client):
    def broken_db():
        raise OperationalError("SELECT 1", {}, Exception("disk I/O error"))

    app.dependency_overrides[get_db] = broken_db
    try:
        response = client.get("/api/telemetry/history")
        assert response.status_code == 503
        assert "unavailable" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()
