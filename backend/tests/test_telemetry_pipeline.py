"""Automated test suite for Telemetry Ingestion, Validation, Synchronization, and Deduplicated Alerting."""
import asyncio
import datetime as dt
import math
import os
import sys
import unittest
from unittest.mock import patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.integrations.schemas import (
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredVM,
    NormalizedMetricSample,
)
from app.models.connection import InfrastructureConnection
from app.models.monitoring import MetricSample
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.vm import VMRepository
from app.repositories.worker_lease import WorkerLeaseRepository
from app.services.telemetry_service import TelemetryIngestionService
from tests.test_base import CloudAxisTestCase


class TestTelemetryPipeline(CloudAxisTestCase):
    async def test_metric_sample_validation(self):
        async with self._test_session_maker() as session:
            service = TelemetryIngestionService(
                connection_repo=ConnectionRepository(session),
                monitoring_repo=MonitoringRepository(session),
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                alert_repo=AlertRepository(session),
            )

            now = dt.datetime.now(dt.timezone.utc)

            # Valid sample
            valid = NormalizedMetricSample(
                source="esxi-node-01",
                metric="cpu_utilization",
                value=45.5,
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-101",
                resource_type="host",
            )
            self.assertTrue(service.validate_metric_sample(valid))

            # NaN sample
            nan_sample = NormalizedMetricSample(
                source="esxi-node-01",
                metric="cpu_utilization",
                value=float("nan"),
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-101",
                resource_type="host",
            )
            self.assertFalse(service.validate_metric_sample(nan_sample))

            # Negative percentage
            neg_sample = NormalizedMetricSample(
                source="esxi-node-01",
                metric="cpu_utilization",
                value=-10.0,
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-101",
                resource_type="host",
            )
            self.assertFalse(service.validate_metric_sample(neg_sample))

            # Empty source
            empty_src = NormalizedMetricSample(
                source="",
                metric="cpu_utilization",
                value=50.0,
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-101",
                resource_type="host",
            )
            self.assertFalse(service.validate_metric_sample(empty_src))

            # Test normalize_samples batch filtering
            samples = [valid, nan_sample, neg_sample, empty_src]
            normalized, rejected = service.normalize_samples(samples)
            self.assertEqual(len(normalized), 1)
            self.assertEqual(rejected, 3)
            self.assertEqual(normalized[0].value, 45.5)

    async def test_inventory_synchronization_and_deduplication(self):
        async with self._test_session_maker() as session:
            srv_repo = ServerRepository(session)
            vm_repo = VMRepository(session)
            storage_repo = StorageRepository(session)

            service = TelemetryIngestionService(
                connection_repo=ConnectionRepository(session),
                monitoring_repo=MonitoringRepository(session),
                server_repo=srv_repo,
                vm_repo=vm_repo,
                storage_repo=storage_repo,
                alert_repo=AlertRepository(session),
            )

            hosts = [
                DiscoveredHost(
                    resource_id="host-sync-01",
                    name="esxi-prod-cluster-01",
                    ip_address="192.168.100.11",
                    cpu_cores=64,
                    memory_bytes=512 * 1024 * 1024 * 1024,
                    cpu_utilization_pct=35.0,
                    memory_utilization_pct=50.0,
                )
            ]
            vms = [
                DiscoveredVM(
                    resource_id="vm-sync-01",
                    name="core-db-primary",
                    power_state="POWERED_ON",
                    cpu_count=8,
                    memory_bytes=32 * 1024 * 1024 * 1024,
                    host_resource_id="host-sync-01",
                    cpu_utilization_pct=40.0,
                    memory_utilization_pct=60.0,
                )
            ]
            datastores = [
                DiscoveredDatastore(
                    resource_id="ds-sync-01",
                    name="san-flash-array-01",
                    type="vSAN",
                    capacity_bytes=10 * 1024 * 1024 * 1024 * 1024,
                    free_bytes=5 * 1024 * 1024 * 1024 * 1024,
                )
            ]

            # 1. Initial Discovery Sync
            h_count, v_count, d_count = await service.sync_inventory("mock", hosts, vms, datastores)
            await session.commit()
            self.assertEqual(h_count, 1)
            self.assertEqual(v_count, 1)
            self.assertEqual(d_count, 1)

            # Verify persisted records
            host_rec = await srv_repo.get_by_provider_resource_id("host-sync-01")
            self.assertIsNotNone(host_rec)
            self.assertEqual(host_rec.name, "esxi-prod-cluster-01")
            self.assertEqual(host_rec.cpu, 35.0)

            vm_rec = await vm_repo.get_by_provider_resource_id("vm-sync-01")
            self.assertIsNotNone(vm_rec)
            self.assertEqual(vm_rec.name, "core-db-primary")
            self.assertEqual(vm_rec.host_id, host_rec.id)

            ds_rec = await storage_repo.get_by_provider_resource_id("ds-sync-01")
            self.assertIsNotNone(ds_rec)
            self.assertEqual(ds_rec.name, "san-flash-array-01")

            initial_servers = len(await srv_repo.list_servers())
            initial_vms = len(await vm_repo.list_vms())
            initial_datastores = len(await storage_repo.list_datastores())

            # 2. Repeated Sync (Update without duplicating)
            hosts[0].cpu_utilization_pct = 52.0  # CPU changed
            h2, v2, d2 = await service.sync_inventory("mock", hosts, vms, datastores)
            await session.commit()

            after_servers = len(await srv_repo.list_servers())
            after_vms = len(await vm_repo.list_vms())
            after_datastores = len(await storage_repo.list_datastores())

            # Total count of items must NOT increase (no duplicates!)
            self.assertEqual(after_servers, initial_servers)
            self.assertEqual(after_vms, initial_vms)
            self.assertEqual(after_datastores, initial_datastores)

            # Updated value should be reflected
            updated_host = await srv_repo.get_by_provider_resource_id("host-sync-01")
            self.assertEqual(updated_host.cpu, 52.0)

    async def test_alert_lifecycle_deduplication_and_recovery(self):
        async with self._test_session_maker() as session:
            alt_repo = AlertRepository(session)
            service = TelemetryIngestionService(
                connection_repo=ConnectionRepository(session),
                monitoring_repo=MonitoringRepository(session),
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                alert_repo=alt_repo,
                thresholds={"cpu_utilization": 85.0},
            )

            now = dt.datetime.now(dt.timezone.utc)
            high_cpu_sample = NormalizedMetricSample(
                source="esxi-node-alert-test",
                metric="cpu_utilization",
                value=92.5,  # Above 85% threshold
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-alert-01",
                resource_type="host",
            )

            # Cycle 1: Trigger alert
            created, resolved = await service.evaluate_alerts([high_cpu_sample])
            await session.commit()
            self.assertEqual(created, 1)
            self.assertEqual(resolved, 0)

            # Verify active alert exists with dedup_key
            dedup_key = "host:host-alert-01:cpu_utilization"
            active_alert = await alt_repo.get_active_by_dedup_key(dedup_key)
            self.assertIsNotNone(active_alert)
            self.assertFalse(active_alert.resolved)
            self.assertEqual(active_alert.observed_value, 92.5)

            # Cycle 2: Same high metric in subsequent collection cycle (Deduplication Check)
            high_cpu_sample.value = 95.0
            created_2, resolved_2 = await service.evaluate_alerts([high_cpu_sample])
            await session.commit()
            # Must NOT create a second duplicate alert!
            self.assertEqual(created_2, 0)
            self.assertEqual(resolved_2, 0)

            # But observed value should be updated
            active_alert_updated = await alt_repo.get_active_by_dedup_key(dedup_key)
            self.assertEqual(active_alert_updated.observed_value, 95.0)

            # Cycle 3: Metric recovers below recovery threshold (85 - 5 = 80%)
            recovered_sample = NormalizedMetricSample(
                source="esxi-node-alert-test",
                metric="cpu_utilization",
                value=72.0,  # Below recovery threshold
                unit="%",
                recorded_at=now,
                provider="mock",
                resource_id="host-alert-01",
                resource_type="host",
            )
            created_3, resolved_3 = await service.evaluate_alerts([recovered_sample])
            await session.commit()
            self.assertEqual(created_3, 0)
            self.assertEqual(resolved_3, 1)

            # Alert should now be resolved
            active_after_recovery = await alt_repo.get_active_by_dedup_key(dedup_key)
            self.assertIsNone(active_after_recovery)

            # Query all alerts to confirm resolved flag and timestamp
            alert_rec = await alt_repo.get_by_alert_id(active_alert.alert_id)
            self.assertTrue(alert_rec.resolved)
            self.assertIsNotNone(alert_rec.resolved_at)

    async def test_full_ingestion_cycle_from_mock_provider(self):
        async with self._test_session_maker() as session:
            conn_repo = ConnectionRepository(session)
            mon_repo = MonitoringRepository(session)
            service = TelemetryIngestionService(
                connection_repo=conn_repo,
                monitoring_repo=mon_repo,
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                alert_repo=AlertRepository(session),
            )

            now = dt.datetime.now(dt.timezone.utc)
            conn = InfrastructureConnection(
                connection_id="CONN-TEST-INGEST",
                provider_type="mock",
                name="Mock Lab Environment",
                endpoint="https://vcenter.mock.local",
                port=443,
                verify_ssl=True,
                enabled=True,
                status="configured",
                created_at=now,
                updated_at=now,
            )
            conn = await conn_repo.create(conn)
            await session.commit()

            # Execute full ingestion cycle
            result = await service.ingest_from_provider(conn)
            await session.commit()

            self.assertTrue(result.success)
            self.assertEqual(result.hosts_synced, 3)
            self.assertEqual(result.vms_synced, 6)
            self.assertEqual(result.datastores_synced, 2)
            self.assertGreater(result.metrics_persisted, 0)
            self.assertEqual(result.metrics_rejected, 0)
            self.assertGreater(result.duration_ms, 0.0)

            # Verify connection status was updated to 'connected'
            updated_conn = await conn_repo.get_by_connection_id("CONN-TEST-INGEST")
            self.assertEqual(updated_conn.status, "connected")
            self.assertIsNotNone(updated_conn.last_sync_at)

    async def test_multi_connection_identity_isolation_and_vm_count_sync(self):
        async with self._test_session_maker() as session:
            conn_repo = ConnectionRepository(session)
            srv_repo = ServerRepository(session)
            vm_repo = VMRepository(session)
            net_repo = NetworkRepository(session)
            service = TelemetryIngestionService(
                connection_repo=conn_repo,
                monitoring_repo=MonitoringRepository(session),
                server_repo=srv_repo,
                vm_repo=vm_repo,
                storage_repo=StorageRepository(session),
                network_repo=net_repo,
                alert_repo=AlertRepository(session),
            )
            now = dt.datetime.now(dt.timezone.utc)
            conn_a = await conn_repo.create(
                InfrastructureConnection(
                    connection_id="CONN-ISO-A",
                    provider_type="mock",
                    name="Mock Cluster A",
                    endpoint="https://mock-a.local",
                    port=443,
                    verify_ssl=True,
                    enabled=True,
                    status="configured",
                    created_at=now,
                    updated_at=now,
                )
            )
            conn_b = await conn_repo.create(
                InfrastructureConnection(
                    connection_id="CONN-ISO-B",
                    provider_type="mock",
                    name="Mock Cluster B",
                    endpoint="https://mock-b.local",
                    port=443,
                    verify_ssl=True,
                    enabled=True,
                    status="configured",
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

            await service.ingest_from_provider(conn_a)
            await service.ingest_from_provider(conn_b)
            await session.commit()

            all_srvs = await srv_repo.list_servers(limit=100)
            hosts_a = [h for h in all_srvs if h.connection_id == conn_a.id]
            hosts_b = [h for h in all_srvs if h.connection_id == conn_b.id]
            self.assertEqual(len(hosts_a), 3)
            self.assertEqual(len(hosts_b), 3)
            self.assertEqual({h.id for h in hosts_a}.intersection({h.id for h in hosts_b}), set())
            self.assertEqual({h.server_id for h in hosts_a}.intersection({h.server_id for h in hosts_b}), set())
            self.assertEqual({h.provider_resource_id for h in hosts_a}, {"host-101", "host-102", "host-103"})
            self.assertEqual({h.provider_resource_id for h in hosts_b}, {"host-101", "host-102", "host-103"})

            # vm_count should match assigned VMs on each host
            total_vm_count_on_hosts_a = sum(h.vm_count for h in hosts_a)
            vms_a = [v for v in await vm_repo.list_vms(limit=100) if v.connection_id == conn_a.id]
            self.assertEqual(len(vms_a), 6)
            self.assertEqual(total_vm_count_on_hosts_a, 6)

            # Network devices should also be synced and scoped per connection
            nets_a = [n for n in await net_repo.list_devices(limit=100) if n.connection_id == conn_a.id]
            self.assertEqual(len(nets_a), 2)

    async def test_evaluate_alerts_rejects_invalid_samples(self):
        async with self._test_session_maker() as session:
            service = TelemetryIngestionService(
                connection_repo=ConnectionRepository(session),
                monitoring_repo=MonitoringRepository(session),
                server_repo=ServerRepository(session),
                vm_repo=VMRepository(session),
                storage_repo=StorageRepository(session),
                alert_repo=AlertRepository(session),
                thresholds={"cpu_utilization": 85.0},
            )
            bad_nan = NormalizedMetricSample(
                source="esxi-bad",
                metric="cpu_utilization",
                value=float("nan"),
                unit="%",
                recorded_at=dt.datetime.now(dt.timezone.utc),
                provider="mock",
                resource_id="host-bad",
                resource_type="host",
            )
            bad_oob = NormalizedMetricSample(
                source="esxi-bad-2",
                metric="cpu_utilization",
                value=150.0,
                unit="%",
                recorded_at=dt.datetime.now(dt.timezone.utc),
                provider="mock",
                resource_id="host-bad-2",
                resource_type="host",
            )
            created, resolved = await service.evaluate_alerts([bad_nan, bad_oob])
            self.assertEqual(created, 0)
            self.assertEqual(resolved, 0)

    async def test_worker_lease_mutual_exclusion(self):
        async with self._test_session_maker() as session:
            lease_repo = WorkerLeaseRepository(session)
            acquired_a = await lease_repo.try_acquire("telemetry_collector", "worker-A", ttl_seconds=60)
            self.assertTrue(acquired_a)
            acquired_b = await lease_repo.try_acquire("telemetry_collector", "worker-B", ttl_seconds=60)
            self.assertFalse(acquired_b)

            # Owner A can renew explicitly while non-owner cannot
            renew_a = await lease_repo.renew("telemetry_collector", "worker-A", ttl_seconds=60)
            self.assertTrue(renew_a)
            renew_b = await lease_repo.renew("telemetry_collector", "worker-B", ttl_seconds=60)
            self.assertFalse(renew_b)

            # Worker-B calling release cannot delete Worker-A's lease
            await lease_repo.release("telemetry_collector", "worker-B")
            self.assertFalse(await lease_repo.try_acquire("telemetry_collector", "worker-B", ttl_seconds=60))

            # After owner release, Owner B can acquire
            await lease_repo.release("telemetry_collector", "worker-A")
            acquired_b_after = await lease_repo.try_acquire("telemetry_collector", "worker-B", ttl_seconds=60)
            self.assertTrue(acquired_b_after)

    async def test_worker_long_running_iteration_renews_lease_and_blocks_competitor(self):
        from app.services.telemetry_service import IngestionCycleResult
        from app.workers.telemetry_worker import TelemetryWorker

        async with self._test_session_maker() as session:
            conn_repo = ConnectionRepository(session)
            now = dt.datetime.now(dt.timezone.utc)
            await conn_repo.create(
                InfrastructureConnection(
                    connection_id="CONN-LONG-01",
                    provider_type="mock",
                    name="Long Poll Cluster",
                    endpoint="https://mock-long.local",
                    port=443,
                    verify_ssl=True,
                    enabled=True,
                    status="configured",
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        worker_a = TelemetryWorker(
            interval=10,
            session_maker=self._test_session_maker,
            lease_ttl_seconds=2,
            heartbeat_interval_seconds=0.1,
        )
        worker_b = TelemetryWorker(
            interval=10,
            session_maker=self._test_session_maker,
            lease_ttl_seconds=2,
            heartbeat_interval_seconds=0.1,
        )

        renewal_count = 0
        orig_renew = WorkerLeaseRepository.renew

        async def counted_renew(repo_self, worker_name, owner_id, *, ttl_seconds=90):
            nonlocal renewal_count
            ok = await orig_renew(repo_self, worker_name, owner_id, ttl_seconds=ttl_seconds)
            if ok:
                renewal_count += 1
            return ok

        competitor_result = {"ran": -1}

        async def slow_ingest(svc_self, connection):
            await asyncio.sleep(0.35)
            competitor_result["ran"] = await worker_b.run_single_iteration()
            await asyncio.sleep(0.15)
            res = IngestionCycleResult(connection.connection_id)
            res.success = True
            return res

        with (
            patch.object(WorkerLeaseRepository, "renew", new=counted_renew),
            patch.object(TelemetryIngestionService, "ingest_from_provider", new=slow_ingest),
        ):
            processed = await worker_a.run_single_iteration()

        self.assertEqual(processed, 1)
        self.assertGreaterEqual(renewal_count, 2)
        # Concurrent Worker B must be blocked (0 processed) while Worker A held & renewed the lease
        self.assertEqual(competitor_result["ran"], 0)
        await worker_a.release_lease()
        # Once released cleanly, Worker B can acquire the lease
        async with self._test_session_maker() as session:
            lease_repo = WorkerLeaseRepository(session)
            self.assertTrue(await lease_repo.try_acquire(worker_a.LEASE_NAME, worker_b.owner_id, ttl_seconds=30))


if __name__ == "__main__":
    unittest.main()

