import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { createSign, generateKeyPairSync } from "node:crypto";
import { _clearJwksCache, verifiedFhirUserUid } from "../smart";

// SMART id_token 검증 계약 고정.
// 배경: HIS가 client_secret을 SHA-256 해시로만 저장하면서(HIS 4386c4e2) 대칭(HS256) 서명은
// 원리적으로 검증 불가가 됐고 → HIS가 RS256+JWKS로 전환(HIS 64f7d1ff). 그 사이 트윈은
// alg!=="HS256" 조기 반환으로 **SMART 로그인이 전면 실패**했다(fail-closed·조용한 장애).
// Cerno 제보(cerno/09_twin_알림.md)로 확인. 아래는 그 결함들을 회귀로 고정한다.

const ISS = "https://his.example.org";
const JWKS_URL = `${ISS}/.well-known/smart-jwks.json`;
const CLIENT_ID = "twin-weve-smart";
const KID = "test-kid-1";

const { publicKey, privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const other = generateKeyPairSync("rsa", { modulusLength: 2048 });

function jwkOf(key: any, kid: string) {
  const j = key.export({ format: "jwk" }) as any;
  return { kty: "RSA", n: j.n, e: j.e, kid, alg: "RS256", use: "sig" };
}

const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");

function makeIdToken(opts: {
  payload?: Record<string, unknown>;
  header?: Record<string, unknown>;
  key?: any;
  signature?: string;
} = {}) {
  const header = { alg: "RS256", typ: "JWT", kid: KID, ...(opts.header || {}) };
  const payload = {
    iss: ISS,
    aud: CLIENT_ID,
    sub: "Practitioner/dr.kim",
    fhirUser: "Practitioner/dr.kim",
    exp: Math.floor(Date.now() / 1000) + 3600,
    ...(opts.payload || {}),
  };
  const input = `${b64(header)}.${b64(payload)}`;
  if (opts.signature !== undefined) return `${input}.${opts.signature}`;
  const s = createSign("RSA-SHA256").update(input).sign(opts.key || privateKey).toString("base64url");
  return `${input}.${s}`;
}

function mockJwks(keys: unknown[]) {
  return vi.fn(async (url: string) => {
    if (String(url) !== JWKS_URL) throw new Error(`unexpected fetch: ${url}`);
    return { ok: true, json: async () => ({ keys }) } as any;
  });
}

beforeEach(() => {
  _clearJwksCache();
  process.env.TWIN_SMART_CLIENT_ID = CLIENT_ID;
  vi.stubGlobal("fetch", mockJwks([jwkOf(publicKey, KID)]));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe("verifiedFhirUserUid — RS256(JWKS) 검증", () => {
  it("HIS RS256 id_token을 통과시킨다 (로그인 복구의 핵심 회귀)", async () => {
    expect(await verifiedFhirUserUid(makeIdToken(), JWKS_URL, ISS)).toBe("dr.kim");
  });

  it("kid로 키를 고른다 — 회전 중 양키 게시 상황", async () => {
    vi.stubGlobal("fetch", mockJwks([jwkOf(other.publicKey, "old-kid"), jwkOf(publicKey, KID)]));
    expect(await verifiedFhirUserUid(makeIdToken(), JWKS_URL, ISS)).toBe("dr.kim");
  });

  it("kid 미상이면 캐시를 무시하고 1회 재페치한다", async () => {
    const f = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ keys: [jwkOf(other.publicKey, "old-kid")] }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ keys: [jwkOf(publicKey, KID)] }) });
    vi.stubGlobal("fetch", f);
    expect(await verifiedFhirUserUid(makeIdToken(), JWKS_URL, ISS)).toBe("dr.kim");
    expect(f).toHaveBeenCalledTimes(2);
  });
});

