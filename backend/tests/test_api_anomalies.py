from __future__ import annotations

from datetime import timedelta

from app.database.session import SessionLocal
from app.services import telemetry_service
from app.services.anomaly_service import evaluate_and_store, query_anomalies
from app.utils.time_utils import utcnow


def _seed_high_cpu() -> None:
    base = utcnow()
    with SessionLocal() as db:
        for index in range(7):
            telemetry_service.store_sample(
                db,
                {
                    "timestamp": base - timedelta(seconds=(7 - index) * 2),
                    "cpu_percent": 95.0,
                    "memory_percent": 50.0,
                    "memory_available_mb": 4096.0,
                    "disk_percent": 50.0,
                },
            )


def test_evaluate_creates_and_dedupes(client):
    _seed_high_cpu()
    first = client.post("/api/anomalies/evaluate", json={"force": False})
    assert first.status_code == 200
    created = first.json()["new_anomalies"]
    assert created
    assert any(item["anomaly_type"] == "sustained_high_cpu" for item in created)

    second = client.post("/api/anomalies/evaluate", json={"force": False})
    assert second.status_code == 200
    assert second.json()["new_anomalies"] == []

    forced = client.post("/api/anomalies/evaluate", json={"force": True})
    assert forced.status_code == 200
    assert forced.json()["new_anomalies"]


def test_evaluate_without_samples(client):
    response = client.post("/api/anomalies/evaluate")
    assert response.status_code == 200
    assert response.json()["new_anomalies"] == []
    assert "Not enough" in response.json()["message"]


def test_list_and_detail(client):
    _seed_high_cpu()
    client.post("/api/anomalies/evaluate", json={"force": True})
    listing = client.get("/api/anomalies?hours=24")
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] >= 1
    assert "active_thresholds" in body
    anomaly = body["items"][0]
    for key in ("id", "anomaly_type", "severity", "metric", "explanation", "recommendation"):
        assert key in anomaly
    detail = client.get(f"/api/anomalies/{anomaly['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == anomaly["id"]
    assert client.get("/api/anomalies/999999").status_code == 404


def test_filter_by_severity(client):
    _seed_high_cpu()
    client.post("/api/anomalies/evaluate", json={"force": True})
    filtered = client.get("/api/anomalies?severity=critical")
    assert filtered.status_code == 200
    for item in filtered.json()["items"]:
        assert item["severity"] == "critical"


def test_cooldown_blocks_repeat_inside_window():
    _seed_high_cpu()
    with SessionLocal() as db:
        samples = telemetry_service.recent_samples(db, limit=10)
        first = evaluate_and_store(db, samples)
        assert first
        second = evaluate_and_store(db, samples)
        assert second == []
        rows, total = query_anomalies(db, 24, None, None, 50, 0)
        assert total == len(first)
