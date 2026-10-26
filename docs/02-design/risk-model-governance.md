# 심혈관 위험모델 거버넌스 (Risk-Model Governance)

> 작성: 2026-06-18 · 갱신: 2026-07-21(인벤토리·preferred 정책을 코드 실상태로 교정 — K-CVD 활성화[v1.15.0]·SCORE2-AP 활성화[v1.20.4]·2차 임상도메인 확장 반영) · 범위: 트윈 심혈관·신장 위험모델의 선택·검증·재보정·드리프트·버저닝 운영 방법론.
> 동기: 트윈이 **활성 CVD 위험모델 5종(K-CVD·PREVENT·SCORE2-AP·PCE·UKPDS) + eGFR/KDIGO + 2차 임상도메인 다수**의 멀티모델 시스템이 됨. 흩어진 조각(검증·prognostic 메트릭·게이트)을 *운영 방법론*으로 통합. 관련: [traceability S1](../03-analysis/iec62304-traceability.analysis.md) · [prognostic-validation.plan](../01-plan/features/prognostic-validation.plan.md) · [patient-twin-governance](patient-twin-governance.md).

## 1. 모델 인벤토리 (현 상태)
**preferred 결정 로직 단일 소스: `clinical.py`(K-CVD → PREVENT → PCE 순).**
| 모델 | 모듈 | 용도 | 상태 | 계수 출처·검증 |
|---|---|---|---|---|
| **K-CVD(2023, 한국)** | `clinical_kcvd.py` | 한국 ASCVD 10년 | ✅ **라이브·preferred(한국인)** | PMC10593588 Table2+Suppl3·**worked example 재현**(남2.51%/여1.48%)·`_COEF_VERIFIED=True` |
| **AHA PREVENT(2023)** | `clinical_prevent.py` | ASCVD/총CVD/HF 10·30년, +HbA1c | ✅ **라이브·2순위** | PooledCohort xlsx·vignette(50F→9.2%)·`_COEF_VERIFIED=True` |
| **SCORE2-AP(2025)** | `clinical_score2ap.py` | 범아시아 ASCVD 10년 | ✅ **라이브·교차검증 병기** | CRAN RiskScorescvd+AP suppl Table5·50M Low→10.3%·`_COEF_VERIFIED=True` |
| ACC/AHA PCE(2013) | `clinical_pce.py` | ASCVD 10년 | ✅ 라이브·레거시(caution) | 공개계수·교과서앵커(55F=2.1%). 한국인 과대·AA 별도식 미구현 |
| UKPDS56(2001) | `clinical_pce.py` | T2DM CHD 10년 | ✅ 라이브·당뇨 보조 | 공개방정식. 구식(SCORE2-D 후보) |
| CKD-EPI 2021·KDIGO CKD | `clinical.py` | eGFR·CKD 병기·ACR | ✅ 라이브 | 표준식·KDIGO 2012 히트맵 |
| risk_index | `clinical.py` | 가중 종합지수 | ⚠️ 비공인·참고 | 투명가중(공인 아님) |

**2차 임상 도메인(공표 점수 — 계수 게이트 불요·라이브)**: 심방세동 CHA₂DS₂-VASc·HAS-BLED(`afib.py`), VTE 예방 Padua·Caprini·급성신손상 KDIGO 병기·섬망 AWOL(`inpatient.py`), VTE 진단확률 Wells PE/DVT(`wells.py`), **PE 중증도 PESI·sPESI + 2026 AHA/ACC Category A–E**(`pe_severity.py`), 조기경보 NEWS2(`news2.py`), 폐렴 CURB-65(`pneumonia.py`), 간질환 FIB-4·APRI·MELD-Na·MELD 3.0·Child-Pugh(`liver.py`), **상부위장관 출혈 Glasgow-Blatchford**(`gi_bleed.py`·v1.20.83), **급성 췌장염 BISAP**(`pancreatitis.py`·v1.20.85). 전부 공표 점수/공식이라 `_COEF_VERIFIED` 게이트 대신 **공표 기준 전사 + fail-safe(필수 입력 미충족 표면화)**로 통제. 전 모델 인덱스(정본 문서·원 출처 링크)는 [model-catalog](model-catalog.md) — 신규 모듈 등재는 CI 게이트(`check_regulatory_docs.py`)로 강제.

