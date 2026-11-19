from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.monitoring import MetricSample
from app.repositories.base import BaseRepository


class MonitoringRepository(BaseRepository):
    model = MetricSample

    async def list_by_device(self, device_id: str, *, skip: int = 0, limit: int = 100) -> List[MetricSample]:
        stmt: Select = select(MetricSample).where(MetricSample.source == device_id)
        stmt = stmt.order_by(MetricSample.recorded_at.desc()).offset(skip).limit(min(limit, 500))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent(self, *, hours: int = 24, skip: int = 0, limit: int = 100) -> List[MetricSample]:
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        stmt = (
            select(MetricSample)
            .where(MetricSample.recorded_at >= since)
            .order_by(MetricSample.recorded_at.desc())
            .offset(skip)
            .limit(min(limit, 500))
        )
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

        stmt = stmt.order_by(MetricSample.recorded_at.desc()).offset(skip).limit(min(limit, 1000))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_summary_stats(self, *, hours: int = 24) -> Dict[str, Any]:
        """Compute average, min, and max utilization metrics across the specified window."""
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)

        metrics_of_interest = ["cpu_utilization", "memory_utilization", "storage_utilization"]
        stats: Dict[str, Dict[str, float]] = {}

        for m in metrics_of_interest:
            stmt = select(
                func.avg(MetricSample.value),
                func.min(MetricSample.value),
                func.max(MetricSample.value),
                func.count(MetricSample.id),
            ).where(and_(MetricSample.metric == m, MetricSample.recorded_at >= since))
            res = await self.session.execute(stmt)
            avg_v, min_v, max_v, count_v = res.one()
            stats[m] = {
                "avg": round(float(avg_v), 2) if avg_v is not None else 0.0,
                "min": round(float(min_v), 2) if min_v is not None else 0.0,
                "max": round(float(max_v), 2) if max_v is not None else 0.0,
                "count": count_v or 0,
            }

        return stats

    async def get_total_count(self) -> int:
        """Get total number of metric samples stored."""
        stmt = select(func.count(MetricSample.id))
        result = await self.session.execute(stmt)
        return result.scalar() or 0
