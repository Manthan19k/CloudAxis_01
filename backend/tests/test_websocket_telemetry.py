"""Tests for WebSocket ticket auth, event filtering, backpressure, and relay."""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import sys
import unittest
from unittest.mock import MagicMock

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from fastapi.testclient import TestClient

from app.api.ws import get_ws_session_maker
from app.core.events import TelemetryEventManager, WS_CLIENT_QUEUE_MAXSIZE, telemetry_events
from app.main import app
from app.services.ws_ticket_service import WsTicketService
from tests.test_base import CloudAxisTestCase


class TestWsTicketAndEventManager(unittest.IsolatedAsyncioTestCase):
    async def test_single_use_and_expiry_tickets(self):
        svc = WsTicketService(ttl_seconds=30)
        ticket = await svc.issue_ticket(user_id=7, role="engineer", email="eng@cloudaxis.com")
        self.assertTrue(len(ticket) >= 20)

        first = await svc.consume_ticket(ticket)
        self.assertIsNotNone(first)
        self.assertEqual(first.user_id, 7)
        self.assertEqual(first.role, "engineer")

        # Single-use: second attempt must fail
        second = await svc.consume_ticket(ticket)
        self.assertIsNone(second)

        # Expired ticket must be rejected
        t2 = await svc.issue_ticket(user_id=8, role="viewer", email="v@cloudaxis.com")
        svc._tickets[t2].expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
        self.assertIsNone(await svc.consume_ticket(t2))

    async def test_event_manager_source_filtering_and_bounded_backpressure(self):
        mgr = TelemetryEventManager()
        sim_ws = MagicMock()
        live_ws = MagicMock()
        c_sim = await mgr.register(sim_ws, source_mode="simulation", user_id=1, role="admin")
        c_live = await mgr.register(live_ws, source_mode="live", user_id=2, role="viewer")

        mgr.publish_nowait({"type": "telemetry.updated", "provider": "mock", "metricsPersisted": 5})
        self.assertEqual(c_sim.queue.qsize(), 1)
        self.assertEqual(c_live.queue.qsize(), 0)

        mgr.publish_nowait({"type": "telemetry.updated", "provider": "vmware", "metricsPersisted": 3})
        self.assertEqual(c_sim.queue.qsize(), 1)
        self.assertEqual(c_live.queue.qsize(), 1)

        # Exceed queue capacity -> oldest frame dropped, queue remains bounded at maxsize
        for i in range(WS_CLIENT_QUEUE_MAXSIZE + 15):
            mgr.publish_nowait({"type": "telemetry.updated", "provider": "mock", "seq": i})
        self.assertEqual(c_sim.queue.qsize(), WS_CLIENT_QUEUE_MAXSIZE)
        oldest_remaining = c_sim.queue.get_nowait()
        self.assertGreater(oldest_remaining["seq"], 0)

        await mgr.unregister(c_sim)
        await mgr.unregister(c_live)
        self.assertEqual(mgr.active_client_count, 0)


class TestWsTicketApiEndpoint(CloudAxisTestCase):
    async def test_ws_ticket_requires_auth_and_issues_ticket(self):
        unauth = await self.client.post("/api/v1/auth/ws-ticket")
        self.assertEqual(unauth.status_code, 401)

        token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        res = await self.client.post("/api/v1/auth/ws-ticket", headers=self.auth_headers(token))
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("ticket", body)
        self.assertEqual(body["expiresIn"], 30)

    async def test_websocket_end_to_end_handshake_streaming_and_replay_rejection(self):
        token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        ticket_res = await self.client.post("/api/v1/auth/ws-ticket", headers=self.auth_headers(token))
        self.assertEqual(ticket_res.status_code, 200)
        ticket = ticket_res.json()["ticket"]

        app.dependency_overrides[get_ws_session_maker] = lambda: self._test_session_maker
        try:
            def _run_sync_ws() -> None:
                sync_client = TestClient(app)
                with sync_client.websocket_connect(f"/api/v1/ws/telemetry?ticket={ticket}&sourceMode=simulation") as ws:
                    hello = ws.receive_json()
                    self.assertEqual(hello["type"], "connected")
                    self.assertEqual(hello["sourceMode"], "simulation")
                    self.assertEqual(hello["role"], "viewer")

                    ws.send_json({"type": "ping"})
                    pong = ws.receive_json()
                    self.assertEqual(pong["type"], "pong")

                    # Streamed event matching simulation passes through; live-only filtered out
                    telemetry_events.publish_nowait({"type": "telemetry.updated", "provider": "vmware", "metricsPersisted": 2})
                    telemetry_events.publish_nowait({"type": "telemetry.updated", "provider": "mock", "metricsPersisted": 5})
                    pushed = ws.receive_json()
                    self.assertEqual(pushed["type"], "telemetry.updated")
                    self.assertEqual(pushed["provider"], "mock")
                    self.assertEqual(pushed["metricsPersisted"], 5)

                    ws.send_json({"type": "subscribe", "sourceMode": "live"})
                    sub_ack = ws.receive_json()
                    self.assertEqual(sub_ack["type"], "subscribed")
                    self.assertEqual(sub_ack["sourceMode"], "live")

                # Reusing the single-use ticket must be rejected (close 1008)
                with self.assertRaises(Exception):
                    with sync_client.websocket_connect(f"/api/v1/ws/telemetry?ticket={ticket}"):
                        pass

            await asyncio.to_thread(_run_sync_ws)
        finally:
            app.dependency_overrides.pop(get_ws_session_maker, None)


if __name__ == "__main__":
    unittest.main()
