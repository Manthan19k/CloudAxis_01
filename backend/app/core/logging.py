"""Structured logging and security sanitization for CloudAxis.

Provides request lifecycle logging with timing, request ID correlation,
and strict sanitization of passwords, tokens, and credentials.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from typing import Any, Callable, Dict, Set

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

SENSITIVE_KEYS: Set[str] = {
    "password",
    "password_hash",
    "hashed_password",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "secret_key",
    "authorization",
    "cookie",
    "session",
    "api_key",
}

AUTH_BEARER_PATTERN = re.compile(r"Bearer\s+([A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def sanitize_request_id(client_id: str | None) -> str:
    """Validate and sanitize a client-provided X-Request-ID.

    Permits alphanumeric characters, hyphens, and underscores up to 64 chars.
    Rejects control characters, newlines, CRLF injection attempts, and oversized strings,
    falling back to a newly generated UUID4.
    """
    if client_id and isinstance(client_id, str):
        candidate = client_id.strip()
        if REQUEST_ID_PATTERN.fullmatch(candidate):
            return candidate
    return str(uuid.uuid4())


def sanitize_value(key: str, value: Any) -> Any:
    """Sanitize potentially sensitive field values."""
    if not isinstance(key, str):
        return value

    key_lower = key.strip().lower()
    if key_lower in SENSITIVE_KEYS or any(s in key_lower for s in ("password", "secret", "token")):
        return "[REDACTED]"

    if isinstance(value, str):
        if AUTH_BEARER_PATTERN.search(value):
            return AUTH_BEARER_PATTERN.sub("Bearer [REDACTED]", value)
        return value

    if isinstance(value, dict):
        return {k: sanitize_value(k, v) for k, v in value.items()}

    if isinstance(value, list):
        return [sanitize_value(key, item) for item in value]

    return value


def sanitize_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively sanitize a dictionary."""
    return {k: sanitize_value(k, v) for k, v in data.items()}


class StructuredJsonFormatter(logging.Formatter):
    """Custom logging formatter that outputs structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include custom context attributes if present
        for attr in ("request_id", "method", "path", "status_code", "duration_ms", "client_ip"):
            val = getattr(record, attr, None)
            if val is not None:
                log_entry[attr] = val

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure structured logging for the application."""
    root_logger = logging.getLogger("cloudaxis")
    root_logger.setLevel(level)

    if not root_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        root_logger.addHandler(handler)

    return root_logger


logger = setup_logging()


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware that assigns request IDs, logs request latencies, and adds tracing headers."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Any]) -> Response:
        # Extract, sanitize, or generate request ID
        raw_header = request.headers.get("X-Request-ID")
        request_id = sanitize_request_id(raw_header)
        request.state.request_id = request_id

        client_ip = request.client.host if request.client else "unknown"
        method = request.method
        path = request.url.path

        t0 = time.perf_counter()

        try:
            response: Response = await call_next(request)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            # Mask health checks to avoid noise
            if not path.startswith("/api/v1/health") and not path == "/health":
                logger.info(
                    f"{method} {path} -> {response.status_code} ({duration_ms}ms) [req:{request_id[:8]}]",
                    extra={
                        "request_id": request_id,
                        "method": method,
                        "path": path,
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                        "client_ip": client_ip,
                    },
                )

            response.headers["X-Request-ID"] = request_id
            return response

        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.error(
                f"{method} {path} -> EXCEPTION: {exc} ({duration_ms}ms) [req:{request_id[:8]}]",
                exc_info=True,
                extra={
                    "request_id": request_id,
                    "method": method,
                    "path": path,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                },
            )
            raise

