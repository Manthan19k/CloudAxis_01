from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from app.services.dashboard_service import DashboardService
from app.schemas.health import DashboardSummary, CapacityForecastResponse
from app.schemas.user import UserOut
from app.dependencies import (
    get_server_repo, get_vm_repo, get_storage_repo, get_network_repo,
    get_alert_repo, get_inventory_repo, get_monitoring_repo,
    require_authenticated,
)


router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def get_dashboard_service(
    server_repo = Depends(get_server_repo),
    vm_repo = Depends(get_vm_repo),
    storage_repo = Depends(get_storage_repo),
    network_repo = Depends(get_network_repo),
    alert_repo = Depends(get_alert_repo),
    inventory_repo = Depends(get_inventory_repo),
    monitoring_repo = Depends(get_monitoring_repo),
) -> DashboardService:
    return DashboardService(
        server_repo=server_repo,
        vm_repo=vm_repo,
        storage_repo=storage_repo,
        network_repo=network_repo,
        alert_repo=alert_repo,
        inventory_repo=inventory_repo,
        monitoring_repo=monitoring_repo,
    )


@router.get("/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await dashboard_service.get_dashboard_summary(
        provider=provider, source_mode=source_mode
    )


@router.get("/forecast", response_model=CapacityForecastResponse)
async def get_capacity_forecast(
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await dashboard_service.get_capacity_forecast(
        provider=provider, source_mode=source_mode
    )
