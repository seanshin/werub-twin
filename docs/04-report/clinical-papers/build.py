#!/usr/bin/env python3
"""clinical-papers/*.md → 자체 호스팅 정적 HTML(의료진 검토·PDF 저장).

출력: services/twin-web/public/clinical-papers.html (앱 내 /clinical-papers.html 서빙).
정본은 이 디렉토리의 마크다운. 마크다운 갱신 후 본 스크립트 재실행으로 HTML 재생성.
    python3 docs/04-report/clinical-papers/build.py
"""
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "docs/04-report/clinical-papers"
OUT = ROOT / "services/twin-web/public/clinical-papers.html"

FILES = [
    ("00-index", "개론 · 트윈 아키텍처"),
    ("01-cardiovascular", "심혈관 위험"),
    ("02-renal", "신장 (CKD · AKI)"),
    ("03-afib", "심방세동"),
    ("04-vte", "정맥혈전색전 (VTE)"),
    ("05-early-warning", "조기경보 · 섬망"),
    ("06-liver", "간질환"),
    ("07-pneumonia", "폐렴"),
    ("08-gi-bleed", "소화기 출혈"),
    ("09-pancreatitis", "급성 췌장염"),
]
FILE_IDS = {f"{n}.md": f"sec-{n}" for n, _ in FILES}

_slug = 0


def slug():
    global _slug
    _slug += 1
    return f"h{_slug}"


