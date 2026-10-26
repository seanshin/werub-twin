"""audit_logs: PHI 접근 감사 로그 영속화(ATNA 지향) — E7

Revision ID: 0003_audit_log
Revises: 0002_alert_state
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_audit_log"
down_revision = "0002_alert_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actor_uid", sa.String(length=64), nullable=False, server_default="unknown"),
        sa.Column("actor_role", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("action", sa.String(length=32), nullable=False, server_default="PHI_ACCESS"),
        sa.Column("resource", sa.String(length=128), nullable=True),
        sa.Column("endpoint", sa.String(length=64), nullable=True),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_audit_logs_ts", "audit_logs", ["ts"])
    op.create_index("ix_audit_logs_actor_uid", "audit_logs", ["actor_uid"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource", "audit_logs", ["resource"])
    op.create_index("ix_audit_logs_actor_ts", "audit_logs", ["actor_uid", "ts"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_actor_ts", table_name="audit_logs")
    op.drop_index("ix_audit_logs_resource", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_uid", table_name="audit_logs")
    op.drop_index("ix_audit_logs_ts", table_name="audit_logs")
    op.drop_table("audit_logs")
