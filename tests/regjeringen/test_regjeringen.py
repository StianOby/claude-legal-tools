#!/usr/bin/env python3
"""Offline tests for scripts/regjeringen.py: citations and /id/ links,
rundskriv numbers, the reading-view converter (source-text rules), page
facts, printed page numbers, and the anti-crawling caps. The HTML is made up
in the shape of regjeringen.no's markup (probed 2026-12-01; names are
"Person A" …). No network.
Run: python tests/regjeringen/test_regjeringen.py
"""

import argparse
import contextlib
import io
import json
import re
import sys
import tempfile
import urllib.error
from email.message import Message
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "plugins" / "regjeringen" / "skills" / "regjeringen"
sys.path.insert(0, str(SKILL / "scripts"))
import regjeringen as rg  # noqa: E402

errors = 0
total = 0


def check(name, got, want):
    global errors, total
    total += 1
    if got != want:
        errors += 1
        print(f"FAIL {name}:\n  got  {got!r}\n  want {want!r}")


def exits(name, fn, code):
    global errors, total
    total += 1
    try:
        fn()
    except SystemExit as e:
        if e.code == code:
            return
        errors += 1
        print(f"FAIL {name}: exit {e.code}, want {code}")
        return
    errors += 1
    print(f"FAIL {name}: no exit, want {code}")


# ---------------------------------------------------------------- citations

ID = rg.BASE + "/id/"
for ref, link in [
    ("Prop. 171 L (2012–2013)", ID + "PRP201220130171000DDDEPIS"),
    ("Prop. 171 L (2012-13)", ID + "PRP201220130171000DDDEPIS"),
    ("Prop. 100 LS (2024–2025)", ID + "PRP202420250100000DDDEPIS"),
    ("Prop. 1 LS (2024-2025)", ID + "PRP202420250001LS0DDDEPIS"),
    ("Meld. St. 1 (2024–2025)", ID + "STM202420250001000DDDEPIS"),
    ("St.meld. nr. 42 (1999-2000)", ID + "STM199920000042000DDDEPIS"),
    ("Ot.prp. nr. 3 (1998-99)", ID + "OTP199819990003000DDDEPIS"),
    ("Ot.prp.nr.3 (1998–1999)", ID + "OTP199819990003000DDDEPIS"),
    ("St.prp. nr. 9 (1996-97)", ID + "STP199619970009000DDDEPIS"),
    ("NOU 2023: 1", ID + "NOU202320230001000DDDEPIS"),
    ("NOU 1991:1", ID + "NOU199119910001000DDDEPIS"),
]:
    check(f"gov_ref({ref!r}).link", (rg.gov_ref(ref) or {}).get("link"), link)
check("cite form", rg.gov_ref("Prop. 171 L (2012-13)")["cite"], "Prop. 171 L (2012–2013)")
check("Prop. 1 S is per ministry", rg.gov_ref("Prop. 1 S (2024-2025)").get("budget"), "Prop. 1 S (2024–2025)")
check("St.prp. nr. 1 is per ministry", rg.gov_ref("St.prp. nr. 1 (2003-2004)").get("budget"),
      "St.prp. nr. 1 (2003-2004)")
check("bad session", rg.gov_ref("Prop. 5 L (2012-2015)"), None)
check("not a gov doc", rg.gov_ref("Innst. 106 L (2024-2025)"), None)
check("Prop. letter differs", rg.prop_letter_note("Prop. 70 S (2023–2024)", "Prop. 70 LS (2023–2024)"),
      "NOTE: Prop. 70 (2023–2024) is Prop. 70 LS, not S: the page shown is LS.")
check("Prop. letter same", rg.prop_letter_note("Prop. 70 LS (2023–2024)", "Prop. 70 LS (2023–2024)"), None)
check("Prop. no letter asked", rg.prop_letter_note("Prop. 70 (2023–2024)", "Prop. 70 LS (2023–2024)"), None)
check("not a Prop.", rg.prop_letter_note("NOU 2023: 1", "NOU 2023: 1"), None)
check("encode_session", rg.encode_session("(1999/2000)"), "19992000")

# ---------------------------------------------------------------- rundskriv

for raw, key in [("GI-08/2026", ("GI", 8, 2026)), ("H-25/92", ("H", 25, 1992)),
                 ("G-42/00", ("G", 42, 2000)), ("F-01-26", ("F", 1, 2026)),
                 ("KSF 2/2003", ("KSF", 2, 2003)), ("AI-4/2026", ("AI", 4, 2026)),
                 ("R-112", ("R", 112, None))]:
    check(f"rundskriv_key({raw})", rg.rundskriv_key(raw), key)
check("rundskriv_key(text)", rg.rundskriv_key("adopsjon"), None)
check("keys in a title", rg.rundskriv_keys_in("Instruks AI-4/2026 Avklaring av praksis"), [("AI", 4, 2026)])
check("keys: printed long year", rg.rundskriv_keys_in("Rundskriv G - 42/2000"), [("G", 42, 2000)])
check("same: leading zero", rg.same_rundskriv(("GI", 8, 2026), ("GI", 8, 2026)), True)
check("same: other year", rg.same_rundskriv(("GI", 8, 2026), ("GI", 8, 2008)), False)
check("same: no year", rg.same_rundskriv(("G", 5, None), ("G", 5, 2025)), True)

# ---------------------------------------------------------------- converter

