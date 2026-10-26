"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";

const api = (p: string) => `/api/twin${p}`;

function mapColor(map?: number): number {
  if (!map) return 0xe0245e;
  if (map < 60) return 0x7f1d1d;      // 쇼크
  if (map < 70) return 0xdc2626;      // 저혈압
  if (map <= 105) return 0xe0245e;    // 정상(심장색)
  return 0x9333ea;                    // 고혈압
}

// 3D 박동 심장 아바타 — HR로 박동, MAP로 색
function HeartAvatar({ hr, map }: { hr: number; map?: number }) {
  const mount = useRef<HTMLDivElement>(null);
  const hrRef = useRef(hr); const colRef = useRef(mapColor(map));
  useEffect(() => { hrRef.current = hr; colRef.current = mapColor(map); }, [hr, map]);
  useEffect(() => {
    const el = mount.current; if (!el) return;
    const W = el.clientWidth || 360, H = 280;
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(50, W / H, 0.1, 100); cam.position.set(0, 0, 4.6);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(window.devicePixelRatio || 1); renderer.setSize(W, H); el.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dl = new THREE.DirectionalLight(0xffffff, 0.9); dl.position.set(2, 3, 4); scene.add(dl);
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(1.15, 1.5, 8, 20),
      new THREE.MeshStandardMaterial({ color: 0x2a3358, transparent: true, opacity: 0.22 }));
    scene.add(torso);
    const heart = new THREE.Mesh(new THREE.IcosahedronGeometry(0.62, 3),
      new THREE.MeshStandardMaterial({ color: 0xe0245e, roughness: 0.45, metalness: 0.05 }));
    heart.position.set(-0.18, 0.15, 0.55); scene.add(heart);
    let raf = 0; const t0 = performance.now();
    const loop = () => {
      const t = (performance.now() - t0) / 1000;
      const beat = (t * (hrRef.current || 70) / 60) % 1;        // 박동 위상
      const pulse = Math.exp(-(((beat - 0.12) * 11) ** 2)) * 0.75 + Math.exp(-(((beat - 0.30) * 11) ** 2)) * 0.4; // lub-dub
      const s = 1 + 0.3 * pulse; heart.scale.set(s, s, s);
      (heart.material as THREE.MeshStandardMaterial).color.setHex(colRef.current);
      heart.rotation.y += 0.005;
      renderer.render(scene, cam); raf = requestAnimationFrame(loop);
    };
    loop();
    return () => { cancelAnimationFrame(raf); renderer.dispose(); if (renderer.domElement.parentNode) el.removeChild(renderer.domElement); };
  }, []);
  return <div ref={mount} style={{ width: "100%", height: 280 }} />;
}

function Wave({ data, color = "var(--link)", h = 180 }: { data: number[]; color?: string; h?: number }) {
  if (!data?.length) return null;
  const w = 640;
  const min = Math.min(...data), max = Math.max(...data), span = max - min || 1;
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * w},${h - ((v - min) / span) * (h - 20) - 10}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: h, background: "var(--bg)", borderRadius: 8 }}>
      <polyline points={pts} fill="none" stroke={color} strokeWidth={2} />
    </svg>
  );
}

const MODELS = [
  { id: "cardiovascular", label: "혈류역학(Windkessel)" },
  { id: "cardiac_ap", label: "심장 활동전위" },
  { id: "respiratory", label: "호흡 역학" },
  { id: "renal_pk", label: "신장 약동학" },
];

