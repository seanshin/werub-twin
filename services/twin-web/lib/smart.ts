// SMART on FHIR EHR-launch 헬퍼 (A4-2) — PKCE·state 서명·smart-configuration.
// confidential client. client_secret는 서버 env(TWIN_SMART_CLIENT_SECRET)에만.
import { hmacHex, secret } from "@/lib/session";

export const SMART_DEFAULT_SCOPE =
  "launch openid fhirUser patient/Patient.read patient/Observation.read patient/Condition.read " +
  "patient/MedicationRequest.read patient/AllergyIntolerance.read patient/Encounter.read patient/DiagnosticReport.read " +
  "patient/RiskAssessment.write patient/DocumentReference.write";   // write-back(차트 저장)용 — 토큰에 write 스코프 포함

export function publicBase(): string {
  return (process.env.TWIN_PUBLIC_BASE || "https://twin.example.org").replace(/\/$/, "");
}
export function clientId(): string {
  return process.env.TWIN_SMART_CLIENT_ID || "twin-weve-smart";
}

// 신뢰 issuer 호스트 화이트리스트 — 비신뢰 iss로 discovery/token POST 차단(client_secret SSRF 방지).
function allowedHosts(): string[] {
  return (process.env.TWIN_SMART_ISS_ALLOW || "his.example.org")
    .split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
}
export function isTrustedUrl(u: string | undefined): boolean {
  if (!u) return false;
  try {
    const h = new URL(u);
    return h.protocol === "https:" && allowedHosts().includes(h.hostname.toLowerCase());
  } catch { return false; }
}

function b64url(buf: ArrayBuffer | Uint8Array): string {
  const u8 = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  return Buffer.from(u8).toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomToken(bytes = 32): string {
  const a = new Uint8Array(bytes);
  crypto.getRandomValues(a);
  return b64url(a);
}

// PKCE S256: challenge = base64url(SHA256(verifier))
export async function pkceChallenge(verifier: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return b64url(d);
}

// state 쿠키: base64url(json).hmac (런치↔콜백 사이 verifier·token endpoint 보존)
export async function signState(obj: Record<string, unknown>): Promise<string> {
  const body = Buffer.from(JSON.stringify(obj)).toString("base64url");
  return `${body}.${await hmacHex(secret(), body)}`;
}
export async function readState(cookie: string | undefined): Promise<Record<string, any> | null> {
  if (!cookie) return null;
  const i = cookie.lastIndexOf(".");
  if (i < 0) return null;
  const body = cookie.slice(0, i), sig = cookie.slice(i + 1);
  if (sig !== (await hmacHex(secret(), body))) return null;
  try { return JSON.parse(Buffer.from(body, "base64url").toString()); } catch { return null; }
}

// {iss}/.well-known/smart-configuration → {authorization_endpoint, token_endpoint, jwks_uri}
export async function discover(iss: string): Promise<{ authorize: string; token: string; jwks: string } | null> {
  try {
    const c = await fetch(`${iss.replace(/\/$/, "")}/.well-known/smart-configuration`,
      { cache: "no-store" }).then((r) => (r.ok ? r.json() : null));
    if (!c?.authorization_endpoint || !c?.token_endpoint) return null;
    return { authorize: c.authorization_endpoint, token: c.token_endpoint, jwks: String(c.jwks_uri || "") };
  } catch { return null; }
}

// ── id_token 검증용 JWKS(공개키) — 신뢰 호스트에서만 페치·짧은 캐시·kid 회전 시 1회 재페치 ──
type Jwk = { kty?: string; kid?: string; alg?: string; use?: string; n?: string; e?: string };
const _jwksCache = new Map<string, { keys: Jwk[]; exp: number }>();
const JWKS_TTL_MS = 5 * 60 * 1000;

async function fetchJwks(url: string, force = false): Promise<Jwk[]> {
  if (!isTrustedUrl(url)) return [];   // 비신뢰 호스트 페치 금지(SSRF·위조 키 주입 차단)
  const hit = _jwksCache.get(url);
  if (!force && hit && hit.exp > Date.now()) return hit.keys;
  try {
    const j = await fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null));
    const keys: Jwk[] = Array.isArray(j?.keys) ? j.keys : [];
    _jwksCache.set(url, { keys, exp: Date.now() + JWKS_TTL_MS });
    return keys;
  } catch { return hit?.keys ?? []; }
}

