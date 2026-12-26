"""Pydantic schemas for workspace settings."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: Optional[int] = None
    workspace_name: str = Field(..., alias="workspaceName")
    support_email: Optional[str] = Field(default=None, alias="supportEmail")
    alert_cpu_threshold: float = Field(..., alias="alertCpuThreshold")
    alert_memory_threshold: float = Field(..., alias="alertMemoryThreshold")
    alert_storage_threshold: float = Field(..., alias="alertStorageThreshold")
    alert_temperature_threshold: float = Field(..., alias="alertTemperatureThreshold")
    collection_interval_seconds: int = Field(..., alias="collectionIntervalSeconds")
    telemetry_retention_days: int = Field(..., alias="telemetryRetentionDays")
    simulation_enabled: bool = Field(..., alias="simulationEnabled")
    enforce_sso: bool = Field(..., alias="enforceSso")
    require_mfa: bool = Field(..., alias="requireMfa")
    rotate_api_keys_quarterly: bool = Field(..., alias="rotateApiKeysQuarterly")
    snapshot_cadence_hours: int = Field(..., alias="snapshotCadenceHours")
    smtp_host: Optional[str] = Field(default=None, alias="smtpHost")
    smtp_port: int = Field(default=587, alias="smtpPort")
    smtp_from_address: Optional[str] = Field(default=None, alias="smtpFromAddress")
    has_smtp_password: bool = Field(default=False, alias="hasSmtpPassword")
    updated_at: Optional[dt.datetime] = Field(default=None, alias="updatedAt")


class WorkspaceSettingsUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    workspace_name: Optional[str] = Field(default=None, min_length=1, max_length=120, alias="workspaceName")
    support_email: Optional[str] = Field(default=None, max_length=255, alias="supportEmail")
    alert_cpu_threshold: Optional[float] = Field(default=None, ge=1.0, le=100.0, alias="alertCpuThreshold")
    alert_memory_threshold: Optional[float] = Field(default=None, ge=1.0, le=100.0, alias="alertMemoryThreshold")
    alert_storage_threshold: Optional[float] = Field(default=None, ge=1.0, le=100.0, alias="alertStorageThreshold")
    alert_temperature_threshold: Optional[float] = Field(default=None, ge=20.0, le=120.0, alias="alertTemperatureThreshold")
    collection_interval_seconds: Optional[int] = Field(default=None, ge=5, le=3600, alias="collectionIntervalSeconds")
    telemetry_retention_days: Optional[int] = Field(default=None, ge=1, le=3650, alias="telemetryRetentionDays")
    simulation_enabled: Optional[bool] = Field(default=None, alias="simulationEnabled")
    enforce_sso: Optional[bool] = Field(default=None, alias="enforceSso")
    require_mfa: Optional[bool] = Field(default=None, alias="requireMfa")
    rotate_api_keys_quarterly: Optional[bool] = Field(default=None, alias="rotateApiKeysQuarterly")
    snapshot_cadence_hours: Optional[int] = Field(default=None, ge=1, le=168, alias="snapshotCadenceHours")
    smtp_host: Optional[str] = Field(default=None, max_length=255, alias="smtpHost")
    smtp_port: Optional[int] = Field(default=None, ge=1, le=65535, alias="smtpPort")
    smtp_from_address: Optional[str] = Field(default=None, max_length=255, alias="smtpFromAddress")
    smtp_password: Optional[str] = Field(default=None, alias="smtpPassword")
    clear_smtp_password: bool = Field(default=False, alias="clearSmtpPassword")
