# 임상 알고리즘 검증 논문집 — 의료진 검토용

> 작성 2026-07-14. 대상: 메디컬 디지털 트윈이 산출하는 **모든 위험 점수·모델**과 **트윈 구성(아키텍처)**을
> 의료진 검토가 가능한 논문 형태로 상세화. 각 항목은 초록·배경·방법(수식/변수)·검증·트윈 구현·임상 해석·한계·
> 참고문헌 구조를 따른다.
>
> **정본 근거**: [clinical-algorithm-spec](../../02-design/clinical-algorithm-spec.md)(출처 추적 스펙) ·
> [00-TECH-FOUNDATIONS](../../00-TECH-FOUNDATIONS.md)(기술 기반). 본 논문집은 정본 명세를 논문 서술로 확장한
> 것이며, **계수·컷오프는 전부 권위 출처에서 전사**(날조 금지)했다. 상충 시 원 논문/가이드라인이 우선한다.

---

## 목차

| # | 도메인 | 파일 | 항목 |
|---|---|---|---|
| 0 | 개론·아키텍처 | (본 문서) | 트윈 구성·설계 철학·데이터 소싱·거버넌스 |
| 1 | 심혈관 위험 | [01-cardiovascular](01-cardiovascular.md) | K-CVD · PREVENT · SCORE2-AP · ASCVD-PCE · UKPDS 56 · 종합 위험지수 |
| 2 | 신장 | [02-renal](02-renal.md) | CKD-EPI 2021 (eGFR) · KDIGO CKD 위험범주 · KDIGO AKI 병기 |
| 3 | 심방세동 | [03-afib](03-afib.md) | CHA₂DS₂-VASc · HAS-BLED |
| 4 | 정맥혈전색전(VTE) | [04-vte](04-vte.md) | Padua · Caprini RAM · Wells PE · Wells DVT · PESI/sPESI · AHA/ACC 2026 A–E |
| 5 | 조기경보·섬망 | [05-early-warning](05-early-warning.md) | NEWS2 · AWOL |
| 6 | 간질환 | [06-liver](06-liver.md) | FIB-4 · APRI · MELD 3.0 · MELD-Na · Child-Pugh |
| 7 | 폐렴 | [07-pneumonia](07-pneumonia.md) | CURB-65 |
| 8 | 소화기 출혈 | [08-gi-bleed](08-gi-bleed.md) | Glasgow-Blatchford(GBS) |
| 9 | 급성 췌장염 | [09-pancreatitis](09-pancreatitis.md) | BISAP |

---

## 개론 논문 — 메디컬 디지털 트윈의 구성과 임상 결정지원 원리

### 초록 (Abstract)

메디컬 디지털 트윈은 병원 정보시스템(HIS)·의료영상저장전송시스템(PACS)·의료 AI 서버와 **완전히 분리된
독립 의사결정 보조 서비스**로서, 이들 시스템의 데이터를 *소비*하되 보호대상 건강정보(PHI)를 영구 저장하지
않는다. 트윈은 (1) 공표된 임상 위험 점수를 다모델 패널로 병기하는 **임상 위험엔진**, (2) 축소차원(0D) 물리·
전기생리·형상 모델로 구성된 **환자 아바타**, (3) 이산사건 시뮬레이션·예측·조기경보의 **운영 트윈**을 통합한다.
모든 위험 산출은 **참고용 결정지원(CDS)이며 진단이 아니다**. 본 논문은 트윈의 계층 구조, 데이터 소싱 원리,
근거 추적성(traceability), 규제 정합(IEC 62304 Class A·ISO 14971)을 기술한다.

### 1. 설계 철학

- **분리형(stand-alone)**: 기존 HIS(Hospital RUN)·PACS(Orthanc)·AI(WeRU.B)와 격리 배포(단일 VM·Docker
  Compose). 트윈은 이들의 API를 온디맨드 소비하며, 원천 시스템의 동작에 개입하지 않는다.
