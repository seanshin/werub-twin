# PDCA 아카이브 인덱스 — 2026-06

> 비파괴 아카이브: 문서가 상호링크(OVERVIEW·survey·external-deps↔plan)된 **라이브 문서 그래프**라 물리 이동 대신 **완료 사이클을 인덱스로 정리**(링크 보존). 원문은 각 위치 유지.
> 정리일: 2026-06-10 · 전체 개요: [00-PROJECT-OVERVIEW](../../00-PROJECT-OVERVIEW.md)

## 완료 PDCA 사이클
| # | 사이클 | 상태 | 달성 | 핵심 산출물 |
|---|--------|:----:|:----:|------------|
| 1 | Phase 1 운영 트윈(병상) | ✅ 완료·라이브 | — | [report](../../04-report/phase1-ops-twin.report.md) |
| 2 | Phase 2 기기 트윈(PdM) | ✅ 완료·라이브 | — | [report](../../04-report/device-twin-phase2.report.md) |
| 3 | Phase 3 환자 트윈(하이브리드 PHI) | ✅ 완료·라이브 | — | [report](../../04-report/patient-twin-phase3.report.md) |
| 4 | 운영 트윈 확장(ICU/ER/OR) | ✅ 완료·라이브 | 94% | [plan](../../01-plan/features/ops-expand-icu-er-or.plan.md) · [analysis](../../03-analysis/ops-expand-icu-er-or.analysis.md) · [report](../../04-report/ops-expand-icu-er-or.report.md) |
| 5 | 운영 성숙화(모니터링·알림) | ✅ 완료·라이브 | — | /metrics·알림(코드) |
| 6 | Phase 4 장기/생체 PoC(0D) | ✅ PoC 라이브 / 풀3D 보류(GPU) | — | [plan](../../01-plan/features/organ-twin-phase4.plan.md) |
| 7 | Phase 5 가상환자 아바타 MVP | ✅ MVP 라이브 | 94% | [plan](../../01-plan/features/virtual-patient-avatar-phase5.plan.md) · [analysis](../../03-analysis/virtual-patient-avatar-phase5.analysis.md) · [report](../../04-report/virtual-patient-avatar-phase5.report.md) · [survey](../../01-plan/reference-medical-twin-survey-2026.md) |

### v1.2 플랫폼 고도화 — 무의존 완주 (2026-06-10, 라이브·CI green) — [plan](../../01-plan/features/platform-enhancement.plan.md)
| # | 사이클 | 상태 | 달성 | 핵심 산출물 |
|---|--------|:----:|:----:|------------|
| 8 | E6 생체 트윈 확장(cardiac_ap ERP·다장기 0D·SSE) | ✅ 라이브 | 96% | [report](../../04-report/organ-twin-e6.report.md) |
| 9 | E7 거버넌스(감사 대시보드 ATNA·세션·프록시 HMAC) | ✅ 라이브 | 94% | [report](../../04-report/governance-audit-e7.report.md) |
| 10 | E9 품질·CI(ruff·커버리지 게이트·마이그레이션 검증·E2E) | ✅ 라이브 | 92% | [report](../../04-report/quality-ci-e9.report.md) |

> v1.2 직전 완료(코드): E1 신선도·서킷브레이커 · E5 영상 비교/구조화 · E8 KPI/sweep 캐싱.

### v1.3~v1.5 — HIS 심층연계·보안 하드닝 (2026-06-10, 라이브·종단 검증) — [A4 설계](../../02-design/features/a4-his-deep-integration.design.md)
| 릴리즈 | 핵심 |
|--------|------|
| v1.3 | 생체 다장기 0D(호흡·신장PK·SSE)·감사 거버넌스(ATNA)·품질 CI·보안 하드닝 1차 |
| v1.4 | **HIS 심층연계**: SMART on FHIR(EHR launch·PKCE)·영상 매핑(DicomStudy↔MRN)·FHIR write-back(RiskAssessment/SBAR)·일반병동 활력·Prometheus 알람·알림 라우팅 |
| v1.5 | **보안·격리 하드닝**: write IDOR→per-user SMART 토큰·id_token HS256 검증·iss SSRF 차단·RAG 개인별 격리(서버 filter)·predict 캐싱 |
> HIS A1~A4 + AI(RAG격리·키·rate-limit) + 보안점검 5/5 — 전부 라이브·종단 검증(per-user write 201/타환자 403).

## 라이브 시스템 (요약)
- 트윈: 운영(병상·ICU·ER·OR)·기기·환자·생체(0D **다장기**:심혈관/심전기/호흡/신장PK)·영상AI + **Patient-360**(앵커·ASCVD/UKPDS/eGFR·SBAR·AI가이드·딥링크)
- 거버넌스: **감사 대시보드 `/audit`**(PHI_ACCESS DB영속·ATNA/CSV 내보내기·관리자 게이트)·세션 관리·RBAC 역할뷰
- 품질: 테스트 **64**(단위+E2E, sqlite·fakeredis 하니스) · **CI**(ruff·커버리지 45%게이트·alembic 라운드트립·web build) · Alembic 0001~**0003** · 하이브리드 PHI · 무영향 · https://twin.example.org

- GPU(Phase4 풀3D·Pulse 소스빌드) · HIS팀(모니터링 Prometheus·동의 API·차트 딥링크·일반병동 활력) · 영상 실연동 PACS · P5-6 RAG(metadata filter 격리) · 규제(IEC 62304/SaMD) · 운영(이미지빌드/k6/태그배포자동화·sudo 로테이션)

## 차기 진입 시
완료 사이클 재개·신규 기능은 `/pdca plan {feature}`. 본 인덱스는 6월 완료분 스냅샷.
