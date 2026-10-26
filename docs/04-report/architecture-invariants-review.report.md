# 검토 보고서 — ARCHITECTURE-INVARIANTS.md (Data-Local / Service-Cloud 검증 명세)

> 대상: `docs/02-design/architecture-invariants.md` (하이브리드 아키텍처 기계 검증용 불변식 명세, 10개 INV-* · 원 출처: 검토 착수 시 `~/Downloads/ARCHITECTURE-INVARIANTS.md`에서 repo로 편입)
> 작성: 2026-07-15 · 갱신: 2026-07-15(AI 서버=원내 내부 서버 확정 + **개발 환경 전제** 반영) · 검토자: Claude Code · 성격: **문서 자체 검토 + twin 프로젝트 적용성 평가** (코드베이스 전수 감사 아님 — §7 감사는 별도 후속)

> **전제(중요)**: twin은 현재 **개발 단계**다. config의 공개 `*.example.org` 도메인은 **개발용 설정**이며 실 서비스 운영 시 재설정될 예정이다. 따라서 본 검토는 아래 발견(특히 전송 경로 F1)을 "현재 결함"이 아니라 **실 운영 배포 시 충족해야 할 프로덕션 준비 요건**으로 다룬다. 프로덕션 세팅 체크리스트는 §7에 정리한다.

---

## 0. 한 줄 결론

**문서 자체는 잘 설계된 감사 명세다.** 구조(불변식×심각도×Detection×Verify×Pass)와 인식론적 정직성(파생 PHI=PHI, 사람 결정 승격, BOUNDARY-UNCLEAR)이 강점이다. 다만 (1) Detection이 산문 수준이라 "기계 검증"이라는 표방과 실행 가능성 사이에 간극이 크고, (2) **twin 프로젝트에는 문서가 전제하는 "별도 클라우드 컨트롤 플레인"이 존재하지 않아** 절반의 불변식이 N/A거나 자명 통과된다. **채택하려면 티어 모델을 twin의 실제 신뢰 경계로 재정의**해야 하며, 그럴 경우 불변식 *내용*의 상당수는 재사용 가치가 높다.

---

## 1. 문서 요약

- **목적**: 컨트롤 플레인(클라우드)/데이터 플레인(온프렘) 분리형 의료 SaaS에서, CLI 코딩 에이전트가 코드베이스를 규칙에 대조해 자동 감사하기 위한 명세.
- **핵심 규칙**: *클라우드는 코드·조율만 제공하고 PHI 내용은 절대 만지지 않는다.*
- **구성**: 불변식 요약표(§1) → 카테고리별 상세(§2~6, 각 INV에 Assertion/Detection/Verify/Pass) → 붙여넣기용 감사 프롬프트(§7) → CI 게이트 매핑(§8) → 사람 결정 지점(§9).
- **불변식 10종**: PHI 격리 3(INV-PHI-01/02/03), 경계 2(INV-NET-01/02), 관측성 1(INV-TEL-01), 가용성·안전 3(INV-AVAIL-01/BIO-01/AUDIT-01), 멀티테넌시 1(INV-TENANT-01). 9종 BLOCKER, 1종(AUDIT) WARN.

---

## 2. 강점

1. **감사 가능한 구조.** 각 INV가 `Assertion → Detection(안티패턴) → Verify(절차) → Pass(판정 기준)`로 분해돼 있어, 산문 정책이 아니라 검증 절차로 조작화됐다. ID·심각도·요약표는 CI 게이트/추적성에 바로 매핑된다.
2. **파생 PHI를 PHI로 정의(§0).** 추론 출력·쿼리 결과·식별자 포함 로그를 PHI에 포함시킨 것은 실무에서 가장 흔한 사각을 정확히 닫는다. 대부분의 자체 감사가 여기서 실패한다.
3. **인식론적 정직성.** `⚠️ 사람 결정` 항목(비식별 적정성·가용성 등급·규제 준거·라이선스)을 에이전트 판정에서 명시적으로 배제하고 "질문으로 승격"시킨다. LLM이 규제 판단을 참칭하지 못하게 막는 설계 — 드물게 잘 된 부분이다.
4. **BOUNDARY-UNCLEAR 판정 옵션(§7).** "근거 없으면 추측 말고 미상 표기"는 감사 신뢰성의 핵심. 강제 판정을 피한다.
5. **유출 지점 우선순위화.** INV-TEL-01이 "가장 흔한 유출 지점 = 요청 바디 통째 로깅"을 콕 집는다. 실무 경험이 녹아 있다.
6. **즉시 실행 가능한 산출물.** §7 붙여넣기 프롬프트 + §8 CI 게이트 표로 "읽고 끝"이 아니라 운영에 투입 가능한 형태.

