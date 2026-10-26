"use client";

// R3 12-lead ECG 패널 — 합의 포맷(결정2): { leads:{I..V6}, fs_hz, duration_ms }.
// 포맷 확정분 선구현(오케스트레이션 미포함). AI 확정 시 실 ECG로 즉시 활성.
import { useMemo } from "react";

export type EcgData = { leads: Record<string, number[]>; fs_hz: number; duration_ms: number };

const ORDER = [["I", "aVR", "V1", "V4"], ["II", "aVL", "V2", "V5"], ["III", "aVF", "V3", "V6"]];

function leadPath(values: number[], w: number, h: number): string {
  if (!values?.length) return "";
  let lo = Infinity, hi = -Infinity;
  for (const v of values) { if (v < lo) lo = v; if (v > hi) hi = v; }
  const rng = hi - lo || 1;
  const mid = h / 2, scale = (h * 0.42) / (rng / 2 || 1);
  const step = w / (values.length - 1 || 1);
  return values.map((v, i) => `${i ? "L" : "M"}${(i * step).toFixed(1)} ${(mid - (v - (lo + hi) / 2) * scale).toFixed(1)}`).join(" ");
}

export default function EcgPanel({ ecg }: { ecg: EcgData }) {
  const cellW = 150, cellH = 64;
  const paths = useMemo(() => {
    const m: Record<string, string> = {};
    for (const lead of Object.keys(ecg.leads || {})) m[lead] = leadPath(ecg.leads[lead], cellW, cellH);
    return m;
  }, [ecg]);
  return (
    <div style={{ background: "#0b1020", borderRadius: 10, padding: 12, border: "1px solid #232a45" }}>
      <div style={{ display: "flex", justifyContent: "space-between", color: "#9aa3bd", fontSize: 12, marginBottom: 6 }}>
        <span>📈 12-lead ECG</span>
        <span>{ecg.fs_hz} Hz · {(ecg.duration_ms / 1000).toFixed(1)}s</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6 }}>
        {ORDER.flat().filter((l) => paths[l]).map((lead) => (
          <div key={lead} style={{ background: "#070b18", borderRadius: 6, padding: 2 }}>
            <div style={{ color: "#86efac", fontSize: 10, paddingLeft: 4 }}>{lead}</div>
            <svg viewBox={`0 0 ${cellW} ${cellH}`} style={{ width: "100%", height: cellH, display: "block" }}>
              <path d={paths[lead]} fill="none" stroke="#22d3ee" strokeWidth={1} />
            </svg>
          </div>
        ))}
      </div>
      <div style={{ color: "#6b7280", fontSize: 10, marginTop: 6 }}>⚠️ AI cardiac-ep 출력 — 참고용·전문의 판독</div>
    </div>
  );
}
