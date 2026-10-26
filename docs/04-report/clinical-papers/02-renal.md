# 논문 2 — 신장 (CKD · AKI)

> [← 색인](00-index.md) · 정본: [clinical-algorithm-spec §2](../../02-design/clinical-algorithm-spec.md)

---

## 2.1 CKD-EPI 2021 — 추정사구체여과율(eGFR)

### 초록
CKD-EPI 2021은 인종 계수를 배제한 크레아티닌 기반 추정사구체여과율(eGFR) 산출식으로, 신기능 평가·CKD 병기·
약물 용량 조정의 기준이 된다. 트윈은 성인 대상 표준식을 구현하고 MDCalc로 교차검증하였다.

### 배경 및 임상적 근거
기존 CKD-EPI 2009는 인종(흑인) 계수를 포함해 형평성 논란이 있었다. 2021 개정식은 인종을 제거하여 race-free
표준으로 채택되었다.

### 방법 — 수식 및 변수 정의
혈청 크레아티닌(Scr, mg/dL), 연령, 성별로 산출:

```
eGFR = 142 × min(Scr/κ, 1)^α × max(Scr/κ, 1)^(−1.200) × 0.9938^연령 × (1.012 if 여성)
```

- κ = 0.7(여성) / 0.9(남성), α = −0.241(여성) / −0.302(남성).
- 단위: mL/min/1.73m².

### 검증
MDCalc 대조로 재현 확인. CKD 병기 매핑(아래) 일관.

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical.py::egfr_ckd_epi_2021`. Scr은 HIS FHIR **혈청 크레아티닌** 관측치에서 소싱하며,
  요 크레아티닌·ACR과의 오염을 배제한다(`_serum_cr_obs`).

### 임상 해석 및 활용
| eGFR (mL/min/1.73m²) | CKD 단계 |
|---|---|
| ≥90 | G1 |
| 60–89 | G2 |
| 45–59 | G3a |
| 30–44 | G3b |
| 15–29 | G4 |
| <15 | G5 |

신독성 약물 용량 조정·조영제 위험·CKD 관리의 기준. 급성 변동 시 단일 eGFR 해석에 주의(AKI 병기 §2.3 참조).

### 한계
- 근육량 극단(악액질·비만·절단)·급성 변동 시 정확도 저하. 단일 측정은 만성 안정 상태를 가정.

### 참고문헌
1. Inker LA, et al. New Creatinine- and Cystatin C–Based Equations to Estimate GFR without Race. *NEJM* 2021.

---

## 2.2 KDIGO CKD 위험범주 (eGFR × 알부민뇨)

### 초록
KDIGO 위험범주는 eGFR 단계(G)와 알부민뇨 단계(A)의 조합으로 CKD 진행·심혈관 위험을 저/중/고/초고로 계층화
하는 heat map이다.

### 방법 — 수식 및 변수 정의
- **eGFR 단계**: G1–G5(§2.1).
- **알부민뇨 단계**: A1 <30 · A2 30–300 · A3 >300 (mg/g). ACR(mg/g) = 요알부민 / 요크레아티닌.
- 두 축의 조합 → 위험범주(저·중·고·초고, KDIGO 2012 heat map).

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/clinical.py::acr_mg_g / albuminuria_stage / kdigo_ckd_risk`.
- **입력 게이트(⛓)**: ACR 계산에 요 크레아티닌이 필요하며, 미가용 시 알부민뇨 단계는 산출하지 않는다.

### 임상 해석 및 활용
CKD 관리 강도·신장내과 의뢰·심혈관 위험 통합 관리의 근거. eGFR 단독보다 알부민뇨를 함께 볼 때 예후 예측력이
향상된다.

### 한계
- 스폿 ACR은 일중 변동·운동·감염 영향. 확진은 반복 측정 권장.

### 참고문헌
1. KDIGO 2012 Clinical Practice Guideline for the Evaluation and Management of CKD. *Kidney Int Suppl*.

---

## 2.3 KDIGO AKI 병기 (급성신손상)

### 초록
KDIGO AKI 병기는 혈청 크레아티닌의 **급성 변화**를 기준으로 급성신손상을 1~3기로 분류한다. 트윈은 **급성
성분이 있을 때만 병기**하여 만성 안정 고크레아티닌의 위양성(가짜 3기)을 방지한다.

### 배경 및 임상적 근거
신독성 약물·조영제·저혈압 등에 의한 AKI의 조기 인지와 용량 조정을 위한 표준. 단일 고Cr 값을 AKI로 오판하면
불필요한 경보·약물 중단으로 이어질 수 있어, **급성 변화의 존재**가 병기의 전제다.

### 방법 — 수식 및 변수 정의
급성 성분(기저 대비 ≥1.5배 상승 **또는** ≥0.3 mg/dL 상승)이 존재할 때만 병기:

| 병기 | 크레아티닌 기준 |
|---|---|
| Stage 1 | 1.5–1.9배 상승 또는 ≥0.3 mg/dL 상승 |
| Stage 2 | 2.0–2.9배 상승 |
| Stage 3 | ≥3배 상승 또는 ≥4.0 mg/dL |

- 소변량 기준은 별도(현재 미가용).

### 검증 (Worked Example)
- 1.0 → 2.4 mg/dL = **Stage 2**.
- 4.3 → 4.5 mg/dL(급성 성분 없음·만성 안정) = **Stage 0**(위양성 방지).

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/inpatient.py::kdigo_aki_stage`. 기저·현재 혈청 Cr을 HIS 시계열에서 소싱(최신값·기저 비교).

### 임상 해석 및 활용
신독성 약물·조영제 재평가·수액/관류 관리·신장내과 협진의 트리거. 병기가 오르면 원인 검토와 용량 재조정.

### 한계
- 크레아티닌 기준만 사용(소변량 미반영). 기저 Cr 부재 시 병기 신뢰도 저하. 근육량·수화 상태 영향.

### 참고문헌
1. KDIGO 2012 Clinical Practice Guideline for Acute Kidney Injury. *Kidney Int Suppl*.
