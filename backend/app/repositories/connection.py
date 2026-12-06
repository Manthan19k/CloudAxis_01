"""Repository for infrastructure connection persistence."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.connection import InfrastructureConnection
from app.repositories.base import BaseRepository


class ConnectionRepository(BaseRepository):
    model = InfrastructureConnection

    async def get_by_connection_id(self, connection_id: str) -> Optional[InfrastructureConnection]:
        stmt: Select = select(InfrastructureConnection).where(
            InfrastructureConnection.connection_id == connection_id
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_connections(self, *, skip: int = 0, limit: int = 100) -> List[InfrastructureConnection]:
        stmt = (
            select(InfrastructureConnection)
            .order_by(InfrastructureConnection.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_connections(self) -> int:
        stmt = select(func.count(InfrastructureConnection.id))
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def list_enabled(self) -> List[InfrastructureConnection]:
        stmt = select(InfrastructureConnection).where(
            InfrastructureConnection.enabled == True
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_enabled_live(self) -> List[InfrastructureConnection]:
        stmt = select(InfrastructureConnection).where(
            InfrastructureConnection.enabled == True,
            InfrastructureConnection.provider_type != "mock",
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_sync_status(
        self,
        connection: InfrastructureConnection,
        status: str,
        *,
        last_error: Optional[str] = None,
    ) -> InfrastructureConnection:
        now = dt.datetime.now(dt.timezone.utc)
        connection.status = status
        connection.updated_at = now
        if status in ("connected", "synced"):
            connection.last_sync_at = now
            connection.last_error = None
            connection.last_error_at = None
        elif status in ("error", "degraded"):
            connection.last_error = last_error
            connection.last_error_at = now

        return await self.update(connection)

