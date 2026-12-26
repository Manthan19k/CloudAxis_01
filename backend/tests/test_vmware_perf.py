"""Comprehensive unit & mocked integration tests for VMware REST enrichment & PerfManager."""
from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.integrations.vmware.client import VMwareClient, normalize_vcenter_base_url
from app.integrations.vmware.perf import VMwarePerfCollector, _safe_parse_xml
from app.integrations.vmware.provider import VMwareProvider

SOAP_SERVICE_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <RetrieveServiceContentResponse>
      <returnval>
        <propertyCollector type="PropertyCollector">propertyCollector</propertyCollector>
        <sessionManager type="SessionManager">SessionManager</sessionManager>
        <perfManager type="PerformanceManager">PerfManager</perfManager>
      </returnval>
    </RetrieveServiceContentResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP_LOGIN_RESP = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body><LoginResponse><returnval/></LoginResponse></soapenv:Body>
</soapenv:Envelope>"""

SOAP_COUNTERS_RESP = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <QueryPerfCounterByLevelResponse>
      <returnval><key>2</key><groupInfo><key>cpu</key></groupInfo><nameInfo><key>usage</key></nameInfo><rollupType>average</rollupType></returnval>
      <returnval><key>24</key><groupInfo><key>mem</key></groupInfo><nameInfo><key>usage</key></nameInfo><rollupType>average</rollupType></returnval>
      <returnval><key>143</key><groupInfo><key>net</key></groupInfo><nameInfo><key>usage</key></nameInfo><rollupType>average</rollupType></returnval>
      <returnval><key>125</key><groupInfo><key>disk</key></groupInfo><nameInfo><key>usage</key></nameInfo><rollupType>average</rollupType></returnval>
    </QueryPerfCounterByLevelResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP_HOST_PROPS = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <RetrievePropertiesExResponse>
      <returnval>
        <objects>
          <obj type="HostSystem">host-10</obj>
          <propSet><name>summary.hardware.numCpuCores</name><val>64</val></propSet>
          <propSet><name>summary.hardware.memorySize</name><val>549755813888</val></propSet>
          <propSet><name>summary.hardware.vendor</name><val>Dell Inc.</val></propSet>
          <propSet><name>summary.hardware.model</name><val>PowerEdge R750</val></propSet>
          <propSet><name>summary.config.product.version</name><val>8.0.2</val></propSet>
          <propSet><name>datastore</name><val><ManagedObjectReference type="Datastore">datastore-20</ManagedObjectReference></val></propSet>
          <propSet><name>network</name><val><ManagedObjectReference type="Network">network-30</ManagedObjectReference></val></propSet>
        </objects>
      </returnval>
    </RetrievePropertiesExResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP_HOST_PERF = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <QueryPerfResponse>
      <returnval>
        <entity type="HostSystem">host-10</entity>
        <value><id><counterId>2</counterId><instance/></id><value>4250</value></value>
        <value><id><counterId>24</counterId><instance/></id><value>6820</value></value>
        <value><id><counterId>143</counterId><instance/></id><value>125000</value></value>
        <value><id><counterId>125</counterId><instance/></id><value>5400</value></value>
      </returnval>
    </QueryPerfResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP_VM_PROPS = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <RetrievePropertiesExResponse>
      <returnval>
        <objects>
          <obj type="VirtualMachine">vm-101</obj>
          <propSet><name>runtime.host</name><val>host-10</val></propSet>
          <propSet><name>guest.guestFullName</name><val>Red Hat Enterprise Linux 9 (64-bit)</val></propSet>
          <propSet><name>guest.ipAddress</name><val>10.40.1.12</val></propSet>
          <propSet><name>datastore</name><val><ManagedObjectReference type="Datastore">datastore-20</ManagedObjectReference></val></propSet>
        </objects>
      </returnval>
    </RetrievePropertiesExResponse>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP_VM_PERF = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:vim="urn:vim25">
  <soapenv:Body>
    <QueryPerfResponse>
      <returnval>
        <entity type="VirtualMachine">vm-101</entity>
        <value><id><counterId>2</counterId><instance/></id><value>3120</value></value>
        <value><id><counterId>24</counterId><instance/></id><value>-1</value></value>
      </returnval>
    </QueryPerfResponse>
  </soapenv:Body>
</soapenv:Envelope>"""


