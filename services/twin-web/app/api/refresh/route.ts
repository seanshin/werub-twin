// 세션 연장 (E7) — 유효 세션을 새 만료시각으로 재발급(슬라이딩 윈도우). 만료된 세션은 재로그인 필요.
import { NextRequest, NextResponse } from "next/server";
import { issueSession, secret, verifySession } from "@/lib/session";

export async function POST(req: NextRequest) {
  const sec = secret();
  const info = await verifySession(req.cookies.get("twin_session")?.value, sec);
  if (!info) {
    return NextResponse.json({ error: { code: "NO_SESSION", message: "세션 만료 — 재로그인 필요" } }, { status: 401 });
  }
  const { value, exp } = await issueSession(info.uid, info.role, sec);
  const res = NextResponse.json({ data: { exp, expiresInSec: exp - Math.floor(Date.now() / 1000) }, meta: {} });
  res.cookies.set("twin_session", value,
    { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 8 });
  return res;
}

export const dynamic = "force-dynamic";