## 2. 모델 선택 정책 (preferred 결정)
**원칙: 인구 적합 + 검증 가능 + 결과 차원 우선.** `project()`의 preferred 로직(`clinical.py` 1곳 집약) 근거:
- **1순위 K-CVD**(한국인 적합 시) — 한국 코호트 특이·Suppl3 worked example 재현 검증. 국내 인구 적합성 최상.
- **2순위 PREVENT** — 현대(2023)·인종무관·다차원(+HF/30년). K-CVD 부재/부적합 시. PCE ~2배 과대예측 교정.
- **SCORE2-AP** — 범아시아 재보정·PREVENT와 *교차검증 병기*(단일 결정 아닌 다모델 비교 표시).
- **PCE = 레거시 비교용**(caution 표기), 단독 임상결정 비권장.
- **UKPDS = 당뇨 보조**(SCORE2-D 도입 시 대체 검토).
- 선택 규칙은 코드에 1곳 집약 — UI는 모델 출처 라벨 필수(v1.13.4).

## 3. 계수 출처·검증 게이트 (활성화 통제)
**불변식: 검증되지 않은 의료 계수는 임상 산출 금지.** 2계층:
1. **`_KCVD/PREVENT_COEF` 채워짐** + 2. **`_COEF_VERIFIED=True`**(둘 다여야 `available()`).
- **수용 기준**: 권위 출처(공식/오픈소스)서 **프로그램적 추출**(손전사 금지) + **참조 vignette 교차검증**(알려진 입력→출력 정확 재현). 통과 시에만 `_COEF_VERIFIED=True`.
  - PREVENT: 통과(50F→9.2% 등) → 활성. K-CVD: Suppl3 worked example 취득·재현 검증 통과(v1.15.0) → **활성·preferred**. SCORE2-AP: CRAN 여성계수+AP suppl+worked example(50M Low→10.3%) 통과(v1.20.4) → 활성.
- **회귀 방어**: vignette를 테스트로 인코딩 → 계수 변경 시 CI red.
- **금지**: PDF 자동추출만으로 활성화·추측 계수·중심화 미상 채움.

## 4. 재보정(Recalibration) 정책
공인식은 *판별*은 이식되나 *보정*은 인구 의존(PCE 한국인 과대가 실증, [pce-vs-prevent-cohort](../03-analysis/pce-vs-prevent-cohort.analysis.md)). 운영 코호트 적합 절차:
- **트리거**: 외부/자체 코호트 결과 데이터 확보 시(KoGES/NHIS 또는 HIS 종단). [prognostic-validation.plan §4 트랙B].
- **방법**: 로지스틱 재보정(절편+기울기) — `prognostic.py` 메트릭으로 보정도 측정 → 오보정 시 baseline survival/mean 국소 재보정. 판별 불변 기대.
- **산출**: "원식 vs 재보정식" 성능 보고 → preferred 재결정. 재보정 모델은 *국소 버전*으로 명시(원식과 구분).
- **주기**: 인구 변화·신규 가이드라인 시 재평가(고정 주기보다 이벤트 기반).

## 5. 드리프트 모니터링
모델 입력·출력 분포 변화 감시(비PHI 집계):
- **입력 드리프트**: 코호트 위험인자 분포(연령·SBP·eGFR·HbA1c) 시계열 — 급변 시 알림(forecast/audit 인프라 재사용 가능).
- **출력 드리프트**: 위험 분포·preferred 모델 비율·`vitalsUsed`/`bmiMeasured` 가용률 추이.
- **보정 드리프트**(결과 데이터 시): 주기적 calibration-in-the-large 재계산 → 임계 이탈 시 재보정 트리거(§4).
- 현 단계: 입력/출력 드리프트는 무의존 구현 가능(파생 집계), 보정 드리프트는 결과 게이트.
- ✅ **탐지 로직 구현**(`risk/drift.py`): PSI(Population Stability Index)·밴드(stable<0.1·moderate·significant>0.25)·`drift_report`(피처별). 합성 검증 5건(동일→stable·이동→significant). **잔여(게이트)**: 워커 잡이 코호트 분포 스냅샷을 주기 축적(비PHI 집계)해야 실 드리프트 측정 — 현 코호트 정적·합성이라 가치 게이트(prognostic backtest와 동형). 스냅샷 저장(비PHI) 결정 + 워커 cron 시 활성.

