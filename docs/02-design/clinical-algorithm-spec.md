# 임상 알고리즘 명세 — 출처 추적 가능 스펙 (Clinical Algorithm Specification)

> 작성 2026-07-13. 목적: 트윈이 산출하는 **모든 위험 점수·모델**의 계산식·해석·**권위 출처**·worked
> example·구현 위치·검증 수준을 일관 템플릿으로 명세하여 **추적성(traceability)** 확보.
> 규제 성격: IEC 62304 §5.2/§7·ISO 14971 위험관리파일 근거. 정합: [risk-model-governance](risk-model-governance.md)
> · `twin/risk/model_registry.py` · [risk-engine-clinical-validation](../03-analysis/risk-engine-clinical-validation.analysis.md).
>
> **의료진 검토용 논문집**: 본 명세를 논문 형태(초록·배경·방법·검증·구현·해석·한계·참고문헌)로 확장한
> [clinical-papers](../04-report/clinical-papers/00-index.md)(도메인별). 계수 갱신 시 양쪽 동반 갱신.

## 0. 원칙 · 범례

- **계수 날조 절대 금지**: 모든 계수·컷오프는 권위 출처(원 논문·가이드라인) 전사. worked example 재현이 검증 게이트.
- **참고용 결정지원 · 진단 아님**: 전 알고리즘은 CDS(임상 의사결정 지원). 개별 임상 판단·가이드라인 우선.
- **fail-safe**: 입력 부족 → None(추측 금지)·과소평가 가능 시 표면화(missingInputs/결측 경고).

**검증 수준(V)**: ✅검증(worked example 재현·라이브 검증) · 🟡부분(구조 검증·계수 게이트 잔여) · ⛓입력 게이트.

**추적 필드**: 알고리즘마다 — 임상 목적 · 계산식 · 해석 · **출처** · worked example · 구현(`file::func`) · V.

---

## 1. 심혈관 위험 (ASCVD 10년) — 다모델 패널

트윈은 preferred 모델(한국인=K-CVD)을 강조하고 비-preferred를 병기. `twin/risk/clinical.py::project`가 오케스트레이션.

### 1.1 K-CVD (한국인 심혈관질환 위험예측) — **preferred(한국)**
- **임상 목적**: 한국인 10년 ASCVD 위험(NHIS-NSC 32만 코호트 유도·AUC 0.846).
- **계산식**: 성별 Cox 비례위험(연령·SBP·총콜레스테롤·HDL·흡연·당뇨·요단백 등). ln(TC)/ln(HDL) **미중심화**(원 예제가 raw 사용). 중심화 대상=age40·SBP120·TG150·요단백 딥스틱 서수. 상호작용(여성 지질약×TC).
- **해석**: 10년 위험(%). 범주 저<5·경계5–7.5·중등도7.5–20·고≥20(ACC/AHA 참고).
- **출처**: Korean CVD risk model, *Epidemiol Health* 2023;45:e2023052 — **Supplementary 3(.docx) 계수·S0·worked example 전사**(e-epih.org 원본 취득). `_COEF_VERIFIED=True`.
- **worked example**: 참조벡터 정확 재현 — 남 2.51%(합 4.13158)·여 1.48%(합 2.40164).
- **구현**: `twin/risk/clinical_kcvd.py`. **V: ✅검증**.

### 1.2 AHA PREVENT (2023)
- **임상 목적**: 인종무관 10/30년 심혈관(ASCVD·심부전·총CVD)·CKD/대사 통합. PCE 2배 과대예측 교정.
- **계산식**: 비HDL·스플라인·logistic/cox 성별 계수(mg/dL→mmol/L 변환·매듭·상호작용). HbA1c/UACR/SDI add-on.
- **출처**: Khan SS et al., *Circulation* 2023(AHA PREVENT). 계수=**bcjaeger/PooledCohort `coefs_prevent.xlsx` openpyxl 프로그램 추출**(손전사 아님)·`R/prevent.R` 형태.
- **worked example**: preventr vignette 50F·SBP160치료·당뇨·eGFR90·BMI35 → 10yr ASCVD **9.2%**·총CVD 14.7%·HF 8.1%. 30yr vignette 35.4/53/39.
- **구현**: `twin/risk/clinical_prevent.py`(`_COEF_VERIFIED=True`). **V: ✅검증**.

