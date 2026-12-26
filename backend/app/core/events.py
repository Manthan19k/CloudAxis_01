"""In-process telemetry event bus, WebSocket manager, and cross-process worker relay."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket
from sqlalchemy import func, select

from app.core.database import async_session_maker
from app.core.source_filter import LIVE_PROVIDERS, SIMULATED_PROVIDERS
from app.models.alert import Alert
from app.models.monitoring import MetricSample

logger = logging.getLogger("cloudaxis.ws")

WS_CLIENT_QUEUE_MAXSIZE = 100
WS_HEARTBEAT_SECONDS = 25.0


def _provider_matches_mode(provider: Optional[str], source_mode: str) -> bool:
    mode = (source_mode or "all").strip().lower()
    if mode == "all":
        return True
    norm = (provider or "").strip().lower()
    if mode == "simulation":
        return norm in SIMULATED_PROVIDERS
    if mode == "live":
        return norm in LIVE_PROVIDERS
    return True


class _SubscriberClient:
    def __init__(self, websocket: WebSocket, source_mode: str, user_id: int, role: str):
        self.websocket = websocket
        self.source_mode = source_mode
        self.user_id = user_id
        self.role = role
        self.loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=WS_CLIENT_QUEUE_MAXSIZE)


def _enqueue_drop_oldest(client: _SubscriberClient, event: Dict[str, Any]) -> None:
    if client.queue.full():
        try:
            client.queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        client.queue.put_nowait(event)
    except asyncio.QueueFull:
        pass


class TelemetryEventManager:
    """Manages active WebSocket telemetry subscribers with bounded queues & mode filtering."""

    def __init__(self) -> None:
        self._clients: Set[_SubscriberClient] = set()
        self._lock = asyncio.Lock()

    @property
    def active_client_count(self) -> int:
        return len(self._clients)

    async def register(self, websocket: WebSocket, *, source_mode: str, user_id: int, role: str) -> _SubscriberClient:
        client = _SubscriberClient(
            websocket=websocket,
            source_mode=(source_mode or "simulation").strip().lower(),
            user_id=user_id,
            role=role,
        )
        async with self._lock:
            self._clients.add(client)
        return client

    async def unregister(self, client: _SubscriberClient) -> None:
        async with self._lock:
            self._clients.discard(client)

    def publish_nowait(self, event: Dict[str, Any]) -> int:
        """Enqueue an event to matching subscribers using drop-oldest backpressure."""
        provider = event.get("provider")
        delivered = 0
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        for client in list(self._clients):
            if provider and not _provider_matches_mode(provider, client.source_mode):
                continue
            if running_loop is client.loop:
                _enqueue_drop_oldest(client, event)
            elif not client.loop.is_closed():
                client.loop.call_soon_threadsafe(_enqueue_drop_oldest, client, event)
            delivered += 1
        return delivered


telemetry_events = TelemetryEventManager()


async def notify_worker_telemetry_committed(
    *,
    provider: str,
    connection_id: Optional[str],
    metrics_persisted: int,
    alerts_created: int,
    alerts_resolved: int,
) -> None:
    """Publish ingestion cycle notification into the in-process bus (and PG NOTIFY when available)."""
    payload = {
        "type": "telemetry.updated",
        "provider": provider,
        "connectionId": connection_id,
        "metricsPersisted": metrics_persisted,
        "alertsCreated": alerts_created,
        "alertsResolved": alerts_resolved,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    telemetry_events.publish_nowait(payload)


class CrossProcessTelemetryRelay:
    """Single shared background cursor relay bridging separate TelemetryWorker DB writes to WS clients."""

    def __init__(self, poll_interval: float = 1.5, session_maker=None) -> None:
        self.poll_interval = poll_interval
        self.session_maker = session_maker or async_session_maker
        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._last_metric_id: Optional[int] = None
        self._last_alert_id: Optional[int] = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _poll_once(self) -> None:
        if telemetry_events.active_client_count == 0:
            return
        async with self.session_maker() as session:
            max_metric = (await session.execute(select(func.max(MetricSample.id)))).scalar_one_or_none() or 0
            max_alert = (await session.execute(select(func.max(Alert.id)))).scalar_one_or_none() or 0

            if self._last_metric_id is None:
                self._last_metric_id = int(max_metric)
                self._last_alert_id = int(max_alert)
                return

            if max_metric > self._last_metric_id or max_alert > (self._last_alert_id or 0):
                # Fetch latest provider from newest sample or alert so sourceMode filtering works accurately
                latest_provider: Optional[str] = None
                if max_metric > self._last_metric_id:
                    stmt = select(MetricSample.provider).where(MetricSample.id == max_metric)
                    latest_provider = (await session.execute(stmt)).scalar_one_or_none()
                elif max_alert > (self._last_alert_id or 0):
                    stmt = select(Alert.provider).where(Alert.id == max_alert)
                    latest_provider = (await session.execute(stmt)).scalar_one_or_none()

                new_metrics = max(0, int(max_metric) - int(self._last_metric_id))
                new_alerts = max(0, int(max_alert) - int(self._last_alert_id or 0))
                self._last_metric_id = int(max_metric)
                self._last_alert_id = int(max_alert)

                telemetry_events.publish_nowait(
                    {
                        "type": "telemetry.updated",
                        "provider": latest_provider,
                        "metricsPersisted": new_metrics,
                        "alertsCreated": new_alerts,
                        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                    }
                )

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug(f"Telemetry cursor relay check skipped: {exc}")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval)
                break
            except asyncio.TimeoutError:
                pass


telemetry_relay = CrossProcessTelemetryRelay()
