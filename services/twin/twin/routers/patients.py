"""환자 PHI 온디맨드 조회 (Phase 3 하이브리드).

★ 트윈 DB가 아니라 HIS FHIR에서 실시간 조회 — PHI는 트윈에 저장되지 않는다.
접근은 인증 + 감사로그(ATNA 지향) 기록.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..alerts import compute_alerts_cached
from ..clients.ai import AIClient
from ..clients.his import HISClient
from ..clients.orthanc import OrthancClient
from ..db import get_db
from ..errors import ext_error
from ..models import Twin, TwinState
from ..risk import clinical

router = APIRouter(prefix="/api/v1/patients", tags=["patients"])
audit = logging.getLogger("twin.audit")  # PHI 접근 감사 (ATNA 지향)


def _age(patient: dict) -> int | None:
    bd = patient.get("birthDate")
    if not bd:
        return None
    try:
        return datetime.now(timezone.utc).year - int(str(bd)[:4])
    except Exception:  # noqa: BLE001
        return None


def _name(patient: dict) -> str | None:
    n = (patient.get("name") or [{}])[0]
    if n.get("text"):
        return n["text"]
    given = " ".join(n.get("given", []))
    return (f"{n.get('family', '')} {given}".strip()) or None


def _mrn(patient: dict) -> str | None:
    for i in patient.get("identifier") or []:
        if "mrn" in str(i.get("system", "")).lower():
            return i.get("value")
    return None


# 분석물질 이름 매칭 — 부분문자열 in 매칭이 근연 분석물질을 오인 추출하는 것 방지.
# (예: 'HDL'이 'Non-HDL Cholesterol', 'LDL'이 'VLDL', 'microalbumin'이 'Microalbumin/Creatinine ratio')
_ANALYTE_WB = {"hdl", "ldl", "tg", "ast", "alt", "inr", "bun", "hb", "wbc"}  # 단어경계(VLDL·TgAb·gastrin·blast·HbA1c 등 내부 부분매칭 차단)
_ANALYTE_EXCLUDE = {
    "hdl": ("non-hdl", "non hdl", "nonhdl"),                   # 비-HDL 콜레스테롤(단어경계로는 못 거름)
    "microalbumin": ("ratio", "creatinin"),                   # 알부민/크레아티닌 비(ACR)는 농도 아님
    "bilirubin": ("direct", "conjugated", "unconjugated", "indirect"),  # 총빌리루빈만(직접/간접 제외)
    "sodium": ("urine", "urinary"),                           # 혈청 나트륨만(요 나트륨 제외)
    "albumin": ("micro", "ratio", "creatinin", "urine"),      # 혈청 알부민만(마이크로알부민·ACR 제외)
    # 혈색소(GBS): HbA1c("hemoglobin a1c"·glycated)·적혈구지수(MCH/MCHC "mean corpuscular") 오염 배제
    "hemoglobin": ("a1c", "glycated", "glyco", "corpuscular"),
    "hb": ("a1c", "glycated", "glyco", "corpuscular"),
    # 백혈구(BISAP SIRS): 요 백혈구 에스터라제·감별계산(호중구% 등) 오염 배제
    "wbc": ("esterase", "urine", "urinary"),
    "leukocyte": ("esterase", "urine", "urinary"),
    "white blood cell": ("esterase", "urine", "urinary"),
}


def _name_matches(name: str, key: str) -> bool:
    """Observation 이름이 분석물질 key에 해당하는지 — 근연 분석물질(비-HDL·VLDL·ACR 비) 오염 배제."""
    low = name.lower()
    if any(x in low for x in _ANALYTE_EXCLUDE.get(key, ())):
        return False
    if key in _ANALYTE_WB:
        import re
        return re.search(rf"\b{re.escape(key)}\b", low) is not None
    return key in low


def _obs_value(obs: list, *keys) -> float | None:
    for o in obs:
        name = (o.get("code", {}) or {}).get("text") or ""
        if any(_name_matches(name, k.lower()) for k in keys):
            v = (o.get("valueQuantity") or {}).get("value")
            if v is not None:
                return v
    return None


# SNOMED CT 흡연 상태(LOINC 72166-2 valueCodeableConcept) — US Core 표준 코드.
_SMOKER_CURRENT = {"449868002", "428041000124106", "77176002",
                   "428061000124105", "428071000124103"}  # current(매일/일부/미상/경/중)
_SMOKER_NEGATIVE = {"8517006", "266919005"}                 # former·never


def _is_urine_creatinine(o: dict) -> bool:
    """요크레아티닌 관측 판정 — 혈청과 구분(text 'urine/urinary/random' 동반 또는 LOINC 2161-8/2162-6)."""
    code = o.get("code", {}) or {}
    text = (code.get("text") or "").lower()
    loinc = any(c.get("code") in ("2161-8", "2162-6") for c in (code.get("coding") or []))
    return loinc or ("creatinin" in text and any(w in text for w in ("urine", "urinary", "random")))


def _urine_creatinine(obs: list) -> float | None:
    """요크레아티닌(mg/dL) 값 추출 — ACR 산출용."""
    for o in obs:
        if _is_urine_creatinine(o):
            v = (o.get("valueQuantity") or {}).get("value")
            if v is not None:
                return v
    return None


def _is_serum_creatinine(o: dict) -> bool:
    """혈청 크레아티닌 관측 판정(eGFR·AKI 입력). 요Cr·ACR(알부민/크레아티닌 비)·청소율은 제외 —
    'creatinine' 부분매칭으로 이들이 섞이면 eGFR·AKI 병기가 오염(거짓 중증 CKD/AKI)됨."""
    text = ((o.get("code", {}) or {}).get("text") or "").lower()
    if "creatinin" not in text or _is_urine_creatinine(o):
        return False
    return not any(w in text for w in ("albumin", "ratio", "clearance"))


def _serum_cr_obs(obs: list) -> list:
    """혈청 크레아티닌 관측만 — eGFR·AKI 크레아티닌 추출 시 요Cr/ACR/청소율 오염 방지."""
    return [o for o in obs if _is_serum_creatinine(o)]


def _acr_direct(obs: list) -> float | None:
    """직접 ACR(mg/g) Observation — LOINC 9318-7/14959-1 또는 text 'albumin/creatinine'."""
    for o in obs:
        code = o.get("code", {}) or {}
        text = (code.get("text") or "").lower()
        codings = code.get("coding") or []
        loinc = any(c.get("code") in ("9318-7", "14959-1", "14958-3", "32294-1") for c in codings)
        if loinc or "albumin/creatinine" in text or "microalbumin/creatinine" in text:
            v = (o.get("valueQuantity") or {}).get("value")
            if v is not None:
                return v
    return None


_SMOKE_STATUS = {"CURRENT": (True, True), "FORMER": (False, True), "NEVER": (False, True)}


def _smoker_from_status(status) -> tuple[bool, bool] | None:
    """HIS twin_vitals.smokingStatus(CURRENT/FORMER/NEVER/UNKNOWN) → (smoker, known).
    UNKNOWN·미제공 → None(가정 유지). #7 HIS 결선(twin_vitals 경로)."""
    if not status:
        return None
    return _SMOKE_STATUS.get(str(status).upper())


def _smoker_from_obs(obs: list) -> tuple[bool, bool]:
    """FHIR 흡연 Observation(LOINC 72166-2) → (smoker, known). #7 HIS 게이트 사전배선.

    valueCodeableConcept coding(SNOMED) 또는 text(current/former/never) 매핑.
    부재 → (False, False)=비흡연 가정(현행 유지). former/never → (False, True). current → (True, True).
    HIS가 노출하면 즉시 결선(무의존)."""
    for o in obs:
        code = o.get("code", {}) or {}
        codings = code.get("coding") or []
        text = (code.get("text") or "").lower()
        is_smoking = any(c.get("code") == "72166-2" for c in codings) or "smok" in text or "tobacco" in text
        if not is_smoking:
            continue
        vcc = o.get("valueCodeableConcept") or {}
        for c in (vcc.get("coding") or []):
            sc = str(c.get("code") or "")
            if sc in _SMOKER_CURRENT:
                return True, True
            if sc in _SMOKER_NEGATIVE:
                return False, True
        vt = (vcc.get("text") or "").lower()
        if any(w in vt for w in ("former", "never", "ex-smoker", "ex smoker", "non-smoker", "nonsmoker")):
            return False, True
        if "current" in vt or ("smoker" in vt and "non" not in vt):
            return True, True
        return False, False  # 흡연 Observation 존재하나 값 해석 불가 → 보수적 미지
    return False, False      # 흡연 Observation 부재 → 비흡연 가정


def _factors(patient: dict, obs: list) -> dict:
    hba1c = _obs_value(obs, "hba1c", "a1c")
    # K-CVD 입력: TG(남성식)·요단백(딥스틱 서수, 정량 마이크로알부민 근사 매핑). 부재 시 None(중립 가정).
    from ..risk.clinical_kcvd import microalbumin_to_kcvd_dipstick
    tg = _obs_value(obs, "triglyceride", "tg")
    microalbumin = _obs_value(obs, "microalbumin")
    smoker, smoker_known = _smoker_from_obs(obs)  # #7 흡연 사전배선 — 부재 시 (False,False)=현행
    # #8 ACR 사전배선: 직접 ACR Obs 우선, 없으면 요알부민(mg/L)+요크레아티닌(mg/dL)로 산출. 부재 시 None(현행).
    from ..risk.clinical import acr_mg_g
    acr = _acr_direct(obs) or acr_mg_g(microalbumin, _urine_creatinine(obs))
    return {
        "age": _age(patient), "sex": patient.get("gender", "U"),
        "creatinine": _obs_value(_serum_cr_obs(obs), "creatinine"), "hba1c": hba1c,
        "ldl": _obs_value(obs, "ldl"), "hdl": _obs_value(obs, "hdl"),
        "total_chol": _obs_value(obs, "total chol"), "sbp": None,
        "diabetes": bool(hba1c and hba1c >= 6.5),  # HbA1c≥6.5% = 당뇨(ASCVD 입력)
        "triglycerides": tg,                       # K-CVD 남성식 TG(mg/dL)
        "urine_protein": microalbumin_to_kcvd_dipstick(microalbumin),  # K-CVD 요단백 서수(근사)
        "smoker": smoker, "smoker_known": smoker_known,  # 흡연 결선(HIS LOINC 72166-2 노출 시 자동)
        "acr": acr,  # #8 ACR(mg/g)·KDIGO CKD 위험범주(요크레아티닌 노출 시 자동)
    }


@router.get("/{patient_id}/clinical")
def patient_clinical(patient_id: str) -> dict:
    """HIS FHIR 온디맨드 임상 요약(PHI). 트윈 미저장. 접근 감사."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=clinical", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        ref = f"Patient/{patient_id}"
        conditions = his.bundle_resources(his.fhir_search("Condition", subject=ref, _count=20))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    # 약물·알레르기는 best-effort — HIS SMART 허용목록 게이트(2026-09-03: MedicationRequest·
    # AllergyIntolerance 미노출) 시 임상 요약 전체가 502로 죽지 않게 부분 열화(fetchErrors 표면화).
    fetch_errors: dict[str, str] = {}
    meds: list = []
    allergies: list = []
    try:
        meds = his.bundle_resources(his.fhir_search("MedicationRequest", subject=ref, _count=20))
    except Exception as e:  # noqa: BLE001
        fetch_errors["medications"] = type(e).__name__
    try:
        # AllergyIntolerance는 patient 파라미터로 필터
        allergies = his.bundle_resources(his.fhir_search("AllergyIntolerance", patient=ref, _count=20))
    except Exception as e:  # noqa: BLE001
        fetch_errors["allergies"] = type(e).__name__
    return {
        "data": {
            "patient": patient,            # PHI — 응답으로만 전달(트윈 저장 X)
            "conditions": conditions,
            "medications": meds,
            "allergies": allergies,
            "fetchErrors": fetch_errors or None,   # 부분 열화 표면화(빈 목록≠접근 불가 구분)
        },
        "meta": {"source": "HIS-FHIR (on-demand)", "stored": False},
    }


def _obs_series(obs: list, *keys) -> tuple[list[dict], str | None]:
    """Observation 번들에서 키워드 매칭 분석물질의 시계열 추출(일자별·최신값). 오래된→최신 정렬."""
    by_day: dict[str, tuple[str, float]] = {}
    unit = None
    for o in obs:
        name = (o.get("code", {}) or {}).get("text") or ""
        if not any(_name_matches(name, k.lower()) for k in keys):
            continue
        vq = o.get("valueQuantity") or {}
        v = vq.get("value")
        if v is None:
            continue
        unit = unit or vq.get("unit")
        ts = o.get("effectiveDateTime") or o.get("issued") or ""
        day = ts[:10] if ts else "—"
        if day not in by_day or ts > by_day[day][0]:   # 같은 날 다회 → 최신
            by_day[day] = (ts, v)
    series = sorted(({"date": d, "ts": t, "value": val} for d, (t, val) in by_day.items()),
                    key=lambda x: x["ts"])
    return series[-12:], unit   # 최근 12일


@router.get("/{patient_id}/labs")
def patient_labs_series(patient_id: str) -> dict:
    """검사 시계열(E0+) — HIS Observation 이력 → 분석물질별 일자 시계열 + eGFR 파생. 온디맨드·미저장·감사."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=labs-series", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=200))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age, sex = _age(patient), patient.get("gender", "U")
    specs = [
        ("hba1c", "HbA1c", "%", "<5.7", ("hba1c", "a1c")),
        ("ldl", "LDL", "mg/dL", "<130", ("ldl",)),
        ("hdl", "HDL", "mg/dL", "≥40", ("hdl",)),
        ("total_chol", "총콜레스테롤", "mg/dL", "<200", ("total chol",)),
        ("triglyceride", "중성지방", "mg/dL", "<150", ("triglyceride", "tg")),
        ("creatinine", "크레아티닌", "mg/dL", "0.7–1.3", ("creatinine",)),
    ]
    analytes = []
    cr_series = None
    for key, label, unit_def, ref, kws in specs:
        # 혈청 크레아티닌만(요Cr/ACR/청소율 제외) → 트렌드·파생 eGFR 오염 방지
        src = _serum_cr_obs(obs) if key == "creatinine" else obs
        series, unit = _obs_series(src, *kws)
        if not series:
            continue
        analytes.append({"key": key, "label": label, "unit": unit or unit_def, "ref": ref, "points": series})
        if key == "creatinine":
            cr_series = series
    # eGFR 파생(크레아티닌 시점별 CKD-EPI 2021)
    if cr_series and age is not None:
        egfr_pts = [{"date": p["date"], "ts": p["ts"],
                     "value": clinical.egfr_ckd_epi_2021(p["value"], age, sex)} for p in cr_series]
        egfr_pts = [p for p in egfr_pts if p["value"] is not None]
        if egfr_pts:
            analytes.append({"key": "egfr", "label": "eGFR(파생)", "unit": "mL/min/1.73m²",
                             "ref": "≥60", "derived": True, "points": egfr_pts})
    # 데모 전용 보강(기본 OFF) — 단일시점 검사에 합성 과거 이력 추가(플로우시트 시연용).
    # 실 HIS 데이터는 불변. 합성 포인트는 demo=True로 라벨하고 프론트가 "데모 이력"으로 표기.
    from ..config import settings
    demo_aug = False
    if settings.demo_lab_history:
        from datetime import timedelta
        for a in analytes:
            if len(a["points"]) != 1:
                continue
            p0 = a["points"][0]
            try:
                d0 = datetime.fromisoformat(str(p0["ts"]).replace("Z", "+00:00"))
            except (ValueError, TypeError):
                continue
            v0 = p0["value"]
            hist = []
            for days, mult in ((90, 1.12), (45, 1.06)):   # 결정적(난수 없음): 과거가 더 높은 추세
                dt = d0 - timedelta(days=days)
                hist.append({"date": dt.date().isoformat(), "ts": dt.isoformat(),
                             "value": round(v0 * mult, 1), "demo": True})
            a["points"] = hist + a["points"]              # 오래된→최신
            demo_aug = True

    dates = sorted({p["date"] for a in analytes for p in a["points"]})
    return {"data": {"analytes": analytes, "dates": dates, "demoAugmented": demo_aug},
            "meta": {"source": "HIS-FHIR Observation 이력 (on-demand)", "stored": False,
                     "note": "일자별 최신값 · eGFR은 크레아티닌 파생"
                             + (" · ⚠데모 합성 과거 이력 포함(실데이터 아님)" if demo_aug else "")}}


