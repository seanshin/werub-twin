# Plan: Phase 3 — 개별 환자(인체) 디지털 트윈

> PDCA Phase: Plan / Level: Enterprise(의료 규제 집중) / 작성일: 2026-06-08
> 선행: Phase 1 운영(라이브)·Phase 2 기기(라이브) · [ADR-001 분리형](../../02-design/ADR-001-separate-twin-service.md)
> 전제: 기존 트윈 서비스 확장. HIS FHIR R4 + WeRU.B AI 소비. **PHI/규제가 최대 난제.**

---

## 1. 목표

개별 환자를 FHIR 임상데이터 + AI 예측으로 통합한 **가상 환자 트윈**. 위험 예측(재입원/합병증)·임상 요약·치료 시나리오 근거 제공. 운영/기기 트윈과 달리 **PHI 직접 취급** → 규제·동의·보안이 1차 설계 제약.

- 트윈 타입: `patient` (3번째 버티컬). GAP [G3 환자트윈 + G5 AI 예측 반영](../his-data-verification.md).

## 2. 데이터·AI (실측 — 준비됨)

**FHIR R4 (서비스계정 접근 확인, 200)**: Patient(37)·Encounter(65)·Condition(55)·Observation(100)·DiagnosticReport(15)·AllergyIntolerance(13)·MedicationRequest(67). 추가 권한 불필요.
**AI (WeRU.B)**: `/predict/readmission`·`/predict/complication`(연동됨, 외부 GPU 가용성에 간헐), `/auto-record`·`/summarize`(NLP), `/vision/medical/analyze`(MedGemma 영상), `/fhir/RiskAssessment`(결과 FHIR 래핑).
**PACS**: Orthanc DICOMweb(영상).

## 3. 범위

### In (Phase 3)
- `patient` 트윈: **활성 입원환자 우선**(운영 트윈 bed↔admission과 연계), FHIR로 임상 스냅샷 구성(상태/진단/투약/알러지/최근관측)
- **AI 위험 예측 바인딩(G5)**: readmission/complication → 트윈 상태(riskScore/level) + 시계열
- 임상 요약(NLP summarize) 연결
- 환자 KPI/리스트(고위험 환자 보드)

### Out (차기)
- 영상 AI 자동판독 per-patient(vision) — P3.5
- 유전체·웨어러블(소스 없음)
- 치료 시뮬레이션(생리 모델)·장기 트윈(P4)

## 4. 규제·보안 (★ 1차 제약, 설계 0일차)

| 영역 | 요구 | Phase 3 대응 |
|------|------|--------------|
| PHI 저장 | 최소수집·암호화·접근통제 | 트윈 DB에 PHI 저장 시 **필드 암호화 + 접근 역할 분리(clinician)** / 또는 **PHI 비저장(참조+온디맨드 조회)** 검토 |
| 동의 | 목적 기반·철회 | **FHIR Consent 확인 후 트윈/AI 사용** |
| 비식별 | 분석·시뮬 입력 | AI 호출 시 식별자 최소화/가명 |
| 감사 | 전 PHI 접근 기록 | ATNA 형식 감사로그 |
| SaMD | 임상 의사결정 영향 | **IEC 62304 안전등급 분류**(예측이 진료 개입 시 Class B/C) |
| 법 | 개인정보보호법·의료법 | 규제↔통제 추적 매트릭스 |

> Phase 1/2(운영·기기, PHI 낮음)와 근본적으로 다름 — **PHI 거버넌스가 핵심 작업량.**

## 5. 아키텍처 방향 (기존 확장 + 보안 강화)

```
FHIR R4(Patient/Encounter/Condition/Observation...) ──┐
WeRU.B AI(predict/summarize) ─────────────────────────┼─▶ patient 트윈(임상스냅샷+AI위험)
PACS(영상, 차기) ─────────────────────────────────────┘     └─ 동의확인·암호화·감사(강화)
```
- 신규: `ingest/patient_ingest.py`(FHIR→환자 스냅샷), `ai`연동 위험 바인딩, patient KPI, **보안 강화(PHI 암호화·접근역할·감사)**.
- **결정 필요(Q)**: 트윈이 PHI를 저장할지(암호화) vs 참조만 보관하고 표시 시 HIS 온디맨드 조회.

## 6. 리스크

| 리스크 | 대응 |
|--------|------|
| PHI 보안/규제 미흡 | 0일차 보안 설계, PHI 비저장 옵션 우선 검토 |
| AI predict 간헐(외부 GPU) | 비동기+재시도+캐시, 실패 시 degraded |
| 동의 미연동 | FHIR Consent 선확인 게이트 |
| IEC 62304 등급 | 임상 영향 분석 후 등급 확정 |

## 7. Open Questions

| # | 항목 |
|---|------|
| Q1 | 트윈의 **PHI 저장 정책**: 암호화 저장 vs 참조+온디맨드(규제·성능 트레이드오프) |
| Q2 | **FHIR Consent** 운영 여부/구조 → 동의 게이트 |
| Q3 | IEC 62304 **안전등급**(예측이 진료 개입 정도) |
| Q4 | AI predict **신뢰성/SLA**(외부 GPU 간헐) → 비동기 설계 |
| Q5 | 임상 PHI 접근 **역할/감사** 요건(보안팀) |

## 8. 다음 단계
1. 본 Plan 검토 (특히 §4 규제·§7 Q)
2. **보안/규제 선결정**(Q1 PHI 저장 정책) → `/pdca design`
3. 활성 입원환자 대상 FHIR 스냅샷 + AI 위험 바인딩 구현 → 분석 → 보고

> 원칙 유지: 기존 시스템 소비·다른 서비스 무영향·단일 VM. **추가: PHI 보안 0일차.**