---

## 3. 약점·갭 (개선 권고)

| # | 갭 | 근거 | 권고 |
|---|---|---|---|
| W1 | **Detection이 실행 불가 산문.** §8은 "grep/AST 자동화"를 표방하나 구체적 정규식·semgrep/AST 쿼리가 0건. "기계 검증용 명세"와 실제 자동화 사이 간극이 전부 구현자에게 전가된다. | §8 "자동화 방식" 열이 서술뿐 | 각 INV에 실제 ripgrep 패턴 + semgrep 규칙 예시를 부속서로. 자동화 가능/불가를 정직하게 구분(대부분 "반자동"). |
| W2 | **티어 식별이 린치핀인데 방법이 부족.** 모든 판정이 §7-1단계(클라우드/온프렘 경계 식별)에 의존하는데, CDN 뒤 단일 VM·리버스 프록시·매니지드 DB 같은 **공존 토폴로지**에서 티어를 어떻게 가르는지 방법이 없다. "불명확하면 승격"만으로는 대부분이 승격된다. | §7-1, INV-PHI-02 base URL 판정 | 티어 판정 결정 트리(배포 타깃/네트워크 경계/데이터 소재 기준) 추가. |
| W3 | **이분법이 실제 토폴로지를 못 담음.** "클라우드"를 단일체로 취급 → CDN/엣지, 리버스 프록시, **서드파티 SaaS(외부 LLM API·Sentry 등)** 티어가 없다. PHI는 바로 여기서 샌다. | INV 전반이 cloud/on-prem 2원 | "out-of-boundary 서드파티 의존" 티어를 1급으로 추가. |
| W4 | **정밀도(오탐) 논의 부재.** "cloud 핸들러 DTO에 환자 식별자 필드" 같은 Detection은 데이터흐름/의미 분석이 필요한데, LLM은 이를 근사할 뿐 건전하게(soundly) 못 한다. 그런데 결과는 PASS/FAIL 게이트로 프레이밍 — 과신 위험. | INV-PHI-01/03 Detection | 각 판정에 신뢰도·검토 필요 플래그. FAIL은 "사람 확인 후 차단" 권고. |
| W5 | **INV-AUDIT-01 심각도 불일치.** 불변 감사 로그(IEC 62304/ATNA)는 통상 규제 하드 요건인데 WARN. 다른 PHI 불변식(BLOCKER)과 어긋남. "수치 패리티 로그"는 맥락 없이 삽입된 SaMD 특수 요건. | §1 표, INV-AUDIT-01 | 규제 준거에 따라 BLOCKER 승격 여부 결정. 수치 패리티는 별도 SaMD 검증 항목으로 분리. |
| W6 | **INV-PHI-02가 SSR을 절대 금지처럼 읽힘.** 실제 불변식은 "**클라우드 오리진**의 PHI SSR 금지"이지 온프렘 티어 내 SSR 금지가 아니다. 온프렘에서의 SSR/BFF 렌더는 정당. | INV-PHI-02 Assertion | "cloud origin SSR"로 명확화. 온프렘 SSR 허용 명시. |
| W7 | **커버리지 공백.** (a) 저장 시 암호화, (b) 로컬 API의 인가/IDOR, (c) 보관·삭제 정책, (d) 온프렘 서비스 간 mTLS, (e) **백업/DR egress**(PHI가 경계를 넘는 고전적 경로 — INV-NET-01에 곁가지로만 언급) 불변식이 없다. | INV 목록 전체 | 최소 백업 egress·로컬 API 인가를 독립 INV로 추가. |
| W8 | **§6이 특정 배포(weve)에 결합.** 범용 명세에 배포명이 박혀 범용/특수 경계가 흐려짐. | §6 제목 "weve 배포 매핑" | 예시로 격리하거나 부속서로 이동. |

---

## 4. twin 프로젝트 적용성 평가 (핵심)

### 4.1 구조적 부정합 — twin에는 "클라우드 컨트롤 플레인"이 없다

twin은 **단일 온프렘 VM(198.51.100.73)에 Docker Compose로 전부 배포**된다: `twin-postgres·twin-redis·twin-api·twin-worker·twin-web·pulse-poc`(`docker-compose.yml`). 공개 도메인 `twin.example.org`은 **Cloudflare 엣지**를 거치지만 오리진은 그 온프렘 VM이다. HIS/PACS/AI도 같은/인접 인프라에서 가동한다.

