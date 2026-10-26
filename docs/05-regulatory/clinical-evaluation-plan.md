# 임상평가계획 (Clinical Evaluation Plan, CEP) — 초안

> 작성: 2026-06-21 · IMDRF SaMD 임상평가(과학적 타당성·분석적 검증·임상적 검증) 프레임워크 + MEDDEV 2.7/1 rev4 참조. 규제준비 트랙([README](README.md)) 확장.
> 전제: 예비 **Class A**(의사결정 보조·비진단). 본 계획=무의존 준비 초안. 정식 임상평가보고서(CER)는 인증 착수 시.

## 1. 범위·목적
- **대상**: 트윈 임상 산출(위험 다모델·NEWS2·eGFR·영상 판독 보조·아바타). 운영 트윈(병상·예측)은 비임상.
- **목적**: 각 산출의 **과학적 타당성·분석적 검증·임상적 검증**을 계획·근거 매핑. 편익이 잔여위험을 상회함을 입증하는 경로 정의.

## 2. IMDRF 3축 임상평가
### 2.1 과학적 타당성 (Scientific Validity) — 산출과 임상상태의 연관 타당
- 위험엔진: 공인 가이드라인 근거 — ACC/AHA(PCE·PREVENT)·ESC(SCORE2)·KDIGO(eGFR/알부민뇨)·UKPDS·한국 K-CVD(NHIS-NSC). NEWS2=RCP 표준. → **확립된 과학적 근거**(가이드라인 채택 모델).
- 근거: [reference-survey](../01-plan/reference-survey-2026-06-21.md)·[clinical-validation](../03-analysis/risk-engine-clinical-validation.analysis.md).

### 2.2 분석적 검증 (Analytical Validation) — 산출이 명세대로 정확
- **계수·수식 정확성**: 공개 계수 프로그램 추출 + **worked example/vignette 정확 재현**(PREVENT 50F→9.2%·K-CVD 남2.51%/여1.48%·NEWS2 표 경계). ✅ 라이브.
- **수치 견고성**: 퇴화/경계 입력 안전(외삽 거부·정의역 가드·fail-safe). `test_risk_validation`·`test_numerical_robustness`·`test_kcvd`·`test_news2`.
- **검증 게이트**: `_COEF_VERIFIED`(미검증 계수 비활성). SCORE2-AP=계수 게이트(미활성).
- → **분석적 검증 충족**(354 tests·CI).

### 2.3 임상적 검증 (Clinical Validation) — 목표 집단서 임상 유효
- **인구 적합성**: 한국인 PCE 오보정 문헌 재현(실코호트 PCE 1.9× 과대) → K-CVD/PREVENT 우선. [pce-vs-prevent-cohort](../03-analysis/pce-vs-prevent-cohort.analysis.md).
- **실코호트 타당성**: 실 7명 산출 타당성(불가능값 0·80세 자동억제). 
- **예후 정확도(핵심 잔여)**: 예측 vs 실관측 — calibration·Harrell C-index·Brier(`risk/prognostic.py` 로직 완비, 합성검증). 🟡 **종단 결과 데이터 게이트**(HIS 부재) 또는 외부코호트(KoGES/NHIS, IRB).

## 3. 임상 데이터 원천
| 원천 | 유형 | 상태 |
|---|---|---|
| 공개 계수·worked example/vignette | 분석적 검증 | ✅ 라이브 |
| 가이드라인·문헌(ACC/AHA·ESC·KDIGO·RCP·K-CVD) | 과학적 타당성 | ✅ |
| 실 코호트(7명) 타당성 | 임상적(예비) | ✅ |
| 종단 결과(예측 vs 관측) | 임상적(예후) | 🔴 데이터 게이트 |
| 외부 코호트(KoGES/NHIS) | 임상적(이식성) | 🔴 IRB·중기 |

## 4. 종점·합격기준 (예후 검증 활성 시)
- **보정(calibration)**: 예측 vs 관측 위험 일치(절편·기울기). 
- **판별(discrimination)**: Harrell C-index(목표 모델별 문헌 수준 근접).
- **전체**: Brier score(낮을수록). 경쟁위험(CIF)·hard ASCVD 종점([prognostic-validation.plan](../01-plan/features/prognostic-validation.plan.md) v2 적대검토 반영).

## 5. 편익-위험 (Benefit-Risk)
- **편익**: 위험 조기 식별·인구 적합 모델·악화 조기경보(NEWS2)·운영 최적화 — 의사결정 보조.
- **잔여위험**([FMEA](fmea-worksheet.md)): 최고 RPN 16(<임계)·조치필요 0. 인간개입·disclaimer·가정 플래그·fail-safe로 통제.
- **판정**: Class A 전제서 편익이 잔여위험 상회(인간 최종판단). 정식 편익-위험은 등급·임상통합 확정 시.

## 6. 잔여·게이트·갱신
- 예후 정확도(종단 데이터)·외부 코호트(IRB)·총괄 사용성([usability](usability-engineering.md))은 게이트.
- 모델 갱신·재보정 시 본 CEP 재평가([PCCP](pccp-draft.md) C1/C2). 정식 CER은 인증 착수·등급 확정 시.

## 출처·관련
IMDRF SaMD Clinical Evaluation · MEDDEV 2.7/1 rev4 · [임상검증 리포트](../03-analysis/risk-engine-clinical-validation.analysis.md)·[예후검증 plan](../01-plan/features/prognostic-validation.plan.md)·[V&V](vnv-protocol.md)·[FMEA](fmea-worksheet.md)·[사용적합성](usability-engineering.md).
