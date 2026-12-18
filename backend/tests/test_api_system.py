from __future__ import annotations

from datetime import timedelta

from app.database.session import SessionLocal
from app.services import telemetry_service
from app.utils.time_utils import utcnow


def _sample(minutes_ago: int = 0, **overrides):
    payload = {
        "timestamp": utcnow() - timedelta(minutes=minutes_ago),
        "cpu_percent": 25.0,
        "memory_percent": 45.0,
        "memory_used_mb": 4096.0,
        "memory_available_mb": 8192.0,
        "disk_percent": 55.0,
        "disk_read_mb_s": 1.5,
        "disk_write_mb_s": 2.0,
        "net_sent_kb_s": 10.0,
        "net_recv_kb_s": 20.0,
        "disk_total_gb": 500.0,
        "disk_free_gb": 225.0,
        "uptime_seconds": 3600.0,
        "collection_status": "ok",
        "missing_metrics": [],
    }
    payload.update(overrides)
    return payload


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "WindowsPulse"
    assert body["status"] in ("ok", "degraded")
    assert body["database"]["status"] == "ok"
    assert "monitor" in body
    assert body["platform"]["windows_features"] == (body["platform"]["platform"] == "windows")


def test_system_info_contract(client):
    response = client.get("/api/system/info")
    assert response.status_code == 200
    body = response.json()
    for key in ("os", "cpu", "memory", "disks", "network", "platform", "collected_at"):
        assert key in body
    assert body["os"]["hostname"]
    assert isinstance(body["disks"], list)


def test_current_metrics_live(client):
    response = client.get("/api/system/metrics")
    assert response.status_code == 200
    body = response.json()
    sample = body["sample"]
    assert body["source"] in ("live", "last_stored")
    assert sample["cpu_percent"] is None or 0 <= sample["cpu_percent"] <= 100
    assert sample["memory_percent"] is None or 0 <= sample["memory_percent"] <= 100
    assert isinstance(sample["missing_metrics"], list)


def test_uptime(client):
    response = client.get("/api/system/uptime")
    assert response.status_code == 200
    body = response.json()
    assert body["uptime_seconds"] >= 0
    assert body["boot_time"]


def test_metrics_history_returns_stored_samples(client):
    with SessionLocal() as db:
        telemetry_service.store_sample(db, _sample(minutes_ago=2, cpu_percent=11.0))
        telemetry_service.store_sample(db, _sample(minutes_ago=1, cpu_percent=22.0))
    response = client.get("/api/system/metrics/history?hours=1&limit=100")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 2
    cpus = [item["cpu_percent"] for item in body["items"]]
    assert cpus == sorted(cpus)


def test_metrics_history_validation(client):
    assert client.get("/api/system/metrics/history?hours=0").status_code == 422
    assert client.get("/api/system/metrics/history?limit=99999").status_code == 422


def test_overview_payload(client):
    with SessionLocal() as db:
        telemetry_service.store_sample(db, _sample(minutes_ago=1))
    response = client.get("/api/system/overview")
    assert response.status_code == 200
    body = response.json()
    for key in (
        "sample", "history", "top_cpu", "top_memory", "anomalies",
        "reliability_events", "monitor", "platform", "process_count",
    ):
        assert key in body
    assert len(body["top_cpu"]) <= 5
    assert len(body["top_memory"]) <= 5
    assert body["process_count"] >= 1


def test_unknown_route_404(client):
    assert client.get("/api/does-not-exist").status_code == 404
