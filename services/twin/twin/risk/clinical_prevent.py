"""AHA PREVENT (2023) — 현대 CV 위험엔진 (10·30년 ASCVD·총CVD·심부전).

성별·인종무관·CKM(심장-신장-대사) 통합(eGFR=CKD-EPI 2021, 트윈과 동일). PCE ~2배
과대예측 교정. 검토: prevent-implementation-review.analysis.md.

★ 계수·함수형태 = bcjaeger/PooledCohort 오픈소스(data-raw/coefs_prevent.xlsx·R/prevent.R)에서
   프로그램적 추출(openpyxl, 손전사 아님). **참조 vignette 교차검증 통과**(50F→10yr ASCVD 9.2%·
   30yr ASCVD 35.4% 등 정확 재현)로 정확성 보증. 원 모델: Khan SS et al., Circulation 2024.
   add-on 모델: HbA1c(v1.13.2)·**UACR·full(v1.20.82·#8 계수 게이트 해제)** — Khan 2023
   supplement S12 worked example 10건 정확 재현(test_prevent_uacr.py 고정).
   단위: chol mg/dL(내부 mmol/L 환산 ×0.02586), SBP mmHg, eGFR mL/min/1.73㎡, ACR mg/g.
   유효 30~79세(30년식 30~59세).
"""
from __future__ import annotations

import math

from ._util import MGDL_TO_MMOL as _MGDL_TO_MMOL
from ._util import clamp_pct
from .sex_util import normalize_sex

