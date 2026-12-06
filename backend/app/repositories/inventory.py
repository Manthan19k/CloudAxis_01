from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.inventory import InventoryItem
from app.repositories.base import BaseRepository


class InventoryRepository(BaseRepository):
    model = InventoryItem

    async def get_by_inv_id(self, inv_id: str) -> Optional[InventoryItem]:
        stmt: Select = select(InventoryItem).where(InventoryItem.inv_id == inv_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_inventory(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[InventoryItem]:
        stmt = select(InventoryItem)
        stmt = apply_source_filter(stmt, InventoryItem, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(InventoryItem.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_inventory(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(InventoryItem.id))
        stmt = apply_source_filter(stmt, InventoryItem, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def list_by_category(
        self,
        category: str,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[InventoryItem]:
        stmt = select(InventoryItem).where(InventoryItem.category == category)
        stmt = apply_source_filter(stmt, InventoryItem, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(InventoryItem.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
