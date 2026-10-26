# 성능·UX 강화 기획서 (Performance & UX Enhancement Plan)

> ✅ **완결(v1.20.78)·이후 현황 추기(2026-09-03·v1.20.86)**: 본문 카드 수(8~9종)·실측(§8 39콜)은 **작성 시점
> 스냅샷**. 이후 GBS(v1.20.83)·BISAP(v1.20.85) 추가로 위험카드 번들은 **10종**이 됐고 신규 카드도 동일하게
> 번들 프리로드+개별 폴백 패턴을 따른다(카드당 번들 내 HIS 증가는 메모 공유로 소폭).
>
> 작성 2026-08-26 (v1.20.74 기준 · 854 passed · vitest 74 · prod=v1.20.72). 목적: 위험엔진 확장(v1.20.10~73)으로
> 누적된 **차트 성능 부채(HIS 호출량·탭 재로드)**와 **UX 부채(카드 나열·임상 입력 부재·로딩 체감)**를
> 측정 우선 원칙으로 해소. 정합: [[project-perf-learnings]] 원칙 · [ux-medical-record-redesign](ux-medical-record-redesign.plan.md) ·
> [enhancement-plan-2026-07](../enhancement-plan-2026-07.md)(완결성 트랙·A는 v1.20.36~74 완료) · [model-catalog](../../02-design/model-catalog.md).

## 0. 원칙 (기존 학습의 구속 — 위반 시 되돌림 이력 있음)

1. **측정 우선**: 정적 분석 추정은 v1.18.1에서 두 번 반증됨. 모든 최적화는 **선측정→가설→실측 게이트** 통과 시에만 채택.
2. **PHI 캐싱 금지**: 서버 캐시는 비PHI 집계만(cache.py). PHI 온디맨드 경로는 캐싱 불가 — 단, **브라우저 세션 메모리 내 상태 유지(React state)와 요청 순서 제한(limitedFetch)은 저장이 아니므로 허용**(v1.20.35 확립 패턴).
3. **교차요청 병렬 > 단일요청 통합**(B1 교훈): 왕복 수 감소가 곧 지연 감소가 아님(직렬 223ms vs 3-병렬 95ms). 통합은 **지연이 아니라 HIS rate-limit(≈600/min) 압력 절감이 목적일 때만**, 실측 게이트로 검토.
4. **부하테스트는 DB-bound 엔드포인트만**(`/alerts`·`/kpi/*`·`/metrics`): HIS-bound 엔드포인트 연타는 프로덕션 HIS 과부하·서킷 트립으로 측정 무효.
5. **FHIR 호출 예산**: 신규 카드/기능은 차트당 HIS 호출량을 선형 증가시킴 — 추가 시 예산 검토(v1.20.34 429 사태 교훈).
6. **스트랭글러 + 즉시 진입점**: 새 화면·개선은 기존 네비에 즉시 연결(v1.18.0 "체감 안 됨" 교훈).

## 1. 현황 구조 실측 베이스라인 (2026-08-26 코드 기준)

### 1.1 차트 로드 경로
- **셸**(`/patient/[id]/chart`): 3-병렬(`overview`·`early-warning`·`risk-projection`) — B1 교훈 반영 완료, 유지.
- **탭**: 12탭 **조건부 렌더**(`tab === "risk" ? … : …`) → 활성 탭만 마운트(초기 로드는 가벼움 ✅) — 그러나
  **탭 전환 시 언마운트 → 재방문마다 전체 refetch**(❗ §2 P2). TwinVizTab만 dynamic import.
- **위험평가 탭**: 카드 9종(afib·inpatient·caprini·pneumonia·pe·pe-severity·dvt·liver + 상단 CVD/신장) 각자
  1 fetch → 백엔드 카드 엔드포인트당 **HIS 호출 2~5회**(Patient·Condition·Observation·twin_vitals·SMART obs/proc)
  → **탭 1회 오픈 ≈ HIS 25~35회**. limitedFetch(동시 4)로 버스트만 완화, 총량은 그대로.
- **429 방어(현행)**: 서버 `_authed_get` 백오프(최대 2회·상한 2s) + 브라우저 동시성 4. 정상 동작 중이나
  카드가 늘수록(9종, v1.20.73 +1) 총량 압력 증가 추세.