describe("verifiedFhirUserUid — 위조·오설정 차단(fail-closed)", () => {
  it("HS256은 수용하지 않는다 — 대칭키 alg 혼동 위조 차단", async () => {
    // 서명 자리가 무엇이든 alg 단계에서 탈락해야 한다.
    const t = makeIdToken({ header: { alg: "HS256" }, signature: "x" });
    expect(await verifiedFhirUserUid(t, JWKS_URL, ISS)).toBe("");
  });

  it("alg=none 차단", async () => {
    expect(await verifiedFhirUserUid(makeIdToken({ header: { alg: "none" }, signature: "" }), JWKS_URL, ISS)).toBe("");
  });

  it("다른 개인키 서명 차단", async () => {
    expect(await verifiedFhirUserUid(makeIdToken({ key: other.privateKey }), JWKS_URL, ISS)).toBe("");
  });

  it("서명 변조 차단", async () => {
    const t = makeIdToken();
    const tampered = t.slice(0, t.lastIndexOf(".") + 1) + Buffer.from("bogus").toString("base64url");
    expect(await verifiedFhirUserUid(tampered, JWKS_URL, ISS)).toBe("");
  });

  it("iss 불일치 차단", async () => {
    expect(await verifiedFhirUserUid(makeIdToken({ payload: { iss: "https://evil.example" } }), JWKS_URL, ISS)).toBe("");
  });

  it("aud≠client_id 차단 — 타 앱 토큰 재사용", async () => {
    expect(await verifiedFhirUserUid(makeIdToken({ payload: { aud: "other-app" } }), JWKS_URL, ISS)).toBe("");
  });

  it("만료 토큰 차단", async () => {
    const exp = Math.floor(Date.now() / 1000) - 10;
    expect(await verifiedFhirUserUid(makeIdToken({ payload: { exp } }), JWKS_URL, ISS)).toBe("");
  });

  it("iss·aud·exp 클레임 부재 차단 — 동일 키 서명 타 용도 토큰의 세션 발급 벡터 봉쇄", async () => {
    for (const missing of [{ iss: undefined }, { aud: undefined }, { exp: undefined }]) {
      expect(await verifiedFhirUserUid(makeIdToken({ payload: missing }), JWKS_URL, ISS)).toBe("");
    }
  });

  it("fhirUser는 Practitioner/{id}만 — 폴백 없음(uid=RAG 격리 키)", async () => {
    for (const bad of ["Patient/p1", "dr.kim", "", "Practitioner/"]) {
      expect(await verifiedFhirUserUid(makeIdToken({ payload: { fhirUser: bad } }), JWKS_URL, ISS)).toBe("");
    }
  });

  it("비신뢰 호스트 jwks_uri는 페치하지 않는다 — 위조 키 주입·SSRF 차단", async () => {
    const f = vi.fn();
    vi.stubGlobal("fetch", f);
    expect(await verifiedFhirUserUid(makeIdToken(), "https://evil.example/jwks.json", ISS)).toBe("");
    expect(f).not.toHaveBeenCalled();
  });

  it("jwks_uri 부재·JWKS 비어있음이면 통과시키지 않는다", async () => {
    expect(await verifiedFhirUserUid(makeIdToken(), "", ISS)).toBe("");
    vi.stubGlobal("fetch", mockJwks([]));
    expect(await verifiedFhirUserUid(makeIdToken(), JWKS_URL, ISS)).toBe("");
  });

  it("kid 없는 토큰은 JWKS 키가 유일할 때만 — 모호하면 거부", async () => {
    const t = makeIdToken({ header: { kid: undefined } });
    expect(await verifiedFhirUserUid(t, JWKS_URL, ISS)).toBe("dr.kim");   // 유일 키
    _clearJwksCache();
    vi.stubGlobal("fetch", mockJwks([jwkOf(publicKey, KID), jwkOf(other.publicKey, "k2")]));
    expect(await verifiedFhirUserUid(t, JWKS_URL, ISS)).toBe("");         // 모호 → 거부
  });
});