@router.get("/{patient_id}/risk-projection")
def risk_projection(
    patient_id: str,
    hba1c: float | None = Query(None), sbp: float | None = Query(None),
    ldl: float | None = Query(None), smoker: bool | None = Query(None),
) -> dict:
    """P5-1: 스냅샷 → 합병증 위험 투영(eGFR+종합지수) + 생활습관 What-if. 온디맨드·미저장·감사."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=risk-projection", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    factors = _factors(patient, obs)
    # A3 일반병동 활력(동의 게이트) — 실 SBP·BMI로 전 위험엔진 정밀화. 미동의/부재 시 가정 폴백.
    vitals_used = False
    try:
        vit = his.twin_vitals(patient_id)
        vdata = (vit.get("data") or {}) if vit.get("status") == "ok" else {}
        rows = vdata.get("vitalSigns")
        latest = max(rows, key=lambda r: r.get("measuredAt", "")) if rows else None
        if latest:
            if latest.get("systolicBp") and factors.get("sbp") is None:
                factors["sbp"] = latest["systolicBp"]
            if latest.get("bmi"):
                factors["bmi"] = latest["bmi"]
            vitals_used = bool(latest.get("systolicBp") or latest.get("bmi"))
        # #7 흡연 결선 — twin_vitals.smokingStatus(CURRENT/FORMER/NEVER) 실측 시 가정 대체
        sm = _smoker_from_status(vdata.get("smokingStatus"))
        if sm is not None:
            factors["smoker"], factors["smoker_known"] = sm
    except Exception:  # noqa: BLE001 — 활력 실패는 위험 산출 비차단(가정 폴백)
        pass
    # 임신 감지(적응 게이트 결선) — 가임연령 여성만 문제목록 1회 조회(best-effort·실패 비차단).
    # 임신 시 applicability가 ASCVD류 미적용 + 표준 사유를 표기(임산부에 일반 위험% 표시 방지).
    from ..risk.sex_util import normalize_sex as _nsex
    if _nsex(factors.get("sex")) == "F" and factors.get("age") and 15 <= factors["age"] <= 55:
        try:
            _conds = [t for t in (_code_text(c) for c in his.bundle_resources(
                his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
            if _kw_hit(" · ".join(c.lower() for c in _conds), _PREGNANCY_KW):
                factors["pregnant"] = True
        except Exception:  # noqa: BLE001 — 감지 실패 시 기존 동작 유지(pregnant=False)
            pass
    base = clinical.project(**factors)
    out: dict = {"base": base, "vitalsUsed": vitals_used}
    overrides = {k: v for k, v in {"hba1c": hba1c, "sbp": sbp, "ldl": ldl, "smoker": smoker}.items() if v is not None}
    if overrides:
        out["whatif"] = clinical.whatif(base, overrides)
    out["treatments"] = clinical.treatment_scenarios(base)   # A4: 치료 중재 시나리오
    return {"data": out, "meta": {"source": "HIS-FHIR labs (on-demand)", "stored": False}}


# 임신 감지 키워드 — 문제목록 Condition 텍스트/코드(Z33/Z34=임신 상태·산전관리). 짧은 코드는 단어경계.
_PREGNANCY_KW = ("pregnancy", "pregnant", "gravid", "임신", "z33", "z34")

_AFIB_KW = {
    "chf": ("heart failure", "chf", "심부전", "cardiac failure"),
    "hypertension": ("hypertension", "htn", "고혈압"),
    "diabetes": ("diabetes", "당뇨", "dm type"),
    "prior_stroke": ("stroke", "tia", "transient ischemic", "뇌졸중", "뇌경색", "thromboembol", "색전"),
    "vascular_disease": ("myocardial infarction", "peripheral arterial", "pad", "vascular", "심근경색", "말초동맥", "atheroscler"),
}


def _detect_afib_conditions(conds: list[str]) -> dict:
    """문제목록(텍스트)에서 CHA₂DS₂-VASc 조건 자동감지(키워드). 감지 실패는 False(오버라이드 가능).
    짧은 ASCII 약어(tia·chf·htn·pad)는 단어경계 매칭 — 'essenTIAl' 등 부분매칭 오탐 방지."""
    import re
    low = " · ".join(c.lower() for c in conds if c)

    def hit(kws):
        for kw in kws:
            if kw.isascii() and " " not in kw:
                if re.search(rf"\b{re.escape(kw)}\b", low):
                    return True
            elif kw in low:
                return True
        return False
    return {k: hit(kws) for k, kws in _AFIB_KW.items()}


@router.get("/{patient_id}/afib-risk")
def afib_risk(
    patient_id: str,
    chf: bool | None = Query(None), hypertension: bool | None = Query(None),
    diabetes: bool | None = Query(None), prior_stroke: bool | None = Query(None),
    vascular_disease: bool | None = Query(None),
    bleeding_history: bool | None = Query(None), abnormal_liver: bool | None = Query(None),
    labile_inr: bool | None = Query(None), antiplatelet_nsaid: bool | None = Query(None),
    alcohol_excess: bool | None = Query(None),
) -> dict:
    """심방세동 항응고 결정지원 — CHA₂DS₂-VASc(뇌졸중)·HAS-BLED(출혈). 문제목록 자동감지+오버라이드.
    온디맨드·미저장·감사. 심방세동 확진 환자 대상(참고용 결정지원·진단 아님)."""
    from ..risk.afib import cha2ds2_vasc, has_bled
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=afib-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age, sex = _age(patient), patient.get("gender", "U")
    det = _detect_afib_conditions(conds)
    # 오버라이드(Query) > 자동감지. 감지 사실을 assumed로 표면화.
    def pick(name):
        ov = {"chf": chf, "hypertension": hypertension, "diabetes": diabetes,
              "prior_stroke": prior_stroke, "vascular_disease": vascular_disease}[name]
        return det[name] if ov is None else ov
    cvasc = cha2ds2_vasc(age=age, sex=sex, chf=pick("chf"), hypertension=pick("hypertension"),
                         diabetes=pick("diabetes"), prior_stroke=pick("prior_stroke"),
                         vascular_disease=pick("vascular_disease"))
    # HAS-BLED — 구조화 자동(고령·조절안된HTN[SBP>160]·비정상신[egfr<30]·뇌졸중) + 나머지 오버라이드
    sbp = egfr = None
    try:
        # 직접 호출은 Query(None) 기본값이 센티널 객체로 남는다 — 반드시 명시 None 전달(risk-cards 번들과 동일).
        rp = risk_projection(patient_id, hba1c=None, sbp=None, ldl=None, smoker=None)["data"]["base"]
        egfr = rp.get("egfr")
        sbp = (rp.get("inputs") or {}).get("sbp")
    except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
        pass
    hb = has_bled(age=age, hypertension_uncontrolled=(sbp is not None and float(sbp) > 160),
                  abnormal_renal=(egfr is not None and egfr < 30),
                  abnormal_liver=bool(abnormal_liver), prior_stroke=pick("prior_stroke"),
                  bleeding_history=bool(bleeding_history), labile_inr=bool(labile_inr),
                  antiplatelet_nsaid=bool(antiplatelet_nsaid), alcohol_excess=bool(alcohol_excess))
    return {"data": {"cha2ds2Vasc": cvasc, "hasBled": hb,
                     "detectedConditions": det, "conditionsSource": "problem-list(auto) · query override"},
            "meta": {"source": "HIS-FHIR Condition (on-demand)", "stored": False,
                     "note": "심방세동 확진 대상 · HAS-BLED 일부 인자(출혈력·간·INR·약물·음주)는 구조화 부재→오버라이드 필요"}}


_VTE_KW = {
    "active_cancer": ("cancer", "malignan", "carcinoma", "neoplasm", "종양", "악성", "tumor"),
    "previous_vte": ("venous thromboembol", "deep vein", "dvt", "pulmonary embol", "혈전색전", "정맥혈전"),
    "thrombophilia": ("thrombophilia", "factor v leiden", "antiphospholipid", "혈전성향"),
    "heart_resp_failure": ("heart failure", "chf", "respiratory failure", "copd", "심부전", "호흡부전"),
    "acute_mi_stroke": ("myocardial infarction", "심근경색", "stroke", "뇌졸중", "뇌경색"),
    "acute_infection_rheum": ("infection", "sepsis", "pneumonia", "감염", "패혈", "폐렴", "rheumat", "류마티스", "lupus"),
}


def _kw_hit(low: str, kws) -> bool:
    import re
    for kw in kws:
        if kw.isascii() and " " not in kw:
            if re.search(rf"\b{re.escape(kw)}\b", low):
                return True
        elif kw in low:
            return True
    return False


@router.get("/{patient_id}/inpatient-risk")
def inpatient_risk(
    patient_id: str,
    reduced_mobility: bool | None = Query(None), recent_trauma_surgery: bool | None = Query(None),
    hormonal_treatment: bool | None = Query(None), bmi: float | None = Query(None),
    cannot_spell_world_backward: bool | None = Query(None), disoriented: bool | None = Query(None),
    illness_severe: bool | None = Query(None),
) -> dict:
    """입원 위험 점수 묶음 — VTE(Padua)·급성신손상(KDIGO 병기)·섬망(AWOL). 자동감지+오버라이드.
    온디맨드·미저장·감사. 참고용 결정지원·진단 아님."""
    from ..risk.inpatient import awol_delirium, kdigo_aki_stage, padua_vte
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=inpatient-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    low = " · ".join(c.lower() for c in conds if c)
    det = {k: _kw_hit(low, kws) for k, kws in _VTE_KW.items()}
    # BMI: query > observation
    if bmi is None:
        bmi = _obs_value(obs, "body mass index", "bmi")
    vte = padua_vte(age=age, bmi=bmi,
                    active_cancer=det["active_cancer"], previous_vte=det["previous_vte"],
                    thrombophilia=det["thrombophilia"], heart_resp_failure=det["heart_resp_failure"],
                    acute_mi_stroke=det["acute_mi_stroke"], acute_infection_rheum=det["acute_infection_rheum"],
                    reduced_mobility=bool(reduced_mobility), recent_trauma_surgery=bool(recent_trauma_surgery),
                    hormonal_treatment=bool(hormonal_treatment))
    # AKI: 크레아티닌 시계열 baseline(최소)·current(최신)
    cr_series, _ = _obs_series(_serum_cr_obs(obs), "creatinine")
    cr_vals = [s["value"] for s in cr_series if s.get("value")]
    aki = None
    if len(cr_vals) >= 2:
        aki = kdigo_aki_stage(current_cr=cr_vals[-1], baseline_cr=min(cr_vals))
    delirium = awol_delirium(age=age, cannot_spell_world_backward=bool(cannot_spell_world_backward),
                             disoriented=bool(disoriented), illness_severe=bool(illness_severe))
    return {"data": {"vte": vte, "aki": aki, "delirium": delirium,
                     "detectedConditions": det,
                     "akiNote": None if aki else "크레아티닌 2회+ 측정 부족 → AKI 병기 불가"},
            "meta": {"source": "HIS-FHIR (on-demand)", "stored": False,
                     "note": "VTE 일부(거동/외상수술/호르몬)·섬망 인지항목(철자/지남력/중증도)은 구조화 부재→오버라이드"}}


def _smart_search_safe(his: HISClient, resource: str, **kw) -> dict:
    """SMART 보조 소싱 — 채널 실패(네트워크·서킷 오픈)를 500으로 표면화하지 않고 빈 Bundle로
    강등(자동감지 없이 진행). SMART는 정밀화 보조이지 카드 산출의 전제조건이 아니다."""
    try:
        return his.smart_fhir_search(resource, **kw) or {}
    except Exception:  # noqa: BLE001 — 보조정보·실패 비차단(env 미설정 시 None 반환과 동일 강등)
        return {}


# ── HIS SMART FHIR(#9~12·PR445) 파싱 헬퍼 — smart_fhir_search 결과(Bundle) 소비. env 미설정 시 미호출. ──
# 정본 코드↔시스템 레퍼런스(HIS 확정 2026-07-13·모든 Observation에 effectiveDateTime 포함→최신 선택):
#   http://loinc.org         9269-2            valueInteger        GCS 총점
#   http://loinc.org         80288-4           valueCodeableConcept 의식 ACVPU(ALERT/CONFUSION/VOICE/PAIN/UNRESPONSIVE)
#   urn:hospital-run:childpugh child-pugh-score valueInteger(5–15)  Child-Pugh 점수
#   urn:hospital-run:childpugh child-pugh-class valueCodeableConcept A/B/C
#   urn:hospital-run:hepatic  ascites           valueCodeableConcept NONE/MILD/MODERATE/TENSE
#   urn:hospital-run:hepatic  meld-score        valueInteger        MELD
#   urn:hospital-run:device   central-line      valueCodeableConcept 유치기구(⚠HAI 감시 한정·foley/vent/surgical 등도)
#   urn:hospital-run:procedure {내부코드}+text  Procedure.code(performedPeriod end→마취시간 파생)
# ⚠간성뇌증 등급=HIS 미보유(점수 합산만). "childpugh/hepatic" 약식표기는 실제 2시스템(E2E 정정).
_CHILDPUGH_SYS = "urn:hospital-run:childpugh"
_HEPATIC_SYS = "urn:hospital-run:hepatic"
_HIS_ASCITES_MAP = {"none": "none", "mild": "slight", "moderate": "moderate", "tense": "moderate"}


def _obs_value_of(o: dict):
    """Observation value 추출 — Integer/String/CodeableConcept/Quantity."""
    if o.get("valueInteger") is not None:
        return o["valueInteger"]
    if o.get("valueString") is not None:
        return o["valueString"]
    vcc = o.get("valueCodeableConcept")
    if vcc:
        return vcc.get("text") or ((vcc.get("coding") or [{}])[0].get("code"))
    vq = o.get("valueQuantity")
    if vq is not None:
        return vq.get("value")
    return None


def _obs_coded_value(resources: list, system: str, code: str):
    """code.coding(system,code) 일치 Observation 중 **effectiveDateTime 최신** → value(시계열 다중 노출 대응)."""
    best = None  # (ts, value)
    for o in resources:
        if not any(c.get("system") == system and c.get("code") == code
                   for c in ((o.get("code") or {}).get("coding") or [])):
            continue
        val = _obs_value_of(o)
        if val is None:
            continue
        ts = o.get("effectiveDateTime") or o.get("issued") or ""
        if best is None or ts >= best[0]:   # 최신 우선(동률/무시각은 나중 항목)
            best = (ts, val)
    return best[1] if best else None


def _obs_latest_ts(resources: list, system: str, code: str) -> str | None:
    """code.coding(system,code) 일치 Observation의 최신 effectiveDateTime(신선도 배지용)."""
    best = ""
    for o in resources:
        if any(c.get("system") == system and c.get("code") == code
               for c in ((o.get("code") or {}).get("coding") or [])):
            ts = o.get("effectiveDateTime") or o.get("issued") or ""
            if ts > best:
                best = ts
    return best or None


def _his_childpugh(obs_resources: list) -> dict | None:
    """HIS 계산 Child-Pugh 패널(authoritative). score 부재 시 None. asOf=최신 측정 시각(신선도)."""
    score = _obs_coded_value(obs_resources, _CHILDPUGH_SYS, "child-pugh-score")
    if score is None:
        return None
    return {"score": score,
            "childClass": _obs_coded_value(obs_resources, _CHILDPUGH_SYS, "child-pugh-class"),
            "ascites": _obs_coded_value(obs_resources, _HEPATIC_SYS, "ascites"),
            "meld": _obs_coded_value(obs_resources, _HEPATIC_SYS, "meld-score"),
            "encephalopathy": None,   # HIS 미보유(점수 합산만·정정 2026-07-13)
            "asOf": _obs_latest_ts(obs_resources, _CHILDPUGH_SYS, "child-pugh-score"),
            "source": "HIS 계산(authoritative)"}


def _his_consciousness(obs_resources: list) -> dict | None:
    """GCS(LOINC 9269-2·valueInteger)·의식 ACVPU(LOINC 80288-4). 착란=GCS<15 또는 ACVPU≠Alert."""
    gcs = _obs_coded_value(obs_resources, "http://loinc.org", "9269-2")
    acvpu = _obs_coded_value(obs_resources, "http://loinc.org", "80288-4")
    if gcs is None and acvpu is None:
        return None
    confused = (gcs is not None and float(gcs) < 15) or (
        acvpu is not None and str(acvpu).strip().upper() not in ("A", "ALERT"))
    return {"gcs": gcs, "acvpu": acvpu, "confused": confused}


def _his_central_line(obs_resources: list) -> bool:
    """중심정맥관 존재(HIS #447·HAI 감시 라인). Observation code=central-line(system urn:hospital-run:device)."""
    return any(c.get("system") == "urn:hospital-run:device" and c.get("code") == "central-line"
               for o in obs_resources for c in ((o.get("code") or {}).get("coding") or []))


def _his_recent_surgery(proc_resources: list, within_days: int = 30) -> dict | None:
    """Procedure에서 최근 수술 감지 + 마취시간>45분 파생(performedPeriod end 있으면). 날짜 부재 시 판정 보류."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    recent, major = False, False
    for p in proc_resources:
        if (p.get("status") or "completed") not in ("completed", "in-progress", "preparation"):
            continue
        period = p.get("performedPeriod") or {}
        start_s = period.get("start") or p.get("performedDateTime")
        if not start_s:
            continue
        try:
            start = datetime.fromisoformat(str(start_s).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if (now - start).days > within_days:
            continue
        recent = True
        end_s = period.get("end")
        if end_s:
            try:
                end = datetime.fromisoformat(str(end_s).replace("Z", "+00:00"))
                if (end - start).total_seconds() > 45 * 60:   # Caprini 대수술=마취 >45분
                    major = True
            except (ValueError, TypeError):
                pass
    if not recent:
        return None
    return {"recentSurgery": True, "majorByDuration": major}


# 임상 소견 자동감지(HIS 게이트 #11 사전배선) — 문제목록 Condition 텍스트/코드. 등급은 임상 확인.
_ASCITES_KW = ("ascites", "복수", "r18")
_ENCEPH_KW = ("hepatic encephalopathy", "간성뇌증", "간성 뇌증", "k72")  # 간성만(타 뇌증 오탐 방지)
_CONFUSION_KW = ("acute confusion", "delirium", "altered mental", "착란", "섬망", "지남력", "r41.0", "f05")


@router.get("/{patient_id}/liver-risk")
def liver_risk(
    patient_id: str,
    dialysis_twice_week: bool | None = Query(None),
    ast: float | None = Query(None), alt: float | None = Query(None),
    platelets: float | None = Query(None), bilirubin: float | None = Query(None),
    inr: float | None = Query(None), sodium: float | None = Query(None),
    albumin: float | None = Query(None), ascites: str | None = Query(None),
    encephalopathy: str | None = Query(None),
) -> dict:
    """간질환 위험 — FIB-4·APRI(섬유화 선별)·MELD-Na(말기 중증도)·Child-Pugh(간경변 등급). 검사값 자동+오버라이드.
    온디맨드·미저장·감사. 참고용 결정지원·진단 아님(FIB-4/APRI=선별·MELD-Na/Child-Pugh=간경변 대상)."""
    from ..risk.liver import apri, child_pugh, fib4, meld3, meld_na
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=liver-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    # Child-Pugh 임상 소견 자동감지(존재만·등급은 임상 확인) — silent none 가정으로 인한 과소평가 방지.
    low = " · ".join(c.lower() for c in conds if c)
    ascites_detected = _kw_hit(low, _ASCITES_KW)
    enceph_detected = _kw_hit(low, _ENCEPH_KW)
    # HIS SMART 채널(#11·PR445): HIS 계산 Child-Pugh + ascites/뇌증 등급(설정 시). 미설정 → None(무영향).
    his_obs = his.bundle_resources(_smart_search_safe(his, "Observation", patient=patient_id))
    his_cp = _his_childpugh(his_obs)
    his_ascites = _HIS_ASCITES_MAP.get(str(his_cp["ascites"]).lower()) if (his_cp and his_cp.get("ascites")) else None
    his_enceph = str(his_cp["encephalopathy"]).lower() if (his_cp and his_cp.get("encephalopathy")) else None
    # 등급 우선순위: query > HIS 등급 > none(감지만)
    asc_grade = ascites or his_ascites or "none"
    enc_grade = encephalopathy or his_enceph or "none"
    # 검사값: query 오버라이드 > Observation 자동 추출(오염 방지 매칭). 크레아티닌=혈청만.
    def lab(v, *keys, serum=False):
        if v is not None:
            return v
        src = _serum_cr_obs(obs) if serum else obs
        return _obs_value(src, *keys)
    ast_v = lab(ast, "ast", "aspartate", "sgot")
    alt_v = lab(alt, "alt", "alanine", "sgpt")
    plt_v = lab(platelets, "platelet")
    bili_v = lab(bilirubin, "bilirubin")
    inr_v = lab(inr, "inr")
    na_v = lab(sodium, "sodium")
    alb_v = lab(albumin, "albumin")
    cr_v = _obs_value(_serum_cr_obs(obs), "creatinine")
    fib = fib4(age=age, ast=ast_v, alt=alt_v, platelets=plt_v)
    apri_r = apri(ast=ast_v, platelets=plt_v)
    meld = meld_na(bilirubin=bili_v, inr=inr_v, creatinine=cr_v, sodium=na_v,
                   dialysis_twice_week=bool(dialysis_twice_week))
    from ..risk.sex_util import normalize_sex
    _sex_key = normalize_sex(patient.get("gender"))
    _female = (_sex_key == "F") if _sex_key is not None else None
    meld3_r = meld3(bilirubin=bili_v, inr=inr_v, creatinine=cr_v, sodium=na_v, albumin=alb_v,
                    female=_female, dialysis_twice_week=bool(dialysis_twice_week))
    cp = child_pugh(bilirubin=bili_v, albumin=alb_v, inr=inr_v,
                    ascites=asc_grade, encephalopathy=enc_grade)
    missing = [k for k, val in (("AST", ast_v), ("ALT", alt_v), ("혈소판", plt_v)) if val is None]
    meld_missing = [k for k, val in (("빌리루빈", bili_v), ("INR", inr_v), ("크레아티닌", cr_v)) if val is None]
    cp_missing = [k for k, val in (("빌리루빈", bili_v), ("알부민", alb_v), ("INR", inr_v)) if val is None]
    # 감지됐으나 등급 미확보(query·HIS 둘 다 없음) → Child-Pugh 과소평가 경고(none 가정 상태).
    cp_ungraded = []
    if cp:
        if ascites_detected and not (ascites or his_ascites):
            cp_ungraded.append("복수")
        if enceph_detected and not (encephalopathy or his_enceph):
            cp_ungraded.append("간성뇌증")
    # HIS 권위 Child-Pugh vs 트윈 파생 불일치(둘 다 등급 산출 시) — 교차검증
    cp_mismatch = None
    if his_cp and cp and his_cp.get("childClass"):
        cp_mismatch = str(his_cp["childClass"]).upper() != cp["childClass"]
    # FIB-4·APRI 섬유화 선별 일치도(둘 다 산출 시) — 병용 신뢰도
    concordant = None
    if fib and apri_r:
        concordant = fib["riskBand"] == apri_r["riskBand"]
    return {"data": {"fib4": fib, "apri": apri_r, "meldNa": meld, "meld3": meld3_r, "childPugh": cp,
                     "childPughHis": his_cp, "childPughMismatch": cp_mismatch,
                     "fibrosisConcordant": concordant,
                     "childPughDetected": {"ascites": ascites_detected, "encephalopathy": enceph_detected},
                     "childPughUngraded": cp_ungraded,
                     "fib4Note": None if fib else f"입력 부족({'·'.join(missing)}) → FIB-4 불가",
                     "meldNote": None if meld else f"입력 부족({'·'.join(meld_missing)}) → MELD-Na 불가",
                     "childPughNote": None if cp else f"입력 부족({'·'.join(cp_missing)}) → Child-Pugh 불가(복수·뇌증은 query)"},
            "meta": {"source": "HIS-FHIR Observation (on-demand)", "stored": False,
                     "note": "검사값 자동 추출(query 오버라이드 가능) · FIB-4·APRI=섬유화 선별(병용 권장) · MELD-Na=말기 중증도·Na 보정 · Child-Pugh=간경변 등급(복수·간성뇌증은 query 입력)"}}


@router.get("/{patient_id}/pneumonia-risk")
def pneumonia_risk(
    patient_id: str,
    confusion: bool | None = Query(None), urea_high: bool | None = Query(None),
    bun: float | None = Query(None), resp_rate: float | None = Query(None),
    sbp: float | None = Query(None), dbp: float | None = Query(None),
) -> dict:
    """폐렴 중증도 — CURB-65(CAP·입원/ICU 결정). BUN(검사)·활력(RR/BP·동의 게이트)·나이 자동+오버라이드.
    착란은 임상 입력(query). 온디맨드·미저장·감사. 참고용 결정지원·진단 아님(CAP 대상)."""
    from ..risk.pneumonia import curb65
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=pneumonia-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    # 착란: query > HIS GCS/ACVPU(SMART·#11) > 문제목록 자동감지(급성 착란/섬망 Condition).
    confusion_detected = _kw_hit(" · ".join(c.lower() for c in conds if c), _CONFUSION_KW)
    his_conscious = _his_consciousness(his.bundle_resources(
        _smart_search_safe(his, "Observation", patient=patient_id, category="survey")))
    if his_conscious and his_conscious.get("confused"):
        confusion_detected = True
    if confusion is None:
        confusion = confusion_detected
    # BUN(mg/dL): query > Observation("urea nitrogen"/"bun"). 'urea'(mmol/L)는 단위 상이 → 미매칭.
    if bun is None:
        bun = _obs_value(obs, "urea nitrogen", "bun")
    # 활력(RR/SBP/DBP): query > twin_vitals(동의 게이트). 동의 없거나 결측이면 override만.
    vitals_status = None
    if resp_rate is None or sbp is None or dbp is None:
        try:
            v = his.twin_vitals(patient_id)
        except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
            v = None
        if (v or {}).get("status") == "consent_required":
            vitals_status = "consent_required"
        else:
            vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
            latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
            if resp_rate is None:
                resp_rate = latest.get("respiratoryRate") or latest.get("rr")
            if sbp is None:
                sbp = latest.get("systolicBp")
            if dbp is None:
                dbp = latest.get("diastolicBp")
    curb = curb65(age=age, confusion=bool(confusion), bun=bun, urea_high=urea_high,
                  resp_rate=resp_rate, sbp=sbp, dbp=dbp)
    return {"data": {"curb65": curb, "vitalsStatus": vitals_status,
                     "confusionAutoDetected": confusion_detected, "consciousness": his_conscious,
                     "curbNote": None if curb else "나이 미상 → CURB-65 불가"},
            "meta": {"source": "HIS-FHIR Observation(GCS/ACVPU)+Condition+twin_vitals (on-demand)", "stored": False,
                     "note": "착란=HIS GCS/ACVPU(SMART)+문제목록 자동감지+query · 활력 동의 게이트 · 결측 과소평가 가능(missingInputs)"}}


# BISAP 흉수 자동감지 키워드 — 문제목록 Condition(영상 확진은 임상 입력이 정본·존재 감지만).
_PLEURAL_KW = ("pleural effusion", "흉수", "흉막삼출", "j90", "j91")


@router.get("/{patient_id}/pancreatitis-risk")
def pancreatitis_risk(
    patient_id: str,
    bun: float | None = Query(None), wbc: float | None = Query(None),
    impaired_mental: bool | None = Query(None), sirs: bool | None = Query(None),
    pleural_effusion: bool | None = Query(None),
    temperature: float | None = Query(None), pulse: float | None = Query(None),
    resp_rate: float | None = Query(None),
) -> dict:
    """급성 췌장염 조기 사망위험 — BISAP(입원 24h·<2점 <1%·≥3점 5–20%). BUN·WBC(검사)·활력(SIRS·
    동의 게이트)·의식(HIS GCS/ACVPU)·나이 자동 + 흉수/임상 오버라이드. 온디맨드·미저장·감사.
    참고용 결정지원·진단 아님(급성 췌장염 확진 대상)."""
    from ..risk.pancreatitis import bisap
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=pancreatitis-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    # 의식: query > HIS GCS/ACVPU(SMART·#11 — GCS<15 또는 ≠Alert). CURB-65 착란 소싱과 동일 경로.
    his_conscious = _his_consciousness(his.bundle_resources(
        _smart_search_safe(his, "Observation", patient=patient_id, category="survey")))
    mental_detected = bool(his_conscious and his_conscious.get("confused"))
    if impaired_mental is None and his_conscious is not None:
        impaired_mental = mental_detected
    # 흉수: query > 문제목록 자동감지(존재만·영상 판독이 정본이므로 임상 확인 권고)
    pleural_detected = _kw_hit(" · ".join(c.lower() for c in conds if c), _PLEURAL_KW)
    pleural_eff = pleural_detected if pleural_effusion is None else pleural_effusion
    # 검사: query > Observation 자동(오염 방지 — WBC는 요 에스터라제 배제). WBC 단위 ×10³/µL 가정.
    if bun is None:
        bun = _obs_value(obs, "urea nitrogen", "bun")
    if wbc is None:
        wbc = _obs_value(obs, "wbc", "white blood cell", "leukocyte")
    # 활력(SIRS: 체온·맥박·호흡수): query > twin_vitals(동의 게이트)
    vitals_status = None
    if temperature is None or pulse is None or resp_rate is None:
        try:
            v = his.twin_vitals(patient_id)
        except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
            v = None
        if (v or {}).get("status") == "consent_required":
            vitals_status = "consent_required"
        else:
            vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
            latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
            if temperature is None:
                temperature = latest.get("temperature") or latest.get("bodyTemperature")
            if pulse is None:
                pulse = latest.get("heartRate") or latest.get("pulse")
            if resp_rate is None:
                resp_rate = latest.get("respiratoryRate") or latest.get("rr")
    b = bisap(age=age, bun=bun, impaired_mental=impaired_mental, sirs=sirs,
              pleural_effusion=bool(pleural_eff), temperature=temperature, pulse=pulse,
              resp_rate=resp_rate, wbc=wbc)
    return {"data": {"bisap": b, "vitalsStatus": vitals_status,
                     "mentalAutoDetected": mental_detected, "consciousness": his_conscious,
                     "pleuralEffusionDetected": pleural_detected,
                     "bisapNote": None if b else "나이 미상 → BISAP 불가"},
            "meta": {"source": "HIS-FHIR Observation(GCS/ACVPU)+Condition+twin_vitals (on-demand)", "stored": False,
                     "note": "급성 췌장염 확진·입원 24h 내 값 대상 · 검사/활력/의식 자동(query 오버라이드) · "
                             "흉수=영상/임상 입력 권고(문제목록 감지는 보조) · 결측 과소평가 가능"}}


# GBS 자동감지 키워드 — 문제목록 Condition. 존재만 감지(오버라이드 가능). 짧은 코드는 단어경계(_kw_hit).
_GIB_HEPATIC_KW = ("cirrhosis", "간경변", "chronic liver", "liver disease", "간질환",
                   "hepatic failure", "간부전", "k70", "k74")
_GIB_MELENA_KW = ("melena", "melaena", "흑색변", "혈변")
_GIB_SYNCOPE_KW = ("syncope", "실신")


@router.get("/{patient_id}/gi-bleed-risk")
def gi_bleed_risk(
    patient_id: str,
    bun: float | None = Query(None), urea: float | None = Query(None),
    hemoglobin: float | None = Query(None), sbp: float | None = Query(None),
    pulse: float | None = Query(None),
    melena: bool | None = Query(None), syncope: bool | None = Query(None),
    hepatic_disease: bool | None = Query(None), cardiac_failure: bool | None = Query(None),
) -> dict:
    """상부위장관 출혈 위험 — Glasgow-Blatchford(0–1점 외래 가능·개입 필요 예측). 검사(BUN·Hb)·활력
    (SBP/맥박·동의 게이트)·문제목록(간질환·심부전·흑색변·실신) 자동 + 오버라이드. 온디맨드·미저장·감사.
    참고용 결정지원·진단 아님(상부위장관 출혈 의심/확진 대상)."""
    from ..risk.gi_bleed import glasgow_blatchford
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=gi-bleed-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    low = " · ".join(c.lower() for c in conds if c)
    det = {"hepatic_disease": _kw_hit(low, _GIB_HEPATIC_KW),
           "cardiac_failure": _kw_hit(low, _AFIB_KW["chf"]),
           "melena": _kw_hit(low, _GIB_MELENA_KW),
           "syncope": _kw_hit(low, _GIB_SYNCOPE_KW)}
    # 오버라이드(query) > 문제목록 자동감지
    hepatic_eff = det["hepatic_disease"] if hepatic_disease is None else hepatic_disease
    cardiac_eff = det["cardiac_failure"] if cardiac_failure is None else cardiac_failure
    melena_eff = det["melena"] if melena is None else melena
    syncope_eff = det["syncope"] if syncope is None else syncope
    # 검사: query > Observation 자동 추출(오염 방지 매칭 — Hb는 HbA1c/MCH 배제)
    if bun is None and urea is None:
        bun = _obs_value(obs, "urea nitrogen", "bun")
    if hemoglobin is None:
        hemoglobin = _obs_value(obs, "hemoglobin", "hb")
    # 활력(SBP·맥박): query > twin_vitals(동의 게이트). 동의 없으면 override만.
    vitals_status = None
    if sbp is None or pulse is None:
        try:
            v = his.twin_vitals(patient_id)
        except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
            v = None
        if (v or {}).get("status") == "consent_required":
            vitals_status = "consent_required"
        else:
            vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
            latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
            if sbp is None:
                sbp = latest.get("systolicBp")
            if pulse is None:
                pulse = latest.get("heartRate") or latest.get("pulse")
    gbs = glasgow_blatchford(sex=patient.get("gender"), bun=bun, urea=urea, hemoglobin=hemoglobin,
                             sbp=sbp, pulse=pulse, melena=bool(melena_eff), syncope=bool(syncope_eff),
                             hepatic_disease=bool(hepatic_eff), cardiac_failure=bool(cardiac_eff))
    gbs_missing = [k for k, v_ in (("BUN/요소", bun if urea is None else urea),
                                   ("혈색소", hemoglobin), ("수축기혈압", sbp)) if v_ is None]
    return {"data": {"glasgowBlatchford": gbs, "vitalsStatus": vitals_status,
                     "detectedConditions": det,
                     "gbsNote": None if gbs else
                     ("성별 미상 → Hb 밴드 산출 불가" if gbs is None and not gbs_missing
                      else f"입력 부족({'·'.join(gbs_missing)}) → GBS 불가")},
            "meta": {"source": "HIS-FHIR Observation+Condition+twin_vitals (on-demand)", "stored": False,
                     "note": "상부위장관 출혈 의심/확진 대상 · 검사/활력/문제목록 자동(query 오버라이드) · "
                             "흑색변/실신 등 결측=0 처리 → 과소평가 가능"}}


@router.get("/{patient_id}/pe-risk")
def pe_risk(
    patient_id: str,
    clinical_dvt_signs: bool | None = Query(None), pe_top_diagnosis: bool | None = Query(None),
    immobilization_surgery: bool | None = Query(None), hemoptysis: bool | None = Query(None),
    tachycardia: bool | None = Query(None), malignancy: bool | None = Query(None),
    prior_vte: bool | None = Query(None),
) -> dict:
    """폐색전 사전확률 — Wells PE(D-dimer/영상 결정 전). 문제목록(암·과거 VTE)·활력(HR>100) 자동+오버라이드.
    임상 항목(DVT 징후·PE 최우선 진단·부동/수술·객혈)은 임상 입력(query). 온디맨드·미저장·감사.
    참고용 사전확률·진단 아님(확진은 D-dimer/CT)."""
    from ..risk.wells import wells_pe
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=pe-risk", patient_id)
    his = HISClient()
    try:
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    low = " · ".join(c.lower() for c in conds if c)
    malig_det = _kw_hit(low, _VTE_KW["active_cancer"])
    vte_det = _kw_hit(low, _VTE_KW["previous_vte"])
    # HIS Procedure(SMART·#9): 최근(≤4주) 수술 → immobilization_surgery(1.5점) 자동.
    surg = _his_recent_surgery(his.bundle_resources(
        _smart_search_safe(his, "Procedure", subject=f"Patient/{patient_id}")), within_days=28)
    surg_det = bool(surg and surg.get("recentSurgery"))
    # 빈맥(HR>100): query > twin_vitals(동의 게이트)
    vitals_status = None
    if tachycardia is None:
        try:
            v = his.twin_vitals(patient_id)
        except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
            v = None
        if (v or {}).get("status") == "consent_required":
            vitals_status = "consent_required"
        else:
            vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
            latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
            hr = latest.get("heartRate") or latest.get("hr")
            tachycardia = (hr is not None and float(hr) > 100)
    wells = wells_pe(
        clinical_dvt_signs=bool(clinical_dvt_signs), pe_top_diagnosis=bool(pe_top_diagnosis),
        tachycardia=bool(tachycardia),
        immobilization_surgery=(surg_det if immobilization_surgery is None else immobilization_surgery),
        prior_vte=(vte_det if prior_vte is None else prior_vte),
        hemoptysis=bool(hemoptysis),
        malignancy=(malig_det if malignancy is None else malignancy))
    return {"data": {"wellsPe": wells, "vitalsStatus": vitals_status,
                     "detected": {"malignancy": malig_det, "prior_vte": vte_det, "recent_surgery": surg_det}},
            "meta": {"source": "HIS-FHIR Condition + Procedure(SMART) + twin_vitals (on-demand)", "stored": False,
                     "note": "암·과거 VTE=문제목록 자동 · 최근 수술=Procedure(SMART) · HR>100=활력(동의) · 나머지 임상 항목=query"}}


@router.get("/{patient_id}/dvt-risk")
def dvt_risk(
    patient_id: str,
    paralysis_immobilization: bool | None = Query(None), bedridden_surgery: bool | None = Query(None),
    tenderness: bool | None = Query(None), leg_swollen: bool | None = Query(None),
    calf_swelling: bool | None = Query(None), pitting_edema: bool | None = Query(None),
    collateral_veins: bool | None = Query(None), alternative_dx: bool | None = Query(None),
    active_cancer: bool | None = Query(None), prior_dvt: bool | None = Query(None),
) -> dict:
    """심부정맥혈전 사전확률 — Wells DVT(압박초음파/D-dimer 결정 전). 문제목록(암·과거 DVT) 자동+오버라이드.
    임상 항목(압통·부종·측부정맥·대체진단)은 임상 입력(query). 온디맨드·미저장·감사.
    참고용 사전확률·진단 아님(확진은 압박초음파)."""
    from ..risk.wells import wells_dvt
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=dvt-risk", patient_id)
    his = HISClient()
    try:
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    low = " · ".join(c.lower() for c in conds if c)
    malig_det = _kw_hit(low, _VTE_KW["active_cancer"])
    dvt_det = _kw_hit(low, ("deep vein", "dvt", "심부정맥", "정맥혈전"))   # 과거 DVT(폐색전 제외)
    wells = wells_dvt(
        active_cancer=(malig_det if active_cancer is None else active_cancer),
        prior_dvt=(dvt_det if prior_dvt is None else prior_dvt),
        paralysis_immobilization=bool(paralysis_immobilization), bedridden_surgery=bool(bedridden_surgery),
        tenderness=bool(tenderness), leg_swollen=bool(leg_swollen), calf_swelling=bool(calf_swelling),
        pitting_edema=bool(pitting_edema), collateral_veins=bool(collateral_veins),
        alternative_dx=bool(alternative_dx))
    return {"data": {"wellsDvt": wells, "detected": {"malignancy": malig_det, "prior_dvt": dvt_det}},
            "meta": {"source": "HIS-FHIR Condition (on-demand)", "stored": False,
                     "note": "암·과거 DVT=문제목록 자동(정정 가능) · 임상 항목(압통·부종·측부정맥·대체진단)=query 입력"}}


# PESI 만성폐질환 자동감지(COPD + 천식·간질성 — 과대감지는 상향 분류라 보수 방향·오버라이드 가능).
_PESI_LUNG_KW = ("copd", "chronic obstructive", "만성폐쇄성폐", "asthma", "천식",
                 "interstitial lung", "간질성폐", "pulmonary fibrosis", "폐섬유")


@router.get("/{patient_id}/pe-severity")
def pe_severity(
    patient_id: str,
    male: bool | None = Query(None), cancer: bool | None = Query(None),
    heart_failure: bool | None = Query(None), chronic_lung: bool | None = Query(None),
    altered_mental: bool | None = Query(None),
    hr: float | None = Query(None), sbp: float | None = Query(None),
    resp_rate: float | None = Query(None), temp: float | None = Query(None),
    spo2: float | None = Query(None),
    symptomatic: bool | None = Query(None),
    troponin_elevated: bool | None = Query(None), rv_dysfunction: bool | None = Query(None),
    hypotension_transient: bool = Query(False), hypoperfusion: bool = Query(False),
    hypotension_persistent: bool = Query(False), refractory_shock: bool = Query(False),
    respiratory_compromise: bool | None = Query(None),
) -> dict:
    """폐색전 중증도 — PESI·sPESI(확진 PE 30일 사망) + 2026 AHA/ACC Category A–E.
    나이·성별·문제목록(암·심부전·만성폐)·의식(GCS/ACVPU)·활력(HR/SBP/RR/체온/SpO2·동의 게이트) 자동+오버라이드.
    혈역학(D/E)·트로포닌·RV·증상 여부는 임상 입력(query). 온디맨드·미저장·감사.
    참고용 결정지원·진단 아님(확진 PE 대상·사전확률은 pe-risk Wells)."""
    from ..risk.pe_severity import pe_category, pesi, spesi
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=pe-severity", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    _sex = str(patient.get("gender", "")).lower()
    if male is None:
        male = True if _sex.startswith("m") else (False if _sex.startswith("f") else None)
    low = " · ".join(c.lower() for c in conds if c)
    detected = {"cancer": _kw_hit(low, _VTE_KW["active_cancer"]),
                "heart_failure": _kw_hit(low, _CAPRINI_KW["chf"]),
                "chronic_lung": _kw_hit(low, _PESI_LUNG_KW),
                "altered_mental": _kw_hit(low, _CONFUSION_KW)}
    # 의식변화: query > HIS GCS/ACVPU(SMART·#11) > 문제목록(pneumonia-risk와 동일 패턴).
    his_conscious = _his_consciousness(his.bundle_resources(
        _smart_search_safe(his, "Observation", patient=patient_id, category="survey")))
    if his_conscious and his_conscious.get("confused"):
        detected["altered_mental"] = True
    cancer = detected["cancer"] if cancer is None else cancer
    heart_failure = detected["heart_failure"] if heart_failure is None else heart_failure
    chronic_lung = detected["chronic_lung"] if chronic_lung is None else chronic_lung
    altered_mental = detected["altered_mental"] if altered_mental is None else altered_mental
    # 활력(HR/SBP/RR/체온/SpO2): query > twin_vitals(동의 게이트).
    vitals_status = None
    if None in (hr, sbp, resp_rate, temp, spo2):
        try:
            v = his.twin_vitals(patient_id)
        except Exception:  # noqa: BLE001 — 보조정보, 실패 비차단
            v = None
        if (v or {}).get("status") == "consent_required":
            vitals_status = "consent_required"
        else:
            vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
            latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
            hr = hr if hr is not None else (latest.get("heartRate") or latest.get("hr"))
            sbp = sbp if sbp is not None else latest.get("systolicBp")
            resp_rate = resp_rate if resp_rate is not None else (
                latest.get("respiratoryRate") or latest.get("rr"))
            temp = temp if temp is not None else (latest.get("temperature") or latest.get("temp"))
            spo2 = spo2 if spo2 is not None else (latest.get("spo2") or latest.get("oxygenSaturation"))
    p = pesi(age=age, male=male, cancer=bool(cancer), heart_failure=bool(heart_failure),
             chronic_lung=bool(chronic_lung), hr=hr, sbp=sbp, resp_rate=resp_rate,
             temp=temp, altered_mental=bool(altered_mental), spo2=spo2)
    s = spesi(age=age, cancer=bool(cancer),
              chronic_cardiopulmonary=bool(heart_failure or chronic_lung),
              hr=hr, sbp=sbp, spo2=spo2)
    # 호흡 수식어 R 근사: RR>25 또는 SpO2<90(산소요구량은 활력에 부재 — 오버라이드 가능).
    resp_auto = bool((resp_rate is not None and float(resp_rate) > 25)
                     or (spo2 is not None and float(spo2) < 90))
    cat = pe_category(
        symptomatic=(True if symptomatic is None else symptomatic),
        spesi_score=(s or {}).get("score"), pesi_class=(p or {}).get("pesiClass"),
        troponin_elevated=troponin_elevated, rv_dysfunction=rv_dysfunction,
        hypotension_transient=hypotension_transient, hypoperfusion=hypoperfusion,
        hypotension_persistent=hypotension_persistent, refractory_shock=refractory_shock,
        respiratory_compromise=(resp_auto if respiratory_compromise is None
                                else respiratory_compromise))
    # 저혈압 관측됐는데 혈역학 입력이 없으면 D/E 감별 불가 — 표면화(임상 입력 요구).
    hypotension_unclassified = bool(
        sbp is not None and float(sbp) < 90
        and not (hypotension_transient or hypotension_persistent or refractory_shock))
    return {"data": {"pesi": p, "spesi": s, "category": cat, "detected": detected,
                     "consciousness": his_conscious, "vitalsStatus": vitals_status,
                     "respiratoryAutoDetected": resp_auto,
                     "hypotensionUnclassified": hypotension_unclassified,
                     "severityNote": None if p else "나이 미상 → PESI/sPESI 불가"},
            "meta": {"source": "HIS-FHIR Patient+Condition+Observation(GCS/ACVPU)+twin_vitals (on-demand)",
                     "stored": False,
                     "note": "나이·성별·문제목록·의식·활력 자동(오버라이드 가능) · 혈역학(D/E)·트로포닌·RV·증상=임상 입력 · "
                             "결측 과소평가 가능(missingInputs) · SBP<90 관측 시 D/E 감별은 임상 입력 필요"}}


# Caprini 인자 문제목록 자동감지 키워드(나머지 인자는 factors query·단어경계 매칭).
_CAPRINI_KW = {
    "malignancy": _VTE_KW["active_cancer"],
    "prior_vte": _VTE_KW["previous_vte"],
    "other_thrombophilia": ("thrombophilia", "factor v leiden", "antiphospholipid", "혈전성향",
                            "lupus anticoagulant", "antithrombin"),
    "chf": ("heart failure", "chf", "심부전", "cardiac failure"),
    "copd": ("copd", "chronic obstructive", "만성폐쇄성폐"),
    "lung_disease": ("pneumonia", "폐렴", "respiratory failure", "호흡부전"),
    "acute_mi": ("myocardial infarction", "심근경색"),
    "stroke": ("stroke", "뇌졸중", "뇌경색"),
    "ibd": ("inflammatory bowel", "crohn", "ulcerative colitis", "염증성 장", "크론"),
    "varicose_veins": ("varicose", "정맥류"),
}


@router.get("/{patient_id}/caprini-risk")
def caprini_risk(
    patient_id: str,
    bmi: float | None = Query(None),
    factors: str | None = Query(None, description="쉼표구분 인자키(예: major_open_surgery,central_venous_access)"),
) -> dict:
    """외과 정맥혈전(VTE) 위험 — Caprini RAM 2005. 나이·BMI·문제목록 자동 + 수술/기타 인자(factors query).
    온디맨드·미저장·감사. 참고용 결정지원·진단 아님(외과 예방 대상)."""
    from ..risk.inpatient import caprini_vte
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=caprini-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
        conds = [t for t in (_code_text(c) for c in his.bundle_resources(
            his.fhir_search("Condition", subject=f"Patient/{patient_id}", _count=20))) if t]
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    age = _age(patient)
    if bmi is None:
        bmi = _obs_value(obs, "body mass index", "bmi")
    low = " · ".join(c.lower() for c in conds if c)
    detected = {k for k, kws in _CAPRINI_KW.items() if _kw_hit(low, kws)}
    # HIS Procedure(SMART·#9): 최근 수술 → recent_major_surgery(1점) · 마취>45분 → major_open_surgery(2점).
    surg = _his_recent_surgery(his.bundle_resources(_smart_search_safe(his, "Procedure", subject=f"Patient/{patient_id}")))
    if surg:
        detected.add("recent_major_surgery")
        if surg.get("majorByDuration"):
            detected.add("major_open_surgery")
    # HIS 중심정맥관(SMART Observation·#447): central-line → central_venous_access(2점). ⚠HAI 감시 라인 한정.
    cvc = _his_central_line(his.bundle_resources(_smart_search_safe(his, "Observation", patient=patient_id)))
    if cvc:
        detected.add("central_venous_access")
    override = {f.strip() for f in (factors or "").split(",") if f.strip()}
    caprini = caprini_vte(age=age, bmi=bmi, factors=detected | override)
    return {"data": {"caprini": caprini, "detectedFactors": sorted(detected),
                     "recentSurgery": surg, "centralLine": cvc},
            "meta": {"source": "HIS-FHIR + Procedure/Observation(SMART) (on-demand)", "stored": False,
                     "note": "나이·BMI·문제목록·최근수술(Procedure)·중심정맥관(HAI 감시 한정) 자동 + 석고/응고인자는 factors query · 미입력 인자는 미충족(과소평가 가능)"}}


@router.get("/{patient_id}/early-warning")
def early_warning(patient_id: str) -> dict:
    """NEWS2 임상 악화 조기경보 — twin_vitals(동의 게이트) 활력에서 산출. 온디맨드·미저장·감사.
    의식수준(ACVPU)·산소보충은 활력에 통상 부재 → Alert/air 가정(가정 플래그 표기)."""
    from ..risk.news2 import news2_score
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=early-warning", patient_id)
    his = HISClient()
    try:
        v = his.twin_vitals(patient_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    if (v or {}).get("status") == "consent_required":
        return {"data": {"status": "consent_required"}, "meta": {"stored": False}}
    vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
    latest = max(vs, key=lambda r: r.get("measuredAt", "")) if vs else {}
    if not latest:
        return {"data": {"status": "no_vitals"}, "meta": {"stored": False}}
    score = news2_score(
        respiratory_rate=latest.get("respiratoryRate") or latest.get("rr"),
        spo2=latest.get("spo2") or latest.get("oxygenSaturation"),
        on_oxygen=bool(latest.get("onOxygen") or latest.get("oxygenSupplement")),
        systolic_bp=latest.get("systolicBp"),
        pulse=latest.get("heartRate") or latest.get("hr"),
        temperature=latest.get("temperature") or latest.get("temp"),
        consciousness=latest.get("consciousness") or "A",
    )
    # 활력에 통상 부재한 입력의 가정 사실 표면화
    assumed = []
    if not (latest.get("consciousness")):
        assumed.append("consciousness=Alert")
    if not (latest.get("onOxygen") or latest.get("oxygenSupplement")):
        assumed.append("air(no O2)")
    score["assumed"] = assumed
    return {"data": {"status": "ok", "news2": score, "measuredAt": latest.get("measuredAt")},
            "meta": {"source": "twin_vitals (on-demand)", "stored": False}}


@router.get("/{patient_id}/risk-cards")
def risk_cards_bundle(patient_id: str) -> dict:
    """P1b 위험카드 번들(perf-ux-enhancement.plan §P1b — A/B 실측용 스트랭글러).
    카드 8종 엔드포인트와 **동일 계산**을 요청스코프 HIS 메모(`request_memo`)로 1회 소싱해 일괄 반환
    → 총 HIS 호출 8~9회 수준(개별 호출 합 ≈25~35회 대비). 임상 입력(오버라이드)은 개별 카드 엔드포인트
    유지(스트랭글러 — 프론트 전환은 A/B 판정 후). 카드별 실패는 해당 섹션 null+errors로 격리(부분 degrade).
    메모는 요청 수명(with 블록)만 — PHI 저장 아님. 온디맨드·미저장·감사(각 카드 로거 경유)."""
    from ..clients.his import request_memo
    sections: dict[str, object] = {}
    errors: dict[str, str] = {}

    def run(key, fn):
        try:
            sections[key] = fn()["data"]
        except Exception as e:  # noqa: BLE001 — 카드별 격리(부분 degrade)
            sections[key] = None
            errors[key] = type(e).__name__

    with request_memo():
        run("afib", lambda: afib_risk(patient_id, chf=None, hypertension=None, diabetes=None,
                                      prior_stroke=None, vascular_disease=None, bleeding_history=None,
                                      abnormal_liver=None, labile_inr=None, antiplatelet_nsaid=None,
                                      alcohol_excess=None))
        run("inpatient", lambda: inpatient_risk(patient_id, reduced_mobility=None, recent_trauma_surgery=None,
                                                hormonal_treatment=None, bmi=None,
                                                cannot_spell_world_backward=None, disoriented=None,
                                                illness_severe=None))
        run("caprini", lambda: caprini_risk(patient_id, bmi=None, factors=None))
        run("pneumonia", lambda: pneumonia_risk(patient_id, confusion=None, urea_high=None, bun=None,
                                                resp_rate=None, sbp=None, dbp=None))
        run("pe", lambda: pe_risk(patient_id, clinical_dvt_signs=None, pe_top_diagnosis=None,
                                  immobilization_surgery=None, hemoptysis=None, tachycardia=None,
                                  malignancy=None, prior_vte=None))
        run("peSeverity", lambda: pe_severity(patient_id, male=None, cancer=None, heart_failure=None,
                                              chronic_lung=None, altered_mental=None, hr=None, sbp=None,
                                              resp_rate=None, temp=None, spo2=None, symptomatic=None,
                                              troponin_elevated=None, rv_dysfunction=None,
                                              hypotension_transient=False, hypoperfusion=False,
                                              hypotension_persistent=False, refractory_shock=False,
                                              respiratory_compromise=None))
        run("dvt", lambda: dvt_risk(patient_id, paralysis_immobilization=None, bedridden_surgery=None,
                                    tenderness=None, leg_swollen=None, calf_swelling=None,
                                    pitting_edema=None, collateral_veins=None, alternative_dx=None,
                                    active_cancer=None, prior_dvt=None))
        run("liver", lambda: liver_risk(patient_id, dialysis_twice_week=None, ast=None, alt=None,
                                        platelets=None, bilirubin=None, inr=None, sodium=None,
                                        albumin=None, ascites=None, encephalopathy=None))
        run("giBleed", lambda: gi_bleed_risk(patient_id, bun=None, urea=None, hemoglobin=None,
                                             sbp=None, pulse=None, melena=None, syncope=None,
                                             hepatic_disease=None, cardiac_failure=None))
        run("pancreatitis", lambda: pancreatitis_risk(patient_id, bun=None, wbc=None,
                                                      impaired_mental=None, sirs=None,
                                                      pleural_effusion=None, temperature=None,
                                                      pulse=None, resp_rate=None))
    return {"data": sections,
            "meta": {"stored": False, "errors": errors or None,
                     "source": "HIS-FHIR (요청스코프 메모 1회 소싱 — request_memo)",
                     "note": "카드 10종 일괄(자동값 전용) · 임상 입력 오버라이드는 개별 카드 엔드포인트 · "
                             "카드별 실패는 null+errors 격리"}}


@router.post("/{patient_id}/writeback/risk")
def writeback_risk(patient_id: str, x_twin_user: str | None = Header(default=None)) -> dict:
    """트윈 검증 위험을 HIS FHIR RiskAssessment로 기록(A4-3) — 온디맨드·의료진 액션.
    **per-user SMART 토큰**(환자 스코프)로 write → 타 환자 write 차단(IDOR). AI-flag·동의게이트·감사."""
    from datetime import datetime, timezone

    from ..errors import ext_error
    from ..writeback import (ConsentRequired, SmartSessionRequired, WritebackError,
                             user_token, write_risk_assessment)
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=writeback-risk", patient_id)
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=f"Patient/{patient_id}", _count=100))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    base = clinical.project(**_factors(patient, obs))
    if base.get("pediatric"):
        raise HTTPException(status_code=422, detail={"error": {"code": "NOT_APPLICABLE",
                            "message": "소아 — 성인 위험모델 미적용, write 생략"}})
    try:
        token = user_token(x_twin_user, patient_id)   # IDOR 차단: 토큰-환자 일치 강제
        res = write_risk_assessment(patient_id, base, datetime.now(timezone.utc).isoformat(), token)
    except SmartSessionRequired as e:
        raise HTTPException(status_code=403, detail={"error": {"code": "SMART_SESSION_REQUIRED", "message": str(e)}})
    except ConsentRequired:
        return {"data": {"written": False, "status": "consent_required"},
                "meta": {"note": "환자 트윈/AI 활용 동의 필요(HIS 게이트)"}}
    except WritebackError as e:
        raise ext_error("WRITEBACK_ERROR", e)
    return {"data": {"written": True, **res},
            "meta": {"source": "HIS FHIR RiskAssessment (write-back, per-user)", "aiFlag": True, "onDemand": True}}


@router.post("/{patient_id}/writeback/sbar")
def writeback_sbar(patient_id: str, db: Session = Depends(get_db),
                   x_twin_user: str | None = Header(default=None)) -> dict:
    """SBAR 인계를 HIS FHIR DocumentReference로 기록(A4-3 2단계) — 온디맨드·의료진 액션.
    **per-user SMART 토큰**(환자 스코프)로 write → IDOR 차단. AI-flag·동의게이트·감사."""
    from datetime import datetime, timezone

    from ..errors import ext_error
    from ..writeback import (ConsentRequired, SmartSessionRequired, WritebackError,
                             user_token, write_document_reference)
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=writeback-sbar", patient_id)
    sbar = patient_handoff(patient_id, db)["data"]["sbar"]
    try:
        token = user_token(x_twin_user, patient_id)   # IDOR 차단
        res = write_document_reference(patient_id, sbar, datetime.now(timezone.utc).isoformat(), token)
    except SmartSessionRequired as e:
        raise HTTPException(status_code=403, detail={"error": {"code": "SMART_SESSION_REQUIRED", "message": str(e)}})
    except ConsentRequired:
        return {"data": {"written": False, "status": "consent_required"},
                "meta": {"note": "환자 트윈/AI 활용 동의 필요(HIS 게이트)"}}
    except WritebackError as e:
        raise ext_error("WRITEBACK_ERROR", e)
    return {"data": {"written": True, **res},
            "meta": {"source": "HIS FHIR DocumentReference (write-back, per-user)", "aiFlag": True, "onDemand": True}}


class _SoapIn(BaseModel):
    S: str = ""
    O: str = ""  # noqa: E741 — SOAP Objective(임상 표준 약어, JSON 키 유지)
    A: str = ""
    P: str = ""


@router.post("/{patient_id}/writeback/soap")
def writeback_soap(patient_id: str, body: _SoapIn,
                   x_twin_user: str | None = Header(default=None)) -> dict:
    """경과기록 SOAP(임상의 검토·편집)를 HIS FHIR DocumentReference로 기록 — 온디맨드·의료진 액션.
    **per-user SMART 토큰**(환자 스코프)로 write → IDOR 차단. 트윈-assisted 플래그·동의게이트·감사."""
    from datetime import datetime, timezone

    from ..errors import ext_error
    from ..writeback import (ConsentRequired, SmartSessionRequired, WritebackError,
                             user_token, write_soap_note)
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=writeback-soap", patient_id)
    soap = {"S": body.S, "O": body.O, "A": body.A, "P": body.P}
    if not any(soap.values()):
        raise HTTPException(status_code=400, detail={"error": {"code": "EMPTY_SOAP", "message": "SOAP 내용이 비어 있습니다"}})
    try:
        token = user_token(x_twin_user, patient_id)   # IDOR 차단
        res = write_soap_note(patient_id, soap, datetime.now(timezone.utc).isoformat(), token)
    except SmartSessionRequired as e:
        raise HTTPException(status_code=403, detail={"error": {"code": "SMART_SESSION_REQUIRED", "message": str(e)}})
    except ConsentRequired:
        return {"data": {"written": False, "status": "consent_required"},
                "meta": {"note": "환자 트윈/AI 활용 동의 필요(HIS 게이트)"}}
    except WritebackError as e:
        raise ext_error("WRITEBACK_ERROR", e)
    return {"data": {"written": True, **res},
            "meta": {"source": "HIS FHIR DocumentReference (SOAP write-back, per-user)", "aiFlag": True, "onDemand": True}}


def _code_text(res: dict) -> str | None:
    c = res.get("code", {}) or {}
    return c.get("text") or (c.get("coding", [{}]) or [{}])[0].get("display")


@router.get("/{patient_id}/assist")
def patient_assist(patient_id: str) -> dict:
    """P5-2 아바타: 비식별 진단 컨텍스트 → AI 환자 설명/가이드. 온디맨드·미저장·감사."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=assist", patient_id)
    his = HISClient()
    ref = f"Patient/{patient_id}"
    try:
        patient = his.fhir_read("Patient", patient_id)
        conds = his.bundle_resources(his.fhir_search("Condition", subject=ref, _count=10))
        obs = his.bundle_resources(his.fhir_search("Observation", subject=ref, _count=100))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    f = _factors(patient, obs)
    dx = [t for t in (_code_text(c) for c in conds) if t][:3]
    diagnosis = (dx[0] if dx else "제2형 당뇨병")          # explain은 단순 진단어에 안정적
    ctx = f"{', '.join(dx) or diagnosis} · {f['age']}세 {f['sex']} · HbA1c {f['hba1c']}"  # 표시용(비식별)
    try:
        res = AIClient().medical_explain(diagnosis)
    except Exception as e:  # noqa: BLE001
        return {"data": {"context": ctx, "guidance": None, "raw": {},
                         "error": f"AI 설명 생성 실패: {str(e)[:120]}"},
                "meta": {"source": "AI medical/explain", "stored": False, "deidentified": True}}
    guidance = next((res.get(k) for k in ("explanation", "content", "answer", "text",
                     "patient_explanation", "explain", "result", "message") if isinstance(res.get(k), str)), None)
    key_points = res.get("key_points")
    # AI가 JSON-문자열로 감싸 주는 경우 정제
    if guidance and guidance.strip().startswith("{"):
        s = guidance.strip().lstrip("{").rstrip("}")
        s = "{" + s + "}"
        try:
            inner = json.loads(s)
            guidance = inner.get("explanation") or guidance
            key_points = key_points or inner.get("key_points")
        except Exception:  # noqa: BLE001
            m = re.search(r'"explanation"\s*:\s*"([^"]+)"', guidance)
            if m:
                guidance = m.group(1)
    return {"data": {"context": ctx, "diagnosis": diagnosis, "guidance": guidance,
                     "keyPoints": key_points if isinstance(key_points, list) else None,
                     "disclaimer": res.get("disclaimer")},
            "meta": {"source": "AI medical/explain (on-demand)", "stored": False, "deidentified": True}}