## 6. 버저닝·변경 통제 (IEC 62304 형상관리)
- **모델 버전 핀**: 위험 산출 시 어느 계수·코드 커밋으로 산출했는지 추적 가능(재현성). 계수 dict + git SHA.
- **변경 통제**: 계수/모델 변경 = PR + vignette 테스트 통과 + 2인 확인(의료 계수). traceability S1 갱신 동반.
- **SOUP**: 외부 위험모델 구현 소스(PooledCohort 등)는 SOUP로 관리 — 버전·라이선스·검증 기록.

## 7. 검증 수명주기 (3단계)
모델별 신뢰 수준을 단계로 명시(혼동 방지):
1. **구현 정확도** — 공인식 재현(참조 벡터·불변식). ✅ PCE·PREVENT·CKD-EPI·UKPDS.
2. **임상 타당도** — 단조성·경계·적용범위·라이브 코호트 타당성. ✅.
3. **예후 정확도** — 예측 vs 실관측(보정·판별). 🟡 게이트(결과 데이터). `prognostic.py` 준비됨.
- UI/문서는 모델이 어느 단계까지 검증됐는지 disclaimer로 표기(예: "구현·타당도 검증, 예후 검증 진행중").
- ✅ **구현됨**(v1.13.5): `risk/model_registry.py`(모델별 stages·level·note) → `project().modelValidation` → 웹 환자페이지 "ⓘ 모델 검증 수준" 접이식 표기(검증=초록·게이트=빨강·부분=노랑). 산출된 모델만 포함.

## 8. 거버넌스 프로세스·책임
- **모델 추가/변경 결정**: 임상+기술 리뷰(인구 적합·검증 통과·수용 기준 §3). 
- **리뷰 주기**: 신규 가이드라인(ACC/AHA·ESC·한국)·신규 검증 문헌·코호트 데이터 확보 시 이벤트 기반.
- **문서 정합**: 변경 시 traceability S1·changelog·본 거버넌스 인벤토리(§1) 동시 갱신.

## 9. 위험 통제(ISO 14971 연계)
| 위해 | 통제 |
|---|---|
| 부적합 모델 선택(인구 오보정) | preferred 정책(§2)·PCE caution·재보정(§4) |
| 미검증 계수 활성화 | 2계층 게이트(§3)·vignette 회귀 |
| 모델 출처 혼동(임상의) | UI 모델 라벨(v1.13.4)·단계별 disclaimer(§7) |
| 가정값 오용(SBP/BMI/흡연) | 실측 우선(v1.13.3)·`*Assumed`/`*Measured` 플래그·흡연 핸드오프(HANDOFF #7) |
| 드리프트 미감지 | 모니터링(§5) |

## 10. 로드맵
- **무의존(즉시 가능)**: 입력/출력 드리프트 모니터링 구현(§5)·검증 단계 disclaimer 코드화(§7)·SOUP 목록 작성(§6).
- **게이트**: 보정 드리프트·재보정(결과 데이터)·K-CVD 활성화(소스)·SCORE2-D 도입(UKPDS 대체)·SDI add-on(우편번호). UACR add-on은 **계수 게이트 해제·위험식 활성**(v1.20.82·S12 재현) — 자동 소싱은 #8 요크레아티닌/직접 ACR 노출 대기.
- **차기 무의존 후보**: 본 거버넌스의 "검증 단계 disclaimer 코드화"(§7) + "드리프트 모니터링 잡"(§5)이 가장 실행 가능.
