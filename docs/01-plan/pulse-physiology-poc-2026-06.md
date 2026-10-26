# Pulse Physiology Engine 통합 POC 설계 (2026-06-27)

> 작성: 확장 방향 검토(논문·오픈프로젝트) 후속. 사용자 지시 "확장 가능한 트윈 방향 검토".
> 관련: [biophysical-sim-survey](reference-biophysical-sim-survey-2026-06.md) · [medical-twin-survey §3](reference-medical-twin-survey-2026.md) · [organ-twin-phase4 분석](../03-analysis/organ-twin-phase4.analysis.md)

## 0. 프레이밍 정정 — "신규"가 아니라 "재평가"

Pulse는 **이미 평가 후 미채택된 옵션**이다(2026-06-09 medical-twin-survey §3 등재: "심박·혈압·호흡·혈당·약물대사 실시간 스트림"). 당시 프로젝트는 Pulse 통합 대신 **자체 `sim/organ.py`**(0D Windkessel·FitzHugh-Nagumo·폐 0D·신장 PK, 데모급)를 구현하는 경량 경로를 택했다. 생체물리 서베이의 *문서화된 다음 액션*도 Pulse가 아니라 **openBF**(0D→1D 혈류, CPU, "무의존 검토")·**timeactML**(EP 대리모델)이었다.

따라서 본 POC의 질문은 신규 역량 추가가 아니라:

> **Pulse가 기존 `organ.py`(데모급 0D)를 "임상 검증된 생리 + 치료 개입 동역학"으로 격상할 가치가, 무거운 C++ 의존성을 정당화하는가?**

이 재평가가 정당한 이유: Phase4 분석은 organ.py의 정직한 한계를 **"임상 아님(not clinically validated)"** 으로 명시했다(정직성 100점 항목). Pulse의 차별점이 바로 그 한계를 메운다.

## 1. TL;DR

| 축 | organ.py (현행) | Pulse (POC 대상) | openBF (문서화된 경량 대안) |
|---|---|---|---|
| 영역 | 4개 0D 모델(심혈관·심장AP·폐·신장PK) | **전신** lumped(심혈관·호흡·신장·혈액화학·내분비·약물·환기) | 혈류역학만(1D 맥파) |
| 검증 | ❌ 데모, 명시적 "임상 아님" | ✅ **문헌 검증**(HR/RR/SpO₂/GFR) | 가상인구 검증(기존 SW 일치) |
| 개입 What-if | 정적 파라미터 변형 | ✅ **출혈·약물·환기·산소·패혈증 동역학** | ❌(혈류 형상만) |
| 라이선스 | 자체 | Apache 2.0 | (확인 필요) |
| GPU | 불필요 | **불필요(CPU)** | 불필요 |
| 의존성 무게 | 경량(numpy) | **무거움(C++ 엔진/휠/Docker)** | 중간(Julia 런타임) |
| 언어 | Python | C++ + Python 바인딩 | Julia |

**권고**: Pulse는 organ-twin을 "데모→검증"으로 격상하는 *유일한* 후보지만 **설치 경로 게이트**(아래 §3)가 채택 가부를 좌우한다. POC는 **수직 슬라이스 1개**로 가치 대 비용을 실측한 뒤 채택/기각을 결정하는 *판단 게이트형*으로 설계한다.

## 2. 가치 가설 (POC가 검증할 것)

1. **V&V — 양면(중요 정정)**: organ-twin 출력을 문헌 검증 생리로 대체 → 출력 신뢰도는 상방(organ.py의 "임상 아님" 면책 해소). **그러나** Pulse는 제3자 C++ 엔진 = **SOUP #18**(현 인벤토리 17개 → 18개). IEC 62304상 *자체 FR/PR·알려진 이상·이상 모니터 절차*를 부여하고 V&V 합격기준을 사전정의해야 함(§6 규제·보안 제약). **순효과는 "출력검증 상방 ↔ 의존성 자격부담 증가"의 트레이드오프** — POC가 이 균형을 실측해 판단한다. (단순 "격상" 아님.)
2. **치료 개입 동역학**: NEWS2(통계적 조기경보)에 **기전적 What-if**를 더함 — "수액 1L / 노르에피 / FiO₂ 상향 시 이 환자 vitals 궤적은?" organ.py에 없는 축. 기존 치료 What-if(A4) 트랙의 기전 심화. *이것이 organ.py와 진짜 차별되는 핵심 가치*(중복 아닌 신규 축).
3. **악화 시뮬**: 출혈·패혈증 진행 시나리오 → ICU/병동 악화 조기경보를 기전 모델로 보강(NEWS2 보완).

