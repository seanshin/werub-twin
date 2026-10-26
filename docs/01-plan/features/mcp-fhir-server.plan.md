# Feature Plan: MCP-FHIR 질의 서버 (mcp-fhir-server)

> PDCA **Plan** · 2026-07-04 · 서베이(reference-survey-2026-06-21, [[project-expansion-candidates]])에서 "게이트 없음·전략가치 중"으로 평가된 저공수 인터페이스 후보의 결선 계획. 참조: xSoVx/fhir-mcp (arXiv 2506.13800).
>
> 상태: **v1 구현 결선(Do 완료·2026-07-04)** — 읽기 6도구·전송 api-key·PHI admin 게이트·PHI 가드·읽기 전용·감사·flag off 무회귀. 634 passed(+15 신규)·ruff·실앱 E2E 스모크(MCP_ENABLED=true → `/mcp` 6도구·무키 401·liveness 무영향). SOUP-19 등재. **잔여 채택 게이트**: 전이 의존 CVE 스캔·신뢰경계 리뷰 사인오프·프로덕션 배포(§5).

## 1. 목적·배경
트윈은 이미 풍부한 **읽기 질의 표면**(위험투영·NEWS2 조기경보·코호트 KPI·환자 개요·핸드오프)과 HIS FHIR passthrough(`HISClient.fhir_read/fhir_search`), 대화형 보조(`/narrative/ask`·`/assist`)를 갖는다. 하지만 이 능력은 **트윈 자체 웹/HTTP로만** 소비 가능하다.

MCP-FHIR 서버는 이 기존 읽기 표면을 **Model Context Protocol 도구**로 노출해, 외부 임상 LLM 에이전트(Claude Code, 병원 코파일럿 등)가 **표준 프로토콜로 트윈/HIS를 대화형 질의**하게 한다. 새 지능이 아니라 **기존 능력의 표준 어댑터**다.

**핵심 가치**: 인터페이스 표준화 — 임상 에이전트가 트윈의 위험엔진·NEWS2·코호트·FHIR를 도구로 직접 호출(사람 개입 없는 조회 자동화·에이전틱 워크플로 진입점).

### 1.1 비목표(Non-goals, v1)
- ❌ **새 LLM/추론 추가** — 대화형 답변은 이미 `/narrative/ask`가 담당. MCP는 도구 노출 계층만.
- ❌ **쓰기(writeback) 도구** — v1은 **읽기 전용**. writeback(risk/SBAR/SOAP)은 기존 HTTP 엔드포인트+인간 확인 뒤에 유지.
- ❌ **PHI 트윈 저장** — 기존 규약 유지(온디맨드·미저장·`stored:False`).
- ❌ **외부 공개** — 기본 내부 전용(127.0.0.1/twin-net)·flag off.

## 2. 설계 (제안 — Do에서 확정)

### 2.1 전송·기동 방식
- **경로 A(권장): 별도 경량 프로세스** — pulse-poc 선례처럼 `services/` 하위 독립 컨테이너 또는 twin-api 내 별도 마운트. MCP **streamable-HTTP** 전송, 기본 `127.0.0.1`·`mcp` 프로파일(compose, 기본 미기동).
- 경로 B(대안): stdio 전송(로컬 Claude Code 직결). 네트워크 미노출이나 병원 배포엔 A가 적합.
- **✅ 채택(구현): twin-api 내 in-process 마운트**(경로 A 변형) — `mcp==1.28.1` FastMCP streamable-HTTP(stateless·json_response)를 `app.mount("/mcp")`, `mcp_enabled` on일 때만. lifespan에서 `session_manager.run()` 결합. 별도 프로세스 대신 in-process = 서비스 함수 직접 호출(HTTP 재진입 0)·인증/감사/db 인프라 완전 재사용. 파일: `twin/mcp_server.py`.

### 2.2 노출 도구(v1 — 전부 읽기·전부 감사)
| MCP tool | 위임 대상(기존) | PHI | 스코프 |
|---|---|---|---|
| `twin_risk_projection(patient_id)` | `GET /patients/{id}/risk-projection` | PHI | admin |
| `twin_early_warning(patient_id)` | `GET /patients/{id}/early-warning`(NEWS2) | PHI | admin |
| `twin_patient_overview(patient_id)` | `GET /patients/{id}/overview` | PHI | admin |
| `twin_cohort_kpi(ward?)` | `GET /kpi/cohort`(집계·비PHI) | 비PHI | api-key |
| `fhir_read(resource, id)` | `HISClient.fhir_read` | PHI·일시 | admin |
| `fhir_search(resource, params)` | `HISClient.fhir_search` | PHI·일시 | admin |

각 도구는 **기존 서비스 함수/라우터 핸들러를 직접 호출**(HTTP 재진입 아님·로직 무복제), 결과는 기존 `{data, meta}` 규약 그대로 반환.

### 2.3 재사용(신규 코드 최소화)
- 인증: `require_api_key`(X-API-Key)·`require_admin` — MCP 세션 헤더/컨텍스트에서 동일 검증.
- 감사: 도구 호출마다 `audit.info("PHI_ACCESS resource=... endpoint=mcp:<tool>")` → 기존 `DBAuditHandler` 자동 적재.
- PHI 입력 가드: `_PHI_ID_RE` 패턴 재사용(자유텍스트 인자에 식별자 추정 숫자열 차단).
- 서킷브레이커(`breaker("his")`)·`{data,meta}`·config flag(`mcp_enabled=False` 기본, `pulse_enabled` 선례).

