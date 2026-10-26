// 위험 밴드 정규화·심각도 — 신체지도 위험 내비(body-map-risk-navigation.plan Phase 2) 공용.
// 여러 점수의 상이한 밴드 어휘(low/moderate/intermediate/high/highest/none/likely/unlikely)를
// 3단계(low/med/high)·심각도 랭크로 통일. 존별 최고위험 산출·색상 매핑에 사용.

export type Level = "low" | "med" | "high" | "none";

const SEV: Record<string, number> = {
  none: 0, low: 1, unlikely: 1,
  intermediate: 2, moderate: 2, med: 2,
  high: 3, likely: 3, highest: 4,
};

export function severity(band?: string | null): number {
  return SEV[String(band ?? "").toLowerCase()] ?? 0;
}

/** 여러 밴드 중 최고위험 밴드 문자열 반환(없으면 ""). */
export function maxBand(bands: (string | null | undefined)[]): string {
  let best = "";
  let bestSev = -1;
  for (const b of bands) {
    if (!b) continue;
    const s = severity(b);
    if (s > bestSev) {
      bestSev = s;
      best = b;
    }
  }
  return best;
}

/** 밴드 → 3단계 레벨(색 토큰 매핑용). */
export function toLevel(band?: string | null): Level {
  const s = severity(band);
  if (s >= 3) return "high";
  if (s === 2) return "med";
  if (s === 1) return "low";
  return "none";
}

/** 레벨 → CSS 위험 색 토큰. */
export function levelColor(level: Level): string {
  return level === "high" ? "var(--risk-high)"
    : level === "med" ? "var(--risk-med)"
      : level === "low" ? "var(--risk-low)"
        : "var(--border-strong)";
}
