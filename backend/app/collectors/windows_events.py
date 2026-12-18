"""Windows Event Log reader (System and Application logs).

Uses the modern EvtQuery API through pywin32. On non-Windows hosts, or when the
log is not readable, the function returns supported=False with a reason. Nothing
is synthesised.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.utils.platform_info import is_windows

logger = logging.getLogger(__name__)

_LEVELS = {
    "1": "critical",
    "2": "error",
    "3": "warning",
    "4": "information",
    "5": "information",
}

# Factual diagnostics for common reliability event IDs. Unknown IDs get a
# generic explanation that names the source; no invented error text.
_EVENT_EXPLANATIONS: dict[int, str] = {
    41: "Windows lost power or restarted without a clean shutdown (Kernel-Power). "
        "Check the power supply, battery and forced resets.",
    1001: "Windows Error Reporting recorded a problem report, often after an "
          "application or system crash.",
    6008: "The previous system shutdown was unexpected.",
    6005: "The Event Log service started, which usually marks a successful boot.",
    6006: "The Event Log service stopped, which usually marks a clean shutdown.",
    7000: "A service failed to start because of an error or timeout.",
    7009: "A service start timed out.",
    7011: "A service did not respond to a start, stop or control request in time.",
    7023: "A service stopped with an error.",
    7031: "A service terminated unexpectedly; Windows may restart it.",
    7034: "A service terminated unexpectedly without a recovery action.",
    1000: "An application crashed with an unhandled exception.",
    1002: "An application hung and did not respond.",
    51: "A disk reported an error during a paging or file operation. Back up data "
        "and check the disk health.",
    153: "A disk request timed out. Check cabling, storage health and power.",
    129: "A disk reset was issued after a timeout.",
    55: "The file system detected possible corruption on a volume. Run chkdsk.",
    98: "The volume needs to be checked for consistency.",
}


@dataclass
class EventRecord:
    log_name: str
    record_number: int | None
    event_id: int
    source: str
    timestamp: datetime
    severity: str
    description: str
    category: str


def _parse_xml(xml_text: str, log_name: str) -> EventRecord | None:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None

    ns = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}

    def text(path: str) -> str | None:
        node = root.find(path, ns)
        return node.text.strip() if node is not None and node.text else None

    event_id_text = text("./e:System/e:EventID")
    if not event_id_text or not event_id_text.isdigit():
        return None
    event_id = int(event_id_text)
    source = text("./e:System/e:Provider") or "Unknown"
    provider = root.find("./e:System/e:Provider", ns)
    if provider is not None and provider.get("Name"):
        source = provider.get("Name") or source
    level = text("./e:System/e:Level") or "4"
    record_text = text("./e:System/e:EventRecordID")
    time_text = None
    time_node = root.find("./e:System/e:TimeCreated", ns)
    if time_node is not None:
        time_text = time_node.get("SystemTime")
    timestamp = datetime.now(timezone.utc)
    if time_text:
        try:
            timestamp = datetime.fromisoformat(time_text.replace("Z", "+00:00"))
        except ValueError:
            pass

    message = text("./e:RenderingInfo/e:Message")
    if not message:
        data = [
            node.text.strip()
            for node in root.findall("./e:EventData/e:Data", ns)
            if node.text and node.text.strip()
        ]
        message = " | ".join(data) if data else "No message text was recorded for this event."

    return EventRecord(
        log_name=log_name,
        record_number=int(record_text) if record_text and record_text.isdigit() else None,
        event_id=event_id,
        source=source,
        timestamp=timestamp,
        severity=_LEVELS.get(level, "information"),
        description=message[:4000],
        category=log_name,
    )


def explain_event(event_id: int, source: str) -> str:
    if event_id in _EVENT_EXPLANATIONS:
        return _EVENT_EXPLANATIONS[event_id]
    return (
        f"Event {event_id} was recorded by {source}. This ID has no built-in "
        "explanation; open the event details and search the event ID for the source."
    )


def _close_evt_handle(win32evtlog: Any, handle: Any) -> None:
    """Release a pywin32 event or query handle without masking the caller's error."""
    close = getattr(handle, "Close", None)
    try:
        if callable(close):
            close()
        else:
            win32evtlog.CloseEventLog(handle)
    except Exception:  # noqa: BLE001 - cleanup must not fail the import
        pass


def collect_windows_events(limit_per_log: int = 100) -> dict[str, Any]:
    """Read the newest events from System and Application logs."""
    if not is_windows():
        return {
            "supported": False,
            "events": [],
            "messages": [
                "Windows Event Log is not available on this host. No events were read "
                "or generated."
            ],
        }

    try:
        import win32evtlog  # type: ignore[import-not-found]
    except ImportError:
        return {
            "supported": False,
            "events": [],
            "messages": [
                "pywin32 is not installed. Install it with: pip install pywin32"
            ],
        }

    events: list[EventRecord] = []
    messages: list[str] = []
    for log_name in ("System", "Application"):
        query = None
        try:
            try:
                query = win32evtlog.EvtQuery(
                    log_name,
                    win32evtlog.EvtQueryChannelPath | win32evtlog.EvtQueryReverseDirection,
                    "*",
                )
            except Exception as exc:  # pywintypes.error and others
                messages.append(f"{log_name} log could not be opened: {exc}")
                continue

            scanned = 0
            while scanned < limit_per_log:
                try:
                    chunk = win32evtlog.EvtNext(query, 25)
                except Exception as exc:
                    messages.append(f"{log_name} log read stopped: {exc}")
                    break
                if not chunk:
                    break
                for handle in chunk:
                    scanned += 1
                    try:
                        xml_text = win32evtlog.EvtRender(handle, win32evtlog.EvtRenderEventXml)
                        if isinstance(xml_text, bytes):
                            xml_text = xml_text.decode("utf-8", errors="replace")
                        record = _parse_xml(xml_text, log_name)
                    except Exception as exc:
                        logger.warning("event_render_failed", extra={"error": str(exc)})
                        continue
                    finally:
                        _close_evt_handle(win32evtlog, handle)
                    if record is not None:
                        events.append(record)
            if scanned:
                messages.append(f"{log_name}: scanned {scanned} events.")
        finally:
            # The EvtQuery handle is a native resource and must be closed too.
            if query is not None:
                _close_evt_handle(win32evtlog, query)

    events.sort(key=lambda item: item.timestamp, reverse=True)
    if not events and not messages:
        messages.append("No events were returned by the logs.")
    return {"supported": True, "events": events, "messages": messages}
