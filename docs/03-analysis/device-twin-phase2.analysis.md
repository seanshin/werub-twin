# Phase 2 기기 트윈 — 갭 분석 (Check)

> PDCA Phase: Check / 분석일: 2026-06-08 / gap-detector
> 정본: [Design](../02-design/features/device-twin-phase2.design.md), [Plan](../01-plan/features/device-twin-phase2.plan.md), [ADR-001](../02-design/ADR-001-separate-twin-service.md)

## 점수
| 항목 | 점수 |
|------|:----:|
| Design Match | 95% |
| ADR-001 준수 | 100% |
| Convention | 96% |
| Test Coverage | 70% ⚠️ |
| **Overall** | **94%** ✅ (90% 달성) |

## 구현 확인 (실측 정합)
- device 트윈(device.v1, twins 재사용·마이그레이션 없음), equipment 인제스트(방어 매핑), 룰 PdM(점검기한/정비주기/고장이력/상태), KPI(/devices 3종), worker 스케줄 — 모두 구현.
- ADR-001 3원칙(분리·읽기소비·무영향) 100%. 병상37 무영향 + 기기12 = 49 트윈.
- PdM 정합: CT 점검기한초과(6/1) → risk 0.65 high/overdue. compliance 0.583 = 1−5/12. 테스트 11건 통과.

## 잔여 갭
- 🔴 **P1: equipment 인제스트 매핑 테스트 부재** — `_maintenance_summary`(고장힌트/최신정비일), `_parse_dt`, `_as_list`, 목록↔상세 병합. 기능 결함 아닌 회귀 안전망 공백. 추가 시 ~97%.
- 🔵 KPI `utilization`(설계) → `status_distribution`(구현): IoT(Q2) 미확보로 정당 연기 → 문서 동기화.
- 🟡 design §3에 name/assetNumber 반영(구현 우위) → 문서 동기화.

## 범위 외(정상)
- 실시간 IoT(Q2), ML RUL(Q3), 정비 스케줄 What-if(설계 "선택"), AI 장비모델(Q3) → 차기.

## Act
- P1 매핑 테스트 추가 + 문서 동기화(§3/§6) → 97% 목표. (아래 로그)
