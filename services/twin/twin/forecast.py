"""X1 운영 단기예측 — twin_states(ops-summary) 축적분 기반 Holt-Winters (가법, numpy 자체 구현).

설계(platform-expansion-v2 §1): 워커가 15분 주기로 24h 시리즈를 산출해 Redis 캐시,
API는 캐시 절단만. statsmodels 대신 numpy 구현 채택(§0.1/§9 — 의존성·이미지 증가 0,
워커 1GB 내 안전. 동일 가법 HW 수식).
★ 예측은 운영지표 한정(scope=operational) — 임상 판단 아님. MAPE·한계 상시 노출.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_redis
from .models import TwinState

log = logging.getLogger("twin.forecast")

BIN_MIN = 15                 # 리샘플 빈(분)
SEASON = 96                  # 일 계절성 (15분 × 96 = 24h)
HORIZON_BINS = 96            # 24h 예측
FORECAST_METRICS = ("bed_occupancy", "icu_occupancy", "er_wait")
REDIS_KEY = "twin:forecast:{metric}"


def _extract(state: dict, metric: str) -> float | None:
    """ops-summary state JSON → 지표값 (비PHI 집계만)."""
    if metric == "bed_occupancy":
        return (state.get("beds") or {}).get("occupancyRate")
    if metric == "icu_occupancy":
        icu = state.get("icu") or {}
        tot, occ = icu.get("total"), icu.get("occupied")
        if tot:
            return (occ or 0) / tot
        rate = icu.get("occupancyRate")
        if rate is None:
            return None
        return rate / 100 if rate > 1 else rate
    if metric == "er_wait":
        return (state.get("er") or {}).get("avgWait")
    return None


def load_series(db: Session, metric: str, days: int = 14,
                now: datetime | None = None) -> list[tuple[datetime, float]]:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    rows = db.execute(select(TwinState)
                      .where(TwinState.twin_id == "ops-summary", TwinState.ts >= since)
                      .order_by(TwinState.ts)).scalars().all()
    out: list[tuple[datetime, float]] = []
    for r in rows:
        v = _extract(r.state or {}, metric)
        if v is not None:
            ts = r.ts if r.ts.tzinfo else r.ts.replace(tzinfo=timezone.utc)
            out.append((ts, float(v)))
    return out


def resample(series: list[tuple[datetime, float]], bin_min: int = BIN_MIN,
             max_ffill: int = 4) -> tuple[datetime | None, list[float]]:
    """bin 평균 리샘플 + 결측 ffill(최대 max_ffill bin). 반환: (첫 bin 시작, 값 배열)."""
    if not series:
        return None, []
    t0 = series[0][0].replace(minute=(series[0][0].minute // bin_min) * bin_min,
                              second=0, microsecond=0)
    buckets: dict[int, list[float]] = {}
    for ts, v in series:
        buckets.setdefault(int((ts - t0).total_seconds() // (bin_min * 60)), []).append(v)
    n = max(buckets) + 1
    vals: list[float] = []
    gap = 0
    for i in range(n):
        if i in buckets:
            vals.append(sum(buckets[i]) / len(buckets[i]))
            gap = 0
        elif vals and gap < max_ffill:
            vals.append(vals[-1])
            gap += 1
        elif vals:
            vals.append(vals[-1])  # 긴 결측도 유지(끊지 않음) — 학습 안정 우선, 한계는 MAPE에 반영
            gap += 1
        else:
            continue
    return t0, vals


def holt_winters_forecast(y: np.ndarray, season: int = SEASON, horizon: int = HORIZON_BINS,
                          alpha: float = 0.3, beta: float = 0.02, gamma: float = 0.2,
                          ) -> tuple[np.ndarray, np.ndarray]:
    """가법 Holt-Winters. 반환: (예측 horizon 배열, in-sample 잔차 배열)."""
    n = len(y)
    if n < season:                       # M2: 자기방어 — 시즌 미만이면 naive 폴백(IndexError 차단)
        return naive_forecast(y, horizon)
    seasons = n // season
    level = float(np.mean(y[:season]))
    trend = float((np.mean(y[season:2 * season]) - np.mean(y[:season])) / season) if seasons >= 2 else 0.0
    seas = np.array([y[i] - level for i in range(season)], dtype=float)
    resid = []
    for i in range(n):
        si = i % season
        pred = level + trend + seas[si]
        resid.append(y[i] - pred)
        new_level = alpha * (y[i] - seas[si]) + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        seas[si] = gamma * (y[i] - new_level) + (1 - gamma) * seas[si]
        level = new_level
    fc = np.array([level + (h + 1) * trend + seas[(n + h) % season] for h in range(horizon)])
    return fc, np.array(resid[season:] if n > season else resid)


def naive_forecast(y: np.ndarray, horizon: int = HORIZON_BINS) -> tuple[np.ndarray, np.ndarray]:
    """학습 구간 부족 시 폴백: 최근 8bin 이동평균 평탄 예측."""
    base = float(np.mean(y[-8:])) if len(y) else 0.0
    resid = y - base if len(y) else np.array([0.0])
    return np.full(horizon, base), resid


def backtest_mape(y: np.ndarray, season: int = SEASON) -> float | None:
    """마지막 24h(96bin) 홀드아웃 → 재학습 예측 → MAPE(%). 데이터 부족 시 None."""
    if len(y) < 3 * season:
        return None
    train, hold = y[:-season], y[-season:]
    fc, _ = holt_winters_forecast(train, season=season, horizon=season)
    denom = np.where(np.abs(hold) < 1e-6, 1e-6, np.abs(hold))
    return round(float(np.mean(np.abs((hold - fc) / denom))) * 100, 1)


def compute_forecast(db: Session, metric: str, now: datetime | None = None) -> dict:
    """단일 지표 24h 예측 결과(dict) — Redis 캐시에 그대로 저장되는 형식."""
    now = now or datetime.now(timezone.utc)
    series = load_series(db, metric, now=now)
    t0, vals = resample(series)
    y = np.array(vals, dtype=float)
    span_days = (series[-1][0] - series[0][0]).total_seconds() / 86400 if len(series) >= 2 else 0.0
    insufficient = span_days < settings.forecast_min_days or len(y) < 2 * SEASON
    if not len(y):
        return {"metric": metric, "generatedAt": now.isoformat(), "points": [],
                "saturationEta": None, "mape": None,
                "model": {"name": "none", "trainDays": 0.0, "insufficientHistory": True,
                          "shortHistory": True}, "binMinutes": BIN_MIN}
    if insufficient:
        fc, resid = naive_forecast(y)
        model_name = "naive-ma8"
    else:
        fc, resid = holt_winters_forecast(y)
        model_name = "holt-winters-additive"
    sigma = float(np.std(resid)) if len(resid) else 0.0
    is_ratio = metric.endswith("occupancy")
    lo_clip, hi_clip = (0.0, 1.0) if is_ratio else (0.0, float("inf"))
    last_ts = series[-1][0]
    points = []
    for h in range(HORIZON_BINS):
        ts = last_ts + timedelta(minutes=BIN_MIN * (h + 1))
        v = float(np.clip(fc[h], lo_clip, hi_clip))
        points.append({"ts": ts.isoformat(),
                       "value": round(v, 4),
                       "lo": round(float(np.clip(fc[h] - 1.96 * sigma, lo_clip, hi_clip)), 4),
                       "hi": round(float(np.clip(fc[h] + 1.96 * sigma, lo_clip, hi_clip)), 4)})
    saturation_eta = None
    if metric == "bed_occupancy":
        for p in points:
            if p["value"] >= settings.bed_capacity_threshold:
                saturation_eta = p["ts"]
                break
    return {"metric": metric, "generatedAt": now.isoformat(), "binMinutes": BIN_MIN,
            "points": points, "saturationEta": saturation_eta,
            "mape": backtest_mape(y) if not insufficient else None,
            "model": {"name": model_name, "trainDays": round(span_days, 2),
                      "insufficientHistory": insufficient,
                      "shortHistory": span_days < 14}}


def run_forecast_cycle(db: Session) -> int:
    """워커 잡 본체: 3개 지표 산출 → Redis 캐시 (TTL 2×주기)."""
    r = get_redis()
    n = 0
    for metric in FORECAST_METRICS:
        try:
            result = compute_forecast(db, metric)
            r.set(REDIS_KEY.format(metric=metric), json.dumps(result),
                  ex=settings.forecast_interval_sec * 2)
            n += 1
        except Exception:  # noqa: BLE001
            log.exception("예측 산출 실패: %s", metric)
    return n


def cached_forecast(metric: str) -> dict | None:
    try:
        raw = get_redis().get(REDIS_KEY.format(metric=metric))
        return json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        return None
