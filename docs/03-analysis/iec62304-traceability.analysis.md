# IEC 62304 / ISO 14971 추적성 매트릭스 (예비)

> 작성: 2026-06-18 · 범위: 메디컬 디지털 트윈(분리형 의사결정 보조 서비스) 안전-핵심 소프트웨어 항목.
> 목적: 규제(IEC 62304 SW 수명주기·ISO 14971 위험관리·SaMD) **착수 전 준비** — 요구→설계→구현→검증→위험통제 추적성을 사전 정립해 인증 리스크를 선제 감축. *예산 게이트는 인증 자체이며, 본 추적성은 무의존 준비물.*

## 0. 안전등급(예비)
- **예비 Class A**(IEC 62304): 전 출력에 **disclaimer·근거표기·비식별·미저장** 적용, 진단 아님(의사결정 보조). 직접 치료 제어 없음 → 상해 경로 부재 가정.
- 임상 의사결정 워크플로에 **직접 통합 시 Class B/C 재평가** 필요(+ISO 14971 본격 위해분석·SaMD 등급). 현재는 보조·인간개입(의료진 최종판단) 전제.

## 1. 추적성 매트릭스 — 안전-핵심 SW 항목

| # | 소프트웨어 요구(SW Req) | 설계 | 구현 | 검증(테스트) | 위험통제(ISO 14971) |
|---|---|---|---|---|---|
| S1 | **임상 위험 산출 정확** — 다모델 ASCVD(PCE·PREVENT·**K-CVD 라이브**)·UKPDS·eGFR 공인식 재현 + 인구적합 | 01-plan/features/virtual-patient-avatar-phase5.plan §7.1·[prevent-impl](prevent-implementation-review.analysis.md)·[kcvd-localization](../01-plan/features/kcvd-localization.plan.md) | `risk/clinical_pce.py`·`clinical_prevent.py`·`clinical_kcvd.py`(전사·검증·활성)·`clinical.py` | `test_risk_validation.py`(18)·`test_prevent.py`(16: vignette 9.2/14.7/8.1·30yr 35.4·HbA1c 8.35)·`test_kcvd.py`(19: **worked example 남2.51%·여1.48% 참조벡터**·단조성·상호작용·fail-safe)·라이브 코호트 | 위해=오위험 표시→오판/과치료. 통제: 공인계수(프로그램 추출·worked example/vignette 교차검증)·인구적합(한국 K-CVD preferred·PREVENT·PCE caution)·30~79 외삽거부·`_COEF_VERIFIED` 2차 게이트·실활력(SBP/BMI)·disclaimer. [validation](risk-engine-clinical-validation.analysis.md)·[PCE vs PREVENT](pce-vs-prevent-cohort.analysis.md) |
| S2 | **PHI 트윈 DB 미저장**(파생만) | ADR-001·patient-twin-governance | `models.py`(AuditLog=참조만)·온디맨드 라우터 | `test_avatar.py`(name/mrn 미전송 단언)·`test_ops_ingest.py`(no_phi) | 위해=PHI 유출. 통제: 임상페이로드 미영속·AI 비식별 입력 |
| S3 | **동의 게이트 강제** — 미동의 환자 임상차원 차단 | a4-his-deep-integration.design(A2) | `clients/his.py`(twin_consent·twin_vitals·twin_imaging→consent_required) | `test_his_integration.py`(ward/vitals/imaging consent_required 403) | 위해=무동의 접근. 통제: HIS측 차단·403 매핑 |
| S4 | **PHI 접근 감사**(ATNA 지향) | governance-audit-e7.report | `models.py:AuditLog`·`audit.py` | `test_audit.py`·`test_audit_anomaly.py` | 위해=비추적 접근. 통제: actor/ts/resource/endpoint 기록·이상탐지 |
| S5 | **외부의존 장애 안전 열화** — 타임아웃 매달림 방지 | E1 서킷브레이커 | `circuit.py`·`clients/his.py` | `test_resilience.py`(8: open시 HTTP 0·예외 실패기록·복구) | 위해=장애 전파·무응답. 통제: 서킷 차단·라우터 502 graceful |
| S6 | **운영 예측 수치 안전** — NaN/음수/크래시 없음 | platform-expansion-v2.design(X1) | `forecast.py`(HW·backtest·naive 폴백) | `test_forecast.py`·`test_numerical_robustness.py`(10: 퇴화입력 유한) | 위해=거짓 예측→오자원배분. 통제: 폴백·"축적중" 정직표기·0나눗셈 방지 |
| S7 | **영상 AI 판독 거버넌스** — 온디맨드·미저장·전문의 최종 | imaging E5 | `routers/imaging.py`(precheck·dual-read·structured·translate) | `test_imaging_vision.py`(16: 정상·무영상404·인증401·PHI차단) | 위해=AI 오판 의존. 통제: disclaimer·이중판독·PHI-ID 차단 |
| S8 | **FHIR write-back 안전** — 타환자 차단(IDOR)·AI-flag·동의 | a4-his-deep-integration.design(A4-3) | `writeback.py`(per-user SMART 토큰) | `test_writeback.py`·`test_security_fixes.py` | 위해=오환자 기록·무동의 write. 통제: 환자스코프 토큰·동의게이트·AI-flag |

## 2. 검증 환경(IEC 62304 §5.6–5.7)
- 단위·통합 **246 tests**(39 파일), sqlite·fakeredis 하니스로 외부의존 0 재현. CI(GitHub Actions, Python **3.12**=프로덕션 동일): ruff 게이트·pytest 커버리지(≥45%)·alembic 라운드트립·web build·**pip-audit CVE 게이트**.
- 라이브 검증: 위험엔진 실 코호트 7명 타당성, 영상 구조화판독 Lung-RADS 종단.

## 3. 위험관리 파일 입력(ISO 14971) — 잔여·후속
- **본격 위해분석(FMEA/FTA)**: Class B/C 승격(임상 워크플로 직접 통합) 시 착수. 현재는 항목별 위해-통제 1차 매핑(상기 표).
- **SOUP(Software of Unknown Provenance) 관리**: 외부 의존(FastAPI·SQLAlchemy·ortools 등)은 핀 고정 + CVE 스캔(S9)으로 1차 통제. SOUP 목록·이상위험 평가는 인증 단계 산출물.
- **임상평가**: 진성 예후 정확도(예측 vs 실관측 결과)는 HIS 종단 결과 데이터 게이트(S1 §잔여).

## 4. 결론
안전-핵심 9개 SW 항목 전부 **요구→구현→검증→위험통제 추적 가능**. 인증(예산 게이트) 착수 시 본 매트릭스가 IEC 62304 설계이력파일(DHF)·ISO 14971 위험관리파일의 골격이 됨. 무의존 준비 완료 — 게이트 해제 즉시 격상 가능.
