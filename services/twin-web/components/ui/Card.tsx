import type { ReactNode } from "react";
import { cn, type Tier } from "./types";

export interface CardProps {
  title?: ReactNode;
  /** 출처 티어 — 시각언어(설계서 §4.1) */
  tier?: Tier;
  /** 상단 고정 면책 1줄 */
  disclaimer?: ReactNode;
  right?: ReactNode;
  children?: ReactNode;
  className?: string;
  style?: React.CSSProperties;
}

const TIER_CLASS: Partial<Record<Tier, string>> = {
  ai: "tw-card--ai",
  derived: "tw-card--derived",
  unverified: "tw-card--unverified",
};

/** 차트 카드 — 출처 시각언어와 면책 노출을 강제하는 기본 표면. */
export default function Card({ title, tier, disclaimer, right, children, className, style }: CardProps) {
  return (
    <section
      className={cn("tw-card", tier && TIER_CLASS[tier], className)}
      style={{ position: "relative", ...style }}
    >
      {(title || right) && (
        <header className="tw-card__title">
          <span style={{ flex: 1 }}>{title}</span>
          {right}
        </header>
      )}
      {disclaimer && <p className="tw-disclaimer">{disclaimer}</p>}
      {children}
    </section>
  );
}
