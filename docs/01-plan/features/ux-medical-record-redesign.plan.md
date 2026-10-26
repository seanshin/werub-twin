# 의무기록형 UX 전면 개편 기획서 — Chart-First Patient Record Redesign

> 작성: 2026-06-22 · **상태: P1 기획(Plan) · 미착수** · 선행: [expansion-roadmap-2026-06](../expansion-roadmap-2026-06.md) · [00-TECH-FOUNDATIONS](../../00-TECH-FOUNDATIONS.md)
> **상세 UI/UX 설계(보완본)**: [ux-medical-record-redesign.design.md](../../02-design/features/ux-medical-record-redesign.design.md) — 컴포넌트 해부·상태 매트릭스·마이크로카피·풀-피델리티 와이어프레임·페르소나 시나리오·접근성.
> 원칙: **의무기록(POMR)을 골격으로, 디지털 트윈의 AI·파생 데이터를 "차트 위 주석(annotation)"으로 명확히 플래깅한다.** 임상의의 기존 멘탈 모델(종이/EMR 차트) 위에 트윈을 얹어 채택 마찰을 제거한다. 무회귀·무의존(백엔드 API 불변, 프론트만 재구성).
>
> **검토·보완 이력(2026-06-22)**: 기획서를 자체 검토한 결과 altitude(무엇·왜)는 충족하나 **구현 픽셀 명세(어떻게 그리는가)가 부재** — 컴포넌트 props/상태, 상태 처리 매트릭스(로딩/빈/동의게이트/에러/신선도), 실제 마이크로카피, 주석 와이어프레임, 사용자 시나리오, 접근성(키맵·대비·색맹), 전체 디자인 토큰(타이포/간격/모션). 이를 위 **상세 설계서(02-design)** 로 분리·심화함(기획서는 계획 altitude 유지). 두 문서로 P0 착수 가능.

---

## 1. 배경 · 문제정의

### 1.1 현 UX 진단 (실측)
현 `twin-web`은 11개 라우트(대시보드·환자360·영상·장기·3D·지식·페르소나·신세아·감사·알림규칙·로그인)로 구성. 백엔드는 46+ 엔드포인트로 임상 데이터(인적·활력·검사·위험·영상·알림·서사)를 모두 제공하나, **프론트가 이를 임상 워크플로우가 아니라 "기능 나열"로 노출**한다.

**강점(유지)**: 위험 색상언어(고=적·중=황·저=녹)·실시간 SSE·감사 우선(AI 파생 전부 플래깅)·동의 게이트·종단 추세 차트.

**약점(개편 대상)**:
| # | 약점 | 임상적 영향 |
|---|---|---|
| W1 | 환자360 = **650줄 단일 스크롤 12섹션**, 탭/드로어 없음 | 인지 과부하, 핵심 정보 탐색 지연 |
| W2 | **임상 멘탈 모델 불일치** — 위험·아바타·서사가 종이차트 순서와 무관 | 의사가 "어디서 무엇을 보는지" 학습비용 |
| W3 | 위험 모델 5종(ASCVD/K-CVD/PREVENT/SCORE2/UKPDS) **주모델 표시 불명확** | 어느 수치를 믿어야 하는지 혼란 |
| W4 | **컴포넌트 라이브러리·디자인 토큰 부재**(100% 인라인 스타일, 카드 패턴 반복) | 유지보수 취약, 일관성 붕괴 |
| W5 | 페이지당 useState 40+ · 버튼 20+ **우선순위 없는 액션** | 다음 행동 불명확 |
| W6 | 면책·비검증 표기 카드 하단 매몰 | 규제·안전 리스크 |
| W7 | 모바일/태블릿 비대응(1100px 고정), 접근성(ARIA·키보드) 전무 | 회진 중 태블릿 사용 불가 |

### 1.2 왜 "의무기록형"인가
의사·간호사는 **POMR(Problem-Oriented Medical Record, Weed 1968)** 구조를 이미 체화하고 있다: 인적사항 → 문제목록 → 기초자료(활력·검사) → 경과기록(SOAP) → 인계. 트윈 화면을 이 골격에 맞추면:
- **학습비용 0** — 분할표(divider)가 종이차트와 동일.
- **AI = 증강 레이어** — 파생 데이터를 "원자료" 옆 별색 주석으로 표기 → 신뢰·규제 양립.
- **규제 정합** — IEC 62304/SaMD 문서화 시 화면-기록 대응이 명확(V&V 추적 용이).

---

## 2. 목표 · 범위

### 2.1 목표
1. 환자 화면을 **POMR 기반 탭/섹션 차트**로 재구성(단일 스크롤 → 분할 탐색).
2. **디자인 시스템**(토큰·컴포넌트·AI 시각언어) 도입으로 W4·W6 해소.
3. 글로벌 IA를 **임상 워크플로우(워크리스트 → 차트 → 액션)** 중심으로 재배치.
4. 각 파트에 **이슈·설명자료·필요 그래픽 자산**을 명시해 즉시 구현 가능한 명세 제공.

