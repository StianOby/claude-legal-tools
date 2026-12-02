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

# ---------------------------------------------------------------- versions

manifest = json.loads((SKILL.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
check("VERSION = plugin.json", rg.VERSION, manifest["version"])
check("UA carries the version", rg.UA, f"regjeringen-skill/{manifest['version']} "
      "(+https://github.com/StianOby/claude-legal-tools)")
check("UA is not a browser or urllib UA", bool(re.match(r"(Mozilla|Python-urllib)/", rg.UA)), False)

print(f"{total - errors}/{total} passed")
sys.exit(1 if errors else 0)
