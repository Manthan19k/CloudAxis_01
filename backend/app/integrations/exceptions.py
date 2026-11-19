"""Domain exceptions for infrastructure integrations."""
from __future__ import annotations


class InfrastructureProviderError(Exception):
    """Base class for infrastructure provider errors."""

    def __init__(self, message: str, provider: str = "unknown"):
        super().__init__(message)
        self.message = message
        self.provider = provider


class ProviderConnectionError(InfrastructureProviderError):
    """Raised when connecting to the provider network endpoint fails."""
    pass


class ProviderAuthError(InfrastructureProviderError):
    """Raised when provider authentication fails."""
    pass


class ProviderTimeoutError(InfrastructureProviderError):
    """Raised when an operation to the provider times out."""
    pass


class ProviderSSLError(InfrastructureProviderError):
    """Raised when TLS/SSL certificate validation fails."""
    pass


class ProviderResourceNotFoundError(InfrastructureProviderError):
    """Raised when a requested resource does not exist on the provider."""
    pass

