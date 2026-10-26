// twin-api 서버사이드 프록시 — API 키를 서버에서만 주입(브라우저 노출 방지).
// 브라우저는 동일 출처 /api/twin/* 호출 → Next 서버가 Bearer 키 붙여 twin-api로 전달.
import { NextRequest } from "next/server";
import { secret, verifySession, hmacHex } from "@/lib/session";
import { badSegments } from "@/lib/pathGuard";

const BASE = process.env.TWIN_API_INTERNAL || "http://twin-api:8200";
const KEY = process.env.TWIN_API_KEY || "";

async function handler(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  // 심층방어(A3): 디코딩된 세그먼트에 상위경로/빈 성분이 있으면 거부 — fetch URL 정규화로 인한
  // 인증 우회(staged 예외 경유 traversal) 차단. middleware가 1차, 여기가 2차 게이트.
  if (badSegments(path)) {
    return new Response(JSON.stringify({ error: { code: "BAD_PATH", message: "잘못된 경로" } }),
      { status: 400, headers: { "Content-Type": "application/json" } });
  }
  const search = new URL(req.url).search;
  const target = `${BASE}/${path.join("/")}${search}`;
  // 세션 쿠키를 HMAC 검증 후 uid/role 도출(쿠키 split 신뢰 금지 — 역할 위조 방지, 심층방어).
  // 미들웨어가 1차 게이트이나 프록시도 독립 검증해 단일 실패점 제거.
  const info = await verifySession(req.cookies.get("twin_session")?.value, secret());
  const uid = info?.uid || "", role = info?.role || "";
  // 신원 서명(A1/A2) — 백엔드가 위조 X-Twin-* 를 거부하도록 HMAC(API키) 서명. exp=60초로 재전송 제한.
  const exp = Math.floor(Date.now() / 1000) + 60;
  const sig = (uid || role) ? await hmacHex(KEY, `${uid}.${role}.${exp}`) : "";
  const init: RequestInit = {
    method: req.method,
    headers: {
      Authorization: `Bearer ${KEY}`, "Content-Type": "application/json",
      ...(uid ? { "X-Twin-User": uid } : {}),
      ...(role ? { "X-Twin-Role": role } : {}),
      ...(sig ? { "X-Twin-Sig": sig, "X-Twin-Exp": String(exp) } : {}),
    },
    cache: "no-store",
  };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = await req.text();
  }
  try {
    const r = await fetch(target, init);
    const ct = r.headers.get("content-type") || "application/json";
    // SSE(실시간 스트림)는 버퍼링 없이 그대로 흘려보냄(생체 라이브 틱)
    if (ct.includes("text/event-stream") && r.body) {
      return new Response(r.body, {
        status: r.status,
        headers: { "Content-Type": ct, "Cache-Control": "no-cache", "X-Accel-Buffering": "no" },
      });
    }
    const buf = await r.arrayBuffer();  // 바이너리(영상 등)·JSON 모두 안전 전달
    return new Response(buf, { status: r.status, headers: { "Content-Type": ct } });
  } catch (e) {
    return new Response(JSON.stringify({ error: { code: "PROXY_ERROR", message: String(e) } }), {
      status: 502,
      headers: { "Content-Type": "application/json" },
    });
  }
}

export const GET = handler;
export const POST = handler;
export const DELETE = handler;   // knowledge 문서 삭제 등(소유자 검증은 twin-api)
export const PUT = handler;
export const PATCH = handler;
export const dynamic = "force-dynamic";
