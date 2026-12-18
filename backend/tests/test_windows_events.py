
"""Unit tests for the Windows Event Log adapter logic.

These tests run on every platform with a mocked ``win32evtlog`` module. They
verify XML parsing, level mapping, message fallback, error handling and handle
cleanup. They do NOT prove that a real Windows Event Log call works; that is
covered by ``test_windows_validation.py`` on a Windows runner.
"""

from __future__ import annotations

import sys
import types
from datetime import datetime, timezone

import pytest

from app.collectors import windows_events
from app.collectors.windows_events import (
    EventRecord,
    _parse_xml,
    collect_windows_events,
    explain_event,
)
from app.database.session import SessionLocal
from app.models.models import ReliabilityEvent
from app.services.reliability_service import refresh_from_windows

EVENT_XML = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
  <System>
    <Provider Name="Microsoft-Windows-Kernel-Power" Guid="{331c3b3a-2005-44c2-ac5e-77220c37d6b4}"/>
    <EventID>41</EventID>
    <Version>6</Version>
    <Level>1</Level>
    <Task>63</Task>
    <TimeCreated SystemTime="2026-01-15T10:20:30.1234567Z"/>
    <EventRecordID>123456</EventRecordID>
    <Correlation/>
    <Execution ProcessID="4" ThreadID="8"/>
    <Channel>System</Channel>
    <Computer>TEST-PC</Computer>
  </System>
  <EventData>
    <Data Name="BugcheckCode">0</Data>
    <Data Name="PowerButtonTimestamp">0</Data>
  </EventData>
</Event>"""


def test_parse_standard_event_xml():
    record = _parse_xml(EVENT_XML, "System")

    assert record is not None
    assert record.log_name == "System"
    assert record.event_id == 41
    assert record.record_number == 123456
    assert record.source == "Microsoft-Windows-Kernel-Power"
    assert record.severity == "critical"
    assert record.timestamp.tzinfo is not None
    assert record.timestamp.year == 2026
    assert record.timestamp.month == 1
    assert record.timestamp.day == 15
    # EventData fallback is used when RenderingInfo/Message is absent.
    assert "BugcheckCode" not in record.description
    assert "0 | 0" in record.description


def test_event_data_date_is_preserved_separately_from_event_timestamp():
    xml = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
      <System>
        <Provider Name="Microsoft-Windows-Security-SPP"/>
        <EventID>16384</EventID>
        <Level>4</Level>
        <TimeCreated SystemTime="2026-12-18T05:23:25.0137960Z"/>
        <EventRecordID>130392</EventRecordID>
      </System>
      <EventData>
        <Data>2126-11-24T05:23:24Z</Data>
        <Data>RulesEngine</Data>
      </EventData>
    </Event>"""

    record = _parse_xml(xml, "Application")

    assert record is not None
    assert record.event_id == 16384
    assert record.timestamp.year == 2026
    assert record.timestamp.month == 12
    assert record.timestamp.day == 18
    assert record.description == "2126-11-24T05:23:24Z | RulesEngine"


def test_parse_rendered_message_preferred():
    xml = EVENT_XML.replace(
        "</Event>",
        "<RenderingInfo><Message>The system has rebooted.</Message></RenderingInfo></Event>",
    )

    record = _parse_xml(xml, "System")

    assert record is not None
    assert record.description == "The system has rebooted."


def test_level_mapping():
    expected = {
        "1": "critical",
        "2": "error",
        "3": "warning",
        "4": "information",
    }

    for level, severity in expected.items():
        record = _parse_xml(
            EVENT_XML.replace(
                "<Level>1</Level>",
                f"<Level>{level}</Level>",
            ),
            "System",
        )
        assert record is not None
        assert record.severity == severity


def test_malformed_and_non_numeric_event_xml_are_ignored():
    assert _parse_xml("<not-xml", "System") is None

    assert _parse_xml(
        EVENT_XML.replace(
            "<EventID>41</EventID>",
            "<EventID>abc</EventID>",
        ),
        "System",
    ) is None

    assert _parse_xml(
        EVENT_XML.replace(
            "<EventID>41</EventID>",
            "<EventID></EventID>",
        ),
        "System",
    ) is None