- **하이브리드 PHI**: 임상 입력을 트윈이 **직접 캡처하지 않고** HIS FHIR에서 소싱한다(그림자 기록 방지).
  파생 상태·감사 로그만 영속하고, 환자 식별정보·원천 관측치는 미저장·미캐싱(요청 스코프 한정).
- **예비 IEC 62304 Class A**: 전 출력은 인간 개입 전제의 CDS이며, 화면·응답마다 "참고용·비진단" 고지를
  수반한다. 트윈은 자율적으로 임상 행위를 실행하지 않는다.

### 2. 계층 아키텍처

| 계층 | 기술 | 역할 |
|---|---|---|
| API | FastAPI · Starlette · Uvicorn · Pydantic | 라우팅·검증·OpenAPI |
| 시뮬레이션 | SimPy | 이산사건(DES) 운영 트윈 |
| 수치 | NumPy | 위험·예측·드리프트·예후 |
| 최적화 | OR-Tools (CP-SAT) | 수술실 스케줄 |
| 생리 신호 | neurokit2 | ECG/PPG(아바타) |
| 영상 | dicom2nifti | DICOM→NIfTI 스테이징 |
| 데이터 | PostgreSQL·SQLAlchemy·Alembic | 파생 상태·감사·마이그레이션 |
| 캐시/큐 | Redis | 캐시·잡큐·SMART 토큰 |
| 웹 | Next.js·TypeScript·Three.js | 대시보드·3D 아바타 |

**복원력**: 서킷브레이커·타임아웃·graceful 502·비PHI 집계 캐싱·수치 폴백. 외부(HIS/AI/PACS) 호출은 전부
타임아웃·서킷으로 격리된다.

### 3. 임상 위험엔진 — 다모델 패널

동일 입력에 대해 복수의 공표 위험식을 **병기**하고, 인구 적합성·검증 수준을 함께 표기한다(모델 레지스트리).
성별 불명·정의역 외 외삽은 거부(fail-safe→None)하여 추측 산출을 방지한다. 위험엔진의 핵심 원칙:

- **계수 날조 절대 금지**: 모든 계수·컷오프는 원 논문/가이드라인에서 전사하며, worked example 재현을 검증
  게이트로 삼는다. 검증 출처가 없는 계수는 활성화하지 않는다(계수 게이트).
- **fail-safe**: 입력 부족 시 산출을 생략(None)하고 결측을 표면화한다(과소평가 가능성 경고).
- **근거 추적성**: 각 산출 수치는 화면에서 계산식·해석·출처·검증예를 인라인으로 추적할 수 있다
  (`riskEvidence.ts`·`EvidenceDetails`).

세부 모델은 도메인별 논문(1~7)에서 다룬다.

### 4. 환자 아바타 — R1 생리 · R2 형상 · R3 전기생리

GPU가 없는 트윈 본체와 AI 서버가 공동 연산한다(트윈=오케스트레이션·렌더·거버넌스, AI=중연산). 출력
인터페이스를 고정하여 연산 엔진 교체 시 트윈 무변경을 보장한다.

- **R1 생리(0D 축소차원 물리, `sim/organ.py`)**: 심혈관=2요소 Windkessel 혈류역학, 심근 활동전위=검증
  이온 모델(Luo-Rudy 1991, `sim/cardiac_lr1.py`)·간이 모델(FitzHugh-Nagumo), 폐=단일구획 역학, 신장/약동=
  1구획 약동학(eGFR 보정 클리어런스). GPU 확보 시 동일 파이프라인으로 풀 3D(openCARP·SimVascular) 교체.
- **R2 형상(영상→메시)**: TotalSegmentator(nnU-Net) 분할 → marching cubes 표면 메시 → glTF(비식별·미영속).
  Orthanc CT→NIfTI 스테이징(HMAC 서명 URL·짧은 TTL), AI 비동기 처리(202+폴링).
