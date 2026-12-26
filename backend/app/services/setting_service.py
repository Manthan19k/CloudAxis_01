"""Repository and service for persistent workspace settings & dynamic runtime config."""
from __future__ import annotations

import datetime as dt
from typing import Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.registry import encrypt_secret
from app.models.setting import WorkspaceSetting
from app.repositories.base import BaseRepository
from app.schemas.setting import WorkspaceSettingsOut, WorkspaceSettingsUpdate


class SettingsRepository(BaseRepository):
    model = WorkspaceSetting

    async def get_singleton(self) -> Optional[WorkspaceSetting]:
        stmt = select(WorkspaceSetting).order_by(WorkspaceSetting.id.asc()).limit(1)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()


class SettingsService:
    def __init__(self, repo: SettingsRepository):
        self.repo = repo

    def _defaults_from_env(self) -> WorkspaceSetting:
        cfg = get_settings()
        return WorkspaceSetting(
            workspace_name="CloudAxis Enterprise",
            support_email="admin@cloudaxis.com",
            alert_cpu_threshold=cfg.alert_cpu_threshold,
            alert_memory_threshold=cfg.alert_memory_threshold,
            alert_storage_threshold=cfg.alert_storage_threshold,
            alert_temperature_threshold=72.0,
            collection_interval_seconds=cfg.simulation_interval_seconds,
            telemetry_retention_days=cfg.telemetry_retention_days,
            simulation_enabled=cfg.simulation_enabled,
            enforce_sso=True,
            require_mfa=True,
            rotate_api_keys_quarterly=True,
            snapshot_cadence_hours=6,
            smtp_host="smtp.cloudaxis.io",
            smtp_port=587,
            smtp_from_address="alerts@cloudaxis.io",
            smtp_password_encrypted=None,
            updated_at=dt.datetime.now(dt.timezone.utc),
        )

    def _to_out(self, row: WorkspaceSetting) -> WorkspaceSettingsOut:
        return WorkspaceSettingsOut(
            id=row.id,
            workspace_name=row.workspace_name,
            support_email=row.support_email,
            alert_cpu_threshold=row.alert_cpu_threshold,
            alert_memory_threshold=row.alert_memory_threshold,
            alert_storage_threshold=row.alert_storage_threshold,
            alert_temperature_threshold=row.alert_temperature_threshold,
            collection_interval_seconds=row.collection_interval_seconds,
            telemetry_retention_days=row.telemetry_retention_days,
            simulation_enabled=row.simulation_enabled,
            enforce_sso=row.enforce_sso,
            require_mfa=row.require_mfa,
            rotate_api_keys_quarterly=row.rotate_api_keys_quarterly,
            snapshot_cadence_hours=row.snapshot_cadence_hours,
            smtp_host=row.smtp_host,
            smtp_port=row.smtp_port,
            smtp_from_address=row.smtp_from_address,
            has_smtp_password=bool(row.smtp_password_encrypted),
            updated_at=row.updated_at,
        )

    async def get_settings(self) -> WorkspaceSettingsOut:
        row = await self.repo.get_singleton()
        if not row:
            row = await self.repo.create(self._defaults_from_env())
        return self._to_out(row)

    async def update_settings(
        self,
        data: WorkspaceSettingsUpdate,
        *,
        updated_by_user_id: Optional[int] = None,
    ) -> WorkspaceSettingsOut:
        row = await self.repo.get_singleton()
        if not row:
            row = await self.repo.create(self._defaults_from_env())

        payload = data.model_dump(exclude_unset=True)
        clear_pwd = bool(payload.pop("clear_smtp_password", False))
        raw_pwd = payload.pop("smtp_password", None)

        if clear_pwd:
            row.smtp_password_encrypted = None
        elif raw_pwd:
            row.smtp_password_encrypted = encrypt_secret(raw_pwd)

        for field_name, val in payload.items():
            if hasattr(row, field_name):
                setattr(row, field_name, val)

        row.updated_by_user_id = updated_by_user_id
        row.updated_at = dt.datetime.now(dt.timezone.utc)
        updated = await self.repo.update(row)
        return self._to_out(updated)

    async def get_runtime_overrides(self) -> Dict[str, object]:
        """Read current persisted thresholds/retention/simulation state without side effects."""
        cfg = get_settings()
        row = await self.repo.get_singleton()
        if not row:
            return {
                "thresholds": dict(cfg.alert_thresholds),
                "retention_days": cfg.telemetry_retention_days,
                "collection_interval_seconds": cfg.simulation_interval_seconds,
                "simulation_enabled": cfg.simulation_enabled,
            }
        return {
            "thresholds": {
                "cpu_utilization": float(row.alert_cpu_threshold),
                "memory_utilization": float(row.alert_memory_threshold),
                "storage_utilization": float(row.alert_storage_threshold),
            },
            "retention_days": int(row.telemetry_retention_days),
            "collection_interval_seconds": int(row.collection_interval_seconds),
            "simulation_enabled": bool(row.simulation_enabled),
        }
