"""Pydantic schemas for infrastructure connections with SSRF endpoint validation."""
from __future__ import annotations

import datetime as dt
import ipaddress
from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

BLOCKED_METADATA_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "100.100.100.200",
}


def validate_safe_endpoint(value: str) -> str:
    """Validate provider endpoint URL/host against SSRF unsafe schemes and cloud metadata IPs.

    Permits internal enterprise RFC 1918 private IPs (10.x, 172.16-31.x, 192.168.x) and
    internal corporate hostnames required for vCenter installations, while blocking unsafe
    URL schemes, userinfo injection, link-local metadata ranges (169.254.0.0/16, fe80::/10),
    unspecified addresses (0.0.0.0), and malformed inputs.
    """
    v = (value or "").strip()
    if not v:
        raise ValueError("Endpoint must not be empty.")
    if any(ch.isspace() for ch in v) or "@" in v:
        raise ValueError("Malformed endpoint: whitespace and userinfo '@' are not permitted.")

    if "://" in v:
        scheme = v.split("://", 1)[0].lower()
        if scheme not in ("http", "https"):
            raise ValueError(f"Unsupported endpoint scheme '{scheme}://'. Only https:// or http:// allowed.")
        parsed = urlparse(v)
    else:
        parsed = urlparse(f"https://{v}")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError(f"Invalid endpoint hostname in: {v}")

    if hostname in BLOCKED_METADATA_HOSTS:
        raise ValueError(f"Endpoint hostname '{hostname}' is blocked (cloud metadata address).")

    try:
        ip_obj = ipaddress.ip_address(hostname)
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            raise ValueError(
                f"Endpoint IP '{hostname}' is in a restricted range (link-local/metadata/multicast)."
            )
    except ValueError as ip_err:
        # Re-raise explicit restriction errors; ignore non-IP DNS hostnames
        if "restricted range" in str(ip_err):
            raise

    return v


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
        return validate_safe_endpoint(v)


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

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return validate_safe_endpoint(v)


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
