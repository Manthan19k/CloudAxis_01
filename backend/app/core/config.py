"""Centralised configuration loaded from environment variables."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Union

from pydantic import Field, PostgresDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB_FILE = os.path.join(BACKEND_DIR, "cloudaxis.db").replace("\\", "/")
DEFAULT_SQLITE_URL = f"sqlite+aiosqlite:///{DEFAULT_DB_FILE}"
DEFAULT_DEV_SECRET = "super-secret-key-change-me-in-production"
INSECURE_SECRETS = {
    DEFAULT_DEV_SECRET,
    "secret",
    "changeme",
    "password",
    "supersecret",
    "",
}


class Settings(BaseSettings):
    """Application settings sourced from the environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=os.path.join(BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application -------------------------------------------------------
    PROJECT_NAME: str = "CloudAxis Enterprise Infrastructure Intelligence Platform"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    app_name: str = "CloudAxis Enterprise Infrastructure Intelligence Platform"
    app_version: str = "1.0.0"
    environment: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="APP_DEBUG")

    # --- Database ----------------------------------------------------------
    database_url: str = Field(
        default=DEFAULT_SQLITE_URL,
        alias="DATABASE_URL",
    )
    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")
    db_pool_timeout: int = Field(default=30, alias="DB_POOL_TIMEOUT")
    db_pool_recycle: int = Field(default=3600, alias="DB_POOL_RECYCLE")

    @field_validator("database_url", mode="after")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if not v:
            return DEFAULT_SQLITE_URL
        # If relative sqlite URL or pointing to cloudaxis.db, ensure it points to backend/cloudaxis.db
        if "sqlite" in v and ("./cloudaxis.db" in v or v.endswith("/cloudaxis.db") or v.endswith("\\cloudaxis.db")):
            return DEFAULT_SQLITE_URL
        return v

    # --- Security ----------------------------------------------------------
    secret_key: str = Field(default=DEFAULT_DEV_SECRET, alias="SECRET_KEY")
    credentials_secret_key: str = Field(default="", alias="CREDENTIALS_SECRET_KEY")
    access_token_expire_minutes: int = Field(default=30, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")
    algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        env = (self.environment or "development").strip().lower()
        is_production = env in ("production", "prod", "staging")
        secret = self.secret_key or ""
        is_insecure = secret in INSECURE_SECRETS or len(secret) < 32
        if is_production and is_insecure:
            raise ValueError(
                "Insecure or missing SECRET_KEY in production environment. "
                "A strong, unique SECRET_KEY (at least 32 characters) must be configured."
            )
        return self

    # --- CORS --------------------------------------------------------------
    BACKEND_CORS_ORIGINS: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173", "http://localhost:8080"],
        alias="BACKEND_CORS_ORIGINS",
    )
    allowed_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173", "http://localhost:8080"],
        alias="ALLOWED_ORIGINS",
    )

    # --- Frontend ----------------------------------------------------------
    frontend_url: str = Field(default="http://localhost:3000", alias="FRONTEND_URL")

    # --- Rate limiting -----------------------------------------------------
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    rate_limit_requests: int = Field(default=120, alias="RATE_LIMIT_REQUESTS")
    rate_limit_window_seconds: int = Field(default=60, alias="RATE_LIMIT_WINDOW_SECONDS")

    # --- Demo / seeding ----------------------------------------------------
    seed_on_startup: bool = Field(default=False, alias="SEED_ON_STARTUP")

    # --- VMware & Infrastructure Telemetry ---------------------------------
    simulation_enabled: bool = Field(default=True, alias="SIMULATION_ENABLED")
    simulation_interval_seconds: int = Field(default=60, alias="SIMULATION_INTERVAL_SECONDS")
    vmware_enabled: bool = Field(default=False, alias="VMWARE_ENABLED")
    vmware_host: str = Field(default="", alias="VMWARE_HOST")
    vmware_port: int = Field(default=443, alias="VMWARE_PORT")
    vmware_username: str = Field(default="", alias="VMWARE_USERNAME")
    vmware_password: str = Field(default="", alias="VMWARE_PASSWORD")
    vmware_verify_ssl: bool = Field(default=True, alias="VMWARE_VERIFY_SSL")
    vmware_collection_interval: int = Field(default=60, alias="VMWARE_COLLECTION_INTERVAL")
    alert_cpu_threshold: float = Field(default=85.0, alias="ALERT_CPU_THRESHOLD")
    alert_memory_threshold: float = Field(default=90.0, alias="ALERT_MEMORY_THRESHOLD")
    alert_storage_threshold: float = Field(default=85.0, alias="ALERT_STORAGE_THRESHOLD")
    telemetry_retention_days: int = Field(default=30, alias="TELEMETRY_RETENTION_DAYS")

    @property
    def alert_thresholds(self) -> dict[str, float]:
        return {
            "cpu_utilization": self.alert_cpu_threshold,
            "memory_utilization": self.alert_memory_threshold,
            "storage_utilization": self.alert_storage_threshold,
        }

    @property
    def allowed_origins_list(self) -> List[str]:
        origins = self.BACKEND_CORS_ORIGINS or self.allowed_origins
        if isinstance(origins, str):
            return [o.strip() for o in origins.split(",") if o.strip()]
        return list(origins)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

