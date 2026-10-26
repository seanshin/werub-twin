// SMART on FHIR callback (A4-2) — authorize 리다이렉트 수신 → 토큰 교환(confidential+PKCE)
// → patient/fhirUser 컨텍스트로 트윈 세션 발급 → Patient-360 진입.
import { NextRequest, NextResponse } from "next/server";
import { redis } from "@/lib/redis";
import { issueSession, secret } from "@/lib/session";
import { clientId, discover, isTrustedUrl, publicBase, readState, verifiedFhirUserUid } from "@/lib/smart";

function fail(reason: string) {
  return NextResponse.redirect(`${publicBase()}/login?error=${reason}`);
}

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const err = searchParams.get("error");
  if (err) return fail(`smart_${err}`);
  const saved = await readState(req.cookies.get("twin_smart")?.value);
  if (!code || !state || !saved || saved.state !== state) return fail("smart_state");
  // 토큰엔드포인트 신뢰 호스트 재확인(서명 state라 위조 불가이나 심층방어)
  if (!isTrustedUrl(String(saved.token))) return fail("smart_untrusted_token");

  const cid = clientId();
  const cs = process.env.TWIN_SMART_CLIENT_SECRET || "";
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: `${publicBase()}/smart/callback`,
    client_id: cid,
    code_verifier: saved.verifier,
  });
  const headers: Record<string, string> = { "Content-Type": "application/x-www-form-urlencoded" };
  if (cs) headers["Authorization"] = `Basic ${Buffer.from(`${cid}:${cs}`).toString("base64")}`;  // confidential

  let tok: any;
  try {
    const r = await fetch(String(saved.token), { method: "POST", headers, body, cache: "no-store" });
    tok = await r.json();
    if (!r.ok || !tok?.access_token) return fail("smart_token");
  } catch {
    return fail("smart_token_exc");
  }

  const patient = String(tok.patient || "");
  // id_token RS256 서명검증(HIS JWKS 공개키) + iss/aud/exp → fhirUser uid(격리 키).
  // jwks_uri는 런치 시 discovery로 서명 state에 보존(구 쿠키·미보존 시 iss로 재조회).
  const jwksUrl = String(saved.jwks || "") || (await discover(String(saved.iss)))?.jwks || "";
  const uid = await verifiedFhirUserUid(tok.id_token, jwksUrl, String(saved.iss));
  if (!patient) return fail("smart_no_patient");
  if (!uid) return fail("smart_idtoken");   // fail-closed: 서명/클레임 검증 실패 시 세션 미발급

  // per-user SMART 토큰을 Redis 저장 → twin-api write-back이 환자별 토큰으로 HIS write(IDOR 차단).
  try {
    const r = await redis();
    if (r && tok.access_token) {
      const ttl = Math.max(60, Number(tok.expires_in) || 3000);
      await r.set(`smart:tok:${uid}`,
        JSON.stringify({ access_token: tok.access_token, patient, exp: Math.floor(Date.now() / 1000) + ttl }),
        { EX: ttl });
    }
  } catch { /* 저장 실패해도 로그인은 진행 — write 시 토큰 부재면 SMART 재진입 요구 */ }

  // 트윈 세션 발급(uid=의료진, role=clinician 기본 — RBAC 역할 매핑은 추후) → Patient-360
  const { value } = await issueSession(uid, "clinician", secret());
  const res = NextResponse.redirect(`${publicBase()}/patient/${patient}`);
  res.cookies.set("twin_session", value,
    { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 8 });
  res.cookies.delete("twin_smart");
  return res;
}

export const dynamic = "force-dynamic";
