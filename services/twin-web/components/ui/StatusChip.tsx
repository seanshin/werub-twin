import type { ReactNode } from "react";
import { levelLabel, type RiskLevel } from "./types";

export interface StatusChipProps {
  icon?: ReactNode;
  label: string;
  value?: ReactNode;
  level?: RiskLevel;
  /** 보조 태그(예: "G3b", "高") */
  tag?: string;
  /** 레벨 라벨(高/中/低) 자동 표기 */
  showLevelTag?: boolean;
  onClick?: () => void;
  ariaLabel?: string;
}

/**
 * 핵심지표 칩 — 표지/at-a-glance. 색맹 안전(색+형태 도트+라벨 3중).
 * 비정상만 채색, 정상/무값은 회색(설계서 §5.1).
 */
export default function StatusChip({
  icon, label, value, level = "none", tag, showLevelTag, onClick, ariaLabel,
}: StatusChipProps) {
  const inner = (
    <>
      {icon != null && <span className="tw-chip__ico" aria-hidden>{icon}</span>}
      <span className="tw-chip__lbl">{label}</span>
      {value != null && <span className="tw-chip__val tnum">{value}</span>}
      {(tag || (showLevelTag && level !== "none")) && (
        <span className="tw-chip__tag">{tag ?? levelLabel[level]}</span>
      )}
      <span className="tw-chip__dot" aria-hidden />
    </>
  );
  const aria = ariaLabel ?? `${label} ${value ?? ""} ${level !== "none" ? levelLabel[level] : ""}`.trim();

  if (onClick) {
    return (
      <button type="button" className="tw-chip" data-level={level} onClick={onClick} aria-label={aria}>
        {inner}
      </button>
    );
  }
  return (
    <span className="tw-chip" data-level={level} role="status" aria-label={aria}>
      {inner}
    </span>
  );
}
