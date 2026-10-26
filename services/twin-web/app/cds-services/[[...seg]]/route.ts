// CDS Hooks 공개 프록시 — twin-api /cds-services/*로 전달.
// 쿠키 게이트 제외(미들웨어), 키 미주입. CDS 자체 HMAC Bearer는 그대로 통과시켜 twin-api가 검증.
import { NextRequest } from "next/server";

const BASE = process.env.TWIN_API_INTERNAL || "http://twin-api:8200";

async function handler(req: NextRequest, ctx: { params: Promise<{ seg?: string[] }> }) {
  const { seg } = await ctx.params;
  const path = "cds-services" + (seg && seg.length ? "/" + seg.join("/") : "");
  const target = `${BASE}/${path}${new URL(req.url).search}`;
  const headers: Record<string, string> = {};
  const auth = req.headers.get("authorization");
  if (auth) headers["authorization"] = auth;
  const init: RequestInit = { method: req.method, headers, cache: "no-store" };
  if (req.method !== "GET" && req.method !== "HEAD") {
    headers["content-type"] = "application/json";
    init.body = await req.text();
  }
  try {
    const r = await fetch(target, init);
    const ct = r.headers.get("content-type") || "application/json";
    return new Response(await r.arrayBuffer(), { status: r.status, headers: { "Content-Type": ct } });
  } catch (e) {
    return new Response(JSON.stringify({ error: { code: "PROXY_ERROR", message: String(e) } }),
      { status: 502, headers: { "Content-Type": "application/json" } });
  }
}

export const GET = handler;
export const POST = handler;
export const dynamic = "force-dynamic";