따라서 문서가 전제하는 **별도 클라우드 컨트롤 플레인(PHI 무접촉)이 twin에는 존재하지 않는다.** 결과:

- **INV-PHI-01(PHI 클라우드 미처리)·INV-TENANT-01(컨트롤 플레인 PHI 미보유)**: 클라우드 티어 자체가 없으므로 **N/A 또는 자명 통과.** 감사해도 유의미한 발견을 못 낸다.
- 문서를 twin에 "cloud/on-prem 분리"로 액면 적용하면 대부분 PASS가 뜨는데, 이는 **아키텍처가 안전해서가 아니라 문서의 티어 모델이 twin과 안 맞기 때문**이다. 이 착시가 가장 위험하다.

### 4.2 그러나 문서의 *정신*은 twin의 실제 경계에 강하게 매핑된다

twin에도 PHI가 넘을 수 있는 **진짜 신뢰 경계**가 있고, 문서 불변식을 그 경계에 재앵커하면 대부분 유효하다. twin은 이미 여러 통제를 갖고 있어 재사용 가치가 높다:

| twin 실제 경계 | 대응 불변식(재앵커) | twin 현황(근거) | 감사 시 확인할 것 |
|---|---|---|---|
| twin ↔ **원내 AI 서버**(MedGemma·**원내 내부 서버로 확정**) | INV-PHI-03(추론 I/O 경계 고정)·INV-NET-01(상향 비식별만) | **연산이 원내에서 실행 → 서드파티 클라우드 추론 아님, INV-PHI-03의 연산 위치 요건 충족.** 추가로 "환자 식별자 AI 미전송"·AI predict 캐싱·RAG 개인 격리 | **연산 위치는 해소됨.** 잔여=전송 경로(아래 F1). 추론 페이로드에 임상 텍스트/식별자가 실리는지는 여전히 확인(INV-NET-01) |
| twin ↔ **`*.example.org` 공개 도메인 전송 경로**(F1·개발용 설정·**실 운영 세팅 요건**) | INV-PHI-03·INV-NET-01·INV-TEL-01 | twin은 AI(`example.org/ollama`·config.py:63)·**HIS FHIR PHI**(`his.example.org/fhir/R4`·config.py:48)·PACS DICOM(`his.example.org/dicom-web`·config.py:58)를 **전부 공개 도메인으로 접근**(개발용 config 기본값·운영 시 재설정 예정) | **실 운영 세팅 시**: 이 경로가 원내 내부 라우팅(split-horizon/내부 IP)으로 고정되고, PHI·추론 트래픽이 공개 인터넷/Cloudflare를 경유하지 않으며, TLS 종단이 경계 내부인지 확정. **PHI 원천 HIS·PACS에도 동일 적용**(§7 체크리스트) |
| twin ↔ **Cloudflare 엣지**(twin.example.org) | INV-TEL-01(PHI 미유출)·INV-PHI-02(PHI는 로컬 fetch) | PHI는 클라이언트가 로컬 API에서 온디맨드 조회·twin DB PHI 미저장 | 환자 PHI 응답이 Cloudflare를 **프록시/캐시**로 통과하는가? TLS 종단·캐시 규칙 확인 |
| twin ↔ **HIS**(SMART writeback·W.Channel webhook) | INV-NET-01/02·INV-AUDIT-01 | HMAC 서명 발신(enforce ON)·per-user SMART 토큰·ATNA 감사 | W.Channel 알림 바디에 PHI가 실리는가? writeback 감사 커버리지 |
| twin ↔ **외부 LLM(MCP)** | INV-TENANT-01·INV-PHI-01 정신 | MCP 내부 전용(nginx 웹만 프록시)·자유텍스트 PHI 가드·admin 게이트 | MCP가 외부 노출되면 PHI 질의 표면 — 내부 격리 유지 검증 |
| twin → **Prometheus/Grafana**(HIS scrape) | INV-TEL-01 | cohort=비PHI 집계 | 스크레이프 지표에 식별자·PHI 부재 |

즉 twin은 **문서를 "cloud vs on-prem"이 아니라 "in-boundary(병원 VM·망 내) vs out-of-boundary(Cloudflare 엣지·외부 AI 서버·서드파티)"로 재프레이밍**하면, INV-PHI-02/03, INV-NET-01/02, INV-TEL-01, INV-AVAIL-01, INV-AUDIT-01, INV-BIO-01이 그대로 살아난다. twin은 이미 하이브리드 PHI·온디맨드 조회·감사·per-user 토큰·AI de-ID 등 상당수 통제를 보유하므로, 재앵커 감사는 낮은 비용으로 실질 가치를 낸다.

