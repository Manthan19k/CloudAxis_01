"""Unit tests for Infrastructure Providers, Registry, Encryption, and VMware Client."""
import asyncio
import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.integrations.exceptions import (
    InfrastructureProviderError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderSSLError,
    ProviderTimeoutError,
)
from app.integrations.mock import MockInfrastructureProvider
from app.integrations.registry import (
    ProviderRegistry,
    decrypt_secret,
    encrypt_secret,
)
from app.integrations.vmware.client import VMwareClient
from app.integrations.vmware.exceptions import (
    VMwareAuthError,
    VMwareConnectionError,
    VMwareSSLError,
    VMwareTimeoutError,
)
from app.integrations.vmware.provider import VMwareProvider


class TestMockProvider(unittest.IsolatedAsyncioTestCase):
    async def test_mock_provider_lifecycle(self):
        provider = MockInfrastructureProvider()
        self.assertEqual(provider.provider_name, "mock")

        # Test connection
        conn_res = await provider.test_connection()
        self.assertTrue(conn_res.success)
        self.assertEqual(conn_res.status, "connected")
        self.assertGreater(conn_res.host_count, 0)
        self.assertGreater(conn_res.vm_count, 0)
        self.assertGreater(conn_res.datastore_count, 0)

        # Discover hosts
        hosts = await provider.discover_hosts()
        self.assertEqual(len(hosts), 3)
        self.assertEqual(hosts[0].resource_id, "host-101")
        self.assertIn("esxi", hosts[0].name)
        self.assertEqual(hosts[0].cpu_cores, 32)

        # Discover VMs
        vms = await provider.discover_virtual_machines()
        self.assertEqual(len(vms), 6)
        self.assertEqual(vms[0].resource_id, "vm-201")
        self.assertEqual(vms[0].power_state, "POWERED_ON")
        self.assertEqual(vms[5].power_state, "POWERED_OFF")

        # Discover Datastores
        datastores = await provider.discover_datastores()
        self.assertEqual(len(datastores), 2)
        self.assertEqual(datastores[0].resource_id, "ds-301")
        self.assertTrue(datastores[0].accessible)

        # Discover Network Devices
        net_devices = await provider.discover_network_devices()
        self.assertEqual(len(net_devices), 2)
        self.assertEqual(net_devices[0].resource_id, "net-401")

        # Collect metrics
        metrics = await provider.collect_metrics()
        self.assertGreater(len(metrics), 5)
        metric_names = {m.metric for m in metrics}
        self.assertIn("cpu_utilization", metric_names)
        self.assertIn("network_throughput", metric_names)
        for m in metrics:
            self.assertEqual(m.provider, "mock")
            self.assertIn(
                m.metric,
                ("cpu_utilization", "memory_utilization", "storage_utilization", "network_throughput"),
            )
            if m.metric == "network_throughput":
                self.assertEqual(m.unit, "Gbps")
            else:
                self.assertEqual(m.unit, "%")
                self.assertLessEqual(m.value, 100.0)
            self.assertGreaterEqual(m.value, 0.0)

        # Status check
        status = await provider.get_resource_status("host-101", "host")
        self.assertTrue(status.available)
        self.assertEqual(status.status_text, "connected")

        status_unknown = await provider.get_resource_status("nonexistent", "host")
        self.assertFalse(status_unknown.available)
        self.assertEqual(status_unknown.status_text, "not_found")

        await provider.close()
        self.assertTrue(provider._closed)

    async def test_mock_provider_failure_mode(self):
        provider = MockInfrastructureProvider(fail_connection=True)
        res = await provider.test_connection()
        self.assertFalse(res.success)
        self.assertEqual(res.status, "error")
        self.assertIn("Simulated", res.message)

    async def test_mock_provider_dynamic_trajectory_and_spike(self):
        p0 = MockInfrastructureProvider(deterministic=False, simulation_step=0)
        p1 = MockInfrastructureProvider(deterministic=False, simulation_step=12)
        p_spike = MockInfrastructureProvider(deterministic=False, simulation_step=4)

        m0 = {f"{m.resource_id}:{m.metric}": m.value for m in await p0.collect_metrics()}
        m1 = {f"{m.resource_id}:{m.metric}": m.value for m in await p1.collect_metrics()}
        m_spike = {f"{m.resource_id}:{m.metric}": m.value for m in await p_spike.collect_metrics()}

        # Dynamic values vary between steps while staying bounded
        self.assertNotEqual(m0["host-101:cpu_utilization"], m1["host-101:cpu_utilization"])
        # Spike cycle (step mod 12 in 4..6) elevates k8s-worker workload above threshold then recovers
        self.assertGreater(m_spike["vm-204:cpu_utilization"], 85.0)
        for val in list(m0.values()) + list(m1.values()) + list(m_spike.values()):
            self.assertGreaterEqual(val, 0.0)
        p_recovery = MockInfrastructureProvider(deterministic=False, simulation_step=8)
        m_rec = {f"{m.resource_id}:{m.metric}": m.value for m in await p_recovery.collect_metrics()}
        self.assertLess(m_rec["vm-204:cpu_utilization"], 80.0)


