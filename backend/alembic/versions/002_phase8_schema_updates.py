"""Phase 8 schema updates: connection scoping, source tracking, and worker leases.

Revision ID: 002_phase8_updates
Revises: 001_phase7_baseline
Create Date: 2026-12-05 19:37:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_phase8_updates"
down_revision: Union[str, None] = "001_phase7_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. worker_leases table for safe singleton / multi-worker locking
    op.create_table(
        "worker_leases",
        sa.Column("worker_name", sa.String(length=64), nullable=False),
        sa.Column("owner_id", sa.String(length=128), nullable=False),
        sa.Column("pid", sa.Integer(), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("worker_name"),
    )

    # 2. physical_servers connection_id & provider
    with op.batch_alter_table("physical_servers") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_physical_servers_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_physical_servers_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_physical_servers_provider", ["provider"], unique=False)

    # 3. virtual_machines connection_id & provider
    with op.batch_alter_table("virtual_machines") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_virtual_machines_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_virtual_machines_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_virtual_machines_provider", ["provider"], unique=False)

    # 4. datastores connection_id & provider
    with op.batch_alter_table("datastores") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_datastores_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_datastores_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_datastores_provider", ["provider"], unique=False)

    # 5. network_devices connection_id, provider, provider_resource_id, last_sync_at
    with op.batch_alter_table("network_devices") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("provider_resource_id", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_network_devices_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_network_devices_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_network_devices_provider", ["provider"], unique=False)
        batch_op.create_index("ix_network_devices_provider_res_id", ["provider_resource_id"], unique=False)

    # 6. alerts connection_id & provider
    with op.batch_alter_table("alerts") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_alerts_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_alerts_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_alerts_provider", ["provider"], unique=False)

    # 7. inventory_items connection_id & provider
    with op.batch_alter_table("inventory_items") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_inventory_items_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_inventory_items_connection_id", ["connection_id"], unique=False)
        batch_op.create_index("ix_inventory_items_provider", ["provider"], unique=False)

    # 8. metric_samples connection_id & provider+recorded_at index
    with op.batch_alter_table("metric_samples") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_metric_samples_connection_id",
            "infrastructure_connections",
            ["connection_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_metric_samples_connection_id", ["connection_id"], unique=False)
        batch_op.create_index(
            "ix_metric_samples_provider_recorded_at",
            ["provider", "recorded_at"],
            unique=False,
        )

    # 9. Normalize legacy pre-Phase-7 seeded rows if present without deleting anything
    op.execute(sa.text("UPDATE physical_servers SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE virtual_machines SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE datastores SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE network_devices SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE alerts SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE inventory_items SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE metric_samples SET provider = 'seed' WHERE provider IS NULL"))
    op.execute(sa.text("UPDATE metric_samples SET unit = '%' WHERE unit = 'percent'"))


def downgrade() -> None:
    with op.batch_alter_table("metric_samples") as batch_op:
        batch_op.drop_index("ix_metric_samples_provider_recorded_at")
        batch_op.drop_index("ix_metric_samples_connection_id")
        batch_op.drop_constraint("fk_metric_samples_connection_id", type_="foreignkey")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("inventory_items") as batch_op:
        batch_op.drop_index("ix_inventory_items_provider")
        batch_op.drop_index("ix_inventory_items_connection_id")
        batch_op.drop_constraint("fk_inventory_items_connection_id", type_="foreignkey")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("alerts") as batch_op:
        batch_op.drop_index("ix_alerts_provider")
        batch_op.drop_index("ix_alerts_connection_id")
        batch_op.drop_constraint("fk_alerts_connection_id", type_="foreignkey")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("network_devices") as batch_op:
        batch_op.drop_index("ix_network_devices_provider_res_id")
        batch_op.drop_index("ix_network_devices_provider")
        batch_op.drop_index("ix_network_devices_connection_id")
        batch_op.drop_constraint("fk_network_devices_connection_id", type_="foreignkey")
        batch_op.drop_column("last_sync_at")
        batch_op.drop_column("provider_resource_id")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("datastores") as batch_op:
        batch_op.drop_index("ix_datastores_provider")
        batch_op.drop_index("ix_datastores_connection_id")
        batch_op.drop_constraint("fk_datastores_connection_id", type_="foreignkey")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("virtual_machines") as batch_op:
        batch_op.drop_index("ix_virtual_machines_provider")
        batch_op.drop_index("ix_virtual_machines_connection_id")
        batch_op.drop_constraint("fk_virtual_machines_connection_id", type_="foreignkey")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    with op.batch_alter_table("physical_servers") as batch_op:
        batch_op.drop_index("ix_physical_servers_provider")
        batch_op.drop_index("ix_physical_servers_connection_id")
        batch_op.drop_constraint("fk_physical_servers_connection_id", type_="foreignkey")
        batch_op.drop_column("provider")
        batch_op.drop_column("connection_id")

    op.drop_table("worker_leases")
