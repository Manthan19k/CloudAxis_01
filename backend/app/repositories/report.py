"""Repository for persisted report schedules."""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select

from app.models.report import ReportSchedule
from app.repositories.base import BaseRepository


class ReportScheduleRepository(BaseRepository):
    model = ReportSchedule

    async def list_schedules(self) -> List[ReportSchedule]:
        stmt = select(ReportSchedule).order_by(ReportSchedule.created_at.desc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_by_schedule_id(self, schedule_id: str) -> Optional[ReportSchedule]:
        return await self.get_by(schedule_id=schedule_id)
