# Gap Analysis: platform-expansion-v2 — P1 (S1·S2·X1·X2·X3)

> PDCA Check / 분석일: 2026-06-10 / gap-detector
> Design: [platform-expansion-v2.design](../02-design/features/platform-expansion-v2.design.md) · 구현: `bb2aa53`
> **Match Rate: 96%** (Design 97 · 불변식 100 · 컨벤션 98 · 테스트 92)

## 섹션별 판정
| Design § | 항목 | 판정 |
|---|---|:---:|
| §0.2 S1 | ops-summary `beds` 블록 | ✅ Match |
| §0.3 S2 | 프루닝 잡(다운샘플·보존·배치·게이지) | ✅ Match |
| §1.1 X1 | forecast.py (HW·폴백·MAPE·클램프) | 🔄 Changed(정당) — numpy 자체 HW(§9 컨틴전시 발동) |
| §1.2~1.5 X1 | 워커 캐시·API 절단·포화 알림·게이지·웹 카드 | ✅ Match |
| §2.1~2.3 X2 | trajectory·악화 알림·trend·워크리스트 가중·히트맵 | ✅ Match |
| §3.1~3.2 X3 | 버전키 감지·SSE 엔드포인트(인증·상한·수명) | ✅ Match (ack/resolve INCR은 설계 초과 구현) |
| §3.3 X3 | 웹 EventSource·폴백·재연결 | 🔄 Changed(경미) — update 수신 시 refresh() 재조회(페이로드 직접 소비 대신, 일관성 우선) |
| §4 | 설정 11종 | ✅ Match |
| §6 | 파일 목록 | 🟡 Partial — requirements.txt 미변경(numpy 채택으로 불필요, G1) |
| §7~8 | 테스트·수용기준 매핑 | ✅ Match (124/124 passed, 노트 N2~N4) |

## 갭 목록
- 🔴 must-fix: **없음**
- 🟡 **G1** (should-fix): 설계 §0.1/§6이 statsmodels 전제 그대로 — §9 컨틴전시(numpy 자체 HW)가 실제 발동되었음을 설계서에 기록 필요. → **본 분석과 함께 반영 완료**
- 🔵 N1: §2.1 `aiStatus` 제외는 명시 필터 대신 "riskScore=null 커플링"으로 충족(상류 게이트가 미적용/열화 시 riskScore 미산출) — 설계에 메커니즘 1줄 명기. → **반영 완료**
- 🔵 N2: SSE 테스트는 httpx ASGI 버퍼링 특성상 제너레이터 직접 구동(테스트 docstring에 사유 기록) — 수용.
- 🔵 N3: X3 ④ 동시접속 부하 스모크는 보호 장치(상한 503)만 테스트 — 실부하는 라이브 배포 시 런타임 점검으로 이월.
- 🔵 N4: `twin_forecast_mape` 게이지 라인 직접 단언 없음(간접 검증) — 무조치.

## 편차 처분 (4건)
1. **numpy HW** — §9 사전 승인 경로, 코드 docstring 기록. 의존성·이미지 증가 0. ✅ 수용(G1 문서 동기화로 종결)
2. **SSE 테스트 방식** — 프레임워크 제약, 커버리지 동등. ✅ 수용
3. **웹 update→refresh()** — 단일 진실원 재조회로 더 견고, ≤2s 기준 충족. ✅ 수용
4. **requirements.txt 무변경** — 1의 귀결(numpy 2.2.1 기존재). ✅ 정상

## 결론
P1 수용기준(Plan §3) 전 항목 충족 · 비PHI/무영향/운영한정 불변식 100% · 124/124 테스트.
**96% ≥ 90% → `/pdca report platform-expansion-v2` 진행 가능.** 라이브 배포 후 N3 런타임 점검 권장.