### 4.3 twin에 특히 유효한 불변식 vs 무의미한 불변식

- **높은 가치(재앵커 후)**: INV-PHI-03(추론 연산 위치는 원내 확정으로 충족 → 잔여는 F1 전송 경로) · INV-NET-01(AI/webhook 상향 페이로드에 PHI 유무) · INV-TEL-01(로그·Cloudflare) · INV-AVAIL-01(클라우드/AI 장애 시 조회·기록 유지 — twin은 이미 "AI 장애가 진료 막지 않음" 철학 보유) · INV-AUDIT-01(ATNA).
- **F1 전송 경로 = 최대 실 운영 준비 항목**(현재 결함 아님·개발용 설정): PHI 원천(HIS)·영상(PACS)·추론(AI)이 전부 공개 `*.example.org` 도메인 경유. 개발 단계라 무방하나, **실 서비스 세팅 시** 이 전송이 경계 내부로 고정되지 않으면 INV-PHI-03/NET-01/TEL-01 우려가 전송 계층에서 부상. §7 체크리스트로 이관.
- **N/A 또는 자명**: INV-PHI-01·INV-TENANT-01(별도 클라우드 티어 부재) · INV-NET-02(모델 하향 파이프라인 — twin은 모델을 배포하지 않고 외부 AI 서버를 소비, 부적용) · INV-BIO-01(성문 — twin은 음성 취득 기능 부재로 보이며, 있다면 확인 필요).

---

## 5. 권고

1. **채택 전 티어 모델 재정의(필수).** twin 대상이라면 "cloud/on-prem"을 **"in-boundary / out-of-boundary(엣지·외부 AI·서드파티)"**로 바꾼 twin 특화 부속서를 만든다. 불변식 내용은 재사용, 경계 정의만 교체.
2. **경계 요건을 실 운영 세팅으로 이관(개발 단계 반영).** AI 서버는 원내 확정, 공개 도메인은 개발용 설정이므로 지금은 "위반"이 아니다. 대신 실 서비스 배포 시 충족해야 할 경계 요건을 **§7 프로덕션 세팅 체크리스트**로 고정한다(F1 전송 경로·Cloudflare PHI 취급 포함). 개발 중에도 이 요건을 미리 설계에 반영하면 운영 전환 비용이 준다.
3. **Detection 실행화.** §8 CI 게이트를 실제로 쓰려면 INV별 ripgrep/semgrep 규칙을 작성한다(W1). twin은 이미 CI(ruff·CVE·pulse-image-scan)가 있어 추가 게이트 편입이 용이하다.
4. **누락 불변식 보강**: 백업/DR PHI egress, 로컬 API 인가/IDOR(twin은 과거 per-user SMART 토큰 IDOR 하드닝 이력 있음 → 회귀 게이트로 유용), 저장 시 암호화(W7).
5. **심각도·표현 정정**: INV-AUDIT-01 규제 준거상 BLOCKER 여부 재판정, INV-PHI-02를 "cloud origin SSR 금지"로 명확화(W5·W6).
6. **문서를 CLAUDE.md/AGENTS.md에 넣는 것은 신중히.** 액면 그대로 넣으면 twin에서 오탐 PASS가 양산돼 "감사했으니 안전"이라는 착시를 준다. 재앵커 부속서와 함께여야 순가치가 양(+).

---

## 6. 후속 제안

원하시면 **§7 감사 프롬프트를 twin 코드베이스에 실제로 실행**해 INV별 PASS/FAIL/BOUNDARY-UNCLEAR 표를 근거(파일:라인)와 함께 산출할 수 있습니다. AI 서버 위치가 원내로 확정돼 BOUNDARY 질문 하나가 닫혔으므로, 남은 선결 사항은 **F1 전송 경로(`*.example.org`가 내부 라우팅인지 공개망 경유인지)** 와 Cloudflare PHI 취급뿐입니다. 이 둘은 코드가 아닌 망/DNS 인프라 사실이라, 확정해 주시면 감사 정확도가 크게 올라갑니다(미확정 시 F1 관련 INV는 BOUNDARY-UNCLEAR로 표기).

---

## 7. 실 서비스 운영 세팅 체크리스트 (개발→운영 전환 시)

> 개발 단계인 지금은 위반이 아니다. 실 배포 전 아래를 충족하면 §7 감사(문서 원본)가 통과하도록 설계한다. 각 항목에 대응 불변식·현재 상태·운영 시 요건을 명시한다.

