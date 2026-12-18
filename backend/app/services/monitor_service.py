
"""Background monitoring engine.

Metric sampling runs independently from slow process enumeration.
Process snapshots are collected by a separate daemon worker, cached in
memory for API requests, and persisted using their own database session.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any

from sqlalchemy import text

from app.collectors.metrics import MetricCollector
from app.collectors.processes import ProcessCollector
from app.config import get_settings
from app.database.session import SessionLocal
from app.services import settings_service, telemetry_service
from app.services.anomaly_service import evaluate_and_store
from app.utils.time_utils import utcnow

logger = logging.getLogger(__name__)


class MonitorService:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

        self._process_worker_lock = threading.Lock()
        self._process_worker: threading.Thread | None = None
        self._background_mode = False

        # Complete in-memory process snapshot shared by API requests.
        self._process_snapshot_lock = threading.Lock()
        self._process_snapshot: list[dict[str, Any]] | None = None
        self._process_snapshot_at = 0.0

        self.metric_collector = MetricCollector()
        self.process_collector = ProcessCollector()

        self.running = False
        self.enabled = get_settings().monitor_enabled
        self.started_at: datetime | None = None
        self.last_sample_at: datetime | None = None
        self.samples_collected = 0
        self.consecutive_errors = 0
        self.last_error: str | None = None
        self.interval = get_settings().sampling_interval_seconds

        self._last_process_snapshot = 0.0
        self._last_cleanup = 0.0

    # ------------------------------------------------------------- lifecycle

    def start(self) -> None:
        with self._lock:
            if not self.enabled or (
                self._thread is not None and self._thread.is_alive()
            ):
                return

            self._stop.clear()
            self._background_mode = True

            thread = threading.Thread(
                target=self._run,
                name="windowspulse-monitor",
                daemon=True,
            )
            self._thread = thread
            self.running = True
            self.started_at = utcnow()

            try:
                thread.start()
            except Exception:
                self._thread = None
                self.running = False
                self._background_mode = False
                logger.exception("monitor_start_failed")
                raise

        logger.info("monitor_started", extra={"interval": self.interval})

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            self._stop.set()
            thread = self._thread

        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

        with self._lock:
            if thread is not None and thread.is_alive():
                logger.warning(
                    "monitor_stop_timed_out",
                    extra={"timeout": timeout},
                )
                return

            self.running = False
            self._thread = None
            self._background_mode = False

        # The process worker is deliberately not joined here.
        # A Windows process scan can take several seconds.
        logger.info(
            "monitor_stopped",
            extra={"samples": self.samples_collected},
        )

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "enabled": self.enabled,
            "sampling_interval_seconds": self.interval,
            "started_at": self.started_at,
            "last_sample_at": self.last_sample_at,
            "samples_collected": self.samples_collected,
            "consecutive_errors": self.consecutive_errors,
            "last_error": self.last_error,
        }

    # ---------------------------------------------------------- process cache

    def _publish_process_snapshot(
        self, processes: list[dict[str, Any]]
    ) -> None:
        """Publish a complete process snapshot for API consumers."""
        snapshot = [dict(item) for item in processes]

        with self._process_snapshot_lock:
            self._process_snapshot = snapshot
            self._process_snapshot_at = time.monotonic()

    def get_process_snapshot(self) -> list[dict[str, Any]]:
        """Return the latest complete process snapshot.

        The first call performs a scan if the background worker has not
        produced a snapshot yet. Later API calls reuse the cached snapshot.
        """
        with self._process_snapshot_lock:
            if self._process_snapshot is not None:
                return [dict(item) for item in self._process_snapshot]

            # Serialize initialization so simultaneous first requests
            # do not each trigger their own process scan.
            processes = self.process_collector.list_processes()
            self._process_snapshot = [dict(item) for item in processes]
            self._process_snapshot_at = time.monotonic()

            return [dict(item) for item in self._process_snapshot]

    # ----------------------------------------------------------------- loop

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                started = time.monotonic()

                try:
                    self.collect_once()
                except Exception:
                    logger.exception(
                        "monitor_cycle_failed",
                        extra={"error": self.last_error},
                    )

                elapsed = time.monotonic() - started

                try:
                    with SessionLocal() as db:
                        interval = settings_service.effective_sampling_interval(db)
                except Exception as exc:
                    logger.warning(
                        "monitor_interval_read_failed",
                        extra={"error": f"{type(exc).__name__}: {exc}"},
                    )
                    interval = self.interval

                self.interval = interval
                self._stop.wait(max(0.25, interval - elapsed))

        finally:
            with self._lock:
                self.running = False
                self._thread = None
                self._background_mode = False

            logger.info(
                "monitor_thread_exited",
                extra={"samples": self.samples_collected},
            )

    # --------------------------------------------------------- process worker

    def _start_process_snapshot_worker(self) -> None:
        """Start at most one process snapshot worker."""
        with self._process_worker_lock:
            if (
                self._process_worker is not None
                and self._process_worker.is_alive()
            ):
                return

            worker = threading.Thread(
                target=self._collect_process_snapshot,
                name="windowspulse-process-snapshot",
                daemon=True,
            )
            self._process_worker = worker

            try:
                worker.start()
            except Exception:
                self._process_worker = None
                logger.exception("process_snapshot_worker_start_failed")

    def _collect_process_snapshot(self) -> None:
        """Collect, publish and persist a complete process snapshot."""
        try:
            processes = self.process_collector.list_processes()

            # Publish immediately so API requests do not wait for DB writes.
            self._publish_process_snapshot(processes)

            with SessionLocal() as db:
                telemetry_service.store_process_snapshots(db, processes)

            self._last_process_snapshot = time.monotonic()

            logger.debug(
                "process_snapshot_stored",
                extra={"process_count": len(processes)},
            )

        except Exception:
            logger.exception("process_snapshot_worker_failed")

    # ------------------------------------------------------------ collection

    def collect_once(self) -> dict[str, Any] | None:
        """Run one collection cycle and update error counters on failure."""
        try:
            return self._collect_cycle()
        except Exception as exc:
            self.consecutive_errors += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            raise

    def _collect_cycle(self) -> dict[str, Any] | None:
        sample = self.metric_collector.collect()

        now_mono = time.monotonic()
        process_interval = get_settings().process_snapshot_interval_seconds

        if now_mono - self._last_process_snapshot >= process_interval:
            if self._background_mode:
                # Never block metric sampling on Windows process enumeration.
                self._start_process_snapshot_worker()
            else:
                # Direct collect_once() remains deterministic for tests.
                try:
                    processes = self.process_collector.list_processes()
                except Exception:
                    logger.exception("process_snapshot_collection_failed")
                else:
                    self._publish_process_snapshot(processes)

                    with SessionLocal() as process_db:
                        try:
                            telemetry_service.store_process_snapshots(
                                process_db,
                                processes,
                            )
                            self._last_process_snapshot = time.monotonic()
                        except Exception:
                            logger.exception("process_snapshot_failed")
                            process_db.rollback()

        stored = None

        with SessionLocal() as db:
            try:
                try:
                    stored = telemetry_service.store_sample(db, sample)

                    if stored is not None:
                        self.samples_collected += 1
                        self.last_sample_at = stored.timestamp
                        self.consecutive_errors = 0
                        self.last_error = None

                except telemetry_service.InvalidSample as exc:
                    logger.warning(
                        "telemetry_sample_rejected",
                        extra={"error": str(exc)},
                    )

                if stored is not None:
                    recent = telemetry_service.recent_samples(db, limit=40)
                    evaluate_and_store(db, recent, now=stored.timestamp)

                cleanup_now = time.monotonic()

                if (
                    cleanup_now - self._last_cleanup
                    >= get_settings().cleanup_interval_seconds
                ):
                    retention = settings_service.effective_retention_hours(db)
                    telemetry_service.cleanup_expired(db, retention)
                    self._last_cleanup = cleanup_now

            except Exception:
                logger.exception("monitor_database_failed")
                raise

        return {
            "timestamp": stored.timestamp if stored else sample.get("timestamp"),
            "collection_status": sample.get("collection_status"),
            "missing_metrics": sample.get("missing_metrics"),
        }

    # -------------------------------------------------------------- health

    def check_database(self) -> tuple[bool, str | None]:
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            return True, None
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"


monitor_service = MonitorService()
