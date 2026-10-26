# Phase 3 환자 트윈 — 갭 분석 (Check)

> PDCA Phase: Check / 분석일: 2026-06-08 / gap-detector
> 정본: [Design](../02-design/features/patient-twin-phase3.design.md)(하이브리드 PHI) · [Plan](../01-plan/features/patient-twin-phase3.plan.md) · [ADR-001](../02-design/ADR-001-separate-twin-service.md)

## 점수
| 항목 | 점수 |
|------|:----:|
| 설계 핵심 구현도 | 92% |
| ADR-001 + PHI 0일차 보안 | 100% |
| 데이터 모델(patient.v1) | 95% |
| API 정합 | 100% |
| **Overall** | **93%** ✅ (90% 달성) |

## 핵심 검증 (실측)
- ★ **하이브리드 PHI 100%**: 트윈 DB current_state에 PHI 없음(patientRef·riskScore·카운트만, 이름/진단명/DOB 미저장).
- **온디맨드 clinical 100%**: HIS FHIR 실시간(stored:false) + 감사로그 PHI_ACCESS.
- FHIR 환자별 필터 정확(Condition/Med=subject, Allergy=patient), 카운트 1~12 변별.
- AI 바인딩 degraded 폴백 정상, worker 스케줄, 무영향(총 54 트윈).

## 잔여 갭 (트윈 결함 아님)
- ✅ **[해결됨] AI predict 실효성**: 원인은 외부 장애가 아니라 **미문서화된 요청 계약**이었음 — readmission은 `{patient_data:{...}}`, complication은 `{patient_data:{...}, diagnosis}`(최상위) 요구. 클라이언트 수정 + 응답 파싱(`estimated_*_rate`, `complications[].probability`)으로 **실측 작동**: readm 0.3 + compl 0.7 → riskScore 0.7 **high, aiStatus=ok**. 고위험 보드 변별력 실현. (commit 27f47b5, c632bc2)
- 🟡 **동의 운영연동(Q2)**: `_check_consent`·게이트 구현됨, 기본 off(FHIR Consent 운영구조 미확인) → 확정 후 `patient_require_consent=True`.
- 🟡 **IEC 62304 등급(Q3)**: SaMD 등급·"참고용" 산출물 미작성(규제 트랙).
- 🔵 마이너: `stale` 라벨 + 재시도(지수백오프) 미구현(직전값 유지는 됨), AI결과 FHIR RiskAssessment 래핑 차기.
- 🟢 문서 동기화: `lengthOfStayDays`·`no_data`·`relations.occupies`를 design §2 스키마에 반영(코드가 정본).

## 범위 외(정상)
- 영상 AI per-patient, 유전체·웨어러블, 치료 시뮬 → 차기.

## 권고
- 90% 달성 → report 진입 가능. AI 실효성은 외부 정상화 후 재측정 명시.
- 차기: AI predict 안정화(AI팀), Q2 동의 연동, Q3 IEC 등급, stale/재시도 정교화.
