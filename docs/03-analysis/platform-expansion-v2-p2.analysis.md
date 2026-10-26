# Gap Analysis: platform-expansion-v2-p2 — X4·X5·X6

> PDCA Check / 분석일: 2026-06-10 / gap-detector
> Design: [p2.design](../02-design/features/platform-expansion-v2-p2.design.md) · 구현: `b4a18c0`
> **Match Rate: 98%** — must-fix 0, 전 수용기준 통과(테스트), 140/140.

## 섹션별 판정 (요약)
| 영역 | 판정 |
|---|:---:|
| X4 모델·CRUD·디스패처(route·mute·dedup·escalation)·폴백·이력·메트릭 | ✅ Match |
| X4 관리 웹 페이지(§1.4) | 🟡 Missing(백엔드 완료, UI 후속) |
| X5 브리핑 빌더·cron(tz)·md/csv·역할게이트·대시보드 카드 | ✅ Match |
| X6 신규 시나리오 3종(or_capacity·er_surge[PACER ICU구속]·ward_transfer) | ✅ Match |
| X6b OR-Tools CP-SAT(워커 한정 import·NoOverlap·room_type·시간상한) | ✅ Match |
| X6 시나리오 라이브러리·compare(동일타입 422) | ✅ Match (compare 웹뷰 후속) |
| 설정 11종·alembic 0004(라운드트립)·메트릭·라우터 등록 | ✅ Match |
| 검증 9건(H1~3·M1~3·L1~3) 코드 반영 | ✅ 전부 확인 |

## 갭 목록
- 🔴 must-fix: **없음**
- 🟡 should-fix(웹 UI 후속, 백엔드 완료):
  - **G-P2-1**: 알림 라우팅 관리자 웹 페이지(`/alert-rules`) — API 완비, UI 미구현.
  - **G-P2-2**: 시나리오 A/B 비교 웹뷰 — `/scenarios/compare` API 완비, UI 미구현.
  - → P2 백엔드 범위 밖. 별도 웹 PR로 추적(브리핑 카드는 이미 출하되어 패턴 확립됨).
- 🔵 note(반영 완료):
  - **N1**: 설계 §3.1 H1의 "calibration or_* 분기 추가"는 stale — 워커가 P2 시나리오를 `run_p2_scenario`로 직접 라우팅(calibrate 우회). dead code 회피가 더 깔끔 → **설계 doc-sync 반영**.
  - **N2**: 브리핑 역할 게이트가 `{admin, clinician, doctor}` — `doctor`는 기존 코드 의사 역할 별칭(픽스처 `doctor_headers`). 간호 차단 유지 → 의도적, **설계 명시**.

## 결론
백엔드 구현이 반영된 설계와 충실히 일치(98%). 검증 9건 전부 코드 반영, 비PHI·무영향·워커 한정 import·관리자 게이트 불변식 충족, 140/140 테스트.
**≥90% → `/pdca report platform-expansion-v2-p2` 진행 가능.** 웹 UI 2건(G-P2-1/2)은 후속 PR.
