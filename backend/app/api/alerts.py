from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.services.alert_service import AlertService
from app.schemas.alert import AlertCreate, AlertUpdate, AlertOut, AlertListResponse
from app.schemas.user import UserOut
from app.dependencies import (
    get_alert_repo,
    require_authenticated,
    require_engineer_or_admin,
    require_operational_write,
)


router = APIRouter(prefix="/alerts", tags=["alerts"])


def get_alert_service(alert_repo = Depends(get_alert_repo)) -> AlertService:
    return AlertService(alert_repo)


@router.get("/", response_model=AlertListResponse)
async def list_alerts(
    skip: int = 0,
    limit: int = 100,
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_authenticated),
):
    alerts = await alert_service.list_alerts(
        skip=skip, limit=limit, provider=provider, source_mode=source_mode
    )
    return AlertListResponse(
        items=alerts,
        total=len(alerts),
        page=skip // limit + 1 if limit > 0 else 1,
        page_size=limit,
        pages=1
    )


@router.get("/{alert_id}", response_model=AlertOut)
async def get_alert(
    alert_id: str,
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_authenticated),
):
    if alert_id.isdigit():
        alert = await alert_service.get_alert(int(alert_id))
    else:
        alert = await alert_service.get_alert_by_alert_id(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
async def create_alert(
    alert_data: AlertCreate,
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    return await alert_service.create_alert(alert_data)


@router.put("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: str,
    alert_data: AlertUpdate,
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_operational_write),
):
    numeric_id = int(alert_id) if alert_id.isdigit() else None
    if numeric_id is None:
        existing = await alert_service.get_alert_by_alert_id(alert_id)
        numeric_id = existing.id if existing else None
    if numeric_id is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert = await alert_service.update_alert(numeric_id, alert_data)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert(
    alert_id: str,
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    numeric_id = int(alert_id) if alert_id.isdigit() else None
    if numeric_id is None:
        existing = await alert_service.get_alert_by_alert_id(alert_id)
        numeric_id = existing.id if existing else None
    if numeric_id is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    success = await alert_service.delete_alert(numeric_id)
    if not success:
        raise HTTPException(status_code=404, detail="Alert not found")
    return None


@router.get("/severity/{severity}", response_model=AlertListResponse)
async def list_alerts_by_severity(
    severity: str,
    skip: int = 0,
    limit: int = 100,
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    alert_service: AlertService = Depends(get_alert_service),
    current_user: UserOut = Depends(require_authenticated),
):
    alerts = await alert_service.list_alerts_by_severity(
        severity, skip=skip, limit=limit, provider=provider, source_mode=source_mode
    )
    return AlertListResponse(
        items=alerts,
        total=len(alerts),
        page=skip // limit + 1 if limit > 0 else 1,
        page_size=limit,
        pages=1
    )
