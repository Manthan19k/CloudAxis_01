"""VMware vSphere specific exceptions."""
from __future__ import annotations

from app.integrations.exceptions import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderSSLError,
    ProviderTimeoutError,
)


class VMwareConnectionError(ProviderConnectionError):
    def __init__(self, message: str):
        super().__init__(message, provider="vmware")


class VMwareAuthError(ProviderAuthError):
    def __init__(self, message: str):
        super().__init__(message, provider="vmware")


class VMwareTimeoutError(ProviderTimeoutError):
    def __init__(self, message: str):
        super().__init__(message, provider="vmware")


class VMwareSSLError(ProviderSSLError):
    def __init__(self, message: str):
        super().__init__(message, provider="vmware")

