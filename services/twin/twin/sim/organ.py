"""장기/생체 시스템 트윈 — 축소차원(0D) 물리 모델 PoC (Phase 4, CPU).

★ GPU 없는 환경의 PoC. 풀 3D 전기생리(openCARP)·혈류 CFD(SimVascular)는 GPU 확보 후 동일 파이프라인으로 교체.
- cardiovascular: 2-element Windkessel 혈류역학(혈압 파형·수축/이완/MAP)
- cardiac_ap: Luo-Rudy 1991 검증 이온 모델 심장 활동전위(실 mV·율의존 불응성) — [[cardiac_lr1]]
- respiratory: 단일구획 폐 역학(분당환기·기도압 파형) — E6 다장기
- renal_pk: 1구획 약동학(eGFR 보정 클리어런스·약물 축적) — E6 다장기
"""
from __future__ import annotations

import numpy as np


def _downsample(arr: np.ndarray, n: int = 200) -> list:
    step = max(1, len(arr) // n)
    return [round(float(x), 2) for x in arr[::step]]


def windkessel(hr: float = 70, stroke_volume: float = 70.0, R: float = 1.0,
               C: float = 1.5, beats: int = 6, dt: float = 0.002) -> dict:
    """2-element Windkessel 혈류역학. R(mmHg·s/mL)·C(mL/mmHg)·SV(mL)·HR(bpm) → 동맥압 파형."""
    T = 60.0 / max(hr, 1.0)          # 1박동 주기(s)
    ts = min(0.35 * T, 0.3)          # 수축기 길이(s)
    n = int(beats * T / dt)
    P = 80.0
    out = np.empty(n)
    for i in range(n):
        phase = (i * dt) % T
        Q = (stroke_volume / ts) if phase < ts else 0.0   # mL/s
        P += (Q - P / R) / C * dt
        out[i] = P
    last = out[int((beats - 1) * T / dt):]
    co = stroke_volume * hr / 1000.0  # 심박출량 L/min
    return {
        "model": "cardiovascular", "systolic": round(float(last.max()), 1),
        "diastolic": round(float(last.min()), 1), "map": round(float(out[len(out) // 2:].mean()), 1),
        "cardiac_output_lpm": round(co, 2),
        "waveform": _downsample(last), "dt_sample_s": round(T / len(_downsample(last)), 4),
        "params": {"hr": hr, "stroke_volume": stroke_volume, "R": R, "C": C},
    }


def calibrate_cardiovascular(hr: float, systolic: float, sv: float = 70.0, C: float = 1.5) -> dict:
    """환자 실측 HR·수축기혈압으로 Windkessel 캘리브레이션 → 환자별 혈류역학 트윈.
    (수축기 단독 → MAP 추정 후 체혈관저항 R 역산. 환자 데이터 연동 PoC.)"""
    est_map = systolic * 0.72                       # 수축기→MAP 근사
    co_ml_s = sv * hr / 60.0                          # 평균 유량(mL/s)
    R = est_map / max(co_ml_s, 1e-6)                  # MAP ≈ CO·R
    res = windkessel(hr=hr, stroke_volume=sv, R=round(R, 3), C=C)
    res["measured"] = {"hr": hr, "systolic": systolic}
    res["calibrated"] = {"R": round(R, 3), "C": C, "stroke_volume": sv, "target_map": round(est_map, 1)}
    return res


def cardiac_action_potential(stim_period: float = 1.0, stim_amp: float = 0.5,
                             duration: float = 10.0, dt: float = 0.01,
                             erp: float = 0.30, apd: float = 0.22) -> dict:
    """검증된 이온 모델(Luo-Rudy 1991) 심근세포 0D — 실제 AP 형태·이온전류·율의존 불응성.

    toy FitzHugh-Nagumo(위상학적)를 격상 → 실제 mV 활동전위(정지 −85mV·플래토·재분극·APD90).
    불응성·APD 회복(restitution)이 **모델에서 자연 발생**: 빠른 페이싱 시 APD 단축 + AP 진폭
    붕괴로 일부 박동이 전파 임계(peak>+10mV) 미달 → capture_ratio<1(2:1 차단/교대맥=부정맥 기질).
    stim_amp(0~1)는 자극 세기 스케일(0.5=표준 −80µA/cm²). 임상 PoC(교육용). [[cardiac_lr1]]
    """
    from .cardiac_lr1 import simulate_ap
    bcl_ms = max(200.0, min(3000.0, float(stim_period) * 1000.0))
    beats = max(2, min(6, int(float(duration) / max(float(stim_period), 0.2))))  # compute 바운드
    lr_amp = -160.0 * max(0.0, float(stim_amp))       # stim_amp 0.5 → −80(표준). 저강도는 역치미달→무흥분
    r = simulate_ap(bcl_ms=bcl_ms, beats=beats, stim_amp=lr_amp)
    spikes, stimuli = r["captured"], r["beats"]
    capture = round(spikes / max(1, stimuli), 2)
    erp_est = round(r["apd90_ms"] / 1000.0, 3)         # 유효불응기 ≈ APD90(막회복 근사)
    return {
        "model": "cardiac_ap", "model_ref": "Luo-Rudy 1991 (ionic, validated)",
        "spikes": spikes, "stimuli": stimuli,
        "capture_ratio": capture,
        "erp_s": erp_est,
        "apd90_ms": r["apd90_ms"], "v_rest_mv": r["v_rest_mv"],
        "v_peak_mv": r["v_peak_mv"], "dvdt_max_mv_ms": r["dvdt_max_mv_ms"],
        "note": "검증 이온 모델(LR1). capture_ratio<1 → 빠른 페이싱서 AP 진폭붕괴(전파차단/교대맥). "
                "APD90은 율의존 단축(restitution) — 재분극 예비 감소=부정맥 취약 신호.",
        "waveform": r["waveform"],                      # 실제 막전위(mV·피크 보존·마지막 2박동)
        "params": {"stim_period": stim_period, "stim_amp": stim_amp, "duration": duration, "bcl_ms": bcl_ms},
    }


# 하위호환 별칭(기존 import·디스패치 유지) — 이제 LR1 이온 모델(명칭은 레거시 호환)
fitzhugh_nagumo = cardiac_action_potential


def calibrate_cardiac_ap(hr: float, stim_amp: float = 0.5, duration: float = 10.0) -> dict:
    """환자 실측 HR로 cardiac_ap(FHN) 캘리브레이션 → 자극주기 = 60/HR.
    capture_ratio<1 이면 해당 박동수에서 일부 자극이 미흥분(전도차단/불응 가능) 신호. PoC."""
    hr = max(20.0, min(220.0, float(hr)))
    stim_period = round(60.0 / hr, 4)
    res = fitzhugh_nagumo(stim_period=stim_period, stim_amp=stim_amp, duration=duration)
    res["measured"] = {"hr": hr}
    res["calibrated"] = {"stim_period": stim_period, "stim_hz": round(hr / 60.0, 3)}
    return res


def respiratory_0d(rr: float = 14, tidal_volume: float = 500.0, compliance: float = 50.0,
                   resistance: float = 5.0, deadspace: float = 150.0, beats: int = 4,
                   dt: float = 0.005) -> dict:
    """단일구획 폐 역학(0D). RR(회/분)·Vt(mL)·폐탄성 C(mL/cmH2O)·기도저항 R(cmH2O·s/L).
    구동 정현파 호흡 → 폐용적·기도압 파형 + 분당/폐포 환기량."""
    T = 60.0 / max(rr, 1.0)              # 1호흡 주기(s)
    n = int(beats * T / dt)
    vol = np.empty(n)                     # 폐용적(기능적잔기량 기준 ΔV, mL)
    paw = np.empty(n)                     # 기도압(cmH2O)
    for i in range(n):
        phase = (i * dt) % T
        # 흡기 정현파(반주기) → 호기 반주기, 0~Vt
        v = tidal_volume * 0.5 * (1.0 - np.cos(2.0 * np.pi * phase / T))
        flow = (np.pi * tidal_volume / T) * np.sin(2.0 * np.pi * phase / T)  # mL/s
        vol[i] = v
        paw[i] = v / max(compliance, 1e-6) + (resistance / 1000.0) * flow   # 탄성압 + 저항압
    last = slice(int((beats - 1) * T / dt), n)
    minute_vent = tidal_volume * rr / 1000.0                        # L/min
    alveolar_vent = max(0.0, (tidal_volume - deadspace)) * rr / 1000.0
    return {
        "model": "respiratory",
        "minute_ventilation_lpm": round(minute_vent, 2),
        "alveolar_ventilation_lpm": round(alveolar_vent, 2),
        "peak_pressure": round(float(paw[last].max()), 1),
        "tidal_volume": round(tidal_volume, 1),
        "waveform": _downsample(vol[last]),
        "pressure_waveform": _downsample(paw[last]),
        "note": "peak_pressure↑(저탄성/고저항) → 폐손상 위험; 폐포환기=분당환기−사강환기",
        "params": {"rr": rr, "tidal_volume": tidal_volume, "compliance": compliance,
                   "resistance": resistance, "deadspace": deadspace},
    }


def renal_pk(dose: float = 500.0, vd: float = 40.0, egfr: float = 90.0,
             renal_fraction: float = 0.8, cl_ref: float = 6.0, doses: int = 4,
             interval_h: float = 8.0, dt_h: float = 0.05) -> dict:
    """1구획 약동학 — eGFR 보정 클리어런스로 신기능별 약물 농도/축적 시뮬.
    dose(mg)·Vd(L)·eGFR(mL/min/1.73)·신배설분율 fe·기준 CL(L/h, eGFR≈90)·반복투여."""
    egfr = max(5.0, min(150.0, float(egfr)))
    # 클리어런스 = 비신장(고정) + 신장(eGFR 비례)
    cl = cl_ref * ((1.0 - renal_fraction) + renal_fraction * (egfr / 90.0))   # L/h
    ke = cl / max(vd, 1e-6)                                                     # 1/h
    half_life = round(0.693 / max(ke, 1e-6), 2)
    total_h = doses * interval_h
    n = int(total_h / dt_h)
    conc = np.zeros(n)                    # 혈장농도(mg/L)
    c = 0.0
    next_dose_i = 0
    for i in range(n):
        t = i * dt_h
        if next_dose_i < doses and t >= next_dose_i * interval_h:
            c += dose / max(vd, 1e-6)     # 순간 볼루스 흡수
            next_dose_i += 1
        conc[i] = c
        c -= ke * c * dt_h                 # 1차 소실
    trough = round(float(conc[int((doses - 1) * interval_h / dt_h):].min()), 2) if doses > 0 else 0.0
    _trapz = getattr(np, "trapezoid", None) or np.trapz   # numpy 2.x: trapezoid
    auc = round(float(_trapz(conc, dx=dt_h)), 1)
    return {
        "model": "renal_pk",
        "clearance_lph": round(cl, 2), "half_life_h": half_life,
        "peak_conc": round(float(conc.max()), 2), "trough_conc": trough,
        "auc_mg_h_l": auc,
        "accumulation": round(1.0 / (1.0 - np.exp(-ke * interval_h)), 2),  # 축적비
        "waveform": _downsample(conc, 250),
        "note": "eGFR↓ → 클리어런스↓·반감기↑·축적↑ → 용량/간격 조정 필요(신기능 약물조정)",
        "params": {"dose": dose, "vd": vd, "egfr": egfr, "renal_fraction": renal_fraction,
                   "cl_ref": cl_ref, "doses": doses, "interval_h": interval_h},
    }


def simulate(model: str, params: dict) -> dict:
    if model == "cardiac_ap":
        return fitzhugh_nagumo(
            stim_period=float(params.get("stim_period", 1.0)),
            stim_amp=float(params.get("stim_amp", 0.5)),
            duration=float(params.get("duration", 10.0)),
        )
    if model == "respiratory":
        return respiratory_0d(
            rr=float(params.get("rr", 14)), tidal_volume=float(params.get("tidal_volume", 500.0)),
            compliance=float(params.get("compliance", 50.0)), resistance=float(params.get("resistance", 5.0)),
            deadspace=float(params.get("deadspace", 150.0)),
        )
    if model == "renal_pk":
        return renal_pk(
            dose=float(params.get("dose", 500.0)), vd=float(params.get("vd", 40.0)),
            egfr=float(params.get("egfr", 90.0)), renal_fraction=float(params.get("renal_fraction", 0.8)),
            cl_ref=float(params.get("cl_ref", 6.0)), doses=int(params.get("doses", 4)),
            interval_h=float(params.get("interval_h", 8.0)),
        )
    return windkessel(
        hr=float(params.get("hr", 70)), stroke_volume=float(params.get("stroke_volume", 70.0)),
        R=float(params.get("R", 1.0)), C=float(params.get("C", 1.5)),
    )
