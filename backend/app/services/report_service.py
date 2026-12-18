"""Diagnostic report generation (PDF and JSON) from real collected data."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.collectors.system_info import collect_system_info
from app.config import get_settings
from app.models.models import Anomaly, BenchmarkRun, DiagnosticReport, ReliabilityEvent
from app.services import telemetry_service
from app.services.anomaly_service import recent_anomalies
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)


def _recommendations(
    info: dict[str, Any],
    anomalies: list[Anomaly],
    events: list[ReliabilityEvent],
    stats: dict[str, Any],
) -> list[str]:
    items: list[str] = []
    seen_types: set[str] = set()
    for anomaly in anomalies:
        if anomaly.anomaly_type in seen_types:
            continue
        seen_types.add(anomaly.anomaly_type)
        items.append(f"{anomaly.anomaly_type}: {anomaly.recommendation}")

    memory_total = info["memory"].get("total_gb")
    if memory_total is not None and memory_total < 8:
        items.append(
            f"Installed memory is {memory_total} GB. 8 GB or more is recommended for "
            "heavy multitasking on Windows 11."
        )
    for disk in info["disks"]:
        if disk.get("percent") is not None and disk["percent"] >= 85:
            items.append(
                f"Disk {disk['mountpoint']} is {disk['percent']}% full. Free space to "
                "keep updates and the page file healthy."
            )
    if stats.get("sample_count", 0) < 10:
        items.append(
            "Telemetry has fewer than 10 samples in the selected window. Let the "
            "monitor run longer before drawing conclusions about trends."
        )
    critical_events = [e for e in events if e.severity in ("critical", "error")]
    if critical_events:
        items.append(
            f"{len(critical_events)} error or critical reliability event(s) were found. "
            "Review the newest ones first; a single repeated source is more actionable "
            "than many unrelated events."
        )
    if not items:
        items.append(
            "No rule-based problems were detected in this window. Keep the monitor "
            "running to build a longer baseline."
        )
    items.append(
        "This report uses rule-based thresholds only. It does not use machine learning "
        "and it does not replace Windows Performance Recorder or Reliability Monitor."
    )
    return items


def build_report_data(db: Session, hours: int = 24, title: str = "WindowsPulse Diagnostic Report") -> dict[str, Any]:
    info = collect_system_info()
    since = utcnow() - timedelta(hours=hours)
    stats = telemetry_service.stats(db, hours)
    metrics, total_metrics = telemetry_service.query_history(
        db,
        start=since,
        end=utcnow(),
        limit=2000,
        offset=0,
    )
    anomalies = list(
        db.scalars(
            select(Anomaly)
            .where(Anomaly.detected_at >= since)
            .order_by(Anomaly.detected_at.desc())
            .limit(100)
        ).all()
    )
    events = list(
        db.scalars(
            select(ReliabilityEvent)
            .where(ReliabilityEvent.timestamp >= since)
            .order_by(ReliabilityEvent.timestamp.desc())
            .limit(100)
        ).all()
    )
    benchmarks = list(
        db.scalars(
            select(BenchmarkRun).order_by(BenchmarkRun.started_at.desc()).limit(20)
        ).all()
    )
    return {
        "title": title,
        "generated_at": utcnow().isoformat(),
        "window_hours": hours,
        "application": {"name": "WindowsPulse", "version": get_settings().version},
        "system": info,
        "utilization_summary": stats,
        "telemetry": {
            "sample_count": total_metrics,
            "returned_samples": len(metrics),
            "points": [
                {
                    "timestamp": row.timestamp.isoformat(),
                    "cpu_percent": row.cpu_percent,
                    "memory_percent": row.memory_percent,
                    "disk_percent": row.disk_percent,
                    "memory_available_mb": row.memory_available_mb,
                    "disk_free_gb": row.disk_free_gb,
                    "net_sent_kb_s": row.net_sent_kb_s,
                    "net_recv_kb_s": row.net_recv_kb_s,
                }
                for row in metrics
            ],
        },
        "anomalies": [
            {
                "id": row.id,
                "type": row.anomaly_type,
                "severity": row.severity,
                "metric": row.metric,
                "observed_value": row.observed_value,
                "threshold_value": row.threshold_value,
                "detected_at": row.detected_at.isoformat(),
                "explanation": row.explanation,
                "recommendation": row.recommendation,
            }
            for row in anomalies
        ],
        "reliability_events": [
            {
                "id": row.id,
                "event_id": row.event_id,
                "source": row.source,
                "severity": row.severity,
                "timestamp": row.timestamp.isoformat(),
                "description": row.description,
                "explanation": row.explanation,
            }
            for row in events
        ],
        "benchmarks": [
            {
                "id": row.id,
                "test_name": row.test_name,
                "status": row.status,
                "duration_seconds": row.duration_seconds,
                "started_at": row.started_at.isoformat(),
                "metrics": json.loads(row.metrics or "{}"),
                "environment": json.loads(row.environment or "{}"),
            }
            for row in benchmarks
        ],
        "recommendations": _recommendations(info, anomalies, events, stats),
        "limitations": [
            "Windows Event Log entries are only available when WindowsPulse runs on Windows.",
            "Telemetry retention is limited by the configured retention hours.",
            "Sampling every two seconds cannot capture sub-second spikes.",
        ],
    }


STYLE = {
    "title": ("Helvetica-Bold", 20, "#111827"),
    "h2": ("Helvetica-Bold", 13, "#0f3d63"),
    "body": ("Helvetica", 9, "#1f2937"),
    "small": ("Helvetica", 8, "#4b5563"),
}


def _pdf_styles():
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle

    return {
        "title": ParagraphStyle("title", fontName=STYLE["title"][0], fontSize=STYLE["title"][1],
                                textColor=colors.HexColor(STYLE["title"][2]), spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName=STYLE["h2"][0], fontSize=STYLE["h2"][1],
                             textColor=colors.HexColor(STYLE["h2"][2]), spaceBefore=14, spaceAfter=6),
        "body": ParagraphStyle("body", fontName=STYLE["body"][0], fontSize=STYLE["body"][1],
                               textColor=colors.HexColor(STYLE["body"][2]), leading=13),
        "small": ParagraphStyle("small", fontName=STYLE["small"][0], fontSize=STYLE["small"][1],
                                textColor=colors.HexColor(STYLE["small"][2]), leading=11),
    }


def write_pdf(path: Path, data: dict[str, Any]) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    styles = _pdf_styles()
    doc = SimpleDocTemplate(
        str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=data["title"], author="WindowsPulse",
    )
    story: list[Any] = []
    story.append(Paragraph(escape(data["title"]), styles["title"]))
    story.append(Paragraph("Understand. Monitor. Diagnose. Optimize.", styles["small"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Generated {escape(data['generated_at'])} &middot; window: last "
        f"{data['window_hours']} hours &middot; WindowsPulse {escape(data['application']['version'])}",
        styles["small"],
    ))

    def section(title: str) -> None:
        story.append(Paragraph(escape(title), styles["h2"]))

    def kv_table(pairs: list[tuple[str, Any]]) -> None:
        rows = [[Paragraph(escape(str(k)), styles["small"]),
                 Paragraph(escape(str(v if v is not None else "n/a")), styles["body"])] for k, v in pairs]
        table = Table(rows, colWidths=[55 * mm, 120 * mm])
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f4f6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(table)

    system = data["system"]
    section("System configuration")
    kv_table([
        ("Operating system", f"{system['os']['name']} {system['os']['version']}"),
        ("Build", system["os"].get("build") or "unavailable"),
        ("Hostname", system["os"]["hostname"]),
        ("Architecture", system["os"]["architecture"]),
        ("CPU", system["cpu"]["model"]),
        ("Logical / physical CPUs", f"{system['cpu']['logical_count']} / {system['cpu'].get('physical_count') or 'n/a'}"),
        ("Memory total", f"{system['memory']['total_gb']} GB"),
        ("Memory available", f"{system['memory']['available_gb']} GB"),
        ("Uptime (hours)", round((system.get("uptime_seconds") or 0) / 3600, 1)),
    ])

    section("Disk volumes")
    disk_rows = [["Mount", "Filesystem", "Total GB", "Free GB", "Used %"]]
    for disk in system["disks"]:
        disk_rows.append([
            disk["mountpoint"], disk["filesystem"],
            str(disk.get("total_gb", "n/a")), str(disk.get("free_gb", "n/a")),
            str(disk.get("percent", "n/a")),
        ])
    table = Table(disk_rows, colWidths=[45 * mm, 45 * mm, 28 * mm, 28 * mm, 28 * mm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5edf5")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)

    stats = data["utilization_summary"]
    section("Resource utilization summary")
    kv_table([
        ("Samples in window", stats.get("sample_count", 0)),
        ("Average CPU %", stats.get("cpu_avg")),
        ("Peak CPU %", stats.get("cpu_max")),
        ("Average memory %", stats.get("memory_avg")),
        ("Peak memory %", stats.get("memory_max")),
        ("Average disk %", stats.get("disk_avg")),
        ("Sampling interval (s)", stats.get("sample_interval_seconds")),
    ])

    section("Detected anomalies")
    if data["anomalies"]:
        for anomaly in data["anomalies"][:20]:
            story.append(Paragraph(
                f"<b>{escape(anomaly['severity'].upper())}</b> &middot; "
                f"{escape(anomaly['type'])} &middot; {escape(anomaly['detected_at'])}",
                styles["body"],
            ))
            story.append(Paragraph(escape(anomaly["explanation"]), styles["small"]))
            story.append(Spacer(1, 3))
    else:
        story.append(Paragraph("No anomalies were recorded in this window.", styles["body"]))

    section("Reliability events")
    if data["reliability_events"]:
        event_rows = [["Time", "Severity", "ID", "Source", "Description"]]
        for event in data["reliability_events"][:20]:
            event_rows.append([
                event["timestamp"][:19], event["severity"], str(event["event_id"]),
                Paragraph(escape(event["source"][:60]), styles["small"]),
                Paragraph(escape(event["description"][:260]), styles["small"]),
            ])
        table = Table(event_rows, colWidths=[32 * mm, 18 * mm, 12 * mm, 38 * mm, 75 * mm])
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5edf5")),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
    else:
        story.append(Paragraph(
            "No reliability events are stored for this window. On a non-Windows host the "
            "Event Log is not available, so none can be imported.", styles["body"]))

    section("Benchmark results")
    if data["benchmarks"]:
        for bench in data["benchmarks"][:10]:
            summary = ", ".join(f"{k}={v}" for k, v in list(bench["metrics"].items())[:5])
            story.append(Paragraph(
                f"{escape(bench['test_name'])} ({escape(bench['status'])}, "
                f"{bench['duration_seconds']} s): {escape(summary)}", styles["small"]))
            story.append(Spacer(1, 2))
    else:
        story.append(Paragraph("No benchmark runs are stored.", styles["body"]))

    story.append(PageBreak())
    section("Diagnostic recommendations")
    for item in data["recommendations"]:
        story.append(Paragraph(f"&bull; {escape(item)}", styles["body"]))
        story.append(Spacer(1, 3))

    section("Limitations")
    for item in data["limitations"]:
        story.append(Paragraph(f"&bull; {escape(item)}", styles["small"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "Generated from data collected on the host. This report does not include "
        "personal identifiers such as MAC addresses.", styles["small"]))

    doc.build(story)


def _unique_report_path(report_dir: Path, fmt: str) -> Path:
    """Build a collision-free report path even for reports created in the same second."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    extension = "json" if fmt == "json" else "pdf"
    candidate = report_dir / f"windowspulse_report_{stamp}.{extension}"
    counter = 1
    while candidate.exists():
        candidate = report_dir / f"windowspulse_report_{stamp}_{counter}.{extension}"
        counter += 1
    return candidate


