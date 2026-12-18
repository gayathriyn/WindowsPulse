"""Repeatable benchmark runner.

Each test does bounded work, records its configuration and the environment, and
stores measured results. Nothing here is a synthetic score: results are elapsed
time and throughput measured on the host.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import statistics
import tempfile
import threading
import time
import zlib
from typing import Any, Callable

import psutil
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.collectors.system_info import collect_system_info
from app.models.models import BenchmarkRun
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)

_run_lock = threading.Lock()


class BenchmarkBusy(RuntimeError):
    pass


def _environment() -> dict[str, Any]:
    info = collect_system_info()
    return {
        "os": info["os"]["name"],
        "os_version": info["os"]["version"],
        "os_build": info["os"]["build"],
        "architecture": info["os"]["architecture"],
        "hostname": info["os"]["hostname"],
        "cpu_model": info["cpu"]["model"],
        "logical_cpus": info["cpu"]["logical_count"],
        "physical_cpus": info["cpu"]["physical_count"],
        "memory_total_gb": info["memory"]["total_gb"],
        "python_version": platform.python_version(),
        "psutil_version": psutil.__version__,
        "is_windows": info["os"]["is_windows"],
    }


def _cpu_benchmark(scale: int) -> dict[str, Any]:
    iterations = 250_000 * scale
    digest = hashlib.sha256(b"windowspulse").digest()
    started = time.perf_counter()
    for _ in range(iterations):
        digest = hashlib.sha256(digest).digest()
    duration = time.perf_counter() - started
    return {
        "iterations": iterations,
        "sha256_chain_ops_per_second": round(iterations / duration, 1) if duration else None,
        "duration_seconds": round(duration, 4),
        "final_digest_prefix": digest.hex()[:16],
    }


def _memory_benchmark(scale: int) -> dict[str, Any]:
    chunk_count = 32 * scale
    chunk_size = 4 * 1024 * 1024
    total_mb = chunk_count * chunk_size / (1024 ** 2)
    started = time.perf_counter()
    blocks: list[bytearray] = []
    for index in range(chunk_count):
        block = bytearray(chunk_size)
        block[::4096] = bytes([(index % 251) + 1]) * len(block[::4096])
        blocks.append(block)
    write_duration = time.perf_counter() - started
    # crc32 reads every byte of every block in C, so the read rate reflects a
    # full pass over the allocated memory instead of touching two bytes per block.
    checksum = 0
    started = time.perf_counter()
    for block in blocks:
        checksum = zlib.crc32(block, checksum)
    read_duration = time.perf_counter() - started
    blocks.clear()
    return {
        "allocated_mb": round(total_mb, 1),
        "write_mb_per_second": round(total_mb / write_duration, 1) if write_duration else None,
        "read_mb_per_second": round(total_mb / read_duration, 1) if read_duration else None,
        "allocation_seconds": round(write_duration, 4),
        "read_seconds": round(read_duration, 4),
        "checksum": checksum,
    }


def _file_io_benchmark(scale: int) -> dict[str, Any]:
    size_mb = 16 * scale
    chunk = 1024 * 1024
    handle = tempfile.NamedTemporaryFile(prefix="windowspulse_bench_", suffix=".bin", delete=False)
    path = handle.name
    try:
        started = time.perf_counter()
        for _ in range(size_mb):
            handle.write(os.urandom(chunk))
        handle.flush()
        os.fsync(handle.fileno())
        write_duration = time.perf_counter() - started
        handle.close()

        started = time.perf_counter()
        read_bytes = 0
        with open(path, "rb", buffering=0) as reader:
            while True:
                block = reader.read(chunk)
                if not block:
                    break
                read_bytes += len(block)
        read_duration = time.perf_counter() - started
    finally:
        try:
            if not handle.closed:
                handle.close()
        finally:
            try:
                os.unlink(path)
            except OSError:
                logger.warning("benchmark_temp_delete_failed", extra={"path": path})
    return {
        "file_size_mb": size_mb,
        "write_mb_per_second": round(size_mb / write_duration, 1) if write_duration else None,
        "read_mb_per_second": round(read_bytes / (1024 ** 2) / read_duration, 1) if read_duration else None,
        "write_seconds": round(write_duration, 4),
        "read_seconds": round(read_duration, 4),
        "fsync_used": True,
        "temp_directory": tempfile.gettempdir(),
    }


def _api_latency_benchmark(_scale: int) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    samples: list[float] = []
    statuses: list[int] = []
    for _ in range(20):
        started = time.perf_counter()
        response = client.get("/api/health")
        samples.append((time.perf_counter() - started) * 1000)
        statuses.append(response.status_code)
    ordered = sorted(samples)
    p95_index = max(0, int(round(0.95 * (len(ordered) - 1))))
    return {
        "requests": len(samples),
        "endpoint": "GET /api/health",
        "median_ms": round(statistics.median(samples), 2),
        "p95_ms": round(ordered[p95_index], 2),
        "min_ms": round(min(samples), 2),
        "max_ms": round(max(samples), 2),
        "status_codes": sorted(set(statuses)),
        "note": "Measured in-process with the FastAPI test client; excludes network.",
    }


_TESTS: dict[str, Callable[[int], dict[str, Any]]] = {
    "cpu": _cpu_benchmark,
    "memory": _memory_benchmark,
    "file_io": _file_io_benchmark,
    "api_latency": _api_latency_benchmark,
}


def run_benchmarks(
    db: Session, tests: list[str], scale: int = 1, label: str = ""
) -> list[BenchmarkRun]:
    if not _run_lock.acquire(blocking=False):
        raise BenchmarkBusy("Another benchmark run is in progress. Try again when it finishes.")
    created: list[BenchmarkRun] = []
    try:
        environment = _environment()
        for test_name in tests:
            runner = _TESTS.get(test_name)
            if runner is None:
                continue
            started_at = utcnow()
            configuration = {"scale": scale, "label": label or None}
            started = time.perf_counter()
            status = "completed"
            error: str | None = None
            metrics: dict[str, Any] = {}
            try:
                metrics = runner(scale)
                metrics["host_cpu_percent"] = psutil.cpu_percent(interval=None)
                metrics["host_memory_percent"] = psutil.virtual_memory().percent
            except Exception as exc:
                status = "failed"
                error = f"{type(exc).__name__}: {exc}"
                logger.exception("benchmark_failed", extra={"test": test_name})
            duration = time.perf_counter() - started
            run = BenchmarkRun(
                test_name=test_name,
                configuration=json.dumps(configuration),
                environment=json.dumps(environment),
                metrics=json.dumps(metrics),
                started_at=started_at,
                finished_at=utcnow(),
                duration_seconds=round(duration, 4),
                status=status,
                error_message=error,
            )
            db.add(run)
            created.append(run)
        db.commit()
        for run in created:
            db.refresh(run)
        return created
    except Exception:
        db.rollback()
        raise
    finally:
        _run_lock.release()


def serialize_run(run: BenchmarkRun) -> dict[str, Any]:
    def load(value: str | None) -> dict[str, Any]:
        try:
            return json.loads(value) if value else {}
        except json.JSONDecodeError:
            return {}

    return {
        "id": run.id,
        "test_name": run.test_name,
        "configuration": load(run.configuration),
        "environment": load(run.environment),
        "metrics": load(run.metrics),
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "duration_seconds": run.duration_seconds,
        "status": run.status,
        "error_message": run.error_message,
    }


def query_runs(db: Session, limit: int, offset: int) -> tuple[list[BenchmarkRun], int]:
    total = db.scalar(select(func.count(BenchmarkRun.id))) or 0
    rows = db.scalars(
        select(BenchmarkRun).order_by(BenchmarkRun.started_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), int(total)
