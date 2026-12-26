"""Pydantic schemas for operational reports and schedules."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ReportTemplateOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    key: str
    name: str
    description: str
    default_cadence: str = Field(..., alias="defaultCadence")
    admin_only: bool = Field(default=False, alias="adminOnly")


class ReportGenerateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    template_key: str = Field(..., alias="templateKey")
    format: str = Field(default="json")  # "csv" | "json" | "printable"
    source_mode: Optional[str] = Field(default="simulation", alias="sourceMode")
    start_date: Optional[dt.datetime] = Field(default=None, alias="startDate")
    end_date: Optional[dt.datetime] = Field(default=None, alias="endDate")


class ReportGenerateOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    template_key: str = Field(..., alias="templateKey")
    title: str
    format: str
    source_mode: str = Field(..., alias="sourceMode")
    source_badge: str = Field(..., alias="sourceBadge")
    generated_at: dt.datetime = Field(..., alias="generatedAt")
    row_count: int = Field(..., alias="rowCount")
    summary: Dict[str, Any] = Field(default_factory=dict)
    columns: List[str] = Field(default_factory=list)
    rows: List[Dict[str, Any]] = Field(default_factory=list)


class ReportScheduleCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    template_key: str = Field(..., alias="templateKey")
    title: Optional[str] = None
    format: str = Field(default="csv")
    cadence: str = Field(default="weekly")
    source_mode: str = Field(default="simulation", alias="sourceMode")


class ReportScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    schedule_id: str = Field(..., alias="scheduleId")
    template_key: str = Field(..., alias="templateKey")
    title: str
    format: str
    cadence: str
    source_mode: str = Field(..., alias="sourceMode")
    enabled: bool
    last_run_at: Optional[dt.datetime] = Field(default=None, alias="lastRunAt")
    created_at: dt.datetime = Field(..., alias="createdAt")