CHAPTER = """
<div class="longdoc-paging longdoc-mobile"><a href="?ch=2">Neste kapittel</a></div>
<div class="longdoc-content" data-longdoc-content data-longdoc-nav-item-current="2">
<div id="kap3" data-longdoc-section>
<h1 class="K-DEL-KAPITTEL">3 Gjeldende rett</h1>
</div>
<div id="kap3-1" data-longdoc-section>
<h2 class="K-DEL-SEKSJON">3.1 Generelt</h2>
<p id="kap3-1-p1">Det s&#xE5;kalte  <i>presumsjonsprinsipp</i> f&#xF8;rer til&nbsp;noe.<span class="K-NOTE-FOTNOTE krnl_footnote"><a id="fn1_doc" href="#fn1" data-footnote="true">1</a></span> Se <b>NOU 1993: 18</b>.</p>
<h2 class="K-TIT-MUTIT">Bakgrunn </h2>
<p>Tekst m<sup>2</sup> og 10<sup>-1</sup>.</p>
<ul class="krnl_list_line"><li><p>1.\tLoven gjelder fra den tid Kongen bestemmer.</p></li></ul>
<ul class="krnl_list_lower-alpha-parenthesis"><li><p>f&#xF8;rste</p></li><li><p>andre</p></li></ul>
<ul class="krnl_list_none"><li class="K-OPPRAMS"><p>Organisasjon A</p></li></ul>
<ul class="krnl_list_decimal"><li><p>en</p></li><li><p>to</p></li></ul>
<section class="K-RAMME krnl_frame"><h2 class="K-TIT-RAMME">Boks 3.1 Begreper </h2><p>Med pr&#xF8;ver forst&#xE5;r utvalget</p></section>
<div class="K-TBL"><table class="K-TABLE"><thead><tr><th><p>Trinn</p></th><th><p>Pr&#xF8;ve</p></th></tr></thead>
<tbody><tr><td class="TOP"><p>1.</p></td><td class="TOP"><p>Lesing<br>og regning</p></td></tr></tbody></table></div>
</div>
<div id="kap3-1-1" data-longdoc-section>
<h3 class="K-DEL-SUBSEK1">3.1.1 Underpunkt</h3>
<p><i class="L-LOVENDRING">Departementet </i>skal <i>s&#xF8;kerne</i><i>f&#xF8;r</i> gis<i>. Slutt.</i></p>
</div>
<div id="kap3-2" data-longdoc-section>
<h2 class="K-DEL-SEKSJON">3.2 Neste</h2>
<p>Annet.<span class="krnl_footnote"><a href="#fn2" data-footnote="true">2</a></span></p>
</div>
<div id="kap3-footnote" class="footnotecontainer" data-longdoc-section>
<h2 class="K-DEL-KAPITTEL">Fotnoter</h2>
<div id="fn1"><div data-footnote-text><span class="footnote_wrap">
<a href="#fn1_doc" class="footnoteitem" aria-label="Fotnote 1">1</a></span>
<p>Person A, <i>Tittel</i> (2001).</p></div></div>
<div id="fn2"><div data-footnote-text><span class="footnote_wrap">
<a href="#fn2_doc" class="footnoteitem" aria-label="Fotnote 2">2</a></span>
<p>Person B (2002).</p></div></div>
</div>
</div>
<div class="chapter-nav">nav</div>
"""
PAGE = "<html><body><main>" + CHAPTER + "</main></body></html>"
region = rg.content_region(PAGE)
text = rg.to_text(region)
lines = text.split("\n\n")
check("chapter heading", lines[0], "# 3 Gjeldende rett")
check("section heading", lines[1], "## 3.1 Generelt")
check("paragraph: collapse, nbsp, italic, fn, bold", lines[2],
      "Det såkalte *presumsjonsprinsipp* fører til noe.[fn 1] Se **NOU 1993: 18**.")
check("unnumbered heading one level down", lines[3], "### Bakgrunn")
check("superscript", lines[4], "Tekst m² og 10⁻¹.")
check("list_line draws '- ' (number typed in text)", lines[5], "- 1. Loven gjelder fra den tid Kongen bestemmer.")
check("lower-alpha-parenthesis", lines[6:8], ["a) første", "b) andre"])
check("list_none", lines[8], "Organisasjon A")
check("decimal ul", lines[9:11], ["1. en", "2. to"])
check("box heading", lines[11], "### Boks 3.1 Begreper")
check("table header", lines[13], "Trinn | Prøve")
check("table row, br in cell", lines[14], "1. | Lesing og regning")
check("subsection", lines[15], "### 3.1.1 Underpunkt")
check("adjacent italics merge; space outside", lines[16], "*Departementet* skal *søkernefør* gis*. Slutt.*")
check("footnote heading", "# Fotnoter" in lines, True)
check("footnote label on the note's line", "[fn 1] Person A, *Tittel* (2001)." in lines, True)
check("no paging text", "Neste kapittel" in text, False)

sec = rg.to_text(rg.section_divs(region, "kap3-1"))
check("section: own and subsections", [l for l in sec.split("\n\n") if l.startswith("#")],
      ["## 3.1 Generelt", "### Bakgrunn", "### Boks 3.1 Begreper", "### 3.1.1 Underpunkt"])
check("section: not the next section", "3.2 Neste" in sec, False)
notes = rg.footnotes_for(region, sec)
check("section footnotes: only those cited", ("[fn 1] Person A" in notes, "[fn 2]" in notes), (True, False))

# A single page (rundskriv, old layout): the article body.
ARTICLE = """<main><div class="article-body"><div class="download-container-wrapper"><button>Last ned</button>
<a href="/x.pdf">Dokumentet</a></div><div class="O-PUBLIKASJON"><title></title>
<h3 class="O-TIT-SEKSJON LEFT"><span class="O-text">1 Innledning</span></h3><p class="A LEFT">Den nye
loven.</p></div></div></main>"""
check("article body", rg.to_text(rg.content_region(ARTICLE)), "# 1 Innledning\n\nDen nye loven.")

# ---------------------------------------------------------------- page facts

