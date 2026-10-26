# 메디컬 디지털 트윈 — 기술 기반 소개 (이론·논문·오픈소스·구조)

> 최종 갱신: 2026-09-03 (v1.20.88) · 종합 개요: [00-PROJECT-OVERVIEW](00-PROJECT-OVERVIEW.md) · 외부 인계: [HANDOFF](HANDOFF.md)
> 🗂 **전 모델 인덱스**(백서·명세·원 출처 링크): [model-catalog](02-design/model-catalog.md) — 신규 모델/엔진 추가 시 카탈로그 등재가 **CI 게이트**(`scripts/check_regulatory_docs.py`)다.
> 목적: 트윈 내부에 실제 사용된 과학적 이론·검증 논문·오픈소스·아키텍처를 한 문서로 소개. 각 항목은 코드 모듈과 1:1 매핑. 모든 임상 모델은 **공개 검증 계수 + worked example/vignette 교차검증**(추측 금지) 원칙.
> ⚠️ 본 표는 핵심 기반을 소개하며, v1.16 이후 추가분(**심장 0D 이온모델 Luo-Rudy 1991**·**심방세동 CHA₂DS₂-VASc/HAS-BLED**·**입원위험 Padua/KDIGO AKI/AWOL**·**간질환 FIB-4/MELD/Child-Pugh**·**폐렴 CURB-65**·**VTE Wells/Caprini**·**PE 중증도 PESI/sPESI + 2026 AHA/ACC 임상분류 A–E**[v1.20.73]·**PREVENT UACR/full add-on**[v1.20.82]·**소화기 출혈 Glasgow-Blatchford**[v1.20.83]·**급성 췌장염 BISAP**[v1.20.85]·**LLM 규제 대응**·**MCP-FHIR 서버**·**보안 하드닝**·**요청 계측 `telemetry.py`**[v1.20.75])의 전체 현황은 [00-PROJECT-OVERVIEW](00-PROJECT-OVERVIEW.md)·[model-catalog](02-design/model-catalog.md) 참조.

---

## 1. 아키텍처·기술 스택

**설계 철학**: 분리형(stand-alone) 의사결정 보조 서비스. 기존 HIS/PACS/AI와 **완전 격리** 배포(단일 VM·Docker Compose), 데이터를 *소비*하되 PHI는 미저장(하이브리드 PHI). 예비 IEC 62304 **Class A**(인간개입·disclaimer·비진단).

| 계층 | 기술 | 역할 |
|---|---|---|
| API | FastAPI 0.137.1 · Starlette 1.3.1 · Uvicorn 0.34.0 · Pydantic 2.11.10 | 라우팅·검증·OpenAPI |
| 시뮬레이션 | SimPy 4.1.1 | 이산사건(DES) 운영 트윈 |
| 수치 | NumPy 2.2.1 | 위험·예측·드리프트·예후 |
| 최적화 | OR-Tools 9.11.4210 (CP-SAT) | OR 블록 스케줄 |
| 생리 신호 | neurokit2 0.2.13 | ECG/PPG(아바타·R3) |
| 영상 | dicom2nifti 2.6.1 + lean 변환 | DICOM→NIfTI 스테이징 |
| 데이터 | PostgreSQL(psycopg 3.2.3)·SQLAlchemy 2.0.36·Alembic 1.14.0 | 파생 상태·감사·마이그레이션 |
| 캐시/큐 | Redis 5.2.1 | 캐시·잡큐·SSE 버전키·SMART 토큰 |
| 스케줄 | APScheduler 3.11.0 | 워커 잡(인제스트·forecast·drift·브리핑) |
| 알림 | Apprise 1.9.3 | 다채널 전송 |
| 외부 | httpx 0.28.1 | HIS/AI/Orthanc 클라이언트(타임아웃·서킷) |
| 웹 | Next.js(App Router)·TypeScript·Three.js | 대시보드·3D 아바타 |

**복원력 패턴**: 서킷브레이커(`circuit.py`)·타임아웃·graceful 502·캐싱(`cache.py`)·SSE(버전키 폴링)·수치 폴백.

---

## 2. 임상 위험엔진 — 이론·논문 (`risk/`)

다모델 패널: 같은 입력에 복수 공인식 병기 + 인구적합·검증수준 표기(`model_registry.py`). 성별 불명·범위 외 외삽 거부(`sex_util.py`·연령 게이트).

