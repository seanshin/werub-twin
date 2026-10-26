"""신원 헤더 서명 검증(A1/A2) 단위 — 위조 admin 차단·정상 통과·스트립."""
import hashlib
import hmac
import time

from twin.identity import identity_valid, strip_identity_headers

SECRET = "test-api-key"


def _sig(uid, role, exp):
    return hmac.new(SECRET.encode(), f"{uid}.{role}.{exp}".encode(), hashlib.sha256).hexdigest()


class _H(dict):
    """Starlette Headers 유사 — 소문자 키 get."""
    def get(self, k, default=None):
        return dict.get(self, k.lower(), default)


def test_no_identity_headers_is_valid():
    """신원 주장 자체가 없으면 검증 불요(익명)."""
    assert identity_valid(_H(), SECRET) is True


def test_valid_signature_passes():
    exp = int(time.time()) + 60
    h = _H({"x-twin-user": "dr1", "x-twin-role": "clinician", "x-twin-exp": str(exp),
            "x-twin-sig": _sig("dr1", "clinician", exp)})
    assert identity_valid(h, SECRET) is True


def test_forged_admin_without_signature_rejected():
    """서명 없이 admin 자칭 → 거부(핵심 위협)."""
    h = _H({"x-twin-user": "attacker", "x-twin-role": "admin"})
    assert identity_valid(h, SECRET) is False


def test_wrong_signature_rejected():
    exp = int(time.time()) + 60
    h = _H({"x-twin-user": "x", "x-twin-role": "admin", "x-twin-exp": str(exp), "x-twin-sig": "deadbeef"})
    assert identity_valid(h, SECRET) is False


def test_role_tampering_rejected():
    """clinician으로 서명받고 admin으로 바꿔치기 → 서명 불일치 거부."""
    exp = int(time.time()) + 60
    h = _H({"x-twin-user": "dr1", "x-twin-role": "admin", "x-twin-exp": str(exp),
            "x-twin-sig": _sig("dr1", "clinician", exp)})   # clinician 서명인데 role=admin
    assert identity_valid(h, SECRET) is False


def test_expired_signature_rejected():
    exp = int(time.time()) - 1
    h = _H({"x-twin-user": "dr1", "x-twin-role": "clinician", "x-twin-exp": str(exp),
            "x-twin-sig": _sig("dr1", "clinician", exp)})
    assert identity_valid(h, SECRET) is False


def test_empty_secret_fails_closed():
    h = _H({"x-twin-user": "dr1", "x-twin-role": "admin", "x-twin-exp": "9999999999", "x-twin-sig": "x"})
    assert identity_valid(h, "") is False


def test_strip_removes_identity_headers():
    scope = {"headers": [(b"x-twin-user", b"a"), (b"x-twin-role", b"admin"),
                         (b"authorization", b"Bearer k"), (b"x-twin-sig", b"s")]}
    strip_identity_headers(scope)
    keys = {k for (k, _v) in scope["headers"]}
    assert b"x-twin-user" not in keys and b"x-twin-role" not in keys
    assert b"authorization" in keys   # 다른 헤더는 보존


# ── 미들웨어 통합: enforce on 시 위조 헤더 스트립 확인 ──
def test_middleware_strips_forged_admin(monkeypatch):
    """enforce ON — 서명 없는 admin 헤더로 관리자 라우트 접근 시 스트립되어 403."""
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_identity_enforce", True)
    monkeypatch.setattr(settings, "twin_api_key", "k")
    from fastapi.testclient import TestClient
    from twin.main import app
    c = TestClient(app)
    # 위조: API키 + 서명 없는 admin. audit 관리자 라우트는 admin 필요.
    r = c.get("/api/v1/audit/logs", headers={"X-API-Key": "k", "X-Twin-Role": "admin", "X-Twin-User": "attacker"})
    assert r.status_code == 403   # 스트립되어 admin 게이트 실패


def test_middleware_allows_valid_signed_admin(monkeypatch):
    """enforce ON — 유효 서명된 admin은 통과."""
    import hashlib as _h
    import hmac as _m
    import time as _t
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_identity_enforce", True)
    monkeypatch.setattr(settings, "twin_api_key", "k")
    from fastapi.testclient import TestClient
    from twin.main import app
    c = TestClient(app)
    exp = int(_t.time()) + 60
    sig = _m.new(b"k", f"attacker.admin.{exp}".encode(), _h.sha256).hexdigest()
    r = c.get("/api/v1/audit/logs", headers={"X-API-Key": "k", "X-Twin-Role": "admin",
              "X-Twin-User": "attacker", "X-Twin-Exp": str(exp), "X-Twin-Sig": sig})
    assert r.status_code == 200   # 유효 서명 → admin 통과
