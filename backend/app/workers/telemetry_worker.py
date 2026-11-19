"""Independent background worker for continuous infrastructure telemetry ingestion."""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
import time

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.database import async_session_maker
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.vm import VMRepository
from app.services.telemetry_service import TelemetryIngestionService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [cloudaxis.worker] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cloudaxis.worker")


class TelemetryWorker:
    def __init__(self, interval: int = 60):
        self.interval = interval
        self.running = False
        self._stop_event = asyncio.Event()

    def stop(self):
        logger.info("Stopping telemetry worker gracefully...")
        self.running = False
        self._stop_event.set()

    async def run_single_iteration(self) -> int:
        """Run one pass over all active infrastructure connections."""
        async with async_session_maker() as session:
            conn_repo = ConnectionRepository(session)
            mon_repo = MonitoringRepository(session)
            srv_repo = ServerRepository(session)
            vm_repo = VMRepository(session)
            strg_repo = StorageRepository(session)
            alt_repo = AlertRepository(session)

            service = TelemetryIngestionService(
                connection_repo=conn_repo,
                monitoring_repo=mon_repo,
                server_repo=srv_repo,
                vm_repo=vm_repo,
                storage_repo=strg_repo,
                alert_repo=alt_repo,
            )

            connections = await conn_repo.list_enabled()
            if not connections:
                logger.debug("No enabled infrastructure connections configured.")
                return 0

            logger.info(f"Processing telemetry collection across {len(connections)} enabled connection(s)...")
            processed = 0

            for conn in connections:
                try:
                    result = await service.ingest_from_provider(conn)
                    await session.commit()
                    if result.success:
                        logger.info(
                            f"[{conn.connection_id}] Synced: {result.hosts_synced} hosts, "
                            f"{result.vms_synced} VMs, {result.datastores_synced} datastores. "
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

            return processed

    async def start(self):
        self.running = True
        logger.info(f"CloudAxis Telemetry Worker started (interval={self.interval}s, PID={os.getpid()})")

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

        logger.info("CloudAxis Telemetry Worker stopped cleanly.")


def main():
    parser = argparse.ArgumentParser(description="CloudAxis Infrastructure Telemetry Ingestion Worker")
    parser.add_argument("--interval", type=int, default=60, help="Polling interval in seconds (default: 60)")
    parser.add_argument("--once", action="store_true", help="Run a single ingestion cycle and exit")
    args = parser.parse_args()

    worker = TelemetryWorker(interval=args.interval)

    # Register OS signal handlers for graceful shutdown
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
        loop.run_until_complete(worker.run_single_iteration())
        logger.info("One-off telemetry collection completed.")
    else:
        try:
            loop.run_until_complete(worker.start())
        finally:
            loop.close()


if __name__ == "__main__":
    main()