FRONT = """<html><head>
<meta name="unik_id" content="PRP201220130171000DDDEPIS">
<meta name="DC.Title" content="Prop. 171 L (2012&#x2013;2013) - Endringer i adopsjonsloven mv.">
<meta name="DC.Creator" content="Barne-, likestillings- og inkluderingsdepartementet">
<meta name="DC.Date" content="2013-05-31"><meta name="DC.Type" content="Proposisjon">
</head><body><main><div class="mainContentArea longdoc"><header class="article-header">
<h1>Prop. 171 L (2012&#x2013;2013)</h1><h3>Forel&#xF8;pig utgave</h3></header>
<div class="article-info"><p>Proposisjon til Stortinget (forslag til lovvedtak)</p>
<p>Tilr&#xE5;ding fra departementet 31. mai 2013.</p></div>
<p><a href="/no/dokumenter/prop-171-l-20122013/id728365/?ch=1" class="btn-cta">Les dokumentet</a></p>
<ul class="longdoc-download-list"><li><a title="Til bruk i Acrobat reader" href="/contentassets/abc/no/pdfs/prp201220130171000dddpdfs.pdf"> Dokumentet i pdf-format (504 kb)</a></li>
<li><a href="/contentassets/abc/no/rett/rettebrev11112024.pdf">Rettebrev 11.11.2024</a></li></ul>
<a href="https://www.stortinget.no/id/PRP/171/20122013/000">F&#xF8;lg proposisjonen p&#xE5; Stortinget</a>
<aside><div class="article-related"><h2>Relatert</h2><ul><li><a href="/no/dokumenter/nou-2009-21/id579104/">NOU 2009: 21 - Adopsjon</a></li></ul></div></aside>
</div></main></body></html>"""
f = rg.front_facts(FRONT, "https://www.regjeringen.no/no/dokumenter/prop-171-l-20122013/id728365/")
check("title", f["title"], "Prop. 171 L (2012–2013) - Endringer i adopsjonsloven mv.")
check("ministry as at the time", f["ministry"], "Barne-, likestillings- og inkluderingsdepartementet")
check("preliminary", f["preliminary"], True)
check("info", f["info"][0], "Proposisjon til Stortinget (forslag til lovvedtak)")
check("files: title before href", [u.rsplit("/", 1)[1] for _, u in f["files"]],
      ["prp201220130171000dddpdfs.pdf", "rettebrev11112024.pdf"])
check("main pdf by id", rg.main_pdf(f["files"], f["id"])[1].endswith("dddpdfs.pdf"), True)
check("storting link", f["storting"], ["https://www.stortinget.no/id/PRP/171/20122013/000"])
check("related", f["related"], [("NOU 2009: 21 - Adopsjon", "https://www.regjeringen.no/no/dokumenter/nou-2009-21/id579104/")])
check("longdoc", f["longdoc"], True)
check("header notes preliminary", any("Foreløpig utgave" in x for x in rg.header_lines(f)), True)

RUNDSKRIV = """<main><div class="article-info"><p><span class="type">Rundskriv |</span>
<span class="date">Dato: 17.10.2003</span></p><p>Mottaker:</p><ul><li>Fylkesmennene</li><li>Kommunene</li></ul>
<p><span>Nr:</span>
H-25/92
<br><span>V&#xE5;r referanse:</span>
93/480</p><p>Opprinnelig utgitt av: Kommunal- og regionaldepartementet</p>
</div><div class="article-body"></div></main>"""
r = rg.rundskriv_fields(RUNDSKRIV)
check("rundskriv Nr", r.get("Nr"), "H-25/92")
check("rundskriv ref", r.get("Vår referanse"), "93/480")
check("rundskriv Mottaker", r.get("Mottaker"), "Fylkesmennene; Kommunene")
check("rundskriv original ministry", r.get("Opprinnelig utgitt av"), "Kommunal- og regionaldepartementet")

# The rundskriv's own date, not the web date (comparison test C5).
PDF1 = "Rundskriv\nTil berørte\nNr. Vår ref Dato\nG-05/2025 25/7296 18.12.2025\nI. 1. Timesatsen"
check("own date: on the number's line (PDF)", rg.rundskriv_own_date(PDF1, "G-05/2025"), "18.12.2025")
HTML1 = "Nr. | Vår ref | Dato\nH-25/92 Revidert versjon av rundskriv H-25/92, datert 23.12.92 | 93/480 | 01.06.1993"
check("own date: table row (HTML)", rg.rundskriv_own_date(HTML1, "H-25/92"), "01.06.1993")
check("own date: Dato field", rg.rundskriv_own_date("Brev\nDato: 3. 2. 2021\nTekst", "X-1/21"), "3.2.2021")
check("own date: none", rg.rundskriv_own_date("1. Innledning\nTekst uten dato.", "AI-4/2026"), None)
fr = {"title": "G-05/2025 - Ny salærsats", "h1": "G-05/2025 - Ny salærsats", "type": "Rundskriv", "id": "",
      "ministry": "JD", "date": "2025-12-19", "url": "u", "preliminary": False,
      "rundskriv": {"Nr": "G-05/2025"}}
hl = rg.header_lines(fr, None, PDF1)
check("header: web date labelled", "date: 2025-12-19 (when it was put on regjeringen.no)" in hl, True)
check("header: own date to cite", "date in the rundskriv itself: 18.12.2025: cite this date" in hl, True)
check("header: no own date → NOTE", any(x.startswith("NOTE: regjeringen.no's date") for x in rg.header_lines(fr, None, "x")), True)
check("header: not a rundskriv → plain date", "date: 2013-05-31" in rg.header_lines(f), True)

