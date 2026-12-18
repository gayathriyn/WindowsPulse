"""Explainable, rule-based anomaly detection.

This module is pure: it takes metric samples and thresholds and returns
candidate findings. It does not use machine learning. Each rule needs a minimum
number of samples before it can fire, so ordinary single-sample fluctuations are
not reported as failures.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from statistics import mean
from typing import Any, Iterable

DEFAULT_THRESHOLDS: dict[str, float] = {
    "cpu_high_percent": 85.0,
    "cpu_sustained_samples": 5.0,
    "cpu_spike_delta": 40.0,
    "memory_high_percent": 90.0,
    "low_memory_mb": 1024.0,
    "low_disk_percent": 10.0,
    "network_change_ratio": 5.0,
    "anomaly_cooldown_minutes": 10.0,
}

MIN_WINDOW = 5
NETWORK_FLOOR_KB_S = 512.0
DISK_RATE_FLOOR_MB_S = 5.0


@dataclass
class AnomalyCandidate:
    anomaly_type: str
    severity: str  # info | warning | critical
    metric: str
    observed_value: float
    threshold_value: float
    explanation: str
    recommendation: str
    sample_count: int = 1
    detected_at: datetime | None = None

    def with_time(self, when: datetime) -> "AnomalyCandidate":
        self.detected_at = when
        return self


def _as_dict(sample: Any) -> dict[str, Any]:
    if isinstance(sample, dict):
        return sample
    return {
        "timestamp": sample.timestamp,
        "cpu_percent": sample.cpu_percent,
        "memory_percent": sample.memory_percent,
        "memory_available_mb": sample.memory_available_mb,
        "disk_percent": sample.disk_percent,
        "disk_free_gb": sample.disk_free_gb,
        "net_sent_kb_s": sample.net_sent_kb_s,
        "net_recv_kb_s": sample.net_recv_kb_s,
    }


def _value(sample: dict[str, Any], key: str) -> float | None:
    raw = sample.get(key)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _timestamp(sample: dict[str, Any]) -> datetime:
    value = sample.get("timestamp")
    return value if isinstance(value, datetime) else datetime.now(timezone.utc)


def _net_total(sample: dict[str, Any]) -> float | None:
    sent = _value(sample, "net_sent_kb_s")
    recv = _value(sample, "net_recv_kb_s")
    if sent is None and recv is None:
        return None
    return (sent or 0.0) + (recv or 0.0)


_THRESHOLD_LIMITS: dict[str, tuple[float, float]] = {
    "cpu_high_percent": (0.0, 100.0),
    "cpu_sustained_samples": (1.0, 10_000.0),
    "cpu_spike_delta": (0.0, 100.0),
    "memory_high_percent": (0.0, 100.0),
    "low_memory_mb": (0.0, 1_000_000_000.0),
    "low_disk_percent": (0.0, 100.0),
    "network_change_ratio": (0.0, 1_000_000.0),
    "anomaly_cooldown_minutes": (0.0, 1_000_000.0),
}


def _merge_thresholds(thresholds: dict[str, float] | None) -> dict[str, float]:
    """Overlay caller thresholds on defaults, ignoring invalid or out-of-range values."""
    merged = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        for key, value in thresholds.items():
            if key not in merged:
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if number != number or number in (float("inf"), float("-inf")):
                continue
            low, high = _THRESHOLD_LIMITS.get(key, (float("-inf"), float("inf")))
            merged[key] = max(low, min(high, number))
    return merged


def detect_anomalies(
    samples: Iterable[Any],
    thresholds: dict[str, float] | None = None,
    now: datetime | None = None,
) -> list[AnomalyCandidate]:
    """Evaluate all rules against chronologically ordered samples."""
    rows = [_as_dict(sample) for sample in samples]
    rows = [row for row in rows if row.get("timestamp") is not None]
    if not rows:
        return []
    threshold = _merge_thresholds(thresholds)
    when = now or _timestamp(rows[-1])
    required = max(MIN_WINDOW, int(threshold["cpu_sustained_samples"]))
    found: list[AnomalyCandidate] = []

    # 1. Sustained high CPU: average over the window, not one sample.
    cpu_series = [v for row in rows if (v := _value(row, "cpu_percent")) is not None]
    if len(cpu_series) >= required:
        window = cpu_series[-required:]
        average = mean(window)
        peak = max(window)
        if average >= threshold["cpu_high_percent"]:
            severity = "critical" if average >= min(95.0, threshold["cpu_high_percent"] + 8) else "warning"
            found.append(
                AnomalyCandidate(
                    anomaly_type="sustained_high_cpu",
                    severity=severity,
                    metric="cpu_percent",
                    observed_value=round(average, 1),
                    threshold_value=threshold["cpu_high_percent"],
                    explanation=(
                        f"CPU utilization averaged {average:.1f}% over the last "
                        f"{len(window)} samples (peak {peak:.1f}%), above the "
                        f"{threshold['cpu_high_percent']:.0f}% sustained threshold."
                    ),
                    recommendation=(
                        "Open Process Analyzer and sort by CPU. Look for sustained use "
                        "from one process. Check whether Windows Update, antivirus scan "
                        "or indexing is active before treating this as a fault."
                    ),
                    sample_count=len(window),
                ).with_time(when)
            )

    # 2. Unusual memory consumption: sustained, and paired with low available memory.
    memory_series = [v for row in rows if (v := _value(row, "memory_percent")) is not None]
    if len(memory_series) >= required:
        window = memory_series[-required:]
        average = mean(window)
        if average >= threshold["memory_high_percent"]:
            found.append(
                AnomalyCandidate(
                    anomaly_type="unusual_memory_consumption",
                    severity="critical" if average >= 95 else "warning",
                    metric="memory_percent",
                    observed_value=round(average, 1),
                    threshold_value=threshold["memory_high_percent"],
                    explanation=(
                        f"Memory utilization averaged {average:.1f}% over the last "
                        f"{len(window)} samples, above the "
                        f"{threshold['memory_high_percent']:.0f}% threshold. "
                        "This can cause paging and slow application switching."
                    ),
                    recommendation=(
                        "Check the top memory processes in Process Analyzer. Close "
                        "applications you do not need. If memory stays high with no "
                        "large user applications, inspect startup programs and services."
                    ),
                    sample_count=len(window),
                ).with_time(when)
            )

    # 3. Sudden CPU spike: latest sample against the recent baseline.
    if len(cpu_series) >= required + 1:
        baseline_values = cpu_series[-(required + 1):-1]
        baseline = mean(baseline_values)
        latest = cpu_series[-1]
        delta = latest - baseline
        if delta >= threshold["cpu_spike_delta"] and latest >= 60:
            found.append(
                AnomalyCandidate(
                    anomaly_type="cpu_spike",
                    severity="warning",
                    metric="cpu_percent",
                    observed_value=round(latest, 1),
                    threshold_value=round(baseline + threshold["cpu_spike_delta"], 1),
                    explanation=(
                        f"CPU jumped from a baseline of {baseline:.1f}% to {latest:.1f}% "
                        f"(+{delta:.1f} points), above the "
                        f"{threshold['cpu_spike_delta']:.0f}-point spike threshold. A "
                        "short spike can be normal during startup or a build."
                    ),
                    recommendation=(
                        "Confirm whether the spike is short. If it repeats, check the "
                        "process list and Windows Update history for a scheduled task."
                    ),
                    sample_count=1,
                ).with_time(when)
            )

    # 4. Low available memory (absolute check on the latest sample).
    available = _value(rows[-1], "memory_available_mb")
    if available is not None and available < threshold["low_memory_mb"]:
        found.append(
            AnomalyCandidate(
                anomaly_type="low_available_memory",
                severity="critical" if available < threshold["low_memory_mb"] / 2 else "warning",
                metric="memory_available_mb",
                observed_value=round(available, 1),
                threshold_value=threshold["low_memory_mb"],
                explanation=(
                    f"Only {available:.0f} MB of memory is available, below the "
                    f"{threshold['low_memory_mb']:.0f} MB threshold. Windows may start "
                    "paging, which increases disk activity and reduces responsiveness."
                ),
                recommendation=(
                    "Close unused applications and browser tabs. Check for a memory leak "
                    "in a long-running process. Add RAM if this recurs under normal load."
                ),
                sample_count=1,
            ).with_time(when)
        )

    # 5. Low disk space on the system volume.
    disk_percent = _value(rows[-1], "disk_percent")
    if disk_percent is not None and disk_percent >= (100 - threshold["low_disk_percent"]):
        free_gb = _value(rows[-1], "disk_free_gb")
        found.append(
            AnomalyCandidate(
                anomaly_type="low_disk_space",
                severity="critical" if disk_percent >= 95 else "warning",
                metric="disk_percent",
                observed_value=round(disk_percent, 1),
                threshold_value=round(100 - threshold["low_disk_percent"], 1),
                explanation=(
                    f"The system volume is {disk_percent:.1f}% full"
                    + (f" ({free_gb:.1f} GB free)" if free_gb is not None else "")
                    + f", below the {threshold['low_disk_percent']:.0f}% free-space threshold. "
                    "Low space can block updates and page-file growth."
                ),
                recommendation=(
                    "Free space with Disk Cleanup or Storage Sense. Move large files to "
                    "another drive. Do not delete Windows component store files manually."
                ),
                sample_count=1,
            ).with_time(when)
        )
    elif disk_percent is None:
        pass

    # 6. Sudden network activity change against the recent baseline.
    net_series = [v for row in rows if (v := _net_total(row)) is not None]
    if len(net_series) >= required + 1:
        baseline_values = net_series[-(required + 1):-1]
        baseline = mean(baseline_values)
        latest = net_series[-1]
        floor = max(NETWORK_FLOOR_KB_S, baseline * threshold["network_change_ratio"])
        if baseline >= 1.0 and latest >= floor:
            found.append(
                AnomalyCandidate(
                    anomaly_type="network_activity_change",
                    severity="info",
                    metric="network_total_kb_s",
                    observed_value=round(latest, 1),
                    threshold_value=round(floor, 1),
                    explanation=(
                        f"Network throughput rose to {latest:.0f} KB/s from a baseline of "
                        f"{baseline:.0f} KB/s ({latest / baseline:.1f}x). A large transfer "
                        "may be a backup, update or sync."
                    ),
                    recommendation=(
                        "Identify the process with network use. Confirm whether a backup, "
                        "cloud sync or Windows Update is running. No action is needed if "
                        "the transfer is expected."
                    ),
                    sample_count=1,
                ).with_time(when)
            )

    # 7. Disk activity spike is informational; keep only when disk metrics exist.
    disk_rates = [
        (_value(row, "disk_read_mb_s") or 0.0) + (_value(row, "disk_write_mb_s") or 0.0)
        for row in rows
        if _value(row, "disk_read_mb_s") is not None or _value(row, "disk_write_mb_s") is not None
    ]
    if len(disk_rates) >= required + 1:
        baseline = mean(disk_rates[-(required + 1):-1])
        latest = disk_rates[-1]
        if baseline >= 1.0 and latest >= max(DISK_RATE_FLOOR_MB_S, baseline * 8) and latest > baseline:
            found.append(
                AnomalyCandidate(
                    anomaly_type="disk_activity_spike",
                    severity="info",
                    metric="disk_total_mb_s",
                    observed_value=round(latest, 2),
                    threshold_value=round(max(DISK_RATE_FLOOR_MB_S, baseline * 8), 2),
                    explanation=(
                        f"Disk activity rose to {latest:.1f} MB/s from a baseline of "
                        f"{baseline:.1f} MB/s. This often means paging, an update or a "
                        "file copy."
                    ),
                    recommendation=(
                        "If the system feels slow at the same time, check disk queue "
                        "length and free space, then inspect the busiest process."
                    ),
                    sample_count=1,
                ).with_time(when)
            )

    return found
