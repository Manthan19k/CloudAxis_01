"""Short-lived single-use opaque ticket store for authenticated WebSocket handshakes."""
from __future__ import annotations

import asyncio
import datetime as dt
import secrets
from typing import Dict, Optional


class WsTicketPayload:
    def __init__(self, user_id: int, role: str, email: str, expires_at: dt.datetime):
        self.user_id = user_id
        self.role = role
        self.email = email
        self.expires_at = expires_at


class WsTicketService:
    """Issues and consumes single-use short-lived WebSocket authentication tickets."""

    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._tickets: Dict[str, WsTicketPayload] = {}
        self._lock = asyncio.Lock()

    def _prune_expired(self, now: dt.datetime) -> None:
        expired = [k for k, v in self._tickets.items() if v.expires_at <= now]
        for k in expired:
            del self._tickets[k]

    async def issue_ticket(self, *, user_id: int, role: str, email: str) -> str:
        now = dt.datetime.now(dt.timezone.utc)
        token = secrets.token_urlsafe(32)
        payload = WsTicketPayload(
            user_id=user_id,
            role=role,
            email=email,
            expires_at=now + dt.timedelta(seconds=self.ttl_seconds),
        )
        async with self._lock:
            self._prune_expired(now)
            self._tickets[token] = payload
        return token

    async def consume_ticket(self, ticket: str) -> Optional[WsTicketPayload]:
        if not ticket:
            return None
        now = dt.datetime.now(dt.timezone.utc)
        async with self._lock:
            self._prune_expired(now)
            payload = self._tickets.pop(ticket, None)
        if not payload or payload.expires_at <= now:
            return None
        return payload


ws_ticket_service = WsTicketService(ttl_seconds=30)
