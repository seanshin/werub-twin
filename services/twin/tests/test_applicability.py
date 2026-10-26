"""임상 적응 가드레일 매트릭스 테스트."""
from twin.risk.applicability import evaluate, summary_note


def test_pediatric_blocks_adult_models():
    a = evaluate(age=5, diabetes=True)
    assert a["pediatric"] is True
    assert not a["ascvd"]["applicable"] and not a["ckd_epi"]["applicable"] and not a["ukpds"]["applicable"]
    assert "소아" in summary_note(a)


def test_adult_diabetic_all_applicable():
    a = evaluate(age=60, diabetes=True)
    assert a["ascvd"]["applicable"] and a["ckd_epi"]["applicable"] and a["ukpds"]["applicable"]
    assert summary_note(a) is None


def test_elderly_out_of_ascvd_range():
    a = evaluate(age=85, diabetes=False)
    assert not a["ascvd"]["applicable"] and a["ckd_epi"]["applicable"]  # eGFR 성인 적용, ASCVD 범위밖


def test_nondiabetic_ukpds_blocked():
    a = evaluate(age=55, diabetes=False)
    assert a["ascvd"]["applicable"] and not a["ukpds"]["applicable"]


def test_pregnant_blocks_ascvd():
    a = evaluate(age=30, pregnant=True)
    assert not a["ascvd"]["applicable"] and a["pregnant"] is True