TOC = """<a title="Åpne 11 Øk" href="/no/dokumenter/x/id1/?ch=11" data-longdoc-hash="#kap11">11 Økonomiske
 konsekvenser</a><a title="Åpne 11.3.2 S" href="/no/dokumenter/x/id1/?ch=11#kap11-3-2" data-longdoc-hash="#kap11-3-2">11.3.2 Samboere og adopsjon</a>"""
check("toc", rg.toc_of(TOC), [(11, "", "11 Økonomiske konsekvenser"), (11, "kap11-3-2", "11.3.2 Samboere og adopsjon")])
check("depth", (rg.depth_of("11.3.2 Samboere"), rg.depth_of("Tilråding")), (3, 1))

# Meld. St. 1 (2024–2025)'s files (Cowork test R8): the original edition
# and the correction letter are never the main PDF; --file counts as doc.
FILES = [("Dokumentet i PDF format", "https://x/no/pdfs/stm202420250001000dddpdfs.pdf"),
         ("Dokumentet i EPUB format", "https://x/no/epub/stm202420250001000dddepub.epub"),
         ("Dokumentet i Word format", "https://x/no/docx/stm202420250001000ddddocx.docx"),
         ("Opprinnelig utgave", "https://x/no/opri/stm202420250001000dddopri.pdf"),
         ("Rettebrev 11.11.2024", "https://x/no/rett/rettebrev11112024.pdf")]
check("main pdf: not the original edition", rg.main_pdf(FILES[3:4] + FILES[:1], "STM202420250001000DDDEPIS")[1],
      FILES[0][1])
check("main pdf: only a rettebrev → it", rg.main_pdf(FILES[4:], "")[1], FILES[4][1])
check("is_original / is_rettebrev", (rg.is_original(FILES[3][1]), rg.is_rettebrev(FILES[4][1])), (True, True))
ff = {"files": FILES, "id": "STM202420250001000DDDEPIS", "title": "", "h1": "", "type": "Stortingsmelding",
      "ministry": "", "date": "", "url": "", "preliminary": False}
check("--file 5 is the rettebrev (doc numbering)", rg.pick_pdf(ff, 5)[0][1], FILES[4][1])
exits("--file 2 is the EPUB → refused", lambda: rg.pick_pdf(ff, 2), "--file 2 is not a PDF "
      "(Dokumentet i EPUB format); doc REF lists the files")

# Long text goes to the run directory, never the user's folder unasked.
_out = io.StringIO()
_old, sys.stdout = sys.stdout, _out
try:
    rg.deliver("x" * (rg.INLINE_LIMIT + 1), "t_long", None, "head")
finally:
    sys.stdout = _old
_long = rg.SCRIPTS.parent / "out" / "t_long.md"
check("long text → <dir>/out", _long.exists() and str(_long) in _out.getvalue(), True)
_long.unlink(missing_ok=True)
try:
    _long.parent.rmdir()
except OSError:
    pass

# The exit code is printed when it is not 0 (device_bash shows none).
_err = io.StringIO()
_old, sys.stderr = sys.stderr, _err
_argv = sys.argv
sys.argv = ["regjeringen.py", "search", "x", "--page", str(rg.MAX_SEARCH_PAGE + 1)]
try:
    code = rg.run()
finally:
    sys.stderr, sys.argv = _old, _argv
check("run() returns the code", code, 4)
check("run() prints EXIT n last", _err.getvalue().rstrip().splitlines()[-1], "EXIT 4")

# ---------------------------------------------------------------- PDF pages

pages = ["Prop. 171 L\nForside", "2 Prop. 171 L\ntekst", "2012–2013 Prop. 171 L 3\ntekst", "4 Prop. 171 L\ntekst"]
check("printed = position", rg.printed_numbers(pages, (2012, 2013))[0], 1)
check("page_range", rg.page_range("33-35"), (33, 35))
F = {"type": "NOU", "id": "NOU199919990002000DDDEPIS"}
two_col, one_col = ["x" * 48 + "\n" + ("y" * 47 + "\n") * 40] * 8, [("x" * 76 + "\n") * 40] * 8
check("web edition by path", rg.web_edition("/no/pdfa/nou199919990002000dddpdfa.pdf", [], F), True)
check("printed layout by path", rg.web_edition("/no/pdfs/a.pdf", two_col, F), False)
check("web edition by line length", rg.web_edition("/x.pdf", one_col, F), True)
check("line length: not after 2003", rg.web_edition("/x.pdf", one_col, {"type": "NOU", "id": "NOU202320230001000DDDEPIS"}), False)
check("line length: not a rundskriv", rg.web_edition("/x.pdf", one_col, {"type": "Rundskriv", "id": ""}), False)
shift = [f"NOU {i + 1 + (i >= 10)}\ntekst" for i in range(18)] + ["uten tall"]
check("numbers that shift midway", [n for n, _ in rg.page_labels(shift, *rg.printed_numbers(shift))],
      list(range(1, 11)) + list(range(12, 21)))
check("last page: not confirmed", rg.page_labels(shift, *rg.printed_numbers(shift))[-1][1], False)
check("glyph names", rg.unreadable("/G31/G32" * 20), True)
check("session without parentheses", rg.gov_ref("Prop 171 L 2012-2013")["cite"], "Prop. 171 L (2012–2013)")
check("NOU 2023 nr. 1", rg.gov_ref("NOU 2023 nr. 1")["cite"], "NOU 2023: 1")
check("session missing", "session is missing" in rg.session_problem("Prop. 171 L"), True)
total += 1
try:
    rg.page_range("35-33")
    errors += 1
    print("FAIL page_range bad: accepted")
except SystemExit:
    pass

# ---------------------------------------------------------------- caps and blocks


class FakeResp(io.BytesIO):
    def geturl(self):
        return rg.BASE + "/x"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