## 3. 거버넌스·안전 (결선 조건)
- **신뢰경계(핵심)**: MCP는 LLM 클라이언트에 **도구=능력**을 노출 → 인증·감사·최소권한이 make-or-break.
  - 모든 PHI 도구 = admin 스코프. cohort(집계)만 api-key.
  - **읽기 전용** — 부작용 도구 0(writeback 미노출).
  - 기본 내부 전용·flag off → **무설정 시 완전 무영향(무회귀)**.
- **PHI**: FHIR passthrough는 "일시 사용·트윈 저장 금지" 규약 유지. MCP 결과 미영속·미캐시(PHI 캐싱 금지, [[project-perf-learnings]]).
- **Class A**: 조언적·인간최종. 모든 result meta에 disclaimer 유지.
- **규제 산출물(신규 의존 수반)**: `mcp` SDK = **신규 SOUP 항목**(SOUP-18 Pulse 선례처럼 soup-requirements 등재)·SBOM 갱신·FMEA 신규 고장모드(무인가 도구호출·PHI 과다노출·프롬프트 인젝션 경유 조회) 평가 필요.

## 4. 검증 (✅ 완료 · `tests/test_mcp_server.py` 15개)
- ✅ `tools/list` = 읽기 6도구 정확 노출·writeback 불변식(부작용 도구 0).
- ✅ 전송 인증: 무키→401·무효키→401·미설정→503·Bearer 수용.
- ✅ PHI 도구 admin 게이트: api-key만→`isError` FORBIDDEN(5도구 파라미터라이즈).
- ✅ PHI 가드: `fhir_search` 식별자열 인자→`PHI_SUSPECTED`.
- ✅ 위임+표식: 서비스 함수 monkeypatch→`{data,meta}` via=mcp·원 meta 보존·What-if 인자 전달.
- ✅ 코호트=api-key만(비PHI) 통과.
- ✅ 무회귀: flag off 기본 → `/mcp` 미마운트(404). 634 passed·ruff.
- ✅ 실앱 E2E 스모크: `MCP_ENABLED=true`로 `twin.main.app` 부팅→`/mcp` 6도구·무키 401·`GET /` liveness 무영향.

## 5. 배포 (gated)
flag off 기본 → 미설정 무영향. 사용 시 ops가 `MCP_ENABLED=true`(+ 필요시 `MCP_ALLOWED_HOSTS`) → `/mcp` 마운트. **채택 잔여 게이트**: ① `mcp` 전이 의존 CVE 스캔(cryptography·pyjwt 등, pip-audit/trivy) ② 신뢰경계 리뷰 사인오프 ③ 프로덕션 배포 검증.

## 6. 변경 파일(구현)
- 신규: `twin/mcp_server.py`, `tests/test_mcp_server.py`, 본 문서.
- 수정: `twin/config.py`(`mcp_enabled`·`mcp_dns_rebinding_protection`·`mcp_allowed_hosts`)·`twin/main.py`(마운트+lifespan)·`requirements.txt`(`mcp==1.28.1` + `pydantic 2.10.4→2.11.10`)·`docs/05-regulatory/soup-requirements.md`(SOUP-19).
- 마이그레이션: 없음(기존 읽기 로직 재사용).

### 6.1 배포 의존성 이슈·해소 (2026-07-04)
- **빌드 충돌**: 최초 배포 시 twin-api Docker 빌드(py3.12) 실패 — `mcp 1.28.1`이 py3.12서 `pydantic>=2.11` 요구하나 프로젝트 핀 `pydantic==2.10.4`. (로컬 venv=py3.14라 마커 조건 달라 미검출 → **로컬 검증의 py버전 갭**.)
- **조사**: `mcp==1.12.4`가 pydantic 2.10.4 호환 최대치나 **유니온 타입 인자(`float|None`) `issubclass` 버그**(신형서 수정)로 사용 불가 → 중간 호환 버전 부재.
- **해소**: `pydantic 2.11.10` 범프 + `mcp 1.28.1` 유지. **prod 동등(py3.12·핀) 전체 스위트 무회귀 실증**(신규 실패 0 — 유일 실패는 git 미추적 유령 파일 `test_drug_norm.py`, rsync `--delete` 부재로 VM 잔존·런타임 이미지 미포함).
- **교훈**: 로컬 검증 py버전을 prod(3.12)와 일치시켜야 마커 조건부 의존을 조기 검출. rsync `--delete` 부재로 VM 테스트 디렉터리에 stale 누적(런타임 무영향이나 컨테이너 pytest 오탐).

## 7. 결정 이력·잔여
1. ✅ 전송: in-process 마운트(경로 A 변형) 채택 — §2.1.
2. ✅ 도구 세트 v1 = 6종. **v2(v1.20.1) = 읽기 6종 추가**(handoff·clinical·labs·drug_check·narrative_ask·worklist, 총 12종). **v3(v1.20.2) = writeback 3종**(risk·sbar·soap) — `mcp_writeback_enabled` off 기본(미등록)·`confirm` 인간 확인 루프·per-user SMART 세션 필수. **프로덕션 flag off**(활성화=governance 사인오프 후).
3. 🟡 잔여: 전이 의존 CVE 스캔·신뢰경계 리뷰 사인오프·프로덕션 배포(§5). SBOM 전이 의존 반영은 후속(현 SOUP-19 KA에 명시).
