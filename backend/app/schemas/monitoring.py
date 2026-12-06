"""Pydantic schemas for monitoring metrics and telemetry intelligence."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class MetricSampleBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    source: str = Field(..., max_length=120)
    metric: str = Field(..., max_length=64)
    value: float
    unit: Optional[str] = None
    recorded_at: Optional[dt.datetime] = Field(default=None, alias="recordedAt")
    provider: Optional[str] = Field(default=None, max_length=32)
    resource_id: Optional[str] = Field(default=None, alias="resourceId", max_length=120)
    resource_type: Optional[str] = Field(default=None, alias="resourceType", max_length=32)
    collected_at: Optional[dt.datetime] = Field(default=None, alias="collectedAt")


class MetricSampleCreate(MetricSampleBase):
    pass


class MetricSampleOut(MetricSampleBase):
    id: int

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class MetricSeries(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    metric: str
    points: List[MetricSampleOut]


class MetricTimelinePoint(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    t: str
    cpu: Optional[float] = None
    memory: Optional[float] = None
    network: Optional[float] = None
    storage: Optional[float] = None


class MetricTimelineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    series: str
    points: List[MetricTimelinePoint]
    has_data: bool = Field(default=True, alias="hasData")
    provenance: str = Field(default="live", alias="provenance")
    source_mode: str = Field(default="all", alias="sourceMode")
    source_badge: str = Field(default="MIXED SOURCES", alias="sourceBadge")
    providers: List[str] = Field(default_factory=list)


class TelemetryStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    total_samples: int = Field(..., alias="totalSamples")
    active_connections: int = Field(..., alias="activeConnections")
    last_ingestion_at: Optional[dt.datetime] = Field(default=None, alias="lastIngestionAt")
    is_stale: bool = Field(default=False, alias="isStale")
    providers: List[str] = Field(default_factory=list)
    summary_stats: Dict[str, Any] = Field(default_factory=dict, alias="summaryStats")


class HistoricalSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    period_hours: int = Field(..., alias="periodHours")
    stats: Dict[str, Any]
    has_data: bool = Field(..., alias="hasData")
    provenance: str
    source_mode: str = Field(default="all", alias="sourceMode")
    source_badge: str = Field(default="MIXED SOURCES", alias="sourceBadge")