### 2.2 범위
- **IN**: `twin-web` 프론트 전면 재구성, 디자인 시스템 신설, 기존 46 API 재배치(신규 API 불필요가 원칙). 반응형·접근성.
- **OUT(이 기획)**: 백엔드 API 신규/변경(원칙적 불필요 — 부록 B에 "있으면 좋을" 보강 API만 별도 표기), 인증 흐름(SMART) 변경, 3D 엔진 교체.

### 2.3 성공지표
| 지표 | 현재 | 목표 |
|---|---|---|
| 환자 핵심정보(문제·활력·위험) 도달 클릭수 | 스크롤 다수 | ≤1 클릭(표지+탭) |
| 재사용 컴포넌트 수 | 2 | ≥25(토큰 기반) |
| 페이지 최대 길이(뷰포트당 섹션) | 12 | 표지+탭당 1~3 |
| 모바일/태블릿 가용 | 불가 | 회진 태블릿 1차 지원 |
| AI/비검증 데이터 시각 구분 | 텍스트 ⚠️ | 전용 배지·테두리·워터마크 |

---

## 3. 정보구조(IA) 재설계 — 의무기록 매핑

### 3.1 글로벌 네비게이션 (워크플로우 기반)
```
┌─ 좌측 레일(역할별) ──────────────────────────────────────────────┐
│  [임상 모드]                         [운영/관리 모드]            │
│   🗂  내 워크리스트 (환자)            📊 운영 대시보드           │
│   🛏  병동/코호트 보드               🔔 알림 센터               │
│   🩻  판독 워크리스트(영상)           🛡  감사·거버넌스(admin)    │
│   📚  임상지식(RAG)                   ⚙  알림규칙·채널(admin)    │
└──────────────────────────────────────────────────────────────────┘
        │ (환자 선택)
        ▼
┌─ 환자 차트(아래 3.2) ─────────────────────────────────────────────┐
```
- **임상/운영 모드 분리**: 현재 한 대시보드에 뒤섞인 임상(워크리스트·위험보드)과 운영(병상·ER·OR·What-if)을 모드로 분리. 역할(doctor/nurse/admin)에 따라 기본 모드·가시 항목 결정.
- **환자 차트 진입은 항상 워크리스트/보드/CDS 링크 경유** → "환자 우선" 동선.

### 3.2 환자 차트 = POMR 구조 (핵심 재구성)
```
┌─ 차트 표지(Face Sheet) — 항상 상단 고정(sticky) ───────────────────┐
│ [성명·연령·성별·MRN] [병동·병상] [⚠ 활성알림 N] [주진단] [동의상태] │
│ [NEWS2 ●11 高] [위험지수 ●高] [eGFR 45 G3b]   ← 핵심지표 칩(at-a-glance)│
└────────────────────────────────────────────────────────────────────┘
┌─ 탭 바(차트 분할표) ───────────────────────────────────────────────┐
│ ① 요약  ② 문제목록  ③ 활력·NEWS2  ④ 검사  ⑤ 위험평가  ⑥ 투약       │
│ ⑦ 영상  ⑧ 경과·추세  ⑨ 트윈시각화  ⑩ 의사결정지원  ⑪ 인계  ⑫ 감사 │
└────────────────────────────────────────────────────────────────────┘
[ 우측 고정 패널: 'AI 인사이트 요약' + '추천 액션'(우선순위 정렬) ]
```

### 3.3 매핑표 — 의무기록 ↔ 트윈 기능 ↔ API ↔ 탭
| 의무기록 섹션 | 트윈 기능 | 주요 API | 탭 |
|---|---|---|---|
| 인적사항/표지 | overview anchor·demographics·bed | `GET /patients/{id}/overview` | 표지 |
| 문제목록(Problem List) | conditions + 위험기반 파생문제 | `/clinical`, `/overview` | ② |
| 활력징후 플로우시트 | 측정활력 + NEWS2 + 혈역학 보정 | `/early-warning`, `/organ/ward/{id}` | ③ |
| 검사결과(Lab) | labs(_factors) + eGFR/CKD | `/risk-projection`(inputs/base) | ④ |
| 위험도 평가 | ASCVD/K-CVD/PREVENT/UKPDS/eGFR | `/risk-projection` | ⑤ |
| 투약기록(MAR)+약물안전 | medications + 상호작용 + DUR | `/clinical`, `/drug-check` | ⑥ |
| 영상검사 | studies + AI 판독/구조화/비교 | `/imaging/patient/{id}`, `/imaging/*` | ⑦ |
| 경과기록(SOAP)+추세 | trajectory(slope/deteriorating) | `/trend` | ⑧ |
| (트윈 고유) 해부 시각화 | avatar·organ-mesh·cardiac-ep·EP | `/avatar`, `/imaging/{u}/cardiac-ep` | ⑨ |
| 의사결정지원 | narrative·SBAR·근거·What-if | `/narrative`, `/handoff`, `/risk-projection?...` | ⑩ |
| 인계/기록전송 | SBAR writeback·RiskAssessment | `/writeback/sbar`, `/writeback/risk` | ⑪ |
| 동의·감사 | 동의 게이트·PHI 접근 이력 | (consent status), `/audit/logs` | ⑫ |

