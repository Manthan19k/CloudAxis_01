"""Initial Phase 7 baseline migration covering all models and infrastructure integration.

Revision ID: 001_phase7_baseline
Revises:
Create Date: 2026-11-17 12:54:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "001_phase7_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. roles
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_roles_id"), "roles", ["id"], unique=False)
    op.create_index(op.f("ix_roles_name"), "roles", ["name"], unique=True)

    # 2. users
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("department", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_role_id"), "users", ["role_id"], unique=False)

    # 3. refresh_tokens
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_refresh_tokens_id"), "refresh_tokens", ["id"], unique=False)
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"], unique=False)

    # 4. physical_servers
    op.create_table(
        "physical_servers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("server_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=False),
        sa.Column("location", sa.String(length=64), nullable=False),
        sa.Column("rack", sa.String(length=32), nullable=True),
        sa.Column("os", sa.String(length=64), nullable=True),
        sa.Column("cpu", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("memory", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("storage", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("temperature", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="healthy", nullable=False),
        sa.Column("owner", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=64), nullable=True),
        sa.Column("vm_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("uptime_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("provider_resource_id", sa.String(length=120), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("server_id"),
    )
    op.create_index(op.f("ix_physical_servers_id"), "physical_servers", ["id"], unique=False)
    op.create_index(op.f("ix_physical_servers_server_id"), "physical_servers", ["server_id"], unique=True)
    op.create_index(op.f("ix_physical_servers_name"), "physical_servers", ["name"], unique=False)
    op.create_index(op.f("ix_physical_servers_ip"), "physical_servers", ["ip"], unique=False)
    op.create_index(op.f("ix_physical_servers_location"), "physical_servers", ["location"], unique=False)
    op.create_index(op.f("ix_physical_servers_status"), "physical_servers", ["status"], unique=False)
    op.create_index(op.f("ix_physical_servers_provider_res_id"), "physical_servers", ["provider_resource_id"], unique=False)

    # 5. virtual_machines
    op.create_table(
        "virtual_machines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("vm_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("host_id", sa.Integer(), nullable=True),
        sa.Column("host_name", sa.String(length=120), nullable=True),
        sa.Column("os", sa.String(length=64), nullable=True),
        sa.Column("v_cpu", sa.Integer(), server_default="2", nullable=False),
        sa.Column("memory_gb", sa.Integer(), server_default="4", nullable=False),
        sa.Column("disk_gb", sa.Integer(), server_default="40", nullable=False),
        sa.Column("cpu", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("memory", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="healthy", nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("owner", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=64), nullable=True),
        sa.Column("snapshots", sa.Integer(), server_default="0", nullable=False),
        sa.Column("provider_resource_id", sa.String(length=120), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["host_id"], ["physical_servers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vm_id"),
    )
    op.create_index(op.f("ix_virtual_machines_id"), "virtual_machines", ["id"], unique=False)
    op.create_index(op.f("ix_virtual_machines_vm_id"), "virtual_machines", ["vm_id"], unique=True)
    op.create_index(op.f("ix_virtual_machines_name"), "virtual_machines", ["name"], unique=False)
    op.create_index(op.f("ix_virtual_machines_host_id"), "virtual_machines", ["host_id"], unique=False)
    op.create_index(op.f("ix_virtual_machines_status"), "virtual_machines", ["status"], unique=False)
    op.create_index(op.f("ix_virtual_machines_provider_res_id"), "virtual_machines", ["provider_resource_id"], unique=False)

    # 6. datastores
    op.create_table(
        "datastores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ds_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("capacity_tb", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("used_tb", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="healthy", nullable=False),
        sa.Column("location", sa.String(length=64), nullable=True),
        sa.Column("provider_resource_id", sa.String(length=120), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ds_id"),
    )
    op.create_index(op.f("ix_datastores_id"), "datastores", ["id"], unique=False)
    op.create_index(op.f("ix_datastores_ds_id"), "datastores", ["ds_id"], unique=True)
    op.create_index(op.f("ix_datastores_name"), "datastores", ["name"], unique=False)
    op.create_index(op.f("ix_datastores_type"), "datastores", ["type"], unique=False)
    op.create_index(op.f("ix_datastores_status"), "datastores", ["status"], unique=False)
    op.create_index(op.f("ix_datastores_provider_res_id"), "datastores", ["provider_resource_id"], unique=False)

    # 7. network_devices
    op.create_table(
        "network_devices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dev_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("vendor", sa.String(length=64), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("throughput_gbps", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("latency_ms", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("packet_loss", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="healthy", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dev_id"),
    )
    op.create_index(op.f("ix_network_devices_id"), "network_devices", ["id"], unique=False)
    op.create_index(op.f("ix_network_devices_dev_id"), "network_devices", ["dev_id"], unique=True)
    op.create_index(op.f("ix_network_devices_name"), "network_devices", ["name"], unique=False)
    op.create_index(op.f("ix_network_devices_type"), "network_devices", ["type"], unique=False)
    op.create_index(op.f("ix_network_devices_status"), "network_devices", ["status"], unique=False)

    # 8. alerts
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alert_id", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=True),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("resolved", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("assignee", sa.String(length=120), nullable=True),
        sa.Column("dedup_key", sa.String(length=120), nullable=True),
        sa.Column("metric_name", sa.String(length=64), nullable=True),
        sa.Column("observed_value", sa.Float(), nullable=True),
        sa.Column("threshold_value", sa.Float(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("alert_id"),
    )
    op.create_index(op.f("ix_alerts_id"), "alerts", ["id"], unique=False)
    op.create_index(op.f("ix_alerts_alert_id"), "alerts", ["alert_id"], unique=True)
    op.create_index(op.f("ix_alerts_severity"), "alerts", ["severity"], unique=False)
    op.create_index(op.f("ix_alerts_source"), "alerts", ["source"], unique=False)
    op.create_index(op.f("ix_alerts_triggered_at"), "alerts", ["triggered_at"], unique=False)
    op.create_index(op.f("ix_alerts_dedup_key"), "alerts", ["dedup_key"], unique=False)

    # 9. metric_samples
    op.create_table(
        "metric_samples",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("resource_type", sa.String(length=32), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_metric_samples_id"), "metric_samples", ["id"], unique=False)
    op.create_index(op.f("ix_metric_samples_source"), "metric_samples", ["source"], unique=False)
    op.create_index(op.f("ix_metric_samples_metric"), "metric_samples", ["metric"], unique=False)
    op.create_index(op.f("ix_metric_samples_recorded_at"), "metric_samples", ["recorded_at"], unique=False)
    op.create_index(op.f("ix_metric_samples_provider"), "metric_samples", ["provider"], unique=False)
    op.create_index(op.f("ix_metric_samples_resource_id"), "metric_samples", ["resource_id"], unique=False)
    op.create_index(op.f("ix_metric_samples_resource_type"), "metric_samples", ["resource_type"], unique=False)
    op.create_index(
        "ix_metric_samples_metric_recorded_at",
        "metric_samples",
        ["metric", "recorded_at"],
        unique=False,
    )
    op.create_index(
        "ix_metric_samples_source_recorded_at",
        "metric_samples",
        ["source", "recorded_at"],
        unique=False,
    )
    op.create_index(
        "ix_metric_samples_res_type_res_id",
        "metric_samples",
        ["resource_type", "resource_id"],
        unique=False,
    )

    # 10. inventory_items
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("inv_id", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("vendor", sa.String(length=64), nullable=True),
        sa.Column("serial", sa.String(length=64), nullable=True),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("warranty_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="Active", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("inv_id"),
    )
    op.create_index(op.f("ix_inventory_items_id"), "inventory_items", ["id"], unique=False)
    op.create_index(op.f("ix_inventory_items_inv_id"), "inventory_items", ["inv_id"], unique=True)
    op.create_index(op.f("ix_inventory_items_category"), "inventory_items", ["category"], unique=False)
    op.create_index(op.f("ix_inventory_items_name"), "inventory_items", ["name"], unique=False)
    op.create_index(op.f("ix_inventory_items_status"), "inventory_items", ["status"], unique=False)

    # 11. infrastructure_connections
    op.create_table(
        "infrastructure_connections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.String(length=32), nullable=False),
        sa.Column("provider_type", sa.String(length=32), server_default="vmware", nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("port", sa.Integer(), server_default="443", nullable=False),
        sa.Column("username", sa.String(length=120), nullable=True),
        sa.Column("password_encrypted", sa.String(length=512), nullable=True),
        sa.Column("verify_ssl", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="configured", nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id"),
    )
    op.create_index(op.f("ix_infrastructure_connections_id"), "infrastructure_connections", ["id"], unique=False)
    op.create_index(op.f("ix_infrastructure_connections_connection_id"), "infrastructure_connections", ["connection_id"], unique=True)
    op.create_index(op.f("ix_infrastructure_connections_provider_type"), "infrastructure_connections", ["provider_type"], unique=False)
    op.create_index(op.f("ix_infrastructure_connections_status"), "infrastructure_connections", ["status"], unique=False)


def downgrade() -> None:
    op.drop_table("infrastructure_connections")
    op.drop_table("inventory_items")
    op.drop_table("metric_samples")
    op.drop_table("alerts")
    op.drop_table("network_devices")
    op.drop_table("datastores")
    op.drop_table("virtual_machines")
    op.drop_table("physical_servers")
    op.drop_table("refresh_tokens")
    op.drop_table("users")
    op.drop_table("roles")

