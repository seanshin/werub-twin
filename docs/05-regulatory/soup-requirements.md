# SOUP 기능/성능 요구 명세 (IEC 62304 §8.1.2 상세)

> 작성: 2026-06-21 · 갱신: 2026-06-27(SOUP-18 Pulse) · 2026-07-21(**§6 외부 LLM 파운데이션 모델 SOUP-L1~L3 신설** — 1차 소스 카드 원장) · 범위: 트윈 런타임 SOUP 17개 + 외부 컨테이너 엔진 SOUP-18(POC) + 외부 LLM 모델 SOUP-L1~L3(원격 소비). [SOUP 인벤토리](../03-analysis/soup-inventory.analysis.md)의 "용도·위험"을 **검증 가능한 기능요구·성능요구·이상모니터 절차**로 격상.
> IEC 62304 §8.1.2: 각 SOUP의 ①기능요구 ②성능요구(있을 경우) ③시스템 하드웨어/소프트웨어 요구 ④알려진 이상 모니터링을 문서화.

## 명세 양식
각 SOUP: **FR**(기능요구)·**PR**(성능/리소스 요구)·**KA**(알려진 이상)·**MON**(이상 모니터 절차). 요구 충족은 [V&V 프로토콜](vnv-protocol.md)이 검증.

---

## 1. 네트워크 직접 노출 (최고 위험)

### SOUP-01 starlette 1.3.1 (BSD-3-Clause)
- **FR**: ASGI 라우팅·멀티파트 파싱을 정확히 처리. 잘못된 요청은 4xx로 graceful 반환(프로세스 비충돌).
- **PR**: 멀티파트 업로드가 메모리 폭주(DoS) 없이 처리. 영상 스테이징 NIfTI(수십 MB) 스트리밍 수용.
- **KA**: 0.41.3 7개 CVE(멀티파트 DoS 등) → **1.3.1에서 fix**. 현 핀=해소 버전.
- **MON**: CI `pip-audit -r requirements.txt`(신규 CVE red). 핀 변경 시 280+ 테스트 호환 게이트.

### SOUP-02 fastapi 0.137.1 (MIT)
- **FR**: 입출력 Pydantic 검증·OpenAPI 생성·의존성 주입. 스키마 위반 입력은 422.
- **PR**: 요청당 검증 오버헤드가 라우터 SLA(서킷 타임아웃 내) 무위협.
- **KA**: starlette 의존 — 동반 0.115.6→0.137.1 상향(호환 검증됨).
- **MON**: pip-audit·테스트 게이트. OpenAPI 스냅샷 회귀(라우터 추가 시).

### SOUP-03 uvicorn[standard] 0.34.0 (BSD-3-Clause)
- **FR**: ASGI 서버 — 워커 프로세스·graceful shutdown.
- **PR**: gthread 워커가 비동기 다운로드(영상) 중 블로킹 없이 서빙.
- **KA**: 스캔상 critical 미보고.
- **MON**: 내부 바인딩(127.0.0.1)·nginx 앞단 노출 제한. pip-audit.

### SOUP-04 httpx 0.28.1 (BSD-3-Clause)
- **FR**: HIS·AI·Orthanc 외부 HTTP 호출. 타임아웃·연결 재사용.
- **PR**: 모든 호출에 타임아웃 강제 — 무한 매달림 0(S5 회복탄력성).
- **KA**: —
- **MON**: 서킷브레이커(`circuit.py`) 상태 메트릭(Prometheus `twin_circuit_open`). `test_resilience.py`.

### SOUP-05 pydantic 2.10.4 (MIT)
- **FR**: 요청/응답/설정 스키마 검증. 타입·범위·필수 강제.
- **PR**: V2 러스트 코어 — 검증 지연 무시 가능.
- **KA**: V2 안정. ConfigDict 현대화 완료(v1.13.0).
- **MON**: 테스트 게이트. deprecation 경고 ruff/CI.

---

## 2. 데이터·영속 (PHI 경계)

### SOUP-06 SQLAlchemy 2.0.36 (MIT)
- **FR**: ORM CRUD — 파생 트윈 상태·감사로그(PHI 미저장, 참조만).
- **PR**: 인제스트·집계 쿼리가 워커 잡 주기 내 완료.
- **KA**: SQL 주입 → 파라미터 바인딩으로 통제(원시 문자열 쿼리 금지).
- **MON**: ORM·바인딩 강제(코드리뷰). `test_ops_ingest.py`(no_phi 단언).

