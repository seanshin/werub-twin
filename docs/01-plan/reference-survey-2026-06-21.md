# 레퍼런스 서베이 (2026-06-21) — 추가 강화·기능추가 후보 (신규 모델·논문·OSS)

> 작성: 2026-06-21 · 목적: v1.15.x 이후 추가 강화/기능추가 후보 발굴. 기존 서베이([addendum](reference-survey-addendum-2026-06.md)·[biophysical](reference-biophysical-sim-survey-2026-06.md)·[oss](reference-oss-survey-2026-06.md)·[medical-twin](reference-medical-twin-survey-2026.md), 2026-06-18) **이후/미포함분만**.
> 원칙: 임상 모델은 PREVENT/K-CVD 패턴(공개계수+worked example 검증) 적용 가능 여부로 평가. 게이트(AI서버·데이터·실ECG) 명시.

## 0. TL;DR — 우선순위
| 후보 | 분류 | 게이트 | 비고 |
|---|---|---|---|
| **SCORE2 Asia-Pacific**(2025) | CV 위험모델 | 🔴 보류(여성 계수 검증출처 부재) | 스캐폴드+한국 스케일·남성 계수 확보. 여성 계수 게이트→우선순위 하향(K-CVD 충족) |
| **FDA PCCP/TPLC 문서**(2025) | 규제 | 🟢 무의존(문서) | 규제준비 트랙 연장·모델 업데이트 거버넌스 |
| **MedGemma 1.5**(2026-01) | 의료 LLM | 🟡 AI서버 | 영상판독·내러티브 업그레이드(AI측) |
| **TotalSegmentator 심혈관 업데이트**(2025) | 영상분할 | 🟡 AI서버+HIS#2 | R3 심장 메시는 이미 실 TS 분할 — 11구조=chamber/대혈관 세분 |
| **EP 대리모델**(BLNM·LNODE·PINO, 2025) | 심장 EP | 🟡 AI서버 | R3 실시간 LAT(timeactML 보강) |
| **AI-ECG 위험**(SEER·AIRE·ECG-FM) | 신규 차원 | 🔴 실 ECG 파형 | 12-lead→CV위험, 오픈 가중치 |
| **패혈증/악화 조기경보** | 운영 트윈 신규 | 🔴 검증데이터 | Sepsis Watch류·MIMIC/eICU 공개 |

---

## 1. CV 위험모델 — 다모델 패널 확장

### ⭐ SCORE2 Asia-Pacific (Eur Heart J 2025) — 무의존 1순위
- **내용**: SCORE2(2021)를 아시아·태평양 재보정. **한국 NHIS 포함**(Singapore·China·Brunei·Thailand와 함께 region 배수 산출). 연령 40–69·10년 치명+비치명 CVD(MI·뇌졸중). 입력=연령·성·흡연·SBP·총콜레스테롤·HDL(현 PCE와 동일 입력집합).
- **트윈 적합성**: K-CVD(개별 코호트)와 **상보적** — SCORE2-AP는 다국가 East-Asia 재보정. 다모델 패널(PCE·PREVENT·K-CVD·UKPDS)에 추가 시 한국+범아시아 교차검증.
- **구현 경로**: SCORE2 **원계수는 공개**(2021 논문), Asia-Pacific **region 배수는 supplement**(K-CVD .docx 취득 방식으로 확보 가능). 흡연 입력은 PCE와 동일 게이트(HIS 미노출이나 whatif/override 가능).
- **검증**: NHIS에서 원 SCORE2 대비 관측 적합 우수(논문). 구현 시 supplement worked example로 교차검증.
- [Eur Heart J 2025;46(8):702 · PMC11842970]

### AI-ECG 위험 모델 — 신규 차원(실 ECG 파형 게이트)
오픈 가중치 12-lead ECG → CV 위험. 트윈은 R3 cardiac-ep로 **합성 12-lead ECG** 보유, 실 ECG는 HIS/기기 게이트.
- **SEER**(Stanford Estimator of ECG Risk): 코드+가중치 공개(github weston100/AI-ECG). resting 12-lead→장기 CV 사망/질환.
- **AIRE / AIRE-ASCVD**(Lancet Digital Health 2024): 5개 국제 코호트 검증, ASCVD·심부전·심실부정맥 예측, 코드+가중치 다운로드 가능.
- **ECG-FM**(bowang-lab): ECG 파운데이션 모델(오픈).
- **트윈 적합성**: 실 12-lead ECG 확보 시(HIS Observation 또는 기기) 새 위험 차원. 합성 ECG(R3)에 적용은 의미 제한(검증용). 🔴 실 ECG 게이트.

---

## 2. 심장 EP 대리모델 — R3 실시간화 (timeactML 보강, AI서버 게이트)
기존 addendum의 timeactML 외 2025 신규(AI서버팀 제안 후보):
- **Branched Latent Neural Maps (BLNM)**: faster-than-real-time **12-lead ECG** 대리모델 — 파라미터 질의로 즉시 ECG 생성(R3 인터랙티브·what-if 직결).
- **Latent Neural ODEs (LNODE)**: PV(압력-용적) 동역학 잠재표현 — 전기역학 결합(아바타 펌프 기능).
- **Physics-Informed Neural Operators for Cardiac EP**(arXiv 2511.08418, 2025-11): 물리제약 신경연산자.
- **Nature Cardiovascular Research 2025**(s44161-025-00650-0): ML 기반 심장 디지털트윈 집단 — 전도·재분극 통찰.

