"""장기/생체 트윈 — 환자 데이터 연동 (Phase 4 PoC).

ICU 환자의 실측 활력징후(NEWS2: HR·수축기혈압)로 심혈관 모델 캘리브레이션.
★ 온디맨드(HIS 실시간) · 트윈 미저장 · 접근 감사 — 하이브리드 PHI.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from ..clients.his import HISClient
from ..sim.cardiac_lr1 import ep_stability
from ..sim.organ import calibrate_cardiovascular

router = APIRouter(prefix="/api/v1/organ", tags=["organ"])
audit = logging.getLogger("twin.audit")


@router.get("/ecg")
def ecg(hr: int = 75, duration: float = 5.0) -> dict:
    """생리학적 ECG 신호(NeuroKit2). 생체 아바타·파형용. (비PHI 합성 신호)"""
    import neurokit2 as nk
    import numpy as np
    hr = max(30, min(200, int(hr)))
    duration = max(2.0, min(10.0, float(duration)))
    try:
        sig = np.asarray(nk.ecg_simulate(duration=duration, heart_rate=hr, sampling_rate=200, method="ecgsyn"))
    except Exception:  # noqa: BLE001
        sig = np.asarray(nk.ecg_simulate(duration=duration, heart_rate=hr, sampling_rate=200, method="simple"))
    step = max(1, len(sig) // 600)
    return {"data": {"hr": hr, "duration": duration,
                     "ecg": [round(float(x), 3) for x in sig[::step]]},
            "meta": {"source": "NeuroKit2 ecg_simulate", "samples": len(sig[::step])}}


@router.get("/icu")
def icu_organ_twins() -> dict:
    """ICU 환자별 심혈관 트윈(실측 HR·혈압 캘리브레이션). 온디맨드·감사·미저장."""
    audit.info("PHI_ACCESS resource=ICU/NEWS2 endpoint=organ")
    his = HISClient()
    try:
        news = his.icu_news2()
    except Exception as e:  # noqa: BLE001
        logging.getLogger("twin").warning("organ icu degrade: %s", str(e)[:200])
        return {"data": [], "meta": {"error": "HIS 일시 불가", "degraded": True}}
    out = []
    for a in (news if isinstance(news, list) else []):
        if not isinstance(a, dict):
            continue
        p = a.get("parameters") or {}
        hr, sbp = p.get("heartRate"), p.get("systolicBp")
        if not (hr and sbp):
            continue
        ep = ep_stability(float(hr), dt=0.06, beats=4)   # 코호트 경량 파라미터(밴드 일치·~150ms)
        out.append({
            "bed": a.get("bedNumber"), "admissionId": a.get("admissionId"),
            "news2Score": a.get("news2Score"), "riskLevel": a.get("riskLevel"),
            "measured": {"hr": hr, "systolicBp": sbp, "spo2": p.get("spo2"), "temperature": p.get("temperature")},
            "twin": calibrate_cardiovascular(float(hr), float(sbp)),
            "cardiac_ap": {"stim_period": round(60.0 / max(float(hr), 1.0), 4),
                           "capture_ratio": ep["capture_ratio"], "apd90_ms": ep["apd90_ms"],
                           "band": ep["band"]},
        })
    return {"data": out, "meta": {"source": "HIS ICU NEWS2 (on-demand)", "stored": False}}


@router.get("/ward/{patient_id}")
def ward_vitals_twin(patient_id: str) -> dict:
    """일반병동 환자 생체 트윈(A3) — HIS 동의 게이트 vitals(HR/혈압)로 심혈관 캘리브.
    온디맨드·트윈 미저장·접근 감사(하이브리드 PHI). 미동의 환자는 HIS가 차단(consent_required).
    HIS 스키마: data.vitalSigns[](최신순) + data.latestEws(NEWS2)."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=organ-ward", patient_id)
    his = HISClient()
    try:
        v = his.twin_vitals(patient_id)
    except Exception as e:  # noqa: BLE001
        logging.getLogger("twin").warning("organ ward vitals: %s", str(e)[:200])
        return {"data": {"status": "error"}, "meta": {"error": "HIS 일시 불가", "degraded": True}}
    if v.get("status") == "consent_required":
        return {"data": {"status": "consent_required"},
                "meta": {"note": "환자 트윈/AI 활용 동의 필요(HIS 게이트)", "stored": False}}
    vit = v.get("data") or {}
    signs = vit.get("vitalSigns") or []
    latest = signs[0] if isinstance(signs, list) and signs else {}
    ews = vit.get("latestEws") or {}
    hr, sbp = latest.get("heartRate"), latest.get("systolicBp")
    measured = {k: latest.get(k) for k in ("heartRate", "systolicBp", "diastolicBp", "spo2",
                                           "temperature", "respiratoryRate", "isAbnormal", "measuredAt")}
    # 활력 시계열(최근 12시점) — 플로우시트용. HIS는 최신순 → 그대로 전달(프론트가 정렬).
    _SK = ("heartRate", "systolicBp", "diastolicBp", "spo2", "temperature", "respiratoryRate", "measuredAt")
    series = [{k: s.get(k) for k in _SK} for s in signs[:12]]
    out: dict = {"status": "ok", "measured": measured, "vitalsCount": len(signs), "series": series,
                 "news2Score": ews.get("totalScore"), "riskLevel": ews.get("riskLevel")}
    # 트윈 자체 NEWS2(RCP 표준·결정적) — 이미 가져온 활력 재사용(추가 HIS 호출 0).
    # 서브스코어 투명성 + HIS latestEws 교차검증. 의식/산소 활력 부재 시 Alert/air 가정(플래그).
    from ..risk.news2 import news2_score
    tn = news2_score(respiratory_rate=latest.get("respiratoryRate"), spo2=latest.get("spo2"),
                     on_oxygen=bool(latest.get("onOxygen") or latest.get("oxygenSupplement")),
                     systolic_bp=sbp, pulse=hr, temperature=latest.get("temperature"),
                     consciousness=latest.get("consciousness") or "A")
    if not latest.get("consciousness"):
        tn.setdefault("assumed", []).append("consciousness=Alert")
    if tn.get("total") is not None and ews.get("totalScore") is not None:
        tn["hisAgreement"] = (tn["total"] == ews.get("totalScore"))  # HIS EWS 일치 여부
    out["twinNews2"] = tn
    if hr and sbp:
        out["twin"] = calibrate_cardiovascular(float(hr), float(sbp))
        ep = ep_stability(float(hr))   # 전기생리 안정성(부정맥 취약 창발 신호)
        out["cardiac_ap"] = {"stim_period": round(60.0 / max(float(hr), 1.0), 4),
                             "capture_ratio": ep["capture_ratio"], "apd90_ms": ep["apd90_ms"],
                             "diastolic_interval_ms": ep["diastolic_interval_ms"], "band": ep["band"],
                             "alternans": ep["alternans"], "note": ep["note"],
                             "disclaimer": ep["disclaimer"], "model_ref": ep["model_ref"]}
    else:
        out["note"] = "최근 vitals에 HR/수축기혈압 없음 — 캘리브 생략"
    return {"data": out, "meta": {"source": "HIS twin/vitals (on-demand)", "stored": False}}


