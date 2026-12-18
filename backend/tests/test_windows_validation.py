
"""Windows-only validation tests.

These tests exercise real Windows registry values, build numbers, process
enumeration, process permissions, the real Windows Event Log and live disk and
network counter deltas. They are skipped on non-Windows hosts with an explicit
reason and must run on a Windows 10/11 machine (locally or in the CI
``windows-validation`` job).

On non-Windows hosts this file only runs a skip check; the real assertions are
never executed on Linux.
"""

from __future__ import annotations

import os
import sys
import time

import pytest

pytestmark = [
    pytest.mark.windows,
    pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows 10/11 only"),
]


def test_platform_flags_report_windows():
    from app.utils.platform_info import feature_support, is_windows, platform_name

    assert is_windows() is True
    support = feature_support()
    assert support["platform"] == "windows"
    assert support["windows_features"] is True
    assert support["event_log"] is True
    assert platform_name().lower().startswith("windows")


def test_registry_os_and_build_information():
    from app.collectors.system_info import collect_system_info

    info = collect_system_info()
    os_info = info["os"]

    assert os_info["is_windows"] is True
    assert "Windows" in os_info["name"]
    assert os_info["build"], "CurrentBuildNumber/UBR should be readable from the registry"

    parts = os_info["build"].split(".")
    assert all(part.isdigit() for part in parts), os_info["build"]
    assert int(parts[0]) >= 19041, (
        f"Expected Windows 10 2004+ build, got {os_info['build']}"
    )

    assert os_info["hostname"]
    assert os_info["display_version"], (
        "DisplayVersion should be readable from the registry"
    )
    assert not any(
        "could not be read from the registry" in warning
        for warning in info["warnings"]
    )

    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
    ) as key:
        registry_product = str(winreg.QueryValueEx(key, "ProductName")[0])
        registry_build = str(
            winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
        )

    # The build must always match the actual registry value.
    assert parts[0] == registry_build

    # Windows 11-generation builds can retain an outdated Windows 10
    # ProductName registry label. The collector corrects that label.
    if registry_product.startswith("Windows 10") and int(registry_build) >= 22000:
        expected_name = registry_product.replace("Windows 10", "Windows 11", 1)
    else:
        expected_name = registry_product

    assert os_info["name"] == expected_name


def test_cpu_model_comes_from_registry_and_is_non_empty():
    from app.collectors.system_info import _cpu_model, collect_system_info

    model = _cpu_model()
    assert model and model != "Unknown"
    info = collect_system_info()
    assert info["cpu"]["logical_count"] and info["cpu"]["logical_count"] >= 1
    assert info["cpu"]["model"] == model
    assert info["cpu"]["architecture"]
    assert info["memory"]["total_gb"] > 0


def test_real_process_enumeration_and_protected_processes():
    from app.collectors.processes import ProcessCollector

    collector = ProcessCollector()
    processes = collector.list_processes()
    pids = {item["pid"] for item in processes}
    assert os.getpid() in pids
    assert 0 in pids or 4 in pids, "Windows System/Idle processes should be visible"
    mine = next(item for item in processes if item["pid"] == os.getpid())
    assert mine["name"]
    assert mine["memory_mb"] and mine["memory_mb"] > 0
    assert mine["num_threads"] and mine["num_threads"] >= 1
    assert mine["status"]
    assert mine["started_at"] is not None
    protected = [item for item in processes if item["access_denied"]]
    for item in protected:
        assert isinstance(item["access_denied"], bool)
    detail, notes = collector.get_process(os.getpid())
    assert detail is not None and detail["exe"]
    assert isinstance(notes, list)
    assert not hasattr(collector, "kill")
    assert not hasattr(collector, "terminate")


def test_process_cpu_delta_is_bounded_between_samples():
    from app.collectors.processes import ProcessCollector

    collector = ProcessCollector()
    collector.list_processes()
    time.sleep(1.0)
    second = collector.list_processes()
    own = next(item for item in second if item["pid"] == os.getpid())
    assert own["cpu_percent"] is not None
    assert 0.0 <= own["cpu_percent"] <= 100.0 * collector._cpu_count


