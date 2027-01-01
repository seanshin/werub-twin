# 규제준비 산출물 (Regulatory Prep) — 인덱스

> 작성: 2026-06-21 · IEC 62304 / ISO 14971 / SaMD 인증 착수 시 골격이 되는 **무의존 문서 자산**.
> 인증 자체는 예산·조직(ISO 13485)·임상 게이트. 본 디렉터리는 외부 주체 없이 작성 가능한 선제 준비물.
> 기획: [regulatory-prep-docs.plan](../01-plan/features/regulatory-prep-docs.plan.md).

## 산출물
| 문서 | 내용 | 근거 |
|---|---|---|
| [sbom.cyclonedx.json](sbom.cyclonedx.json) + [sbom.md](sbom.md) | SBOM(CycloneDX 1.5) — 핀 고정 의존 20개·PURL·라이선스·CVE | IEC 62304 §8 형상관리 |
| [soup-requirements.md](soup-requirements.md) | SOUP **20개**(SOUP-01~20)+**외부 LLM 모델 원장 3**(SOUP-L1~L3·§12 부분품) 기능/성능 요구·이상모니터 | §8.1.2 |
| [vnv-protocol.md](vnv-protocol.md) | V&V 프로토콜 — **S1~S10**(S10=LLM [표6] 성능검증) 합격기준·검증/확인/회귀 | §5.5–5.7 |
| [fmea-worksheet.md](fmea-worksheet.md) | FMEA — **26 고장모드**(F1~F15 기본·F16~F19 Pulse·**F20~F26 LLM 위해 [표7] 7종**)·S/O/D·RPN·잔여위험. ⚠️조치 필요 2건(F23·F24) | ISO 14971 + 식약처 LLM 가이드라인 |
| [pccp-draft.md](pccp-draft.md) | PCCP — 계수 갱신·재보정 사전 변경통제(C1~C4) | FDA PCCP 2025·TPLC |
| [usability-engineering.md](usability-engineering.md) | 사용적합성 — 위해 관련 사용시나리오(US1~10)·UI 위험통제 | IEC 62366-1 |
| [clinical-evaluation-plan.md](clinical-evaluation-plan.md) | 임상평가계획(CEP) — 과학적타당성·분석검증·임상검증 | IMDRF SaMD·MEDDEV 2.7/1 |

## 상태·게이트
- **무의존 문서 트랙: 완료**(2026-06-21). 매치 96%·구현 갭 0건 기반.
- **잔여(게이트)**: 예후 정확도 임상평가(결과 데이터)·Class 등급/MFDS 경로(임상통합·규제 컨설팅)·인증 실행(예산·ISO 13485).
- **완료**: K-CVD 계수 활성(v1.15.0·preferred)·SCORE2-AP 활성(v1.20.4)·LLM 규제 대응 아크(V&V S10 PASS·FMEA F20~F26·PCCP·SOUP-L1~L3)·보안 하드닝(신원서명·MCP 비식별).
- **차기 무의존 후보**: protobuf CVE 해소(ortools 상향+회귀)·SBOM 전이 의존 확장(CI cyclonedx-py).

## 기존 입력 자산 (docs/03-analysis)
