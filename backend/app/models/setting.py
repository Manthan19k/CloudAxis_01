"""Workspace settings model for persistent platform preferences and dynamic thresholds."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped

from app.core.database import Base


class WorkspaceSetting(Base):
    __tablename__ = "workspace_settings"

    id: Mapped[int] = Column(Integer, primary_key=True, index=True)
    workspace_name: Mapped[str] = Column(String(120), nullable=False, default="CloudAxis Enterprise")
    support_email: Mapped[str] = Column(String(255), nullable=True)

    # Dynamic monitoring thresholds & collection cadence
    alert_cpu_threshold: Mapped[float] = Column(Float, nullable=False, default=85.0)
    alert_memory_threshold: Mapped[float] = Column(Float, nullable=False, default=90.0)
    alert_storage_threshold: Mapped[float] = Column(Float, nullable=False, default=85.0)
    alert_temperature_threshold: Mapped[float] = Column(Float, nullable=False, default=72.0)
    collection_interval_seconds: Mapped[int] = Column(Integer, nullable=False, default=60)
    telemetry_retention_days: Mapped[int] = Column(Integer, nullable=False, default=30)
    simulation_enabled: Mapped[bool] = Column(Boolean, nullable=False, default=True)

    # Security & backup preferences
    enforce_sso: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    require_mfa: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    rotate_api_keys_quarterly: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    snapshot_cadence_hours: Mapped[int] = Column(Integer, nullable=False, default=6)

    # SMTP notification configuration (password stored encrypted with CREDENTIALS_SECRET_KEY)
    smtp_host: Mapped[str] = Column(String(255), nullable=True)
    smtp_port: Mapped[int] = Column(Integer, nullable=False, default=587)
    smtp_from_address: Mapped[str] = Column(String(255), nullable=True)
    smtp_password_encrypted: Mapped[str] = Column(String(512), nullable=True)

    updated_by_user_id: Mapped[int] = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[dt.datetime] = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: dt.datetime.now(dt.timezone.utc),
        onupdate=lambda: dt.datetime.now(dt.timezone.utc),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WorkspaceSetting id={self.id} name={self.workspace_name!r}>"
