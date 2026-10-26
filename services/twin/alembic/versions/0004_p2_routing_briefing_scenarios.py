"""P2: alert_rules·alert_channels·alert_dispatches·sim_scenarios (X4·X5·X6)

Revision ID: 0004_p2_routing
Revises: 0003_audit_log
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_p2_routing"
down_revision = "0003_audit_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("match_type", sa.String(length=64), nullable=False, server_default="*"),
        sa.Column("match_severity", sa.String(length=16), nullable=False, server_default="*"),
        sa.Column("channels", sa.JSON(), nullable=True),
        sa.Column("escalate_after_min", sa.Integer(), nullable=True),
        sa.Column("escalate_channels", sa.JSON(), nullable=True),
        sa.Column("dedup_window_min", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("quiet_hours", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "alert_channels",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="apprise_url"),
        sa.Column("target", sa.String(length=128), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "alert_dispatches",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("alert_key", sa.String(length=64), nullable=False),
        sa.Column("alert_type", sa.String(length=40), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("rule_name", sa.String(length=80), nullable=True),
        sa.Column("channels", sa.JSON(), nullable=True),
        sa.Column("result", sa.String(length=16), nullable=False, server_default="sent"),
        sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_alert_dispatches_ts", "alert_dispatches", ["ts"])
    op.create_index("ix_alert_dispatches_alert_key", "alert_dispatches", ["alert_key"])
    op.create_table(
        "sim_scenarios",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("params", sa.JSON(), nullable=True),
        sa.Column("last_job_id", sa.String(length=36), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("sim_scenarios")
    op.drop_index("ix_alert_dispatches_alert_key", table_name="alert_dispatches")
    op.drop_index("ix_alert_dispatches_ts", table_name="alert_dispatches")
    op.drop_table("alert_dispatches")
    op.drop_table("alert_channels")
    op.drop_table("alert_rules")
