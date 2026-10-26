import { cn, type RiskLevel } from "./types";

export interface RiskGaugeProps {
  /** 표시값(예: 18.4) */
  value: number;
  unit?: string;
  /** 게이지 척도 최대값(기본 100) */
  max?: number;
  level: RiskLevel;
  /** 카테고리 라벨(예: "고위험") */
  category?: string;
  /** 눈금 라벨(좌→우) */
  scale?: string[];
  /** 검증 모델 여부 — 미검증은 점선 트랙+워터마크 */
  verified?: boolean;
  ariaLabel?: string;
}

/**
 * 위험 게이지 — 밴드 트랙 + 현재치 마커 + 카테고리.
 * role=meter, 값+레벨+단위를 aria로 동봉(설계서 §5.2).
 */
export default function RiskGauge({
  value, unit = "%", max = 100, level, category, scale = ["0", "5%", "20%", "100%"], verified = true, ariaLabel,
}: RiskGaugeProps) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div
      className="tw-gauge"
      data-level={level}
      role="meter"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuetext={ariaLabel ?? `${value}${unit} ${category ?? ""}`.trim()}
    >
      <div className="tw-gauge__head">
        <span className="tw-gauge__val tnum">{value}</span>
        <span className="tw-gauge__unit">{unit}</span>
        {category && <span className="tw-gauge__cat">{category}</span>}
      </div>
      <div className={cn("tw-gauge__track", !verified && "tw-gauge__track--unverified")}>
        <div className="tw-gauge__fill" style={{ width: `${pct}%` }} />
        <div className="tw-gauge__mark" style={{ left: `calc(${pct}% - 1px)` }} />
      </div>
      <div className="tw-gauge__scale tnum">
        {scale.map((s, i) => <span key={i}>{s}</span>)}
      </div>
    </div>
  );
}
