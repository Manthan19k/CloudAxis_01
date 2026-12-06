"""Automated integration tests for Infrastructure Connections and Telemetry APIs."""
import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from tests.test_base import CloudAxisTestCase


class TestConnectionsApi(CloudAxisTestCase):
    async def test_viewer_rbac_restrictions(self):
        token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        headers = self.auth_headers(token)

        # Viewer CAN list connections
        res_list = await self.client.get("/api/v1/connections/", headers=headers)
        self.assertEqual(res_list.status_code, 200)

        # Viewer CANNOT create connection (403 Forbidden)
        payload = {
            "name": "Unauthorized Cluster",
            "providerType": "mock",
            "endpoint": "https://vcenter.forbidden.local",
        }
        res_create = await self.client.post("/api/v1/connections/", json=payload, headers=headers)
        self.assertEqual(res_create.status_code, 403)

        # Viewer CANNOT test connection (403 Forbidden)
        res_test = await self.client.post("/api/v1/connections/1/test", headers=headers)
        self.assertEqual(res_test.status_code, 403)

        # Viewer CANNOT sync connection (403 Forbidden)
        res_sync = await self.client.post("/api/v1/connections/1/sync", headers=headers)
        self.assertEqual(res_sync.status_code, 403)

    async def test_engineer_rbac_boundaries(self):
        token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        headers = self.auth_headers(token)

        # Engineer CANNOT create new connections (Admin only)
        payload = {
            "name": "Engineer Test Conn",
            "providerType": "mock",
            "endpoint": "https://vcenter.test.local",
        }
        res_create = await self.client.post("/api/v1/connections/", json=payload, headers=headers)
        self.assertEqual(res_create.status_code, 403)

    async def test_admin_connection_crud_and_credential_masking(self):
        token, _, _ = await self.login("admin@cloudaxis.com", "AdminPass123!")
        headers = self.auth_headers(token)

        # 1. Create connection with sensitive password
        secret_pwd = "SuperSecretvCenterPassword123!"
        payload = {
            "connectionId": "CONN-ADM-TEST-01",
            "name": "Admin Managed vCenter",
            "providerType": "mock",
            "endpoint": "https://vcenter.admin.local",
            "port": 443,
            "username": "administrator@vsphere.local",
            "password": secret_pwd,
            "verifySsl": True,
            "enabled": True,
        }
        res_create = await self.client.post("/api/v1/connections/", json=payload, headers=headers)
        self.assertEqual(res_create.status_code, 201)
        created_data = res_create.json()
        conn_id = created_data["id"]

        # Security Verification: Plaintext password is NEVER returned in response
        self.assertNotIn("password", created_data)
        self.assertNotIn("password_encrypted", created_data)
        self.assertNotIn(secret_pwd, str(created_data))
        self.assertTrue(created_data["hasPassword"])
        self.assertEqual(created_data["connectionId"], "CONN-ADM-TEST-01")

        # 2. Get details
        res_get = await self.client.get(f"/api/v1/connections/{conn_id}", headers=headers)
        self.assertEqual(res_get.status_code, 200)
        get_data = res_get.json()
        self.assertNotIn("password", get_data)
        self.assertNotIn(secret_pwd, str(get_data))

        # 3. Test connection (Admin allowed)
        res_test = await self.client.post(f"/api/v1/connections/{conn_id}/test", headers=headers)
        self.assertEqual(res_test.status_code, 200)
        test_data = res_test.json()
        self.assertTrue(test_data["success"])
        self.assertGreater(test_data["hostCount"], 0)

        # 4. Sync connection (Admin allowed)
        res_sync = await self.client.post(f"/api/v1/connections/{conn_id}/sync", headers=headers)
        self.assertEqual(res_sync.status_code, 200)
        sync_data = res_sync.json()
        self.assertTrue(sync_data["success"])
        self.assertEqual(sync_data["hostsSynced"], 3)
        self.assertGreater(sync_data["metricsPersisted"], 0)

        # 5. Update connection (enable/disable + rename)
        res_put = await self.client.put(
            f"/api/v1/connections/{conn_id}",
            json={"name": "Admin Managed vCenter Renamed", "enabled": False},
            headers=headers,
        )
        self.assertEqual(res_put.status_code, 200)
        put_data = res_put.json()
        self.assertEqual(put_data["name"], "Admin Managed vCenter Renamed")
        self.assertFalse(put_data["enabled"])
        self.assertEqual(put_data["status"], "disabled")

        # 6. Duplicate connection ID rejected
        res_dup = await self.client.post("/api/v1/connections/", json=payload, headers=headers)
        self.assertEqual(res_dup.status_code, 409)

        # 7. SSRF protection on create and update (link-local metadata & userinfo)
        for unsafe_ep in (
            "http://169.254.169.254/latest/meta-data",
            "ftp://vcenter.admin.local",
            "https://user:pass@vcenter.admin.local",
        ):
            res_ssrf_create = await self.client.post(
                "/api/v1/connections/",
                json={**payload, "connectionId": "CONN-SSRF-TEST", "endpoint": unsafe_ep},
                headers=headers,
            )
            self.assertEqual(res_ssrf_create.status_code, 422, f"Expected 422 for create {unsafe_ep}")
            res_ssrf_put = await self.client.put(
                f"/api/v1/connections/{conn_id}",
                json={"endpoint": unsafe_ep},
                headers=headers,
            )
            self.assertEqual(res_ssrf_put.status_code, 422, f"Expected 422 for put {unsafe_ep}")

        # 8. Source mode filtering isolation check
        res_sim_srvs = await self.client.get("/api/v1/servers/?sourceMode=simulation", headers=headers)
        self.assertEqual(res_sim_srvs.status_code, 200)
        self.assertGreater(res_sim_srvs.json()["total"], 0)

        res_live_srvs = await self.client.get("/api/v1/servers/?sourceMode=live", headers=headers)
        self.assertEqual(res_live_srvs.status_code, 200)
        self.assertEqual(res_live_srvs.json()["total"], 0)

        # 9. Delete connection
        res_del = await self.client.delete(f"/api/v1/connections/{conn_id}", headers=headers)
        self.assertEqual(res_del.status_code, 204)

        # Verify deleted
        res_get_del = await self.client.get(f"/api/v1/connections/{conn_id}", headers=headers)
        self.assertEqual(res_get_del.status_code, 404)

    async def test_monitoring_telemetry_apis(self):
        token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        headers = self.auth_headers(token)

        # 1. Query timeline
        res_timeline = await self.client.get("/api/v1/monitoring/timeline?hours=24", headers=headers)
        self.assertEqual(res_timeline.status_code, 200)
        data_timeline = res_timeline.json()
        self.assertIn("points", data_timeline)
        self.assertIn("provenance", data_timeline)

        # 2. Query status
        res_status = await self.client.get("/api/v1/monitoring/status", headers=headers)
        self.assertEqual(res_status.status_code, 200)
        data_status = res_status.json()
        self.assertIn("totalSamples", data_status)
        self.assertIn("activeConnections", data_status)
        self.assertIn("summaryStats", data_status)

        # 3. Query historical summary
        res_history = await self.client.get("/api/v1/monitoring/history?hours=24", headers=headers)
        self.assertEqual(res_history.status_code, 200)
        data_history = res_history.json()
        self.assertEqual(data_history["periodHours"], 24)
        self.assertIn("stats", data_history)

        # 4. Query samples with pagination
        res_samples = await self.client.get("/api/v1/monitoring/samples?limit=50", headers=headers)
        self.assertEqual(res_samples.status_code, 200)
        self.assertIsInstance(res_samples.json(), list)


if __name__ == "__main__":
    unittest.main()
