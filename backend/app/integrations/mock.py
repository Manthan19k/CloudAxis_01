"""Deterministic mock infrastructure provider for automated tests and offline simulation."""
from __future__ import annotations

import datetime as dt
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


class MockInfrastructureProvider(BaseInfrastructureProvider):
    """Deterministic mock provider implementing BaseInfrastructureProvider."""

    def __init__(
        self,
        endpoint: str = "https://vcenter.mock.local",
        port: int = 443,
        username: Optional[str] = "administrator@vsphere.local",
        password: Optional[str] = "MockPass123!",
        verify_ssl: bool = True,
        timeout: float = 15.0,
        fail_connection: bool = False,
    ):
        super().__init__(
            endpoint=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )
        self.fail_connection = fail_connection
        self._closed = False

    @property
    def provider_name(self) -> str:
        return "mock"

    async def test_connection(self) -> ConnectionTestResult:
        now = dt.datetime.now(dt.timezone.utc)
        if self.fail_connection:
            return ConnectionTestResult(
                success=False,
                status="error",
                message="Simulated connection failure to mock vCenter endpoint",
                latency_ms=45.2,
                tested_at=now,
            )
        return ConnectionTestResult(
            success=True,
            status="connected",
            message="Successfully connected to mock vCenter infrastructure",
            latency_ms=12.5,
            provider_version="vSphere REST API Mock 8.0.2",
            host_count=3,
            vm_count=6,
            datastore_count=2,
            tested_at=now,
        )

    async def discover_hosts(self) -> List[DiscoveredHost]:
        return [
            DiscoveredHost(
                resource_id="host-101",
                name="esxi-node-01.corp.local",
                connection_state="connected",
                power_state="poweredOn",
                ip_address="192.168.10.21",
                cpu_cores=32,
                memory_bytes=256 * 1024 * 1024 * 1024,
                hardware_vendor="Dell Inc.",
                hardware_model="PowerEdge R740",
                esxi_version="8.0.2",
                cpu_utilization_pct=42.5,
                memory_utilization_pct=61.8,
            ),
            DiscoveredHost(
                resource_id="host-102",
                name="esxi-node-02.corp.local",
                connection_state="connected",
                power_state="poweredOn",
                ip_address="192.168.10.22",
                cpu_cores=32,
                memory_bytes=256 * 1024 * 1024 * 1024,
                hardware_vendor="Dell Inc.",
                hardware_model="PowerEdge R740",
                esxi_version="8.0.2",
                cpu_utilization_pct=55.0,
                memory_utilization_pct=74.2,
            ),
            DiscoveredHost(
                resource_id="host-103",
                name="esxi-node-03.corp.local",
                connection_state="connected",
                power_state="poweredOn",
                ip_address="192.168.10.23",
                cpu_cores=48,
                memory_bytes=512 * 1024 * 1024 * 1024,
                hardware_vendor="HPE",
                hardware_model="ProLiant DL380 Gen10",
                esxi_version="8.0.2",
                cpu_utilization_pct=88.4,  # High CPU to test threshold alert!
                memory_utilization_pct=92.1,  # High Memory to test threshold alert!
            ),
        ]

    async def discover_virtual_machines(self) -> List[DiscoveredVM]:
        return [
            DiscoveredVM(
                resource_id="vm-201",
                name="app-server-prod-01",
                power_state="POWERED_ON",
                guest_os="Ubuntu Linux (64-bit)",
                ip_address="10.20.1.15",
                cpu_count=4,
                memory_bytes=16 * 1024 * 1024 * 1024,
                disk_bytes=100 * 1024 * 1024 * 1024,
                host_resource_id="host-101",
                host_name="esxi-node-01.corp.local",
                cpu_utilization_pct=34.0,
                memory_utilization_pct=58.0,
            ),
            DiscoveredVM(
                resource_id="vm-202",
                name="db-primary-postgres",
                power_state="POWERED_ON",
                guest_os="Red Hat Enterprise Linux 9 (64-bit)",
                ip_address="10.20.1.20",
                cpu_count=8,
                memory_bytes=32 * 1024 * 1024 * 1024,
                disk_bytes=500 * 1024 * 1024 * 1024,
                host_resource_id="host-102",
                host_name="esxi-node-02.corp.local",
                cpu_utilization_pct=68.5,
                memory_utilization_pct=82.0,
            ),
            DiscoveredVM(
                resource_id="vm-203",
                name="cache-redis-cluster-01",
                power_state="POWERED_ON",
                guest_os="Alpine Linux v3.19",
                ip_address="10.20.1.35",
                cpu_count=2,
                memory_bytes=8 * 1024 * 1024 * 1024,
                disk_bytes=20 * 1024 * 1024 * 1024,
                host_resource_id="host-101",
                host_name="esxi-node-01.corp.local",
                cpu_utilization_pct=18.0,
                memory_utilization_pct=45.0,
            ),
            DiscoveredVM(
                resource_id="vm-204",
                name="k8s-worker-node-01",
                power_state="POWERED_ON",
                guest_os="Ubuntu Linux (64-bit)",
                ip_address="10.20.2.11",
                cpu_count=8,
                memory_bytes=32 * 1024 * 1024 * 1024,
                disk_bytes=200 * 1024 * 1024 * 1024,
                host_resource_id="host-103",
                host_name="esxi-node-03.corp.local",
                cpu_utilization_pct=91.2,  # Over-threshold CPU!
                memory_utilization_pct=89.0,
            ),
            DiscoveredVM(
                resource_id="vm-205",
                name="k8s-worker-node-02",
                power_state="POWERED_ON",
                guest_os="Ubuntu Linux (64-bit)",
                ip_address="10.20.2.12",
                cpu_count=8,
                memory_bytes=32 * 1024 * 1024 * 1024,
                disk_bytes=200 * 1024 * 1024 * 1024,
                host_resource_id="host-103",
                host_name="esxi-node-03.corp.local",
                cpu_utilization_pct=72.0,
                memory_utilization_pct=64.0,
            ),
            DiscoveredVM(
                resource_id="vm-206",
                name="staging-dev-sandbox",
                power_state="POWERED_OFF",
                guest_os="Debian GNU/Linux 12",
                ip_address="10.20.3.50",
                cpu_count=2,
                memory_bytes=4 * 1024 * 1024 * 1024,
                disk_bytes=40 * 1024 * 1024 * 1024,
                host_resource_id="host-102",
                host_name="esxi-node-02.corp.local",
                cpu_utilization_pct=0.0,
                memory_utilization_pct=0.0,
            ),
        ]

    async def discover_datastores(self) -> List[DiscoveredDatastore]:
        return [
            DiscoveredDatastore(
                resource_id="ds-301",
                name="vsan-storage-tier1",
                type="vSAN",
                capacity_bytes=10 * 1024 * 1024 * 1024 * 1024,  # 10 TB
                free_bytes=3 * 1024 * 1024 * 1024 * 1024,      # 3 TB free (70% used)
                accessible=True,
            ),
            DiscoveredDatastore(
                resource_id="ds-302",
                name="nfs-backup-tier2",
                type="NFS",
                capacity_bytes=20 * 1024 * 1024 * 1024 * 1024,  # 20 TB
                free_bytes=2 * 1024 * 1024 * 1024 * 1024,      # 2 TB free (90% used - alert!)
                accessible=True,
            ),
        ]

    async def collect_metrics(self) -> List[NormalizedMetricSample]:
        now = dt.datetime.now(dt.timezone.utc)
        samples = []

        hosts = await self.discover_hosts()
        for h in hosts:
            if h.cpu_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=h.name,
                        metric="cpu_utilization",
                        value=h.cpu_utilization_pct,
                        unit="%",
                        recorded_at=now,
                        provider="mock",
                        resource_id=h.resource_id,
                        resource_type="host",
                        collected_at=now,
                    )
                )
            if h.memory_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=h.name,
                        metric="memory_utilization",
                        value=h.memory_utilization_pct,
                        unit="%",
                        recorded_at=now,
                        provider="mock",
                        resource_id=h.resource_id,
                        resource_type="host",
                        collected_at=now,
                    )
                )

        vms = await self.discover_virtual_machines()
        for v in vms:
            if v.cpu_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=v.name,
                        metric="cpu_utilization",
                        value=v.cpu_utilization_pct,
                        unit="%",
                        recorded_at=now,
                        provider="mock",
                        resource_id=v.resource_id,
                        resource_type="vm",
                        collected_at=now,
                    )
                )
            if v.memory_utilization_pct is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=v.name,
                        metric="memory_utilization",
                        value=v.memory_utilization_pct,
                        unit="%",
                        recorded_at=now,
                        provider="mock",
                        resource_id=v.resource_id,
                        resource_type="vm",
                        collected_at=now,
                    )
                )

        datastores = await self.discover_datastores()
        for d in datastores:
            if d.capacity_bytes > 0:
                used_pct = round(((d.capacity_bytes - d.free_bytes) / d.capacity_bytes) * 100.0, 2)
                samples.append(
                    NormalizedMetricSample(
                        source=d.name,
                        metric="storage_utilization",
                        value=used_pct,
                        unit="%",
                        recorded_at=now,
                        provider="mock",
                        resource_id=d.resource_id,
                        resource_type="datastore",
                        collected_at=now,
                    )
                )

        return samples

    async def get_resource_status(self, resource_id: str, resource_type: str) -> ResourceStatus:
        if resource_type == "host":
            for h in await self.discover_hosts():
                if h.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="host",
                        available=(h.connection_state == "connected"),
                        status_text=h.connection_state,
                        details={"name": h.name, "power_state": h.power_state},
                    )
        elif resource_type == "vm":
            for v in await self.discover_virtual_machines():
                if v.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="vm",
                        available=(v.power_state.upper() == "POWERED_ON"),
                        status_text=v.power_state,
                        details={"name": v.name, "guest_os": v.guest_os},
                    )
        elif resource_type == "datastore":
            for d in await self.discover_datastores():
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
        self._closed = True

