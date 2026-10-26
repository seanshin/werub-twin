# twin — 공개판 안내

**twin — about this public edition**

> **EN** — This repository is the public edition of twin v1.20.72-19-g526b4f9. Development continues in a private repository; this edition is its final state with internal working records (reports and replies exchanged with other systems, key-rotation runbooks, server measurements) and operational details removed, licensed under MIT. Operational domains, server addresses and accounts were replaced with example values, and **every password, secret, token and key was emptied to `CHANGE_ME`** — you must set your own before running anything. The table below lists each emptied setting and where it appears.

이 저장소는 **twin v1.20.72-19-g526b4f9 의 공개판**입니다. 개발은 비공개 저장소에서 계속하고, 공개판은 그 최종 상태에서 다음을 빼거나 바꾼 것입니다(MIT).

| 무엇 | 어떻게 |
|---|---|
| 내부 작업 기록 | 다른 시스템과 주고받은 결함 보고 · 회신, 키 교체 런북, 서버 실측 등 44개 문서를 뺐습니다. 소스 주석이 빠진 문서를 가리키는 곳이 남아 있을 수 있습니다 |
| 운영 정보 | 운영 도메인 · 서버 주소 · 서버 계정을 예시 값(`example.org` · 문서용 IP 대역 · `deploy`)으로 바꿨습니다 |
| 🔴 비밀값 | 비밀번호 · 비밀 · 토큰 · 키 **8곳**을 `CHANGE_ME` 로 비웠습니다. **실행 전에 아래 값을 직접 정하십시오** |

## 직접 설정할 값

| 설정 이름 | 있는 곳 |
|---|---|
| `AI_API_KEY` | `.env.example` |
| `AI_MEDICAL_KEY` | `.env.example` |
| `HIS_API_TOKEN` | `.env.example`(비어 있음) |
| `HIS_SERVICE_PASSWORD` | `.env.example`(비어 있음) |
| `ORTHANC_PASSWORD` | `.env.example` |
| `POSTGRES_PASSWORD` | `.github/workflows/ci.yml` |
| `TWIN_SMART_CLIENT_SECRET` | `.env.example`(비어 있음) |
| `TWIN_WCHANNEL_SECRET` | `.env.example`(비어 있음) |
| 문서 · 예시 속 비밀번호 | `.github/workflows/ci.yml` · `docs/04-report/quality-ci-e9.report.md` — 접속 문자열 · 예시 명령의 비밀번호를 `CHANGE_ME` 로 비웠습니다. 실제 값으로 바꿔 쓰십시오 |

- 같은 이름이 여러 곳에 있으면 **모두 같은 값**이어야 하는지(서로 맞물리는 연동 비밀) 확인하십시오.
- 값은 길고 무작위로 만드십시오(예: `openssl rand -base64 32`). 저장소에 다시 커밋하지 마십시오.

## 켜기 전에 기관이 정할 보안 설정

아래 기능은 공개판에서 **설정하지 않으면 안전한 쪽으로 멈추거나 꺼져 있습니다.** 기관의 운영 절차에 맞춰 직접 정하십시오.

| 설정 | 무엇을 정하나 |
|---|---|
| `TWIN_LAUNCH_SECRET` | HIS 와 공유하는 HMAC 서명 키(차트 진입 토큰 · CDS 인증 · 웹 세션 서명). **비어 있으면 웹 로그인과 세션이 모두 꺼집니다**(비밀번호로 대신하지 않습니다). |
| `TWIN_WEB_PASSWORD` | 관리자 보조 로그인(선택). 개인 식별 없이 admin 세션을 만들므로 **운영에서는 비워 두고 HIS 경유 진입만 쓰는 것을 권합니다.** |
| `TWIN_IDENTITY_ENFORCE` | 웹 · API 사이 신원 헤더 서명 검증. 공개판은 **기본 켬**(서명 없거나 틀린 신원은 익명으로 강등). 웹 프록시를 거치지 않는 구성에서만 `false` 로 끕니다. |
| `TWIN_DATABASE_URL` | DB 접속 문자열(비밀번호 포함)을 반드시 넣습니다. 코드 기본값에는 비밀번호가 없어 넣지 않으면 접속하지 못합니다. |

- 코드 안의 개발용 기본값은 운영에서 반드시 환경 변수로 덮어쓰십시오.
- 이 생태계 전체의 소개 · 구축 순서: [werub-his-ecosystem](https://github.com/seanshin/werub-his-ecosystem)
