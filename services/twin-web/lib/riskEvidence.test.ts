import { describe, expect, it } from "vitest";
import { EVIDENCE } from "./riskEvidence";

// 화면에 표시되는 모든 위험 수치 → 근거 카탈로그 키. 이 목록이 EVIDENCE에 전부 있어야
// "표시되는데 근거 없는 수치"가 0. 신규 카드/모델 추가 시 여기에 키를 더해 회귀 방지.
const DISPLAYED_KEYS = [
  // 위험 카드 7종
  "cha2ds2vasc", "hasbled", "padua", "caprini", "wellspe", "wellsdvt", "aki", "awol",
  "fib4", "apri", "meldna", "meld3", "childpugh", "curb65",
  // RiskTab 상단 CVD 다모델 + 신장 + 종합지수
  "kcvd", "prevent", "score2ap", "pce", "ukpds", "egfr", "kdigo", "riskindex",
  // VitalsTab
  "news2",
];

describe("riskEvidence 카탈로그 완결성", () => {
  it("표시되는 모든 수치가 근거 항목을 가진다(추적성 사각 0)", () => {
    const missing = DISPLAYED_KEYS.filter((k) => !EVIDENCE[k]);
    expect(missing).toEqual([]);
  });

  it("모든 항목이 필수 근거 필드(제목·계산식·해석·출처)를 채운다", () => {
    for (const [key, e] of Object.entries(EVIDENCE)) {
      expect(e.title, `${key}.title`).toBeTruthy();
      expect(e.formula, `${key}.formula`).toBeTruthy();
      expect(e.interp, `${key}.interp`).toBeTruthy();
      expect(e.source, `${key}.source`).toBeTruthy();
    }
  });
});