## 3. ★ 1순위 게이트 — 설치 경로 (S0 실측 완료 2026-06-27)

초기 조사에서 **PyPI `pulse-engine`(0.2.14)은 동명의 무관 패키지**(deps에 langchain/yt-dlp/twikit)임을 확인. Kitware 공식 문서·discourse 검증 결과 **공개 PyPI 휠 부재 → Python API는 소스 빌드 전용**(CMake `-DPulse_PYTHON_API:BOOL=ON` 후 PYTHONPATH에 소스 python + 컴파일 `.so`; HowTo는 상대경로 state 때문에 `install/bin`에서 실행). 세 경로 판정:

- (a) prebuilt 휠(manylinux) — **❌ 부재**(소스 빌드 전용 확인). 기각.
- (b) 트윈 이미지 내 소스 빌드 — 불필요(아래 (c)가 우월).
- (c) **별도 마이크로서비스** — ✅ **채택**. 결정적 발견: **공식 `kitware/pulse` Docker 이미지가 Docker Hub에 존재**(Apache 2.0). 트윈은 HTTP로 소비 → 본체 C++ 의존성 0, 기존 분리형 아키텍처(AI서버 패턴)와 동형.

| 이미지 태그 | 압축크기 | 갱신 | 비고 |
|---|---|---|---|
| `kitware/pulse:4.3.1` | ~1.4 GB | 2024-10-16 | 최신 엔진. Python(`PyPulse`) import 가능성 **스모크테스트 필요** |
| `kitware/pulse:jupyter_3.0.1` | ~933 MB | 2020-07-15 | Python-ready 확정(Jupyter), 단 엔진 구버전(3.0.1) |

**S0 판정**: 경로 = **(c) 사전빌드 이미지 래핑** — 설계서 초기의 "C++ 빌드 상방 리스크"가 **공식 이미지로 해소**. 1.4GB는 15GB VM 예산 내(현 HIS/PACS/AI 공존 헤드룸은 VM에서 확인). Python 모듈 = **`PyPulse`**(`pulse.engine.PulseEngine`·`pulse.cdm.bind`), 단 "No module named PyPulse" 류 셋업 마찰 보고 있음 → 스모크테스트로 검증.

**S0 기능 검증 완료(2026-06-27, 배포 VM `deploy@198.51.100.73`서 실행)**:
- `docker pull kitware/pulse:4.3.1` 성공(Docker 29.4.2·디스크 44G 여유).
- 이미지에 Python 모듈 `/pulse/python/pulse/` + 컴파일 엔진 `/pulse/bin/PyPulse.cpython-39-...so` 실재. Python 3.9.2·pip 20.3.4.
- **유일 갭 = `pandas` 미동봉**(import 체인 engine→io.plots→pandas). `pip install pandas` 한 줄로 해결 → Dockerfile 반영.
- `/pulse/bin/states/`에 **사전안정화 state 28개**(`StandardMale@0s`·`DefaultFemale@0s`·`Tachycardic@0s`·`Ventilated@0s`...) → `eStartType.State`로 **즉시 로드**(§4.1 "정상상태 안정화 시간" 우려 완화. 단 *임의 환자 vitals 역산*은 S1 과제로 잔존).
- HowTo 개입 예제 다수(`SubstanceInfusion`·`Arrhythmia_CPR`·`TensionPneumothorax`·`Hemorrhage`...) → 가치가설 #2 직결.
- **기능 스모크 통과**: `StandardMale@0s` 로드 → `advance_time_s(10)` → `pull_data()` = `HR 72·MAP 95.3·SBP 114.3·SpO₂ 0.97·RR 12`(생리 정상). API = `SEDataRequest.create_physiology_request(...)` + `SEDataRequestManager` + `serialize_from_file` + `advance_time_s` + `pull_data`(출력 첫 컬럼=SimTime).

**→ S0 종결. 다음 S1**: 이미지에 얇은 FastAPI 래퍼(`FROM kitware/pulse:4.3.1` + `pip install pandas` + `/simulate` 엔드포인트, `/pulse/bin` WORKDIR) → (c) 마이크로서비스. 트윈은 `clients/`에 HTTP 클라이언트 추가(AI/HIS 패턴). **S1 1순위 = 캘리브레이션 수렴 실측(§4.1)** — 28개 state는 *전형* 환자라, ICU 실측 vitals로 환자 근사 가능한지 검증.

