"""Authenticated WebSocket telemetry streaming endpoint."""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status

from app.core.database import async_session_maker
from app.core.events import WS_HEARTBEAT_SECONDS, telemetry_events
from app.core.source_filter import normalize_source_mode
from app.repositories.user import UserRepository
from app.services.ws_ticket_service import ws_ticket_service

logger = logging.getLogger("cloudaxis.ws")
router = APIRouter(tags=["websocket"])


def get_ws_session_maker():
    """Return session maker used for short-lived WebSocket handshake user verification."""
    return async_session_maker


@router.websocket("/ws/telemetry")
async def telemetry_websocket(
    websocket: WebSocket,
    ticket: str = Query(default=""),
    source_mode: str = Query(default="simulation", alias="sourceMode"),
    session_maker=Depends(get_ws_session_maker),
):
    """Stream real-time telemetry updates authenticated via single-use opaque ticket."""
    payload = await ws_ticket_service.consume_ticket(ticket)
    if not payload:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired WebSocket ticket")
        return

    # Verify user remains active in database (short-lived session closed immediately before accept)
    async with session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get(payload.user_id)
        if not user or not user.is_active:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Account inactive or missing")
            return
        live_role = user.role.name if user.role else payload.role

    await websocket.accept()
    norm_mode = normalize_source_mode(source_mode)
    client = await telemetry_events.register(
        websocket,
        source_mode=norm_mode,
        user_id=payload.user_id,
        role=live_role,
    )

    await websocket.send_json(
        {
            "type": "connected",
            "sourceMode": client.source_mode,
            "role": client.role,
        }
    )

    async def _sender_loop() -> None:
        while True:
            try:
                event = await asyncio.wait_for(client.queue.get(), timeout=WS_HEARTBEAT_SECONDS)
                await websocket.send_json(event)
            except asyncio.TimeoutError:
                try:
                    await websocket.send_json({"type": "heartbeat"})
                except WebSocketDisconnect:
                    return
            except WebSocketDisconnect:
                return

    async def _receiver_loop() -> None:
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue
                msg_type = msg.get("type")
                if msg_type == "subscribe":
                    client.source_mode = normalize_source_mode(msg.get("sourceMode"))
                    await websocket.send_json(
                        {"type": "subscribed", "sourceMode": client.source_mode}
                    )
                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            return

    sender_task = asyncio.create_task(_sender_loop())
    receiver_task = asyncio.create_task(_receiver_loop())
    try:
        done, pending = await asyncio.wait(
            {sender_task, receiver_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                logger.debug(f"WebSocket stream closed: {exc}")
    except WebSocketDisconnect:
        pass
    finally:
        await telemetry_events.unregister(client)