### SOUP-07 psycopg[binary] 3.2.3 (LGPL-3.0-only)
- **FR**: Postgres 연결 드라이버.
- **PR**: 연결 풀이 동시 요청·워커 잡 부하 수용.
- **KA**: LGPL — 동적 링크(드라이버), 코드 공개 의무 무유발(SBOM §3).
- **MON**: 내부망 DB(외부 비노출). pip-audit.

### SOUP-08 alembic 1.14.0 (MIT)
- **FR**: DB 스키마 마이그레이션 — 기동 시 `upgrade head` 자동.
- **PR**: 마이그레이션이 배포 기동 시간 내 완료.
- **KA**: 스키마 변경 위험 → 라운드트립(up/down) 검증.
- **MON**: CI alembic 라운드트립 게이트. 현 헤드=0004.

### SOUP-09 redis 5.2.1 (MIT)
- **FR**: 캐시(forecast·predict)·잡큐(영상)·SSE 버전키·SMART 토큰 공유.
- **PR**: 캐시/큐 지연이 SSE 2s 감지·rate-limit 회피 요구 충족. TTL 만료 정확.
- **KA**: —
- **MON**: 내부망·TTL 강제. 잡 상태 폴링 로깅.

### SOUP-10 pydantic-settings 2.7.1 (MIT)
- **FR**: .env 설정 로드(비밀 포함). 누락 필수 설정 기동 실패.
- **PR**: 기동 1회 로드(런타임 오버헤드 0).
- **KA**: 비밀=.env(메모리·로그 미저장 불변식).
- **MON**: .env 게이트·비밀 로깅 금지(코드리뷰).

---

## 3. 임상·연산 (출력 정확성 — 최우선 검증)

### SOUP-11 numpy 2.2.1 (BSD-3-Clause)
- **FR**: forecast(HW)·prognostic(calibration/Harrell C/Brier)·drift(PSI)·위험엔진 수치 연산.
- **PR**: 퇴화 입력(영/평탄/램프)에서 NaN/Inf/크래시 0 — 유한 출력 보장.
- **KA**: 부동소수 수치 안정성(0나눗셈·언더플로).
- **MON**: `test_numerical_robustness.py`(10)·`test_forecast.py`. 폴백·"축적중" 정직표기.

### SOUP-12 simpy 4.1.1 (MIT)
- **FR**: DES 시뮬(운영 트윈·시나리오 — or_capacity·er_surge·ward_transfer).
- **PR**: horizon/arrival 입력 상한으로 이벤트 폭주 차단(유한 종료 보장).
- **KA**: 상한 미설정 시 무한 이벤트 폭주 이력 → 입력 상한 하드닝.
- **MON**: 입력 상한 검증(H1). 시나리오 테스트.

### SOUP-13 neurokit2 0.2.13 (MIT)
- **FR**: 0D 아바타 생리 ECG/PPG·R3 12-lead ECG 합성.
- **PR**: 워커 한정 lazy import(API 프로세스 메모리 무점유). 생성 지연이 폴링 수용범위.
- **KA**: scipy 의존(0.2.13서 `signal.daub` 제거·numpy2 호환).
- **MON**: 워커 한정 import 격리. cardiac-ep E2E(`test_cardiac_ep.py`).

### SOUP-14 ortools 9.11.4210 (Apache-2.0)
- **FR**: OR-Tools CP-SAT — OR 스케줄 최적화(`sched/or_schedule.py`).
- **PR**: 모델 크기 상한으로 솔버 시간 바운드(워커 잡 내 done). 워커 한정.
- **KA**: **protobuf 전이 의존**(CVE-2025-4565·2026-0994) → 비신뢰 입력 미파싱·저위험 수용(SBOM vulnerabilities). 상향 시 해소.
- **MON**: pip-audit `--ignore-vuln`(명시 제외·신규는 게이트). 모델크기 상한(H2). 라이브 잡 done 확인.

