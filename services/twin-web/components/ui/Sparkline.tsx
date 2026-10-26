import type { RiskLevel } from "./types";

export interface SparklineProps {
  points: number[];
  width?: number;
  height?: number;
  level?: RiskLevel;
  /** 영역 채움 */
  area?: boolean;
  ariaLabel?: string;
}

/** 미니 추세선 — 전주의 처리용(값보다 형태/방향 우선, 설계서 §1.1). */
export default function Sparkline({ points, width = 64, height = 20, level = "none", area = true, ariaLabel }: SparklineProps) {
  if (!points || points.length < 2) return <span className="tw-spark" style={{ width, height }} aria-hidden />;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || 1;
  const dx = width / (points.length - 1);
  const pad = 2;
  const y = (v: number) => height - pad - ((v - min) / span) * (height - pad * 2);
  const coords = points.map((v, i) => [i * dx, y(v)] as const);
  const line = coords.map(([x, yy], i) => `${i ? "L" : "M"}${x.toFixed(1)},${yy.toFixed(1)}`).join(" ");
  const areaPath = `${line} L${width},${height} L0,${height} Z`;
  return (
    <svg className="tw-spark" width={width} height={height} data-level={level} role="img" aria-label={ariaLabel ?? "추세"}>
      {area && <path className="tw-spark__area" d={areaPath} />}
      <path className="tw-spark__path" d={line} />
    </svg>
  );
}