# 검증된 계수 — {결과: {호라이즌: {성별: {피처: β, const}}}}. 10·30년 × ascvd/cvd/hf.
_PREVENT_COEF: dict = {
    "ascvd": {
        10: {"F": {"age": 0.719883, "age2": 0, "nonhdl": 0.1176967, "hdl": -0.151185, "sbp_lo": -0.0835358, "sbp_hi": 0.3592852, "dm": 0.8348585, "smk": 0.4831078, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.4864619, "egfr_hi": 0.0397779, "bpmed": 0.2265309, "statin": -0.0592374, "tx_sbp_hi": -0.0395762, "tx_nonhdl": 0.0844423, "age_nonhdl": -0.0567839, "age_hdl": 0.0325692, "age_sbp_hi": -0.1035985, "age_dm": -0.2417542, "age_smk": -0.0791142, "age_bmi_hi": 0, "age_egfr_lo": -0.1671492, "const": -3.819975},
             "M": {"age": 0.7099847, "age2": 0, "nonhdl": 0.1658663, "hdl": -0.1144285, "sbp_lo": -0.2837212, "sbp_hi": 0.3239977, "dm": 0.7189597, "smk": 0.3956973, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.3690075, "egfr_hi": 0.0203619, "bpmed": 0.2036522, "statin": -0.0865581, "tx_sbp_hi": -0.0322916, "tx_nonhdl": 0.114563, "age_nonhdl": -0.0300005, "age_hdl": 0.0232747, "age_sbp_hi": -0.0927024, "age_dm": -0.2018525, "age_smk": -0.0970527, "age_bmi_hi": 0, "age_egfr_lo": -0.1217081, "const": -3.500655}},
        30: {"F": {"age": 0.4669202, "age2": -0.0893118, "nonhdl": 0.1256901, "hdl": -0.1542255, "sbp_lo": -0.0018093, "sbp_hi": 0.322949, "dm": 0.6296707, "smk": 0.268292, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.100106, "egfr_hi": 0.0499663, "bpmed": 0.1875292, "statin": 0.0152476, "tx_sbp_hi": -0.0276123, "tx_nonhdl": 0.0736147, "age_nonhdl": -0.0521962, "age_hdl": 0.0316918, "age_sbp_hi": -0.1046101, "age_dm": -0.2727793, "age_smk": -0.1530907, "age_bmi_hi": 0, "age_egfr_lo": -0.1299149, "const": -1.974074},
             "M": {"age": 0.3994099, "age2": -0.0937484, "nonhdl": 0.1744643, "hdl": -0.120203, "sbp_lo": -0.0665117, "sbp_hi": 0.2753037, "dm": 0.4790257, "smk": 0.1782635, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": -0.0218789, "egfr_hi": 0.0602553, "bpmed": 0.1421182, "statin": 0.0135996, "tx_sbp_hi": -0.0218265, "tx_nonhdl": 0.1013148, "age_nonhdl": -0.0312619, "age_hdl": 0.020673, "age_sbp_hi": -0.0920935, "age_dm": -0.2159947, "age_smk": -0.1548811, "age_bmi_hi": 0, "age_egfr_lo": -0.0712547, "const": -1.736444}},
    },
    "cvd": {
        10: {"F": {"age": 0.7939329, "age2": 0, "nonhdl": 0.0305239, "hdl": -0.1606857, "sbp_lo": -0.2394003, "sbp_hi": 0.3600781, "dm": 0.8667604, "smk": 0.5360739, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.6045917, "egfr_hi": 0.0433769, "bpmed": 0.3151672, "statin": -0.1477655, "tx_sbp_hi": -0.0663612, "tx_nonhdl": 0.1197879, "age_nonhdl": -0.0819715, "age_hdl": 0.0306769, "age_sbp_hi": -0.0946348, "age_dm": -0.27057, "age_smk": -0.078715, "age_bmi_hi": 0, "age_egfr_lo": -0.1637806, "const": -3.307728},
             "M": {"age": 0.7688528, "age2": 0, "nonhdl": 0.0736174, "hdl": -0.0954431, "sbp_lo": -0.4347345, "sbp_hi": 0.3362658, "dm": 0.7692857, "smk": 0.4386871, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.5378979, "egfr_hi": 0.0164827, "bpmed": 0.288879, "statin": -0.1337349, "tx_sbp_hi": -0.0475924, "tx_nonhdl": 0.150273, "age_nonhdl": -0.0517874, "age_hdl": 0.0191169, "age_sbp_hi": -0.1049477, "age_dm": -0.2251948, "age_smk": -0.0895067, "age_bmi_hi": 0, "age_egfr_lo": -0.1543702, "const": -3.031168}},
        30: {"F": {"age": 0.5503079, "age2": -0.0928369, "nonhdl": 0.0409794, "hdl": -0.1663306, "sbp_lo": -0.1628654, "sbp_hi": 0.3299505, "dm": 0.6793894, "smk": 0.3196112, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.1857101, "egfr_hi": 0.0553528, "bpmed": 0.2894, "statin": -0.075688, "tx_sbp_hi": -0.056367, "tx_nonhdl": 0.1071019, "age_nonhdl": -0.0751438, "age_hdl": 0.0301786, "age_sbp_hi": -0.0998776, "age_dm": -0.3206166, "age_smk": -0.1607862, "age_bmi_hi": 0, "age_egfr_lo": -0.1450788, "const": -1.318827},
             "M": {"age": 0.4627309, "age2": -0.0984281, "nonhdl": 0.0836088, "hdl": -0.1029824, "sbp_lo": -0.2140352, "sbp_hi": 0.2904325, "dm": 0.5331276, "smk": 0.2141914, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.1155556, "egfr_hi": 0.0603775, "bpmed": 0.232714, "statin": -0.0272112, "tx_sbp_hi": -0.0384488, "tx_nonhdl": 0.134192, "age_nonhdl": -0.0511759, "age_hdl": 0.0165865, "age_sbp_hi": -0.1101437, "age_dm": -0.2585943, "age_smk": -0.1566406, "age_bmi_hi": 0, "age_egfr_lo": -0.1166776, "const": -1.148204}},
    },
    "hf": {
        10: {"F": {"age": 0.8998235, "age2": 0, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.4559771, "sbp_hi": 0.3576505, "dm": 1.038346, "smk": 0.583916, "bmi_lo": -0.0072294, "bmi_hi": 0.2997706, "egfr_lo": 0.7451638, "egfr_hi": 0.0557087, "bpmed": 0.3534442, "statin": 0, "tx_sbp_hi": -0.0981511, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.0946663, "age_dm": -0.3581041, "age_smk": -0.1159453, "age_bmi_hi": -0.003878, "age_egfr_lo": -0.1884289, "const": -4.310409},
             "M": {"age": 0.8972642, "age2": 0, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.6811466, "sbp_hi": 0.3634461, "dm": 0.923776, "smk": 0.5023736, "bmi_lo": -0.0485841, "bmi_hi": 0.3726929, "egfr_lo": 0.6926917, "egfr_hi": 0.0251827, "bpmed": 0.2980922, "statin": 0, "tx_sbp_hi": -0.0497731, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.1289201, "age_dm": -0.3040924, "age_smk": -0.1401688, "age_bmi_hi": 0.0068126, "age_egfr_lo": -0.1797778, "const": -3.946391}},
        30: {"F": {"age": 0.6254374, "age2": -0.0983038, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.3919241, "sbp_hi": 0.3142295, "dm": 0.8330787, "smk": 0.3438651, "bmi_lo": 0.0594874, "bmi_hi": 0.2525536, "egfr_lo": 0.2981642, "egfr_hi": 0.0667159, "bpmed": 0.333921, "statin": 0, "tx_sbp_hi": -0.0893177, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.0974299, "age_dm": -0.404855, "age_smk": -0.1982991, "age_bmi_hi": -0.0035619, "age_egfr_lo": -0.1564215, "const": -2.205379},
             "M": {"age": 0.5681541, "age2": -0.1048388, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.4761564, "sbp_hi": 0.30324, "dm": 0.6840338, "smk": 0.2656273, "bmi_lo": 0.0833107, "bmi_hi": 0.26999, "egfr_lo": 0.2541805, "egfr_hi": 0.0638923, "bpmed": 0.2583631, "statin": 0, "tx_sbp_hi": -0.0391938, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.1269124, "age_dm": -0.3273572, "age_smk": -0.2043019, "age_bmi_hi": -0.0182831, "age_egfr_lo": -0.1342618, "const": -1.95751}},
    },
}

# Enhanced add-on: HbA1c 모델(당뇨 위험 정밀화). 트윈 HbA1c 보유 시 base 대신 사용.
# 검증: 50F/M·당뇨·hba1c 7.5 → ASCVD 8.35%/9.37%(PooledCohort 테스트 케이스 재현).
_PREVENT_HBA1C: dict = {
    "ascvd": {
        10: {"F": {"age": 0.7111831, "age2": 0, "nonhdl": 0.106797, "hdl": -0.1425745, "sbp_lo": -0.0736824, "sbp_hi": 0.3480844, "dm": 0.5112951, "smk": 0.4880292, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.4754997, "egfr_hi": 0.0438132, "bpmed": 0.2259093, "statin": -0.0648872, "tx_sbp_hi": -0.0437645, "tx_nonhdl": 0.0697082, "age_nonhdl": -0.0506382, "age_hdl": 0.0327475, "age_sbp_hi": -0.0996442, "age_dm": -0.1924338, "age_smk": -0.0803539, "age_bmi_hi": 0, "age_egfr_lo": -0.1682586, "hba1c_dm": 0.1339055, "hba1c_nodm": 0.1596461, "miss_hba1c": 0.0015678, "const": -3.838746},
             "M": {"age": 0.7064146, "age2": 0, "nonhdl": 0.1532267, "hdl": -0.1082166, "sbp_lo": -0.2675288, "sbp_hi": 0.3173809, "dm": 0.432604, "smk": 0.3958842, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.3665014, "egfr_hi": 0.0250243, "bpmed": 0.2061158, "statin": -0.0899988, "tx_sbp_hi": -0.0334959, "tx_nonhdl": 0.1034168, "age_nonhdl": -0.0255406, "age_hdl": 0.0247538, "age_sbp_hi": -0.0917441, "age_dm": -0.1499195, "age_smk": -0.098089, "age_bmi_hi": 0, "age_egfr_lo": -0.1305231, "hba1c_dm": 0.1157161, "hba1c_nodm": 0.1288303, "miss_hba1c": -0.0010001, "const": -3.51835}},
        30: {"F": {"age": 0.4555574, "age2": -0.0903501, "nonhdl": 0.1148321, "hdl": -0.1458754, "sbp_lo": 0.0089323, "sbp_hi": 0.3139029, "dm": 0.386281, "smk": 0.2714309, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.0930987, "egfr_hi": 0.0532216, "bpmed": 0.1862181, "statin": 0.0106964, "tx_sbp_hi": -0.0329713, "tx_nonhdl": 0.0583609, "age_nonhdl": -0.0463273, "age_hdl": 0.0324717, "age_sbp_hi": -0.1004777, "age_dm": -0.2266944, "age_smk": -0.1541859, "age_bmi_hi": 0, "age_egfr_lo": -0.1286005, "hba1c_dm": 0.0875827, "hba1c_nodm": 0.1126417, "miss_hba1c": 0.0124356, "const": -2.011533},
             "M": {"age": 0.3883267, "age2": -0.0958114, "nonhdl": 0.1613374, "hdl": -0.1144418, "sbp_lo": -0.0474338, "sbp_hi": 0.2691281, "dm": 0.2859773, "smk": 0.1759553, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": -0.0242898, "egfr_hi": 0.0644523, "bpmed": 0.142874, "statin": 0.0115062, "tx_sbp_hi": -0.02333, "tx_nonhdl": 0.0899664, "age_nonhdl": -0.0275478, "age_hdl": 0.022573, "age_sbp_hi": -0.090802, "age_dm": -0.1771894, "age_smk": -0.1548847, "age_bmi_hi": 0, "age_egfr_lo": -0.0732754, "hba1c_dm": 0.0591089, "hba1c_nodm": 0.0821158, "miss_hba1c": 0.0179755, "const": -1.777708}},
    },
    "cvd": {
        10: {"F": {"age": 0.7858178, "age2": 0, "nonhdl": 0.0194438, "hdl": -0.1521964, "sbp_lo": -0.2296681, "sbp_hi": 0.3465777, "dm": 0.5366241, "smk": 0.5411682, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.5931898, "egfr_hi": 0.0472458, "bpmed": 0.3158567, "statin": -0.1535174, "tx_sbp_hi": -0.0687752, "tx_nonhdl": 0.1054746, "age_nonhdl": -0.0761119, "age_hdl": 0.0307469, "age_sbp_hi": -0.0905966, "age_dm": -0.2241857, "age_smk": -0.080186, "age_bmi_hi": 0, "age_egfr_lo": -0.1667286, "hba1c_dm": 0.1338348, "hba1c_nodm": 0.1622409, "miss_hba1c": -0.0142496, "const": -3.306162},
             "M": {"age": 0.7699177, "age2": 0, "nonhdl": 0.0605093, "hdl": -0.0888525, "sbp_lo": -0.417713, "sbp_hi": 0.3288657, "dm": 0.4759471, "smk": 0.4385663, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.5334616, "egfr_hi": 0.0206431, "bpmed": 0.2917524, "statin": -0.1383313, "tx_sbp_hi": -0.0482622, "tx_nonhdl": 0.1393796, "age_nonhdl": -0.0463501, "age_hdl": 0.0205926, "age_sbp_hi": -0.1037717, "age_dm": -0.1737697, "age_smk": -0.0915839, "age_bmi_hi": 0, "age_egfr_lo": -0.1637039, "hba1c_dm": 0.13159, "hba1c_nodm": 0.1295185, "miss_hba1c": -0.0128373, "const": -3.040901}},
        30: {"F": {"age": 0.5343493, "age2": -0.0952314, "nonhdl": 0.0298124, "hdl": -0.1578451, "sbp_lo": -0.1504488, "sbp_hi": 0.3173368, "dm": 0.4314738, "smk": 0.3209399, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.1771435, "egfr_hi": 0.0582828, "bpmed": 0.2888947, "statin": -0.0795886, "tx_sbp_hi": -0.0600438, "tx_nonhdl": 0.0920598, "age_nonhdl": -0.0696108, "age_hdl": 0.0308807, "age_sbp_hi": -0.0954051, "age_dm": -0.2763408, "age_smk": -0.1623944, "age_bmi_hi": 0, "age_egfr_lo": -0.1430514, "hba1c_dm": 0.0940543, "hba1c_nodm": 0.1116486, "miss_hba1c": -0.0024798, "const": -1.341059},
             "M": {"age": 0.4519873, "age2": -0.101624, "nonhdl": 0.0700456, "hdl": -0.0968005, "sbp_lo": -0.1923527, "sbp_hi": 0.2827043, "dm": 0.3417152, "smk": 0.2105272, "bmi_lo": 0, "bmi_hi": 0, "egfr_lo": 0.1113291, "egfr_hi": 0.0640135, "bpmed": 0.2334248, "statin": -0.0299421, "tx_sbp_hi": -0.0393204, "tx_nonhdl": 0.1228854, "age_nonhdl": -0.0463737, "age_hdl": 0.0184599, "age_sbp_hi": -0.1085744, "age_dm": -0.2208049, "age_smk": -0.1577978, "age_bmi_hi": 0, "age_egfr_lo": -0.1179375, "hba1c_dm": 0.0768169, "hba1c_nodm": 0.0777295, "miss_hba1c": 0.0092204, "const": -1.180767}},
    },
    "hf": {
        10: {"F": {"age": 0.8997391, "age2": 0, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.4422749, "sbp_hi": 0.3378691, "dm": 0.681284, "smk": 0.5886005, "bmi_lo": -0.0148657, "bmi_hi": 0.2958374, "egfr_lo": 0.73447, "egfr_hi": 0.05926, "bpmed": 0.3543475, "statin": 0, "tx_sbp_hi": -0.1002139, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.0878765, "age_dm": -0.303684, "age_smk": -0.1178943, "age_bmi_hi": -0.008345, "age_egfr_lo": -0.1912183, "hba1c_dm": 0.1856442, "hba1c_nodm": 0.1833083, "miss_hba1c": -0.0143112, "const": -4.288225},
             "M": {"age": 0.911787, "age2": 0, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.6568071, "sbp_hi": 0.3524645, "dm": 0.5849752, "smk": 0.5014014, "bmi_lo": -0.0512352, "bmi_hi": 0.365294, "egfr_lo": 0.6892219, "egfr_hi": 0.0292377, "bpmed": 0.3038296, "statin": 0, "tx_sbp_hi": -0.0515032, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.1262343, "age_dm": -0.2449514, "age_smk": -0.1392217, "age_bmi_hi": 0.0009592, "age_egfr_lo": -0.1917105, "hba1c_dm": 0.1652857, "hba1c_nodm": 0.1505859, "miss_hba1c": -0.0113444, "const": -3.961954}},
        30: {"F": {"age": 0.6210856, "age2": -0.1000972, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.3773697, "sbp_hi": 0.295316, "dm": 0.5681692, "smk": 0.3449139, "bmi_lo": 0.0540094, "bmi_hi": 0.249767, "egfr_lo": 0.2875781, "egfr_hi": 0.0692013, "bpmed": 0.3334936, "statin": 0, "tx_sbp_hi": -0.0922339, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.0907885, "age_dm": -0.3554646, "age_smk": -0.2008846, "age_bmi_hi": -0.0079611, "age_egfr_lo": -0.156803, "hba1c_dm": 0.1448336, "hba1c_nodm": 0.1277838, "miss_hba1c": -0.0022589, "const": -2.193553},
             "M": {"age": 0.5703729, "age2": -0.1084544, "nonhdl": 0, "hdl": 0, "sbp_lo": -0.4471767, "sbp_hi": 0.2910152, "dm": 0.4507242, "smk": 0.259585, "bmi_lo": 0.0850676, "bmi_hi": 0.2637222, "egfr_lo": 0.2454706, "egfr_hi": 0.0675649, "bpmed": 0.2611991, "statin": 0, "tx_sbp_hi": -0.0408908, "tx_nonhdl": 0, "age_nonhdl": 0, "age_hdl": 0, "age_sbp_hi": -0.1241051, "age_dm": -0.2849461, "age_smk": -0.2032308, "age_bmi_hi": -0.0239714, "age_egfr_lo": -0.138301, "hba1c_dm": 0.1101184, "hba1c_nodm": 0.0949198, "miss_hba1c": 0.0084192, "const": -1.974999}},
    },
}

# Base+UACR 모델(#8 게이트 해제): ln(ACR mg/g) 항 추가 — 신장 손상 위험 정밀화.
# 계수 = 동일 출처(coefs_prevent.xlsx acr_10/acr_30 시트) 프로그램 추출. 미사용 변수(sdi·hba1c)=0 확인 후 제외.
# 검증: Khan 2023 supplement S12 재현(50F/M·acr40 → 10yr ASCVD 9.94/10.97% 등 — 테스트 고정).
_PREVENT_ACR: dict = {
    "ascvd": {
        10: {"F": {"age": 0.7201999, "age2": 0.0, "nonhdl": 0.1135771, "hdl": -0.1493506, "sbp_lo": -0.0726677, "sbp_hi": 0.3436259, "dm": 0.7773094, "smk": 0.4746662, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.3824646, "egfr_hi": 0.0394178, "bpmed": 0.2125182, "statin": -0.0603046, "tx_sbp_hi": -0.0466053, "tx_nonhdl": 0.0733118, "age_nonhdl": -0.0534262, "age_hdl": 0.0325689, "age_sbp_hi": -0.0999887, "age_dm": -0.2411762, "age_smk": -0.0826941, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1444737, "ln_acr": 0.1501217, "miss_acr": 0.0050257, "const": -4.174614},
             "M": {"age": 0.7141718, "age2": 0.0, "nonhdl": 0.1602194, "hdl": -0.1139086, "sbp_lo": -0.2719456, "sbp_hi": 0.3058719, "dm": 0.6600631, "smk": 0.3884022, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.2466316, "egfr_hi": 0.0151852, "bpmed": 0.186167, "statin": -0.0894395, "tx_sbp_hi": -0.0411884, "tx_nonhdl": 0.1058212, "age_nonhdl": -0.028089, "age_hdl": 0.0240427, "age_sbp_hi": -0.0912325, "age_dm": -0.2004894, "age_smk": -0.096936, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1022867, "ln_acr": 0.1510073, "miss_acr": 0.0556, "const": -3.85146}},
        30: {"F": {"age": 0.4629669, "age2": -0.0902777, "nonhdl": 0.1215214, "hdl": -0.1522069, "sbp_lo": 0.0092679, "sbp_hi": 0.3113609, "dm": 0.581256, "smk": 0.263167, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.0391726, "egfr_hi": 0.0492959, "bpmed": 0.1786178, "statin": 0.0131058, "tx_sbp_hi": -0.0325135, "tx_nonhdl": 0.0617093, "age_nonhdl": -0.0489189, "age_hdl": 0.0321079, "age_sbp_hi": -0.1003185, "age_dm": -0.2684574, "age_smk": -0.1547301, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1130703, "ln_acr": 0.0903471, "miss_acr": -0.0145818, "const": -2.178888},
             "M": {"age": 0.3995607, "age2": -0.094557, "nonhdl": 0.1686692, "hdl": -0.1202145, "sbp_lo": -0.0555561, "sbp_hi": 0.2633566, "dm": 0.4362036, "smk": 0.1716233, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": -0.0775282, "egfr_hi": 0.0561236, "bpmed": 0.1319331, "statin": 0.0102428, "tx_sbp_hi": -0.0269294, "tx_nonhdl": 0.0920557, "age_nonhdl": -0.0297021, "age_hdl": 0.0217935, "age_sbp_hi": -0.0893347, "age_dm": -0.2081467, "age_smk": -0.1542716, "age_bmi_hi": 0.0, "age_egfr_lo": -0.0597254, "ln_acr": 0.0684872, "miss_acr": 0.0193962, "const": -1.873449}},
    },
    "cvd": {
        10: {"F": {"age": 0.7969249, "age2": 0.0, "nonhdl": 0.0256635, "hdl": -0.1588107, "sbp_lo": -0.2255701, "sbp_hi": 0.3396649, "dm": 0.8047515, "smk": 0.5285338, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.4803511, "egfr_hi": 0.0434472, "bpmed": 0.2985207, "statin": -0.1497787, "tx_sbp_hi": -0.0742889, "tx_nonhdl": 0.106756, "age_nonhdl": -0.0778126, "age_hdl": 0.0306768, "age_sbp_hi": -0.0907168, "age_dm": -0.2705122, "age_smk": -0.0830564, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1389249, "ln_acr": 0.1793037, "miss_acr": 0.0132073, "const": -3.738341},
             "M": {"age": 0.7768655, "age2": 0.0, "nonhdl": 0.0659949, "hdl": -0.0951111, "sbp_lo": -0.420667, "sbp_hi": 0.3120151, "dm": 0.698521, "smk": 0.4314669, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.3841364, "egfr_hi": 0.009384, "bpmed": 0.2676494, "statin": -0.1390966, "tx_sbp_hi": -0.0579315, "tx_nonhdl": 0.1383719, "age_nonhdl": -0.0488332, "age_hdl": 0.0200406, "age_sbp_hi": -0.102454, "age_dm": -0.2236355, "age_smk": -0.089485, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1321848, "ln_acr": 0.1887974, "miss_acr": 0.0916979, "const": -3.510705}},
        30: {"F": {"age": 0.5491768, "age2": -0.0937311, "nonhdl": 0.0359847, "hdl": -0.1642965, "sbp_lo": -0.1483404, "sbp_hi": 0.313353, "dm": 0.6253766, "smk": 0.3147172, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.1094663, "egfr_hi": 0.0550705, "bpmed": 0.2782433, "statin": -0.0786239, "tx_sbp_hi": -0.0628947, "tx_nonhdl": 0.093204, "age_nonhdl": -0.0710685, "age_hdl": 0.0306363, "age_sbp_hi": -0.0951455, "age_dm": -0.3168231, "age_smk": -0.1636391, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1265483, "ln_acr": 0.1142251, "miss_acr": -0.0055863, "const": -1.583738},
             "M": {"age": 0.464491, "age2": -0.0998895, "nonhdl": 0.0757606, "hdl": -0.1031778, "sbp_lo": -0.1990714, "sbp_hi": 0.2715816, "dm": 0.4754637, "smk": 0.2069672, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.0331103, "egfr_hi": 0.0540474, "bpmed": 0.2189911, "statin": -0.0331044, "tx_sbp_hi": -0.04534, "tx_nonhdl": 0.1214535, "age_nonhdl": -0.0483995, "age_hdl": 0.0178997, "age_sbp_hi": -0.1059324, "age_dm": -0.2492861, "age_smk": -0.1561543, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1012429, "ln_acr": 0.1007571, "miss_acr": 0.0572456, "const": -1.398727}},
    },
    "hf": {
        10: {"F": {"age": 0.9145975, "age2": 0.0, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.4441346, "sbp_hi": 0.3260323, "dm": 0.9611365, "smk": 0.5755787, "bmi_lo": 0.0008831, "bmi_hi": 0.2988964, "egfr_lo": 0.5915291, "egfr_hi": 0.0556823, "bpmed": 0.3314097, "statin": 0.0, "tx_sbp_hi": -0.1078596, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.0875231, "age_dm": -0.356859, "age_smk": -0.1220248, "age_bmi_hi": -0.0053637, "age_egfr_lo": -0.1610389, "ln_acr": 0.2197281, "miss_acr": 0.0326667, "const": -4.841506},
             "M": {"age": 0.9111795, "age2": 0.0, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.6693649, "sbp_hi": 0.3290082, "dm": 0.8377655, "smk": 0.4978917, "bmi_lo": -0.042749, "bmi_hi": 0.3624165, "egfr_lo": 0.5075796, "egfr_hi": 0.0137716, "bpmed": 0.2739963, "statin": 0.0, "tx_sbp_hi": -0.0645712, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.1230039, "age_dm": -0.3013297, "age_smk": -0.1410318, "age_bmi_hi": 0.0021531, "age_egfr_lo": -0.1548018, "ln_acr": 0.2306299, "miss_acr": 0.1472194, "const": -4.556907}},
        30: {"F": {"age": 0.6319513, "age2": -0.1009284, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.3787175, "sbp_hi": 0.2863393, "dm": 0.7631221, "smk": 0.3355843, "bmi_lo": 0.0677084, "bmi_hi": 0.2517238, "egfr_lo": 0.1940067, "egfr_hi": 0.0664006, "bpmed": 0.3171436, "statin": 0.0, "tx_sbp_hi": -0.0970661, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.0896239, "age_dm": -0.400743, "age_smk": -0.2042041, "age_bmi_hi": -0.0054699, "age_egfr_lo": -0.13602, "ln_acr": 0.1486028, "miss_acr": 0.011608, "const": -2.538952},
             "M": {"age": 0.5750236, "age2": -0.1062268, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.4633994, "sbp_hi": 0.2742874, "dm": 0.612208, "smk": 0.2614987, "bmi_lo": 0.0895459, "bmi_hi": 0.2632424, "egfr_lo": 0.1430472, "egfr_hi": 0.0535184, "bpmed": 0.2417468, "statin": 0.0, "tx_sbp_hi": -0.0498574, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.1193827, "age_dm": -0.316651, "age_smk": -0.2046122, "age_bmi_hi": -0.0216878, "age_egfr_lo": -0.1165637, "ln_acr": 0.1366452, "miss_acr": 0.1078355, "const": -2.314872}},
    },
}

# Full 모델(UACR+HbA1c+SDI, 결측 지표 포함) — 두 개 이상 add-on 보유 시 사용.
# SDI(미국 사회박탈지수)는 한국 부재 → 상시 miss_sdi=1 경로(결측 지표가 모델에 내장·S12 결측 케이스로 검증).
_PREVENT_FULL: dict = {
    "ascvd": {
        10: {"F": {"age": 0.7023067, "age2": 0.0, "nonhdl": 0.0898765, "hdl": -0.1407316, "sbp_lo": -0.0256648, "sbp_hi": 0.314511, "dm": 0.4799217, "smk": 0.4062049, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.3847744, "egfr_hi": 0.0495174, "bpmed": 0.2133861, "statin": -0.0678552, "tx_sbp_hi": -0.0451416, "tx_nonhdl": 0.0788187, "age_nonhdl": -0.0535985, "age_hdl": 0.0291762, "age_sbp_hi": -0.0961839, "age_dm": -0.2001466, "age_smk": -0.0586472, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1537791, "sdi_46": 0.1413965, "sdi_710": 0.228136, "miss_sdi": 0.1588908, "ln_acr": 0.1371824, "miss_acr": 0.0061613, "hba1c_dm": 0.123192, "hba1c_nodm": 0.1410572, "miss_hba1c": 0.005866, "const": -4.291503},
             "M": {"age": 0.7128741, "age2": 0.0, "nonhdl": 0.1465201, "hdl": -0.1125794, "sbp_lo": -0.3387216, "sbp_hi": 0.2980252, "dm": 0.399583, "smk": 0.3379111, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.2582604, "egfr_hi": 0.0147769, "bpmed": 0.1686621, "statin": -0.1073619, "tx_sbp_hi": -0.0381038, "tx_nonhdl": 0.1034169, "age_nonhdl": -0.0228755, "age_hdl": 0.0267453, "age_sbp_hi": -0.0897449, "age_dm": -0.1497464, "age_smk": -0.077206, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1198368, "sdi_46": 0.0651121, "sdi_710": 0.2676683, "miss_sdi": 0.1388492, "ln_acr": 0.1375837, "miss_acr": 0.0652944, "hba1c_dm": 0.101282, "hba1c_nodm": 0.1092726, "miss_hba1c": -0.0112852, "const": -3.969788}},
        30: {"F": {"age": 0.4386739, "age2": -0.0921956, "nonhdl": 0.0977728, "hdl": -0.1453525, "sbp_lo": 0.0590925, "sbp_hi": 0.2862862, "dm": 0.3669136, "smk": 0.2354695, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.0354338, "egfr_hi": 0.0573093, "bpmed": 0.1840085, "statin": 0.0117504, "tx_sbp_hi": -0.0331945, "tx_nonhdl": 0.0664311, "age_nonhdl": -0.0492826, "age_hdl": 0.0288888, "age_sbp_hi": -0.0964709, "age_dm": -0.2279648, "age_smk": -0.120405, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1157635, "sdi_46": 0.1107632, "sdi_710": 0.1840367, "miss_sdi": 0.1308962, "ln_acr": 0.0810739, "miss_acr": -0.0147785, "hba1c_dm": 0.0794709, "hba1c_nodm": 0.1002615, "miss_hba1c": 0.017301, "const": -2.314066},
             "M": {"age": 0.3743566, "age2": -0.0995499, "nonhdl": 0.1544808, "hdl": -0.1215297, "sbp_lo": -0.1083968, "sbp_hi": 0.2555179, "dm": 0.2696998, "smk": 0.1628432, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": -0.077507, "egfr_hi": 0.0583407, "bpmed": 0.1120322, "statin": -0.0025063, "tx_sbp_hi": -0.0256116, "tx_nonhdl": 0.0886745, "age_nonhdl": -0.0254507, "age_hdl": 0.0244639, "age_sbp_hi": -0.0869146, "age_dm": -0.165745, "age_smk": -0.1244714, "age_bmi_hi": 0.0, "age_egfr_lo": -0.0624552, "sdi_46": 0.015675, "sdi_710": 0.1864231, "miss_sdi": 0.0845697, "ln_acr": 0.0560171, "miss_acr": 0.0252244, "hba1c_dm": 0.0501422, "hba1c_nodm": 0.0722905, "miss_hba1c": 0.0114945, "const": -1.985368}},
    },
    "cvd": {
        10: {"F": {"age": 0.7716794, "age2": 0.0, "nonhdl": 0.0062109, "hdl": -0.1547756, "sbp_lo": -0.1933123, "sbp_hi": 0.3071217, "dm": 0.496753, "smk": 0.466605, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.4780697, "egfr_hi": 0.0529077, "bpmed": 0.3034892, "statin": -0.1556524, "tx_sbp_hi": -0.0667026, "tx_nonhdl": 0.1061825, "age_nonhdl": -0.0742271, "age_hdl": 0.0288245, "age_sbp_hi": -0.0875188, "age_dm": -0.2267102, "age_smk": -0.0676125, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1493231, "sdi_46": 0.1361989, "sdi_710": 0.2261596, "miss_sdi": 0.1804508, "ln_acr": 0.1645922, "miss_acr": 0.0198413, "hba1c_dm": 0.1298513, "hba1c_nodm": 0.1412555, "miss_hba1c": -0.0031658, "const": -3.860385},
             "M": {"age": 0.7847578, "age2": 0.0, "nonhdl": 0.0534485, "hdl": -0.0911282, "sbp_lo": -0.4921973, "sbp_hi": 0.2972415, "dm": 0.4527054, "smk": 0.3726641, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.3886854, "egfr_hi": 0.0081661, "bpmed": 0.2508052, "statin": -0.1538484, "tx_sbp_hi": -0.0474695, "tx_nonhdl": 0.1415382, "age_nonhdl": -0.0436455, "age_hdl": 0.0199549, "age_sbp_hi": -0.1022686, "age_dm": -0.1762507, "age_smk": -0.0715873, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1428668, "sdi_46": 0.0802431, "sdi_710": 0.275073, "miss_sdi": 0.144759, "ln_acr": 0.1772853, "miss_acr": 0.1095674, "hba1c_dm": 0.1165698, "hba1c_nodm": 0.1048297, "miss_hba1c": -0.0230072, "const": -3.631387}},
        30: {"F": {"age": 0.5073749, "age2": -0.0981751, "nonhdl": 0.0162303, "hdl": -0.1617147, "sbp_lo": -0.1111241, "sbp_hi": 0.282946, "dm": 0.4004069, "smk": 0.2918701, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.1017102, "egfr_hi": 0.0622643, "bpmed": 0.2872416, "statin": -0.0768135, "tx_sbp_hi": -0.0557282, "tx_nonhdl": 0.0917585, "age_nonhdl": -0.0679131, "age_hdl": 0.029076, "age_sbp_hi": -0.0907755, "age_dm": -0.2702118, "age_smk": -0.1373216, "age_bmi_hi": 0.0, "age_egfr_lo": -0.1255864, "sdi_46": 0.1067741, "sdi_710": 0.1853138, "miss_sdi": 0.1567115, "ln_acr": 0.1028065, "miss_acr": -0.0006181, "hba1c_dm": 0.0925285, "hba1c_nodm": 0.0975598, "miss_hba1c": 0.0101713, "const": -1.748475},
             "M": {"age": 0.4427595, "age2": -0.1064108, "nonhdl": 0.0629381, "hdl": -0.1015427, "sbp_lo": -0.2542326, "sbp_hi": 0.2549679, "dm": 0.333835, "smk": 0.1873833, "bmi_lo": 0.0, "bmi_hi": 0.0, "egfr_lo": 0.0246102, "egfr_hi": 0.0552014, "bpmed": 0.1979729, "statin": -0.0407714, "tx_sbp_hi": -0.0365522, "tx_nonhdl": 0.1232822, "age_nonhdl": -0.0441334, "age_hdl": 0.0177865, "age_sbp_hi": -0.1046657, "age_dm": -0.2116113, "age_smk": -0.1277905, "age_bmi_hi": 0.0, "age_egfr_lo": -0.0955922, "sdi_46": 0.0256704, "sdi_710": 0.1887637, "miss_sdi": 0.089241, "ln_acr": 0.0894596, "miss_acr": 0.0710124, "hba1c_dm": 0.0676202, "hba1c_nodm": 0.063409, "miss_hba1c": 0.0038783, "const": -1.504558}},
    },
    "hf": {
        10: {"F": {"age": 0.884209, "age2": 0.0, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.421474, "sbp_hi": 0.3002919, "dm": 0.6170359, "smk": 0.5380269, "bmi_lo": -0.0191335, "bmi_hi": 0.2764302, "egfr_lo": 0.5975847, "egfr_hi": 0.0654197, "bpmed": 0.3313614, "statin": 0.0, "tx_sbp_hi": -0.1002304, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.0845363, "age_dm": -0.2989062, "age_smk": -0.1111354, "age_bmi_hi": 0.0008104, "age_egfr_lo": -0.1666635, "sdi_46": 0.1213034, "sdi_710": 0.2314147, "miss_sdi": 0.1819138, "ln_acr": 0.1948135, "miss_acr": 0.0395368, "hba1c_dm": 0.176668, "hba1c_nodm": 0.1614911, "miss_hba1c": -0.0010583, "const": -4.896524},
             "M": {"age": 0.9095703, "age2": 0.0, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.6765184, "sbp_hi": 0.3111651, "dm": 0.5535052, "smk": 0.4326811, "bmi_lo": -0.0854286, "bmi_hi": 0.3551736, "egfr_lo": 0.5102245, "egfr_hi": 0.015472, "bpmed": 0.2570964, "statin": 0.0, "tx_sbp_hi": -0.0591177, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.1219056, "age_dm": -0.2437577, "age_smk": -0.105363, "age_bmi_hi": 0.0037907, "age_egfr_lo": -0.1660207, "sdi_46": 0.1106372, "sdi_710": 0.3371204, "miss_sdi": 0.1694628, "ln_acr": 0.2164607, "miss_acr": 0.1702805, "hba1c_dm": 0.148297, "hba1c_nodm": 0.1234088, "miss_hba1c": -0.0234637, "const": -4.663513}},
        30: {"F": {"age": 0.5927507, "age2": -0.1028754, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.3593781, "sbp_hi": 0.2628556, "dm": 0.5113472, "smk": 0.347344, "bmi_lo": 0.0564656, "bmi_hi": 0.2363857, "egfr_lo": 0.1971295, "egfr_hi": 0.0735227, "bpmed": 0.3219386, "statin": 0.0, "tx_sbp_hi": -0.0880321, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.0863132, "age_dm": -0.3425359, "age_smk": -0.181405, "age_bmi_hi": 0.0031285, "age_egfr_lo": -0.1356989, "sdi_46": 0.0847634, "sdi_710": 0.18397, "miss_sdi": 0.1485802, "ln_acr": 0.1273306, "miss_acr": 0.0167008, "hba1c_dm": 0.1378342, "hba1c_nodm": 0.1138832, "miss_hba1c": 0.0138979, "const": -2.642208},
             "M": {"age": 0.5478829, "age2": -0.1111928, "nonhdl": 0.0, "hdl": 0.0, "sbp_lo": -0.4547346, "sbp_hi": 0.2527602, "dm": 0.4385384, "smk": 0.2397952, "bmi_lo": 0.0640931, "bmi_hi": 0.2643081, "egfr_lo": 0.1354588, "egfr_hi": 0.0570689, "bpmed": 0.220666, "statin": 0.0, "tx_sbp_hi": -0.0436769, "tx_nonhdl": 0.0, "age_nonhdl": 0.0, "age_hdl": 0.0, "age_sbp_hi": -0.1168376, "age_dm": -0.2730055, "age_smk": -0.1573691, "age_bmi_hi": -0.0174998, "age_egfr_lo": -0.1128676, "sdi_46": 0.057746, "sdi_710": 0.2446441, "miss_sdi": 0.1076782, "ln_acr": 0.1233486, "miss_acr": 0.1274796, "hba1c_dm": 0.0985062, "hba1c_nodm": 0.0804844, "miss_hba1c": 0.0022806, "const": -2.425439}},
    },
}

# 검증 완료(참조 vignette 교차검증 통과) → 활성. 계수 변경 시 vignette 테스트가 회귀 감지.
_COEF_VERIFIED: bool = True

REFERENCE_VIGNETTE = {
    "input": {"age": 50, "sex": "F", "total_chol": 200, "hdl": 45, "sbp": 160,
              "treated_bp": True, "statin": False, "diabetes": True, "smoker": False,
              "egfr": 90, "bmi": 35},
    # preventr 문서 예시(10·30년 × 결과)
    "expected": {10: {"ascvd": 9.2, "cvd": 14.7, "hf": 8.1},
                 30: {"ascvd": 35.4, "cvd": 53.0, "hf": 39.0}},
}


def available() -> bool:
    return bool(_PREVENT_COEF) and _COEF_VERIFIED


def non_hdl(total_chol: float, hdl: float) -> float:
    """비HDL 콜레스테롤 = 총콜레스테롤 − HDL (mg/dL)."""
    return float(total_chol) - float(hdl)


def _features(*, age, total_chol, hdl, sbp, egfr, bmi=30.0,
              diabetes=False, smoker=False, treated_bp=False, statin=False,
              hba1c=None, acr=None, sdi=None) -> dict:
    """PREVENT 변환 피처(R/prevent.R 정합). chol mg/dL→mmol/L, 스플라인 매듭, 상호작용.
    hba1c 제공 시 add-on 항(hba1c−5.3 × 당뇨여부)·미싱지표 추가.
    acr(mg/g) 제공 시 ln(ACR)·미싱지표(결측→ln_acr=0·miss=1, R/prevent.R 정합).
    sdi(1~10 십분위)는 full 모델용 — 한국 부재로 통상 None(miss_sdi=1 경로)."""
    a = (float(age) - 55) / 10
    nonhdl = (float(total_chol) - float(hdl)) * _MGDL_TO_MMOL - 3.5
    hdl_t = (float(hdl) * _MGDL_TO_MMOL - 1.3) / 0.3
    sbp_hi = (max(float(sbp), 110) - 130) / 20
    bmi = 30.0 if bmi is None else float(bmi)
    bmi_hi = (max(bmi, 30) - 30) / 5
    egfr_lo = (min(float(egfr), 60) - 60) / -15
    dm = 1.0 if diabetes else 0.0
    smk = 1.0 if smoker else 0.0
    bpmed = 1.0 if treated_bp else 0.0
    stat = 1.0 if statin else 0.0
    h = (float(hba1c) - 5.3) if hba1c is not None else 0.0
    return {
        "age": a, "age2": a * a, "nonhdl": nonhdl, "hdl": hdl_t,
        "sbp_lo": (min(float(sbp), 110) - 110) / 20, "sbp_hi": sbp_hi,
        "dm": dm, "smk": smk, "bmi_lo": (min(bmi, 30) - 25) / 5, "bmi_hi": bmi_hi,
        "egfr_lo": egfr_lo, "egfr_hi": (max(float(egfr), 60) - 90) / -15,
        "bpmed": bpmed, "statin": stat,
        "tx_sbp_hi": sbp_hi * bpmed, "tx_nonhdl": nonhdl * stat,
        "age_nonhdl": a * nonhdl, "age_hdl": a * hdl_t, "age_sbp_hi": a * sbp_hi,
        "age_dm": a * dm, "age_smk": a * smk, "age_bmi_hi": a * bmi_hi,
        "age_egfr_lo": a * egfr_lo,
        "hba1c_dm": h * dm, "hba1c_nodm": h * (1 - dm),
        "miss_hba1c": 0.0 if hba1c is not None else 1.0,
        "ln_acr": math.log(float(acr)) if acr else 0.0,
        "miss_acr": 0.0 if acr else 1.0,
        "sdi_46": 1.0 if (sdi is not None and 4 <= float(sdi) <= 6) else 0.0,
        "sdi_710": 1.0 if (sdi is not None and float(sdi) >= 7) else 0.0,
        "miss_sdi": 0.0 if sdi is not None else 1.0,
    }


def prevent_risk(*, age, sex, total_chol, hdl, sbp, egfr=None, bmi=None,
                 diabetes=False, smoker=False, treated_bp=False, statin=False, hba1c=None,
                 acr=None, sdi=None, outcome="ascvd", horizon=10) -> float | None:
    """PREVENT 위험%(성별·결과·호라이즌 10/30). 미검증/입력부족/범위밖 시 None.
    risk=logistic(Σβ·feat+const). outcome∈{ascvd,cvd,hf}, horizon∈{10,30}.

    모델 선택(preventr 정합): add-on 2개 이상(hba1c·acr·sdi) → full(결측 지표 내장·SDI는
    한국 부재로 통상 miss_sdi=1) / acr만 → base+UACR / hba1c만 → base+HbA1c / 없음 → base.
    acr은 mg/g(양수 아니면 무시 — ln 정의역). sdi 단독은 미구현(무시·base)."""
    if not available():
        return None
    if not (age and total_chol and hdl and sbp) or egfr is None:
        return None
    if float(age) < 30 or float(age) > 79:    # PREVENT 검증 연령 30~79(외삽 거부)
        return None
    if horizon == 30 and float(age) > 59:     # 30년식 유효 30~59세(Khan Circulation 2024) — 외삽 거부
        return None
    sex_key = normalize_sex(sex)
    if sex_key is None:                       # 성별 불명 → 성별특이식 산출 금지
        return None
    if acr is not None and float(acr) <= 0:
        acr = None                            # 비양수 ACR(데이터 오류) → UACR 항 미사용
    n_addons = sum(v is not None for v in (hba1c, acr, sdi))
    if n_addons >= 2:
        table = _PREVENT_FULL
    elif acr is not None:
        table = _PREVENT_ACR
    elif hba1c is not None:
        table = _PREVENT_HBA1C
    else:
        table = _PREVENT_COEF
    coef = (table.get(outcome, {}).get(horizon, {})).get(sex_key)
    if not coef:
        return None
    # 참조 구현·공식 AHA 온라인 계산기 정합(R/prevent.R): **ASCVD·여성·SDI 결측 → 십분위 1 대입**
    # (miss_sdi=0). PooledCohort 작성자도 "온라인 계산기 버그?"로 주석했으나, 외부 재현 가능성
    # (공식 계산기·PooledCohort 테스트 = S12 결측 케이스)을 위해 동일 동작 채택. cvd/hf는 miss_sdi 경로.
    if table is _PREVENT_FULL and outcome == "ascvd" and sdi is None and sex_key == "F":
        sdi = 1
    feats = _features(age=age, total_chol=total_chol, hdl=hdl, sbp=sbp, egfr=egfr, bmi=bmi,
                      diabetes=diabetes, smoker=smoker, treated_bp=treated_bp, statin=statin,
                      hba1c=hba1c, acr=acr, sdi=sdi)
    s = coef["const"] + sum(coef[k] * feats[k] for k in coef if k != "const")
    risk = math.exp(s) / (1 + math.exp(s))
    return clamp_pct(risk)
