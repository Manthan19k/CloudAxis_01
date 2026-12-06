from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.network import NetworkDevice
from app.repositories.base import BaseRepository


class NetworkRepository(BaseRepository):
    model = NetworkDevice

    async def get_by_dev_id(self, dev_id: str) -> Optional[NetworkDevice]:
        stmt: Select = select(NetworkDevice).where(NetworkDevice.dev_id == dev_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_provider_resource_id(
        self,
        provider_res_id: str,
        *,
        connection_id: Optional[int] = None,
    ) -> Optional[NetworkDevice]:
        conditions = [NetworkDevice.provider_resource_id == provider_res_id]
        if connection_id is not None:
            conditions.append(NetworkDevice.connection_id == connection_id)
        stmt = select(NetworkDevice).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_devices(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[NetworkDevice]:
        stmt = select(NetworkDevice)
        stmt = apply_source_filter(stmt, NetworkDevice, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(NetworkDevice.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_devices(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(NetworkDevice.id))
        stmt = apply_source_filter(stmt, NetworkDevice, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0
