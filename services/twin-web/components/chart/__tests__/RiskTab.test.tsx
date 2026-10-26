import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import RiskTab from "@/components/chart/RiskTab";

const data = (over: Record<string, unknown> = {}) => ({
  base: {
    ascvd10yrPct: 12, ascvdCategory: "intermediate", preferredAscvdModel: "PCE",
    contributors: [], inputs: { smoker: false }, egfr: 55, ckdStage: "G3a",
    disclaimer: "참고용 · 진단 아님", ...over,
  },
});

describe("RiskTab — #7 흡연 / #8 KDIGO 노출", () => {
  it("smokerAssumed → 비흡연 가정 경고", () => {
    render(<RiskTab data={data({ smokerAssumed: true, inputs: { smoker: false } })} />);
    expect(screen.getByText(/비흡연 가정/)).toBeInTheDocument();
  });

  it("실측 흡연자 → 흡연자 표기(경고 아님)", () => {
    render(<RiskTab data={data({ smokerAssumed: false, inputs: { smoker: true } })} />);
    expect(screen.getByText(/흡연자/)).toBeInTheDocument();
    expect(screen.queryByText(/비흡연 가정/)).toBeNull();
  });

  it("실측 비흡연 → 흡연 안내 없음", () => {
    render(<RiskTab data={data({ smokerAssumed: false, inputs: { smoker: false } })} />);
    expect(screen.queryByText(/비흡연 가정/)).toBeNull();
    expect(screen.queryByText(/흡연자/)).toBeNull();
  });

  it("KDIGO CKD 위험범주 배지", () => {
    render(<RiskTab data={data({
      kdigoCkdRisk: "moderate", albuminuriaStage: "A2", acr: 80,
      smokerAssumed: false, inputs: { smoker: false },
    })} />);
    expect(screen.getByText(/KDIGO A2 · 중등도/)).toBeInTheDocument();
  });

  it("ACR 부재 → KDIGO 배지 없음", () => {
    render(<RiskTab data={data({ smokerAssumed: false, inputs: { smoker: false } })} />);
    expect(screen.queryByText(/KDIGO/)).toBeNull();
  });

  it("SCORE2-AP 산출 시 비교모델에 노출(범아시아 교차검증)", () => {
    render(<RiskTab data={data({ score2apCvd10yrPct: 6.0, smokerAssumed: false, inputs: { smoker: false } })} />);
    expect(screen.getByText(/SCORE2-AP\(범아시아\)/)).toBeInTheDocument();
  });

  it("SCORE2-AP null(당뇨/범위밖) → 비교모델 미노출", () => {
    render(<RiskTab data={data({ score2apCvd10yrPct: null, smokerAssumed: false, inputs: { smoker: false } })} />);
    expect(screen.queryByText(/SCORE2-AP/)).toBeNull();
  });
});

describe("RiskTab — 신체지도 존 앵커 내비(Phase 1)", () => {
  it("6개 존 앵커 렌더(비선형 점프·신체지도 title 포함 중복 허용)", () => {
    render(<RiskTab data={data()} />);
    for (const z of ["심혈관·대사", "심방세동", "폐·호흡", "간", "혈관·VTE", "입원·전신"]) {
      expect(screen.getAllByText(z).length).toBeGreaterThanOrEqual(1);
    }
  });

  it("심혈관·대사 존 섹션이 위험도 평가 카드를 포함", () => {
    const { container } = render(<RiskTab data={data()} />);
    const zone = container.querySelector("#zone-cvd");
    expect(zone).not.toBeNull();
    expect(zone?.textContent).toContain("위험도 평가");
  });
});

describe("RiskTab — 신체지도 위험 오버레이(Phase 2)", () => {
  it("신체지도 SVG + 존 클릭 영역(role=button) 렌더", () => {
    render(<RiskTab data={data()} />);
    expect(screen.getByLabelText("신체 지도 위험 내비게이션")).toBeInTheDocument();
    // 6존 클릭 영역(button role·aria-label 존명 포함)
    expect(screen.getByRole("button", { name: /심혈관·대사/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /혈관·VTE/ })).toBeInTheDocument();
  });
});
