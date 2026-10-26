"use client";

import { useEffect, useState } from "react";

const api = (p: string) => `/api/twin${p}`;

export default function ImagingPage() {
  const [studies, setStudies] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [report, setReport] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [imgBroken, setImgBroken] = useState(false);
  const [translated, setTranslated] = useState<string | null>(null);
  const [transBusy, setTransBusy] = useState(false);

  useEffect(() => {
    fetch(api("/api/v1/imaging/studies?limit=30")).then((r) => r.json()).then((j) => setStudies(j?.data || [])).catch(() => {});
  }, []);

  const [prior, setPrior] = useState("");
  async function call(path: string, body: any) {
    setLoading(true); setReport(null); setTranslated(null);
    try {
      const r = await fetch(api(path), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((x) => x.json());
      setReport(r?.data || r?.error);
    } finally { setLoading(false); }
  }
  // MedGemma 판독문은 영어로 반환됨 → 의료진용 한글화(qwen2.5 사후 번역, 온디맨드·미저장).
  const str = (v: any) => (v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));
  function reportText(): string {
    if (!report) return "";
    if (report.primary) return [str(report.primary.findings || report.primary.impression), str(report.secondary?.findings || report.secondary?.impression)].filter(Boolean).join("\n\n");
    const rep = typeof report.report === "object" && report.report ? report.report : null;
    return [str(report.findings || rep?.findings), str(report.impression || rep?.impression)].filter(Boolean).join("\n\n");
  }
  async function runTranslate() {
    const text = reportText().trim();
    if (!text) return;
    setTransBusy(true); setTranslated(null);
    try {
      const r = await fetch(api("/api/v1/imaging/translate"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) }).then((x) => x.json());
      setTranslated(r?.data?.translation || r?.error?.message || "번역 실패");
    } finally { setTransBusy(false); }
  }
  const analyze = (uid: string) => call("/api/v1/imaging/analyze", { study_uid: uid });
  const structured = (uid: string) => call("/api/v1/imaging/structured", { study_uid: uid });
  const compare = (uid: string) => prior && call("/api/v1/imaging/compare", { current_study: uid, prior_study: prior });
  const dualRead = (uid: string) => call("/api/v1/imaging/dual-read", { study_uid: uid });
  // E5: 사전검증(품질·분류 게이트) — report와 별개 배너
  const [pre, setPre] = useState<any>(null);
  const [preBusy, setPreBusy] = useState(false);
  const runPrecheck = async (uid: string) => {
    setPreBusy(true); setPre(null);
    try {
      const r = await fetch(api("/api/v1/imaging/precheck"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ study_uid: uid }) }).then((x) => x.json());
      setPre(r?.data || r?.error);
    } finally { setPreBusy(false); }
  };

  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)" };

  return (
    <main style={{ maxWidth: 1000, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
      <h1>🩻 의료영상 AI 판독 (PACS + MedGemma)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        Orthanc DICOMweb 영상 → AI 판독 · 온디맨드·트윈 미저장·감사 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      <div style={{ display: "grid", gridTemplateColumns: "300px 1fr", gap: 16 }}>
        <div style={card}>
          <h3 style={{ marginTop: 0 }}>스터디 ({studies.length})</h3>
          <div style={{ display: "grid", gap: 6, maxHeight: "70vh", overflowY: "auto" }}>
            {studies.map((s) => (
              <div key={s.studyUID} onClick={() => { setSel(s); setReport(null); setPre(null); setImgBroken(false); setTranslated(null); }}
                style={{ padding: "8px 10px", borderRadius: 8, cursor: "pointer", fontSize: 13,
                  background: sel?.studyUID === s.studyUID ? "var(--el)" : "var(--el)" }}>
                <b>{s.modality}</b> · {s.date || "?"} <div style={{ color: "var(--fg-2)" }}>{s.description || "(설명 없음)"} · {s.instances || "?"}장</div>
              </div>
            ))}
          </div>
        </div>

        <div>
          {sel ? (
            <div style={card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0 }}>{sel.modality} · {sel.description || "스터디"}</h3>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button onClick={() => runPrecheck(sel.studyUID)} disabled={preBusy} style={{ padding: "8px 12px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer" }} title="품질·분류 사전검증(판독 전 게이트)">{preBusy ? "…" : "사전검증"}</button>
                  <button onClick={() => analyze(sel.studyUID)} disabled={loading} style={{ padding: "8px 14px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer" }}>{loading ? "…" : "AI 판독"}</button>
                  <button onClick={() => dualRead(sel.studyUID)} disabled={loading} style={{ padding: "8px 12px", borderRadius: 8, background: "var(--ai)", color: "#fff", border: 0, cursor: "pointer" }} title="MedGemma 1차+2차 모델 이중판독">이중판독</button>
                  <button onClick={() => structured(sel.studyUID)} disabled={loading} style={{ padding: "8px 14px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: 0, cursor: "pointer" }}>구조화</button>
                </div>
              </div>
              <div style={{ display: "flex", gap: 6, marginTop: 8, alignItems: "center" }}>
                <span style={{ color: "var(--fg-2)", fontSize: 12 }}>비교(이전):</span>
                <select value={prior} onChange={(e) => setPrior(e.target.value)} style={{ flex: 1, padding: "5px 8px", borderRadius: 6, background: "var(--el)", color: "var(--fg)", border: "1px solid var(--border-strong)", fontSize: 12 }}>
                  <option value="">이전 스터디 선택</option>
                  {studies.filter((s) => s.studyUID !== sel.studyUID).map((s) => <option key={s.studyUID} value={s.studyUID}>{s.modality} · {s.date} · {s.description || "-"}</option>)}
                </select>
                <button onClick={() => compare(sel.studyUID)} disabled={loading || !prior} style={{ padding: "5px 12px", borderRadius: 6, background: prior ? "var(--ai)" : "var(--border-strong)", color: "#fff", border: 0, cursor: "pointer", fontSize: 12 }}>비교 판독</button>
              </div>
              {pre && (
                <div style={{ marginTop: 10, padding: "8px 12px", borderRadius: 8, fontSize: 13,
                  background: pre.isMedical === false ? "var(--risk-high-bg)" : (pre.issues?.length ? "var(--risk-med-bg)" : "var(--risk-low-bg)"),
                  border: `1px solid ${pre.isMedical === false ? "var(--risk-high-bg)" : (pre.issues?.length ? "var(--risk-med-bg)" : "var(--risk-low-bg)")}` }}>
                  <b style={{ color: "var(--link)" }}>🔎 사전검증</b>{" "}
                  {pre.classification ? <span>분류: {pre.classification.modality}/{pre.classification.body_part} (신뢰 {Math.round((pre.confidence || 0) * 100)}%)</span> : null}
                  {pre.isMedical === false && <span style={{ color: "var(--err)" }}> · ⚠ 의료영상 아님 가능</span>}
                  {pre.quality?.resolution && <span style={{ color: "var(--fg-2)" }}> · 해상도 {pre.quality.resolution}</span>}
                  {pre.issues?.length ? <span style={{ color: "var(--warn)" }}> · 품질 이슈: {pre.issues.join(", ")}</span> : <span style={{ color: "var(--ok)" }}> · 품질 양호</span>}
                  {pre.message && <span style={{ color: "var(--err)" }}> · {pre.message}</span>}
                </div>
              )}
              {imgBroken ? (
                <div style={{ marginTop: 12, padding: 24, borderRadius: 8, background: "var(--bg)", color: "var(--fg-2)", textAlign: "center", fontSize: 13 }}>
                  🚫 미리보기 불가 — 비영상 SOP(RTPLAN/RTSTRUCT/SR 등) 또는 렌더 미지원 스터디
                </div>
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img alt="DICOM preview" src={api(`/api/v1/imaging/preview?study_uid=${encodeURIComponent(sel.studyUID)}`)}
                  onError={() => setImgBroken(true)}
                  style={{ maxWidth: "100%", maxHeight: 360, marginTop: 12, borderRadius: 8, background: "#000" }} />
              )}
              {report && report.primary && (
                <div style={{ marginTop: 14 }}>
                  <h4 style={{ margin: "8px 0 4px", color: "var(--ai)" }}>이중판독 — 1차 (MedGemma)</h4>
                  <pre style={{ whiteSpace: "pre-wrap", fontSize: 13, color: "var(--fg)", margin: 0 }}>{report.primary.findings || report.primary.impression || JSON.stringify(report.primary).slice(0, 400)}</pre>
                  {report.secondary && Object.keys(report.secondary).length > 0 && (
                    <><h4 style={{ margin: "10px 0 4px", color: "var(--ai)" }}>2차 (교차 모델)</h4>
                      <pre style={{ whiteSpace: "pre-wrap", fontSize: 13, color: "var(--fg)", margin: 0 }}>{report.secondary.findings || report.secondary.impression || JSON.stringify(report.secondary).slice(0, 400)}</pre></>
                  )}
                  {report.comparison?.agreement && <div style={{ marginTop: 8, fontSize: 13, color: "var(--ok)" }}>일치도: {report.comparison.agreement}</div>}
                  <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 8 }}>⚠️ {report.disclaimer}</div>
                </div>
              )}
              {report && !report.primary && (() => {
                const rep = typeof report.report === "object" && report.report ? report.report : null;  // 구조화
                const findings = report.findings || rep?.findings;
                const impression = report.impression || rep?.impression;
                const grading = rep?.grading;
                if (!findings && !grading && !impression) {
                  return <div style={{ marginTop: 14, color: "var(--risk-high)" }}>판독 실패: {report.message || JSON.stringify(report).slice(0, 160)}</div>;
                }
                return (
                  <div style={{ marginTop: 14 }}>
                    {grading && <div style={{ background: "var(--el)", padding: "6px 10px", borderRadius: 8, fontSize: 13, marginBottom: 8 }}>등급(grading): <b>{typeof grading === "object" ? JSON.stringify(grading) : grading}</b></div>}
                    {findings && <><h4 style={{ margin: "8px 0 4px" }}>소견</h4><pre style={{ whiteSpace: "pre-wrap", fontSize: 14, color: "var(--fg)", margin: 0 }}>{typeof findings === "object" ? JSON.stringify(findings, null, 2) : findings}</pre></>}
                    {impression && <><h4 style={{ margin: "8px 0 4px" }}>판독 소견</h4><pre style={{ whiteSpace: "pre-wrap", fontSize: 14, margin: 0 }}>{typeof impression === "object" ? JSON.stringify(impression) : impression}</pre></>}
                    {report.comparison && <><h4 style={{ margin: "8px 0 4px" }}>비교</h4><pre style={{ whiteSpace: "pre-wrap", fontSize: 13 }}>{typeof report.comparison === "object" ? JSON.stringify(report.comparison) : report.comparison}</pre></>}
                    <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 8 }}>⚠️ {report.disclaimer} · 모델 {report.model} · PACS+MedGemma 온디맨드·미저장·감사</div>
                  </div>
                );
              })()}
              {report && reportText().trim() && (
                <div style={{ marginTop: 12, borderTop: "1px solid var(--border)", paddingTop: 10 }}>
                  <button onClick={runTranslate} disabled={transBusy}
                    style={{ padding: "6px 12px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer", fontSize: 13 }}
                    title="MedGemma 영어 판독문을 한국어로 번역(qwen2.5·온디맨드·미저장)">{transBusy ? "번역 중…" : "🇰🇷 한글 번역"}</button>
                  {translated && (
                    <div style={{ marginTop: 8, padding: "10px 12px", borderRadius: 8, background: "var(--risk-low-bg)", border: "1px solid var(--risk-low-bg)" }}>
                      <pre style={{ whiteSpace: "pre-wrap", fontSize: 14, color: "var(--fg)", margin: 0 }}>{translated}</pre>
                      <div style={{ color: "var(--fg-2)", fontSize: 11, marginTop: 6 }}>※ AI 번역 보조 — 원문(영어) 판독이 정본</div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div style={{ ...card, color: "var(--fg-2)" }}>좌측에서 스터디를 선택하세요.</div>
          )}
        </div>
      </div>
    </main>
  );
}
