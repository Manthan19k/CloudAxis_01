"""Phase 9 features: workspace_settings, report_schedules, and resource_links.

Revision ID: 003_phase9_features
Revises: 002_phase8_updates
Create Date: 2026-12-06 16:05:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003_phase9_features"
down_revision: Union[str, None] = "002_phase8_updates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workspace_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_name", sa.String(length=120), nullable=False),
        sa.Column("support_email", sa.String(length=255), nullable=True),
        sa.Column("alert_cpu_threshold", sa.Float(), nullable=False),
        sa.Column("alert_memory_threshold", sa.Float(), nullable=False),
        sa.Column("alert_storage_threshold", sa.Float(), nullable=False),
        sa.Column("alert_temperature_threshold", sa.Float(), nullable=False),
        sa.Column("collection_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("telemetry_retention_days", sa.Integer(), nullable=False),
        sa.Column("simulation_enabled", sa.Boolean(), nullable=False),
        sa.Column("enforce_sso", sa.Boolean(), nullable=False),
        sa.Column("require_mfa", sa.Boolean(), nullable=False),
        sa.Column("rotate_api_keys_quarterly", sa.Boolean(), nullable=False),
        sa.Column("snapshot_cadence_hours", sa.Integer(), nullable=False),
        sa.Column("smtp_host", sa.String(length=255), nullable=True),
        sa.Column("smtp_port", sa.Integer(), nullable=False),
        sa.Column("smtp_from_address", sa.String(length=255), nullable=True),
        sa.Column("smtp_password_encrypted", sa.String(length=512), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workspace_settings_id", "workspace_settings", ["id"], unique=False)

    op.create_table(
        "report_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("schedule_id", sa.String(length=32), nullable=False),
        sa.Column("template_key", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("cadence", sa.String(length=16), nullable=False),
        sa.Column("source_mode", sa.String(length=16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id"),
    )
    op.create_index("ix_report_schedules_id", "report_schedules", ["id"], unique=False)
    op.create_index("ix_report_schedules_schedule_id", "report_schedules", ["schedule_id"], unique=True)
    op.create_index("ix_report_schedules_template_key", "report_schedules", ["template_key"], unique=False)

    op.create_table(
        "resource_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_resource_id", sa.String(length=120), nullable=False),
        sa.Column("relationship", sa.String(length=48), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_resource_id", sa.String(length=120), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["connection_id"], ["infrastructure_connections.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "source_type",
            "source_resource_id",
            "relationship",
            "target_type",
            "target_resource_id",
            name="uq_resource_links_edge",
        ),
    )
    op.create_index("ix_resource_links_id", "resource_links", ["id"], unique=False)
    op.create_index("ix_resource_links_connection_id", "resource_links", ["connection_id"], unique=False)
    op.create_index("ix_resource_links_provider", "resource_links", ["provider"], unique=False)
    op.create_index("ix_resource_links_relationship", "resource_links", ["relationship"], unique=False)
    op.create_index("ix_resource_links_source", "resource_links", ["source_type", "source_resource_id"], unique=False)
    op.create_index("ix_resource_links_target", "resource_links", ["target_type", "target_resource_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_resource_links_target", table_name="resource_links")
    op.drop_index("ix_resource_links_source", table_name="resource_links")
    op.drop_index("ix_resource_links_relationship", table_name="resource_links")
    op.drop_index("ix_resource_links_provider", table_name="resource_links")
    op.drop_index("ix_resource_links_connection_id", table_name="resource_links")
    op.drop_index("ix_resource_links_id", table_name="resource_links")
    op.drop_table("resource_links")

    op.drop_index("ix_report_schedules_template_key", table_name="report_schedules")
    op.drop_index("ix_report_schedules_schedule_id", table_name="report_schedules")
    op.drop_index("ix_report_schedules_id", table_name="report_schedules")
    op.drop_table("report_schedules")

    op.drop_index("ix_workspace_settings_id", table_name="workspace_settings")
    op.drop_table("workspace_settings")
