import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import PulseForecastPanel from "@/components/ops/PulseForecastPanel";

const resp = (status: number, body: any) =>
  Promise.resolve({ status, json: () => Promise.resolve(body) }) as any;

function mockFetch(handler: (url: string, init?: any) => Promise<any>) {
  global.fetch = vi.fn(handler) as any;
}

describe("PulseForecastPanel", () => {
  it("503 → Pulse 비활성 안내", async () => {
    mockFetch(() => resp(503, { error: { code: "PULSE_DISABLED" } }));
    render(<PulseForecastPanel />);
    fireEvent.click(screen.getByText("예측 실행"));
    expect(await screen.findByText(/비활성/)).toBeInTheDocument();
  });

  it("403 → 관리자 전용 안내", async () => {
    mockFetch(() => resp(403, {}));
    render(<PulseForecastPanel />);
    fireEvent.click(screen.getByText("예측 실행"));
    expect(await screen.findByText(/관리자 전용/)).toBeInTheDocument();
  });

  it("202 → 폴링 → NEWS2 예측 궤적 렌더(악화)", async () => {
    const result = {
      scenario: "hemorrhage", disclaimer: "전형환자 What-if · 조언적",
      news2Trajectory: [
        { t_s: 0, news2: 0, band: "low" },
        { t_s: 300, news2: 2, band: "low" },
        { t_s: 600, news2: 5, band: "medium" },
      ],
    };
    mockFetch((_url, init) =>
      init?.method === "POST"
        ? resp(202, { data: { jobId: "j1" } })
        : resp(200, { data: { status: "done", result } }));
    render(<PulseForecastPanel />);
    fireEvent.click(screen.getByText("예측 실행"));
    expect(await screen.findByText("5")).toBeInTheDocument();              // 최종 NEWS2
    expect(screen.getByText(/예측 밴드: medium/)).toBeInTheDocument();
    expect(screen.getByLabelText("NEWS2 예측 궤적")).toBeInTheDocument();   // SVG 차트
  });
});