export default function OrganPage() {
  const [model, setModel] = useState("cardiovascular");
  // 심혈관
  const [hr, setHr] = useState(75);
  const [R, setR] = useState(1.0);
  const [C, setC] = useState(1.5);
  const [sv, setSv] = useState(70);
  // 심장 활동전위
  const [stimP, setStimP] = useState(1.0);
  // 호흡
  const [rr, setRr] = useState(14);
  const [vt, setVt] = useState(500);
  const [lungC, setLungC] = useState(50);
  // 신장 약동학
  const [dose, setDose] = useState(500);
  const [egfr, setEgfr] = useState(90);
  const [res, setRes] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [icu, setIcu] = useState<any[]>([]);
  const [ecg, setEcg] = useState<number[]>([]);
  const [live, setLive] = useState(false);
  const [tick, setTick] = useState<any>(null);

  useEffect(() => {
    fetch(api("/api/v1/organ/icu")).then((r) => r.json()).then((j) => setIcu(j?.data || [])).catch(() => {});
  }, []);

  useEffect(() => {
    if (model !== "cardiovascular") return;
    const id = setTimeout(() => {
      fetch(api(`/api/v1/organ/ecg?hr=${Math.round(hr)}&duration=5`)).then((r) => r.json())
        .then((j) => setEcg(j?.data?.ecg || [])).catch(() => {});
    }, 450);
    return () => clearTimeout(id);
  }, [hr, model]);

  const b = res?.base;

  // 실시간 SSE 스트림 — 박동 위상·순간 혈압 라이브(바운드 후 자동 재연결)
  useEffect(() => {
    if (!live || model !== "cardiovascular") { setTick(null); return; }
    let es: EventSource | null = null;
    let stopped = false;
    const connect = () => {
      if (stopped) return;
      es = new EventSource(api(`/api/v1/organ/stream?hr=${Math.round(hr)}&systolic=${Math.round(b?.systolic ?? 120)}&ticks=30&interval_ms=500`));
      es.onmessage = (e) => { try { setTick(JSON.parse(e.data)); } catch { /* skip */ } };
      es.addEventListener("end", () => { es?.close(); if (!stopped) setTimeout(connect, 200); });
      es.onerror = () => { es?.close(); if (!stopped) setTimeout(connect, 1500); };
    };
    connect();
    return () => { stopped = true; es?.close(); };
  }, [live, model, hr, b?.systolic]);

  function loadPatient(t: any) {
    const cal = t.twin?.calibrated || {};
    setModel("cardiovascular");
    setHr(t.measured?.hr ?? 75);
    setR(cal.R ?? 1.0);
    setC(cal.C ?? 1.5);
    setSv(cal.stroke_volume ?? 70);
    if (t.cardiac_ap?.stim_period) setStimP(t.cardiac_ap.stim_period);  // cardiac_ap HR→자극주기 캘리브
  }

  const run = useCallback(async () => {
    setLoading(true);
    const cfg: Record<string, { params: any; whatif: any }> = {
      cardiovascular: { params: { hr, R, C, stroke_volume: sv }, whatif: { R: Math.round(R * 1.4 * 100) / 100 } },
      cardiac_ap: { params: { stim_period: stimP, duration: 10 }, whatif: { stim_period: Math.max(0.25, Math.round(stimP * 0.5 * 100) / 100) } },
      respiratory: { params: { rr, tidal_volume: vt, compliance: lungC }, whatif: { compliance: Math.round(lungC * 0.5) } },
      renal_pk: { params: { dose, egfr, doses: 4, interval_h: 8 }, whatif: { egfr: Math.max(10, Math.round(egfr * 0.4)) } },
    };
    const { params, whatif } = cfg[model];
    try {
      const r = await fetch(api("/api/v1/simulations/organ"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model, params, whatif }),
      }).then((x) => x.json());
      setRes(r?.data);
    } finally { setLoading(false); }
  }, [model, hr, R, C, sv, stimP, rr, vt, lungC, dose, egfr]);

  useEffect(() => { run(); }, [run]);

  const wf = res?.whatif;
  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)", marginBottom: 16 };
  const stat = (label: string, val: any, unit = "", color = "var(--fg)") => (
    <span>{label} <b style={{ fontSize: 22, color }}>{val}</b>{unit && <span style={{ color: "var(--fg-2)" }}> {unit}</span>}</span>
  );
  const slider = (label: string, val: number, set: (n: number) => void, min: number, max: number, step: number) => (
    <label style={{ display: "block", marginBottom: 8, fontSize: 13 }}>
      <span style={{ color: "var(--fg-2)" }}>{label}: <b style={{ color: "var(--fg)" }}>{val}</b></span>
      <input type="range" min={min} max={max} step={step} value={val}
        onChange={(e) => set(parseFloat(e.target.value))} style={{ width: "100%" }} />
    </label>
  );
  const whatifLabel: Record<string, string> = {
    cardiovascular: "저항 +40%", cardiac_ap: "심박 가속(주기 −50%)",
    respiratory: "폐 탄성 −50%(경직)", renal_pk: "eGFR −60%(신기능 악화)",
  };

  return (
    <main style={{ maxWidth: 880, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
      <h1>🫀 장기/생체 트윈 — 다장기 0D 생체 시뮬레이션 (PoC)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        심혈관·심장전기·호흡·신장약동학 축소차원 모델(CPU) · GPU openCARP/CFD로 확장 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      {icu.length > 0 && (
        <div style={card}>
          <h3 style={{ marginTop: 0 }}>🛏 ICU 환자 생체 트윈 (실측 활력징후 캘리브레이션)</h3>
          <div style={{ display: "grid", gap: 6 }}>
            {icu.map((t) => {
              const tw = t.twin || {};
              const ca = t.cardiac_ap || {};
              return (
                <div key={t.admissionId || t.bed} style={{ display: "flex", alignItems: "center", gap: 12, padding: "6px 10px", background: "var(--el)", borderRadius: 8, fontSize: 13, flexWrap: "wrap" }}>
                  <span style={{ width: 10, height: 10, borderRadius: 5, background: t.riskLevel === "HIGH" ? "var(--risk-high)" : "var(--risk-med)" }} />
                  <b>{t.bed}</b>
                  <span style={{ color: "var(--fg-2)" }}>NEWS2 {t.news2Score}</span>
                  <span>실측 HR {t.measured?.hr} · SBP {t.measured?.systolicBp} · SpO₂ {t.measured?.spo2}</span>
                  <span style={{ color: "var(--link)" }}>→ 시뮬 {tw.systolic}/{tw.diastolic} (MAP {tw.map}, CO {tw.cardiac_output_lpm})</span>
                  {ca.capture_ratio != null && (
                    <span style={{ color: ca.capture_ratio < 1 ? "var(--risk-high)" : "var(--risk-low)" }}>AP 캡처 {ca.capture_ratio}</span>
                  )}
                  <button onClick={() => loadPatient(t)} style={{ marginLeft: "auto", padding: "3px 10px", borderRadius: 6, border: 0, background: "#2563eb", color: "#fff", cursor: "pointer" }}>불러오기</button>
                </div>
              );
            })}
          </div>
          <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
            ⚠️ HIS ICU NEWS2 온디맨드 · 트윈 미저장 · 접근 감사 · "불러오기"로 혈류역학·심장전기(자극주기) 캘리브 적용
          </div>
        </div>
      )}

      <div style={card}>
        <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
          {MODELS.map((m) => (
            <button key={m.id} onClick={() => setModel(m.id)}
              style={{ padding: "6px 12px", borderRadius: 8, border: 0, cursor: "pointer",
                background: model === m.id ? "#2563eb" : "var(--el)", color: model === m.id ? "#fff" : "var(--fg)" }}>
              {m.label}
            </button>
          ))}
        </div>
        {model === "cardiovascular" && (
          <>
            {slider("심박수 HR (bpm)", hr, setHr, 40, 160, 1)}
            {slider("체혈관 저항 R", R, setR, 0.5, 2.5, 0.1)}
            {slider("동맥 컴플라이언스 C", C, setC, 0.5, 3, 0.1)}
            {slider("일회박출량 SV (mL)", sv, setSv, 40, 120, 5)}
          </>
        )}
        {model === "cardiac_ap" && slider("자극 주기 (s) — 작을수록 빠른 심박(HR≈60/주기)", stimP, setStimP, 0.25, 2.0, 0.05)}
        {model === "respiratory" && (
          <>
            {slider("호흡수 RR (회/분)", rr, setRr, 6, 40, 1)}
            {slider("일회호흡량 Vt (mL)", vt, setVt, 200, 800, 10)}
            {slider("폐 탄성 C (mL/cmH₂O)", lungC, setLungC, 15, 80, 1)}
          </>
        )}
        {model === "renal_pk" && (
          <>
            {slider("1회 투여량 (mg)", dose, setDose, 100, 1500, 50)}
            {slider("eGFR (mL/min/1.73㎡)", egfr, setEgfr, 10, 120, 1)}
          </>
        )}
      </div>

      {model === "cardiovascular" && b && (
        <div style={card}>
          <h3 style={{ marginTop: 0, display: "flex", alignItems: "center", gap: 12 }}>
            🫀 3D 생체 아바타 — 박동 심장 (HR {hr}bpm · MAP {b.map})
            <button onClick={() => setLive((v) => !v)} style={{ marginLeft: "auto", padding: "4px 12px", borderRadius: 6, border: 0, cursor: "pointer", fontSize: 13, background: live ? "var(--risk-low)" : "var(--el)", color: live ? "#fff" : "var(--fg)" }}>
              {live ? "● LIVE 스트림" : "○ 라이브 켜기"}
            </button>
          </h3>
          <HeartAvatar hr={hr} map={b.map} />
          {live && tick && (
            <div style={{ marginTop: 8, display: "flex", gap: 18, fontSize: 13, color: "var(--fg-2)", flexWrap: "wrap" }}>
              <span>실시간 SSE · 박동위상 <b style={{ color: "var(--risk-low)" }}>{Math.round((tick.phase ?? 0) * 100)}%</b></span>
              <span>순간 동맥압 <b style={{ color: "var(--fg)" }}>{tick.instantaneous_bp}</b> mmHg</span>
              <span>틱 #{tick.i}</span>
            </div>
          )}
          {ecg.length > 0 && (
            <div style={{ marginTop: 8 }}>
              <div style={{ color: "var(--fg-2)", fontSize: 12 }}>생리학적 ECG (NeuroKit2)</div>
              <Wave data={ecg} color="var(--risk-low)" h={110} />
            </div>
          )}
          <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 4 }}>
            심박수로 박동 · MAP 색상(쇼크 적갈/저혈압 적/정상 심장색/고혈압 보라) · "라이브"는 SSE 실시간 활력 스트림
          </div>
        </div>
      )}

      {b && (
        <div style={card}>
          <h3 style={{ marginTop: 0 }}>
            {model === "cardiovascular" ? "동맥압 파형 (1박동)" : model === "cardiac_ap" ? "활동전위 파형" : model === "respiratory" ? "폐용적 파형" : "혈장 약물농도(반복투여)"}
            {loading && <span style={{ color: "var(--fg-2)", fontSize: 13 }}> …</span>}
          </h3>
          <Wave data={b.waveform} color={model === "renal_pk" ? "var(--ai)" : model === "respiratory" ? "var(--link)" : "var(--link)"} />
          {model === "respiratory" && b.pressure_waveform && (
            <div style={{ marginTop: 8 }}>
              <div style={{ color: "var(--fg-2)", fontSize: 12 }}>기도압 파형 (cmH₂O)</div>
              <Wave data={b.pressure_waveform} color="var(--risk-med)" h={110} />
            </div>
          )}
          <div style={{ display: "flex", gap: 24, marginTop: 12, flexWrap: "wrap" }}>
            {model === "cardiovascular" && (<>
              {stat("수축기", b.systolic)} {stat("이완기", b.diastolic)} {stat("MAP", b.map, "mmHg")}
              <span style={{ color: "var(--fg-2)" }}>심박출량 {b.cardiac_output_lpm} L/min</span>
            </>)}
            {model === "cardiac_ap" && (<>
              <span>흥분 {b.spikes}/{b.stimuli}회</span>
              {stat("캡처율", b.capture_ratio, "", b.capture_ratio < 1 ? "var(--risk-high)" : "var(--risk-low)")}
              {b.apd90_ms != null && stat("APD90", b.apd90_ms, "ms")}
              {b.v_peak_mv != null && stat("정점", b.v_peak_mv, "mV")}
              {b.v_rest_mv != null && <span style={{ color: "var(--fg-2)" }}>정지 {b.v_rest_mv}mV · dV/dt {b.dvdt_max_mv_ms}mV/ms</span>}
              <span style={{ color: "var(--fg-2)" }}>ERP≈{b.erp_s}s · 자극주기 {b.params?.stim_period}s</span>
              {b.model_ref && <span style={{ color: "var(--fg-3)", fontSize: 11, width: "100%" }}>모델: {b.model_ref}</span>}
              <span style={{ color: "var(--fg-2)", fontSize: 12, width: "100%" }}>{b.note}</span>
            </>)}
            {model === "respiratory" && (<>
              {stat("분당환기", b.minute_ventilation_lpm, "L/min")}
              {stat("폐포환기", b.alveolar_ventilation_lpm, "L/min")}
              {stat("첨두기도압", b.peak_pressure, "cmH₂O", b.peak_pressure > 30 ? "var(--risk-high)" : "var(--fg)")}
              <span style={{ color: "var(--fg-2)", fontSize: 12, width: "100%" }}>{b.note}</span>
            </>)}
            {model === "renal_pk" && (<>
              {stat("클리어런스", b.clearance_lph, "L/h")}
              {stat("반감기", b.half_life_h, "h", b.half_life_h > 12 ? "var(--risk-high)" : "var(--fg)")}
              {stat("축적비", b.accumulation, "", b.accumulation > 2 ? "var(--risk-high)" : "var(--fg)")}
              <span style={{ color: "var(--fg-2)" }}>최고 {b.peak_conc} · 최저 {b.trough_conc} mg/L</span>
              <span style={{ color: "var(--fg-2)", fontSize: 12, width: "100%" }}>{b.note}</span>
            </>)}
          </div>
        </div>
      )}

      {wf && res?.delta && (
        <div style={card}>
          <h3 style={{ marginTop: 0 }}>What-if: {whatifLabel[model]}</h3>
          <Wave data={wf.waveform} color="var(--risk-med)" h={140} />
          <div style={{ display: "flex", gap: 18, marginTop: 10, flexWrap: "wrap" }}>
            {Object.entries(res.delta).map(([k, v]: any) => (
              <span key={k}><b>{k}</b>: {v > 0 ? "+" : ""}{v}</span>
            ))}
          </div>
        </div>
      )}

      <div style={{ color: "var(--fg-2)", fontSize: 12 }}>
        ⚠️ 0D 축소모델 PoC(교육·개념검증용) — 임상 사용 아님. 환자별 캘리브레이션·3D EP/CFD는 GPU 확보 후.
      </div>
    </main>
  );
}
