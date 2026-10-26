# 환자 트윈 거버넌스 (동의·규제) — Q2/Q3

> Phase 3 환자 트윈의 규제·동의 항목 결정 기록. 관련: [Design](./features/patient-twin-phase3.design.md)
> 작성일: 2026-06-08

## Q2 — 동의(Consent) 연동

**현황(실측)**: HIS FHIR `Consent` 리소스는 **404**(미노출). 따라서 트윈의 `_check_consent`(FHIR Consent 조회)는 현 환경에서 동작 불가 → `patient_require_consent=False`(게이트 off) 유지.

**HIS 동의 자원**: HIS에는 `consent`, `consent-template`, `registration-consent` 모듈이 존재(FHIR 아님, 자체 API). → **실제 동의 연동은 이 HIS 동의 API로 매핑**해야 함.

**조치(차기)**:
1. HIS 동의 API 명세 확인(어떤 동의 유형/목적이 트윈·AI 활용에 해당하는지) — HIS팀 협의.
2. `_check_consent`를 FHIR Consent → HIS 동의 API로 교체.
3. 매핑 완료 후 `patient_require_consent=True` 승격(동의 없는 환자 트윈/AI 미생성).

> 현재는 동의 미연동 상태이나, **트윈에 PHI를 저장하지 않는 하이브리드 정책**으로 위험을 1차 완화. 동의 게이트는 운영 전 활성화 권장.

## Q3 — IEC 62304 / SaMD 안전등급

**현황**: 환자 위험 예측(재입원/합병증)은 **참고용(advisory)** 으로 제공 — 진료를 자동 제어하지 않음.
- AI 응답에 disclaimer 포함("AI 참고용 예측이며 임상 판단을 대체하지 않습니다").
- 대시보드 환자 보드에 "⚠️ AI 참고용 예측(임상 판단 대체 아님)" 명시(구현됨).

**예비 분류**: 진료 개입 없는 정보 제공 수준 → **예비 Class A**(환자 안전에 직접 기여/위해 없음).
- 단, 예측이 **임상 의사결정에 직접 사용**(처방·퇴원 결정 등)되면 **Class B/C**로 상향 + 강화된 생명주기 프로세스(위험관리 ISO 14971, 검증) 필요.

**조치(차기)**:
1. 사용 목적 확정(참고용 vs 의사결정 지원) → 안전등급 공식 분류.
2. Class B+ 시: 위험관리 파일, 검증/추적성, SaMD 인허가(식약처) 트랙 별도.
3. 현 단계는 참고용 + disclaimer로 운영, 임상 통합 전 재분류.

## 요약
| 항목 | 현황 | 차기 |
|------|------|------|
| 동의(Q2) | FHIR Consent 404 → 게이트 off, PHI 미저장으로 완화 | HIS 동의 API 매핑 → 게이트 on |
| IEC 62304(Q3) | 참고용 + disclaimer, 예비 Class A | 목적 확정 → 공식 등급/규제 트랙 |
