"""WindowsPulse FastAPI application."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.router import api_router
from app.config import get_settings
from app.database.init_db import init_db
from app.services.monitor_service import monitor_service
from app.utils.logging_config import configure_logging
from app.utils.platform_info import feature_support

logger = logging.getLogger(__name__)
settings = get_settings()
configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("app_starting", extra={"version": settings.version, "environment": settings.environment})
    app.state.db_ready = False
    try:
        init_db()
        app.state.db_ready = True
    except Exception:
        logger.exception("database_initialisation_failed")
    # The collector thread is a daemon and owns its own DB sessions.
    if settings.monitor_enabled and app.state.db_ready:
        monitor_service.start()
    else:
        logger.info("monitor_not_started", extra={"enabled": settings.monitor_enabled, "db_ready": app.state.db_ready})
    try:
        yield
    finally:
        monitor_service.stop()
        logger.info("app_stopped")


app = FastAPI(
    title="WindowsPulse API",
    version=settings.version,
    description=(
        "Windows system performance and reliability telemetry API. "
        "Reads real metrics from the host through psutil and the Windows Event Log."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging(request: Request, call_next):  # type: ignore[no-untyped-def]
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request_failed", extra={
            "request_id": request_id, "method": request.method, "path": request.url.path,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        })
        raise
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info("request", extra={
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": duration_ms,
    })
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return 422 without echoing raw input.

    The default FastAPI handler embeds the rejected input. If that input holds
    NaN or Infinity (valid to Python's JSON parser), JSON encoding crashes and a
    client mistake becomes a 500. This handler keeps only safe fields.
    """
    errors: list[dict[str, object]] = []
    for error in exc.errors():
        errors.append(
            {
                "type": str(error.get("type", "value_error")),
                "loc": [str(part) for part in error.get("loc", ())],
                "msg": str(error.get("msg", "Invalid value")),
            }
        )
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.exception("database_request_failed")
    return JSONResponse(
        status_code=503,
        content={"detail": "The database is temporarily unavailable. The API stays online; retry shortly."},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_error")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check the server logs for details."},
    )


app.include_router(api_router, prefix="/api")


@app.get("/", tags=["meta"], summary="Service index")
def index() -> dict:
    return {
        "name": settings.app_name,
        "version": settings.version,
        "tagline": "Understand. Monitor. Diagnose. Optimize.",
        "docs": "/docs",
        "health": "/api/health",
        "platform": feature_support(),
        "server_time": datetime.now(timezone.utc),
    }
