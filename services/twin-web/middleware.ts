// twin-web 접근 게이트 — HIS launch 토큰(HMAC, 의료진 uid 포함)으로 진입, 사용자별 세션.
// 토큰: "{pid}.{uid}.{exp}.{sig}" (uid 포함) 또는 "{pid}.{exp}.{sig}"(구버전, uid=shared).
// 세션 쿠키: "{uid}.{hmac(secret,'sess:'+uid)}" → 프록시가 uid를 twin-api로 전달(RAG 소유자 격리).
import { NextRequest, NextResponse } from "next/server";
import { hasTraversal, STAGED_RE } from "@/lib/pathGuard";

function secret(): string {
  // 공개판: 세션 서명 키는 TWIN_LAUNCH_SECRET 하나 — 비밀번호를 서명 키로 대신 쓰지 않는다
  return process.env.TWIN_LAUNCH_SECRET || "";
}
function toHex(buf: ArrayBuffer): string {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function hmacHex(key: string, msg: string): Promise<string> {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return toHex(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(msg)));
}
function safeEq(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
const SESSION_TTL = 8 * 3600;
// 세션 쿠키: uid.role.exp.sig (역할 포함)
async function sessionFor(uid: string, role: string, sec: string): Promise<string> {
  const exp = Math.floor(Date.now() / 1000) + SESSION_TTL;
  return `${uid}.${role}.${exp}.${await hmacHex(sec, `sess:${uid}.${role}.${exp}`)}`;
}
async function sessionId(cookie: string, sec: string): Promise<{ uid: string; role: string } | null> {
  const p = cookie.split(".");
  if (p.length < 4) return null;
  const [uid, role, exp, sig] = p;
  if (!/^\d+$/.test(exp) || Number(exp) * 1000 < Date.now()) return null;
  return safeEq(sig, await hmacHex(sec, `sess:${uid}.${role}.${exp}`)) ? { uid, role } : null;
}
// launch 토큰: pid.uid.role.exp.sig (5) | pid.uid.exp.sig (4) | pid.exp.sig (3)
async function verifyLaunch(pid: string, token: string, sec: string): Promise<{ uid: string; role: string } | null> {
  const p = token.split(".");
  let tpid = "", uid = "shared", role = "clinician", exp = "", sig = "", payload = "";
  if (p.length === 5) { [tpid, uid, role, exp, sig] = p; payload = `${tpid}.${uid}.${role}.${exp}`; }
  else if (p.length === 4) { [tpid, uid, exp, sig] = p; payload = `${tpid}.${uid}.${exp}`; }
  else if (p.length === 3) { [tpid, exp, sig] = p; payload = `${tpid}.${exp}`; }
  else return null;
  if (tpid !== pid || !/^\d+$/.test(exp) || Number(exp) * 1000 < Date.now()) return null;
  return safeEq(sig, await hmacHex(sec, payload)) ? { uid, role } : null;
}

export async function middleware(req: NextRequest) {
  const { pathname, searchParams } = req.nextUrl;
  if (hasTraversal(pathname)) {
    return new NextResponse(JSON.stringify({ error: { code: "BAD_PATH", message: "잘못된 경로" } }),
      { status: 400, headers: { "Content-Type": "application/json" } });
  }
  if (pathname.startsWith("/login") || pathname.startsWith("/api/login")
      || pathname.startsWith("/api/logout") || pathname.startsWith("/_next")
      || pathname.startsWith("/cds-services") || pathname.startsWith("/smart")
      || STAGED_RE.test(pathname)
      || pathname === "/favicon.ico") {
    // staged/* = R2 영상 메시(비식별 NIfTI.gz) — HMAC 서명 토큰(TTL 10분)이 인증이라
    //   세션 게이트 예외. **단일 세그먼트 토큰만**(STAGED_RE) — 하위경로 traversal 불가.
    return NextResponse.next();   // /smart/* = SMART launch/callback(세션 발급 전 진입점)
  }
  const sec = secret();
  const cookie = req.cookies.get("twin_session")?.value;
  if (sec && cookie && (await sessionId(cookie, sec))) return NextResponse.next();

  const t = searchParams.get("t");
  if (sec && t && pathname.startsWith("/patient/")) {
    const pid = pathname.split("/")[2] || "";
    const id = await verifyLaunch(pid, t, sec);
    if (id) {
      const res = NextResponse.next();
      res.cookies.set("twin_session", await sessionFor(id.uid, id.role, sec),
        { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 8 });
      return res;
    }
  }
  if (pathname.startsWith("/api/")) {
    return new NextResponse(JSON.stringify({ error: { code: "UNAUTHENTICATED", message: "HIS 경유 접근 필요" } }),
      { status: 401, headers: { "Content-Type": "application/json" } });
  }
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.searchParams.set("next", pathname);
  return NextResponse.redirect(url);
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"] };
