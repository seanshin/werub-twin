// 보조 페이지 라이트 임상 테마 래퍼(일괄 전환) — 페이지 로직 무변경.
export default function Layout({ children }: { children: React.ReactNode }) {
  return <div className="tw-light" style={{ minHeight: "100vh" }}>{children}</div>;
}
