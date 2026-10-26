# Design: Phase 4 — 0D 생체 트윈 PoC (GPU 차단 하의 현실 트랙)

> PDCA Design / 작성: 2026-06-09 / 정본: [Phase4 Plan](../../01-plan/features/organ-twin-phase4.plan.md)
> 비전(풀3D openCARP/SimVascular)은 **GPU 선행 차단**. 본 문서는 GPU 없이 가능한 **0D 축소차원 PoC** 트랙을 정본화(비전 plan과 현실 code의 추적성 명확화).

## 1. 목적
GPU 확보 전까지, 환자 데이터로 구동되는 **CPU 0D 생체 시뮬레이션**으로 장기/생체 트윈 개념을 실증. 풀3D 확보 시 동일 파이프라인(입력→연산→지표→시각화)에 엔진만 교체.

## 2. 모델 (검증 가능한 축소차원)
| 모델 | 구현 | 출력 |
|------|------|------|
| 심혈관 혈류역학 | **2-element Windkessel**(`sim/organ.py windkessel`) | 수축/이완/MAP·CO·동맥압 파형 |
| 심장 전기생리 | **FitzHugh-Nagumo 0D**(`fitzhugh_nagumo`) | 활동전위 파형·흥분/캡처율(전도차단 해석) |

## 3. 환자 연동 (하이브리드 PHI)
- ICU NEWS2 실측 HR·SBP → `calibrate_cardiovascular(hr, systolic)`: 추정 MAP(systolic×0.72)·CO로 **체혈관저항 R 역산** → 환자별 트윈.
- `GET /api/v1/organ/icu` — 온디맨드·미저장·감사(PHI_ACCESS). 카드/파형은 비PHI 파생.

## 4. 인터페이스
- `POST /api/v1/simulations/organ {model, params, whatif}` → base/whatif/delta.
- `/organ` 페이지: 파형 SVG + 슬라이더 + What-if + ICU 환자 캘리브레이션 + **3D HeartAvatar**(Three.js, HR 박동·MAP 색).

## 5. 한계·거버넌스 (정직 표기)
- ⚠️ **0D 축소모델·교육/개념검증용 — 임상 사용 아님**(UI·docstring 고정 disclaimer).
- MAP 근사 상수는 NEWS2가 SBP만 제공하는 데이터 제약.
- 풀3D(공간 전파·메시·CFD)는 표현 불가 → GPU 트랙.

## 6. 풀3D 교체 경로 (GPU 확보 후)
입력(PACS 영상·ECG) → **영상→메시**(3D Slicer/biv-me) → **openCARP/MonoAlg3D**(EP)·**SimVascular**(CFD) GPU 잡 → 지표 → 동일 트윈 상태·3D 뷰. 0D 인터페이스(`/simulations/organ`·트윈 상태) 유지하며 연산 백엔드만 교체.

## 7. 갭분석
[organ-twin-phase4.analysis](../../03-analysis/organ-twin-phase4.analysis.md) — PoC 범위 96% 달성.
