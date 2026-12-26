"""Persisted infrastructure topology link model."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped

from app.core.database import Base


class ResourceLink(Base):
    __tablename__ = "resource_links"

    id: Mapped[int] = Column(Integer, primary_key=True, index=True)
    connection_id: Mapped[int] = Column(
        Integer,
        ForeignKey("infrastructure_connections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = Column(String(32), nullable=True, index=True)
    source_type: Mapped[str] = Column(String(32), nullable=False)
    source_resource_id: Mapped[str] = Column(String(120), nullable=False)
    relationship: Mapped[str] = Column(String(48), nullable=False, index=True)
    target_type: Mapped[str] = Column(String(32), nullable=False)
    target_resource_id: Mapped[str] = Column(String(120), nullable=False)
    last_sync_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "source_type",
            "source_resource_id",
            "relationship",
            "target_type",
            "target_resource_id",
            name="uq_resource_links_edge",
        ),
        Index("ix_resource_links_source", "source_type", "source_resource_id"),
        Index("ix_resource_links_target", "target_type", "target_resource_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<ResourceLink {self.source_type}:{self.source_resource_id} "
            f"-[{self.relationship}]-> {self.target_type}:{self.target_resource_id}>"
        )