- **R3 전기생리(EP)**: AI `cardiac-ep`(eikonal-surrogate 표면 국소활성시각 LAT) → glTF 정점속성 히트맵 +
  12-lead ECG(neurokit2).

**환자별 정밀 캘리브레이션**은 역문제 특성상 별도 설계·검증 게이트로 분리되어 있다
([pulse-patient-calibration](../../01-plan/features/pulse-patient-calibration.plan.md)).

### 5. 운영 트윈

이산사건 시뮬레이션(병상·ICU·ER·OR), 단기 예측(Holt-Winters), 수술실 스케줄 최적화(CP-SAT), 위험 궤적
(24h 기울기), 임상 악화 조기경보(NEWS2), 드리프트 탐지(PSI·KS), 예후 검증(보정·Harrell C-index·Brier
score, 실데이터 게이트)을 포함한다.

### 6. 데이터 소싱 — HL7 FHIR R4 · SMART on FHIR

트윈은 임상 입력을 HIS FHIR에서 **온디맨드로 읽는다**(SMART Backend Services·`system/*.read` 스코프). 정본
코드↔시스템 매핑(HIS 확정·E2E 검증):

| system | code | 의미 | 트윈 소비 |
|---|---|---|---|
| `http://loinc.org` | 9269-2 | GCS 총점 | CURB-65 착란·NEWS2 |
| `http://loinc.org` | 80288-4 | ACVPU 의식 | 착란·NEWS2 |
| `urn:hospital-run:childpugh` | child-pugh-score/class | Child-Pugh | authoritative 소비 |
| `urn:hospital-run:hepatic` | ascites·meld-score | 복수·MELD | Child-Pugh·MELD |
| `urn:hospital-run:device` | central-line | 중심정맥관 | Caprini 2점 |
| `urn:hospital-run:procedure` | {code}+text | 수술 | Caprini·Wells |

관측치는 `effectiveDateTime`으로 **최신값을 선택**하고 측정 시각을 배지로 표기한다(신선도). HIS가 계산한
Child-Pugh·MELD는 authoritative로 우선 소비하고, 트윈 파생값은 병기·불일치 경고한다.

### 7. 거버넌스 · 근거 추적성

- **모델 레지스트리**(`risk/model_registry.py`): 모델별 검증 stages·level·note.
- **V&V 프로토콜**(S1~S9)·**테스트 매핑**(`tests/test_*.py`).
- **위험관리(FMEA·ISO 14971)**·**SBOM(CycloneDX)**·**SOUP** 인벤토리.
- **오염 방지**: 검사 분석물질 추출 시 근연 분석물질 오염 배제(혈청 Cr↔요 Cr/ACR·HDL↔Non-HDL·총빌리루빈↔
  직접빌리루빈 등, `_serum_cr_obs`·`_name_matches`).

### 한계

- 트윈은 **진단 기기가 아니다**. 전 산출은 참고용 CDS이며 개별 임상 판단·최신 가이드라인이 우선한다.
- 0D 물리·아바타는 GPU 부재 환경의 개념검증(PoC)이며, 환자별 정밀 개인화는 별도 게이트(실데이터·역문제 검증)에
  종속된다.
- 예후 검증(보정·C-index·Brier)은 실데이터 코호트가 확보되기 전까지 합성 검증에 머문다.

### 참고문헌

1. IEC 62304:2006/AMD1:2015 — Medical device software — Software life cycle processes.
2. ISO 14971:2019 — Medical devices — Application of risk management to medical devices.
3. HL7 FHIR R4 · SMART App Launch Framework (SMART on FHIR).
4. 각 임상 모델의 원 논문·가이드라인은 도메인별 논문(1~7)의 참고문헌 참조.

---
*본 논문집은 살아있는 문서다. 신규 점수 추가·계수 갱신 시 본 논문집 + [clinical-algorithm-spec](../../02-design/clinical-algorithm-spec.md) + `model_registry` + [vnv-protocol](../../05-regulatory/vnv-protocol.md)을 동반 갱신한다.*
