import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import StatusChip from "@/components/ui/StatusChip";
import RiskGauge from "@/components/ui/RiskGauge";
import ProvenanceBadge from "@/components/ui/ProvenanceBadge";
import EmptyState from "@/components/ui/EmptyState";
import ReferenceTable, { type RefBand } from "@/components/ui/ReferenceTable";

describe("StatusChip", () => {
  it("renders label/value, level data-attr, and 高 tag", () => {
    const { container } = render(<StatusChip label="NEWS2" value="11" level="high" showLevelTag />);
    expect(screen.getByText("NEWS2")).toBeInTheDocument();
    expect(screen.getByText("11")).toBeInTheDocument();
    expect(screen.getByText("高")).toBeInTheDocument();
    expect(container.querySelector('[data-level="high"]')).toBeTruthy();
  });
  it("acts as a button when onClick provided", () => {
    const fn = vi.fn();
    render(<StatusChip label="알림" value="2" level="high" onClick={fn} />);
    fireEvent.click(screen.getByRole("button"));
    expect(fn).toHaveBeenCalledTimes(1);
  });
  it("renders as status (non-button) without onClick", () => {
    render(<StatusChip label="투약" value="8제" level="none" />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });
});

describe("RiskGauge", () => {
  it("renders a meter with aria value and category", () => {
    render(<RiskGauge value={18.4} level="high" category="고위험" />);
    const meter = screen.getByRole("meter");
    expect(meter).toHaveAttribute("aria-valuenow", "18.4");
    expect(screen.getByText("18.4")).toBeInTheDocument();
    expect(screen.getByText("고위험")).toBeInTheDocument();
  });
});

describe("ProvenanceBadge", () => {
  it("renders WeRU.B label for ai tier (rename applied)", () => {
    render(<ProvenanceBadge tier="ai" />);
    expect(screen.getByText("WeRU.B 생성")).toBeInTheDocument();
  });
  it("supports label override", () => {
    render(<ProvenanceBadge tier="ai" label="WeRU.B 판독 · MedGemma" />);
    expect(screen.getByText("WeRU.B 판독 · MedGemma")).toBeInTheDocument();
  });
});

describe("EmptyState", () => {
  it("renders consent gate preset", () => {
    render(<EmptyState kind="gate" />);
    expect(screen.getByText("동의 필요")).toBeInTheDocument();
    expect(screen.getByText(/동의 후 표시/)).toBeInTheDocument();
  });
  it("uses alert role for errors", () => {
    render(<EmptyState kind="error" />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("ReferenceTable", () => {
  const bands: RefBand[] = [
    { key: "G2", range: "60–89", desc: "경도 저하", level: "low", mgmt: "연 1회 추적" },
    { key: "G3a", range: "45–59", desc: "경도–중등도", level: "med", mgmt: "신장내과 의뢰 고려" },
    { key: "G4", range: "15–29", desc: "중증", level: "high", mgmt: "신대체요법 준비" },
  ];
  it("shows current-band mgmt callout when currentKey set", () => {
    render(<ReferenceTable caption="KDIGO 단계" bands={bands} currentKey="G3a" currentLabel="현 단계" source="CKD-EPI" />);
    expect(screen.getByText("KDIGO 단계")).toBeInTheDocument();
    expect(screen.getByText("신장내과 의뢰 고려")).toBeInTheDocument();   // current mgmt
    expect(screen.queryByText("신대체요법 준비")).toBeNull();             // non-current mgmt hidden
  });
  it("renders without callout when currentKey absent (pure reference)", () => {
    render(<ReferenceTable caption="DUR 유형" bands={bands} source="식약처" />);
    expect(screen.queryByText("신장내과 의뢰 고려")).toBeNull();
    expect(screen.getByText("경도 저하")).toBeInTheDocument();           // 기준표 자체는 표시
  });
});
