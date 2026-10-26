# Plan: Phase 5 — 가상 환자 아바타 / 메디컬 트윈 고도화

> PDCA: Plan / Level: Enterprise(R&D) / 작성일: 2026-06-09
> 근거: 연구·오픈소스 동향 보고서(medical_digital_twin_report) + 현 플랫폼(Phase 1~4 라이브)

## 1. 목표 / 비전
환자 진료·검사·생체 데이터를 학습·연산해 **"가상 환자 아바타"** — 질병 변화 추이 추적, 합병증 선제 예측, 생활습관·약물 시뮬, 자연어 가이드 — 를 구현. 보고서의 하이브리드 파이프라인(생리엔진 → 의료LLM → 3D/시계열)을 **우리 실전 통합(HIS/PACS/AI)** 위에 얹는다.
- **환자 중심 기준점**: 모든 차원(병상·기기·생체·영상·임상·위험·지식)을 **환자 한 명(Patient Anchor)** 으로 묶는다(P5-0).
- **의료진 중심 효용**: 데이터가 아니라 **의사결정·시간·안전**에 기여 — 단일화면·워크리스트·근거·인계(§4.5).

## 2. 현황 격차 (보고서 대비)
| 보고서 역량 | 현 플랫폼 | 격차 |
|------|------|------|
| 전신 생리·대사 연산(Pulse) | 자체 0D Windkessel/FHN(혈압·활동전위) | 혈당·호흡·약물대사·전신 통합 없음 |
| 의료 LLM 진단·가이드(MedGemma) | MedGemma 영상판독만 | 환자 대화/가이드("두뇌") 없음 |
| 시계열 합병증 예측 | 단일 위험(재입원/합병증) | 시점·궤적 예측 없음 |
| 생활습관 시뮬(식이·운동→혈당) | What-if는 운영/생체뿐 | 만성질환 행동 시뮬 없음 |
| 3D 환자 아바타 | 병원/마커 3D | 신체 아바타·생체 스트림 아님 |
| 페르소나 환자(PatientSim) | 없음 | 교육/시나리오 시뮬 없음 |
| 의료진 개인 지식 RAG | 없음 | 자료/논문 근거 질의 없음 → P5-6(무의존) |
| **HIS 차트 연계** | 읽기만(FHIR 소비) | 차트에 통찰 노출 없음 → P5-7(딥링크·SMART·CDS·write-back) |
| **실전 통합(강점)** | HIS·PACS·AI·운영전영역·영상판독·무영향 | (레퍼런스 대비 우위) |

### 2.1 데이터 가용성 (★검증 완료 — 기획 전제 수정)
- 데모 환자(...d0000b): **당뇨/이상지질 스냅샷**(HbA1c 7.8%·FBS 158·LDL 162·TC 248·Cr 1.0) 보유.
- ⚠️ **과거 시계열 없음**: FHIR Observation 100건이 **전부 동일 날짜(2026-05-28)**, 동일 분석물의 복수 값도 같은 초 시드 중복 → **수개월 추세 데이터 부재**.
- 결론: "과거 추세 기반 시계열 예측"은 **현재 불가**. 대신 **단일 스냅샷 → 검증 위험엔진 미래 투영(projection)**으로 전환(아래 P5-1). 진성 종단 추세는 데이터 누적/웨어러블(외부·향후) 후.
- ✅ **해결책(조사 반영)**: **Synthea(MITRE)** 로 종단 합성 당뇨 코호트(FHIR R4) 생성 → 시계열·질병진행 모델을 **개발·검증**(비PHI 샌드박스), 실데이터 누적 시 교체. → [survey](../reference-medical-twin-survey-2026.md) §1.
- ⚠️ **신원 크로스워크 검증(P5-0)**: HIS FHIR Patient는 **MRN identifier**(`urn:hospital-run:mrn`=`P2026-00XX`) 보유 → 크로스워크 키 = **MRN ↔ DICOM PatientID(0010,0020)**. **단 현 PACS는 무관한 공개 데모 영상**(Rubo DEMO·CompressedSamples)이라 **영상↔환자 매칭 불가** — 메커니즘은 설계하되, 시연/검증은 **실연동 PACS 또는 매핑 시드** 필요(미매핑 명시). 비영상 차원(병상·기기·생체·임상·위험·지식)은 `Patient/{id}`로 즉시 연결 가능.
- ⚠️ AI 챗: `clinical_qa`/`medical_reasoning`/`medical_patient_education`/`medical_drug_analysis`/`triage` 확인 — P5-2 가능. **forecast 엔드포인트는 없음**(우리가 위험엔진 구현).

