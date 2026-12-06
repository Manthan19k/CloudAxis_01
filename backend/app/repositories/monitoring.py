from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from sqlalchemy import Select, and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.monitoring import MetricSample
from app.repositories.base import BaseRepository


class MonitoringRepository(BaseRepository):
    model = MetricSample

    async def list_by_device(
        self,
        device_id: str,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[MetricSample]:
        stmt: Select = select(MetricSample).where(MetricSample.source == device_id)
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(MetricSample.recorded_at.desc()).offset(skip).limit(min(limit, 500))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent(
        self,
        *,
        hours: int = 24,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[MetricSample]:
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        stmt = select(MetricSample).where(MetricSample.recorded_at >= since)
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(MetricSample.recorded_at.desc()).offset(skip).limit(min(limit, 500))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_batch(self, samples: List[MetricSample]) -> int:
        """Batch insert metric samples in a single transaction."""
        if not samples:
            return 0
        self.session.add_all(samples)
        await self.session.flush()
        return len(samples)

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
    ) -> List[MetricSample]:
        """Query bounded metric samples with filtering."""
        conditions = []
        if source:
            conditions.append(MetricSample.source == source)
        if metric:
            conditions.append(MetricSample.metric == metric)
        if connection_id is not None:
            conditions.append(MetricSample.connection_id == connection_id)
        if resource_type:
            conditions.append(MetricSample.resource_type == resource_type)
        if resource_id:
            conditions.append(MetricSample.resource_id == resource_id)
        if start_time:
            conditions.append(MetricSample.recorded_at >= start_time)
        if end_time:
            conditions.append(MetricSample.recorded_at <= end_time)

        stmt = select(MetricSample)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)

        stmt = stmt.order_by(MetricSample.recorded_at.desc()).offset(skip).limit(min(limit, 1000))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_summary_stats(
        self,
        *,
        hours: int = 24,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compute average, min, and max utilization metrics across the specified window."""
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)

        metrics_of_interest = [
            "cpu_utilization",
            "memory_utilization",
            "storage_utilization",
            "network_throughput",
        ]
        stats: Dict[str, Dict[str, float]] = {}

        for m in metrics_of_interest:
            stmt = select(
                func.avg(MetricSample.value),
                func.min(MetricSample.value),
                func.max(MetricSample.value),
                func.count(MetricSample.id),
            ).where(and_(MetricSample.metric == m, MetricSample.recorded_at >= since))
            stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
            res = await self.session.execute(stmt)
            avg_v, min_v, max_v, count_v = res.one()
            stats[m] = {
                "avg": round(float(avg_v), 2) if avg_v is not None else 0.0,
                "min": round(float(min_v), 2) if min_v is not None else 0.0,
                "max": round(float(max_v), 2) if max_v is not None else 0.0,
                "count": count_v or 0,
            }

        return stats

    async def get_total_count(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        """Get total number of metric samples stored for the selected source filter."""
        stmt = select(func.count(MetricSample.id))
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_latest_timestamp(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> Optional[dt.datetime]:
        """Retrieve newest recorded_at timestamp across all history for the source filter."""
        stmt = select(MetricSample.recorded_at)
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(MetricSample.recorded_at.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_distinct_providers(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[str]:
        stmt = select(MetricSample.provider).distinct()
        stmt = apply_source_filter(stmt, MetricSample, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return sorted([r for r in result.scalars().all() if r])

    async def prune_older_than(self, retention_days: int) -> int:
        """Delete metric_samples older than retention_days. Never touches inventory or users."""
        if retention_days <= 0:
            return 0
        cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=retention_days)
        stmt = delete(MetricSample).where(MetricSample.recorded_at < cutoff)
        res = await self.session.execute(stmt)
        await self.session.flush()
        return int(res.rowcount or 0)
