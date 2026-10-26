// 디자인 시스템 공용 타입·헬퍼 (P0)
import type { ReactNode } from "react";

export type RiskLevel = "high" | "med" | "low" | "none";
export type Tier = "his" | "ai" | "derived" | "unverified";

export const levelLabel: Record<RiskLevel, string> = { high: "高", med: "中", low: "低", none: "—" };

/** 0~1 위험점수 → 레벨 (설계서 §4.3 임계) */
export function levelFromScore(score?: number | null): RiskLevel {
  if (score == null || Number.isNaN(score)) return "none";
  if (score >= 0.6) return "high";
  if (score >= 0.4) return "med";
  return "low";
}

/** HIS riskLevel 문자열 → 레벨 */
export function levelFromRiskLevel(s?: string | null): RiskLevel {
  const v = (s || "").toLowerCase();
  if (v === "high") return "high";
  if (v === "medium" || v === "moderate" || v === "med") return "med";
  if (v === "low") return "low";
  return "none";
}

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

/** 알림/메시지에서 raw 식별자(Patient/uuid·patient-uuid)를 사람친화 표기로 정리. */
export function cleanText(s?: string | null): string {
  return (s || "")
    .replace(/Patient\/[0-9a-fA-F-]{20,}\s*/g, "")
    .replace(/patient-[0-9a-fA-F-]{20,}\s*/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

/** UUID 형태 문자열 판별(병동/병상 등 raw id 노출 방지). */
export function isUuidLike(s?: string | null): boolean {
  return /^[0-9a-fA-F]{8}-[0-9a-fA-F-]{20,}$/.test(s || "");
}

export const tierLabel: Record<Tier, string> = {
  his: "HIS 원자료",
  ai: "WeRU.B 생성",
  derived: "트윈 파생",
  unverified: "비검증",
};

export type { ReactNode };