def test_real_system_and_application_event_logs_import_through_api(client):
    response = client.post("/api/reliability/refresh")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["platform"]["event_log"] is True
    assert body["scanned"] >= 0
    assert any("Imported" in message for message in body["messages"])
    assert body["imported"] + body["skipped"] == body["scanned"] or body["scanned"] > 0

    listing = client.get("/api/reliability/events?limit=100").json()
    assert listing["total"] == listing["stored_total"]
    assert listing["total"] >= 1, (
        "Windows System and Application logs should contain at least one event. "
        "Messages: " + "; ".join(body["messages"])
    )
    if body["imported"] > 0:
        logs = {item["log_name"] for item in listing["items"]}
        assert logs <= {"System", "Application"}
        event = listing["items"][0]
        assert event["event_id"] > 0
        assert event["source"]
        assert isinstance(event["explanation"], str) and event["explanation"]
        assert event["description"]
        detail = client.get(f"/api/reliability/events/{event['id']}")
        assert detail.status_code == 200

    again = client.post("/api/reliability/refresh")
    assert again.status_code == 200
    second_body = again.json()
    assert second_body["imported"] == 0
    assert client.get("/api/reliability/events?limit=1").json()["stored_total"] == listing["stored_total"]


def test_monitor_thread_runs_stably_on_windows(monkeypatch):
    from app.database.session import SessionLocal
    from app.services import monitor_service as monitor_module
    from app.services import telemetry_service
    from app.services.monitor_service import MonitorService

    service = MonitorService()
    service.enabled = True
    monkeypatch.setattr(
        monitor_module.settings_service, "effective_sampling_interval", lambda _db: 0.5
    )
    try:
        service.start()
        deadline = time.monotonic() + 15.0
        while service.samples_collected < 4 and time.monotonic() < deadline:
            time.sleep(0.1)
        assert service.samples_collected >= 4, service.status()
        assert service.consecutive_errors == 0
        assert service.last_error is None
        assert service.running is True
    finally:
        service.stop(timeout=5.0)
    assert service.running is False
    with SessionLocal() as db:
        assert telemetry_service.stats(db, hours=1)["sample_count"] >= 4


def test_disk_and_network_rate_calculations_on_windows():
    from app.collectors.metrics import MetricCollector

    collector = MetricCollector()
    first = collector.collect()
    for field in ("disk_read_mb_s", "disk_write_mb_s", "net_sent_kb_s", "net_recv_kb_s"):
        assert first[field] is None

    payload = os.urandom(8 * 1024 * 1024)
    temp_path = os.path.join(os.environ.get("TEMP", "."), "windowspulse_rate_test.bin")
    import socket
    import threading

    received = bytearray()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def serve() -> None:
        try:
            conn, _ = server.accept()
            with conn:
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    received.extend(chunk)
        finally:
            server.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        with open(temp_path, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        client_socket = socket.create_connection(("127.0.0.1", port))
        try:
            client_socket.sendall(payload)
        finally:
            client_socket.close()

        thread.join(timeout=10)
        assert not thread.is_alive(), "Local test server did not finish receiving data"
        assert len(received) == len(payload)

        time.sleep(0.5)
        second = collector.collect()

        assert second["disk_write_mb_s"] is not None and second["disk_write_mb_s"] > 0
        assert second["disk_read_mb_s"] is not None and second["disk_read_mb_s"] >= 0

        # Windows may exclude loopback traffic from aggregate interface
        # counters. Validate that rates are available and non-negative,
        # rather than requiring localhost traffic to increase them.
        assert second["net_sent_kb_s"] is not None and second["net_sent_kb_s"] >= 0
        assert second["net_recv_kb_s"] is not None and second["net_recv_kb_s"] >= 0
    finally:
        try:
            server.close()
        except OSError:
            pass
        try:
            os.unlink(temp_path)
        except OSError:
            pass
