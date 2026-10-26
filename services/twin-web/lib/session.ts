// 세션 쿠키 공용 헬퍼 (E7 세션 관리) — middleware.ts와 동일 알고리즘.
// 쿠키: "{uid}.{role}.{exp}.{sig}" , sig = HMAC-SHA256(secret, `sess:${uid}.${role}.${exp}`)
export const SESSION_TTL = 8 * 3600;

export function secret(): string {
  // 공개판: 세션 서명 키는 TWIN_LAUNCH_SECRET 하나 — 비밀번호를 서명 키로 대신 쓰지 않는다
  return process.env.TWIN_LAUNCH_SECRET || "";
}

function toHex(buf: ArrayBuffer): string {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function hmacHex(key: string, msg: string): Promise<string> {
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

export type SessionInfo = { uid: string; role: string; exp: number };

// 세션 쿠키 검증 → {uid, role, exp} 또는 null(만료/위조)
export async function verifySession(cookie: string | undefined, sec: string): Promise<SessionInfo | null> {
  if (!sec || !cookie) return null;
  const p = cookie.split(".");
  if (p.length < 4) return null;
  const [uid, role, exp, sig] = p;
  if (!/^\d+$/.test(exp) || Number(exp) * 1000 < Date.now()) return null;
  const ok = safeEq(sig, await hmacHex(sec, `sess:${uid}.${role}.${exp}`));
  return ok ? { uid, role, exp: Number(exp) } : null;
}

// 새 세션 쿠키 값 발급(만료 갱신)
export async function issueSession(uid: string, role: string, sec: string): Promise<{ value: string; exp: number }> {
  const exp = Math.floor(Date.now() / 1000) + SESSION_TTL;
  const value = `${uid}.${role}.${exp}.${await hmacHex(sec, `sess:${uid}.${role}.${exp}`)}`;
  return { value, exp };
}
