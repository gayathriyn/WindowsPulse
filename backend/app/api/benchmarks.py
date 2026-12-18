from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import BenchmarkRun
from app.schemas.schemas import (
    BenchmarkListResponse,
    BenchmarkRunOut,
    BenchmarkRunRequest,
)
from app.services.benchmark_service import (
    BenchmarkBusy,
    query_runs,
    run_benchmarks,
    serialize_run,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


@router.get("", response_model=BenchmarkListResponse, summary="Benchmark history")
def list_benchmarks(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> BenchmarkListResponse:
    rows, total = query_runs(db, limit, offset)
    return BenchmarkListResponse(
        items=[BenchmarkRunOut(**serialize_run(row)) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/run", response_model=list[BenchmarkRunOut], status_code=201, summary="Run benchmarks")
def run(payload: BenchmarkRunRequest, db: Session = Depends(get_db)) -> list[BenchmarkRunOut]:
    try:
        runs = run_benchmarks(db, payload.tests, payload.scale, payload.label)
    except BenchmarkBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("benchmark_request_failed")
        raise HTTPException(
            status_code=503,
            detail="Benchmark failed. Check the server logs for details.",
        ) from exc
    if not runs:
        raise HTTPException(status_code=422, detail="No benchmark test names were recognised.")
    return [BenchmarkRunOut(**serialize_run(row)) for row in runs]


@router.get("/compare", summary="Compare selected benchmark runs")
def compare(
    ids: str = Query(description="Comma-separated benchmark run IDs"),
    db: Session = Depends(get_db),
) -> dict:
    try:
        parsed = [int(item) for item in ids.split(",") if item.strip()]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="IDs must be comma-separated integers.") from exc
    if not parsed or len(parsed) > 10:
        raise HTTPException(status_code=422, detail="Provide between 1 and 10 IDs.")
    runs = [db.get(BenchmarkRun, item) for item in parsed]
    missing = [item for item, run in zip(parsed, runs) if run is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"Benchmark runs not found: {missing}")
    return {"runs": [serialize_run(run) for run in runs if run is not None]}


@router.get("/{run_id}", response_model=BenchmarkRunOut, summary="Benchmark run details")
def benchmark_detail(run_id: int, db: Session = Depends(get_db)) -> BenchmarkRunOut:
    row = db.get(BenchmarkRun, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found.")
    return BenchmarkRunOut(**serialize_run(row))
