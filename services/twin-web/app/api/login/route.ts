// 보조 로그인(관리자) — 공유 비밀번호 검증 후 uid=admin 세션. 주 경로는 HIS launch 토큰(의료진 uid).
import { NextRequest, NextResponse } from "next/server";

function secret(): string {
  // 공개판: 세션 서명 키는 TWIN_LAUNCH_SECRET 하나 — 비밀번호를 서명 키로 대신 쓰지 않는다
  return process.env.TWIN_LAUNCH_SECRET || "";
}
async function hmacHex(key: string, msg: string): Promise<string> {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(msg));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function POST(req: NextRequest) {
  const pw = process.env.TWIN_WEB_PASSWORD;
  if (!pw || !secret()) {
    return NextResponse.json({ error: { message: "비밀번호 로그인 비활성(HIS 경유 접근)." } }, { status: 503 });
  }
  const body = await req.json().catch(() => ({}));
  // 공개판: 비교는 같은 키로 만든 HMAC 끼리 — 입력 길이 · 앞부분 일치에 따라 시간이 달라지지 않게
  const given = typeof body.password === "string" ? body.password : "";
  if ((await hmacHex(secret(), `pw:${given}`)) !== (await hmacHex(secret(), `pw:${pw}`))) {
    return NextResponse.json({ error: { message: "비밀번호가 올바르지 않습니다." } }, { status: 401 });
  }
  const uid = "admin", role = "admin";
  const exp = Math.floor(Date.now() / 1000) + 60 * 60 * 8;
  const res = NextResponse.json({ ok: true });
  res.cookies.set("twin_session", `${uid}.${role}.${exp}.${await hmacHex(secret(), `sess:${uid}.${role}.${exp}`)}`,
    { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 8 });
  return res;
}

export const dynamic = "force-dynamic";
