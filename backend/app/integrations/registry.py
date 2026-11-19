"""Provider registry for discovering and instantiating infrastructure providers."""
from __future__ import annotations

import base64
import hashlib
from typing import Any, Callable, Dict, Optional, Type
from cryptography.fernet import Fernet

from app.core.config import get_settings
from app.integrations.base import BaseInfrastructureProvider
from app.integrations.exceptions import InfrastructureProviderError
from app.integrations.mock import MockInfrastructureProvider
from app.integrations.vmware.provider import VMwareProvider

_PROVIDER_FACTORIES: Dict[str, Type[BaseInfrastructureProvider]] = {
    "vmware": VMwareProvider,
    "mock": MockInfrastructureProvider,
}


def get_cipher(secret_key: Optional[str] = None) -> Fernet:
    """Derive a secure Fernet key from the application secret key."""
    if not secret_key:
        secret_key = get_settings().secret_key
    key = base64.urlsafe_b64encode(hashlib.sha256(secret_key.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(plain_secret: str, secret_key: Optional[str] = None) -> str:
    """Encrypt a sensitive secret (e.g. password or token) at rest."""
    if not plain_secret:
        return ""
    cipher = get_cipher(secret_key)
    return cipher.encrypt(plain_secret.encode("utf-8")).decode("utf-8")


def decrypt_secret(encrypted_secret: str, secret_key: Optional[str] = None) -> str:
    """Decrypt an encrypted secret at rest."""
    if not encrypted_secret:
        return ""
    cipher = get_cipher(secret_key)
    try:
        return cipher.decrypt(encrypted_secret.encode("utf-8")).decode("utf-8")
    except Exception:
        # Fallback if secret was unencrypted
        return encrypted_secret


class ProviderRegistry:
    """Factory and registry for infrastructure provider adapters."""

    @classmethod
    def register(cls, provider_type: str, provider_cls: Type[BaseInfrastructureProvider]) -> None:
        """Register a new provider class."""
        _PROVIDER_FACTORIES[provider_type.strip().lower()] = provider_cls

    @classmethod
    def get_supported_providers(cls) -> list[str]:
        """List all supported provider type keys."""
        return sorted(list(_PROVIDER_FACTORIES.keys()))

    @classmethod
    def create_provider(
        cls,
        provider_type: str,
        endpoint: str,
        port: int = 443,
        username: Optional[str] = None,
        password: Optional[str] = None,
        verify_ssl: bool = True,
        timeout: float = 15.0,
        **kwargs: Any,
    ) -> BaseInfrastructureProvider:
        """Instantiate an infrastructure provider given connection parameters."""
        key = provider_type.strip().lower()
        provider_cls = _PROVIDER_FACTORIES.get(key)
        if not provider_cls:
            raise InfrastructureProviderError(
                f"Unsupported infrastructure provider type '{provider_type}'. "
                f"Supported types: {', '.join(cls.get_supported_providers())}"
            )

        return provider_cls(
            endpoint=endpoint,
            port=port,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
            timeout=timeout,
            **kwargs,
        )

