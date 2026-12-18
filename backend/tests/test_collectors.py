from __future__ import annotations

import os
import sys
import time

import pytest

from app.collectors.metrics import MetricCollector, uptime_info
from app.collectors.processes import ProcessCollector
from app.collectors.system_info import collect_system_info


def test_metric_collector_returns_real_core_values():
    collector = MetricCollector()
    sample = collector.collect()
    assert sample["cpu_percent"] is not None
    assert 0 <= sample["cpu_percent"] <= 100
    assert sample["memory_percent"] is not None
    assert sample["memory_used_mb"] >= 0
    assert sample["uptime_seconds"] > 0
    assert sample["collection_status"] in ("ok", "partial")
    assert isinstance(sample["missing_metrics"], list)


def test_first_rate_sample_is_marked_missing():
    sample = MetricCollector().collect()
    assert sample["collection_status"] == "partial"
    assert any("First sample" in item for item in sample["missing_metrics"])


def test_second_sample_produces_rates_when_counters_exist():
    collector = MetricCollector()
    collector.collect()
    time.sleep(0.25)
    sample = collector.collect()
    if sample["net_sent_kb_s"] is not None:
        assert sample["net_sent_kb_s"] >= 0
        assert sample["net_recv_kb_s"] >= 0
    if sample["disk_read_mb_s"] is not None:
        assert sample["disk_read_mb_s"] >= 0


def test_uptime_info():
    info = uptime_info()
    assert info["uptime_seconds"] > 0
    assert info["boot_time"].tzinfo is not None


def test_system_info_contains_host_details():
    info = collect_system_info()
    assert info["os"]["hostname"]
    assert info["cpu"]["model"]
    assert info["cpu"]["logical_count"] >= 1
    assert isinstance(info["disks"], list) and info["disks"]
    assert info["memory"]["total_gb"] > 0
    assert info["platform"]["platform"]


def test_process_collector_sees_own_process():
    processes = ProcessCollector().list_processes()
    assert processes
    pids = {item["pid"] for item in processes}
    assert os.getpid() in pids
    mine = next(item for item in processes if item["pid"] == os.getpid())
    assert mine["name"]
    assert mine["memory_mb"] and mine["memory_mb"] > 0
    assert mine["started_at"] is not None


def test_process_detail_for_own_process():
    entry, notes = ProcessCollector().get_process(os.getpid())
    assert entry is not None
    assert entry["pid"] == os.getpid()
    assert isinstance(notes, list)


@pytest.mark.windows
@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows Event Log only")
def test_windows_event_log_readable_on_windows():
    from app.collectors.windows_events import collect_windows_events

    result = collect_windows_events(limit_per_log=5)
    assert result["supported"] is True
    for event in result["events"]:
        assert event.event_id >= 0
        assert event.source
        assert event.timestamp.tzinfo is not None