### SOUP-15 dicom2nifti 2.6.1 (MIT)
- **FR**: DICOM 시리즈→NIfTI(영상 메시 스테이징 입력).
- **PR**: 변환 메모리 피크가 컨테이너 한도(768m) 내 — OOM-kill 0.
- **KA**: 전 슬라이스 동시로드 OOM 이력 → **lean 경로**(`_lean_convert` 슬라이스 스트리밍·복셀 예산)로 대체(dicom2nifti 직접 미사용 경로 우선).
- **MON**: 변환 피크 메모리 로깅(피크 393/768m 실측). OOMKilled 플래그 감시.

---

## 4. 운영

### SOUP-16 APScheduler 3.11.0 (MIT)
- **FR**: 워커 잡 스케줄(인제스트·forecast 15분·drift 일1회·브리핑 cron·에스컬레이션 1분).
- **PR**: 잡 중첩 방지·주기 준수. 잡 예외가 스케줄러 비중단.
- **KA**: —
- **MON**: enabled 플래그·예외격리(잡 실패 로깅, 스케줄러 생존). 잡 실행 로그.

### SOUP-17 apprise 1.9.3 (BSD-2-Clause)
- **FR**: 알림 다채널 전송(규칙 라우팅·에스컬레이션). 규칙 0개 시 기존 webhook 폴백.
- **PR**: 전송 실패가 알림 파이프라인 비중단(best-effort).
- **KA**: URL deref 비밀 누출 위험 → `TWIN_CH_` 접두 한정·스킴 검증으로 차단.
- **MON**: 채널 deref URL 스킴/접두 검증(M4). 발송결과 로깅.

### SOUP-19 mcp 1.28.1 (MIT)
- **공급자/배포**: Anthropic·modelcontextprotocol/python-sdk (PyPI `mcp`). 전이 의존 신규 유입: pyjwt·cryptography·sse-starlette·httpx-sse·jsonschema·python-multipart·attrs·referencing·rpds-py·pycparser·cffi → SBOM 갱신 대상.
- **용도/위험등급**: 기존 트윈 **읽기 표면**(위험투영·NEWS2·개요·코호트·FHIR 조회)을 Model Context Protocol 도구로 노출하는 **인터페이스 어댑터**. 새 추론/임상 출력 산출 없음(위임만) → §2 인프라 등급. 진단기기 아님.
- **FR**: MCP streamable-HTTP(stateless·JSON-RPC) 서버가 6개 읽기 전용 도구를 노출, 각 도구는 기존 서비스 함수를 직접 호출(HTTP 재진입·로직 복제 없음)하고 `{data,meta}`(via=mcp)를 반환. `mcp_enabled` off 기본 → `/mcp` 미마운트(무영향).
- **PR**: 마운트는 flag on일 때만(off 시 앱 표면·성능 무변화, `test_default_app_does_not_mount_mcp`). 세션 무상태 → 요청 독립. 도구는 기존 엔드포인트와 동일 비용(위임).
- **KA**:
  - **신뢰경계(핵심)**: LLM 클라이언트에 도구=능력 노출 → fail-closed 다층 게이트. 전송 api-key(`twin_api_key` 재사용·미설정 503·무효 401) → PHI 도구는 admin(`X-Twin-Role`) 추가 → 자유텍스트 인자 PHI 가드(`_PHI_ID_RE`).
  - **읽기 전용 불변식**: writeback/부작용 도구 0(테스트로 강제). PHI 트윈 저장 없음(FHIR passthrough 일시·미영속, `stored:False`).
  - DNS 리바인딩 보호 기본 ON(`mcp_allowed_hosts` allowlist). 기본 내부 전용.
  - 전이 의존(cryptography 등) → 트윈 SBOM/CVE 스캔(pip-audit) 범위 확장 필요.
- **MON**:
  - 도구 호출 **전건** 감사 — `PHI_ACCESS ... endpoint=mcp:<tool>` 형식(PHI=`resource=Patient/<id>`·코호트=`resource=Cohort(non-PHI-aggregate)`) → `DBAuditHandler`가 `audit_logs` 영속. prod 실증.
  - flag off 기본 + 버전 핀(`mcp==1.28.1`) — 변경 시 재검증(신뢰경계·전이 CVE).
  - 채택 게이트: 전이 의존 CVE 스캔·신뢰경계 리뷰 사인오프([[project-status]] mcp-fhir-server.plan §5).

