"""Repository for persisted infrastructure topology resource links."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional, Tuple

from sqlalchemy import delete, select

from app.core.source_filter import apply_source_filter
from app.models.topology import ResourceLink
from app.repositories.base import BaseRepository


class TopologyRepository(BaseRepository):
    model = ResourceLink

    async def list_links(
        self,
        *,
        source_mode: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> List[ResourceLink]:
        stmt = select(ResourceLink)
        stmt = apply_source_filter(stmt, ResourceLink, provider=provider, source_mode=source_mode)
        stmt = stmt.order_by(ResourceLink.id.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def replace_connection_links(
        self,
        connection_id: Optional[int],
        provider: str,
        edges: List[Tuple[str, str, str, str, str]],
        *,
        synced_at: Optional[dt.datetime] = None,
    ) -> int:
        """Replace persisted links for a synchronized connection idempotently."""
        now = synced_at or dt.datetime.now(dt.timezone.utc)
        if connection_id is not None:
            await self.session.execute(
                delete(ResourceLink).where(ResourceLink.connection_id == connection_id)
            )
            await self.session.flush()

        seen = set()
        created = 0
        for src_type, src_id, rel, tgt_type, tgt_id in edges:
            key = (connection_id, src_type, src_id, rel, tgt_type, tgt_id)
            if key in seen:
                continue
            seen.add(key)
            self.session.add(
                ResourceLink(
                    connection_id=connection_id,
                    provider=provider,
                    source_type=src_type,
                    source_resource_id=src_id,
                    relationship=rel,
                    target_type=tgt_type,
                    target_resource_id=tgt_id,
                    last_sync_at=now,
                )
            )
            created += 1

        if created:
            await self.session.flush()
        return created
