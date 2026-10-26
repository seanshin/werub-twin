# 논문 4 — 정맥혈전색전(VTE) 예방·진단

> [← 색인](00-index.md) · 정본: [clinical-algorithm-spec §4](../../02-design/clinical-algorithm-spec.md)
>
> 예방(Padua 내과·Caprini 외과)과 진단 사전확률(Wells PE·DVT)을 다룬다. **참고용 CDS·비진단.**

---

## 4.1 Padua Prediction Score — 내과 입원 VTE 예방

### 초록
Padua 점수는 내과 입원 환자의 정맥혈전색전(VTE) 위험을 계층화하여 약물 혈전예방 필요성을 안내한다.

### 방법 — 수식 및 변수 정의
가점 합(최대 20점):

| 점수 | 인자 |
|---|---|
| 3 | 활동성 암 · 이전 VTE · 거동제한 · 혈전성향 |
| 2 | 최근(≤1개월) 외상/수술 |
| 1 | 연령 ≥70 · 심/호흡부전 · 급성 심근경색/뇌졸중 · 급성 감염/류마티스 · 비만(BMI ≥30) · 호르몬 치료 |

### 검증 (Worked Example)
75세 + 활동성 암(3) + 거동제한(3) + 연령 ≥70(1) → **7점**, 고위험.

### 임상 해석 및 활용
≥4 = 고위험 → 금기(출혈·혈소판감소·CrCl <30) 없으면 약물 혈전예방. 예방 미시행 시 VTE 약 11% 보고.

### 트윈 구현 및 한계
- 구현: `twin/risk/inpatient.py::padua_vte`. 일부 인자는 문제목록·검사에서 자동 소싱, 임상 판단 인자는 입력 의존.

### 참고문헌
1. Barbar S, et al. *J Thromb Haemost* 2010.

---

## 4.2 Caprini RAM 2005 — 외과 VTE 예방

### 초록
Caprini 위험평가모형(RAM)은 외과 환자의 VTE 위험을 가중 합산하여 기계적/약물 예방을 단계화한다. 트윈은
**가족력 VTE = 3점**을 다출처 정합으로 확정하였다(일부 이차 출처의 1점 오분류 정정).

### 배경 및 임상적 근거
외과 주술기 VTE 예방의 표준 위험도구. 인자별 가중치(1·2·3·5점)가 위험 기여를 반영한다.

### 방법 — 수식 및 변수 정의
가중 합:

| 점수 | 인자(발췌) |
|---|---|
| 1 | 나이 41–60 · 소수술 · 정맥류 · 염증성 장질환 · 다리 부종 · BMI >25 · 급성 심근경색 · 울혈성 심부전 · 패혈증 · 폐질환 · COPD · 와상 · 임신/피임/유산 |
| 2 | 나이 61–74 · 대수술(>45분) · 관절경 · 복강경 · 악성종양 · 72시간 와상 · 석고 고정 · 중심정맥관 |
| 3 | 나이 ≥75 · 과거 VTE · **가족력 VTE** · Factor V Leiden · 프로트롬빈 20210A · 루푸스항응고 · 항카디오리핀 · 호모시스테인 상승 · HIT · 기타 혈전성향 |
| 5 | 관절치환 · 고관절/골반/다리 골절 · 뇌졸중 · 다발외상 · 척수손상 |

### 검증 (Worked Example)
65세(2) + BMI 30(1) + 대수술(2) + 악성종양(2) + 과거 VTE(3) = **10점**, 최고위험.

### 임상 해석 및 활용
0–1 저 · 2 중 · 3–4 고 · ≥5 최고위험. 위험군에 따라 조기 거동·기계적 예방·약물 예방을 단계화.

### 트윈 구현 및 데이터 소싱
- 구현: `twin/risk/inpatient.py::caprini_vte`. 나이·BMI·문제목록은 자동 소싱. **석고·응고인자 등 일부는 HIS
  데이터모델 확장 대기** — 미포함 시 점수 과소평가 가능성을 화면에 표면화(임상 입력 시 점수 상향).

### 한계
- 일부 인자의 HIS 미보유로 부분 산출. 최종 예방 결정은 출혈 위험과 함께 개별 판단.

### 참고문헌
1. Caprini JA. *Dis Mon* 2005. (가족력 VTE = 3점: txtrial PDF · StatPearls 다출처 정합)

