# AHA PREVENT 구현 검토 (Implementation Review)

> 작성: 2026-06-18 · 선행: [레퍼런스 애드덤](../01-plan/reference-survey-addendum-2026-06.md)·[K-CVD plan](../01-plan/features/kcvd-localization.plan.md)
> 결론 선요약: ✅ **구현·검증·라이브 완료**(2026-06-18). PooledCohort 오픈소스(`coefs_prevent.xlsx`·`R/prevent.R`)서 계수·함수형태 프로그램적 추출 → **참조 vignette 교차검증 통과**(50F→ASCVD 9.2%·총CVD 14.7%·HF 8.1% 정확 재현) → `_COEF_VERIFIED=True` 활성. **K-CVD와 달리 게이트 통과**(검증 가능). 다모델 패널서 **PCE 대체 우선모델**로 라이브.

## 1. PREVENT vs K-CVD — 검증가능성 대비 (핵심 차이)
| 항목 | K-CVD | **PREVENT** |
|---|---|---|
| 계수 출처 | 논문 PDF 표만(자동추출 미검증·불완전) | **공식 AHA "AHAprevent"(R·STATA) + CRAN `preventr`(오픈소스)** |
| 검증 | 사람 PDF 대조 필요(난점) | **레퍼런스 구현 교차검증 가능**(preventr 소스·테스트값) |
| 판정 | 계수 게이트(2차 검증 게이트로 차단 중) | **계수 신뢰성 해소** → 함수형태·입력이 과제 |
→ PREVENT는 K-CVD의 "계수 못 믿음" 문제를 구조적으로 회피. **구현 검토의 무게중심이 계수→함수형태/입력으로 이동.**

## 2. 함수형태 (정밀 — 단순 Cox 아님)
- 성별·**인종무관**·**10년·30년**, ASCVD + **심부전** + 총 CVD. [Circulation 2023;148:1982, PMID 37947085]
- 기저 예측변수: SBP·HDL-C·**비HDL-C(=TC−HDL)**·eGFR·흡연·항고혈압/스타틴 사용·당뇨 (+총CVD모델 BMI).
- **구간 선형 스플라인(매듭)**: SBP(110mmHg 기준 <110·≥110 per 20mmHg), eGFR(매듭 per −15), BMI 비선형. **중심화 + 매듭 항** → 단순 `Σβ(x−x̄)`보다 정교.
- 총 **~100 세트 β·절편**(성별 × 10/30년 × 결과 × 기저/add-on). add-on=HbA1c·UACR·SDI(선택).
- **함의**: 엔진은 비HDL 파생·스플라인 매듭 항·성별/호라이즌 분기를 구현해야 함. K-CVD 스캐폴드의 `_cox_10yr_risk`로 부족 → PREVENT 전용 함수형태 필요.

## 3. 계수 취득·검증 전략 (K-CVD 교훈 적용)
1. **출처**: CRAN `preventr`(martingmayer/preventr, MIT/오픈) 또는 공식 AHAprevent R 데이터 — 소스코드의 계수 테이블 = PDF 표보다 신뢰.
2. **교차검증**: 동일 입력에 트윈 구현 vs `preventr` 출력 일치 확인(참조벡터). preventr Shiny/문서의 예시값 사용.
3. **안전 게이트**: K-CVD와 동일하게 `_COEF_VERIFIED`(사람/교차검증 전 비활성). 단 PREVENT는 검증이 *가능*하므로 게이트 통과가 현실적.
4. ⚠️ 라이선스: 계수는 공개 출판물·식(사실, 저작권 비대상)이나 특정 구현 코드 복사는 라이선스 확인. → 식·계수만 참조, 구현은 자체.

## 4. 입력 가용성 (라이브 프로빙, 2026-06-18)
| PREVENT 입력 | HIS 가용 | 비고 |
|---|---|---|
| 연령·성 | ✅ Patient | |
| 비HDL(TC−HDL) | ✅ Total Cholesterol·HDL | 파생 |
| eGFR | ✅ (creatinine→CKD-EPI 2021) | **PREVENT도 동일 eGFR식 — 정합** |
| SBP | ✅ vitals 경로(lab Observation엔 없음) | _factors는 sbp=None, vitals/쿼리로 |
| 당뇨 | ✅ (HbA1c≥6.5 도출) | |
| 항고혈압/스타틴 사용 | ✅ MedicationRequest(파생 가능) | 본 환자 0건이나 필드 존재 |
| **흡연** | ❌ **부재**(Observation/social history 미확인) | **트윈 현 PCE도 비흡연 기본값 — 기존 갭** |
| **BMI(키·몸무게)** | ❌ **부재** | 총-CVD 모델 필요. ASCVD 기저모델 필수성 원문 확인 |
| HbA1c·UACR(add-on) | ✅ HbA1c·Microalbumin | 선택 add-on |
→ **핵심 제약 = 흡연·BMI 부재.** 계수가 아니라 입력이 실 게이트(흡연은 PCE/K-CVD 공통 기존 갭).