## 4. POC 범위 (수직 슬라이스 1개)

악화 시나리오 **1건**(예: 출혈성 쇼크 또는 초기 패혈증)으로 끝단까지:

1. Pulse 엔진 인스턴스화 → 환자 1명(인구통계 + §4.1 캘리브) → 정상상태 안정화 → 개입(출혈/수액) 적용 → vitals 스트림(HR/SBP/SpO₂/RR/체온) 읽기.
2. 출력을 **기존 organ 라우터 계약에 매핑**(`/api/v1/organ/*` 응답 스키마 — 백엔드 엔진만 교체, 소비측 최대한 무변경). 단 Pulse는 변수·충실도가 달라 **매핑이 손실적이거나 스키마 확장 필요**할 수 있음(검증 항목). "출력 인터페이스 불변"은 *목표*이지 보장 아님.
3. **organ.py vs Pulse 동일 시나리오 비교표**: 출력 차이·검증 근거·런타임·이미지 크기·결정성.
4. NEWS2 산출과 병치 — 기전 궤적이 통계 경보와 일치/선행하는지 1 케이스 정성 확인.

**비범위**: 풀 다장기 커플링, 실시간 SSE 스트리밍 프로덕션화, 다환자, 약물 라이브러리 전수. (채택 결정 후 별도.)

### 4.1 ★ 기술 정합성 — 캘리브레이션 근본 불일치 (핵심 리스크)

organ.py와 Pulse는 환자 적합 방식이 **근본적으로 다르다**:
- **organ.py = 기술적(descriptive)**: 단일 스냅샷에 파라미터를 맞춤(`calibrate_cardiovascular`: HR+수축기 → MAP 추정 → 체혈관저항 R **닫힌형 역산**). 임의 vitals를 즉시 재현.
- **Pulse = 생성적(generative)**: vitals가 기전에서 *창발*. 환자는 주로 **인구통계(나이·성별·키·몸무게)**로 정의되고, 비정상 vitals(예: HR 110·SBP 85)는 직접 강제 불가 — 그 상태를 만드는 **insult(출혈량·감염·약물)를 역으로 찾아야** 함(역문제). 게다가 개입 전 **정상상태 안정화**에 sim 시간 소요.

**함의**: "ICU 실측 vitals로 환자별 캘리브" 가정이 Pulse에선 자명하지 않다. POC는 **단일 환자에서 측정 vitals로 수렴 가능한지(또는 근사 가능한지)** 를 반드시 실측해야 하며, 불가하면 가치 가설 #2(개입 동역학)의 *환자 특이성*이 약화된다(인구통계 기반 "전형 환자" What-if로 격하). 이 검증이 S1의 1순위 산출물.

## 5. 채택 결정 기준 (POC 종료 시)

다음 **전부** 충족 시에만 채택:
- [ ] 설치 경로 (c)[또는 (a)] 실현 — 트윈 본체에 C++ 빌드 의존성 강제 안 함.
- [ ] CPU 단일 환자 sim 지연이 온디맨드 호출에 허용 범위(목표 < 수 초, 정상상태 안정화 포함).
- [ ] Docker 이미지/풋프린트가 15GB VM 예산 내(현 가동 HIS/PACS/AI와 공존).
- [ ] **캘리브레이션 수렴**(§4.1) — 측정 vitals로 환자 근사 가능, 불가 시 가치가 "전형 환자 What-if"로 격하됨을 수용할지 명시.
- [ ] **결정성** — 동일 입력 → 동일 출력(의료 SW 재현성·V&V 전제).
- [ ] **SOUP #18 자격 가능**(§6) — Pulse에 FR/PR·알려진 이상·모니터 절차 부여가 현실적.
- [ ] organ.py 대비 **검증 가치가 명확**(개입 동역학 = 신규 축) — 단순 중복 아님.

**미충족 시 기각 → 문서화된 경량 대안으로 폴백**: openBF(혈류 0D→1D, "무의존 검토") 또는 timeactML류 EP 대리모델 제안(AI서버 트랙). 기각도 정당한 산출물(중복 회피 근거 기록).

## 6. 규제·보안 제약 (POC가 준수할 경계)

채택 시 트윈의 기존 규제·보안 규율을 **그대로 상속**해야 한다 — POC 단계에서 위반 여부를 사전 점검한다:

