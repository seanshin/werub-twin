# Design: Phase 3 — 개별 환자 디지털 트윈 (하이브리드 PHI)

> PDCA Phase: Design / Level: Enterprise(규제) / 작성일: 2026-06-08 / Status: Draft
> 선행: [Plan](../../01-plan/features/patient-twin-phase3.plan.md) · [ADR-001](../ADR-001-separate-twin-service.md)
> **PHI 정책 확정: 하이브리드 — 트윈 DB엔 비PHI 파생지표만 저장, 원본 PHI는 표시 시 HIS 온디맨드.**

---

## 1. 핵심 원칙: 트윈에 PHI를 저장하지 않는다

```
[수집·연산: 일시적 메모리]                    [영속: 트윈 DB]            [표시: 온디맨드]
FHIR(PHI) ─읽기→ 예측입력(age/sex/dx, 일시)     patient 트윈 =            대시보드 환자 상세 →
  → WeRU.B predict ─→ riskScore(비PHI)  ───→   {ref, risk, 파생카운트}   서버프록시가 HIS FHIR
  (PHI는 메모리에서만, 저장 안 함)                (PHI 없음)               에서 PHI 그때 조회
```
- 트윈 DB: **식별자 참조 + 파생 위험지표 + 비PHI 카운트만**. 이름/진단텍스트/관측값 **미저장**.
- AI 입력(나이/성별/진단코드)은 **일시 사용**(저장 X). 결과(riskScore)만 저장.
- 표시: 환자 상세 PHI는 트윈이 아니라 **HIS FHIR에서 실시간** 가져옴(서버사이드, 감사).

> 효과: 트윈 DB에 PHI 부재 → 저장암호화/비식별/보존 규제 부담 대폭↓. 동의·감사·일시처리에 집중.

## 2. 데이터 모델 (patient.v1 — 비PHI만, 기존 twins 테이블 재사용)

```jsonc
// twin_id="patient-{fhirPatientId}", twin_type="patient", model="patient.v1"
"current_state": {
  "patientRef": "Patient/{id}",        // 참조(식별자, PHI 본문 아님)
  "encounterRef": "Encounter/{id}",
  "bedRef": "bed-{id} | null",          // 운영 트윈 연계
  "readmissionRisk": 0.0,               // AI 파생
  "complicationRisk": 0.0,
  "riskScore": 0.0, "riskLevel": "low|medium|high",
  "conditionsCount": 0, "activeMedsCount": 0, "allergiesCount": 0,  // 비PHI 카운트
  "consent": "granted|denied|unknown",
  "lastComputedAt": "ISO-8601",
  "aiStatus": "ok|degraded|stale"       // 외부 AI 가용성
}
```
> ❌ 저장 금지: 이름, 진단명 텍스트, 관측 수치, 생년월일. (표시 시 온디맨드)

## 3. 인제스트 (patient_ingest.py) — 동의 게이트 + 일시 PHI

1. 활성 입원환자 선정: FHIR `Encounter?status=in-progress` 또는 운영 트윈 admissions 연계.
2. **동의 확인(Q2)**: FHIR `Consent` 조회 → denied면 스킵(파생지표도 미생성).
3. 일시 수집(메모리): Patient(age/sex), Condition(진단코드), MedicationRequest, Observation 요약 → 예측 입력 구성.
4. WeRU.B `predict/readmission`·`predict/complication` 호출(§5) → riskScore.
5. 트윈 upsert: **비PHI 파생지표만** current_state에 저장 + TwinState.
6. 실패/비동의/오류 → 경고 로그, 무영향.

## 4. AI 위험 바인딩 (§5) — 외부 GPU 간헐 대응

- predict는 외부 GPU 가용성에 따라 간헐 → **비동기 + 재시도(지수백오프) + 캐시(마지막 성공값 stale 표기)**.
- 실패 시 `aiStatus="degraded"`, riskScore는 직전값 유지 또는 룰 기반 폴백.
- 결과는 `/api/fhir/RiskAssessment` 형식 참고(FHIR 정합).

## 5. 표시(온디맨드 PHI) & API

| Method | Endpoint | PHI | 설명 |
|--------|----------|-----|------|
| GET | `/api/v1/twins?type=patient` | ❌ 비PHI | 환자 트윈(파생지표) 목록 |
| GET | `/api/v1/kpi/patients?metric=risk_board` | ❌ | 고위험 환자 보드(참조+risk) |
| GET | `/api/v1/patients/{ref}/clinical` | ✅ 온디맨드 | **HIS FHIR 실시간 조회**(트윈 미저장), 감사기록, clinician 역할 |

- `/clinical`은 트윈 DB가 아니라 HIS FHIR 프록시. 호출 시 **감사로그 + 역할검증**.

## 6. 보안·규제 (하이브리드로 경감, 그래도 필수)

| 영역 | 대응 |
|------|------|
| 저장 PHI | **없음**(파생지표만) → 저장암호화/비식별/보존 부담 최소 |
| 동의 | FHIR Consent 게이트(인제스트·표시 전) |
| 감사 | `/clinical` 등 PHI 접근 ATNA 형식 기록 |
| 접근통제 | patient 트윈/clinical은 clinician 역할 키 분리(향후 RBAC 세분) |
| SaMD | 예측 표시는 "참고용" 명시, IEC 62304 등급(Q3) |
| 일시처리 | AI 입력 PHI는 메모리 한정, 로그 마스킹 |

## 7. 테스트
- 위험 합성/매핑 단위 테스트(FHIR Bundle→예측입력, 비PHI 파생 산출), 동의 게이트 분기, AI 폴백/stale.

## 8. 구현 순서
1. `clients/his.py` FHIR 조회(Patient/Encounter/Condition/MedicationRequest/Consent)
2. `patient_ingest.py`(동의 게이트 + 일시 PHI + AI 바인딩 + 비PHI 저장)
3. `/kpi/patients` 고위험 보드 + `/patients/{ref}/clinical` 온디맨드(감사)
4. 대시보드 고위험 환자 패널(파생지표; 상세는 온디맨드)
5. 분석 → 보고

## 9. Open Questions
| # | 항목 |
|---|------|
| Q2 | FHIR Consent 운영/구조 → 게이트 구현 |
| Q3 | IEC 62304 안전등급(예측 진료개입 정도) |
| Q4 | AI predict SLA/간헐 → 비동기·폴백 강도 |
| Q5 | clinical 접근 역할/감사 요건(보안팀) |