### SOUP-20 fhir.resources 8.3.0 (BSD-3-Clause)
- **공급자/배포**: nazrulworld (PyPI `fhir.resources`) + 전이 의존 **`fhir_core` 1.1.10(명시 핀·2026-07-30)**. pydantic v2 기반(`<3.0,>=2.7.4` — 트윈 핀 2.11.10 충족, prod py3.12 해소 실증).
- **⚠️ 전이 의존 명시 핀 근거(2026-07-30·CI 실측)**: `fhir.resources 8.3.0`은 `fhir_core`를 핀하지 않아 환경마다 다른 버전으로 해소된다. `fhir_core 1.1.9`는 `from annotated_types import SLOTS`를 수행하는데 **`annotated_types 0.8.0`이 `SLOTS`를 제거**해 `ImportError` → `_validate_fhir`의 ImportError soft-skip 경로가 타면서 **안전 게이트가 로그 경고만 남기고 조용히 무력화**된다(CI 러너에서 실제 발생·재현 확인). 1.1.10이 `SLOTS`를 자체 정의해 해소. → `requirements.txt`에 `fhir_core==1.1.10` 명시 핀. **교훈: 안전 게이트를 구성하는 SOUP의 전이 의존은 상위 패키지가 핀하지 않으면 직접 핀한다**(soft-skip 설계와 결합하면 무력화가 조용해진다).
- **용도/위험등급**: HIS FHIR **writeback POST 전 리소스 R4B 구조 검증**(누락 필수필드·타입 오류 차단). 임상 출력 산출 없음 — 기존 트윈 산출 리소스의 **안전 게이트**(§2 인프라 등급, 진단기기 아님).
- **FR**: `writeback.py::_validate_fhir(resource)`가 `resourceType`(RiskAssessment·DocumentReference)에 따라 R4B 모델로 `model_validate` — 실패 시 `WritebackError`로 POST 차단(fail-closed). 코드값 value-set 바인딩은 비강제(구조·필수 필드 중심).
- **PR**: 검증은 3개 write 함수(risk·sbar·soap)에서 POST 직전 1회. 검증기 미탑재(ImportError)는 soft-skip(경고 로그)하여 배포 이슈가 임상 write를 통째로 막지 않음.
- **KA**:
  - R4B 사용(v7+에서 표준 R4 서브패키지 제거) — RiskAssessment·DocumentReference는 R4↔R4B 동일 스키마라 HIS R4 대상 검증에 적합.
  - value-set 바인딩(코드 enum) 비강제 → 트윈 빌더는 status를 고정 유효상수(final·current)로 생성하므로 잔여 위험 낮음. 구조·필수·타입 오류가 주 방어 대상.
  - 전이 의존 `fhir_core` → 트윈 SBOM/CVE 스캔(pip-audit) 범위 포함.
- **MON**: 검증 실패는 `WritebackError`로 표면화(write 차단·감사 PHI_WRITE 미기록). 회귀 테스트(`test_write_blocks_post_on_invalid_resource`)가 fail-closed 배선 강제.

---

## 5. 외부 시뮬레이션 엔진 (컨테이너 SOUP — POC·조건부 채택)

> SOUP-01~17과 성격 상이: pip 런타임 의존이 아니라 **별도 컨테이너 엔진**(공식 `kitware/pulse` 이미지)을 HTTP로 소비. 현재 **POC·조건부 채택 단계**(미프로덕션) — [Pulse 통합 POC](../01-plan/pulse-physiology-poc-2026-06.md) §7.4. 프로덕션 편입은 §6 후속 게이트(실데이터 캘리브 검증·compose 편입·이미지 CVE 스캔) 선결.

