# 운영 트윈 확장(ICU/ER/OR) — 갭 분석 (Check)

> PDCA Phase: Check / 분석일: 2026-06-09 / gap-detector
> 정본: [Plan](../01-plan/features/ops-expand-icu-er-or.plan.md) · [ADR-001](../02-design/ADR-001-separate-twin-service.md)

## 점수
| 항목 | 점수 |
|------|:----:|
| Plan §2~§4 구현도 | 96% |
| ADR-001 + 하이브리드 PHI | 100% |
| 테스트 커버리지(ops) | 60% → 보강 |
| **Overall** | **94%** ✅ (90% 달성) |

## 구현 확인 (11개 기능 전부 실측 검증)
icu_bed 8·or_room 5·ops-summary 1 트윈 / KPI icu_occupancy 0.375·or_utilization 1.0·er_load(current8/total12) / 알림 NEWS2고위험·ER LEVEL_1 / metrics icu·er·or 게이지 / **ER DES 캘리브레이션(svc 120·도착 1.0 → 인력+2 시 대기 31.2→3.3분)** / 대시보드·3D ICU/OR.

**강점**: ADR-001 격리·읽기소비·**하이브리드 PHI(환자명·주호소 미저장, 식별자/집계만)** 100% 구조적 보장. 무영향(34컨테이너).

## 잔여 갭 → 보강
- 🔴 **P1 테스트**(해결): `test_ops_ingest.py`(_as_list·NEWS2 HIGH 필터·**PHI 미포함 단언**) + `test_calibration.py` er_staffing 케이스 추가.
- 🔵 P2 문서 드리프트(해결): Plan §7에 icu_bed/or_room 전용타입·ops-summary·중증도 ER알림 반영.
- 🟡 P3: er_wait=0은 테스트데이터(avgWait=0) 아티팩트(결함 아님) — 0 vs null 구분 표기 권장(차기).

## 범위 외(정상)
- 별도 design 문서 부재 = Plan→Do 의도. ICU/ER PHI 온디맨드 상세(환자처럼)는 차기.

## 결론
Plan §2~§4 전부 구현·검증, 94% 달성. P1 테스트 보강 완료로 ~97% 수준. report 진입 가능.
