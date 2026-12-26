"""Report schedule model for operational reports module."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped

from app.core.database import Base


class ReportSchedule(Base):
    __tablename__ = "report_schedules"

    id: Mapped[int] = Column(Integer, primary_key=True, index=True)
    schedule_id: Mapped[str] = Column(String(32), unique=True, nullable=False, index=True)
    template_key: Mapped[str] = Column(String(64), nullable=False, index=True)
    title: Mapped[str] = Column(String(120), nullable=False)
    format: Mapped[str] = Column(String(16), nullable=False, default="csv")
    cadence: Mapped[str] = Column(String(16), nullable=False, default="weekly")
    source_mode: Mapped[str] = Column(String(16), nullable=False, default="simulation")
    enabled: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[int] = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_run_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: dt.datetime.now(dt.timezone.utc),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ReportSchedule id={self.schedule_id!r} template={self.template_key!r}>"
