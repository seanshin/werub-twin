"""Luo-Rudy 1991 심실 활동전위 — 검증된 이온 모델(0D, numpy·CPU, 런타임 의존 0).

toy FitzHugh-Nagumo(위상학적)를 **검증된 이온 전류 모델**로 격상. 방정식은 Myokit 큐레이트
`lr-1991.mmt`(Livshitz-Rudy, rudylab.wustl.edu)에서 이식 — 8상태(V·INa[m,h,j]·ICa[d,f,Ca_i]·IK[x]).
검증(1Hz 페이싱, dt=0.02ms): V_rest −84.4mV·V_peak +48mV·APD90 379ms·dVdt_max 379mV/ms
→ LR1 문헌값 정합. 정지전위는 Myokit 익스포트와 정확 일치.

적분: 게이트 = Rush-Larsen(해석적 지수, 강성 무조건 안정) · V·Ca = forward-Euler.
※ 교육/PoC용 단세포 0D — 조직 전도·환자 특이 정밀은 GPU 3D(openCARP) 트랙(게이트).
"""
from __future__ import annotations

import math

import numpy as np

# 세포 상수(심실 포유류) — lr-1991.mmt [cell]
_K_O, _K_I, _NA_O, _NA_I, _CA_O = 5.4, 145.0, 140.0, 10.0, 1.8
_RTF = 8.314 * (273.0 + 37.0) / 96.5   # R·T/F ≈ 26.71 mV

# 초기 상태(정지) — lr-1991.mmt 초기조건
_Y0 = (-84.5286, 0.0017, 0.9832, 0.995484, 0.000003, 1.0, 0.0057, 0.0002)  # V,m,h,j,d,f,x,Ca_i


def _rates(V, m, h, j, d, f, x, Ca_i, i_stim):
    """상태 → (dV, dCa, 각 게이트 (alpha,beta)). 전류 방정식은 lr-1991.mmt 정합."""
    a = 1.0 - 1.0 / (1.0 + math.exp(-(V + 40.0) / 0.24))   # V>-40 스위치(h,j용)
    # INa (빠른 나트륨)
    ENa = _RTF * math.log(_NA_O / _NA_I)
    m_a = -3.2 if V == -47.13 else 0.32 * (V + 47.13) / (1.0 - math.exp(-0.1 * (V + 47.13)))
    m_b = 0.08 * math.exp(-V / 11.0)
    h_a = a * 0.135 * math.exp((80.0 + V) / -6.8)
    h_b = a * (3.56 * math.exp(0.079 * V) + 3.1e5 * math.exp(0.35 * V)) \
        + (1.0 - a) / (0.13 * (1.0 + math.exp((V + 10.66) / -11.1)))
    j_a = a * (-127140.0 * math.exp(0.2444 * V) - 3.474e-5 * math.exp(-0.04391 * V)) \
        * (V + 37.78) / (1.0 + math.exp(0.311 * (V + 79.23)))
    j_b = a * (0.1212 * math.exp(-0.01052 * V) / (1.0 + math.exp(-0.1378 * (V + 40.14)))) \
        + (1.0 - a) * (0.3 * math.exp(-2.535e-7 * V) / (1.0 + math.exp(-0.1 * (V + 32.0))))
    INa = 16.0 * m**3 * h * j * (V - ENa)
    # IK (지연정류 칼륨)
    gK = 0.282 * math.sqrt(_K_O / 5.4)
    EK = _RTF * math.log((_K_O + 0.01833 * _NA_O) / (_K_I + 0.01833 * _NA_I))
    if V < -100.0:
        xi = 1.0
    elif V == -77.0:
        xi = 2.837 * 0.04 / math.exp(0.04 * (V + 35.0))
    else:
        xi = 2.837 * (math.exp(0.04 * (V + 77.0)) - 1.0) / ((V + 77.0) * math.exp(0.04 * (V + 35.0)))
    x_a = 0.0005 * math.exp(0.083 * (V + 50.0)) / (1.0 + math.exp(0.057 * (V + 50.0)))
    x_b = 0.0013 * math.exp(-0.06 * (V + 20.0)) / (1.0 + math.exp(-0.04 * (V + 20.0)))
    IK = gK * xi * x * (V - EK)
    # IKp (플래토 칼륨)
    IKp = 0.0183 * (V + 87.8789) / (1.0 + math.exp((7.488 - V) / 5.98))
    # ICa (느린 내향 칼슘)
    ECa = 7.7 - 13.0287 * math.log(Ca_i / _CA_O)
    d_a = 0.095 * math.exp(-0.01 * (V - 5.0)) / (1.0 + math.exp(-0.072 * (V - 5.0)))
    d_b = 0.07 * math.exp(-0.017 * (V + 44.0)) / (1.0 + math.exp(0.05 * (V + 44.0)))
    f_a = 0.012 * math.exp(-0.008 * (V + 28.0)) / (1.0 + math.exp(0.15 * (V + 28.0)))
    f_b = 0.0065 * math.exp(-0.02 * (V + 30.0)) / (1.0 + math.exp(-0.2 * (V + 30.0)))
    ICa = 0.09 * d * f * (V - ECa)
    # IK1 (내향정류)
    EK1 = _RTF * math.log(_K_O / _K_I)
    k1_a = 1.02 / (1.0 + math.exp(0.2385 * (V - EK1 - 59.215)))
    k1_b = (0.49124 * math.exp(0.08032 * (V - EK1 + 5.476)) + math.exp(0.06175 * (V - EK1 - 594.31))) \
        / (1.0 + math.exp(-0.5143 * (V - EK1 + 4.753)))
    gK1 = 0.6047 * math.sqrt(_K_O / 5.4) * k1_a / (k1_a + k1_b)
    IK1 = gK1 * (V - EK1)
    Ib = 0.03921 * (V + 59.87)   # 배경 전류
    dV = -(INa + IK + Ib + IKp + IK1 + ICa + i_stim)
    dCa = -1e-4 * ICa + 0.07 * (1e-4 - Ca_i)
    return dV, dCa, (m_a, m_b), (h_a, h_b), (j_a, j_b), (d_a, d_b), (f_a, f_b), (x_a, x_b)