/** 테스트·회전 강제용 캐시 비우기 */
export function _clearJwksCache(): void { _jwksCache.clear(); }

function pickKey(keys: Jwk[], kid: string | undefined): Jwk | undefined {
  const usable = keys.filter((k) => k.kty === "RSA" && k.n && k.e && (!k.alg || k.alg === "RS256") && (!k.use || k.use === "sig"));
  if (kid) return usable.find((k) => k.kid === kid);
  return usable.length === 1 ? usable[0] : undefined;   // kid 없으면 키가 유일할 때만(모호성 금지)
}

// id_token(RS256, HIS 개인키 서명) **검증** → fhirUser의 Practitioner id(uid).
// 서명(JWKS 공개키)·iss·aud(client_id)·exp 전부 검증. 실패/불일치 시 "" → 콜백 fail-closed(세션 미발급).
// uid가 RAG 소유자 격리 키이므로 Practitioner/{id} 형태만 허용(폴백 없음).
//
// ⚠️ HS256(client_secret 대칭 서명)은 **수용하지 않는다**. HIS가 client_secret을 SHA-256 해시로만
// 저장하면서(HIS 4386c4e2) 대칭 서명은 원리적으로 검증 불가가 됐고, HIS가 RS256+JWKS로 전환했다
// (HIS 64f7d1ff·smart-configuration id_token_signing_alg_values_supported=["RS256"]).
// 대칭 폴백을 남기면 alg 혼동(대칭키로 위조한 HS256 토큰 수용) 표면만 생기므로 RS256 전용.
// Cerno도 같은 검증 코드를 쓰므로 양측을 함께 맞춘다(cerno/09_twin_알림.md).
export async function verifiedFhirUserUid(idToken: string | undefined, jwksUrl: string, iss: string): Promise<string> {
  if (!idToken || !jwksUrl) return "";
  try {
    const [h, p, s] = idToken.split(".");
    if (!h || !p || !s) return "";
    const hdr = JSON.parse(Buffer.from(h, "base64url").toString());
    if (hdr.alg !== "RS256") return "";   // 비대칭 RS256만(alg=none·HS256 위조 차단)

    const data = new TextEncoder().encode(`${h}.${p}`);
    const sig = new Uint8Array(Buffer.from(s, "base64url"));
    const verifyWith = async (jwk: Jwk) => {
      const key = await crypto.subtle.importKey("jwk",
        { kty: "RSA", n: jwk.n, e: jwk.e, alg: "RS256", ext: true },
        { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
      return crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, sig, data);
    };

    let jwk = pickKey(await fetchJwks(jwksUrl), hdr.kid);
    if (!jwk) jwk = pickKey(await fetchJwks(jwksUrl, true), hdr.kid);   // 키 회전 — 1회 강제 재페치
    if (!jwk) return "";
    if (!(await verifyWith(jwk))) return "";   // 서명 불일치

    const pl = JSON.parse(Buffer.from(p, "base64url").toString());
    // iss·aud·exp는 **필수**(부재=거부). "있을 때만 대조"는 동일 HIS 키로 서명된 타 용도
    // 토큰(클레임 없는 내부 JWT)이 만료 없는 세션 발급 벡터가 되는 심층방어 구멍.
    if (pl.iss !== iss) return "";                                                    // iss 필수·일치
    if (!pl.aud || !(Array.isArray(pl.aud) ? pl.aud : [pl.aud]).includes(clientId())) return "";  // aud 필수·client_id
    if (!pl.exp || Number(pl.exp) * 1000 < Date.now()) return "";                     // exp 필수·미만료
    const m = String(pl.fhirUser || "").match(/(?:^|\/)Practitioner\/([A-Za-z0-9._-]+)$/);
    return m ? m[1] : "";
  } catch { return ""; }
}
