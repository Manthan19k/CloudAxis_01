from __future__ import annotations

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tests.test_base import CloudAxisTestCase


class TestIntegrationWorkflows(CloudAxisTestCase):
    """End-to-end integration workflows covering core business journeys."""

    async def test_workflow_1_auth_and_session_lifecycle(self):
        # 1. Login with valid credentials
        token, refresh_token, user = await self.login("engineer@cloudaxis.com", "EngPass123!")
        self.assertIsNotNone(token)
        self.assertIsNotNone(refresh_token)
        self.assertEqual(user["email"], "engineer@cloudaxis.com")

        # 2. Access protected endpoint with access token
        r_me = await self.client.get("/api/v1/auth/me", headers=self.auth_headers(token))
        self.assertEqual(r_me.status_code, 200)
        self.assertEqual(r_me.json()["email"], "engineer@cloudaxis.com")

        # 3. Refresh token lifecycle
        r_ref = await self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        self.assertEqual(r_ref.status_code, 200)
        new_token = r_ref.json()["access_token"]
        self.assertIsNotNone(new_token)

        # 4. Access with newly issued token
        r_dash = await self.client.get("/api/v1/dashboard/summary", headers=self.auth_headers(new_token))
        self.assertEqual(r_dash.status_code, 200)

        # 5. Logout
        r_logout = await self.client.post(
            "/api/v1/auth/logout",
            headers=self.auth_headers(new_token),
            json={"refresh_token": refresh_token},
        )
        self.assertEqual(r_logout.status_code, 204)

    async def test_workflow_2_infrastructure_provisioning_lifecycle(self):
        token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        headers = self.auth_headers(token)

        # 1. Baseline dashboard server count
        r_base_dash = await self.client.get("/api/v1/dashboard/summary", headers=headers)
        base_servers = r_base_dash.json()["totalServers"]
        base_vms = r_base_dash.json()["totalVms"]

        # 2. Provision new physical host server
        srv_payload = {
            "serverId": "SRV-WF-HOST-01",
            "name": "Workflow Cluster Host",
            "ip": "10.100.1.1",
            "location": "us-east-1",
            "status": "healthy",
            "cpu": 15.0,
            "memory": 25.0,
        }
        r_srv = await self.client.post("/api/v1/servers/", headers=headers, json=srv_payload)
        self.assertEqual(r_srv.status_code, 201)
        created_srv = r_srv.json()
        self.assertEqual(created_srv["serverId"], "SRV-WF-HOST-01")

        # 3. Provision new virtual machine on this host
        vm_payload = {
            "vmId": "VM-WF-GUEST-01",
            "name": "Workflow App Guest",
            "host": "Workflow Cluster Host",
            "os": "Ubuntu 22.04 LTS",
            "vCPU": 4,
            "memoryGB": 16,
            "diskGB": 100,
            "status": "healthy",
            "ip": "10.100.1.50",
            "owner": "Infrastructure Team",
            "department": "Engineering",
        }
        r_vm = await self.client.post("/api/v1/vms/", headers=headers, json=vm_payload)
        self.assertEqual(r_vm.status_code, 201)
        created_vm = r_vm.json()
        self.assertEqual(created_vm["name"], "Workflow App Guest")

        # 4. Verify dashboard counts reflect newly provisioned infrastructure
        r_updated_dash = await self.client.get("/api/v1/dashboard/summary", headers=headers)
        self.assertEqual(r_updated_dash.json()["totalServers"], base_servers + 1)
        self.assertEqual(r_updated_dash.json()["totalVms"], base_vms + 1)

        # 5. Update VM status to warning
        r_update_vm = await self.client.put(
            f"/api/v1/vms/{created_vm['id']}",
            headers=headers,
            json={"status": "warning", "cpu": 88.5},
        )
        self.assertEqual(r_update_vm.status_code, 200)
        self.assertEqual(r_update_vm.json()["status"], "warning")

        # 6. Decommission VM
        r_del_vm = await self.client.delete(f"/api/v1/vms/{created_vm['id']}", headers=headers)
        self.assertEqual(r_del_vm.status_code, 204)

        # 7. Decommission Server
        r_del_srv = await self.client.delete(f"/api/v1/servers/{created_srv['serverId']}", headers=headers)
        self.assertEqual(r_del_srv.status_code, 204)

    async def test_workflow_3_alert_lifecycle(self):
        eng_token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        eng_headers = self.auth_headers(eng_token)

        # 1. Trigger / create new alert
        alert_payload = {
            "alertId": "ALT-WF-CRIT-99",
            "severity": "critical",
            "title": "High Memory Saturation on Node 4",
            "source": "SRV-04",
            "assignee": "Unassigned",
        }
        r_create = await self.client.post("/api/v1/alerts/", headers=eng_headers, json=alert_payload)
        self.assertEqual(r_create.status_code, 201)
        created_alert = r_create.json()
        alert_db_id = created_alert["id"]
        self.assertFalse(created_alert["acknowledged"])
        self.assertFalse(created_alert["resolved"])

        # 2. Manager logs in to review alerts
        mgr_token, _, _ = await self.login("manager@cloudaxis.com", "MgrPass123!")
        mgr_headers = self.auth_headers(mgr_token)

        r_list = await self.client.get("/api/v1/alerts/", headers=mgr_headers)
        self.assertEqual(r_list.status_code, 200)
        items = r_list.json()["items"]
        found = next((a for a in items if a["alertId"] == "ALT-WF-CRIT-99"), None)
        self.assertIsNotNone(found)

        # 3. Manager acknowledges the alert
        r_ack = await self.client.put(
            f"/api/v1/alerts/{alert_db_id}",
            headers=mgr_headers,
            json={"acknowledged": True, "assignee": "Alex Rivera"},
        )
        self.assertEqual(r_ack.status_code, 200)
        self.assertTrue(r_ack.json()["acknowledged"])
        self.assertEqual(r_ack.json()["assignee"], "Alex Rivera")

        # 4. Engineer resolves the alert
        r_res = await self.client.put(
            f"/api/v1/alerts/{alert_db_id}",
            headers=eng_headers,
            json={"resolved": True},
        )
        self.assertEqual(r_res.status_code, 200)
        self.assertTrue(r_res.json()["resolved"])

    async def test_workflow_4_user_onboarding_role_change_and_deactivation(self):
        admin_token, _, admin_user = await self.login("admin@cloudaxis.com", "AdminPass123!")
        admin_headers = self.auth_headers(admin_token)

        # 1. Admin creates a new team member with Engineer role
        onboarding_payload = {
            "name": "Sarah Connor",
            "email": "sarah.connor@cloudaxis.com",
            "password": "SarahPassword123!",
            "roleName": "engineer",
            "department": "Site Reliability",
        }
        r_create = await self.client.post("/api/v1/users/", headers=admin_headers, json=onboarding_payload)
        self.assertEqual(r_create.status_code, 201)
        created_user = r_create.json()
        sarah_id = created_user["id"]
        self.assertEqual(created_user["role"].lower(), "engineer")

        # 2. New user logs in
        sarah_token, _, sarah_data = await self.login("sarah.connor@cloudaxis.com", "SarahPassword123!")
        self.assertIsNotNone(sarah_token)
        self.assertEqual(sarah_data["role"].lower(), "engineer")

        # 3. Sarah can provision servers as an Engineer
        r_prov = await self.client.post(
            "/api/v1/servers/",
            headers=self.auth_headers(sarah_token),
            json={
                "serverId": "SRV-SARAH-01",
                "name": "Sarah Test Host",
                "ip": "10.200.1.1",
                "location": "us-east-2",
                "status": "healthy",
            },
        )
        self.assertEqual(r_prov.status_code, 201)

        # Clean up the server
        await self.client.delete("/api/v1/servers/SRV-SARAH-01", headers=self.auth_headers(sarah_token))

        # 4. Admin transitions Sarah to Manager role
        r_role_update = await self.client.put(
            f"/api/v1/users/{sarah_id}",
            headers=admin_headers,
            json={"roleName": "manager"},
        )
        self.assertEqual(r_role_update.status_code, 200)
        self.assertEqual(r_role_update.json()["role"].lower(), "manager")

        # Sarah logs in again to get fresh manager token
        sarah_mgr_token, _, _ = await self.login("sarah.connor@cloudaxis.com", "SarahPassword123!")
        # As Manager, she is forbidden from provisioning servers (403)
        r_prov_forbidden = await self.client.post(
            "/api/v1/servers/",
            headers=self.auth_headers(sarah_mgr_token),
            json={
                "serverId": "SRV-SARAH-02",
                "name": "Sarah Second Host",
                "ip": "10.200.1.2",
            },
        )
        self.assertEqual(r_prov_forbidden.status_code, 403)

        # 5. Admin deactivates Sarah's account
        r_deact = await self.client.put(
            f"/api/v1/users/{sarah_id}",
            headers=admin_headers,
            json={"isActive": False},
        )
        self.assertEqual(r_deact.status_code, 200)
        self.assertFalse(r_deact.json()["isActive"])

        # 6. Sarah cannot authenticate anymore (401)
        r_deact_login = await self.client.post(
            "/api/v1/auth/login",
            json={"email": "sarah.connor@cloudaxis.com", "password": "SarahPassword123!"},
        )
        self.assertEqual(r_deact_login.status_code, 401)


if __name__ == "__main__":
    unittest.main()
