"""Mapper for translating VMware vSphere REST & PerfManager structures into CloudAxis schemas."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from app.integrations.schemas import (
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredNetworkDevice,
    DiscoveredVM,
    NormalizedMetricSample,
)
from app.integrations.vmware.schemas import PerfCounterSeries


def _to_int(val: Any, default: int = 0) -> int:
    try:
        if val is None or val == "":
            return default
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _to_float_or_none(val: Any) -> Optional[float]:
    try:
        if val is None or val == "":
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def _extract_mor_id(val: Any) -> Optional[str]:
    if isinstance(val, list):
        return str(val[0]) if val else None
    if isinstance(val, dict):
        return str(val.get("value") or val.get("host") or val.get("id") or "") or None
    if val is not None and str(val).strip():
        return str(val).strip()
    return None


def map_vsphere_host(
    raw: Dict[str, Any],
    *,
    props: Optional[Dict[str, Any]] = None,
    perf: Optional[PerfCounterSeries] = None,
) -> DiscoveredHost:
    """Map raw vCenter host object + optional PropertyCollector/PerfManager data to DiscoveredHost."""
    resource_id = str(raw.get("host") or raw.get("id") or raw.get("server_id") or "host-unknown")
    name = str(raw.get("name") or f"ESXi Host {resource_id}")
    conn_state = str(raw.get("connection_state") or "CONNECTED").lower()
    power_state = str(raw.get("power_state") or "POWERED_ON")

    props = props or {}
    cpu_cores = _to_int(
        props.get("summary.hardware.numCpuCores")
        or raw.get("cpu_cores")
        or raw.get("cores"),
        0,
    )
    cpu_mhz = _to_int(props.get("summary.hardware.cpuMhz") or raw.get("cpu_mhz"), 0) or None

    raw_mem_bytes = props.get("summary.hardware.memorySize") or raw.get("memory_bytes")
    if raw_mem_bytes is not None:
        memory_bytes = _to_int(raw_mem_bytes, 0)
    elif raw.get("memory_gb") is not None:
        memory_bytes = _to_int(raw.get("memory_gb"), 0) * 1024 * 1024 * 1024
    else:
        memory_bytes = 0

    ip_address = raw.get("ip_address") or raw.get("ip")
    cpu_pct = perf.cpu_usage_pct if perf and perf.cpu_usage_pct is not None else _to_float_or_none(raw.get("cpu_utilization_pct"))
    mem_pct = perf.memory_usage_pct if perf and perf.memory_usage_pct is not None else _to_float_or_none(raw.get("memory_utilization_pct"))
    net_gbps = perf.network_throughput_gbps if perf and perf.network_throughput_gbps is not None else _to_float_or_none(raw.get("network_throughput_gbps"))

    merged_meta = dict(raw)
    if props:
        merged_meta["soap_properties"] = props
    if perf:
        merged_meta["perf_series"] = perf.model_dump(exclude_none=True)

    return DiscoveredHost(
        resource_id=resource_id,
        name=name,
        connection_state=conn_state,
        power_state=power_state,
        ip_address=ip_address,
        cpu_cores=cpu_cores,
        cpu_mhz=cpu_mhz,
        memory_bytes=memory_bytes,
        hardware_vendor=props.get("summary.hardware.vendor") or raw.get("vendor") or "VMware",
        hardware_model=props.get("summary.hardware.model") or raw.get("model") or "ESXi",
        esxi_version=props.get("summary.config.product.version") or raw.get("version"),
        cluster_name=raw.get("cluster"),
        datacenter_name=raw.get("datacenter"),
        cpu_utilization_pct=cpu_pct,
        memory_utilization_pct=mem_pct,
        network_throughput_gbps=net_gbps,
        raw_metadata=merged_meta,
    )


def map_vsphere_vm(
    raw: Dict[str, Any],
    *,
    details: Optional[Dict[str, Any]] = None,
    guest: Optional[Dict[str, Any]] = None,
    props: Optional[Dict[str, Any]] = None,
    perf: Optional[PerfCounterSeries] = None,
    host_name_map: Optional[Dict[str, str]] = None,
) -> DiscoveredVM:
    """Map raw vCenter VM summary + REST detail + guest identity + PerfManager series."""
    details = details or {}
    guest = guest or {}
    props = props or {}
    host_name_map = host_name_map or {}

    resource_id = str(raw.get("vm") or raw.get("id") or raw.get("vm_id") or "vm-unknown")
    name = str(details.get("name") or raw.get("name") or f"VM {resource_id}")
    power_state = str(details.get("power_state") or raw.get("power_state") or "POWERED_ON")

    cpu_block = details.get("cpu") if isinstance(details.get("cpu"), dict) else {}
    cpu_count = _to_int(
        cpu_block.get("count") or raw.get("cpu_count") or raw.get("v_cpu"),
        1,
    )

    mem_block = details.get("memory") if isinstance(details.get("memory"), dict) else {}
    mem_mib = mem_block.get("size_MiB") or raw.get("memory_size_MiB")
    if mem_mib is not None:
        memory_bytes = _to_int(mem_mib, 0) * 1024 * 1024
    elif raw.get("memory_bytes") is not None:
        memory_bytes = _to_int(raw.get("memory_bytes"), 0)
    elif raw.get("memory_gb") is not None:
        memory_bytes = _to_int(raw.get("memory_gb"), 0) * 1024 * 1024 * 1024
    else:
        memory_bytes = 0

    # Disk bytes from /api/vcenter/vm/{id} disks dict/list or SOAP storage committed+uncommitted
    disk_bytes = 0
    disks_info = details.get("disks")
    if isinstance(disks_info, dict):
        for disk_entry in disks_info.values():
            if isinstance(disk_entry, dict):
                disk_bytes += _to_int(disk_entry.get("capacity"), 0)
    elif isinstance(disks_info, list):
        for disk_entry in disks_info:
            if isinstance(disk_entry, dict):
                disk_bytes += _to_int(disk_entry.get("capacity"), 0)
    if disk_bytes == 0:
        committed = _to_int(props.get("summary.storage.committed"), 0)
        uncommitted = _to_int(props.get("summary.storage.uncommitted"), 0)
        if committed + uncommitted > 0:
            disk_bytes = committed + uncommitted
        elif raw.get("disk_bytes") is not None:
            disk_bytes = _to_int(raw.get("disk_bytes"), 0)
        elif raw.get("disk_gb") is not None:
            disk_bytes = _to_int(raw.get("disk_gb"), 0) * 1024 * 1024 * 1024

    host_resource_id = (
        _extract_mor_id(props.get("runtime.host"))
        or _extract_mor_id(details.get("host"))
        or _extract_mor_id(raw.get("host"))
        or _extract_mor_id(raw.get("host_id"))
    )
    host_name = raw.get("host_name") or (host_name_map.get(host_resource_id) if host_resource_id else None)

    guest_os_field = guest.get("full_name")
    if isinstance(guest_os_field, dict):
        guest_os = guest_os_field.get("default_message") or guest_os_field.get("id")
    else:
        guest_os = (
            guest_os_field
            or props.get("guest.guestFullName")
            or details.get("guest_OS")
            or raw.get("guest_OS")
            or raw.get("os")
        )

    ip_address = (
        guest.get("ip_address")
        or props.get("guest.ipAddress")
        or details.get("ip_address")
        or raw.get("ip_address")
        or raw.get("ip")
    )
    if isinstance(ip_address, list):
        ip_address = ip_address[0] if ip_address else None

    ds_ids_raw = props.get("datastore")
    datastore_ids = [str(x) for x in ds_ids_raw] if isinstance(ds_ids_raw, list) else []

    cpu_pct = perf.cpu_usage_pct if perf and perf.cpu_usage_pct is not None else _to_float_or_none(raw.get("cpu_utilization_pct"))
    mem_pct = perf.memory_usage_pct if perf and perf.memory_usage_pct is not None else _to_float_or_none(raw.get("memory_utilization_pct"))
    net_gbps = perf.network_throughput_gbps if perf and perf.network_throughput_gbps is not None else _to_float_or_none(raw.get("network_throughput_gbps"))

    merged_meta = dict(raw)
    if details:
        merged_meta["details"] = details
    if guest:
        merged_meta["guest"] = guest
    if props:
        merged_meta["soap_properties"] = props
    if perf:
        merged_meta["perf_series"] = perf.model_dump(exclude_none=True)

    return DiscoveredVM(
        resource_id=resource_id,
        name=name,
        power_state=power_state,
        guest_os=guest_os,
        ip_address=ip_address,
        cpu_count=cpu_count,
        memory_bytes=memory_bytes,
        disk_bytes=disk_bytes,
        host_resource_id=host_resource_id,
        host_name=host_name,
        datastore_resource_ids=datastore_ids,
        cpu_utilization_pct=cpu_pct,
        memory_utilization_pct=mem_pct,
        network_throughput_gbps=net_gbps,
        snapshot_count=_to_int(raw.get("snapshot_count") or raw.get("snapshots"), 0),
        raw_metadata=merged_meta,
    )


def map_vsphere_datastore(
    raw: Dict[str, Any],
    *,
    details: Optional[Dict[str, Any]] = None,
) -> DiscoveredDatastore:
    """Map raw vCenter datastore object + optional detail payload to DiscoveredDatastore."""
    details = details or {}
    resource_id = str(raw.get("datastore") or raw.get("id") or raw.get("ds_id") or "ds-unknown")
    name = str(details.get("name") or raw.get("name") or f"Datastore {resource_id}")
    ds_type = str(details.get("type") or raw.get("type") or "VMFS")
    capacity_bytes = _to_int(
        raw.get("capacity") if raw.get("capacity") is not None else int(float(raw.get("capacity_tb", 0.0)) * (1024**4)),
        0,
    )
    free_bytes = _to_int(
        raw.get("free_space") if raw.get("free_space") is not None else int(float(raw.get("free_tb", 0.0)) * (1024**4)),
        0,
    )
    accessible = bool(details.get("accessible", raw.get("accessible", True)))
    multiple_host_access = bool(details.get("multiple_host_access", raw.get("multiple_host_access", False)))

    return DiscoveredDatastore(
        resource_id=resource_id,
        name=name,
        type=ds_type,
        capacity_bytes=capacity_bytes,
        free_bytes=free_bytes,
        accessible=accessible,
        multiple_host_access=multiple_host_access,
        raw_metadata={**raw, **({"details": details} if details else {})},
    )


def map_vsphere_network(raw: Dict[str, Any]) -> DiscoveredNetworkDevice:
    """Map vCenter /api/vcenter/network object to DiscoveredNetworkDevice."""
    resource_id = str(raw.get("network") or raw.get("id") or "net-unknown")
    name = str(raw.get("name") or f"vSphere Network {resource_id}")
    raw_type = str(raw.get("type") or "STANDARD_PORTGROUP").upper()
    if "DISTRIBUTED" in raw_type:
        dev_type = "Distributed Switch Portgroup"
    elif "OPAQUE" in raw_type:
        dev_type = "NSX Segment"
    else:
        dev_type = "vSwitch Portgroup"

    return DiscoveredNetworkDevice(
        resource_id=resource_id,
        name=name,
        device_type=dev_type,
        vendor="VMware vSphere",
        ip_address=raw.get("ip_address"),
        throughput_gbps=float(raw.get("throughput_gbps") or 0.0),
        latency_ms=float(raw.get("latency_ms") or 0.0),
        packet_loss=float(raw.get("packet_loss") or 0.0),
        status="healthy",
        raw_metadata=raw,
    )


def extract_host_metrics(
    host: DiscoveredHost,
    timestamp: dt.datetime,
    *,
    perf: Optional[PerfCounterSeries] = None,
) -> List[NormalizedMetricSample]:
    """Derive normalized metric samples from host discovery & PerfManager ONLY when real values exist."""
    samples: List[NormalizedMetricSample] = []
    collected_at = dt.datetime.now(dt.timezone.utc)

    cpu_val = perf.cpu_usage_pct if perf and perf.cpu_usage_pct is not None else host.cpu_utilization_pct
    mem_val = perf.memory_usage_pct if perf and perf.memory_usage_pct is not None else host.memory_utilization_pct
    net_val = perf.network_throughput_gbps if perf and perf.network_throughput_gbps is not None else host.network_throughput_gbps

    if cpu_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="cpu_utilization",
                value=round(cpu_val, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=collected_at,
            )
        )
    if mem_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="memory_utilization",
                value=round(mem_val, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=collected_at,
            )
        )
    if net_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="network_throughput",
                value=round(net_val, 4),
                unit="Gbps",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=collected_at,
            )
        )
    if perf and perf.disk_throughput_kbps is not None:
        samples.append(
            NormalizedMetricSample(
                source=host.name,
                metric="disk_activity",
                value=round(perf.disk_throughput_kbps, 2),
                unit="KBps",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=host.resource_id,
                resource_type="host",
                collected_at=collected_at,
            )
        )
    return samples


def extract_vm_metrics(
    vm: DiscoveredVM,
    timestamp: dt.datetime,
    *,
    perf: Optional[PerfCounterSeries] = None,
) -> List[NormalizedMetricSample]:
    """Derive normalized VM metric samples ONLY when real PerfManager/API values exist."""
    samples: List[NormalizedMetricSample] = []
    collected_at = dt.datetime.now(dt.timezone.utc)

    cpu_val = perf.cpu_usage_pct if perf and perf.cpu_usage_pct is not None else vm.cpu_utilization_pct
    mem_val = perf.memory_usage_pct if perf and perf.memory_usage_pct is not None else vm.memory_utilization_pct
    net_val = perf.network_throughput_gbps if perf and perf.network_throughput_gbps is not None else vm.network_throughput_gbps

    if cpu_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=vm.name,
                metric="cpu_utilization",
                value=round(cpu_val, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=vm.resource_id,
                resource_type="vm",
                collected_at=collected_at,
            )
        )
    if mem_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=vm.name,
                metric="memory_utilization",
                value=round(mem_val, 2),
                unit="%",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=vm.resource_id,
                resource_type="vm",
                collected_at=collected_at,
            )
        )
    if net_val is not None:
        samples.append(
            NormalizedMetricSample(
                source=vm.name,
                metric="network_throughput",
                value=round(net_val, 4),
                unit="Gbps",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=vm.resource_id,
                resource_type="vm",
                collected_at=collected_at,
            )
        )
    if perf and perf.disk_throughput_kbps is not None:
        samples.append(
            NormalizedMetricSample(
                source=vm.name,
                metric="disk_activity",
                value=round(perf.disk_throughput_kbps, 2),
                unit="KBps",
                recorded_at=timestamp,
                provider="vmware",
                resource_id=vm.resource_id,
                resource_type="vm",
                collected_at=collected_at,
            )
        )
    return samples
