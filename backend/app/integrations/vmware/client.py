"""VMware vSphere REST API Client.

Strictly read-only operations for discovering hosts, virtual machines, and datastores.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
import httpx

from app.integrations.vmware.exceptions import (
    VMwareAuthError,
    VMwareConnectionError,
    VMwareSSLError,
    VMwareTimeoutError,
)

logger = logging.getLogger("cloudaxis.integrations.vmware")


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
        # Normalize endpoint URL
        clean_host = host.strip()
        if not clean_host.startswith("http://") and not clean_host.startswith("https://"):
            scheme = "https"
            clean_host = f"{scheme}://{clean_host}"

        # Strip trailing slash
        clean_host = clean_host.rstrip("/")
        if f":{port}" not in clean_host and port not in (80, 443):
            clean_host = f"{clean_host}:{port}"

        self.base_url = clean_host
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

            # vCenter returns the session ID as a JSON string token or raw string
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
        # Enforce read-only constraint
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
                # Session expired, re-login once
                logger.info("vSphere session expired, re-authenticating...")
                await self.login()
                headers["vmware-api-session-id"] = self._session_id
                response = await client.request(method, path, headers=headers, **kwargs)

            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException as e:
            raise VMwareTimeoutError(f"vSphere request timed out on {path}: {e}") from e
        except (httpx.ConnectError, httpx.NetworkError) as e:
            raise VMwareConnectionError(f"vSphere connection error on {path}: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise VMwareAuthError(f"vSphere unauthorized access on {path}: {e}") from e
            raise VMwareConnectionError(f"vSphere HTTP error {e.response.status_code} on {path}: {e}") from e

    async def get_hosts(self) -> List[Dict[str, Any]]:
        """Retrieve list of ESXi hosts from /api/vcenter/host."""
        data = await self._request("GET", "/api/vcenter/host")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "value" in data:
            return data["value"]
        return []

    async def get_vms(self) -> List[Dict[str, Any]]:
        """Retrieve list of virtual machines from /api/vcenter/vm."""
        data = await self._request("GET", "/api/vcenter/vm")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "value" in data:
            return data["value"]
        return []

    async def get_datastores(self) -> List[Dict[str, Any]]:
        """Retrieve list of datastores from /api/vcenter/datastore."""
        data = await self._request("GET", "/api/vcenter/datastore")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "value" in data:
            return data["value"]
        return []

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

