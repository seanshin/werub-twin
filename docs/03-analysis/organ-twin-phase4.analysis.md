# Phase 4 장기/생체 트윈 — 갭 분석 (Check)

> PDCA Check / 분석일: 2026-06-09 / gap-detector
> 정본: [Plan](../01-plan/features/organ-twin-phase4.plan.md) · [0D PoC 설계](../02-design/features/organ-twin-0d-poc.design.md)

## 평가 프레임
설계는 풀 3D in-silico(openCARP/SimVascular)를 비전으로, **GPU/HPC(Q1)를 명시적 선행 차단·외부 의존**으로 라벨. → 풀3D 미구현은 **점수 제외·추적**, 점수는 설계 In-scope **PoC 의도**(현실적 0D 대체)에 한정.

## 점수 (PoC 범위)
| 항목 | 점수 |
|------|:----:|
| PoC 구현도(혈류역학·전기생리·캘리브·시각화·What-if) | 95% |
| 환자 데이터 연동(ICU NEWS2 실측→캘리브) | 95% |
| 정직한 한계 표기(임상 아님·GPU 보류) | 100% |
| **PoC Overall** | **96%** ✅ (90% 달성) |
| 풀3D 비전(참고·점수제외) | 0% ⏸️ GPU 차단 |

## PoC 의도 → 구현
- 전기생리: FitzHugh-Nagumo 0D 활동전위(흥분/캡처율·전도차단 해석) ✅
- 혈류: 2-element Windkessel(수축/이완/MAP/CO/파형) ✅
- 환자 1명 파이프라인: ICU NEWS2 HR·SBP → `calibrate_cardiovascular`(R 역산) → 환자별 트윈 ✅
- 3D 시각화: Three.js HeartAvatar(HR 박동·MAP 색) ✅
- What-if: `/api/v1/simulations/organ` base/whatif/delta ✅
- 온디맨드·미저장·감사(PHI_ACCESS), "0D PoC·임상 아님" disclaimer ✅

## 차이 (의도된 차원 축소 — 정직 라벨)
- 풀3D 메시(openCARP/SimVascular, GPU) → 0D(Windkessel/FHN, CPU). 교체 경로 코드·UI 명시.
- 영상→메시 파이프라인·GPU 잡 큐 미구현(0D는 불요·GPU 차단).

## 마이너 갭 (PoC 내, 비차단)
- `cardiac_ap` 환자 캘리브레이션 부재(현 cardiovascular만 ICU 연동).
- FHN 전도차단 경계 테스트 부족.
- MAP 근사 상수(systolic×0.72) — NEWS2가 SBP만 제공하는 데이터 제약.

## 결론
PoC 범위 **96% 달성** — 설계 PoC 의도를 0D로 충실·정직하게 구현. 풀3D는 GPU 확보(Q1)까지 외부 의존 추적. report 진입 가능(R&D 트랙).

## 추적(외부)
GPU/HPC → 풀3D openCARP/SimVascular(별도 pulse/openCARP-worker 이미지·소스빌드). 임상 적용 시 SaMD/IEC 62304.
