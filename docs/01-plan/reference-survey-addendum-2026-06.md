# 레퍼런스 서베이 애드덤 (2026-06-18) — 현 프런티어 신규 모듈·OSS·논문

> 기존 3종([oss-survey](reference-oss-survey-2026-06.md)·[medical-twin-survey](reference-medical-twin-survey-2026.md)·[projects](reference-projects.md), 6/8~10) **보완**. 중복 제외, 그 이후 진행한 *위험 현지화·예후검증·아바타* 프런티어에 직접 연결되는 신규/미조사 항목만. 웹 리서치 근거.

## 0. TL;DR
| 후보 | 영역 | 판정 | 연결 |
|---|---|---|:--|
| **AHA PREVENT (2023)** | CV 위험모델(인종무관·10/30년·ASCVD+심부전) | ⭐**1순위 채택검토** | PCE 대체·K-CVD 병기·기보유 입력 |
| **SCORE2-Diabetes (2023)** | T2DM 특이 10년 CV(유럽) | ⭐채택검토 | UKPDS56(2001) 현대화·당뇨 코호트 |
| **MonoAlg3D (2025 업데이트)** | 심장 EP GPU 솔버(Purkinje·인버스) | 참고(게이트) | 아바타 R3·Phase4 GPU |
| **pmcalibration·BRcal·calibmsm** | 보정/재보정 R 패키지 | 참고(메서드) | 예후검증 P2 재보정 |

---

## 1. CV 위험모델 — PCE 너머(직접 적용 가능) ⭐
현 트윈은 PCE(2013)+K-CVD(현지화 진행)+UKPDS56(2001). 그 사이 **현대 모델 2종**이 PCE/UKPDS를 실질 대체:

### ⭐ AHA PREVENT (2023) — 1순위 검토
- **내용**: AHA 성별식, **인종 무관**, **30~79세**, **10년·30년**, ASCVD + **심부전** + 총 CVD 동시 예측(첫 주류 도구). 기저모델=eGFR(CKD-EPI 2021)+BMI+표준 위험인자, **선택 add-on**=HbA1c·UACR·사회박탈지수(우편번호). Circulation 2023;148(24):1982-2004. [PMID 37947085]
- **PCE 대비**: PCE의 **~2배 과대예측 교정**. 심장-신장-대사(CKM) 통합.
- **구현성**: **공개 계수 + AHA PREVENT R/STATA 라이브러리** → PCE처럼 구현 가능. 기저 입력은 **트윈이 전부 보유**(eGFR·연령·성·콜레스테롤·SBP·흡연·당뇨, BMI 산출 가능); add-on(HbA1c·마이크로알부민)도 보유.
- **판정**: PCE를 **PREVENT로 교체/병기**가 강력. 검증 가능한 공개 계수(K-CVD 자동추출 난점과 대조) + 심부전 차원 추가 + 신장-대사 통합. **한국 운영은 K-CVD 우선·PREVENT를 현대 국제 베이스라인**으로 PCE 대체. ⚠️ 여전히 미국 유도 → 한국 보정은 K-CVD가 담당.

### ⭐ SCORE2-Diabetes (2023) — 채택 검토(당뇨 코호트)
- **내용**: SCORE2 확장, **T2DM 특이** 10년 CV. 입력=표준 + **당뇨 진단연령·HbA1c·eGFR**. 229,460명 개발·217,036명 외부검증, C-index 개선. 유럽 위험지역 **재보정**. ESC 2023 가이드 권고. [Eur Heart J 2023;44(28):2544]
- **연결**: 트윈 코호트 **전원 T2DM** → UKPDS56(2001)보다 현대적·적합. eGFR·HbA1c 기보유.
- **판정**: UKPDS56 보완/대체 후보. 유럽 재보정이라 한국 적용은 보정 유의(K-CVD/PREVENT와 삼각 비교).

> **종합 전략 제안**: 위험엔진을 **다모델 패널**로 — K-CVD(한국 현지)·PREVENT(현대 국제·+심부전)·SCORE2-D(당뇨)·PCE(레거시 비교) 병기 + 모델별 인구 적합성 표기. 예후 메트릭(`prognostic.py`)으로 운영 코호트서 모델 간 보정/판별 비교 → 근거기반 우선모델 선택.

## 2. 심장 EP 디지털트윈 OSS — 2025 업데이트(아바타 R3·Phase4 게이트)
기존 서베이의 openCARP/MonoAlg3D 항목 **갱신**:
- **MonoAlg3D (2025)**: 심장 EP 디지털트윈용 **GPU 스케일러블 솔버** — monodomain+**Purkinje 망**, 전도계 캘리브, **CPU 대비 10.9× 가속**, 128노드서 512 시뮬, 양심실 단일박동 <24분. 임상데이터 개인화 파이프라인 통합. [Sci Rep s41598-025-33709-w, 2025] → **R3 심장 EP(현 AI 인터페이스 협의 중)·Phase4 GPU 도착 시 1순위 EP 엔진**.
- **딥러닝 인버스 개인화**(biorxiv 2025): 세포특이 파라미터를 임상데이터서 빠르게 추정(역문제) — AI 서버 개인화 패턴 참고.
- **연결**: 전부 GPU 게이트(예산). 현 R3는 openCARP(CPU/MPI) 협의 중이라 즉시성은 openCARP, 성능 확장 시 MonoAlg3D.

## 3. 모델 보정·검증 도구 — 예후검증 P2 보강
- **메서드(직접 적용)**: 사후 보정=Platt scaling·isotonic regression·**로지스틱 재보정(절편+기울기)**. 본 트윈 `prognostic.py`의 재보정(plan §4 트랙 B)에 표준 메서드로 반영.
- **OSS 현황**: 성숙한 건 **R 패키지**(`pmcalibration` 보정곡선·`BRcal` boldness-recalibration 2024·`calibmsm` 다상태 2025). **Python 전용 성숙 패키지 부재** → 트윈이 `prognostic.py` 자체 구현한 결정이 타당(재확인). R 패키지는 메서드 참조·교차검증용.
- **연결**: P2 재보정 단계서 메서드 차용(자체 Python 구현, R로 교차검증 옵션).

## 4. 권고 (우선순위)
1. **PREVENT 구현 검토**(무의존·검증가능): 공개 계수+R 라이브러리로 PCE 대체/병기. 심부전 차원 + 신장-대사 통합 + 검증 용이(K-CVD 자동추출 난점 회피). → 위험 현지화 트랙의 **국제 베이스라인** 격상.
2. **다모델 패널 + 예후 비교**: K-CVD·PREVENT·SCORE2-D 병기, `prognostic.py`로 운영 코호트 보정/판별 비교(데이터 확보 시).
3. **R3/Phase4**: MonoAlg3D를 EP 엔진 후보로 등재(GPU 게이트).

## 출처
PREVENT: Circulation 2023;148:1982 (PMID 37947085)·AHA PREVENT R/STATA 라이브러리·JACC 2025 검증 · SCORE2-Diabetes: Eur Heart J 2023;44:2544 · MonoAlg3D: Sci Rep 2025 (s41598-025-33709-w)·biorxiv 2025 · 보정 OSS: pmcalibration·BRcal(2024)·calibmsm(2025).
