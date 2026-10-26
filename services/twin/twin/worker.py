"""트윈 워커: 시뮬 잡 소비 + 주기적 HIS 인제스천.

- Redis 큐(BRPOP)에서 sim job 소비 → SimPy 실행 → 결과 DB 저장
- APScheduler로 INGEST_INTERVAL_SEC 마다 HIS 병상 동기화
단일 프로세스에서 스케줄러(백그라운드 스레드) + 큐 루프(블로킹).
"""
from __future__ import annotations

import logging
import signal
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from .alerts import reconcile_alerts
from .config import settings
from .db import SessionLocal, get_redis
from .ingest.equipment_ingest import ingest_equipment
from .ingest.his_ingest import ingest_beds
from .ingest.ops_ingest import ingest_ops
from .ingest.patient_ingest import ingest_patients
from .models import SimJob
from .sim.calibration import calibrate
from .sim.des import run_simulation

logging.basicConfig(level=settings.twin_log_level)
# worker는 main.py(FastAPI lifespan)를 임포트하지 않으므로 로그 스크러버를 **직접** 부착해야 한다.
# 미부착 시 인제스트/예측/드리프트 예외 문자열의 Patient/{id}·UUID가 worker 로그에 평문 잔존(INV-TEL-01).
from .log_scrub import install_log_scrubbers  # noqa: E402
install_log_scrubbers()
log = logging.getLogger("twin.worker")

_running = True


def _stop(*_: object) -> None:
    global _running
    _running = False