---

## 4. 화면별 상세 설계 (파트별: 구성 · 이슈 · 설명자료 · 그래픽 자산 · API · 수용기준)

> 각 파트는 동일 양식. **그래픽 자산**은 신규 제작/배치할 시각 컴포넌트 목록이며, 와이어프레임은 ASCII로 첨부.

### 4.1 차트 표지 (Face Sheet)
**구성**: 상단 sticky 배너. 좌→우: 환자 신원블록 · 병상블록 · 핵심지표 칩(NEWS2·위험지수·eGFR·활성알림) · 동의/감사 상태등.
```
┌──────────────────────────────────────────────────────────────────────────┐
│ 김○○  66/M  MRN 00..08 │ 内3병동 12B │ 주진단: 제2형 당뇨·CKD G3b        │
│ [●11 NEWS2 高] [●위험 高] [eGFR45] [💊8제] [⚠알림2] │ 동의:✅ 감사:기록중 │
└──────────────────────────────────────────────────────────────────────────┘
```
- **이슈**: (a) 5종 위험모델 중 **표지엔 "preferred 1종"만** 노출(W3) — 백엔드 preferred 플래그 사용. (b) PHI(성명·MRN)는 표지에만, AI 전송 경로엔 비식별 유지(기존 정책 준수). (c) 핵심지표 칩 임계 색상 일관 토큰화.
- **설명자료**: 종이차트 "표지(face sheet)"의 디지털 등가물 — 회진 중 3초 내 환자 파악. 칩은 "비정상만 강조"(정상은 회색).
- **그래픽 자산**: `StatusChip`(값+레벨색), `IdentityBlock`, `ConsentBadge`, `AlertCountBadge`. 아이콘셋(NEWS2·신장·심장·약물) — 이모지 대체 SVG.
- **API**: `/overview`(anchor·demographics·bed·patientTwin.riskLevel·alerts), `/early-warning`(news2.total), `/risk-projection`(base.egfr/ckdStage·preferred).
- **수용기준**: 스크롤해도 표지 고정 · 칩 임계초과시만 채색 · MRN은 표지 외 비노출.

### 4.2 문제목록 (Problem List) — 탭②
**구성**: POMR 핵심. HIS conditions(능동 진단) + 트윈 파생문제(고위험·악화추세·CKD진행)를 **능동/비능동·날짜·근거** 컬럼으로.
```
문제목록                                            [+ 파생문제 보기]
─────────────────────────────────────────────────────────────────
# 문제                     상태    개시일      근거/링크
1 제2형 당뇨병             능동    2019-03     HbA1c 8.2% →④검사
2 만성신장병 G3b           능동    2022-11     eGFR 45 →④
3 ⚠[파생] ASCVD 고위험     모니터  (트윈)      18.4% →⑤위험평가
4 ⚠[파생] 위험 악화추세    모니터  (트윈)      ↗0.04/일 →⑧경과
```
- **이슈**: 파생문제는 **"AI 파생" 배지 + 점선 테두리**로 원자료(HIS) 진단과 시각 구분(W6). 중복(HIS진단 vs 파생) 병합 규칙 필요.
- **설명자료**: Weed POMR의 "Problem List" — 모든 활성문제 한눈에 + 각 문제가 어느 탭의 근거로 연결되는지 **딥링크**. 트윈 부가가치 = "문제로 승격된 위험".
- **그래픽 자산**: `ProblemRow`(상태 pill·근거 딥링크), `DerivedBadge`(점선·AI아이콘), 문제↔탭 **연결선/앵커 점프**.
- **API**: `/clinical`(conditions), `/overview`(patientTwin.riskLevel/complicationRisk), `/trend`(trajectory.deteriorating).
- **수용기준**: 파생문제 시각 구분 100% · 각 행 근거 탭 점프 · 능동/비능동 필터.

