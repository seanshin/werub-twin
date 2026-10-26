"""배포 격리 가드 (보안 C2 심층방어) — twin-api·DB·Redis 외부 비노출 강제.

설계: twin-api는 X-Twin-User/Role 헤더를 신뢰(인가)하므로, 외부에서 직접 도달하면
헤더 위조로 인가 우회가 가능하다. 이를 막는 토대는 '네트워크 격리'(127.0.0.1 바인딩 +
nginx가 twin-web만 노출). 본 테스트는 docker-compose.yml의 publish 포트가 루프백에만
바인딩되는지 정적 검증해 '실수로 0.0.0.0 노출'되는 회귀를 CI에서 차단한다.

(uvicorn `--host 0.0.0.0`은 컨테이너 내부 바인드이므로 무관 — ports: 만 검사.)
"""
import pathlib

import pytest

yaml = pytest.importorskip("yaml")


def _find_compose():
    for p in pathlib.Path(__file__).resolve().parents:
        c = p / "docker-compose.yml"
        if c.is_file():
            return c
    return None


_COMPOSE = _find_compose()
pytestmark = pytest.mark.skipif(_COMPOSE is None, reason="docker-compose.yml 미발견")


def _services():
    return (yaml.safe_load(_COMPOSE.read_text()) or {}).get("services") or {}


def test_published_ports_loopback_only():
    """모든 publish 포트는 127.0.0.1(루프백)에만 바인딩 — 0.0.0.0/전체 인터페이스 금지."""
    offenders = []
    for name, svc in _services().items():
        for entry in (svc.get("ports") or []):
            spec = entry if isinstance(entry, str) else str(entry.get("published"))
            if not str(spec).startswith("127.0.0.1:"):
                offenders.append(f"{name}: {spec}")
    assert not offenders, f"외부 노출 포트 발견(127.0.0.1 필요): {offenders}"


def test_datastores_not_published():
    """Postgres·Redis는 호스트에 publish 금지(내부 네트워크 전용)."""
    svcs = _services()
    for name in ("twin-postgres", "twin-redis"):
        if name in svcs:
            assert not svcs[name].get("ports"), f"{name} 포트 publish 금지(내부 전용)"
