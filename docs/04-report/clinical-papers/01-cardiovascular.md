# 논문 1 — 심혈관 위험 (ASCVD 10년) 다모델 패널

> [← 색인](00-index.md) · 정본: [clinical-algorithm-spec §1](../../02-design/clinical-algorithm-spec.md)
>
> 트윈은 동일 입력에 대해 복수의 10년 심혈관 위험식을 병기하고, 한국인에 대해서는 K-CVD를 preferred로
> 강조한다. 오케스트레이션은 `twin/risk/clinical.py::project`가 담당한다. **전 모델은 참고용 CDS·비진단.**

---

## 1.1 K-CVD — 한국인 심혈관질환 위험예측 (preferred)

### 초록
K-CVD는 한국인 대규모 코호트(국민건강보험 표본코호트 NHIS-NSC, 약 32만 명)에서 유도된 성별 특이 10년
죽상경화성 심혈관질환(ASCVD) 위험 예측식이다(개발 코호트 AUC 0.846). 한국인 적합성이 검증되어 트윈에서
**preferred 모델**로 채택되었다. 계수·기준생존함수(S₀)·worked example은 원 논문 Supplementary에서 전사하여
참조 벡터를 정확히 재현하였다(`_COEF_VERIFIED=True`).

### 배경 및 임상적 근거
서구 유래 위험식(ASCVD-PCE)은 한국인에서 위험을 약 2배 과대 추정하는 것으로 보고되었다. K-CVD는 한국인
코호트에서 직접 유도되어 인구 적합성 문제를 해소한다.

### 방법 — 수식 및 변수 정의
- **모형**: 성별 Cox 비례위험모형. 10년 위험 = 1 − S₀^exp(Σβᵢxᵢ − 평균).
- **변수**: 연령, 수축기혈압(SBP), 총콜레스테롤(TC), HDL, 흡연, 당뇨, 요단백(딥스틱 서수) 등.
- **중요 구현 세부**:
  - **ln(TC)·ln(HDL)는 미중심화**(원 예제가 raw 값 사용) — 중심화 대상은 age40·SBP120·TG150·요단백 서수.
  - 여성에서 지질강하제 사용 × TC 상호작용 항 포함.

### 검증 (Worked Example)
원 논문 참조 벡터를 정확히 재현: **남성 2.51%**(선형예측자 합 4.13158), **여성 1.48%**(합 2.40164).

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical_kcvd.py`. 입력은 HIS FHIR 관측치(지질·혈압·HbA1c 등)에서 소싱.
- 성별 불명 → 산출 거부(None). 입력 가정 시 플래그(`kcvdInputsAssumed`).

### 임상 해석 및 활용
10년 위험(%). 범주: 저 <5 · 경계 5–7.5 · 중등도 7.5–20 · 고 ≥20 (ACC/AHA 참고). 스타틴 등 일차예방 상담의
보조 근거로 활용하며, 개별 위험증강인자를 함께 고려한다.

### 한계
- 개발 코호트 밖 인구·극단 입력에서 외삽 주의. 요단백은 딥스틱 서수 근사.
- 예후(치료 효과) 인과 해석 불가 — 위험 계층화 도구.

### 참고문헌
1. Korean CVD risk prediction model. *Epidemiol Health* 2023;45:e2023052 (PMC10593588). Supplementary 3.

---

## 1.2 AHA PREVENT (2023)

### 초록
PREVENT(Predicting Risk of cardiovascular disease EVENTs)는 인종을 배제하고 심혈관-신장-대사(CKM) 인자를
통합한 미국심장협회(AHA) 10년·30년 위험식이다. ASCVD뿐 아니라 심부전(HF)·총 CVD를 함께 산출하며, PCE의
과대예측을 교정한다. 계수는 공개 저장소에서 프로그램적으로 추출하여 참조 vignette를 재현하였다.

### 배경 및 임상적 근거
PCE(2013)의 위험 과대추정과 인종 계수 문제를 해결하기 위해 개발되었다. 비-HDL 콜레스테롤·eGFR·(선택)
HbA1c·요알부민/크레아티닌비(UACR)·사회적 결핍지수(SDI)를 반영한다.

### 방법 — 수식 및 변수 정의
- **모형**: 성별 특이 회귀(스플라인·매듭·상호작용). 지질 단위 변환(mg/dL→mmol/L).
- **출력**: 10년·30년 ASCVD·총 CVD·HF 위험(%). HbA1c/UACR/SDI는 add-on 항.
- 계수는 손 전사가 아니라 `bcjaeger/PooledCohort`의 `coefs_prevent.xlsx`를 프로그램(openpyxl) 추출.

### 검증 (Worked Example)
preventr vignette: 50세 여성·SBP 160(치료)·당뇨·eGFR 90·BMI 35 → **10년 ASCVD 9.2%**, 총 CVD 14.7%, HF
8.1%. 30년 vignette: 35.4 / 53 / 39. (`_COEF_VERIFIED=True`)

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical_prevent.py`. UACR 항은 요알부민·요크레아티닌 입력 게이트에 종속.

### 임상 해석 및 활용
PCE 대비 보정이 개선된 통합 위험식. CKM 인자가 있는 환자에서 특히 유용. 10년·30년 위험을 함께 제시.

### 한계
- UACR·SDI 미가용 시 해당 항 생략(부분 입력). 한국인 재보정은 별도 이슈(K-CVD가 preferred).