## 3. 채택 레퍼런스 → 매핑
> 추가 조사: [reference-medical-twin-survey-2026](../reference-medical-twin-survey-2026.md) (Synthea·UKPDS·심장생태계·가상환자LLM).

| 오픈소스 | 역할 | 우리 적용 |
|------|------|------|
| ⭐ **Synthea**(MITRE, Apache-2.0) | 종단 합성 환자 FHIR 생성 | **시계열 부재 해결** — 합성 코호트로 P5-1 개발·검증(비PHI) |
| **Pulse Physiology Engine**(Kitware, CPU) | 전신 생리·대사 수치 백엔드 | 0D 모델 대체/보완(생체 트윈 신뢰성↑) |
| **MedGemma / 의료 LLM** | 진단·가이드 "두뇌" | AI서버 `clinical_qa`·`medical_reasoning`·`medical_patient_education`·`medical_drug_analysis`·`triage`(확인됨) |
| **PatientSim**(MIMIC-IV 페르소나) | 페르소나·시나리오 | 교육/QA용 가상환자(선택) |
| **검증 위험엔진**(보고서 §2 대안) | 합병증 미래 위험 투영 | **UKPDS**(당뇨 합병증)·**ASCVD/Framingham**(심혈관)·**KDIGO**(신장) — 단일 스냅샷에서 동작 |

## 4. 단계별 계획

### P5-0. 환자 중심 데이터 기준점 (Patient Anchor & Patient-360)  🧭기반·선행
**목적**: 모든 트윈·연동 데이터(병상·기기·생체·영상·임상·위험·지식)를 **단일 환자 기준점**으로 묶어, 어느 차원에서든 동일 환자로 연결. P5-1~6이 여기에 플러그인.
- **정준 앵커(Canonical Anchor)**: `Patient/{fhirId}`(HIS FHIR Patient ID)를 전 시스템 **조인키로 표준화**. 모든 트윈 state의 `patientRef`를 이 형식으로 정규화.
- **신원 크로스워크(MPI-lite)**: FHIR `Patient/{id}` ↔ **MRN**(`urn:hospital-run:mrn`=`P2026-XXXX`) ↔ **DICOM PatientID(0010,0020)** ↔ encounter/bed. 영상-환자는 **MRN=DICOM PatientID** 매핑(QIDO PatientID 필터). ⚠️ **현 PACS는 무관 데모영상이라 매칭 0** → 실연동 PACS/매핑 시드 후 활성, 미매핑은 명시 플래그(은폐 금지). 비영상 차원은 `Patient/{id}`로 즉시.
- **Patient-360 집계**: `GET /api/v1/patients/{id}/overview` — 한 환자의 전 차원 조인:
  - 인구학·임상(온디맨드 FHIR·감사) · 현재 병상(facility 트윈) · 배정 기기 · 환자 트윈(위험) · 생체 트윈(활력→혈류역학) · 영상 스터디(PACS) · 위험 투영(P5-1) · 지식 근거(P5-6).
  - 하이브리드: 식별/임상은 **온디맨드·미저장·감사**, 트윈엔 파생·관계만.
- **연결 규칙(relations 표준화)**: 병상↔환자(`occupies`), 기기↔환자(`assigned`), 영상↔환자(`imaged`), 담당의↔환자(`cared-by`), encounter 컨텍스트.
- **수용기준**: 한 환자 ID로 6차원 조인 일관, 미매핑 영상 명시, 식별데이터 미저장·접근 감사.

### P5-1. 합병증 위험 투영 + 생활습관 What-if  ⚡무의존·우선
- **검증된 위험엔진**으로 단일 스냅샷(나이·성·HbA1c·BP·지질·흡연·Cr)에서 **합병증 미래 위험 투영**:
  - **UKPDS Outcomes**(당뇨: 관상동맥·뇌졸중·신부전), **ASCVD/Framingham**(10년 심혈관), **KDIGO**(eGFR→CKD 단계).
  - eGFR은 CKD-EPI(Cr·나이·성)로 계산. 10년/등가 시점 위험 % 산출(투영선).