### 1.3 SCORE2 Asia-Pacific (범아시아·2021)
- **임상 목적**: 아시아·태평양 재보정 10년 심혈관 위험(비당뇨 스크리닝).
- **계산식**: 성별 β + region rescaling(한국=Low·scale1/scale2). 남성 S0=0.9605·여성 S0=0.9776.
- **출처**: SCORE2 2021(원 Eur Heart J) + AP supplement — 여성계수·S0=**CRAN RiskScorescvd `16_SCORE2-Asia-Pacific_func.R`(오픈)** + region scale=**Europe PMC supplementaryFiles Table 5**.
- **worked example**: 50M·Low·흡연·비당뇨·SBP140·TC5.5·HDL1.3 → **10.3%** 정확 재현.
- **구현**: `twin/risk/clinical_score2ap.py`. **V: ✅검증**.

### 1.4 ASCVD-PCE (Pooled Cohort Equations·2013) — 레거시
- **임상 목적**: ACC/AHA 10년 ASCVD. **한국인 오보정(2배 과대)** → caution·비-preferred.
- **출처**: Goff DC et al., *Circulation* 2014(ACC/AHA 2013 가이드라인). 외부 앵커 55F=2.1% 재현.
- **구현**: `twin/risk/clinical_pce.py`. **V: ✅검증(단 한국 caution)**.

### 1.5 UKPDS 56 (당뇨 CHD 10년)
- **출처**: Stevens RJ et al., *Clin Sci* 2001(UKPDS 56). **V: ✅검증(단조성·경계)**.

### 1.6 종합 위험지수 (트윈 합성 · 참고용 · 비공표)
- **임상 목적**: 도메인 횡단 보조 지표 — 주요 조절가능 위험인자를 하나의 0~1 스케일로 투명 요약(공인 엔진 대체 아님).
- **계산식**: 가중 정규화 합 — HbA1c 0.30·SBP 0.20·eGFR 0.20·LDL 0.15·흡연 0.10·연령 0.05. 각 인자 임상범위로 0–1 정규화(HbA1c 5.5–10·SBP 120–180·LDL 100–190·eGFR 90→15 역방향·연령 40–80·흡연 0/1) 후 가중 합.
- **해석**: 저<0.3·중 0.3–0.6·고≥0.6. 기여인자(contributors) 내림차순 표기.
- **출처**: **트윈 자체 정의**(`twin/risk/clinical.py::risk_index`). ★공표점수 아님 — 계수는 임상 가중 설계값(문헌 계수 아님)이며 *투명 노출*이 목적. 참고용 결정지원·비진단.
- **구현**: `twin/risk/clinical.py::risk_index`(성인 게이트·applicability). **V: N/A(비공표 합성지표·투명 정의)**.

---

## 2. 신장 (CKD·AKI)

### 2.1 CKD-EPI 2021 (eGFR)
- **계산식**: 인종배제 크레아티닌 기반 추정사구체여과율(성별·연령·Cr).
- **출처**: Inker LA et al., *NEJM* 2021(race-free CKD-EPI). MDCalc 교차검증.
- **구현**: `twin/risk/clinical.py::egfr_ckd_epi_2021`. **V: ✅검증**.

### 2.2 KDIGO CKD 위험범주 (eGFR × 알부민뇨)
- **계산식**: eGFR 단계(G1–G5) × 알부민뇨 단계(A1<30·A2 30–300·A3>300 mg/g) → 위험(저/중/고/초고).
- **출처**: KDIGO 2012 CKD 임상진료지침(heat map). ACR(mg/g)=요알부민/요크레아티닌.
- **구현**: `twin/risk/clinical.py::acr_mg_g/albuminuria_stage/kdigo_ckd_risk`. **V: ✅검증 · ⛓요크레아티닌 입력 게이트**.

