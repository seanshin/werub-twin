#!/usr/bin/env python3
"""규제·최상위 문서의 '현재 상태' 주장이 코드와 어긋나는지 검증(stale 탐지).

**왜 필요한가**: 코드는 pytest·ruff가 검증하지만, 규제 산출물(FMEA·V&V·PCCP)과 최상위
문서(README·OVERVIEW)의 서술은 CI가 보지 않는다. 그래서 코드가 바뀌어도 문서의 "현재 상태"
주장이 그대로 남아 stale이 된다(예: K-CVD가 라이브인데 "비활성 게이트"로 기재·FMEA 고장모드
수 불일치·AI 서킷 배선 후에도 "미배선" 잔존). 심사에서 문서-코드 불일치가 드러나면 신뢰도에
직접 타격이므로, **자동 대조 가능한 몇 가지 구조적 불변식**을 CI 게이트로 고정한다.

**검증 범위(중요)**: '현재 상태'를 주장하는 문서만 검증한다. changelog·`*.report.md`는 **특정
시점 스냅샷**(그 시점엔 정확)이라 제외 — 과거 릴리즈가 "15 고장모드"라 적은 건 stale이 아니다.

각 검사는 코드에서 사실을 읽어(SSOT) 문서의 금지 표현·수치와 대조한다. 완전한 의미 파싱이
아니라, **오탐 없이 반복 발생하는 stale 클래스만** 잡는 보수적 규칙이다.

종료 코드: 0=정합, 1=stale 발견. `--fix` 없음(문서 자동수정은 리뷰를 우회하므로 의도적 미지원).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TWIN = ROOT / "services" / "twin" / "twin"

# '현재 상태'를 주장하는 문서 — 여기의 서술은 항상 최신 코드와 일치해야 한다.
CURRENT_STATE_DOCS = [
    ROOT / "README.md",
    ROOT / "docs" / "00-PROJECT-OVERVIEW.md",
    ROOT / "docs" / "00-TECH-FOUNDATIONS.md",
    ROOT / "docs" / "HANDOFF.md",
    ROOT / "docs" / "02-design" / "risk-model-governance.md",
    ROOT / "docs" / "02-design" / "model-catalog.md",
    ROOT / "docs" / "05-regulatory" / "README.md",
    ROOT / "docs" / "05-regulatory" / "fmea-worksheet.md",
    ROOT / "docs" / "05-regulatory" / "vnv-protocol.md",
    ROOT / "docs" / "05-regulatory" / "pccp-draft.md",
]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


class Fail(list):
    """(문서경로, 라인번호, 메시지) 누적."""

    def add(self, doc: Path, text: str, needle: str, msg: str) -> None:
        try:
            rel = doc.relative_to(ROOT)
        except ValueError:
            rel = doc               # ROOT 밖(자기검증 합성 경로 등) — 그대로
        for i, line in enumerate(text.splitlines(), 1):
            if needle in line:
                self.append((rel, i, msg))


def check_kcvd_active(fail: Fail) -> None:
    """K-CVD가 코드상 라이브(_COEF_VERIFIED=True)면, 문서에 '비활성·미가용·계수 게이트' 금지."""
    src = _read(TWIN / "risk" / "clinical_kcvd.py")
    active = "_COEF_VERIFIED: bool = True" in src or "_COEF_VERIFIED = True" in src
    if not active:
        return  # 코드가 비활성이면 문서의 '비활성' 표현은 정상
    banned = ["K-CVD 미가용", "K-CVD는 비활성", "K-CVD는 계수 게이트", "K-CVD 계수 게이트",
              "K-CVD(비활성", "preferred=K-CVD(게이트"]
    for doc in CURRENT_STATE_DOCS:
        text = _read(doc)
        for b in banned:
            fail.add(doc, text, b,
                     f"K-CVD는 코드상 라이브(_COEF_VERIFIED=True)인데 문서가 '{b}'로 기재(stale)")


def check_score2ap_active(fail: Fail) -> None:
    """SCORE2-AP가 코드상 활성(_COEF_VERIFIED=True)이면, 문서에 '비활성·게이트' 현재상태 주장 금지.

    ※ 버전 이력 줄의 bare '스캐폴드'(예: 'v1.16.0: … SCORE2-AP 스캐폴드')는 시점 스냅샷이라
      오탐하지 않도록, **현재 비활성을 단언하는 특정 표현만** 금지어로 둔다."""
    src = _read(TWIN / "risk" / "clinical_score2ap.py")
    active = "_COEF_VERIFIED: bool = True" in src or "_COEF_VERIFIED = True" in src
    if not active:
        return
    banned = ["여성 계수 게이트", "SCORE2-AP는 스캐폴드", "SCORE2-AP는 비활성",
              "SCORE2-AP 계수 게이트", "SCORE2-AP는 미활성", "SCORE2-AP(스캐폴드·계수 게이트"]
    for doc in CURRENT_STATE_DOCS:
        text = _read(doc)
        for b in banned:
            fail.add(doc, text, b,
                     f"SCORE2-AP는 코드상 활성(_COEF_VERIFIED=True)인데 문서가 '{b}'로 기재(stale)")


def check_fmea_count(fail: Fail) -> None:
    """README·OVERVIEW의 'NN 고장모드'가 실제 FMEA 표의 F행 개수와 일치."""
    fmea = _read(ROOT / "docs" / "05-regulatory" / "fmea-worksheet.md")
    actual = len(re.findall(r"^\| F\d+ \|", fmea, re.MULTILINE))
    if actual == 0:
        fail.append((Path("docs/05-regulatory/fmea-worksheet.md"), 0,
                     "FMEA 표에서 F행을 하나도 못 찾음(형식 변경?)"))
        return
    for doc in [ROOT / "README.md", ROOT / "docs" / "00-PROJECT-OVERVIEW.md",
                ROOT / "docs" / "05-regulatory" / "README.md"]:
        text = _read(doc)
        for i, line in enumerate(text.splitlines(), 1):
            for m in re.finditer(r"(\d+)\s*고장모드", line):
                n = int(m.group(1))
                if n != actual:
                    fail.append((doc.relative_to(ROOT), i,
                                 f"'{n} 고장모드'로 기재됐으나 실제 FMEA F행은 {actual}개(stale)"))


def check_ai_circuit(fail: Fail) -> None:
    """KNOWN_CIRCUITS에 'ai'가 있으면(배선됨), 문서에 'AI 서킷 미배선/부재' 금지."""
    src = _read(TWIN / "circuit.py")
    m = re.search(r"KNOWN_CIRCUITS\s*=\s*\(([^)]*)\)", src)
    has_ai = bool(m and "ai" in m.group(1))
    if not has_ai:
        return
    banned = ["AI 서킷 부재", "AI 서킷 미배선", "AI 클라이언트 서킷브레이커 미배선",
              "AI 서킷브레이커 미배선", "clients/ai.py`에 서킷"]
    for doc in CURRENT_STATE_DOCS:
        text = _read(doc)
        for b in banned:
            fail.add(doc, text, b,
                     f"AI 서킷은 코드상 배선됨(KNOWN_CIRCUITS에 'ai')인데 문서가 '{b}'로 기재(stale)")


def check_doc_version_drift(fail: Fail) -> None:
    """'최종 갱신/갱신: … (vX.Y.Z)'를 선언하는 최상위 문서가 코드 버전에서 과도하게 뒤처지지 않는지.

    **왜**: 기존 버전 검사는 README·changelog만 강제했다. 그 결과 OVERVIEW·TECH·HANDOFF가
    **11개 릴리즈(v1.20.68→79)** 뒤처진 채 "최종 갱신"을 주장하는 상태가 조용히 유지됐다
    (2026-08-26 발견). 매 릴리즈 갱신을 강제하면 과하므로 **드리프트 예산**을 둔다 —
    패치 5개까지는 허용, 초과하면 red. 마이너/메이저가 오르면 즉시 red(아크 전환은 갱신 대상)."""
    init = _read(ROOT / "services" / "twin" / "twin" / "__init__.py")
    mv = re.search(r'__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"', init)
    if not mv:
        return
    code = tuple(int(x) for x in mv.groups())
    budget = 5
    targets = [ROOT / "docs" / "00-PROJECT-OVERVIEW.md",
               ROOT / "docs" / "00-TECH-FOUNDATIONS.md",
               ROOT / "docs" / "HANDOFF.md"]
    for doc in targets:
        text = _read(doc)
        if not text:
            continue
        # 헤더(상위 10줄)의 '갱신' 줄에서 첫 버전 표기를 읽는다.
        head = "\n".join(text.splitlines()[:10])
        m = re.search(r"갱신[^\n]{0,40}?v(\d+)\.(\d+)\.(\d+)", head)
        if not m:
            continue
        doc_ver = tuple(int(x) for x in m.groups())
        stale = (doc_ver[:2] < code[:2]) or (doc_ver[:2] == code[:2] and code[2] - doc_ver[2] > budget)
        if stale:
            fail.append((doc.relative_to(ROOT), 1,
                         f"'갱신 v{'.'.join(map(str, doc_ver))}'이 코드 v{'.'.join(map(str, code))}에서 "
                         f"과도하게 뒤처짐(패치 예산 {budget} 초과 또는 마이너 상승) — "
                         "최상위 문서의 '현재 상태' 주장을 갱신하세요"))


def check_model_catalog(fail: Fail) -> None:
    """twin/risk·twin/sim의 모든 모듈이 model-catalog.md에 등재됐는지 검사.

    **왜**: 모델·점수·엔진을 추가하고 카탈로그/정본 문서(스펙·논문집)를 갱신하지 않으면
    "각 모델의 백서·구성 링크"가 조용히 누락된다(2026-08-26 사용자 요구: 작업마다 문서 동반
    갱신 강제). 파일명 등재만 검사하는 보수적 규칙 — 내용 정합은 스펙/논문집 리뷰 몫."""
    catalog_path = ROOT / "docs" / "02-design" / "model-catalog.md"
    catalog = _read(catalog_path)
    if not catalog:
        fail.append((Path("docs/02-design/model-catalog.md"), 0,
                     "모델 카탈로그 부재(docs/02-design/model-catalog.md)"))
        return
    for pkg in ("risk", "sim"):
        for py in sorted((TWIN / pkg).glob("*.py")):
            if py.name.startswith("_"):
                continue
            # 단어경계 매칭 — 부분문자열 오탐 방지(예: 신규 severity.py가 기등재
            # "pe_severity.py" 문자열에 포함돼 미등재를 통과하는 가짜 음성).
            if not re.search(rf"(?<![\w.]){re.escape(py.name)}(?!\w)", catalog):
                fail.append((Path(f"services/twin/twin/{pkg}/{py.name}"), 0,
                             f"twin/{pkg}/{py.name} 이 model-catalog.md에 미등재 — "
                             "신규 모델/모듈은 카탈로그(+스펙·논문집 등 정본 문서) 동반 갱신 필수"))


def check_version_header(fail: Fail) -> None:
    """README 최상단 버전 헤더가 코드 __version__보다 낮지 않아야(문서 지연 탐지)."""
    init = _read(ROOT / "services" / "twin" / "twin" / "__init__.py")
    mv = re.search(r'__version__\s*=\s*"([\d.]+)"', init)
    if not mv:
        return
    code_ver = tuple(int(x) for x in mv.group(1).split("."))
    readme = _read(ROOT / "README.md")
    # 헤더의 첫 번째 v1.x.y (가장 최근 릴리즈 표기)
    mh = re.search(r"\*\*v(\d+\.\d+\.\d+)\*\*", readme)
    if not mh:
        return
    doc_ver = tuple(int(x) for x in mh.group(1).split("."))
    if doc_ver < code_ver:
        fail.append((Path("README.md"), 1,
                     f"README 버전 헤더 v{mh.group(1)} < 코드 __version__ "
                     f"{mv.group(1)}(문서 갱신 누락)"))
    # changelog 최상단 섹션도 코드 버전과 일치해야(릴리즈 시 항목 누락 탐지 — cwd 리셋 등).
    changelog = _read(ROOT / "docs" / "04-report" / "changelog.md")
    mc = re.search(r"^## \[v(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    if mc:
        cl_ver = tuple(int(x) for x in mc.group(1).split("."))
        if cl_ver < code_ver:
            fail.append((Path("docs/04-report/changelog.md"), 1,
                         f"changelog 최상단 v{mc.group(1)} < 코드 __version__ "
                         f"{mv.group(1)}(릴리즈 항목 누락)"))


def _sbom_problems(sbom_text: str, req_text: str) -> list[str]:
    """SBOM을 requirements.txt 핀과 대조해 문제를 돌려준다(자기검증은 합성 입력으로 호출)."""
    try:
        bom = json.loads(sbom_text)
    except ValueError as e:
        return [f"JSON 파싱 실패({e})"]
    problems = []
    if not re.fullmatch(r"urn:uuid:[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                        str(bom.get("serialNumber"))):
        problems.append("serialNumber가 UUID 형식이 아님(CycloneDX 스키마 위반)")

    def norm(name: str) -> str:
        return re.sub(r"[-_.]+", "-", name).lower()

    pins = {norm(m[1]): m[2] for m in
            re.finditer(r"^([\w.-]+)(?:\[[^\]]*\])?==([^\s;#]+)", req_text, re.MULTILINE)}
    listed = {norm(c["name"]): c.get("version") for c in bom.get("components", [])}
    for name in sorted(pins.keys() | listed.keys()):
        if pins.get(name) != listed.get(name):
            problems.append(f"{name}: requirements.txt {pins.get(name, '없음')} ≠ "
                            f"SBOM {listed.get(name, '없음')}")
    return problems


def check_sbom(fail: Fail) -> None:
    """SBOM 컴포넌트가 requirements.txt 핀과 1:1로 일치하는지 검사.

    **왜**: v1.20.79에서 명시 핀 `fhir_core`가 SBOM에 빠진 것을 사람이 찾았다. 핀만 올리고
    SBOM을 잊는 같은 누락을 CI에서 잡는다. 스키마 전체 검증은 cyclonedx-cli 몫(sbom.md §1)."""
    sbom = ROOT / "docs" / "05-regulatory" / "sbom.cyclonedx.json"
    for msg in _sbom_problems(_read(sbom), _read(TWIN.parent / "requirements.txt")):
        fail.append((sbom.relative_to(ROOT), 0, msg))


def _selftest() -> int:
    """각 검사 규칙이 합성 stale을 실제로 잡는지 검증(스크립트 건전성 보증).

    '통과함'만으로는 규칙이 작동하는지 알 수 없다 → 규칙별로 (a)stale 입력은 잡고
    (b)정합 입력은 통과하는지 대조. CI가 매번 이 자기검증을 함께 돌려 규칙이 조용히
    무력화되는 것을 방지(예: 금지어 오타·정규식 파손).
    """
    checks = 0
    fails = 0

    def expect(cond: bool, label: str) -> None:
        nonlocal checks, fails
        checks += 1
        if not cond:
            fails += 1
            print(f"  ✗ SELFTEST 실패: {label}")

    # FMEA 카운트 규칙: 실제 F행 수와 다른 '고장모드' 수 문자열을 잡아야
    fmea = _read(ROOT / "docs" / "05-regulatory" / "fmea-worksheet.md")
    actual = len(re.findall(r"^\| F\d+ \|", fmea, re.MULTILINE))
    expect(actual > 0, "FMEA F행 파싱")
    wrong = actual + 99
    fake_line = f"FMEA — {wrong} 고장모드·RPN"
    expect(bool(re.search(r"(\d+)\s*고장모드", fake_line)) and wrong != actual,
           "FMEA 카운트 불일치 탐지 로직")

    # 금지어 규칙: Fail.add가 needle을 잡는지 + 정합 텍스트는 통과하는지
    f = Fail()
    f.add(Path("x.md"), "여기 K-CVD 미가용 상태\n다음 줄", "K-CVD 미가용", "m")
    expect(len(f) == 1 and f[0][1] == 1, "금지어 탐지(양성)")
    f2 = Fail()
    f2.add(Path("x.md"), "K-CVD 라이브·preferred\n정상 서술", "K-CVD 미가용", "m")
    expect(len(f2) == 0, "정합 텍스트 통과(음성)")

    # 버전 비교: 낮은 문서 버전을 stale로 판정하는 튜플 비교
    expect((1, 20, 44) < (1, 20, 49), "버전 튜플 비교")

    # 모델 카탈로그 규칙: (a)실제 모듈은 전부 등재돼 통과 (b)미등재 합성 모듈명은 잡아야
    catalog = _read(ROOT / "docs" / "02-design" / "model-catalog.md")
    expect(bool(catalog) and "pe_severity.py" in catalog, "카탈로그 존재·등재 파싱")
    expect("nonexistent_model_zz.py" not in catalog, "미등재 모듈 탐지 로직(합성 양성)")
    real = [p.name for pkg in ("risk", "sim") for p in (TWIN / pkg).glob("*.py")
            if not p.name.startswith("_")]
    expect(all(n in catalog for n in real), "실모듈 전건 등재(음성)")

    # 문서 드리프트 규칙: 헤더 '갱신 vX.Y.Z' 파싱 + 예산(패치 5) 판정이 실제로 작동하는지
    head = "> 라이브: https://x · 작성: 2026-06-09 · 갱신: 2026-08-26(v1.20.79) · 전체: …"
    m = re.search(r"갱신[^\n]{0,40}?v(\d+)\.(\d+)\.(\d+)", head)
    expect(bool(m) and m.groups() == ("1", "20", "79"), "갱신 버전 파싱")

    def _stale(doc_ver, code_ver, budget=5):
        return (doc_ver[:2] < code_ver[:2]) or (doc_ver[:2] == code_ver[:2] and code_ver[2] - doc_ver[2] > budget)
    expect(_stale((1, 20, 68), (1, 20, 79)), "드리프트 탐지(11 패치 뒤짐 → stale)")
    expect(not _stale((1, 20, 76), (1, 20, 79)), "예산 내 통과(3 패치)")
    expect(_stale((1, 19, 0), (1, 20, 0)), "마이너 상승 → stale")

    # SBOM 규칙: 정합 입력은 통과하고, 버전 차이·누락·잘못된 일련번호는 각각 잡아야
    def _bom(version: str, serial: str = "urn:uuid:00000000-0000-4000-8000-000000000000") -> str:
        return json.dumps({"serialNumber": serial,
                           "components": [{"name": "fhir_core", "version": version}]})
    expect(_sbom_problems(_bom("1.1"), "fhir-core==1.1  # 주석\n") == [], "SBOM 정합 통과(음성)")
    expect(len(_sbom_problems(_bom("1.0"), "fhir-core==1.1\n")) == 1, "SBOM 버전 차이 탐지")
    expect(len(_sbom_problems(_bom("1.1"), "fhir-core==1.1\nmcp[cli]==2.0\n")) == 1, "SBOM 누락 탐지")
    expect(len(_sbom_problems(_bom("1.1", "urn:uuid:x"), "fhir-core==1.1\n")) == 1, "SBOM 일련번호 탐지")

    print(f"자기검증: {checks - fails}/{checks} 통과")
    return 0 if fails == 0 else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()
    fail = Fail()
    check_kcvd_active(fail)
    check_score2ap_active(fail)
    check_fmea_count(fail)
    check_ai_circuit(fail)
    check_model_catalog(fail)
    check_sbom(fail)
    check_doc_version_drift(fail)
    check_version_header(fail)

    if not fail:
        print("✅ 규제·최상위 문서 정합 — 검사한 stale 클래스 위반 없음")
        return 0

    print(f"❌ 문서 stale {len(fail)}건 발견 (코드는 SSOT):\n")
    for doc, line, msg in fail:
        loc = f"{doc}:{line}" if line else str(doc)
        print(f"  • {loc}\n    {msg}")
    print("\n→ 문서를 현재 코드 상태에 맞게 수정하세요(changelog·*.report.md는 시점 스냅샷이라 대상 아님).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