calls = []
rg.GAP = 0
rg.urllib.request.urlopen = lambda req, timeout=60: (calls.append(req.full_url), FakeResp(b"ok"))[1]
rg._state["count"] = rg.MAX_REQUESTS - 1
check("fetch below the cap", rg.fetch("/a")[0], "ok")
check("UA sent", calls and True, True)
exits("fetch at the cap → 4", lambda: rg.fetch("/b"), 4)
rg._state["count"] = 0
exits("search page beyond the cap → 4", lambda: rg.search_page("x", "all", rg.MAX_SEARCH_PAGE + 1), 4)


def cf(req, timeout=60):
    h = Message()
    h["cf-mitigated"] = "challenge"
    raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", h, io.BytesIO(b"<title>Just a moment...</title>"))


rg.urllib.request.urlopen = cf
exits("Cloudflare challenge → 6", lambda: rg.fetch("/c"), 6)


def nf(req, timeout=60):
    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", Message(), io.BytesIO(b""))


rg.urllib.request.urlopen = nf
total += 1
try:
    rg.fetch("/d")
    errors += 1
    print("FAIL 404 → NotFound: no exception")
except rg.NotFound:
    pass

# the end of a year's NOU series
_fetch = rg.fetch


def series(last, gap=()):
    def f(url, binary=False, tries=3):
        n = int(re.search(r"NOU\d{8}(\d{4})", url)[1])
        if n > last or n in gap:
            raise rg.NotFound(url)
        return "", url
    return f


rg.fetch = series(26)
check("NOU beyond the series", "the last NOU of 2019 there is NOU 2019: 26, so there is no NOU 2019: 31" in rg.nou_series("NOU 2019: 31"), True)
check("NOU far beyond it", "NOU 2019: 26" in rg.nou_series("NOU 2019: 900"), True)
check("NOU one beyond it", "NOU 2019: 26" in rg.nou_series("NOU 2019: 27"), True)
check("an old NOU: nothing is claimed", rg.nou_series("NOU 1994: 90"), "")
check("the year is not over", "not closed" in rg.nou_series(f"NOU {__import__('time').localtime().tm_year}: 90"), True)
rg.fetch = series(26, gap=(12,))
check("a hole in the series is not its end", "BEYOND" in rg.nou_series("NOU 2019: 12"), False)
rg.fetch = _fetch

# ---------------------------------------------------------------- Zotero

check("Ot.meld. citation", rg.gov_ref("Ot.meld. nr. 1 (2006-2007)"),
      {"cite": "Ot.meld. nr. 1 (2006–2007)", "link": ID + "OTM200620070001000DDDEPIS"})


def gov_page(h1, kind, creator, date, header, info, files):
    """A made-up front page in regjeringen.no's shape (probed 2026-12-02)."""
    links = "".join(f'<a href="{u}">{t}</a>' for t, u in files)
    return (f'<html><head><meta name="unik_id" content="X1" />'
            f'<meta name="DC.Title" content="{h1} - Tittel" /><meta name="DC.Type" content="{kind}" />'
            f'<meta name="DC.Creator" content="{creator}" /><meta name="DC.Date" content="{date}" />'
            f'<meta name="authorshortname" content="jd" /></head><body><main>'
            f'<header class="article-header"><h1>{h1}</h1>{header}</header>'
            f'<div class="article-info">{"".join(f"<p>{x}</p>" for x in info)}</div>'
            f'{links}</main></body></html>')


nou = gov_page("NOU 1997: 19", "NOU", "Justis- og politidepartementet", "1997-05-16",
               '<h2 class="subheader">Et bedre personvern&#xD;&#xA;</h2><h3>- forslag til lov</h3>',
               ["Utredning fra et utvalg oppnevnt ved kongelig resolusjon 6 oktober 1995.",
                "Avgitt til Justis- og politidepartementet 27 mai 1997"],
               [("Dokumentet i pdf-format", "/contentassets/a/no/pdfa/nou199719970019000dddpdfa.pdf")])
check("header titles", rg.header_titles(nou), ("Et bedre personvern", "forslag til lov"))
budget_ls = gov_page("Prop. 1 LS (2024&#x2013;2025)", "Proposisjon", "Finansdepartementet", "2024-10-07",
                     '<h2 class="subheader">For budsjett&#xE5;ret 2025 &#x2014; Skatter og avgifter 2025</h2>',
                     [], [])
check("budget label dropped", rg.header_titles(budget_ls), ("Skatter og avgifter 2025", ""))
budget_s = gov_page("Prop. 1 S (2024&#x2013;2025)", "Proposisjon", "Utenriksdepartementet", "2024-10-07",
                    '<h2 class="subheader">For budsjett&#xE5;ret 2025 under Utenriksdepartementet</h2>'
                    '<h3>Utgiftskapitler: 100&#x2013;179</h3>', [], [])
check("ministry budget title kept", rg.header_titles(budget_s),
      ("For budsjettåret 2025 under Utenriksdepartementet", "Utgiftskapitler: 100–179"))
prop = gov_page("Ot.prp. nr. 3 (1998-99)", "Proposisjon", "Justis- og politidepartementet", "1998-10-01",
                '<h2 class="subheader">Om lov om  styrking</h2>',
                ["Tilråding fra Justis- og politidepartementet av 9. oktober 1998, godkjent i statsråd samme dag."],
                [])


def run_zotero(page, tmp):
    real = rg.fetch
    rg.fetch = lambda url, binary=False, tries=3: ((b"%PDF-1.4 fake" if binary else page),
                                                   rg.BASE + "/no/dokumenter/x/id1/")
    out = Path(tempfile.mkdtemp()) / tmp
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = rg.cmd_zotero(argparse.Namespace(ref=rg.BASE + "/no/dokumenter/x/id1/", out=str(out)))
    finally:
        rg.fetch = real
    files = sorted(p.name for p in out.iterdir())
    js = json.loads(next(out.glob("*.zotero.json")).read_text(encoding="utf-8"))
    return code, files, js, buf.getvalue()


