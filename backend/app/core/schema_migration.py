"""Safe, idempotent schema alignment utility for legacy pre-Phase-7 SQLite databases.

This utility ensures existing local SQLite databases created prior to Alembic
adoption receive every missing table, column, and index from `001_phase7_baseline`
without dropping data, and only records `001_phase7_baseline` in `alembic_version`
after verifying that the full baseline schema is physically present, then executes
`alembic upgrade head` to apply `002_phase8_updates`.
"""
from __future__ import annotations

import os
import sqlite3
from typing import Dict, List, Set, Tuple

from alembic import command
from alembic.config import Config

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PHASE7_MISSING_COLUMNS: Dict[str, List[Tuple[str, str]]] = {
    "physical_servers": [
        ("provider_resource_id", "VARCHAR(120)"),
        ("last_sync_at", "DATETIME"),
    ],
    "virtual_machines": [
        ("provider_resource_id", "VARCHAR(120)"),
        ("last_sync_at", "DATETIME"),
    ],
    "datastores": [
        ("provider_resource_id", "VARCHAR(120)"),
        ("last_sync_at", "DATETIME"),
    ],
    "alerts": [
        ("dedup_key", "VARCHAR(120)"),
        ("metric_name", "VARCHAR(64)"),
        ("observed_value", "FLOAT"),
        ("threshold_value", "FLOAT"),
        ("resolved_at", "DATETIME"),
    ],
    "metric_samples": [
        ("provider", "VARCHAR(32)"),
        ("resource_id", "VARCHAR(120)"),
        ("resource_type", "VARCHAR(32)"),
        ("collected_at", "DATETIME"),
        ("metadata_json", "TEXT"),
    ],
}

PHASE7_INDEXES: List[Tuple[str, str, str]] = [
    ("ix_physical_servers_provider_res_id", "physical_servers", "provider_resource_id"),
    ("ix_virtual_machines_provider_res_id", "virtual_machines", "provider_resource_id"),
    ("ix_datastores_provider_res_id", "datastores", "provider_resource_id"),
    ("ix_alerts_dedup_key", "alerts", "dedup_key"),
    ("ix_metric_samples_provider", "metric_samples", "provider"),
    ("ix_metric_samples_resource_id", "metric_samples", "resource_id"),
    ("ix_metric_samples_resource_type", "metric_samples", "resource_type"),
    ("ix_metric_samples_metric_recorded_at", "metric_samples", "metric, recorded_at"),
    ("ix_metric_samples_source_recorded_at", "metric_samples", "source, recorded_at"),
    ("ix_metric_samples_res_type_res_id", "metric_samples", "resource_type, resource_id"),
]


def _get_tables(conn: sqlite3.Connection) -> Set[str]:
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return {row[0] for row in cur.fetchall()}


def _get_columns(conn: sqlite3.Connection, table: str) -> Set[str]:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def align_legacy_sqlite_to_phase7_and_upgrade(sqlite_path: str) -> Dict[str, object]:
    """Align a legacy SQLite DB to Phase 7 baseline (if needed) and run `alembic upgrade head`."""
    if not os.path.exists(sqlite_path):
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")

    conn = sqlite3.connect(sqlite_path)
    try:
        tables = _get_tables(conn)
        applied_ddl: List[str] = []

        if "alembic_version" not in tables and "roles" in tables:
            # 1. Create infrastructure_connections if absent
            if "infrastructure_connections" not in tables:
                conn.execute(
                    """
                    CREATE TABLE infrastructure_connections (
                        id INTEGER NOT NULL PRIMARY KEY,
                        connection_id VARCHAR(32) NOT NULL UNIQUE,
                        provider_type VARCHAR(32) NOT NULL DEFAULT 'vmware',
                        name VARCHAR(120) NOT NULL,
                        endpoint VARCHAR(255) NOT NULL,
                        port INTEGER NOT NULL DEFAULT 443,
                        username VARCHAR(120),
                        password_encrypted VARCHAR(512),
                        verify_ssl BOOLEAN NOT NULL DEFAULT 1,
                        enabled BOOLEAN NOT NULL DEFAULT 1,
                        status VARCHAR(32) NOT NULL DEFAULT 'configured',
                        last_sync_at DATETIME,
                        last_error TEXT,
                        last_error_at DATETIME,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS ix_infrastructure_connections_id ON infrastructure_connections (id)"
                )
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_infrastructure_connections_connection_id ON infrastructure_connections (connection_id)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS ix_infrastructure_connections_provider_type ON infrastructure_connections (provider_type)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS ix_infrastructure_connections_status ON infrastructure_connections (status)"
                )
                applied_ddl.append("CREATE TABLE infrastructure_connections")

            # 2. Add missing Phase 7 columns to existing tables
            for table_name, col_defs in PHASE7_MISSING_COLUMNS.items():
                if table_name not in tables:
                    continue
                existing_cols = _get_columns(conn, table_name)
                for col_name, col_type in col_defs:
                    if col_name not in existing_cols:
                        conn.execute(
                            f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"
                        )
                        applied_ddl.append(f"ALTER TABLE {table_name} ADD COLUMN {col_name}")

            # 3. Create missing Phase 7 indexes
            for idx_name, table_name, cols in PHASE7_INDEXES:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table_name} ({cols})"
                )

            # 4. Verify all baseline tables & columns exist before recording 001_phase7_baseline
            refreshed_tables = _get_tables(conn)
            expected_tables = {
                "roles",
                "users",
                "refresh_tokens",
                "physical_servers",
                "virtual_machines",
                "datastores",
                "network_devices",
                "alerts",
                "metric_samples",
                "inventory_items",
                "infrastructure_connections",
            }
            missing_tables = expected_tables - refreshed_tables
            if missing_tables:
                raise RuntimeError(f"Missing Phase 7 baseline tables after DDL: {missing_tables}")

            for table_name, col_defs in PHASE7_MISSING_COLUMNS.items():
                actual_cols = _get_columns(conn, table_name)
                missing_cols = {c[0] for c in col_defs} - actual_cols
                if missing_cols:
                    raise RuntimeError(
                        f"Missing columns in {table_name} after DDL: {missing_cols}"
                    )

            conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
            conn.execute("INSERT INTO alembic_version (version_num) VALUES ('001_phase7_baseline')")
            conn.commit()
    finally:
        conn.close()

    # 5. Execute real Alembic migration to head (applies 002_phase8_updates cleanly)
    norm_path = os.path.abspath(sqlite_path).replace("\\", "/")
    db_url = f"sqlite+aiosqlite:///{norm_path}"
    alembic_cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_cfg.set_main_option(
        "script_location", os.path.join(BACKEND_DIR, "alembic").replace("\\", "/")
    )
    command.upgrade(alembic_cfg, "head")

    conn2 = sqlite3.connect(sqlite_path)
    try:
        cur = conn2.execute("SELECT version_num FROM alembic_version")
        rev = [r[0] for r in cur.fetchall()]
        tables_final = sorted(_get_tables(conn2))
    finally:
        conn2.close()

    return {
        "applied_legacy_ddl": applied_ddl,
        "alembic_version": rev,
        "tables": tables_final,
    }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Safely align legacy SQLite DB to current Alembic head.")
    parser.add_argument(
        "--db",
        default=os.path.join(BACKEND_DIR, "cloudaxis.db"),
        help="Path to SQLite database file",
    )
    args = parser.parse_args()
    summary = align_legacy_sqlite_to_phase7_and_upgrade(args.db)
    print(json.dumps(summary, indent=2))