def _clinical_summary(patient_id: str, db: Session) -> tuple[str, list[str]]:
    """Patient-360 → **비식별** 임상 요약 텍스트 + 근거 키워드. name/mrn 절대 미포함.
    (D단계 내러티브용 — age/sex·진단명·약물명·위험점수·활성알림만)."""
    o = patient_overview(patient_id, db)["data"]
    rp = o.get("riskProjection") or {}
    dem = o.get("demographics") or {}
    his = HISClient()
    ref = f"Patient/{patient_id}"
    conds = [t for t in (_code_text(c) for c in
             his.bundle_resources(his.fhir_search("Condition", subject=ref, _count=10))) if t][:8]
    meds: list[str] = []
    try:  # 약물은 best-effort — 허용목록 게이트 시 SBAR/내러티브 전체가 죽지 않게
        for m in his.bundle_resources(his.fhir_search("MedicationRequest", subject=ref, _count=20)):
            mc = m.get("medicationCodeableConcept", {}) or {}
            nm = mc.get("text") or ((mc.get("coding") or [{}])[0].get("display"))
            if nm and nm not in meds:
                meds.append(nm)
    except Exception:  # noqa: BLE001
        pass
    parts = [f"{dem.get('age')}세 {dem.get('sex')}"]  # name 제외(비식별)
    if conds:
        parts.append("진단: " + ", ".join(conds))
    if meds:
        parts.append("약물: " + ", ".join(meds[:10]))
    risk_bits = []
    if rp.get("ascvd10yrPct") is not None:
        risk_bits.append(f"ASCVD 10년 {rp['ascvd10yrPct']}%({rp.get('ascvdCategory')})")
    if rp.get("ukpdsChd10yrPct") is not None:
        risk_bits.append(f"UKPDS CHD 10년 {rp['ukpdsChd10yrPct']}%")
    if rp.get("egfr") is not None:
        risk_bits.append(f"eGFR {rp['egfr']}({rp.get('ckdStage') or '-'})")
    if risk_bits:
        parts.append("위험: " + ", ".join(risk_bits))
    alerts = sorted({a.get("type") for a in (o.get("alerts") or []) if a.get("type")})
    if alerts:
        parts.append("활성 알림: " + ", ".join(alerts))
    summary = " · ".join(p for p in parts if p)
    keywords = [*conds[:5], *([rp.get("ckdStage")] if rp.get("ckdStage") else [])]
    return summary, [k for k in keywords if k]


