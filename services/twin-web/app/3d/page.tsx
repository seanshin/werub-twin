"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const api = (p: string) => `/api/twin${p}`;

const BED_COLOR: Record<string, number> = {
  OCCUPIED: 0xef4444, occupied: 0xef4444,
  AVAILABLE: 0x22c55e, available: 0x22c55e,
  CLEANING: 0xf59e0b, BLOCKED: 0x6b7280,
};
const RISK_COLOR: Record<string, number> = { high: 0xef4444, medium: 0xf59e0b, low: 0x22c55e };

function makeLabel(text: string, color = "var(--fg)"): THREE.Sprite {
  const c = document.createElement("canvas");
  c.width = 256; c.height = 64;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "rgba(10,16,32,0.0)"; ctx.fillRect(0, 0, 256, 64);
  ctx.font = "bold 28px system-ui, sans-serif"; ctx.fillStyle = color;
  ctx.textBaseline = "middle"; ctx.fillText(text, 6, 34);
  const tex = new THREE.CanvasTexture(c);
  const spr = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
  spr.scale.set(9, 2.25, 1);
  return spr;
}

function fhirName(p: any): string {
  const n = p?.name?.[0];
  if (!n) return p?.id || "환자";
  return (`${(n.given || []).join(" ")} ${n.family || ""}`).trim() || n.text || p.id;
}
function codeText(res: any): string {
  const c = res?.code || res?.medicationCodeableConcept;
  return c?.text || c?.coding?.[0]?.display || res?.medicationReference?.display || "—";
}
function Row({ k, v, color }: { k: string; v: any; color?: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12, padding: "5px 0", fontSize: 14, borderBottom: "1px solid var(--el)" }}>
      <span style={{ color: "var(--fg-2)" }}>{k}</span>
      <span style={{ color: color || "var(--fg)", textAlign: "right" }}>{v === undefined || v === null || v === "" ? "—" : String(v)}</span>
    </div>
  );
}
const RISK_HEX: Record<string, string> = { high: "var(--risk-high)", medium: "var(--risk-med)", low: "var(--risk-low)" };
const BED_HEX: Record<string, string> = { OCCUPIED: "var(--risk-high)", AVAILABLE: "var(--risk-low)", CLEANING: "var(--risk-med)", BLOCKED: "var(--fg-3)" };

