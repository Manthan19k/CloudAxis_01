from __future__ import annotations

import unittest
from unittest.mock import patch
from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.models.server import PhysicalServer
from app.schemas.user import UserCreate, UserUpdate
from app.schemas.server import ServerCreate, ServerUpdate
from app.schemas.alert import AlertCreate, AlertUpdate
from app.services.user_service import UserService
from app.services.server_service import ServerService
from app.services.alert_service import AlertService
from app.services.dashboard_service import DashboardService
from app.services.seed_service import SeedService
from app.services.telemetry_service import TelemetryIngestionService
from app.repositories.connection import ConnectionRepository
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

            # 2. Capacity forecast (seeded metrics present)
            forecast = await dash_service.get_capacity_forecast()
            self.assertIsNotNone(forecast)
            self.assertTrue(forecast.has_data)
            self.assertGreater(len(forecast.points), 0)
            for pt in forecast.points:
                self.assertGreaterEqual(pt.servers, 0)
                self.assertGreaterEqual(pt.vms, 0)
                self.assertGreaterEqual(pt.storage, 0)

            # 3. Source mode separation: live has no seeded/mock data
            live_summary = await dash_service.get_dashboard_summary(source_mode="live")
            self.assertFalse(live_summary.has_data)
            self.assertEqual(live_summary.total_servers, 0)
            self.assertEqual(live_summary.source_badge, "LIVE")

            live_forecast = await dash_service.get_capacity_forecast(source_mode="live")
            self.assertFalse(live_forecast.has_data)
            self.assertEqual(len(live_forecast.points), 0)
            self.assertIn("Insufficient", live_forecast.message)

    async def test_source_filter_matrix_across_providers_and_null(self):
        async with self._test_session_maker() as session:
            srv_repo = ServerRepository(session)
            # Insert servers across NULL, mock, seed (already seeded), vmware, aws, proxmox, hyperv, azure, gcp
            samples = [
                ("SRV-FLT-NULL", None),
                ("SRV-FLT-MOCK", "mock"),
                ("SRV-FLT-VMWARE", "vmware"),
                ("SRV-FLT-HYPERV", "hyperv"),
                ("SRV-FLT-PROXMOX", "proxmox"),
                ("SRV-FLT-AWS", "aws"),
                ("SRV-FLT-AZURE", "azure"),
                ("SRV-FLT-GCP", "gcp"),
                ("SRV-FLT-MANUAL", "manual"),
            ]
            for sid, prov in samples:
                await srv_repo.create(
                    PhysicalServer(
                        server_id=sid,
                        name=f"Server {sid}",
                        ip="10.90.0.1",
                        location="DC-Test",
                        status="healthy",
                        provider=prov,
                    )
                )
            await session.commit()

            # 1. sourceMode=simulation must include mock & seed ONLY (never NULL, manual, or live providers)
            sim_rows = await srv_repo.list_servers(limit=100, source_mode="simulation")
            sim_ids = {s.server_id for s in sim_rows}
            self.assertIn("SRV-FLT-MOCK", sim_ids)
            self.assertIn("SRV-1000", sim_ids)  # provider='seed'
            self.assertNotIn("SRV-FLT-NULL", sim_ids)
            self.assertNotIn("SRV-FLT-MANUAL", sim_ids)
            self.assertNotIn("SRV-FLT-VMWARE", sim_ids)
            self.assertNotIn("SRV-FLT-AWS", sim_ids)

            # Explicit provider='simulation' matches identical set
            prov_sim_ids = {s.server_id for s in await srv_repo.list_servers(limit=100, provider="simulation")}
            self.assertEqual(sim_ids, prov_sim_ids)

            # 2. sourceMode=live includes all LIVE_PROVIDERS only
            live_rows = await srv_repo.list_servers(limit=100, source_mode="live")
            live_ids = {s.server_id for s in live_rows}
            self.assertEqual(
                live_ids,
                {"SRV-FLT-VMWARE", "SRV-FLT-HYPERV", "SRV-FLT-PROXMOX", "SRV-FLT-AWS", "SRV-FLT-AZURE", "SRV-FLT-GCP"},
            )

            # 3. sourceMode=all includes simulated, live, manual, and NULL providers
            all_ids = {s.server_id for s in await srv_repo.list_servers(limit=100, source_mode="all")}
            self.assertIn("SRV-FLT-NULL", all_ids)
            self.assertIn("SRV-FLT-MANUAL", all_ids)
            self.assertTrue(sim_ids.issubset(all_ids))
            self.assertTrue(live_ids.issubset(all_ids))

    async def test_simulation_cold_start_idempotent_and_respects_disabled(self):
        async with self._test_session_maker() as session:
            conn_repo = ConnectionRepository(session)
            srv_repo = ServerRepository(session)
            mon_repo = MonitoringRepository(session)
            seed_svc = SeedService(
                user_repo=UserRepository(session),
                server_repo=srv_repo,
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                network_repo=NetworkRepository(session),
                alert_repo=AlertRepository(session),
                monitoring_repo=mon_repo,
                inventory_repo=InventoryRepository(session),
                connection_repo=conn_repo,
            )
            telemetry_svc = TelemetryIngestionService(
                connection_repo=conn_repo,
                monitoring_repo=mon_repo,
                server_repo=srv_repo,
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                alert_repo=AlertRepository(session),
                network_repo=NetworkRepository(session),
            )
            await seed_svc.seed_connections()
            await session.commit()

            # Disabled setting prevents automatic simulation sync
            with patch.object(get_settings(), "simulation_enabled", False):
                ran_disabled = await seed_svc.ensure_initial_simulation_sync(telemetry_svc)
                self.assertFalse(ran_disabled)

            # First enabled cold-start runs sync once cleanly
            ran_first = await seed_svc.ensure_initial_simulation_sync(telemetry_svc)
            await session.commit()
            self.assertTrue(ran_first)
            conn_after = await conn_repo.get_by_connection_id("CONN-SIM-001")
            self.assertIsNotNone(conn_after.last_sync_at)
            count_after_first = await srv_repo.count_servers(source_mode="simulation")

            # Second cold-start call is a strict no-op (no duplicate inventory)
            ran_second = await seed_svc.ensure_initial_simulation_sync(telemetry_svc)
            self.assertFalse(ran_second)
            self.assertEqual(await srv_repo.count_servers(source_mode="simulation"), count_after_first)

            # Explicitly disabling CONN-SIM-001 keeps it disabled even if last_sync_at cleared
            conn_after.enabled = False
            conn_after.status = "disabled"
            conn_after.last_sync_at = None
            await conn_repo.update(conn_after)
            await session.commit()
            self.assertFalse(await seed_svc.ensure_initial_simulation_sync(telemetry_svc))


if __name__ == "__main__":
    unittest.main()

