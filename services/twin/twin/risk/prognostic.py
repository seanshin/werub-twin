"""예후 검증 메트릭 (P0) — 보정도·판별도·전체정확도.

위험엔진의 *예후 정확도*(예측 위험 vs 실관측 결과)를 정량화하는 순수함수.
데이터와 무관하게 메트릭 자체의 정확성을 합성으로 검증 가능(plan §7.1).
실 데이터(또는 외부 코호트) 도착 시 입력만 교체 → 기계적 실행.

설계: prognostic-validation.plan.md v2.
- 보정도(calibration): in-the-large·slope(로지스틱 IRLS)·십분위 표 — *의료모델 1순위*.
- 판별도(discrimination): Harrell's C-index(검열 처리).
- 전체: Brier score.
※ 경쟁위험 CIF/Fine-Gray·IPCW는 실데이터 단계(P2) 확장 — 본 P0는 이진 종점 핵심 프리미티브.
"""
from __future__ import annotations

import numpy as np


def _arr(x) -> np.ndarray:
    return np.asarray(x, dtype=float)


def _logit(p: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    p = np.clip(p, eps, 1 - eps)
    return np.log(p / (1 - p))


def calibration_in_the_large(pred: np.ndarray, obs: np.ndarray) -> float:
    """평균 예측위험 − 관측 발생률. 0=완전보정, >0=과대예측, <0=과소예측.
    pred: 예측 확률[0,1], obs: 관측 이진(0/1, 호라이즌 시점)."""
    pred, obs = _arr(pred), _arr(obs)
    return round(float(np.mean(pred) - np.mean(obs)), 4)


def calibration_slope(pred: np.ndarray, obs: np.ndarray, max_iter: int = 50) -> float | None:
    """보정 기울기 — logit(obs) ~ α + β·logit(pred)의 β. 1.0=완전보정.
    <1=예측 과확신(극단), >1=과소확신. 1변수 로지스틱회귀 IRLS."""
    pred, obs = _arr(pred), _arr(obs)
    if len(obs) < 3 or len(np.unique(obs)) < 2:
        return None
    x = _logit(pred)
    X = np.column_stack([np.ones_like(x), x])      # [절편, logit(pred)]
    beta = np.zeros(2)
    for _ in range(max_iter):
        eta = X @ beta
        mu = 1 / (1 + np.exp(-eta))
        w = np.clip(mu * (1 - mu), 1e-9, None)
        # IRLS: β += (XᵀWX)⁻¹ Xᵀ(y-μ)
        XtWX = X.T @ (w[:, None] * X)
        grad = X.T @ (obs - mu)
        try:
            step = np.linalg.solve(XtWX, grad)
        except np.linalg.LinAlgError:
            return None
        beta = beta + step
        if np.max(np.abs(step)) < 1e-8:
            break
    return round(float(beta[1]), 4)


def harrell_c(risk: np.ndarray, time: np.ndarray, event: np.ndarray) -> float | None:
    """Harrell's C-index(검열 처리). risk↑=위험↑. 0.5=무작위, 1.0=완전판별.
    비교가능 쌍: 더 이른 시간이 사건(event=1)인 쌍. 일치=짧은 생존이 높은 위험."""
    risk, time, event = _arr(risk), _arr(time), _arr(event)
    n = len(time)
    if n < 2:
        return None
    ti, tj = time[:, None], time[None, :]
    ri, rj = risk[:, None], risk[None, :]
    ei = event[:, None]
    # i가 j보다 먼저 사건: t_i<t_j 이고 event_i=1 → (i,j) 비교가능(i=더 위험해야 옳음)
    comparable = (ti < tj) & (ei == 1)
    conc = comparable & (ri > rj)
    tied = comparable & (ri == rj)
    nc = float(np.sum(comparable))
    if nc == 0:
        return None
    return round(float((np.sum(conc) + 0.5 * np.sum(tied)) / nc), 4)


def brier_score(pred: np.ndarray, obs: np.ndarray) -> float:
    """Brier score = 평균((예측−관측)²). 0=완벽, 0.25=무정보(p=0.5), 낮을수록 좋음."""
    pred, obs = _arr(pred), _arr(obs)
    return round(float(np.mean((pred - obs) ** 2)), 4)


def decile_calibration(pred: np.ndarray, obs: np.ndarray, bins: int = 10) -> list[dict]:
    """위험 분위별 예측평균 vs 관측발생률 표(보정 플롯 데이터). 과대/과소예측 구간 탐지."""
    pred, obs = _arr(pred), _arr(obs)
    if len(pred) < bins:
        bins = max(1, len(pred))
    order = np.argsort(pred)
    groups = np.array_split(order, bins)
    out = []
    for k, idx in enumerate(groups):
        if len(idx) == 0:
            continue
        out.append({"bin": k + 1, "n": int(len(idx)),
                    "pred_mean": round(float(np.mean(pred[idx])), 4),
                    "obs_rate": round(float(np.mean(obs[idx])), 4)})
    return out


def evaluate(pred, obs, time=None, event=None) -> dict:
    """예후 검증 종합 — 보정·판별·전체. time/event 제공 시 Harrell C(생존),
    아니면 이진 obs로 보정·Brier만. 모든 산출은 파생 메트릭(비식별·미저장)."""
    pred, obs = _arr(pred), _arr(obs)
    res: dict = {
        "n": int(len(pred)),
        "events": int(np.sum(obs)),
        "calibration_in_the_large": calibration_in_the_large(pred, obs),
        "calibration_slope": calibration_slope(pred, obs),
        "brier": brier_score(pred, obs),
        "deciles": decile_calibration(pred, obs),
    }
    if time is not None and event is not None:
        res["harrell_c"] = harrell_c(pred, time, event)
    res["note"] = "P0 이진 종점 메트릭. 경쟁위험 CIF·IPCW는 실데이터(P2) 확장. 검증력=사건수 의존."
    return res


def _band_cital(x: float) -> str:
    a = abs(x)
    return "good" if a < 0.05 else "moderate" if a < 0.10 else "poor"


def _band_slope(s: float | None) -> str | None:
    if s is None:
        return None
    return "good" if 0.8 <= s <= 1.2 else "moderate" if 0.6 <= s <= 1.4 else "poor"


def _band_c(c: float | None) -> str | None:
    if c is None:
        return None
    return "good" if c >= 0.70 else "moderate" if c >= 0.60 else "poor"


def backtest(pred, obs, time=None, event=None, model: str | None = None,
             horizon: str | None = None) -> dict:
    """예후 백테스트 하니스 — evaluate() + 판정(verdict)·검정력·메타.
    실 결과데이터(또는 외부 코호트) 도착 시 records만 교체 → 기계적 실행(P2 게이트 해제 즉시)."""
    res = evaluate(pred, obs, time=time, event=event)
    bands = {
        "calibration": _band_cital(res["calibration_in_the_large"]),
        "calibrationSlope": _band_slope(res.get("calibration_slope")),
        "discrimination": _band_c(res.get("harrell_c")),
    }
    present = [b for b in bands.values() if b]
    overall = ("poor" if "poor" in present else
               "moderate" if "moderate" in present else
               "good" if present else None)
    low_power = res["events"] < 20 or (res["n"] - res["events"]) < 20
    return {
        "model": model, "horizon": horizon, **res, "bands": bands, "overall": overall,
        "lowPower": low_power,
        "verdict": ("검정력 부족(사건수<20) — 잠정" if low_power else
                    f"예후 정확도 {overall}") if overall else "산출 불가",
        "disclaimer": "예후 검증(예측 vs 실관측)·비PHI 파생·연구용. 실데이터 도착 시 활성.",
    }