### 1.2 관측 공백 (P0의 근거)
- **엔드포인트별 서버 지연(p50/p95)·HIS 호출 수 계측 없음** — main.py에 타이밍 미들웨어 부재, `/metrics`는
  캐시 적중·감사 이상 등만. 지금은 "어느 카드가 느린가"를 숫자로 말할 수 없다.
- 프론트 체감 지표(FCP/탭 전환 시간) 미측정.

### 1.3 UX 갭 (화면 검토)
- **임상 입력 UI 부재**: 카드 백엔드는 오버라이드 query 파라미터(착란·트로포닌/RV·혈역학·Wells 임상 항목·
  Caprini factors 등)를 완비했으나 **화면에 입력 수단이 없음** — 자동감지 값만 표시, 임상의 정정 불가(❗최대 UX 갭).
- **카드 세로 나열**: 위험평가 탭이 고위험/저위험 구분 없이 고정 순서 — 스크롤 부담·우선순위 불명.
- **로딩 체감**: 카드별 Skeleton은 있으나 표시 순서가 네트워크 순서(임의) — 중요 카드 우선 없음.
- consent_required가 카드마다 개별 반복 표시(일괄 안내 없음).

## 2. 성능 트랙 (P0 → P3, 순서 고정)

### P0. 계측 신설 — 선측정 (0.5~1일) ★선행 필수
- **서버**: ASGI 미들웨어로 요청 지연 기록 + `HISClient` 요청스코프 **HIS 호출 카운터**(contextvar) →
  응답 헤더 `X-Twin-Duration-Ms`/`X-Twin-His-Calls`(내부용) + **비PHI 집계**(엔드포인트별 count·p50/p95·HIS 호출 합)를
  `/metrics`에 노출(경로 템플릿 단위 집계 — 환자 ID 미포함이라 PHI 무관, 기존 metrics 5s 캐시에 편승).
- **수용 기준**: 차트 1회 오픈의 실측 HIS 호출 총량·카드별 p95가 숫자로 나옴. §1.1의 "≈25~35회" 추정을 실측 대체.
- 부하테스트 재실행(DB-bound 4종·동시성 1/5/10/20/50)으로 v1.18.1 캐시 회귀 여부 확인.

### P1. HIS 호출 총량 절감 — 실측 게이트 (1~2일)
P0 실측으로 상위 소비처 확정 후, 아래 후보를 **각각 A/B 실측**(총 HIS 호출·p95·429율):
- **P1a 카드 데이터 재사용(프론트)**: 카드 9종이 각자 백엔드에서 같은 Patient/Condition을 다시 가져옴 →
  RiskTab이 **한 번 받은 응답을 세션 메모리(React context)로 카드에 공급**할 수는 없음(카드별 엔드포인트가 자체
  소싱). → 실효 경로는 P1b/P2.
