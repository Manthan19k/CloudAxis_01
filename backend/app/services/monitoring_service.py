from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any, Dict, List, Optional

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
        metric = MetricSample(**data)
        created = await self.monitoring_repo.create(metric)
        return MetricSampleOut.model_validate(created)

    async def list_metrics_by_device(
        self, device_id: str, *, skip: int = 0, limit: int = 100
    ) -> List[MetricSampleOut]:
        metrics = await self.monitoring_repo.list_by_device(device_id, skip=skip, limit=limit)
        return [MetricSampleOut.model_validate(m) for m in metrics]

    async def list_recent_metrics(
        self, *, hours: int = 24, skip: int = 0, limit: int = 100
    ) -> List[MetricSampleOut]:
        metrics = await self.monitoring_repo.list_recent(hours=hours, skip=skip, limit=limit)
        return [MetricSampleOut.model_validate(m) for m in metrics]

    async def query_metrics(
        self,
        *,
        source: Optional[str] = None,
        metric: Optional[str] = None,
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
            resource_type=resource_type,
            resource_id=resource_id,
            start_time=start_time,
            end_time=end_time,
            skip=skip,
            limit=limit,
        )
        return [MetricSampleOut.model_validate(s) for s in samples]

    async def get_timeline(self, *, hours: int = 24) -> MetricTimelineResponse:
        """Bucket real telemetry into timeline points for chart rendering."""
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        samples = await self.monitoring_repo.query_metrics(
            start_time=since,
            limit=1000,
        )

        if not samples:
            return MetricTimelineResponse(
                series=f"Last {hours} Hours",
                points=[],
                has_data=False,
                provenance="No telemetry recorded for this timeframe",
            )

        # Bucket by hour:minute (e.g., "14:00")
        buckets: Dict[str, Dict[str, List[float]]] = defaultdict(
            lambda: {"cpu": [], "memory": [], "storage": [], "network": []}
        )

        for s in reversed(samples):
            # Sort chronologically
            t_str = s.recorded_at.strftime("%H:%M")
            m_name = s.metric.lower()
            if "cpu" in m_name:
                buckets[t_str]["cpu"].append(s.value)
            elif "mem" in m_name:
                buckets[t_str]["memory"].append(s.value)
            elif "stor" in m_name:
                buckets[t_str]["storage"].append(s.value)
            elif "net" in m_name:
                buckets[t_str]["network"].append(s.value)

        points = []
        for t_label, val_dict in sorted(buckets.items()):
            pt = MetricTimelinePoint(
                t=t_label,
                cpu=round(sum(val_dict["cpu"]) / len(val_dict["cpu"]), 1) if val_dict["cpu"] else None,
                memory=round(sum(val_dict["memory"]) / len(val_dict["memory"]), 1) if val_dict["memory"] else None,
                storage=round(sum(val_dict["storage"]) / len(val_dict["storage"]), 1) if val_dict["storage"] else None,
                network=round(sum(val_dict["network"]) / len(val_dict["network"]), 1) if val_dict["network"] else None,
            )
            points.append(pt)

        return MetricTimelineResponse(
            series=f"Last {hours} Hours",
            points=points,
            has_data=True,
            provenance="Live Infrastructure Telemetry",
        )

    async def get_telemetry_status(self) -> TelemetryStatusResponse:
        total_samples = await self.monitoring_repo.get_total_count()
        recent = await self.monitoring_repo.list_recent(hours=1, limit=1)
        last_ingestion = recent[0].recorded_at if recent else None

        active_conns = 0
        if self.connection_repo:
            enabled = await self.connection_repo.list_enabled()
            active_conns = len(enabled)

        stats = await self.monitoring_repo.get_summary_stats(hours=24)

        return TelemetryStatusResponse(
            total_samples=total_samples,
            active_connections=active_conns,
            last_ingestion_at=last_ingestion,
            summary_stats=stats,
        )

    async def get_historical_summary(self, *, hours: int = 24) -> HistoricalSummaryResponse:
        stats = await self.monitoring_repo.get_summary_stats(hours=hours)
        total_count = sum(v.get("count", 0) for v in stats.values())
        has_data = total_count > 0

        return HistoricalSummaryResponse(
            period_hours=hours,
            stats=stats,
            has_data=has_data,
            provenance="Live Infrastructure Telemetry" if has_data else "No historical records",
        )
