# 확장 로드맵 — 기획 가능 요소 (2026-06-21)

> 목적: 현 트윈 자산(v1.16.x) 위에서 **확장 가능한 기획요소**를 게이트·재사용·가치 기준으로 카탈로그화. 기술 기반: [00-TECH-FOUNDATIONS](../00-TECH-FOUNDATIONS.md) · 외부 게이트: [HANDOFF](../HANDOFF.md) · 신규 후보: [reference-survey-2026-06-21](reference-survey-2026-06-21.md).
> 원칙: 임상 모델은 공개 검증 계수+worked example, 인터페이스 락(AI 무변경), 비식별·미저장·감사 불변.

## A. 무의존 — 지금 착수 가능 (기존 자산 재사용)
| # | 기획요소 | 재사용 자산 | 가치 |
|---|---|---|---|
| A1 | NEWS2 운영 알림 — ✅ **ICU NEWS2 기결선**(`icu_news2` 알림, ops `news2_high`→dispatch). 일반병동 NEWS2-high 알림은 ops 활력 게이트 | `news2.py`·`alert_dispatch.py`·`alerts.py` | 조기경보→실행 폐루프 |
| A2 | 위험 악화 궤적 — ✅ **기결선**(`patient_risk_deteriorating` compute_alerts→dispatch). NEWS2 시계열 추세는 후속 | `trajectory.py`·trend | 악화 조기 포착 |
| A3 | 집단(코호트) 트윈 — ✅ **완료**(2026-06-21): `GET /kpi/cohort` 병동 계층 위험분포·평균·악화·부담 집계(비PHI)·대시보드 패널 | ops-summary·trajectory·bedRef→ward | 자원배분·운영 인사이트 |
| A4 | 치료 What-if 확장 — ✅ **완료**(2026-06-21): 금연·강압(130)·혈당(7.0)·스타틴(-25%) 시나리오 프리셋 + 전 위험모델 델타·`/risk-projection` treatments·웹 패널 | `clinical.whatif`·`treatment_scenarios` | 중재 의사결정 보조 |
| A5 | 예후 백테스트 하니스 — ✅ **완료**(2026-06-21): `backtest()` 판정(verdict)·검정력 + 관리자 `POST /kpi/prognostic-backtest`(실데이터 투입 즉시 실행) | `prognostic.py`(calibration·Harrell C·Brier) | 데이터 도착 즉시 검증 |
| A6 | 규제 산출물 — ✅ **사용적합성(IEC 62366)·CEP 완료**(2026-06-21). 잔여 SDLC 정식계획서는 인증결정 후 | `docs/05-regulatory/` | 인증 골격 심화 |
| A7 | 알림 규칙 통합 — ✅ **드리프트 통합 완료**(2026-06-21): model_drift가 drift-status 영속→compute_alerts→reconcile/active_alerts/dedup/escalation 일관 결선(기존 side-dispatch 해소). NEWS2·궤적·audit·드리프트 전부 단일 파이프라인 | `alerts.py`·`alert_dispatch.py`·`worker.py` | 알람 피로↓·일관성 |
| A8 | 다국가 패널 확장 — 🟡 **검토·보류**(2026-06-21): SCORE2-Diabetes는 취득·검증 가능(xlsx 양성별 계수+worked example 13.12%)하나 **region 유럽4개뿐(한국 없음)** → 인구 적합성 부적합·한국 재보정 게이트. [plan](features/score2-diabetes.plan.md) | `model_registry`·다모델 패턴 | 한국 재보정 시 결선 |

## B. 게이트 개방 시 즉시 결선 (외부 자원 대기)
| # | 기획요소 | 게이트 | 결선 준비도 |
|---|---|---|---|
| B2 | **R3 심장 정밀 메시** — 실 심장 표면 LAT 투영(현 대리근사 아님·실 TS 분할) | HIS #2 심장-FOV CT | organ-mesh roi=heart 코드 준비됨 |
| B3 | **흡연 반영 위험 정밀화** — 전 ASCVD 엔진 흡연 인자 | HIS 흡연상태 노출(#7) | project() smoker 인자 기보유 |
| B4 | **K-CVD / SCORE2-AP 결선** — 한국·범아시아 위험 | 계수 전사(사람-액션/ESC 공식) | 엔진 스캐폴드·게이트 대기 |
| B5 | **AI-ECG 위험 차원** — 실 12-lead ECG→CV 위험(SEER/AIRE 오픈가중치) | 실 ECG 파형(HIS/기기) | 신규 차원 |
| B6 | **예후 정확도 임상평가** — 예측 vs 실관측(모델 보정·SaMD 임상평가) | 종단 결과 데이터(또는 외부코호트 IRB) | `prognostic.py` 로직 완비 |
| B7 | **패혈증/악화 AI 조기경보** — NEWS2 위 ML(Sepsis Watch류) | 검증 코호트(MIMIC/eICU) | NEWS2 무의존 선행 완료 |

## C. 전략·중장기 (예산·조직·R&D)
| # | 기획요소 | 의존 |
|---|---|---|
| C1 | **Class B/C 승격** — 임상 워크플로 직접 통합(자동 권고) | 임상 통합 설계 + ISO 14971 본격 위해분석 + [PCCP](../05-regulatory/pccp-draft.md) |
| C2 | **SaMD 인증(MFDS)** — 정식 인증 | 예산·ISO 13485 품질시스템·규제 컨설팅 |
| C3 | **Phase 4 풀3D 장기 트윈** — openCARP/SimVascular 체적 시뮬 | GPU/HPC |
| C4 | **신경연산자 대리모델(R3 실시간·역문제)** — BLNM/LNODE | AI R&D(openCARP 학습 파이프라인) |
| C5 | **다기관 확장** — 복수 HIS/PACS 연동 | 기관 계약·인프라 |
| C6 | **유전·다중오믹스 위험(PRS) 통합** — 위험엔진 차원 확장 | 유전 데이터·검증 모델 |

## 권고 (우선순위)
1. **A1·A2·A7 (운영 폐루프)** — NEWS2/궤적/드리프트를 알림 규칙엔진으로 통합 → 조기경보가 실제 에스컬레이션으로. 전부 무의존·기존 인프라.
2. **A6 (규제 심화)** — 사용적합성·CEP 초안으로 인증 준비 골격 확대(무의존).
3. **A3·A4 (집단·중재)** — population 트윈·치료 What-if로 의사결정 보조 폭 확대.

> 본 로드맵은 *식별·우선순위*까지. 착수 항목 확정 시 항목별 plan(`docs/01-plan/features/`)으로 상세화.

## 진행 현황 (2026-06-21)
**A군 무의존 확장 완료**: A1·A2(기결선)·A3 집단트윈·A4 치료 What-if·A5 예후 하니스·A6 규제심화(IEC62366·CEP)·A7 드리프트 알림통합. **A8=한국 재보정 게이트**(SCORE2-Diabetes 취득가능하나 유럽 region만). → **무의존 확장 A군 사실상 소진**. 잔여는 전부 외부 게이트(B: AI/HIS/데이터 · C: 예산/조직/R&D).
