"""Pulse 환자별 정밀 캘리브 — 역문제 최적화 (P0 스캐폴드).

설계: `docs/01-plan/features/pulse-patient-calibration.plan.md`.

측정 vitals(HR·MAP·SpO₂·RR)를 재현하는 Pulse insult 레버 조합을 역탐색한다. 순수 알고리즘 —
`simulate(params) -> vitals` 콜러블을 주입받아 엔진 무관하게 동작한다.

- **P0(현재)**: `simulate`에 합성 대리 생리(`synthetic_physio`)를 주입해 알고리즘을 자기검증(실데이터·실 Pulse 아님).
- **P1(실데이터 게이트 후)**: `simulate`를 pulse-poc `/simulate` 정상상태 sim 클로저로 교체 → §5 검증 프로토콜.

⚠️ 실데이터 검증 전까지 What-if/탐색 한정(SaMD·CDS·비진단). 개인화 정밀도 과대 표기 금지 —
격상은 "집단 생리 기전 근사"이지 개인화 정밀이 아니다. 미수렴 → 전형 환자 폴백(`calibrated=False`).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

# 매칭 채널: 정규화 scale(생리 변동폭) + 목적함수 가중(임상 중요도) + 수렴 허용오차(plan §4.4).
_CHANNELS = ("hr", "map", "spo2", "rr")
_SCALE = {"hr": 20.0, "map": 20.0, "spo2": 5.0, "rr": 8.0}
_WEIGHT = {"hr": 1.0, "map": 1.5, "spo2": 1.5, "rr": 1.0}
_TOL = {"hr": 5.0, "map": 5.0, "spo2": 2.0, "rr": 2.0}

# insult 레버 → 범위. 문제목록 힌트로 활성 부분집합만 선택(plan §3 조건 제약 — 비유일성 완화).
_LEVERS = {
    "hemorrhage": (0.0, 1.0),  # 출혈 severity → HR↑ / MAP↓
    "infection": (0.0, 1.0),   # 감염·혈관확장 → HR↑ / MAP↓ / RR↑
    "resp": (0.0, 1.0),        # 호흡손상 → SpO₂↓ / RR↑
}
# 조건 키워드 → 레버(트윈 조건 자동감지와 동형).
_COND_LEVERS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("hemorrhage", "bleed", "출혈", "hemorrhagic"), "hemorrhage"),
    (("sepsis", "septic", "infection", "감염", "패혈", "pneumonia", "폐렴"), "infection"),
    (("respiratory", "copd", "ards", "호흡", "hypox"), "resp"),
)


def build_search_space(conditions: Sequence[str]) -> dict[str, tuple[float, float]]:
    """문제목록 힌트로 활성 insult 레버 선택(plan §3). 힌트 없으면 일반 레버(출혈+감염)."""
    text = " ".join(conditions).lower()
    active: dict[str, tuple[float, float]] = {}
    for keys, lever in _COND_LEVERS:
        if any(k in text for k in keys):
            active[lever] = _LEVERS[lever]
    if not active:
        active = {"hemorrhage": _LEVERS["hemorrhage"], "infection": _LEVERS["infection"]}
    return active


def weighted_rmse(sim: Mapping[str, float], target: Mapping[str, float],
                  weights: Mapping[str, float] | None = None) -> float:
    """채널 정규화·가중 RMSE. 목표에 없는(None) 채널은 건너뜀."""
    w = weights or _WEIGHT
    num = den = 0.0
    for c in _CHANNELS:
        if sim.get(c) is None or target.get(c) is None:
            continue
        num += w[c] * ((sim[c] - target[c]) / _SCALE[c]) ** 2
        den += w[c]
    return (num / den) ** 0.5 if den else float("inf")


def _within_tol(sim: Mapping[str, float], target: Mapping[str, float]) -> bool:
    ok = False
    for c in _CHANNELS:
        if sim.get(c) is None or target.get(c) is None:
            continue
        if abs(sim[c] - target[c]) > _TOL[c]:
            return False
        ok = True
    return ok


def _clip(v: float, lo_hi: tuple[float, float]) -> float:
    lo, hi = lo_hi
    return lo if v < lo else hi if v > hi else v


def _grid_points(space: Mapping[str, tuple[float, float]], keys: Sequence[str],
                 n: int) -> list[dict[str, float]]:
    """레버별 n등분 격자의 데카르트 곱(결정적). n=격자 분할 수."""
    axes: list[list[float]] = []
    for k in keys:
        lo, hi = space[k]
        axes.append([lo + (hi - lo) * i / (n - 1) for i in range(n)] if n > 1 else [(lo + hi) / 2])
    combos: list[dict[str, float]] = [{}]
    for k, vals in zip(keys, axes):
        combos = [{**c, k: v} for c in combos for v in vals]
    return combos


def calibrate(
    target: Mapping[str, float | None],
    simulate: Callable[[Mapping[str, float]], Mapping[str, float]],
    *,
    conditions: Sequence[str] = (),
    grid: int = 4,
    refine_iters: int = 12,
    max_evals: int = 120,
    weights: Mapping[str, float] | None = None,
) -> dict:
    """측정 vitals를 재현하는 insult 조합 역탐색(조대 격자 → 좌표하강 정련).

    결정적(무작위 없음)·평가 상한 보장. 반환:
      params    : 최적 insult 레버 값
      achieved  : 그 조합의 sim vitals
      rmse      : 가중 정규화 RMSE
      converged : 채널별 허용오차(plan §4.4) 충족
      calibrated: converged 별칭(폴백 판단용) — False면 전형 환자 근사로 격하
      perChannel: 채널별 잔차(achieved−target)
      evals     : 소요 sim 호출 수
      levers    : 활성 레버(조건 제약 결과)
    """
    space = build_search_space(list(conditions))
    keys = sorted(space)
    evals = 0

    def _eval(p: Mapping[str, float]) -> tuple[dict, float]:
        nonlocal evals
        evals += 1
        s = dict(simulate(p))
        return s, weighted_rmse(s, target, weights)

    # 1) 조대 격자 — 전역 근방 포착.
    best_p: dict[str, float] | None = None
    best_s: dict = {}
    best_e = float("inf")
    for combo in _grid_points(space, keys, grid):
        if evals >= max_evals:
            break
        s, e = _eval(combo)
        if e < best_e:
            best_p, best_s, best_e = dict(combo), s, e

    if best_p is None:  # 레버 없음(빈 공간) — 방어.
        return {"params": {}, "achieved": dict(simulate({})), "rmse": None,
                "converged": False, "calibrated": False, "perChannel": {},
                "evals": evals, "levers": keys}

    # 2) 좌표하강 정련 — 스텝 반감·개선 없으면 조기중단.
    step = {k: (space[k][1] - space[k][0]) / grid for k in keys}
    for _ in range(refine_iters):
        if evals >= max_evals:
            break
        improved = False
        for k in keys:
            for d in (1.0, -1.0):
                if evals >= max_evals:
                    break
                cand = dict(best_p)
                cand[k] = _clip(best_p[k] + d * step[k], space[k])
                if cand[k] == best_p[k]:
                    continue
                s, e = _eval(cand)
                if e < best_e:
                    best_p, best_s, best_e, improved = cand, s, e, True
        for k in keys:
            step[k] *= 0.5
        if not improved:
            break

    converged = _within_tol(best_s, target)
    per = {c: round(best_s[c] - target[c], 2)
           for c in _CHANNELS if best_s.get(c) is not None and target.get(c) is not None}
    return {
        "params": {k: round(v, 4) for k, v in best_p.items()},
        "achieved": {k: round(v, 2) for k, v in best_s.items() if k in _CHANNELS},
        "rmse": round(best_e, 4),
        "converged": converged,
        "calibrated": converged,
        "perChannel": per,
        "evals": evals,
        "levers": keys,
    }


# ── 합성 대리 생리 (P0 자기검증 전용 — 실 Pulse 아님) ──────────────────────────
# insult→vitals 단조 관계. 실데이터 게이트 후 이 함수를 pulse-poc /simulate 클로저로 교체.
_SYNTH_BASE = {"hr": 72.0, "map": 90.0, "spo2": 98.0, "rr": 14.0}


def synthetic_physio(params: Mapping[str, float],
                     base: Mapping[str, float] | None = None) -> dict[str, float]:
    """합성 대리 생리(자기검증용). 알고리즘이 알려진 insult를 복원하는지 검증하기 위한 것.

    ⚠️ 임상 근거 없음 — 단조성만 있는 장난감 모델. 실 Pulse 정상상태 sim을 대체하지 않는다.
    """
    b = base or _SYNTH_BASE
    h = params.get("hemorrhage", 0.0)
    inf = params.get("infection", 0.0)
    r = params.get("resp", 0.0)
    return {
        "hr": b["hr"] + 45.0 * h + 30.0 * inf,
        "map": b["map"] - 40.0 * h - 28.0 * inf,
        "spo2": max(70.0, b["spo2"] - 12.0 * r - 3.0 * h),
        "rr": b["rr"] + 12.0 * r + 6.0 * inf,
    }