## 5. 입력 갭 대응
- **흡연**: HIS `Observation`(LOINC 72166-2 tobacco) 또는 social history 존재 여부 재확인 필요. 부재 시 "흡연상태 미상→보수적 비흡연 + 표기"(현 PCE와 동일 한계, 정직 표기). HIS에 흡연 노출 요청(핸드오프).
- **BMI**: 키·몸무게 `Observation`(8302-2·29463-7) 확인. 부재 시 ASCVD-특이 모델(BMI 비필수일 수 있음)만 우선·총CVD/심부전은 BMI 확보 후. 원문서 모델별 필수입력 확인.

## 6. 통합 설계 (다모델 패널)
- `risk/clinical_prevent.py`: 성별·호라이즌(10/30)·결과(ASCVD/HF/총CVD) 분기 + 비HDL·스플라인 매듭. `_PREVENT_COEF` placeholder + `_COEF_VERIFIED` 게이트(K-CVD 패턴 재사용).
- `project()` 병기: `preventAscvd10yrPct`·`preventAscvd30yrPct`·`preventHf10yrPct`·`preventCvdTotal` + `preferredAscvdModel` 우선순위 갱신(국제 현대=PREVENT, 한국=K-CVD).
- 예후 비교: `prognostic.py`로 PCE vs PREVENT vs K-CVD 보정/판별(데이터 확보 시).
- 검증: 참조벡터(preventr 교차) + 단조성·스플라인 매듭 경계 + 입력갭 표기.

## 7. 판정·권고
- **GO(조건부)**: 계수 신뢰성은 PREVENT가 우월(검증가능) → K-CVD보다 *구현 리스크 낮음*. 단 **함수형태 포팅(스플라인) + 흡연/BMI 입력**이 선결.
- **권고 순서**:
  1. CRAN `preventr` 소스서 기저 ASCVD(10년) 성별 계수·매듭·중심화 정밀 확보 + 참조벡터 1~2건.
  2. ✅ **스캐폴드 완료**(2026-06-18): `clinical_prevent.py` 제네릭 평가기(비HDL·logit/cox link·성별/결과/호라이즌 분기) + `_PREVENT_SPEC` placeholder + `_COEF_VERIFIED` 2차 게이트 + `project()` 병기(`preventAscvd10yrPct`·`preventAvailable`). `test_prevent.py` 7건(fail-safe·2차게이트·비HDL·더미spec 단조성) + **참조 vignette(50F→ASCVD 9.2%)를 수용기준 테스트로 인코딩**(미포팅 시 skip, 실 spec 시 활성). 274 passed.
  3. 흡연/BMI HIS 가용성 재프로빙(✅ 1차: 둘 다 부재 확인) → 갭 표기 또는 핸드오프.
  4. **잔여(게이트)**: preventr 소스서 실 spec(계수·매듭·중심화) 포팅 → `_PREVENT_SPEC` 채움 → **참조 vignette(9.2%) 교차검증 통과** → `_COEF_VERIFIED=True` → 병기 라이브(10년 ASCVD 우선, HF/30년 후속). *vignette 통과 = 정확성 자동 보증(K-CVD에 없던 수용 게이트).*
- **포지셔닝**: PREVENT=현대 국제 베이스라인(+심부전·신장대사, PCE 대체), K-CVD=한국 현지, SCORE2-D=당뇨. 다모델 패널 + 예후 비교로 운영 우선모델 근거화.

## 출처
PREVENT: Circulation 2023;148:1982 (PMID 37947085) · CRAN `preventr`(martingmayer/preventr) · 공식 AHAprevent(R/STATA) · 입력: HIS FHIR 라이브 프로빙 2026-06-18.