def test_invalid_time_falls_back_without_crashing():
    record = _parse_xml(
        EVENT_XML.replace(
            "2026-01-15T10:20:30.1234567Z",
            "not-a-date",
        ),
        "System",
    )

    assert record is not None
    assert record.timestamp.tzinfo is not None


def test_unknown_provider_text_falls_back_to_unknown():
    xml = EVENT_XML.replace(
        'Name="Microsoft-Windows-Kernel-Power"',
        "",
    )

    record = _parse_xml(xml, "System")

    assert record is not None
    assert record.source == "Unknown"


# ------------------------------------------------------------
# Mocked Win32 API
# ------------------------------------------------------------

class _FakeHandle:
    def __init__(self, kind: str, xml: str = "") -> None:
        self.kind = kind
        self.xml = xml
        self.closed = False

    def Close(self) -> None:
        self.closed = True


class _FakeWin32EvtLog(types.SimpleNamespace):
    EvtQueryChannelPath = 1
    EvtQueryReverseDirection = 2
    EvtRenderEventXml = 4


@pytest.fixture()
def fake_win32(monkeypatch):
    created: dict[str, list] = {
        "queries": [],
        "events": [],
        "evtnext_calls": 0,
    }

    module = _FakeWin32EvtLog()

    def evt_query(channel, flags, query):
        handle = _FakeHandle("query")
        handle.channel = channel
        created["queries"].append(handle)
        return handle

    def evt_next(query, count):
        created["evtnext_calls"] += 1
        key = f"next_calls_{query.channel}"
        calls = created.setdefault(key, 0)
        created[key] = calls + 1

        if calls > 0:
            return []

        handle = _FakeHandle("event", EVENT_XML)
        created["events"].append(handle)
        return [handle]

    def evt_render(handle, flag):
        return handle.xml.encode("utf-8")

    module.EvtQuery = evt_query
    module.EvtNext = evt_next
    module.EvtRender = evt_render
    module.CloseEventLog = lambda handle: setattr(handle, "closed", True)

    monkeypatch.setitem(sys.modules, "win32evtlog", module)
    monkeypatch.setattr(windows_events, "is_windows", lambda: True)

    return module, created


def test_collect_closes_query_and_event_handles(fake_win32):
    _module, created = fake_win32

    result = collect_windows_events(limit_per_log=5)

    assert result["supported"] is True
    assert len(result["events"]) == 2
    assert all(event.event_id == 41 for event in result["events"])
    assert created["queries"], "EvtQuery was not called"
    assert all(handle.closed for handle in created["queries"])
    assert all(handle.closed for handle in created["events"])
    assert any(
        "System: scanned" in message
        for message in result["messages"]
    )
    assert any(
        "Application: scanned" in message
        for message in result["messages"]
    )


def test_collect_reports_channel_open_failure_and_continues(
    fake_win32,
    monkeypatch,
):
    module, created = fake_win32
    real_query = module.EvtQuery

    def flaky_query(channel, flags, query):
        if channel == "System":
            raise OSError("access denied")
        return real_query(channel, flags, query)

    module.EvtQuery = flaky_query

    result = collect_windows_events(limit_per_log=5)

    assert result["supported"] is True
    assert len(result["events"]) == 1
    assert result["events"][0].log_name == "Application"
    assert any(
        "System log could not be opened" in message
        for message in result["messages"]
    )
    assert len(created["queries"]) == 1
    assert created["queries"][0].closed


def test_collect_reports_render_failure_and_closes_handle(
    fake_win32,
    monkeypatch,
):
    module, created = fake_win32

    def failing_render(handle, flag):
        raise OSError("render failed")

    module.EvtRender = failing_render

    result = collect_windows_events(limit_per_log=5)

    assert result["events"] == []
    assert all(handle.closed for handle in created["events"])


