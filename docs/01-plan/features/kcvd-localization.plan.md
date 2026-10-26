# K-CVD 현지화 — 한국인 ASCVD 위험엔진 구현 계획서

> 작성: 2026-06-18 · **상태: P1 완료·라이브(2026-06-21) — 계수 전사·검증·결선 완료** · 선행: [트랙 A 조사](../../03-analysis/external-cohort-feasibility.analysis.md)·[예후검증 plan v2](prognostic-validation.plan.md)
>
> **★게이트 해제(2026-06-21)**: 2일간 게이트였던 ln(TC)/ln(HDL) "중심화 누락"은 사실 **중심화 부재**가 정답이었음. 저널(e-epih.org) Supplementary 3 .docx를 NCBI 안티봇 우회(저널 직접 호스팅)로 취득 → worked example(남 2.51%·여 1.48%) 확보 → 엔진 구조보강(ln 변환·SBP×HTN약/여성 TC×지질약 상호작용·요단백 딥스틱 서수)+계수 전사+`_COEF_VERIFIED=True`. 참조벡터 정확 재현(PREVENT와 동일 패턴). 313 passed.
> 한 줄: 트윈의 ASCVD 위험엔진(현 ACC/AHA PCE)이 한국인에서 체계적 오보정(문헌 확정)되므로, 검증된 한국 모델 **K-CVD(2023)**를 동일 패턴으로 구현해 인구 적합 위험 산출을 제공.

## 1. 배경·근거
- 트윈은 `risk/clinical_pce.py`에 ACC/AHA PCE(White/Other 계수)를 구현·검증([clinical-validation](../../03-analysis/risk-engine-clinical-validation.analysis.md)).
- **그러나 PCE는 한국인 부적합**(출판 확정): 한국심장연구(KHS)서 남성 56~74% 과대, KoGES-Ansan서 여성 과소예측(예측 3.58% vs 관측 7.05%). 판별(C≈0.73)은 양호하나 **보정 실패**. [PMID 26255683 · PMC7332332]
- 검증된 대안 **K-CVD(2023)**: NHIS-NSC 325,934명 유도, **공개 계수(β·S₀(10)) 성별 모델**, 시간의존 AUC 0.846·보정 우수(χ² p=0.317)·Brier 0.013. [PMC10593588]

## 2. 목표·범위
- **목표**: K-CVD 10년 ASCVD 위험(성별)을 PCE와 **병기** 제공 + 한국인 적합성 우선 표기. 진단 아님(보조).
- **범위(IN)**: `risk/clinical_kcvd.py` 엔진·`project()` wiring·요단백 매핑·검증 테스트·웹 표기·disclaimer.
- **범위(OUT)**: PCE 제거(병기 유지 — 비교·이행기)·코호트 자체검증(예후 plan 트랙 B)·소아.

## 3. 입력 확인 (라이브 프로빙 완료, 2026-06-18)
K-CVD 예측변수 vs HIS 가용성:
| K-CVD 변수 | HIS Observation | 상태 |
|---|---|---|
| 연령·성 | Patient | ✅ |
| 흡연·당뇨 | 구조화 위험/조건 | ✅(트윈 도출 로직 보유) |
| SBP | vitals | ✅ |
| 총콜레스테롤 | `Total Cholesterol` | ✅ |
| HDL | `HDL` | ✅ |
| **중성지방(남)** | `TG` | ✅ (260 mg/dL 실측) |
| **요단백** | `Microalbumin (urine)` | 🟡 정량(85 mg/L) → **딥스틱 범주 매핑 필요**(§5) |
| 치료상태(BP/지질) | meds·treated_bp | ✅ |
→ **입력 무의존 충족**(요단백 매핑만 설계 사항).

## 4. 설계
### 4.1 엔진(`risk/clinical_kcvd.py`) — PCE 패턴 재사용
```
def kcvd_ascvd_10yr(*, age, sex, total_chol, hdl, sbp, triglycerides=None,
                    urine_protein=None, smoker, diabetes, treated_bp, treated_lipid) -> float|None:
    # 성별 계수(원논문 Table 2 β) · S0(10) · 평균중심화 · risk=1-S0^exp(Σβ(x-x̄))
    # 남성=TG 포함, 여성=TG 제외(원논문 정의 준수). 유효연령 범위 클램프 금지(외삽 거부).
```
- **계수는 원논문 Table 2에서 정확 전사**(본 계획은 구조 — 계수 날조 금지·취득 후 채움).
- 출력: 10년 ASCVD 위험%(성별식), 범주 매핑은 한국 가이드라인 임계 확인.

### 4.2 통합(`risk/clinical.py::project()`)
- PCE와 **병기**: `ascvd10yrPct`(PCE 유지) + `kcvdAscvd10yrPct`(신규) + `preferredModel:"K-CVD"`(한국 운영 기본).
- disclaimer 갱신: "한국인은 K-CVD 우선; PCE는 과대/과소예측 보고".