- **생활습관·복약 What-if**: 입력 변경(HbA1c −1%p, 금연, statin로 LDL↓, BP↓) → 위험 재계산·델타.
- 구현: 순수 위험식 모듈(`risk/clinical.py`, 의존 없음) — **UKPDS OM2·ASCVD Pooled Cohort·CKD-EPI 공개계수** + 논문 케이스 백테스트. 환자 랩 온디맨드. AI는 `medical_patient_education`로 설명 보조(선택).
- ★진성 종단 추세(시계열)는 데이터 누적 후 — 현재는 "스냅샷→투영". **개발/검증은 Synthea 종단 합성 코호트**로 수행.
- 산출: `/api/v1/patients/{id}/risk-projection`, 환자 상세 위험 투영·What-if UI.
- **수용기준**: 동일 입력 재현성, 알려진 케이스(UKPDS 예시) ±오차 내, 입력 경계 검증, 참고용 disclaimer.

### P5-2. 가상 환자 아바타 대화 (의료 LLM "두뇌")  ⚡무의존
- **설계 패턴(조사 반영)**: **RAG + 역할분리**(AIPatient: RAG+다중에이전트 패턴) — 환자 컨텍스트 검색 후 LLM 응답. 평가는 **MedAgentBench**(FHIR 가상EHR)/AgentClinic 방식. → [survey](../reference-medical-twin-survey-2026.md) §5.
- AI서버 **`clinical_qa`/`medical_reasoning`/`medical_patient_education`/`medical_drug_analysis`**(확인됨)에 **비식별 환자 컨텍스트**(나이·성·진단·랩 요약, 이름 제외) 주입 → "상태/주의점/생활지도/약물" Q&A.
- 온디맨드(컨텍스트 일시 주입, **미저장·감사**). 환자명 등 직접식별자 미전송.
- 산출: `/avatar` 대화 UI(환자 선택 → 질문 → LLM 응답 + 출처/disclaimer).
- **수용기준**: 컨텍스트에 직접식별자 미포함(단언), disclaimer 노출, 환각 방지 안내.

### P5-3. Pulse 생리엔진 연동 (전신 생리)  🔬통합 스파이크 → ⏸️보류(검증됨)
- twin 서비스가 Pulse(CPU) 잡 실행: 나이·성·만성질환·활력 → 심박·혈압·호흡·혈당·약물반응 스트림.
- ★ **스파이크 결과(2026-06-09, 격리 컨테이너)**: **Kitware Pulse는 pip 미제공**.
  - PyPI `pulse-engine`(0.2.13)=물리엔진 아님(langchain·celery·yt-dlp 등 잡다 의존, **타이포스쿼트 의심·설치 금지**), `pypulse`=천문 패키지, `pulse`=빌드 실패.
  - → 진짜 엔진은 **C++/CMake 소스 빌드 또는 Kitware SDK** 필요(무거운 전용 통합·별도 이미지).
- **결정**: 보류. **현 0D(Windkessel/FHN) 모델 유지**. 격상 시 별도 `pulse-worker` 이미지(소스 빌드)로 격리 — 일정·자원 확보 후.
- 산출(향후): 0D → Pulse 출력으로 생체 트윈 격상.

### P5-4. 3D 환자 아바타 시각화  🎨
- 생체 스트림(Pulse/0D) → 환자 신체 아바타에 실시간 매핑(ECG·혈압·호흡). Three.js. ECG는 **NeuroKit**(생체신호) 활용.
- 산출: `/organ` 또는 `/avatar`에 신체 아바타 + 시계열 패널.
- Phase 4(장기, GPU) 연계: **openCARP**(EP)+**biv-me**(영상→메시)+**NeuroKit**(ECG) 파이프라인(survey §4).

### P5-5. 페르소나 환자(PatientSim 개념)  🧪선택
- 교육·QA용 가상환자(증상·성격) 시나리오. 임상 아닌 시뮬/테스트베드.