| 모델 | 이론·논문 | 구현 | 검증 |
|---|---|---|---|
| **ASCVD PCE** | ACC/AHA Pooled Cohort Equations — Goff DC et al., *Circulation* 2014;129(25 Suppl 2):S49 | `clinical_pce.py` (White/Other 계수, 40~79) | 외부 앵커·단조성 (`test_risk_validation`) |
| **AHA PREVENT** | Khan SS et al., *Circulation* 2024 (성별·인종무관·CKM 통합) | `clinical_prevent.py` (10/30년 ASCVD·CVD·HF, HbA1c add-on) | bcjaeger/PooledCohort 프로그램 추출 + **참조 vignette**(50F→9.2%) |
| **K-CVD** | 한국 ASCVD 위험예측(2023) — NHIS-NSC 32만, PMC10593588 | `clinical_kcvd.py` (성별 Cox, ln(TC/HDL)·상호작용·요단백 서수) | **worked example** 남 2.51%·여 1.48% 재현 → preferred |
| **SCORE2 / SCORE2-AP** | *Eur Heart J* 2021;42:2439 / 2025;46(8):702 (범아시아·한국 재보정) | `clinical_score2ap.py` (2단계 region 보정, **✅ 라이브·활성**) | CRAN RiskScorescvd 남/여 계수+AP suppl Table5·**worked example 50M Low→10.3% 재현**·`_COEF_VERIFIED=True`(v1.20.4) |
| **UKPDS 56 CHD** | Stevens et al., *Clin Sci* 2001 (당뇨 특이 CHD) | `clinical_pce.py::ukpds56_chd_10yr` | 단위무관 비율·정의역 가드 |
| **CKD-EPI 2021 eGFR** | race-free 표준식(성인) | `clinical.py::egfr_ckd_epi_2021` | MDCalc 대조·KDIGO 단계 |
| 종합 위험지수 | 비공인 휴리스틱(참고용) | `clinical.py::risk_index` | disclaimer·비공인 표기 |

**보조 이론**: KDIGO 알부민뇨 범주(요단백 매핑)·인구 적합성 caution(PCE 한국인 과대 — PMID 26255683·PMC7332332).
**거버넌스**: 모델 검증수준(구현→타당도→예후) `model_registry.py`, 입력 가정 플래그(`ascvdSbpAssumed`·`kcvdInputsAssumed`), 계수 갱신 변경통제 [PCCP](05-regulatory/pccp-draft.md).

---

## 3. 환자 아바타 공동진화 — R1 생리 · R2 형상 · R3 전기생리

GPU 없는 트윈 + AI 서버(RTX5080) 공동연산. 트윈=오케스트레이션·렌더·거버넌스, AI=중연산. 출력 인터페이스 락(엔진 교체 무변경).

### R1 — 생리 (0D 축소차원 물리, `sim/organ.py`)
| 장기 | 이론 | 구현 |
|---|---|---|
| 심혈관 | **2-element Windkessel** 혈류역학 | `cardiovascular_0d` (R·C·SV·HR→동맥압 파형) |
| 심근 활동전위 | **FitzHugh-Nagumo**(흥분성·불응기) | `cardiac_ap` (자극 캡처·AP 파형) |
| 폐 | 단일구획 폐 역학 | `respiratory_0d` (분당환기·기도압) |
| 신장/약동 | **1구획 PK**(eGFR 보정 클리어런스) | `renal_pk` (약물 축적) |
- 실측 HR·SBP로 환자별 캘리브(`calibrate_*`). AI `werub-physio-v1`(다계통 ODE+커플링) 격상, 0D 폴백.

### R2 — 형상 (영상→메시)
- **TotalSegmentator**(nnU-Net 기반 분할) → **marching cubes** 표면 메시 → **glTF**(비식별·미영속). 트윈은 Orthanc CT→**NIfTI.gz** 스테이징(HMAC 서명 URL·짧은 TTL), AI 비동기(202+폴링). 다장기 roi(폐·신장·간·심장).
- 렌더: 웹 **Three.js GLTFLoader**(bbox 정규화·호흡/박동·위험색).

### R3 — 전기생리 (EP)
- AI `cardiac-ep`(**eikonal-surrogate** 표면 LAT) → glTF **`_LAT`** 정점속성 히트맵 + **12-lead ECG**(neurokit2). 다중 개시부·이방성 전도(v1.1)·engine provenance(IEC 형상관리).
- 후속 옵션(AI R&D): 신경연산자 대리모델(BLNM/LNODE/timeactML) — openCARP(CPU/MPI) ground-truth 학습, 출력 인터페이스 불변.

---

## 4. 운영 트윈 — DES·예측·최적화·조기경보·드리프트·예후

| 기능 | 이론 | 구현 |
|---|---|---|
| 운영 시뮬 | 이산사건 시뮬레이션(DES) | `sim/des.py`·`scenarios_p2.py` (병상·ICU·ER·OR, SimPy) |
| 단기 예측 | **Holt-Winters**(가법 지수평활) | `forecast.py` (numpy 자체 구현·naive 폴백·"축적중" 정직표기) |
| OR 스케줄 | **CP-SAT** 제약 최적화 | `sched/or_schedule.py` (OR-Tools, 워커 한정) |
| 위험 궤적 | 24h 기울기 | `risk/trajectory.py` (`patient_risk_deteriorating`) |
| **임상 악화 조기경보** | **NEWS2** — Royal College of Physicians 2017 | `risk/news2.py` (7 파라미터 결정적 표·밴드·red flag) + `/early-warning`·병동 결선·HIS EWS 교차검증 |
| 예지보전(PdM) | 룰 기반 고장률 가중 | `risk/pdm.py` (failure/maintenance) |
| **드리프트 탐지** | **PSI**(Population Stability Index)·KS | `risk/drift.py`·`drift_monitor.py` (<0.1 안정·>0.25 유의, 워커 일1회) |
| **예후 검증** | **보정(calibration)·Harrell C-index·Brier score** | `risk/prognostic.py` (검열 처리·합성검증, 실데이터 게이트) |

