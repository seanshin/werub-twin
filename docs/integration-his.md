# HIS → 메디컬 트윈 연동 가이드

> 라이브: https://twin.example.org · 접근: **로그인 게이트(공유 비밀번호, 세션 12h)** — PHI 보호.
> 환자 식별: **HIS가 보유한 FHIR Patient id**(예: `00000000-0000-4000-a000-000000d0000b`).

> ✅ **연동 완료(2026-06-09)**: HIS가 `GET /api/v1/twin/launch/:patientId`(HMAC·5분)·차트 "디지털 트윈" 버튼·RBAC 구현. 트윈측 유효 200·변조 307 검증. 차트에서 환자별 트윈 뷰어 가동.

## 0. 인증 모델 — HIS launch 토큰 (HIS 경유만 접근)
트윈은 **HIS가 서명한 launch 토큰**이 있어야 진입 가능(별도 트윈 로그인 불필요). 토큰 검증 통과 시 8시간 세션 발급.
- 공유 비밀(HMAC 키) `TWIN_LAUNCH_SECRET` 를 HIS·트윈이 공유(안전 채널). 트윈 운영자가 서버 `.env`에 설정.
- (보조) `TWIN_WEB_PASSWORD` 설정 시 `/login` 관리자 접근 가능(선택).

### HIS측 토큰 생성 (서버사이드, 차트 렌더 시)
**의료진 식별(uid)·역할(role) 포함** 권장 — RBAC·개인별 RAG 격리 활성:
```
payload = `${patientId}.${uid}.${role}.${expUnix}`   // uid=의료진ID, role=doctor|nurse|admin
sig     = HMAC_SHA256(TWIN_LAUNCH_SECRET, payload) → hex
token   = `${payload}.${sig}`
링크    = https://twin.example.org/patient/${patientId}?t=${token}
```
호환: `pid.uid.exp.sig`(role 생략=clinician) / `pid.exp.sig`(uid 생략=shared)도 허용.
예(Node):
```js
const crypto = require("crypto");
const exp = Math.floor(Date.now()/1000) + 300;
const payload = `${patientId}.${uid}.${role}.${exp}`;   // 예: role = req.user.role
const sig = crypto.createHmac("sha256", process.env.TWIN_LAUNCH_SECRET).update(payload).digest("hex");
const url = `https://twin.example.org/patient/${patientId}?t=${payload}.${sig}`;
```
→ 트윈: role별 화면 차등(의사/간호/관리자), uid별 의료진 개인 지식 RAG 격리, ack 감사에 uid 기록.

## 1. 딥링크 (권장)
```html
<a href="https://twin.example.org/patient/{{patient.id}}?t={{launchToken}}" target="_blank" rel="noopener">
  디지털 트윈 보기
</a>
```
- `{{patient.id}}` = FHIR Patient id, `{{launchToken}}` = 위 토큰(짧은 만료).
- 표시: **Patient-360** — 병상·검증 위험(ASCVD/UKPDS/eGFR)·SBAR·AI 가이드·알림. HIS는 **API 키 불필요**.
- 토큰 없으면 401/로그인 — **HIS 경유만 접근** 보장.

## 2. 차트 내 임베드 (iframe)
```html
<iframe src="https://twin.example.org/patient/{{patient.id}}"
        style="width:100%;height:820px;border:0"></iframe>
```
- 현재 프레임 차단 헤더 없음 → 임베드 가능. his·twin은 동일 상위도메인(example.org)이라 세션 쿠키(SameSite=Lax) 전달됨.
- (보안 강화 옵션) 트윈측 `Content-Security-Policy: frame-ancestors https://his.example.org` 적용해 HIS만 임베드 허용 — 요청 시 설정.

## 3. 서버-투-서버 API (HIS 백엔드가 데이터 pull, 선택)
- 현재 `/api/twin/*` 프록시는 **세션 쿠키 필요**(브라우저용). 서버-투-서버는 별도 **키 인증 API 경로 노출**이 필요 → 요청 시 nginx에 `/twin-api/`(Bearer 키) 추가.
- 주요 엔드포인트(키 인증 시):
  - `GET /api/v1/patients/{id}/overview` — Patient-360 집계(JSON)
  - `GET /api/v1/patients/{id}/risk-projection` — ASCVD/UKPDS/eGFR + What-if
  - `GET /api/v1/patients/{id}/handoff` — SBAR
  - `POST /api/v1/knowledge/ask` — 임상 지식 질의
  - `GET /metrics` — Prometheus(비PHI 집계)

## 4. CDS Hooks (심층 연계 · ✅ 트윈측 구현 완료)
차트 열람 시 트윈 위험 카드를 차트에 능동 표시.
- **Discovery**(공개): `GET https://twin.example.org/cds-services` → `patient-view` / `twin-patient-view`
- **서비스 호출**: `POST https://twin.example.org/cds-services/twin-patient-view`
  - 헤더: `Authorization: Bearer {HMAC_SHA256(TWIN_LAUNCH_SECRET, "cds-hooks") hex}`
  - 본문(CDS Hooks 표준): `{"hook":"patient-view","context":{"patientId":"<FHIR Patient id>"}}`
  - 응답: `{"cards":[{summary, indicator(info/warning/critical), detail, links:[{label,url(launch토큰 동봉),type:"absolute"}]}]}`
- HIS측: CDS Hooks 클라이언트로 등록 → 차트 patient-view에 카드 렌더. 카드 링크 클릭 → Patient-360(토큰 자동 인증).

### Bearer 생성 예(Node)
```js
const bearer = require("crypto").createHmac("sha256", TWIN_LAUNCH_SECRET).update("cds-hooks").digest("hex");
```

## 5. 향후 (HANDOFF A4)
- **SMART on FHIR App Launch**(차트 내 임베드 패널) — HIS SMART 지원 시
- **FHIR write-back**(RiskAssessment/DocumentReference) — 쓰기권한·동의·감사

## 식별자 매핑
- 딥링크 키 = FHIR `Patient.id`(HIS 보유). 영상 연계는 MRN(`urn:hospital-run:mrn`=`P2026-XXXX`)=DICOM PatientID.
