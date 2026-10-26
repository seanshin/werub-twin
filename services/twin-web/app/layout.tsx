import "./globals.css";

export const metadata = {
  title: "Medical Digital Twin",
  description: "병원 운영 디지털 트윈 대시보드",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
