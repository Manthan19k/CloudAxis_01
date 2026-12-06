from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.server import PhysicalServer
from app.repositories.base import BaseRepository


class ServerRepository(BaseRepository):
    model = PhysicalServer

    async def get_by_server_id(self, server_id: str) -> Optional[PhysicalServer]:
        stmt: Select = select(PhysicalServer).where(PhysicalServer.server_id == server_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_provider_resource_id(
        self,
        provider_res_id: str,
        *,
        connection_id: Optional[int] = None,
    ) -> Optional[PhysicalServer]:
        conditions = [PhysicalServer.provider_resource_id == provider_res_id]
        if connection_id is not None:
            conditions.append(PhysicalServer.connection_id == connection_id)
        stmt = select(PhysicalServer).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_servers(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[PhysicalServer]:
        stmt = select(PhysicalServer)
        stmt = apply_source_filter(stmt, PhysicalServer, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(PhysicalServer.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_servers(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(PhysicalServer.id))
        stmt = apply_source_filter(stmt, PhysicalServer, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0