### P5-6. 의료진 개인 지식 RAG (Clinician Knowledge Twin)  ⚡무의존·신규
- 의료진이 **자신의 논문·가이드라인·진료자료(PDF/문서)** 를 업로드 → **개인 지식베이스**로 색인, 근거(인용) 기반 질의.
- **환자 컨텍스트 융합**(P5-2 연계): "이 환자(비식별 요약)에 대해 **내 자료 근거로** 답해줘" → DoctorRAG식 지식+환자 융합.
- ★ **무의존**: AI서버 RAG 활용 — `/api/rag/index`(스마트 청킹)·`/api/rag/search`(벡터)·`/api/rag/ask` + `/api/medical/reference`·`/api/medical/knowledge/*`, 임베딩 **bge-m3(의학 다국어)**. **PaperQA2** 패턴(인-텍스트 인용·재랭킹·정확도) 참고.
- 트윈 책임: **의료진별 네임스페이스(컬렉션) 격리·업로드·접근제어·감사**. (색인/검색 연산은 AI서버)
- 데이터 모델: `knowledge_doc`(docId·ownerClinicianId·title·source·collection·status), 검색은 owner 필터.
- 산출: `/api/v1/knowledge/*`(upload/list/search/ask/delete), `/knowledge` UI(내 자료 업로드·질의·인용 표시).
- **보안/PHI**: 업로드 자료는 원칙적 **비PHI(문헌·가이드라인)**. 환자 식별정보 포함 자료 업로드 금지 가드(경고/검사), 소유자 외 접근차단, 접근 감사. 융합 시 환자 컨텍스트는 비식별만.
- **수용기준**: 의료진 A의 자료가 B 검색에 노출되지 않음(격리 단언), 인용 출처 표기, 비소유자 403.

### P5-7. HIS 의료차트 연계 (EMR Chart Integration)  🔗차트 워크플로
**목적**: 트윈 통찰(Patient-360·위험투영·영상판독·근거)을 의료진의 **실제 차트(HIS) 워크플로 안/옆**에서 보게 한다 — 별도 사일로 금지. (의료진은 차트를 떠나지 않음)
- **연계 패턴 (난이도·리스크 순)**:
  1. **딥링크**(최소·우선): HIS 차트에서 `Patient/{id}` 컨텍스트로 twin **Patient-360 열기**(버튼/iframe). HIS UI 소폭 변경, **무영향**.
  2. **SMART on FHIR 임베드**: twin을 차트 내 패널로 임베드(launch context=patient/encounter, OAuth2). HIS의 SMART App Launch 지원 필요.
  3. **CDS Hooks 카드**: 차트 열람/처방 시 HIS가 twin 훅 호출 → 위험·근거·권고 **카드** 반환(`patient-view`·`order-select`).
  4. **FHIR Write-back**(거버넌스): 파생결과를 **AI 출처 표기** FHIR로 차트에 기록 — `RiskAssessment`(위험투영)·`DiagnosticReport`/`ImagingStudy` 주석(영상AI)·`DocumentReference`(SBAR·근거요약).
- **★ ADR-001 무영향 정합(핵심)**: 기본은 **읽기 + 딥링크/임베드**(prod HIS 미변경). Write-back은 **선택·거버넌스만** — HIS팀 협의·쓰기권한·**AI-flag·동의·철회·롤백**, 별도 리소스 네임스페이스. **무통제 prod 쓰기 금지.**
- **앵커**: P5-0 환자 기준점이 launch/link/hook 컨텍스트(`Patient/{id}`/encounter).
- **표준**: SMART on FHIR(App Launch), CDS Hooks(`patient-view`/`order-select`), FHIR R4(RiskAssessment·DiagnosticReport·DocumentReference·Subscription).
- **PHI/감사**: launch 토큰·컨텍스트 검증, 모든 차트연계 접근 감사, 동의 게이트(Q2) 연동.
- **수용기준**: 차트에서 **1클릭 Patient-360 진입**, write-back 시 AI 출처·철회 가능, **무통제 prod 쓰기 0건**.

## 4.5 의료진 가치 관점 (Clinician Value) 👩‍⚕️
> 원칙: 의료진은 **원자료가 아니라 의사결정·시간·안전**을 원한다. 모든 P5 기능을 "왜(근거)·무엇을(권고)·주의(disclaimer)"로 정렬. P5-0 환자 기준점이 이를 가능케 함.

