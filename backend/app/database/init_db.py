"""Reproducible database initialisation.

No migration tool is required for the first version: `create_all` builds the
schema idempotently and seed settings give every install the same defaults.
Alembic can be adopted later; the model layer is unchanged.
"""

from __future__ import annotations

import logging

from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models import models  # noqa: F401  (register models with Base.metadata)
from app.services.settings_service import seed_default_settings

logger = logging.getLogger(__name__)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_default_settings(db)
    logger.info("database_initialised")