- **P1b 위험카드 번들 엔드포인트** `/patients/{id}/risk-cards`(신규·스트랭글러): Patient·Condition·Observation·
  twin_vitals·SMART 소스를 **1회 수집 후 9점수 서버 계산**(각 risk/*.py 순수함수 재사용 — 계산은 ms 단위라 직렬
  무해). 기대: HIS 호출 25~35 → **5~7회(≈80%↓)**. ⚠B1 상충 검토: B1은 "지연 목적 통합"의 반증 — 본 건은
  **총량(429 압력) 목적**이며 지연도 카드 9회 왕복(limitedFetch 큐잉 포함)보다 빠를 가능성이 높다 → **실측 게이트**
  (느리면 미채택·기존 카드 엔드포인트는 오버라이드 재계산용으로 유지 = 스트랭글러). 응답은 온디맨드·미저장(캐싱 아님).
- **P1c limitedFetch 적응화**: 429/502 감지 시 동시성 4→2 일시 강하 + 지수 회복(소폭·P1b 채택 시 불요 가능).

### P2. 탭 재방문 refetch 제거 — keep-mounted (0.5일)
- 조건부 렌더 → **마운트 유지 + `display:none`**(방문한 탭만 lazy-mount, 이후 유지). 탭 왕복 시 재호출 0.
- PHI 저장 아님(세션 메모리 React state — limitedFetch와 동일한 허용 클래스). 새로고침 시 자연 소멸.
- 명시적 갱신은 각 탭의 기존 재시도/새로고침 버튼 + 셸 "↻ 갱신"(전 탭 상태 초기화) 추가.
- **기대 효과**: 실사용 세션에서 HIS 호출 총량 대폭↓(탭 왕복이 일상 동선) + 탭 전환 체감 즉시화. P0 계측으로 전후 비교.

### P3. 프론트 번들·렌더 (0.5일·저위험)
- 나머지 무거운 탭(Imaging·Trend·Cds) dynamic import 확대 · `next build` 번들 분석 기록.
- 3D(PatientAvatar)는 기존 `.tw-3d-optional` 유지. Lighthouse(모바일) 전후 점수 기록.

**비채택(재제안 금지 재확인)**: 셸 3-병렬의 재통합(B1 되돌림 이력) · PHI 서버 캐싱 · HIS-bound 부하테스트.

## 3. UX 트랙 (U1 → U4)

### U1. 임상 입력(오버라이드) UI — 최대 갭 (1.5~2일) ★
- **공통 패턴 `ClinicalInputs`**(components/chart): 카드 하단 접이식 "✎ 임상 입력" — 백엔드가 이미 받는
  query 오버라이드를 폼으로 노출(불리언 토글·수치 입력), 적용 시 해당 카드만 재fetch(query 부착).
- 우선 적용(입력 의존도 순): **PeSeverityCard**(트로포닌·RV·혈역학 D/E — 미입력 시 서브분류 미정) →
  Wells PE/DVT(임상 징후) → CURB-65(착란) → Caprini(factors) → Child-Pugh(복수·뇌증) → AWOL/HAS-BLED.
- 원칙: 입력값은 **미저장·해당 조회에만 반영**(온디맨드 원칙 유지·화면에 "이번 조회에만 적용" 명시) ·
  자동감지값을 초기값으로 표시(정정 모델) · 입력 여부를 카드에 배지(▢가정→✎입력 티어 전환).
- 검증: vitest(폼→query 직렬화·초기값 매핑) + 카드별 1 시나리오.

### U2. 위험평가 탭 정보 구조 (1일)
- **위험 밴드 요약 보드**(탭 상단): 기존 `reportBand` 수집값(카드 9종 밴드)을 한 줄 그리드로 — 클릭 시 해당
  존 앵커 스크롤(기존 zone-* 앵커·신체지도 내비 재사용). 고위험 카드가 화면 밖에 있어도 즉시 인지.
- **우선순위 정렬(선택)**: high 밴드 존을 상단으로 재배열하는 토글(기본은 고정 순서 유지 — 위치 기억성 보존).
- consent_required **일괄 배너**: 활력 동의 부재 시 탭 상단 1회 안내(카드별 반복 축소·기존 카드 표시는 유지).

### U3. 로딩 체감·표시 순서 (0.5일)
- limitedFetch에 **우선순위 힌트**(뷰포트 근접 카드 먼저 — IntersectionObserver로 지연 시작): 화면 밖 카드가
  대역을 선점해 첫 화면이 늦는 문제 방지. P1b(번들) 채택 시 단일 로드라 자연 해소 — P1 결과 후 착수 판단.
- Skeleton 높이를 카드 실측 높이에 근사(레이아웃 점프 축소).

### U4. 오류·degraded 일관화 (0.5일)
- 429/502 시 카드 공통 "일시 혼잡 — 재시도" 상태(현행 일부 카드 null 렌더 → 사라짐) — **실패 카드가 보이게**.
- `hypotensionUnclassified`·"서브분류 미정"류 **입력 요구 상태를 U1 폼 열기 버튼과 연결**(문제 인지→즉시 해결 동선).

## 4. 실행 순서·공수 (총 ~6~8일, 각 단계 독립 릴리즈)

| 순서 | 항목 | 공수 | 게이트 |
|---|---|---|---|
| 1 | P0 계측 | 0.5~1일 | — (선행 필수) |
| 2 | P2 keep-mounted | 0.5일 | P0 전후 실측 |
| 3 | U1 임상 입력 | 1.5~2일 | — |
| 4 | P1b 번들 A/B | 1~2일 | **실측 게이트**(느리면 미채택) |
| 5 | U2+U4 | 1.5일 | — |
| 6 | P3+U3 | 1일 | P1 결과 반영 |

## 5. 검증 계획

- **성능**: P0 지표(엔드포인트 p50/p95·HIS 호출 총량·429율)를 각 단계 전후 기록(본 문서에 추기).
  부하테스트는 DB-bound 4종만(§0-4). 프론트는 Lighthouse + 탭 전환 체감(수동 스톱워치 3회 중앙값).
- **회귀**: 854 passed·vitest·tsc·next build 유지 + P0 계측 자체 테스트 + U1 폼 vitest.
- **가드레일**: PHI 캐싱 금지 준수 검토를 각 PR 설명에 명시(비PHI 집계·세션 메모리·순서 제한만 사용) ·
  모델/점수 로직 무변경(위험 수치 결과 불변 — 카드 응답 스냅샷 비교).

## 6. 리스크

| 리스크 | 완화 |
|---|---|
| P1b가 B1처럼 더 느림 | 실측 게이트·스트랭글러(기존 엔드포인트 유지)·미채택 시 문서화 |
| keep-mounted로 stale 표시 | 탭 헤더에 조회시각 배지 + 셸 ↻ 갱신 · 새로고침 시 초기화 |
| U1 입력값 오해(저장으로 착각) | "이번 조회에만 적용·기록 저장 아님" 마이크로카피 고정 |
| 계측의 PHI 유출 | 경로 템플릿 단위 집계만(환자 ID 미포함)·로그 스크럽 기존 정책 적용 |

## 7. 비범위 (재제안 금지 항목 준수)

DB 백업/복구(운영 백로그 보류) · 실데이터 전환 · PHI 서버 캐싱 · 셸 호출 재통합(B1) ·
HIS-bound 부하테스트 · 신규 임상 도메인 확장(본 건은 성능·UX 한정).

## 8. 진행 로그 (단계별 추기)

- **2026-08-26 · v1.20.75 — P0+P2+U1(1차)+U4(부분) 출하**:
  - ✅ **P0 계측**: `twin/telemetry.py`(contextvar HIS 호출 카운터 + 라우트 템플릿별 count·p50/p95 ring buffer 200)
    + main.py 미들웨어(`X-Twin-Duration-Ms`/`X-Twin-His-Calls` 헤더) + `HISClient._authed_get`·`smart_fhir_search` 훅
    + `/metrics`에 `twin_http_requests_total`·`twin_http_request_duration_ms{quantile}`·`twin_http_his_calls_total` 노출.
    PHI 경계 준수(미매칭 경로는 `<unmatched>`·환자 ID 라벨 미포함 테스트 고정). 테스트 4.
  - ✅ **P2 keep-mounted**: 차트 12탭 조건부 렌더 → 방문 탭 마운트 유지(`display:none`) — 재방문 refetch 0.
    셸에 "조회 HH:MM" 배지 + "↻ 갱신"(epoch key 교체로 방문 탭 상태 초기화 + 셸 재조회).
  - ✅ **U1 임상 입력(1차)**: 공통 `ClinicalInputs`(bool 3상태[자동/예/아니오]·number·"이번 조회에만 적용·기록
    저장 아님" 마이크로카피·자동감지값 표시·`buildQuery` 순수함수) → **PeSeverityCard(17필드: 혈역학 D/E·트로포닌·
    RV·증상·병력·활력)·PeRiskCard(7)·DvtRiskCard(10)·PneumoniaRiskCard(6)** 배선. vitest 4.
  - ✅ **U4(부분)**: `CardError`(실패 카드 가시화 — "일시 혼잡"+재시도 버튼) — 위 4카드 적용(기존 null 렌더 대체).
  - 잔여: U1 2차(Caprini factors·Child-Pugh 복수/뇌증·AWOL/HAS-BLED) · U2(밴드 요약 보드·동의 일괄 배너) ·
    U3 · P1b(A/B — **prod 배포 후 P0 실측 데이터 확보가 선행**) · P3. 검증: 858 passed(+4)·vitest 78(+4)·tsc·build ok.
- **2026-08-26 · v1.20.76 — U1 2차 + U2 + P3 출하(트랙 2차)**:
  - ✅ **U1 2차(전 위험카드 완결)**: `ClinicalInputs`에 `choice` 타입(Child-Pugh 복수/뇌증 등급 select) +
    `csv` 필드(Caprini factors — 합집합 semantics라 '예'만 표현·추가 전용) 확장 → **AfibRiskCard(10)·
    InpatientRiskCard(Padua/AWOL 7)·CapriniRiskCard(BMI+factors 21)·LiverRiskCard(검사 7+등급 2+투석)** 배선.
    8개 위험 카드 전부 임상 입력 폼 + `CardError`(U4) 적용 완료.
  - ✅ **U2**: 밴드 요약 보드는 **기존 ZoneNav+BodyMap(v1.20.27~28)이 이미 충족** 확인(존별 최고위험 색·클릭 내비)
    → 신규 구현 대신 유지. 잔여였던 **동의 일괄 배너** 구현: 셸 early-warning `consent_required`를 RiskTab에
    전달 → 탭 상단 1회 배너("활력 자동입력 전 카드 비활성 — ✎ 임상 입력으로 직접 입력 가능").
  - ✅ **P3**: ImagingTab·TrendTab·CdsTab dynamic import(진입 시 로드·Skeleton) — TwinVizTab 패턴 확대.
  - 잔여: U3(뷰포트 우선 로딩 — P1b 판정 후) · **P1b(prod 배포+P0 실측 선행)**. 검증: 858 passed·vitest 79(+1)·tsc·build ok.
- **2026-08-26 · prod 배포(v1.20.73~76)** — deploy.sh --web 실행·`/health/deps` all_ok=true·fhirValidator=true·
  서킷 전부 closed·openapi 1.20.76 확인.
- **2026-08-26 · ★P0 실측 베이스라인(prod·실환자 1건·차트 1회 오픈 등가)**:
  | 엔드포인트 | dur | HIS콜 | | 엔드포인트 | dur | HIS콜 |
  |---|---|---|---|---|---|---|
  | overview | 543ms | 5 | | pneumonia-risk | 156ms | 5 |
  | early-warning | 308ms | 1 | | pe-risk | 65ms | 3 |
  | risk-projection | 81ms | 3 | | pe-severity | 111ms | 4 |
  | afib-risk | 127ms | 5 | | dvt-risk | 32ms | 1 |
  | inpatient-risk | 86ms | 3 | | liver-risk | 127ms | 4 |
  | caprini-risk | 210ms | 5 | | | | |
  **합계: 차트 1회 = HIS 39콜**(셸 3종 9 + 위험탭 카드 8종 **30콜**·직렬 합 ~914ms). §1.1 추정(25~35) 실측 확정.
- **2026-08-26 · v1.20.77 — P1b 구현(A/B 대상)**: `HISClient` **요청스코프 메모** `request_memo()`(contextvar·
  with 수명·PHI 저장 아님·메모 히트는 P0 계측 미집계) + `GET /patients/{id}/risk-cards` 번들(기존 카드 함수
  8종을 메모 안에서 호출 — 계산 로직 중복 0·카드별 실패 null+errors 격리·오버라이드는 개별 엔드포인트 유지
  = 스트랭글러). 테스트 5(중복 제거·무메모 무회귀·수명·번들 8섹션·격리). A/B 실측은 배포 후 §8에 추기.
- **2026-08-26 · ★P1b A/B 실측(prod v1.20.77) → 판정: 채택**:
  | 방식 | HIS 호출 | 지연(벽시계) |
  |---|---|---|
  | 개별 8카드 · 병렬4(limitedFetch 모사) | **30콜** | 416~597ms |
  | **번들 `/risk-cards`(요청스코프 메모)** | **7콜(77%↓)** | 332~786ms(3회) |
  지연 동급(수백 ms 오버랩) + HIS 총량 77% 절감(429 압력 해소가 목적) → **채택**. B1 교훈과 비상충
  확인(B1=지연 목적 통합의 반증·본 건=총량 목적·지연 비악화 실측).
- **2026-08-26 · v1.20.78 — P1b 프론트 전환(채택 반영)**: RiskTab이 번들 1회 프리로드(`bundle` 상태 —
  로딩 중 카드 렌더 보류[개별 조기 발사 방지]·실패 시 null→**개별 fetch 폴백**[스트랭글러 안전망]) →
  8카드에 `preloaded` prop 공급. 카드는 프리로드 소비하되 **임상 입력(q) 적용·재시도 시 개별 엔드포인트
  재조회**(오버라이드 경로 불변). 위험탭 오픈 = HIS 30콜 → **7콜**. U3(뷰포트 우선 로딩)은 번들 채택으로
  **자연 해소(단일 로드) — 종결**. 트랙 전 항목 완료.

---
*채택/미채택·실측 수치는 본 문서에 단계별 추기한다. 신규 컴포넌트는 ux-redesign 규약(출처 시각언어·6상태·
ReferenceTable 패턴) 준수, 신규 모듈은 [model-catalog](../../02-design/model-catalog.md) 등재 규칙(CI) 적용.*