export default function ThreeDView() {
  const mountRef = useRef<HTMLDivElement>(null);
  const panelWRef = useRef(0);              // 패널 폭(열리면 3D 영역 축소→중심 좌측 이동)
  const resizeRef = useRef<() => void>(() => {});
  const [info, setInfo] = useState<string>("");
  const [counts, setCounts] = useState({ beds: 0, devices: 0, occ: 0, patients: 0 });
  const [detail, setDetail] = useState<any>(null);   // 온디맨드 clinical(PHI)

  useEffect(() => {
    const mount = mountRef.current!;
    // 패널 폭만큼 좌측으로 렌더 영역 축소 → 건물 중심이 보이는 영역 중앙으로 이동
    const W = () => Math.max(50, mount.clientWidth - panelWRef.current), H = () => mount.clientHeight || 600;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1020);
    const camera = new THREE.PerspectiveCamera(55, W() / H(), 0.1, 1000);
    camera.position.set(34, 30, 40);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(W(), H()); renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    mount.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true; controls.target.set(0, 14, 0);

    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dir = new THREE.DirectionalLight(0xffffff, 1.1); dir.position.set(30, 50, 20); scene.add(dir);
    const grid = new THREE.GridHelper(120, 30, 0x223, 0x1a2240); grid.position.y = -0.1; scene.add(grid);

    const building = new THREE.Group(); scene.add(building);
    const pickables: THREE.Object3D[] = [];

    function clearGroup(g: THREE.Group) {
      while (g.children.length) {
        const o = g.children.pop()!;
        (o as any).geometry?.dispose?.(); (o as any).material?.dispose?.();
        g.remove(o);
      }
    }

    function build(beds: any[], devices: any[], patients: any[], icuBeds: any[], orRooms: any[]) {
      clearGroup(building); pickables.length = 0;
      const bedPos: Record<string, THREE.Vector3> = {};  // bed twin_id → 위치(환자 배치용)
      // 병동별 그룹 → 층
      const wards: Record<string, any[]> = {};
      for (const b of beds) { const w = b.current_state?.ward || "기타"; (wards[w] ||= []).push(b); }
      const wardKeys = Object.keys(wards);
      const FLOOR_H = 7, COLS = 5, GAP = 1.7, BED = 1.2;

      wardKeys.forEach((wk, wi) => {
        const list = wards[wk];
        const rows = Math.ceil(list.length / COLS);
        const slabW = COLS * GAP + 2, slabD = rows * GAP + 2;
        const y = wi * FLOOR_H;
        // 층 슬래브
        const slab = new THREE.Mesh(
          new THREE.BoxGeometry(slabW, 0.4, slabD),
          new THREE.MeshStandardMaterial({ color: 0x161d35, roughness: 0.9 }));
        slab.position.set(0, y, 0); building.add(slab);
        // 반투명 벽(층 윤곽)
        const wall = new THREE.Mesh(
          new THREE.BoxGeometry(slabW, FLOOR_H - 0.6, slabD),
          new THREE.MeshStandardMaterial({ color: 0x2a3358, transparent: true, opacity: 0.06 }));
        wall.position.set(0, y + FLOOR_H / 2 - 0.3, 0); building.add(wall);
        // 병동 라벨
        const lab = makeLabel(`${wi + 1}F  ${wk.slice(-4)}  (${list.length})`);
        lab.position.set(-slabW / 2 - 1, y + 2.4, slabD / 2 + 1); building.add(lab);
        // 병상
        list.forEach((b, i) => {
          const r = Math.floor(i / COLS), c = i % COLS;
          const st = b.current_state?.status || "UNKNOWN";
          const m = new THREE.Mesh(
            new THREE.BoxGeometry(BED, 0.9, BED),
            new THREE.MeshStandardMaterial({ color: BED_COLOR[st] ?? 0x374151 }));
          m.position.set((c - (COLS - 1) / 2) * GAP, y + 0.8, (r - (rows - 1) / 2) * GAP);
          m.userData = { kind: "bed", title: b.name || b.twin_id, state: b.current_state || {}, label: `🛏 ${b.name || b.twin_id} · ${st} · 클릭=상세` };
          building.add(m); pickables.push(m);
          bedPos[b.twin_id] = m.position.clone();
        });
      });

      // ICU / OR 층 (병동 위)
      const renderUnit = (label: string, items: any[], fi: number, colorOf: (x: any) => number, kind: string, slabColor: number) => {
        const rows = Math.ceil(items.length / COLS) || 1;
        const slabW = COLS * GAP + 2, slabD = rows * GAP + 2, y = fi * FLOOR_H;
        const slab = new THREE.Mesh(new THREE.BoxGeometry(slabW, 0.4, slabD),
          new THREE.MeshStandardMaterial({ color: slabColor, roughness: 0.9 }));
        slab.position.set(0, y, 0); building.add(slab);
        const lab = makeLabel(`${label} (${items.length})`, "var(--ai)");
        lab.position.set(-slabW / 2 - 1, y + 2.4, slabD / 2 + 1); building.add(lab);
        items.forEach((it, i) => {
          const r = Math.floor(i / COLS), c = i % COLS;
          const m = new THREE.Mesh(new THREE.BoxGeometry(BED, 0.9, BED),
            new THREE.MeshStandardMaterial({ color: colorOf(it) }));
          m.position.set((c - (COLS - 1) / 2) * GAP, y + 0.8, (r - (rows - 1) / 2) * GAP);
          m.userData = { kind, title: it.name || it.twin_id, state: it.current_state || {},
            label: `${label} ${it.name || it.twin_id} · 클릭=상세` };
          building.add(m); pickables.push(m);
        });
      };
      renderUnit("ICU", icuBeds, wardKeys.length, (b) => BED_COLOR[b.current_state?.status] ?? 0x374151, "bed", 0x1b2347);
      renderUnit("OR", orRooms, wardKeys.length + 1, (r) => (r.current_state?.isActive ? 0x22c55e : 0x6b7280), "or_room", 0x231b47);

      // 환자 — bedRef 병상 위치에 마커(구체), 위험도 색. 미배정은 상단에 모음
      const topY = (wardKeys.length + 2) * FLOOR_H + 2;
      let unassigned = 0;
      patients.forEach((p) => {
        const s = p.current_state || {};
        const col = RISK_COLOR[s.riskLevel] ?? 0x60a5fa;
        const m = new THREE.Mesh(new THREE.SphereGeometry(0.5, 18, 14),
          new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.3 }));
        const pos = s.bedRef ? bedPos[s.bedRef] : null;
        if (pos) m.position.set(pos.x, pos.y + 1.7, pos.z);
        else { m.position.set((unassigned++ - 2) * 1.6, topY, 0); }
        const pid = (s.patientRef || "").split("/")[1] || "";
        m.userData = { kind: "patient", patientId: pid, state: s, label: `👤 ${s.patientRef || p.twin_id} · ${s.riskLevel} ${s.riskScore} · 재입원 ${s.readmissionRisk ?? "—"}/합병증 ${s.complicationRisk ?? "—"} · 클릭=상세` };
        building.add(m); pickables.push(m);
      });

      // 기기 — 우측 유틸리티 랙 (위험도 색)
      const baseX = (COLS * GAP) / 2 + 7;
      devices.forEach((d, i) => {
        const s = d.current_state || {};
        const col = RISK_COLOR[s.riskLevel] ?? 0x6b7280;
        const m = new THREE.Mesh(new THREE.ConeGeometry(0.7, 1.6, 6),
          new THREE.MeshStandardMaterial({ color: col }));
        const r = Math.floor(i / 3), c = i % 3;
        m.position.set(baseX + c * 2.2, 1 + r * 2.4, 0);
        m.userData = { kind: "device", title: d.name, state: s, label: `🩺 ${d.name} · ${s.riskLevel} ${s.riskScore}${s.overdueInspection ? " · 점검초과" : ""} · 클릭=상세` };
        building.add(m); pickables.push(m);
      });
      const dlab = makeLabel("의료기기 (PdM)", "var(--fg-2)");
      dlab.position.set(baseX + 2, 1 + Math.ceil(devices.length / 3) * 2.4, 0); building.add(dlab);
    }

    // hover tooltip
    const ray = new THREE.Raycaster(); const mouse = new THREE.Vector2();
    function onMove(e: PointerEvent) {
      const rect = renderer.domElement.getBoundingClientRect();
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      ray.setFromCamera(mouse, camera);
      const hit = ray.intersectObjects(pickables, false)[0];
      setInfo(hit ? (hit.object.userData as any).label : "");
    }
    renderer.domElement.addEventListener("pointermove", onMove);

    // 클릭 → 환자 마커면 온디맨드 clinical(PHI) 조회
    let downXY = { x: 0, y: 0 };
    const onDown = (e: PointerEvent) => { downXY = { x: e.clientX, y: e.clientY }; };
    function onClick(e: MouseEvent) {
      if (Math.hypot(e.clientX - downXY.x, e.clientY - downXY.y) > 5) return;  // 드래그 제외
      const rect = renderer.domElement.getBoundingClientRect();
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      ray.setFromCamera(mouse, camera);
      const hit = ray.intersectObjects(pickables, false)[0];
      const ud = (hit?.object.userData as any);
      if (!ud?.kind) return;
      if (ud.kind === "patient" && ud.patientId) {
        setDetail({ kind: "patient", patientId: ud.patientId, twin: ud.state, __loading: true });
        fetch(api(`/api/v1/patients/${ud.patientId}/clinical`))
          .then((r) => r.json())
          .then((j) => setDetail(j.data
            ? { kind: "patient", patientId: ud.patientId, twin: ud.state, ...j.data }
            : { kind: "patient", __error: true }))
          .catch(() => setDetail({ kind: "patient", __error: true }));
      } else if (ud.kind === "bed" || ud.kind === "device") {
        setDetail({ kind: ud.kind, title: ud.title, state: ud.state || {} });
      }
    }
    renderer.domElement.addEventListener("pointerdown", onDown);
    renderer.domElement.addEventListener("click", onClick);

    let raf = 0;
    const loop = () => { controls.update(); renderer.render(scene, camera); raf = requestAnimationFrame(loop); };
    loop();

    const onResize = () => { camera.aspect = W() / H(); camera.updateProjectionMatrix(); renderer.setSize(W(), H()); };
    resizeRef.current = onResize;
    window.addEventListener("resize", onResize);

    async function refresh() {
      try {
        const [b, dev, pt, icu, or] = await Promise.all([
          fetch(api("/api/v1/twins?type=facility&size=200")).then((r) => r.json()),
          fetch(api("/api/v1/twins?type=device&size=200")).then((r) => r.json()),
          fetch(api("/api/v1/twins?type=patient&size=200")).then((r) => r.json()),
          fetch(api("/api/v1/twins?type=icu_bed&size=200")).then((r) => r.json()),
          fetch(api("/api/v1/twins?type=or_room&size=200")).then((r) => r.json()),
        ]);
        const beds = b?.data || [], devices = dev?.data || [], patients = pt?.data || [];
        const icuBeds = icu?.data || [], orRooms = or?.data || [];
        const occ = beds.filter((x: any) => (x.current_state?.status || "").toUpperCase() === "OCCUPIED").length;
        setCounts({ beds: beds.length, devices: devices.length, occ, patients: patients.length });
        build(beds, devices, patients, icuBeds, orRooms);
      } catch { /* noop */ }
    }
    refresh();
    const t = setInterval(refresh, 20000);

    return () => {
      clearInterval(t); cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      renderer.domElement.removeEventListener("pointermove", onMove);
      renderer.domElement.removeEventListener("pointerdown", onDown);
      renderer.domElement.removeEventListener("click", onClick);
      renderer.dispose(); mount.removeChild(renderer.domElement);
    };
  }, []);

  // 상세 패널 열림/닫힘 → 3D 렌더 영역 좌측 축소(중심 이동)
  useEffect(() => {
    panelWRef.current = detail ? Math.min(360, (typeof window !== "undefined" ? window.innerWidth : 1200) * 0.92) : 0;
    resizeRef.current();
  }, [detail]);

  return (
    <main style={{ position: "relative", height: "100vh", overflow: "hidden" }}>
      <div style={{ position: "absolute", top: 16, left: 20, zIndex: 10 }}>
        <h2 style={{ margin: 0 }}>🏥 메디컬 디지털 트윈 — 3D 병원 뷰</h2>
        <div style={{ color: "var(--fg-2)", fontSize: 13 }}>
          병동={"층"} · 병상 {counts.beds}(사용 {counts.occ}) · 기기 {counts.devices} · 환자 {counts.patients} · 드래그 회전 / 휠 줌 ·{" "}
          <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
        </div>
        <div style={{ marginTop: 6, fontSize: 12 }}>
          🟥 사용/고위험 · 🟩 가용/정상 · 🟧 청소·중위험 · ⬤ 박스=병상 / 콘=기기 / 구체=환자(위험색)
        </div>
      </div>
      {info && (
        <div style={{ position: "absolute", bottom: 20, left: 20, zIndex: 10, background: "var(--card)",
          border: "1px solid var(--border-strong)", borderRadius: 8, padding: "8px 12px", fontSize: 14 }}>
          {info}
        </div>
      )}
      {detail && (
        <div style={{
          position: "absolute", top: 0, right: 0, zIndex: 20, width: 360, maxWidth: "92vw", height: "100%",
          background: "var(--el)", borderLeft: "1px solid var(--border-strong)", padding: 18, overflowY: "auto",
          boxShadow: "-8px 0 24px rgba(0,0,0,0.4)",
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0 }}>
              {detail.kind === "bed" ? "🛏 병상 상세" : detail.kind === "device" ? "🩺 기기 상세"
                : detail.kind === "or_room" ? "🔧 수술실 상세" : "👤 환자 상세"}
            </h3>
            <button onClick={() => setDetail(null)} style={{ background: "var(--el)", color: "var(--fg)", border: "1px solid var(--border-strong)", borderRadius: 6, padding: "4px 10px", cursor: "pointer" }}>닫기</button>
          </div>

          {/* 병상 */}
          {detail.kind === "bed" && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 20, marginBottom: 8 }}>{detail.title}</div>
              <Row k="상태" v={detail.state.status} color={BED_HEX[detail.state.status]} />
              <Row k="병동" v={detail.state.ward} />
              <Row k="병실" v={detail.state.room} />
              <Row k="병상" v={detail.state.bed} />
              <Row k="환자" v={detail.state.patientRef} />
              <div style={{ marginTop: 14, fontSize: 12, color: "var(--fg-2)" }}>HIS 인제스트(60s) · 비PHI</div>
            </div>
          )}

          {/* 기기 */}
          {detail.kind === "device" && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 20, marginBottom: 8 }}>{detail.title}</div>
              <Row k="상태" v={detail.state.status} />
              <Row k="분류" v={detail.state.category} />
              <Row k="위치" v={detail.state.location} />
              <Row k="PdM 위험" v={`${detail.state.riskLevel} (${detail.state.riskScore})`} color={RISK_HEX[detail.state.riskLevel]} />
              <Row k="점검 예정" v={detail.state.nextInspectionDue?.slice(0, 10)} color={detail.state.overdueInspection ? "var(--risk-high)" : undefined} />
              <Row k="점검 기한초과" v={detail.state.overdueInspection ? "예" : "아니오"} color={detail.state.overdueInspection ? "var(--risk-high)" : undefined} />
              <Row k="마지막 정비" v={detail.state.lastMaintenanceAt?.slice(0, 10)} />
              <Row k="정비 횟수" v={detail.state.maintenanceCount} />
              <Row k="고장 이력" v={detail.state.failureCount} />
              <div style={{ marginTop: 14, fontSize: 12, color: "var(--fg-2)" }}>HIS equipment 인제스트 · 룰 기반 PdM · 비PHI</div>
            </div>
          )}

          {/* 수술실 */}
          {detail.kind === "or_room" && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 20, marginBottom: 8 }}>{detail.title}</div>
              <Row k="유형" v={detail.state.roomType} />
              <Row k="층" v={detail.state.floor} />
              <Row k="가동" v={detail.state.isActive ? "활성" : "비활성"} color={detail.state.isActive ? "var(--risk-low)" : "var(--fg-3)"} />
              <Row k="예정 수술" v={detail.state.scheduled} />
              <div style={{ marginTop: 14, fontSize: 12, color: "var(--fg-2)" }}>HIS surgery/rooms · 비PHI</div>
            </div>
          )}

          {/* 환자 (온디맨드 PHI) */}
          {detail.kind === "patient" && (
            detail.__loading ? <p style={{ color: "var(--fg-2)" }}>HIS에서 조회 중…</p>
            : detail.__error ? <p style={{ color: "var(--risk-high)" }}>조회 실패 (권한/연결 확인)</p>
            : (
            <>
              <div style={{ marginTop: 12, fontSize: 20 }}>{fhirName(detail.patient)}</div>
              <div style={{ color: "var(--fg-2)", fontSize: 13 }}>
                {detail.patient?.gender || "?"} · {detail.patient?.birthDate || "생년월일 비공개"} · MRN {detail.patient?.id?.slice(-6) || "—"}
              </div>
              {detail.twin && (
                <div style={{ margin: "8px 0" }}>
                  <Row k="AI 위험" v={`${detail.twin.riskLevel} (${detail.twin.riskScore})`} color={RISK_HEX[detail.twin.riskLevel]} />
                  <Row k="재입원 / 합병증" v={`${detail.twin.readmissionRisk ?? "—"} / ${detail.twin.complicationRisk ?? "—"}`} />
                </div>
              )}
              <h4 style={{ marginBottom: 4 }}>진단 ({detail.conditions?.length || 0})</h4>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
                {(detail.conditions || []).map((c: any, i: number) => <li key={i}>{codeText(c)}</li>)}
              </ul>
              <h4 style={{ marginBottom: 4 }}>투약 ({detail.medications?.length || 0})</h4>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
                {(detail.medications || []).map((m: any, i: number) => <li key={i}>{codeText(m)}</li>)}
              </ul>
              <h4 style={{ marginBottom: 4 }}>알러지 ({detail.allergies?.length || 0})</h4>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
                {(detail.allergies || []).map((a: any, i: number) => <li key={i}>{codeText(a)}</li>)}
                {(detail.allergies || []).length === 0 && <li style={{ color: "var(--fg-2)" }}>없음</li>}
              </ul>
              <div style={{ marginTop: 16, fontSize: 12, color: "var(--fg-2)", borderTop: "1px solid var(--border-strong)", paddingTop: 10 }}>
                ⚠️ HIS 온디맨드 조회(PHI) · 트윈 미저장 · 접근 감사 기록됨
              </div>
            </>
          ))}
        </div>
      )}
      <div ref={mountRef} style={{ width: "100%", height: "100%" }} />
    </main>
  );
}
