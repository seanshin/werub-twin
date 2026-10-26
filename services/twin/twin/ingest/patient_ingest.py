"""HIS FHIR + AI → 환자 트윈 (Phase 3, 하이브리드 PHI).

★ 트윈 DB에는 비PHI 파생지표만 저장. PHI(나이/성별/진단)는 예측 호출에만 일시 사용하고 저장 금지.
대상: 활성 입원환자(active_admissions). 동의 게이트(설정). AI 위험 바인딩(간헐 대응).
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone

from ..clients.ai import AIClient
from ..clients.his import HISClient
from ..config import settings
from ..db import SessionLocal
from ..models import Twin, TwinState

log = logging.getLogger("twin.ingest.patient")

# ★ 환자 트윈 state에 허용되는 비PHI 키만 (정책을 코드로 강제 — PHI 저장 누수 방지)
_ALLOWED_STATE_KEYS = {
    "patientRef", "encounterRef", "bedRef", "conditionsCount", "activeMedsCount",
    "allergiesCount", "lengthOfStayDays", "consent", "lastComputedAt",
    "readmissionRisk", "complicationRisk", "riskScore", "riskLevel", "aiStatus",
    "aiInputFp",   # predict 입력 지문(해시, 비PHI) — 불변 시 재호출 스킵 캐시
}


def _to_utc(raw) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # naive → UTC
    except Exception:  # noqa: BLE001
        return None


def _age(dob) -> int | None:
    d = _to_utc(dob) if dob else None
    return int((datetime.now(timezone.utc) - d).days // 365) if d else None


def _sex(gender) -> str:
    g = (gender or "").upper()
    return "M" if g.startswith("M") else "F" if g.startswith("F") else "U"


def _days_since(raw) -> int:
    d = _to_utc(raw)
    return max(0, int((datetime.now(timezone.utc) - d).days)) if d else 0


def _condition_texts(his: HISClient, pid: str) -> tuple[list[str], int]:
    """FHIR Condition → 진단 텍스트 목록(예측 입력, 일시) + 건수(비PHI).
    이 HIS는 `subject=Patient/{id}`로 환자 필터됨(`patient` 파라미터는 무시되어 전체 반환)."""
    try:
        b = his.fhir_search("Condition", subject=f"Patient/{pid}", _count=50)
        res = his.bundle_resources(b)
        texts = []
        for c in res:
            code = c.get("code", {})
            t = code.get("text") or next(
                (cd.get("display") for cd in code.get("coding", []) if cd.get("display")), None)
            if t:
                texts.append(t)
        return texts[:10], his.bundle_total(b) or len(res)
    except Exception:  # noqa: BLE001
        return [], 0


def _count(his: HISClient, resource: str, pid: str) -> int:
    # 검색 파라미터가 리소스마다 다름: AllergyIntolerance=patient, 그 외=subject
    param = "patient" if resource == "AllergyIntolerance" else "subject"
    try:
        b = his.fhir_search(resource, **{param: f"Patient/{pid}", "_count": 1})
        return his.bundle_total(b)
    except Exception:  # noqa: BLE001
        return 0


def _check_consent(his: HISClient, pid: str) -> str:
    """HIS 트윈 동의 API(A2) — consented=동의, recorded=결정기록.
    granted(동의) / denied(거부 기록) / unknown(기록 없음·조회 실패)."""
    try:
        c = his.twin_consent(pid)
        if c.get("consented"):
            return "granted"
        return "denied" if c.get("recorded") else "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def _parse_pct(v) -> float | None:
    """'30%+' / 0.3 / 30 → 0.30 (0~1)."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v) if v <= 1 else v / 100, 3)
    m = re.search(r"(\d+(?:\.\d+)?)", str(v))
    return round(float(m.group(1)) / 100, 3) if m else None


def _extract_rate(r, kind: str) -> float | None:
    """WeRU.B predict 응답 {prediction:{estimated_{kind}_rate:'30%+'}} → 0~1."""
    pred = r.get("prediction", r) if isinstance(r, dict) else {}
    if not isinstance(pred, dict):
        return None
    for k, v in pred.items():
        kl = k.lower()
        if kind in kl and ("rate" in kl or "risk" in kl):
            return _parse_pct(v)
    for k, v in pred.items():
        kl = k.lower()
        if "rate" in kl or "risk" in kl:
            return _parse_pct(v)
    return None


_PROB = {"high": 0.7, "medium": 0.4, "moderate": 0.4, "low": 0.15, "minimal": 0.1}


def _complication_risk(r) -> float | None:
    """complication 응답 {prediction:{complications:[{probability:'high'}]}} → max 위험(0~1)."""
    pred = r.get("prediction", {}) if isinstance(r, dict) else {}
    comps = pred.get("complications") or []
    vals = [_PROB.get(str(c.get("probability", "")).lower().strip())
            for c in comps if isinstance(c, dict)]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


def _retry(fn, retries: int = 1, delay: float = 1.0):
    """예측 호출 재시도(지수 백오프). (result, error) 반환."""
    import time
    err = None
    for i in range(retries + 1):
        try:
            return fn(), None
        except Exception as e:  # noqa: BLE001
            err = e
            if i < retries:
                time.sleep(delay * (2 ** i))
    return None, err


