"""Integration tests for Reports, Settings, and Infrastructure Topology APIs."""
from __future__ import annotations

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.services.report_service import sanitize_csv_cell
from tests.test_base import CloudAxisTestCase


class TestReportsSettingsTopologyApi(CloudAxisTestCase):
    def test_csv_formula_injection_neutralized(self):
        self.assertEqual(sanitize_csv_cell("=cmd|' /C calc'!A0"), "'=cmd|' /C calc'!A0")
        self.assertEqual(sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_csv_cell("-2+3"), "'-2+3")
        self.assertEqual(sanitize_csv_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(sanitize_csv_cell("normal-host-01"), "normal-host-01")

    async def test_settings_rbac_persistence_and_secret_masking(self):
        # Viewer and Engineer forbidden from GET/PUT /api/v1/settings
        v_token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        e_token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        a_token, _, _ = await self.login("admin@cloudaxis.com", "AdminPass123!")

        self.assertEqual((await self.client.get("/api/v1/settings/", headers=self.auth_headers(v_token))).status_code, 403)
        self.assertEqual((await self.client.get("/api/v1/settings/", headers=self.auth_headers(e_token))).status_code, 403)
        self.assertEqual(
            (await self.client.put("/api/v1/settings/", json={"workspaceName": "Hack"}, headers=self.auth_headers(e_token))).status_code,
            403,
        )

        # Admin fetches defaults
        res_get = await self.client.get("/api/v1/settings/", headers=self.auth_headers(a_token))
        self.assertEqual(res_get.status_code, 200)
        defaults = res_get.json()
        self.assertFalse(defaults["hasSmtpPassword"])

        # Admin updates thresholds, retention & encrypted SMTP password
        secret_smtp = "SmtpSecretToken#99"
        res_put = await self.client.put(
            "/api/v1/settings/",
            json={
                "workspaceName": "CloudAxis Production",
                "alertCpuThreshold": 77.5,
                "telemetryRetentionDays": 45,
                "smtpHost": "smtp.internal.corp",
                "smtpPassword": secret_smtp,
            },
            headers=self.auth_headers(a_token),
        )
        self.assertEqual(res_put.status_code, 200)
        updated = res_put.json()
        self.assertEqual(updated["workspaceName"], "CloudAxis Production")
        self.assertEqual(updated["alertCpuThreshold"], 77.5)
        self.assertEqual(updated["telemetryRetentionDays"], 45)
        self.assertTrue(updated["hasSmtpPassword"])
        self.assertNotIn("smtpPassword", updated)
        self.assertNotIn(secret_smtp, str(updated))

        # Re-read persists
        res_get2 = await self.client.get("/api/v1/settings/", headers=self.auth_headers(a_token))
        self.assertEqual(res_get2.json()["alertCpuThreshold"], 77.5)
        self.assertTrue(res_get2.json()["hasSmtpPassword"])

    async def test_reports_generation_export_rbac_and_schedules(self):
        v_token, _, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        e_token, _, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        a_token, _, _ = await self.login("admin@cloudaxis.com", "AdminPass123!")

        # Templates list accessible to authenticated users
        t_res = await self.client.get("/api/v1/reports/templates", headers=self.auth_headers(v_token))
        self.assertEqual(t_res.status_code, 200)
        self.assertGreaterEqual(len(t_res.json()), 6)

        # Viewer can generate operational JSON/CSV reports scoped to simulation
        j_res = await self.client.post(
            "/api/v1/reports/generate",
            json={"templateKey": "daily_health", "format": "json", "sourceMode": "simulation"},
            headers=self.auth_headers(v_token),
        )
        self.assertEqual(j_res.status_code, 200)
        self.assertGreater(j_res.json()["rowCount"], 0)
        self.assertEqual(j_res.json()["sourceMode"], "simulation")

        c_res = await self.client.post(
            "/api/v1/reports/generate",
            json={"templateKey": "datastore_utilization", "format": "csv", "sourceMode": "simulation"},
            headers=self.auth_headers(v_token),
        )
        self.assertEqual(c_res.status_code, 200)
        self.assertIn("text/csv", c_res.headers.get("content-type", ""))
        self.assertIn("dsId,name", c_res.text)

        # Security audit restricted to Admin only
        sec_eng = await self.client.post(
            "/api/v1/reports/generate",
            json={"templateKey": "security_audit", "format": "json", "sourceMode": "all"},
            headers=self.auth_headers(e_token),
        )
        self.assertEqual(sec_eng.status_code, 403)
        sec_adm = await self.client.post(
            "/api/v1/reports/generate",
            json={"templateKey": "security_audit", "format": "json", "sourceMode": "all"},
            headers=self.auth_headers(a_token),
        )
        self.assertEqual(sec_adm.status_code, 200)
        self.assertGreater(sec_adm.json()["rowCount"], 0)

        # Invalid date window rejected cleanly (422 ValidationError)
        bad_dates = await self.client.post(
            "/api/v1/reports/generate",
            json={
                "templateKey": "alert_summary",
                "format": "json",
                "sourceMode": "all",
                "startDate": "2026-12-10T00:00:00Z",
                "endDate": "2026-12-01T00:00:00Z",
            },
            headers=self.auth_headers(v_token),
        )
        self.assertEqual(bad_dates.status_code, 422)

        # Schedules RBAC + CRUD
        sched_v = await self.client.post(
            "/api/v1/reports/schedules",
            json={"templateKey": "daily_health", "format": "csv", "cadence": "daily", "sourceMode": "simulation"},
            headers=self.auth_headers(v_token),
        )
        self.assertEqual(sched_v.status_code, 403)

        sched_e = await self.client.post(
            "/api/v1/reports/schedules",
            json={"templateKey": "daily_health", "format": "csv", "cadence": "daily", "sourceMode": "simulation"},
            headers=self.auth_headers(e_token),
        )
        self.assertEqual(sched_e.status_code, 201)
        sid = sched_e.json()["scheduleId"]

        list_res = await self.client.get("/api/v1/reports/schedules", headers=self.auth_headers(v_token))
        self.assertEqual(list_res.status_code, 200)
        self.assertTrue(any(s["scheduleId"] == sid for s in list_res.json()))

        del_res = await self.client.delete(f"/api/v1/reports/schedules/{sid}", headers=self.auth_headers(e_token))
        self.assertEqual(del_res.status_code, 204)

    async def test_topology_sync_persists_resource_links_and_scopes_modes(self):
        a_token, _, _ = await self.login("admin@cloudaxis.com", "AdminPass123!")
        headers = self.auth_headers(a_token)

        # Create and sync a mock connection so ResourceLink rows are persisted
        c_res = await self.client.post(
            "/api/v1/connections/",
            json={
                "connectionId": "CONN-TOPO-01",
                "name": "Topology Lab vCenter",
                "providerType": "mock",
                "endpoint": "https://topo-mock.local",
                "enabled": True,
            },
            headers=headers,
        )
        self.assertEqual(c_res.status_code, 201)
        cid = c_res.json()["id"]

        sync_res = await self.client.post(f"/api/v1/connections/{cid}/sync", headers=headers)
        self.assertEqual(sync_res.status_code, 200)
        self.assertTrue(sync_res.json()["success"])

        topo_sim = await self.client.get("/api/v1/topology/?sourceMode=simulation", headers=headers)
        self.assertEqual(topo_sim.status_code, 200)
        data_sim = topo_sim.json()
        self.assertTrue(data_sim["hasData"])
        rels = {e["relationship"] for e in data_sim["edges"]}
        self.assertIn("hosts_vm", rels)
        self.assertIn("host_mounts_datastore", rels)
        self.assertIn("host_uplink_network", rels)
        self.assertIn("vm_uses_datastore", rels)

        # Live mode must remain isolated (no mock nodes/edges leaked)
        topo_live = await self.client.get("/api/v1/topology/?sourceMode=live", headers=headers)
        self.assertEqual(topo_live.status_code, 200)
        self.assertFalse(topo_live.json()["hasData"])
        self.assertEqual(len(topo_live.json()["nodes"]), 0)


if __name__ == "__main__":
    unittest.main()
