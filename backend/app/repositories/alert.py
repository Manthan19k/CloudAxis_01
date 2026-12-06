from __future__ import annotations

import datetime as dt
from typing import List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.alert import Alert
from app.repositories.base import BaseRepository


class AlertRepository(BaseRepository):
    model = Alert

    async def get_by_alert_id(self, alert_id: str) -> Optional[Alert]:
        stmt: Select = select(Alert).where(Alert.alert_id == alert_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_by_dedup_key(self, dedup_key: str) -> Optional[Alert]:
        """Find an un-resolved alert matching the deduplication key."""
        stmt = select(Alert).where(
            and_(Alert.dedup_key == dedup_key, Alert.resolved == False)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_alerts(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[Alert]:
        stmt = select(Alert)
        stmt = apply_source_filter(stmt, Alert, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(Alert.triggered_at.desc()).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_alerts(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(Alert.id))
        stmt = apply_source_filter(stmt, Alert, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def list_by_severity(
        self,
        severity: str,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[Alert]:
        stmt = select(Alert).where(Alert.severity == severity)
        stmt = apply_source_filter(stmt, Alert, provider=provider, source_mode=source_mode)
        stmt = (
            stmt.order_by(Alert.triggered_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def resolve_by_dedup_key(self, dedup_key: str) -> Optional[Alert]:
        """Auto-resolve an active alert matching the deduplication key upon condition recovery."""
        alert = await self.get_active_by_dedup_key(dedup_key)
        if alert:
            alert.resolved = True
            alert.resolved_at = dt.datetime.now(dt.timezone.utc)
            return await self.update(alert)
        return None
