"""Independent background worker for continuous infrastructure telemetry ingestion."""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import socket
import sys
import time
import uuid

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.vm import VMRepository
from app.repositories.worker_lease import WorkerLeaseRepository
from app.services.setting_service import SettingsRepository, SettingsService
from app.services.telemetry_service import TelemetryIngestionService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [cloudaxis.worker] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cloudaxis.worker")


class TelemetryWorker:
    LEASE_NAME = "cloudaxis_telemetry_worker"

    def __init__(
        self,
        interval: int | None = None,
        session_maker=None,
        *,
        lease_ttl_seconds: int | None = None,
        heartbeat_interval_seconds: float | None = None,
    ):
        settings = get_settings()
        self.interval = interval if interval is not None else settings.simulation_interval_seconds
        self.session_maker = session_maker or async_session_maker
        self.lease_ttl_seconds = lease_ttl_seconds if lease_ttl_seconds is not None else max(30, self.interval * 2)
        self.heartbeat_interval_seconds = (
            heartbeat_interval_seconds
            if heartbeat_interval_seconds is not None
            else max(5.0, self.lease_ttl_seconds / 3.0)
        )
        self.running = False
        self._stop_event = asyncio.Event()
        self.owner_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

    def stop(self):
        logger.info("Stopping telemetry worker gracefully...")
        self.running = False
        self._stop_event.set()

    async def release_lease(self) -> None:
        try:
            async with self.session_maker() as session:
                lease_repo = WorkerLeaseRepository(session)
                await lease_repo.release(self.LEASE_NAME, self.owner_id)
                await session.commit()
        except Exception as e:
            logger.debug(f"Failed to release worker lease cleanly: {e}")

    async def _heartbeat_loop(
        self,
        lease_ttl: int,
        stop_event: asyncio.Event,
        lease_lost_event: asyncio.Event,
    ) -> None:
        """Periodically renew worker lease in an independent session during long iterations."""
        interval = max(0.05, float(self.heartbeat_interval_seconds))
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
                break
            except asyncio.TimeoutError:
                pass
            try:
                async with self.session_maker() as hb_session:
                    hb_repo = WorkerLeaseRepository(hb_session)
                    renewed = await hb_repo.renew(
                        self.LEASE_NAME, self.owner_id, ttl_seconds=lease_ttl
                    )
                    await hb_session.commit()
                    if not renewed:
                        logger.warning("Telemetry worker lease was lost or expired before renewal.")
                        lease_lost_event.set()
                        break
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"Lease heartbeat error (will retry unless stopped): {e}")

    async def run_single_iteration(self) -> int:
        """Run one guarded pass over all active enabled infrastructure connections."""
        settings = get_settings()
        lease_ttl = max(1, int(self.lease_ttl_seconds))
        async with self.session_maker() as session:
            lease_repo = WorkerLeaseRepository(session)
            acquired = await lease_repo.try_acquire(
                self.LEASE_NAME, self.owner_id, ttl_seconds=lease_ttl
            )
            await session.commit()
            if not acquired:
                logger.warning(
                    "Another active telemetry worker holds the lease; skipping overlapping iteration."
                )
                return 0

            stop_hb = asyncio.Event()
            lease_lost = asyncio.Event()
            hb_task = asyncio.create_task(
                self._heartbeat_loop(lease_ttl, stop_hb, lease_lost)
            )

            try:
                conn_repo = ConnectionRepository(session)
                mon_repo = MonitoringRepository(session)
                srv_repo = ServerRepository(session)
                vm_repo = VMRepository(session)
                strg_repo = StorageRepository(session)
                net_repo = NetworkRepository(session)
                alt_repo = AlertRepository(session)
                settings_repo = SettingsRepository(session)

                thresholds = settings.alert_thresholds
                retention_days = settings.telemetry_retention_days
                sim_enabled = settings.simulation_enabled
                try:
                    overrides = await SettingsService(settings_repo).get_runtime_overrides()
                    thresholds = overrides["thresholds"]  # type: ignore[assignment]
                    retention_days = int(overrides["retention_days"])  # type: ignore[arg-type]
                    sim_enabled = bool(overrides["simulation_enabled"])
                except Exception:
                    pass

                service = TelemetryIngestionService(
                    connection_repo=conn_repo,
                    monitoring_repo=mon_repo,
                    server_repo=srv_repo,
                    vm_repo=vm_repo,
                    storage_repo=strg_repo,
                    alert_repo=alt_repo,
                    network_repo=net_repo,
                    thresholds=thresholds,
                    settings_repo=settings_repo,
                )

                connections = await conn_repo.list_enabled()
                if not connections:
                    logger.debug("No enabled infrastructure connections configured.")
                    pruned = await mon_repo.prune_older_than(retention_days)
                    if pruned > 0:
                        logger.info(
                            f"Pruned {pruned} expired metric sample(s) older than {retention_days} days."
                        )
                    await session.commit()
                    return 0

                logger.info(f"Processing telemetry collection across {len(connections)} enabled connection(s)...")
                processed = 0

                for conn in connections:
                    if lease_lost.is_set():
                        logger.error("Aborting remaining connections because worker lease was lost.")
                        break
                    if conn.provider_type == "mock" and not sim_enabled:
                        logger.debug(f"[{conn.connection_id}] Skipping mock connection because simulation_enabled=false.")
                        continue

                    try:
                        result = await service.ingest_from_provider(conn)
                        await session.commit()
                        if result.success:
                            logger.info(
                                f"[{conn.connection_id}] Synced: {result.hosts_synced} hosts, "
                                f"{result.vms_synced} VMs, {result.datastores_synced} datastores, "
                                f"{result.network_synced} network. "
                                f"Collected: {result.metrics_collected} metrics ({result.metrics_persisted} persisted, "
                                f"{result.metrics_rejected} rejected). "
                                f"Alerts: +{result.alerts_created}/-{result.alerts_resolved}. "
                                f"Duration: {result.duration_ms:.1f}ms."
                            )
                        else:
                            logger.warning(
                                f"[{conn.connection_id}] Ingestion failed: {result.error_message} "
                                f"({result.duration_ms:.1f}ms)"
                            )
                        processed += 1
                    except Exception as e:
                        await session.rollback()
                        logger.error(f"[{conn.connection_id}] Unexpected error during ingestion: {e}", exc_info=True)

                # Prune expired telemetry samples safely (never touches inventory/users)
                if not lease_lost.is_set():
                    try:
                        pruned = await mon_repo.prune_older_than(retention_days)
                        if pruned > 0:
                            logger.info(
                                f"Pruned {pruned} expired metric sample(s) older than {retention_days} days."
                            )
                        await session.commit()
                    except Exception as e:
                        await session.rollback()
                        logger.warning(f"Telemetry retention pruning skipped due to error: {e}")

                return processed
            finally:
                stop_hb.set()
                hb_task.cancel()
                await asyncio.gather(hb_task, return_exceptions=True)

    async def start(self):
        self.running = True
        logger.info(f"CloudAxis Telemetry Worker started (interval={self.interval}s, PID={os.getpid()})")

        try:
            while self.running:
                start_ts = time.time()
                try:
                    await self.run_single_iteration()
                except Exception as e:
                    logger.error(f"Error in telemetry iteration: {e}", exc_info=True)

                elapsed = time.time() - start_ts
                sleep_duration = max(1.0, self.interval - elapsed)

                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=sleep_duration)
                    break
                except asyncio.TimeoutError:
                    pass
        finally:
            await self.release_lease()
            logger.info("CloudAxis Telemetry Worker stopped cleanly.")


def main():
    settings = get_settings()
    parser = argparse.ArgumentParser(description="CloudAxis Infrastructure Telemetry Ingestion Worker")
    parser.add_argument(
        "--interval",
        type=int,
        default=settings.simulation_interval_seconds,
        help="Polling interval in seconds",
    )
    parser.add_argument("--once", action="store_true", help="Run a single ingestion cycle and exit")
    args = parser.parse_args()

    worker = TelemetryWorker(interval=args.interval)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def handle_signal(*_):
        worker.stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, handle_signal)
        except (ValueError, AttributeError):
            pass

    if args.once:
        logger.info("Executing single one-off telemetry collection iteration...")
        try:
            loop.run_until_complete(worker.run_single_iteration())
        finally:
            loop.run_until_complete(worker.release_lease())
            loop.close()
        logger.info("One-off telemetry collection completed.")
    else:
        try:
            loop.run_until_complete(worker.start())
        finally:
            loop.close()


if __name__ == "__main__":
    main()
