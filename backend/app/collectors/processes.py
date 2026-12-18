
"""Process information collection.

Uses psutil oneshot() to reduce repeated Windows API queries.
Shares recent process snapshots between concurrent API requests.
Caches expensive, relatively stable process fields briefly.
Per-process CPU usage is computed from cpu_times deltas against wall clock time.
Access-denied processes return partial data instead of failing the whole list.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

import psutil

logger = logging.getLogger(__name__)

# Processes that must never be offered for termination by any UI action.
CRITICAL_PROCESS_NAMES = {
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "winlogon.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "dwm.exe",
    "memory compression",
}

SNAPSHOT_TTL_SECONDS = 0.5
STABLE_FIELDS_TTL_SECONDS = 5.0


def is_critical_process(name: str) -> bool:
    return name.strip().lower() in CRITICAL_PROCESS_NAMES


def _iso(epoch: float | None) -> datetime | None:
    if not epoch:
        return None
    try:
        return datetime.fromtimestamp(epoch, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


class ProcessCollector:
    """Collects processes and remembers CPU counters between calls."""

    def __init__(self) -> None:
        # Protects CPU counter state.
        self._lock = threading.Lock()

        # Ensures only one full process scan runs at a time.
        self._snapshot_lock = threading.Lock()

        # Protects the cache of expensive, relatively stable fields.
        self._stable_lock = threading.Lock()

        # Store CPU sampling timestamps as integer nanoseconds.
        self._cpu_cache: dict[
            tuple[int, float | None], tuple[float, int]
        ] = {}

        self._stable_cache: dict[
            tuple[int, float], tuple[float, str | None, int | None, bool]
        ] = {}

        self._snapshot: list[dict[str, Any]] | None = None
        self._snapshot_at = 0.0

        self._cpu_count = psutil.cpu_count(logical=True) or 1
        self.last_access_denied = 0

    def _cpu_percent(
        self, pid: int, proc: psutil.Process
    ) -> tuple[float | None, bool]:
        # Integer nanosecond timestamps avoid floating-point precision loss
        # when two samples are taken close together.
        now_ns = time.perf_counter_ns()

        try:
            cpu_time = sum(proc.cpu_times()[:2])
        except psutil.AccessDenied:
            return None, True
        except (psutil.NoSuchProcess, psutil.Error):
            return None, False

        try:
            created = float(proc.create_time())
        except (
            psutil.AccessDenied,
            psutil.NoSuchProcess,
            psutil.Error,
            TypeError,
            ValueError,
        ):
            created = None

        key = (pid, created)

        with self._lock:
            previous = self._cpu_cache.get(key)
            self._cpu_cache[key] = (cpu_time, now_ns)

        if previous is None:
            return 0.0, False

        prev_cpu, prev_time_ns = previous
        elapsed_ns = now_ns - prev_time_ns

        if elapsed_ns <= 0 or cpu_time < prev_cpu:
            return None, False

        elapsed = elapsed_ns / 1_000_000_000

        percent = (
            (cpu_time - prev_cpu) / elapsed / self._cpu_count * 100
        )

        return round(
            max(0.0, min(100.0 * self._cpu_count, percent)), 2
        ), False

    def _stable_process_fields(
        self,
        pid: int,
        created: float | None,
        proc: psutil.Process,
    ) -> tuple[str | None, int | None, bool]:
        """Return cached status/thread count when the process identity is known."""

        key = (pid, created) if created is not None else None
        now = time.monotonic()

        if key is not None:
            with self._stable_lock:
                cached = self._stable_cache.get(key)

                if (
                    cached is not None
                    and now - cached[0] < STABLE_FIELDS_TTL_SECONDS
                ):
                    return cached[1], cached[2], cached[3]

        denied = False

        try:
            status = proc.status()
        except psutil.AccessDenied:
            status = None
            denied = True
        except psutil.Error:
            status = None

        try:
            num_threads = proc.num_threads()
        except psutil.AccessDenied:
            num_threads = None
            denied = True
        except psutil.Error:
            num_threads = None

        if key is not None:
            with self._stable_lock:
                self._stable_cache[key] = (
                    time.monotonic(),
                    status,
                    num_threads,
                    denied,
                )

        return status, num_threads, denied

    def _build(
        self, proc: psutil.Process, detailed: bool = False
    ) -> dict[str, Any] | None:
        pid = proc.pid
        access_denied = False

        entry: dict[str, Any] = {
            "pid": pid,
            "name": f"pid {pid}",
            "cpu_percent": None,
            "memory_mb": None,
            "memory_percent": None,
            "num_threads": None,
            "status": None,
            "started_at": None,
            "username": None,
            "exe": None,
            "access_denied": False,
            "is_critical": False,
        }

        try:
            entry["name"] = proc.name()
        except psutil.AccessDenied:
            access_denied = True
        except psutil.NoSuchProcess:
            return None

        entry["is_critical"] = is_critical_process(entry["name"])

        try:
            created = float(proc.create_time())
            entry["started_at"] = _iso(created)
        except psutil.AccessDenied:
            created = None
            access_denied = True
        except (
            psutil.NoSuchProcess,
            psutil.Error,
            TypeError,
            ValueError,
        ):
            created = None

        status, num_threads, stable_denied = self._stable_process_fields(
            pid, created, proc
        )
        entry["status"] = status
        entry["num_threads"] = num_threads
        access_denied = access_denied or stable_denied

        try:
            mem = proc.memory_info()
            entry["memory_mb"] = round(mem.rss / (1024 ** 2), 1)
        except psutil.AccessDenied:
            access_denied = True
        except psutil.Error:
            pass

        try:
            entry["memory_percent"] = round(proc.memory_percent(), 2)
        except psutil.AccessDenied:
            access_denied = True
        except psutil.Error:
            pass

        try:
            entry["username"] = proc.username()
        except psutil.AccessDenied:
            access_denied = True
        except psutil.Error:
            pass

        if detailed:
            try:
                entry["exe"] = proc.exe()
            except psutil.AccessDenied:
                access_denied = True
            except psutil.Error:
                pass

        cpu_percent, cpu_denied = self._cpu_percent(pid, proc)
        entry["cpu_percent"] = cpu_percent
        access_denied = access_denied or cpu_denied
        entry["access_denied"] = access_denied

        return entry

    def _scan_processes(self) -> list[dict[str, Any]]:
        """Perform one actual system-wide process scan."""
        items: list[dict[str, Any]] = []
        denied = 0
        alive: set[int] = set()

        for proc in psutil.process_iter():
            try:
                with proc.oneshot():
                    entry = self._build(proc)

            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                continue

            except psutil.Error as exc:
                logger.debug(
                    "process_collect_failed",
                    extra={"pid": proc.pid, "error": str(exc)},
                )
                continue

            if entry is None:
                continue

            alive.add(entry["pid"])
            denied += 1 if entry["access_denied"] else 0
            items.append(entry)

        with self._lock:
            for key in list(self._cpu_cache):
                if key[0] not in alive:
                    self._cpu_cache.pop(key, None)

            if len(self._cpu_cache) > 4096:
                self._cpu_cache.clear()

        with self._stable_lock:
            for key in list(self._stable_cache):
                if key[0] not in alive:
                    self._stable_cache.pop(key, None)

            if len(self._stable_cache) > 4096:
                self._stable_cache.clear()

        self.last_access_denied = denied
        return items

    def list_processes(self) -> list[dict[str, Any]]:
        """Return a recent snapshot or perform a single shared full scan."""

        with self._snapshot_lock:
            now = time.monotonic()

            if (
                self._snapshot is not None
                and now - self._snapshot_at < SNAPSHOT_TTL_SECONDS
            ):
                return [dict(item) for item in self._snapshot]

            items = self._scan_processes()

            self._snapshot = items
            self._snapshot_at = time.monotonic()

            return [dict(item) for item in items]

    def get_process(
        self, pid: int
    ) -> tuple[dict[str, Any] | None, list[str]]:
        notes: list[str] = []

        try:
            proc = psutil.Process(pid)
        except psutil.NoSuchProcess:
            return None, [
                "Process does not exist or has already exited."
            ]
        except psutil.Error as exc:
            return None, [f"Process could not be opened: {exc}"]

        try:
            with proc.oneshot():
                entry = self._build(proc, detailed=True)
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            return None, ["Process exited during collection."]

        if entry is None:
            return None, ["Process exited during collection."]

        if entry["cpu_percent"] == 0.0:
            notes.append(
                "CPU usage is measured between two collections. "
                "A new process shows 0.0 until the next sample."
            )

        if entry["access_denied"]:
            notes.append(
                "Some fields need higher privileges. Monitoring "
                "continues with the fields this process allows."
            )

        return entry, notes
