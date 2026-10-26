# MCP-FHIR 질의 서버 연동 가이드

> 트윈 MCP 서버(v1.20.2)에 임상 LLM 에이전트를 연결하는 방법. 참조 구현: [`services/twin/examples/mcp_client_demo.py`](../services/twin/examples/mcp_client_demo.py) · 서버 구현: `services/twin/twin/mcp_server.py` · 기능 계획: [features/mcp-fhir-server.plan.md](01-plan/features/mcp-fhir-server.plan.md).

## 1. 개요
트윈은 기존 읽기 표면(위험투영·NEWS2·환자개요·코호트·FHIR·SBAR·임상요약·검사·약물·대화형·워크리스트)과 쓰기(writeback)를 **표준 Model Context Protocol 도구**로 노출한다. 외부 임상 LLM 에이전트(Claude 등)가 트윈/HIS를 대화형으로 질의·기록할 수 있다. **새 지능이 아니라** 기존 서비스 함수의 표준 어댑터.

- 전송: **streamable-HTTP**(stateless·JSON-RPC), 엔드포인트 `/mcp/`(트레일링 슬래시; `/mcp`는 307 리다이렉트).
- 활성화: 서버 env `MCP_ENABLED=true`(off면 미마운트). writeback은 `MCP_WRITEBACK_ENABLED=true` 추가.
- **노출 범위**: 현재 **내부 전용**(nginx는 웹만 프록시·twin-api 8200 외부 미노출). 접근=VM 로컬 또는 SSH 터널. 외부 노출은 별도 결정(DNS 리바인딩 allowlist `MCP_ALLOWED_HOSTS`).

## 2. 인증 (다층 신뢰경계·fail-closed)
| 계층 | 방법 | 적용 |
|---|---|---|
| 전송 | `X-API-Key: <twin_api_key>` 또는 `Authorization: Bearer <key>` | 전체 `/mcp` — 미설정 503·무효 401 |
| PHI 도구 | `X-Twin-Role: admin` | 환자 관련 전 도구(코호트 제외) — 미충족 시 도구 `FORBIDDEN` |
| writeback | `X-Twin-User: <clinician>` + 활성 SMART on FHIR 세션 | 쓰기 3종 — 세션 없으면 403 `SMART_SESSION_REQUIRED` |
| 감사 | 자동 | 전건 `PHI_ACCESS ... endpoint=mcp:<tool>` → `audit_logs` |
| PHI 가드 | 자동 | 자유텍스트 인자에 식별자 추정 숫자열 → `PHI_SUSPECTED` |
| **응답 비식별** | `mcp_deidentify`(**기본 ON·안전**) | 모든 도구 응답의 **직접 식별자 필드**(FHIR `name`·`identifier`·`address`·`telecom`·`birthDate`·개요 `mrn`) 재귀 마스킹(`[비식별]`)·`meta.deidentified=true`. 원내 인증된 소비자가 PHI 원문이 필요하면 **admin이 `MCP_DEIDENTIFY=false`** 결정 → 원문 반환 + `meta.deidentified=false`(감사에서 식별). ※ 완전 비식별(HIPAA Safe Harbor 18종) 아님 — 명백한 직접 식별자 필드만. |

## 3. 도구 카탈로그 (15종)
**읽기 (12)** — `twin_risk_projection`·`twin_early_warning`(NEWS2)·`twin_patient_overview`·`twin_cohort_kpi`(비PHI·api-key)·`fhir_read`·`fhir_search`·`twin_handoff`(SBAR)·`twin_clinical`·`twin_labs`·`twin_drug_check`(DUR)·`twin_narrative_ask`(대화형)·`twin_worklist`(트리아지).

**쓰기 (3, `MCP_WRITEBACK_ENABLED=true`일 때만)** — `twin_writeback_risk`·`twin_writeback_sbar`·`twin_writeback_soap`.
- **인간 확인 루프**: `confirm=false`(기본) → 프리뷰만·미기록. `confirm=true` → 실제 기록(단, 활성 SMART 세션 필수). LLM 단독 쓰기 불가.

## 4. 연결 예제 (검증됨)
```python
import asyncio, os
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async def main():
    headers = {"X-API-Key": os.environ["TWIN_API_KEY"], "X-Twin-Role": "admin"}
    async with streamablehttp_client("http://127.0.0.1:8200/mcp/", headers=headers) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools           # 15개
            res = await s.call_tool("twin_cohort_kpi", {})  # 비PHI 집계
            print(res.content[0].text)

asyncio.run(main())
```
전체 예제: `services/twin/examples/mcp_client_demo.py`. **라이브 검증(2026-07-04)**: initialize(server=twin-mcp)→tools/list 15→`twin_cohort_kpi` 실데이터 반환.

## 5. 클라이언트 등록 (예: Claude Code / 에이전트)
MCP 클라이언트 설정에 streamable-HTTP 서버로 등록(내부 접근 가능 위치에서):
```jsonc
{
  "mcpServers": {
    "twin": {
      "type": "http",
      "url": "http://127.0.0.1:8200/mcp/",
      "headers": { "X-API-Key": "<twin_api_key>", "X-Twin-Role": "admin" }
    }
  }
}
```
외부 접근이 필요하면 SSH 터널(`ssh -L 8200:127.0.0.1:8200 ...`) 또는 별도 게이트웨이(향후 결정) 사용. 외부 노출 시 `MCP_ALLOWED_HOSTS`에 접근 호스트 추가 필요.

## 6. 운영 노트
- **PHI**: 결과는 온디맨드·트윈 미저장(`meta.stored=false`)·미캐시. FHIR passthrough는 일시 사용.
- **writeback 활성화**는 governance 사인오프 사안(LLM→의료기록). 켜도 confirm+SMART 세션 이중 게이트로 LLM 단독 기록 차단.
- 도구 결과는 기존 `{data, meta}` 규약(+`meta.via=mcp`) 텍스트(JSON) 반환.
