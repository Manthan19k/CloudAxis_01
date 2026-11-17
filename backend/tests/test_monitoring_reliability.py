from __future__ import annotations

import datetime as dt
import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tests.test_base import CloudAxisTestCase


class TestMonitoringReliability(CloudAxisTestCase):
    """Integration and reliability tests for monitoring telemetry and metric endpoints."""

    async def test_monitoring_ingestion_role_boundaries(self):
        # 1. Anonymous cannot ingest (401)
        r_anon = await self.client.post("/api/v1/monitoring/", json={
            "source": "SRV-MON-01",
            "metric": "cpu_utilization",
            "value": 45.2,
            "unit": "%",
        })
        self.assertEqual(r_anon.status_code, 401)

        # 2. Viewer cannot ingest (403)
        v_token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        r_viewer = await self.client.post(
            "/api/v1/monitoring/",
            headers=self.auth_headers(v_token),
            json={
                "source": "SRV-MON-01",
                "metric": "cpu_utilization",
                "value": 45.2,
                "unit": "%",
            },
        )
        self.assertEqual(r_viewer.status_code, 403)

        # 3. Engineer can ingest (201)
        e_token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        sample_time = dt.datetime.now(dt.timezone.utc).isoformat()
        r_eng = await self.client.post(
            "/api/v1/monitoring/",
            headers=self.auth_headers(e_token),
            json={
                "source": "SRV-MON-01",
                "metric": "cpu_utilization",
                "value": 52.8,
                "unit": "%",
                "recordedAt": sample_time,
            },
        )
        self.assertEqual(r_eng.status_code, 201)
        data = r_eng.json()
        self.assertEqual(data["source"], "SRV-MON-01")
        self.assertEqual(data["metric"], "cpu_utilization")
        self.assertAlmostEqual(data["value"], 52.8)

    async def test_monitoring_retrieval_and_filtering(self):
        token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        headers = self.auth_headers(token)

        # Ingest samples for two different devices
        device_a = "SRV-DEV-A"
        device_b = "SRV-DEV-B"

        for val in [30.0, 45.0, 60.0]:
            r = await self.client.post(
                "/api/v1/monitoring/",
                headers=headers,
                json={
                    "source": device_a,
                    "metric": "cpu_utilization",
                    "value": val,
                    "unit": "%",
                    "recordedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
                },
            )
            self.assertEqual(r.status_code, 201)

        r_b = await self.client.post(
            "/api/v1/monitoring/",
            headers=headers,
            json={
                "source": device_b,
                "metric": "memory_utilization",
                "value": 75.5,
                "unit": "%",
                "recordedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
            },
        )
        self.assertEqual(r_b.status_code, 201)

        # 1. Fetch metrics for device A
        r_get_a = await self.client.get(f"/api/v1/monitoring/device/{device_a}", headers=headers)
        self.assertEqual(r_get_a.status_code, 200)
        items_a = r_get_a.json()
        self.assertGreaterEqual(len(items_a), 3)
        for item in items_a:
            self.assertEqual(item["source"], device_a)

        # 2. Fetch metrics for device B
        r_get_b = await self.client.get(f"/api/v1/monitoring/device/{device_b}", headers=headers)
        self.assertEqual(r_get_b.status_code, 200)
        items_b = r_get_b.json()
        self.assertGreaterEqual(len(items_b), 1)
        self.assertEqual(items_b[0]["source"], device_b)

        # 3. Query nonexistent device returns empty list, not error
        r_nonexistent = await self.client.get("/api/v1/monitoring/device/NONEXISTENT-DEVICE-999", headers=headers)
        self.assertEqual(r_nonexistent.status_code, 200)
        self.assertEqual(r_nonexistent.json(), [])

        # 4. Fetch recent metrics
        r_recent = await self.client.get("/api/v1/monitoring/recent?hours=24", headers=headers)
        self.assertEqual(r_recent.status_code, 200)
        recent_items = r_recent.json()
        self.assertGreaterEqual(len(recent_items), 4)

    async def test_empty_and_zero_boundary_safety(self):
        # Verify dashboard summary remains valid and stable
        token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        headers = self.auth_headers(token)

        r_summary = await self.client.get("/api/v1/dashboard/summary", headers=headers)
        self.assertEqual(r_summary.status_code, 200)
        summary = r_summary.json()
        self.assertIn("healthScore", summary)
        self.assertIn("storageUtilizationPct", summary)
        self.assertGreaterEqual(summary["storageUtilizationPct"], 0.0)
        self.assertLessEqual(summary["storageUtilizationPct"], 100.0)


if __name__ == "__main__":
    unittest.main()

