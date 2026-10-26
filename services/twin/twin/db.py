"""DB 엔진/세션 + Redis 클라이언트."""
from __future__ import annotations

from collections.abc import Iterator

import redis
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

# A3: 커넥션 풀 튜닝 — postgresql만(sqlite/테스트는 QueuePool 인자 부적용 → 기본 유지).
_engine_kw: dict = {"pool_pre_ping": True, "future": True}
if settings.twin_database_url.startswith("postgresql"):
    _engine_kw.update(pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow,
                      pool_recycle=settings.db_pool_recycle)
engine = create_engine(settings.twin_database_url, **_engine_kw)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """스캐폴드 단계: 테이블 자동 생성 (운영 전 Alembic으로 전환 예정)."""
    from . import models  # noqa: F401  (모델 등록)

    Base.metadata.create_all(bind=engine)


_redis_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(settings.twin_redis_url, decode_responses=True)
    return _redis_client
