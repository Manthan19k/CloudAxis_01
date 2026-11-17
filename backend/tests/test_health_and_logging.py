from __future__ import annotations

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.core.logging import sanitize_dict, sanitize_request_id, sanitize_value
from tests.test_base import CloudAxisTestCase


class TestHealthAndLogging(CloudAxisTestCase):
    """Tests for health check probes and structured logging sanitization."""

    async def test_health_liveness_endpoints(self):
        # 1. API v1 health endpoint
        r_v1 = await self.client.get("/api/v1/health")
        self.assertEqual(r_v1.status_code, 200)
        data_v1 = r_v1.json()
        self.assertEqual(data_v1["status"], "ok")
        self.assertIn("app", data_v1)
        self.assertIn("version", data_v1)
        self.assertIn("environment", data_v1)

        # 2. Root health probe endpoint
        r_root = await self.client.get("/health")
        self.assertEqual(r_root.status_code, 200)
        self.assertEqual(r_root.json()["status"], "ok")

    async def test_health_db_readiness_probe(self):
        # 1. API v1 DB probe
        r_db = await self.client.get("/api/v1/health/db")
        self.assertEqual(r_db.status_code, 200)
        data_db = r_db.json()
        self.assertEqual(data_db["status"], "ok")
        self.assertEqual(data_db["database"], "connected")
        self.assertGreaterEqual(data_db["latency_ms"], 0.0)
        self.assertEqual(data_db["dialect"], "sqlite")

        # 2. Root DB probe
        r_db_root = await self.client.get("/health/db")
        self.assertEqual(r_db_root.status_code, 200)
        self.assertEqual(r_db_root.json()["database"], "connected")

    async def test_request_id_header_attached(self):
        # 1. Automatic generation when header is absent
        r = await self.client.get("/api/v1/health")
        self.assertEqual(r.status_code, 200)
        self.assertIn("x-request-id", r.headers)
        self.assertGreater(len(r.headers["x-request-id"]), 8)

        # 2. Valid client-supplied request ID is preserved
        custom_id = "trace-client-abc-12345"
        r_custom = await self.client.get("/api/v1/health", headers={"X-Request-ID": custom_id})
        self.assertEqual(r_custom.status_code, 200)
        self.assertEqual(r_custom.headers.get("x-request-id"), custom_id)

        # 3. Malformed / injection / oversized client ID is rejected and replaced with UUID
        malformed_id = "bad\r\nHeader-Injection: evil"
        r_malformed = await self.client.get("/api/v1/health", headers={"X-Request-ID": malformed_id})
        self.assertEqual(r_malformed.status_code, 200)
        self.assertNotEqual(r_malformed.headers.get("x-request-id"), malformed_id)
        self.assertNotIn("\r", r_malformed.headers.get("x-request-id", ""))

        oversized_id = "a" * 128
        r_oversized = await self.client.get("/api/v1/health", headers={"X-Request-ID": oversized_id})
        self.assertEqual(r_oversized.status_code, 200)
        self.assertNotEqual(r_oversized.headers.get("x-request-id"), oversized_id)
        self.assertLessEqual(len(r_oversized.headers.get("x-request-id", "")), 64)

    def test_request_id_sanitization_rules(self):
        # Valid alphanumeric with - and _
        self.assertEqual(sanitize_request_id("valid-request-id_123"), "valid-request-id_123")
        self.assertEqual(sanitize_request_id("ABC-def-99"), "ABC-def-99")

        # None, empty, whitespace
        self.assertNotEqual(sanitize_request_id(None), "")
        self.assertGreater(len(sanitize_request_id(None)), 20)
        self.assertNotEqual(sanitize_request_id(""), "")
        self.assertNotEqual(sanitize_request_id("   "), "   ")

        # Oversized (> 64 chars)
        oversized = "x" * 65
        result_oversized = sanitize_request_id(oversized)
        self.assertNotEqual(result_oversized, oversized)
        self.assertLessEqual(len(result_oversized), 64)

        # Characters outside [A-Za-z0-9_-] (spaces, punctuation, control chars)
        self.assertNotEqual(sanitize_request_id("id with spaces"), "id with spaces")
        self.assertNotEqual(sanitize_request_id("id<script>"), "id<script>")
        self.assertNotEqual(sanitize_request_id("id\r\ninjection"), "id\r\ninjection")
        self.assertNotEqual(sanitize_request_id("id;drop table"), "id;drop table")

    def test_logging_credential_sanitization(self):
        # Passwords and secrets
        self.assertEqual(sanitize_value("password", "Secret123!"), "[REDACTED]")
        self.assertEqual(sanitize_value("current_password", "MyPass"), "[REDACTED]")
        self.assertEqual(sanitize_value("secret_key", "supersecretkey"), "[REDACTED]")
        self.assertEqual(sanitize_value("token", "jwt.token.here"), "[REDACTED]")
        self.assertEqual(sanitize_value("refresh_token", "refresh.jwt.here"), "[REDACTED]")

        # Auth Bearer header in strings
        raw_header = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.xyz.abc"
        sanitized = sanitize_value("auth_string", raw_header)
        self.assertEqual(sanitized, "Bearer [REDACTED]")

        # Nested dictionary sanitization
        nested = {
            "name": "Admin User",
            "email": "admin@cloudaxis.com",
            "password": "ClearTextPassword!",
            "meta": {
                "access_token": "token123",
                "role": "admin",
            },
        }
        clean = sanitize_dict(nested)
        self.assertEqual(clean["name"], "Admin User")
        self.assertEqual(clean["email"], "admin@cloudaxis.com")
        self.assertEqual(clean["password"], "[REDACTED]")
        self.assertEqual(clean["meta"]["access_token"], "[REDACTED]")
        self.assertEqual(clean["meta"]["role"], "admin")


if __name__ == "__main__":
    unittest.main()