@router.get("/stream")
async def vitals_stream(hr: int = Query(default=75, ge=20, le=220),
                        systolic: float = Query(default=120, ge=50, le=260),
                        ticks: int = Query(default=20, ge=1, le=120),
                        interval_ms: int = Query(default=500, ge=100, le=2000)) -> StreamingResponse:
    """실시간 생체 활력 SSE 스트림(E6) — 박동 위상·순간 혈압을 라이브 틱으로 전송.
    바운드 스트림(ticks회 후 종료) · 비PHI 파생 파형(저장 없음) · 아바타/ECG 라이브 갱신용."""
    cal = calibrate_cardiovascular(float(hr), float(systolic))
    sysv, diav = cal["systolic"], cal["diastolic"]
    period = 60.0 / max(hr, 1)

    async def gen():
        for i in range(ticks):
            t = i * (interval_ms / 1000.0)
            phase = (t % period) / period               # 박동 위상 0~1
            # 박동 위상 기반 순간 동맥압(이완기↔수축기 정현 근사)
            inst = diav + (sysv - diav) * max(0.0, math.sin(math.pi * min(phase / 0.4, 1.0)))
            evt = {"i": i, "phase": round(phase, 3), "hr": hr,
                   "instantaneous_bp": round(inst, 1), "systolic": sysv, "diastolic": diav,
                   "map": cal["map"]}
            yield f"data: {json.dumps(evt)}\n\n"
            await asyncio.sleep(interval_ms / 1000.0)
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