code, files, js, printed = run_zotero(nou, "nou")
check("NOU: exit 0", code, 0)
check("NOU: files", files, ["NOU_1997_19.pdf", "NOU_1997_19.rdf", "NOU_1997_19.zotero.json"])
check("NOU: item as in the library", js["items"][0],
      {"itemType": "bill", "title": "Et bedre personvern – forslag til lov", "code": "NOU",
       "billNumber": "19", "date": "1997-05-27", "url": rg.BASE + "/id/X1",
       "shortTitle": "Et bedre personvern", "language": "no"})
check("NOU: PDF url for Zoteus", js["pdf"]["url"],
      rg.BASE + "/contentassets/a/no/pdfa/nou199719970019000dddpdfa.pdf")
check("NOU: no sponsor, said so", "sponsor: (none" in printed, True)

code, files, js, printed = run_zotero(prop, "prop")
check("Ot.prp.: item as in the library", js["items"][0],
      {"itemType": "bill", "title": "Om lov om styrking",
       "creators": [{"creatorType": "sponsor", "name": "Justis- og politidepartementet"}],
       "code": "Ot.prp. nr.", "billNumber": "3", "legislativeBody": "Odelstinget",
       "session": "1998–1999", "date": "1998-10-09", "url": rg.BASE + "/id/X1", "language": "no"})
check("Ot.prp.: no PDF → notice", "PDF NOT ATTACHED" in printed, True)
check("Ot.prp.: no PDF file", files, ["Ot_prp_nr_3_1998-99.rdf", "Ot_prp_nr_3_1998-99.zotero.json"])

rund = gov_page("G-05/2025", "Rundskriv", "Kommunal- og distriktsdepartementet", "2025-01-01", "", [], [])
real_fetch = rg.fetch
rg.fetch = lambda url, binary=False, tries=3: (rund, rg.BASE + "/no/dokumenter/r/id2/")
with contextlib.redirect_stderr(io.StringIO()):
    check("rundskriv → exit 2", rg.cmd_zotero(argparse.Namespace(ref=rg.BASE + "/no/dokumenter/r/id2/", out=".")), 2)
rg.fetch = real_fetch

# ---------------------------------------------------------------- hearings
# Markup as probed 2026-12-02 (docs/regjeringen.md, "Høringer"); respondents
# are made up ("Person A" for a private respondent).

for raw, want in [("høring 17/4200", "17/4200"), ("Vår ref.: 17/4200 ES ØMO/bj", "17/4200"),
                  ("25/4381", "25/4381"), ("Høringen 2017/1234", "2017/1234"),
                  ("ref. 19/1234-5", "19/1234-5"), ("H-25/92", None), ("G-05/2025", None),
                  ("NOU 2023: 1", None), ("Prop. 171 L (2012–2013)", None)]:
    check(f"hearing_refnum({raw!r})", rg.hearing_refnum(raw), want)

LIST_HTML = """<li class="listItem"> <h2 class="title"> <a href="/no/dokumenter/horing-x/id3195315/"
 data-nav=searchResultItem > H&#xF8;ring - endringer i jernbaneloven </a> </h2> <div class="info">
 <span class="date">02.12.2026</span> <span class="type">H&#xF8;ring</span>
 <span class="department">Samferdselsdepartementet</span> </div> <p class="excerpts">Forslag.</p>
 <p class="event-details"> <span class="event-details">H&#xF8;ringsfrist: 13.01.2027</span>
 <span class="event-details-open">Status: P&#xE5; h&#xF8;ring</span> </p> </li>
 <p>42 treff</p>"""
cnt, hits = rg.parse_list(LIST_HTML)
check("hearing list: count", cnt, 42)
check("hearing list: deadline", hits[0]["deadline"], "13.01.2027")
check("hearing list: status", hits[0]["status"], "På høring")
check("hearing list: title", hits[0]["title"], "Høring - endringer i jernbaneloven")


def hearing_page(h1, date, meta, body, extra="", ministry="Justis- og beredskapsdepartementet"):
    return f"""<html><head><meta name="DC.Title" content="{h1}" /><meta name="DC.Type" content="Horing" />
<meta name="DC.Creator" content="{ministry}" /><meta name="DC.Date" content="{date}" /></head><body>
<main id="mainContent"><header class="article-header"><h1>{h1}</h1></header>
<div class="article-info"><p><span class="type">Høring</span> | <span class="date">Dato: x</span></p></div>
<div class="article-body"><div class="horing-meta content-row">{meta}</div>{body}</div>{extra}
</main></body></html>"""


NEW = hearing_page(
    "Høring om utkast til ny lov", "2017-07-06",
    "<p><strong>Status:</strong> Ferdigbehandlet</p> <p><strong>H&#xF8;ringsfrist:</strong> 16.10.2017</p>",
    """<div class="factbox"><h2 class="factbox-title"><button><span class="factbox-title-text">Resultat av
 høringen</span></button></h2><div id="horingsresultat" class="factbox-content"><ul class="link-list"><li>
 <a href="/no/dokumenter/prop.-56-ls-20172018/id2594627/">Prop. 56 LS (2017&#x2013;2018)</a></li></ul></div></div>
 <div id="horingsbrev" class="factbox-content"><div class="horing-ref"> Vår ref.: 17/4200 ES &#xD8;MO/bj </div>
 <p>Departementet sender på høring.</p></div>
 <div id="horingsnotat"><ul class="link-list"><li><a title="Høringsnotat.pdf"
 href="/contentassets/c9/horingsnotat.pdf">Høringsnotat.pdf</a></li></ul></div>
 <div class="factbox factbox-horinger"><ul class="link-list"><li><a href="/no/dokumenter/h/id2564300/?showSvar=true&consterm=&page=1&isFilterOpen=true"
 class="see-all-link">Se publiserte høringssvar</a></li></ul></div>""")
