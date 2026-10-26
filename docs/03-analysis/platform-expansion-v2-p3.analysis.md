# Gap Analysis: platform-expansion-v2-p3 — X9·X7·X8

> PDCA Check / 분석일: 2026-06-11 / gap-detector
> Design: [p3.design](../02-design/features/platform-expansion-v2-p3.design.md) · 구현: `a43e78e`
> **Match Rate: 98%** — must-fix 0, 검증 6건(F1~F5·go/no-go) 전부 코드 확인, 156/156.

## 섹션별 판정 (요약)
| 영역 | 판정 |
|---|:---:|
| X9 분석기(burst·volume·offhours)·화이트리스트·DB집계 비PHI | ✅ Match |
| X9 audit_anomaly 알림·F3 관리자 채널 강제(blocked_channel)·/anomalies·워커 5분잡·메트릭 | ✅ Match |
| X7 팀 ns(scope=team·dept 경계)·교차격리·F4 업로더만 삭제 | ✅ Match |
| X7 evidence(비PHI 키워드·opt-in·캐시)·SBAR 근거 부착·식별자 미전송 | ✅ Match |
| X8 고장률 가중·availability KPI(한계 명시)·maint_schedule·무회귀 | ✅ Match |
| 설정·메트릭·허용목록 | ✅ Match |
| 웹 UI(X9 카드·SBAR 근거 표시) | 🟡 Note(백엔드 완료, 후속 웹 PR) |

## 검증 6건 코드 확인
| 항목 | 코드 | 테스트 |
|---|---|---|
| F1 resource 입도 Patient/{id} | `count(distinct resource)` PHI_ACCESS | burst 시드 distinct Patient/{id} |
| F2 DB집계만(비materialize) | actor·count만 반환 | `"Patient/secret" not in json` 단언 |
| F3 관리자 채널 코드 강제 | `alert_dispatch` blocked_channel·continue | `blocked_channel==1, sent==0` |
| F4 교차 actor 삭제 403 | knowledge owner≠→403 | 같은 팀 타인 403, 업로더 200 |
| F5 evidence off→AI 미호출 | `if evidence:` + `evidence_enabled` | SENTINEL 불변 단언 |
| X7 go/no-go 게이트 | 설계 §2.3 문서 항목 | HANDOFF #6 추적 |

## X8 정직한 한정 (확인)
사용/가동 필드 위조 없음 — ① 고장률 가중 ② 상태비율 가용성 ③ maint What-if. KPI meta에 "가동시간 아님 — HIS 사용/가동 필드 부재" 명시. HANDOFF #5 추적.

## 갭 목록
- 🔴 must-fix: **없음**
- 🟡 note: 웹 UI 2건(X9 이상탐지 카드·SBAR 근거 표시) 후속 웹 PR(백엔드 attach point 완료: `/audit/anomalies`·`handoff?evidence=true`).
- 🔵 정정: 신규 테스트 수 **16건(7/5/4)** — 156 총계와 정합(140+16).

## 결론
설계-구현 충실 일치(98%). 검증 6건 전부 코드 반영, 비PHI·무영향·관리자/팀 격리·정직한 데이터 한계 충족, 156/156.
**≥90% → `/pdca report platform-expansion-v2-p3` 진행 가능.** 외부 추적 2건(HANDOFF #5 X8 필드·#6 X7 AI 팀 ns).
