from __future__ import annotations

from datetime import timedelta

from app.analyzers.anomaly_rules import DEFAULT_THRESHOLDS, detect_anomalies
from app.utils.time_utils import utcnow


def make_samples(count: int = 6, **overrides) -> list[dict]:
    now = utcnow()
    rows = []
    for index in range(count):
        row = {
            "timestamp": now - timedelta(seconds=(count - index) * 2),
            "cpu_percent": 20.0,
            "memory_percent": 40.0,
            "memory_available_mb": 8192.0,
            "disk_percent": 40.0,
            "disk_free_gb": 300.0,
            "net_sent_kb_s": 5.0,
            "net_recv_kb_s": 5.0,
            "disk_read_mb_s": 0.1,
            "disk_write_mb_s": 0.1,
        }
        row.update(overrides)
        rows.append(row)
    return rows


def types(found) -> set[str]:
    return {item.anomaly_type for item in found}


def test_normal_samples_produce_no_anomalies():
    assert detect_anomalies(make_samples(10)) == []


def test_rule_requires_enough_samples():
    assert detect_anomalies(make_samples(3, cpu_percent=98.0)) == []


def test_sustained_high_cpu():
    found = detect_anomalies(make_samples(6, cpu_percent=90.0))
    assert "sustained_high_cpu" in types(found)
    anomaly = next(item for item in found if item.anomaly_type == "sustained_high_cpu")
    assert anomaly.metric == "cpu_percent"
    assert anomaly.observed_value == 90.0
    assert anomaly.severity in ("warning", "critical")
    assert anomaly.recommendation
    assert "90.0%" in anomaly.explanation


def test_cpu_spike_needs_jump_over_baseline():
    rows = make_samples(6, cpu_percent=10.0)
    rows[-1]["cpu_percent"] = 90.0
    found = detect_anomalies(rows)
    assert "cpu_spike" in types(found)
    assert "sustained_high_cpu" not in types(found)


def test_unusual_memory_consumption():
    found = detect_anomalies(make_samples(6, memory_percent=93.0))
    assert "unusual_memory_consumption" in types(found)
    severity = next(a.severity for a in found if a.anomaly_type == "unusual_memory_consumption")
    assert severity == "warning"


def test_low_available_memory_is_critical_below_half_threshold():
    found = detect_anomalies(make_samples(2, memory_available_mb=300.0))
    anomaly = next(a for a in found if a.anomaly_type == "low_available_memory")
    assert anomaly.severity == "critical"
    assert anomaly.observed_value == 300.0


def test_low_disk_space():
    found = detect_anomalies(make_samples(2, disk_percent=96.0, disk_free_gb=4.0))
    anomaly = next(a for a in found if a.anomaly_type == "low_disk_space")
    assert anomaly.severity == "critical"


def test_sudden_network_change():
    rows = make_samples(6, net_sent_kb_s=5.0, net_recv_kb_s=5.0)
    rows[-1]["net_sent_kb_s"] = 5000.0
    found = detect_anomalies(rows, now=rows[-1]["timestamp"])
    assert "network_activity_change" in types(found)


def test_small_network_fluctuation_does_not_fire():
    rows = make_samples(6, net_sent_kb_s=10.0, net_recv_kb_s=10.0)
    rows[-1]["net_sent_kb_s"] = 15.0
    assert "network_activity_change" not in types(detect_anomalies(rows))


def test_custom_thresholds_change_detection():
    thresholds = dict(DEFAULT_THRESHOLDS)
    thresholds["cpu_spike_delta"] = 5.0
    rows = make_samples(6, cpu_percent=10.0)
    rows[-1]["cpu_percent"] = 70.0
    assert "cpu_spike" in types(detect_anomalies(rows, thresholds))


def test_disk_activity_spike_is_informational():
    rows = make_samples(6, disk_read_mb_s=2.0, disk_write_mb_s=2.0)
    rows[-1]["disk_read_mb_s"] = 200.0
    found = detect_anomalies(rows)
    anomaly = next(a for a in found if a.anomaly_type == "disk_activity_spike")
    assert anomaly.severity == "info"


def test_missing_values_are_ignored():
    rows = make_samples(6)
    for row in rows:
        row["cpu_percent"] = None
        row["memory_percent"] = None
        row["disk_percent"] = None
        row["memory_available_mb"] = None
    assert detect_anomalies(rows) == []