class TestVMwareEnrichmentAndPerf(unittest.IsolatedAsyncioTestCase):
    def test_url_normalization_with_urlparse(self):
        self.assertEqual(normalize_vcenter_base_url("vcenter.corp.local"), "https://vcenter.corp.local")
        self.assertEqual(normalize_vcenter_base_url("vcenter.corp.local", 8443), "https://vcenter.corp.local:8443")
        self.assertEqual(
            normalize_vcenter_base_url("https://vcenter.corp.local:9443/", 8443),
            "https://vcenter.corp.local:9443",
        )

    async def test_soap_readonly_rejects_write_actions(self):
        collector = VMwarePerfCollector(host="https://vcenter.corp.local", username="u", password="p")
        with self.assertRaises(ValueError) as ctx:
            await collector._soap_call("PowerOnVM_Task", "<vim:PowerOnVM_Task/>")
        self.assertIn("forbidden", str(ctx.exception))
        await collector.close()

    def test_xml_rejects_doctype_entity(self):
        with self.assertRaises(ValueError):
            _safe_parse_xml('<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "bad">]><root/>')

    async def test_client_401_session_renewal_retry(self):
        client = VMwareClient(host="https://vcenter.corp.local", username="u", password="p")
        login_calls = 0

        async def mock_post(path, auth=None):
            nonlocal login_calls
            login_calls += 1
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {"value": f"sess-{login_calls}"}
            return resp

        req_calls = 0

        async def mock_request(method, path, headers=None, **kwargs):
            nonlocal req_calls
            req_calls += 1
            resp = MagicMock()
            if req_calls == 1:
                resp.status_code = 401
                return resp
            resp.status_code = 200
            resp.content = b"[]"
            resp.json.return_value = [{"host": "host-1", "name": "esxi-01"}]
            return resp

        fake_http = MagicMock()
        fake_http.is_closed = False
        fake_http.post = AsyncMock(side_effect=mock_post)
        fake_http.request = AsyncMock(side_effect=mock_request)
        fake_http.delete = AsyncMock()
        fake_http.aclose = AsyncMock()
        client._client = fake_http

        hosts = await client.get_hosts()
        self.assertEqual(len(hosts), 1)
        self.assertEqual(login_calls, 2)
        await client.close()

    async def test_vmware_provider_full_inventory_network_and_perf_collection(self):
        provider = VMwareProvider(
            endpoint="https://vcenter.corp.local",
            username="readonly@vsphere.local",
            password="secret",
        )

        # Mock REST Client methods cleanly
        provider.client.login = AsyncMock(return_value="sess-123")
        provider.client.get_hosts = AsyncMock(
            return_value=[{"host": "host-10", "name": "esxi-prod-01.corp.local", "connection_state": "CONNECTED", "power_state": "POWERED_ON"}]
        )
        provider.client.get_vms = AsyncMock(
            return_value=[{"vm": "vm-101", "name": "api-node-01", "power_state": "POWERED_ON", "cpu_count": 4, "memory_size_MiB": 8192}]
        )
        provider.client.get_vm_details = AsyncMock(
            return_value={
                "name": "api-node-01",
                "cpu": {"count": 4},
                "memory": {"size_MiB": 8192},
                "disks": {"2000": {"capacity": 120 * 1024 * 1024 * 1024}},
            }
        )
        provider.client.get_vm_guest_identity = AsyncMock(
            return_value={"ip_address": "10.40.1.12", "full_name": "Red Hat Enterprise Linux 9 (64-bit)"}
        )
        provider.client.get_datastores = AsyncMock(
            return_value=[{"datastore": "datastore-20", "name": "vsan-prod-01", "type": "vSAN", "capacity": 1000, "free_space": 250}]
        )
        provider.client.get_datastore_details = AsyncMock(
            return_value={"accessible": True, "multiple_host_access": True}
        )
        provider.client.get_networks = AsyncMock(
            return_value=[{"network": "network-30", "name": "VM-Prod-VLAN100", "type": "DISTRIBUTED_PORTGROUP"}]
        )

        # Mock SOAP /sdk responses for PropertyCollector & PerfManager
        async def mock_soap_post(path, content=b"", headers=None):
            action = (headers or {}).get("SOAPAction", "")
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {"set-cookie": "vmware_soap_session=abc; Path=/"}
            if "RetrieveServiceContent" in action:
                resp.text = SOAP_SERVICE_CONTENT
            elif "Login" in action:
                resp.text = SOAP_LOGIN_RESP
            elif "QueryPerfCounterByLevel" in action:
                resp.text = SOAP_COUNTERS_RESP
            elif "RetrievePropertiesEx" in action:
                resp.text = SOAP_HOST_PROPS if b"HostSystem" in content else SOAP_VM_PROPS
            elif "QueryPerf" in action:
                resp.text = SOAP_HOST_PERF if b"HostSystem" in content else SOAP_VM_PERF
            else:
                resp.text = SOAP_LOGIN_RESP
            return resp

        mock_perf_http = MagicMock()
        mock_perf_http.is_closed = False
        mock_perf_http.post = AsyncMock(side_effect=mock_soap_post)
        mock_perf_http.aclose = AsyncMock()
        provider.perf_collector._client = mock_perf_http

        hosts = await provider.discover_hosts()
        self.assertEqual(len(hosts), 1)
        self.assertEqual(hosts[0].cpu_cores, 64)
        self.assertEqual(hosts[0].hardware_vendor, "Dell Inc.")
        self.assertEqual(hosts[0].cpu_utilization_pct, 42.5)
        self.assertEqual(hosts[0].memory_utilization_pct, 68.2)

        vms = await provider.discover_virtual_machines()
        self.assertEqual(len(vms), 1)
        self.assertEqual(vms[0].host_resource_id, "host-10")
        self.assertEqual(vms[0].host_name, "esxi-prod-01.corp.local")
        self.assertEqual(vms[0].ip_address, "10.40.1.12")
        self.assertEqual(vms[0].disk_bytes, 120 * 1024 * 1024 * 1024)
        self.assertEqual(vms[0].datastore_resource_ids, ["datastore-20"])

        nets = await provider.discover_network_devices()
        self.assertEqual(len(nets), 1)
        self.assertEqual(nets[0].device_type, "Distributed Switch Portgroup")

        # Refresh metrics cleanly (ensure -1 counter for vm-101 mem stays omitted/None rather than fabricated)
        provider._last_bundle = None
        samples = await provider.collect_metrics()
        host_cpu = [s for s in samples if s.resource_id == "host-10" and s.metric == "cpu_utilization"]
        self.assertEqual(host_cpu[0].value, 42.5)
        vm_cpu = [s for s in samples if s.resource_id == "vm-101" and s.metric == "cpu_utilization"]
        self.assertEqual(vm_cpu[0].value, 31.2)
        vm_mem = [s for s in samples if s.resource_id == "vm-101" and s.metric == "memory_utilization"]
        self.assertEqual(vm_mem, [])  # Never fabricates values when vSphere reports -1 / unsupported
        ds_util = [s for s in samples if s.resource_id == "datastore-20" and s.metric == "storage_utilization"]
        self.assertEqual(ds_util[0].value, 75.0)

        await provider.close()

    async def test_vmware_rest_only_fallback_does_not_fabricate_metrics(self):
        provider = VMwareProvider(endpoint="https://vcenter-rest-only.corp.local")
        provider.client.get_hosts = AsyncMock(return_value=[{"host": "host-1", "name": "esxi-rest-only"}])
        provider.client.get_vms = AsyncMock(return_value=[{"vm": "vm-1", "name": "vm-rest-only"}])
        provider.client.get_datastores = AsyncMock(return_value=[])
        provider.perf_collector.login = AsyncMock(side_effect=RuntimeError("SOAP /sdk unavailable"))

        samples = await provider.collect_metrics()
        self.assertEqual(samples, [])
        await provider.close()


if __name__ == "__main__":
    unittest.main()
