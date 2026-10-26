// 세션 정보 조회 (E7) — httpOnly 쿠키를 서버에서 디코드해 만료시각 반환(JS는 쿠키 직접 못 읽음).
import { NextRequest, NextResponse } from "next/server";
import { secret, verifySession } from "@/lib/session";

export async function GET(req: NextRequest) {
  const info = await verifySession(req.cookies.get("twin_session")?.value, secret());
  if (!info) {
    return NextResponse.json({ error: { code: "NO_SESSION", message: "세션 없음" } }, { status: 401 });
  }
  const now = Math.floor(Date.now() / 1000);
  return NextResponse.json({ data: { uid: info.uid, role: info.role, exp: info.exp,
    expiresInSec: Math.max(0, info.exp - now) }, meta: {} });
}

export const dynamic = "force-dynamic";