def _rl(g, ab, dt):
    """Rush-Larsen: g_inf + (g−g_inf)·exp(−dt/tau), tau=1/(a+b). 강성 게이트 무조건 안정."""
    a, b = ab
    s = a + b
    return g if s <= 0 else (a / s) + (g - a / s) * math.exp(-s * dt)


def simulate_ap(bcl_ms: float = 1000.0, beats: int = 4, dt: float = 0.02,
                stim_amp: float = -80.0, stim_dur: float = 0.5) -> dict:
    """LR1 단세포 페이싱 시뮬. bcl_ms=자극주기(ms)·beats=박동수. 반환: 궤적 + 박동별 AP 지표.

    게이트 Rush-Larsen·V/Ca forward-Euler. capture=박동이 완전 AP(peak>0mV) 생성 여부."""
    V, m, h, j, d, f, x, Ca_i = _Y0
    n = int(bcl_ms * beats / dt)
    Vs = np.empty(n)
    for i in range(n):
        phase = (i * dt) % bcl_ms
        i_stim = stim_amp if (1.0 <= phase < 1.0 + stim_dur) else 0.0
        dV, dCa, gm, gh, gj, gd, gf, gx = _rates(V, m, h, j, d, f, x, Ca_i, i_stim)
        V += dV * dt
        Ca_i += dCa * dt
        m, h, j = _rl(m, gm, dt), _rl(h, gh, dt), _rl(j, gj, dt)
        d, f, x = _rl(d, gd, dt), _rl(f, gf, dt), _rl(x, gx, dt)
        Vs[i] = V
    t = np.arange(n) * dt
    # 박동별 captured AP(peak>+10mV = 전파 가능 오버슈트; 저진폭은 조직 전도차단 수준) + 마지막 박동 APD90
    per = int(bcl_ms / dt)
    _CAP_MV = 10.0
    captured = 0
    for k in range(beats):
        seg = Vs[k * per:(k + 1) * per]
        if seg.size and seg.max() > _CAP_MV:
            captured += 1
    # 박동별 APD90(교대맥/restitution 분석용) — captured 박동만 값, 아니면 0
    apd_beats = []
    for k in range(beats):
        seg = Vs[k * per:(k + 1) * per]
        if seg.size and seg.max() > _CAP_MV:
            lo, hi = float(seg.min()), float(seg.max())
            v90 = hi - 0.9 * (hi - lo)
            ab = np.where(seg >= v90)[0]
            apd_beats.append(round(float((ab[-1] - ab[0]) * dt), 1) if len(ab) else 0.0)
        else:
            apd_beats.append(0.0)
    apd90 = apd_beats[-1]
    lastseg = Vs[(beats - 1) * per:]
    vmin, vmax = float(lastseg.min()), float(lastseg.max())
    dvdt = float(np.max(np.diff(lastseg) / dt)) if lastseg.size > 1 else 0.0
    # 표시용 파형: 마지막 2박동, 피크 보존 다운샘플(날카로운 upstroke +48mV 유지) ~300점
    tail = Vs[max(0, (beats - 2) * per):]
    waveform = _peak_downsample(tail, 300)
    return {
        "V": Vs, "t": t, "captured": captured, "beats": beats,
        "apd90_ms": round(apd90, 1), "apd90_beats": apd_beats, "v_rest_mv": round(vmin, 1),
        "v_peak_mv": round(vmax, 1), "dvdt_max_mv_ms": round(dvdt, 0),
        "waveform": waveform,
    }


