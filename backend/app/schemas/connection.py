"""Pydantic schemas for infrastructure connections."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConnectionBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    provider_type: str = Field(default="vmware", alias="providerType", max_length=32)
    name: str = Field(..., max_length=120)
    endpoint: str = Field(..., max_length=255)
    port: int = Field(default=443, ge=1, le=65535)
    username: Optional[str] = Field(default=None, max_length=120)
    verify_ssl: bool = Field(default=True, alias="verifySsl")
    enabled: bool = Field(default=True)

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Endpoint must not be empty.")
        # Basic validation against unsafe protocols
        lower = v.lower()
        if lower.startswith("file://") or lower.startswith("gopher://"):
            raise ValueError(f"Unsupported endpoint scheme in: {v}")
        return v


class ConnectionCreate(ConnectionBase):
    connection_id: Optional[str] = Field(default=None, alias="connectionId", max_length=32)
    password: Optional[str] = Field(default=None, max_length=255)


class ConnectionUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    name: Optional[str] = Field(default=None, max_length=120)
    endpoint: Optional[str] = Field(default=None, max_length=255)
    port: Optional[int] = Field(default=None, ge=1, le=65535)
    username: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = Field(default=None, max_length=255)
    verify_ssl: Optional[bool] = Field(default=None, alias="verifySsl")
    enabled: Optional[bool] = None


class ConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    connection_id: str = Field(..., alias="connectionId")
    provider_type: str = Field(..., alias="providerType")
    name: str
    endpoint: str
    port: int
    username: Optional[str] = None
    has_password: bool = Field(default=False, alias="hasPassword")
    verify_ssl: bool = Field(..., alias="verifySsl")
    enabled: bool
    status: str
    last_sync_at: Optional[dt.datetime] = Field(default=None, alias="lastSyncAt")
    last_error: Optional[str] = Field(default=None, alias="lastError")
    last_error_at: Optional[dt.datetime] = Field(default=None, alias="lastErrorAt")
    created_at: dt.datetime = Field(..., alias="createdAt")
    updated_at: dt.datetime = Field(..., alias="updatedAt")


class ConnectionListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    items: List[ConnectionOut]
    total: int


class ConnectionTestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    success: bool
    status: str
    message: str
    latency_ms: float = Field(..., alias="latencyMs")
    provider_version: Optional[str] = Field(default=None, alias="providerVersion")
    host_count: int = Field(default=0, alias="hostCount")
    vm_count: int = Field(default=0, alias="vmCount")
    datastore_count: int = Field(default=0, alias="datastoreCount")
    tested_at: dt.datetime = Field(..., alias="testedAt")


class SyncResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    success: bool
    message: str
    hosts_synced: int = Field(default=0, alias="hostsSynced")
    vms_synced: int = Field(default=0, alias="vmsSynced")
    datastores_synced: int = Field(default=0, alias="datastoresSynced")
    metrics_collected: int = Field(default=0, alias="metricsCollected")
    metrics_persisted: int = Field(default=0, alias="metricsPersisted")
    alerts_created: int = Field(default=0, alias="alertsCreated")
    duration_ms: float = Field(default=0.0, alias="durationMs")

