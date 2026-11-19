"""Telemetry Ingestion and Inventory Synchronization Service."""
from __future__ import annotations

import datetime as dt
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

from app.integrations.base import BaseInfrastructureProvider
from app.integrations.registry import ProviderRegistry, decrypt_secret
from app.integrations.schemas import (
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredVM,
    NormalizedMetricSample,
)
from app.models.alert import Alert, AlertSeverity
from app.models.connection import InfrastructureConnection
from app.models.monitoring import MetricSample
from app.models.server import PhysicalServer
from app.models.storage import Datastore
from app.models.vm import VirtualMachine
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.vm import VMRepository

logger = logging.getLogger("cloudaxis.telemetry")

# Configurable default threshold settings
DEFAULT_THRESHOLDS = {
    "cpu_utilization": 85.0,
    "memory_utilization": 90.0,
    "storage_utilization": 85.0,
}


class IngestionCycleResult:
    def __init__(self, connection_id: str):
        self.connection_id = connection_id
        self.success: bool = False
        self.hosts_synced: int = 0
        self.vms_synced: int = 0
        self.datastores_synced: int = 0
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
        thresholds: Optional[Dict[str, float]] = None,
    ):
        self.connection_repo = connection_repo
        self.monitoring_repo = monitoring_repo
        self.server_repo = server_repo
        self.vm_repo = vm_repo
        self.storage_repo = storage_repo
        self.alert_repo = alert_repo
        self.thresholds = thresholds or DEFAULT_THRESHOLDS

    def validate_metric_sample(self, sample: NormalizedMetricSample) -> bool:
        """Validate an individual metric sample. Rejects NaN, Inf, empty sources, invalid numbers."""
        if not sample.source or not sample.metric:
            return False
        if not isinstance(sample.value, (int, float)):
            return False
        if math.isnan(sample.value) or math.isinf(sample.value):
            return False
        # Percentages must not be negative
        if sample.unit == "%" and sample.value < 0.0:
            return False
        if not sample.recorded_at:
            return False
        return True

    def normalize_samples(
        self, raw_samples: List[NormalizedMetricSample]
    ) -> Tuple[List[MetricSample], int]:
        """Validate raw metric samples and convert to ORM entities. Returns (valid_samples, rejected_count)."""
        valid: List[MetricSample] = []
        rejected = 0

        for r in raw_samples:
            if not self.validate_metric_sample(r):
                rejected += 1
                continue

            entity = MetricSample(
                source=r.source,
                metric=r.metric,
                value=round(float(r.value), 2),
                unit=r.unit,
                recorded_at=r.recorded_at,
                provider=r.provider,
                resource_id=r.resource_id,
                resource_type=r.resource_type,
                collected_at=r.collected_at or dt.datetime.now(dt.timezone.utc),
            )
            valid.append(entity)

        return valid, rejected

    async def sync_inventory(
        self,
        provider_name: str,
        hosts: List[DiscoveredHost],
        vms: List[DiscoveredVM],
        datastores: List[DiscoveredDatastore],
    ) -> Tuple[int, int, int]:
        """Synchronize discovered infrastructure resources into existing inventory tables."""
        now = dt.datetime.now(dt.timezone.utc)
        host_map: Dict[str, PhysicalServer] = {}

        # 1. Sync Hosts
        hosts_synced = 0
        for h in hosts:
            existing = await self.server_repo.get_by_provider_resource_id(h.resource_id)
            if not existing:
                # Check by name or server_id
                existing = await self.server_repo.get_by_server_id(f"SRV-{h.resource_id.upper()}")

            cpu_val = h.cpu_utilization_pct if h.cpu_utilization_pct is not None else 0.0
            mem_val = h.memory_utilization_pct if h.memory_utilization_pct is not None else 0.0
            status_val = "healthy" if h.connection_state == "connected" else "warning"

            if existing:
                existing.name = h.name
                existing.ip = h.ip_address or existing.ip
                existing.cpu = cpu_val
                existing.memory = mem_val
                existing.status = status_val
                existing.provider_resource_id = h.resource_id
                existing.last_sync_at = now
                server_obj = await self.server_repo.update(existing)
            else:
                server_obj = PhysicalServer(
                    server_id=f"SRV-{h.resource_id.upper()}",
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
                    provider_resource_id=h.resource_id,
                    last_sync_at=now,
                )
                server_obj = await self.server_repo.create(server_obj)

            host_map[h.resource_id] = server_obj
            hosts_synced += 1

        # 2. Sync VMs
        vms_synced = 0
        for v in vms:
            existing_vm = await self.vm_repo.get_by_provider_resource_id(v.resource_id)
            if not existing_vm:
                existing_vm = await self.vm_repo.get_by_vm_id(f"VM-{v.resource_id.upper()}")

            host_parent = host_map.get(v.host_resource_id) if v.host_resource_id else None
            host_id = host_parent.id if host_parent else None
            host_name = host_parent.name if host_parent else (v.host_name or "Unassigned Host")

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
                existing_vm.provider_resource_id = v.resource_id
                existing_vm.last_sync_at = now
                await self.vm_repo.update(existing_vm)
            else:
                new_vm = VirtualMachine(
                    vm_id=f"VM-{v.resource_id.upper()}",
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
                    provider_resource_id=v.resource_id,
                    last_sync_at=now,
                )
                await self.vm_repo.create(new_vm)

            vms_synced += 1

        # 3. Sync Datastores
        datastores_synced = 0
        for d in datastores:
            existing_ds = await self.storage_repo.get_by_provider_resource_id(d.resource_id)
            if not existing_ds:
                existing_ds = await self.storage_repo.get_by_ds_id(f"DS-{d.resource_id.upper()}")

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
                existing_ds.provider_resource_id = d.resource_id
                existing_ds.last_sync_at = now
                await self.storage_repo.update(existing_ds)
            else:
                new_ds = Datastore(
                    ds_id=f"DS-{d.resource_id.upper()}",
                    name=d.name,
                    type=d.type,
                    capacity_tb=cap_tb,
                    used_tb=used_tb,
                    status=ds_status,
                    location="SAN-Cluster",
                    provider_resource_id=d.resource_id,
                    last_sync_at=now,
                )
                await self.storage_repo.create(new_ds)

            datastores_synced += 1

        return hosts_synced, vms_synced, datastores_synced

    async def evaluate_alerts(
        self, samples: List[NormalizedMetricSample]
    ) -> Tuple[int, int]:
        """Evaluate metric thresholds and manage deduplicated alert lifecycle."""
        now = dt.datetime.now(dt.timezone.utc)
        created_count = 0
        resolved_count = 0

        for sample in samples:
            threshold = self.thresholds.get(sample.metric)
            if threshold is None:
                continue

            dedup_key = f"{sample.resource_type}:{sample.resource_id or sample.source}:{sample.metric}"
            is_breached = sample.value >= threshold
            # Hysteresis: recover if 5% below threshold
            recovery_threshold = max(0.0, threshold - 5.0)
            is_recovered = sample.value <= recovery_threshold

            existing_active = await self.alert_repo.get_active_by_dedup_key(dedup_key)

            if is_breached:
                severity = AlertSeverity.CRITICAL.value if sample.value >= (threshold + 10.0) else AlertSeverity.WARNING.value
                title = (
                    f"High {sample.metric.replace('_', ' ').title()} on {sample.source}: "
                    f"{sample.value:.1f}{sample.unit or ''} (Threshold: {threshold:.1f}{sample.unit or ''})"
                )

                if existing_active:
                    # Update observed value without creating duplicate alert
                    existing_active.observed_value = sample.value
                    existing_active.severity = severity
                    await self.alert_repo.update(existing_active)
                else:
                    # Create new alert with dedup_key
                    alert_id = f"ALT-{sample.resource_type[:3].upper()}-{abs(hash(dedup_key + str(now))) % 100000:05d}"
                    new_alert = Alert(
                        alert_id=alert_id,
                        severity=severity,
                        title=title,
                        source=sample.source,
                        triggered_at=now,
                        acknowledged=False,
                        resolved=False,
                        assignee=None,
                        dedup_key=dedup_key,
                        metric_name=sample.metric,
                        observed_value=sample.value,
                        threshold_value=threshold,
                    )
                    await self.alert_repo.create(new_alert)
                    created_count += 1
            elif is_recovered and existing_active:
                # Auto-resolve alert
                existing_active.resolved = True
                existing_active.resolved_at = now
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
            # Decrypt password
            decrypted_password = decrypt_secret(connection.password_encrypted or "")

            # Create provider instance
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

                h_sync, v_sync, d_sync = await self.sync_inventory(
                    provider.provider_name, hosts, vms, datastores
                )
                result.hosts_synced = h_sync
                result.vms_synced = v_sync
                result.datastores_synced = d_sync

                # 2. Collect metrics
                raw_metrics = await provider.collect_metrics()
                result.metrics_collected = len(raw_metrics)

                # 3. Validate & Normalize
                valid_samples, rejected = self.normalize_samples(raw_metrics)
                result.metrics_rejected = rejected

                # 4. Persist
                persisted = await self.monitoring_repo.create_batch(valid_samples)
                result.metrics_persisted = persisted

                # 5. Evaluate Alerts
                a_created, a_resolved = await self.evaluate_alerts(raw_metrics)
                result.alerts_created = a_created
                result.alerts_resolved = a_resolved

            # Update connection status
            await self.connection_repo.update_sync_status(connection, "connected")
            result.success = True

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

