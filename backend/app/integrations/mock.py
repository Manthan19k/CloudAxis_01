"""Dynamic enterprise mock infrastructure provider for realistic simulation and automated tests."""
from __future__ import annotations

import datetime as dt
import math
import time
from typing import ClassVar, Dict, List, Optional

from app.integrations.base import BaseInfrastructureProvider
from app.integrations.schemas import (
    ConnectionTestResult,
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredNetworkDevice,
    DiscoveredVM,
    NormalizedMetricSample,
    ResourceStatus,
)


def _clamp_pct(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 2)


def _clamp_pos(value: float) -> float:
    return round(max(0.0, float(value)), 2)


class MockInfrastructureProvider(BaseInfrastructureProvider):
    """Realistic, time-varying enterprise simulation provider implementing BaseInfrastructureProvider."""

    # Global monotonic sequence per endpoint so rapid successive polls evolve smoothly
    _endpoint_ticks: ClassVar[Dict[str, int]] = {}

    def __init__(
        self,
        endpoint: str = "https://vcenter.mock.local",
        port: int = 443,
        username: Optional[str] = "administrator@vsphere.local",
        password: Optional[str] = "MockPass123!",
        verify_ssl: bool = True,
        timeout: float = 15.0,
        fail_connection: bool = False,
        deterministic: bool = False,
        simulation_step: Optional[int] = None,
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
        self.deterministic = deterministic
        self.simulation_step = simulation_step
        self._closed = False
        self._current_step: Optional[int] = None

    @property
    def provider_name(self) -> str:
        return "mock"

    def _resolve_step(self, *, advance: bool = False) -> int:
        if self.simulation_step is not None:
            return self.simulation_step
        if self.deterministic:
            return 0
        if self._current_step is None or advance:
            key = f"{self.endpoint}:{self.port}"
            prev = self._endpoint_ticks.get(key)
            # Combine 15-second wall-clock bucket with monotonic counter so polls evolve reliably
            wall_step = int(time.time() // 15)
            next_step = wall_step if prev is None else max(wall_step, prev + 1)
            self._endpoint_ticks[key] = next_step
            self._current_step = next_step
        return self._current_step

    def _compute_vm_profiles(self, step: int) -> List[DiscoveredVM]:
        """Generate correlated, profile-based VM workloads for the given simulation step."""
        phase = step * 0.45
        # Periodic spike on k8s-worker-node-01 (steps mod 12 == 4..6) followed by recovery
        spike_cycle = step % 12
        k8s_spike = 18.0 if spike_cycle in (4, 5, 6) else (-6.0 if spike_cycle in (8, 9) else 0.0)

        vm_201_cpu = _clamp_pct(36.0 + 7.5 * math.sin(phase) + 2.5 * math.cos(phase * 1.7))
        vm_201_mem = _clamp_pct(56.0 + 4.0 * math.sin(phase * 0.5))
        vm_201_net = _clamp_pos(1.4 + 0.6 * math.sin(phase * 1.1) + 0.2 * math.cos(phase * 2.1))

        vm_202_cpu = _clamp_pct(66.0 + 9.0 * math.sin(phase * 0.7 + 0.8))
        vm_202_mem = _clamp_pct(81.0 + 5.5 * math.cos(phase * 0.4))
        vm_202_net = _clamp_pos(3.6 + 1.4 * math.sin(phase * 0.9 + 0.4))

        vm_203_cpu = _clamp_pct(21.0 + 6.0 * math.cos(phase * 1.3))
        vm_203_mem = _clamp_pct(46.0 + 3.5 * math.sin(phase * 0.6 + 1.2))
        vm_203_net = _clamp_pos(2.2 + 1.1 * math.cos(phase * 1.5))

        vm_204_cpu = _clamp_pct(74.0 + 4.5 * math.sin(phase * 0.8) + k8s_spike)
        vm_204_mem = _clamp_pct(84.0 + 3.5 * math.sin(phase * 0.5) + (k8s_spike * 0.45))
        vm_204_net = _clamp_pos(4.2 + 1.5 * math.sin(phase * 1.2) + (1.8 if k8s_spike > 0 else 0.0))

        vm_205_cpu = _clamp_pct(68.0 + 8.0 * math.cos(phase * 0.65 + 1.1))
        vm_205_mem = _clamp_pct(64.0 + 5.0 * math.sin(phase * 0.45 + 0.9))
        vm_205_net = _clamp_pos(2.6 + 0.9 * math.sin(phase * 1.4 + 0.3))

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
                datastore_resource_ids=["ds-301"],
                cpu_utilization_pct=vm_201_cpu,
                memory_utilization_pct=vm_201_mem,
                network_throughput_gbps=vm_201_net,
                raw_metadata={"simulated": True, "profile": "web-tier", "simulation_step": step},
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
                datastore_resource_ids=["ds-301", "ds-302"],
                cpu_utilization_pct=vm_202_cpu,
                memory_utilization_pct=vm_202_mem,
                network_throughput_gbps=vm_202_net,
                raw_metadata={"simulated": True, "profile": "database", "simulation_step": step},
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
                datastore_resource_ids=["ds-301"],
                cpu_utilization_pct=vm_203_cpu,
                memory_utilization_pct=vm_203_mem,
                network_throughput_gbps=vm_203_net,
                raw_metadata={"simulated": True, "profile": "cache", "simulation_step": step},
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
                datastore_resource_ids=["ds-301"],
                cpu_utilization_pct=vm_204_cpu,
                memory_utilization_pct=vm_204_mem,
                network_throughput_gbps=vm_204_net,
                raw_metadata={"simulated": True, "profile": "compute-burst", "simulation_step": step},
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
                datastore_resource_ids=["ds-301"],
                cpu_utilization_pct=vm_205_cpu,
                memory_utilization_pct=vm_205_mem,
                network_throughput_gbps=vm_205_net,
                raw_metadata={"simulated": True, "profile": "compute-steady", "simulation_step": step},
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
                datastore_resource_ids=["ds-302"],
                cpu_utilization_pct=0.0,
                memory_utilization_pct=0.0,
                network_throughput_gbps=0.0,
                raw_metadata={"simulated": True, "profile": "powered-off", "simulation_step": step},
            ),
        ]

    def _compute_host_profiles(self, step: int, vms: List[DiscoveredVM]) -> List[DiscoveredHost]:
        """Derive physical host CPU, memory, and network utilization from assigned running VMs + hypervisor overhead."""
        by_host: Dict[str, List[DiscoveredVM]] = {"host-101": [], "host-102": [], "host-103": []}
        for v in vms:
            if v.host_resource_id in by_host and v.power_state.upper() == "POWERED_ON":
                by_host[v.host_resource_id].append(v)

        def aggregate(host_id: str, cpu_overhead: float, mem_overhead: float, net_overhead: float):
            assigned = by_host.get(host_id, [])
            if not assigned:
                return _clamp_pct(cpu_overhead), _clamp_pct(mem_overhead), _clamp_pos(net_overhead)
            avg_cpu = sum(v.cpu_utilization_pct or 0.0 for v in assigned) / len(assigned)
            avg_mem = sum(v.memory_utilization_pct or 0.0 for v in assigned) / len(assigned)
            sum_net = sum(v.network_throughput_gbps or 0.0 for v in assigned)
            return (
                _clamp_pct(avg_cpu + cpu_overhead),
                _clamp_pct(avg_mem + mem_overhead),
                _clamp_pos(sum_net + net_overhead),
            )

        h1_cpu, h1_mem, h1_net = aggregate("host-101", 11.0, 9.0, 0.45)
        h2_cpu, h2_mem, h2_net = aggregate("host-102", -8.0, -5.0, 0.65)
        h3_cpu, h3_mem, h3_net = aggregate("host-103", 12.0, 11.0, 0.85)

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
                cluster_name="Cluster-Prod-A",
                datacenter_name="DC-Primary",
                cpu_utilization_pct=h1_cpu,
                memory_utilization_pct=h1_mem,
                network_throughput_gbps=h1_net,
                raw_metadata={
                    "simulated": True,
                    "simulation_step": step,
                    "datastores": ["ds-301"],
                    "networks": ["net-401"],
                },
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
                cluster_name="Cluster-Prod-A",
                datacenter_name="DC-Primary",
                cpu_utilization_pct=h2_cpu,
                memory_utilization_pct=h2_mem,
                network_throughput_gbps=h2_net,
                raw_metadata={
                    "simulated": True,
                    "simulation_step": step,
                    "datastores": ["ds-301", "ds-302"],
                    "networks": ["net-401", "net-402"],
                },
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
                cluster_name="Cluster-Compute-B",
                datacenter_name="DC-Primary",
                cpu_utilization_pct=h3_cpu,
                memory_utilization_pct=h3_mem,
                network_throughput_gbps=h3_net,
                raw_metadata={
                    "simulated": True,
                    "simulation_step": step,
                    "datastores": ["ds-301"],
                    "networks": ["net-401"],
                },
            ),
        ]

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
            message="Successfully connected to simulated vCenter infrastructure",
            latency_ms=12.5,
            provider_version="vSphere REST Simulation 8.0.2",
            host_count=3,
            vm_count=6,
            datastore_count=2,
            tested_at=now,
        )

    async def discover_hosts(self) -> List[DiscoveredHost]:
        step = self._resolve_step(advance=False)
        vms = self._compute_vm_profiles(step)
        return self._compute_host_profiles(step, vms)

    async def discover_virtual_machines(self) -> List[DiscoveredVM]:
        step = self._resolve_step(advance=False)
        return self._compute_vm_profiles(step)

    async def discover_datastores(self) -> List[DiscoveredDatastore]:
        step = self._resolve_step(advance=False)
        phase = step * 0.35

        # Tier-1 vSAN fluctuates smoothly around 68-74%
        cap_1 = 10 * 1024 * 1024 * 1024 * 1024
        used_pct_1 = _clamp_pct(71.0 + 3.0 * math.sin(phase))
        free_1 = int(cap_1 * (1.0 - used_pct_1 / 100.0))

        # Tier-2 NFS backup grows and rotates between ~79% and ~90% (tests threshold + recovery)
        cap_2 = 20 * 1024 * 1024 * 1024 * 1024
        used_pct_2 = _clamp_pct(84.5 + 5.5 * math.sin(phase * 0.7 + 1.0))
        free_2 = int(cap_2 * (1.0 - used_pct_2 / 100.0))

        return [
            DiscoveredDatastore(
                resource_id="ds-301",
                name="vsan-storage-tier1",
                type="vSAN",
                capacity_bytes=cap_1,
                free_bytes=free_1,
                accessible=True,
                raw_metadata={"simulated": True, "simulation_step": step},
            ),
            DiscoveredDatastore(
                resource_id="ds-302",
                name="nfs-backup-tier2",
                type="NFS",
                capacity_bytes=cap_2,
                free_bytes=free_2,
                accessible=True,
                raw_metadata={"simulated": True, "simulation_step": step},
            ),
        ]

    async def discover_network_devices(self) -> List[DiscoveredNetworkDevice]:
        step = self._resolve_step(advance=False)
        hosts = await self.discover_hosts()
        host_net_sum = sum(h.network_throughput_gbps or 0.0 for h in hosts)
        phase = step * 0.45

        core_tp = _clamp_pos(host_net_sum * 2.1 + 8.0 + 4.0 * math.sin(phase))
        edge_tp = _clamp_pos(host_net_sum * 1.4 + 5.0 + 3.0 * math.cos(phase * 0.8))

        return [
            DiscoveredNetworkDevice(
                resource_id="net-401",
                name="sim-core-switch-01",
                device_type="Switch",
                vendor="Cisco",
                ip_address="192.168.10.1",
                throughput_gbps=core_tp,
                latency_ms=_clamp_pos(1.1 + 0.4 * abs(math.sin(phase))),
                packet_loss=round(0.01 + 0.02 * abs(math.cos(phase)), 3),
                status="healthy",
                raw_metadata={"simulated": True, "simulation_step": step},
            ),
            DiscoveredNetworkDevice(
                resource_id="net-402",
                name="sim-edge-firewall-01",
                device_type="Firewall",
                vendor="Palo Alto",
                ip_address="192.168.10.254",
                throughput_gbps=edge_tp,
                latency_ms=_clamp_pos(1.8 + 0.7 * abs(math.cos(phase * 0.9))),
                packet_loss=round(0.02 + 0.04 * abs(math.sin(phase * 1.2)), 3),
                status="healthy",
                raw_metadata={"simulated": True, "simulation_step": step},
            ),
        ]

    async def collect_metrics(self) -> List[NormalizedMetricSample]:
        step = self._resolve_step(advance=True)
        now = dt.datetime.now(dt.timezone.utc)
        samples: List[NormalizedMetricSample] = []
        meta = {"simulated": True, "simulation_step": step}

        vms = self._compute_vm_profiles(step)
        hosts = self._compute_host_profiles(step, vms)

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
                        metadata=meta,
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
                        metadata=meta,
                    )
                )
            if h.network_throughput_gbps is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=h.name,
                        metric="network_throughput",
                        value=h.network_throughput_gbps,
                        unit="Gbps",
                        recorded_at=now,
                        provider="mock",
                        resource_id=h.resource_id,
                        resource_type="host",
                        collected_at=now,
                        metadata=meta,
                    )
                )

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
                        metadata=meta,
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
                        metadata=meta,
                    )
                )
            if v.network_throughput_gbps is not None:
                samples.append(
                    NormalizedMetricSample(
                        source=v.name,
                        metric="network_throughput",
                        value=v.network_throughput_gbps,
                        unit="Gbps",
                        recorded_at=now,
                        provider="mock",
                        resource_id=v.resource_id,
                        resource_type="vm",
                        collected_at=now,
                        metadata=meta,
                    )
                )

        datastores = await self.discover_datastores()
        for d in datastores:
            if d.capacity_bytes > 0:
                used_pct = _clamp_pct(((d.capacity_bytes - d.free_bytes) / d.capacity_bytes) * 100.0)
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
                        metadata=meta,
                    )
                )

        network_devices = await self.discover_network_devices()
        for nd in network_devices:
            samples.append(
                NormalizedMetricSample(
                    source=nd.name,
                    metric="network_throughput",
                    value=nd.throughput_gbps,
                    unit="Gbps",
                    recorded_at=now,
                    provider="mock",
                    resource_id=nd.resource_id,
                    resource_type="network",
                    collected_at=now,
                    metadata=meta,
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
        elif resource_type == "network":
            for n in await self.discover_network_devices():
                if n.resource_id == resource_id:
                    return ResourceStatus(
                        resource_id=resource_id,
                        resource_type="network",
                        available=(n.status == "healthy"),
                        status_text=n.status,
                        details={"name": n.name, "type": n.device_type},
                    )
        return ResourceStatus(
            resource_id=resource_id,
            resource_type=resource_type,
            available=False,
            status_text="not_found",
        )

    async def close(self) -> None:
        self._closed = True
