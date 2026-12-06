from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.storage import Datastore
from app.repositories.base import BaseRepository


class StorageRepository(BaseRepository):
    model = Datastore

    async def get_by_ds_id(self, ds_id: str) -> Optional[Datastore]:
        stmt: Select = select(Datastore).where(Datastore.ds_id == ds_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_provider_resource_id(
        self,
        provider_res_id: str,
        *,
        connection_id: Optional[int] = None,
    ) -> Optional[Datastore]:
        conditions = [Datastore.provider_resource_id == provider_res_id]
        if connection_id is not None:
            conditions.append(Datastore.connection_id == connection_id)
        stmt = select(Datastore).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_datastores(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[Datastore]:
        stmt = select(Datastore)
        stmt = apply_source_filter(stmt, Datastore, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(Datastore.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_datastores(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(Datastore.id))
        stmt = apply_source_filter(stmt, Datastore, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0
