from __future__ import annotations

import datetime as dt
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.dependencies import (
    get_connection_repo,
    get_monitoring_repo,
    require_authenticated,
    require_engineer_or_admin,
)
from app.schemas.monitoring import (
    HistoricalSummaryResponse,
    MetricSampleCreate,
    MetricSampleOut,
    MetricTimelineResponse,
    TelemetryStatusResponse,
)
from app.schemas.user import UserOut
from app.services.monitoring_service import MonitoringService

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


def get_monitoring_service(
    monitoring_repo=Depends(get_monitoring_repo),
    connection_repo=Depends(get_connection_repo),
) -> MonitoringService:
    return MonitoringService(monitoring_repo=monitoring_repo, connection_repo=connection_repo)


@router.post("/", response_model=MetricSampleOut, status_code=status.HTTP_201_CREATED)
async def create_metric(
    metric_data: MetricSampleCreate,
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    return await monitoring_service.create_metric(metric_data)


@router.get("/device/{device_id}", response_model=List[MetricSampleOut])
async def list_metrics_by_device(
    device_id: str,
    skip: int = 0,
    limit: int = 100,
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.list_metrics_by_device(
        device_id, skip=skip, limit=min(limit, 500), provider=provider, source_mode=source_mode
    )


@router.get("/recent", response_model=List[MetricSampleOut])
async def list_recent_metrics(
    hours: int = 24,
    skip: int = 0,
    limit: int = 100,
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.list_recent_metrics(
        hours=hours, skip=skip, limit=min(limit, 500), provider=provider, source_mode=source_mode
    )


@router.get("/samples", response_model=List[MetricSampleOut])
async def query_metric_samples(
    source: Optional[str] = None,
    metric: Optional[str] = None,
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    connection_id: Optional[int] = Query(default=None, alias="connectionId"),
    resource_type: Optional[str] = Query(default=None, alias="resourceType"),
    resource_id: Optional[str] = Query(default=None, alias="resourceId"),
    start_time: Optional[dt.datetime] = Query(default=None, alias="startTime"),
    end_time: Optional[dt.datetime] = Query(default=None, alias="endTime"),
    skip: int = 0,
    limit: int = Query(default=100, le=1000),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.query_metrics(
        source=source,
        metric=metric,
        provider=provider,
        source_mode=source_mode,
        connection_id=connection_id,
        resource_type=resource_type,
        resource_id=resource_id,
        start_time=start_time,
        end_time=end_time,
        skip=skip,
        limit=limit,
    )


@router.get("/timeline", response_model=MetricTimelineResponse)
async def get_metric_timeline(
    hours: int = Query(default=24, ge=1, le=720),
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.get_timeline(
        hours=hours, provider=provider, source_mode=source_mode
    )


@router.get("/status", response_model=TelemetryStatusResponse)
async def get_telemetry_status(
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.get_telemetry_status(
        provider=provider, source_mode=source_mode
    )


@router.get("/history", response_model=HistoricalSummaryResponse)
async def get_historical_summary(
    hours: int = Query(default=24, ge=1, le=720),
    provider: Optional[str] = Query(default=None),
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    monitoring_service: MonitoringService = Depends(get_monitoring_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await monitoring_service.get_historical_summary(
        hours=hours, provider=provider, source_mode=source_mode
    )
