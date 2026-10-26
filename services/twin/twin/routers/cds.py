"""CDS Hooks 서비스 (HIS 차트 심층 연계, P5-7).

차트 열람 시 HIS가 patient-view 훅 호출 → 트윈 위험요약·알림 카드 + Patient-360 launch 링크.
인증: HMAC 공유 비밀(TWIN_LAUNCH_SECRET) Bearer. 카드 링크엔 launch 토큰 동봉(클릭 시 인증 진입).
★ 응답 카드는 비PHI 요약(이름·MRN 미포함). 상세는 launch 링크로 온디맨드.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import time

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ..clients.his import HISClient
from ..config import settings
from ..risk import clinical
from ..routers.patients import _factors  # 동일 추출 로직 재사용

router = APIRouter(prefix="/cds-services", tags=["cds-hooks"])
audit = logging.getLogger("twin.audit")


def _hmac(msg: str) -> str:
    return hmac.new(settings.twin_launch_secret.encode(), msg.encode(), hashlib.sha256).hexdigest()


def _check_bearer(authorization: str | None) -> None:
    """CDS 호출 인증 — Bearer == HMAC(secret,'cds-hooks'). 표준 EHR JWT 대용(파일럿)."""
    if not settings.twin_launch_secret:
        raise HTTPException(status_code=503, detail={"error": {"code": "NO_SECRET", "message": "launch secret 미설정"}})
    tok = (authorization or "").removeprefix("Bearer ").strip()
    if not tok or not hmac.compare_digest(tok, _hmac("cds-hooks")):
        raise HTTPException(status_code=401, detail={"error": {"code": "UNAUTH", "message": "CDS 인증 실패"}})


# 토큰은 '.' 구분자라 컴포넌트에 '.' 불가 → uid/role은 dot-free일 때만 5-part 사용.
_TOKEN_SAFE = re.compile(r"^[A-Za-z0-9_-]+$")


def _launch_url(pid: str, uid: str = "", role: str = "clinician") -> str:
    """Patient-360 진입 토큰. CDS 컨텍스트의 의료진 uid가 dot-free면 5-part(개인 격리·역할),
    아니면 3-part(조직 공유 폴백). 5-part 페이로드는 middleware verifyLaunch와 정합.
    (uid/role에 '.'이 있으면 토큰 파싱이 깨지므로 안전 폴백 — 격리 약화는 되나 무결성 유지.)"""
    exp = int(time.time()) + 300
    use_uid = bool(uid) and bool(_TOKEN_SAFE.match(uid)) and bool(_TOKEN_SAFE.match(role)) and _TOKEN_SAFE.match(pid)
    payload = f"{pid}.{uid}.{role}.{exp}" if use_uid else f"{pid}.{exp}"
    return f"{settings.twin_web_base_url}/patient/{pid}?t={payload}.{_hmac(payload)}"


@router.get("")
def discovery() -> dict:
    """CDS Hooks 디스커버리. (공개 — 서비스 목록만, 비PHI)"""
    return {"services": [{
        "hook": "patient-view", "id": "twin-patient-view",
        "title": "메디컬 디지털 트윈 — 위험 요약",
        "description": "환자 차트 열람 시 트윈 위험(ASCVD/UKPDS/eGFR)·알림·Patient-360 링크 제공",
    }]}


class CdsReq(BaseModel):
    hook: str | None = None
    context: dict = {}
    fhirServer: str | None = None  # noqa: N815


@router.post("/twin-patient-view")
def patient_view(req: CdsReq, authorization: str | None = Header(default=None)) -> dict:
    _check_bearer(authorization)
    ctx = req.context or {}
    pid = ctx.get("patientId") or ctx.get("patient")
    if not pid:
        return {"cards": []}
    # CDS 컨텍스트의 의료진 식별자(userId=Practitioner/{id}) → 개인 격리 토큰(C1)
    uid = str(ctx.get("userId") or "").replace("Practitioner/", "").strip()
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=cds-patient-view", pid)
    cards: list[dict] = []
    try:
        his = HISClient()
        patient = his.fhir_read("Patient", pid)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{pid}", _count=100))
        rp = clinical.project(**_factors(patient, obs))
        lvl = rp.get("riskLevel")
        if rp.get("pediatric"):
            summary = "소아 — 성인 심혈관/신장 위험모델 미적용(소아 전용 평가)"
            indicator, detail = "info", rp.get("note") or ""
        else:
            indicator = "critical" if (rp.get("ascvdCategory") in ("high", "intermediate") or lvl == "high") else "warning" if lvl == "medium" else "info"
            # None 무가드 보간 금지 — 미산출 지표는 카드 문자열에서 제외("ASCVD None%" HIS 발송 방지).
            parts = []
            if rp.get("ascvd10yrPct") is not None:
                parts.append(f"ASCVD {rp.get('ascvd10yrPct')}%")
            if rp.get("ukpdsChd10yrPct") is not None:
                parts.append(f"UKPDS {rp.get('ukpdsChd10yrPct')}%")
            if rp.get("egfr") is not None:
                parts.append(f"eGFR {rp.get('egfr')}({rp.get('ckdStage')})")
            summary = "트윈 위험: " + " · ".join(parts) if parts else "트윈 위험: 산출 가능 지표 없음(입력 부족)"
            detail = (f"종합 위험지수 {rp.get('riskIndex')}({lvl}). " if rp.get("riskIndex") is not None else "") \
                + str(rp.get("disclaimer") or "")
        cards.append({
            "summary": summary[:140], "indicator": indicator,
            "detail": detail,
            "source": {"label": "Medical Digital Twin", "url": settings.twin_web_base_url},
            "links": [{"label": "Patient-360 열기", "url": _launch_url(pid, uid), "type": "absolute"}],
        })
    except Exception as e:  # noqa: BLE001
        logging.getLogger("twin").warning("cds patient-view: %s", str(e)[:200])
        cards.append({"summary": "트윈 위험 요약 일시 불가", "indicator": "info",
                      "detail": "외부 데이터 일시 불가", "source": {"label": "Medical Digital Twin"}})
    return {"cards": cards}
