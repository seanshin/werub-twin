# 모델 카탈로그 — 트윈 전체 모델·점수·엔진 인덱스 (Model Catalog)

> 작성 2026-08-26. 목적: 트윈이 보유한 **모든 모델**(임상 위험 모델·공표 점수·시뮬레이션 엔진·AI 경로)의
> **설명·구성형태·정본 문서(백서/명세/논문집)·원 출처를 한 곳에서 링크**로 추적하는 살아있는 인덱스.
>
> **갱신 규칙(CI 강제)**: `scripts/check_regulatory_docs.py`가 `twin/risk/*.py`·`twin/sim/*.py`의 **모든
> 모듈이 본 카탈로그에 등재**됐는지 검사한다 — 신규 모델/모듈 추가 시 본 카탈로그(+해당 정본 문서) 동반
> 갱신 없이는 CI red. 상세 명세·계수·worked example의 정본은 각 링크 문서이며 본 카탈로그는 인덱스다.
>
> 정본 계층: [임상 알고리즘 명세](clinical-algorithm-spec.md)(출처 추적 스펙) ·
> [논문집](../04-report/clinical-papers/00-index.md)(의료진 검토용·앱 `/clinical-papers.html`) ·
> [위험모델 거버넌스](risk-model-governance.md)(선택·검증·재보정 운영) ·
> [SOUP 요구사항](../05-regulatory/soup-requirements.md) · [기술 기반](../00-TECH-FOUNDATIONS.md).

## 1. 심혈관·신장 위험 모델 (1차 — 계수 검증 게이트 `_COEF_VERIFIED`)