### SOUP-18 Pulse Physiology Engine 4.3.1 (Apache-2.0)
- **공급자/배포**: Kitware Inc. · 이미지 `kitware/pulse:4.3.1`(엔진 빌드 해시 `143ad082`, ~1.4GB) + 래퍼(`services/pulse-poc/`: FastAPI/uvicorn/pandas 추가). 트윈은 내부 HTTP(`127.0.0.1:8300`)로만 소비 — 트윈 런타임에 C++/pip 의존 무유입.
- **용도/위험등급**: 비동기 **기전 생리 악화예측·치료 What-if**(NEWS2 예측형 격상). 임상 출력 산출 → §3과 동급 **최우선 검증**. 진단기기 아님 — 출력은 *조언적·전형환자 What-if*(환자별 정밀은 게이트).
- **FR**: 사전안정화 환자 state + 개입(출혈 등) + horizon 입력 → vitals 궤적(HR/MAP/SBP/RR/SpO₂/CO/혈액량) 산출. 출력은 생리학적으로 타당(문헌 검증)·결정적. 무효 state/개입은 4xx 반환(프로세스 비충돌). PHI 비영속(로그파일 비활성·요청 무상태).
- **PR**: sim wall-time이 horizon에 ~선형(~0.08s/sim-s; 600s sim≈50s) → **비동기 전용**(인터랙티브 비지원), horizon/severity 입력 상한으로 호출시간 바운드. 이미지 ~1.4GB가 VM 예산 내(HIS/PACS/AI 공존). **결정성: 동일 입력→바이트 동일 출력**(검증됨, V&V 재현성).
- **KA**:
  - 베이스 이미지 Python 3.9.2·구 pip 20.3.4·**pandas 미동봉**(import 체인 engine→plots→pandas) → 래퍼에서 설치(고정).
  - **환자 특이성 미검증**: 데모 state=전형환자. 임의 측정 vitals 재현은 역문제(insult 튜닝, POC §4.1) — 단조 매핑=가망이나 **실환자 vitals 대조 미완** → 출력은 전형환자 What-if로 한정.
  - **컨테이너 의존 표면이 트윈 SBOM 미포함**(C++ 엔진+전이 의존) → 이미지 자체 SBOM/CVE 스캔 별도 필요(pip-audit 미적용 영역).
  - 장기 horizon 런타임(서브초 아님) → 인터랙티브 용도 미지원.
- **MON**:
  - 내부 전용 바인딩(127.0.0.1·외부 발행 포트 0) — 관리형 compose 편입 시 `test_compose_isolation` 통과 강제([[twin-trust-boundary]]).
  - 엔진 버전/해시 핀(`pulse-4.3.1-143ad082`) `/health` 노출 — 버전 변경 시 재검증(결정성·문헌범위).
  - 컨테이너 이미지 CVE 스캔(trivy/grype, kitware/pulse + 래퍼 의존) — pip-audit 미커버분 보완. **실증(2026-06-27)**: trivy로 baseline CRITICAL 36/HIGH 997 → 래퍼 `apt-get upgrade` 하드닝으로 **13/384 저감**(fixed 23 CRIT 전량 제거·엔진 정상). 잔여 13 CRIT=Debian 미패치 → 격리 완화. **CI 자동화 완료**: `.github/workflows/ci.yml` `pulse-image-scan` 잡(pulse-poc 변경 시 trivy `--ignore-unfixed` fixable CRITICAL 게이트 — 하드닝 회귀 차단).
  - horizon/severity 입력 상한·PHI 비영속 단언. 채택은 POC §7.4 게이트(SOUP 자격·실데이터 캘리브·compose) 충족 조건.

---

## 6. 외부 LLM 파운데이션 모델 (원격 SOUP — 신청서 §12 부분품·1차 소스 원장)

> SOUP-18과도 성격 상이: 트윈 런타임/컨테이너에 **미탑재**. AI 서버(WeRU.B·`example.org/ollama`)가 서빙하는 공개 파운데이션 모델을 HTTP(`/v1/chat/completions`·model 명시 고정)로만 소비. 트윈은 **가중치·학습데이터 미보유** → SOUP 중 신뢰도 근거가 가장 얇은 계층. 신청서 §12(부분품·구성요소) 기재 대상이며, **알려진 이상(KA)=개발사 카드의 사용 제한 경고**가 핵심.
>
> **★ 출처·정확성 원칙(중요)**: 아래 라이선스·경고 원문은 **HuggingFace 모델 카드 1차 소스 직접 확인**(WebFetch, 접근일 **2026-07-21**)으로 확정했다. AI 서버 회신(reply7)에 오귀속·기억 재구성 오류가 있었고(med42 Limitations를 meditron에 오귀속), 트윈이 **요약 인용을 거부하고 1차 소스로 재확정**하여 규제 문서 오인용을 차단했다. **인증 제출 전 각 카드 URL에서 최종 재대조**하고 접근일을 갱신한다(전달·캐시 손실 대비 — 원문 정확성은 항상 1차 소스에서 확정).

