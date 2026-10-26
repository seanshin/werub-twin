import { cn, tierLabel, type Tier } from "./types";

export interface ProvenanceBadgeProps {
  tier: Tier;
  /** 라벨 덮어쓰기(기본: 티어 표준 라벨) */
  label?: string;
  title?: string;
}

const MARK: Record<Tier, string> = { his: "◆", ai: "★", derived: "◇", unverified: "▽" };

/** 출처 배지 — 원자료/AI/파생/비검증을 일관 표기(설계서 §4.1). */
export default function ProvenanceBadge({ tier, label, title }: ProvenanceBadgeProps) {
  return (
    <span
      className={cn("tw-badge", `tw-badge--${tier}`)}
      title={title ?? `${tierLabel[tier]} · 임상 판단을 대체하지 않습니다`}
    >
      <span aria-hidden>{MARK[tier]}</span>
      {label ?? tierLabel[tier]}
    </span>
  );
}