def test_collect_reports_missing_pywin32(monkeypatch):
    monkeypatch.setattr(windows_events, "is_windows", lambda: True)
    monkeypatch.setitem(sys.modules, "win32evtlog", None)

    result = collect_windows_events(limit_per_log=1)

    assert result["supported"] is False
    assert any(
        "pywin32" in message
        for message in result["messages"]
    )


# ------------------------------------------------------------
# Reliability import
# ------------------------------------------------------------

def _fake_records() -> list[EventRecord]:
    stamp = datetime(
        2026, 1, 15, 10, 0,
        tzinfo=timezone.utc,
    )

    return [
        EventRecord(
            "System", 101, 41,
            "Microsoft-Windows-Kernel-Power",
            stamp, "critical", "reboot", "System",
        ),
        EventRecord(
            "System", 102, 6008,
            "EventLog",
            stamp, "error", "unexpected shutdown", "System",
        ),
        EventRecord(
            "Application", 55, 1000,
            "Application Error",
            stamp, "error", "app crashed", "Application",
        ),
        EventRecord(
            "System", None, 7031,
            "Service Control Manager",
            stamp, "error", "no record id", "System",
        ),
    ]


def test_refresh_imports_and_dedupes_events_on_any_platform(monkeypatch):
    calls = {"n": 0}

    def fake_collect(limit_per_log=100):
        calls["n"] += 1
        return {
            "supported": True,
            "events": _fake_records(),
            "messages": ["mocked scan"],
        }

    monkeypatch.setattr(
        "app.services.reliability_service.collect_windows_events",
        fake_collect,
    )

    with SessionLocal() as db:
        first = refresh_from_windows(db)

        assert first["imported"] == 3
        assert first["skipped"] == 1
        assert first["scanned"] == 4

        stored = (
            db.query(ReliabilityEvent)
            .order_by(ReliabilityEvent.record_number)
            .all()
        )

        assert len(stored) == 3

        kernel_power = next(
            row for row in stored
            if row.record_number == 101
        )

        assert kernel_power.explanation
        assert "power" in kernel_power.explanation.lower()
        assert kernel_power.timestamp.tzinfo is not None

        second = refresh_from_windows(db)

        assert second["imported"] == 0
        assert second["skipped"] == 4
        assert db.query(ReliabilityEvent).count() == 3

    assert calls["n"] == 2


def test_refresh_dedupes_duplicate_records_inside_one_batch(monkeypatch):
    duplicate = _fake_records()[0]

    def fake_collect(limit_per_log=100):
        return {
            "supported": True,
            "events": [duplicate, duplicate],
            "messages": [],
        }

    monkeypatch.setattr(
        "app.services.reliability_service.collect_windows_events",
        fake_collect,
    )

    with SessionLocal() as db:
        result = refresh_from_windows(db)

        assert result["imported"] == 1
        assert result["skipped"] == 1
        assert result["scanned"] == 2
        assert db.query(ReliabilityEvent).count() == 1


def test_refresh_unavailable_returns_platform_message(monkeypatch):
    monkeypatch.setattr(
        "app.services.reliability_service.collect_windows_events",
        lambda **_kwargs: {
            "supported": False,
            "events": [],
            "messages": ["not on this host"],
        },
    )

    with SessionLocal() as db:
        result = refresh_from_windows(db)

        assert result["imported"] == 0
        assert result["messages"] == ["not on this host"]
        assert result["platform"]["event_log"] is (
            sys.platform.startswith("win")
        )


def test_explanations_cover_common_reliability_events():
    event_ids = (
        41, 1001, 6008, 6005, 6006, 7000, 7009,
        7011, 7023, 7031, 7034, 1000, 1002,
        51, 153, 129, 55, 98,
    )

    for event_id in event_ids:
        text = explain_event(event_id, "Provider")

        assert f"Event {event_id}" not in text
        assert len(text) > 20


def test_unsupported_platform_never_reads_events(monkeypatch):
    monkeypatch.setattr(windows_events, "is_windows", lambda: False)

    result = collect_windows_events()

    assert result["supported"] is False
    assert result["events"] == []
