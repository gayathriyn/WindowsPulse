
"""Live system metric collection with rate calculation.

psutil counters are cumulative. This collector keeps the previous counters and
a monotonic timestamp, so disk and network rates are real deltas and the call
never blocks (cpu_percent uses interval=None).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import psutil

from app.utils.platform_info import is_windows

logger = logging.getLogger(__name__)

_FIRST_SAMPLE = "First sample: rate requires a previous counter reading."


def _root_path() -> str:
    if is_windows():
        drive = os.environ.get("SystemDrive", "C:")
        return f"{drive}\\"
    return "/"


def _clamp(value: float | None, low: float = 0.0, high: float = 100.0) -> float | None:
    if value is None:
        return None
    if value != value:  # NaN
        return None
    return round(max(low, min(high, value)), 2)


class MetricCollector:
    """Thread-safe collector for one host. Reuse one instance per process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timestamp_lock = threading.Lock()
        self._last_timestamp: datetime | None = None

        self._last_disk: Any = None
        self._last_net: Any = None
        self._last_monotonic: float | None = None
        self._warm_cpu()

    def _next_timestamp(self) -> datetime:
        """Generate unique, increasing UTC timestamps across concurrent calls."""
        with self._timestamp_lock:
            now = datetime.now(timezone.utc)

            if self._last_timestamp is not None and now <= self._last_timestamp:
                now = self._last_timestamp + timedelta(microseconds=1)

            self._last_timestamp = now
            return now

    def _warm_cpu(self) -> None:
        try:
            psutil.cpu_percent(interval=None)
        except (OSError, psutil.Error) as exc:
            logger.warning("cpu_warmup_failed", extra={"error": str(exc)})
        try:
            self._last_disk = psutil.disk_io_counters()
            self._last_net = psutil.net_io_counters()
            self._last_monotonic = time.monotonic()
        except (OSError, psutil.Error) as exc:
            logger.warning("counter_warmup_failed", extra={"error": str(exc)})

    def collect(self) -> dict[str, Any]:
        missing: list[str] = []
        now = self._next_timestamp()
        values: dict[str, Any] = {
            "timestamp": now,
            "cpu_percent": None,
            "memory_percent": None,
            "memory_used_mb": None,
            "memory_available_mb": None,
            "disk_percent": None,
            "disk_read_mb_s": None,
            "disk_write_mb_s": None,
            "net_sent_kb_s": None,
            "net_recv_kb_s": None,
            "disk_total_gb": None,
            "disk_free_gb": None,
            "uptime_seconds": None,
        }

        try:
            values["cpu_percent"] = _clamp(psutil.cpu_percent(interval=None))
        except (OSError, psutil.Error) as exc:
            missing.append(f"cpu_percent ({exc})")

        try:
            vm = psutil.virtual_memory()
            values["memory_percent"] = _clamp(vm.percent)
            values["memory_used_mb"] = round((vm.total - vm.available) / (1024 ** 2), 1)
            values["memory_available_mb"] = round(vm.available / (1024 ** 2), 1)
        except (OSError, psutil.Error) as exc:
            missing.append(f"memory ({exc})")

        try:
            usage = psutil.disk_usage(_root_path())
            values["disk_percent"] = _clamp(usage.percent)
            values["disk_total_gb"] = round(usage.total / (1024 ** 3), 2)
            values["disk_free_gb"] = round(usage.free / (1024 ** 3), 2)
        except (OSError, PermissionError, psutil.Error) as exc:
            missing.append(f"disk_usage ({exc})")

        # Rates use cumulative counters. A first reading, a counter reset or a
        # sudden boot-time change is reported as missing rather than fabricated.
        with self._lock:
            mono = time.monotonic()
            try:
                disk_now = psutil.disk_io_counters()
                net_now = psutil.net_io_counters()
            except (OSError, psutil.Error) as exc:
                disk_now, net_now = None, None
                missing.append(f"io_counters ({exc})")

            elapsed = (mono - self._last_monotonic) if self._last_monotonic else 0.0
            if self._last_monotonic is not None and 0.05 <= elapsed <= 300:
                if disk_now is not None and self._last_disk is not None:
                    read_delta = disk_now.read_bytes - self._last_disk.read_bytes
                    write_delta = disk_now.write_bytes - self._last_disk.write_bytes
                    if read_delta >= 0 and write_delta >= 0:
                        values["disk_read_mb_s"] = round(read_delta / elapsed / (1024 ** 2), 2)
                        values["disk_write_mb_s"] = round(write_delta / elapsed / (1024 ** 2), 2)
                    else:
                        missing.append("disk_read_mb_s (counter reset)")
                if net_now is not None and self._last_net is not None:
                    sent_delta = net_now.bytes_sent - self._last_net.bytes_sent
                    recv_delta = net_now.bytes_recv - self._last_net.bytes_recv
                    if sent_delta >= 0 and recv_delta >= 0:
                        values["net_sent_kb_s"] = round(sent_delta / elapsed / 1024, 2)
                        values["net_recv_kb_s"] = round(recv_delta / elapsed / 1024, 2)
                    else:
                        missing.append("net_throughput (counter reset)")
            else:
                if disk_now is not None:
                    missing.append(f"disk_read_mb_s ({_FIRST_SAMPLE})")
                    missing.append(f"disk_write_mb_s ({_FIRST_SAMPLE})")
                if net_now is not None:
                    missing.append(f"net_throughput ({_FIRST_SAMPLE})")

            if self._last_disk is not None and disk_now is not None:
                self._last_disk = disk_now
            if self._last_net is not None and net_now is not None:
                self._last_net = net_now
            self._last_monotonic = mono

        try:
            boot = psutil.boot_time()
            values["uptime_seconds"] = round(max(0.0, time.time() - boot), 1)
        except (OSError, psutil.Error) as exc:
            missing.append(f"uptime_seconds ({exc})")

        values["missing_metrics"] = missing
        values["collection_status"] = "ok" if not missing else "partial"
        if all(
            values[key] is None
            for key in ("cpu_percent", "memory_percent", "disk_percent")
        ):
            values["collection_status"] = "failed"
        return values


def uptime_info() -> dict[str, Any]:
    boot_epoch = psutil.boot_time()
    boot = datetime.fromtimestamp(boot_epoch, tz=timezone.utc)
    now = datetime.now(timezone.utc)
    return {
        "uptime_seconds": round(max(0.0, now.timestamp() - boot_epoch), 1),
        "boot_time": boot,
        "collected_at": now,
    }
