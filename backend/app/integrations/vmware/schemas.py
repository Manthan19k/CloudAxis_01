"""VMware vSphere REST and PerfManager data structures."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class VCenterHostSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    host: str
    name: str
    connection_state: str = "CONNECTED"
    power_state: str = "POWERED_ON"


class VCenterVMSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    vm: str
    name: str
    power_state: str = "POWERED_ON"
    cpu_count: Optional[int] = None
    memory_size_MiB: Optional[int] = None


class VCenterDatastoreSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    datastore: str
    name: str
    type: str = "VMFS"
    free_space: Optional[int] = 0
    capacity: Optional[int] = 0


class VCenterNetworkSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    network: str
    name: str
    type: str = "STANDARD_PORTGROUP"


class PerfCounterSeries(BaseModel):
    model_config = ConfigDict(extra="ignore")

    entity_type: str  # "HostSystem" | "VirtualMachine"
    entity_id: str  # ManagedObjectReference value e.g. "host-10", "vm-42"
    entity_name: Optional[str] = None
    cpu_usage_pct: Optional[float] = None
    memory_usage_pct: Optional[float] = None
    network_throughput_gbps: Optional[float] = None
    disk_throughput_kbps: Optional[float] = None
    disk_iops: Optional[float] = None


class VMwareEnrichmentBundle(BaseModel):
    model_config = ConfigDict(extra="ignore")

    perf_available: bool = False
    perf_error: Optional[str] = None
    host_details: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    vm_details: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    host_perf: Dict[str, PerfCounterSeries] = Field(default_factory=dict)
    vm_perf: Dict[str, PerfCounterSeries] = Field(default_factory=dict)