hf = rg.front_facts(NEW, rg.BASE + "/no/dokumenter/h/id2564300/")
check("hearing: facts recognised", "hearing" in hf, True)
check("hearing: status", hf["hearing"]["Status"], "Ferdigbehandlet")
check("hearing: deadline", hf["hearing"]["Høringsfrist"], "16.10.2017")
check("hearing: case number", hf["hearing"]["Vår ref."], "17/4200 ES ØMO/bj")
check("hearing: result", hf["hearing"]["result"],
      [("Prop. 56 LS (2017–2018)", rg.BASE + "/no/dokumenter/prop.-56-ls-20172018/id2594627/")])
check("hearing: responses linked", hf["hearing"]["responses"], True)
check("hearing: paper PDF", rg.main_pdf(hf["files"])[1], rg.BASE + "/contentassets/c9/horingsnotat.pdf")
check("hearing: not an attachment", rg.is_attachment_page(hf), False)
head = rg.header_lines(hf)
check("hearing header: type", "type: Høring" in head, True)
check("hearing header: case number", "case number (Vår ref.): 17/4200 ES ØMO/bj" in head, True)
check("hearing header: result", any(x.startswith("result of the hearing: Prop. 56 LS") for x in head), True)

OLD = hearing_page(
    "Høring - forslag til endring av revisorloven", "2001-12-21",
    "<p><strong>Status:</strong> Ferdigbehandlet</p>",
    """<p>Vedlagt følger kopi av <a href="/no/dokumenter/21122001-vedlegg-1-brev-fra-kredittilsyn/id94341/">Brev
 fra Kredittilsynet 5. desember 2001</a>.</p>""", ministry="Finansdepartementet")
OLD = OLD.replace('<div class="article-info">', '<p class="ingress">Høringsfrist: 22. mars 2002</p><div class="article-info">')
of = rg.front_facts(OLD, rg.BASE + "/no/dokumenter/horing-forslag/id94350/")
check("old hearing: deadline in prose", of["hearing"].get("Høringsfrist"), "22. mars 2002")
check("old hearing: no case number block", "Vår ref." in of["hearing"], False)
check("old hearing: attachment pages", of["hearing"]["attachment_pages"],
      [("Brev fra Kredittilsynet 5. desember 2001",
        rg.BASE + "/no/dokumenter/21122001-vedlegg-1-brev-fra-kredittilsyn/id94341/")])

ATT = hearing_page("21.12.2001 Vedlegg 1 Brev fra Kredittilsynet", "2001-12-21",
                   "<p><strong>Status:</strong> Ferdigbehandlet</p>", "<p>Brevet.</p>",
                   ministry="Finansdepartementet")
af = rg.front_facts(ATT, rg.BASE + "/no/dokumenter/21122001-vedlegg-1/id94341/")
check("attachment page recognised", rg.is_attachment_page(af), True)
seen_urls = []


def list_on_date(url, binary=False, tries=3):
    seen_urls.append(url)
    return ("""<li class="listItem"><h2 class="title"><a href="/no/dokumenter/horing-forslag/id94350/">Høring -
 forslag til endring av revisorloven</a></h2><div class="info"><span class="date">21.12.2001</span>
 <span class="type">Høring</span><span class="department">Finansdepartementet</span></div></li>
 <li class="listItem"><h2 class="title"><a href="/no/dokumenter/21122001-vedlegg-1/id94341/">21.12.2001 Vedlegg 1
 Brev fra Kredittilsynet</a></h2><div class="info"><span class="date">21.12.2001</span>
 <span class="type">Høring</span><span class="department">Finansdepartementet</span></div></li>
 <li class="listItem"><h2 class="title"><a href="/no/dokumenter/annen/id9/">Høring om noe annet</a></h2>
 <div class="info"><span class="date">21.12.2001</span><span class="type">Høring</span>
 <span class="department">Kulturdepartementet</span></div></li>""", url)


real_fetch = rg.fetch
rg.fetch = list_on_date
cands = rg.hearing_of_attachment(af)
rg.fetch = real_fetch
check("attachment → its hearing", [h["url"] for h in cands], [rg.BASE + "/no/dokumenter/horing-forslag/id94350/"])
check("attachment → date filter to = date + 1", "from=21.12.2001&to=22.12.2001" in seen_urls[0], True)

HURL = rg.BASE + "/no/dokumenter/h/id2564300/"
RESP = """<p class="count"> Viser 1-100 av 134 treff. </p>
<ul class="link-list" data-horingssvar-list><li id ='b912' data-instans=''><a href='?uid=b912' rel='nofollow'>Organisasjon A </a></li><li id ='c72d' data-instans='Privatperson'><a href='?uid=c72d' rel='nofollow'>Person A </a></li><li id ='Etat_B' data-instans='Ugrupperte svar'><a href='/contentassets/680f/etatb.pdf?uid=Etat_B' rel='nofollow'>Etat B (PDF, 333KB) </a></li><li id ='0d41' data-instans='Annen'><a href='?uid=0d41' rel='nofollow'>Forening C (uten merknader)</a></li></ul>"""
tot, rs = rg.parse_responses(RESP, HURL)
check("responses: total from 'Viser … av N'", tot, 134)
check("responses: names", [r["name"] for r in rs], ["Organisasjon A", "Person A", "Etat B", "Forening C (uten merknader)"])
check("responses: form link", rs[0]["url"], HURL + "?uid=b912")
check("responses: PDF link without ?uid", rs[2]["url"], rg.BASE + "/contentassets/680f/etatb.pdf")
check("responses: PDF kind and size", (rs[2]["kind"], rs[2]["size"]), ("pdf", "PDF, 333KB"))
check("responses: 'Ugrupperte svar' is no group", rs[2]["group"], "")
check("responses: group kept", rs[1]["group"], "Privatperson")
check("responses: uten merknader", rs[3]["no_comment"], True)
check("responses: no 'Viser' → count of items", rg.parse_responses(RESP.split("</p>", 1)[1], HURL)[0], 4)