class TestProviderRegistryAndSecrets(unittest.TestCase):
    def test_secret_encryption_and_decryption(self):
        secret = "vcenter-super-secure-token-!#$"
        encrypted = encrypt_secret(secret)
        self.assertNotEqual(secret, encrypted)
        self.assertTrue(encrypted.startswith("gAAAAA"))  # Fernet token prefix

        decrypted = decrypt_secret(encrypted)
        self.assertEqual(secret, decrypted)

    def test_decrypt_empty_or_plaintext_fallback(self):
        self.assertEqual(decrypt_secret(""), "")
        # Non-fernet plaintext should fall back safely without raising
        self.assertEqual(decrypt_secret("plaintext-unencrypted"), "plaintext-unencrypted")

    def test_registry_supported_providers(self):
        supported = ProviderRegistry.get_supported_providers()
        self.assertIn("vmware", supported)
        self.assertIn("mock", supported)

    def test_create_mock_provider(self):
        p = ProviderRegistry.create_provider(
            provider_type="mock",
            endpoint="https://vcenter.mock.local",
        )
        self.assertIsInstance(p, MockInfrastructureProvider)

    def test_create_vmware_provider(self):
        p = ProviderRegistry.create_provider(
            provider_type="vmware",
            endpoint="https://vcenter.corp.local",
            username="admin@vsphere.local",
            password="password",
        )
        self.assertIsInstance(p, VMwareProvider)

    def test_unsupported_provider_raises(self):
        with self.assertRaises(InfrastructureProviderError):
            ProviderRegistry.create_provider(
                provider_type="unknown-provider-xyz",
                endpoint="https://localhost",
            )


class TestVMwareClient(unittest.IsolatedAsyncioTestCase):
    async def test_readonly_guarantee(self):
        client = VMwareClient(host="https://vcenter.test.local")
        with self.assertRaises(ValueError) as ctx:
            await client._request("POST", "/api/vcenter/vm")
        self.assertIn("forbidden in read-only VMwareClient", str(ctx.exception))

        with self.assertRaises(ValueError):
            await client._request("DELETE", "/api/vcenter/vm/123")

    @patch("httpx.AsyncClient.post")
    async def test_vmware_login_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"value": "test-session-token-abc"}
        mock_post.return_value = mock_resp

        client = VMwareClient(host="https://vcenter.test.local", username="user", password="pwd")
        token = await client.login()
        self.assertEqual(token, "test-session-token-abc")
        self.assertEqual(client._session_id, "test-session-token-abc")
        await client.close()

    @patch("httpx.AsyncClient.post")
    async def test_vmware_login_auth_failure(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_post.return_value = mock_resp

        client = VMwareClient(host="https://vcenter.test.local", username="baduser", password="bad")
        with self.assertRaises(VMwareAuthError):
            await client.login()
        await client.close()

    @patch("httpx.AsyncClient.post")
    async def test_vmware_login_ssl_error(self, mock_post):
        import httpx
        mock_post.side_effect = httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")

        client = VMwareClient(host="https://vcenter.test.local", verify_ssl=True)
        with self.assertRaises(VMwareSSLError):
            await client.login()
        await client.close()

    @patch("httpx.AsyncClient.post")
    async def test_vmware_login_timeout(self, mock_post):
        import httpx
        mock_post.side_effect = httpx.ConnectTimeout("Connection timed out")

        client = VMwareClient(host="https://vcenter.test.local")
        with self.assertRaises(VMwareTimeoutError):
            await client.login()
        await client.close()


if __name__ == "__main__":
    unittest.main()

