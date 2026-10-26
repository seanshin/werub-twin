"use client";

// B단계 다장기 3D 아바타 — 절차적 장기(심장·폐·신장) + Patient-360 오버레이.
// GPU 불요(클라이언트 렌더)·라이선스 무관(절차적 primitive). meshUrl prop = C단계(AI R2) 훅 선수용.
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

import { applyLatHeatmap } from "@/lib/cardiacViz";

type Organ = {
  risk?: string | null; alert?: boolean;
  ascvd10yrPct?: number | null; ascvdCategory?: string | null;
  beatBpm?: number; egfr?: number | null; ckdStage?: string | null;
  spo2?: number | null; rr?: number | null;
};
type Overlay = { alerts?: { organ: string; severity: string; type: string }[]; imagingCount?: number };

export type AvatarData = {
  organs: { heart: Organ; lungs: Organ; kidney: Organ };
  overlays?: Overlay;
};

const RISK_HEX: Record<string, number> = {
  high: 0xef4444, medium: 0xf59e0b, borderline: 0xf59e0b, low: 0x22c55e, intermediate: 0xf59e0b,
};
const riskColor = (r?: string | null) => (r && RISK_HEX[r] != null ? RISK_HEX[r] : 0x6b7280); // null=회색

export default function PatientAvatar({ data, meshUrl, streamUrl, onFrame, height = 320 }:
  { data: AvatarData; meshUrl?: string; streamUrl?: string;
    onFrame?: (v: Record<string, number>) => void; height?: number }) {
  const mount = useRef<HTMLDivElement>(null);
  const dataRef = useRef(data);
  useEffect(() => { dataRef.current = data; }, [data]);

  // A단계 라이브 틱(werub-physio-v1 SSE) — 프레임 도착 시 hr/rr를 갱신해 박동/호흡을 서버 구동.
  // 미연결/실패 시 liveRef=null → data.beatBpm 스냅샷으로 폴백(기존 절차적 애니메이션 유지).
  const liveRef = useRef<Record<string, number> | null>(null);
  const onFrameRef = useRef(onFrame);
  useEffect(() => { onFrameRef.current = onFrame; }, [onFrame]);
  useEffect(() => {
    liveRef.current = null;
    if (!streamUrl) return;
    let es: EventSource | null = null;
    try { es = new EventSource(streamUrl); } catch { return; }
    const onFr = (e: MessageEvent) => {
      try {
        const v = (JSON.parse(e.data)?.values) as Record<string, number> | undefined;
        if (v) { liveRef.current = v; onFrameRef.current?.(v); }
      } catch { /* 라인 파싱 실패 무시 */ }
    };
    es.addEventListener("frame", onFr as EventListener);
    const stop = () => { es?.close(); liveRef.current = null; };
    es.addEventListener("end", stop as EventListener);
    es.addEventListener("error", () => es?.close());  // 절차적 폴백(liveRef 유지 후 마지막 프레임으로)
    return () => { es?.removeEventListener("frame", onFr as EventListener); stop(); };
  }, [streamUrl]);

  useEffect(() => {
    const el = mount.current; if (!el) return;
    const W = el.clientWidth || 360, H = height;
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(50, W / H, 0.1, 100); cam.position.set(0, 0, 5.6);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(W, H); el.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 0.78));
    const dl = new THREE.DirectionalLight(0xffffff, 0.85); dl.position.set(2, 3, 4); scene.add(dl);

    // torso(반투명 몸통)
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(1.25, 1.9, 8, 20),
      new THREE.MeshStandardMaterial({ color: 0x2a3358, transparent: true, opacity: 0.18 }));
    scene.add(torso);

    // 절차적 장기 (meshUrl 미사용 시 — C단계엔 glTF 로드로 교체)
    const mkMat = () => new THREE.MeshStandardMaterial({ roughness: 0.45, metalness: 0.05,
      emissive: 0x000000 });
    const heart = new THREE.Mesh(new THREE.IcosahedronGeometry(0.52, 3), mkMat());
    heart.position.set(-0.22, 0.42, 0.45);
    const lungL = new THREE.Mesh(new THREE.CapsuleGeometry(0.34, 0.7, 6, 12), mkMat());
    const lungR = new THREE.Mesh(new THREE.CapsuleGeometry(0.34, 0.7, 6, 12), mkMat());
    lungL.position.set(-0.5, 0.45, 0.2); lungR.position.set(0.5, 0.45, 0.2);
    const kidL = new THREE.Mesh(new THREE.SphereGeometry(0.26, 14, 12), mkMat());
    const kidR = new THREE.Mesh(new THREE.SphereGeometry(0.26, 14, 12), mkMat());
    kidL.position.set(-0.42, -0.7, 0.1); kidR.position.set(0.42, -0.7, 0.1);
    kidL.scale.set(0.7, 1.1, 0.6); kidR.scale.set(0.7, 1.1, 0.6);
    [heart, lungL, lungR, kidL, kidR].forEach((m) => scene.add(m));

    // C단계: 환자 특이 폐 메시(glTF) 로드 — meshUrl 있으면 절차적 폐를 실제 메시로 대체.
    // 축 정렬: CT는 RAS(상단=+Z) → 아바타는 +Y 상단이라 X축 -90° 회전(축상 CT를 세움, 근사).
    const lungGroup = new THREE.Group();
    lungGroup.position.set(0, 0.42, 0.18); lungGroup.rotation.x = -Math.PI / 2;
    scene.add(lungGroup);
    let lungFit = 1; let lungLoaded = false; let disposed = false;
    if (meshUrl) {
      new GLTFLoader().load(meshUrl, (gltf) => {
        if (disposed) return;
        const g = gltf.scene;
        const box = new THREE.Box3().setFromObject(g);
        const size = new THREE.Vector3(); box.getSize(size);
        const center = new THREE.Vector3(); box.getCenter(center);
        g.position.sub(center);  // 메시 원점 중심
        g.traverse((o) => {
          const m = o as THREE.Mesh;
          if (m.isMesh) {
            // R3: 메시에 _LAT 정점속성 있으면 활성화맵 히트맵(vertexColors), 없으면 위험 색.
            const lat = applyLatHeatmap(m.geometry as THREE.BufferGeometry);
            m.material = new THREE.MeshStandardMaterial({
              color: lat ? 0xffffff : riskColor(dataRef.current.organs.lungs.risk),
              vertexColors: !!lat,
              transparent: true, opacity: 0.82, roughness: 0.5, metalness: 0.05, side: THREE.DoubleSide });
          }
        });
        lungFit = 1.9 / (Math.max(size.x, size.y, size.z) || 1);
        lungGroup.add(g); lungLoaded = true;
        lungL.visible = false; lungR.visible = false;  // 절차적 폐 숨김(실 메시 대체)
      }, undefined, () => { /* 로드 실패 → 절차적 폐 유지(무영향) */ });
    }

    let raf = 0; const t0 = performance.now();
    const loop = () => {
      const t = (performance.now() - t0) / 1000;
      const { heart: h, lungs: lu, kidney: k } = dataRef.current.organs;
      const live = liveRef.current;  // 라이브 프레임(있으면 hr/rr 서버 구동)
      // 심장: HR 박동 + 위험 색 + 알림 펄스(emissive). 라이브 hr 우선 → 스냅샷 폴백.
      const bpm = (live?.hr && live.hr > 0 ? live.hr : h.beatBpm) || 70;
      const beat = (t * bpm / 60) % 1;
      const pulse = Math.exp(-(((beat - 0.12) * 11) ** 2)) * 0.75 + Math.exp(-(((beat - 0.30) * 11) ** 2)) * 0.4;
      const hs = 1 + 0.28 * pulse; heart.scale.set(hs, hs, hs);
      const hm = heart.material as THREE.MeshStandardMaterial;
      hm.color.setHex(riskColor(h.risk)); hm.emissive.setHex(h.alert ? 0x7f1d1d : 0x000000);
      hm.emissiveIntensity = h.alert ? 0.4 + 0.4 * Math.sin(t * 5) : 0;
      // 폐: RR 호흡(라이브 우선 → 스냅샷 → 12) 확장/수축 + 색
      const rr = (live?.rr && live.rr > 0 ? live.rr : lu.rr) || 12;
      const breath = 1 + 0.12 * Math.sin(t * (rr / 60) * 2 * Math.PI);
      if (lungLoaded) {
        // 실 폐 메시(glTF): fit 스케일 × 호흡, 위험 색 + 알림 펄스(머티리얼 갱신)
        lungGroup.scale.setScalar(lungFit * breath);
        lungGroup.traverse((o) => {
          const m = o as THREE.Mesh;
          if (m.isMesh) {
            const lm = m.material as THREE.MeshStandardMaterial;
            lm.color.setHex(riskColor(lu.risk));
            lm.emissive.setHex(lu.alert ? 0x7f1d1d : 0x000000);
            lm.emissiveIntensity = lu.alert ? 0.35 + 0.35 * Math.sin(t * 5) : 0;
          }
        });
      } else {
        [lungL, lungR].forEach((lg) => {
          lg.scale.set(breath, breath, breath);
          const lm = lg.material as THREE.MeshStandardMaterial;
          lm.color.setHex(riskColor(lu.risk));
          lm.emissive.setHex(lu.alert ? 0x7f1d1d : 0x000000);
          lm.emissiveIntensity = lu.alert ? 0.4 + 0.4 * Math.sin(t * 5) : 0;
        });
      }
      // 신장: 위험 색(정적) + 알림 펄스
      [kidL, kidR].forEach((kd) => {
        const km = kd.material as THREE.MeshStandardMaterial;
        km.color.setHex(riskColor(k.risk));
        km.emissive.setHex(k.alert ? 0x7f1d1d : 0x000000);
        km.emissiveIntensity = k.alert ? 0.4 + 0.4 * Math.sin(t * 5) : 0;
      });
      scene.add(torso); // no-op keep ref
      renderer.render(scene, cam); raf = requestAnimationFrame(loop);
    };
    loop();
    return () => {
      disposed = true;
      cancelAnimationFrame(raf); renderer.dispose();
      if (renderer.domElement.parentNode) el.removeChild(renderer.domElement);
    };
    // meshUrl 변경 시 재마운트(현재 절차적만 — C단계 glTF 로드 시 분기)
  }, [height, meshUrl]);

  // 숫자 패널 폴백(3D 못 보는 환경·접근성) + 오버레이 요약
  const { heart, lungs, kidney } = data.organs;
  const ov = data.overlays;
  const chip = (label: string, risk?: string | null, extra?: string) => (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 5, padding: "2px 8px", borderRadius: 10,
      background: "#0f1426", fontSize: 12 }}>
      <span style={{ width: 8, height: 8, borderRadius: 4, background: `#${riskColor(risk).toString(16).padStart(6, "0")}` }} />
      {label}{extra ? ` ${extra}` : ""}{risk ? ` · ${risk}` : " · —"}
    </span>
  );

  return (
    <div>
      <div ref={mount} style={{ width: "100%", height }} />
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 6 }}>
        {chip("심장", heart.risk, heart.ascvd10yrPct != null ? `ASCVD ${heart.ascvd10yrPct}%` : undefined)}
        {chip("폐", lungs.risk, lungs.spo2 != null ? `SpO₂ ${lungs.spo2}` : "활력 없음")}
        {chip("신장", kidney.risk, kidney.egfr != null ? `eGFR ${kidney.egfr}${kidney.ckdStage ? "·" + kidney.ckdStage : ""}` : undefined)}
        {ov?.imagingCount ? <span style={{ fontSize: 12, color: "#9aa3bd" }}>🩻 영상 {ov.imagingCount}</span> : null}
      </div>
      {ov?.alerts?.length ? (
        <div style={{ marginTop: 4, fontSize: 12, color: "#fca5a5" }}>
          ⚠ {ov.alerts.map((a) => `${a.organ}(${a.type})`).join(", ")}
        </div>
      ) : null}
    </div>
  );
}