---

## 4.3 Wells PE — 폐색전 사전확률

### 초록
Wells PE 점수는 폐색전(PE)의 검사 전 확률을 계층화하여 D-dimer·영상검사 전략을 안내한다.

### 방법 — 수식 및 변수 정의
고정 가점(최대 12.5점):

| 점수 | 인자 |
|---|---|
| 3 | 임상적 DVT 징후 |
| 3 | PE가 가장 유력한 진단 |
| 1.5 | 심박수 >100 |
| 1.5 | 부동/수술(≤4주) |
| 1.5 | 과거 PE/DVT |
| 1 | 객혈 |
| 1 | 활동성 암 |

### 임상 해석 및 활용
- 3단계: 저(0–1) / 중(2–6) / 고(≥7).
- 2단계: ≤4 = PE 낮음(D-dimer 음성 시 배제 가능) / >4 = PE 높음(영상).

### 트윈 구현 및 한계
- 구현: `twin/risk/wells.py::wells_pe`. 임상 인자(DVT 징후·"PE 최우선")는 임상 입력 의존. 사전확률 도구로, 확진은
  영상.

### 참고문헌
1. Wells PS, et al. *Ann Intern Med* 2000 / *Thromb Haemost* 2000.

---

## 4.4 Wells DVT — 심부정맥혈전 사전확률

### 초록
Wells DVT 점수는 심부정맥혈전(DVT)의 검사 전 확률을 계층화하여 압박초음파·D-dimer 전략을 안내한다.

### 방법 — 수식 및 변수 정의
각 +1점(대체진단이 동등 이상 유력하면 −2점):

활동성 암 · 하지 마비/부동 · 최근(≤12주) 와상/대수술 · 심부정맥 주행 압통 · 다리 전체 부종 · 종아리 둘레 반대측
대비 >3cm · 함요부종 · 측부표재정맥 · 과거 DVT.

### 임상 해석 및 활용
- 3단계: 저(≤0) / 중(1–2) / 고(≥3).
- 2단계: <2 = unlikely / ≥2 = likely(압박초음파).

### 트윈 구현 및 한계
- 구현: `twin/risk/wells.py::wells_dvt`. 활동성 암·과거 DVT는 자동 소싱, 이학적 인자는 임상 입력. 확진은 초음파.

### 참고문헌
1. Wells PS, et al. *Lancet* 1997 / *NEJM* 2003.

---

## 4.5 PESI · sPESI — 확진 폐색전 30일 사망 위험

### 초록
PESI(Pulmonary Embolism Severity Index)와 단순화판 sPESI는 **확진 급성 PE** 환자의 30일 사망 위험을
계층화하여 외래 치료 가능성과 입원·모니터링 강도를 안내한다. Wells(4.3)가 *진단 전 사전확률*이라면
PESI/sPESI는 *확진 후 예후* 도구다.

### 방법 — 수식 및 변수 정의
**PESI**(Aujesky 2005, 가중 합):

| 점수 | 인자 |
|---|---|
| 나이(세) | 연령 그대로 가점 |
| +10 | 남성 |
| +30 | 암 |
| +10 | 심부전 |
| +10 | 만성폐질환 |
| +20 | HR ≥110 |
| +30 | SBP <100 |
| +20 | RR ≥30 |
| +20 | 체온 <36℃ |
| +60 | 의식변화 |
| +20 | SpO2 <90% |

**sPESI**(Jiménez 2010, 각 1점·max 6): 나이>80 · 암 병력 · 만성 심폐질환(심부전 또는 만성폐질환) ·
HR≥110 · SBP<100 · SpO2<90%.

### 검증 (Worked Example)
70세 남·암·심부전·만성폐질환·HR115·SBP95·RR32·35.5℃·의식변화·SpO2 88 →
70+10+30+10+10+20+30+20+20+60+20 = **300점, V등급**(테스트 인코딩·회귀 고정).

### 임상 해석 및 활용
- PESI 등급(30일 사망률, MDCalc 유도+검증 코호트 범위): I ≤65(0.0–1.6%) · II 66–85(1.7–3.5%) ·
  III 86–105(3.2–7.1%) · IV 106–125(4.0–11.4%) · V >125(10.0–24.5%). I–II는 외래 치료 고려.