| 의료진 효용 | 기능(매핑) | 효과 |
|------|------|------|
| 한눈에(인지부하↓) | **Patient-360 단일 화면**(P5-0) | 흩어진 병상·기기·영상·임상·위험·근거를 환자별 1화면 |
| 내 환자 우선순위 | **워크리스트**(담당의 배정 × 위험 × 알림 정렬) | 중요·악화 환자부터, 누락 방지 |
| 회진 지원 | per-patient **요약·변화·할 일**(SBAR형) | 회진 준비시간↓ |
| 의사결정 컨텍스트 | 위험 투영(P5-1) + **내 자료 근거**(P5-6) + AI 가이드(P5-2) | 근거·인용 기반 |
| 인계(handoff) | 자동 **SBAR 요약** 생성 | 교대 안전·시간↓ |
| 안전 알림 | 고위험·NEWS2·점검초과 **트리아지**(기존+P5-0 환자맥락) | 선제 대응 |
| 시간 절약 | 영상 **사전판독**(imaging)·자동 요약 | 잡무↓ |
| **차트 안에서** | **HIS 차트 딥링크/임베드/CDS 카드**(P5-7) | 워크플로 이탈 없이 통찰 |

- **역할별 뷰**: 의사(의사결정·근거), 간호(활력·알림·할 일/투약), 관리자(운영 KPI). RBAC 연계.
- **신뢰 가드레일**: 모든 임상 출력에 근거·출처·"진단 아님" 고정 표기, 환각 방지(P5-2/P5-6 RAG 인용).
- **측정 지표(효용 검증)**: 화면 전환 수↓, 회진/인계 시간↓, 알림 적시 대응률↑, 근거 클릭률.

## 5. 아키텍처 (환자 기준점 중심)
```
[HIS FHIR(랩·진단·활력) · PACS(영상) · 의료진 자료 · 웨어러블(향후)]
        │ 온디맨드(감사·미저장)
        ▼
 ┌─────────────────────────────────────────────────┐
 │  P5-0 환자 기준점 (Patient Anchor = Patient/{id})    │ ← 신원 크로스워크(FHIR↔DICOM↔bed)
 └───────┬───────┬───────┬───────┬───────┬──────────┘
         ▼       ▼       ▼       ▼       ▼
      위험투영  생체    영상판독  아바타   의료진RAG  (+운영/기기 트윈)
      (P5-1) (Pulse/0D)(imaging)(P5-2)  (P5-6)
         └───────┴───┬───┴───────┴───────┘
                     ▼
        [Patient-360 집계] ─▶ [의료진 뷰: 워크리스트·회진·인계·근거]
                     │
                     ▼  P5-7 (딥링크 / SMART on FHIR / CDS Hooks / FHIR write-back*)
        [HIS 의료차트] ◀───────  *write-back은 거버넌스·HIS팀·무영향 정합 시에만
```
- ADR-001 유지: 트윈은 오케스트레이션·파생·관계만, 무거운 연산(Pulse)은 격리 잡. **환자 앵커가 전 차원의 조인키.** **차트 연계는 읽기+딥링크 우선, 쓰기는 거버넌스.**

## 6. PHI / 규제
- 하이브리드 유지: 랩·활력·영상은 **온디맨드 컨텍스트(미저장·감사)**, 트윈엔 파생 궤적/위험만.
- 임상 의사결정 개입 시 SaMD·IEC 62304 재분류(Q3). 현 disclaimer 유지.

## 7. 리스크 & 선행
| 항목 | 구분 |
|------|------|
| P5-1·P5-2 | ⚡무의존(기존 FHIR·AI서버) — 즉시 가능 |
| **과거 시계열 부재**(검증됨) | 진성 추세 예측 불가 → **스냅샷 위험 투영**으로 전환. 종단은 데이터 누적/웨어러블 후 |
| P5-3 Pulse | 🔬빌드 통합 스파이크(격리 컨테이너로 무영향 보장, 설치 가능성 선검증) |
| 웨어러블/라이프로그 | ⛔외부(기기·데이터 연동 필요) |
| 위험모델 정확도 | **검증 모델(UKPDS/ASCVD/KDIGO) 채택 + 알려진 케이스 백테스트**, 참고용 한정 |
| 임상 적용 | 규제(SaMD/IEC 62304) 선행 |

### 7.1 검증 전략 (정확도 신뢰 확보)
- 위험엔진: **문헌 공개 계수**(UKPDS 82, Pooled Cohort/ASCVD, CKD-EPI) 구현 → **논문 예시 케이스로 단위테스트**(±허용오차).
- LLM: 직접식별자 미전송 단언, 응답 disclaimer·근거 표기, "진단 아님" 고정 문구.
- 종단 정확도: 데이터 누적 시 backtesting 도입(현재는 투영의 내적 일관성만 보장).

