"""Business service for infrastructure connections."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from app.core.exceptions import ConflictError, NotFoundError
from app.integrations.registry import ProviderRegistry, decrypt_secret, encrypt_secret
from app.models.connection import InfrastructureConnection
from app.repositories.connection import ConnectionRepository
from app.schemas.connection import (
    ConnectionCreate,
    ConnectionListResponse,
    ConnectionOut,
    ConnectionTestResponse,
    ConnectionUpdate,
    SyncResponse,
)
from app.services.telemetry_service import TelemetryIngestionService


class ConnectionService:
    def __init__(
        self,
        connection_repo: ConnectionRepository,
        telemetry_service: Optional[TelemetryIngestionService] = None,
    ):
        self.connection_repo = connection_repo
        self.telemetry_service = telemetry_service

    def _to_out(self, conn: InfrastructureConnection) -> ConnectionOut:
        return ConnectionOut(
            id=conn.id,
            connection_id=conn.connection_id,
            provider_type=conn.provider_type,
            name=conn.name,
            endpoint=conn.endpoint,
            port=conn.port,
            username=conn.username,
            has_password=bool(conn.password_encrypted),
            verify_ssl=conn.verify_ssl,
            enabled=conn.enabled,
            status=conn.status,
            last_sync_at=conn.last_sync_at,
            last_error=conn.last_error,
            last_error_at=conn.last_error_at,
            created_at=conn.created_at,
            updated_at=conn.updated_at,
        )

    async def list_connections(self, *, skip: int = 0, limit: int = 100) -> ConnectionListResponse:
        connections = await self.connection_repo.list_connections(skip=skip, limit=limit)
        total = await self.connection_repo.count_connections()
        items = [self._to_out(c) for c in connections]
        return ConnectionListResponse(items=items, total=total)

    async def get_connection(self, conn_id: int) -> Optional[ConnectionOut]:
        conn = await self.connection_repo.get(conn_id)
        if not conn:
            return None
        return self._to_out(conn)

    async def create_connection(self, data: ConnectionCreate) -> ConnectionOut:
        # Generate connection_id if omitted
        now = dt.datetime.now(dt.timezone.utc)
        cid = data.connection_id
        if not cid:
            prefix = data.provider_type[:3].upper()
            cid = f"CONN-{prefix}-{int(now.timestamp()) % 100000:05d}"

        existing = await self.connection_repo.get_by_connection_id(cid)
        if existing:
            raise ConflictError(f"Connection with ID '{cid}' already exists.")

        enc_pass = encrypt_secret(data.password) if data.password else None

        conn = InfrastructureConnection(
            connection_id=cid,
            provider_type=data.provider_type.lower(),
            name=data.name,
            endpoint=data.endpoint,
            port=data.port,
            username=data.username,
            password_encrypted=enc_pass,
            verify_ssl=data.verify_ssl,
            enabled=data.enabled,
            status="configured" if data.enabled else "disabled",
            created_at=now,
            updated_at=now,
        )
        created = await self.connection_repo.create(conn)
        return self._to_out(created)

    async def update_connection(
        self, conn_id: int, data: ConnectionUpdate
    ) -> Optional[ConnectionOut]:
        conn = await self.connection_repo.get(conn_id)
        if not conn:
            return None

        update_dict = data.model_dump(exclude_unset=True)
        credentials_changed = False
        if "password" in update_dict:
            pwd = update_dict.pop("password")
            if pwd:
                conn.password_encrypted = encrypt_secret(pwd)
                credentials_changed = True

        if any(k in update_dict for k in ("endpoint", "port", "username", "verify_ssl")):
            credentials_changed = True

        for k, v in update_dict.items():
            setattr(conn, k, v)

        if "enabled" in update_dict:
            if not conn.enabled:
                conn.status = "disabled"
            elif conn.status == "disabled":
                conn.status = "configured"
        elif credentials_changed and conn.enabled:
            conn.status = "configured"

        conn.updated_at = dt.datetime.now(dt.timezone.utc)
        updated = await self.connection_repo.update(conn)
        return self._to_out(updated)

    async def delete_connection(self, conn_id: int) -> bool:
        conn = await self.connection_repo.get(conn_id)
        if not conn:
            return False
        await self.connection_repo.delete(conn)
        return True

    async def test_connection(self, conn_id: int) -> ConnectionTestResponse:
        conn = await self.connection_repo.get(conn_id)
        if not conn:
            raise NotFoundError(f"Connection #{conn_id} not found.")

        # Mark connection as actively testing while probing endpoint
        await self.connection_repo.update_sync_status(conn, "testing")

        decrypted_password = decrypt_secret(conn.password_encrypted or "")
        provider = ProviderRegistry.create_provider(
            provider_type=conn.provider_type,
            endpoint=conn.endpoint,
            port=conn.port,
            username=conn.username,
            password=decrypted_password,
            verify_ssl=conn.verify_ssl,
        )

        async with provider:
            res = await provider.test_connection()

        # Update status in db
        if not conn.enabled:
            new_status = "disabled"
        elif res.success:
            new_status = "connected"
        elif "timeout" in res.message.lower() or "connect" in res.message.lower():
            new_status = "disconnected"
        else:
            new_status = "error"

        await self.connection_repo.update_sync_status(
            conn, new_status, last_error=None if res.success else res.message
        )

        return ConnectionTestResponse(
            success=res.success,
            status=res.status,
            message=res.message,
            latency_ms=res.latency_ms,
            provider_version=res.provider_version,
            host_count=res.host_count,
            vm_count=res.vm_count,
            datastore_count=res.datastore_count,
            tested_at=res.tested_at,
        )

    async def sync_connection(self, conn_id: int) -> SyncResponse:
        conn = await self.connection_repo.get(conn_id)
        if not conn:
            raise NotFoundError(f"Connection #{conn_id} not found.")
        if not self.telemetry_service:
            raise ValueError("TelemetryIngestionService not configured on ConnectionService.")

        result = await self.telemetry_service.ingest_from_provider(conn)
        msg = (
            "Synchronization completed successfully."
            if result.success
            else f"Synchronization failed: {result.error_message}"
        )

        return SyncResponse(
            success=result.success,
            message=msg,
            hosts_synced=result.hosts_synced,
            vms_synced=result.vms_synced,
            datastores_synced=result.datastores_synced,
            metrics_collected=result.metrics_collected,
            metrics_persisted=result.metrics_persisted,
            alerts_created=result.alerts_created,
            duration_ms=result.duration_ms,
        )