### 4.3 활력징후 플로우시트 + NEWS2 — 탭③
**구성**: 전통 활력 플로우시트(시간 가로축·항목 세로축) + NEWS2 점수 분해(어느 항목이 점수 기여했는지) + 가정값(assumed) 표기 + 혈역학 보정(MAP·CO).
```
활력 플로우시트                          NEWS2 분해      ●11 高(레드플래그)
        08:00 12:00 16:00 now            RR 24  → +3
RR      18    20    22    24 ↑            SpO₂88 → +3 (O₂ +2)
SpO₂    96    94    91    88 ↓            BP 92  → +3
BP    128/.. ..   ..    92/..            HR 112 → +1
HR      88    96   104   112 ↑           의식 A → 0 [가정]
체온    36.8  37.1  37.4  37.6           ─────────
                                          ⚠ 단일3점 항목→임상검토
[혈역학 보정: MAP 70 · CO 4.2 L/min · 심방 capture 0.97]
```
- **이슈**: `assumed`(예: 의식=Alert 가정) **반드시 명시** — NEWS2 과소/과대 방지. HIS NEWS2 vs 트윈 재계산 `hisAgreement` 불일치시 경고. 연속/이산 데이터 혼합 렌더.
- **설명자료**: RCP NEWS2 표준 — 단일 3점 또는 총점≥7은 임상악화 조기경보. 플로우시트는 추세(↑↓ 화살표)로 악화 방향 즉시 인지.
- **그래픽 자산**: `VitalFlowsheet`(스파크라인+화살표), `News2Breakdown`(스택바·항목별 기여), `AssumedTag`, `HemodynamicCard`. 색상: 정상=회색, 경계=황, 위험=적.
- **API**: `/early-warning`(news2 전체·assumed·measuredAt), `/organ/ward/{id}`(measured·twinNews2·hisAgreement·twin.map·cardiac_ap).
- **수용기준**: assumed 항목 시각 태그 · 단일3점 레드플래그 노출 · HIS 불일치 경고 · 추세 화살표.

### 4.4 검사결과 (Labs / Diagnostics) — 탭④
**구성**: 검사 패널(지질·신장·당대사) 표 + 참조범위 대비 이상 강조 + eGFR/CKD 스테이징 시각화.
```
검사결과(HIS-FHIR 온디맨드)                        참조범위 대비
지질    LDL 142 ↑ │ HDL 38 ↓ │ TC 210 │ TG 180
당대사  HbA1c 8.2% ↑(당뇨) │
신장    Cr 1.6 ↑ │ eGFR 45 → [CKD G3b] │ 요단백 1+
        ▓▓▓▓▓░░░  eGFR 스테이지 게이지(G1..G5, 현 G3b)
```
- **이슈**: 검사는 **HIS 미저장·온디맨드** — "수집 시각" 명시, 동의 게이트시 빈상태 UX. 단위·참조범위 현지화(한국 검사실 기준).
- **설명자료**: 위험엔진 입력(`_factors`)과 동일 원자료를 의사가 직접 확인 → 위험점수 신뢰의 근거. eGFR→CKD 스테이지는 KDIGO 표준.
- **그래픽 자산**: `LabPanel`(이상 ↑↓ 색상), `ReferenceRangeBar`, `CkdStageGauge`(G1~G5). 결측=명시적 "—".
- **API**: `/risk-projection`(base.inputs: hba1c·creatinine·ldl·hdl·total_chol·triglycerides·urine_protein·egfr·ckdStage).
- **수용기준**: 이상치 강조 · 수집시각 표기 · 결측 명시 · 동의 게이트 빈상태.

### 4.5 위험도 평가 (Risk Assessment) — 탭⑤ (트윈 고유 핵심)
**구성**: **주모델(preferred) 강조 + 비교 매트릭스(접이식)** + 위험 기여인자(contributors) + 면책 상단 고정.
```
위험도 평가                                   ⓘ 비검증 종합지수 안내
┌ 주모델: K-CVD(한국 현지화·검증) ──────────────┐
│  ASCVD 10년  18.4%   [고위험]   ●━━━━━━━━○      │
│  주요인: 흡연 +++, LDL ++, 수축기혈압 ++         │
└────────────────────────────────────────────────┘
[▼ 다른 모델 비교]
  PREVENT 16.1% · ASCVD-PCE 19.0% · UKPDS(당뇨CHD) 12.2%
  eGFR 45(CKD G3b) · SCORE2-AP (비활성·게이트)
면책: 디지털 트윈 자동산출 · 임상판단 대체 아님
```
- **이슈**: (W3) **preferred 1종만 큰글씨**, 나머지 접이식 — 어느 수치를 믿을지 명확. 소아/연령부적격(`pediatric`)시 "성인모델 N/A" 가드. 비검증 "종합지수"는 별도 라벨·약한 시각비중.
- **설명자료**: 5종 모델의 인구적합성 차이(K-CVD=한국인 적합 preferred). contributors로 "왜 고위험인가" 설명 → What-if(탭⑩) 연결.
- **그래픽 자산**: `RiskGauge`(0~100% 임계 밴드), `ModelCompareTable`(접이식), `ContributorBars`(가중 막대), `DisclaimerBanner`(상단 고정). 검증=실선·비검증=점선/워터마크.
- **API**: `/risk-projection`(base: ascvd10yrPct·ascvdCategory·ukpdsChd10yrPct·egfr·ckdStage·riskIndex·riskLevel·contributors·pediatric·disclaimer · preferred).
- **수용기준**: preferred 강조 · 비교 접이식 · contributors 시각화 · 소아가드 · 면책 상단.

