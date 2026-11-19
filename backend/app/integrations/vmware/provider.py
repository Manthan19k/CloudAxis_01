"""Concrete VMware vSphere provider implementing BaseInfrastructureProvider."""
from __future__ import annotations

import datetime as dt
import time
from typing import List, Optional

from app.integrations.base import BaseInfrastructureProvider
from app.integrations.schemas import (
    ConnectionTestResult,
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredVM,
    NormalizedMetricSample,
    ResourceStatus,
)
from app.integrations.vmware.client import VMwareClient
from app.integrations.vmware.mapper import (
    extract_host_metrics,
    map_vsphere_datastore,
    map_vsphere_host,
    map_vsphere_vm,
)


class VMwareProvider(BaseInfrastructureProvider):
    """Read-only VMware vSphere / vCenter infrastructure provider."""

    def __init__(
        self,
        endpoint: str,
        port: int = 443,
        username: Optional[str] = None,
        password: Optional[str] = None,
        verify_ssl: bool = True,
        timeout: float = 15.0,
    ):
        super().__init__(
            endpoint=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )
        self.client = VMwareClient(
            host=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )

    @property
    def provider_name(self) -> str:
        return "vmware"

    async def test_connection(self) -> ConnectionTestResult:
        """Validate connectivity and authentication to vCenter."""
        start_time = time.perf_counter()
        now = dt.datetime.now(dt.timezone.utc)
        try:
            await self.client.login()
            hosts = await self.client.get_hosts()
            vms = await self.client.get_vms()
            datastores = await self.client.get_datastores()
            latency = (time.perf_counter() - start_time) * 1000.0

            return ConnectionTestResult(
                success=True,
                status="connected",
                message="Successfully authenticated and connected to VMware vCenter.",
                latency_ms=round(latency, 2),
                provider_version="vSphere REST API 7.x/8.x",
                host_count=len(hosts),
                vm_count=len(vms),
                datastore_count=len(datastores),
                tested_at=now,
            )
        except Exception as e:
            latency = (time.perf_counter() - start_time) * 1000.0
            return ConnectionTestResult(
                success=False,
                status="error",
                message=f"Connection test failed: {e}",
                latency_ms=round(latency, 2),
                tested_at=now,
            )

    async def discover_hosts(self) -> List[DiscoveredHost]:
        """Discover ESXi physical hosts."""
        raw_hosts = await self.client.get_hosts()
        return [map_vsphere_host(h) for h in raw_hosts]

    async def discover_virtual_machines(self) -> List[DiscoveredVM]:
        """Discover virtual machines."""
        raw_vms = await self.client.get_vms()
        return [map_vsphere_vm(v) for v in raw_vms]

    async def discover_datastores(self) -> List[DiscoveredDatastore]:
        """Discover datastores."""
        raw_ds = await self.client.get_datastores()
        return [map_vsphere_datastore(d) for d in raw_ds]

    async def collect_metrics(self) -> List[NormalizedMetricSample]:
        """Collect current infrastructure metrics from vCenter."""
        samples: List[NormalizedMetricSample] = []
        now = dt.datetime.now(dt.timezone.utc)

        hosts = await self.discover_hosts()
        for host in hosts:
            samples.extend(extract_host_metrics(host, now))

        vms = await self.discover_virtual_machines()
        for vm in vms:
            if vm.cpu_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=vm.name,
                        metric="cpu_utilization",
                        value=round(vm.cpu_utilization_pct, 2),
                        unit="%",
                        recorded_at=now,
                        provider="vmware",
                        resource_id=vm.resource_id,
                        resource_type="vm",
                        collected_at=now,
                    )
                )
            if vm.memory_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=vm.name,
                        metric="memory_utilization",
                        value=round(vm.memory_utilization_pct, 2),
                        unit="%",
                        recorded_at=now,
                        provider="vmware",
                        resource_id=vm.resource_id,
                        resource_type="vm",
                        collected_at=now,
                    )
                )

        datastores = await self.discover_datastores()
        for ds in datastores:
            if ds.capacity_bytes > 0:
                used_pct = round(((ds.capacity_bytes - ds.free_bytes) / ds.capacity_bytes) * 100.0, 2)
                samples.append(
                    NormalizedMetricSample(
                        source=ds.name,
                        metric="storage_utilization",
                        value=used_pct,
                        unit="%",
                        recorded_at=now,
                        provider="vmware",
                        resource_id=ds.resource_id,
                        resource_type="datastore",
                        collected_at=now,
                    )
                )

        return samples

    async def get_resource_status(self, resource_id: str, resource_type: str) -> ResourceStatus:
        """Query live status of an individual resource."""
        if resource_type == "host":
            hosts = await self.discover_hosts()
            for h in hosts:
                if h.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="host",
                        available=(h.connection_state == "connected"),
                        status_text=h.connection_state,
                        details={"power_state": h.power_state, "name": h.name},
                    )
        elif resource_type == "vm":
            vms = await self.discover_virtual_machines()
            for v in vms:
                if v.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="vm",
                        available=(v.power_state.upper() == "POWERED_ON"),
                        status_text=v.power_state,
                        details={"name": v.name, "os": v.guest_os},
                    )
        elif resource_type == "datastore":
            datastores = await self.discover_datastores()
            for d in datastores:
                if d.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="datastore",
                        available=d.accessible,
                        status_text="accessible" if d.accessible else "inaccessible",
                        details={"name": d.name, "type": d.type},
                    )

        return ResourceStatus(
            resource_id=resource_id,
            resource_type=resource_type,
            available=False,
            status_text="not_found",
        )

    async def close(self) -> None:
        await self.client.close()

