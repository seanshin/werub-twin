# ADR-001: 디지털 트윈 = 분리형 별도 서비스

> Status: **Accepted** (2026-06-08)

## Context

서버 점검 결과, HIS(Hospital RUN, NestJS 모노레포)에 트윈-인접 모듈(simulator/metaverse/floor/beds/equipment)과 운영 데이터·FHIR R4·AI 연동이 이미 존재. 트윈을 **① 모노레포 확장** vs **② 별도 서비스** 중 어디에 둘지 결정 필요. 배포지는 단일 VM(15GB, GPU없음, 기존 운영 HIS 가동중).

## Decision

**트윈은 분리형 별도 서비스로 구현한다** (Python/FastAPI + SimPy + 자체 DB + 3D 프론트). 기존 HIS 자산은 재작성하지 않고 REST/FHIR/Redis로 **소비**한다.

## Rationale

| 결정 factor | 별도 서비스 우위 |
|-------------|------------------|
| 언어/런타임 | 트윈 코어(DES·ML·물리해석)는 Python 본질 → NestJS 모노레포에 넣어도 사이드카 불가피 |
| 운영 격리 | 실환자 HIS를 무거운 시뮬 잡에서 격리(15GB 단일 VM blast radius) |
| 릴리스 | 미션크리티컬 HIS와 실험적 트윈의 독립 배포 |
| 제품화/경계 | 트윈 "서비스" 패키징, 293모델 HIS 비대화 방지, 자체 바운디드 컨텍스트 |

**유일 약점(데이터 접근)은 해소됨**: HIS가 1768 REST + FHIR R4 + Redis7 보유 → read-mostly 소비로 충분. 트윈은 자체 상태만 소유(HIS write 불필요).

## Consequences

**긍정**
- 트윈 코어를 Python 생태계로 자연스럽게 구현(SimPy/ML/추후 openCARP·SimVascular).
- HIS 안정성 보호, 독립 배포/스케일.

**부정/비용**
- API 홉·데이터 동기화 계층 필요(캐시·이벤트 구독).
- VM에 서비스 1개 추가(리소스 예산 관리 Q5).
- 실시간 위치 피드는 HIS `floor` → Redis pub/sub 브리지 필요.

## 아키텍처 (확정형)

```
[기존] Hospital RUN (NestJS, :4000) ── REST/FHIR R4/Redis ──┐ 데이터·실시간
        beds·admission·icu·emergency·surgery·floor·metaverse·equipment │
[기존] Orthanc DICOMweb (admin basic) ──────────────────────┤ 영상
[기존] WeRU.B AI (example.org/ollama, X-Medical-Key) ────────┤ 예측·영상AI·FHIR
                                                             ▼
[신규] Digital Twin Service (Docker Compose, 기존 스택 옆)
  ├ twin-api (FastAPI): 트윈 레지스트리/상태 API, BFF
  ├ twin-core: 트윈 모델/상태(자체 Postgres DB: twin)
  ├ sim-worker (SimPy): 예측 What-if DES (잡 큐)
  ├ ai-client: WeRU.B 예측/영상 호출 → 트윈 반영
  ├ ingest: HIS REST/FHIR 폴링 + Redis 이벤트 구독 → 트윈 상태
  └ twin-web (Next.js + xeokit): 3D 트윈 + 시나리오 대시보드
  이벤트버스: Redis Streams(전용 또는 공유)
```

## 기존 그린필드 설계 처리
- v0.1~0.3 Design의 K8s/Terraform/Kafka/Neo4j 서술 → **아카이브(향후 클라우드 이전 참고)**.

## 다음
- Phase 1(운영 트윈) 범위를 GAP 기준으로 확정 → 트윈 서비스 스캐폴드(Compose) 착수.
