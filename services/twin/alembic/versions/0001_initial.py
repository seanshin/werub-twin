"""initial schema: twins, twin_states, sim_jobs

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-08
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "twins",
        sa.Column("twin_id", sa.String(length=128), primary_key=True),
        sa.Column("twin_type", sa.String(length=32), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="hospital-run"),
        sa.Column("model", sa.String(length=64), nullable=False, server_default="generic.v1"),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("relations", sa.JSON(), nullable=True),
        sa.Column("current_state", sa.JSON(), nullable=True),
        sa.Column("data_sources", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_twins_twin_type", "twins", ["twin_type"])
    op.create_index("ix_twins_tenant_id", "twins", ["tenant_id"])

    op.create_table(
        "twin_states",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("twin_id", sa.String(length=128), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("state", sa.JSON(), nullable=False),
    )
    op.create_index("ix_twin_states_twin_id", "twin_states", ["twin_id"])
    op.create_index("ix_twin_states_ts", "twin_states", ["ts"])
    op.create_index("ix_twin_states_twin_ts", "twin_states", ["twin_id", "ts"])

    op.create_table(
        "sim_jobs",
        sa.Column("job_id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="hospital-run"),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sim_jobs_status", "sim_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("sim_jobs")
    op.drop_table("twin_states")
    op.drop_table("twins")
