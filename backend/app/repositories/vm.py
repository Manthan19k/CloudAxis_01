from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.source_filter import apply_source_filter
from app.models.vm import VirtualMachine
from app.repositories.base import BaseRepository


class VMRepository(BaseRepository):
    model = VirtualMachine

    async def get_by_vm_id(self, vm_id: str) -> Optional[VirtualMachine]:
        stmt: Select = select(VirtualMachine).where(VirtualMachine.vm_id == vm_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_provider_resource_id(
        self,
        provider_res_id: str,
        *,
        connection_id: Optional[int] = None,
    ) -> Optional[VirtualMachine]:
        conditions = [VirtualMachine.provider_resource_id == provider_res_id]
        if connection_id is not None:
            conditions.append(VirtualMachine.connection_id == connection_id)
        stmt = select(VirtualMachine).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_vms(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> List[VirtualMachine]:
        stmt = select(VirtualMachine)
        stmt = apply_source_filter(stmt, VirtualMachine, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(VirtualMachine.id).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_vms(
        self,
        *,
        provider: Optional[str] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        stmt = select(func.count(VirtualMachine.id))
        stmt = apply_source_filter(stmt, VirtualMachine, provider=provider, source_mode=source_mode)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def count_by_server(self, server_id: int) -> int:
        stmt = select(func.count(VirtualMachine.id)).where(VirtualMachine.host_id == server_id)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def list_by_server(self, server_id: int, *, skip: int = 0, limit: int = 100) -> List[VirtualMachine]:
        stmt = (
            select(VirtualMachine)
            .where(VirtualMachine.host_id == server_id)
            .order_by(VirtualMachine.id)
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
