# A4 HIS 심층 연계 — 트윈측 인터페이스 명세

> 원칙: 무영향(읽기 소비·PACS/HIS 직접수정 금지)·하이브리드 PHI(온디맨드·미저장·감사)·동의 게이트·정직한 한계.

## A4-1. 영상-환자 정합 (DICOM ↔ MRN)
- **트윈이 필요한 것**: FHIR Patient id(또는 MRN) → 그 환자의 **DICOM study 목록**. 트윈은 이 목록으로 Orthanc DICOMweb(QIDO/WADO)에서 메타·렌더를 **직접** 조회(이미 구현 `OrthancClient`).
- **선호 인터페이스 (a) HIS 매핑 API** — PACS 직접수정 불필요(OpenPACS 분리 존중):
  ```
  GET /api/v1/twin/imaging/:patientId        (A2처럼 동의 게이트 적용)
  → { data: [ { studyUid, modality, studyDate, accession, description } ] }
  ```
  - `studyUid`(StudyInstanceUID)가 핵심 — 트윈이 이걸로 Orthanc 조회 → Patient-360 영상 차원·비교판독 활성.
  - HIS가 order/accession↔study 링크의 신뢰 원천이므로 매핑은 HIS가 소유.
- **대안 (b)** PACS `PatientID=MRN` 시드 → 트윈이 Orthanc QIDO `/studies?PatientID={MRN}` 직접. 단 기존 study에 PatientID=MRN 보장 안 되면 (a) 권장.
- **결론: (a) 권장.** HIS는 MRN↔study 매핑만 API로 노출(studyUid 필수). 영상 데이터·렌더는 트윈↔Orthanc 직결 유지.
- ✅ **완료(2026-06-10)**: HIS `GET /api/v1/twin/imaging/:pid` LIVE(동의게이트·{studyUid,modality,studyDate,bodyPart,seriesCount,instanceCount,reportStatus}). 트윈 `HISClient.twin_imaging` + `/api/v1/imaging/patient/{pid}` 연계·라이브 검증(동의환자 P2026-0008, 현재 DicomStudy 0건→빈배열). **잔여**: 실 DICOM 등록 또는 데모 시드(HIS 제안) 시 studyUid→Orthanc 렌더 종단 확인.

## A4-2. SMART on FHIR App Launch
- 트윈 SMART EHR-launch 클라이언트 등록 명세:
  | 항목 | 값 |
  |------|-----|
  | launch type | EHR launch (provider-facing) |
  | context | `patient`(필수) · `encounter`(선택) · `fhirUser`(필수 — 의료진 식별: per-user RAG 격리·감사 actor·RBAC role) |
  | scope | `launch openid fhirUser` + 읽기전용 환자 compartment: `patient/Patient.rs Observation.rs Condition.rs MedicationRequest.rs AllergyIntolerance.rs Encounter.rs` |
  | auth | OAuth2 authorization_code + PKCE. 트윈은 서버사이드라 **confidential client**(비밀 서버 보관) 권장 |
  | redirect URIs | `https://twin.example.org/smart/launch`(런치 진입) · `/smart/callback`(코드 교환) |
  | discovery | HIS `/.well-known/smart-configuration`(authorize·token·capabilities) 노출 요청 |
- **토큰 사용**: 트윈이 user access token으로 HIS FHIR read(세션 한정) → 현 서비스계정 대비 per-user 최소권한·감사 정합. (최소안: launch context의 patient+fhirUser만 소비, 읽기는 기존 서비스계정 유지)
- 빈도: 차트 열람당 1회 launch. 현 iframe+HMAC launch 토큰은 SMART 정합 시 단계적 대체.
- ✅ **트윈 구현·정렬 검증(2026-06-10)**: `/smart/launch`·`/smart/callback` 구현·배포. iss=`https://his.example.org`(root, smart-configuration 200)로 `/smart/launch` → HIS `/oauth2/authorize` 정확 리다이렉트(client_id·redirect·scope·aud·launch·PKCE S256 전부 검증). 콜백 토큰교환(confidential+verifier)→patient+id_token.fhirUser→세션 구현됨. **잔여**: 실 EHR launch(차트 `GET /api/v1/twin/smart-launch/:pid`→트윈)로 authorize→callback→Patient-360 **종단 합동 점검 1회**.

## A4-3. FHIR write-back (RiskAssessment / DocumentReference)
- **트윈이 write할 리소스·필드(최소 시작)**:
  - **RiskAssessment**(우선·구조화·저위험):
    `status=final · subject=Patient/{id} · occurrenceDateTime · method(ASCVD-PCE/UKPDS56/CKD-EPI) · basis(참조 Observation) · prediction[{outcome, probabilityDecimal, whenRange}] · note(disclaimer)`
  - **DocumentReference**(2단계): SBAR 인계.
    `type=SBAR(LOINC) · author=Device/digital-twin · content[].attachment(text/markdown) · context.encounter`
