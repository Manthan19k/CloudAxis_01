from __future__ import annotations

from typing import AsyncGenerator, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base, engine, async_session_maker, get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.report import ReportScheduleRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.topology import TopologyRepository
from app.repositories.user import UserRepository
from app.repositories.vm import VMRepository
from app.schemas.user import UserOut
from app.services.connection_service import ConnectionService
from app.services.dashboard_service import DashboardService
from app.services.report_service import ReportService
from app.services.setting_service import SettingsRepository, SettingsService
from app.services.telemetry_service import TelemetryIngestionService
from app.services.topology_service import TopologyService
from app.services.user_service import UserService

security = HTTPBearer(auto_error=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_db():
        yield session


def get_user_repo(session: AsyncSession = Depends(get_db_session)) -> UserRepository:
    return UserRepository(session)


def get_user_service(user_repo: UserRepository = Depends(get_user_repo)) -> UserService:
    return UserService(user_repo)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    user_service: UserService = Depends(get_user_service),
) -> UserOut:
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Missing authentication token")
    try:
        payload = decode_token(credentials.credentials)
        if not payload or payload.get("type") != "access":
            raise UnauthorizedError("Invalid or expired token")
        user_id = int(payload.get("sub")) if payload.get("sub") else None
        if not user_id:
            raise UnauthorizedError("Invalid token")
    except UnauthorizedError:
        raise
    except Exception:
        raise UnauthorizedError("Invalid token")

    user = await user_service.get_user(user_id)
    if not user:
        raise UnauthorizedError("User not found")
    if not user.is_active:
        raise UnauthorizedError("Account is inactive or disabled")
    return user


async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    user_service: UserService = Depends(get_user_service),
) -> Optional[UserOut]:
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = decode_token(credentials.credentials)
        if not payload or payload.get("type") != "access":
            return None
        user_id = int(payload.get("sub")) if payload.get("sub") else None
        if not user_id:
            return None
        user = await user_service.get_user(user_id)
        if not user or not user.is_active:
            return None
        return user
    except Exception:
        return None


def require_roles(*allowed_roles: str):
    """Dependency factory that validates the authenticated caller has one of the allowed roles."""
    norm_roles = {r.strip().lower() for r in allowed_roles}

    async def role_checker(
        current_user: UserOut = Depends(get_current_user),
    ) -> UserOut:
        user_role = (current_user.role or "").strip().lower()
        if user_role not in norm_roles:
            raise ForbiddenError(f"Role '{current_user.role}' does not have sufficient permissions")
        return current_user

    return role_checker


# Convenient RBAC presets
require_admin = require_roles("admin")
require_engineer_or_admin = require_roles("admin", "engineer")
require_operational_write = require_roles("admin", "engineer", "manager")
require_authenticated = get_current_user


def get_server_repo(session: AsyncSession = Depends(get_db_session)) -> ServerRepository:
    return ServerRepository(session)


def get_vm_repo(session: AsyncSession = Depends(get_db_session)) -> VMRepository:
    return VMRepository(session)


def get_storage_repo(session: AsyncSession = Depends(get_db_session)) -> StorageRepository:
    return StorageRepository(session)


def get_network_repo(session: AsyncSession = Depends(get_db_session)) -> NetworkRepository:
    return NetworkRepository(session)


def get_alert_repo(session: AsyncSession = Depends(get_db_session)) -> AlertRepository:
    return AlertRepository(session)


def get_monitoring_repo(session: AsyncSession = Depends(get_db_session)) -> MonitoringRepository:
    return MonitoringRepository(session)


def get_inventory_repo(session: AsyncSession = Depends(get_db_session)) -> InventoryRepository:
    return InventoryRepository(session)


def get_connection_repo(session: AsyncSession = Depends(get_db_session)) -> ConnectionRepository:
    return ConnectionRepository(session)


def get_settings_repo(session: AsyncSession = Depends(get_db_session)) -> SettingsRepository:
    return SettingsRepository(session)


def get_report_schedule_repo(session: AsyncSession = Depends(get_db_session)) -> ReportScheduleRepository:
    return ReportScheduleRepository(session)


def get_topology_repo(session: AsyncSession = Depends(get_db_session)) -> TopologyRepository:
    return TopologyRepository(session)


def get_settings_service(
    settings_repo: SettingsRepository = Depends(get_settings_repo),
) -> SettingsService:
    return SettingsService(settings_repo)


def get_report_service(
    schedule_repo: ReportScheduleRepository = Depends(get_report_schedule_repo),
    server_repo: ServerRepository = Depends(get_server_repo),
    vm_repo: VMRepository = Depends(get_vm_repo),
    storage_repo: StorageRepository = Depends(get_storage_repo),
    network_repo: NetworkRepository = Depends(get_network_repo),
    alert_repo: AlertRepository = Depends(get_alert_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
    inventory_repo: InventoryRepository = Depends(get_inventory_repo),
    connection_repo: ConnectionRepository = Depends(get_connection_repo),
    user_repo: UserRepository = Depends(get_user_repo),
) -> ReportService:
    dash = DashboardService(
        server_repo=server_repo,
        vm_repo=vm_repo,
        storage_repo=storage_repo,
        network_repo=network_repo,
        alert_repo=alert_repo,
        inventory_repo=inventory_repo,
        monitoring_repo=monitoring_repo,
    )
    return ReportService(
        schedule_repo=schedule_repo,
        server_repo=server_repo,
        vm_repo=vm_repo,
        storage_repo=storage_repo,
        network_repo=network_repo,
        alert_repo=alert_repo,
        monitoring_repo=monitoring_repo,
        connection_repo=connection_repo,
        user_repo=user_repo,
        dashboard_service=dash,
    )


def get_topology_service(
    connection_repo: ConnectionRepository = Depends(get_connection_repo),
    server_repo: ServerRepository = Depends(get_server_repo),
    vm_repo: VMRepository = Depends(get_vm_repo),
    storage_repo: StorageRepository = Depends(get_storage_repo),
    network_repo: NetworkRepository = Depends(get_network_repo),
    topology_repo: TopologyRepository = Depends(get_topology_repo),
) -> TopologyService:
    return TopologyService(
        connection_repo=connection_repo,
        server_repo=server_repo,
        vm_repo=vm_repo,
        storage_repo=storage_repo,
        network_repo=network_repo,
        topology_repo=topology_repo,
    )


def get_telemetry_service(
    connection_repo: ConnectionRepository = Depends(get_connection_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
    server_repo: ServerRepository = Depends(get_server_repo),
    vm_repo: VMRepository = Depends(get_vm_repo),
    storage_repo: StorageRepository = Depends(get_storage_repo),
    alert_repo: AlertRepository = Depends(get_alert_repo),
    network_repo: NetworkRepository = Depends(get_network_repo),
    topology_repo: TopologyRepository = Depends(get_topology_repo),
    settings_repo: SettingsRepository = Depends(get_settings_repo),
) -> TelemetryIngestionService:
    return TelemetryIngestionService(
        connection_repo=connection_repo,
        monitoring_repo=monitoring_repo,
        server_repo=server_repo,
        vm_repo=vm_repo,
        storage_repo=storage_repo,
        alert_repo=alert_repo,
        network_repo=network_repo,
        topology_repo=topology_repo,
        settings_repo=settings_repo,
    )


def get_connection_service(
    connection_repo: ConnectionRepository = Depends(get_connection_repo),
    telemetry_service: TelemetryIngestionService = Depends(get_telemetry_service),
) -> ConnectionService:
    return ConnectionService(connection_repo=connection_repo, telemetry_service=telemetry_service)

