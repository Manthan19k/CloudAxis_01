from __future__ import annotations

import os
import sys
import unittest
from typing import AsyncGenerator, Dict, Optional, Tuple

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.dependencies import get_db_session
from app.main import app
from app.repositories.alert import AlertRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository
from app.repositories.vm import VMRepository
from app.services.seed_service import SeedService

PRODUCTION_DB_FILE = os.path.join(BACKEND_DIR, "cloudaxis.db")


class CloudAxisTestCase(unittest.IsolatedAsyncioTestCase):
    """Base test case providing an isolated in-memory SQLite database and test HTTP client."""

    async def asyncSetUp(self) -> None:
        # Record dev database mtime/size to ensure it is never modified
        self._dev_db_mtime = os.path.getmtime(PRODUCTION_DB_FILE) if os.path.exists(PRODUCTION_DB_FILE) else None
        self._dev_db_size = os.path.getsize(PRODUCTION_DB_FILE) if os.path.exists(PRODUCTION_DB_FILE) else None

        # Create isolated in-memory engine with StaticPool (isolated to this test instance)
        self._test_engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False,
        )
        self._test_session_maker = async_sessionmaker(
            self._test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

        # Build schema on isolated test DB
        async with self._test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Seed isolated test DB with roles and demo users
        async with self._test_session_maker() as session:
            seed_service = SeedService(
                user_repo=UserRepository(session),
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                network_repo=NetworkRepository(session),
                alert_repo=AlertRepository(session),
                monitoring_repo=MonitoringRepository(session),
                inventory_repo=InventoryRepository(session),
            )
            await seed_service.seed_all()
            await session.commit()

        # Wire dependency override so all FastAPI handlers use the isolated test database
        async def override_db_session() -> AsyncGenerator[AsyncSession, None]:
            async with self._test_session_maker() as session:
                try:
                    yield session
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise
                finally:
                    await session.close()

        app.dependency_overrides[get_db] = override_db_session
        app.dependency_overrides[get_db_session] = override_db_session

        # Create AsyncClient bound to FastAPI ASGI transport
        self.transport = ASGITransport(app=app)
        self.client = AsyncClient(transport=self.transport, base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        app.dependency_overrides.clear()
        await self._test_engine.dispose()

        # Verify dev database was untouched
        if self._dev_db_mtime is not None and os.path.exists(PRODUCTION_DB_FILE):
            current_mtime = os.path.getmtime(PRODUCTION_DB_FILE)
            current_size = os.path.getsize(PRODUCTION_DB_FILE)
            assert current_size == self._dev_db_size, "CRITICAL DEFECT: Development database size altered during tests!"
            assert current_mtime == self._dev_db_mtime, "CRITICAL DEFECT: Development database was modified during tests!"

    async def login(self, email: str, password: str) -> Tuple[Optional[str], Optional[str], Optional[dict]]:
        """Helper to authenticate and obtain token pair."""
        resp = await self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        if resp.status_code == 200:
            data = resp.json()
            return data["access_token"], data["refresh_token"], data.get("user")
        return None, None, None

    def auth_headers(self, token: Optional[str]) -> Dict[str, str]:
        """Helper to construct Authorization bearer header."""
        if not token:
            return {}
        return {"Authorization": f"Bearer {token}"}
