"""VMware vSphere REST API Client.

Strictly read-only operations for discovering hosts, virtual machines, datastores,
and networks over the vSphere Automation REST API.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, urlunparse
import httpx

from app.integrations.vmware.exceptions import (
    VMwareAuthError,
    VMwareConnectionError,
    VMwareSSLError,
    VMwareTimeoutError,
)

logger = logging.getLogger("cloudaxis.integrations.vmware")


def normalize_vcenter_base_url(host: str, port: int = 443) -> str:
    """Safely normalize a vCenter host/URL and apply custom port if omitted."""
    clean_host = (host or "").strip()
    if not clean_host.startswith("http://") and not clean_host.startswith("https://"):
        clean_host = f"https://{clean_host}"

    parsed = urlparse(clean_host)
    scheme = parsed.scheme or "https"
    hostname = parsed.hostname or ""
    explicit_port = parsed.port

    if explicit_port is None and port not in (80, 443):
        netloc = f"{hostname}:{port}"
    elif explicit_port is not None:
        netloc = f"{hostname}:{explicit_port}"
    else:
        netloc = hostname

    path = (parsed.path or "").rstrip("/")
    return urlunparse((scheme, netloc, path, "", "", ""))


class VMwareClient:
    """Asynchronous HTTP client for the VMware vSphere / vCenter REST Automation API."""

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
        self.port = port
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self._session_id: Optional[str] = None
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                verify=self.verify_ssl,
                timeout=httpx.Timeout(self.timeout, connect=10.0),
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "User-Agent": "CloudAxis-TelemetryCollector/1.0",
                },
            )
        return self._client

    async def login(self) -> str:
        """Authenticate against /api/session and cache the session token."""
        client = await self._get_client()
        auth = (self.username or "", self.password or "")
        try:
            response = await client.post("/api/session", auth=auth)
            if response.status_code in (401, 403):
                raise VMwareAuthError(
                    f"Authentication failed for VMware endpoint at {self.base_url}: HTTP {response.status_code}"
                )
            response.raise_for_status()

            data = response.json()
            if isinstance(data, str):
                self._session_id = data
            elif isinstance(data, dict) and "value" in data:
                self._session_id = data["value"]
            else:
                self._session_id = str(data)

            return self._session_id
        except httpx.ConnectTimeout as e:
            raise VMwareTimeoutError(f"Connection timeout connecting to vSphere endpoint: {e}") from e
        except httpx.ReadTimeout as e:
            raise VMwareTimeoutError(f"Read timeout waiting for vSphere session response: {e}") from e
        except (httpx.ConnectError, httpx.NetworkError) as e:
            msg = str(e)
            if "CERTIFICATE_VERIFY_FAILED" in msg or "certificate verify failed" in msg:
                raise VMwareSSLError(
                    f"TLS/SSL certificate verification failed for VMware endpoint {self.base_url}. "
                    "Ensure valid CA certificates or explicitly configure certificate trust."
                ) from e
            raise VMwareConnectionError(f"Failed to connect to VMware endpoint {self.base_url}: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise VMwareAuthError(f"VMware authentication failed: {e}") from e
            raise VMwareConnectionError(f"HTTP error during VMware authentication: {e}") from e

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        """Execute an authenticated read-only request."""
        if method.upper() not in ("GET", "HEAD"):
            raise ValueError(f"Write operation '{method}' is forbidden in read-only VMwareClient")

        if not self._session_id:
            await self.login()

        client = await self._get_client()
        headers = kwargs.pop("headers", {})
        headers["vmware-api-session-id"] = self._session_id

        try:
            response = await client.request(method, path, headers=headers, **kwargs)
            if response.status_code == 401:
                logger.info("vSphere session expired, re-authenticating...")
                await self.login()
                headers["vmware-api-session-id"] = self._session_id
                response = await client.request(method, path, headers=headers, **kwargs)

            response.raise_for_status()
            if not getattr(response, "content", b""):
                return {}
            return response.json()
        except httpx.TimeoutException as e:
            raise VMwareTimeoutError(f"vSphere request timed out on {path}: {e}") from e
        except (httpx.ConnectError, httpx.NetworkError) as e:
            msg = str(e)
            if "CERTIFICATE_VERIFY_FAILED" in msg or "certificate verify failed" in msg:
                raise VMwareSSLError(f"TLS/SSL verification failed on {path}: {e}") from e
            raise VMwareConnectionError(f"vSphere connection error on {path}: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise VMwareAuthError(f"vSphere unauthorized access on {path}: {e}") from e
            raise VMwareConnectionError(f"vSphere HTTP error {e.response.status_code} on {path}: {e}") from e

    async def _get_optional(self, path: str) -> Optional[Any]:
        """Execute a GET request where 404/405/501/503 indicates optional unsupported capability."""
        try:
            return await self._request("GET", path)
        except VMwareConnectionError as e:
            msg = str(e)
            if any(f"HTTP error {code}" in msg for code in (400, 404, 405, 501, 503)):
                logger.debug(f"Optional vSphere REST endpoint unavailable ({path}): {e}")
                return None
            raise

    @staticmethod
    def _unwrap_list(data: Any) -> List[Dict[str, Any]]:
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("value"), list):
            return data["value"]
        return []

    @staticmethod
    def _unwrap_obj(data: Any) -> Dict[str, Any]:
        if isinstance(data, dict):
            if isinstance(data.get("value"), dict):
                return data["value"]
            return data
        return {}

    async def get_hosts(self) -> List[Dict[str, Any]]:
        """Retrieve list of ESXi hosts from /api/vcenter/host."""
        return self._unwrap_list(await self._request("GET", "/api/vcenter/host"))

    async def get_vms(self) -> List[Dict[str, Any]]:
        """Retrieve list of virtual machines from /api/vcenter/vm."""
        return self._unwrap_list(await self._request("GET", "/api/vcenter/vm"))

    async def get_vm_details(self, vm_id: str) -> Dict[str, Any]:
        """Retrieve extended VM metadata from /api/vcenter/vm/{vm_id}."""
        data = await self._get_optional(f"/api/vcenter/vm/{vm_id}")
        return self._unwrap_obj(data)

    async def get_vm_guest_identity(self, vm_id: str) -> Dict[str, Any]:
        """Retrieve VMware Tools guest identity (OS & IP) from /api/vcenter/vm/{vm_id}/guest/identity."""
        data = await self._get_optional(f"/api/vcenter/vm/{vm_id}/guest/identity")
        return self._unwrap_obj(data)

    async def get_datastores(self) -> List[Dict[str, Any]]:
        """Retrieve list of datastores from /api/vcenter/datastore."""
        return self._unwrap_list(await self._request("GET", "/api/vcenter/datastore"))

    async def get_datastore_details(self, ds_id: str) -> Dict[str, Any]:
        """Retrieve extended datastore attributes from /api/vcenter/datastore/{ds_id}."""
        data = await self._get_optional(f"/api/vcenter/datastore/{ds_id}")
        return self._unwrap_obj(data)

    async def get_networks(self) -> List[Dict[str, Any]]:
        """Retrieve list of portgroups / networks from /api/vcenter/network."""
        data = await self._get_optional("/api/vcenter/network")
        return self._unwrap_list(data) if data is not None else []

    async def get_clusters(self) -> List[Dict[str, Any]]:
        """Retrieve cluster summaries from /api/vcenter/cluster."""
        data = await self._get_optional("/api/vcenter/cluster")
        return self._unwrap_list(data) if data is not None else []

    async def get_datacenters(self) -> List[Dict[str, Any]]:
        """Retrieve datacenter summaries from /api/vcenter/datacenter."""
        data = await self._get_optional("/api/vcenter/datacenter")
        return self._unwrap_list(data) if data is not None else []

    async def logout(self) -> None:
        """Gracefully terminate session token."""
        if self._session_id and self._client and not self._client.is_closed:
            try:
                headers = {"vmware-api-session-id": self._session_id}
                await self._client.delete("/api/session", headers=headers)
            except Exception:
                pass
            finally:
                self._session_id = None

    async def close(self) -> None:
        await self.logout()
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
