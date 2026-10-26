# Plan: Phase 4 — 장기/생체 시스템 디지털 트윈 (R&D 트랙)

> PDCA Phase: Plan / Level: Enterprise(R&D·규제) / 작성일: 2026-06-09
> 선행: Phase 1~3 + ICU/ER/OR 확장(라이브) · [ADR-001](../../02-design/ADR-001-separate-twin-service.md)
> ⚠️ **GPU/HPC 필수** — 현 배포 VM(GPU없음)·AI서버(RTX5080 16GB, 추론용)로는 부적합. **별도 전용 컴퓨트 확보가 선행.**

## 1. 목표
특정 장기/생체 시스템(1차: **심장**)의 물리 기반 in-silico 시뮬레이션 트윈 — 전기생리·혈류로 부정맥 취약성·치료 시나리오를 가상 평가.

## 2. 데이터·도구 (레퍼런스 — [참고 프로젝트](../reference-projects.md))
| 영역 | 도구(오픈소스) | 입력 |
|------|---------------|------|
| 심장 전기생리(EP) | **openCARP / MonoAlg3D**(GPU) | MRI/CT 해부 + 12-lead ECG |
| 혈류 CFD | **SimVascular** | CT/MRI 혈관 |
| 영상→메시 | 3D Slicer + (AI vision 보조: MedGemma) | PACS DICOMweb |

## 3. 범위 (현실적 R&D)
### In (PoC)
- 1 환자, 심장 EP in-silico 파이프라인: 영상→메시→openCARP 시뮬→결과 지표(취약성).
- 트윈 서비스가 **GPU 잡(openCARP 컨테이너) 오케스트레이션**(기존 sim-orchestrator 확장) → 결과를 트윈 상태/3D 반영.
### Out (차기)
- 다환자 자동화·실시간·임상 의사결정(인허가 전).

## 4. 아키텍처 (기존 확장 + GPU 컴퓨트)
```
PACS(영상)·ECG → (영상→메시 파이프라인) → openCARP/SimVascular 잡(GPU 노드)
   → 결과 지표 → organ 트윈 상태 → 3D 시각화(심장 모델)
트윈 서비스(sim-orchestrator): 잡 제출·모니터·결과 수집 (비동기·장시간)
```
- 컴퓨트: 클라우드 GPU(A100 등) 또는 온프렘 GPU 노드. 잡 큐 + 결과 스토리지.
- 분리형(ADR-001) 유지: 트윈은 오케스트레이션·결과만; 무거운 연산은 GPU 노드.

## 5. 리스크 (가장 높은 단계)
| 리스크 | 대응 |
|--------|------|
| **GPU/HPC 미확보** | 선행 — 클라우드 GPU PoC로 시작 |
| 연산비용·시간(시뮬 수시간) | 비동기 잡, 결과 캐시, PoC 범위 한정 |
| 전문성(전기생리/CFD) | 오픈소스(openCARP 워크플로) + 도메인 협업 |
| 임상 인허가 | **임상 적용 시 SaMD Class B/C + ISO 14971 + 검증(in-silico vs 실측)** |
| 영상→메시 정확도 | 검증된 파이프라인(3D Slicer) + AI 보조 |

## 6. Open Questions
| # | 항목 |
|---|------|
| Q1 | GPU/HPC 컴퓨트 확보(클라우드 vs 온프렘, 예산) — **선행 차단** |
| Q2 | 1차 대상 장기·시뮬 목표(부정맥? 혈류?) 확정 |
| Q3 | 영상→메시 파이프라인(자동화 수준) |
| Q4 | 임상 목적 여부 → SaMD 인허가 트랙 |

## 7. 다음
1. **GPU 컴퓨트 확보(Q1)** — 없으면 진행 불가
2. 대상·목표 확정(Q2) → `/pdca design`(GPU 잡 오케스트레이션 + 파이프라인)
3. PoC(심장 EP 1환자) → 검증 → 확장

> 원칙: 분리형·기존 자산 소비. 단 **장기 트윈은 GPU 의존 R&D**라 다른 Phase와 성격 다름 — 별도 트랙·일정.
