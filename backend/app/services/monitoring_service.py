from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from app.core.source_filter import LIVE_PROVIDERS, SIMULATED_PROVIDERS, normalize_source_mode
from app.models.monitoring import MetricSample
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.schemas.monitoring import (
    HistoricalSummaryResponse,
    MetricSampleCreate,
    MetricSampleOut,
    MetricTimelinePoint,
    MetricTimelineResponse,
    TelemetryStatusResponse,
)

STALE_THRESHOLD_SECONDS = 15 * 60


def _classify_provenance(providers: List[str], source_mode: str) -> Tuple[str, str]:
    """Return (source_badge, provenance_description) from observed provider keys."""
    if not providers:
        if source_mode == "live":
            return "LIVE", "No live provider telemetry recorded for this timeframe"
        if source_mode == "simulation":
            return "SIMULATED", "No simulated telemetry recorded for this timeframe"
        return "MIXED SOURCES", "No telemetry recorded for this timeframe"

    has_sim = any(p in SIMULATED_PROVIDERS for p in providers)
    has_live = any(p in LIVE_PROVIDERS for p in providers)
    if has_live and not has_sim:
        return "LIVE", "Live VMware / Provider Infrastructure Telemetry"
    if has_sim and not has_live:
        return "SIMULATED", "Simulated Infrastructure Telemetry"
    return "MIXED SOURCES", "Mixed Infrastructure Telemetry (Simulated + Live)"


