from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.schemas import AppSettingsOut, AppSettingsUpdate, PlatformSupport
from app.services import settings_service
from app.utils.platform_info import feature_support

router = APIRouter(prefix="/settings", tags=["settings"])


def _current(db: Session) -> AppSettingsOut:
    return AppSettingsOut(
        sampling_interval_seconds=settings_service.effective_sampling_interval(db),
        retention_hours=settings_service.effective_retention_hours(db),
        thresholds=settings_service.get_thresholds(db),
        platform=PlatformSupport(**feature_support()),
    )


@router.get("", response_model=AppSettingsOut, summary="Current application settings")
def get_settings(db: Session = Depends(get_db)) -> AppSettingsOut:
    return _current(db)


@router.put("", response_model=AppSettingsOut, summary="Update settings and thresholds")
def update_settings(payload: AppSettingsUpdate, db: Session = Depends(get_db)) -> AppSettingsOut:
    settings_service.update_settings(db, payload)
    return _current(db)
