# openBF 1D 혈류역학 POC (openbf-1d-hemodynamics)

> PDCA **Plan/POC** · 2026-07-04 · 서베이(reference-biophysical-sim-survey-2026-06 §2·§5-2)가 "채택 검토·무의존(Julia 통합 비용 평가)"로 지목한 후보의 S0 타당성. Pulse POC([pulse-physiology-poc](pulse-physiology-poc-2026-06.md)) 선례 방법론 준용.
>
> 목적: `sim/organ.py`의 **0D Windkessel → 1D 맥파 전파** 격상이 Julia 엔진 통합 비용을 정당화하는지 판단(판단까지가 POC 범위).

## 1. 배경·목적
현 `sim/organ.py::windkessel`은 **0D 2-element Windkessel**(단일 구획·비커플) — 수축/이완/MAP + 일반 동맥압 파형(데모급). 공간 전파·반사파·부위별 혈류역학 없음.

**openBF**는 유한체적 **1D 혈류**(MUSCL) + 출구 0D Windkessel 커플 — 동맥망을 따라 **맥파 전파·반사파·부위별 압력/유량 파형·맥파속도(PWV)** 산출. CPU·무GPU. 심혈관 아바타 0D→1D 격상 경로.

## 2. S0 타당성 — 배포·요구사항 (웹 확정)
| 항목 | 값 | 출처 |
|---|---|---|
| 라이선스 | **Apache 2.0** (Pulse와 동류·수용 가능) | github INSIGNEO/openBF |
| 언어/런타임 | **Julia 1.11+** (문서 1.11.2) | quickstart |
| 설치 | `pkg> add https://github.com/INSIGNEO/openBF.git` (**미등록 패키지·URL 설치**) | quickstart |
| 실행 | `using openBF; run_simulation("input.yml"; verbose, out_files, save_stats)` (Julia API) | quickstart |
| 입력 | **YAML**(혈관망·혈액물성·수치 솔버 파라미터) | config |
| 출력 | `.last`(최종 심주기 파형)·`.out`(전체)·`.conv`(수렴)·per-artery 파일 | quickstart |
| 자원 | **~500MB/job·출력<100MB·CPU** (15GB VM 적합) | figshare/IOP 2024 |
| 공식 Docker 이미지 | **없음** ⚠️ (Pulse는 kitware/pulse 존재 — 차이점) | 검색 |
| Python 바인딩 | **없음** ⚠️ | 검색 |

### 2.1 S0 설치 스모크 (VM 실측·2026-07-04)
- 환경: `julia:1.11-bookworm` 컨테이너(--cpus=2)·VM load 0.42·6.9G free.
- **✅ 통과**: `Pkg.add(url=openBF.git)` **설치+precompile = 54초**(1회·이미지 빌드시 흡수)·`using openBF` 로드 **1초**·`run_simulation` 정의 확인. **우려보다 통합 비용 낮음** — Julia precompile이 빠름(openBF 의존 그래프 경량). 공식 이미지 부재의 실질 부담이 작음(자체 이미지 빌드 1줄 수준).

## 3. 통합 경로 (organ.py와 openBF)
공식 Docker/Python 바인딩 부재 → Julia 런타임 필수. 3안:
- **(a) in-process PyJulia/juliacall** — twin 프로세스에 Julia(~500MB+) 유입. 무겁고 Python↔Julia 결합. **비권장**(신뢰경계·SBOM 오염).
- **(b) 래퍼 마이크로서비스 ⭐권장** — `services/openbf-poc/`: Julia 베이스 이미지 + openBF + 얇은 HTTP 래퍼(Julia HTTP.jl 또는 요청당 스크립트 실행). 트윈은 내부 HTTP(`127.0.0.1`·`openbf` 프로파일·twin-net)로 소비. **pulse-poc 선례와 동형** — twin 런타임 무오염·격리·프로파일 게이트.
- **(c) 자체 이미지 빌드** — 공식 이미지 부재라 (b)의 전제. Julia + openBF precompile을 이미지에 굽는다(빌드 1회, 런타임 즉시).

**Pulse와의 핵심 차이**: Pulse는 공식 `kitware/pulse` 이미지가 있어 S0가 `docker pull`로 끝났으나, **openBF는 자체 Julia 이미지 빌드+precompile 필요** → 통합 비용이 Pulse보다 높음.

## 4. 가치 평가 (0D→1D)
- **1D 추가 능력**: 맥파 전파·반사파·부위별 압력/유량·**PWV(동맥경직 지표)**·후부하 파형 리얼리즘.
- **입력 게이트**: openBF는 **동맥망 기하**가 필요. 환자별 기하는 영상 게이트(#2 CT류). **v1=대표 동맥망**(예: ADAN·표준 55/56-vessel 네트워크, 문헌 공개) — Pulse의 "전형환자" 접근과 동형.
- **트윈 소비면 현실**: 현재 트윈 임상 표면(위험엔진·NEWS2·아바타)은 **부위별 혈류역학을 소비하지 않음**. organ.py 파형은 아바타 시각화·데모용. → 1D의 **증분 임상가치는 중간**(특정 드라이버 부재 시).

## 5. S0 판정 (스모크 완료·확정)
- **타당성**: ✅ 기술적으로 가능·**용이**(Apache2·CPU·VM 적합·(b) 경로 명확·설치 54초 실측).
- **비용**: **당초 우려보다 낮음** — Julia precompile 54초(1회·이미지 흡수). 공식 이미지 부재의 실질 부담 작음. 잔여 비용=Julia HTTP 래퍼 신규 작성 + 대표 동맥망 YAML 큐레이션(중간).
- **가치**: **중간** — 트윈 임상 표면(위험엔진·NEWS2·아바타)이 **부위별 혈류역학을 아직 소비하지 않음** → 명확한 임상 드라이버 부재. 이게 진짜 게이트(기술 아님).
- **확정 권고**: **조건부 보류 (기술 게이트 아님·수요 게이트)**. 설치 타당성은 입증됐으나, **소비면 수요가 없어** 0D→1D 격상 자체로는 ROI 불충분. 착수 트리거: ① 동맥경직/PWV 임상 기능 요청 ② 대동맥/후부하 혈류역학 코호트 분석 ③ 아바타 1D 파형(반사파) 시각화 요구 — 셋 중 하나 확보 시 §6 S1 즉시 착수(설치 게이트 이미 통과). 그 전까지 **timeactML(EP 대리모델·R3 실시간화, 서베이 §5-1)** 또는 트윈 소비면 기능이 우선.

## 6. 다음 단계 (드라이버 확보 시 S1)
1. `services/openbf-poc/` Julia 이미지 빌드(openBF precompile) + HTTP 래퍼(`/health`·`/simulate` YAML 네트워크→파형).
2. 대표 동맥망(ADAN 등) YAML로 표준 파형 재현·검증(문헌 대조).
3. organ.py 0D vs openBF 1D 비교(상보/대체 판정, Pulse S2 방법).
4. 채택 시 SOUP 등재·CVE 스캔·compose 격리(pulse-poc 게이트 준용).

## 출처
openBF: github.com/INSIGNEO/openBF · docs insigneo.github.io/openBF · Physiol Meas 2024(IOP 10.1088/1361-6579/ad9663·PubMed 39577091) · 서베이 [reference-biophysical-sim-survey-2026-06](reference-biophysical-sim-survey-2026-06.md).
