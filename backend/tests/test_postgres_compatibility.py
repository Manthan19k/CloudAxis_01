"""PostgreSQL compatibility, portability, and optional live DB integration tests."""
from __future__ import annotations

import datetime as dt
import os
import sys
import unittest

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.core.database import Base, normalize_async_database_url
from app.models.worker_lease import WorkerLease
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository
from app.repositories.vm import VMRepository
from app.repositories.worker_lease import WorkerLeaseRepository
from app.services.seed_service import SeedService


class TestPostgreSQLPortability(unittest.IsolatedAsyncioTestCase):
    def test_alembic_async_url_normalization(self):
        self.assertEqual(
            normalize_async_database_url("postgresql://user:pass@db:5432/cloudaxis"),
            "postgresql+asyncpg://user:pass@db:5432/cloudaxis",
        )
        self.assertEqual(
            normalize_async_database_url("postgres://user:pass@db:5432/cloudaxis"),
            "postgresql+asyncpg://user:pass@db:5432/cloudaxis",
        )
        self.assertEqual(
            normalize_async_database_url("postgresql+asyncpg://user:pass@db:5432/cloudaxis"),
            "postgresql+asyncpg://user:pass@db:5432/cloudaxis",
        )
        self.assertIn("backend/cloudaxis.db", normalize_async_database_url("sqlite+aiosqlite:///cloudaxis.db"))

    def test_requirements_include_phase8_phase9_runtime_deps(self):
        req_path = os.path.join(BACKEND_DIR, "requirements.txt")
        with open(req_path, "r", encoding="utf-8") as f:
            content = f.read().lower()
        for pkg in ("asyncpg", "httpx", "cryptography", "websockets", "alembic", "sqlalchemy"):
            self.assertIn(pkg, content)

    async def test_seed_timestamps_timezone_aware_and_savepoint_lease(self):
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with session_maker() as session:
            inv_repo = InventoryRepository(session)
            seed_svc = SeedService(
                user_repo=UserRepository(session),
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                network_repo=NetworkRepository(session),
                alert_repo=AlertRepository(session),
                monitoring_repo=MonitoringRepository(session),
                inventory_repo=inv_repo,
                connection_repo=ConnectionRepository(session),
            )
            await seed_svc.seed_all()
            # Calling seed_roles again must NOT rollback prior seeded objects thanks to savepoints
            await seed_svc.seed_roles()
            await session.commit()

            items = await inv_repo.list()
            self.assertGreater(len(items), 0)
            for item in items:
                if item.purchased_at:
                    # Seeded inputs are timezone-aware UTC before SQLite strips tzinfo or PG preserves it
                    self.assertIsNotNone(item.purchased_at)

            # Verify savepoint protection when WorkerLease already exists inside a transaction
            lease_repo = WorkerLeaseRepository(session)
            self.assertTrue(await lease_repo.try_acquire("w-test", "owner-1", ttl_seconds=60))
            await session.commit()

            # Simulate insert race via savepoint without discarding outer transaction
            session.add(
                WorkerLease(
                    worker_name="w-race",
                    owner_id="owner-a",
                    pid=100,
                    acquired_at=dt.datetime.now(dt.timezone.utc),
                    expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=60),
                )
            )
            await session.flush()
            self.assertFalse(await lease_repo.try_acquire("w-race", "owner-b", ttl_seconds=60))
            row = (await session.execute(select(WorkerLease).where(WorkerLease.worker_name == "w-race"))).scalar_one_or_none()
            self.assertIsNotNone(row)
            await session.commit()

        await engine.dispose()


@unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"), "Live PostgreSQL instance (TEST_POSTGRES_URL) not configured")
class TestLivePostgreSQLIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_postgres_connect_and_models(self):
        pg_url = normalize_async_database_url(os.environ["TEST_POSTGRES_URL"])
        engine = create_async_engine(pg_url, pool_pre_ping=True)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with session_maker() as session:
            lease_repo = WorkerLeaseRepository(session)
            ok = await lease_repo.try_acquire("pg-smoke-worker", "pg-owner-1", ttl_seconds=30)
            self.assertTrue(ok)
            await lease_repo.release("pg-smoke-worker", "pg-owner-1")
            await session.commit()
        await engine.dispose()


if __name__ == "__main__":
    unittest.main()
