// R3 심장 EP 시각화 — 포맷 확정분(결정2) 선구현. 오케스트레이션(결정1)은 미포함.
// LAT(활성화시각 ms) 히트맵 + 12-lead ECG. 합의 포맷: r3-reply-twin.md 결정2.
// AI 인터페이스 확정 시 실데이터로 즉시 활성(현재 합성 데이터로 렌더 검증).
import * as THREE from "three";

// ── LAT 히트맵 색상(순수·THREE 무관) ──
// 활성화 빠름(낮은 ms)=파랑 → 늦음(높은 ms)=빨강. 표준 activation map 컬러맵.
export function latToHeatColor(lat: number, min: number, max: number): [number, number, number] {
  const t = max > min ? Math.max(0, Math.min(1, (lat - min) / (max - min))) : 0;
  // blue(0)→cyan(.25)→green(.5)→yellow(.75)→red(1)
  if (t < 0.25) return [0, t / 0.25, 1];
  if (t < 0.5) return [0, 1, 1 - (t - 0.25) / 0.25];
  if (t < 0.75) return [(t - 0.5) / 0.25, 1, 0];
  return [1, 1 - (t - 0.75) / 0.25, 0];
}

// glTF 메시 geometry에 _LAT 정점속성 → vertex color 히트맵 적용.
// 반환: {min, max} (색 정규화·범례용). _LAT 없으면 null.
export function applyLatHeatmap(geometry: THREE.BufferGeometry): { min: number; max: number } | null {
  const lat = geometry.getAttribute("_LAT") as THREE.BufferAttribute | undefined;
  if (!lat) return null;
  const n = lat.count;
  let min = Infinity, max = -Infinity;
  for (let i = 0; i < n; i++) { const v = lat.getX(i); if (v < min) min = v; if (v > max) max = v; }
  const colors = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const [r, g, b] = latToHeatColor(lat.getX(i), min, max);
    colors[i * 3] = r; colors[i * 3 + 1] = g; colors[i * 3 + 2] = b;
  }
  geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  return { min, max };
}

// ── 합성 데이터(인터페이스 확정 전 렌더 검증·데모) ──
// 합성 LAT: 정점 위치(y) 기반 전파 그라데이션(상→하 활성화). 임상 무의미·렌더 검증용.
export function syntheticLat(geometry: THREE.BufferGeometry): void {
  const pos = geometry.getAttribute("position") as THREE.BufferAttribute;
  const n = pos.count;
  const lat = new Float32Array(n);
  for (let i = 0; i < n; i++) lat[i] = 40 + (1 - (pos.getY(i) + 1) / 2) * 80; // 40~120ms
  geometry.setAttribute("_LAT", new THREE.BufferAttribute(lat, 1));
}

// 합성 12-lead ECG(PQRST 근사·임상 무의미). 합의 포맷 검증용.
export function syntheticEcg(fsHz = 500, durationMs = 2500, hr = 72):
  { leads: Record<string, number[]>; fs_hz: number; duration_ms: number } {
  const n = Math.round((durationMs / 1000) * fsHz);
  const rr = 60 / hr; // 박동 주기(초)
  const names = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"];
  const amp: Record<string, number> = { I: 0.8, II: 1.0, III: 0.5, aVR: -0.7, aVL: 0.4, aVF: 0.7,
    V1: 0.4, V2: 0.9, V3: 1.2, V4: 1.4, V5: 1.0, V6: 0.7 };
  const beat = (tt: number, a: number) => {
    const ph = (tt % rr) / rr; // 0~1
    const g = (c: number, w: number, h: number) => h * Math.exp(-(((ph - c) / w) ** 2));
    return a * (g(0.15, 0.025, 0.12) + g(0.25, 0.012, -0.1) + g(0.27, 0.01, 1.0)
      + g(0.30, 0.012, -0.25) + g(0.45, 0.05, 0.25)); // P, Q, R, S, T
  };
  const leads: Record<string, number[]> = {};
  for (const name of names) {
    const a = amp[name];
    leads[name] = Array.from({ length: n }, (_, i) => +(beat(i / fsHz, a)).toFixed(4));
  }
  return { leads, fs_hz: fsHz, duration_ms: durationMs };
}