### 4.6 투약기록(MAR) + 약물안전 — 탭⑥
**구성**: 투약 목록 + 상호작용 매트릭스 + 식약처 DUR(금기·노인주의·중복요법) 색상등급.
```
투약기록(8제)                          약물안전 점검
─────────────────────         ─────────────────────────────
메트포르민, 글리메피리드…       ⛔금기: 조영제+메트포르민(신기능)
                                ⚠노인주의: NSAID(>65)
                                ⚠중복요법: 설폰요소제 2종
                                상호작용 major 1건 →상세
출처: HIS + 식약처 DUR 정본
```
- **이슈**: 금기(적)/주의(황) 등급 일관. eGFR 연동 신독성 경고(검사④ 연계). ADR 예측은 opt-in.
- **설명자료**: 다제약 환자 안전 — AI 상호작용 + 국가 DUR 정본 이중 점검. eGFR 낮을 때 신배설 약물 경고로 처방 사고 예방.
- **그래픽 자산**: `MedicationList`, `InteractionMatrix`(쌍 그리드), `DurAlertCard`(등급 색상), 신기능 연동 배지.
- **API**: `/clinical`(medications), `/drug-check`(interactions·hasMajor·dur.contraindications/elderly_warnings/duplicate_therapy·adr).
- **수용기준**: 금기/주의 색상등급 · major 강조 · 출처 표기 · eGFR 연계 경고.

### 4.7 영상검사 (Imaging) — 탭⑦
**구성**: 스터디 썸네일 갤러리(인라인) + 선택시 AI 판독(findings/impression/recommendations) 구조화 표시 + 비교/이중판독/정도관리 게이트 + 번역.
```
영상검사                          [선택: CT Chest 2026-06-20]
[CT][CT][CR]…(썸네일)            판독(MedGemma)
                                 • Findings: …
정도관리 게이트: ✅ 의료영상·양호  • Impression: …
[AI판독][구조화][이전비교][이중판독] • Recommendations: …
                                 [EN→KO 번역]  [3D 장기메시 생성→⑨]
```
- **이슈**: 별도 페이지 → **차트 내 인라인** 통합(W2). 비의료/저품질 영상은 precheck 게이트로 차단. AI 확신도 색상. 메시 생성은 async(202/폴링) 로딩 UX.
- **설명자료**: PACS+MedGemma 온디맨드 판독. 구조화(BI-RADS/Lung-RADS)·이전비교(중간변화)·이중판독(전문의 최종) 보조.
- **그래픽 자산**: `StudyThumbnailGallery`, `StructuredReport`(findings/impression/recommendation 분절), `QualityGateBadge`, `AsyncJobProgress`(메시·EP 폴링), 확신도 색상범례.
- **API**: `/imaging/patient/{id}`(studies·status), `/imaging/analyze|structured|compare|dual-read|precheck|translate`, `/imaging/{u}/organ-mesh`(202·pollUrl).
- **수용기준**: 인라인 갤러리·구조화 판독·precheck 게이트·async 로딩표시.

### 4.8 경과기록(SOAP) + 추세 — 탭⑧
**구성**: 위험 종단 추세 차트(악화/호전 기울기) + SOAP 형식 경과(서사 연계) + 24h 예측.
```
경과·추세                                  ↗ 악화 0.04/일 [中]
위험점수  0.38─0.41─0.47─0.52 ●            (24h slope · EWMA)
          ╲___╱ 종단 라인차트(시점 집계)
경과기록(SOAP)   S/O/A/P  ← 서사(⑩) + 활력(③) 자동초안
```
- **이슈**: 추세는 **비PHI 파생·수집점 집계** 명시. slope 임계→문제목록(②) 파생문제 동기화. SOAP 자동초안은 "의사 편집·서명" 전제.
- **설명자료**: TwinState 종단 스냅샷의 기울기 → E3 워크리스트 정렬 근거. 악화 조기 가시화.
- **그래픽 자산**: `TrajectoryChart`(라인+기울기 주석), `DeteriorationBadge`, `SoapEditor`(초안+서명란).
- **API**: `/trend`(points: ts·riskScore·readmissionRisk·complicationRisk·lengthOfStayDays · trajectory.slopePerDay/deteriorating/notes).
- **수용기준**: 기울기 방향·심각도 표기 · 비PHI 표기 · 문제목록 동기화.

