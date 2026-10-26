// SMART on FHIR EHR launch (A4-2) — EHR가 ?iss=&launch= 로 진입 → authorize 리다이렉트(PKCE).
import { NextRequest, NextResponse } from "next/server";
import { SMART_DEFAULT_SCOPE, clientId, discover, isTrustedUrl, pkceChallenge, publicBase, randomToken, signState } from "@/lib/smart";

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const iss = searchParams.get("iss");
  const launch = searchParams.get("launch") || "";
  if (!iss) {
    return NextResponse.redirect(`${publicBase()}/login?error=smart_no_iss`);
  }
  // iss 화이트리스트 — 비신뢰 issuer로 discovery/token POST(=client_secret 유출) 차단
  if (!isTrustedUrl(iss)) {
    return NextResponse.redirect(`${publicBase()}/login?error=smart_untrusted_iss`);
  }
  const eps = await discover(iss);
  if (!eps || !isTrustedUrl(eps.authorize) || !isTrustedUrl(eps.token)) {
    return NextResponse.redirect(`${publicBase()}/login?error=smart_discovery`);
  }
  // jwks_uri(id_token RS256 검증 키)도 신뢰 호스트여야 — 위조 키 주입 차단. 미게시면 콜백이 재조회.
  if (eps.jwks && !isTrustedUrl(eps.jwks)) {
    return NextResponse.redirect(`${publicBase()}/login?error=smart_discovery`);
  }
  const verifier = randomToken();
  const challenge = await pkceChallenge(verifier);
  const state = randomToken(16);
  const redirectUri = `${publicBase()}/smart/callback`;
  const authUrl = new URL(eps.authorize);
  const q = authUrl.searchParams;
  q.set("response_type", "code");
  q.set("client_id", clientId());
  q.set("redirect_uri", redirectUri);
  q.set("scope", process.env.TWIN_SMART_SCOPE || SMART_DEFAULT_SCOPE);
  q.set("state", state);
  q.set("aud", iss);
  if (launch) q.set("launch", launch);
  q.set("code_challenge", challenge);
  q.set("code_challenge_method", "S256");

  const res = NextResponse.redirect(authUrl.toString());
  res.cookies.set("twin_smart", await signState({ state, verifier, token: eps.token, iss, jwks: eps.jwks }),
    { httpOnly: true, secure: true, sameSite: "lax", path: "/smart", maxAge: 600 });
  return res;
}

export const dynamic = "force-dynamic";
