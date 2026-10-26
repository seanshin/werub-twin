"""헬스/연동 상태 체크."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text

from ..clients.ai import AIClient
from ..clients.his import HISClient
from ..clients.orthanc import OrthancClient
from ..db import engine, get_redis
from ..security import require_api_key

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "twin"}


@router.get("/health/deps", dependencies=[Depends(require_api_key)])
def health_deps() -> dict:
    """트윈 자체 + 외부 연동(HIS/PACS/AI) 상태."""
    deps: dict[str, bool] = {}
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        deps["db"] = True
    except Exception:  # noqa: BLE001
        deps["db"] = False
    try:
        deps["redis"] = get_redis().ping()
    except Exception:  # noqa: BLE001
        deps["redis"] = False
    deps["his"] = HISClient().ping()
    deps["pacs"] = OrthancClient().ping()
    deps["ai"] = AIClient().ping()
    from ..circuit import all_states
    from ..ingest_status import age_seconds, get_status
    from ..writeback import validator_available
    st = get_status() or {}
    # FHIR 구조 검증기(SOUP-20) 탑재 여부 — 미탑재면 writeback 안전 게이트가 soft-skip으로
    # **조용히 무력화**되므로 운영에서 관측 가능해야 한다. all_ok 판정에는 넣지 않는다
    # (외부 연동 가용성과 성격이 다르고, 미탑재가 서비스 다운은 아니므로).
    return {"data": deps, "meta": {"all_ok": all(deps.values()),
            "ingest": {"ageSeconds": age_seconds(), "lastOk": st.get("ok")},
            "fhirValidator": validator_available(),
            "circuits": all_states()}}