### 4.3 즉시 정직성(계수 전이라 가능)
- **현 PCE 출력에 인구 적합성 caution**(무의존·즉시): `applicability.py`/`project()` note에 "ACC/AHA PCE는 한국인에서 남성 과대·여성 과소예측 보고(문헌). 한국 모델 권장." → 계수 없이 라이브 정직성↑.

## 5. 요단백 매핑 설계 (정량 마이크로알부민 → 딥스틱 범주)
K-CVD 요단백은 NHIS 건강검진 **딥스틱(음성/±/1+~)**. HIS는 정량 마이크로알부민. 매핑 규약:
- ACR/마이크로알부민 임계로 범주화(예: <30 mg/L=음성, 30–300=±/1+, >300=2+↑ — *원논문 범주 정의에 정렬 필요*).
- 매핑 불확실성은 출력에 표기(근사). 딥스틱 UA Protein이 HIS에 추가되면 직접 사용.

## 6. 검증
- **참조 벡터**: 원논문 Table 2 예시/외부 계산기 대조(계수 취득 후).
- **불변식**(재사용 `test_risk_validation` 패턴): 단조성(위험인자↑→위험↑·HDL 보호)·경계·성별식 분리·요단백 매핑 경계.
- **코호트 타당성**: 실 7명 라이브 — PCE vs K-CVD 비교, 한국 적합성 차이 관찰.
- **예후 검증 연계**: K-CVD는 NHIS-NSC 유도 → 예후 plan 트랙 B(NHIS) 자체검증이 자연 정합.

## 7. 단계·게이트
- **P0(무의존·즉시)**: ✅ PCE 인구적합성 disclaimer(§4.3) + `clinical_kcvd.py` 스캐폴드(계수 placeholder·테스트 골격).
- **P1(계수 게이트)**: ✅ **완료(2026-06-21)** — 계수 전사·구조보강·참조검증·병기 라이브·preferred=K-CVD.
- **P2(데이터 게이트)**: 🟡 코호트(NHIS) 자체 보정/판별 검증(예후 plan, 결과 데이터 게이트).

## 8. 위험·완화
| 위험 | 완화 |
|---|---|
| 계수 오전사(환자안전) | 원논문 직접 대조·참조벡터 검증·2인 확인 |
| 요단백 매핑 부정확 | 범주 근사 표기·딥스틱 가용 시 전환 |
| 모델 혼란(PCE vs K-CVD) | preferredModel 명시·disclaimer·둘 다 노출 |
| 계수 라이선스/저작권 | 공개 출판 계수(인용)·구현은 식 사용(사실은 저작권 비대상) — 확인 |

## 9. 거버넌스
비식별·미저장·온디맨드·감사 유지(기존 위험 라우터 패턴). 임상출력 disclaimer. IEC 62304 추적성([traceability](../../03-analysis/iec62304-traceability.analysis.md)) S1에 K-CVD 항목 추가.

## 10. 다음 액션
1. ✅ **P0 완료**(2026-06-18, 무의존): PCE 인구적합성 caution(`project()` `ascvdCaution`·disclaimer 갱신) + `clinical_kcvd.py` 스캐폴드(계수 placeholder·fail-safe None·Cox 수식·요단백 매핑) + `project()` 병기 wiring(`kcvdAscvd10yrPct`·`kcvdAvailable`·`preferredAscvdModel`) + 웹 환자페이지 K-CVD/caution 노출. 테스트 `test_kcvd.py` 9건(fail-safe·caution·매핑·더미계수 Cox 단조성·결선). 266 passed·next build OK.
2. ✅ **계수 취득·전사**(2026-06-21, 게이트 해제): PMC10593588 Table 2 β·S₀(10) + Supplementary 3 worked example를 저널(e-epih.org) 직접 취득(NCBI 안티봇 우회) → `_KCVD_COEF` 전사. **핵심: ln(TC)/ln(HDL) 미중심화 확정**(worked example가 `Ln(180)` 직접 사용). 요단백=딥스틱 서수(음성1~4+6, 중심3). `coefficients_available()`→True.
3. ✅ **P1 라이브**(2026-06-21): 엔진 구조보강(`_features` ln·상호작용·성별집합) + 참조벡터 인코딩(test_kcvd 남2.51%·여1.48%) + `project()` 결선(TG·요단백 배선, preferred=K-CVD) + 웹 자동 표시(기존 P0 UI). 313 passed·ruff 클린.
4. P2(잔여): NHIS 코호트 자체 보정/판별 검증(예후 plan, 결과 데이터 게이트). 요단백 microalbumin→딥스틱 매핑은 근사(딥스틱 직접 가용 시 전환).

