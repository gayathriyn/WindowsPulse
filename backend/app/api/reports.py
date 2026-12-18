from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.models.models import DiagnosticReport
from app.schemas.schemas import (
    ReportGenerateRequest,
    ReportListResponse,
    ReportOut,
)
from app.services.report_service import create_report, query_reports

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["reports"])


def _to_out(row: DiagnosticReport) -> ReportOut:
    try:
        summary = json.loads(row.summary or "{}")
    except json.JSONDecodeError:
        summary = {}
    return ReportOut(
        id=row.id,
        title=row.title,
        format=row.format,
        size_bytes=row.size_bytes,
        created_at=row.created_at,
        summary=summary,
    )


@router.get("", response_model=ReportListResponse, summary="Generated reports")
def list_reports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ReportListResponse:
    rows, total = query_reports(db, limit, offset)
    return ReportListResponse(items=[_to_out(row) for row in rows], total=total)


@router.post("/generate", response_model=ReportOut, status_code=201, summary="Generate a report")
def generate(payload: ReportGenerateRequest, db: Session = Depends(get_db)) -> ReportOut:
    try:
        row = create_report(db, payload.format, payload.title, payload.hours)
    except Exception as exc:
        logger.exception("report_generation_failed", extra={"format": payload.format})
        raise HTTPException(
            status_code=500,
            detail="Report generation failed. Check the server logs for details.",
        ) from exc
    return _to_out(row)


@router.get("/{report_id}", response_model=ReportOut, summary="Report metadata")
def report_detail(report_id: int, db: Session = Depends(get_db)) -> ReportOut:
    row = db.get(DiagnosticReport, report_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return _to_out(row)


@router.get("/{report_id}/download", summary="Download a report file")
def download(report_id: int, db: Session = Depends(get_db)) -> FileResponse:
    row = db.get(DiagnosticReport, report_id)
    if row is None or not row.file_path:
        raise HTTPException(status_code=404, detail="Report not found.")
    path = Path(row.file_path).resolve()
    allowed_dir = Path(get_settings().report_dir).resolve()
    if not path.is_file() or allowed_dir not in path.parents:
        raise HTTPException(status_code=404, detail="Report file is missing.")
    media = "application/pdf" if row.format == "pdf" else "application/json"
    return FileResponse(path, media_type=media, filename=path.name)