### 참고문헌
1. Khan SS, et al. Novel Prediction Equations for Absolute Risk Assessment of Total CVD (PREVENT). *Circulation*
   2023/2024. 계수: bcjaeger/PooledCohort.

---

## 1.3 SCORE2 Asia-Pacific (범아시아·2021)

### 초록
SCORE2-AP는 유럽 SCORE2를 아시아·태평양 지역으로 재보정한 비당뇨 성인 10년 심혈관 위험 스크리닝 도구다.
한국은 저위험(Low) region으로 분류되며, region rescaling(scale1/scale2)을 적용한다.

### 방법 — 수식 및 변수 정의
- **모형**: 성별 특이 선형예측자 β + region rescaling. 기준생존 **남성 S₀=0.9605·여성 S₀=0.9776**.
- 여성 계수·S₀는 공개 R 패키지(CRAN RiskScorescvd)에서, region scale은 Europe PMC 부록 Table 5에서 확보.

### 검증 (Worked Example)
50세 남성·Low region·흡연·비당뇨·SBP 140·TC 5.5·HDL 1.3 → **10.3%** 정확 재현.

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical_score2ap.py`. 비당뇨 스크리닝 대상.

### 임상 해석 및 활용
아시아·태평양 재보정 위험(%). 한국인 다모델 비교의 교차검증 축으로 활용(preferred는 K-CVD).

### 한계
- 비당뇨 스크리닝용(당뇨는 SCORE2-Diabetes 계열 별도). 원 SCORE2 여성 계수 접근 제약으로 오픈소스 경유
  확보 이력이 있어, 갱신 시 재검증 필요.

### 참고문헌
1. SCORE2 working group. *Eur Heart J* 2021;42:2439. · SCORE2-AP. *Eur Heart J* 2025;46(8):702.

---

## 1.4 ASCVD-PCE (Pooled Cohort Equations·2013) — 레거시

### 초록
ACC/AHA Pooled Cohort Equations는 10년 ASCVD 위험의 고전적 표준식이다. 다만 **한국인에서 약 2배 과대추정**
하므로 트윈에서는 caution·비-preferred로 병기한다.

### 방법 — 수식 및 변수 정의
성별·인종 특이 계수(트윈은 White/Other 계수, 40–79세). 연령·TC·HDL·SBP(치료 여부)·흡연·당뇨.

### 검증
외부 앵커 55세 여성 = 2.1% 재현. 단조성 검증.

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical_pce.py`. 한국인 과대추정 caution 표기.

### 임상 해석 및 한계
과거 가이드라인 호환용. 한국인에는 K-CVD 권장. Aa(흑인) 계수는 미구현.

### 참고문헌
1. Goff DC, et al. *Circulation* 2014;129(25 Suppl 2):S49.

---

## 1.5 UKPDS 56 (당뇨 CHD 10년)

### 초록
UKPDS 56은 제2형 당뇨 환자에서 관상동맥심질환(CHD) 10년 위험을 추정하는 당뇨 특이식이다.

### 방법 — 수식 및 변수 정의
연령·성별·흡연·HbA1c·SBP·총/HDL·당뇨 이환기간을 반영한 당뇨 특이 CHD 위험(%).

### 트윈 구현 및 임상 해석
- 구현: `twin/risk/clinical_pce.py::ukpds56_chd_10yr`. 당뇨 환자의 CHD 위험 보조 계층화. 단조성·경계 검증.

### 참고문헌
1. Stevens RJ, et al. *Clin Sci* 2001 (UKPDS 56).

---

## 1.6 종합 위험지수 (트윈 합성 · 참고용 · 비공표)

### 초록
종합 위험지수는 **공표 점수가 아니라 트윈이 정의한 투명 가중 보조지표**다. 주요 조절가능 위험인자를 하나의
0~1 스케일로 요약하여 인자 기여를 시각화한다. 공인 엔진을 대체하지 않으며, 계수는 문헌 계수가 아닌 임상
가중 설계값임을 명시적으로 표기한다.

### 방법 — 수식 및 변수 정의
각 인자를 임상범위로 0–1 정규화한 뒤 가중 합:

```
지수 = 0.30·HbA1c' + 0.20·SBP' + 0.20·eGFR' + 0.15·LDL' + 0.10·흡연 + 0.05·연령'
```

- 정규화: HbA1c 5.5–10 · SBP 120–180 · LDL 100–190 · eGFR 90→15(역방향) · 연령 40–80 · 흡연 0/1. 각 값은
  [0,1]로 클램프.
- 기여인자(contributors)를 내림차순으로 함께 노출.

### 임상 해석
저 <0.3 · 중 0.3–0.6 · 고 ≥0.6. **어떤 인자가 위험을 끌어올리는지**를 보여주는 교육·상담 보조 지표.

### 한계 (중요)
- **비공표 합성지표**: 절대 위험(%)이 아니며, 역학적으로 검증된 사망/사건 확률이 아니다. 임상 결정은 공표
  위험식(K-CVD 등)과 개별 판단에 근거해야 한다. 지수는 인자 기여 요약 용도로만 사용한다.

### 트윈 구현
- 구현: `twin/risk/clinical.py::risk_index`(성인 게이트). 검증 수준: N/A(투명 정의·비공표).

### 참고문헌
- 트윈 자체 정의(문헌 계수 아님). 투명 노출이 목적.

---
*전 심혈관 모델은 참고용 결정지원이며 진단이 아니다. 개별 임상 판단·최신 가이드라인이 우선한다.*
