# 아키텍처 불변식 §7 감사 — 베이스라인 스냅샷

> 대상: `docs/02-design/architecture-invariants.md` §7 감사 절차를 twin 코드베이스에 실행한 결과.
> 시점: 2026-07-15 · **개발 환경 스냅샷**(config 공개 `*.example.org` 도메인은 개발용·운영 시 재설정 예정).
> 방법: 10개 INV를 4개 클러스터로 병렬 정적 감사, 판정마다 파일:라인 근거. 추측 금지(근거 없으면 BOUNDARY-UNCLEAR).
> 정합: 검토 보고서 `architecture-invariants-review.report.md`(§7 프로덕션 세팅 체크리스트 P1~P8).

---

## 0. 종합 판정

**베이스라인 시점(감사): FAIL** — 문서 판정 규칙(BLOCKER 위반 1건 이상 → FAIL)에 따라 **INV-TEL-01(BLOCKER) FAIL 1건**으로 전체 FAIL.

> **✅ 해소 후속(v1.20.43·2026-07-15)**: 유일 BLOCKER였던 INV-TEL-01을 **로그 PHI 스크러버**(`twin/log_scrub.py`)로 해소 → **현재 BLOCKER 0건, 전체 PASS(잔여 WARN 3종)**. access log를 끄지 않고(관찰성 유지) 식별자만 `<redacted>` 마스킹. 상세는 아래 §2 INV-TEL-01 행·§3 참조. 본 §0~§6 표는 **감사 시점(pre-fix) 스냅샷**을 보존하며, 해소는 각 항목에 주석으로 표기한다.

FAIL의 실체는 "uvicorn 기본 access log에 환자 식별자(FHIR 가명 ID)가 URL path로 남을 수 있음"이라는 **운영 설정성 결함**이며, 이름/MRN 유출이나 아키텍처 구조 결함이 아니었다. 나머지 BLOCKER 불변식은 전부 PASS 또는 N/A다.

| 판정 분포 | 개수 | 불변식 |
|---|---|---|
| PASS | 3 | INV-PHI-01 · INV-PHI-02 · INV-AVAIL-01 |
| PASS/WARN | 1 | INV-PHI-03 |
| WARN | 2 | INV-NET-01 · INV-AUDIT-01 |
| **FAIL(BLOCKER)** | 1 | **INV-TEL-01** |
| N/A(근거 있음) | 2 | INV-NET-02 · INV-BIO-01 |
| PASS(+조건부 UNCLEAR) | 1 | INV-TENANT-01 |

---

## 1. 티어 식별 (선행)

**twin에는 문서가 전제하는 별도 "클라우드 컨트롤 플레인"이 코드상 실재하지 않는다.** 전 스택이 단일 온프렘 VM에 Docker Compose로 배포되는 단일 데이터 플레인이고, 유일한 클라우드 요소는 앞단 Cloudflare 엣지(TLS·DNS 프록시)뿐이다.

- `deploy/deploy.sh:6` — 배포 타깃이 단일 VM(`deploy@198.51.100.73`), 별도 클라우드 배포 경로 없음.
- `docker-compose.yml`(twin-api/web/pulse-poc가 `127.0.0.1:`에만 바인딩) — 외부 미노출, 로컬 nginx 뒤에만 존재.
- `deploy/nginx-twin.conf:31` — Cloudflare `twin.example.org` → 오리진 `proxy_pass http://127.0.0.1:3500`(같은 VM). 엣지는 리버스 프록시일 뿐 애플리케이션/PHI 티어 아님.
- HIS·AI 접근도 온프렘(`config.py:38-42`, `host.docker.internal`).

**함의**: INV-PHI-01·INV-TENANT-01처럼 "클라우드 티어의 PHI 처리"를 겨냥한 불변식은 대상 티어 자체가 없어 자명 PASS/N-A다. 이 스냅샷은 문서 문언을 따르되, 실질 리스크는 §4의 재앵커 관점(in-boundary vs out-of-boundary)에서 해석한다.

---

## 2. 판정 표 (문서 §7 형식)

