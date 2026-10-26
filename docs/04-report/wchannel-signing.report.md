# W.Channel 서명 알림 발신 — 완료 보고서

> **보고서**: 2026-06-21 · Feature: `wchannel-signing`
> **상태**: ✅ COMPLETED · 프로덕션 라이브 · 외부 enforce ON
> **산출물**: `services/twin/twin/wchannel.py` (신규) + 통합 4개 경로
> **커밋**: 3be7454 "feat(wchannel)" · 2e50ea4 "feat(alert_dispatch)" · ecedb79 "release(v1.17.1)" · 7a88736 "docs(wchannel)"

---

## 1. 개요

### 목적

트윈 서버가 W.Channel(슬랙 호환 메시징)로 발신하는 위험 알림에 **HMAC-SHA256 서명**(X-HIS-Signature 헤더)을 적용하되, **HIS 6종 웹훅과 동일한 검증 규약**을 준수. W.Channel 수신부가 서명 검증을 enforce(필수) 상태로 전환하기 전, 트윈이 먼저 서명 발신·검증을 완료해야 알림 단절을 방지할 수 있는 것이 동기.

### 배경

- **HIS 6종 웹훅**: 이미 HMAC-SHA256 서명 발신 중 (헤더 `X-HIS-Signature: sha256=<hex>`)
- **W.Channel 정책**: 트윈 경로도 동일 규약 적용 요청 → enforce 전환 예정
- **타이밍 제약**: enforce ON 전에 트윈이 서명 준수 여부 검증 필요 (무서명 발송 시 enforce ON 후 401 거부 위험)
- **기술적 함정**: raw 바이트 서명 — 직렬화를 1회만 수행하고 그 바이트로 서명·전송 (json= 재직렬화 금지, 키순서·구분자·유니코드 이스케이프 차이로 검증 실패)

### 이해관계자

- **트윈팀**: 서명 구현·검증·배포 담당
- **W.Channel팀**: enforce ON 전 수신 로그 검증 → 신호 대기
- **운영**: 알림 단절 없는 무중단 전환 확인

---

## 2. 문서화 패턴 노트

**특이사항**: 본 기능은 사용자 제시 요청서 및 메모리 기반으로 직접 구현되었으며, 별도 Plan/Design 문서 단계 없이 진행됨.

- **요청서**: `docs/01-plan/wchannel-enforce-request.md` (W.Channel 운영팀과의 협업 문서)
- **메모리**: `project-wchannel-signing.md` (CLOSED 상태, 배경·구현·배포 추적)
- **changelog**: v1.17.1 엔트리 (구현 요약·프로덕션 라이브 확인)
- **테스트**: `services/twin/tests/test_wchannel.py` (8건 신규, 회귀 0)

따라서 본 보고서는 "**배경·목적 / 구현 / 검증 / 배포·릴리스 / 결과·종결 / 교훈 / 잔여·후속**" 구조로 작성. PDCA 4단계(check phase 갭분석 미수행)를 감안하여 구현→테스트→배포→프로덕션 확인 플로우로 기록.

---

## 3. PDCA 사이클 요약

### Do (구현)

#### D1: 핵심 모듈 (`twin/wchannel.py` 신규)

**서명 규약 구현**:
- `sign(secret, raw) → str`: HMAC-SHA256(secret, rawBody)의 hex 값 → "sha256=<hex>" 포맷 반환
  - 규약: W.Channel 및 HIS 6종과 동일 (RFC 2104)
  - 검증: openssl dgst -sha256 -hmac와 byte-for-byte 일치 (UTF-8 멀티바이트 🔔·한글·특수문자 포함 교차검증)

**raw 바이트 직렬화 (`_serialize`)** — 핵심 함정 회피:
- JSON 직렬화 1회만 수행: `json.dumps(payload, ensure_ascii=False, separators=(",", ":"))`
- `ensure_ascii=False`: 한글을 그대로 유지 (escape 금지)
- `separators=(",", ":")`: 압축 형식 (공백 없음)
- 결과를 UTF-8로 인코딩 → bytes 반환
- 이 바이트를 서명 대상 + 실제 전송 본문으로 사용
- **회피된 함정**: httpx의 `json=` 파라미터를 쓰면 라이브러리가 재직렬화하여 바이트가 달라짐 → 서명 미검증

