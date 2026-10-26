# Phase 1 운영 트윈 — 갭 분석 (Check)

> PDCA Phase: Check / 분석일: 2026-06-08 / 분석: gap-detector

## 점수
| 항목 | 점수 |
|------|:----:|
| Design Match (Phase 1) | 88% |
| Architecture (ADR-001) | 96% |
| Convention | 92% |
| **Overall** | **89%** ⚠️ (<90% → iterate 권장) |

## 핵심 가치(GAP) 충족
- **G1 예측 What-if DES**: ✅ 90% — SimPy bed_capacity/er_staffing + baseline delta 동작. 단 **HIS 실적→DES 파라미터 캘리브레이션 미연결**(정적 기본값) = 부분구현.
- **G4 통합 트윈 코어**: ✅ 95% — Twin 레지스트리 + TwinState 시계열 + HIS 인제스트(병상 37, 60s).
- ADR-001(분리형·read-mostly·무영향·외부 AI REST): ✅ 모범 준수. (이벤트버스만 Redis List=설계 "Streams" 표기 불일치)

## 갭 (점수 반영)
### P0 (즉시)
1. **twin-api 무인증 + CORS `*`** (design §3.5/§4.4 Bearer+RBAC) — 운영 트윈 API 무인증 노출.
2. **전역 exception handler 부재** — FastAPI 422 등이 표준 `{error:{code,message,details}}` 미준수.
### P1 (단기)
3. **DES 실데이터 캘리브레이션** 미연결 (§4.2/§13) — `admission_trends/operational_stats` → SimParams.
4. **Alembic 부재** — `create_all()` 스캐폴드만.
5. **테스트 0건** (§13) — KPI 산식·DES 결정성·인제스트 매핑·백테스트.
### P2
6. KPI: `bed_occupancy`만 구현, 회전율/ER대기/OR가동률 미구현(§8).
7. 감사로그(ATNA)·PHI 태깅 미구현(§11) — P1 영향 중.

## 문서 갱신 필요 (구현이 정답 → 설계 right-size)
- §10 NFR: 처리량 5000ev/s·테넌트50·p95 5s 등 폐기된 v0.2 엔터프라이즈 수치 → 단일VM·폴링60s 현실로 교정.
- 이벤트버스 "Redis Streams" → 현 Redis List 명시(또는 전환).
- API 응답키 `jobId`/`job_id`, 에러코드 `SIM_JOB_FAILED`/`SIM_JOB_NOT_FOUND` 정합.

## 범위 외(정상 미구현, 점수 미반영)
- G2 3D(xeokit), G3 멀티트윈(환자/기기/장기), G5 AI예측 트윈반영 → Phase 2~4.

## 권고
- P0(인증·에러핸들러) + P1(DES 캘리브레이션) 처리 시 90%+ 무난. `/pdca iterate` 적용 권장.
- 🔵 표기 불일치/NFR은 설계 문서를 구현에 맞춰 갱신.

## Act 진행 로그
- **2026-06-08 P0 해결** ✅: twin-api 인증(Bearer/X-API-Key, fail-closed) + 보호 라우트(twins/simulations/kpi/health-deps) + CORS 제한 + 전역 예외 핸들러(표준 {error}). 서버 검증: 무키 401 / 키 200 / 422 표준포맷 / 실데이터 유지 / 무영향. (commit 7e0b5a0)
- 잔여(90%+): P1 DES 캘리브레이션·Alembic·테스트, 문서 NFR right-size.
- **2026-06-08 P1+문서 해결** ✅: DES 실데이터 캘리브레이션(G1 97%, defaulted=[]) + 단위테스트 7건(통과) + 문서 right-size(NFR/이벤트버스/API정합). (commit 6c61e76, 7f3ffd0)
- **재검증 결과: Overall 89% → 94%** ✅ (Design 94 / Arch 97 / Convention 93). **90% 달성** → report 단계 진입 가능.
- 잔여(운영 전): **Alembic(P1, 강력 권장)**, DES 백테스트, KPI 회전율/ER/OR 노출(P2 quick-win: DES가 이미 산출), ATNA 감사(P2). 코드노트: des.run_simulation의 from_scenario baseline 인자 dead(worker dict merge로 동작은 정상).
- **2026-06-08 운영 하드닝** ✅: Alembic 마이그레이션 도입(0001_initial, stamp로 기존 DB 무손실 전환, create_all 졸업) + KPI 확장(bed_turnover/avg_stay/patient_flow HIS 실데이터) + worker healthcheck 정리. 데이터 보존·무영향 검증. (commit cd2b88d) → P1 Alembic·P2 KPI 해소.
- **잔여(차기)**: DES 백테스트, ER/OR KPI(서비스계정 권한 추가 필요), ATNA 감사, des.py baseline 인자 정리.