- sPESI: 0 = 저위험(30일 사망 1.0%·유도 / 1.1%·RIETE 검증) · ≥1 = 고위험(10.9% / 8.9%).

### 트윈 구현 및 한계
- 구현: `twin/risk/pe_severity.py::pesi/spesi` · `/patients/{id}/pe-severity`. 나이·성별·문제목록(암·심부전·
  만성폐)·의식(GCS/ACVPU)·활력(HR/SBP/RR/체온/SpO2, 동의 게이트) 자동 소싱 + 오버라이드.
- 결측 활력은 0(미충족) 처리하되 missingInputs로 **과소평가 가능**을 표면화. 확진 PE 대상(사전확률은 Wells).

### 참고문헌
1. Aujesky D, et al. Derivation and validation of a prognostic model for pulmonary embolism.
   *Am J Respir Crit Care Med* 2005;172:1041-6.
2. Jiménez D, et al. Simplification of the pulmonary embolism severity index. *Arch Intern Med* 2010;170:1383-9.
3. MDCalc — Pulmonary Embolism Severity Index (PESI): https://www.mdcalc.com/calc/1304/pulmonary-embolism-severity-index-pesi

---

## 4.6 급성 PE 임상분류 Category A–E — 2026 AHA/ACC

### 초록
2026 AHA/ACC 급성 PE 가이드라인(첫 미국 통합판)은 기존 massive/submassive 이분법을 폐기하고,
중증도 점수·심폐기능(트로포닌·우심실)·혈역학을 통합한 **임상분류 Category A–E**를 도입했다.
트윈은 sPESI/PESI 자동 산출과 연계해 분류를 제시하고, 혈역학·바이오마커는 임상 입력에 위임한다.

### 방법 — 분류 기준
| 분류 | 기준 | 처분(요지) |
|---|---|---|
| **A** | 무증상 우연발견 | 응급실 귀가 고려 |
| **B** | 증상 + 저중증(PESI I–II / sPESI 0 / Hestia 0) | 조기퇴원·외래 합리적 |
| **C** | 고중증(PESI III–V / sPESI≥1 / Hestia≥1) — C1 트로포닌·RV 둘 다 음성 / C2 1개 양성 / C3 둘 다 양성 | 입원 · 24–72h 관찰 |
| **D** | 초기 심폐부전 — D1 일과성 저혈압 / D2 +관류저하(젖산↑·AKI·핍뇨) | 입원 · 혈역학 지원 · 카테터/기계적 치료 고려 가능 |
| **E** | 심폐부전 — E1 지속 저혈압(승압제 반응) / E2 불응성 쇼크·심정지 | 고급 치료 권고 · E2 VA-ECMO 고려 |
| **R** | 호흡 수식어(저산소·빈호흡·산소요구↑) — B–E에 부가 | — |

### 임상 해석 및 활용
- 분류의 축은 해부학적 혈전 부담이 아니라 **생리학적 영향**(중증도·심폐기능·혈역학)이다.
- 트윈 fail-safe: 혈역학(D/E)·트로포닌·RV·증상 여부는 **임상 입력**(자동 추정 금지) · 중증도 점수
  미상이면 분류 미산출 · C 서브분류는 트로포닌·RV **둘 다 평가된 경우에만** C1 부여(과소분류 방지) ·
  SBP<90 관측 시 D/E 감별 입력 요구를 표면화.

### 트윈 구현 및 한계
- 구현: `twin/risk/pe_severity.py::pe_category` · `/patients/{id}/pe-severity` · 웹 `PeSeverityCard`.
- 처치 권고(혈전용해·카테터·ECMO 등)는 요지 전사 — **원문 가이드라인이 우선**한다. Hestia 기준은 미구현
  (sPESI/PESI 경로로 충분·필요 시 확장).

### 참고문헌
1. 2026 AHA/ACC/ACCP/ACEP/CHEST/SCAI/SHM/SIR/SVM/SVN Guideline for the Evaluation and Management of
   Acute Pulmonary Embolism in Adults. *Circulation* 2026. https://www.ahajournals.org/doi/10.1161/CIR.0000000000001415
2. 2026 Acute Pulmonary Embolism Guideline-at-a-Glance. *JACC*. https://www.jacc.org/doi/10.1016/j.jacc.2025.12.023
