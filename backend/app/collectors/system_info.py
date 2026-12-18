
"""Collect operating system, CPU, memory, disk and network information.

Windows-specific registry reads are optional: every call fails soft so the rest
of the response is still useful. Sensitive identifiers (MAC addresses, product
keys, serial numbers) are deliberately not collected.
"""

from __future__ import annotations

import logging
import os
import platform
import socket
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import psutil

from app.utils.platform_info import feature_support, is_windows

logger = logging.getLogger(__name__)

_WINDOWS_NOT_FOUND = FileNotFoundError


def _bytes_to_gb(value: float | None) -> float | None:
    return round(value / (1024 ** 3), 2) if value is not None else None


def _windows_registry_value(key_path: str, value_name: str) -> str | None:
    if not is_windows():
        return None
    try:
        import winreg  # type: ignore[import-not-found]

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return str(value)
    except (OSError, ImportError):
        return None


def _cpu_model() -> str:
    if is_windows():
        model = _windows_registry_value(
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString"
        )
        if model:
            return model.strip()
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as handle:
                for line in handle:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "Unknown"


def _os_info() -> dict[str, Any]:
    warnings: list[str] = []

    if is_windows():
        registry_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"

        product = _windows_registry_value(registry_path, "ProductName")
        display = _windows_registry_value(registry_path, "DisplayVersion")
        build = _windows_registry_value(registry_path, "CurrentBuildNumber")
        ubr = _windows_registry_value(registry_path, "UBR")

        if not product:
            warnings.append(
                "Windows product name could not be read from the registry."
            )

        name = product or f"Windows {platform.release()}"

        # Correct an outdated Windows 10 registry product label.
        try:
            build_value = int(build) if build else None
        except (TypeError, ValueError):
            build_value = None

        if (
            name.startswith("Windows 10")
            and build_value is not None
            and build_value >= 22000
        ):
            name = name.replace("Windows 10", "Windows 11", 1)

        version = display or platform.version()
        build_number = f"{build}.{ubr}" if build and ubr else build

    else:
        name = platform.system() or "Unknown"
        version = platform.version() or ""
        display = None
        build_number = None

        warnings.append(
            f"Host is {name}, not Windows. Windows-only reliability features are unavailable."
        )

    return {
        "name": name,
        "version": version or "Unknown",
        "release": platform.release() or "Unknown",
        "build": build_number,
        "display_version": display,
        "architecture": platform.machine() or "Unknown",
        "hostname": socket.gethostname(),
        "is_windows": is_windows(),
        "warnings": warnings,
    }


def _disks() -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    try:
        partitions = psutil.disk_partitions(all=False)
    except (OSError, psutil.Error) as exc:
        partitions = []
        warnings.append(f"Disk partition list is unavailable: {exc}")

    if not partitions:
        partitions = [
            SimpleNamespace(
                device=os.environ.get("SystemDrive", "/") or "/",
                mountpoint="C:\\" if is_windows() else "/",
                fstype="",
                opts="",
            )
        ]
        warnings.append("No mounted partitions were reported; showing the system root.")

    seen: set[str] = set()
    for part in partitions:
        if part.mountpoint in seen:
            continue
        seen.add(part.mountpoint)
        entry: dict[str, Any] = {
            "device": part.device,
            "mountpoint": part.mountpoint,
            "filesystem": part.fstype or "unknown",
            "accessible": True,
            "error": None,
        }
        try:
            usage = psutil.disk_usage(part.mountpoint)
            entry.update(
                total_gb=_bytes_to_gb(usage.total),
                used_gb=_bytes_to_gb(usage.used),
                free_gb=_bytes_to_gb(usage.free),
                percent=round(usage.percent, 1),
            )
        except (PermissionError, OSError) as exc:
            entry.update(accessible=False, error=f"Access denied or unavailable: {exc}")
            warnings.append(f"Disk {part.mountpoint} could not be read: {exc}")
        items.append(entry)
    return items, warnings


def _network_interfaces() -> list[dict[str, Any]]:
    interfaces: list[dict[str, Any]] = []
    try:
        addresses = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
    except (OSError, psutil.Error) as exc:
        logger.warning("network_interfaces_failed", extra={"error": str(exc)})
        return interfaces

    for name, addr_list in addresses.items():
        # MAC addresses are personal identifiers; they are intentionally omitted.
        ips = [
            addr.address
            for addr in addr_list
            if addr.family in (socket.AF_INET, socket.AF_INET6) and addr.address
        ]
        stat = stats.get(name)
        interfaces.append(
            {
                "name": name,
                "addresses": sorted(set(ips)),
                "is_up": bool(stat.isup) if stat else False,
                "speed_mbps": int(stat.speed) if stat and stat.speed else None,
            }
        )
    return sorted(interfaces, key=lambda item: item["name"])


def collect_system_info() -> dict[str, Any]:
    """Return a snapshot of static system information."""
    warnings: list[str] = []
    os_info = _os_info()
    warnings.extend(os_info.pop("warnings", []))

    cpu: dict[str, Any] = {
        "model": _cpu_model(),
        "architecture": platform.machine() or "Unknown",
        "logical_count": psutil.cpu_count(logical=True),
        "physical_count": psutil.cpu_count(logical=False),
        "max_frequency_mhz": None,
        "current_frequency_mhz": None,
    }
    try:
        freq = psutil.cpu_freq()
        if freq:
            cpu["max_frequency_mhz"] = round(freq.max, 1) if freq.max else None
            cpu["current_frequency_mhz"] = round(freq.current, 1) if freq.current else None
    except (OSError, psutil.Error) as exc:
        warnings.append(f"CPU frequency is unavailable: {exc}")
    if cpu["physical_count"] is None:
        warnings.append("Physical CPU count is not reported by the platform.")

    memory: dict[str, Any] = {
        "total_gb": None,
        "available_gb": None,
        "used_gb": None,
        "percent": None,
        "swap_total_gb": None,
        "swap_used_gb": None,
    }
    try:
        vm = psutil.virtual_memory()
        memory.update(
            total_gb=_bytes_to_gb(vm.total),
            available_gb=_bytes_to_gb(vm.available),
            used_gb=_bytes_to_gb(vm.total - vm.available),
            percent=round(vm.percent, 1),
        )
        swap = psutil.swap_memory()
        memory.update(
            swap_total_gb=_bytes_to_gb(swap.total),
            swap_used_gb=_bytes_to_gb(swap.used),
        )
    except (OSError, psutil.Error) as exc:
        warnings.append(f"Memory information is unavailable: {exc}")

    disks, disk_warnings = _disks()
    warnings.extend(disk_warnings)

    boot_time = None
    uptime = None
    try:
        boot_epoch = psutil.boot_time()
        boot_time = datetime.fromtimestamp(boot_epoch, tz=timezone.utc)
        uptime = max(0.0, datetime.now(timezone.utc).timestamp() - boot_epoch)
    except (OSError, psutil.Error) as exc:
        warnings.append(f"Boot time is unavailable: {exc}")

    return {
        "os": os_info,
        "cpu": cpu,
        "memory": memory,
        "disks": disks,
        "network": _network_interfaces(),
        "uptime_seconds": round(uptime, 1) if uptime is not None else None,
        "boot_time": boot_time,
        "platform": feature_support(),
        "collected_at": datetime.now(timezone.utc),
        "warnings": warnings,
    }
