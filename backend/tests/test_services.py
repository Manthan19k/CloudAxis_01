from __future__ import annotations

import unittest
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.schemas.user import UserCreate, UserUpdate
from app.schemas.server import ServerCreate, ServerUpdate
from app.schemas.alert import AlertCreate, AlertUpdate
from app.services.user_service import UserService
from app.services.server_service import ServerService
from app.services.alert_service import AlertService
from app.services.dashboard_service import DashboardService
from app.repositories.user import UserRepository
from app.repositories.server import ServerRepository
from app.repositories.vm import VMRepository
from app.repositories.storage import StorageRepository
from app.repositories.network import NetworkRepository
from app.repositories.alert import AlertRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.inventory import InventoryRepository
from tests.test_base import CloudAxisTestCase


class TestServices(CloudAxisTestCase):
    """Business logic and repository service unit tests."""

    async def test_user_service_safeguards(self):
        async with self._test_session_maker() as session:
            user_repo = UserRepository(session)
            user_service = UserService(user_repo)

            # 1. Duplicate email raises ConflictError
            with self.assertRaises(ConflictError):
                await user_service.create_user(
                    UserCreate(
                        name="Duplicate Admin",
                        email="admin@cloudaxis.com",
                        password="Password123!",
                        role_name="engineer",
                    )
                )

            # 2. Nonexistent role raises BadRequestError
            with self.assertRaises(BadRequestError):
                await user_service.create_user(
                    UserCreate(
                        name="Invalid Role User",
                        email="invalid_role@cloudaxis.com",
                        password="Password123!",
                        role_name="super_mega_admin",
                    )
                )

            # 3. Retrieve admin user
            admin = await user_repo.get_by_email("admin@cloudaxis.com")
            self.assertIsNotNone(admin)

            # 4. Self-deactivation raises ForbiddenError
            with self.assertRaises(ForbiddenError):
                await user_service.update_user(
                    admin.id,
                    UserUpdate(is_active=False),
                    current_user_id=admin.id,
                )

            # 5. Demoting last active admin raises ConflictError
            with self.assertRaises(ConflictError):
                await user_service.update_user(
                    admin.id,
                    UserUpdate(role_name="viewer"),
                    current_user_id=admin.id,
                )

            # 6. Self-deletion raises ForbiddenError
            with self.assertRaises(ForbiddenError):
                await user_service.delete_user(
                    admin.id,
                    current_user_id=admin.id,
                )

    async def test_server_service_crud(self):
        async with self._test_session_maker() as session:
            server_repo = ServerRepository(session)
            server_service = ServerService(server_repo)

            # 1. List servers
            servers = await server_service.list_servers()
            self.assertGreater(len(servers), 0)

            # 2. Create server
            new_srv = await server_service.create_server(
                ServerCreate(
                    serverId="SRV-SVC-01",
                    name="Service Test Server",
                    ip="10.50.0.1",
                    location="us-central-1",
                    status="healthy",
                )
            )
            self.assertEqual(new_srv.name, "Service Test Server")

            # 3. Get by serverId
            fetched = await server_service.get_server_by_server_id("SRV-SVC-01")
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched.ip, "10.50.0.1")

            # 4. Update server
            updated = await server_service.update_server(
                fetched.id,
                ServerUpdate(name="Renamed Service Server"),
            )
            self.assertEqual(updated.name, "Renamed Service Server")

            # 5. Delete server
            deleted = await server_service.delete_server(fetched.id)
            self.assertTrue(deleted)

            # 6. Verify deleted
            self.assertIsNone(await server_service.get_server_by_server_id("SRV-SVC-01"))

    async def test_alert_service_operations(self):
        async with self._test_session_maker() as session:
            alert_repo = AlertRepository(session)
            alert_service = AlertService(alert_repo)

            # 1. List alerts
            alerts = await alert_service.list_alerts()
            self.assertGreater(len(alerts), 0)

            # 2. Create alert
            new_alert = await alert_service.create_alert(
                AlertCreate(
                    alertId="ALT-SVC-TEST",
                    title="Service Disk Pressure",
                    severity="warning",
                    source="SRV-01",
                    acknowledged=False,
                )
            )
            self.assertEqual(new_alert.title, "Service Disk Pressure")

            # 3. Acknowledge alert
            ack_alert = await alert_service.update_alert(
                new_alert.id,
                AlertUpdate(acknowledged=True),
            )
            self.assertTrue(ack_alert.acknowledged)

            # 4. Resolve alert
            res_alert = await alert_service.update_alert(
                new_alert.id,
                AlertUpdate(resolved=True),
            )
            self.assertTrue(res_alert.resolved)

    async def test_dashboard_service_calculations(self):
        async with self._test_session_maker() as session:
            dash_service = DashboardService(
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                network_repo=NetworkRepository(session),
                alert_repo=AlertRepository(session),
                inventory_repo=InventoryRepository(session),
                monitoring_repo=MonitoringRepository(session),
            )

            # 1. Summary calculations
            summary = await dash_service.get_dashboard_summary()
            self.assertIsNotNone(summary)
            self.assertGreaterEqual(summary.total_servers, 0)
            self.assertGreaterEqual(summary.healthy_servers, 0)
            self.assertGreaterEqual(summary.total_vms, 0)
            self.assertGreaterEqual(summary.healthy_vms, 0)
            self.assertGreaterEqual(summary.storage_utilization_pct, 0)
            self.assertLessEqual(summary.storage_utilization_pct, 100)
            self.assertGreaterEqual(summary.health_score, 0)
            self.assertLessEqual(summary.health_score, 100)

            # 2. Capacity forecast
            forecast = await dash_service.get_capacity_forecast()
            self.assertIsNotNone(forecast)
            self.assertGreater(len(forecast.points), 0)
            for pt in forecast.points:
                self.assertGreaterEqual(pt.servers, 0)
                self.assertGreaterEqual(pt.vms, 0)
                self.assertGreaterEqual(pt.storage, 0)


if __name__ == "__main__":
    unittest.main()

