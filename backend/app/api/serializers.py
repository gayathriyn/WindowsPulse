"""Shared ORM-to-schema conversions."""

from __future__ import annotations

from typing import Any

from app.models.models import SystemMetric


def metric_to_sample(row: SystemMetric) -> dict[str, Any]:
    missing = [item for item in (row.missing_metrics or "").split(";") if item.strip()]
    return {
        "timestamp": row.timestamp,
        "cpu_percent": row.cpu_percent,
        "memory_percent": row.memory_percent,
        "memory_used_mb": row.memory_used_mb,
        "memory_available_mb": row.memory_available_mb,
        "disk_percent": row.disk_percent,
        "disk_read_mb_s": row.disk_read_mb_s,
        "disk_write_mb_s": row.disk_write_mb_s,
        "net_sent_kb_s": row.net_sent_kb_s,
        "net_recv_kb_s": row.net_recv_kb_s,
        "disk_total_gb": row.disk_total_gb,
        "disk_free_gb": row.disk_free_gb,
        "uptime_seconds": row.uptime_seconds,
        "collection_status": row.collection_status,
        "missing_metrics": missing,
    }
