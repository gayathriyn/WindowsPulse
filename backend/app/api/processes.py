
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.collectors.processes import is_critical_process
from app.schemas.schemas import (
    PlatformSupport,
    ProcessDetailResponse,
    ProcessInfo,
    ProcessListResponse,
)
from app.services.monitor_service import monitor_service
from app.utils.platform_info import feature_support

router = APIRouter(prefix="/processes", tags=["processes"])

_SORT_KEYS = {
    "cpu": lambda p: (p.get("cpu_percent") or 0.0),
    "memory": lambda p: (p.get("memory_mb") or 0.0),
    "name": lambda p: (p.get("name") or "").lower(),
    "pid": lambda p: p.get("pid", 0),
}


@router.get("", response_model=ProcessListResponse, summary="Live process list")
def list_processes(
    search: str | None = Query(default=None, max_length=120),
    sort_by: Literal["cpu", "memory", "name", "pid"] = "cpu",
    order: Literal["asc", "desc"] = "desc",
    status: Literal["all", "running"] = "all",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> ProcessListResponse:
    # Reuse the process snapshot collected by the background monitor.
    processes = monitor_service.get_process_snapshot()

    if search:
        needle = search.strip().lower()
        processes = [
            p for p in processes
            if needle in p["name"].lower() or str(p["pid"]) == needle
        ]

    if status == "running":
        processes = [
            p for p in processes
            if (p.get("status") or "").lower() == "running"
        ]

    key = _SORT_KEYS[sort_by]
    processes.sort(key=key, reverse=(order == "desc"))

    total = len(processes)
    page = processes[offset:offset + limit]
    denied = sum(1 for p in processes if p.get("access_denied"))

    return ProcessListResponse(
        items=[ProcessInfo(**p) for p in page],
        total=total,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        order=order,
        platform=PlatformSupport(**feature_support()),
        access_denied_count=denied,
    )


@router.get("/{pid}", response_model=ProcessDetailResponse, summary="One process")
def get_process(pid: int) -> ProcessDetailResponse:
    if pid < 0:
        raise HTTPException(status_code=422, detail="PID must be zero or greater.")

    # Process details are still collected directly for freshness.
    entry, notes = monitor_service.process_collector.get_process(pid)

    if entry is None:
        raise HTTPException(
            status_code=404,
            detail=notes[0] if notes else "Process not found.",
        )

    entry["is_critical"] = (
        is_critical_process(entry["name"]) or entry.get("is_critical", False)
    )

    return ProcessDetailResponse(
        process=ProcessInfo(**entry),
        notes=notes,
        platform=PlatformSupport(**feature_support()),
    )