### 2.3 KDIGO AKI 병기 (급성신손상)
- **임상 목적**: 급성신손상 병기(신독성 약물·조영제·용량조정 재평가).
- **계산식**: 급성 성분(≥1.5배 또는 ≥0.3mg/dL) 있을 때만 병기. Stage1=1.5–1.9배 또는 ≥0.3↑ · Stage2=2.0–2.9배 · Stage3=≥3배 또는 ≥4.0mg/dL. **만성 안정 고Cr 오탐 방지**(급성 성분 필수). 소변량 기준 별도(미가용).
- **출처**: KDIGO 2012 AKI 임상진료지침(크레아티닌 기준).
- **worked example**: 1.0→2.4 = Stage 2 · 4.3→4.5(급성 성분 없음) = Stage 0(오탐 방지).
- **구현**: `twin/risk/inpatient.py::kdigo_aki_stage`. **V: ✅검증**.

---

## 3. 심방세동 (항응고 결정지원)

### 3.1 CHA₂DS₂-VASc (뇌졸중 위험)
- **임상 목적**: 심방세동 뇌졸중/전신색전 위험 → 항응고(OAC) 권고.
- **계산식(가점, max 9)**: CHF+1 · HTN+1 · Age 65–74+1/≥75+2 · DM+1 · Stroke/TIA/색전+2 · 혈관질환+1 · 여성+1.
- **해석**: 비성별 위험인자 ≥2 → OAC 권장(ESC 2020 Class I)·=1 고려(IIa)·=0 불필요. 연간 뇌졸중률(%)=Friberg 표.
- **출처**: Lip GYH et al., *Chest* 2010(원 스코어) · **연간위험 Friberg L, *Eur Heart J* 2012**(n=182,678) · 임계 **ESC 2020 AF 가이드라인**.
- **worked example**: 75F·HTN·DM → 5점 · 연 **7.2%** · high(비성별=4≥2 → OAC 권장).
- **구현**: `twin/risk/afib.py::cha2ds2_vasc`. **V: ✅검증**.

### 3.2 HAS-BLED (출혈 위험)
- **계산식(각 1, max 9)**: 조절안된 HTN(SBP>160)·비정상 신(투석/이식/Cr>2.26)·비정상 간·뇌졸중·출혈력·불안정 INR(TTR<60%)·고령(>65)·약물(항혈소판/NSAID)·과음(≥8잔/주).
- **해석**: ≥3 고위험 = 수정가능 인자 교정·밀착 모니터링(**항응고 금기 아님**).
- **출처**: Pisters R et al., *Chest* 2010(Euro Heart Survey).
- **구현**: `twin/risk/afib.py::has_bled`. **V: ✅검증**.

---

## 4. 정맥혈전색전 (VTE) — 예방·진단

### 4.1 Padua Prediction Score (내과 입원 VTE 예방)
- **계산식(가점, max 20)**: 활동성암·이전VTE·거동제한·혈전성향 각 3 · 최근(≤1M)외상/수술 2 · ≥70세·심/호흡부전·급성MI/뇌졸중·급성감염/류마티스·비만(BMI≥30)·호르몬 각 1.
- **해석**: ≥4 고위험 → 약물 혈전예방(금기[출혈·혈소판·CrCl<30] 없으면). 예방 미시행 시 VTE ~11%.
- **출처**: Barbar S et al., *J Thromb Haemost* 2010.
- **worked example**: 75+ 암(3)+거동(3)+≥70(1) → 7점 high.
- **구현**: `twin/risk/inpatient.py::padua_vte`. **V: ✅검증**.