### 4.9 디지털 트윈 시각화 (Avatar/장기/EP) — 탭⑨ (보조)
**구성**: 다장기 3D 아바타(심·폐·신 위험색) + 실시간 생리 SSE(선택) + CT 유래 장기메시 + 심장 EP(LAT+12유도 ECG). **명확히 "보조 시각화"로 위치**.
```
트윈 시각화                        [AI생리][활력보강][장기메시][심장EP]
  ╭───────────╮  심장 위험: 高(ASCVD18%)   ● LIVE
  │  3D 아바타 │  폐 SpO₂88 RR24
  │ (심·폐·신) │  신장 eGFR45 G3b
  ╰───────────╯  [실패시 텍스트 대시보드 폴백]
  12유도 ECG ∿∿∿  LAT 0~86ms (eikonal-surrogate-v1.1)
```
- **이슈**: 3D 실패시 **텍스트 폴백 명시**(W: 무음 실패 금지). 절차생성 메시 vs 실CT메시 출처 라벨. 클릭 장기→메트릭 포커스. EP 엔진 출처(IEC 62304 form) 표기.
- **설명자료**: 임상 판단 대체 아닌 "직관 보조". eGFR→PK→CV/glucose 결합(werub-physio-v1) 데모. 회진보다 환자 설명·교육 가치.
- **그래픽 자산**: `OrganAvatar3D`(기존 PatientAvatar 리팩터), `EcgPanel`(기존), `PhysioLiveStrip`(틱 히스토리), `MeshSourceLabel`, `AsyncJobProgress`. **모바일=텍스트 대시보드 기본**.
- **API**: `/avatar?vitals&physio`(organs·overlays·meta.vitalsEnriched/reason), `/avatar/stream`(SSE frame), `/imaging/{u}/cardiac-ep`(ecg·lat·engine).
- **수용기준**: 폴백 텍스트 · 출처 라벨 · 클릭 포커스 · LIVE 표시 · 모바일 경량.

### 4.10 임상 의사결정지원 (CDS) — 탭⑩
**구성**: AI 서사(status/cautions/guidance) + SBAR 초안 + 근거(RAG 인용) + What-if 시뮬(슬라이더·치료중재 델타) + Q&A. **비식별·면책 일관**.
```
의사결정지원                                  (비식별 전송·AI 참고용)
서사: 상태/주의/권고 3블록   │ What-if: HbA1c[──●] LDL[─●] 흡연☐
근거: KB 인용 [1][2]         │ → ASCVD 10년 Δ -3.1%p (스타틴 강화)
Q&A: "지금 가장 중요한 것?"   │ 치료중재 시나리오 표
```
- **이슈**: 모든 AI 호출 **비식별 보장**(주민번호·7자리 숫자 차단 정책 노출). 서사/Q&A는 "참고용" 워터마크. What-if는 슬라이더 즉시 델타. AI 비가용시 summary 폴백.
- **설명자료**: 서사=LLM, SBAR=결정적(재현). 근거 RAG로 권고 출처 제시. What-if로 "흡연 끊으면?" 정량 대화.
- **그래픽 자산**: `NarrativeBlocks`, `EvidenceCitations`, `WhatIfPanel`(슬라이더+델타칩), `TreatmentScenarioTable`, `AskBox`. AI=별색 좌측 보더.
- **API**: `/narrative?evidence`, `/handoff?evidence`, `/risk-projection?hba1c&sbp&ldl&smoker`(whatif·treatments), `/narrative/ask`.
- **수용기준**: 비식별 표기 · 면책 워터마크 · What-if 실시간 델타 · AI 폴백.

### 4.11 인계 · 기록전송 (Handoff / Writeback) — 탭⑪
**구성**: SBAR 4행 + "차트 저장"(HIS DocumentReference/RiskAssessment writeback, AI플래그·감사·동의·SMART 토큰).
```
인계(SBAR)                                  [📤 차트에 저장]
S: 66/M 内3-12B · B: 당뇨·CKD G3b…           상태: ✅저장 / 동의필요 / 실패
A: ASCVD18% UKPDS12% 종합 高 · R: 금연·스타틴 강화…
저장: RiskAssessment + DocumentReference (AI-flag · 감사 기록)
```
- **이슈**: writeback은 **per-user SMART 토큰**(IDOR 방지)·동의 게이트(403 명시)·AI-flag 필수. 저장 결과 배너(성공/동의필요/실패) 명확.
- **설명자료**: 트윈 산출을 정식 EHR로 환류(온디맨드·의료진 액션). 양측 감사.
- **그래픽 자산**: `SbarCard`, `WritebackButton`(상태기), `ConsentGateNotice`, `WritebackResultBanner`.
- **API**: `/handoff`(sbar), `/writeback/sbar`, `/writeback/risk`(written·status·meta.aiFlag).
- **수용기준**: 동의/IDOR 게이트 표기 · AI-flag 표시 · 결과 배너 3상태.

