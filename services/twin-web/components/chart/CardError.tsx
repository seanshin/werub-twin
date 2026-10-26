"use client";

import { Card } from "@/components/ui";

/** U4 실패 카드 가시화(perf-ux-enhancement.plan) — 오류 시 카드가 조용히 사라지는 대신
 *  일시 혼잡 안내 + 재시도 버튼을 노출(429/502 등 transient 대응). */
export default function CardError({ title, onRetry }: { title: string; onRetry: () => void }) {
  return (
    <Card title={title} tier="derived">
      <div style={{ display: "flex", alignItems: "center", gap: 10, font: "var(--t-cap)", color: "var(--fg-3)" }}>
        <span>일시 혼잡 또는 오류로 불러오지 못했습니다.</span>
        <button onClick={onRetry}
          style={{ font: "var(--t-cap)", padding: "3px 10px", borderRadius: 6, cursor: "pointer",
                   border: "1px solid var(--border)", background: "var(--bg-elev)", color: "var(--link)", fontWeight: 600 }}>
          ↻ 재시도
        </button>
      </div>
    </Card>
  );
}
