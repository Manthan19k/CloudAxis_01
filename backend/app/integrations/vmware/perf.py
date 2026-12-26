"""Read-only vSphere Web Services (/sdk) PropertyCollector & PerfManager client.

Strictly restricted to read-only SOAP inspection and performance counter queries.
No power operations, reconfiguration, provisioning, or write methods are permitted.
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

import httpx

from app.integrations.vmware.client import normalize_vcenter_base_url
from app.integrations.vmware.exceptions import (
    VMwareAuthError,
    VMwareConnectionError,
    VMwareSSLError,
    VMwareTimeoutError,
)
from app.integrations.vmware.schemas import PerfCounterSeries, VMwareEnrichmentBundle

logger = logging.getLogger("cloudaxis.integrations.vmware.perf")

# Strictly allowlisted read-only vSphere SOAP methods
READ_ONLY_SOAP_METHODS = frozenset(
    {
        "RetrieveServiceContent",
        "Login",
        "Logout",
        "CreateContainerView",
        "DestroyView",
        "RetrievePropertiesEx",
        "QueryPerfCounterByLevel",
        "QueryAvailablePerfMetric",
        "QueryPerf",
    }
)

SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
VIM_NS = "urn:vim25"

# Target vSphere PerfManager counter names (mapped cleanly to CloudAxis metrics)
TARGET_COUNTERS = {
    "cpu.usage.average": "cpu",
    "mem.usage.average": "mem",
    "net.usage.average": "net",
    "disk.usage.average": "disk_kbps",
    "disk.commandsAveraged.average": "disk_iops",
}


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _safe_parse_xml(xml_text: str) -> ET.Element:
    """Safely parse SOAP XML while rejecting DOCTYPE/ENTITY declarations."""
    upper = xml_text[:2048].upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("Unsafe XML response rejected (DOCTYPE/ENTITY prohibited)")
    return ET.fromstring(xml_text)


def _find_first_text(elem: ET.Element, target_tag: str) -> Optional[str]:
    for node in elem.iter():
        if _strip_ns(node.tag) == target_tag and node.text is not None:
            return node.text.strip()
    return None


def _soap_envelope(body_inner: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soapenv:Envelope xmlns:soapenv="{SOAP_ENV_NS}" xmlns:vim="{VIM_NS}">'
        "<soapenv:Header/>"
        f"<soapenv:Body>{body_inner}</soapenv:Body>"
        "</soapenv:Envelope>"
    )


class VMwarePerfCollector:
    """Read-only vSphere /sdk collector for Host/VM hardware properties & PerfManager counters."""

    def __init__(
        self,
        host: str,
        port: int = 443,
        username: Optional[str] = None,
        password: Optional[str] = None,
        verify_ssl: bool = True,
        timeout: float = 15.0,
    ):
        self.base_url = normalize_vcenter_base_url(host, port)
        self.username = username or ""
        self.password = password or ""
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
        self._session_cookie: Optional[str] = None
        self._service_content: Dict[str, str] = {}

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                verify=self.verify_ssl,
                timeout=httpx.Timeout(self.timeout, connect=10.0),
                headers={
                    "Content-Type": "text/xml; charset=utf-8",
                    "User-Agent": "CloudAxis-PerfCollector/1.0",
                },
            )
        return self._client

    async def _soap_call(self, action: str, body_xml: str) -> ET.Element:
        """Execute an allowlisted read-only SOAP /sdk call."""
        if action not in READ_ONLY_SOAP_METHODS:
            raise ValueError(f"Write or unapproved SOAP action '{action}' is forbidden in read-only VMwarePerfCollector")

        client = await self._get_client()
        envelope = _soap_envelope(body_xml)
        headers = {"SOAPAction": f'"{VIM_NS}/{action}"'}
        if self._session_cookie:
            headers["Cookie"] = self._session_cookie

        try:
            resp = await client.post("/sdk", content=envelope.encode("utf-8"), headers=headers)
            set_cookie = resp.headers.get("set-cookie")
            if set_cookie and not self._session_cookie:
                self._session_cookie = set_cookie.split(";", 1)[0]
            if resp.status_code in (401, 403):
                raise VMwareAuthError(f"vSphere SOAP authentication failed on {action}: HTTP {resp.status_code}")
            resp.raise_for_status()
            root = _safe_parse_xml(resp.text)
            # Check for SOAP Fault
            for node in root.iter():
                if _strip_ns(node.tag) == "Fault":
                    fault_msg = _find_first_text(node, "faultstring") or "Unknown vSphere SOAP fault"
                    if "InvalidLogin" in fault_msg or "NotAuthenticated" in fault_msg:
                        raise VMwareAuthError(f"vSphere SOAP login error: {fault_msg}")
                    raise VMwareConnectionError(f"vSphere SOAP fault on {action}: {fault_msg}")
            return root
        except httpx.TimeoutException as e:
            raise VMwareTimeoutError(f"vSphere SOAP timeout on {action}: {e}") from e
        except (httpx.ConnectError, httpx.NetworkError) as e:
            msg = str(e)
            if "CERTIFICATE_VERIFY_FAILED" in msg or "certificate verify failed" in msg:
                raise VMwareSSLError(f"vSphere SOAP SSL error: {e}") from e
            raise VMwareConnectionError(f"vSphere SOAP connection error on {action}: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise VMwareAuthError(f"vSphere SOAP unauthorized on {action}: {e}") from e
            raise VMwareConnectionError(f"vSphere SOAP HTTP {e.response.status_code} on {action}: {e}") from e

    async def login(self) -> Dict[str, str]:
        """Retrieve ServiceContent and authenticate read-only SOAP session."""
        sc_body = (
            "<vim:RetrieveServiceContent>"
            '<vim:_this type="ServiceInstance">ServiceInstance</vim:_this>'
            "</vim:RetrieveServiceContent>"
        )
        sc_root = await self._soap_call("RetrieveServiceContent", sc_body)

        sc: Dict[str, str] = {}
        for key in ("sessionManager", "propertyCollector", "perfManager", "viewManager", "rootFolder"):
            val = _find_first_text(sc_root, key)
            if val:
                sc[key] = val
        self._service_content = sc

        sm_id = sc.get("sessionManager", "SessionManager")
        login_body = (
            "<vim:Login>"
            f'<vim:_this type="SessionManager">{escape(sm_id)}</vim:_this>'
            f"<vim:userName>{escape(self.username)}</vim:userName>"
            f"<vim:password>{escape(self.password)}</vim:password>"
            "</vim:Login>"
        )
        await self._soap_call("Login", login_body)
        return sc

    async def logout(self) -> None:
        if not self._session_cookie or not self._service_content:
            return
        try:
            sm_id = self._service_content.get("sessionManager", "SessionManager")
            await self._soap_call(
                "Logout",
                f'<vim:Logout><vim:_this type="SessionManager">{escape(sm_id)}</vim:_this></vim:Logout>',
            )
        except Exception:
            pass
        finally:
            self._session_cookie = None

    async def close(self) -> None:
        await self.logout()
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def get_counter_id_map(self) -> Dict[str, int]:
        """Query PerfManager counter definitions (level 1/2) and map target full names to counterId."""
        pm_id = self._service_content.get("perfManager", "PerfManager")
        body = (
            "<vim:QueryPerfCounterByLevel>"
            f'<vim:_this type="PerformanceManager">{escape(pm_id)}</vim:_this>'
            "<vim:level>2</vim:level>"
            "</vim:QueryPerfCounterByLevel>"
        )
        root = await self._soap_call("QueryPerfCounterByLevel", body)

        counter_map: Dict[str, int] = {}
        for item in root.iter():
            if _strip_ns(item.tag) != "returnval":
                continue
            key_text = None
            group_key = None
            name_key = None
            rollup_key = None
            for child in item.iter():
                tag = _strip_ns(child.tag)
                if tag == "key" and child.text and key_text is None:
                    key_text = child.text.strip()
                elif tag == "groupInfo":
                    group_key = _find_first_text(child, "key")
                elif tag == "nameInfo":
                    name_key = _find_first_text(child, "key")
                elif tag == "rollupType" and child.text:
                    rollup_key = child.text.strip()
            if key_text and group_key and name_key and rollup_key:
                full_name = f"{group_key}.{name_key}.{rollup_key}"
                if full_name in TARGET_COUNTERS:
                    try:
                        counter_map[full_name] = int(key_text)
                    except ValueError:
                        pass
        return counter_map

    async def retrieve_entity_properties(
        self,
        entity_type: str,
        entity_ids: List[str],
        path_set: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        """Retrieve requested read-only properties for explicit HostSystem / VirtualMachine MOR IDs."""
        if not entity_ids:
            return {}
        pc_id = self._service_content.get("propertyCollector", "propertyCollector")
        paths_xml = "".join(f"<vim:pathSet>{escape(p)}</vim:pathSet>" for p in path_set)
        objs_xml = "".join(
            f'<vim:objectSet><vim:obj type="{escape(entity_type)}">{escape(eid)}</vim:obj></vim:objectSet>'
            for eid in entity_ids
        )
        body = (
            "<vim:RetrievePropertiesEx>"
            f'<vim:_this type="PropertyCollector">{escape(pc_id)}</vim:_this>'
            "<vim:specSet>"
            f"<vim:propSet><vim:type>{escape(entity_type)}</vim:type>{paths_xml}</vim:propSet>"
            f"{objs_xml}"
            "</vim:specSet>"
            "<vim:options/>"
            "</vim:RetrievePropertiesEx>"
        )
        root = await self._soap_call("RetrievePropertiesEx", body)

        results: Dict[str, Dict[str, Any]] = {}
        for obj_node in root.iter():
            if _strip_ns(obj_node.tag) != "objects":
                continue
            eid = _find_first_text(obj_node, "obj")
            if not eid:
                continue
            props: Dict[str, Any] = results.setdefault(eid, {})
            for prop in obj_node:
                if _strip_ns(prop.tag) != "propSet":
                    continue
                name = _find_first_text(prop, "name")
                if not name:
                    continue
                val_node = next((c for c in prop if _strip_ns(c.tag) == "val"), None)
                if val_node is None:
                    continue
                # Extract scalar or list-of-MOR values cleanly
                children = list(val_node)
                if not children:
                    if val_node.text is not None:
                        props[name] = val_node.text.strip()
                else:
                    mor_vals = [
                        c.text.strip()
                        for c in val_node.iter()
                        if _strip_ns(c.tag) in ("ManagedObjectReference", "value", "ipAddress") and c.text
                    ]
                    if mor_vals:
                        props[name] = mor_vals
                    elif val_node.text:
                        props[name] = val_node.text.strip()
        return results

    async def query_perf_for_entities(
        self,
        entity_type: str,
        entity_ids: List[str],
        counter_id_map: Dict[str, int],
        interval_id: int = 20,
    ) -> Dict[str, PerfCounterSeries]:
        """Query PerformanceManager real-time counters for HostSystem or VirtualMachine MOR IDs."""
        if not entity_ids or not counter_id_map:
            return {}
        pm_id = self._service_content.get("perfManager", "PerfManager")
        id_to_full = {cid: fname for fname, cid in counter_id_map.items()}
        metrics_xml = "".join(
            f"<vim:metricId><vim:counterId>{cid}</vim:counterId><vim:instance/></vim:metricId>"
            for cid in counter_id_map.values()
        )
        specs_xml = "".join(
            "<vim:querySpec>"
            f'<vim:entity type="{escape(entity_type)}">{escape(eid)}</vim:entity>'
            "<vim:maxSample>1</vim:maxSample>"
            f"{metrics_xml}"
            f"<vim:intervalId>{int(interval_id)}</vim:intervalId>"
            "</vim:querySpec>"
            for eid in entity_ids
        )
        body = (
            "<vim:QueryPerf>"
            f'<vim:_this type="PerformanceManager">{escape(pm_id)}</vim:_this>'
            f"{specs_xml}"
            "</vim:QueryPerf>"
        )
        root = await self._soap_call("QueryPerf", body)

        series_map: Dict[str, PerfCounterSeries] = {}
        for rv in root.iter():
            if _strip_ns(rv.tag) != "returnval":
                continue
            eid = _find_first_text(rv, "entity")
            if not eid:
                continue
            series = series_map.setdefault(
                eid,
                PerfCounterSeries(entity_type=entity_type, entity_id=eid),
            )
            for val_node in rv:
                if _strip_ns(val_node.tag) != "value":
                    continue
                cid_text = _find_first_text(val_node, "counterId")
                raw_val_text = _find_first_text(val_node, "value")
                if not cid_text or raw_val_text is None:
                    continue
                try:
                    cid = int(cid_text)
                    # QueryPerf can return comma-separated sample values; take newest non-negative
                    samples = [float(x) for x in raw_val_text.split(",") if x.strip()]
                    if not samples:
                        continue
                    latest = samples[-1]
                    if latest < 0:
                        # vSphere uses -1 for unavailable/no counter reading — preserve None
                        continue
                except ValueError:
                    continue

                fname = id_to_full.get(cid)
                if not fname:
                    continue
                metric_role = TARGET_COUNTERS.get(fname)
                if metric_role == "cpu":
                    # cpu.usage.average is in hundredths of a percent (0..10000 -> 0..100%)
                    series.cpu_usage_pct = round(min(100.0, max(0.0, latest / 100.0)), 2)
                elif metric_role == "mem":
                    series.memory_usage_pct = round(min(100.0, max(0.0, latest / 100.0)), 2)
                elif metric_role == "net":
                    # net.usage.average is KBps -> convert cleanly to Gbps
                    series.network_throughput_gbps = round(max(0.0, (latest * 8.0) / 1_000_000.0), 4)
                elif metric_role == "disk_kbps":
                    series.disk_throughput_kbps = round(max(0.0, latest), 2)
                elif metric_role == "disk_iops":
                    series.disk_iops = round(max(0.0, latest), 2)

        return series_map

    async def collect_enrichment_and_perf(
        self,
        host_ids: List[str],
        vm_ids: List[str],
    ) -> VMwareEnrichmentBundle:
        """Collect hardware properties and PerfManager telemetry safely with partial-failure resilience."""
        bundle = VMwareEnrichmentBundle()
        try:
            if not self._session_cookie or not self._service_content:
                await self.login()
            counter_map = await self.get_counter_id_map()
            bundle.perf_available = True

            if host_ids:
                try:
                    bundle.host_details = await self.retrieve_entity_properties(
                        "HostSystem",
                        host_ids,
                        [
                            "summary.hardware.numCpuCores",
                            "summary.hardware.cpuMhz",
                            "summary.hardware.memorySize",
                            "summary.hardware.vendor",
                            "summary.hardware.model",
                            "summary.config.product.version",
                            "datastore",
                            "network",
                        ],
                    )
                except Exception as exc:
                    logger.debug(f"HostSystem PropertyCollector unavailable/partial: {exc}")

                if counter_map:
                    try:
                        bundle.host_perf = await self.query_perf_for_entities(
                            "HostSystem", host_ids, counter_map
                        )
                    except Exception as exc:
                        logger.debug(f"HostSystem QueryPerf partial failure: {exc}")

            if vm_ids:
                try:
                    bundle.vm_details = await self.retrieve_entity_properties(
                        "VirtualMachine",
                        vm_ids,
                        [
                            "runtime.host",
                            "guest.guestFullName",
                            "guest.ipAddress",
                            "summary.storage.committed",
                            "summary.storage.uncommitted",
                            "datastore",
                            "network",
                        ],
                    )
                except Exception as exc:
                    logger.debug(f"VirtualMachine PropertyCollector unavailable/partial: {exc}")

                if counter_map:
                    try:
                        bundle.vm_perf = await self.query_perf_for_entities(
                            "VirtualMachine", vm_ids, counter_map
                        )
                    except Exception as exc:
                        logger.debug(f"VirtualMachine QueryPerf partial failure: {exc}")

        except (VMwareAuthError, VMwareSSLError):
            raise
        except Exception as exc:
            bundle.perf_available = False
            bundle.perf_error = str(exc)
            logger.debug(f"vSphere SOAP/PerfManager unavailable; returning REST-only enrichment: {exc}")

        return bundle