def _parse_narrative(content: str) -> dict | None:
    """chat 응답에서 {status,cautions,guidance} JSON 추출(코드펜스·서론·중복/손상 JSON 견고 처리).

    LLM이 중복/미완결 JSON을 반환하는 경우가 있어: ①코드펜스 제거 → ②첫 '균형 중괄호'
    객체만 파싱(find~rfind 금지) → ③실패 시 status 필드만 정규식으로 관대 추출.
    어떤 경우에도 raw 덤프는 하지 않는다(손상 시 None 반환)."""
    if not content:
        return None
    s = content.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s).strip()
    start = s.find("{")
    if start == -1:
        return None
    depth, end = 0, -1
    for k in range(start, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                end = k
                break
    obj = None
    if end != -1:
        try:
            obj = json.loads(s[start:end + 1])
        except (ValueError, TypeError):
            obj = None
    if isinstance(obj, dict):
        return {"status": obj.get("status") if isinstance(obj.get("status"), str) else None,
                "cautions": [c for c in (obj.get("cautions") or []) if isinstance(c, str)],
                "guidance": [g for g in (obj.get("guidance") or []) if isinstance(g, str)]}
    # 손상 JSON — status 한 필드만 관대 추출(중복/미완결 대비). 없으면 None.
    m = re.search(r'"status"\s*:\s*"([^"]{1,800})"', s)
    if m:
        return {"status": m.group(1), "cautions": [], "guidance": []}
    return None


# 시스템 프롬프트는 `twin/prompts.py`에서 **버전과 함께** 형상관리한다
# (신청서 §11 프롬프트 파이프라인 버전·[표8-6] 변경 추적). 여기서 문자열을 인라인하지 말 것.
from ..prompts import ASK as _ASK_PROMPT  # noqa: E402
from ..prompts import NARRATIVE as _NARRATIVE_PROMPT  # noqa: E402


@router.get("/{patient_id}/narrative")
def patient_narrative(patient_id: str, db: Session = Depends(get_db),
                      evidence: bool = Query(default=False)) -> dict:
    """D단계 아바타 내러티브 — Patient-360 비식별 요약 → AI(LLM) 상태·주의·지도 내러티브.
    온디맨드·미저장·감사·비식별(name/mrn 미전송). evidence=true 시 X7 공유 KB 근거 결합."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=narrative", patient_id)
    summary, keywords = _clinical_summary(patient_id, db)
    narrative = {"status": None, "cautions": [], "guidance": []}
    err = None
    try:
        content = AIClient().chat([{"role": "system", "content": _NARRATIVE_PROMPT.text},
                                   {"role": "user", "content": f"환자(비식별): {summary}"}])
        # 파싱 실패 시 raw 덤프 금지 — status=None(프론트가 결정적 summary로 폴백)
        narrative = _parse_narrative(content) or {"status": None, "cautions": [], "guidance": [], "parseError": True}
    except Exception as e:  # noqa: BLE001
        err = str(e)[:120]   # AI 미가용 → 요약만 반환(무영향)
    cites = []
    if evidence and keywords:
        from ..evidence import cite
        cites = cite(keywords)
    return {"data": {"summary": summary, "narrative": narrative, "citations": cites, "error": err},
            "meta": {"source": "AI LLM narrative (on-demand)", "stored": False, "deidentified": True,
                     "promptVersion": _NARRATIVE_PROMPT.ref,
                     "disclaimer": "비식별 파생 내러티브 · 임상 판단 대체 아님"}}


class _NarrativeAsk(BaseModel):
    question: str


# H2: 의료진 자유질문이 AI로 전송되므로 명백한 식별자(주민번호·MRN류 긴 숫자열)를 서버측 차단.
_PHI_ID_RE = re.compile(r"\d{6}\s*-\s*\d{7}|\d{7,}")


@router.post("/{patient_id}/narrative/ask")
def patient_narrative_ask(patient_id: str, q: _NarrativeAsk, db: Session = Depends(get_db),
                          evidence: bool = Query(default=False)) -> dict:
    """D단계 대화 — 비식별 환자 요약 컨텍스트 + 의료진 질문 → AI 답변. 온디맨드·미저장·감사.
    evidence=true 시 X7 공유 KB 근거 결합. (질문은 의료진 입력 — 식별자 추정 숫자열은 서버 차단)."""
    question = (q.question or "").strip()
    if len(question) < 2:
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_QUERY", "message": "질문이 너무 짧습니다"}})
    if _PHI_ID_RE.search(question):  # H2: 주민번호/MRN 추정 → PHI 미입력 강제
        raise HTTPException(status_code=400, detail={"error": {"code": "PHI_SUSPECTED",
                            "message": "질문에 식별자 추정 숫자열 — 환자 식별정보는 입력하지 마세요(비식별 질의만)"}})
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=narrative-ask", patient_id)
    summary, keywords = _clinical_summary(patient_id, db)
    try:
        answer = AIClient().chat([{"role": "system", "content": _ASK_PROMPT.text},
                                  {"role": "user", "content": f"환자(비식별): {summary}\n\n질문: {question}"}])
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_CHAT_ERROR", e)
    cites = []
    if evidence and keywords:
        from ..evidence import cite
        cites = cite(keywords)
    return {"data": {"answer": answer, "citations": cites},
            "meta": {"source": "AI LLM (patient-context, on-demand)", "stored": False, "deidentified": True,
                     "promptVersion": _ASK_PROMPT.ref,
                     "disclaimer": "비식별 컨텍스트 기반 보조 답변 · 임상 판단 대체 아님"}}


@router.get("/{patient_id}/handoff")
def patient_handoff(patient_id: str, db: Session = Depends(get_db),
                    evidence: bool = Query(default=False)) -> dict:
    """SBAR 인계 요약 — 트윈+FHIR 데이터 기반 결정론적 생성(AI 비의존). 온디맨드·미저장·감사.
    X7: evidence=true 시 질환·위험 키워드로 공유 KB 근거 결합(비PHI 키워드만 AI 전달)."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=handoff", patient_id)
    o = patient_overview(patient_id, db)["data"]
    rp, cl, dem = o["riskProjection"], o["clinical"], o["demographics"]
    inp = rp.get("inputs", {})
    bed = f"병상 {o['bed']['twinId']}" if o.get("bed") else "병상 미배정"
    S = f"{dem.get('age')}세 {dem.get('sex')}, {bed}"
    B = (f"진단 {cl['conditions']}·약물 {cl['medications']}·알레르기 {cl['allergies']} · "
         f"HbA1c {inp.get('hba1c')}, eGFR {rp.get('egfr')}(CKD {rp.get('ckdStage')})")
    if rp.get("pediatric"):
        A = rp.get("note") or "소아 — 성인 위험모델 미적용"
        R = "소아 전용 평가·소아과 협진 권고(성인 ASCVD/UKPDS/statin 기준 부적용)"
    else:
        ukpds = f" · UKPDS 당뇨CHD {rp.get('ukpdsChd10yrPct')}%" if rp.get("ukpdsChd10yrPct") is not None else ""
        A = (f"ASCVD 10년 {rp.get('ascvd10yrPct')}%({rp.get('ascvdCategory')}){ukpds} · "
             f"종합지수 {rp.get('riskIndex')}({rp.get('riskLevel')}); 주요인 "
             + ", ".join(c[0] for c in (rp.get("contributors") or [])[:3]))
        recs = []
        if (inp.get("hba1c") or 0) >= 7:
            recs.append("혈당 관리 강화(목표 HbA1c<7)")
        if rp.get("egfr") and rp["egfr"] < 60:
            recs.append("신기능 모니터(eGFR<60)")
        if (inp.get("ldl") or 0) >= 130:
            recs.append("지질 관리(statin 고려)")
        if rp.get("riskLevel") == "high":
            recs.append("면밀 관찰")
        R = "; ".join(recs) or "현 관리 유지"
    out = {"sbar": {"S": S, "B": B, "A": A, "R": R},
           "disclaimer": "참고용 자동 요약 · 임상 판단 대체 아님"}
    if evidence:
        # 비PHI 위험지표 키워드만 — 환자 식별자/원시 검사값 미전송
        from ..evidence import cite
        kws = []
        if (inp.get("hba1c") or 0) >= 6.5:
            kws.append("제2형 당뇨병 관리")
        if rp.get("ascvdCategory") in ("intermediate", "high") or rp.get("riskLevel") == "high":
            kws.append("심혈관 위험 관리(ASCVD)")
        if rp.get("egfr") and rp["egfr"] < 60:
            kws.append("만성콩팥병(CKD)")
        if (inp.get("ldl") or 0) >= 130:
            kws.append("이상지질혈증 statin 치료")
        ev = cite(kws or ["당뇨병 관리"])
        if ev:
            out["evidence"] = ev
    return {"data": out, "meta": {"source": "deterministic SBAR (twin+FHIR)", "stored": False,
                                  "evidence": evidence}}


