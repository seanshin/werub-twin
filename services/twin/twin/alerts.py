"""트윈 집계·알림 로직 (운영 성숙화). API(/metrics, /alerts)·worker 공용."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import AlertState, Twin

log = logging.getLogger("twin.alerts")


def alert_key(a: dict) -> str:
    return hashlib.sha1(f"{a.get('type')}:{a.get('target')}".encode()).hexdigest()[:16]


def reconcile_alerts(db: Session, alerts: list[dict] | None = None) -> list[dict]:
    """현재 알림 ↔ alert_states 동기화: 신규=active, 기존=last_seen 갱신, 사라짐=자동 resolved, 재발=재활성."""
    if alerts is None:
        alerts = compute_alerts(db)
    now = datetime.now(timezone.utc)
    seen = set()
    for a in alerts:
        k = alert_key(a)
        seen.add(k)
        st = db.get(AlertState, k)
        if st is None:
            a["isNew"] = True   # 신규 → 알림 발송 대상(중복 억제)
            db.add(AlertState(key=k, type=a.get("type"), severity=a.get("severity"),
                              target=str(a.get("target")), message=a.get("message"),
                              status="active", first_seen=now, last_seen=now))
        else:
            a["isNew"] = st.status == "resolved"   # 재발(자동해소 후 재활성)도 발송 대상
            st.last_seen, st.message, st.severity = now, a.get("message"), a.get("severity")
            if st.status == "resolved":
                st.status, st.resolved_at = "active", None
    for st in db.execute(select(AlertState).where(AlertState.status != "resolved")).scalars().all():
        if st.key not in seen:
            st.status, st.resolved_at = "resolved", now
    db.commit()
    return alerts


def compute_summary_cached(db: Session) -> dict:
    """읽기 전용 소비자(/metrics)용 단기 캐시 — 전 트윈 로드(facility·device·patient) 비쌈.
    스트림 _snapshot(실시간)·briefing(자체 캐시)은 미사용 — 각자 fresh/독립."""
    ttl = settings.summary_cache_ttl
    if ttl <= 0:
        return compute_summary(db)
    from .cache import cached
    return cached("summary:compute", ttl, lambda: compute_summary(db))


def compute_alerts_cached(db: Session) -> list[dict]:
    """B2: 읽기 전용 소비자(overview·metrics)용 단기 캐시 — 전역 알림 집계(twin 식별자만·비PHI 카운트성).
    reconcile_alerts(부수효과·resolve 판정)는 절대 미사용(항상 compute_alerts fresh)."""
    ttl = settings.alerts_cache_ttl
    if ttl <= 0:
        return compute_alerts(db)
    from .cache import cached
    return cached("alerts:compute", ttl, lambda: compute_alerts(db))


def active_alerts(db: Session) -> list[dict]:
    """미해소(active/acked) 알림 — 라이프사이클 상태 포함."""
    rows = db.execute(select(AlertState).where(AlertState.status != "resolved")
                      .order_by(AlertState.severity, AlertState.last_seen.desc())).scalars().all()
    return [{"key": r.key, "type": r.type, "severity": r.severity, "target": r.target,
             "message": r.message, "status": r.status, "ackedBy": r.acked_by,
             "ackedAt": r.acked_at.isoformat() if r.acked_at else None,
             "firstSeen": r.first_seen.isoformat() if r.first_seen else None} for r in rows]


def _states(db: Session, ttype: str) -> list[tuple[Twin, dict]]:
    rows = db.execute(select(Twin).where(Twin.twin_type == ttype)).scalars().all()
    return [(r, r.current_state or {}) for r in rows]


def compute_summary(db: Session) -> dict:
    beds = _states(db, "facility")
    devices = _states(db, "device")
    patients = _states(db, "patient")
    bed_total = len(beds)
    bed_occ = sum(1 for _, s in beds if str(s.get("status", "")).upper() == "OCCUPIED")
    risk = {"high": 0, "medium": 0, "low": 0}
    overdue = 0
    for _, s in devices:
        risk[s.get("riskLevel", "low")] = risk.get(s.get("riskLevel", "low"), 0) + 1
        if s.get("overdueInspection"):
            overdue += 1
    pat_high = sum(1 for _, s in patients if s.get("riskLevel") == "high")
    ops_t = db.get(Twin, "ops-summary")
    ops = (ops_t.current_state or {}) if ops_t else {}
    icu, er, orr = ops.get("icu", {}), ops.get("er", {}), ops.get("or", {})
    dr = db.get(Twin, "drift-status")
    drifted = ((dr.current_state or {}).get("drifted") or []) if dr else []
    return {
        "drift_features": len(drifted),
        "beds_total": bed_total, "beds_occupied": bed_occ,
        "occupancy": round(bed_occ / bed_total, 4) if bed_total else 0.0,
        "devices_total": len(devices), "device_risk": risk, "devices_overdue": overdue,
        "patients_total": len(patients), "patients_high": pat_high,
        "icu_total": icu.get("total") or 0, "icu_occupied": icu.get("occupied") or 0,
        "er_current": er.get("current") or 0, "er_avg_wait": er.get("avgWait") or 0,
        "or_rooms": orr.get("rooms") or 0, "or_active": orr.get("active") or 0,
        "news2_high": len(ops.get("news2_high", [])),
    }


def compute_alerts(db: Session, occupancy_threshold: float = 0.9) -> list[dict]:
    """현재 트윈 상태에서 활성 알림 산출 (비PHI 식별자/집계만)."""
    alerts: list[dict] = []
    beds = _states(db, "facility")
    devices = _states(db, "device")
    patients = _states(db, "patient")

    for r, s in devices:
        if s.get("overdueInspection") or s.get("riskLevel") == "high":
            alerts.append({
                "severity": "high", "type": "device_risk", "target": r.twin_id,
                "message": f"기기 점검/위험: {s.get('name') or r.twin_id} (risk {s.get('riskScore')}"
                           f"{', 점검초과' if s.get('overdueInspection') else ''})",
            })
    for r, s in patients:
        if s.get("riskLevel") == "high":
            alerts.append({
                "severity": "high", "type": "patient_high_risk", "target": r.twin_id,
                "message": f"고위험 환자: {s.get('patientRef')} "
                           f"(재입원 {s.get('readmissionRisk')}/합병증 {s.get('complicationRisk')})",
            })
    bt = len(beds)
    bo = sum(1 for _, s in beds if str(s.get("status", "")).upper() == "OCCUPIED")
    if bt and bo / bt >= occupancy_threshold:
        alerts.append({
            "severity": "medium", "type": "bed_capacity", "target": "facility",
            "message": f"병상 가용 부족: 점유 {bo}/{bt}",
        })

    # ICU NEWS2 고위험 / ER 최우선 (ops-summary 트윈, 비PHI)
    ops = db.get(Twin, "ops-summary")
    s = (ops.current_state or {}) if ops else {}
    for nw in s.get("news2_high", []):
        alerts.append({
            "severity": "high", "type": "icu_news2", "target": str(nw.get("admissionId") or nw.get("bed")),
            "message": f"ICU NEWS2 고위험: 병상 {nw.get('bed')} (점수 {nw.get('score')})",
        })
    l1 = (s.get("er", {}).get("byLevel") or {}).get("LEVEL_1", 0)
    if l1:
        alerts.append({"severity": "high", "type": "er_critical", "target": "emergency",
                       "message": f"ER 최우선(LEVEL_1) 환자 {l1}명"})

    # X1 병상 포화 예측 (워커가 캐시한 24h 예측의 saturationEta) — 비PHI 집계
    try:
        from .forecast import cached_forecast
        fc = cached_forecast("bed_occupancy")
        eta = (fc or {}).get("saturationEta")
        if eta:
            eta_dt = datetime.fromisoformat(eta)
            now = datetime.now(timezone.utc)
            if eta_dt <= now + timedelta(hours=settings.forecast_saturation_alert_h):
                cur = (s.get("beds") or {}).get("occupancyRate")  # s = ops-summary state (위에서 로드)
                peak = max((p["value"] for p in fc.get("points", [])), default=None)
                alerts.append({
                    "severity": "medium", "type": "forecast_bed_saturation", "target": "beds",
                    "message": f"병상 포화 예상 {eta} (현재 {cur}→예측 피크 {peak})",
                })
    except Exception:  # noqa: BLE001
        log.debug("forecast_bed_saturation 산출 스킵", exc_info=True)  # 캐시 미존재/파싱 — 알림 산출 비차단

    # X9 감사 이상탐지 (audit_logs 윈도 분석) — actor·패턴·카운트만(비PHI), 관리자 채널 전용(F3)
    try:
        from .audit_anomaly import detect
        for an in detect(db):
            # 의료진 uid는 알림 DB/스트림/응답에 평문 영속 금지 → 해시 마스킹.
            # 원본 actor는 관리자 전용 /audit/anomalies 에서만 조회(상관 가능).
            actor_h = hashlib.sha1(str(an["actor"]).encode()).hexdigest()[:10]
            alerts.append({
                "severity": "high", "type": "audit_anomaly",
                "target": f"actor#{actor_h}:{an['pattern']}",
                "message": f"감사 이상: actor#{actor_h} {an['pattern']} "
                           f"{an['count']}건/{an['window']} (원본 actor=/audit/anomalies 관리자조회)",
            })
    except Exception:  # noqa: BLE001
        log.debug("audit_anomaly 산출 스킵", exc_info=True)

    # X2 환자 위험 악화 궤적 (twin_states 파생 riskScore 기울기) — target=twin_id(비PHI 표면 식별자)
    try:
        from .risk.trajectory import patient_trajectories
        trajs = patient_trajectories(db, [r.twin_id for r, _ in patients])
        state_by_id = {r.twin_id: s2 for r, s2 in patients}
        for tid, traj in trajs.items():
            if traj.get("deteriorating"):
                ref = (state_by_id.get(tid) or {}).get("patientRef")
                alerts.append({
                    "severity": traj.get("severity") or "medium",
                    "type": "patient_risk_deteriorating", "target": tid,
                    "message": f"위험 악화 추세: {ref} (기울기 {traj['slopePerDay']}/일, "
                               f"현재 {traj['current']})",
                })
    except Exception:  # noqa: BLE001
        log.debug("patient_risk_deteriorating 산출 스킵", exc_info=True)

    # 위험분포 드리프트 (A7: drift-status 영속분 → 통합 알림 파이프라인). 일1회 워커가 갱신.
    # 신선도 가드(48h): 워커 중단 시 stale verdict가 영구 잔존하지 않도록.
    dr = db.get(Twin, "drift-status")
    drs = (dr.current_state or {}) if dr else {}
    drifted = drs.get("drifted") or []
    if drifted:
        try:
            fresh = (datetime.now(timezone.utc) - datetime.fromisoformat(drs["ts"])) < timedelta(hours=48)
        except Exception:  # noqa: BLE001
            fresh = False
        if fresh:
            alerts.append({
                "severity": "medium", "type": "model_drift", "target": "risk-models",
                "message": f"위험분포 유의 드리프트: {', '.join(drifted)} (재보정 검토)",
            })

    # LLM 모델 교체 감지(요청 ③) — 고정 digest ↔ 라이브 라우팅 불일치.
    # 교체는 [표8-1] '중요한 변경' 판단 대상이라 **인지·기록 자체가 규제 요건**(가이드라인 p.27).
    lm = db.get(Twin, "llm-model-status")
    lms = (lm.current_state or {}) if lm else {}
    if lms.get("status") == "drift":
        try:
            fresh = (datetime.now(timezone.utc) - datetime.fromisoformat(lms["ts"])) < timedelta(hours=48)
        except Exception:  # noqa: BLE001
            fresh = False
        if fresh:
            alerts.append({
                "severity": "medium", "type": "llm_model_drift", "target": "llm-model",
                "message": (f"LLM 모델 교체 감지: {lms.get('model')} "
                            f"digest {lms.get('expected')}→{lms.get('live')} "
                            f"(엔진 {lms.get('engine')}) — 변경 등급 판단 필요"),
            })

    return alerts