def _ai_risk(ai: AIClient, age, sex, diagnoses, los_days, prev: dict) -> dict:
    """AI 예측(일시 PHI 입력) → 비PHI 위험지표. 실패 시 1회 재시도 → 직전값 유지(stale)/degraded.

    입력(age·sex·dx·los) 불변 시 직전 predict값 재사용(캐시) → 매 사이클 재호출 방지로 AI 호출량 급감
    (불변 환자는 1일 ~1회). 지문은 해시(비PHI 파생, 진단 텍스트 미저장 — 하이브리드 PHI 유지).
    """
    if not diagnoses or age is None:
        return {"aiStatus": "no_data"}
    fp = hashlib.sha1(f"{age}|{sex}|{'/'.join(sorted(diagnoses))}|{los_days}".encode()).hexdigest()[:16]
    if (prev.get("aiInputFp") == fp
            and prev.get("readmissionRisk") is not None and prev.get("complicationRisk") is not None):
        rr, cr = prev["readmissionRisk"], prev["complicationRisk"]
        risks = [v for v in (rr, cr) if isinstance(v, (int, float))]
        score = round(max(risks), 3) if risks else 0.0
        return {"readmissionRisk": rr, "complicationRisk": cr, "riskScore": score,
                "riskLevel": "high" if score >= 0.6 else "medium" if score >= 0.3 else "low",
                "aiStatus": "cached", "aiInputFp": fp}
    out: dict = {"aiInputFp": fp}
    failed = False
    used_prev = False

    r, err = _retry(lambda: ai.predict_readmission(age=age, sex=sex, diagnoses=diagnoses, length_of_stay=los_days))
    if err is None:
        out["readmissionRisk"] = _extract_rate(r, "readmission")
    else:
        log.warning("readmission 예측 실패(재시도 후): %s", str(err)[:80])
        failed = True
        out["readmissionRisk"] = prev.get("readmissionRisk")
        used_prev = used_prev or out["readmissionRisk"] is not None

    r, err = _retry(lambda: ai.predict_complication(age=age, sex=sex, diagnosis=diagnoses[0]))
    if err is None:
        out["complicationRisk"] = _complication_risk(r)
    else:
        log.warning("complication 예측 실패(재시도 후): %s", str(err)[:80])
        failed = True
        out["complicationRisk"] = prev.get("complicationRisk")
        used_prev = used_prev or out["complicationRisk"] is not None

    # 상태: 실패+직전값 있으면 stale, 실패+값없으면 degraded, 성공이면 ok (아래에서 risks 유무로 보정)
    status = ("stale" if used_prev else "degraded") if failed else "ok"
    risks = [v for v in (out.get("readmissionRisk"), out.get("complicationRisk")) if isinstance(v, (int, float))]
    score = round(max(risks), 3) if risks else 0.0
    out["riskScore"] = score
    out["riskLevel"] = "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"
    out["aiStatus"] = status if risks else "degraded"
    return out


def ingest_patients() -> dict:
    if not settings.patient_ingest_enabled:
        return {"ok": True, "skipped": "disabled", "count": 0}
    his = HISClient()
    ai = AIClient()
    count = 0
    try:
        adm = his.active_admissions()
    except Exception as e:  # noqa: BLE001
        log.warning("active_admissions 조회 실패: %s", e)
        return {"ok": False, "error": str(e), "count": 0}

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for a in adm if isinstance(adm, list) else []:
            if not isinstance(a, dict):
                continue
            p = a.get("patient") or {}
            pid = str(p.get("id") or a.get("patientId") or "")
            if not pid:
                continue

            consent = "unknown"
            if settings.patient_require_consent:
                consent = _check_consent(his, pid)
                if consent != "granted":
                    continue  # 동의 없으면 파생지표도 미생성

            twin_id = f"patient-{pid}"
            twin = db.get(Twin, twin_id)          # 단일 조회(순차 upsert 안전)
            prev = (twin.current_state if twin else {}) or {}

            # 일시 PHI (저장 금지)
            age = _age(p.get("dateOfBirth"))
            sex = _sex(p.get("gender"))
            los = _days_since(a.get("admitDate") or a.get("admittedAt"))
            dx, cond_cnt = _condition_texts(his, pid)
            meds_cnt = _count(his, "MedicationRequest", pid)
            allergy_cnt = _count(his, "AllergyIntolerance", pid)

            risk = _ai_risk(ai, age, sex, dx, los, prev)

            bed_id = a.get("bedId") or (a.get("bed") or {}).get("id")
            # ★ 비PHI 파생지표만 저장
            state = {
                "patientRef": f"Patient/{pid}",
                "encounterRef": (f"Encounter/{a.get('id')}" if a.get("id") else None),
                "bedRef": (f"bed-{bed_id}" if bed_id else None),
                "conditionsCount": cond_cnt,
                "activeMedsCount": meds_cnt,
                "allergiesCount": allergy_cnt,
                "lengthOfStayDays": los,
                "consent": consent,
                "lastComputedAt": now.isoformat(),
                **risk,
            }
            state = {k: v for k, v in state.items() if k in _ALLOWED_STATE_KEYS}  # C3: PHI 화이트리스트
            if twin is None:
                twin = Twin(twin_id=twin_id, twin_type="patient", model="patient.v1",
                            name=None, current_state=state, data_sources=["HIS-FHIR", "WeRU.B"],
                            relations=([{"rel": "occupies", "target": state["bedRef"]}] if state["bedRef"] else []))
                db.add(twin)
            else:
                twin.current_state = state
                twin.updated_at = now
            db.add(TwinState(twin_id=twin_id, state=state))
            count += 1
        db.commit()
    log.info("환자 트윈 동기화 %d건 (PHI 비저장)", count)
    return {"ok": True, "count": count}
