"""Telemetry Ingestion and Inventory Synchronization Service."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import math
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.core.events import notify_worker_telemetry_committed
from app.integrations.base import BaseInfrastructureProvider
from app.integrations.registry import ProviderRegistry, decrypt_secret
from app.integrations.schemas import (
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredNetworkDevice,
    DiscoveredVM,
    NormalizedMetricSample,
)
from app.models.alert import Alert, AlertSeverity
from app.models.connection import InfrastructureConnection
from app.models.monitoring import MetricSample
from app.models.network import NetworkDevice
from app.models.server import PhysicalServer
from app.models.storage import Datastore
from app.models.vm import VirtualMachine
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.topology import TopologyRepository
from app.repositories.vm import VMRepository
from app.services.setting_service import SettingsRepository, SettingsService

logger = logging.getLogger("cloudaxis.telemetry")

# Default fallback thresholds if settings cannot be loaded
DEFAULT_THRESHOLDS = {
    "cpu_utilization": 85.0,
    "memory_utilization": 90.0,
    "storage_utilization": 85.0,
}


def _scoped_resource_code(prefix: str, connection_id: Optional[int], resource_id: str) -> str:
    """Build a deterministic, unique <=32 char identifier scoped to connection_id when present."""
    clean = resource_id.strip().upper().replace(" ", "-")
    if connection_id is None:
        base = f"{prefix}-{clean}"
        if len(base) <= 32:
            return base
        digest = hashlib.sha1(resource_id.encode("utf-8")).hexdigest()[:8].upper()
        return f"{prefix}-{clean[: 32 - len(prefix) - 10]}-{digest}"

    base = f"{prefix}-C{connection_id}-{clean}"
    if len(base) <= 32:
        return base
    digest = hashlib.sha1(f"{connection_id}:{resource_id}".encode("utf-8")).hexdigest()[:8].upper()
    head = f"{prefix}-C{connection_id}-"
    avail = max(4, 32 - len(head) - 9)
    return f"{head}{clean[:avail]}-{digest}"


class IngestionCycleResult:
    def __init__(self, connection_id: str):
        self.connection_id = connection_id
        self.success: bool = False
        self.hosts_synced: int = 0
        self.vms_synced: int = 0
        self.datastores_synced: int = 0
        self.network_synced: int = 0
        self.metrics_collected: int = 0
        self.metrics_persisted: int = 0
        self.metrics_rejected: int = 0
        self.alerts_created: int = 0
        self.alerts_resolved: int = 0
        self.error_message: Optional[str] = None
        self.duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "success": self.success,
            "hosts_synced": self.hosts_synced,
            "vms_synced": self.vms_synced,
            "datastores_synced": self.datastores_synced,
            "network_synced": self.network_synced,
            "metrics_collected": self.metrics_collected,
            "metrics_persisted": self.metrics_persisted,
            "metrics_rejected": self.metrics_rejected,
            "alerts_created": self.alerts_created,
            "alerts_resolved": self.alerts_resolved,
            "error_message": self.error_message,
            "duration_ms": round(self.duration_ms, 2),
        }


class TelemetryIngestionService:
    def __init__(
        self,
        connection_repo: ConnectionRepository,
        monitoring_repo: MonitoringRepository,
        server_repo: ServerRepository,
        vm_repo: VMRepository,
        storage_repo: StorageRepository,
        alert_repo: AlertRepository,
        network_repo: Optional[NetworkRepository] = None,
        thresholds: Optional[Dict[str, float]] = None,
        topology_repo: Optional[TopologyRepository] = None,
        settings_repo: Optional[SettingsRepository] = None,
    ):
        self.connection_repo = connection_repo
        self.monitoring_repo = monitoring_repo
        self.server_repo = server_repo
        self.vm_repo = vm_repo
        self.storage_repo = storage_repo
        self.alert_repo = alert_repo
        self.network_repo = network_repo
        self.topology_repo = topology_repo or TopologyRepository(server_repo.session)
        self.settings_repo = settings_repo or SettingsRepository(server_repo.session)
        self._explicit_thresholds = thresholds is not None
        self.thresholds = thresholds or get_settings().alert_thresholds or DEFAULT_THRESHOLDS

    def validate_metric_sample(self, sample: NormalizedMetricSample) -> bool:
        """Validate an individual metric sample. Rejects NaN, Inf, empty sources, out-of-range values."""
        if not sample.source or not sample.metric:
            return False
        if not isinstance(sample.value, (int, float)) or isinstance(sample.value, bool):
            return False
        if math.isnan(sample.value) or math.isinf(sample.value):
            return False
        if sample.value < 0.0:
            return False
        if sample.unit in ("%", "percent") and sample.value > 100.0:
            return False
        if not sample.recorded_at:
            return False
        return True

    def normalize_samples(
        self,
        raw_samples: List[NormalizedMetricSample],
        *,
        connection_id: Optional[int] = None,
    ) -> Tuple[List[MetricSample], int]:
        """Validate raw metric samples and convert to ORM entities. Returns (valid_samples, rejected_count)."""
        valid: List[MetricSample] = []
        rejected = 0

        for r in raw_samples:
            if not self.validate_metric_sample(r):
                rejected += 1
                continue

            unit_norm = "%" if r.unit == "percent" else r.unit
            entity = MetricSample(
                source=r.source,
                metric=r.metric,
                value=round(float(r.value), 2),
                unit=unit_norm,
                recorded_at=r.recorded_at,
                connection_id=connection_id,
                provider=r.provider,
                resource_id=r.resource_id,
                resource_type=r.resource_type,
                collected_at=r.collected_at or dt.datetime.now(dt.timezone.utc),
                metadata_json=json.dumps(r.metadata) if r.metadata else None,
            )
            valid.append(entity)

        return valid, rejected

    async def sync_inventory(
        self,
        provider_name: str,
        hosts: List[DiscoveredHost],
        vms: List[DiscoveredVM],
        datastores: List[DiscoveredDatastore],
        *,
        connection_id: Optional[int] = None,
        network_devices: Optional[List[DiscoveredNetworkDevice]] = None,
    ) -> Tuple[int, int, int]:
        """Synchronize discovered infrastructure resources scoped by connection_id."""
        now = dt.datetime.now(dt.timezone.utc)
        host_map: Dict[str, PhysicalServer] = {}

        # 1. Sync Hosts
        hosts_synced = 0
        for h in hosts:
            srv_code = _scoped_resource_code("SRV", connection_id, h.resource_id)
            existing = await self.server_repo.get_by_provider_resource_id(
                h.resource_id, connection_id=connection_id
            )
            if not existing:
                existing = await self.server_repo.get_by_server_id(srv_code)

            cpu_val = h.cpu_utilization_pct if h.cpu_utilization_pct is not None else 0.0
            mem_val = h.memory_utilization_pct if h.memory_utilization_pct is not None else 0.0
            status_val = "healthy" if h.connection_state == "connected" else "warning"

            if existing:
                existing.name = h.name
                existing.ip = h.ip_address or existing.ip
                existing.cpu = cpu_val
                existing.memory = mem_val
                existing.status = status_val
                existing.connection_id = connection_id
                existing.provider = provider_name
                existing.provider_resource_id = h.resource_id
                existing.last_sync_at = now
                server_obj = await self.server_repo.update(existing)
            else:
                server_obj = PhysicalServer(
                    server_id=srv_code,
                    name=h.name,
                    ip=h.ip_address or "10.0.0.1",
                    location=h.datacenter_name or "Datacenter-1",
                    rack=h.cluster_name or "Rack-1",
                    os=f"{h.hardware_vendor or 'VMware'} {h.esxi_version or 'ESXi'}",
                    cpu=cpu_val,
                    memory=mem_val,
                    storage=0.0,
                    temperature=35.0,
                    status=status_val,
                    owner="Infrastructure Team",
                    department="IT Infrastructure",
                    connection_id=connection_id,
                    provider=provider_name,
                    provider_resource_id=h.resource_id,
                    last_sync_at=now,
                )
                server_obj = await self.server_repo.create(server_obj)

            host_map[h.resource_id] = server_obj
            hosts_synced += 1

        # 2. Sync VMs
        vms_synced = 0
        vm_counts_by_host_id: Dict[int, int] = {}
        for v in vms:
            vm_code = _scoped_resource_code("VM", connection_id, v.resource_id)
            existing_vm = await self.vm_repo.get_by_provider_resource_id(
                v.resource_id, connection_id=connection_id
            )
            if not existing_vm:
                existing_vm = await self.vm_repo.get_by_vm_id(vm_code)

            host_parent = host_map.get(v.host_resource_id) if v.host_resource_id else None
            host_id = host_parent.id if host_parent else None
            host_name = host_parent.name if host_parent else (v.host_name or "Unassigned Host")

            if host_id is not None:
                vm_counts_by_host_id[host_id] = vm_counts_by_host_id.get(host_id, 0) + 1

            mem_gb = max(1, v.memory_bytes // (1024 * 1024 * 1024))
            disk_gb = max(10, v.disk_bytes // (1024 * 1024 * 1024))
            vm_status = "healthy" if v.power_state.upper() == "POWERED_ON" else "offline"

            cpu_pct = v.cpu_utilization_pct if v.cpu_utilization_pct is not None else 0.0
            mem_pct = v.memory_utilization_pct if v.memory_utilization_pct is not None else 0.0

            if existing_vm:
                existing_vm.name = v.name
                existing_vm.host_id = host_id
                existing_vm.host_name = host_name
                existing_vm.os = v.guest_os or existing_vm.os
                existing_vm.v_cpu = v.cpu_count
                existing_vm.memory_gb = mem_gb
                existing_vm.disk_gb = disk_gb
                existing_vm.cpu = cpu_pct
                existing_vm.memory = mem_pct
                existing_vm.status = vm_status
                existing_vm.ip = v.ip_address or existing_vm.ip
                existing_vm.connection_id = connection_id
                existing_vm.provider = provider_name
                existing_vm.provider_resource_id = v.resource_id
                existing_vm.last_sync_at = now
                await self.vm_repo.update(existing_vm)
            else:
                new_vm = VirtualMachine(
                    vm_id=vm_code,
                    name=v.name,
                    host_id=host_id,
                    host_name=host_name,
                    os=v.guest_os or "Linux (x86_64)",
                    v_cpu=v.cpu_count,
                    memory_gb=mem_gb,
                    disk_gb=disk_gb,
                    cpu=cpu_pct,
                    memory=mem_pct,
                    status=vm_status,
                    ip=v.ip_address or "10.0.0.100",
                    owner="DevOps Team",
                    department="Engineering",
                    snapshots=v.snapshot_count,
                    connection_id=connection_id,
                    provider=provider_name,
                    provider_resource_id=v.resource_id,
                    last_sync_at=now,
                )
                await self.vm_repo.create(new_vm)

            vms_synced += 1

        # Reconcile host vm_count accurately from assigned VMs
        for server_obj in host_map.values():
            actual_count = await self.vm_repo.count_by_server(server_obj.id)
            target_count = max(actual_count, vm_counts_by_host_id.get(server_obj.id, 0))
            if server_obj.vm_count != target_count:
                server_obj.vm_count = target_count
                await self.server_repo.update(server_obj)

        # 3. Sync Datastores
        datastores_synced = 0
        for d in datastores:
            ds_code = _scoped_resource_code("DS", connection_id, d.resource_id)
            existing_ds = await self.storage_repo.get_by_provider_resource_id(
                d.resource_id, connection_id=connection_id
            )
            if not existing_ds:
                existing_ds = await self.storage_repo.get_by_ds_id(ds_code)

            cap_tb = round(d.capacity_bytes / (1024 * 1024 * 1024 * 1024), 2)
            used_bytes = max(0, d.capacity_bytes - d.free_bytes)
            used_tb = round(used_bytes / (1024 * 1024 * 1024 * 1024), 2)
            ds_status = "healthy" if d.accessible else "critical"

            if existing_ds:
                existing_ds.name = d.name
                existing_ds.type = d.type
                existing_ds.capacity_tb = cap_tb
                existing_ds.used_tb = used_tb
                existing_ds.status = ds_status
                existing_ds.connection_id = connection_id
                existing_ds.provider = provider_name
                existing_ds.provider_resource_id = d.resource_id
                existing_ds.last_sync_at = now
                await self.storage_repo.update(existing_ds)
            else:
                new_ds = Datastore(
                    ds_id=ds_code,
                    name=d.name,
                    type=d.type,
                    capacity_tb=cap_tb,
                    used_tb=used_tb,
                    status=ds_status,
                    location="SAN-Cluster",
                    connection_id=connection_id,
                    provider=provider_name,
                    provider_resource_id=d.resource_id,
                    last_sync_at=now,
                )
                await self.storage_repo.create(new_ds)

            datastores_synced += 1

        # 4. Sync Network Devices (if supported by provider & network_repo wired)
        if network_devices and self.network_repo:
            for nd in network_devices:
                dev_code = _scoped_resource_code("NET", connection_id, nd.resource_id)
                existing_nd = await self.network_repo.get_by_provider_resource_id(
                    nd.resource_id, connection_id=connection_id
                )
                if not existing_nd:
                    existing_nd = await self.network_repo.get_by_dev_id(dev_code)

                if existing_nd:
                    existing_nd.name = nd.name
                    existing_nd.type = nd.device_type
                    existing_nd.vendor = nd.vendor or existing_nd.vendor
                    existing_nd.ip = nd.ip_address or existing_nd.ip
                    existing_nd.throughput_gbps = nd.throughput_gbps
                    existing_nd.latency_ms = nd.latency_ms
                    existing_nd.packet_loss = nd.packet_loss
                    existing_nd.status = nd.status
                    existing_nd.connection_id = connection_id
                    existing_nd.provider = provider_name
                    existing_nd.provider_resource_id = nd.resource_id
                    existing_nd.last_sync_at = now
                    await self.network_repo.update(existing_nd)
                else:
                    new_nd = NetworkDevice(
                        dev_id=dev_code,
                        name=nd.name,
                        type=nd.device_type,
                        vendor=nd.vendor,
                        ip=nd.ip_address,
                        throughput_gbps=nd.throughput_gbps,
                        latency_ms=nd.latency_ms,
                        packet_loss=nd.packet_loss,
                        status=nd.status,
                        connection_id=connection_id,
                        provider=provider_name,
                        provider_resource_id=nd.resource_id,
                        last_sync_at=now,
                    )
                    await self.network_repo.create(new_nd)

        # 5. Persist Infrastructure Topology Relationships (host->datastore, host->network, vm->host, vm->datastore)
        link_edges: List[Tuple[str, str, str, str, str]] = []
        for h in hosts:
            soap_props = h.raw_metadata.get("soap_properties", {}) if isinstance(h.raw_metadata, dict) else {}
            ds_refs = (
                h.raw_metadata.get("datastores")
                or soap_props.get("datastore")
                or []
            ) if isinstance(h.raw_metadata, dict) else []
            for ds_ref in ds_refs:
                if ds_ref:
                    link_edges.append(("host", h.resource_id, "host_mounts_datastore", "datastore", str(ds_ref)))

            net_refs = (
                h.raw_metadata.get("networks")
                or soap_props.get("network")
                or []
            ) if isinstance(h.raw_metadata, dict) else []
            for net_ref in net_refs:
                if net_ref:
                    link_edges.append(("host", h.resource_id, "host_uplink_network", "network", str(net_ref)))

        for v in vms:
            if v.host_resource_id:
                link_edges.append(("vm", v.resource_id, "vm_runs_on_host", "host", v.host_resource_id))
            for ds_ref in v.datastore_resource_ids:
                if ds_ref:
                    link_edges.append(("vm", v.resource_id, "vm_uses_datastore", "datastore", str(ds_ref)))

        if self.topology_repo and link_edges:
            await self.topology_repo.replace_connection_links(
                connection_id,
                provider_name,
                link_edges,
                synced_at=now,
            )

        return hosts_synced, vms_synced, datastores_synced

    async def evaluate_alerts(
        self,
        samples: List[NormalizedMetricSample],
        *,
        connection_id: Optional[int] = None,
        provider: Optional[str] = None,
    ) -> Tuple[int, int]:
        """Evaluate metric thresholds ONLY on valid samples and manage deduplicated alert lifecycle."""
        now = dt.datetime.now(dt.timezone.utc)
        created_count = 0
        resolved_count = 0

        for sample in samples:
            if not self.validate_metric_sample(sample):
                continue

            threshold = self.thresholds.get(sample.metric)
            if threshold is None:
                continue

            scope = f"conn:{connection_id}:" if connection_id is not None else ""
            dedup_key = f"{scope}{sample.resource_type}:{sample.resource_id or sample.source}:{sample.metric}"
            if len(dedup_key) > 120:
                dedup_key = dedup_key[:100] + "-" + hashlib.sha1(dedup_key.encode("utf-8")).hexdigest()[:16]

            is_breached = sample.value >= threshold
            # Hysteresis: recover if 5% below threshold
            recovery_threshold = max(0.0, threshold - 5.0)
            is_recovered = sample.value <= recovery_threshold

            existing_active = await self.alert_repo.get_active_by_dedup_key(dedup_key)

            if is_breached:
                severity = (
                    AlertSeverity.CRITICAL.value
                    if sample.value >= (threshold + 10.0)
                    else AlertSeverity.WARNING.value
                )
                title = (
                    f"High {sample.metric.replace('_', ' ').title()} on {sample.source}: "
                    f"{sample.value:.1f}{sample.unit or ''} (Threshold: {threshold:.1f}{sample.unit or ''})"
                )

                if existing_active:
                    existing_active.observed_value = sample.value
                    existing_active.severity = severity
                    existing_active.title = title
                    await self.alert_repo.update(existing_active)
                else:
                    alert_id = f"ALT-{sample.resource_type[:3].upper()}-{uuid.uuid4().hex[:8].upper()}"
                    new_alert = Alert(
                        alert_id=alert_id,
                        severity=severity,
                        title=title,
                        source=sample.source,
                        triggered_at=now,
                        acknowledged=False,
                        resolved=False,
                        assignee=None,
                        connection_id=connection_id,
                        provider=provider or sample.provider,
                        dedup_key=dedup_key,
                        metric_name=sample.metric,
                        observed_value=sample.value,
                        threshold_value=threshold,
                    )
                    await self.alert_repo.create(new_alert)
                    created_count += 1
            elif is_recovered and existing_active:
                existing_active.resolved = True
                existing_active.resolved_at = now
                existing_active.observed_value = sample.value
                await self.alert_repo.update(existing_active)
                resolved_count += 1

        return created_count, resolved_count

    async def ingest_from_provider(
        self, connection: InfrastructureConnection
    ) -> IngestionCycleResult:
        """Execute a complete discovery, collection, and alerting cycle for a connection."""
        start_time = dt.datetime.now(dt.timezone.utc)
        result = IngestionCycleResult(connection.connection_id)

        try:
            # Refresh dynamic workspace alert thresholds unless explicitly overridden in constructor
            if not self._explicit_thresholds and self.settings_repo:
                try:
                    overrides = await SettingsService(self.settings_repo).get_runtime_overrides()
                    self.thresholds = overrides["thresholds"]  # type: ignore[assignment]
                except Exception:
                    pass

            decrypted_password = decrypt_secret(connection.password_encrypted or "")

            provider = ProviderRegistry.create_provider(
                provider_type=connection.provider_type,
                endpoint=connection.endpoint,
                port=connection.port,
                username=connection.username,
                password=decrypted_password,
                verify_ssl=connection.verify_ssl,
            )

            async with provider:
                # 1. Discover resources
                hosts = await provider.discover_hosts()
                vms = await provider.discover_virtual_machines()
                datastores = await provider.discover_datastores()
                net_devices = await provider.discover_network_devices()

                h_sync, v_sync, d_sync = await self.sync_inventory(
                    provider.provider_name,
                    hosts,
                    vms,
                    datastores,
                    connection_id=connection.id,
                    network_devices=net_devices,
                )
                result.hosts_synced = h_sync
                result.vms_synced = v_sync
                result.datastores_synced = d_sync
                result.network_synced = len(net_devices)

                # 2. Collect metrics
                raw_metrics = await provider.collect_metrics()
                result.metrics_collected = len(raw_metrics)

                # 3. Validate & Normalize BEFORE persistence and BEFORE alert evaluation
                valid_raw = [m for m in raw_metrics if self.validate_metric_sample(m)]
                valid_samples, rejected = self.normalize_samples(
                    raw_metrics, connection_id=connection.id
                )
                result.metrics_rejected = rejected

                # 4. Persist
                persisted = await self.monitoring_repo.create_batch(valid_samples)
                result.metrics_persisted = persisted

                # 5. Evaluate Alerts ONLY on validated samples
                a_created, a_resolved = await self.evaluate_alerts(
                    valid_raw,
                    connection_id=connection.id,
                    provider=provider.provider_name,
                )
                result.alerts_created = a_created
                result.alerts_resolved = a_resolved

            await self.connection_repo.update_sync_status(connection, "connected")
            result.success = True
            await notify_worker_telemetry_committed(
                provider=provider.provider_name,
                connection_id=connection.connection_id,
                metrics_persisted=result.metrics_persisted,
                alerts_created=result.alerts_created,
                alerts_resolved=result.alerts_resolved,
            )

        except Exception as e:
            logger.error(
                f"Ingestion cycle failed for connection {connection.connection_id}: {e}",
                exc_info=True,
            )
            result.success = False
            result.error_message = str(e)
            await self.connection_repo.update_sync_status(
                connection, "error", last_error=str(e)
            )

        end_time = dt.datetime.now(dt.timezone.utc)
        result.duration_ms = (end_time - start_time).total_seconds() * 1000.0
        return result