| INV-ID | 판정 | 근거(파일:라인) | 위반/특이 상세 | 수정 제안 |
|---|---|---|---|---|
| **INV-PHI-01** PHI 클라우드 미처리 | **PASS**(≈N/A) | `deploy.sh:6`·`docker-compose.yml`(클라우드 서비스 정의 없음)·`config.py:38-42`(EMR/DB 전부 온프렘)·`models.py:26-49,69-86`(PHI 미저장·파생만)·시크릿 `.env`만(`deploy.sh:22` rsync `--exclude .env*`) | 클라우드 배포 코드 자체 부재로 위반 대상 없음 | 없음 |
| **INV-PHI-02** CSR+로컬 BFF만 | **PASS** | `app/patient/[id]/chart/page.tsx:1`(`"use client"`)·`:21`(api=상대경로 `/api/twin`)·`app/api/twin/[...path]/route.ts:6`(BFF→`http://twin-api:8200`)·`app/patient/[id]/page.tsx:6`(서버 컴포넌트는 redirect만·PHI fetch 없음)·`getServerSideProps` 0건 | SSR PHI fetch 없음. 클라이언트 PHI fetch는 동일 출처 로컬 BFF 경유 | 없음 |
| **INV-PHI-03** 추론 I/O 온프렘 고정 | **PASS / WARN** | 단일 `clients/ai.py`(base=`ai_base_url` 하나)·LLM/생리 페이로드 비식별(`patients.py:1123` name 제외·`_PHI_ID_RE` 차단 `:1228`·`clients/ai.py:241` name/mrn 400)·장기메시 입력=비식별 NIfTI 서명URL(`imaging_stage.py:199-223`) | **WARN**: organ-mesh/cardiac-ep **출력 glTF**가 클라우드 객체스토리지 presigned 경유(`config.py:187` wasabisys/amazonaws/r2·`imaging.py:141` 스트리밍 프록시). 비식별 지오메트리이나 경계 이탈 | 운영 시 메시 스토리지를 원내(MinIO 등)로 지정·`mesh_url_allow_hosts` 공용 클라우드 호스트 제거 → **P1** |
| **INV-NET-01** 상향은 가명/집계만 | ~~WARN~~ → **✅ HARDENED(v1.20.44)** | W.Channel(`wchannel.py:41` 집계만)·레거시 webhook(`worker.py:112-115`)·HIS writeback(`writeback.py:143` per-user SMART) = PASS. **감사 시점**: Apprise 디스패치가 `alert.message` 원문 전송(`alert_dispatch.py:92`)→가명 `patientRef`(`alerts.py:132,201`) 포함 | (해소 전) 채널 URL이 클라우드 SaaS면 가명 참조 상향·타 경로와 비일관 | **해소(P4)**: `_safe_text`가 `scrub()` 적용(`alert_dispatch.py`)→`Patient/{id}`·UUID 마스킹, 전 채널 식별자-free 통일. 심각도·유형·위험수치 유지. 회귀 `test_alert_dispatch.py::test_safe_text_scrubs_patient_ref`. (잔여: `_channel_url` 원내 allow-list = 운영 세팅 **P1**) |
| **INV-NET-02** 모델 하향·데이터 상향 안 함 | **N/A**(근거) | 모델 아티팩트 배포/수신/검증 파이프라인 부재(weight/checksum/onnx/gguf/safetensors 검색=위험모델 계수 상수뿐)·twin은 원내 AI를 HTTP 소비만(`clients/ai.py`) | 모델 유통 자체가 없어 서명 게이트 대상 없음 | 향후 온디바이스 모델 도입 시 서명·체크섬 게이트 |
| **INV-TEL-01** 로그 PHI 스크러빙 | ~~FAIL(BLOCKER)~~ → **✅ RESOLVED(v1.20.43)** | 앱 로깅·예외핸들러·`/metrics`(`metrics.py:26-122` 집계만)는 깨끗. **감사 시점**: 환자ID가 URL path(`patients.py:205` 외 40+ 라우트) + uvicorn 기본 access log 활성(`Dockerfile:27`·`docker-compose.yml:50`)·스크러버 부재 | (해소 전) stdout/Docker json-file 로그에 `GET /api/v1/patients/<실ID>/clinical` 형태로 식별자 유출·`errors.py:18` 하류 예외 무스크럽 | **해소**: `twin/log_scrub.py`(신규) — `uvicorn.access` args[2] path 스크럽 + `twin`/`uvicorn.error` 메시지 스크럽(`/patients/·/ward/·Patient/·UUID·DICOM-UID`→`<redacted>`), `main.py` lifespan에서 `install_log_scrubbers()`, `errors.py`는 타입+스크럽 메시지만. 회귀 `test_log_scrub.py`(+7). access log 유지(관찰성). → **P4 완료** |
| **INV-AVAIL-01** 클라우드 비하드의존 | **PASS** | 전 페이지 client-render(`layout.tsx`·`chart/page.tsx:1`)·로컬 HMAC 세션+비번 폴백(`middleware.ts:12-46`·`login/route.ts:16-33`)·로컬 순수 위험계산(`risk/*.py`)·카드 error→`return null`(`AfibRiskCard.tsx:34` 등)·**HIS·AI 양측 서킷브레이커**(`circuit.py`·`his.py:82`·`ai.py::_request`) | ~~WARN: AI 클라이언트 서킷 미배선~~ → **✅ 해소(P5·v1.20.49)** | ~~`circuit.KNOWN_CIRCUITS`에 `"ai"` 추가·breaker 래핑~~ → **완료**: `KNOWN_CIRCUITS=("his","ai")`·`_request` 단일 진입점(23 호출부 경유)·4xx 미트립·ping 미경유·`test_resilience` AI 실패주입 7건. read 타임아웃 단축은 vision/mesh 장시간 호출 정당성으로 미적용(엔드포인트별 분리 시 재검토) |
| **INV-BIO-01** 성문 격리·동의 | **N/A**(근거) | voice/voiceprint/biometric/성문/getUserMedia/MediaRecorder 전수 검색=취득 코드 0건. 매칭분은 ACVPU "Voice"(`news2.py:10`)·"음성(negative)"(`wells.py:41`)뿐 | 성문/음성 취득 기능 부재 | 향후 음성 받아쓰기/성문 도입 시 재평가 |
| **INV-AUDIT-01** 경계·접근 감사(WARN급) | ~~WARN~~ → **✅ HARDENED(v1.20.44)** | 커버리지 우수: `audit.py:58-94` DBAuditHandler·40+ 지점·ATNA 포맷터(`audit.py:116`) | **감사 시점**: `audit_logs` 가변 테이블(`models.py:74`)·append-only 미강제 | **해소(P6)**: Alembic `0005_audit_append_only`(Postgres 트리거 `audit_logs_append_only`가 UPDATE/DELETE 거부·앱은 INSERT/SELECT만이라 무회귀·sqlite는 no-op 가드). DB 계정/DBA 직접 변조 차단. (잔여: best-effort 적재 유실은 `twin_audit_persist_failures_total` 메트릭으로 관측·외부 SIEM 포워딩은 운영 항목) |
| **INV-TENANT-01** 컨트롤 플레인 테넌트 PHI 미보유 | **PASS**(+조건부 UNCLEAR) | 실질 단일테넌트(`models.py:31` `tenant_id default="hospital-run"`)·단일 VM·컨트롤 플레인 PHI 테이블 부재(`models.py:26-95` 파생/운영 메타만) | **BOUNDARY-UNCLEAR**: 멀티테넌트 확장 시 라우터/쿼리 레벨 tenant 스코프 강제 여부 미확정(현재 단일 기본값이라 실 위험 없음) | 멀티테넌트 전환 시 세션 유래 tenant 필터 서버측 강제·교차접근 테스트 → **P7 인접** |

