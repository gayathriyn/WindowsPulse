"""Boundary-value and negative tests across API, schemas and anomaly rules."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.analyzers.anomaly_rules import detect_anomalies
from app.database.session import SessionLocal
from app.services import telemetry_service
from app.utils.time_utils import utcnow
from tests.test_api_system import _sample


def _series(count: int, **values):
    base = utcnow() - timedelta(seconds=count * 2)
    return [
        {"timestamp": base + timedelta(seconds=index * 2), **values}
        for index in range(count)
    ]


# ------------------------------------------------------------- telemetry bounds
@pytest.mark.parametrize("value,accepted", [(0.0, True), (100.0, True), (100.01, False), (-0.01, False)])
def test_percent_boundaries(value, accepted):
    clean = telemetry_service.validate_sample(
        {"timestamp": utcnow(), "cpu_percent": value, "memory_percent": 10.0, "disk_percent": 10.0}
    )
    if accepted:
        assert clean["cpu_percent"] == value
    else:
        assert clean["cpu_percent"] is None
        assert clean["collection_status"] == "partial"


def test_zero_non_negative_values_are_valid_but_negative_are_dropped():
    clean = telemetry_service.validate_sample(
        {
            "timestamp": utcnow(),
            "cpu_percent": 1.0,
            "memory_available_mb": 0.0,
            "disk_free_gb": 0.0,
            "net_sent_kb_s": -0.1,
            "uptime_seconds": 0.0,
        }
    )
    assert clean["memory_available_mb"] == 0.0
    assert clean["disk_free_gb"] == 0.0
    assert clean["net_sent_kb_s"] is None
    assert clean["uptime_seconds"] == 0.0
    assert "net_sent_kb_s" in clean["missing_metrics"]


def test_boolean_values_are_not_treated_as_numbers():
    clean = telemetry_service.validate_sample(
        {"timestamp": utcnow(), "cpu_percent": True, "memory_percent": 10.0}
    )
    assert clean["cpu_percent"] is None


# ------------------------------------------------------------------ API limits
@pytest.mark.parametrize(
    "path,expected",
    [
        ("/api/processes?limit=1&offset=0", 200),
        ("/api/processes?limit=500&offset=0", 200),
        ("/api/processes?limit=501", 422),
        ("/api/processes?limit=-1", 422),
        ("/api/processes?offset=-1", 422),
        ("/api/processes/abc", 422),
        ("/api/processes/-1", 422),
        ("/api/telemetry/history?hours=1&limit=10", 200),
        ("/api/telemetry/history?hours=720&limit=2000", 200),
        ("/api/telemetry/history?hours=721", 422),
        ("/api/telemetry/history?hours=1&limit=9", 422),
        ("/api/telemetry/history?hours=1&limit=2001", 422),
        ("/api/telemetry/stats?hours=0", 422),
        ("/api/telemetry/stats?hours=721", 422),
        ("/api/anomalies?hours=720&limit=500", 200),
        ("/api/anomalies?hours=721", 422),
        ("/api/anomalies?limit=501", 422),
        ("/api/anomalies?severity=banana", 422),
        ("/api/reliability/events?limit=500", 200),
        ("/api/reliability/events?limit=501", 422),
        ("/api/reports?limit=200", 200),
        ("/api/reports?limit=201", 422),
        ("/api/benchmarks?limit=200", 200),
        ("/api/benchmarks?limit=201", 422),
        ("/api/system/metrics/history?hours=720&limit=2000", 200),
        ("/api/system/metrics/history?limit=2001", 422),
        ("/api/system/overview?history_minutes=0", 422),
        ("/api/system/overview?history_minutes=121", 422),
    ],
)
def test_query_parameter_boundaries(client, path, expected):
    assert client.get(path).status_code == expected


def test_process_offset_past_end_returns_empty_page_with_total(client):
    response = client.get("/api/processes?limit=10&offset=1000000")
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] >= 1


def test_negative_and_invalid_json_values_are_rejected(client):
    assert client.post("/api/anomalies/evaluate", json={"force": "maybe"}).status_code == 422
    assert client.post("/api/reports/generate", json={"format": "pdf", "hours": -1}).status_code == 422
    assert client.post("/api/reports/generate", json={"format": "pdf", "title": "x" * 201}).status_code == 422
    assert client.post(
        "/api/benchmarks/run", json={"tests": ["cpu"], "scale": 6}
    ).status_code == 422
    assert client.post(
        "/api/benchmarks/run", json={"tests": ["cpu"], "label": "x" * 121}
    ).status_code == 422


# -------------------------------------------------------- settings thresholds
@pytest.mark.parametrize(
    "thresholds",
    [
        {"crowded": 1},  # unknown key
        {"cpu_high_percent": 100.01},
        {"cpu_high_percent": -0.01},
        {"cpu_spike_delta": 100.01},
        {"memory_high_percent": 101},
        {"cpu_sustained_samples": 0},
        {"cpu_sustained_samples": 1001},
        {"low_disk_percent": 100.01},
        {"low_memory_mb": 0},
        {"low_memory_mb": -5},
        {"network_change_ratio": 0.5},
        {"anomaly_cooldown_minutes": -1},
    ],
)
def test_invalid_threshold_values_are_rejected(client, thresholds):
    response = client.put("/api/settings", json={"thresholds": thresholds})
    assert response.status_code == 422, thresholds


def test_non_finite_threshold_is_rejected(client):
    response = client.put(
        "/api/settings",
        content='{"thresholds": {"cpu_high_percent": NaN}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_boundary_thresholds_are_accepted_and_restored(client):
    original = client.get("/api/settings").json()["thresholds"]
    try:
        response = client.put(
            "/api/settings",
            json={
                "thresholds": {
                    "cpu_high_percent": 100,
                    "memory_high_percent": 0,
                    "low_disk_percent": 100,
                    "cpu_sustained_samples": 1,
                }
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["thresholds"]["cpu_high_percent"] == 100
        assert body["thresholds"]["memory_high_percent"] == 0
    finally:
        restore = client.put("/api/settings", json={"thresholds": original})
        assert restore.status_code == 200


def test_invalid_telemetry_settings_are_rejected(client):
    assert client.put("/api/settings", json={"sampling_interval_seconds": 0.49}).status_code == 422
    assert client.put("/api/settings", json={"sampling_interval_seconds": 60.01}).status_code == 422
    assert client.put("/api/settings", json={"retention_hours": 0}).status_code == 422
    assert client.put("/api/settings", json={"retention_hours": 8761}).status_code == 422
    assert client.put("/api/settings", json={"sampling_interval_seconds": 0.5}).status_code == 200
    assert client.put("/api/settings", json={"sampling_interval_seconds": 2}).status_code == 200


# --------------------------------------------------------------- anomaly bounds
def test_sustained_cpu_fires_exactly_at_threshold():
    at = detect_anomalies(_series(5, cpu_percent=85.0))
    below = detect_anomalies(_series(5, cpu_percent=84.99))
    assert any(item.anomaly_type == "sustained_high_cpu" for item in at)
    assert not any(item.anomaly_type == "sustained_high_cpu" for item in below)


def test_sustained_cpu_needs_exactly_five_samples_by_default():
    assert not detect_anomalies(_series(4, cpu_percent=99.0))
    assert any(
        item.anomaly_type == "sustained_high_cpu"
        for item in detect_anomalies(_series(5, cpu_percent=99.0))
    )


def test_cpu_spike_delta_boundary():
    rows = _series(6, cpu_percent=20.0)
    rows[-1]["cpu_percent"] = 60.0  # exactly 40 points and at the 60% floor
    assert any(item.anomaly_type == "cpu_spike" for item in detect_anomalies(rows))
    rows[-1]["cpu_percent"] = 59.99
    assert not any(item.anomaly_type == "cpu_spike" for item in detect_anomalies(rows))
    rows = _series(6, cpu_percent=10.0)
    rows[-1]["cpu_percent"] = 59.99  # big delta but below the 60% floor
    assert not any(item.anomaly_type == "cpu_spike" for item in detect_anomalies(rows))


def test_low_memory_boundary_and_severity():
    below = {"timestamp": utcnow(), "cpu_percent": 5.0, "memory_available_mb": 1023.99}
    equal = {"timestamp": utcnow(), "cpu_percent": 5.0, "memory_available_mb": 1024.0}
    critical = {"timestamp": utcnow(), "cpu_percent": 5.0, "memory_available_mb": 511.99}
    assert any(i.anomaly_type == "low_available_memory" and i.severity == "warning"
               for i in detect_anomalies([below]))
    assert not any(i.anomaly_type == "low_available_memory" for i in detect_anomalies([equal]))
    assert any(i.anomaly_type == "low_available_memory" and i.severity == "critical"
               for i in detect_anomalies([critical]))


def test_low_disk_boundary():
    fire = {"timestamp": utcnow(), "cpu_percent": 5.0, "disk_percent": 90.0, "disk_free_gb": 10.0}
    ok = {"timestamp": utcnow(), "cpu_percent": 5.0, "disk_percent": 89.99, "disk_free_gb": 11.0}
    critical = {"timestamp": utcnow(), "cpu_percent": 5.0, "disk_percent": 95.0, "disk_free_gb": 5.0}
    found = detect_anomalies([fire])
    assert any(i.anomaly_type == "low_disk_space" and i.severity == "warning" for i in found)
    assert not any(i.anomaly_type == "low_disk_space" for i in detect_anomalies([ok]))
    assert any(i.anomaly_type == "low_disk_space" and i.severity == "critical"
               for i in detect_anomalies([critical]))


def test_invalid_custom_thresholds_are_ignored_or_clamped():
    # NaN and non-numeric values must not crash detection or silently disable default rules.
    found = detect_anomalies(
        _series(5, cpu_percent=99.0),
        thresholds={"cpu_high_percent": float("nan"), "cpu_sustained_samples": "bad"},
    )
    assert any(item.anomaly_type == "sustained_high_cpu" for item in found)
    clamped = detect_anomalies(
        _series(2, memory_available_mb=2000.0),
        thresholds={"low_disk_percent": 1000, "low_memory_mb": float("inf")},
    )
    assert not any(item.anomaly_type == "low_available_memory" for item in clamped)


def test_store_sample_accepts_minimal_boundary_sample():
    with SessionLocal() as db:
        row = telemetry_service.store_sample(
            db, {"timestamp": utcnow(), "cpu_percent": 0.0, "memory_percent": 0.0, "disk_percent": 100.0}
        )
        assert row.id is not None
        assert row.cpu_percent == 0.0
        assert row.disk_percent == 100.0


def test_sample_with_single_valid_metric_is_accepted():
    clean = telemetry_service.validate_sample(
        {"timestamp": utcnow(), "cpu_percent": None, "memory_percent": None, "disk_percent": 50.0}
    )
    assert clean["disk_percent"] == 50.0


def test_sample_with_no_metrics_rejected():
    with pytest.raises(telemetry_service.InvalidSample):
        telemetry_service.store_sample(SessionLocal(), {"timestamp": utcnow()})
    assert _sample()["cpu_percent"] == 25.0