## 7.2 MVP · 의존성 · 사이징 (검토 보완)
### MVP (가장 작은 가치 슬라이스)
**P5-0 환자 앵커 + Patient-360(비영상 차원) + P5-1 위험 투영 + P5-7 딥링크.**
→ "의료진이 **한 환자를, 한 화면에서, 위험·근거와 함께, (HIS 차트에서 1클릭으로)** 본다." 영상 차원은 실연동 PACS 후.

### 의존성 맵
```
P5-0(기반) ─┬─▶ P5-1 위험투영        (의존: FHIR 랩)
            ├─▶ P5-2 아바타대화      (의존: AI서버 clinical_qa)
            ├─▶ P5-6 의료진 RAG       (의존: AI서버 /rag)
            └─▶ P5-7 차트연계 딥링크   (의존: P5-0 앵커 / 무영향)
P5-3 Pulse(독립·격리 스파이크) ─▶ P5-4 3D 아바타
P5-5 페르소나(독립·선택)
write-back/SMART/CDS = HIS팀(외부)
```
### 상대 사이징 / 선행
| 단계 | 크기 | 의존/선행 |
|------|:----:|------|
| P5-0 앵커·Patient-360 | M | — (기반) |
| P5-1 위험투영 | M | 공개계수 구현·백테스트 |
| P5-2 아바타대화 | S | AI서버 |
| P5-6 의료진 RAG | M | AI서버, 격리설계 |
| P5-7 딥링크 | S | P5-0 (무영향) |
| P5-7 SMART/CDS/write-back | L | **HIS팀(외부)** |
| P5-3 Pulse | L | 설치 스파이크(격리) |
| P5-4 3D 아바타 | M | P5-3/생체 |
| P5-5 페르소나 | S | (선택) |

### 보안·PHI 통합 (전 단계 공통 — 단일 원칙)
온디맨드·**트윈 미저장**·접근 감사 · 컨텍스트는 **비식별만**(이름·MRN 제외) · 의료진 자료 **소유자 격리** · 동의 게이트(Q2) · 모든 임상출력 **AI disclaimer·근거** · 차트 **무통제 prod 쓰기 0건**.

## 8. 우선순위 / 다음
1. ⭐ **P5-0 환자 기준점 + Patient-360**(기반·선행) — 모든 차원을 환자로 묶는 spine. 의료진 가치의 전제.
2. **P5-1 합병증 위험 투영**(무의존·검증모델·스냅샷 동작) → `/pdca design`
3. **P5-2 아바타 대화** + **P5-6 의료진 개인 지식 RAG**(둘 다 무의존, AI서버 활용) 병행
4. **P5-7 차트 연계 — 딥링크 먼저**(무영향·저마찰), SMART/CDS/write-back은 HIS팀 협의 후.
5. P5-3 Pulse 스파이크(격리·설치 선검증) → 성공 시 격상
6. P5-4 아바타 3D, P5-5 페르소나(선택)
> 권장 착수: **P5-0(환자 기준점)** → P5-1/P5-2/P5-6 → **P5-7 차트 딥링크**(의료진이 차트에서 1클릭 진입). P5-0이 단일화면·워크리스트·근거·차트연계를 모두 가능케 함.
> 무의존(P5-1/2)부터 가치 실현. **과거 시계열 부재**가 검증돼 P5-1은 "스냅샷→위험 투영"으로 정정. 종단 추세·Pulse·웨어러블은 데이터/자원 확보 후.