---

## 5. 영상·AI 통합 (`routers/imaging.py`·`clients/ai.py`)

- **RAG**(검색증강생성) — 의학 지식 질의(`/knowledge`), **의료진 개인/팀 격리**(ns 메타 필터·호출측 재필터 안전망), 근거 결합(SBAR evidence).
- **약물 안전** — DUR(식약처 7유형)·ADR(부작용 예측)·상호작용(`/drug-check`).
- **거버넌스 불변식**: 온디맨드·미저장·감사·비식별(name/mrn 미전송)·PHI-ID 정규식 차단.

---

## 6. 상호운용·보안·규제

| 영역 | 표준·이론 | 구현 |
|---|---|---|
| 임상 데이터 | **HL7 FHIR R4** | HIS 온디맨드 read·RiskAssessment/DocumentReference write-back |
| 인증연계 | **SMART on FHIR**(OAuth2·**PKCE**·id_token HS256) | `/smart/launch·callback`, per-user 토큰(IDOR 차단) |
| 딥링크 | **HMAC** launch 토큰(HIS 공유 시크릿) | 차트 버튼→8h 세션 |
| 감사 | **ATNA** 지향 접근 감사·이상탐지 | `audit.py`·`audit_anomaly.py`(burst/volume/offhours, actor 마스킹) |
| 보안 | SSRF allowlist·경로 traversal 차단·서킷·비밀 .env | `security.py`·`clients/__init__.py::safe_seg`·mesh allowlist |
| SW 수명주기 | **IEC 62304** | 추적성 S1~S10·SDLC([traceability](03-analysis/iec62304-traceability.analysis.md)) |
| 위험관리 | **ISO 14971** | [FMEA](05-regulatory/fmea-worksheet.md)(**26 모드**·RPN·조치필요 F23/F24) |
| 형상·공급망 | **SBOM(CycloneDX)**·**SOUP**(§8.1.2) | [sbom](05-regulatory/sbom.md)·[soup-requirements](05-regulatory/soup-requirements.md)(SOUP-01~20+LLM L1~L3) |
| 변경통제 | **FDA PCCP/TPLC**(2025) | [pccp-draft](05-regulatory/pccp-draft.md) |
| 검증 | V&V 프로토콜·CI 게이트 | [vnv-protocol](05-regulatory/vnv-protocol.md), **pytest 842**·pip-audit·규제문서 stale 게이트 |

---

## 7. 오픈소스 의존성(SOUP) 요약
프로덕션 런타임 17개 핀 고정 — 용도·위험·통제는 [SOUP 인벤토리](03-analysis/soup-inventory.analysis.md), 기능/성능 요구는 [SOUP 요구명세](05-regulatory/soup-requirements.md). CVE 지속감지=CI `pip-audit`. 핵심: FastAPI/Starlette(웹)·SQLAlchemy/psycopg(데이터)·NumPy/SimPy/neurokit2/OR-Tools/dicom2nifti(임상·연산)·APScheduler/Apprise(운영).

## 8. 출처 색인 (주요)
- PCE: Goff DC, *Circulation* 2014;129. · PREVENT: Khan SS, *Circulation* 2024 + bcjaeger/PooledCohort.
- K-CVD: PMC10593588(2023). · SCORE2: *Eur Heart J* 2021;42:2439 · SCORE2-AP 2025;46(8):702.
- UKPDS56: Stevens, *Clin Sci* 2001. · CKD-EPI 2021(race-free). · NEWS2: RCP 2017.
- Windkessel·FitzHugh-Nagumo(1961)·1구획 PK. · Holt-Winters. · PSI·Harrell C·Brier.
- TotalSegmentator(nnU-Net)·marching cubes·glTF·NIfTI·Three.js. · openCARP·eikonal·neurokit2.
- MedGemma(Google HAI-DEF). · FHIR R4·SMART on FHIR·IEC 62304·ISO 14971·IMDRF SaMD·FDA PCCP.
- 신규 서베이/근거: [reference-survey-2026-06-21](01-plan/reference-survey-2026-06-21.md)·[addendum](01-plan/reference-survey-addendum-2026-06.md)·[biophysical](01-plan/reference-biophysical-sim-survey-2026-06.md).

> ⚕️ 전 임상 출력은 **의사결정 보조·비진단**, disclaimer·비식별·미저장·감사 적용. 임상 통합 시 IEC 62304 Class 재평가.
