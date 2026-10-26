import { describe, it, expect } from "vitest";
import { hasTraversal, STAGED_RE, badSegments } from "../pathGuard";

// A3 인증 우회(미인증 원격 PHI 접근) 회귀 고정. 실제 라이브 확증된 공격 벡터를 명시적으로 포함.
describe("hasTraversal — 인증 우회 traversal 차단", () => {
  it("라이브 확증 공격 벡터를 차단", () => {
    // staged 예외 + 인코딩 traversal → 프록시 정규화로 patients 도달했던 실제 페이로드
    expect(hasTraversal("/api/twin/api/v1/imaging/staged/..%2F..%2Fpatients%2FP001%2Foverview")).toBe(true);
    expect(hasTraversal("/api/twin/api/v1/imaging/staged/..%2F..%2Fhealth%2Fdeps")).toBe(true);
  });
  it("다중 인코딩(%252F)도 차단", () => {
    expect(hasTraversal("/api/twin/api/v1/imaging/staged/..%252F..%252Fpatients")).toBe(true);
  });
  it("비인코딩 ..·역슬래시·%2e 차단", () => {
    expect(hasTraversal("/a/../b")).toBe(true);
    expect(hasTraversal("/a%2e%2e/b")).toBe(true);
    expect(hasTraversal("/a%5c..%5cb")).toBe(true);
  });
  it("정상 경로·정상 staged 토큰은 통과", () => {
    expect(hasTraversal("/api/twin/api/v1/patients/P001/overview")).toBe(false);
    expect(hasTraversal("/api/twin/api/v1/imaging/staged/abc123def.1700000000.deadbeef")).toBe(false);
    expect(hasTraversal("/patient/P001")).toBe(false);
  });
});

describe("STAGED_RE — 단일 세그먼트 서명 토큰만 예외", () => {
  it("정상 토큰(token_id.exp.sig) 매칭", () => {
    expect(STAGED_RE.test("/api/twin/api/v1/imaging/staged/abc123.1700000000.deadbeefcafe")).toBe(true);
  });
  it("하위 경로가 붙으면 예외 미적용(세션 게이트로 감)", () => {
    expect(STAGED_RE.test("/api/twin/api/v1/imaging/staged/tok/../../patients/P001")).toBe(false);
    expect(STAGED_RE.test("/api/twin/api/v1/imaging/staged/a/b")).toBe(false);
    expect(STAGED_RE.test("/api/twin/api/v1/imaging/staged/")).toBe(false);
  });
});

describe("badSegments — 프록시 심층방어(2차 게이트)", () => {
  it("디코딩 후 상위경로/빈 세그먼트 차단", () => {
    expect(badSegments(["api", "v1", "imaging", "staged", "..", "..", "patients", "P001"])).toBe(true);
    expect(badSegments(["api", "", "v1"])).toBe(true);
    expect(badSegments(["api", ".", "v1"])).toBe(true);
  });
  it("정상 세그먼트는 통과", () => {
    expect(badSegments(["api", "v1", "patients", "P001", "overview"])).toBe(false);
    expect(badSegments(["api", "v1", "imaging", "staged", "abc.123.def"])).toBe(false);
  });
});
