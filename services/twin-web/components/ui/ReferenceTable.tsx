import type { ReactNode } from "react";
import type { RiskLevel } from "./types";

export interface RefBand {
  key: string;
  /** 기준 범위/조건(예: "45–59", "≥7", "5–7.5%") */
  range?: string;
  desc: string;
  level: RiskLevel;
  /** 현 단계일 때 노출되는 임상적 의미·관리 권고 */
  mgmt?: string;
}

export interface ReferenceTableProps {
  /** 표 위 캡션(예: "KDIGO GFR 단계 기준") */
  caption: string;
  bands: RefBand[];
  /** 현재 해당 밴드 key(강조·의미 콜아웃). 없으면 단순 기준표. */
  currentKey?: string | null;
  /** 현 단계 콜아웃 라벨 접두(예: "현 단계", "현 점수대") */
  currentLabel?: string;
  /** 표 하단 출처/면책 */
  source: string;
  /** 추가 참고 블록(예: 알부민뇨 분류) */
  extra?: ReactNode;
}

/**
 * 임상 참고 기준표(설명 자료) — 단계/범주 기준 + 현재 강조 + 의미 콜아웃 + 출처.
 * 신기능 스테이징(KDIGO) 패턴을 일반화해 각 임상 카드에 일관 적용(설계서 §설명자료).
 */
export default function ReferenceTable({ caption, bands, currentKey, currentLabel = "현재", source, extra }: ReferenceTableProps) {
  const curIdx = currentKey ? bands.findIndex((b) => b.key === currentKey) : -1;
  const cur = curIdx >= 0 ? bands[curIdx] : null;
  const hasRange = bands.some((b) => b.range);
  return (
    <div style={{ marginTop: 14, display: "grid", gap: 12 }}>
      <div>
        <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginBottom: 6 }}>{caption}</div>
        <div style={{ border: "1px solid var(--border)", borderRadius: 10, overflow: "hidden" }}>
          {bands.map((b, i) => {
            const active = i === curIdx;
            return (
              <div key={b.key} data-level={b.level}
                style={{ display: "grid",
                  gridTemplateColumns: hasRange ? "minmax(64px,auto) 84px 1fr auto" : "minmax(72px,auto) 1fr auto",
                  alignItems: "center", gap: 8, padding: "7px 10px",
                  background: active ? "var(--lvl-bg)" : "transparent",
                  borderTop: i ? "1px solid var(--border)" : "none",
                  borderLeft: active ? "3px solid var(--lvl)" : "3px solid transparent" }}>
                <span style={{ font: active ? "600 var(--t-body)" : "var(--t-cap)", color: active ? "var(--lvl)" : "var(--fg-2)" }}>{b.key}</span>
                {hasRange && <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{b.range || ""}</span>}
                <span style={{ font: "var(--t-cap)", color: active ? "var(--fg)" : "var(--fg-3)" }}>{b.desc}</span>
                {active && <span style={{ font: "var(--t-cap)", color: "var(--lvl)" }}>{currentLabel}</span>}
              </div>
            );
          })}
        </div>
      </div>

      {cur?.mgmt && (
        <div data-level={cur.level}
          style={{ padding: "10px 12px", borderRadius: 10, background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)" }}>
          <div style={{ font: "var(--t-cap)", color: "var(--lvl)", fontWeight: 600, marginBottom: 3 }}>
            {currentLabel} {cur.key} — {cur.desc}
          </div>
          <div style={{ font: "var(--t-body)", color: "var(--fg)" }}>{cur.mgmt}</div>
        </div>
      )}

      {extra}

      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>{source}</p>
    </div>
  );
}