---

## 3. BLOCKER 위반 목록

1. ~~**INV-TEL-01 — 환자 식별자 access log 유출**~~ → **✅ 해소(v1.20.43)** (`patients.py:205`+40여 라우트 · `Dockerfile:27` · `docker-compose.yml:50` · `errors.py:18`).
   - 성격: 운영 설정성(uvicorn access log). 유출 대상은 FHIR 가명 ID(이름/MRN 아님)이나 문서 PHI 정의상 "식별자 포함 로그"=PHI → BLOCKER였음.
   - **해소**: access log path 마스킹 필터(`twin/log_scrub.py`·`install_log_scrubbers()`) + `errors.py` 스크럽 적용. access log는 유지(관찰성). 회귀 테스트 `test_log_scrub.py`.
   - **결과: 현재 BLOCKER 0건.**

---

## 4. 실질 리스크(재앵커 관점) — out-of-boundary로 나가는 3경로

문서 문언상 PASS/WARN이라도, **경계 밖(클라우드/서드파티)으로 데이터가 실제로 나가는 경로**만 추리면 운영 전환 시 처리할 핵심은 다음 3건이다(전부 §7 P-체크리스트에 매핑):

1. **organ-mesh/cardiac-ep 출력 glTF → 클라우드 객체스토리지 presigned**(INV-PHI-03 WARN·`config.py:187`·`imaging.py:141`) → **P1**. 비식별 지오메트리지만 CT 파생 추론출력이 경계 밖 스토리지 경유. **운영 세팅 항목(잔여)** — 원내 객체스토리지 지정 + allow-list에서 공용 클라우드 제거는 운영 도메인/네트워크 확정 시.
2. ~~Apprise 알림 message 원문 → 클라우드 채널 가능~~ → **✅ 해소(v1.20.44·P4)**: message가 `scrub()`로 식별자 마스킹돼 전 채널 식별자-free. (채널 URL allow-list는 운영 P1 잔여)
3. ~~access log 식별자 → Docker/수집기 로그~~ → **✅ 해소(v1.20.43·P4)**: `log_scrub.py` 스크러버.

