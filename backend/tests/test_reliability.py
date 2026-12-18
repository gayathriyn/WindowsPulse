from __future__ import annotations

import sys

import pytest

from app.collectors.windows_events import explain_event


def test_status_reports_platform_honestly(client):
    response = client.get("/api/reliability/status")
    assert response.status_code == 200
    body = response.json()
    assert body["supported"] is (sys.platform.startswith("win"))
    assert body["stored_events"] == 0
    assert body["message"]


def test_events_empty_state(client):
    response = client.get("/api/reliability/events?limit=10")
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0
    if not sys.platform.startswith("win"):
        assert body["note"]


def test_refresh_on_non_windows_imports_nothing(client):
    if sys.platform.startswith("win"):
        pytest.skip("Kernel-level event log access is verified on Windows only.")
    response = client.post("/api/reliability/refresh")
    assert response.status_code == 200
    body = response.json()
    assert body["imported"] == 0
    assert body["platform"]["event_log"] is False
    assert any("not available" in message or "not Windows" in message for message in body["messages"])


def test_unknown_event_explanation_is_not_fabricated():
    text = explain_event(99999, "SomeProvider")
    assert "99999" in text
    assert "no built-in explanation" in text


def test_known_event_explanations():
    assert "power" in explain_event(41, "Microsoft-Windows-Kernel-Power").lower()
    assert "disk" in explain_event(51, "disk").lower()


def test_event_detail_404(client):
    assert client.get("/api/reliability/events/999999").status_code == 404


def test_event_filters_validate(client):
    assert client.get("/api/reliability/events?severity=banana").status_code == 422
    assert client.get("/api/reliability/events?limit=0").status_code == 422
