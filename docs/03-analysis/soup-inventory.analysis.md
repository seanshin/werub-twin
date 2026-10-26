# SOUP 인벤토리 (Software of Unknown Provenance) — IEC 62304 §8.1.2

> 작성: 2026-06-18 · 범위: 트윈 서비스(twin-api/worker) 프로덕션 런타임 의존성. 출처: `services/twin/requirements.txt`(핀 고정).
> IEC 62304 SOUP 요구: 각 SOUP의 **용도·기능/성능 요구·알려진 이상(anomalies)·위험**을 문서화. CVE 지속감지=CI `pip-audit` 게이트.

## 0. SOUP 관리 원칙
- **버전 핀 고정**(재현성·형상관리). 변경 = PR + CI(테스트·pip-audit) 통과.
- **CVE 지속 감지**: CI `security` 잡(`pip-audit -r requirements.txt`) — 신규 CVE red. 수용된 저위험은 `--ignore-vuln` + 본 문서 기록.
- **위험 분류**: 네트워크 직접 노출(최고)·데이터/영속·임상 연산·운영. 노출 클수록 검증 강화.

## 1. 네트워크 직접 노출 (최고 위험 — 모든 HTTP 처리)
| SOUP | 버전 | 용도 | 알려진 이상·위험 | 통제 |
|---|---|---|---|---|
| **starlette** | 1.3.1 | ASGI 프레임워크(라우팅·멀티파트) | 0.41.3서 **7개 CVE**(멀티파트 DoS 등) → **1.3.1로 해소**(v1.13.0). | 핀 상향·CI pip-audit |
| **fastapi** | 0.137.1 | API 프레임워크(검증·OpenAPI) | starlette 의존 — 0.115.6→0.137.1 동반 상향(호환 검증 280+ 테스트) | 핀·테스트 게이트 |
| **uvicorn[standard]** | 0.34.0 | ASGI 서버 | 알려진 critical 미보고(스캔) | 내부 바인딩(127.0.0.1)·nginx 앞단 |
| **httpx** | 0.28.1 | 외부 HTTP 클라이언트(HIS·AI·Orthanc) | — | 타임아웃·서킷브레이커·HMAC |
| **pydantic** | 2.10.4 | 입출력 스키마 검증 | V2(안정) | ConfigDict 현대화(v1.13.0) |

## 2. 데이터·영속 (PHI 경계)
| SOUP | 버전 | 용도 | 위험 | 통제 |
|---|---|---|---|---|
| **SQLAlchemy** | 2.0.36 | ORM | SQL 주입(파라미터 바인딩으로 통제) | ORM·바인딩·입력검증 |
| **psycopg[binary]** | 3.2.3 | Postgres 드라이버 | — | 내부망 DB |
| **alembic** | 1.14.0 | 마이그레이션 | 스키마 변경 | CI 라운드트립 검증 |
| **redis** | 5.2.1 | 캐시·잡큐·SSE 버전키 | — | 내부망·TTL |
| **pydantic-settings** | 2.7.1 | 설정 로드 | 비밀=.env(메모리 미저장) | .env 게이트 |

## 3. 임상·연산 (출력 정확성)
| SOUP | 버전 | 용도 | 알려진 이상·위험 | 통제 |
|---|---|---|---|---|
| **numpy** | 2.2.1 | 수치(forecast·prognostic·drift·위험) | 수치 안정성 | 수치 견고성 테스트(퇴화입력) |
| **simpy** | 4.1.1 | DES 시뮬(운영 트윈) | horizon/arrival 상한 미설정 시 폭주 | 입력 상한(하드닝) |
| **neurokit2** | 0.2.13 | 생리 ECG/PPG(0D 아바타) | scipy 의존(0.2.13서 daub 제거·numpy2 호환) | 워커 한정 lazy import |
| **ortools** | 9.11.4210 | OR-Tools CP-SAT(OR 스케줄) | protobuf transitive(CVE-2025-4565·2026-0994 — 비신뢰 protobuf 미파싱·저위험 수용) | 워커 한정·모델크기 상한 |
| **dicom2nifti** | 2.6.1 | DICOM→NIfTI(영상 메시) | 전 슬라이스 동시로드 OOM 이력 → lean 경로 대체 | 메모리 바운드 변환·768m |

## 4. 운영
| SOUP | 버전 | 용도 | 위험 | 통제 |
|---|---|---|---|---|
| **APScheduler** | 3.11.0 | 워커 잡 스케줄(인제스트·forecast·drift·브리핑) | — | enabled 플래그·예외격리 |
| **apprise** | 1.9.3 | 알림 다채널 전송 | URL deref 비밀누출 | TWIN_CH_ 한정·스킴검증 |

## 5. 개발 전용(런타임 비포함, 참고)
pytest·pytest-cov·fakeredis·ruff·PyYAML — 빌드/CI만, 프로덕션 이미지 미포함(Dockerfile 선택 COPY).

## 6. 수용된 잔여 위험(문서화)
- **protobuf**(ortools transitive, ~5.26): CVE-2025-4565(재귀파싱 DoS)·CVE-2026-0994 — 트윈은 비신뢰 protobuf 미파싱(내부 OR 최적화) → 저위험 수용. ortools 상향 시 동반 해소.
- **pip**(빌드도구): 런타임 컨테이너 비노출. 차기 빌드 시 `-U pip`.

## 7. 후속(인증 단계)
- SOUP별 **기능/성능 요구 명세**(IEC 62304 §8.1.2 상세) — 현재는 용도·위험까지.
- 공급망 무결성(해시 핀 `--require-hashes`)·SBOM(CycloneDX) 생성 자동화.
- 본 인벤토리는 [IEC 62304/SaMD 인증 로드맵](iec62304-samd-certification-roadmap.analysis.md) §SOUP 입력.
