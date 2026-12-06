"""Monitoring metric samples."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped

from app.core.database import Base


class MetricSample(Base):
    __tablename__ = "metric_samples"

    id: Mapped[int] = Column(Integer, primary_key=True, index=True)
    source: Mapped[str] = Column(String(120), nullable=False, index=True)
    metric: Mapped[str] = Column(String(64), nullable=False, index=True)
    value: Mapped[float] = Column(Float, nullable=False)
    unit: Mapped[str] = Column(String(16), nullable=True)
    recorded_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=False, index=True)

    connection_id: Mapped[int] = Column(
        Integer,
        ForeignKey("infrastructure_connections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = Column(String(32), nullable=True, index=True)
    resource_id: Mapped[str] = Column(String(120), nullable=True, index=True)
    resource_type: Mapped[str] = Column(String(32), nullable=True, index=True)
    collected_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[str] = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_metric_samples_metric_recorded_at", "metric", "recorded_at"),
        Index("ix_metric_samples_source_recorded_at", "source", "recorded_at"),
        Index("ix_metric_samples_res_type_res_id", "resource_type", "resource_id"),
        Index("ix_metric_samples_provider_recorded_at", "provider", "recorded_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<MetricSample source={self.source!r} metric={self.metric!r} value={self.value}>"
