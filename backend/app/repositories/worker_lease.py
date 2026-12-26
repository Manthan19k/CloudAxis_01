"""Repository for atomic telemetry worker lease acquisition and release."""
from __future__ import annotations

import datetime as dt
import os
from typing import Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.worker_lease import WorkerLease


class WorkerLeaseRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def try_acquire(
        self,
        worker_name: str,
        owner_id: str,
        *,
        ttl_seconds: int = 90,
    ) -> bool:
        """Acquire or renew an exclusive worker lease atomically."""
        now = dt.datetime.now(dt.timezone.utc)
        expires_at = now + dt.timedelta(seconds=ttl_seconds)

        # Clean up expired leases first
        await self.session.execute(
            delete(WorkerLease).where(
                WorkerLease.worker_name == worker_name,
                WorkerLease.expires_at <= now,
            )
        )
        await self.session.flush()

        stmt = select(WorkerLease).where(WorkerLease.worker_name == worker_name)
        res = await self.session.execute(stmt)
        existing: Optional[WorkerLease] = res.scalar_one_or_none()

        if existing is None:
            lease = WorkerLease(
                worker_name=worker_name,
                owner_id=owner_id,
                pid=os.getpid(),
                acquired_at=now,
                expires_at=expires_at,
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(lease)
                    await self.session.flush()
                return True
            except Exception:
                # Savepoint isolates duplicate-key IntegrityError without aborting outer transaction
                return False

        if existing.owner_id == owner_id:
            await self.session.execute(
                update(WorkerLease)
                .where(
                    WorkerLease.worker_name == worker_name,
                    WorkerLease.owner_id == owner_id,
                )
                .values(expires_at=expires_at, pid=os.getpid())
            )
            await self.session.flush()
            return True

        return False

    async def renew(
        self,
        worker_name: str,
        owner_id: str,
        *,
        ttl_seconds: int = 90,
    ) -> bool:
        """Conditionally extend an active lease only if owned by owner_id and not yet expired."""
        now = dt.datetime.now(dt.timezone.utc)
        new_expires_at = now + dt.timedelta(seconds=ttl_seconds)

        res = await self.session.execute(
            update(WorkerLease)
            .where(
                WorkerLease.worker_name == worker_name,
                WorkerLease.owner_id == owner_id,
                WorkerLease.expires_at > now,
            )
            .values(expires_at=new_expires_at, pid=os.getpid())
        )
        await self.session.flush()
        return bool(res.rowcount and res.rowcount > 0)

    async def release(self, worker_name: str, owner_id: str) -> None:
        await self.session.execute(
            delete(WorkerLease).where(
                WorkerLease.worker_name == worker_name,
                WorkerLease.owner_id == owner_id,
            )
        )
        await self.session.flush()