### 4.12 동의 · 감사 (Consent / Audit) — 탭⑫ + 표지 등
**구성**: 환자 동의 상태(트윈/AI/활력/영상별) + 해당 환자 PHI 접근 이력(역할 따라 admin 전체·의사 본인). 차트 푸터에도 "접근 기록 중" 표기.
- **이슈**: 의사=본인 접근만/admin=전체. 비PHI 원칙(이력은 접근사실만).
- **설명자료**: ATNA 지향 감사 — 누가·언제·무엇. 동의는 기능별 게이트 가시화로 "왜 빈 카드인지" 설명.
- **그래픽 자산**: `ConsentMatrix`(기능×상태), `AuditTrailTable`(필터), `AccessFooter`.
- **API**: `/audit/logs?resource=Patient/{id}`(admin), 동의상태(각 임상 응답 status 필드).
- **수용기준**: 역할별 가시범위 · 동의 게이트 설명 · 비PHI.

---

## 5. 디자인 시스템 (그래픽 기반 — W4·W6 해소)

### 5.1 디자인 토큰
| 토큰군 | 값(기존 추출·정규화) |
|---|---|
| 배경 | `--bg:#0b1020` · `--card:#151b33` · `--el:#0f1426` · `--border:#232a45` |
| 텍스트 | `--fg:#e6e9f0` · `--fg-2:#9aa3bd` · `--fg-3:#6b7280` |
| 위험 | `--risk-high:#ef4444` · `--risk-med:#f59e0b` · `--risk-low:#22c55e` |
| 의미 | `--ok:#86efac` · `--warn:#fcd34d` · `--err:#fca5a5` · `--link:#60a5fa` |
| 간격/모서리 | spacing 4/8/12/18 · radius 8/12 |
- **이슈**: 현 하드코딩 hex 산재 → CSS 변수 단일화. 다크 기본 유지(병동 야간).

### 5.2 AI·파생 데이터 시각언어 (규제·신뢰 핵심)
| 데이터 출처 | 시각 규칙 |
|---|---|
| HIS 원자료(검증된 사실) | 실선 카드, 기본 색 |
| AI 생성(서사·판독·Q&A) | **좌측 보더 별색 + "AI" 배지 + 워터마크** |
| 트윈 파생(위험·추세·파생문제) | **점선 테두리 + 파생 아이콘** |
| 비검증(종합지수·SCORE2 비활성) | 약한 시각비중 + "비검증" 라벨 |
| 가정값(NEWS2 assumed) | 인라인 `[가정]` 태그 |
- **설명자료**: "원자료 vs AI"를 색·테두리·배지로 항상 구분 → 임상 신뢰 + IEC 62366 사용적합성 + 면책 가시성(W6).

### 5.3 그래픽 자산 인벤토리 (신규 제작 — 부록 C 전체)
공통: `StatusChip · RiskGauge · ReferenceRangeBar · Sparkline · DerivedBadge · AiBadge · DisclaimerBanner · AsyncJobProgress · EmptyState(동의/결측) · TabBar · StickyFaceSheet`. 도메인: `VitalFlowsheet · News2Breakdown · CkdStageGauge · ModelCompareTable · ContributorBars · InteractionMatrix · DurAlertCard · StructuredReport · TrajectoryChart · OrganAvatar3D · EcgPanel · WhatIfPanel · SbarCard · ConsentMatrix · AuditTrailTable`.

### 5.4 반응형·접근성 (W7)
- 브레이크포인트: 데스크톱(스테이션) · 태블릿(회진) · (조회용 모바일). 3D는 태블릿 이하 텍스트 폴백.
- ARIA 라벨·키보드 내비·명도대비 AA·이모지→SVG(스크린리더).

---

## 6. 운영 · 관리자 화면 재배치
- **운영 대시보드**(admin/ops): 병상·ICU·ER·OR KPI + 예측 + 병상맵 + What-if(스윕/비교) + 장비 PdM. 카드 **우선순위 티어**(임계 알림 최상단 → 브리핑 → KPI 요약 → 심화는 지연로딩).
- **코호트/병동 보드**: cohort(분포·평균·악화·부담) + 위험 히트맵(병동×시간) → 환자 차트 딥링크.
- **알림 센터**: severity+장기계 **그룹핑**(현 평면 리스트 개선) · ack/resolve · 검색/필터.
- **감사·거버넌스**(admin): logs/stats/anomalies/export(CSV·ATNA) + 법령 RAG. (현 100% 커버, 백엔드 변경 불필요).