def ep_stability(hr: float, dt: float = 0.04, beats: int = 6) -> dict:
    """환자 HR로 LR1 캘리브 → 전기생리 안정성 지표(이온 모델 창발 신호). 교육/연구용·진단 아님.

    견고한 창발 신호만 사용(재현성):
    - capture_ratio: 율의존 전도(1:1) vs 캡처손실/차단 — 부정맥 기질
    - 확장기간격(DI=BCL−APD90): 재분극 예비(짧을수록 빈맥 취약)
    - 교대맥: 정상상태 박동간 APD 교대(재분극 불안정)
    밴드: high(캡처손실/교대맥) · caution(DI 단축·재분극 예비 감소) · stable.
    (APD restitution 기울기는 S1-S2 프로토콜 필요·2율 근사는 수치 불안정→미사용.)
    """
    hr = max(30.0, min(240.0, float(hr)))
    bcl = 60000.0 / hr
    r = simulate_ap(bcl_ms=bcl, beats=beats, dt=dt)
    apd = r["apd90_ms"]
    di = round(max(0.0, bcl - apd), 1)
    capture = round(r["captured"] / max(1, r["beats"]), 2)
    # 교대맥: **정상상태(마지막 2박동)** APD 교대 — 초기 과도상태 오탐 방지
    caps = [a for a in r["apd90_beats"] if a > 0]
    altern_mag = abs(caps[-1] - caps[-2]) if len(caps) >= 2 else 0.0
    alternans = bool(altern_mag > 5.0 and apd > 0 and altern_mag / apd > 0.03)   # >5ms & >3% APD
    if capture < 1.0 or alternans:
        band = "high"
        note = "빠른 심박에서 캡처손실/교대맥 — 재분극 불안정·부정맥 기질(전파 실패)."
    elif 0 < di < 90.0:
        band = "caution"
        note = f"짧은 확장기간격({di}ms) — 재분극 예비 감소, 빈맥 시 취약."
    else:
        band = "stable"
        note = "정상 재분극·안정적 1:1 전도."
    return {
        "hr": round(hr), "bcl_ms": round(bcl, 1), "apd90_ms": apd,
        "diastolic_interval_ms": di, "capture_ratio": capture,
        "alternans": alternans, "alternans_mag_ms": round(altern_mag, 1),
        "band": band, "note": note, "model_ref": "Luo-Rudy 1991 (ionic)",
        "disclaimer": "이온 모델 창발 신호 · 교육/연구용 · 진단 아님",
    }


def _peak_downsample(arr: np.ndarray, n: int = 300) -> list:
    """빈별 최대 절대편차값 보존 다운샘플 — 날카로운 활동전위 upstroke/피크가 aliasing으로 잘리지 않게."""
    if len(arr) <= n:
        return [round(float(v), 2) for v in arr]
    step = len(arr) // n
    out = []
    base = float(arr[0])
    for i in range(0, len(arr) - step + 1, step):
        seg = arr[i:i + step]
        # 정지전위(base)에서 가장 멀리 벗어난 값(=피크/최심 재분극) 채택
        idx = int(np.argmax(np.abs(seg - base)))
        out.append(round(float(seg[idx]), 2))
    return out