- **SOUP #18 (IEC 62304)**: Pulse는 제3자 엔진 = 새 SOUP. 현 `docs/05-regulatory/soup-requirements.md`(17개) 형식대로 **기능요구·성능요구·알려진 이상·이상 모니터 절차**를 작성하고 SBOM(`sbom.cyclonedx.json`)·FMEA에 반영해야 한다. Apache 2.0 확인 외 **번들 데이터/모델의 라이선스**도 점검.
- **신뢰경계 불변**([[twin-trust-boundary]]): 트윈 보안 전체가 "**twin-api 외부 미노출**"에 의존하고 `tests/test_compose_isolation.py`가 모든 published 포트의 `127.0.0.1` 바인딩을 강제(회귀가드). §3(c) Pulse 마이크로서비스는 **내부 전용**이어야 하며 이 테스트를 통과(외부 노출·신규 published 포트 금지)해야 한다.
- **PHI 경계·감사**: 트윈→Pulse 호출 시 환자 vitals = **PHI가 내부 서비스 경계를 통과**. organ.py의 규율(온디맨드·미저장·`PHI_ACCESS` 감사)을 Pulse 경로에도 적용. Pulse 서비스는 vitals를 영속하지 않고, 호출은 트윈 감사로그에 남긴다. 가능하면 **비식별 입력**(인구통계+vitals만, 식별자 제외)으로 최소화.

## 7. 마일스톤·공수 (추정)

| 단계 | 산출물 | 공수 |
|---|---|---|
| ~~S0 설치 게이트~~ | ✅ **종결**(2026-06-27): 경로(c)=`kitware/pulse:4.3.1` 래핑·VM 기능 스모크 통과(state 로드→advance→vitals 정상)·갭=pandas 1줄 | 완료 |
| S1 수직 슬라이스 | 🟡 **대부분 완료**(2026-06-27): ★캘리브 수렴+개입동역학 입증 + **마이크로서비스 빌드·VM 격리배포·HTTP 끝단 검증 통과**(아래 §7.2). 잔여=트윈측 HTTP 클라이언트 | 0.5일(잔여) |
| ~~S2 비교·검증~~ | ✅ **완료**(§7.3): 비교표·결정성(바이트동일)·런타임(50s/600s)·NEWS2 예측병치 | 완료 |
| ~~S3 결정~~ | ✅ **조건부 채택**(§7.4): 비동기 악화예측·What-if 용도 한정, SOUP#18+실데이터 게이트 | 완료 |

> 공수는 설치 경로·캘리브 수렴 결과에 민감(둘 다 S0/S1의 미지수). C++ 소스빌드로 빠지면 S0 상방.

### 7.1 S1 핵심 실험 결과 (2026-06-27, VM 실측) — POC 최대 리스크 2개 긍정

`StandardMale@0s` + 우하지 출혈(`SEHemorrhage`) severity 스윕, 240s 궤적:

| severity | t=240s HR | MAP | SBP | 임상 해석 |
|---|---|---|---|---|
| 0.3 | 77 | 95.0 | 112 | 경증 보상 |
| 0.5 | 82 | 94.6 | 110 | 중등 보상 |
| 0.7 | 87 | 94.6 | 109 | 압수용체반사 빈맥↑·MAP 보상유지 |

- **가치가설 #2(개입 동역학) 입증**: 압수용체 반사로 HR 상승하며 MAP 보상 유지 = 교과서적 *보상성 출혈쇼크*. organ.py(정적 파라미터 맞춤)는 산출 불가한 기전 궤적.
- **§4.1 역문제 수렴 = 가망**: severity↔HR 매핑 단조(0.3→77·0.5→82·0.7→87) → 측정 vitals로 insult 튜닝이 풀리는 문제. "전형 환자로 격하" 리스크가 완화됨(완전 해소는 실환자 vitals 대조 시).
- 단 240s는 *보상기*만 — 비보상(MAP 붕괴)은 더 긴 sim/고severity 필요(정상 동작, 별도 확인).

### 7.2 마이크로서비스 (c) — 빌드·배포·HTTP 검증 (2026-06-27, VM)