---

## 7. 구현 로드맵 (단계 · 무회귀·무의존)

> 원칙: 백엔드 API 불변. 프론트만 점진 교체. 단계별 배포 가능(스트랭글러 패턴 — 신규 차트 셸과 구 페이지 병존 후 전환).

| Phase | 산출물 | 의존 |
|---|---|---|
| **P0 디자인시스템** | 토큰·기본 컴포넌트(Chip/Gauge/Badge/TabBar/Empty)·AI 시각언어·반응형 셸 | 없음 |
| **P1 차트 셸 + 표지 + 문제목록(②)** | sticky FaceSheet · TabBar · ProblemList(파생 배지) | P0 |
| **P2 기초자료 탭(③활력·④검사)** | VitalFlowsheet·News2Breakdown·LabPanel·CkdGauge | P1 |
| **P3 위험·투약(⑤·⑥)** | RiskGauge·ModelCompare·Contributors·DUR/Interaction | P1 |
| **P4 영상·경과(⑦·⑧)** | StudyGallery·StructuredReport·TrajectoryChart·SOAP | P1 |
| **P5 트윈시각화·CDS(⑨·⑩)** | OrganAvatar 리팩터·WhatIf·Narrative·Evidence | P2,P3 |
| **P6 인계·동의감사(⑪·⑫)** | SBAR·Writeback·ConsentMatrix·AuditTrail | P3 |
| **P7 운영/관리 재배치(§6)** | 모드분리·우선순위 티어·알림 그룹핑 | P0 |
| **P8 반응형·접근성 하드닝** | 태블릿 회진·ARIA·키보드·폴백 | 전체 |

각 Phase: 컴포넌트 단위 테스트 동반 · 구 라우트 폴백 유지 · 단계 배포·검증 후 다음.

---

## 8. 위험 · 완화
| 위험 | 완화 |
|---|---|
| 대규모 리라이트 회귀 | 스트랭글러(신/구 병존)·Phase별 배포·구 페이지 폴백 |
| 백엔드 변경 유혹(스코프 크립) | 신규 API 금지 원칙 · "있으면 좋을" 보강은 부록 B 별도 트랙 |
| AI/원자료 혼동(규제) | §5.2 시각언어 강제 · 면책 상단 고정 · 비식별 표기 |
| 3D 성능(태블릿) | 텍스트 폴백 기본 · 3D는 데스크톱 opt-in |
| 위험모델 오해(W3) | preferred 1종 강조 · 비교 접이식 · 소아 가드 |
| 동의/IDOR 누락 | 게이트 상태 가시화 · writeback per-user 토큰 표기 |

---

## 9. 다음 액션 · 게이트
1. 🟡 **승인 게이트**: 본 IA(§3)·파트 구성(§4)·단계(§7) 검토·확정 → P0 착수.
2. ⬜ P0 디자인시스템 PoC(토큰+FaceSheet+TabBar) → 환자360 1개 탭 수직슬라이스로 가치 검증.
3. ⬜ 컴포넌트별 단위테스트·스토리(시각 회귀) 도입.
4. ⬜ (부록 B) 보강 API 후보를 백엔드 백로그로 분리 제안(선택).
5. ⛔ **외부 게이트 없음** — 전부 프론트 무의존 작업(기존 API로 구현 가능). 실데이터 검증은 prod 동의 환자로.

---

## 부록 A. 의무기록 ↔ 트윈 ↔ API ↔ 탭 전체 매핑
§3.3 표 참조(12 섹션 전부 기존 API로 충족 확인).

## 부록 B. "있으면 좋을" 보강 API (선택 — 별도 백로그, 이 기획 범위 밖)
| 후보 | 목적 | 비고 |
|---|---|---|
| `GET /patients/{id}/problems` | 문제목록 병합(HIS진단+파생) 서버측 정규화 | 현재는 프론트 병합으로 충족 가능 |
| `GET /patients/{id}/vitals/flowsheet?window=` | 활력 종단 다항목 일괄 | 현재 early-warning+ward로 부분 충족 |
| consent 상태 단일 엔드포인트 | 기능별 동의 일괄 조회 | 현재 각 응답 status로 추론 |
> 모두 **없이도 구현 가능** — 스코프 크립 방지 위해 본 개편엔 미포함.

## 부록 C. 컴포넌트 인벤토리
§5.3 목록 = 신규 제작 대상(약 26종). 기존 자산: `PatientAvatar`(→OrganAvatar3D 리팩터), `EcgPanel`(재사용).

---
> 한 줄 요약: **종이차트 골격(POMR)에 트윈 AI를 '플래깅된 주석'으로 얹어, 임상 멘탈모델과 일치하는 의무기록형 차트로 재구성. 백엔드 무변경·프론트 단계적 스트랭글러 전환.**
