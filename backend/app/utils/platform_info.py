"""Host platform detection and Windows feature availability.

Collectors use this module so the API can tell the UI, honestly, whether a
feature is supported on the current host instead of inventing data.
"""

from __future__ import annotations

import platform
import sys
from typing import Any

WINDOWS = sys.platform.startswith("win")


def platform_name() -> str:
    system = platform.system() or "Unknown"
    if system == "Windows":
        release = platform.release() or ""
        return f"Windows {release}".strip()
    return system


def is_windows() -> bool:
    return WINDOWS


def feature_support() -> dict[str, Any]:
    """Report which platform-specific features are available."""
    if WINDOWS:
        return {
            "platform": "windows",
            "windows_features": True,
            "event_log": True,
            "process_termination": True,
            "message": "Windows APIs are available on this host.",
        }
    return {
        "platform": platform.system().lower() or "unknown",
        "windows_features": False,
        "event_log": False,
        "process_termination": False,
        "message": (
            "This host is not Windows. Windows Event Log analysis is unavailable. "
            "Live performance, process and telemetry data below come from this host "
            "through psutil and are labelled as such."
        ),
    }
