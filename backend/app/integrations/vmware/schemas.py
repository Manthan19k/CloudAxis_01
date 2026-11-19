"""VMware vSphere REST API data structures."""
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
    cpu_count: Optional[int] = 1
    memory_size_MiB: Optional[int] = 1024


class VCenterDatastoreSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    datastore: str
    name: str
    type: str = "VMFS"
    free_space: Optional[int] = 0
    capacity: Optional[int] = 0

