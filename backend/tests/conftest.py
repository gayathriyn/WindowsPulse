"""Test configuration.

Uses a temporary SQLite database and disables the background monitor so tests
are deterministic. The app itself is imported after the environment is set, so
the engine and settings pick up the test values.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TMP_DIR = tempfile.mkdtemp(prefix="windowspulse_tests_")
os.environ["WINDOWSPULSE_DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR) / 'test.db'}"
os.environ["WINDOWSPULSE_MONITOR_ENABLED"] = "false"
os.environ["WINDOWSPULSE_REPORT_DIR"] = str(Path(_TMP_DIR) / "reports")
os.environ["WINDOWSPULSE_LOG_LEVEL"] = "WARNING"

from fastapi.testclient import TestClient  # noqa: E402

from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.settings_service import seed_default_settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def prepared_database():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_default_settings(db)
    yield


@pytest.fixture(scope="session")
def client(prepared_database):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clean_dynamic_tables():
    """Keep data between tests isolated without recreating the schema."""
    yield
    from sqlalchemy import delete

    from app.models.models import (
        Anomaly,
        BenchmarkRun,
        DiagnosticReport,
        ProcessSnapshot,
        ReliabilityEvent,
        SystemMetric,
    )

    with SessionLocal() as session:
        session.execute(delete(Anomaly))
        session.execute(delete(BenchmarkRun))
        session.execute(delete(DiagnosticReport))
        session.execute(delete(ProcessSnapshot))
        session.execute(delete(ReliabilityEvent))
        session.execute(delete(SystemMetric))
        session.commit()
