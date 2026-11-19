"""Mapper for translating VMware vSphere REST structures into CloudAxis domain schemas."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from app.integrations.schemas import (
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredVM,
    NormalizedMetricSample,
)


def map_vsphere_host(raw: Dict[str, Any]) -> DiscoveredHost:
    """Map raw vCenter host object to DiscoveredHost."""
    resource_id = str(raw.get("host") or raw.get("id") or raw.get("server_id") or "host-unknown")
    name = str(raw.get("name") or f"ESXi Host {resource_id}")
    conn_state = str(raw.get("connection_state") or "CONNECTED").lower()
    power_state = str(raw.get("power_state") or "POWERED_ON")

    cpu_cores = int(raw.get("cpu_cores") or raw.get("cores") or 16)
    memory_bytes = int(raw.get("memory_bytes") or (raw.get("memory_gb", 64) * 1024 * 1024 * 1024))
    ip_address = raw.get("ip_address") or raw.get("ip")

    return DiscoveredHost(
        resource_id=resource_id,
        name=name,
        connection_state=conn_state,
        power_state=power_state,
        ip_address=ip_address,
        cpu_cores=cpu_cores,
        memory_bytes=memory_bytes,
        hardware_vendor=raw.get("vendor", "VMware"),
        hardware_model=raw.get("model", "ESXi"),
        esxi_version=raw.get("version"),
        cluster_name=raw.get("cluster"),
        datacenter_name=raw.get("datacenter"),
        cpu_utilization_pct=float(raw.get("cpu_utilization_pct", 0.0)) if raw.get("cpu_utilization_pct") is not None else None,
        memory_utilization_pct=float(raw.get("memory_utilization_pct", 0.0)) if raw.get("memory_utilization_pct") is not None else None,
        raw_metadata=raw,
    )


def map_vsphere_vm(raw: Dict[str, Any]) -> DiscoveredVM:
    """Map raw vCenter VM object to DiscoveredVM."""
    resource_id = str(raw.get("vm") or raw.get("id") or raw.get("vm_id") or "vm-unknown")
    name = str(raw.get("name") or f"VM {resource_id}")
    power_state = str(raw.get("power_state") or "POWERED_ON")
    cpu_count = int(raw.get("cpu_count") or raw.get("v_cpu") or 2)

    mem_mib = raw.get("memory_size_MiB")
    if mem_mib:
        memory_bytes = int(mem_mib) * 1024 * 1024
    else:
        memory_bytes = int(raw.get("memory_bytes") or (raw.get("memory_gb", 4) * 1024 * 1024 * 1024))

    return DiscoveredVM(
        resource_id=resource_id,
        name=name,
        power_state=power_state,
        guest_os=raw.get("guest_OS") or raw.get("os"),
        ip_address=raw.get("ip_address") or raw.get("ip"),
        cpu_count=cpu_count,
        memory_bytes=memory_bytes,
        disk_bytes=int(raw.get("disk_bytes") or (raw.get("disk_gb", 40) * 1024 * 1024 * 1024)),
        host_resource_id=raw.get("host") or raw.get("host_id"),
        host_name=raw.get("host_name"),
        cpu_utilization_pct=float(raw.get("cpu_utilization_pct", 0.0)) if raw.get("cpu_utilization_pct") is not None else None,
        memory_utilization_pct=float(raw.get("memory_utilization_pct", 0.0)) if raw.get("memory_utilization_pct") is not None else None,
        snapshot_count=int(raw.get("snapshot_count") or raw.get("snapshots") or 0),
        raw_metadata=raw,
    )


def map_vsphere_datastore(raw: Dict[str, Any]) -> DiscoveredDatastore:
    """Map raw vCenter datastore object to DiscoveredDatastore."""
    resource_id = str(raw.get("datastore") or raw.get("id") or raw.get("ds_id") or "ds-unknown")
    name = str(raw.get("name") or f"Datastore {resource_id}")
    ds_type = str(raw.get("type") or "VMFS")
    capacity_bytes = int(raw.get("capacity") or (raw.get("capacity_tb", 1.0) * 1024 * 1024 * 1024 * 1024))
    free_bytes = int(raw.get("free_space") or (raw.get("free_tb", 0.5) * 1024 * 1024 * 1024 * 1024))
    accessible = bool(raw.get("accessible", True))

    return DiscoveredDatastore(
        resource_id=resource_id,
        name=name,
        type=ds_type,
        capacity_bytes=capacity_bytes,
        free_bytes=free_bytes,
        accessible=accessible,
        raw_metadata=raw,
    )


def extract_host_metrics(host: DiscoveredHost, timestamp: dt.datetime) -> List[NormalizedMetricSample]:
    """Derive normalized metric samples from host discovery if utilization values are present."""
    samples = []
    if host.cpu_utilization_pct is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="cpu_utilization",
                value=round(host.cpu_utilization_pct, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=dt.datetime.now(dt.timezone.utc),
            )
        )
    if host.memory_utilization_pct is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="memory_utilization",
                value=round(host.memory_utilization_pct, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=dt.datetime.now(dt.timezone.utc),
            )
        )
    return samples