### 4.2 Caprini RAM 2005 (외과 VTE 예방)
- **계산식(가중 합)**: **1점** — 나이41–60·소수술·정맥류·IBD·다리부종·BMI>25·급성MI·CHF·패혈증·폐질환·COPD·와상·임신/피임/유산 / **2점** — 나이61–74·대수술(>45분)·관절경·복강경·악성종양·72h와상·석고·중심정맥관 / **3점** — 나이≥75·과거VTE·**가족력 VTE**·Factor V Leiden·프로트롬빈20210A·루푸스항응고·항카디오리핀·호모시스테인·HIT·기타 혈전성향 / **5점** — 관절치환·고관절/골반/다리 골절·뇌졸중·다발외상·척수손상.
- **해석**: 0–1 저·2 중·3–4 고·≥5 최고위험(기계적/약물 예방 단계화).
- **출처**: Caprini JA, *Dis Mon* 2005. ★**가족력 VTE=3점**(MDCalc 추출이 1점으로 오분류 → txtrial PDF·StatPearls·다출처 정합으로 정정).
- **worked example**: 65세(2)+BMI30(1)+대수술(2)+악성(2)+과거VTE(3)=10 최고위험.
- **구현**: `twin/risk/inpatient.py::caprini_vte`. **V: ✅검증(다출처 정합)**.

### 4.3 Wells PE (폐색전 사전확률)
- **계산식(고정 가점, max 12.5)**: 임상 DVT 징후 3·PE 최우선 진단 3·HR>100 1.5·부동/수술(≤4주) 1.5·과거 PE/DVT 1.5·객혈 1·활동성 암 1.
- **해석**: 3단계 저(0–1)/중(2–6)/고(≥7) · 2단계 ≤4 PE 낮음(D-dimer 음성 시 배제)/>4 PE 높음(영상).
- **출처**: Wells PS et al., *Ann Intern Med* 2000 / *Thromb Haemost* 2000. 2단계=MDCalc.
- **구현**: `twin/risk/wells.py::wells_pe`. **V: ✅검증**.

### 4.4 Wells DVT (심부정맥혈전 사전확률)
- **계산식(각 +1, 대체진단 −2)**: 활동성 암·하지 마비/부동·최근(≤12주) 와상/대수술·심부정맥 압통·다리 전체 부종·종아리 >3cm·함요부종·측부정맥·과거 DVT · 대체진단 동등 이상(−2).
- **해석**: 3단계 저(≤0)/중(1–2)/고(≥3) · 2단계 <2 unlikely/≥2 likely(압박초음파).
- **출처**: Wells PS et al., *Lancet* 1997 / *NEJM* 2003.
- **구현**: `twin/risk/wells.py::wells_dvt`. **V: ✅검증**.