산출물: `services/pulse-poc/{Dockerfile,app.py}`(레포 커밋 대상).
- **Dockerfile**: `FROM kitware/pulse:4.3.1` + `pip install pandas fastapi uvicorn`(pip 업그레이드). 빌드 12s 성공.
- **app.py**: FastAPI 래퍼 — `GET /health`·`GET /states`(28종)·`POST /simulate`(state+actions[hemorrhage]+duration/sample → vitals 궤적). 무상태·로그파일 비활성(PHI 비영속).
- **배포**: VM에 `pulse-poc` 컨테이너 기동, **`127.0.0.1:8300` 바인딩**(신뢰경계 준수·기존 compose 미접촉·`--restart unless-stopped`). 2초 내 health up.
- **HTTP 끝단 검증**: `POST /simulate`(StandardMale+출혈sev0.6/180s) → 혈액량 5489→5099mL(−390)·CO 5.79→5.34·HR 72→81·MAP/SBP 점강. 기전 일관. **혈액량·CO 등 기전 상태변수 = organ.py에 부재한 축**(차별 가치 #2 실증).
- 트윈 소비측(`clients/pulse.py` HTTP 클라이언트 + organ 라우터 매핑)은 미작성(잔여).

### 7.3 S2 비교·검증 (2026-06-27, VM+트윈 .venv 실측)

**organ.py vs Pulse — 동일 자극(우하지 출혈) 기준 head-to-head:**

| 차원 | organ.py | Pulse(pulse-poc) |
|---|---|---|
| 패러다임 | 기술적(스냅샷 파라미터 적합) | 생성적(기전 궤적 창발) |
| 런타임 | **0.54 ms**(즉시) | **wall 50.3s / 600s-sim**(~12× 실시간) |
| 임의 vitals 재현 | ✅ 즉시(HR120/SBP88 닫힌형) | ⚠️ 역문제(insult 튜닝, §4.1) |
| 시간진화·개입 | ❌ 없음 | ✅ 출혈→보상→비보상 궤적 |
| 기전 상태변수 | ❌(혈액량·실CO 부재; CO는 SV·HR 산술) | ✅ 혈액량 5489→3966mL·CO 5.79→3.86 |
| 결정성 | ✅(순수 numpy) | ✅ **두 실행 바이트 동일** |
| 검증 | ❌ 데모("임상 아님") | ✅ 문헌 검증 + Class III 출혈(~28% 소실서 저혈압) 일치 |

→ **상보적, 대체 아님**. organ.py는 *즉시 스냅샷 적합*(인터랙티브), Pulse는 *느린 기전 예측*(비동기 What-if/예후). **런타임 발견이 §5 기준을 정정**: Pulse는 서브초 인터랙티브 부적합 → **비동기 악화예측·치료 What-if 용도**가 정합(이 용도는 인터랙티브 아님).

**NEWS2 병치 — 가치가설 #3 실증** (출혈 sev0.8/600s 궤적을 트윈 `news2_score`에 통과):

| t | HR | SBP | NEWS2 | band |
|---|---|---|---|---|
| 0s | 72 | 114 | 0 | low |
| 300s | 94 | 107 | 2 | low |
| 540s | 114 | 97 | 4 | low |
| 600s | 120 | 88 | **5** | **medium** |

t=0 스냅샷 NEWS2=0(정상으로 보임) → Pulse가 출혈 전진 시뮬 → NEWS2가 0→5(medium)로 상승하는 악화를 **~10분 앞서 예측**. NEWS2 단독=시점 점수(예측 불가). **Pulse+NEWS2 = 반응형→예측형 조기경보** — 이것이 organ.py로 불가능한 통합 가치의 핵심.

### 7.4 ★ S3 — 채택 결정 (2026-06-27)

**판정: 조건부 채택(CONDITIONAL ADOPT) — 용도 한정.**

POC가 §5 기준을 실측한 결과:

| 기준 | 결과 |
|---|---|
| 설치 경로 (c) | ✅ 공식 이미지 래핑·VM 배포·HTTP 검증 |
| 런타임 | ⚠️ 서브초 아님(50s/600s-sim) → **비동기 전용** |
| 이미지/풋프린트 | ✅ ~1.4GB, 15GB VM 내 |
| 캘리브 수렴(§4.1) | 🟡 단조 매핑=가망, **실데이터 검증 미완**(데모 state=전형환자) |
| 결정성 | ✅ 바이트 동일 |
| SOUP #18 자격 | 🟡 가능하나 부담 추가 |
| 검증 가치 vs organ.py | ✅ 명확(개입 동역학·기전 상태변수·NEWS2 예측) |

**채택 범위(한정)**: Pulse를 **비동기 기전 악화예측·치료 What-if** 역량으로 도입 — NEWS2를 *예측형*으로 격상(가치 #3). **organ.py 대체 아님**(인터랙티브 스냅샷은 organ.py 유지). **환자별 정밀 적용은 보류** — 실 ICU vitals 대조로 §4.1 역문제 검증 후.

**채택 게이트(트윈 본체 통합 전 선결)**:
1. ✅ **SOUP #18 자격**: `soup-requirements.md` §5 SOUP-18 + FMEA F16~F19 + SBOM §5 작성(2026-06-27, commit ce2ce9b).
2. **실데이터 캘리브 검증**([[project-realdata-transition]]): 데모 state→실환자 vitals 근사 정확도 측정. **(외부 게이트=실데이터 전환 미완)**
3. ✅ **이미지 CVE 스캔·하드닝**: trivy 실증(CRITICAL 36→13·HIGH 997→384, 래퍼 apt 업그레이드). 잔여 13 CRIT=Debian 미패치(격리 완화). **CI `pulse-image-scan` 잡 자동화**(trivy `--ignore-unfixed` fixable CRIT 게이트, fixable=0 GREEN 실증).
4. ✅ **compose 편입**: `docker-compose.yml`에 `pulse-poc` 추가(`pulse` 프로파일=기본 미기동·프로덕션 비활성·127.0.0.1:8300·twin-net). `test_compose_isolation` 통과. VM compose 관리 전환·healthy·기존 서비스 무영향(2026-06-27).

**통합은 별도 feature plan/PDCA로 분리**(본 POC는 *판단*까지). 폴백 불요(채택). 기각 시 대안이던 openBF는 혈류만 다뤄 본 가치(전신 개입·NEWS2 예측)를 못 냄 → Pulse 우위 확인.

### 7.5 게이트 2 — 이미지 CVE 스캔 (2026-06-27, VM trivy 실측)

| 이미지 | CRITICAL | HIGH | 출처 |
|---|---|---|---|
| baseline `kitware/pulse:4.3.1` | 36 | 997 | os-pkgs 1027 / lang-pkgs 6(protobuf·jar) |
| **하드닝 `pulse-poc:0.2`**(래퍼 apt 업그레이드) | **13** | **384** | fixed 23 CRIT 전량 제거·엔진 정상 유지 |

- 거의 전량 Debian 11 베이스 OS CVE(이미지 2024-10·apt 미업그레이드). 래퍼 `apt-get upgrade`로 64%/61% 저감.
- 잔여 13 CRITICAL = Debian **미패치**(will_not_fix 5·affected 4·fix_deferred 4) → 베이스 마이그레이션 없이는 불가 → **내부 전용(127.0.0.1) 격리로 완화**(F17). protobuf HIGH 2종(CVE-2025-4565·2026-0994)은 트윈 ortools와 동일 수용 posture.
- VM 배포본 = `pulse-poc:0.2`(하드닝). 잔여 조치 = 스캔 CI 자동화·신규 CRIT 게이트.

## 8. 리스크

- **캘리브레이션 역문제**(§4.1·최상위): 측정 vitals 미수렴 시 환자 특이성 상실 → "전형 환자 What-if"로 격하. S1에서 조기 판정.
- **SOUP 자격부담**: 채택 = 규제 산출물 4종(SBOM·SOUP요구·V&V·FMEA) 갱신 의무 추가. 출력검증 이득과 상쇄(§2-1).
- **이름 스쿼팅 혼동**(해소): 공개 PyPI `pulse-engine`은 Pulse 아님 — 반드시 Kitware gitlab(`gitlab.kitware.com/physiology/engine`) 출처 사용.
- **경량 ethos 역행**: 프로젝트는 일관되게 ROM/대리모델(경량 CPU)을 선호. Pulse는 무거움 → §3(c) 마이크로서비스로 격리해야 정합.
- **개인화 한계**: Pulse는 *집단* 생리 엔진(영상 기반 환자별 정밀화 약함). 격상은 "기전·검증"이지 "개인화 정밀도"가 아님 — 가치 가설을 과대 표기 금지.
- **중복 위험**: organ.py와 영역 겹침. §5 기준으로 "검증 가치 명확"(개입 동역학) 통과 못 하면 기각이 정답.

## 9. 출처
Pulse: pulse.kitware.com(Apache 2.0·Python 바인딩·CPU) · gitlab.kitware.com/physiology/engine · medical-twin-survey §3 · biophysical-sim-survey(openBF·timeactML 대안).