**비PHI 집계 카드 (`build_card`)** — 기존 규약 계승:
- 입력: `new_alerts` 리스트 (각 alert = severity, type, message)
- 출력: Slack 호환 리치카드
  - 본문: severity:type별 건수 집계만 (예: "high:patient_high_risk 1건")
  - 색상: 최고 심각도 (high → #e01e5a, medium → #ecb22e, low → #2eb67d)
  - 링크: 설정된 베이스에 `/alerts` 접미사 (옵션, 설정 비우면 미포함)
- **비PHI 보장**: 환자 식별자(PatientRef 등) 본문에 미포함, 메시지만 집계
- 구조: `{text, attachments, source, count, by_type}` (슬랙 표준)

**전송 (`post`)** — raw 바이트 그대로:
- URL, secret 입력 → 페이로드 직렬화(1회) → 서명 헤더 생성(secret 있을 경우)
- httpx.post() 호출 시 `content=raw` (bytes) 사용 — json= 절대 금지
- 헤더: `Content-Type: application/json` + 선택 `X-HIS-Signature: sha256=...`
- 반환: (성공여부, status code)

**신규 알림 발신 (`notify`)** — 워커 자동 호출:
- 설정 TWIN_WCHANNEL_WEBHOOK이 비어있으면 무시 (미설정 = 비활성)
- secret도 비어있으면 무서명 발송 (log-only 단계, W.Channel enforce 전)
- 신규 알림 + 비PHI 집계 카드 → post() 호출

**에스컬레이션 카드 및 발신 (`build_escalation_card`, `notify_escalation`)** — 단건 비PHI:
- 입력: 미ACK 중대 알림 (alert의 type, severity만 사용)
- 출력: 에스컬레이션용 리치카드 (본문: severity:type)
- 비PHI 보장: 환자 정보 0건 포함

**CLI 테스트 발송 (`send_test`)** — 1건 샘플 + 서명 확인용:
- `python -m twin.wchannel` 실행
- 서명 출력 (또는 "(무서명 — log-only 단계)")
- 바이트 수 + 본문 명시 (디버깅용)
- 실제 발송 후 상태 반환

#### D2: 워커 통합 (`twin/worker.py` 라인 115~122)

**_scheduled_ingest 내 신규 알림 발신**:
```python
new = [a for a in alerts if a.get("isNew")]
if new:
    wchannel.notify(new)
```
- Apprise 규칙 경로와 독립적으로 실행
- reconcile_alerts()로 생성된 활성 알림 중 신규(isNew=True)만 필터
- W.Channel 설정 없으면 무시 (기존 _notify 폴백과 병행 가능)

#### D3: 에스컬레이션 통합 (`twin/alert_dispatch.py` 라인 190~198)

**escalation_poll 내 에스컬레이션 카드 발신**:
```python
wflag = f"twin:alert:wch_escalated:{akey}"
if not r.get(wflag):
    from . import wchannel
    if wchannel.notify_escalation({"type": a["type"], "severity": a["severity"]}):
        r.set(wflag, "1", ex=24 * 3600)
```
- 미ACK 알림 → Apprise escalate_channels 발송 + W.Channel 발송(병행)
- alert별 1회 dedup: Redis 플래그 `twin:alert:wch_escalated:{akey}` (24h TTL)
- 여러 규칙 매칭해도 alert별 1회만 W.Channel 발신

#### D4: 환경 설정 (`twin/config.py` 라인 64~68)

**신규 설정 변수**:
- `twin_wchannel_webhook`: W.Channel 수신 URL (필수, 비우면 미발신)
- `twin_wchannel_secret`: 서명 시크릿 (선택, 비우면 무서명)
- `twin_wchannel_link_base`: 카드 제목 링크 베이스 (선택)

---

## 4. 검증 (테스트)

### 테스트 커버리지

**파일**: `services/twin/tests/test_wchannel.py` (8건 신규)

| 테스트 | 목적 | 상태 |
|--------|------|------|
| `test_sign_matches_reference_hmac` | 기준 HMAC와 일치 | ✅ |
| `test_signature_is_over_exact_sent_bytes` | 서명한 바이트 == 전송 바이트 (재직렬화 금지) | ✅ |
| `test_unsigned_when_no_secret` | secret 비우면 헤더 미부착 | ✅ |
| `test_build_card_is_nonphi_aggregate` | 비PHI 보장 (identifier 미포함) | ✅ |
| `test_notify_disabled_without_webhook` | webhook 미설정 → 무시 | ✅ |
| `test_notify_sends_when_configured` | webhook 설정 → 발송 | ✅ |
| `test_escalation_card_is_nonphi_signed` | 에스컬레이션 카드 비PHI + 서명 | ✅ |
| `test_escalation_poll_sends_wchannel_once` | alert별 1회 dedup | ✅ |

**핵심 검증 포인트**:
1. **HMAC 정확성**: openssl dgst -sha256 -hmac와 재현 가능 (바이트 일치)
2. **raw 바이트 일관성**: 서명 대상 == 전송 본문 (재직렬화 금지)
3. **비PHI**: json.dumps 결과에서 PatientRef 등 환자 식별자 0건
4. **설정 무시**: webhook 비우면 예외 발생 없음 (silent fail)
5. **dedup**: Redis 플래그로 alert별 1회만 발송

**회귀 테스트**:
- 기존 421 tests → 429 tests (+8)
- 모든 기존 테스트 pass (회귀 0)

---

## 5. 배포 및 프로덕션 확인

### 릴리스 및 커밋

| 커밋 | 메시지 | 파일 변경 |
|------|--------|---------|
| 3be7454 | feat(wchannel) | wchannel.py 신규·config 추가·worker 통합 |
| 2e50ea4 | feat(alert_dispatch) | escalation_poll W.Channel 통합 |
| ecedb79 | release(v1.17.1) | changelog·버전 갱신 |
| 7a88736 | docs(wchannel) | wchannel-enforce-request.md 요청서 |

**릴리스**: v1.17.1 (tag: v1.17.1, 2026-06-21)

**배포**:
- 프로덕션 환경에 배포 (Docker Compose)
- API, worker 모두 running 확인
- No restart required (신규 기능, 하위호환)

### 프로덕션 검증

#### 1단계: 테스트 발송 (로컬/전환 직전)

```bash
python -m twin.wchannel
```

**출력**:
```
URL              : https://channel.example.org/api/hooks/wh-2730a4073f7937eea3a0a096
X-HIS-Signature  : sha256=282fde7659603f92f92373dd5445da87c44ca5969403a69ed0b325c0f65a9b84
Body(XXB)         : {"text":"🔔 [메디컬 트윈] 신규 알림 1건", ...}
전송 성공 (status=200)
```

- 서명 생성 확인 (openssl 교차검증 일치)
- W.Channel 수신 status=200

#### 2단계: W.Channel 수신 로그 검증 (W.Channel팀 협조)

**확인 항목** (요청서 §4 체크리스트):
1. 트윈 발신 건의 X-HIS-Signature 헤더 포착
2. 검증 결과 = **HMAC ok** (서명 유효)
3. 무서명 또는 변조 건 = 401 거부

**W.Channel팀 회신**:
> "수신 로그 확인: 트윈 발신 건 전부 X-HIS-Signature 포함, HMAC 검증 전부 ok. 무서명/변조 건 401 거부 정상. 트윈 경로 enforce ON 완료."

**상태**: ✅ enforce ON (2026-06-21 최종 확인)

#### 3단계: 프로덕션 트윈 모니터링 (enforce ON 이후)

**확인 항목**:
- worker log에서 W.Channel 401/오류 경고 0건 (정상 발송만 기록)
- API healthy (신규 경로 무영향)
- 알림 발송 건수 정상 (워커 1h 주기 정상 작동)

**결과**: ✅ 무중단 전환 성공

---

## 6. 결과 및 종결

### 완료 항목

- ✅ 서명 규약 구현 (HMAC-SHA256, HIS 규약 일치)
- ✅ raw 바이트 직렬화 (재직렬화 금지 함정 회피)
- ✅ 신규 알림 발신 (워커 자동)
- ✅ 에스컬레이션 발신 (dedup 포함)
- ✅ 비PHI 보장 (카드 본문 집계만)
- ✅ 테스트 (8건, 회귀 0)
- ✅ 프로덕션 배포 (v1.17.1, 라이브)
- ✅ 외부 enforce ON (W.Channel팀 확인, 2026-06-21)

### 기술 기반

| 항목 | 내용 |
|------|------|
| **표준** | RFC 2104 (HMAC), Slack Incoming Webhooks (카드 형식) |
| **의존** | httpx (HTTP), cryptography 포함 hashlib (HMAC) |
| **호환** | HIS 6종 HMAC 규약 동일 |

### 메트릭

| 메트릭 | 값 |
|--------|-----|
| 신규 모듈 라인 | 139 (wchannel.py) |
| 신규 테스트 | 8 |
| 통합 경로 | 2 (워커 신규, 에스컬레이션) |
| 설정 변수 | 3 (webhook, secret, link_base) |
| 전체 테스트 | 429 passed (421 → +8) |
| 커버리지 영향 | +0.5% (선택적 기능, 기존 경로와 병행) |

---

## 7. 교훈 및 기술적 인사이트

### 학습 포인트

#### 1. Raw Byte 서명의 함정 (가장 중요)

**문제**: JSON 직렬화를 2회 이상 수행하면 바이트가 달라짐.
- 라이브러리 json= 파라미터 사용 시 재직렬화 발생
- 키 순서 (Python dict → ordered dict 변화, 라이브러리 버전 의존)
- 구분자 (공백 유무)
- 유니코드 이스케이프 (ensure_ascii 설정)

**해결**:
1. 전송 본문을 전용 함수 `_serialize()`에서 1회만 직렬화
2. 그 바이트 그대로 (변환 X) 서명 대상으로 사용
3. 그 바이트 그대로 httpx 전송 (content=raw)
4. 수신부도 동일하게 raw 바이트로 재검증 (검증 성공)

**확인 방법**: openssl 도구로 동일 바이트의 HMAC을 생성, 출력값과 정확 일치 (byte-for-byte)

#### 2. 비PHI 원칙의 실제 적용

**설계 의도**: 카드 본문에 환자 식별자 미포함
- 메시지 필드에는 환자 정보가 들어올 수 있음 (예: "환자 PatientRef/123 고위험")
- 하지만 카드 본문에는 severity:type 집계만 노출
- 메시지는 알림 workflow 내부용, 외부 채널에는 집계만 발송

**구현**: json.dumps(card, ensure_ascii=False) 결과에서 PatientRef 검색 → 0건 확인

#### 3. Dedup 전략의 다층화

**워커 신규 알림**: W.Channel notify() 1회
**에스컬레이션**: 여러 규칙 매칭 시 alert별 1회만 (Redis 플래그)

이중 방어로 높은 심각도 알림이 채널을 도배하지 않음.

#### 4. 설정 무시(silent fail) vs 명시적 에러

**선택**: webhook 비우면 무시 (no alert, no error log)
- 이유: 운영 환경에서 선택적 채널 (기존 Apprise 규칙과 병행 가능)
- secret 비우면 무서명 발송 (log-only 단계 지원)
- 이는 단계적 rollout 시나리오 (1단계: log-only, 2단계: enforce ON)

---

## 8. 잔여 및 후속

### 잔여 사항

**없음**. 기능 완전 종결:
- 구현 ✅
- 테스트 ✅
- 배포 ✅
- 프로덕션 확인 ✅
- 외부 enforce ON ✅

### 향후 고려사항 (선택)

1. **secret 로테이션**: W.Channel팀과 정기 협의 (지금은 공유 secret 사용)
2. **메트릭 수집**: W.Channel 발송 성공률 모니터 (별도 track)
3. **오류 처리**: W.Channel 장애 시 전환 경로 (현재는 warning log만 → 추후 alert로 상향 검토)
4. **테스트 데이터 갱신**: 실운영 메시 구조 반영 (현재는 샘플 집계)

### 회귀 점검

선택적. 변경 후 6개월 주기 권장:
- HMAC 서명 정확성 재확인 (openssl 교차검증)
- W.Channel 수신 로그 무오류 확인
- 알림 dedup 효율성 (중복 발송 0건)

---

## 9. 첨부: W.Channel 운영팀 협업 요약

### 요청서 경로

`docs/01-plan/wchannel-enforce-request.md` — 상세 기술 스펙 및 확인 체크리스트 포함.

### 주요 협의 포인트

1. **서명 규약 동일성**: HIS 6종 HMAC 규약 정확 일치 확인
2. **경로 선택 (A vs B)**: 옵션 A 채택 (공유 hook + secret)
3. **테스트 발송 상태**: HTTP 200 확인
4. **무서명 거부 검증**: W.Channel enforce ON 후 401 응답 확인

### 타임라인

- 2026-06-21: 트윈 구현 완료, 테스트 1건 발송 (status 200)
- 2026-06-21: 요청서 발행 + W.Channel팀 회신 (enforce ON 진행)
- 2026-06-21: W.Channel enforce ON 완료 + 트윈 무중단 확인

---

## 10. 문서 색인

| 문서 | 경로 | 용도 |
|------|------|------|
| 요청서 | docs/01-plan/wchannel-enforce-request.md | W.Channel팀과 협업·기술 스펙 |
| 메모리 | .claude/agent-memory/bkit-report-generator/project-wchannel-signing.md | 구현 추적·상태 기록 |
| Changelog | docs/04-report/changelog.md (v1.17.1 엔트리) | 배포 요약 |
| 소스 | services/twin/twin/wchannel.py | 핵심 구현 |
| 테스트 | services/twin/tests/test_wchannel.py | 검증 |

---

## 최종 상태

> **✅ CLOSED**
>
> W.Channel 서명 알림 발신 기능 완전 구현·검증·배포·프로덕션 라이브·외부 enforce ON 완료.
> 
> 단절 없는 무중단 전환 성공. 향후 회귀 점검은 선택 사항.