### 4.5 PESI (확진 PE 30일 사망 위험 — 원판)
- **계산식(가중 합)**: 나이(세=점) · 남성 +10 · 암 +30 · 심부전 +10 · 만성폐질환 +10 · HR≥110 +20 · SBP<100 +30 · RR≥30 +20 · 체온<36℃ +20 · 의식변화 +60 · SpO2<90% +20.
- **해석(등급·30일 사망률, MDCalc 유도+검증 코호트 범위)**: I ≤65(0.0–1.6%) · II 66–85(1.7–3.5%) · III 86–105(3.2–7.1%) · IV 106–125(4.0–11.4%) · V >125(10.0–24.5%). I–II 외래 고려, III–V 입원.
- **출처**: Aujesky D et al., *Am J Respir Crit Care Med* 2005;172:1041-6 · 등급 사망률 [MDCalc PESI](https://www.mdcalc.com/calc/1304/pulmonary-embolism-severity-index-pesi).
- **worked example**: 70세 남·암·심부전·만성폐·HR115·SBP95·RR32·35.5℃·의식변화·SpO2 88 → 300점 V(테스트 인코딩).
- **구현**: `twin/risk/pe_severity.py::pesi`. 결측 활력=0 처리+missingInputs 표면화(과소평가 경고). **V: ✅검증**.

### 4.6 sPESI (확진 PE 30일 사망 위험 — 단순화)
- **계산식(각 1점, max 6)**: 나이>80 · 암 병력 · 만성 심폐질환(심부전 또는 만성폐질환) · HR≥110 · SBP<100 · SpO2<90%.
- **해석**: 0 = 저위험(30일 사망 1.0%·유도 / 1.1%·RIETE 검증 — 외래 고려) · ≥1 = 고위험(10.9% / 8.9% — 입원·심폐기능 평가).
- **출처**: Jiménez D et al., *Arch Intern Med* 2010;170:1383-9.
- **구현**: `twin/risk/pe_severity.py::spesi`. **V: ✅검증**.

### 4.7 급성 PE 임상분류 Category A–E (2026 AHA/ACC)
- **기준(첫 미국 통합 PE 가이드라인의 신분류 — massive/submassive 폐기)**: **A** 무증상 우연발견 · **B** 증상+저중증(PESI I–II/sPESI 0) · **C** 고중증(PESI III–V/sPESI≥1/Hestia≥1; C1=트로포닌·RV 둘 다 평가·음성 / C2=1개 양성 / C3=둘 다 양성) · **D** 초기 심폐부전(D1=일과성 저혈압 / D2=+관류저하[젖산↑·AKI·핍뇨]) · **E** 심폐부전(E1=지속 저혈압·승압제 반응 / E2=불응성 쇼크·심정지) · 호흡 수식어 **R**(저산소/빈호흡/산소요구↑).
- **해석(처분)**: A 귀가 고려 · B 조기퇴원/외래 합리적 · C 입원·24–72h 관찰 · D 입원·혈역학 지원·카테터/기계적 치료 고려 가능 · E 고급 치료 권고(E2 VA-ECMO 고려).
- **출처**: [2026 AHA/ACC 급성 PE 가이드라인, *Circulation*](https://www.ahajournals.org/doi/10.1161/CIR.0000000000001415) · [Guideline-at-a-Glance, *JACC*](https://www.jacc.org/doi/10.1016/j.jacc.2025.12.023).
- **구현**: `twin/risk/pe_severity.py::pe_category` + `/patients/{id}/pe-severity`(sPESI/PESI 자동 산출 연계). **fail-safe**: 혈역학·트로포닌·RV·증상=임상 입력(자동 추정 금지) · 중증도 미상→category None · C 서브는 둘 다 평가 시에만 C1 · SBP<90 관측 시 D/E 감별 입력 요구 표면화. **V: ✅검증**(분류 로직 테스트·처치는 원문 우선).

---

## 5. 입원 조기경보 · 섬망

### 5.1 NEWS2 (국가 조기경보점수 2)
- **계산식**: 호흡수·SpO2(Scale1/2)·산소보충·SBP·맥박·체온·의식(ACVPU) 가중 합 → 임상악화 위험.
- **출처**: Royal College of Physicians, *NEWS2* 2017.
- **구현**: `twin/risk/news2.py::news2_score`. 의식은 HIS ACVPU(LOINC 80288-4) 소비(§9). **V: ✅검증**.

### 5.2 AWOL (섬망 위험·입원 시점)
- **계산식(각 1, max 4)**: 나이≥80 · 'WORLD' 거꾸로 철자 실패 · 장소 지남력 저하 · 중등도+ 질병중증도(간호 평가).
- **해석**: 점수별 섬망 발생률 — 0:2%·1:4%·2:14%·3:20%·4:64%. ≥3 고위험(예방 번들).
- **출처**: Douglas VC et al., *J Hosp Med* 2013(AWOL Tool).
- **구현**: `twin/risk/inpatient.py::awol_delirium`. **V: ✅검증**.

---

## 6. 간질환 (섬유화 선별 · 중증도 · 등급)

### 6.1 FIB-4 (간섬유화 지수)
- **계산식**: `FIB-4 = (나이 × AST[U/L]) / (혈소판[10⁹/L] × √ALT[U/L])`. **피팅 계수 없는 순수 산술**.
- **해석(NAFLD/MASLD·AGA)**: <1.3 저(진행성 섬유화 배제·NPV~90%)·1.3–2.67 미결정·>2.67 고. **≥65세 저위험 컷오프 2.0**(연령 위양성 보정).
- **출처**: Sterling RK et al., *Hepatology* 2006(원식·HCV/HIV) · NAFLD 컷오프 **AGA Clinical Care Pathway 2021** · 원 컷오프 1.45/3.25는 National HIV Curriculum.
- **worked example**: 60·AST50·ALT30·PLT150 → 3.65 고.
- **구현**: `twin/risk/liver.py::fib4`. **V: ✅검증**.

### 6.2 APRI (AST-혈소판 비 지수)
- **계산식**: `APRI = (AST / AST정상상한[40 IU/L]) / 혈소판[10⁹/L] × 100`. 순수 산술.
- **해석(Wai)**: <0.5 유의섬유화 배제·0.5–1.5 미결정·>1.5 유의섬유화(>2.0 간경변). FIB-4 병용 시 일치도로 신뢰↑.
- **출처**: Wai CT et al., *Hepatology* 2003 · AST ULN 40 · WHO 간염 지침.
- **worked example**: AST120·PLT100 → 3.0 고(간경변 시사).
- **구현**: `twin/risk/liver.py::apri`. **V: ✅검증**.

### 6.3a MELD 3.0 (말기 간질환·2021·현 UNOS 표준) — **primary**
- **임상 목적**: 말기 간질환 중증도·이식 배분 우선순위(현 UNOS 2023 표준). MELD-Na 대비 성별·알부민·상호작용 반영으로 정밀·성별 격차 보정.
- **계산식**: `round(1.33·여성 + 4.56·ln(bili) + 0.82·(137−Na) − 0.24·(137−Na)·ln(bili) + 9.09·ln(INR) + 11.14·ln(Cr) + 1.85·(3.5−알부민) − 1.83·(3.5−알부민)·ln(Cr) + 6)`. 경계: bili·INR·Cr ≥1.0 · **Cr 상한 3.0**(주2회+ 투석→3.0) · Na 125–137 · 알부민 1.5–3.5. 상한 40.
- **출처**: **Kim WR et al., *Gastroenterology* 2021(MELD 3.0)** · OPTN 2023 배분 표준. 계수=다출처(uw.edu Hepatitis C Online · 원 논문) 정합 전사.
- **worked example**: 여성·빌리루빈3.0·INR1.5·Cr1.2·Na130·알부민3.0 → **23**(남성 동일 → 21).
- **구현**: `twin/risk/liver.py::meld3`. 성별 불명 → None(fail-safe). **V: ✅검증**.

### 6.3 MELD-Na (말기 간질환 중증도·2016 OPTN) — 레거시(참고)
- **계산식**: `MELD = 0.957·ln(Cr) + 0.378·ln(빌리루빈) + 1.120·ln(INR) + 0.6431`, ×10 반올림. **경계**: Cr·빌리루빈·INR <1.0→1.0 · Cr 최대 4.0(주2회+ 투석→4.0) · Na 125–137 클램프. MELD>11이면 **Na 보정**: `MELD-Na = MELD + 1.32·(137−Na) − 0.033·MELD·(137−Na)`. 최종 상한 40.
- **해석**: 구간별 3개월 사망률 — ≤9:1.9%·10–19:6.0%·20–29:19.6%·30–39:52.6%·≥40:71.3%.
- **출처**: 계수=**Kamath PS et al., *Hepatology* 2001(MELD)** · Na보정=Kim WR et al., *NEJM* 2008 / **OPTN 2016** · 사망률=**Wiesner R et al., *Gastroenterology* 2003**.
- **worked example**: 빌리루빈3.0·INR1.5·Cr1.2·Na130 → base 17 → **MELD-Na 22**(사망률 19.6%).
- **구현**: `twin/risk/liver.py::meld_na`. ※MELD 3.0(2023·알부민/성별)은 미반영. **V: ✅검증**.

### 6.4 Child-Pugh (간경변 중증도 등급)
- **계산식(각 1–3점)**: 총빌리루빈 <2/2–3/>3 mg/dL · 알부민 >3.5/2.8–3.5/<2.8 g/dL · INR <1.7/1.7–2.3/>2.3 · 복수 none/slight/moderate · 간성뇌증 none/grade1–2/grade3–4. 합 5–15.
- **해석**: Class A(5–6)·B(7–9)·C(10–15). 1년 생존 ~100/80/45% · 복부수술 주술기 사망 10/30/70–80%.
- **출처**: Pugh RNH et al., *Br J Surg* 1973 · 임계 MDCalc · 생존 StatPearls(NBK542308).
- **worked example**: bili2.5(2)+alb3.0(2)+INR1.8(2)+복수slight(2)+뇌증none(1)=9 → Class B.
- **구현**: `twin/risk/liver.py::child_pugh`. ※**HIS 계산 Child-Pugh/MELD를 authoritative로 우선 소비**(§9)·트윈 파생 병기·불일치 경고. **V: ✅검증**.

---

## 7. 폐렴 중증도

### 7.1 CURB-65 (지역사회획득폐렴 CAP)
- **계산식(각 1, max 5)**: 착란 · 요소↑(BUN>19 mg/dL 또는 urea>7 mmol/L) · 호흡수≥30 · SBP<90 또는 DBP≤60 · 나이≥65.
- **해석(MDCalc 위험군)**: 0–1 저(30일 사망 ~1.5%·외래) · 2 중(~9.2%·입원/관찰) · ≥3 고(~22%·입원·4–5 ICU).
- **출처**: Lim WS et al., *Thorax* 2003 · 사망률/처분 MDCalc.
- **구현**: `twin/risk/pneumonia.py::curb65`. 착란=HIS GCS/ACVPU·문제목록 자동감지(§9). **V: ✅검증**.

---

## 8. 소화기 (상부위장관 출혈 · 급성 췌장염)

### 8.1 Glasgow-Blatchford Score (GBS·개입 필요/저위험 외래)
- **계산식(0–23)**: 요소(mmol/L) 6.5–7.9 +2 · 8.0–9.9 +3 · 10.0–24.9 +4 · ≥25 +6 / Hb(g/dL) 남 12.0–12.9 +1·10.0–11.9 +3·<10 +6, 여 10.0–11.9 +1·<10 +6 / SBP 100–109 +1·90–99 +2·<90 +3 / 맥박≥100 +1 · 흑색변 +1 · 실신 +2 · 간질환 +2 · 심부전 +2. BUN(mg/dL)→urea ×0.357 환산.
- **해석**: **0–1 저위험 = 외래 관리 가능**(Stanley BMJ 2017 다기관 국제 검증·NICE CG141) · ≥7 개입(내시경/수혈) 가능성 높음.
- **출처**: Blatchford O et al., *Lancet* 2000;356:1318-21 · 저위험 컷오프 Stanley AJ et al., *BMJ* 2017;356:i6432.
- **구현**: `twin/risk/gi_bleed.py::glasgow_blatchford`·`/gi-bleed-risk`. 검사(BUN·Hb[HbA1c/MCH 오염 배제])·활력(동의 게이트)·문제목록(간질환·심부전·흑색변·실신) 자동+오버라이드. 성별 미상=미산출(Hb 밴드 성별특이). 결측 임상항목=0 → 과소평가 가능 표면화. **V: ✅검증**(밴드 경계·최대점·엔드포인트 테스트).

### 8.2 BISAP (급성 췌장염 조기 사망위험)
- **계산식(각 1, max 5·입원 24h 내 값)**: **B**UN>25 mg/dL · **I** 의식변화(GCS<15) · **S**IRS≥2 · **A** 나이>60 · **P** 흉수(영상). SIRS(ACCP/SCCM): 체온<36/>38℃ · 맥박>90 · RR>20(또는 PaCO₂<32) · WBC<4/>12×10³/µL(또는 밴드형>10%).
- **해석(Wu 2008 검증 코호트)**: <2점 저위험(사망 <1%) · ≥3점 중증 위험 증가(5–20% — 집중 모니터·ICU 평가).
- **출처**: Wu BU et al., *Gut* 2008;57:1698-703(약 18,000례 유도·18,000례 검증·AUC 0.82).
- **구현**: `twin/risk/pancreatitis.py::bisap`·`/pancreatitis-risk`. BUN·WBC(요 에스터라제 오염 배제)·활력(SIRS 3항목·동의 게이트)·의식(HIS GCS/ACVPU §9) 자동 + 흉수/SIRS 임상 오버라이드. 결측=0 → 과소평가 표면화(missingInputs·sirsEvaluated). **V: ✅검증**(SIRS 경계·항목·엔드포인트 테스트).

---

## 9. HIS 소싱 데이터 (SMART FHIR·#9~12·PR445)

트윈은 임상 입력을 **직접 캡처하지 않고 HIS FHIR에서 소싱**(분리형 소비자·그림자 기록 방지, [clinical-input-sourcing-review](../01-plan/clinical-input-sourcing-review.md)). 정본 코드↔시스템(HIS 확정·E2E):

| system | code | 값 | 의미 | 트윈 소비 |
|---|---|---|---|---|
| `http://loinc.org` | 9269-2 | valueInteger | GCS 총점 | CURB-65 착란(GCS<15)·NEWS2 |
| `http://loinc.org` | 80288-4 | valueCodeableConcept | ACVPU(ALERT/CONFUSION/VOICE/PAIN/UNRESPONSIVE) | 착란(≠ALERT)·NEWS2 의식 |
| `urn:hospital-run:childpugh` | child-pugh-score/class | Integer/CC | Child-Pugh 점수·A/B/C | **authoritative 소비** |
| `urn:hospital-run:hepatic` | ascites·meld-score | CC/Integer | 복수·MELD | Child-Pugh 등급·MELD |
| `urn:hospital-run:device` | central-line | CC present | 중심정맥관(⚠HAI 감시 한정) | Caprini 2점 |
| `urn:hospital-run:procedure` | {code}+text | performedPeriod | 수술(종료시각→마취>45분 파생) | Caprini/Wells |

- **최신성**: 모든 Observation `effectiveDateTime` 포함 → 트윈은 **최신값 선택**(시계열 다중 노출 대응)·측정 시각 배지(신선도).
- **간성뇌증 등급**: HIS 미보유(Child-Pugh 점수 합산만) → Child-Pugh 권위 소비로 우회.
- **구현**: `twin/routers/patients.py`(`_his_childpugh`·`_his_consciousness`·`_his_recent_surgery`·`_his_central_line`)·`twin/clients/his.py::smart_fhir_search`(client_credentials system/*.read).

---

## 10. 거버넌스 · 추적성

- **모델 레지스트리**: `twin/risk/model_registry.py` — 모델별 검증 stages/level/note. `project().modelValidation` 웹 노출(§7 거버넌스).
- **검증 프로토콜**: [vnv-protocol](../05-regulatory/vnv-protocol.md) S1~S9 · 테스트 매핑(`tests/test_*.py`).
- **위험관리(FMEA)**: [fmea-worksheet](../05-regulatory/fmea-worksheet.md).
- **계수 게이트 원칙**: 검증 출처 없는 계수는 활성 금지(K-CVD·SCORE2-AP·PREVENT UACR가 이 게이트를 통과/보류한 이력).
- **오염 방지**: 검사 분석물질 추출은 근연 분석물질 오염 배제(혈청 Cr↔요Cr/ACR·HDL↔Non-HDL·총빌리루빈↔직접 등, `_serum_cr_obs`·`_name_matches`).

---
*본 명세는 트윈 산출 알고리즘의 출처 추적을 위한 살아있는 문서다. 신규 점수 추가·계수 갱신 시 본 문서 + model_registry + vnv-protocol 동반 갱신.*