### SOUP-L1 Llama3-Med42-8B (라이선스: **llama3** — Llama 3 Community License Agreement)
- **공급자/식별**: M42 Health(m42-health). 서빙본 **8.0B**(`ollama show` 실측·70B 아님·digest `9605c7ec9e5d`). 카드: `https://huggingface.co/m42-health/Llama3-Med42-8B`.
- **용도/트윈 소비 경계**: 임상 서술 보조(요약·설명). **임상 위험 산출 비경유**(공표 계수·K-CVD preferred). 출력은 조언적·disclaimer 부착·인간 최종판단.
- **KA(개발사 카드 경고 원문·verbatim)**:
  - "This large language model is not yet ready for clinical use without further testing and validation. It should not be relied upon for making medical decisions or providing patient care."
  - "The Med42-v2 suite of models is not ready for real clinical use. Extensive human evaluation is undergoing as it is required to ensure safety."
  - "Do not rely on them for medical usage without rigorous safety testing."
  - **인구통계 구성 미공개**: 카드가 학습데이터 인구 분포를 공개하지 않음 → 상류 하위그룹 편향 검출 불가([FMEA F24](fmea-worksheet.md) D=4 근거).
- **MON**: 개발사 경고와 트윈 사용이 정합함을 확인(임상 판단 대체 아님·조언적). 상류 인구통계 미공개는 **트윈 자체 하위그룹 서술품질 측정**으로 검출도 확보(F24 조치 경로). digest 드리프트는 6h 라우팅 폴링 대조.

### SOUP-L2 meditron-7b (라이선스: **llama2**)
- **공급자/식별**: EPFL LLM Team(epfl-llm). 카드: `https://huggingface.co/epfl-llm/meditron-7b`. **서빙본 7B 확정**(AI 서버 reply9·digest `ad11a6250f54`).
- **용도/트윈 소비 경계**: SOUP-L1과 동일(서술 보조·위험산출 비경유·조언적).
- **KA(개발사 카드 경고 원문·verbatim)**:
  - "We recommend against deploying Meditron in medical applications without extensive use-case alignment, as well as additional testing, specifically including randomized controlled trials in real-world practice settings."
- **MON**: SOUP-L1과 동일. 상기 경고를 트윈이 **RCT 없는 배포 금지**로 해석 — 트윈은 진단기기 아님·조언적 서술로만 사용(임상 결정 비대체).

### SOUP-L3 Qwen2.5-7B-Instruct (라이선스: **apache-2.0**)
- **공급자/식별**: Alibaba Qwen. 카드: `https://huggingface.co/Qwen/Qwen2.5-7B-Instruct`. digest `845dbda0ea48`(트윈 `/v1` model 명시 고정·신청서 §12 기재값). **범용 모델**(의료 특화 아님).
- **용도/트윈 소비 경계**: 대화형 서술·요약. 의료 특화 아님 → 임상 주장 생성 경로 아님(근거는 서버 DB 검색·`confidence≥0.49` 게이트, R1/S2 확인).
- **KA**: 범용 모델의 사실성 한계(할루시네이션). 트윈은 근거를 **LLM 생성이 아닌 서버 검색 결과**로만 표시(v1.20.46 폴백 제거)·미검색 시 근거 미표시.
- **MON**: `confidence` 임계 게이트·출처 링크(S1)·digest 폴링 대조.

---

## 7. 결론·후속
- 19개 런타임 SOUP(01~17·19·20) 전부 FR·PR·KA·MON 명세 보유 → IEC 62304 §8.1.2 요구 충족(기능/성능/이상모니터). SOUP-18(Pulse)은 POC·조건부 채택 단계로 명세 선작성(프로덕션 편입 전 게이트 선결). **SOUP-L1~L3(외부 LLM)**은 신청서 §12 부분품 원장으로 1차 소스 확정(카드 경고 verbatim·라이선스)·인증 제출 전 URL 재대조.
- **후속(인증 단계)**: 해시 핀 `--require-hashes`·전이 의존 SOUP 확장·SOUP별 변경관리 절차 정식화. **SOUP-18 게이트**: 컨테이너 이미지 SBOM/CVE 스캔·실데이터 캘리브 검증·compose 격리 편입. **SOUP-19(mcp) 게이트**: 전이 의존 CVE 스캔(cryptography 등)·신뢰경계 리뷰 사인오프(mcp-fhir-server.plan §5).

## 출처·관련
