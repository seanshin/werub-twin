"""Prometheus 메트릭 노출 (/metrics, 비인증 — 비PHI 집계만). 기존 Prometheus가 스크레이프."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..alerts import compute_alerts_cached, compute_summary_cached
from ..db import get_db

router = APIRouter()


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(db: Session = Depends(get_db)) -> str:
    # 출력 전체 단기 캐시 — 비용은 compute_summary가 아니라 audit_anomaly.detect()+다수 COUNT.
    # 비PHI 집계 스냅샷·Prometheus 스크레이프 간격(보통 15~30s)보다 짧은 TTL → 무해.
    from ..config import settings
    ttl = settings.summary_cache_ttl
    if ttl <= 0:
        return _metrics_text(db)
    from ..cache import cached
    return cached("metrics:output", ttl, lambda: _metrics_text(db))


def _metrics_text(db: Session) -> str:
    s = compute_summary_cached(db)
    a = compute_alerts_cached(db)
    lines = [
        "# HELP twin_beds_total 병상 트윈 수",
        f"twin_beds_total {s['beds_total']}",
        f"twin_beds_occupied {s['beds_occupied']}",
        f"twin_bed_occupancy_ratio {s['occupancy']}",
        f"twin_devices_total {s['devices_total']}",
        f'twin_devices_risk{{level="high"}} {s["device_risk"]["high"]}',
        f'twin_devices_risk{{level="medium"}} {s["device_risk"]["medium"]}',
        f'twin_devices_risk{{level="low"}} {s["device_risk"]["low"]}',
        f"twin_devices_overdue_inspection {s['devices_overdue']}",
        f"twin_patients_total {s['patients_total']}",
        f"twin_patients_high_risk {s['patients_high']}",
        f"twin_icu_total {s['icu_total']}",
        f"twin_icu_occupied {s['icu_occupied']}",
        f"twin_er_current {s['er_current']}",
        f"twin_er_avg_wait_min {s['er_avg_wait']}",
        f"twin_or_rooms {s['or_rooms']}",
        f"twin_or_active {s['or_active']}",
        f"twin_icu_news2_high {s['news2_high']}",
        f"twin_alerts_active {len(a)}",
    ]
    from ..circuit import all_states
    for name, state in all_states().items():
        lines.append(f'twin_circuit_open{{name="{name}"}} {1 if state == "open" else 0}')
    from ..ingest_status import age_seconds
    age = age_seconds()
    if age is not None:
        lines.append(f"twin_ingest_age_seconds {age}")
    from ..cache import stats as cache_stats
    cs = cache_stats()
    lines.append(f"twin_cache_hits {cs['hits']}")
    lines.append(f"twin_cache_misses {cs['misses']}")
    from ..audit import audit_counters
    ac = audit_counters()
    lines.append(f"twin_audit_persisted_total {ac['persisted']}")
    lines.append(f"twin_audit_persist_failures_total {ac['failed']}")

    # X1 예측 게이지 (워커 캐시 — +1h/+6h/+24h 시점값·MAPE·학습부족 플래그)
    try:
        from ..forecast import FORECAST_METRICS, cached_forecast
        for m in FORECAST_METRICS:
            fc = cached_forecast(m)
            if not fc:
                continue
            pts = fc.get("points") or []
            bin_min = fc.get("binMinutes") or 15
            for label, hours in (("1h", 1), ("6h", 6), ("24h", 24)):
                idx = hours * 60 // bin_min - 1
                if 0 <= idx < len(pts):
                    lines.append(f'twin_forecast_value{{metric="{m}",horizon="{label}"}} {pts[idx]["value"]}')
            if fc.get("mape") is not None:
                lines.append(f'twin_forecast_mape{{metric="{m}"}} {fc["mape"]}')
            insufficient = 1 if (fc.get("model") or {}).get("insufficientHistory") else 0
            lines.append(f'twin_forecast_insufficient{{metric="{m}"}} {insufficient}')
    except Exception:  # noqa: BLE001
        pass

    # X4 알림 라우팅 (규칙 수·발송 결과별·에스컬레이션)
    try:
        from sqlalchemy import func, select as _sel

        from ..models import AlertDispatch, AlertRule
        active_rules = db.execute(_sel(func.count(AlertRule.id)).where(AlertRule.enabled.is_(True))).scalar() or 0
        lines.append(f"twin_alert_rules_active {active_rules}")
        for res in ("sent", "muted", "deduped", "failed"):
            c = db.execute(_sel(func.count(AlertDispatch.id)).where(AlertDispatch.result == res)).scalar() or 0
            lines.append(f'twin_alert_dispatched_total{{result="{res}"}} {c}')
        esc = db.execute(_sel(func.count(AlertDispatch.id)).where(AlertDispatch.escalated.is_(True))).scalar() or 0
        lines.append(f"twin_alert_escalated_total {esc}")
        from ..db import get_redis
        bc = get_redis().get("twin:briefing:count") or 0
        lines.append(f"twin_briefing_generated_total {bc}")
        # X9 감사 이상탐지 (현재 활성 이상 수)
        try:
            from ..audit_anomaly import detect
            lines.append(f"twin_audit_anomalies_active {len(detect(db))}")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass

    # S2 보존정책 (twin_states 행수·누적 프루닝)
    try:
        from sqlalchemy import func, select as _select

        from ..models import TwinState
        rows = db.execute(_select(func.count(TwinState.id))).scalar() or 0
        lines.append(f"twin_states_rows {rows}")
        from ..db import get_redis
        pruned = get_redis().get("twin:prune:total") or 0
        lines.append(f"twin_states_pruned_total {pruned}")
    except Exception:  # noqa: BLE001
        pass
    # P0 요청 계측(perf-ux-enhancement.plan) — 라우트 템플릿 단위(비PHI) 지연·HIS 호출수
    from ..telemetry import snapshot as telemetry_snapshot
    rows = telemetry_snapshot()
    if rows:
        lines.append("# HELP twin_http_requests_total 라우트별 요청 수(템플릿 단위·비PHI)")
        for row in rows:
            method, _, route = row["route"].partition(" ")
            lbl = f'route="{route}",method="{method}"'
            lines.append(f"twin_http_requests_total{{{lbl}}} {row['count']}")
            lines.append(f'twin_http_request_duration_ms{{{lbl},quantile="0.5"}} {row["p50Ms"]}')
            lines.append(f'twin_http_request_duration_ms{{{lbl},quantile="0.95"}} {row["p95Ms"]}')
            lines.append(f"twin_http_his_calls_total{{{lbl}}} {row['hisCalls']}")

    return "\n".join(lines) + "\n"