## 9. 검토 이력
- 2026-06-09 v2: 실데이터 검증 반영 — ① 과거 시계열 부재 확인(전부 동일 날짜) → P5-1을 위험 투영(UKPDS/ASCVD/KDIGO)으로 정정, ② AI 챗 엔드포인트 확정(clinical_qa 등, forecast 없음), ③ 검증 전략·수용기준 추가.
- 2026-06-09 v3: 레퍼런스 조사([survey](../reference-medical-twin-survey-2026.md)) 보강 — ① **Synthea 종단 합성**으로 시계열 부재 해결(개발·검증), ② 위험엔진을 **UKPDS OM2·ASCVD·CKD-EPI 공개계수**로 확정, ③ P5-2 **RAG+다중에이전트(AIPatient) 패턴**·MedAgentBench 평가, ④ Phase4 심장 생태계(openCARP·biv-me·NeuroKit) 구체화.
- 2026-06-09 v4: **P5-6 의료진 개인 지식 RAG** 신규 — PaperQA2(인용 RAG) 패턴 + **AI서버 RAG 내장**(`/api/rag/*`·`/api/medical/reference`·bge-m3)으로 무의존. 의료진별 격리·접근제어·감사, 환자 컨텍스트 융합(DoctorRAG).
- 2026-06-09 v5: **P5-0 환자 중심 기준점**(Patient Anchor·MPI-lite 신원 크로스워크·Patient-360 집계) 신규 — 전 차원 조인키. **§4.5 의료진 가치 관점**(단일화면·워크리스트·회진·인계·근거, 역할별 뷰·효용지표) 추가. 아키텍처를 환자 앵커 중심으로 재구성, 우선순위 P5-0 선행.
- 2026-06-09 v6: **P5-7 HIS 의료차트 연계** 신규 — 딥링크/SMART on FHIR/CDS Hooks/FHIR write-back(RiskAssessment·DiagnosticReport·DocumentReference). **ADR-001 무영향 정합**(읽기+딥링크 우선, write-back은 거버넌스·HIS팀). 격차표·의료진가치·아키텍처·우선순위·external-deps 갱신.
- 2026-06-09 v12: **P5-5 페르소나 가상환자**(교육/문진 롤플레이, AI chat `/api/chat`) + **P5-6 개인별 격리 완성**(HIS launch 토큰에 uid → 세션·프록시 X-Twin-User → RAG 소유자 격리, E2E 검증: docA 문서 docB 불가). → **Phase5 무의존 전항목 구현 완료**(잔여=P5-3 Pulse=GPU/소스빌드만).
- 2026-06-09 v11: **P5-4 3D 생체 아바타 구현** — `/organ` Three.js 박동 심장(HR 구동·MAP 색상), 0D 생체스트림·ICU 캘리브레이션 연동. + **P5-7 CDS Hooks**(patient-view 위험카드·HMAC) 구현, **HIS 차트 딥링크 LIVE**(launch 토큰), **보안 게이트**(HIS launch 토큰). 잔여: P5-3 Pulse(GPU/소스빌드), P5-5 페르소나(선택), P5-6 개인별 격리(per-user 인증).
- 2026-06-09 v10: **P5-6 조직 지식베이스 RAG 구현**(AI서버 RAG 500 해결됨, v2.86.12) — 업로드·색인(`/knowledge/docs`)·근거 검색(`/docs/ask`)·삭제. 서버 `filter` 미동작 → 트윈이 네임스페이스(`twin-kb`)로 서버 기존docs와 격리(호출측 필터). ★**개인별(의료진) 격리는 per-user 인증 필요**(현 공유 로그인=조직 단위) — 잔여: AI서버 metadata 필터 OR 트윈 개별 계정.
- 2026-06-09 v9: **P5-6 부분 구현** — 임상 지식 질의(`/api/v1/knowledge/ask` → AI `medical/reference` 의학 KB RAG, grounded+출처). `/knowledge` 페이지. ★개인 자료 업로드·소유자 격리 RAG는 AI서버 `rag/ask`·`rag/search` **500(서버 버그) 지속** + 단일 컬렉션이라 계속 보류(→ HANDOFF AI서버팀). + HIS 토큰 캐싱·401 재인증, Patient-360 알림 차원, 영상 미리보기 강건화.
- 2026-06-09 v8(구현): **MVP 구현·배포** — P5-0 Patient-360(`/overview`)·P5-1 위험투영(eGFR CKD-EPI+종합지수+whatif)·P5-2 AI 가이드(medical/explain)·SBAR 인계(결정론적)·P5-7 딥링크 라이브. **P5-6 보류**(AI RAG ask/search 500·단일 컬렉션→격리 불가). **P5-3 보류**(Pulse pip 미제공·스파이크 검증, 0D 유지). 테스트 34.
- 2026-06-09 v7(검토 보완): ① **신원 크로스워크 검증** — 키=**MRN**(`urn:hospital-run:mrn`↔DICOM PatientID), **현 PACS는 무관 데모영상이라 영상↔환자 매칭 0**(실연동/시드 필요) 명시. ② **§7.2 MVP·의존성맵·상대사이징·보안통합** 추가(구조 보완). MVP=P5-0+Patient-360(비영상)+P5-1+P5-7딥링크.
