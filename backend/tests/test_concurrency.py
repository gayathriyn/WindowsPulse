"""Thread-safety and concurrency tests for collectors, telemetry and monitor."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app.collectors.metrics import MetricCollector
from app.collectors.processes import ProcessCollector
from app.database.session import SessionLocal
from app.services import telemetry_service
from app.services.monitor_service import MonitorService
from app.utils.time_utils import utcnow
from tests.test_api_system import _sample


def test_metric_collector_is_safe_under_concurrent_collect_calls():
    collector = MetricCollector()

    def worker() -> dict:
        sample = collector.collect()
        return sample

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: worker(), range(40)))
    assert len(results) == 40
    for sample in results:
        assert sample["cpu_percent"] is None or 0 <= sample["cpu_percent"] <= 100
        assert sample["memory_percent"] is None or 0 <= sample["memory_percent"] <= 100
        assert sample["collection_status"] in ("ok", "partial", "failed")
        assert isinstance(sample["missing_metrics"], list)


def test_process_collector_concurrent_list_and_detail_are_safe():
    collector = ProcessCollector()
    import os

    def call(index: int):
        if index % 2 == 0:
            return len(collector.list_processes())
        entry, notes = collector.get_process(os.getpid())
        return 0 if entry is None else 1

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(call, range(18)))
    assert all(value >= 0 for value in results)
    assert any(value > 0 for value in results[0::2])


def test_concurrent_duplicate_store_keeps_exactly_one_row():
    timestamp = utcnow()
    barrier = threading.Barrier(8)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        sample = _sample(timestamp=timestamp, cpu_percent=float(index))
        with SessionLocal() as db:
            barrier.wait()
            try:
                telemetry_service.store_sample(db, sample)
                result = "stored"
            except telemetry_service.InvalidSample:
                result = "duplicate"
            except Exception as exc:  # database locked etc. must not crash the test silently
                result = f"error:{type(exc).__name__}"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert len(outcomes) == 8
    assert outcomes.count("stored") == 1, outcomes
    assert all(item in ("stored", "duplicate") for item in outcomes), outcomes
    with SessionLocal() as db:
        _rows, total = telemetry_service.query_history(
            db, timestamp - timedelta(seconds=1), timestamp + timedelta(seconds=1), 10, 0
        )
        assert total == 1


def test_parallel_reads_and_writes_stay_consistent():
    collector = MetricCollector()
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for _ in range(15):
                sample = collector.collect()
                with SessionLocal() as db:
                    telemetry_service.store_sample(db, sample)
                time.sleep(0.005)
        except BaseException as exc:  # pragma: no cover - surfaced by assertion
            errors.append(exc)

    def reader() -> None:
        try:
            for _ in range(30):
                with SessionLocal() as db:
                    telemetry_service.stats(db, hours=1)
                    telemetry_service.recent_samples(db, limit=10)
                time.sleep(0.003)
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [
        threading.Thread(target=writer),
        threading.Thread(target=writer),
        threading.Thread(target=reader),
        threading.Thread(target=reader),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not errors, errors
    with SessionLocal() as db:
        stats = telemetry_service.stats(db, hours=1)
        assert stats["sample_count"] >= 1
        assert stats["cpu_avg"] is None or 0 <= stats["cpu_avg"] <= 100


def test_monitor_start_from_many_threads_starts_one_worker(monkeypatch):
    service = MonitorService()
    service.enabled = True
    monkeypatch.setattr(service, "collect_once", lambda: None)
    barrier = threading.Barrier(6)

    def starter() -> None:
        barrier.wait()
        service.start()

    threads = [threading.Thread(target=starter) for _ in range(6)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        assert service._thread is not None
        assert service._thread.is_alive()
        assert service.running is True
    finally:
        service.stop(timeout=3.0)
    assert service.running is False


def test_cleanup_during_collection_does_not_break_reader():
    collector = MetricCollector()
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for _ in range(10):
                with SessionLocal() as db:
                    telemetry_service.store_sample(db, collector.collect())
                time.sleep(0.01)
        except BaseException as exc:
            errors.append(exc)

    def cleaner() -> None:
        try:
            for _ in range(5):
                with SessionLocal() as db:
                    telemetry_service.cleanup_expired(db, retention_hours=72)
                time.sleep(0.01)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=writer), threading.Thread(target=cleaner)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert not errors, errors
