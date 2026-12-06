from __future__ import annotations

import datetime as dt
from typing import Dict, Optional

from app.core.source_filter import LIVE_PROVIDERS, SIMULATED_PROVIDERS, normalize_source_mode
from app.repositories.alert import AlertRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.vm import VMRepository
from app.schemas.health import CapacityForecastPoint, CapacityForecastResponse, DashboardSummary

FRESHNESS_THRESHOLD_SECONDS = 15 * 60


def _resolve_badge_for_mode(mode: str, providers: list[str]) -> str:
    if mode == "simulation":
        return "SIMULATED"
    if mode == "live":
        return "LIVE"
    has_sim = any(p in SIMULATED_PROVIDERS for p in providers)
    has_live = any(p in LIVE_PROVIDERS for p in providers)
    if has_live and not has_sim:
        return "LIVE"
    if has_sim and not has_live:
        return "SIMULATED"
    return "MIXED SOURCES"


class DashboardService:
    def __init__(
        self,
        server_repo: ServerRepository,
        vm_repo: VMRepository,
        storage_repo: StorageRepository,
        network_repo: NetworkRepository,
        alert_repo: AlertRepository,
        inventory_repo: InventoryRepository,
        monitoring_repo: MonitoringRepository,
    ):
        self.server_repo = server_repo
        self.vm_repo = vm_repo
        self.storage_repo = storage_repo
        self.network_repo = network_repo
        self.alert_repo = alert_repo
        self.inventory_repo = inventory_repo
        self.monitoring_repo = monitoring_repo

    async def get_dashboard_summary(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> DashboardSummary:
        mode = normalize_source_mode(source_mode)
        servers = await self.server_repo.list_servers(limit=500, provider=provider, source_mode=mode)
        vms = await self.vm_repo.list_vms(limit=500, provider=provider, source_mode=mode)
        storages = await self.storage_repo.list_datastores(limit=500, provider=provider, source_mode=mode)
        networks = await self.network_repo.list_devices(limit=500, provider=provider, source_mode=mode)
        alerts = await self.alert_repo.list_alerts(limit=500, provider=provider, source_mode=mode)
        inventory_items = await self.inventory_repo.list_inventory(limit=500, provider=provider, source_mode=mode)

        total_servers = len(servers)
        healthy_servers = sum(1 for s in servers if s.status == "healthy")
        warning_servers = sum(1 for s in servers if s.status == "warning")
        degraded_servers = sum(1 for s in servers if s.status in ("critical", "offline"))

        total_vms = len(vms)
        healthy_vms = sum(1 for v in vms if v.status == "healthy")
        warning_vms = sum(1 for v in vms if v.status == "warning")
        degraded_vms = sum(1 for v in vms if v.status in ("critical", "offline"))

        total_storage_capacity = round(sum(s.capacity_tb for s in storages), 2)
        total_storage_used = round(sum(s.used_tb for s in storages), 2)
        storage_utilization_percent = (
            (total_storage_used / total_storage_capacity * 100.0)
            if total_storage_capacity > 0
            else 0.0
        )

        unresolved = [a for a in alerts if not a.resolved]
        critical_alerts = sum(1 for a in unresolved if a.severity == "critical")
        warning_alerts = sum(1 for a in unresolved if a.severity == "warning")

        latest_ts = await self.monitoring_repo.get_latest_timestamp(provider=provider, source_mode=mode)
        total_samples = await self.monitoring_repo.get_total_count(provider=provider, source_mode=mode)
        providers = await self.monitoring_repo.get_distinct_providers(provider=provider, source_mode=mode)

        is_stale = False
        if latest_ts is not None:
            ts = latest_ts if latest_ts.tzinfo else latest_ts.replace(tzinfo=dt.timezone.utc)
            is_stale = (dt.datetime.now(dt.timezone.utc) - ts).total_seconds() > FRESHNESS_THRESHOLD_SECONDS

        has_infrastructure = (
            total_servers > 0 or total_vms > 0 or len(storages) > 0 or len(networks) > 0 or total_samples > 0
        )

        # Transparent, documented health score rules (0-100):
        # 1. Host availability penalty (max -35)
        # 2. VM availability penalty (max -25)
        # 3. Unresolved alert penalty (-8 critical, -3 warning, max -25)
        # 4. Resource utilization penalty (-5 high CPU/mem, -5 high storage >85%, max -10)
        # 5. Telemetry freshness penalty (-5 if stale or missing telemetry for active fleet)
        breakdown: Dict[str, float] = {}
        if not has_infrastructure:
            health_score = 0
            data_status = "empty"
            breakdown = {
                "base": 0.0,
                "hostPenalty": 0.0,
                "vmPenalty": 0.0,
                "alertPenalty": 0.0,
                "utilizationPenalty": 0.0,
                "freshnessPenalty": 0.0,
            }
        else:
            host_penalty = (
                35.0 * ((degraded_servers + 0.5 * warning_servers) / total_servers)
                if total_servers > 0
                else 0.0
            )
            vm_penalty = (
                25.0 * ((degraded_vms + 0.5 * warning_vms) / total_vms)
                if total_vms > 0
                else 0.0
            )
            alert_penalty = min(25.0, critical_alerts * 8.0 + warning_alerts * 3.0)

            avg_cpu = sum(s.cpu for s in servers) / total_servers if total_servers > 0 else 0.0
            avg_mem = sum(s.memory for s in servers) / total_servers if total_servers > 0 else 0.0
            util_penalty = 0.0
            if avg_cpu > 85.0 or avg_mem > 90.0:
                util_penalty += 5.0
            if storage_utilization_percent > 85.0:
                util_penalty += 5.0

            freshness_penalty = 5.0 if (is_stale or total_samples == 0) else 0.0

            raw_score = 100.0 - host_penalty - vm_penalty - alert_penalty - util_penalty - freshness_penalty
            health_score = int(round(max(0.0, min(100.0, raw_score))))
            data_status = "stale" if is_stale else ("empty" if total_samples == 0 else "ok")
            breakdown = {
                "base": 100.0,
                "hostPenalty": round(host_penalty, 1),
                "vmPenalty": round(vm_penalty, 1),
                "alertPenalty": round(alert_penalty, 1),
                "utilizationPenalty": round(util_penalty, 1),
                "freshnessPenalty": round(freshness_penalty, 1),
            }

        badge = _resolve_badge_for_mode(mode, providers)

        return DashboardSummary(
            health_score=health_score,
            health_breakdown=breakdown,
            total_servers=total_servers,
            healthy_servers=healthy_servers,
            total_vms=total_vms,
            healthy_vms=healthy_vms,
            total_datastores=len(storages),
            total_storage_tb=total_storage_capacity,
            used_storage_tb=total_storage_used,
            storage_utilization_pct=round(storage_utilization_percent, 2),
            total_network_devices=len(networks),
            total_alerts=len(alerts),
            unresolved_alerts=len(unresolved),
            critical_alerts=critical_alerts,
            total_inventory=len(inventory_items),
            active_inventory=sum(1 for i in inventory_items if i.status == "Active"),
            has_data=has_infrastructure,
            source_mode=mode,
            source_badge=badge,
            data_status=data_status,
            latest_telemetry_at=latest_ts.isoformat() if latest_ts else None,
        )

    async def get_capacity_forecast(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> CapacityForecastResponse:
        """Compute 12-month projection strictly from observed inventory and historical telemetry."""
        mode = normalize_source_mode(source_mode)
        servers = await self.server_repo.list_servers(limit=500, provider=provider, source_mode=mode)
        vms = await self.vm_repo.list_vms(limit=500, provider=provider, source_mode=mode)
        storages = await self.storage_repo.list_datastores(limit=500, provider=provider, source_mode=mode)
        providers = await self.monitoring_repo.get_distinct_providers(provider=provider, source_mode=mode)
        badge = _resolve_badge_for_mode(mode, providers)

        samples = await self.monitoring_repo.query_metrics(
            provider=provider, source_mode=mode, limit=500
        )

        has_inventory = len(servers) > 0 or len(vms) > 0 or len(storages) > 0
        distinct_timestamps = {s.recorded_at for s in samples if s.recorded_at is not None}

        if not has_inventory or len(samples) < 4 or len(distinct_timestamps) < 2:
            return CapacityForecastResponse(
                forecast=[],
                has_data=False,
                message="Insufficient historical data",
                source_mode=mode,
                source_badge=badge,
            )

        # Estimate monthly growth slope from earliest vs latest observed telemetry slices
        ordered = sorted(samples, key=lambda x: x.recorded_at)
        half = max(1, len(ordered) // 2)
        early_avg = sum(s.value for s in ordered[:half]) / half
        late_avg = sum(s.value for s in ordered[half:]) / max(1, len(ordered) - half)
        rel_delta = (late_avg - early_avg) / max(1.0, early_avg)
        # Bound monthly expansion factor to realistic [1%, 6%] range
        monthly_rate = max(0.01, min(0.06, 0.02 + rel_delta * 0.05))

        cur_servers = len(servers)
        cur_vms = len(vms)
        cur_storage_tb = sum(s.used_tb for s in storages) or sum(s.capacity_tb for s in storages)

        forecast_points = []
        base_date = dt.datetime.now(dt.timezone.utc)
        for i in range(12):
            point_date = base_date + dt.timedelta(days=30 * i)
            factor = (1.0 + monthly_rate) ** i
            forecast_points.append(
                CapacityForecastPoint(
                    month=point_date.strftime("%Y-%m"),
                    servers=int(round(cur_servers * factor)),
                    vms=int(round(cur_vms * factor)),
                    storage=round(cur_storage_tb * factor, 2),
                )
            )

        return CapacityForecastResponse(
            forecast=forecast_points,
            has_data=True,
            message="Projected from observed inventory and historical telemetry",
            source_mode=mode,
            source_badge=badge,
        )
