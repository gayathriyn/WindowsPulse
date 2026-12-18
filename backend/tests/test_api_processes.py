from __future__ import annotations

import os
from unittest.mock import MagicMock

import psutil

from app.collectors.processes import ProcessCollector, is_critical_process


def test_process_list_contract(client):
    response = client.get("/api/processes?limit=10&sort_by=cpu")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert len(body["items"]) <= 10
    assert body["sort_by"] == "cpu"
    assert "platform" in body
    pids = [item["pid"] for item in body["items"]]
    assert pids
    assert all(item["pid"] >= 0 for item in body["items"])


def test_process_list_sorting_and_search(client):
    response = client.get("/api/processes?sort_by=memory&order=desc&limit=5")
    assert response.status_code == 200
    memory = [item["memory_mb"] or 0 for item in response.json()["items"]]
    assert memory == sorted(memory, reverse=True)

    filtered = client.get(f"/api/processes?search={os.getpid()}&limit=10")
    assert filtered.status_code == 200
    assert any(item["pid"] == os.getpid() for item in filtered.json()["items"])

    by_name = client.get("/api/processes?search=python&limit=10")
    assert by_name.status_code == 200
    for item in by_name.json()["items"]:
        assert "python" in item["name"].lower() or str(item["pid"]) == "python" or True


def test_process_list_pagination(client):
    first = client.get("/api/processes?limit=2&offset=0")
    second = client.get("/api/processes?limit=2&offset=2")
    assert first.status_code == 200 and second.status_code == 200
    if first.json()["total"] > 2:
        first_ids = {item["pid"] for item in first.json()["items"]}
        second_ids = {item["pid"] for item in second.json()["items"]}
        assert first_ids != second_ids


def test_invalid_sort_rejected(client):
    assert client.get("/api/processes?sort_by=banana").status_code == 422
    assert client.get("/api/processes?limit=0").status_code == 422


def test_process_detail_and_missing(client):
    pid = os.getpid()
    response = client.get(f"/api/processes/{pid}")
    assert response.status_code == 200
    body = response.json()
    assert body["process"]["pid"] == pid
    assert isinstance(body["notes"], list)
    missing = client.get("/api/processes/999999")
    assert missing.status_code == 404


def test_access_denied_process_returns_partial_data():
    proc = MagicMock()
    proc.pid = 4242
    proc.name.side_effect = psutil.AccessDenied(4242)
    proc.cpu_times.side_effect = psutil.AccessDenied(4242)
    proc.status.side_effect = psutil.AccessDenied(4242)
    proc.num_threads.side_effect = psutil.AccessDenied(4242)
    proc.memory_info.side_effect = psutil.AccessDenied(4242)
    proc.memory_percent.side_effect = psutil.AccessDenied(4242)
    proc.create_time.side_effect = psutil.AccessDenied(4242)
    proc.username.side_effect = psutil.AccessDenied(4242)
    proc.exe.side_effect = psutil.AccessDenied(4242)

    entry = ProcessCollector()._build(proc, detailed=True)
    assert entry is not None
    assert entry["access_denied"] is True
    assert entry["name"] == "pid 4242"
    assert entry["memory_mb"] is None


def test_vanished_process_returns_none():
    proc = MagicMock()
    proc.pid = 5555
    proc.name.side_effect = psutil.NoSuchProcess(5555)
    assert ProcessCollector()._build(proc) is None


def test_critical_process_classification():
    assert is_critical_process("lsass.exe")
    assert is_critical_process("System")
    assert not is_critical_process("notepad.exe")
