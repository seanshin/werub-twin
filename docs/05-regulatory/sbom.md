# SBOM (Software Bill of Materials) — 설명

> 작성: 2026-06-21 · 갱신: 2026-08-26(v1.20.72 반영 — **전이 의존 `fhir_core==1.1.10` 명시 핀** 등재[검증기 무력화 근본 해소·근거 soup-requirements SOUP-20]; cyclonedx.json 기포함) · 이전 2026-07-06(v1.20.7 — fhir.resources 추가[SOUP-20·writeback 검증]) · 산출물: [`sbom.cyclonedx.json`](sbom.cyclonedx.json) (CycloneDX 1.5)
> IEC 62304 §8(형상관리)·공급망 무결성. 입력: `services/twin/requirements.txt`(핀 고정 **20개** — 2026-08-26 `fhir_core` 명시 핀 포함).

## 1. 범위·방법
- **포함**: 트윈 프로덕션 런타임 **핀 고정 의존성 20개**(requirements.txt — 전이 의존이라도 명시 핀된 `fhir_core` 포함). 각 컴포넌트=이름·버전·PURL(`pkg:pypi/...`)·라이선스·용도·통제.
- **방법**: 빌드환경에 CycloneDX 자동도구(`cyclonedx-py`) 미가용 + 로컬 .venv 핀 미해결([[project-local-test-env]]) → requirements.txt 핀에서 **직접 작성**. 버전은 핀과 1:1 일치(날조 없음).
- **형식 검증**: CycloneDX 1.5 공식 스키마 통과(2027-01-01)·**20 컴포넌트**·2 취약점 항목. 재확인은 `cyclonedx validate --input-file sbom.cyclonedx.json --input-version v1_5 --fail-on-errors`([cyclonedx-cli](https://github.com/CycloneDX/cyclonedx-cli)). 핀과의 1:1 일치는 CI `check_regulatory_docs.py`가 매번 대조.

## 2. 알려진 제약 (정직 표기)
- **전이 의존성 원칙 미포함**(예외: **명시 핀된 것은 포함** — `fhir_core`는 안전 게이트 SOUP의 전이 의존이라 requirements.txt에 직접 핀했고 SBOM에도 등재). 완전한 전이 그래프(예: starlette→anyio, ortools→protobuf, neurokit2→scipy/pandas)는 빌드환경 `pip freeze`/락파일 또는 `cyclonedx-py environment`가 필요 — 로컬 핀 환경 게이트. **차기 무의존 보강**: CI 빌드 스테이지에서 `cyclonedx-py` 도입 시 전이 포함 자동생성.
- **해시 핀 미적용**: `--require-hashes`(공급망 무결성 강화)는 인증 단계 산출물(SOUP 인벤토리 §7). 현재는 버전 핀까지.

## 3. 라이선스 요약
| 라이선스 | 컴포넌트 |
|---|---|
| MIT | fastapi·pydantic·pydantic-settings·SQLAlchemy·redis·simpy·APScheduler·alembic·neurokit2·dicom2nifti·mcp |
| BSD-3-Clause | starlette·uvicorn·httpx·numpy·fhir.resources(+전이 `fhir_core==1.1.10` 명시 핀 — SOUP-20) |
| BSD-2-Clause | apprise |
| Apache-2.0 | ortools |
| LGPL-3.0-only | psycopg |
- **LGPL 주의**: psycopg(LGPL-3.0)는 동적 링크 사용(드라이버) — 트윈 코드 비공개 의무 유발 안 함. 배포 형태(컨테이너) 변경 시 재검토.
- 위 표는 pip 핀 고정 20개 한정. **외부 컨테이너 SOUP-18 Pulse(Apache-2.0)는 §5 별도 등재**(pip 비포함).

## 4. 취약점 상태
- **starlette 7 CVE**: 0.41.3 → **1.3.1 해소**(CVE-2025-54121·62727·2026-48817/48818/54282/54283·PYSEC-2026-161). 현 핀=fix 버전.
- **protobuf 전이(ortools)**: CVE-2025-4565·CVE-2026-0994 → **저위험 수용**(비신뢰 protobuf 미파싱·`not_affected`/`code_not_reachable`). CI `pip-audit --ignore-vuln` 명시 제외, 신규 CVE는 게이트 유지. ortools 상향 시 동반 해소(차기 무의존).
- **지속 감지**: CI `security` 잡(`pip-audit -r requirements.txt`)이 신규 CVE를 red 처리.
- **mcp 전이 의존(SOUP-19)**: `mcp 1.28.1`이 cryptography·pyjwt·sse-starlette·httpx-sse·jsonschema·python-multipart·referencing·rpds-py·cffi·pycparser·attrs 유입. 직접의존 SBOM엔 mcp만 등재(§2 정책)하나 **전이 CVE는 pip-audit 게이트가 requirements.txt 트리 전체 해석해 커버** — v1.20.0 배포 시 py3.12 스캔 클린(No known vulnerabilities). `pydantic 2.10.4→2.11.10` 범프(mcp py3.12 요구) 반영.

## 5. 외부 컨테이너 컴포넌트 (SBOM 범위 밖 — POC)
- **SOUP-18 Pulse Physiology Engine 4.3.1 (Apache-2.0)** — pip 의존 아님. 별도 컨테이너(`kitware/pulse:4.3.1`, 엔진 해시 143ad082) + 래퍼(`services/pulse-poc/`: fastapi·uvicorn·pandas 추가). 트윈 HTTP 소비 → **본 pip 기반 `sbom.cyclonedx.json`에 비포함**([SOUP-18](soup-requirements.md)).
- **갭·게이트**: 컨테이너 의존 표면(C++ 엔진 + 전이 + 래퍼 pip)이 pip-audit 미커버. **채택 전 이미지 SBOM/CVE 스캔 필수**(`syft`로 이미지 SBOM 생성 + `trivy`/`grype` 스캔). FMEA F18(RPN 24·D 저감 조치). 현재 POC·미프로덕션이라 본 SBOM `version` 미반영 — 프로덕션 편입 시 별도 컨테이너 SBOM 아티팩트로 등재.

## 6. 갱신 절차
- requirements.txt 변경 = PR + CI(테스트·pip-audit) 통과 + 본 SBOM `version` 증가·컴포넌트 갱신.
- 릴리즈 태그 시 `metadata.component.version`을 릴리즈 버전과 동기(현 1.14.0).

## 출처·관련
