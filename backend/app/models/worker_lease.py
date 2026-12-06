"""Worker lease model for distributed / multi-process telemetry worker coordination."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import Mapped

from app.core.database import Base


class WorkerLease(Base):
    __tablename__ = "worker_leases"

    worker_name: Mapped[str] = Column(String(64), primary_key=True)
    owner_id: Mapped[str] = Column(String(128), nullable=False)
    pid: Mapped[int] = Column(Integer, nullable=False)
    acquired_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WorkerLease worker={self.worker_name!r} pid={self.pid}>"