FORM = """<main><header class="article-header"><h1>Høringssvar fra Organisasjon A</h1></header>
<div class="hearing-answer"><div class="article-ingress"><p> H&#xF8;ringsuttalelse fra Organisasjon A </p></div>
<p class="hearing-answer-timestamp"><b>Dato:</b> 16.10.2017</p><div> <strong>Svartype:</strong> Med merknad </div>
<div class="article-body"><p>Vi støtter <em>forslaget</em>.</p></div><h3>Vedlegg</h3><ul class="link-list">
<li><a href="/no/dokumenter/h/id2564300/Download/?vedleggId=eedc">uttalelse.pdf</a></li></ul></div></main>"""
fr = rg.form_response(FORM)
check("form response: date", fr["date"], "16.10.2017")
check("form response: type", fr["type"], "Med merknad")
check("form response: typed text keeps emphasis", fr["text"], "Vi støtter *forslaget*.")
check("form response: attachment", fr["files"], [("uttalelse.pdf", rg.BASE + "/no/dokumenter/h/id2564300/Download/?vedleggId=eedc")])
check("form response: ingress", fr["ingress"], "Høringsuttalelse fra Organisasjon A")

# --name picks one response, lists several, reports none; never reads more than one.
picked = []
real_list, real_read, real_load = rg.response_list, rg.read_response, rg.load
rg.load = lambda ref: (NEW, HURL, None, None)
rg.read_response = lambda r, url, a: picked.append(r["name"]) or 0
for name, listed, code, want in [
        ("Person A", ["Person A", "Person AB"], 0, ["Person A"]),       # exact wins
        ("Forening C", ["Forening C (uten merknader)"], 0, ["Forening C (uten merknader)"]),
        ("Organisasjon", ["Organisasjon A", "Organisasjon B"], 3, []),    # ambiguous
        ("Ingen", [], 2, [])]:
    picked.clear()
    rg.response_list = lambda url, n="", page=1, _l=listed: (len(_l), [
        {"name": x, "group": "", "url": HURL + "?uid=1", "kind": "form", "size": "", "no_comment": False} for x in _l])
    with contextlib.redirect_stdout(io.StringIO()):
        got = rg.cmd_responses(argparse.Namespace(ref=HURL, name=name, page=1, out=None))
    check(f"responses --name {name!r}: exit", got, code)
    check(f"responses --name {name!r}: read", picked, want)
rg.response_list, rg.read_response, rg.load = real_list, real_read, real_load

rg.fetch = lambda url, binary=False, tries=3: (NEW, HURL)
with contextlib.redirect_stderr(io.StringIO()):
    check("hearing → no Zotero item (exit 2)", rg.cmd_zotero(argparse.Namespace(ref=HURL, out=".")), 2)
rg.fetch = real_fetch
check("LISTS has the hearings list", rg.LISTS["horing"], "/no/dokument/hoyringar/id1763/")

# ---------------------------------------------------------------- versions

manifest = json.loads((SKILL.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
check("VERSION = plugin.json", rg.VERSION, manifest["version"])
check("UA carries the version", rg.UA, f"regjeringen-skill/{manifest['version']} "
      "(+https://github.com/StianOby/claude-legal-tools)")
check("UA is not a browser or urllib UA", bool(re.match(r"(Mozilla|Python-urllib)/", rg.UA)), False)

def _fn(n, body):
    return (f'<div id="fn{n}"><div data-footnote-text><span class="footnote_wrap"><a href="#fn{n}_doc" class="footnoteitem" '
            f'aria-label="Fotnote {n}">{n}</a></span>{body}</div></div>')


_region = ('<div class="footnotecontainer" data-longdoc-section>' + _fn(1, " EUT C 229.") + _fn(2, " EUT C 391.")
           + _fn(3, "<p>Difi 2017.</p><p>Se også rapporten.</p>") + "</div>")
check("notes without a <p> keep their own numbers", rg.footnotes_for(_region, "a[fn 1] b[fn 2]").split("\n\n")[1:], ["[fn 1] EUT C 229.", "[fn 2] EUT C 391."])
check("a note's second paragraph is kept", rg.footnotes_for(_region, "c[fn 3]").split("\n\n")[1:], ["[fn 3] Difi 2017.", "Se også rapporten."])
check("session 1999-00", rg.encode_session("(1999-00)"), "19992000")

check("a pinpoint after the citation", rg.gov_ref("Prop. 171 L (2012–2013) s. 33")["cite"], "Prop. 171 L (2012–2013)")
check("a volume", rg.gov_ref("NOU 2001: 32 B s. 645")["cite"], "NOU 2001: 32")
check("why it was refused", ["Tillegg" in rg.session_problem("Prop. 1 S Tillegg 1 (2024–2025)"), "four-digit" in rg.session_problem("T-1442/2021")], [True, True])
check("a replaced rundskriv's date is not this one's", rg.rundskriv_own_date("Rundskriv G-05/2025 erstatter rundskriv av 12.03.2010\nG-05/2025 18.12.2025", "G-05/2025"), "18.12.2025")
rg.parse_list("<p>Viser 41-44 av 44 treff.</p>")
check("the last page has no next", rg.LAST_SHOWN, {"to": 44})

print(f"{total - errors}/{total} passed")
sys.exit(1 if errors else 0)
