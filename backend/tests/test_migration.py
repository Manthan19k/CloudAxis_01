"""Automated migration test suite verifying Alembic lifecycle on clean disposable databases."""
import os
import sqlite3
import sys
import tempfile
import unittest

from alembic import command
from alembic.config import Config

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestAlembicMigration(unittest.TestCase):
    def setUp(self):
        self.temp_db_fd, self.temp_db_path = tempfile.mkstemp(suffix=".db", prefix="test_mig_")
        os.close(self.temp_db_fd)
        if os.path.exists(self.temp_db_path):
            os.remove(self.temp_db_path)

        norm_path = self.temp_db_path.replace("\\", "/")
        self.db_url = f"sqlite+aiosqlite:///{norm_path}"
        os.environ["DATABASE_URL"] = self.db_url

        self.ini_path = os.path.join(BACKEND_DIR, "alembic.ini")
        self.alembic_cfg = Config(self.ini_path)
        self.alembic_cfg.set_main_option("sqlalchemy.url", self.db_url)
        self.alembic_cfg.set_main_option(
            "script_location", os.path.join(BACKEND_DIR, "alembic").replace("\\", "/")
        )

    def tearDown(self):
        if os.path.exists(self.temp_db_path):
            try:
                os.remove(self.temp_db_path)
            except OSError:
                pass

    def test_full_migration_lifecycle(self):
        # 1. Upgrade from empty to head
        command.upgrade(self.alembic_cfg, "head")

        conn = sqlite3.connect(self.temp_db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}
        conn.close()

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
            "worker_leases",
            "workspace_settings",
            "report_schedules",
            "resource_links",
            "alembic_version",
        }
        missing = expected_tables - tables
        self.assertEqual(len(missing), 0, f"Missing tables after upgrade: {missing}")

        # Check column structures in infrastructure_connections
        conn = sqlite3.connect(self.temp_db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(infrastructure_connections)")
        conn_cols = {col[1] for col in cursor.fetchall()}
        expected_conn_cols = {
            "id",
            "connection_id",
            "provider_type",
            "name",
            "endpoint",
            "port",
            "username",
            "password_encrypted",
            "verify_ssl",
            "enabled",
            "status",
            "last_sync_at",
            "last_error",
            "last_error_at",
            "created_at",
            "updated_at",
        }
        self.assertTrue(expected_conn_cols.issubset(conn_cols), f"Missing conn cols: {expected_conn_cols - conn_cols}")

        # Check column structures in metric_samples
        cursor.execute("PRAGMA table_info(metric_samples)")
        metric_cols = {col[1] for col in cursor.fetchall()}
        expected_metric_cols = {
            "id",
            "source",
            "metric",
            "value",
            "unit",
            "recorded_at",
            "connection_id",
            "provider",
            "resource_id",
            "resource_type",
            "collected_at",
            "metadata_json",
        }
        self.assertTrue(expected_metric_cols.issubset(metric_cols), f"Missing metric cols: {expected_metric_cols - metric_cols}")

        # Check column structures in alerts
        cursor.execute("PRAGMA table_info(alerts)")
        alert_cols = {col[1] for col in cursor.fetchall()}
        expected_alert_cols = {
            "id",
            "alert_id",
            "severity",
            "title",
            "source",
            "triggered_at",
            "acknowledged",
            "resolved",
            "assignee",
            "connection_id",
            "provider",
            "dedup_key",
            "metric_name",
            "observed_value",
            "threshold_value",
            "resolved_at",
        }
        self.assertTrue(expected_alert_cols.issubset(alert_cols), f"Missing alert cols: {expected_alert_cols - alert_cols}")
        conn.close()

        # 2. Downgrade to base
        command.downgrade(self.alembic_cfg, "base")

        conn = sqlite3.connect(self.temp_db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'alembic_version'")
        tables_after_downgrade = {row[0] for row in cursor.fetchall()}
        conn.close()

        self.assertEqual(
            len(tables_after_downgrade),
            0,
            f"Tables remaining after downgrade: {tables_after_downgrade}",
        )

        # 3. Upgrade back to head (Idempotency)
        command.upgrade(self.alembic_cfg, "head")
        conn = sqlite3.connect(self.temp_db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables_reupgrade = {row[0] for row in cursor.fetchall()}
        conn.close()
        self.assertEqual(len(expected_tables - tables_reupgrade), 0)


if __name__ == "__main__":
    unittest.main()