| # | 항목 | 대응 INV | 현재(개발) | 실 운영 요건 |
|---|---|---|---|---|
| P1 | **전송 경로 고정(F1·최우선)** | PHI-03·NET-01·TEL-01 | AI/HIS/PACS 공개 `*.example.org` 경유(config.py:48/58/63) | HIS FHIR·PACS DICOM·원내 AI를 **내부 라우팅/내부 IP**로 접근. PHI·추론 트래픽이 공개 인터넷·Cloudflare를 경유하지 않도록 `.env` override. TLS 종단은 경계 내부 |
| P2 | **Cloudflare 엣지 PHI 격리** | TEL-01·PHI-02 | twin.example.org이 Cloudflare 경유 | 환자 PHI 응답은 **엣지 캐시 금지**(Cache-Control no-store)·엣지 로깅에 PHI/식별자 부재 확인. PHI는 클라이언트가 로컬 API에서만 fetch |
| P3 | **AI 상향 페이로드 비식별** | NET-01·PHI-03 | "환자 식별자 AI 미전송"·RAG 개인격리 보유 | 원내 AI라도 추론/RAG 페이로드에 직접 식별자 미포함 유지(현 통제 회귀 방지 테스트로 고정) |
| P4 | **로그/telemetry PHI 스크러빙** | TEL-01 | ATNA 감사·cohort 비PHI 집계 | Prometheus 지표·에러 로그·access log에 PHI/식별자 부재 재확인. 무필터 바디 로깅 0건 게이트화 |
| P5 | **가용성 degradation** | AVAIL-01 | "AI 장애가 진료 막지 않음" 철학·폴백 보유 | 원내 AI/외부 의존 다운 시 조회·기록이 로컬만으로 동작함을 운영 구성에서 재검증 |
| P6 | **감사 불변성** | AUDIT-01 | PHI_ACCESS 감사·DB 영속 | 경계 전송·PHI 접근 100% 로깅 + append-only(불변) 저장 보장. 규제 준거 따라 BLOCKER 승격 검토 |
| P7 | **로컬 API 인가/IDOR**(문서 미포함·보강) | (신규) | per-user SMART 토큰 IDOR 하드닝 이력 | 환자 스코프 토큰·타환자 403 회귀 게이트 유지 |
| P8 | **백업/DR egress**(문서 미포함·보강) | (신규) | 백업은 실운영 전환 시 착수(의도적 보류) | 백업 대상에 PHI 포함 시 반출 경로가 경계를 넘지 않도록 설계(고전적 유출 경로) |
| P9 | **신원 헤더 서명 enforce**(v1.20.67 신규) | AUDIT-01·(admin 경계) | `X-Twin-User/Role` HMAC 서명 검증(`identity.py`)·`twin_identity_enforce` 기본 OFF·**prod `.env`에서 `TWIN_IDENTITY_ENFORCE=true` 활성**(2026-07-21 확인) | admin 게이트(감사·MCP PHI 도구·RAG 소유자)가 서명 검증에 의존 → **프로덕션에서 enforce=true 유지 확인**(off면 위조 `X-Twin-Role: admin` 통과·api-key 보유자로 위협 바운드되나 감사 액터 신뢰 훼손). 프록시-백엔드 시크릿(`TWIN_API_KEY`) 공유 확인 |

**요약**: twin은 이미 P3~P6·P9의 통제를 보유한다. 실 운영 전환의 실질 작업은 **P1(전송 경로 내부 고정)·P2(Cloudflare PHI 격리)** 두 인프라 항목에 집중되며, 나머지는 회귀 방지·게이트화 성격이다.

---

## 8. 후속 제안

원하시면 **문서 §7 감사 프롬프트를 twin 코드베이스에 실제로 실행**해 INV별 PASS/FAIL/BOUNDARY-UNCLEAR 표를 근거(파일:라인)와 함께 산출할 수 있습니다. 다만 개발 단계라 전송 경로가 미확정이므로, 지금 실행하면 P1/P2 관련 INV는 BOUNDARY-UNCLEAR로 표기될 것입니다. 실효 있는 사용처는 두 가지입니다:
1. **지금**: 위 §7 체크리스트를 개발 백로그/배포 런북에 편입(운영 전환 설계에 선반영).
2. **운영 전환 시점**: §7 감사 자동화(Detection→ripgrep/semgrep 규칙, W1)를 CI 게이트로 추가해 배포 차단 조건화.

---

*본 검토는 문서 품질과 twin 적용성에 대한 평가이며, 규제 적합성의 최종 판단을 대체하지 않는다(문서 §9·말미 유의와 동일 취지).*