def _process_job(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(SimJob, job_id)
        if not job:
            log.warning("잡 없음: %s", job_id)
            return
        job.status = "running"
        job.progress = 10
        db.commit()
        try:
            req = dict(job.params or {})
            st = job.scenario_type
            if st == "or_optimize":
                # X6b: CP-SAT 배치 최적화 (DES 경로 우회, 워커 한정 import)
                from .sched.or_schedule import optimize_or_schedule
                result = optimize_or_schedule(req.get("cases") or [], req.get("rooms") or [])
                result["scenario_type"] = st
            elif st in ("or_capacity", "er_surge", "ward_transfer", "maint_schedule"):
                # X6(P2)·X8 maint_schedule(P3): 신규 시나리오
                from .sim.scenarios_p2 import run_p2_scenario
                result = run_p2_scenario(st, req)
            elif st == "pulse_forecast":
                # SOUP-18 Pulse 기전 악화예측 — vitals 궤적 + NEWS2 시계열(예측형 조기경보).
                # worker 한정 import(트윈 API 무의존). 전형환자·조언적.
                from .clients.pulse import PulseClient
                from .risk.news2 import news2_score
                sim = PulseClient().simulate(
                    state=req["state"], actions=req["actions"],
                    duration_s=req["duration_s"], sample_s=req["sample_s"])
                news2_traj = []
                for s in sim.get("trajectory", []):
                    n = news2_score(
                        respiratory_rate=s.get("RespirationRate"),
                        spo2=(s.get("OxygenSaturation") or 0) * 100,  # Pulse 분율 → %
                        on_oxygen=False,
                        systolic_bp=s.get("SystolicArterialPressure"),
                        pulse=s.get("HeartRate"),
                        temperature=37.0,  # Pulse vitals 미요청 → 정상 가정(NEWS2 temp subscore=0)
                        consciousness="A")
                    news2_traj.append({"t_s": s.get("t_s"), "news2": n.get("total"),
                                       "band": n.get("band"), "redFlag": n.get("redFlag")})
                result = {"engine": sim.get("engine"), "scenario": req.get("scenario"),
                          "state": req.get("state"), "trajectory": sim.get("trajectory"),
                          "news2Trajectory": news2_traj, "scenario_type": st,
                          "disclaimer": "전형환자 기전 What-if · 환자별 정밀 아님 · 조언적 · "
                                        "진단 아님 · NEWS2=RCP 2017(체온 정상 가정)"}
            else:
                explicit_baseline = req.pop("baseline", None)
                # HIS 실데이터로 baseline 캘리브레이션 (GAP G1) — 실패 시 기본값 폴백
                cal_params, cal_meta = calibrate(st)
                baseline = explicit_baseline if explicit_baseline is not None else dict(cal_params)
                scenario_params = {**cal_params, **req}
                result = run_simulation(st, scenario_params, baseline=baseline)
                result["calibration"] = cal_meta
            job.result = result
            job.status = "done"
            job.progress = 100
            log.info("시뮬 완료 %s (%s)", job_id, st)
        except Exception as e:  # noqa: BLE001
            job.status = "failed"
            job.error = str(e)
            log.exception("시뮬 실패 %s", job_id)
        finally:
            job.updated_at = datetime.now(timezone.utc)
            db.commit()


def _notify(alerts: list[dict]) -> None:
    """외부 webhook 전송 — 신규/재발 알림만(중복 억제) · Slack 호환(text) · 비PHI(식별자 제거, 유형·심각도 집계만)."""
    if not settings.twin_alert_webhook:
        return
    new = [a for a in alerts if a.get("isNew")]
    if not new:
        return
    from collections import Counter
    by_type = Counter(f"{a.get('severity')}:{a.get('type')}" for a in new)
    summary = " · ".join(f"{k} {v}건" for k, v in by_type.items())
    payload = {"text": f"🔔 [메디컬 트윈] 신규 알림 {len(new)}건 — {summary}",   # Slack 렌더링
               "source": "medical-twin", "count": len(new), "by_type": dict(by_type)}
    try:
        import httpx
        httpx.post(settings.twin_alert_webhook, json=payload, timeout=8)
    except Exception:  # noqa: BLE001
        log.warning("알림 webhook 전송 실패")


def _scheduled_ingest() -> None:
    try:
        beds = ingest_beds()
        devices = ingest_equipment()
        patients = ingest_patients()
        ops = ingest_ops()
        log.info("정기 인제스천: beds=%s devices=%s patients=%s ops=%s", beds, devices, patients, ops)
        from datetime import datetime, timezone
        from .ingest_status import set_status
        set_status({"ts": datetime.now(timezone.utc).isoformat(), "ok": True,
                    "beds": beds, "devices": devices, "patients": patients, "ops": ops})
        # 알림 평가 + 라이프사이클 동기화 (생성/갱신/자동해소)
        with SessionLocal() as db:
            alerts = reconcile_alerts(db)
        if alerts:
            log.warning("🔔 활성 알림 %d건: %s", len(alerts),
                        [f"{a['severity']}:{a['type']}" for a in alerts])
            # W.Channel 서명 발신(설정 시) — Apprise 규칙 경로와 독립. 신규 알림만·비PHI 집계.
            try:
                from . import wchannel
                new = [a for a in alerts if a.get("isNew")]
                if new:
                    wchannel.notify(new)
            except Exception:  # noqa: BLE001
                log.warning("W.Channel 알림 실패")
            # X4: 규칙 기반 라우팅(Apprise). 규칙 0개면 fallback=True → 기존 단일 webhook.
            try:
                from .alert_dispatch import dispatch
                with SessionLocal() as db:
                    stats = dispatch(db, alerts)
                if stats.get("fallback"):
                    _notify(alerts)
                elif stats.get("sent") or stats.get("escalated"):
                    log.info("알림 디스패치 %s", stats)
            except Exception:  # noqa: BLE001
                log.exception("알림 디스패치 실패 — webhook 폴백")
                _notify(alerts)
        _bump_events()  # X3: SSE 변경감지 버전키 (인제스트 완료 + 알림 동기화 후)
    except Exception:  # noqa: BLE001
        log.exception("인제스천 실패")
        from datetime import datetime, timezone
        from .ingest_status import set_status
        set_status({"ts": datetime.now(timezone.utc).isoformat(), "ok": False})


def _bump_events() -> None:
    """X3 SSE 변경 감지 — 버전키 증가 (구독자는 2s 폴링으로 비교)."""
    try:
        get_redis().incr("twin:events:ver")
    except Exception:  # noqa: BLE001
        log.warning("이벤트 버전키 갱신 실패")


def _scheduled_audit_anomaly() -> None:
    """X9: 감사 이상탐지 분석 (5분). reconcile_alerts가 audit_anomaly 포함하므로 별도 트리거 불요지만,
    인제스트 주기(60s)와 독립적으로 갱신 보장 — 여기선 reconcile 재실행으로 알림 동기화."""
    if not settings.audit_anomaly_enabled:
        return
    try:
        with SessionLocal() as db:
            alerts = reconcile_alerts(db)
        anomalies = [a for a in alerts if a.get("type") == "audit_anomaly" and a.get("isNew")]
        if anomalies:
            log.warning("🔍 감사 이상 %d건", len(anomalies))
            from .alert_dispatch import dispatch
            with SessionLocal() as db:
                dispatch(db, anomalies)
    except Exception:  # noqa: BLE001
        log.exception("감사 이상탐지 실패")


def _scheduled_drift() -> None:
    """거버넌스 §5: 위험분포 드리프트 모니터(일 1회). 유의 드리프트 시 알림."""
    if not settings.drift_enabled:
        return
    try:
        from datetime import datetime, timezone

        from .alerts import reconcile_alerts
        from .drift_monitor import compute_drift
        from .models import Twin
        with SessionLocal() as db:
            rep = compute_drift(db)
            drifted = rep.get("drifted") or []
            # 검증결과 영속(drift-status 단일행) → compute_alerts가 통합 파이프라인서 model_drift 발행.
            dr = db.get(Twin, "drift-status")
            state = {"drifted": drifted, "ts": datetime.now(timezone.utc).isoformat(),
                     "rows": rep.get("rows", 0), "status": rep.get("status")}
            if dr is None:
                db.add(Twin(twin_id="drift-status", twin_type="drift", model="drift.v1",
                            name="risk drift", current_state=state, data_sources=["drift_monitor"], relations=[]))
            else:
                dr.current_state = state
            db.commit()
            # 통합 reconcile→dispatch(인제스트 패턴): active_alerts·dedup·escalation 일관 결선
            alerts = reconcile_alerts(db)
            new = [a for a in alerts if a.get("isNew") and a.get("type") == "model_drift"]
            if new:
                log.warning("📊 위험분포 드리프트 %s", drifted)
                from .alert_dispatch import dispatch
                dispatch(db, new)
        if not drifted and rep.get("status") == "insufficient":
            log.info("드리프트: 데이터 축적 중(%d행)", rep.get("rows", 0))
    except Exception:  # noqa: BLE001
        log.exception("드리프트 모니터 실패")


def _scheduled_llm_model_drift() -> None:
    """LLM 모델 교체 감지(요청 ③) — AI 서버 라우팅 digest ↔ 트윈 고정값 대조.

    모델이 교체되면 [표8-1] '중요한 변경' 판단 대상이 되므로 **인지 자체가 규제 요건**이다
    (가이드라인 p.27: 외부 LLM은 갱신 시점이 불투명해 제조사가 변경을 인지하기 어렵다).
    위험분포 드리프트와 동일 패턴: 상태를 `llm-model-status` 행에 영속 → `compute_alerts`가
    통합 파이프라인에서 `llm_model_drift` 발행. PHI 무관·조회 전용."""
    try:
        from datetime import datetime, timezone

        from .alerts import reconcile_alerts
        from .clients.ai import AIClient
        from .models import Twin
        verdict = AIClient().check_chat_model_drift()
        with SessionLocal() as db:
            state = {**verdict, "ts": datetime.now(timezone.utc).isoformat()}
            row = db.get(Twin, "llm-model-status")
            if row is None:
                db.add(Twin(twin_id="llm-model-status", twin_type="drift", model="llm-model.v1",
                            name="LLM model pin", current_state=state,
                            data_sources=["ai:/api/models/routing"], relations=[]))
            else:
                row.current_state = state
            db.commit()
            alerts = reconcile_alerts(db)
            new = [a for a in alerts if a.get("isNew") and a.get("type") == "llm_model_drift"]
            if new:
                log.warning("🤖 LLM 모델 교체 감지: %s", verdict)
                from .alert_dispatch import dispatch
                dispatch(db, new)
        if verdict.get("status") == "unknown":
            log.info("LLM 모델 핀 확인 불가: %s", verdict.get("reason"))
    except Exception:  # noqa: BLE001
        log.exception("LLM 모델 드리프트 확인 실패")


def _scheduled_escalation() -> None:
    """X4: 미ACK 알림 에스컬레이션 폴 (1분)."""
    try:
        from .alert_dispatch import escalation_poll
        with SessionLocal() as db:
            n = escalation_poll(db)
        if n:
            log.info("에스컬레이션 %d건 발송", n)
    except Exception:  # noqa: BLE001
        log.exception("에스컬레이션 폴 실패")


def _scheduled_briefing() -> None:
    """X5: 운영 브리핑 생성·캐시·발송 (cron 시각)."""
    try:
        from .alert_dispatch import _apprise_send, _channel_url
        from .briefing import build_briefing, render_markdown
        import json
        with SessionLocal() as db:
            b = build_briefing(db, window="24h")
            url = _channel_url(db, "brief") or settings.twin_ch_brief
        get_redis().set("twin:briefing:latest", json.dumps(b), ex=26 * 3600)
        get_redis().incr("twin:briefing:count")
        if url:
            _apprise_send([url], "[메디컬 트윈] 운영 브리핑", render_markdown(b))
        log.info("운영 브리핑 생성·발송")
    except Exception:  # noqa: BLE001
        log.exception("브리핑 잡 실패")


def _scheduled_forecast() -> None:
    """X1: 운영 단기예측 24h 시리즈 산출 → Redis 캐시 (15분 주기)."""
    if not settings.forecast_enabled:
        return
    try:
        from .forecast import run_forecast_cycle
        with SessionLocal() as db:
            n = run_forecast_cycle(db)
        log.info("예측 산출 %d개 지표 캐시", n)
    except Exception:  # noqa: BLE001
        log.exception("예측 잡 실패")


def _scheduled_prune() -> None:
    """S2: twin_states 보존정책 — 30일 초과분 시간당 1행 다운샘플, 보존기한 초과분 삭제 (일 1회)."""
    from datetime import timedelta

    from sqlalchemy import delete, select

    from .models import TwinState
    now = datetime.now(timezone.utc)
    pruned = 0
    try:
        with SessionLocal() as db:
            # 1) 보존기한(기본 730일) 초과 삭제 — 배치
            cutoff = now - timedelta(days=settings.twin_state_retention_days)
            while True:
                ids = db.execute(select(TwinState.id).where(TwinState.ts < cutoff).limit(5000)).scalars().all()
                if not ids:
                    break
                db.execute(delete(TwinState).where(TwinState.id.in_(ids)))
                db.commit()
                pruned += len(ids)
            # 2) 30일 초과분 다운샘플 — (twin_id, 시간버킷)당 첫 행만 유지
            ds_cutoff = now - timedelta(days=30)
            rows = db.execute(select(TwinState.id, TwinState.twin_id, TwinState.ts)
                              .where(TwinState.ts < ds_cutoff, TwinState.ts >= cutoff)
                              .order_by(TwinState.twin_id, TwinState.ts)).all()
            keep: set[tuple[str, str]] = set()
            drop: list[str] = []
            for rid, tid, ts in rows:
                bucket = (tid, ts.strftime("%Y%m%d%H"))
                if bucket in keep:
                    drop.append(rid)
                else:
                    keep.add(bucket)
            for i in range(0, len(drop), 5000):
                db.execute(delete(TwinState).where(TwinState.id.in_(drop[i:i + 5000])))
                db.commit()
            pruned += len(drop)
        if pruned:
            try:
                get_redis().incrby("twin:prune:total", pruned)
            except Exception:  # noqa: BLE001
                pass
        log.info("twin_states 프루닝 %d행", pruned)
    except Exception:  # noqa: BLE001
        log.exception("프루닝 잡 실패")


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    # 스키마는 twin-api 컨테이너의 alembic 마이그레이션이 생성. 초기 인제스트는 실패 시 재시도(비치명적).
    r = get_redis()

    scheduler = BackgroundScheduler()
    scheduler.add_job(_scheduled_ingest, "interval", seconds=settings.ingest_interval_sec,
                      next_run_time=datetime.now(timezone.utc))
    if settings.forecast_enabled:  # X1: 첫 인제스트 후 곧바로 1회, 이후 15분 주기
        scheduler.add_job(_scheduled_forecast, "interval", seconds=settings.forecast_interval_sec,
                          next_run_time=datetime.now(timezone.utc))
    scheduler.add_job(_scheduled_prune, "interval", hours=24)  # S2 보존정책 (일 1회)
    scheduler.add_job(_scheduled_escalation, "interval",       # X4 에스컬레이션 폴
                      seconds=settings.alert_escalation_poll_sec)
    if settings.audit_anomaly_enabled:                          # X9 감사 이상탐지
        scheduler.add_job(_scheduled_audit_anomaly, "interval", seconds=settings.audit_anomaly_poll_sec)
    if settings.drift_enabled:                                  # 거버넌스 §5 위험분포 드리프트
        scheduler.add_job(_scheduled_drift, "interval", hours=settings.drift_interval_hours)
    # 요청 ③: LLM 모델 교체 감지(라우팅 digest 폴링) — [표8-1] 변경 인지
    scheduler.add_job(_scheduled_llm_model_drift, "interval", hours=settings.llm_model_check_hours)
    # X5 브리핑 — BRIEFING_TIMES(briefing_tz) 시각마다 cron (H3: 타임존 명시 바인딩)
    try:
        from apscheduler.triggers.cron import CronTrigger
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(settings.briefing_tz)
        for hm in (settings.briefing_times or "").split(","):
            hm = hm.strip()
            if not hm:
                continue
            hh, mm = hm.split(":")
            scheduler.add_job(_scheduled_briefing, CronTrigger(hour=int(hh), minute=int(mm), timezone=tz))
    except Exception:  # noqa: BLE001
        log.warning("브리핑 cron 등록 실패 (시각 형식 확인: %s)", settings.briefing_times)
    scheduler.start()
    log.info("워커 시작 (큐=%s, 인제스천=%ss)", settings.sim_queue_key, settings.ingest_interval_sec)

    while _running:
        try:
            item = r.brpop(settings.sim_queue_key, timeout=5)
            if item:
                _, job_id = item
                _process_job(job_id)
        except Exception:  # noqa: BLE001
            log.exception("큐 처리 오류")

    scheduler.shutdown(wait=False)
    log.info("워커 종료")


if __name__ == "__main__":
    main()
