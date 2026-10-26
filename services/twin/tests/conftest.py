"""pytest 공용 하니스 (E9) — twin.* import 전에 sqlite/테스트키 설정.

db 엔진은 import 시점에 생성되므로 env를 conftest 최상단에서 선행 설정한다.
모든 기존 테스트는 DB 무관 단위 테스트라 sqlite 전환은 무해(부수효과: 로컬 전체 통과).
통합 테스트는 client 픽스처(sqlite 테이블 생성 + fakeredis)로 실제 엔드포인트를 검증한다.
"""
import os
import tempfile

# ── twin import 이전에 환경 고정 ──
_DB_PATH = os.path.join(tempfile.gettempdir(), "twin_pytest.db")
os.environ.setdefault("TWIN_DATABASE_URL", f"sqlite:///{_DB_PATH}")
os.environ.setdefault("TWIN_API_KEY", "test-key")
# 라우터 시험은 서명 없는 신원 헤더로 한다 — 서명 강제(공개판 기본 켬)는 test_identity 가 따로 켜서 시험한다
os.environ.setdefault("TWIN_IDENTITY_ENFORCE", "false")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_inprocess_cache():
    """프로세스 단위 TTL 캐시(cache._store)를 테스트마다 비움 — 테스트 간 누수 방지(B2 알림캐시 등)."""
    from twin import cache
    cache._store.clear()
    yield


@pytest.fixture
def client(monkeypatch):
    """TestClient + sqlite 테이블 + fakeredis. lifespan 실행(감사 핸들러 install)."""
    import fakeredis
    from fastapi.testclient import TestClient

    from twin import db as dbmod
    monkeypatch.setattr(dbmod, "_redis_client", fakeredis.FakeRedis(decode_responses=True))

    from twin import models  # noqa: F401 — 모델 등록
    from twin.db import Base, engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    from twin.main import app
    with TestClient(app) as c:   # with → lifespan startup(감사 핸들러 install)
        yield c


@pytest.fixture
def admin_headers():
    return {"X-API-Key": "test-key", "X-Twin-User": "admin", "X-Twin-Role": "admin"}


@pytest.fixture
def doctor_headers():
    return {"X-API-Key": "test-key", "X-Twin-User": "dr.kim", "X-Twin-Role": "doctor"}
