// 디자인 시스템 배럴 (P0) — docs/02-design/features/ux-medical-record-redesign.design.md
export { default as Card } from "./Card";
export { default as StatusChip } from "./StatusChip";
export { default as ProvenanceBadge } from "./ProvenanceBadge";
export { default as RiskGauge } from "./RiskGauge";
export { default as TabBar } from "./TabBar";
export { default as EmptyState } from "./EmptyState";
export { default as Skeleton } from "./Skeleton";
export { default as Sparkline } from "./Sparkline";
export { default as Button } from "./Button";
export { default as ReferenceTable } from "./ReferenceTable";

export type { CardProps } from "./Card";
export type { StatusChipProps } from "./StatusChip";
export type { ProvenanceBadgeProps } from "./ProvenanceBadge";
export type { RiskGaugeProps } from "./RiskGauge";
export type { TabBarProps, TabItem } from "./TabBar";
export type { EmptyStateProps, EmptyKind } from "./EmptyState";
export type { SparklineProps } from "./Sparkline";
export type { ButtonProps } from "./Button";
export type { ReferenceTableProps, RefBand } from "./ReferenceTable";

export * from "./types";
