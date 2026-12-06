"""Data transfer objects for provider-agnostic infrastructure resources and metrics."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ConnectionTestResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    success: bool
    status: str
    message: str
    latency_ms: float = 0.0
    provider_version: Optional[str] = None
    datacenter_count: int = 0
    host_count: int = 0
    vm_count: int = 0
    datastore_count: int = 0
    tested_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))


class DiscoveredHost(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: str
    name: str
    connection_state: str = "connected"
    power_state: str = "poweredOn"
    ip_address: Optional[str] = None
    cpu_cores: int = 0
    cpu_mhz: Optional[int] = None
    memory_bytes: int = 0
    hardware_vendor: Optional[str] = None
    hardware_model: Optional[str] = None
    esxi_version: Optional[str] = None
    cluster_name: Optional[str] = None
    datacenter_name: Optional[str] = None
    cpu_utilization_pct: Optional[float] = None
    memory_utilization_pct: Optional[float] = None
    network_throughput_gbps: Optional[float] = None
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)


class DiscoveredVM(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: str
    name: str
    power_state: str = "POWERED_ON"
    guest_os: Optional[str] = None
    ip_address: Optional[str] = None
    cpu_count: int = 1
    memory_bytes: int = 0
    disk_bytes: int = 0
    host_resource_id: Optional[str] = None
    host_name: Optional[str] = None
    datastore_resource_ids: List[str] = Field(default_factory=list)
    cpu_utilization_pct: Optional[float] = None
    memory_utilization_pct: Optional[float] = None
    network_throughput_gbps: Optional[float] = None
    snapshot_count: int = 0
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)


class DiscoveredDatastore(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: str
    name: str
    type: str = "VMFS"
    capacity_bytes: int = 0
    free_bytes: int = 0
    accessible: bool = True
    multiple_host_access: bool = False
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)


class DiscoveredNetworkDevice(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: str
    name: str
    device_type: str = "Switch"
    vendor: Optional[str] = None
    ip_address: Optional[str] = None
    throughput_gbps: float = 0.0
    latency_ms: float = 0.0
    packet_loss: float = 0.0
    status: str = "healthy"
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)


class NormalizedMetricSample(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    metric: str
    value: float
    unit: Optional[str] = None
    recorded_at: dt.datetime
    provider: str
    resource_id: str
    resource_type: str
    collected_at: Optional[dt.datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ResourceStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: str
    resource_type: str
    available: bool
    status_text: str
    details: Dict[str, Any] = Field(default_factory=dict)

