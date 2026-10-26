# 백로그 — 테스트 커버리지 하드닝 (지속 추진)

> 작성: 트윈팀 · 일자: 2026-06-21 · 성격: **지속 백로그**(한 번에 끝내는 작업 아님)
> 현황: **TOTAL 86% · 530 passed**(77%·421 → +109 tests, 2026-06-21 세션). 무회귀·무의존.

## 1. 왜 지속 추진인가
의료기기 SW(IEC 62304)라 커버리지는 단순 지표가 아니라 **V&V 산출물**이다(V&V 프로토콜·FMEA 보유). 단, 규제가 보는 것은 전체 %가 아니라 **안전·임상 관련 경로의 커버리지**다. → 신규 기능 추가 시마다 해당 경로 테스트를 동반하고, 잔여 갭은 ROI 순으로 점진 소진한다.

## 2. 완료(2026-06-21 세션) — 트랙터블 갭 소진
100%급: `persona`·`alert_rules`·`simulations` / 90%+: `synthea`(18→92)·`twins`·`wchannel`·`cds`·`evidence`·`alerts`·`kpi`·`patients`(임상부: clinical/risk-projection/early-warning/assist/worklist/trend/overview)·`health`·`ingest_status`·`organ` 라우터.

## 3. 잔여 갭 — ROI 등급 (다음 추진 우선순위)
### A. 양(+) ROI — 임상·규제 가치 있음 → 우선
| 모듈 | 현재 | 가치 | 비고 |
|---|---|---|---|
| ~~`writeback.py`~~ | **100%**✅ | 높음 | 위험점수 HIS RiskAssessment/SBAR DocumentReference 역기록. `_get_token`·write·동의403·본문절단 커버(2026-06-22) |
| ~~`routers/audit.py`~~ | **100%**✅ | 중상 | 감사 대시보드 `/logs·/stats·/anomalies·/legal·/export`(CSV·ATNA)·관리자게이트·필터·페이지네이션(2026-06-22) |
| ~~`sim/calibration.py`~~ | **100%**✅ | 중 | DES 캘리브레이션. HIS mock으로 커버(51→100%, +8 tests, `8a2c9df`) |

### B. 저(–) ROI — 인프라 글루·고비용 의존 → 비권장(숫자 위한 숫자)
| 모듈 | 현재 | 비용/위험 |
|---|---|---|
| `imaging_stage.py` | 41% | nibabel/scipy/DICOM 변환 — 무거운 목킹, brittle, 저변경 |
| `worker.py` | 58% | APScheduler 글루 — prod 통합검증으로 대체됨 |
| `patients.py` avatar/`/avatar/stream` | — | AI 메시 + async SSE 스트리밍 — 단위테스트 난이도 높음 |
| `clients/his.py`·`ai.py` | 74·78% | 네트워크 경계 — 추가 목킹 한계효용 낮음 |

## 4. 원칙 (수확체감 회피)
- 커버리지 ≠ 정확성. 잔여 %는 대부분 **에러핸들링 보일러플레이트** 검증이라 *버그 발굴이 아님*.
- 결함 발굴이 목적이면 **`/code-review`(diff 검토)** 또는 핵심 위험엔진 **경계값/속성 기반 테스트**가 더 높은 레버리지.
- **무회귀·무의존 원칙**: 테스트만 추가, prod 무영향. 로컬 `.venv`로 검증.

## 5. 다음 액션 (백로그)
- [x] **A군 마지막 배치**: `writeback.py`(66→100%) + `routers/audit.py`(34→100%) 완료(2026-06-22·558 passed·+28 tests). 양ROI 잔여=`sim/calibration.py`(51%)만.
- [x] `sim/calibration.py` 51→**100%**(+8 tests·`8a2c9df`) — A군 양ROI 전건 소진(2026-09-03 감사에서 문서 stale 확인·정정)
- [ ] 신규 기능 PR마다 해당 안전경로 테스트 동반(상시)
- [ ] 저 ROI 모듈은 의존성 확보(GPU/nibabel 환경)·실데이터 전환 시 재평가
- [ ] 별도 트랙: `/code-review`로 위험엔진 결함 발굴(커버리지와 보완)
