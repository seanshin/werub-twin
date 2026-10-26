"""정맥혈전색전 Wells — PE·DVT 사전확률·고정 가점·3단계/2단계·경계(Wells 2000/1997 · MDCalc)."""
from twin.risk.wells import wells_dvt, wells_pe


def test_wells_pe_high_likely():
    """임상DVT징후(3)+PE최우선(3)+HR>100(1.5)=7.5 → 고위험·likely."""
    r = wells_pe(clinical_dvt_signs=True, pe_top_diagnosis=True, tachycardia=True)
    assert r["score"] == 7.5
    assert r["threeTier"] == "high" and r["twoTier"] == "likely"


def test_wells_pe_tiers_and_boundaries():
    """3단계 저(0–1)/중(2–6)/고(≥7) · 2단계 ≤4 unlikely / >4 likely 경계."""
    assert wells_pe()["threeTier"] == "low"                 # 0점
    assert wells_pe(malignancy=True)["threeTier"] == "low"  # 1점
    assert wells_pe(prior_vte=True, malignancy=True)["threeTier"] == "moderate"  # 2.5
    # 2단계 경계: 정확히 4 → unlikely, 4.5 → likely
    assert wells_pe(clinical_dvt_signs=True, hemoptysis=True)["twoTier"] == "unlikely"   # 4.0
    assert wells_pe(pe_top_diagnosis=True, tachycardia=True)["twoTier"] == "likely"      # 4.5


def test_wells_pe_components_and_max():
    """가점 정합·최대 12.5."""
    full = wells_pe(clinical_dvt_signs=True, pe_top_diagnosis=True, tachycardia=True,
                    immobilization_surgery=True, prior_vte=True, hemoptysis=True, malignancy=True)
    assert full["score"] == 12.5 and full["maxScore"] == 12.5
    assert full["components"]["clinical_dvt_signs"] == 3.0
    assert full["components"]["tachycardia"] == 1.5 and full["components"]["hemoptysis"] == 1.0


def test_wells_dvt_tiers_and_alternative_dx():
    """DVT: 각 +1·대체진단 −2 · 3단계(저≤0/중1–2/고≥3) · 2단계(<2 unlikely/≥2 likely)."""
    # 암(1)+압통(1)+다리부종(1)=3 → 고위험·likely
    r = wells_dvt(active_cancer=True, tenderness=True, leg_swollen=True)
    assert r["score"] == 3 and r["threeTier"] == "high" and r["twoTier"] == "likely"
    # 대체진단 −2: 압통(1)+부종(1)+대체(−2)=0 → 저위험·unlikely
    r0 = wells_dvt(tenderness=True, leg_swollen=True, alternative_dx=True)
    assert r0["score"] == 0 and r0["threeTier"] == "low" and r0["twoTier"] == "unlikely"
    # 2단계 경계: 정확히 2 → likely
    assert wells_dvt(active_cancer=True, prior_dvt=True)["twoTier"] == "likely"


def test_wells_dvt_max_min():
    full = wells_dvt(active_cancer=True, paralysis_immobilization=True, bedridden_surgery=True,
                     tenderness=True, leg_swollen=True, calf_swelling=True, pitting_edema=True,
                     collateral_veins=True, prior_dvt=True)
    assert full["score"] == 9 and full["maxScore"] == 9
    assert wells_dvt(alternative_dx=True)["score"] == -2   # 최소