**견고성·거버넌스**: ~~INV-AUDIT-01 불변성~~ → **✅ 해소(v1.20.44·P6)** append-only 트리거. ~~INV-AVAIL-01 AI 서킷(P5)~~ → **✅ 해소(v1.20.49)**.

**요약**: 감사 시점 대비 코드로 착수 가능했던 항목(P4 access log·P4 Apprise·P6 audit 불변성)은 전부 해소. **잔여 = 운영 세팅 의존(P1 전송 경로·mesh 스토리지·채널 allow-list·P2 Cloudflare)뿐**(~~P5 AI 서킷~~ → ✅ v1.20.49 해소).

---

## 5. 사람 결정 필요(에이전트 판정 보류)

1. **가명 식별자(Patient/{id})의 반출 허용 여부**: 문서는 "가명/집계만" 허용. Apprise·access log의 가명 참조가 개인정보보호법 가명처리 적정성상 반출 가능한지는 법무 판단(문서 §9-3).
2. **access log 보존 정책·수집기 경계**: Docker json-file 로그가 어디로 포워딩되는지(운영 로깅 스택 미확정)에 따라 INV-TEL-01의 실 영향 등급이 갈림.
3. **감사 불변성 등급**: INV-AUDIT-01을 규제 준거(IEC 62304/ATNA)상 BLOCKER로 승격할지(문서 원본은 WARN).
4. **멀티테넌트 계획 유무**: INV-TENANT-01 BOUNDARY-UNCLEAR는 멀티테넌트 전환을 실제로 할 때만 유효.

---

## 6. CI 자동화 가능 vs 수동 검토

| 자동화 가능(ripgrep/AST 게이트) | 수동/설정 검토 |
|---|---|
| INV-TEL-01: 무필터 바디 로깅 패턴·`--no-access-log` 부재·`str(e)` 로깅 grep | INV-PHI-03/NET-01: 페이로드 실제 내용의 PHI 포함 여부(의미 분석) |
| INV-NET-02: 모델 아티팩트/서명 게이트 존재 | INV-AVAIL-01: degradation 실제 동작(장애 주입 테스트) |
| INV-BIO-01: voice/biometric API 사용 grep | INV-AUDIT-01: DB 레벨 불변성(인프라 설정) |
| INV-PHI-02: `getServerSideProps`/SSR PHI fetch grep | 티어 식별·전송 경로(망/DNS 사실) |
| INV-NET-01: `_channel_url` allow-list·message 마스킹 존재 | 가명 반출 적정성(법무) |

---

## 7. 결론

- **구조는 건전**: 단일 온프렘·PHI 미저장·로컬 BFF·client-render·로컬 폴백·광범위 감사 등 문서 정신의 핵심을 이미 충족(BLOCKER 5종 중 4종 PASS/N-A).
- **유일 BLOCKER(INV-TEL-01) 해소 완료(v1.20.43)**: access log 스크러버로 식별자 마스킹 → **BLOCKER 0건**.
- **코드로 착수 가능했던 WARN 해소 완료(v1.20.44)**: INV-NET-01 Apprise message 스크럽(P4)·INV-AUDIT-01 append-only 트리거(P6). → **현재 전체 PASS, 잔여 WARN은 운영 세팅 의존(P1·P2) 및 non-blocking(P5 AI 서킷)뿐.**
- **P5(AI 클라이언트 서킷브레이커) ✅ 해소(v1.20.49)**: `ai.py::_request` 단일 진입점으로 23 호출부를 서킷 경유(`breaker("ai")`)·`KNOWN_CIRCUITS` 등재·4xx 미트립·ping 미경유. 우려했던 "15+ 지점 리팩터"는 단일 헬퍼 도입으로 해소(각 호출은 `_client.post`→`_request` 1:1 치환). read 타임아웃 단축만 미적용(vision/mesh 장시간 호출 정당·엔드포인트별 분리 시 재검토).
- **운영 전환 전 닫을 실질 경계 이탈 3건**(§4): 메시 클라우드 스토리지(P1)·Apprise message(P1/P4)·access log(P4). 전부 §7 P-체크리스트에 매핑됨.
- 이 스냅샷을 **베이스라인**으로 고정하고, 운영 전환 시점에 동일 감사를 재실행해 회귀/개선을 대조한다.

*본 감사는 개발 환경 정적 스냅샷이며, 규제 적합성의 최종 판단을 대체하지 않는다.*