| 모델 | 코드 | 구성(입력→출력) | 정본 문서 | 원 출처 |
|---|---|---|---|---|
| K-CVD (2023, 한국) **preferred** | `risk/clinical_kcvd.py` | 성별 Cox — 연령·SBP·TC·HDL·흡연·당뇨·요단백 → 10년 ASCVD % | [스펙 §1](clinical-algorithm-spec.md) · [논문집 01](../04-report/clinical-papers/01-cardiovascular.md) · [거버넌스 §1–3](risk-model-governance.md) | Epidemiol Health 2023;45:e2023052 ([PMC10593588](https://pmc.ncbi.nlm.nih.gov/articles/PMC10593588/)) |
| AHA PREVENT (2023) | `risk/clinical_prevent.py` | 비HDL·스플라인 성별 계수(+HbA1c/UACR/SDI add-on) → 10/30년 ASCVD·HF·총CVD | 상동 | Khan SS, *Circulation* 2023 · 계수 [bcjaeger/PooledCohort](https://github.com/bcjaeger/PooledCohort) |
| SCORE2-Asia-Pacific (2025) | `risk/clinical_score2ap.py` | 범아시아 재보정 SCORE2 → 10년 ASCVD %(교차검증 병기) | 상동 | *Eur Heart J* 2025 · 계수 CRAN RiskScorescvd |
| ACC/AHA PCE (2013, 레거시) | `risk/clinical_pce.py` | 인종/성별 Cox → 10년 ASCVD %(caution·한국인 과대) + **UKPDS 56**(T2DM CHD) | 상동 | Goff DC, *Circulation* 2013 / UKPDS: *Clin Sci* 2001 |
| CKD-EPI 2021 · KDIGO | `risk/clinical.py` | Cr(+연령·성별) → eGFR · KDIGO CKD 히트맵·ACR 병기 · 종합 risk_index(비공인·참고) | [스펙 §2](clinical-algorithm-spec.md) · [논문집 02](../04-report/clinical-papers/02-renal.md) | Inker LA, *NEJM* 2021 · KDIGO 2012 |

- 모델 선택(preferred)·계수 게이트·재보정·드리프트 운영은 [거버넌스](risk-model-governance.md), 검증 수준 표기는 `risk/model_registry.py`(§7) → `project().modelValidation` 웹 노출.

## 2. 공표 임상 점수 (2차 도메인 — 공표 기준 전사 + fail-safe)

| 점수 | 코드 | 구성 | 정본 문서 | 원 출처 |
|---|---|---|---|---|
| CHA₂DS₂-VASc · HAS-BLED | `risk/afib.py` | 문제목록 자동감지+가점 → 뇌졸중/출혈 위험·항응고 CDS (`/afib-risk`) | [스펙 §3](clinical-algorithm-spec.md) · [논문집 03](../04-report/clinical-papers/03-afib.md) | Lip *Chest* 2010 · Pisters *Chest* 2010 |
| Padua · Caprini · KDIGO AKI · AWOL | `risk/inpatient.py` | 입원 VTE 예방·급성신손상 병기·섬망 (`/inpatient-risk`·`/caprini-risk`) | [스펙 §2·4·5](clinical-algorithm-spec.md) · [논문집 04·02·05](../04-report/clinical-papers/00-index.md) | Barbar *JTH* 2010 · Caprini *Dis Mon* 2005 · KDIGO 2012 · Douglas 2013 |
| Wells PE · Wells DVT | `risk/wells.py` | 진단 사전확률(D-dimer/영상 전) (`/pe-risk`·`/dvt-risk`) | [스펙 §4.3–4.4](clinical-algorithm-spec.md) · [논문집 04](../04-report/clinical-papers/04-vte.md) | Wells *Ann Intern Med* 2000 · *Lancet* 1997 |
| **PESI · sPESI · AHA/ACC 2026 A–E** | `risk/pe_severity.py` | 확진 PE 30일 사망 위험 + 임상분류 A–E(처분) (`/pe-severity`) | [스펙 §4.5–4.7](clinical-algorithm-spec.md) · [논문집 04](../04-report/clinical-papers/04-vte.md) | Aujesky *AJRCCM* 2005 · Jiménez *Arch Intern Med* 2010 · [2026 AHA/ACC *Circulation*](https://www.ahajournals.org/doi/10.1161/CIR.0000000000001415) |
| FIB-4 · APRI · MELD-Na/3.0 · Child-Pugh | `risk/liver.py` | 검사값 자동 → 간섬유화 선별·말기 중증도·간경변 등급 (`/liver-risk`) | [스펙 §6](clinical-algorithm-spec.md) · [논문집 06](../04-report/clinical-papers/06-liver.md) | Sterling *Hepatology* 2006 · Kim *NEJM* 2008/*Gastro* 2021 · Pugh 1973 |
| CURB-65 | `risk/pneumonia.py` | CAP 중증도 → 외래/입원/ICU (`/pneumonia-risk`) | [스펙 §7](clinical-algorithm-spec.md) · [논문집 07](../04-report/clinical-papers/07-pneumonia.md) | Lim *Thorax* 2003 |
| Glasgow-Blatchford (GBS) | `risk/gi_bleed.py` | 상부위장관 출혈 개입 필요/저위험 외래 (`/gi-bleed-risk`) | [스펙 §8](clinical-algorithm-spec.md) · [논문집 08](../04-report/clinical-papers/08-gi-bleed.md) | Blatchford *Lancet* 2000 · Stanley *BMJ* 2017 |
| BISAP | `risk/pancreatitis.py` | 급성 췌장염 24h 조기 사망위험 (`/pancreatitis-risk`) | [스펙 §8.2](clinical-algorithm-spec.md) · [논문집 09](../04-report/clinical-papers/09-pancreatitis.md) | Wu *Gut* 2008 |
| NEWS2 | `risk/news2.py` | 활력 7항 룩업 → 악화 조기경보 (`/early-warning`·Pulse 예후 연계) | [스펙 §5](clinical-algorithm-spec.md) · [논문집 05](../04-report/clinical-papers/05-early-warning.md) | RCP 2017 |

- 웹 소비면: 위험평가 탭 카드(각 카드 ⓘ 근거 토글 `lib/riskEvidence.ts` ↔ 본 스펙 정합) + `/clinical-papers.html`.

## 3. 시뮬레이션 엔진 (물리·이산사건)

| 엔진 | 코드 | 구성 | 정본 문서 |
|---|---|---|---|
| 운영 DES (What-if KPI) | `sim/des.py` · `sim/scenarios_p2.py` · `sim/calibration.py` | SimPy 이산사건 — HIS 실데이터 캘리브 파라미터 → 병상/OR/ER 시나리오 KPI. CP-SAT(ortools) 최적화 병용 | [TECH-FOUNDATIONS](../00-TECH-FOUNDATIONS.md) · 설계 `01-plan/medical-digital-twin-platform.md` |
| 생리 0D 트윈 | `sim/organ.py` · `sim/cardiac_lr1.py` | 2-element Windkessel 혈류 · **Luo-Rudy 1991** 심실 이온모델(8상태·numpy·의존 0·Myokit `lr-1991.mmt` 이식) · 폐·신장PK | [myokit-lr1 결정문](../01-plan/myokit-lr1-cardiac-0d-2026-07.md) · [생체물리 서베이](../01-plan/reference-biophysical-sim-survey-2026-06.md) |
| Pulse Physiology Engine (외부·비동기) | `clients/pulse.py` · `services/pulse-poc/` · `sim/pulse_calibrate.py` | Kitware 전신 lumped 생리(Apache2·컨테이너 격리 127.0.0.1:8300) → 악화궤적→NEWS2 예측형(`/api/v1/kpi/pulse-forecast`) · 환자별 캘리브 역문제(P0 스캐폴드·실데이터 게이트) | [Pulse POC](../01-plan/pulse-physiology-poc-2026-06.md) · [환자 캘리브 설계](../01-plan/features/pulse-patient-calibration.plan.md) · SOUP-18 · [Pulse 공식](https://pulse.kitware.com/) |
| 예지보전(장비) | `risk/pdm.py` | 룰 기반 — 점검기한·정비주기·고장이력 → 장비 위험도(AI 모델 확보 시 대체 인터페이스) | 설계 `02-design`(Design §4) |

## 4. 예후·궤적·가드레일 인프라 (모델 지원 계층)

| 모듈 | 역할 | 정본 문서 |
|---|---|---|
| `risk/prognostic.py` | 예후 검증 메트릭(보정도·Harrell C·Brier) — 합성 자기검증 완료·실데이터 게이트 | [거버넌스 §7](risk-model-governance.md) · [화이트페이퍼](../whitepaper-clinical-risk-localization.md) |
| `risk/trajectory.py` | 파생 riskScore 시계열 악화 기울기(24h 최소제곱+EWMA) | platform-expansion-v2 §2 |
| `risk/applicability.py` | 모델×인구 적응 가드레일(소아 등 적응 밖 미산출·표준 사유) | [스펙 §0](clinical-algorithm-spec.md) |
| `risk/model_registry.py` | 모델별 검증 3단계(stages/level) → 웹 "모델 검증 수준" 표기 | [거버넌스 §7](risk-model-governance.md) |
| `risk/drift.py` | 입력/출력 분포 드리프트(PSI) — 스냅샷 축적 게이트 | [거버넌스 §5](risk-model-governance.md) |
| `risk/sex_util.py` | 성별 정규화(불명→산출 보류·침묵 폴백 금지) | [스펙 §0](clinical-algorithm-spec.md) |

## 5. AI/LLM 경로 (외부 AI 서버 소비 — 트윈 내 학습모델 없음)

| 경로 | 구성 | 정본 문서 |
|---|---|---|
| 임상 서술·Q&A (`/narrative`·`/assist`) | AI 서버(WeRU.B) qwen2.5 — seed 결정성·confidence≥0.49 근거 게이트·서킷브레이커 | [LLM 규제 트랙](../05-regulatory/README.md) · SOUP-L1~L3 · [V&V S10](../05-regulatory/vnv-protocol.md) |
| DUR 약물검토 (`/drug-check`) | AI 서버 정본 `dur_check`(구조화·LLM 미개입 — 환각 구조적 0) | V&V S10-2(정답셋 25/25) |
| MCP 서버 (`twin/mcp_server.py`) | 트윈 읽기 표면 15도구 노출(비식별 기본·writeback 4중 게이트) | [mcp-integration](../mcp-integration.md) · SOUP-19 |

---
*본 카탈로그는 인덱스다 — 수치·계수의 정본은 링크된 명세/논문집이며, 상충 시 원 논문·가이드라인이 우선한다.*
*신규 모델·모듈 추가 시: 본 카탈로그 + 임상이면 스펙·논문집(+빌드) · 외부 소프트웨어면 SOUP · CVD 계열이면 model_registry 동반 갱신.*