@router.get("/worklist")
def worklist(db: Session = Depends(get_db), clinician: str | None = None, with_clinician: bool = False,
             x_twin_user: str | None = Header(default=None),
             x_twin_role: str | None = Header(default=None)) -> dict:
    """E3 워크리스트: 환자 트윈을 (활성 고위험 알림 × 위험) 정렬. 담당의(cared-by) 옵션 enrich.

    보안(H2): clinician 필터는 호출자 본인(uid) 또는 관리자만 임의 지정 가능 — 타 의료진
    코호트 무단 열람(IDOR) 차단."""
    if clinician and (x_twin_role or "").lower() != "admin" and clinician != (x_twin_user or ""):
        raise HTTPException(status_code=403,
                            detail={"error": {"code": "FORBIDDEN", "message": "타 의료진 워크리스트는 관리자만"}})
    from ..alerts import active_alerts
    from ..config import settings
    from ..risk.trajectory import patient_trajectories
    pts = db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()
    by_target: dict = {}
    for a in active_alerts(db):
        by_target.setdefault(a["target"], []).append(a)
    trajs = patient_trajectories(db, [t.twin_id for t in pts])  # X2: 악화 기울기 가중
    items = []
    for t in pts:
        s = t.current_state or {}
        ak = by_target.get(t.twin_id, [])
        traj = trajs.get(t.twin_id)
        items.append({"twinId": t.twin_id, "patientRef": s.get("patientRef"), "bedRef": s.get("bedRef"),
                      "riskScore": s.get("riskScore"), "riskLevel": s.get("riskLevel"),
                      "readmissionRisk": s.get("readmissionRisk"), "complicationRisk": s.get("complicationRisk"),
                      "alerts": len(ak), "alertHigh": sum(1 for x in ak if x["severity"] == "high"),
                      "slopePerDay": traj["slopePerDay"] if traj else None,
                      "deteriorating": traj["deteriorating"] if traj else False,
                      "caredBy": None})
    enrich_errors = 0
    if with_clinician:  # 담당의(HIS Encounter.participant) enrich — 소규모 코호트 한정
        his = HISClient()
        for it in items[:30]:
            pid = (it["patientRef"] or "").replace("Patient/", "")
            try:
                enc = his.bundle_resources(his.fhir_search("Encounter", subject=f"Patient/{pid}", _count=1))
                parts = (enc[0].get("participant") if enc else []) or []
                ref = next((p.get("individual", {}).get("reference") for p in parts if p.get("individual")), None)
                it["caredBy"] = ref
            except Exception:  # noqa: BLE001
                it["caredByError"] = True  # M6: enrich 실패 명시(무성 누락 방지)
                enrich_errors += 1
    if clinician:
        # M6: enrich 실패 환자는 필터에서 제외하지 않음(HIS 일시장애로 본인 환자 사라짐 차단) — 불확실로 보존
        def _cared_by_me(ref: str | None) -> bool:
            # 정확 매칭(부분문자열 오매칭 방지): "Practitioner/{uid}" 또는 정확 일치만.
            return bool(ref) and (ref == clinician or ref.endswith("/" + clinician))
        items = [i for i in items
                 if _cared_by_me(i.get("caredBy")) or i.get("caredByError")]
    w = settings.traj_worklist_weight
    items.sort(key=lambda x: (-(x["alertHigh"] or 0),
                              -((x["riskScore"] or 0) + w * max(x["slopePerDay"] or 0, 0))))
    return {"data": items, "meta": {"count": len(items), "caredByErrors": enrich_errors,
                                    "note": "활성 고위험 알림×(위험+악화기울기 가중) 정렬 · 담당의는 with_clinician=true"
                                            + (" · ⚠️담당의 조회 일부 실패(불확실 환자 보존)" if enrich_errors else "")}}