def inline(t: str) -> str:
    t = html.escape(t)

    def link(m):
        txt, href = m.group(1), m.group(2)
        base = href.split("/")[-1]
        if base in FILE_IDS:
            return f'<a href="#{FILE_IDS[base]}">{txt}</a>'
        if href.startswith("#"):
            return f'<a href="{href}">{txt}</a>'
        return f'<span class="doc-ref">{txt}</span>'

    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def convert(md: str, toc: list, sec_id: str) -> str:
    lines = md.split("\n")
    out, i, n = [], 0, len(md.split("\n"))
    while i < n:
        ln = lines[i]
        if ln.strip().startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            i += 1
            out.append('<pre class="formula"><code>' + "\n".join(buf) + "</code></pre>")
            continue
        if ln.strip().startswith("|") and i + 1 < n and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = [c.strip() for c in ln.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in header)
            trs = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f'<div class="tbl-wrap"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>')
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m:
            lvl, txt, hid = len(m.group(1)), m.group(2), slug()
            if lvl == 1:
                out.append(f'<h2 id="{hid}" class="paper-title">{inline(txt)}</h2>')
                toc.append((sec_id, hid, txt, 1))
            elif lvl == 2:
                out.append(f'<h3 id="{hid}" class="item-title">{inline(txt)}</h3>')
                toc.append((sec_id, hid, txt, 2))
            else:
                out.append(f'<h{min(lvl+1,5)} class="sub" id="{hid}">{inline(txt)}</h{min(lvl+1,5)}>')
            i += 1
            continue
        if re.match(r"^---+\s*$", ln):
            out.append("<hr>")
            i += 1
            continue
        if ln.strip().startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f'<blockquote>{inline(" ".join(x for x in buf if x))}</blockquote>')
            continue
        um = re.match(r"^\s*-\s+", ln)
        om = re.match(r"^\s*\d+\.\s+", ln)
        if um or om:
            tag = "ul" if um else "ol"
            item_re = r"^\s*-\s+" if um else r"^\s*\d+\.\s+"
            buf = []
            while i < n and re.match(item_re, lines[i]):
                cur = re.sub(item_re, "", lines[i])
                i += 1
                while i < n and lines[i].strip() and not re.match(
                        r"^(#{1,4}\s|\||>|```|---+\s*$)", lines[i]) and not re.match(
                        r"^\s*-\s+", lines[i]) and not re.match(r"^\s*\d+\.\s+", lines[i]):
                    cur += " " + lines[i].strip()
                    i += 1
                buf.append(f"<li>{inline(cur)}</li>")
            out.append(f"<{tag}>" + "".join(buf) + f"</{tag}>")
            continue
        if not ln.strip():
            i += 1
            continue
        if ln.strip().startswith("*") and ln.strip().endswith("*") and not ln.strip().startswith("**"):
            out.append(f'<p class="note-em">{inline(ln.strip().strip("*"))}</p>')
            i += 1
            continue
        buf = [ln]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,4}\s|\||>|\s*-\s|\s*\d+\.\s|```|---+\s*$)", lines[i]):
            buf.append(lines[i])
            i += 1
        out.append(f"<p>{inline(' '.join(buf))}</p>")
    return "\n".join(out)


toc, sections = [], []
for name, _ in FILES:
    body = convert((SRC / f"{name}.md").read_text(encoding="utf-8"), toc, f"sec-{name}")
    sections.append(f'<section id="sec-{name}" class="paper">{body}</section>')

toc_html, cur = [], None
for sec_id, hid, txt, lvl in toc:
    if lvl == 1:
        if cur is not None:
            toc_html.append("</ul></li>")
        toc_html.append(f'<li class="toc-sec"><a href="#{hid}">{html.escape(txt)}</a><ul>')
        cur = sec_id
    else:
        toc_html.append(f'<li><a href="#{hid}">{html.escape(txt)}</a></li>')
if cur is not None:
    toc_html.append("</ul></li>")
toc_nav = "<ul class='toc'>" + "".join(toc_html) + "</ul>"

STYLE = """
:root{--bg:#f6f7f9;--surface:#fff;--ink:#19222e;--ink2:#48545f;--ink3:#6c7783;--border:#e3e7eb;
--border-strong:#cfd6dc;--accent:#0d7a84;--accent-strong:#0a5d66;--code-bg:#f0f3f4;--sidebar:#eef1f3;}
@media (prefers-color-scheme:dark){:root{--bg:#11151a;--surface:#181d24;--ink:#e7ebee;--ink2:#a9b3bc;
--ink3:#7d8790;--border:#28303a;--border-strong:#374250;--accent:#4dc2cd;--accent-strong:#7ad6df;
--code-bg:#1e2530;--sidebar:#151a20;}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font-size:16px;line-height:1.72;-webkit-font-smoothing:antialiased;
font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Pretendard","Noto Sans KR","Segoe UI",Roboto,sans-serif;}
.toolbar{position:fixed;top:14px;right:16px;z-index:50;display:flex;gap:8px;}
.toolbar button{font:inherit;font-size:13px;font-weight:650;cursor:pointer;border:1px solid var(--accent);
background:var(--accent);color:#fff;padding:8px 14px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,.18);}
.toolbar button:hover{background:var(--accent-strong);border-color:var(--accent-strong);}
.wrap{max-width:1180px;margin:0 auto;display:grid;grid-template-columns:270px 1fr;}
aside{position:sticky;top:0;align-self:start;height:100vh;overflow-y:auto;background:var(--sidebar);
border-right:1px solid var(--border);padding:26px 18px 60px;}
aside .brand{font-weight:700;font-size:15px;letter-spacing:-.01em;color:var(--ink);margin:0 0 4px;}
aside .brand small{display:block;font-weight:500;font-size:11.5px;color:var(--ink3);letter-spacing:.02em;margin-top:3px;}
.toc{list-style:none;margin:18px 0 0;padding:0;font-size:13px;}
.toc .toc-sec{margin:0 0 12px;}
.toc .toc-sec>a{display:block;font-weight:650;color:var(--ink);text-decoration:none;padding:3px 0;letter-spacing:-.01em;}
.toc .toc-sec>a:hover{color:var(--accent);}
.toc ul{list-style:none;margin:2px 0 0;padding:0 0 0 10px;border-left:1px solid var(--border-strong);}
.toc ul li a{display:block;color:var(--ink2);text-decoration:none;padding:2.5px 0;font-size:12.5px;line-height:1.45;}
.toc ul li a:hover{color:var(--accent);}
main{padding:0 46px 120px;min-width:0;}
header.top{padding:44px 0 22px;border-bottom:2px solid var(--ink);margin-bottom:8px;}
header.top h1{font-size:29px;line-height:1.22;margin:0 0 10px;letter-spacing:-.02em;text-wrap:balance;}
header.top .sub{color:var(--ink2);font-size:14.5px;margin:0;}
.banner{display:flex;gap:10px;align-items:flex-start;background:color-mix(in srgb,var(--accent) 9%,var(--surface));
border:1px solid color-mix(in srgb,var(--accent) 30%,var(--border));border-left:3px solid var(--accent);
border-radius:8px;padding:11px 14px;margin:20px 0 6px;font-size:13px;color:var(--ink2);}
.banner b{color:var(--ink);}
section.paper{padding:30px 0 6px;border-bottom:1px solid var(--border);}
h2.paper-title{font-size:22px;margin:26px 0 6px;padding-top:12px;letter-spacing:-.02em;line-height:1.28;color:var(--ink);text-wrap:balance;}
h3.item-title{font-size:17.5px;margin:34px 0 4px;letter-spacing:-.01em;color:var(--ink);padding-bottom:6px;border-bottom:1px solid var(--border);}
h4.sub,h5.sub{font-size:12.5px;text-transform:uppercase;letter-spacing:.07em;color:var(--accent-strong);margin:20px 0 2px;font-weight:700;}
p{margin:9px 0;color:var(--ink);}
p.note-em{color:var(--ink3);font-style:italic;font-size:13.5px;border-top:1px solid var(--border);padding-top:12px;margin-top:20px;}
.doc-ref{color:var(--ink2);border-bottom:1px dotted var(--border-strong);}
a{color:var(--accent);text-decoration:none;}a:hover{text-decoration:underline;}
strong{font-weight:680;color:var(--ink);}
code{font-family:"SF Mono",ui-monospace,"JetBrains Mono",Menlo,Consolas,monospace;font-size:.9em;background:var(--code-bg);padding:1.5px 5px;border-radius:4px;color:var(--ink);}
pre.formula{background:var(--code-bg);border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:8px;padding:14px 16px;overflow-x:auto;margin:14px 0;}
pre.formula code{background:none;padding:0;font-size:13.5px;line-height:1.6;white-space:pre;color:var(--ink);}
ul,ol{margin:9px 0;padding-left:22px;}li{margin:4px 0;}
blockquote{margin:14px 0;padding:10px 16px;background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--border-strong);border-radius:6px;color:var(--ink2);font-size:13.5px;line-height:1.6;}
blockquote strong{color:var(--ink);}
hr{border:none;border-top:1px solid var(--border);margin:22px 0;}
section.paper>hr:last-of-type{display:none;}
.tbl-wrap{overflow-x:auto;margin:14px 0;border:1px solid var(--border);border-radius:8px;}
table{border-collapse:collapse;width:100%;font-size:13.5px;}
thead th{background:var(--sidebar);color:var(--ink);text-align:left;font-weight:670;padding:9px 12px;border-bottom:1.5px solid var(--border-strong);white-space:nowrap;letter-spacing:-.01em;}
tbody td{padding:8px 12px;border-bottom:1px solid var(--border);color:var(--ink);vertical-align:top;}
tbody tr:last-child td{border-bottom:none;}
tbody tr:nth-child(even){background:color-mix(in srgb,var(--sidebar) 45%,transparent);}
@media (max-width:860px){.wrap{grid-template-columns:1fr;}aside{position:static;height:auto;border-right:none;border-bottom:1px solid var(--border);}main{padding:0 20px 80px;}header.top h1{font-size:24px;}.toolbar{position:static;justify-content:flex-end;padding:10px 16px 0;}}
@media print{.toolbar,aside{display:none;}.wrap{display:block;max-width:none;}main{padding:0;}
body{font-size:11pt;background:#fff;color:#000;}header.top{border-color:#000;}
section.paper{border-bottom:none;}h2.paper-title{page-break-before:always;page-break-after:avoid;}
section#sec-00-index h2.paper-title:first-of-type{page-break-before:avoid;}
h3.item-title,h4.sub{page-break-after:avoid;}pre.formula,.tbl-wrap,table,blockquote{page-break-inside:avoid;}
a{color:#000;text-decoration:none;}.banner{border:1px solid #000;background:#fff;}}
"""

BODY = f"""<div class="toolbar"><button onclick="window.print()" title="브라우저 인쇄에서 'PDF로 저장' 선택">📄 PDF로 저장 · 인쇄</button></div>
<div class="wrap">
<aside>
  <div class="brand">임상 알고리즘 검증 논문집<small>Medical Digital Twin · 의료진 검토용</small></div>
  {toc_nav}
</aside>
<main>
  <header class="top">
    <h1>임상 알고리즘 검증 논문집</h1>
    <p class="sub">메디컬 디지털 트윈이 산출하는 위험 점수·모델과 트윈 구성 — 초록·배경·방법(수식)·검증·구현·해석·한계·참고문헌</p>
    <div class="banner"><span aria-hidden>ⓘ</span>
      <span><b>참고용 임상 의사결정 지원(CDS)이며 진단이 아닙니다.</b> 모든 계수·컷오프는 원 논문·가이드라인에서 전사되었으며(날조 금지), 개별 임상 판단과 최신 가이드라인이 우선합니다. 우측 상단 <b>PDF로 저장</b>으로 인쇄·PDF 저장할 수 있습니다(목차 제외).</span>
    </div>
{''.join(sections)}
</main>
</div>"""

doc = ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
       "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
       "<title>임상 알고리즘 검증 논문집 · Medical Digital Twin</title>"
       f"<style>{STYLE}</style></head><body>{BODY}</body></html>")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(doc, encoding="utf-8")
print("wrote", OUT, len(doc), "bytes; sections:", len(sections), "toc:", len(toc))
