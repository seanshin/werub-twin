# SCORE2-Diabetes 검토 — 취득·검증 가능, 한국 재보정 게이트 (A8)

> 작성: 2026-06-21 · 상태: **취득·검증 완료(미구현·게이트)** · 근거: [확장 로드맵 A8](../expansion-roadmap-2026-06.md)·[reference-survey](../reference-survey-2026-06-21.md).
> 한 줄: SCORE2-Diabetes(ESC 2023)는 UKPDS(2001)를 현대화하는 당뇨 특이 CVD 모델. **완전 machine-readable 취득·worked example 검증 가능**(SCORE2-AP와 대조). 단 **region이 유럽 4개뿐(한국 없음)** → 한국 코호트 적용 부적절(인구 적합성 원칙) → 한국 재보정 게이트.

## 1. 취득 성공 (SCORE2-AP와 결정적 차이)
- 원논문 SCORE2-Diabetes(Eur Heart J 2023;44:2544, **PMC10361012**) supplement를 **Europe PMC `supplementaryFiles` API로 취득** → `appendix_2.xlsx`(공식 계산기).
- **양성별 계수 완비**(values 시트): Diabetes·Age·당뇨진단연령·흡연·SBP·TC·HDL·HbA1c·Ln eGFR 의 B(men/women) + 연령 교호항(B fac×age) + eGFR² 항. (SCORE2-AP는 남성 worked example만 있어 게이트였으나, SCORE2-Diabetes는 xlsx에 양성별 전부.)
- **worked example 확보**: Moderate region·남·age53·당뇨진단30·흡연·SBP110·TC4.5·HDL1.4·HbA1c55(mmol/mol)·eGFR95 → **10년 CVD 13.12%**(moderate). region별(low 9.96·high 15.39·very-high 24.15) 보정 확인.
- → 구현 시 worked example로 분석적 검증 가능(PREVENT/K-CVD 패턴).

## 2. 결정적 게이트 — 한국 region 부재 (구현 보류 사유)
- SCORE2-Diabetes region = **유럽 4개(Low/Moderate/High/Very high)만**. 국가표: Low=벨기에·UK 등, Very-high=일부. **한국 없음**.
- PCE(인종 White/Other라 *적용은 되나 미보정*)와 달리, SCORE2-Diabetes는 **한국 환자에 입력할 유효 region 자체가 없음**. 임의 region 선택 = 날조에 준하는 부적합(중국 재보정 논문[2025]이 존재하는 이유 = 직접 적용 불가).
- 프로젝트 인구 적합성 원칙(PCE 한국인 caution·K-CVD 우선)상, 유럽 보정 당뇨 모델을 한국 코호트에 추가하면 "잘못된 답"을 패널에 올리는 것 → **보류**.

## 3. 결론·권고
- **현 배포(한국 병원)**: 미구현. 당뇨 차원은 UKPDS(병기) + K-CVD/PREVENT(당뇨 포함)로 충족. SCORE2-Diabetes 추가는 region 부재로 부적합.
- **결선 조건(택1)**: ① SCORE2-Diabetes **한국 재보정** 계수 공개(현재 미공개·중국판만 존재) ② 배포가 유럽 환자 포함 시. 둘 중 하나 충족 시 — xlsx(PMC10361012 appendix_2) 재취득 → 양성별 계수·region 보정 전사 → worked example(13.12%) 교차검증 → 결선(엔진 스캐폴드는 SCORE2-AP `clinical_score2ap.py` 구조 재사용 가능).
- **재사용 자산**: Europe PMC `supplementaryFiles` API 취득법(SCORE2-AP·SCORE2-Diabetes 모두 성공) — 향후 SCORE2 계열 취득 표준 경로.

## 출처
SCORE2-Diabetes [Eur Heart J 2023;44:2544 · PMC10361012 appendix_2.xlsx] · 중국 재보정 [2025] · [reference-survey](../reference-survey-2026-06-21.md).