@router.get("/{patient_id}/trend")
def patient_trend(patient_id: str, db: Session = Depends(get_db), limit: int = 60) -> dict:
    """E0+X2: 트윈 파생위험 종단 추세 + 악화 궤적(기울기). 비PHI 파생만."""
    from ..risk.trajectory import NOT_APPLICABLE, compute_trajectory
    tid = f"patient-{patient_id}"
    rows = db.execute(select(TwinState).where(TwinState.twin_id == tid)
                      .order_by(TwinState.ts.desc()).limit(limit)).scalars().all()
    keys = ("riskScore", "riskLevel", "readmissionRisk", "complicationRisk", "lengthOfStayDays")
    pts = [{"ts": r.ts.isoformat(), **{k: (r.state or {}).get(k) for k in keys}} for r in reversed(rows)]
    # 궤적 적합은 설정 윈도(traj_window_hours) 내 포인트만 — windowHours 표기와 실제 적합 구간 일치
    # (수 주치 이력 전체 회귀로 급성 악화가 희석되는 것 방지). 표시용 pts는 전체 유지.
    from datetime import timedelta

    from ..config import settings
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.traj_window_hours)
    traj = compute_trajectory(
        [(ts, (r.state or {}).get("riskScore"))
         for r, ts in ((r, r.ts if r.ts.tzinfo else r.ts.replace(tzinfo=timezone.utc))
                       for r in reversed(rows)) if ts >= cutoff])
    meta = {"count": len(pts), "note": "트윈 파생위험 종단(인제스트 시점별 누적·비PHI)"}
    if traj is None:
        meta["trajectoryReason"] = NOT_APPLICABLE  # 적응 미적용(소아 등 riskScore null) 또는 포인트 부족
    return {"data": {"twinId": tid, "points": pts, "trajectory": traj}, "meta": meta}


