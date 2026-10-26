// 사용 매뉴얼 — 라이트 임상 테마 래퍼(보조 페이지 일괄 패턴).
export const metadata = { title: "사용 매뉴얼 · Medical Digital Twin" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <div className="tw-light" style={{ minHeight: "100vh" }}>{children}</div>;
}