def create_report(db: Session, fmt: str, title: str, hours: int) -> DiagnosticReport:
    data = build_report_data(db, hours=hours, title=title)
    report_dir = Path(get_settings().report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    path = _unique_report_path(report_dir, fmt)
    if fmt == "json":
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    else:
        write_pdf(path, data)
    summary = {
        "generated_at": data["generated_at"],
        "window_hours": hours,
        "anomaly_count": len(data["anomalies"]),
        "reliability_event_count": len(data["reliability_events"]),
        "benchmark_count": len(data["benchmarks"]),
        "telemetry_samples": data["telemetry"]["sample_count"],
        "host_os": data["system"]["os"]["name"],
    }
    row = DiagnosticReport(
        title=title,
        format=fmt,
        file_path=str(path),
        summary=json.dumps(summary),
        size_bytes=path.stat().st_size,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("report_created", extra={"id": row.id, "format": fmt, "size": row.size_bytes})
    return row


def query_reports(db: Session, limit: int = 50, offset: int = 0) -> tuple[list[DiagnosticReport], int]:
    total = db.scalar(select(func.count(DiagnosticReport.id))) or 0
    rows = db.scalars(
        select(DiagnosticReport).order_by(DiagnosticReport.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), int(total)


def recent_report_data_summary(db: Session) -> dict[str, Any]:
    return {
        "anomalies": len(recent_anomalies(db, limit=5)),
    }
