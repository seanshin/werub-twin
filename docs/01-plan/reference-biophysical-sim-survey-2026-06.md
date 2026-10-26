# 생체 시뮬레이션 레퍼런스 서베이 (2026-06-18) — GPU 게이트 우회 중심

> 기존 [medical-twin-survey §3-4](reference-medical-twin-survey-2026.md)(Pulse·openCARP·MonoAlg3D)·[addendum](reference-survey-addendum-2026-06.md)(MonoAlg3D 2025) **보강**. 초점: 트윈 제약(**GPU 없음**)에 맞는 **CPU/ML 대리모델 경로** — Phase 4(3D 장기sim)·R3(심장 EP) 게이트를 *우회*하는 신규 발견. 웹 리서치 근거.

## 0. TL;DR — ★전략 발견
| 후보 | 영역 | 판정 | 트윈 연결 |
|---|---|---|:--|
| **timeactML**(신경연산자 LAT) | 심장 EP 대리모델(CPU) | ⭐채택검토 | **R3 실시간 향상**(openCARP CPU 분→ms) · **Phase4 GPU 우회** |
| **openBF**(Julia 1D 혈류) | 혈류역학 환원모델 | ⭐채택검토 | 심혈관 아바타 0D→1D(CPU) |
| Organ-Agents(LLM 생리) | 전신 생리 시뮬 | 참고(패턴) | AI서버 LLM 호스팅 |
| Physiome/SBML/OMEX | 다장기 모델 표준 | 참고(표준) | 다장기 커플링 교환포맷 |
| TorchCor·기타 FEM | 3D EP(GPU) | 게이트 | Phase4 GPU 도착 시 |

**핵심**: 3D 생체sim의 GPU 게이트가 **ML 대리모델(오프라인 학습→CPU/AI서버 추론)**·**환원차수(0D/1D) 모델**로 상당 부분 *우회 가능*. PREVENT(검증가능 오픈소스로 K-CVD 우회)와 동형 — *게이트를 우회로 전환*.

## 1. ★ 신경연산자 대리모델 — 심장 EP GPU 게이트 우회 (R3 직결)
### timeactML — 채택 검토(최우선)
- **내용**: 신경연산자(FNO/KOL)가 **자극(위치·시점) → 활성화시간(LAT) + 재분극시간 맵** 학습. 재분극은 Eikonal 고전식 부재라 데이터기반이 특히 유용. [PMC12858077, 2025]
- **성능**: GPU Monodomain 단일 sim 4분 → **FNO 추론 8.5ms(500×)·KOL 47ms(5000×)**, **CPU(Apple M1)에서 실행**. 정밀: 실 심실 Pearson 비유사도 ~1e-5.
- **오픈소스**: 코드 `github.com/edoardo100/timeactML` · 데이터 Zenodo(16913206). (라이선스 확인 필요).
- **★트윈 연결**(정정): R3 openCARP은 **CPU/MPI**(GPU 아님)·게이트는 *AI 인터페이스 락*. 대리모델 가치는 *게이트 우회가 아니라* ① **실시간성**(openCARP CPU 분 단위 솔브 → 대리모델 ms → 아바타 인터랙티브 페이싱·what-if) ② **AI 연산절감/동시성** ③ **역문제**(부정맥 기원 탐색 반복). **출력 인터페이스(glTF `_LAT`+ECG)는 불변** — 백엔드 엔진만 교체(트윈 소비측 무변경). *진짜 GPU 우회는 Phase4 풀3D*(아래). ⚠️ 대리모델은 openCARP로 학습데이터 생성 후 배포(openCARP 대체 아님·보완).
- **관련 연구**: 물리정보 신경연산자 EP(arXiv 2511.08418)·CoMetaPNS 개인화 대리모델(arXiv 2606.07488)·Neural ODE 파라미터→ECG·Oxford 활성화시퀀스 emulation. → 대리모델 생태계 성숙(2024-25).

## 2. 환원차수 모델 — CPU 혈류역학 (0D→1D 업그레이드)
### openBF — 채택 검토
- **내용**: **유한체적 1D 혈류** + 출구 0D Windkessel 커플, Julia. 개별 동맥~가상 인구 검증(기존 SW와 일치). [Physiol Meas 2024, PubMed 39577091]
- **트윈 연결**: 현 `sim/organ.py`는 0D Windkessel(비커플). openBF는 **1D 맥파 전파**(혈압파형·반사파) 추가 — CPU. 심혈관 아바타 0D→1D 격상 경로(무GPU).
### SimVascular 0D/1D ROM
- 3D 환자기하→**0D/1D 자동생성**(0D는 1D의 1/3 런타임·3D 대비 1~10% 오차). [arXiv 2111.04878] CPU UQ/최적화.

## 3. 전신/다장기 생리 — LLM·표준 (참고)
- **Organ-Agents**(arXiv 2508.14357, 2025): **LLM 기반 가상 인간 생리 시뮬레이터**. 트윈 AI서버(LLM) 호스팅 패턴 참고 — 단 기계론적 검증은 별도.
- **Physiome/SBML + COMBINE/OMEX**: 다장기 모델 **조합·교환 표준**(서브모델 계층조합·메타데이터). 트윈 다장기 커플링 시 교환포맷 참고. [Physiome Project]
- Human Digital Twin 서베이(arXiv 2508.13138)·정밀의료 DT 도전(npj Digit Med 2024) — 동향.

## 4. GPU FEM (게이트 — Phase4)
- **TorchCor**(arXiv 2510.12011): GPU FEM 심장 EP. MonoAlg3D(GPU, [addendum]) 계열. GPU 예산 도착 시 풀3D 옵션. *현 우선순위 낮음*(§1 대리모델이 무GPU 우회).

## 5. 트윈 적용 권고 (우선순위)
2. **심혈관 아바타 0D→1D**: openBF(CPU)로 맥파 전파 추가 — 무의존 검토(Julia 통합 비용 평가).
3. **표준**: 다장기 커플링 확장 시 SBML/OMEX 교환포맷.
4. GPU FEM(TorchCor/MonoAlg3D)은 GPU 게이트 — 대리모델로 상당 우회되므로 후순위.

## 출처
timeactML: PMC12858077·github.com/edoardo100/timeactML · 신경연산자 EP: arXiv 2511.08418·2606.07488 · openBF: Physiol Meas 2024(PubMed 39577091) · SimVascular ROM: arXiv 2111.04878 · Organ-Agents: arXiv 2508.14357 · Physiome/OMEX·Human DT: arXiv 2508.13138.
