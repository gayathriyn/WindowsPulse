from __future__ import annotations

from app.database.session import SessionLocal
from app.services import settings_service


def test_default_settings(client):
    response = client.get("/api/settings")
    assert response.status_code == 200
    body = response.json()
    assert 0.5 <= body["sampling_interval_seconds"] <= 60
    assert body["retention_hours"] >= 1
    for key in ("cpu_high_percent", "memory_high_percent", "network_change_ratio"):
        assert key in body["thresholds"]


def test_update_thresholds_and_restore(client):
    update = client.put(
        "/api/settings",
        json={"thresholds": {"cpu_high_percent": 70.0}, "sampling_interval_seconds": 5},
    )
    assert update.status_code == 200
    body = update.json()
    assert body["thresholds"]["cpu_high_percent"] == 70.0
    assert body["sampling_interval_seconds"] == 5
    assert client.get("/api/settings").json()["thresholds"]["cpu_high_percent"] == 70.0

    restore = client.put(
        "/api/settings",
        json={"thresholds": {"cpu_high_percent": 85.0}, "sampling_interval_seconds": 2},
    )
    assert restore.status_code == 200


def test_unknown_threshold_rejected(client):
    response = client.put("/api/settings", json={"thresholds": {"made_up": 1}})
    assert response.status_code == 422


def test_out_of_range_values_rejected(client):
    assert client.put("/api/settings", json={"sampling_interval_seconds": 0}).status_code == 422
    assert client.put("/api/settings", json={"retention_hours": 0}).status_code == 422
    assert client.put("/api/settings", json={"thresholds": {"cpu_high_percent": -5}}).status_code == 422


def test_effective_interval_clamped():
    with SessionLocal() as db:
        settings_service.update_settings(
            db, type("Payload", (), {"sampling_interval_seconds": None, "retention_hours": None, "thresholds": None})()
        )
        assert settings_service.effective_sampling_interval(db) >= 0.5
