"""Concrete VMware vSphere provider implementing BaseInfrastructureProvider."""
from __future__ import annotations

import asyncio
import datetime as dt
import time
from typing import Any, Dict, List, Optional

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
from app.integrations.vmware.client import VMwareClient
from app.integrations.vmware.mapper import (
    extract_host_metrics,
    extract_vm_metrics,
    map_vsphere_datastore,
    map_vsphere_host,
    map_vsphere_network,
    map_vsphere_vm,
)
from app.integrations.vmware.perf import VMwarePerfCollector
from app.integrations.vmware.schemas import VMwareEnrichmentBundle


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
        enable_perf_collector: bool = True,
    ):
        super().__init__(
            endpoint=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )
        self.enable_perf_collector = enable_perf_collector
        self.client = VMwareClient(
            host=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )
        self.perf_collector = VMwarePerfCollector(
            host=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
        )
        self._last_bundle: Optional[VMwareEnrichmentBundle] = None

    @property
    def provider_name(self) -> str:
        return "vmware"

    async def _fetch_enrichment_bundle(
        self,
        host_ids: List[str],
        vm_ids: List[str],
    ) -> VMwareEnrichmentBundle:
        if not self.enable_perf_collector or (not host_ids and not vm_ids):
            return VMwareEnrichmentBundle(perf_available=False)
        bundle = await self.perf_collector.collect_enrichment_and_perf(host_ids, vm_ids)
        self._last_bundle = bundle
        return bundle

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
                provider_version="vSphere REST + PerfManager API 7.x/8.x",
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
        """Discover ESXi physical hosts with optional SOAP hardware & PerfManager enrichment."""
        raw_hosts = await self.client.get_hosts()
        host_ids = [str(h.get("host") or h.get("id") or "") for h in raw_hosts if h.get("host") or h.get("id")]
        bundle = await self._fetch_enrichment_bundle(host_ids, [])
        return [
            map_vsphere_host(
                h,
                props=bundle.host_details.get(str(h.get("host") or h.get("id") or "")),
                perf=bundle.host_perf.get(str(h.get("host") or h.get("id") or "")),
            )
            for h in raw_hosts
        ]

    async def discover_virtual_machines(self) -> List[DiscoveredVM]:
        """Discover virtual machines with REST details, guest OS/IP, and PerfManager enrichment."""
        raw_hosts, raw_vms = await asyncio.gather(
            self.client.get_hosts(),
            self.client.get_vms(),
        )
        host_name_map = {
            str(h.get("host") or h.get("id")): str(h.get("name"))
            for h in raw_hosts
            if (h.get("host") or h.get("id")) and h.get("name")
        }
        vm_ids = [str(v.get("vm") or v.get("id") or "") for v in raw_vms if v.get("vm") or v.get("id")]
        host_ids = [str(h.get("host") or h.get("id") or "") for h in raw_hosts if h.get("host") or h.get("id")]

        # Fetch REST details & guest identity concurrently (bounded cleanly)
        sem = asyncio.Semaphore(8)

        async def _enrich_one_vm(vm_id: str) -> tuple[str, Dict[str, Any], Dict[str, Any]]:
            if not vm_id:
                return vm_id, {}, {}
            async with sem:
                details, guest = await asyncio.gather(
                    self.client.get_vm_details(vm_id),
                    self.client.get_vm_guest_identity(vm_id),
                )
                return vm_id, details, guest

        bundle, enriched_pairs = await asyncio.gather(
            self._fetch_enrichment_bundle(host_ids, vm_ids),
            asyncio.gather(*(_enrich_one_vm(vid) for vid in vm_ids)),
        )
        detail_map = {vid: d for vid, d, _ in enriched_pairs}
        guest_map = {vid: g for vid, _, g in enriched_pairs}

        return [
            map_vsphere_vm(
                v,
                details=detail_map.get(str(v.get("vm") or v.get("id") or "")),
                guest=guest_map.get(str(v.get("vm") or v.get("id") or "")),
                props=bundle.vm_details.get(str(v.get("vm") or v.get("id") or "")),
                perf=bundle.vm_perf.get(str(v.get("vm") or v.get("id") or "")),
                host_name_map=host_name_map,
            )
            for v in raw_vms
        ]

    async def discover_datastores(self) -> List[DiscoveredDatastore]:
        """Discover datastores with extended accessibility metadata."""
        raw_ds = await self.client.get_datastores()
        sem = asyncio.Semaphore(8)

        async def _enrich_ds(ds: Dict[str, Any]) -> DiscoveredDatastore:
            ds_id = str(ds.get("datastore") or ds.get("id") or "")
            details: Dict[str, Any] = {}
            if ds_id:
                async with sem:
                    details = await self.client.get_datastore_details(ds_id)
            return map_vsphere_datastore(ds, details=details)

        return list(await asyncio.gather(*(_enrich_ds(d) for d in raw_ds)))

    async def discover_network_devices(self) -> List[DiscoveredNetworkDevice]:
        """Discover vSphere portgroups and virtual networks."""
        raw_nets = await self.client.get_networks()
        return [map_vsphere_network(n) for n in raw_nets]

    async def collect_metrics(self) -> List[NormalizedMetricSample]:
        """Collect real infrastructure metrics from vCenter REST + PerfManager without fabricating missing counters."""
        samples: List[NormalizedMetricSample] = []
        now = dt.datetime.now(dt.timezone.utc)

        raw_hosts, raw_vms, datastores = await asyncio.gather(
            self.client.get_hosts(),
            self.client.get_vms(),
            self.discover_datastores(),
        )
        host_ids = [str(h.get("host") or h.get("id") or "") for h in raw_hosts if h.get("host") or h.get("id")]
        vm_ids = [str(v.get("vm") or v.get("id") or "") for v in raw_vms if v.get("vm") or v.get("id")]
        bundle = await self._fetch_enrichment_bundle(host_ids, vm_ids)

        for raw_h in raw_hosts:
            hid = str(raw_h.get("host") or raw_h.get("id") or "")
            perf_series = bundle.host_perf.get(hid)
            host = map_vsphere_host(
                raw_h,
                props=bundle.host_details.get(hid),
                perf=perf_series,
            )
            samples.extend(extract_host_metrics(host, now, perf=perf_series))

        for raw_v in raw_vms:
            vid = str(raw_v.get("vm") or raw_v.get("id") or "")
            perf_series = bundle.vm_perf.get(vid)
            vm = map_vsphere_vm(
                raw_v,
                props=bundle.vm_details.get(vid),
                perf=perf_series,
            )
            samples.extend(extract_vm_metrics(vm, now, perf=perf_series))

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
        self._last_bundle = None
        await asyncio.gather(
            self.client.close(),
            self.perf_collector.close(),
            return_exceptions=True,
        )