@router.get("/{patient_id}/drug-check")
def drug_check(patient_id: str, dur: bool = Query(default=True), adr: bool = Query(default=False)) -> dict:
    """E4: 환자 약물(≥2) → AI 상호작용 + **DUR 정본 점검**(식약처, 병용/연령/노인/중복 등 7유형) + ADR(옵트인).
    온디맨드·미저장·감사. 각 호출 best-effort(일부 실패해도 가용 결과 반환)."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=drug-check", patient_id)
    his = HISClient()
    try:
        meds = his.bundle_resources(his.fhir_search("MedicationRequest", subject=f"Patient/{patient_id}", _count=40))
    except Exception as e:  # noqa: BLE001
        import httpx as _hx
        if isinstance(e, _hx.HTTPStatusError) and e.response is not None and 400 <= e.response.status_code < 500:
            # 권한/허용목록 게이트(4xx) — "일시 오류·재시도" 오표시 대신 게이트 사실을 명시(200)
            return {"data": {"medications": [], "result": None,
                             "note": "HIS 약물 목록 접근 불가(FHIR 허용목록 게이트) — HIS 확장 대기 · 일시 오류 아님"},
                    "meta": {"stored": False}}
        raise ext_error("HIS_FHIR_ERROR", e)
    names: list[str] = []
    for m in meds:
        mc = m.get("medicationCodeableConcept", {}) or {}
        nm = mc.get("text") or ((mc.get("coding") or [{}])[0].get("display"))
        if nm and nm not in names:
            names.append(nm)
    if len(names) < 2:
        return {"data": {"medications": names, "result": None, "note": "약물 2개 미만 — 상호작용 검사 생략"},
                "meta": {"stored": False}}

    out: dict = {"medications": names}
    errs: dict = {}
    ai = AIClient()
    # 1) AI 상호작용(기존)
    try:
        res = ai.drug_interactions(names[:15])
        ints = res.get("interactions") if isinstance(res.get("interactions"), list) else []
        out.update({"interactions": ints, "hasMajor": bool(res.get("has_major")),
                    "interactionCount": res.get("interaction_count", len(ints)),
                    "disclaimer": res.get("disclaimer", "AI 참고용 · 처방 판단 대체 아님")})
    except Exception as e:  # noqa: BLE001
        errs["interactions"] = str(e)[:120]
    # 2) DUR 정본(식약처 미러, 구조화) — 연령금기/노인주의 위해 환자 나이 도출(비식별)
    if dur:
        age = None
        try:
            age = _age(his.fhir_read("Patient", patient_id))
        except Exception:  # noqa: BLE001
            pass
        try:
            d = ai.dur_check(names[:20], age=age)
            out["dur"] = {k: d.get(k) for k in (
                "contraindications", "elderly_warnings", "age_warnings", "duplicate_therapy",
                "has_contraindication", "has_warning", "dur_types_checked", "disclaimer")}
        except Exception as e:  # noqa: BLE001
            errs["dur"] = str(e)[:120]
    # 3) ADR 위험(옵트인·LLM 자문, 비식별)
    if adr:
        try:
            a = ai.predict_adverse_drug(names[:15], patient_info={"age": _age(his.fhir_read("Patient", patient_id))})
            out["adr"] = {"summary": (a.get("prediction") or {}).get("response"), "model": a.get("model")}
        except Exception as e:  # noqa: BLE001
            errs["adr"] = str(e)[:120]
    if errs:
        out["errors"] = errs
    return {"data": out, "meta": {"source": "AI drug-interactions + 식약처 DUR 정본 (on-demand)",
                                  "stored": False, "count": len(names)}}


# 알림 type → 장기 매핑 (F3: 장기 특정 가능한 것만, 전신 위험은 torso)
_ALERT_ORGAN = {"icu_news2": "heart", "patient_high_risk": "torso",
                "patient_risk_deteriorating": "torso"}
# CKD 등급 → 위험
_CKD_RISK = {"G1": "low", "G2": "low", "G3a": "medium", "G3b": "medium", "G4": "high", "G5": "high"}


@router.get("/{patient_id}/avatar")
def patient_avatar(patient_id: str, db: Session = Depends(get_db),
                   vitals: bool = Query(default=False), physio: bool = Query(default=False),
                   x_twin_user: str | None = Header(default=None)) -> dict:
    """B+A단계 다장기 아바타 — base=overview 위험만(추가 PHI 0).
    ?vitals=true 활력 enrich(동의게이트). ?physio=true AI 다계통 생리 series(werub-physio-v1, 0D 폴백).
    온디맨드·미저장·감사. 비PHI(name/mrn AI 미전송)."""
    from ..config import settings
    if not settings.avatar_enabled:
        raise HTTPException(status_code=404, detail={"error": {"code": "DISABLED", "message": "아바타 비활성"}})
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=avatar", patient_id)
    o = patient_overview(patient_id, db)["data"]
    rp = o.get("riskProjection") or {}
    pediatric = rp.get("pediatric")

    # 장기 상태 (base — overview riskProjection만)
    heart = {"risk": None if pediatric else rp.get("ascvdCategory"),
             "ascvd10yrPct": rp.get("ascvd10yrPct"), "ascvdCategory": rp.get("ascvdCategory"),
             "beatBpm": 70, "alert": False}
    egfr = rp.get("egfr")
    ckd = rp.get("ckdStage")
    kidney = {"risk": (_CKD_RISK.get(ckd) if ckd else None),
              "egfr": egfr, "ckdStage": ckd, "alert": False}
    lungs = {"risk": None, "spo2": None, "rr": None, "alert": False}  # base 중립

    # 활력 enrich (옵트인·동의 게이트)
    vitals_enriched, vitals_reason = False, None
    if vitals:
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=avatar-vitals", patient_id)
        try:
            v = HISClient().twin_vitals(patient_id)  # {status: ok|consent_required, data?}
            if (v or {}).get("status") == "consent_required":
                vitals_reason = "consent_required"
            else:
                vs = ((v or {}).get("data") or {}).get("vitalSigns") or []
                latest = vs[-1] if isinstance(vs, list) and vs else {}
                hr = latest.get("heartRate") or latest.get("hr")
                if hr:
                    heart["beatBpm"] = int(hr)
                lungs["rr"] = latest.get("respiratoryRate") or latest.get("rr")
                lungs["spo2"] = latest.get("spo2") or latest.get("oxygenSaturation")
                if lungs["spo2"] is not None:
                    lungs["risk"] = "high" if lungs["spo2"] < 90 else "medium" if lungs["spo2"] < 94 else "low"
                vitals_enriched = bool(hr or lungs["spo2"] or lungs["rr"])
                if not vitals_enriched:
                    vitals_reason = "활력 미보유"
        except Exception as e:  # noqa: BLE001
            vitals_reason = "consent_required" if "consent" in str(e).lower() else "활력 조회 실패"

    # A단계: AI 다계통 생리 series (옵트인) — werub-physio-v1. 비식별 컨텍스트만 전송, 0D 폴백.
    physio_series, physio_meta = None, None
    if physio:
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=avatar-physio", patient_id)
        try:
            his = HISClient()
            ref = f"Patient/{patient_id}"
            patient = his.fhir_read("Patient", patient_id)
            conds = [t for t in (_code_text(c) for c in
                     his.bundle_resources(his.fhir_search("Condition", subject=ref, _count=10))) if t][:8]
            meds_b = his.bundle_resources(his.fhir_search("MedicationRequest", subject=ref, _count=20))
            meds = []
            for m in meds_b:
                mc = m.get("medicationCodeableConcept", {}) or {}
                nm = mc.get("text") or ((mc.get("coding") or [{}])[0].get("display"))
                if nm and nm not in meds:
                    meds.append(nm)  # 원문 그대로 — AI가 한글/브랜드/용량표기 정규화 소유(2026-06-11)
            # 커플링 토큰 보강(AI는 영문 토큰에 커플링 발화 — FHIR 표시명 대신 구조화 위험에서 도출)
            tokens = set(conds)
            if egfr is not None and egfr < 60:
                tokens.add("ckd")
            if rp.get("ukpdsChd10yrPct") is not None or (rp.get("inputs") or {}).get("hba1c"):
                tokens.add("type2_diabetes")
            # 비식별 입력만 (name/mrn 미포함 — AI가 400 강제)
            payload = {"age": _age(patient), "sex": patient.get("gender"),
                       "conditions": sorted(tokens), "meds": meds[:10], "egfr": egfr,
                       "vitals": {"hr": heart["beatBpm"], "sbp": (rp.get("inputs") or {}).get("sbp"),
                                  "rr": lungs["rr"], "spo2": lungs["spo2"]},
                       "horizon_sec": 60, "tick_ms": 200}
            res = AIClient().physiology(payload)
            physio_series = res.get("series")
            physio_meta = {"model": res.get("model"), "coupling": res.get("coupling"),
                           "drugResponse": res.get("drug_response"), "disclaimer": res.get("disclaimer")}
            # series로 아바타 구동 격상 (0D 정적 → AI 동역학)
            s = physio_series or {}
            if s.get("hr"):
                heart["beatBpm"] = int(s["hr"][0])
            if s.get("rr") and lungs["rr"] is None:
                lungs["rr"] = s["rr"][0]
        except Exception as e:  # noqa: BLE001
            physio_meta = {"fallback": "0D", "reason": str(e)[:80]}  # AI 미가용 → 0D/정적 유지(무영향)

    # 오버레이 (F4: message·target 드롭, type·severity·organ만)
    alerts = []
    for a in (o.get("alerts") or []):
        organ = _ALERT_ORGAN.get(a.get("type"))
        if organ:
            alerts.append({"organ": organ, "severity": a.get("severity"), "type": a.get("type")})
            if organ in ("heart", "kidney", "lungs"):
                {"heart": heart, "kidney": kidney, "lungs": lungs}[organ]["alert"] = True

    return {"data": {
        "patientRef": o.get("anchor"),
        "organs": {"heart": heart, "lungs": lungs, "kidney": kidney},
        "overlays": {"alerts": alerts, "imagingCount": (o.get("imaging") or {}).get("count", 0)},
        "physio": ({"series": physio_series, **(physio_meta or {})} if physio else None),
    }, "meta": {"source": "Patient-360 overview 파생", "vitalsEnriched": vitals_enriched,
                "vitalsReason": vitals_reason, "physioModel": (physio_meta or {}).get("model"),
                "stored": False, "disclaimer": "0D/AI 파생 시각화 · 임상 판단 대체 아님"}}


def _physio_payload(patient_id: str, db: Session) -> dict:
    """아바타 생리 시뮬용 **비식별** 페이로드(age·sex·conditions·meds·egfr·vitals).
    ★ name/mrn 절대 미포함(AIClient.physiology가 400 강제) — age/sex/conditions/meds만 구성.
    커플링 토큰은 구조화 위험(egfr<60→ckd·당뇨)에서 도출(FHIR 표시명 매칭 회피, A단계와 동일)."""
    o = patient_overview(patient_id, db)["data"]
    rp = o.get("riskProjection") or {}
    egfr = rp.get("egfr")
    his = HISClient()
    ref = f"Patient/{patient_id}"
    patient = his.fhir_read("Patient", patient_id)
    conds = [t for t in (_code_text(c) for c in
             his.bundle_resources(his.fhir_search("Condition", subject=ref, _count=10))) if t][:8]
    meds: list[str] = []
    try:  # 약물은 best-effort — 허용목록 게이트 시 아바타 생리 페이로드가 죽지 않게
        for m in his.bundle_resources(his.fhir_search("MedicationRequest", subject=ref, _count=20)):
            mc = m.get("medicationCodeableConcept", {}) or {}
            nm = mc.get("text") or ((mc.get("coding") or [{}])[0].get("display"))
            if nm and nm not in meds:
                meds.append(nm)  # 원문 그대로 — AI가 정규화 소유
    except Exception:  # noqa: BLE001
        pass
    tokens = set(conds)
    if egfr is not None and egfr < 60:
        tokens.add("ckd")
    if rp.get("ukpdsChd10yrPct") is not None or (rp.get("inputs") or {}).get("hba1c"):
        tokens.add("type2_diabetes")
    return {"age": _age(patient), "sex": patient.get("gender"), "conditions": sorted(tokens),
            "meds": meds[:10], "egfr": egfr,
            "vitals": {"sbp": (rp.get("inputs") or {}).get("sbp")},
            "horizon_sec": 60, "tick_ms": 200}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


_avatar_stream_clients = 0
_avatar_stream_lock = threading.Lock()


@router.get("/{patient_id}/avatar/stream")
def patient_avatar_stream(patient_id: str, db: Session = Depends(get_db),
                          x_twin_user: str | None = Header(default=None)):
    """A단계 라이브 — werub-physio-v1 NDJSON을 SSE로 중계(아바타 실시간 심박/호흡 틱).
    온디맨드·미저장·감사·비식별(name/mrn 미전송). AI 미가용 시 error 이벤트(클라 절차적 폴백).
    이벤트: meta → frame(틱별 values) → done → end. 동시 상한·인증(라우터 의존)."""
    from fastapi.responses import StreamingResponse

    from ..config import settings
    global _avatar_stream_clients
    if not settings.avatar_enabled:
        raise HTTPException(status_code=404, detail={"error": {"code": "DISABLED", "message": "아바타 비활성"}})
    # H1: 체크+증가를 락으로 원자화(레이스 차단). 감소는 gen finally — 증가·감소가 1:1 쌍.
    with _avatar_stream_lock:
        if _avatar_stream_clients >= settings.stream_max_clients:
            raise HTTPException(status_code=503, detail={"error": {"code": "STREAM_BUSY",
                                "message": f"동시 스트림 상한({settings.stream_max_clients}) 초과"}})
        _avatar_stream_clients += 1
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=avatar-stream", patient_id)

    def gen():
        global _avatar_stream_clients
        try:
            # 비식별 페이로드 빌드는 입장 이후(스트림 수명 내) — 레이스/누수 창 제거(블로킹 HIS 호출)
            try:
                payload = _physio_payload(patient_id, db)
            except Exception as e:  # noqa: BLE001
                yield _sse("error", {"reason": "context_unavailable", "detail": str(e)[:80]})
                yield _sse("end", {})
                return
            try:
                for obj in AIClient().physiology_stream(payload):
                    typ = obj.get("type")
                    if typ == "frame":
                        yield _sse("frame", obj)
                    elif typ == "done":
                        yield _sse("done", obj)
                    else:
                        yield _sse("meta", obj)  # 첫 메타 라인(model·coupling·drug_response)
                yield _sse("end", {})
            except Exception as e:  # noqa: BLE001
                # AI 스트림 실패 → 클라가 절차적 애니메이션 폴백(무영향)
                yield _sse("error", {"reason": str(e)[:80]})
                yield _sse("end", {})
        finally:
            with _avatar_stream_lock:
                _avatar_stream_clients -= 1

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{patient_id}/overview")
def patient_overview(patient_id: str, db: Session = Depends(get_db)) -> dict:
    """P5-0 Patient-360: 환자 앵커 기준 전 차원 집계(병상·환자트윈·임상·위험·영상). 온디맨드·감사."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=overview", patient_id)
    ref = f"Patient/{patient_id}"
    his = HISClient()
    try:
        patient = his.fhir_read("Patient", patient_id)
        obs = his.bundle_resources(his.fhir_search("Observation", subject=ref, _count=100))
        cond = his.bundle_total(his.fhir_search("Condition", subject=ref, _count=1))
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_FHIR_ERROR", e)
    # 요약 카운트(약물·알레르기)는 best-effort — 허용목록 게이트가 차트 셸 핫패스(overview)를
    # 전면 502로 만들지 않게 부분 열화(None=집계 불가·0과 구분).
    meds = allg = None
    try:
        meds = his.bundle_total(his.fhir_search("MedicationRequest", subject=ref, _count=1))
    except Exception:  # noqa: BLE001
        pass
    try:
        allg = his.bundle_total(his.fhir_search("AllergyIntolerance", patient=ref, _count=1))
    except Exception:  # noqa: BLE001
        pass
    mrn = _mrn(patient)
    # 트윈 차원: 환자 트윈(앵커=patientRef)이 bedRef 보유 → 병상은 bedRef로 역참조
    # 환자 트윈은 결정적 PK(patient-{id}, ingest 규약) → O(1) PK 조회. 규칙 외 대비 폴백(전 트윈 스캔).
    ptw = db.get(Twin, f"patient-{patient_id}")
    if not ptw or (ptw.current_state or {}).get("patientRef") != ref:
        ptw = next((t for t in db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()
                    if (t.current_state or {}).get("patientRef") == ref), None)
    bed_ref = (ptw.current_state or {}).get("bedRef") if ptw else None
    bed = db.get(Twin, bed_ref) if bed_ref else None
    # 영상(MRN↔DICOM PatientID) — 현 PACS는 데모라 매칭 0 가능
    img_count, img_note = 0, "현 PACS=데모영상 → MRN 매칭 0 가능(실연동 시 활성)"
    try:
        if mrn:
            img_count = len(OrthancClient().search_studies(limit=50, PatientID=mrn))
    except Exception:  # noqa: BLE001
        img_note = "PACS 조회 실패"
    risk = clinical.project(**_factors(patient, obs))
    # 환자별 활성 알림 (이 환자 트윈 대상)
    ptw_id = ptw.twin_id if ptw else f"patient-{patient_id}"
    pat_alerts = [a for a in compute_alerts_cached(db)
                  if a.get("target") in (ptw_id, ref) or patient_id in str(a.get("target", ""))]
    return {"data": {
        "anchor": ref, "mrn": mrn,
        "demographics": {"name": _name(patient), "age": _age(patient), "sex": patient.get("gender")},
        "bed": ({"twinId": bed.twin_id, **(bed.current_state or {})} if bed else None),
        "patientTwin": (ptw.current_state if ptw else None),
        "clinical": {"conditions": cond, "medications": meds, "allergies": allg},
        "riskProjection": risk,
        "alerts": pat_alerts,
        "imaging": {"count": img_count, "matchedBy": "MRN=DICOM PatientID", "note": img_note},
    }, "meta": {"source": "Patient-360 (HIS+PACS+twin, on-demand)", "stored": False}}

