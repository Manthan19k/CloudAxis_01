"""Shared provider / source-mode filtering helpers across repositories and APIs.

Classification rules:
- SIMULATED_PROVIDERS ("mock", "seed"): dynamic Mock provider & seeded demo data.
- LIVE_PROVIDERS ("vmware", "hyperv", "proxmox", "aws", "azure", "gcp"): real infrastructure adapters.
- Unknown, manual ("manual"), or NULL providers are intentionally NOT classified as simulated or live;
  they are returned only when source_mode='all' (or when explicitly queried by provider=<name>).
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import Select

SIMULATED_PROVIDERS = ("mock", "seed")
LIVE_PROVIDERS = ("vmware", "hyperv", "proxmox", "aws", "azure", "gcp")


def normalize_source_mode(source_mode: Optional[str]) -> str:
    """Normalize source mode into 'simulation', 'live', or 'all'."""
    if not source_mode:
        return "all"
    val = source_mode.strip().lower()
    if val in ("simulation", "simulated", "sim", "mock", "seed"):
        return "simulation"
    if val in ("live", "real", "provider", *LIVE_PROVIDERS):
        return "live"
    return "all"


def get_source_badge_label(source_mode: Optional[str]) -> str:
    """Return canonical uppercase UI badge label for normalized source mode."""
    mode = normalize_source_mode(source_mode)
    if mode == "simulation":
        return "SIMULATED DATA"
    if mode == "live":
        return "LIVE INFRASTRUCTURE"
    return "MIXED SOURCES"


def apply_source_filter(
    stmt: Select,
    model,
    *,
    provider: Optional[str] = None,
    source_mode: Optional[str] = None,
) -> Select:
    """Filter a SQLAlchemy Select statement consistently by exact provider or logical source_mode."""
    col = getattr(model, "provider", None)
    if col is None:
        return stmt

    if provider is not None:
        clean_p = provider.strip().lower()
        if clean_p == "simulation":
            return stmt.where(col.in_(SIMULATED_PROVIDERS))
        if clean_p == "live":
            return stmt.where(col.in_(LIVE_PROVIDERS))
        if clean_p != "all" and clean_p != "":
            return stmt.where(col == clean_p)

    mode = normalize_source_mode(source_mode)
    if mode == "simulation":
        return stmt.where(col.in_(SIMULATED_PROVIDERS))
    if mode == "live":
        return stmt.where(col.in_(LIVE_PROVIDERS))

    return stmt
