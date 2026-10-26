export interface SkeletonProps {
  width?: number | string;
  height?: number | string;
  radius?: number;
  style?: React.CSSProperties;
}

/** 로딩 스켈레톤 — 레이아웃 보존 시머(설계서 §6.1). */
export default function Skeleton({ width = "100%", height = 14, radius = 8, style }: SkeletonProps) {
  return <span className="tw-skel" style={{ display: "block", width, height, borderRadius: radius, ...style }} aria-hidden />;
}
