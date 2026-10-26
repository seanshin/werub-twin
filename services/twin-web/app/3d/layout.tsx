// 보조 페이지 라이트 임상 테마 래퍼 — 3D 캔버스(Three.js)는 자체 다크 씬 유지.
export default function Layout({ children }: { children: React.ReactNode }) {
  return <div className="tw-light" style={{ minHeight: "100vh" }}>{children}</div>;
}
