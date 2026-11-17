from __future__ import annotations

import unittest
from tests.test_base import CloudAxisTestCase


class TestRbacApi(CloudAxisTestCase):
    """Centralized Role-Based Access Control integration tests."""

    async def test_anonymous_requests_receive_401(self):
        protected_endpoints = [
            ("GET", "/api/v1/dashboard/summary"),
            ("GET", "/api/v1/dashboard/forecast"),
            ("GET", "/api/v1/servers/"),
            ("POST", "/api/v1/servers/"),
            ("GET", "/api/v1/vms/"),
            ("POST", "/api/v1/vms/"),
            ("GET", "/api/v1/storage/"),
            ("POST", "/api/v1/storage/"),
            ("GET", "/api/v1/network/"),
            ("POST", "/api/v1/network/"),
            ("GET", "/api/v1/alerts/"),
            ("PUT", "/api/v1/alerts/1"),
            ("GET", "/api/v1/inventory/"),
            ("POST", "/api/v1/inventory/"),
            ("GET", "/api/v1/monitoring/recent"),
            ("POST", "/api/v1/monitoring/"),
            ("GET", "/api/v1/users/"),
            ("POST", "/api/v1/users/"),
        ]
        for method, endpoint in protected_endpoints:
            if method == "GET":
                r = await self.client.get(endpoint)
            elif method == "POST":
                r = await self.client.post(endpoint, json={})
            elif method == "PUT":
                r = await self.client.put(endpoint, json={})
            self.assertEqual(r.status_code, 401, f"Expected 401 for anonymous {method} {endpoint}, got {r.status_code}")

    async def test_viewer_role_boundaries(self):
        token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        headers = self.auth_headers(token)

        # 1. Allowed reads (200)
        read_endpoints = [
            "/api/v1/dashboard/summary",
            "/api/v1/dashboard/forecast",
            "/api/v1/servers/",
            "/api/v1/vms/",
            "/api/v1/storage/",
            "/api/v1/network/",
            "/api/v1/alerts/",
            "/api/v1/inventory/",
            "/api/v1/monitoring/recent",
        ]
        for ep in read_endpoints:
            r = await self.client.get(ep, headers=headers)
            self.assertEqual(r.status_code, 200, f"Viewer read failed on {ep}: {r.status_code}")

        # 2. Forbidden mutations (403)
        r_post_srv = await self.client.post("/api/v1/servers/", headers=headers, json={"name": "test", "ip": "10.0.0.1"})
        self.assertEqual(r_post_srv.status_code, 403)

        r_put_alert = await self.client.put("/api/v1/alerts/1", headers=headers, json={"acknowledged": True})
        self.assertEqual(r_put_alert.status_code, 403)

        # 3. Forbidden user management (403)
        r_users = await self.client.get("/api/v1/users/", headers=headers)
        self.assertEqual(r_users.status_code, 403)

    async def test_manager_role_boundaries(self):
        token, _, _ = await self.login("manager@cloudaxis.com", "MgrPass123!")
        headers = self.auth_headers(token)

        # 1. Allowed reads (200)
        r_dash = await self.client.get("/api/v1/dashboard/summary", headers=headers)
        self.assertEqual(r_dash.status_code, 200)

        # 2. Allowed operational alert acknowledgement (200)
        alerts_resp = await self.client.get("/api/v1/alerts/", headers=headers)
        alert_id = alerts_resp.json()["items"][0]["alertId"] if alerts_resp.json()["items"] else "1"
        r_ack = await self.client.put(f"/api/v1/alerts/{alert_id}", headers=headers, json={"acknowledged": True})
        self.assertEqual(r_ack.status_code, 200)

        # 3. Forbidden infrastructure mutations (403)
        r_post_srv = await self.client.post("/api/v1/servers/", headers=headers, json={"name": "test", "ip": "10.0.0.1"})
        self.assertEqual(r_post_srv.status_code, 403)

        r_del_srv = await self.client.delete("/api/v1/servers/1", headers=headers)
        self.assertEqual(r_del_srv.status_code, 403)

        # 4. Forbidden user management (403)
        r_users = await self.client.get("/api/v1/users/", headers=headers)
        self.assertEqual(r_users.status_code, 403)

    async def test_engineer_role_boundaries(self):
        token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        headers = self.auth_headers(token)

        # 1. Allowed server provisioning lifecycle (201 -> 200 -> 204)
        srv_payload = {
            "serverId": "SRV-TEST-ENG-99",
            "name": "Engineer Test Server",
            "ip": "10.0.99.1",
            "location": "us-west-1",
            "status": "healthy",
        }
        r_create = await self.client.post("/api/v1/servers/", headers=headers, json=srv_payload)
        self.assertEqual(r_create.status_code, 201)

        r_update = await self.client.put("/api/v1/servers/SRV-TEST-ENG-99", headers=headers, json={"name": "Updated Server Name"})
        self.assertEqual(r_update.status_code, 200)

        r_del = await self.client.delete("/api/v1/servers/SRV-TEST-ENG-99", headers=headers)
        self.assertEqual(r_del.status_code, 204)

        # 2. Allowed operational alert acknowledgement (200)
        alerts_resp = await self.client.get("/api/v1/alerts/", headers=headers)
        alert_id = alerts_resp.json()["items"][0]["alertId"] if alerts_resp.json()["items"] else "1"
        r_ack = await self.client.put(f"/api/v1/alerts/{alert_id}", headers=headers, json={"acknowledged": True})
        self.assertEqual(r_ack.status_code, 200)

        # 3. Forbidden user management (403)
        r_users = await self.client.get("/api/v1/users/", headers=headers)
        self.assertEqual(r_users.status_code, 403)

    async def test_admin_role_full_privileges_and_safeguards(self):
        token, _, admin_user = await self.login("admin@cloudaxis.com", "AdminPass123!")
        headers = self.auth_headers(token)

        # 1. Full access to user management
        r_users = await self.client.get("/api/v1/users/", headers=headers)
        self.assertEqual(r_users.status_code, 200)
        self.assertGreaterEqual(len(r_users.json()), 4)

        # 2. Create user via admin
        new_user_payload = {
            "name": "Admin Created Operator",
            "email": "operator_test@cloudaxis.com",
            "password": "Password123!",
            "roleName": "engineer",
            "department": "Infrastructure",
        }
        r_new_u = await self.client.post("/api/v1/users/", headers=headers, json=new_user_payload)
        self.assertEqual(r_new_u.status_code, 201)
        created_id = r_new_u.json()["id"]

        # 3. Update role via admin
        r_role_update = await self.client.put(
            f"/api/v1/users/{created_id}",
            headers=headers,
            json={"roleName": "manager"},
        )
        self.assertEqual(r_role_update.status_code, 200)
        self.assertEqual(r_role_update.json()["role"].lower(), "manager")

        # 4. Self-deactivation safeguard (403)
        admin_id = admin_user["id"]
        r_self_deact = await self.client.put(
            f"/api/v1/users/{admin_id}",
            headers=headers,
            json={"isActive": False},
        )
        self.assertEqual(r_self_deact.status_code, 403)

        # 5. Last active admin demotion safeguard (409)
        r_demote_last = await self.client.put(
            f"/api/v1/users/{admin_id}",
            headers=headers,
            json={"roleName": "viewer"},
        )
        self.assertEqual(r_demote_last.status_code, 409)

        # 6. Delete self / last admin safeguard (403)
        r_del_self = await self.client.delete(f"/api/v1/users/{admin_id}", headers=headers)
        self.assertEqual(r_del_self.status_code, 403)


if __name__ == "__main__":
    unittest.main()

