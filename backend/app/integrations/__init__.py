"""Infrastructure integration adapters and registry package."""
from __future__ import annotations

from app.integrations.base import BaseInfrastructureProvider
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
from app.integrations.schemas import (
    ConnectionTestResult,
    DiscoveredDatastore,
    DiscoveredHost,
    DiscoveredNetworkDevice,
    DiscoveredVM,
    NormalizedMetricSample,
    ResourceStatus,
)
from app.integrations.vmware.provider import VMwareProvider

__all__ = [
    "BaseInfrastructureProvider",
    "InfrastructureProviderError",
    "ProviderAuthError",
    "ProviderConnectionError",
    "ProviderSSLError",
    "ProviderTimeoutError",
    "MockInfrastructureProvider",
    "VMwareProvider",
    "ProviderRegistry",
    "encrypt_secret",
    "decrypt_secret",
    "ConnectionTestResult",
    "DiscoveredHost",
    "DiscoveredNetworkDevice",
    "DiscoveredVM",
    "DiscoveredDatastore",
    "NormalizedMetricSample",
    "ResourceStatus",
]
