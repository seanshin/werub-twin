import type { CSSProperties } from "react";

import { EVIDENCE } from "@/lib/riskEvidence";

/** 각 위험 수치의 근거(계산식·변수·해석 밴드·검증예·적용/한계·출처 논문 링크) 인라인 추적 — 접이식.
 *  정본: clinical-algorithm-spec.md. paper: 논문집(/clinical-papers.html) 섹션 앵커(예: "04-vte"). */
export default function EvidenceDetails({ keys, paper }: { keys: string[]; paper?: string }) {
  const items = keys.map((k) => EVIDENCE[k]).filter(Boolean);
  if (!items.length) return null;
  const dt: CSSProperties = { fontWeight: 600 };
  const dd: CSSProperties = { margin: 0 };
  const sub: CSSProperties = { margin: "2px 0 0", paddingLeft: 14, display: "grid", gap: 2 };
  return (
    <details style={{ marginTop: 2 }}>
      <summary style={{ cursor: "pointer", font: "var(--t-cap)", color: "var(--link, var(--accent))", listStyle: "none" }}>
        ⓘ 근거 · 계산식 · 출처
      </summary>
      <div style={{ display: "grid", gap: 10, marginTop: 8 }}>
        {items.map((e) => (
          <div key={e.title} style={{ borderLeft: "2px solid var(--border-strong)", paddingLeft: 10 }}>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-2)", fontWeight: 600, marginBottom: 4 }}>{e.title}</div>
            <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "44px 1fr", gap: "3px 8px", font: "var(--t-cap)", color: "var(--fg-3)" }}>
              <dt style={dt}>계산식</dt>
              <dd style={dd}>
                {e.formula}
                {e.items && (
                  <ul style={{ ...sub, listStyle: "none" }}>
                    {e.items.map((it) => <li key={it}>· {it}</li>)}
                  </ul>
                )}
              </dd>
              <dt style={dt}>해석</dt>
              <dd style={dd}>
                {e.interp}
                {e.bands && (
                  <ul style={{ ...sub, listStyle: "none" }}>
                    {e.bands.map((b) => <li key={b}>– {b}</li>)}
                  </ul>
                )}
              </dd>
              {e.worked && (<><dt style={dt}>검증예</dt><dd style={dd}>{e.worked}</dd></>)}
              {e.apply && (<><dt style={dt}>적용</dt><dd style={dd}>{e.apply}</dd></>)}
              <dt style={dt}>출처</dt>
              <dd style={{ ...dd, color: "var(--fg-2)" }}>
                {e.refs ? (
                  <ul style={{ ...sub, paddingLeft: 0, listStyle: "none" }}>
                    {e.refs.map((r) => (
                      <li key={r.label}>
                        {r.url ? (
                          <a href={r.url} target="_blank" rel="noreferrer"
                            style={{ color: "var(--link, var(--accent))", textDecoration: "underline" }}>
                            {r.label} ↗
                          </a>
                        ) : r.label}
                      </li>
                    ))}
                  </ul>
                ) : e.source}
              </dd>
            </dl>
          </div>
        ))}
      </div>
      <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 7 }}>
        <a href={paper ? `/clinical-papers.html#sec-${paper}` : "/clinical-papers.html"} target="_blank"
          rel="noreferrer" style={{ color: "var(--link, var(--accent))" }}>
          📄 백서·논문집 열람(계산식·검증·참고문헌)
        </a>
        {" "}· 정본 명세: <code>docs/02-design/clinical-algorithm-spec.md</code> · 계수 권위 출처 전사 · 참고용 결정지원 · 진단 아님
      </div>
    </details>
  );
}
