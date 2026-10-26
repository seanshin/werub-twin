"""MCP-FHIR 질의 서버 클라이언트 예제 — 임상 LLM 에이전트가 트윈에 연결하는 최소 코드.

트윈 MCP 서버(streamable-HTTP)에 표준 MCP 프로토콜로 접속: initialize 핸드셰이크 →
tools/list → tools/call. 실제 에이전트 통합의 참조 구현이자 프로토콜 적합성 검증용.

전송 인증: X-API-Key(twin_api_key). PHI 도구는 X-Twin-Role: admin 추가. writeback은
X-Twin-User(활성 SMART 세션) + confirm=true 필요.

실행(내부 전용 — VM 로컬 또는 twin-api 컨테이너 내):
    TWIN_API_KEY=<key> python mcp_client_demo.py [base_url]
    기본 base_url = http://127.0.0.1:8200/mcp/
"""
from __future__ import annotations

import asyncio
import os
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main(base_url: str) -> int:
    key = os.environ.get("TWIN_API_KEY")
    if not key:
        print("TWIN_API_KEY 미설정", file=sys.stderr)
        return 2
    headers = {"X-API-Key": key, "X-Twin-Role": "admin", "X-Twin-User": "mcp-demo"}

    async with streamablehttp_client(base_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"✔ initialized — server={init.serverInfo.name} v{init.serverInfo.version}")

            tools = (await session.list_tools()).tools
            print(f"✔ tools/list — {len(tools)}개")
            for t in tools:
                print(f"    - {t.name}")

            # 비PHI 집계 도구 호출(api-key만으로 충분)
            res = await session.call_tool("twin_cohort_kpi", {})
            body = res.content[0].text if res.content else ""
            print(f"✔ call twin_cohort_kpi — isError={res.isError} · {body[:80]}")
    return 0


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8200/mcp/"
    raise SystemExit(asyncio.run(main(url)))