- **AI-flag(필수)**: 모든 write 리소스에 `meta.tag {system:"https://twin.example.org", code:"machine-generated"}` + extension `twin-ai-generated=true`.
- **빈도**: **온디맨드만** — 의료진 "차트에 저장" 명시 액션. 자동·일괄 write 없음.
- **트윈 준수 정책**: ① 동의 게이트(동의 환자만) ② AI-flag 필수 ③ 동의 철회 시 write 중단 ④ 트윈 감사(`PHI_WRITE`) + HIS AuditService 기록 ⑤ write scope = 컨텍스트 환자의 RiskAssessment·DocumentReference로 한정.
- **HIS 요청**: 위 2리소스 write 엔드포인트(FHIR create)+스코프드 쓰기권한 + AI-flag 수용 + 동의/철회 훅.
- **단계**: RiskAssessment(저위험) 먼저 → 검증 후 DocumentReference.
- ✅ **트윈 구현·경로검증(2026-06-10)**: `twin/writeback.py`(client_credentials 토큰·AI-flag RiskAssessment 빌더·writer) + `POST /api/v1/patients/{pid}/writeback/risk`(온디맨드·소아가드·감사 PHI_WRITE) + Patient-360 "차트에 저장" 버튼. 라이브 검증: 토큰 발급 OK(HIS 201)·`Content-Type: application/json`(fhir+json은 HIS 미파싱)·resourceType 파싱 OK·**HIS 동의게이트 403→consent_required 정상**. **잔여**: 실 201은 동의된 성인 환자 필요(현 동의자=소아 P2026-0008뿐 → HIS가 성인 1명 동의 처리 시 종단 완료). 소아 가드(적응 매트릭스)가 5세 환자 write를 정확히 차단함도 확인.

## 운영 — 알람 라우팅
- **권장**: Grafana contact point → **트윈/HIS 공동 운영 채널(Slack 1개)**. 트윈 알람(audit실패·circuit·신선도·NEWS2/ER)을 시각화 외 발송.
- ⚠️ **비PHI 원칙**: 알림 페이로드는 **집계·위치만**(예: "ICU ward-3 NEWS2 high: 2건"), **환자 식별자 미포함**. NEWS2/ER 알람 본문에서 환자 ref 제외.
- 중복 억제: 트윈 alert dedupe + Grafana group_by 병행.
- ✅ **트윈측 구현됨(2026-06-10)**: worker가 신규/재발 알림을 `TWIN_ALERT_WEBHOOK`(Slack 호환 `text`·비PHI 집계)로 push(중복 억제). opt-in(미설정 시 무발송). Grafana 경로와 병행/택일 가능 — HIS팀이 공동 채널 URL 정하면 서버 .env에 설정만 하면 즉시 동작.

## 진행 순서 (트윈 제안)
1. **알람 라우팅**(저비용·즉시) → 2. **A4-1 영상 매핑 API**(저마찰·고효용) → 3. **A4-2 SMART**(표준화) → 4. **A4-3 write-back**(정책 합의 선행, RiskAssessment부터).

## ✅ 종료 (2026-06-10) — A4 전 항목 실데이터 종단 검증
| 항목 | 상태 |
|------|------|
| A4-1 영상 매핑 | ✅ CT 렌더 가능·CR 재링크·Patient-360 영상 차원 |
| A4-2 SMART | ✅ launch→callback→Patient-360 종단 성공(세션 발급) |
| A4-3 write-back | ✅ RiskAssessment 201(`2e58de64…`) + DocumentReference SBAR 201(`d506fa76…`), AI-flag·동의게이트·온디맨드·소아가드·감사 |
> **보안 강화(2026-06-10, 보안점검 5/5 처리)**: ① write는 **per-user SMART 토큰**(콜백→Redis `smart:tok:{uid}`→twin-api 토큰-환자 일치 검증) → HIS patient 스코프 강제, **IDOR 차단**(SMART 세션 부재 시 403). ② SMART **iss 화이트리스트**(client_secret SSRF 차단). ③ **id_token HS256 서명검증**(HIS가 client_secret 대칭서명 전환 → 트윈이 서명·iss·aud·exp 검증, fhirUser 추출, 실패 시 fail-closed). ④ 토큰 에러 로그 누출 차단. **잔여 0 · 종단 검증 완료(2026-06-10)**: SMART launch→id_token HS256 검증→세션, per-user write **RiskAssessment 201**(`8bf86033…`)·**SBAR DocumentReference 201**(`c80b129a…`), 타환자 write **403**(IDOR 차단). 보안+기능 한 세션 동시 검증.
| 알람 라우팅 | ✅ 트윈 단독 발신(W.Channel, 비PHI) |
> 부수 발견: HIS write는 `application/json`·token 201 허용. AI medical key 401(별건, AI팀 — RAG 라이브 격리검증 대기).
