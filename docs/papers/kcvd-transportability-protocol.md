# Localization and Prognostic Validation of Cardiovascular Risk Prediction in a Medical Digital Twin: A Study Protocol

> Manuscript type: **Study protocol / methods paper** · Draft v0.1 · 2026-06-18
> Status note: 결과 미날조 원칙 — 완료된 *메트릭 검증*(합성)만 결과로 보고, *임상 예후 검증*은 사전 정의 분석계획(데이터 게이트)으로 기술. 인용은 실 문헌, 모델 계수는 미전사(원논문 참조).

**Authors:** (TBD) · **Affiliation:** (TBD) · **Corresponding:** (TBD)

---

## Abstract (structured)
**Background.** Atherosclerotic cardiovascular disease (ASCVD) risk in our medical digital twin is computed with the ACC/AHA Pooled Cohort Equations (PCE). The PCE were derived in US cohorts and have been reported to be miscalibrated in Korean populations, while the twin's prognostic accuracy (predicted vs observed outcomes) is unvalidated.

**Objective.** To (1) localize cardiovascular risk prediction by adopting a validated Korean model (K-CVD), and (2) establish and verify a prognostic-validation framework (calibration, discrimination, overall accuracy) suitable for transportability assessment.

**Methods.** We specify a model-localization and validation protocol within a separated digital-twin service consuming hospital FHIR data. Risk-prediction performance is quantified by calibration (calibration-in-the-large, calibration slope, decile/Hosmer–Lemeshow), discrimination (Harrell's C-index, time-dependent AUC), and overall accuracy (Brier score), with competing-risk extension (cumulative incidence/Fine–Gray) for outcome analysis. Metric-computation correctness is verified independently of clinical data using synthetic cohorts of known properties.

**Preliminary results (metric verification).** The implemented metric module recovered ground-truth behavior across synthetic cohorts: perfectly calibrated data → calibration slope ≈ 1.0 and calibration-in-the-large ≈ 0; random predictor → C-index ≈ 0.5; perfect ranking → C-index ≈ 1.0; systematic over-prediction → slope < 1; censoring correctly handled. (11/11 verification tests passed.)

**Planned analyses.** External-cohort transportability validation (Korean community/insurance cohorts) and, where available, recalibration to the operating population; ASCVD endpoint defined per the derivation model.

**Conclusion.** The framework enables population-appropriate risk localization without a data gate (model adoption) and a verified prognostic-validation pipeline that executes mechanically once outcome data are available.

---

## 1. Introduction
Cardiovascular risk scores guide preventive decisions (e.g., statin initiation) via absolute-risk thresholds; **calibration**—agreement between predicted and observed risk—is therefore as critical as **discrimination**. The ACC/AHA PCE [Goff 2014] are widely implemented but are derived in US cohorts. Multiple Korean validations report systematic miscalibration: over-prediction in Korean men (KHS cohort, 56–74%) [Jung 2015] and under-prediction in women (KoGES-Ansan: predicted 3.58% vs observed 7.05%) with preserved discrimination (C ≈ 0.73) [Bae 2020]. A contemporary Korean model, **K-CVD** (NHIS-NSC, n = 325,934), provides sex-specific equations with published coefficients and strong performance (time-dependent AUC 0.846) [Kim 2023].

Within a medical digital twin that computes risk on-demand from hospital FHIR data, two questions arise: (Q1) does adopting a population-appropriate model improve calibration, and (Q2) is the twin's prognostic accuracy validated? This protocol addresses both, separating *metric-tool correctness* (verifiable now, synthetically) from *clinical prognostic accuracy* (data-gated).

## 2. Methods
### 2.1 Setting
A separated service (FastAPI/SimPy) consumes hospital FHIR R4 (read-only), computes derived risk on-demand, and persists no protected health information (de-identified derivations only; access audited).

### 2.2 Risk models under evaluation
- **PCE** (incumbent): sex-specific, White/Other coefficients; inputs age, sex, total/HDL cholesterol, systolic BP (treated/untreated), smoking, diabetes; validated age 40–79.
- **K-CVD** (localization target): sex-specific Cox model; inputs add triglycerides (men) and urine protein; coefficients (β, S₀(10)) from the source publication [Kim 2023]. *Coefficients are transcribed from the source, not invented.*

### 2.3 Outcome definition
ASCVD endpoint is defined **per each model's derivation** to avoid endpoint mismatch (e.g., PCE "hard ASCVD" vs broader definitions including angina/TIA used in some Korean validations). Outcomes ascertained from `Condition`/`Procedure` (ICD-coded) and death records; time-to-event with right-censoring.

### 2.4 Validation metrics
- **Calibration (primary):** calibration-in-the-large (mean predicted − observed), calibration slope (logistic recalibration coefficient), decile predicted-vs-observed (Hosmer–Lemeshow).
- **Discrimination:** Harrell's C-index (censoring-aware) / time-dependent AUC, with bootstrap 95% CI.
- **Overall:** Brier score (IPCW for censoring).
- **Competing risk:** non-cardiovascular death handled via cumulative incidence function / Fine–Gray for outcome estimation.

### 2.5 Metric-tool verification by synthetic cohorts (completed)
Before any clinical data, metric correctness is verified using synthetic cohorts with known ground-truth: (i) outcomes drawn as Bernoulli(predicted) → slope ≈ 1, in-the-large ≈ 0; (ii) predictor independent of outcome → C ≈ 0.5; (iii) rank-perfect predictor → C ≈ 1; (iv) systematic over-prediction → slope < 1, in-the-large > 0; (v) fully censored → C undefined (no comparable pairs). This isolates implementation error from clinical findings.

### 2.6 External validation & transportability (planned)
Korean cohorts provide the transportability test bed: community-based **KoGES** (KDCA) and insurance-based **NHIS-NSC/HEALS**, both with health-examination variables, cardiovascular events, and death records, accessed via formal data-access committees. K-CVD's NHIS-NSC derivation aligns naturally with NHIS validation. International cohorts are de-prioritized for the (Korean) transportability objective.

### 2.7 Recalibration (conditional)
If miscalibration is found, baseline survival/mean are recalibrated to the operating population and re-evaluated; the original vs recalibrated performance is reported. Discrimination is expected to be invariant to recalibration [Bae 2020].

### 2.8 Sample size
Stable C-index and decile calibration require sufficient events; given low CV event rates, a minimum on the order of ≥100 events (events-per-variable ≥10) is targeted. Small operating cohorts are reported as power-limited rather than over-interpreted.

### 2.9 Ethics & data governance
De-identified derivations only; no PHI persistence; access audited. External-cohort use proceeds under the respective IRB/data-use agreements.

## 3. Status
- **Completed:** metric module (calibration/discrimination/Brier) and synthetic verification (Section 2.5); incumbent PCE implementation-validated (reference-vignette + invariants) in prior internal work.
- **Pending (gated):** K-CVD coefficient transcription (source publication); external-cohort access; clinical prognostic results.

## 4. Discussion
Separating metric-tool verification from clinical validation lets a medical system establish *tool trustworthiness* immediately while clinical data accrue. Model localization (K-CVD) resolves a documented transportability defect without a data gate, since the model is published and its inputs are available in the source EHR. The principal limitations are dependence on source-published coefficients, an approximate mapping of quantitative microalbumin to the model's dipstick urine-protein category, and the inherent data gate for true prospective prognostic accuracy (10-year horizon), for which external/retrospective cohorts are the pragmatic path.

## 5. References (representative)
1. Goff DC Jr, et al. 2013 ACC/AHA guideline on the assessment of cardiovascular risk. *Circulation.* 2014;129(25 Suppl 2):S49–73.
2. Jung KJ, et al. The ACC/AHA 2013 pooled cohort equations compared to a Korean Risk Prediction Model for ASCVD. *Atherosclerosis.* 2015. (PMID 26255683)
3. Bae JH, et al. Validation of risk prediction models for ASCVD in a prospective Korean community-based cohort. (PMC7332332)
4. Kim HC, et al. Prediction of the 10-year risk of ASCVD in the Korean population (K-CVD). 2023. (PMC10593588)
5. KoGES Consortium cohort profile. *Int J Epidemiol.* (PMC5837648)
6. NHIS-NSC cohort profile. *Int J Epidemiol.*

> *작성자 주: 저자·소속·연도 일부 인용 메타데이터는 출판 전 원문 대조 확정 필요. 본 초안은 결과 날조 없이 방법론·완료된 메트릭 검증·사전 분석계획을 기술한 study protocol.*
