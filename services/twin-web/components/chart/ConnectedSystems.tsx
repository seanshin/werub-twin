import { Card, ProvenanceBadge } from "@/components/ui";

// 트윈 0D/생리 커플링 모델(werub-physio-v1·organ.py)의 **문서화된 연결**을 흐름으로 표현.
// ※ 사실 기반(모델 구조)만 — 임의 임상 연결 날조 금지. 참고용·임상 판단 대체 아님.
// 근거: docs/00-TECH-FOUNDATIONS.md · AI R1 커플링(eGFR→PK→심혈관·혈당 동역학).
type Node = { label: string; val?: string };
type Flow = { title: string; nodes: Node[]; note: string };

function FlowRow({ f }: { f: Flow }) {
  return (
    <div style={{ padding: "10px 12px", borderRadius: 10, background: "var(--el)", border: "1px solid var(--border)" }}>
      <div style={{ font: "var(--t-cap)", color: "var(--fg-2)", fontWeight: 600, marginBottom: 8 }}>{f.title}</div>
      <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
        {f.nodes.map((n, i) => (
          <span key={n.label} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span style={{ font: "var(--t-cap)", color: "var(--fg)", background: "var(--surface, var(--card))",
              border: "1px solid var(--border-strong)", borderRadius: 8, padding: "4px 10px", whiteSpace: "nowrap" }}>
              {n.label}{n.val ? <b style={{ color: "var(--accent, var(--link))", marginLeft: 5 }}>{n.val}</b> : null}
            </span>
            {i < f.nodes.length - 1 && <span aria-hidden style={{ color: "var(--fg-3)", fontWeight: 700 }}>→</span>}
          </span>
        ))}
      </div>
      <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 6 }}>{f.note}</div>
    </div>
  );
}

/** 연결 시스템 — 트윈 0D/생리 모델의 장기 커플링 흐름(라이브 값 주석). 참고용. */
export default function ConnectedSystems({ data }: { data: any }) {
  const o = data?.organs || {};
  const egfr = o.kidney?.egfr != null ? `eGFR ${o.kidney.egfr}` : undefined;
  const spo2 = o.lungs?.spo2 != null ? `SpO₂ ${o.lungs.spo2}%` : undefined;
  const hr = o.heart?.beatBpm != null ? `${o.heart.beatBpm} bpm` : undefined;

  const flows: Flow[] = [
    {
      title: "신장 → 약물 동태 → 심혈관",
      nodes: [{ label: "신장", val: egfr }, { label: "약물 청소율(PK)" }, { label: "심혈관 부하" }],
      note: "신기능 저하 → 신배설 약물 청소율↓ → 용량조정 미시 심혈관·전신 노출↑ (werub-physio-v1 커플링①).",
    },
    {
      title: "대사(혈당) → 심혈관",
      nodes: [{ label: "혈당 동역학" }, { label: "혈관 내피·대사" }, { label: "심혈관 위험" }],
      note: "혈당 동역학 → 혈관·대사 부담 → 심혈관 위험 (werub-physio-v1 커플링②·당뇨 조건 반영).",
    },
    {
      title: "호흡 → 순환 (산소 전달)",
      nodes: [{ label: "폐 환기", val: spo2 }, { label: "산소화" }, { label: "심박출", val: hr }],
      note: "폐포 가스교환 → 동맥 산소포화 → 순환 산소 전달 (0D 호흡·Windkessel 커플링).",
    },
  ];

  return (
    <Card title="연결 시스템 (장기 커플링)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="트윈 0D/생리 모델의 문서화된 커플링 표현 · 참고용 · 임상 판단 대체 아님">
      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "0 0 10px" }}>
        장기를 독립적으로 보지 않고 <b>상호 연결</b>로 모델링합니다(트윈 차별점). 아래는 트윈 0D/AI 생리
        엔진이 모델링하는 주요 커플링이며, 가능한 경우 이 환자의 라이브 값을 함께 표시합니다.
      </p>
      <div style={{ display: "grid", gap: 8 }}>
        {flows.map((f) => <FlowRow key={f.title} f={f} />)}
      </div>
    </Card>
  );
}
