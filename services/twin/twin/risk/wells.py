"""정맥혈전색전 임상확률 — Wells 점수(폐색전 PE · 심부정맥혈전 DVT). D-dimer/영상 결정 전 사전확률.

트윈 미커버 도메인(VTE 진단 확률) 확장. 계수·해석 권위 출처 전사(날조 금지):
- **Wells PE**: Wells PS, Ann Intern Med 2000 / Thromb Haemost 2000(원 유도). 고정 가점(피팅 계수 없음).
- **Wells DVT**: Wells PS, Lancet 1997 / NEJM 2003(원 유도·개정). 고정 가점(대체진단 −2 포함).
  3단계(저/중/고)·2단계(likely/unlikely·MDCalc) 해석. D-dimer 경로 = 표준 진단 알고리즘.

※ 참고용 임상 의사결정 지원 · 진단 아님. 사전확률 도구(확진은 영상/D-dimer). 개별 임상 판단 우선.
"""
from __future__ import annotations


def wells_pe(*, clinical_dvt_signs=False, pe_top_diagnosis=False, tachycardia=False,
             immobilization_surgery=False, prior_vte=False, hemoptysis=False,
             malignancy=False) -> dict:
    """Wells 폐색전(PE) 사전확률. 항목별 고정 가점(max 12.5):
    임상 DVT 징후 3 · PE 최우선 진단 3 · HR>100 1.5 · 부동/수술(≤4주) 1.5 · 과거 PE/DVT 1.5 ·
    객혈 1 · 활동성 암 1.

    3단계: 저(0–1) · 중(2–6) · 고(≥7). 2단계(MDCalc): ≤4 PE 낮음 · >4 PE 높음.
    """
    comp = {
        "clinical_dvt_signs": 3.0 if clinical_dvt_signs else 0.0,
        "pe_top_diagnosis": 3.0 if pe_top_diagnosis else 0.0,
        "tachycardia": 1.5 if tachycardia else 0.0,
        "immobilization_surgery": 1.5 if immobilization_surgery else 0.0,
        "prior_vte": 1.5 if prior_vte else 0.0,
        "hemoptysis": 1.0 if hemoptysis else 0.0,
        "malignancy": 1.0 if malignancy else 0.0,
    }
    score = sum(comp.values())
    if score <= 1:
        three_tier = "low"
    elif score <= 6:
        three_tier = "moderate"
    else:
        three_tier = "high"
    if score > 4:
        two_tier, rec = "likely", "PE 가능성 높음 — D-dimer 유용성 낮음, CT 폐혈관조영 등 영상 진행."
    else:
        two_tier, rec = "unlikely", "PE 가능성 낮음 — D-dimer 음성 시 영상 없이 배제 가능(PERC 병용 고려)."
    return {
        "score": round(score, 1), "components": comp, "maxScore": 12.5,
        "threeTier": three_tier, "twoTier": two_tier, "riskBand": three_tier,
        "recommendation": rec,
        "source": "Wells PE(Wells Ann Intern Med 2000 · 2단계 MDCalc)",
        "disclaimer": "참고용 사전확률 · 진단 아님 · 확진은 D-dimer/CT · 임상 항목(징후·최우선 진단·부동)은 임상 입력",
    }


def wells_dvt(*, active_cancer=False, paralysis_immobilization=False, bedridden_surgery=False,
              tenderness=False, leg_swollen=False, calf_swelling=False, pitting_edema=False,
              collateral_veins=False, prior_dvt=False, alternative_dx=False) -> dict:
    """Wells 심부정맥혈전(DVT) 사전확률. 각 +1(대체진단만 −2):
    활동성 암 · 하지 마비/부동(석고) · 최근(≤12주) 와상/대수술 · 심부정맥 압통 · 다리 전체 부종 ·
    종아리 둘레 >3cm 차 · 함요부종(증상측) · 표재 측부정맥(비정맥류) · 과거 DVT · 대체진단 이상 유력(−2).

    3단계: 저(≤0) · 중(1–2) · 고(≥3). 2단계(MDCalc): <2 DVT 낮음 · ≥2 DVT 높음.
    """
    comp = {
        "active_cancer": 1 if active_cancer else 0,
        "paralysis_immobilization": 1 if paralysis_immobilization else 0,
        "bedridden_surgery": 1 if bedridden_surgery else 0,
        "tenderness": 1 if tenderness else 0,
        "leg_swollen": 1 if leg_swollen else 0,
        "calf_swelling": 1 if calf_swelling else 0,
        "pitting_edema": 1 if pitting_edema else 0,
        "collateral_veins": 1 if collateral_veins else 0,
        "prior_dvt": 1 if prior_dvt else 0,
        "alternative_dx": -2 if alternative_dx else 0,
    }
    score = sum(comp.values())
    if score <= 0:
        three_tier = "low"
    elif score <= 2:
        three_tier = "moderate"
    else:
        three_tier = "high"
    if score >= 2:
        two_tier, rec = "likely", "DVT 가능성 높음 — 압박초음파(정맥 도플러) 진행."
    else:
        two_tier, rec = "unlikely", "DVT 가능성 낮음 — D-dimer 음성 시 영상 없이 배제 가능."
    return {
        "score": score, "components": comp, "maxScore": 9, "minScore": -2,
        "threeTier": three_tier, "twoTier": two_tier, "riskBand": three_tier,
        "recommendation": rec,
        "source": "Wells DVT(Wells Lancet 1997 · NEJM 2003 · 2단계 MDCalc)",
        "disclaimer": "참고용 사전확률 · 진단 아님 · 확진은 압박초음파 · 임상 항목(압통·부종·측부정맥·대체진단)은 임상 입력",
    }
