"""Infrastructure connection model for external providers."""
from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped

from app.core.database import Base


class ProviderType(str, enum.Enum):
    VMWARE = "vmware"
    MOCK = "mock"
    HYPERV = "hyperv"
    PROXMOX = "proxmox"


class ConnectionStatus(str, enum.Enum):
    CONFIGURED = "configured"
    TESTING = "testing"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    DISABLED = "disabled"
    DEGRADED = "degraded"
    ERROR = "error"


class InfrastructureConnection(Base):
    __tablename__ = "infrastructure_connections"

    id: Mapped[int] = Column(Integer, primary_key=True, index=True)
    connection_id: Mapped[str] = Column(String(32), unique=True, nullable=False, index=True)
    provider_type: Mapped[str] = Column(String(32), nullable=False, default="vmware", index=True)
    name: Mapped[str] = Column(String(120), nullable=False)
    endpoint: Mapped[str] = Column(String(255), nullable=False)
    port: Mapped[int] = Column(Integer, nullable=False, default=443)
    username: Mapped[str] = Column(String(120), nullable=True)
    password_encrypted: Mapped[str] = Column(String(512), nullable=True)
    verify_ssl: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    enabled: Mapped[bool] = Column(Boolean, nullable=False, default=True)
    status: Mapped[str] = Column(String(32), nullable=False, default="configured", index=True)
    last_sync_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = Column(Text, nullable=True)
    last_error_at: Mapped[dt.datetime] = Column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: dt.datetime.now(dt.timezone.utc),
    )
    updated_at: Mapped[dt.datetime] = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: dt.datetime.now(dt.timezone.utc),
        onupdate=lambda: dt.datetime.now(dt.timezone.utc),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<InfrastructureConnection id={self.connection_id!r} provider={self.provider_type!r} status={self.status!r}>"