## 부록 A — 후보 계수 (⚠️ 자동추출·미검증·미반영, 사람 검증 필수)
> 2026-06-18 PMC10593588 본문 자동추출(소형 모델). **`_KCVD_COEF`에 미반영**(`_COEF_VERIFIED=False`로 2차 차단). 의료 계수라 자동추출만으로 임상 활성화 금지 — 아래 검증 통과 후에만 전사+검증플래그 전환.

| 변수 | 남성 β | 여성 β | 중심화 |
|---|---|---|---|
| Age | 0.07605 | 0.09741 | 40세 |
| Current smoker | 0.63699 | 0.89538 | — |
| Diabetes | 0.21904 | 0.29067 | — |
| SBP | 0.01540 | 0.01353 | 120 |
| HTN on med | 0.25527 | 0.36764 | — |
| SBP × HTN med | −0.00921 | −0.00634 | — |
| **ln(Total chol)** | 0.82618 | 0.27455 | **❓ 누락** |
| **ln(HDL)** | −0.42561 | −0.21176 | **❓ 누락** |
| Triglyceride | 0.00034 | (제외) | 150 |
| Hyperlipidemia on med | (없음) | −5.03538 | — |
| ln(TC) × lipid med | (없음) | 0.90851 | — |
| Urine protein | 0.20974 | 0.28333 | ≥1 |
| **S₀(10)** | 0.9995927 | 0.9986538 | — |

**사람 검증 체크리스트(원문 PDF 대조)**:
1. ☐ 모든 β·S₀ 값 자릿수 정확(자동추출 오독 가능).
2. ☐ **ln(TC)·ln(HDL) 중심화 값**(누락 — Cox 계산 필수). 단위(mg/dL vs mmol/L) 확인.
3. ☐ 상호작용항 정확 형태(SBP×HTNmed·ln TC×지질약 = 곱? 중심화 후?).
4. ☐ 요단백 "≥1" 범주 정의 ↔ 마이크로알부민 매핑(§5) 정렬.
5. ☐ 단위(SBP mmHg·chol mg/dL·TG mg/dL) 일치.
6. ☐ 원논문 worked example 있으면 참조벡터로 엔진 출력 대조(전사 오류 탐지).
→ 통과 시: `_KCVD_COEF` 전사 + **엔진 구조 보강**(ln 변환·상호작용항 — 현 스캐폴드는 단순 `Σβ(x−x̄)`라 ln/상호작용 미지원) + `_COEF_VERIFIED=True`.

**구조 보강 필요(추출로 드러남)**: 실 K-CVD는 ln(TC)·ln(HDL) 로그변환 + 치료 상호작용(SBP×HTN약, 여성 TC×지질약) 사용 → `kcvd_ascvd_10yr` 피처빌더에 파생피처(ln_tc·ln_hdl·sbp_htnmed·tc_lipidmed) 추가 필요. 계수 검증과 동반 진행.

## 부록 B — readable 소스 재시도 결과 (2026-06-18, PREVENT 방식 적용)
PREVENT를 라이브화한 방식(machine-readable 오픈소스→프로그램 추출→worked example 교차검증)을 K-CVD에 적용 시도. **결론: K-CVD는 PREVENT와 달리 접근 가능한 검증 소스 부재 → 게이트 유지(우선순위 낮음, PREVENT가 PCE 대체 충족).**
- ✅ **교차확인**: S₀(10) 남 0.9995927·여 0.9986538(2소스 일치), 콜레스테롤 **Ln 변환** 확정, 중심화 age 40·SBP 120·TG 150 확정.
- ❌ **막힌 것**: ① ln(TC)·ln(HDL) **중심화 값 여전히 미상**(Cox 계산 필수) ② **machine-readable 소스 없음** — GitHub 코드/계수 저장소 부재(PREVENT의 PooledCohort xlsx 같은 게 없음), 논문 Supplementary 3(.docx, worked example+공식)은 **NCBI JS 안티봇 인터스티셜**로 자동 다운로드 차단, 저널(e-epih.org) 타임아웃, Shiny 앱(`kcvd.shinyapps.io`) 소스 비공개. ③ **참조 vignette 부재** — Table 4 "50세 남성 optimal→0.66%"는 입력 정의 불명확해 검증 부적합.
- **검증 자원(사람용)**: Supplementary 3 .docx(브라우저 수동 다운로드 시 worked example+ln중심화 확보 가능)·Shiny 계산기(임의 입력→참조값 생성). 사람이 이 중 하나로 ① ln중심화 확보 ② 참조 vignette 1건 생성하면 → 엔진 구조보강+전사+교차검증으로 PREVENT처럼 활성화 가능.
- **차이 요약**: PREVENT=오픈 xlsx+vignette→자동 검증·활성. K-CVD=폐쇄 소스+안티봇→자동 불가, 사람 1스텝(docx 수동 다운 or Shiny 1회) 필요.

## 출처
PMID 26255683(PCE vs KRPM) · PMC7332332(KoGES-Ansan 검증) · PMC10593588(K-CVD 2023, 부록 A 계수 출처) · 트랙 A 분석.