class MonitoringService:
    def __init__(
        self,
        monitoring_repo: MonitoringRepository,
        connection_repo: Optional[ConnectionRepository] = None,
    ):
        self.monitoring_repo = monitoring_repo
        self.connection_repo = connection_repo

    async def create_metric(self, metric_data: MetricSampleCreate) -> MetricSampleOut:
        data = metric_data.model_dump()
        if not data.get("recorded_at"):
            data["recorded_at"] = dt.datetime.now(dt.timezone.utc)
        if not data.get("provider"):
            data["provider"] = "manual"
        if data.get("unit") == "percent":
            data["unit"] = "%"
        metric = MetricSample(**data)
        created = await self.monitoring_repo.create(metric)
        return MetricSampleOut.model_validate(created)

    async def list_metrics_by_device(
        self,
        device_id: str,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[MetricSampleOut]:
        metrics = await self.monitoring_repo.list_by_device(
            device_id, skip=skip, limit=limit, provider=provider, source_mode=source_mode
        )
        return [MetricSampleOut.model_validate(m) for m in metrics]

    async def list_recent_metrics(
        self,
        *,
        hours: int = 24,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[MetricSampleOut]:
        metrics = await self.monitoring_repo.list_recent(
            hours=hours, skip=skip, limit=limit, provider=provider, source_mode=source_mode
        )
        return [MetricSampleOut.model_validate(m) for m in metrics]

    async def query_metrics(
        self,
        *,
        source: Optional[str] = None,
        metric: Optional[str] = None,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
        connection_id: Optional[int] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        start_time: Optional[dt.datetime] = None,
        end_time: Optional[dt.datetime] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[MetricSampleOut]:
        samples = await self.monitoring_repo.query_metrics(
            source=source,
            metric=metric,
            provider=provider,
            source_mode=source_mode,
            connection_id=connection_id,
            resource_type=resource_type,
            resource_id=resource_id,
            start_time=start_time,
            end_time=end_time,
            skip=skip,
            limit=limit,
        )
        return [MetricSampleOut.model_validate(s) for s in samples]

    async def get_timeline(
        self,
        *,
        hours: int = 24,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> MetricTimelineResponse:
        """Bucket real telemetry chronologically into timeline points without folding multi-day dates."""
        mode = normalize_source_mode(source_mode)
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        samples = await self.monitoring_repo.query_metrics(
            start_time=since,
            provider=provider,
            source_mode=mode,
            limit=1000,
        )

        if not samples:
            badge, provenance = _classify_provenance([], mode)
            return MetricTimelineResponse(
                series=f"Last {hours} Hours",
                points=[],
                has_data=False,
                provenance=provenance,
                source_mode=mode,
                source_badge=badge,
                providers=[],
            )

        # Bucket by exact minute/hour timestamp key so dates across multiple days never collide
        buckets: Dict[str, Dict[str, List[float]]] = defaultdict(
            lambda: {"cpu": [], "memory": [], "storage": [], "network": []}
        )
        bucket_labels: Dict[str, str] = {}
        observed_providers: set[str] = set()

        for s in reversed(samples):
            ts = s.recorded_at
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=dt.timezone.utc)
            # Group to minute for <=24h, to hour for >24h; always sort by full ISO date+time key
            if hours > 24:
                sort_key = ts.strftime("%Y-%m-%d %H:00")
                display_label = ts.strftime("%m-%d %H:00")
            else:
                sort_key = ts.strftime("%Y-%m-%d %H:%M")
                display_label = ts.strftime("%H:%M")

            bucket_labels[sort_key] = display_label
            if s.provider:
                observed_providers.add(s.provider)

            m_name = s.metric.lower()
            if "cpu" in m_name:
                buckets[sort_key]["cpu"].append(s.value)
            elif "mem" in m_name:
                buckets[sort_key]["memory"].append(s.value)
            elif "stor" in m_name:
                buckets[sort_key]["storage"].append(s.value)
            elif "net" in m_name or "throughput" in m_name:
                buckets[sort_key]["network"].append(s.value)

        points = []
        for sort_key in sorted(buckets.keys()):
            val_dict = buckets[sort_key]
            pt = MetricTimelinePoint(
                t=bucket_labels[sort_key],
                cpu=round(sum(val_dict["cpu"]) / len(val_dict["cpu"]), 1) if val_dict["cpu"] else None,
                memory=round(sum(val_dict["memory"]) / len(val_dict["memory"]), 1) if val_dict["memory"] else None,
                storage=round(sum(val_dict["storage"]) / len(val_dict["storage"]), 1) if val_dict["storage"] else None,
                network=round(sum(val_dict["network"]) / len(val_dict["network"]), 1) if val_dict["network"] else None,
            )
            points.append(pt)

        prov_list = sorted(observed_providers)
        badge, provenance = _classify_provenance(prov_list, mode)

        return MetricTimelineResponse(
            series=f"Last {hours} Hours",
            points=points,
            has_data=True,
            provenance=provenance,
            source_mode=mode,
            source_badge=badge,
            providers=prov_list,
        )

    async def get_telemetry_status(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> TelemetryStatusResponse:
        mode = normalize_source_mode(source_mode)
        total_samples = await self.monitoring_repo.get_total_count(
            provider=provider, source_mode=mode
        )
        last_ingestion = await self.monitoring_repo.get_latest_timestamp(
            provider=provider, source_mode=mode
        )
        providers = await self.monitoring_repo.get_distinct_providers(
            provider=provider, source_mode=mode
        )

        is_stale = False
        if last_ingestion is not None:
            ts = last_ingestion if last_ingestion.tzinfo else last_ingestion.replace(tzinfo=dt.timezone.utc)
            age_seconds = (dt.datetime.now(dt.timezone.utc) - ts).total_seconds()
            is_stale = age_seconds > STALE_THRESHOLD_SECONDS

        active_conns = 0
        if self.connection_repo:
            if mode == "live":
                active_conns = len(await self.connection_repo.list_enabled_live())
            elif mode == "simulation":
                enabled = await self.connection_repo.list_enabled()
                active_conns = sum(1 for c in enabled if c.provider_type == "mock")
            else:
                active_conns = len(await self.connection_repo.list_enabled())

        stats = await self.monitoring_repo.get_summary_stats(
            hours=24, provider=provider, source_mode=mode
        )

        return TelemetryStatusResponse(
            total_samples=total_samples,
            active_connections=active_conns,
            last_ingestion_at=last_ingestion,
            is_stale=is_stale,
            providers=providers,
            summary_stats=stats,
        )

    async def get_historical_summary(
        self,
        *,
        hours: int = 24,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> HistoricalSummaryResponse:
        mode = normalize_source_mode(source_mode)
        stats = await self.monitoring_repo.get_summary_stats(
            hours=hours, provider=provider, source_mode=mode
        )
        total_count = sum(v.get("count", 0) for v in stats.values())
        has_data = total_count > 0
        providers = await self.monitoring_repo.get_distinct_providers(
            provider=provider, source_mode=mode
        )
        badge, provenance = _classify_provenance(providers if has_data else [], mode)

        return HistoricalSummaryResponse(
            period_hours=hours,
            stats=stats,
            has_data=has_data,
            provenance=provenance if has_data else "No historical records",
            source_mode=mode,
            source_badge=badge,
        )
