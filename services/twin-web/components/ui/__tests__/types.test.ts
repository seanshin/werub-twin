import { describe, it, expect } from "vitest";
import { levelFromScore, levelFromRiskLevel, cleanText, isUuidLike, cn } from "@/components/ui/types";

describe("levelFromScore", () => {
  it("maps thresholds (0.6 high · 0.4 med · else low)", () => {
    expect(levelFromScore(0.7)).toBe("high");
    expect(levelFromScore(0.6)).toBe("high");
    expect(levelFromScore(0.5)).toBe("med");
    expect(levelFromScore(0.4)).toBe("med");
    expect(levelFromScore(0.2)).toBe("low");
  });
  it("returns none for null/NaN", () => {
    expect(levelFromScore(null)).toBe("none");
    expect(levelFromScore(undefined)).toBe("none");
    expect(levelFromScore(NaN)).toBe("none");
  });
});

describe("levelFromRiskLevel", () => {
  it("maps HIS strings", () => {
    expect(levelFromRiskLevel("high")).toBe("high");
    expect(levelFromRiskLevel("medium")).toBe("med");
    expect(levelFromRiskLevel("moderate")).toBe("med");
    expect(levelFromRiskLevel("low")).toBe("low");
    expect(levelFromRiskLevel("LOW")).toBe("low");
    expect(levelFromRiskLevel(null)).toBe("none");
    expect(levelFromRiskLevel("")).toBe("none");
  });
});

describe("cleanText", () => {
  it("strips Patient/uuid from alert messages", () => {
    expect(cleanText("고위험 환자: Patient/00000000-0000-4000-a000-000000d00004 (재입원 0.3)"))
      .toBe("고위험 환자: (재입원 0.3)");
  });
  it("strips patient-uuid target form", () => {
    expect(cleanText("patient-00000000-0000-4000-a000-000000d00004 위험"))
      .toBe("위험");
  });
  it("collapses whitespace and trims; handles empty", () => {
    expect(cleanText("  a   b  ")).toBe("a b");
    expect(cleanText(null)).toBe("");
    expect(cleanText(undefined)).toBe("");
  });
});

describe("isUuidLike", () => {
  it("detects UUID-ish strings, rejects human labels", () => {
    expect(isUuidLike("00000000-0000-4000-a000-000000b00001")).toBe(true);
    expect(isUuidLike("302")).toBe(false);
    expect(isUuidLike("内3병동")).toBe(false);
    expect(isUuidLike("")).toBe(false);
    expect(isUuidLike(null)).toBe(false);
  });
});

describe("cn", () => {
  it("joins truthy class parts", () => {
    expect(cn("a", false, null, "b", undefined)).toBe("a b");
    expect(cn()).toBe("");
  });
});
