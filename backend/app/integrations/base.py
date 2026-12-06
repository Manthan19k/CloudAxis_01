"""Abstract base interface for infrastructure providers."""
from __future__ import annotations

import abc
from typing import List, Optional

from app.integrations.schemas import (
    ConnectionTestResult,
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredNetworkDevice,
    DiscoveredVM,
    NormalizedMetricSample,
    ResourceStatus,
)


class BaseInfrastructureProvider(abc.ABC):
    """Abstract interface that all infrastructure providers must implement."""

    def __init__(
        self,
        endpoint: str,
        port: int = 443,
        username: Optional[str] = None,
        password: Optional[str] = None,
        verify_ssl: bool = True,
        timeout: float = 15.0,
    ):
        self.endpoint = endpoint
        self.port = port
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.timeout = timeout

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Name of the provider (e.g. 'vmware', 'mock', 'hyperv')."""
        pass

    @abc.abstractmethod
    async def test_connection(self) -> ConnectionTestResult:
        """Validate connectivity and authentication against the provider endpoint."""
        pass

    @abc.abstractmethod
    async def discover_hosts(self) -> List[DiscoveredHost]:
        """Discover physical hosts / hypervisor nodes from the provider."""
        pass

    @abc.abstractmethod
    async def discover_virtual_machines(self) -> List[DiscoveredVM]:
        """Discover virtual machines managed by the provider."""
        pass

    @abc.abstractmethod
    async def discover_datastores(self) -> List[DiscoveredDatastore]:
        """Discover shared storage / datastores accessible on the provider."""
        pass

    async def discover_network_devices(self) -> List[DiscoveredNetworkDevice]:
        """Discover network switches/routers managed by the provider (optional)."""
        return []

    @abc.abstractmethod
    async def collect_metrics(self) -> List[NormalizedMetricSample]:
        """Collect current performance telemetry across discovered resources."""
        pass

    @abc.abstractmethod
    async def get_resource_status(self, resource_id: str, resource_type: str) -> ResourceStatus:
        """Get live availability status of an individual resource."""
        pass

    @abc.abstractmethod
    async def close(self) -> None:
        """Cleanly close sessions, connection pools, and sockets."""
        pass

    async def __aenter__(self) -> "BaseInfrastructureProvider":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