## 3. 영상 분할 — R2/R3 메시 정밀화 (AI서버 게이트)
- **TotalSegmentator 심혈관 업데이트**(Eur J Radiol 2025): **11개 심혈관 구조 추가/개선**. ★정정(AI 회신): R3 심장 메시는 **이미 실 TS(heart) 분할**(v2.14.0)·surrogate는 EP 물리에만 해당. 업데이트 즉효=chamber/대혈관 세분(심장-FOV CT HIS #2 결선 시점에 함께 평가).
- **간 분절/병변 분할 기여**(J Imaging Inform Med 2025): TotalSegmentator 오픈소스 확장 → 다장기 메시(R2) 간 정밀도.
- **트윈 적합성**: AI서버가 TotalSegmentator 사용(R2 폐 메시) → 버전 업그레이드 제안. 트윈 인터페이스(organ-mesh roi) 무변경.

## 4. 의료 LLM — MedGemma 1.5 (2026-01, AI서버 게이트)
- **내용**: Gemma 3 기반, **첫 오픈가중치로 상용 의료AI 벤치 추월**(2026-01). 4B(엣지)·27B. 멀티모달(CXR·CT·병리), **FHIR EHR 학습**, 방사선 리포트 생성(파인튜닝 시 CXR SOTA). 온프레미스 배포.
- **트윈 적합성**: 트윈은 AI서버 MedGemma로 영상판독(`/imaging` dual-read)·내러티브 사용 중. **1.5 업그레이드**=판독 품질·한글 리포트·FHIR 맥락 향상. AI측 모델 교체(트윈 인터페이스 무변경). AI서버팀 제안 후보.
- [MedGemma 1.5 model card · research.google]

## 5. 운영 트윈 — 패혈증/악화 조기경보 (신규 기능, 데이터 게이트)
현 운영 트윈은 X2 위험궤적(riskScore 기울기)·forecast 보유. **패혈증/임상악화 특이 조기경보는 미보유** → 신규 기능 후보.
- **Sepsis Watch**(Duke, LSTM): 2025 다기관 검증 AUROC 0.906–0.96·이식성 확인. **COMPOSER**(UCSD, 150+ 변수 실시간). **InSight**(FDA 승인).
- **공개 자원**: MIMIC-IV·eICU(200+ 병원)·PhysioNet Challenge — 재현·검증 데이터.
- **트윈 적합성**: twin_vitals(실시간 활력) + 추세 → 악화/패혈증 점수. 신규 차원이나 🔴 임상 검증(자체 코호트) + 알람 피로 관리 필요. NEWS2(기존 표준) 무의존 구현 → AI 모델은 데이터 게이트 단계.

## 6. 규제 — FDA PCCP/TPLC (2025, 무의존 문서)
규제준비 트랙(v1.15.0 docs/05-regulatory) 연장 후보:
- **PCCP 최종 가이드**(FDA, 2025-08): 사전승인 알고리즘 변경(재심사 없이)·ML 의료기기. → **K-CVD/모델 업데이트 거버넌스**에 직접 대응(계수 갱신·재보정을 PCCP로 사전정의).
- **TPLC 관리 draft**(FDA, 2025-01-06): AI/ML SaMD 전수명주기·성능 모니터링·secure by design.
- **트윈 적합성**: `docs/05-regulatory/`에 **PCCP 초안**(위험엔진 계수 갱신·드리프트 재보정 변경통제) 추가 = 무의존 문서. 드리프트 모니터(기보유)와 자연 정합.

---

## 7. 권고 (우선순위)
1. **🟢 SCORE2 Asia-Pacific 구현**(무의존, K-CVD 패턴): region 배수 supplement 취득 → 다모델 패널 추가. 한국+범아시아 교차검증 강화. 흡연 입력만 PCE와 동일 게이트.
2. **🟢 PCCP 초안 문서**(무의존): 규제준비 트랙 연장 — 모델 계수 갱신·재보정 변경통제 사전정의(드리프트 모니터 연계).
3. **🟡 AI서버팀 제안**(인터페이스 무변경): MedGemma 1.5 업그레이드·TotalSegmentator 심혈관 업데이트(R3 심장 실 메시)·EP 대리모델(BLNM/LNODE) — 전부 AI측 교체, 트윈 소비 무변경.
4. **🔴 데이터 게이트 신규 기능**: AI-ECG 위험(실 ECG)·패혈증 조기경보(검증 코호트). 무의존 선행=NEWS2 표준 점수.

## 출처
SCORE2-AP [Eur Heart J 2025;46(8):702] · AIRE [Lancet Digit Health 2024] · SEER [github weston100/AI-ECG] · ECG-FM [bowang-lab] · BLNM/LNODE·PINO [arXiv 2511.08418, Nat Cardiovasc Res 2025] · TotalSegmentator 심혈관 [Eur J Radiol 2025] · MedGemma 1.5 [research.google, 2026-01] · Sepsis Watch [Duke 2025] · FDA PCCP [2025-08]·TPLC draft [2025-01].
