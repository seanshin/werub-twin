# 사용적합성 공학 파일 (IEC 62366-1) — 초안

> 작성: 2026-06-21 · IEC 62366-1(의료기기 사용적합성 공학) · 규제준비 트랙([README](README.md)) 확장.
> 전제: 예비 IEC 62304 **Class A**(의사결정 보조·인간개입·비진단·disclaimer). 본 파일=무의존 준비 초안. 정식 사용적합성(formative/summative 실사용자 평가)은 임상 통합 시.

## 1. 사용 명세 (Use Specification, §5.1)
- **의도 사용**: 임상의에게 위험 산출·환자 트윈 시각화·영상 판독 보조·운영 지표를 **표시·보조**. 진단·자동 처치 결정 아님(의료진 최종판단).
- **사용자 프로파일**: 의사(위험 해석·write-back)·간호사(운영·NEWS2·병동)·관리자(감사·알림규칙·모델 검증수준). 의료 도메인 지식 보유 전제.
- **사용 환경**: 병원 내부망(병동·ICU·ER·외래). 웹 대시보드/3D + HIS 차트 딥링크(8h 세션). 시간 압박·다중 알림 환경.
- **주요 운영 기능(POF)**: ① 위험 다모델 조회 ② 환자 아바타(R1/R2/R3) ③ 영상 판독(dual-read) ④ NEWS2 조기경보 ⑤ 운영/집단 트윈 ⑥ FHIR write-back.

## 2. 위해 관련 사용 시나리오 (§5.3) + UI 위험통제 (현 구현 매핑)
사용 오류로 환자안전에 이를 수 있는 시나리오와, **이미 구현된 UI 위험통제**:

| US | 사용 오류(위해) | UI 위험통제(구현) |
|---|---|---|
| US1 | **모델 혼동** — 다모델 값 중 부적합 모델을 신뢰(오판) | preferred 모델만 "권장" 배지(`preferredAscvdModel`)·검증수준 표기(`modelValidation`)·`preferredModelNote`(K-CVD 예후검증 진행중 caveat) |
| US2 | **가정값 미인지** — 결측 입력의 기본값을 실측으로 오인 | 입력 가정 플래그 노출: `ascvdSbpAssumed`·`kcvdInputsAssumed`·BMI 미측정 표기·NEWS2 `assumed`(의식/산소) |
| US3 | **위험레벨 누락→안전 오인** — 데이터 결손을 "낮음(녹색)"으로 | `lv()` **fail-safe 색상**(누락/미상=회색, 녹색 오인 방지) |
| US4 | **PCE 한국인 과대 맹신** | `ascvdCaution`(한국인 보정주의·K-CVD 권장)·disclaimer |
| US5 | **AI 판독 맹신**(전문의 미개입) | 이중판독(dual-read)·disclaimer·전문의 최종·precheck 게이트 |
| US6 | **언어 오해**(영문 판독 오독) | 한글 네이티브 출력(AI v2.106.1)·`/translate` 폴백 |
| US7 | **알람 피로**(과다 알림→중요 알림 누락) | quiet hours·dedup·escalation(`alert_dispatch`)·단일 규칙 파이프라인(드리프트 통합) |
| US8 | **NEWS2 부분값 오판** | 전 파라미터 필요·부분=무효 집계 명시·`band`/`redFlag`·HIS EWS 교차검증 |
| US9 | **소아/범위 외 적용** | 외삽 거부(None)·소아 비적용 note·연령 게이트 |
| US10 | **PHI 노출 오인** | 집계 비PHI(환자 식별자 없음)·상세는 온디맨드 감사 경로 |

## 3. 사용자 인터페이스 평가 계획 (§5.6–5.9)
- **형성 평가(formative)**: 개발 중 휴리스틱 점검(위 US 통제 적용 확인). 현 단계=설계 검토(코드 통제 매핑 완료).
- **총괄 평가(summative)**: 대표 사용자(의사·간호사·관리자) 시뮬레이션 사용 시험 — **임상 통합·Class 재평가 시 실시**(게이트). 합격기준: US1~US10 위해 사용오류 0 또는 잔여위험 수용.
- **사용 오류 추적**: 운영 피드백·감사 이상탐지 → [FMEA](fmea-worksheet.md) 갱신([PCCP](pccp-draft.md) 변경통제).

## 4. 잔여·게이트
- 정식 총괄 사용성 시험(실사용자)·사용적합성 보고서는 임상 통합 범위 확정 시. 본 초안=위해 관련 사용 시나리오 + 구현된 UI 통제 매핑까지.
- Class B/C 승격(자동 권고) 시 사용 시나리오·통제 재평가.

## 출처·관련
IEC 62366-1 · [FMEA](fmea-worksheet.md)·[V&V](vnv-protocol.md)·[추적성](../03-analysis/iec62304-traceability.analysis.md)·[PCCP](pccp-draft.md)·[CEP](clinical-evaluation-plan.md).
