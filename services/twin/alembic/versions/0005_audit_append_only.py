"""audit_logs append-only 강제 (INV-AUDIT-01 · 감사 불변성).

audit_logs를 UPDATE/DELETE 거부 트리거로 append-only(불변) 보장. 애플리케이션은
INSERT/SELECT만 수행하므로 무회귀. DB 계정·DBA 직접 접근에 의한 감사 변조/삭제를 차단.
Postgres 전용(트리거) — sqlite/기타 방언에서는 no-op(테스트는 create_all 경유라 무영향).

Revision ID: 0005_audit_append_only
Revises: 0004_p2_routing
Create Date: 2026-07-15
"""
from alembic import op

revision = "0005_audit_append_only"
down_revision = "0004_p2_routing"
branch_labels = None
depends_on = None

_FN = """
CREATE OR REPLACE FUNCTION twin_audit_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only (INV-AUDIT-01): % 금지', TG_OP;
END;
$$ LANGUAGE plpgsql;
"""

_TRG = """
CREATE TRIGGER audit_logs_append_only
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION twin_audit_immutable();
"""


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return  # 트리거는 Postgres 전용 — 다른 방언(sqlite 테스트)에서는 스킵
    op.execute(_FN)
    op.execute(_TRG)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS twin_audit_immutable();")
