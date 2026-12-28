#!/usr/bin/env python3
"""Offline tests for scripts/stortinget.py: citation parsing, the reading-view
converter (source-text rules), printed page numbers in PDFs, and older
meetings' agenda-item pages. The HTML and page texts are made up in the
shape of stortinget.no's markup (names are "Person A" …).
Run: python tests/stortinget/test_stortinget.py
"""

import argparse
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "plugins" / "stortinget" / "skills" / "stortinget"
sys.path.insert(0, str(SKILL / "scripts"))
import stortinget as st  # noqa: E402

# The transcript count is kept between runs: never in the real file here.
_TMP = tempfile.TemporaryDirectory()
st.LEDGER = Path(_TMP.name) / "transcripts.json"

errors = 0
total = 0


def check(name, got, want):
    global errors, total
    total += 1
    if got != want:
        errors += 1
        print(f"FAIL {name}:\n  got  {got!r}\n  want {want!r}")


# ---------------------------------------------------------------- citations

PUB = st.PUB
REFS = [
    ("Innst. 106 L (2024-2025)", "inns-202425-106l",
     PUB + "Publikasjoner/Innstillinger/Stortinget/2024-2025/inns-202425-106l/"),
    ("Innst. 106 L (2024–2025)", "inns-202425-106l", None),
    ("Innst. 10 S (2012-2013)", "inns-201213-010", None),
    ("Innst. 253 (2016-2017)", "inns-201617-253", None),
    ("Innst. S. nr. 200 (1995-96)", "inns-199596-200",
     PUB + "Publikasjoner/Innstillinger/Stortinget/1995-1996/inns-199596-200/"),
    ("Innst. O. nr. 45 (2004-2005)", "inno-200405-045",
     PUB + "Publikasjoner/Innstillinger/Odelstinget/2004-2005/inno-200405-045/"),
    ("Budsjett-innst. S. nr. 6 (2001-2002)", "innb-200102-006",
     PUB + "Publikasjoner/Innstillinger/Budsjett/2001-2002/innb-200102-006/"),
    ("Dok. 8:12 (1999-2000)", "dok8-199900-012",
     PUB + "Publikasjoner/Representantforslag/1999-2000/dok8-199900-012/"),
    ("Dokument 8:5 S (2024-2025)", "dok8-202425-005s", None),
    ("Representantforslag 59 S (2016-2017)", "dok8-201617-059s", None),
    ("Dokument 12:2 (2003-2004)", "dok12-200304-002",
     PUB + "Publikasjoner/Grunnlovsforslag/2003-2004/dok12-200304-002/"),
    ("Grunnlovsforslag 31 (2023-2024)", "dok12-202324-031", None),
    ("Dokument nr. 4 (2001-2002)", "dok4-200102",
     PUB + "Publikasjoner/Dokumentserien/2001-2002/dok4-200102/"),
    ("Dokument 4:1 (2024-2025)", "dok4-202425-001", None),
    ("Lovvedtak 5 (2024-2025)", "vedtak-202425-005",
     PUB + "Vedtak/Beslutninger/Lovvedtak/2024-2025/vedtak-202425-005/"),
    ("Besl. O. nr. 51 (2006-2007)", "beso-200607-051",
     PUB + "Vedtak/Beslutninger/Odelstinget/2006-2007/beso-200607-051/"),
    # the case list's henvisning spells it out
    ("beslutning. O. nr. 51 (2006-2007)", "beso-200607-051", None),
    ("Innberetning 3 (2024-2025)", "iber-202425-003",
     PUB + "Publikasjoner/Innberetninger/2024-2025/iber-202425-003/"),
    ("inns-202425-106l", "inns-202425-106l", None),
    ("https://www.stortinget.no/no/Saker-og-publikasjoner/Publikasjoner/Dokumentserien/2024-2025/dok13-202425/",
     "dok13-202425", None),
    ("s051212", "s051212",
     PUB + "Publikasjoner/Referater/Stortinget/2005-2006/051212/"),
    ("o020219", "o020219",
     PUB + "Publikasjoner/Referater/Odelstinget/2001-2002/020219/"),
]
for ref, want_id, want_url in REFS:
    r = st.parse_ref(ref)
    check(f"parse_ref({ref!r}).id", r and r["id"], want_id)
    if want_url:
        check(f"web_url({ref!r})", st.web_url(r), want_url)
check("parse_ref(Prop.)", st.parse_ref("Prop. 95 L (2023-2024)"), None)

# Government documents: not on stortinget.no; regjeringen.no links built
# from its id scheme (ids checked from a residential IP 2026-11-30).
RG = "https://www.regjeringen.no/id/"
for ref, link in [
    ("Prop. 95 L (2023-2024)", RG + "PRP202320240095000DDDEPIS"),
    ("Prop. 171 L (2012–2013)", RG + "PRP201220130171000DDDEPIS"),
    ("Meld. St. 33 (2024-2025)", RG + "STM202420250033000DDDEPIS"),
    ("Ot.prp. nr. 14 (1996-97)", RG + "OTP199619970014000DDDEPIS"),
    ("St.prp. nr. 9 (1996-97)", RG + "STP199619970009000DDDEPIS"),
    ("NOU 1994: 1", RG + "NOU199419940001000DDDEPIS"),
    # Budget documents (probed 2026-12-01): Prop. 1 LS has its own
    # sub-code; Prop. 1 S and St.prp. nr. 1 are one per ministry, so the
    # link is the site's search.
    ("Prop. 1 LS (2024-2025)", RG + "PRP202420250001LS0DDDEPIS"),
    ("Prop. 1 S (2024-2025)",
     "https://www.regjeringen.no/no/sok/id86008/?term=Prop.+1+S+%282024%E2%80%932025%29"),
    ("St.prp. nr. 1 (2003-2004)",
     "https://www.regjeringen.no/no/sok/id86008/?term=St.prp.+nr.+1+%282003-2004%29"),
]:
    check(f"gov_doc({ref!r}).link", (st.gov_doc(ref) or {}).get("link"), link)
check("Prop. 1 S per ministry", st.gov_doc("Prop. 1 S (2024-2025)").get("per_ministry"), True)
check("Prop. 1 LS not per ministry", st.gov_doc("Prop. 1 LS (2024-2025)").get("per_ministry"), None)
check("same_gov_doc: 1 S is not 1 LS",
      st.same_gov_doc(st.gov_doc("Prop. 1 S (2024-2025)"), st.gov_doc("Prop. 1 LS (2024-2025)")), False)
check("same_gov_doc: no letter matches L",
      st.same_gov_doc(st.gov_doc("Prop. 95 (2023-2024)"), st.gov_doc("Prop. 95 L (2023-2024)")), True)
check("gov_doc key matches henvisning form",
      st.gov_doc("Prop. 95 L (2023–24)")["key"], st.gov_doc(" Prop. 95 L (2023-2024)")["key"])
check("gov_doc(Innst.)", st.gov_doc("Innst. 106 L (2024-2025)"), None)
check("encode_session 1999-2000", st.encode_session("(1999-2000)"), "199900")
check("session_of_date Oct", st.session_of_date(st.date(2024, 10, 2)), "202425")
check("session_of_date Sep", st.session_of_date(st.date(2025, 9, 30)), "202425")
check("letter variants 2016-17",
      [v["id"] for v in st._letter_variants(st.parse_ref("Innst. 253 (2016-2017)"))],
      ["inns-201617-253s", "inns-201617-253l"])
check("no letter variants before 2016",
      st._letter_variants(st.parse_ref("Innst. 10 S (2012-2013)")), [])

# ---------------------------------------------------------------- converter

PAGE = """<html><head><title>Innst. 1 S (2024-2025) - stortinget.no</title></head><body>
<script>{"socialSharing":{"url":"https://www.stortinget.no/no/Saker-og-publikasjoner/Saker/Sak/?p=200445"},
"relatedProceeding":{"title":"Tilhører sak","links":[{"href":"/no/Saker-og-publikasjoner/Saker/Sak/?p=12345","text":"Sak"}]}}</script>
<a href="/globalassets/pdf/innstillinger/stortinget/2024-2025/inns-202425-001s.pdf">PDF</a>
<div class="bigdoc-content"><section>Til Stortinget</section></div>
<div class="bigdoc-content"><div class="xmlimportinnstilling-react__text-block">
 <div id="m1" data-bigdoc-section><p class='strtngt_a'>Intro copy.</p></div></div></div>
<div class="bigdoc-content">
 <div id="m1" data-bigdoc-section><p class='strtngt_a'>Intro copy.</p></div>
 <div id="m2"><h2 class="h1">Sammendrag</h2></div>
 <div id="m2" data-bigdoc-section>
  <p class='strtngt_a type_innrykk'>
    <span class='strtngt_uth krnl_wide_letterspacing type_sperret'>Komiteen</span>,
    medlemmene fra Partiet, Person&nbsp;A og Person B, viser til
    <span class='strtngt_uth type_kursiv'>lov om  noe </span> og
    <span class='strtngt_uth type_halvfet'>dette</span>.
  </p>
  <p class='strtngt_a'>Med fotnote<span class='krnl_footnote strtngt_fotnote'><a id="m1_fn1_doc" href="#m1_fn1" data-footnote-link=""><sup>1</sup></a></span>, og m<sup>2</sup>.</p>
  <h2 class='strtngt_tittel'>Under&shy;tittel <span class='strtngt_uth type_kursiv'>kursiv</span></h2>
  <ol class='strtngt_liste krnl_list_decimal type_num'>
   <li class='strtngt_pkt'><p class='strtngt_a'>Første forslag.</p></li>
   <li class='strtngt_pkt'><p class='strtngt_a'>Andre forslag.</p></li>
  </ol>
  <ul class='strtngt_liste krnl_list_line type_strek'><li class='strtngt_pkt'><p class='strtngt_a'>strek</p></li></ul>
  <ul class='strtngt_liste type_fri'><li class='strtngt_pkt'><p class='strtngt_a'>a) fri</p></li></ul>
  <table class='strtngt_table'><tr><td><p>Kap.</p></td><td><p>Beløp</p></td></tr>
   <tr><td><p>1</p></td><td><p>1 000</p></td></tr></table>
  <div class="ref-innlegg-video"><a href="#">Se video</a></div>
  <p class="ref-uinnrykk"><span class="ref-presidenten">Presidenten:</span> Sak <span class="ref-italic">kursiv</span>.</p>
 </div>
 <div class="footnotecontainer">
  <p><a id="m1_fn1" href="#m1_fn1_doc" data-footnote-link>1.</a> Notetekst.</p>
 </div>
</div>
<footer>Stortinget Postboks 1700</footer></body></html>"""

WANT = """Til Stortinget

Intro copy.

# Sammendrag

**Komiteen**, medlemmene fra Partiet, Person A og Person B, viser til *lov om noe* og **dette**.

Med fotnote[fn 1], og m².

## Under\xadtittel kursiv

1. Første forslag.

2. Andre forslag.

- strek

a) fri

Kap. | Beløp

1 | 1 000

Presidenten: Sak *kursiv*.

[fn 1] Notetekst."""

got = st.html_to_text(PAGE)
check("html_to_text", got, WANT)
check("page_meta", st.page_meta(PAGE),
      {"title": "Innst. 1 S (2024-2025)", "sak": ["12345"],
       "pdfs": ["https://www.stortinget.no/globalassets/pdf/innstillinger/stortinget/2024-2025/inns-202425-001s.pdf"]})
check("no bigdoc -> empty", st.html_to_text("<p>outside</p>"), "")

# The case list beats the page's link; the page's link is the fallback.
_orig = st.find_case_by_ref
REF12 = st.parse_ref("Dokument 12:2 (2003-2004)")
st.find_case_by_ref = lambda r: "30220"
check("case_of: list disagrees", st.case_of(REF12, ["27705"])[0], "30220")
check("case_of: note", "27705" in (st.case_of(REF12, ["27705"])[1] or ""), True)
check("case_of: agree", st.case_of(REF12, ["30220"]), ("30220", None))
st.find_case_by_ref = lambda r: None
check("case_of: list silent", st.case_of(REF12, ["27705"]), ("27705", None))
check("case_of: nothing", st.case_of(REF12, []), (None, None))
st.find_case_by_ref = _orig

# --out always gets the file; short text is printed too.
import contextlib, tempfile  # noqa: E401,E402
with tempfile.TemporaryDirectory() as td:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        st.deliver("kort tekst", "x", td, False, "# H")
    check("deliver --out short: file", (Path(td) / "x.md").exists(), True)
    check("deliver --out short: printed", "kort tekst" in buf.getvalue(), True)

# An older meeting's agenda-item page: number, title, note from the React
# props, then the voting in the reading view.
props = {"child": {"component": {
    "proceedingNo": "Sak nr. 1",
    "title": {"items": [{"component": {"html": '<p><span class="ref-italic">Innstilling om noe</span></p>'}}]},
    "mainBody": {"items": [{"component": {"html": "<p>Sakene 1-3 ble behandlet i samme debatt.</p>"}}]},
}}}
ITEM = ('<script>ReactDOM.hydrate(React.createElement(Components.SiteLayout, '
        + json.dumps(props) + '), document.getElementById("r"));</script>'
        '<div class="bigdoc-content"><p class="ref-uinnrykk">Votering.</p></div>')
check("item_page_text", st.item_page_text(ITEM),
      "### Sak nr. 1\n\n*Innstilling om noe*\n\nSakene 1-3 ble behandlet i samme debatt.\n\nVotering.")
props["child"]["component"]["title"] = "Plain title"
ITEM2 = ('<script>ReactDOM.hydrate(React.createElement(Components.SiteLayout, '
         + json.dumps(props) + '), x);</script>')
check("item_page_text plain title", st.item_page_text(ITEM2).split("\n\n")[1], "Plain title")

# The outline gives an agenda item its title (the first paragraph under it).
check("outline with item titles",
      st.outline("## Formalia\n\ntekst\n\n## Sak nr. 1 [10:01:06]\n\n*Innstilling om noe*\n\nPresidenten: …"),
      ["## Formalia", "## Sak nr. 1 [10:01:06] — Innstilling om noe"])

# ---------------------------------------------------------------- page numbers

# Innstilling: cover without a number, then "N Innst. 1 S – 2024–2025".
inns = ["Innst. 1 S\n(2024–2025)\nInnstilling til Stortinget"] + \
       [f"{n} Innst. 1 S – 2024–2025\ntekst\nmer" if n % 2 == 0 else
        f"Innst. 1 S – 2024–2025 {n}\ntekst\nmer" for n in range(2, 9)]
check("printed: innstilling", st.printed_numbers(inns, (2024, 2025))[0], 1)

# Dok. 12 continues the series' numbering: PDF page 1 is printed 7.
dok12 = [f"{n} Dokument nr. 12 – 2003-2004\nIV - TEKST" for n in range(7, 14)]
check("printed: continued series", st.printed_numbers(dok12, (2003, 2004))[0], 7)

# Numbers glued to the year or title.
glued = [f"2001–2002 {n}Dokument nr. 4\ntekst" for n in range(1, 9)]
check("printed: glued to title", st.printed_numbers(glued, (2001, 2002))[0], 1)
meet = [f"2005{n}\n12. des. – sak\ntekst" for n in range(745, 750)]
check("printed: glued to year (before)", st.printed_numbers(meet, (2005, 2006))[0], 745)
meet2 = [f"tekst\n20. jan. – Muntlig spørretime{n}2010" for n in range(1553, 1558)]
check("printed: glued to year (after)", st.printed_numbers(meet2, (2009, 2010))[0], 1553)

# Short meetings, heads as pypdf gives them: the cover's date and the hours tie
# with the page numbers (8 October 2024: p. 206 was read as p. 15).
oct8 = ["Møter i Stortinget\nNr. 5  ·8. oktober\nSesjonen 2024–2025", "",
        "2024 2018. okt. – Redegjørelse om nordisk samarbeid\nMøte tirsdag den 8. oktober 2024 kl. 10\ntekst",
        "202 20248. okt. – Redegjørelse om nordisk samarbeid\ntekst",
        "2024 2038. okt. – Redegjørelse om nordisk samarbeid\ntekst",
        "204 20248. okt. – Redegjørelse om nordisk samarbeid\ntekst",
        "2024 2058. okt. – Redegjørelse om nordisk samarbeid\ntekst",
        "206 20248. okt. – Referat\ntekst\nMøtet hevet kl. 15.02.", "", ""]
check("printed: short meeting", st.printed_numbers(oct8, (2024, 2025)), (199, {2, 3, 4, 5, 6, 7}))
feb4 = ["Nr. 47  ·4. februar\nSesjonen 2024–2025", "", "2025 20854. feb. – Dagsorden\ntekst",
        "2086 20254 feb. – Referat\ntekst"]
check("printed: a page number like a year", st.printed_numbers(feb4, (2024, 2025))[0], 2083)
check("printed: day after a space", st.printed_numbers(["2021 4893 4. mai. – Dagsorden"], (2020, 2021))[0], 4893)
check("printed: undecided is no number", st.printed_numbers(["x\nkl. 11 og 15", "y\nkl. 12 og 16"], (2024, 2025)),
      (None, set()))

# A short document printing its number on one page only: the PDF's own
# numbering wins the tie with the document number in the header.
short = ["Representantforslag 6 S\n(2024–2025)\nfra Person A\nhøringsinstansene 60 dager",
         "Trykk og layout 2041 0654\n2 Representantforslag 6 S – 2024–2025\ntekst"]
check("printed: short document tie", st.printed_numbers(short, (2024, 2025))[0], 1)
check("printed: nothing", st.printed_numbers(["tekst", "mer tekst"], (2024, 2025)), (None, set()))


def nums(pages):
    return [f"{s}:{n}" if s != "doc" else n for s, n in (x or ("-", 0) for x in st.page_labels(pages))]


check("labels: innstilling", nums(inns), [1, 2, 3, 4, 5, 6, 7, 8])
check("labels: continued series", nums(dok12), list(range(7, 14)))
check("labels: glued to title", nums(glued), list(range(1, 9)))
check("labels: short document", nums(short), [1, 2])
check("labels: nothing", nums(["tekst", "mer tekst"]), ["-:0", "-:0"])
# The document number and the date it was signed are not page numbers.
check("labels: 8:49, signed 9 March",
      nums(["Dokument nr. 8:49\n(2006-2007)\ntekst",
            "2 Dokument nr. 8:49 – 2006-2007\nwww.stortinget.no\n9. mars 2007"]), [1, 2])
check("labels: one numbered page in a continued series",
      nums(["Grunnlovsframlegg 30\n(2019–2020)", "108 Grunnlovsframlegg 30 – 2019–2020\ntekst"]), [107, 108])
check("labels: session first", nums(["Dokument nr. 8:101\n(2001-2002)\ntekst", "2 Dokument nr. 8:101 2001-2002\ntekst",
                                     "2001-2002 Dokument nr. 8:101 3\ntekst"]), [1, 2, 3])
# A cover, the innstilling, a debate and two hearings that outnumber it.
mixed = (["Innst. 503 S\n(2020–2021)\nVedlegg 2: Referat", "", "Innst. 503 S\n(2020–2021)\ntekst",
          "2 Innst. 503 S – 2020–2021\ntekst", "3 Innst. 503 S – 2020–2021\ntekst", "Vedlegg 1",
          "2021 4990 23. mar. – Redegjørelse\ntekst"]
         + [f"2021 *{n} Åpen høring i komiteen\ntekst" if n % 2 else f"{n}* 2021 Åpen høring i komiteen\ntekst"
            for n in range(1, 9)] + [f"tekst\nOle Person *{n} 2014" for n in range(1, 4)])
check("labels: appended hearings", nums(mixed),
      ["-:0", "-:0", 1, 2, 3, "-:0", "stid:4990"] + [f"star:{n}" for n in range(1, 9)]
      + [f"star:{n}" for n in range(1, 4)])
# The same heads as pypdf 7 prints them, glued.
check("labels: glued transcript heads", nums(
    ["2 Innst. 5 S – 2018–2019\ntekst", "2023 497714. jun. – Redegjørelse\ntekst", "4978 202314. jun. – Redegjørelse\ntekst",
     "2019 *1Åpen høring i komiteen\ntekst", "2* 2019Åpen høring i komiteen\ntekst"]),
    [2, "stid:4977", "stid:4978", "star:1", "star:2"])
check("labels: section heads (Dokument 1)", nums(
    ["2003–2004 3Finansdepartementet\nt", "4 2003–2004Finansdepartementet\nt", "2003–2004 5Finansdepartementet\nt"]), [3, 4, 5])
# Dokument 3: the document, a ministry's letter, the report.
dok3 = (["Dokument 3:17 (2024−2025)\ntekst"] + [f" Dokument 3:17 (2024−2025) {n} \ntekst" for n in (2, 3)]
        + ["Side 1 \ntekst", "Side 2 \ntekst"]
        + [f" Dokument 3:17 (2024−2025) Rapport {n} \ntekst" for n in (1, 2, 3)] + ["4 \ntabell"])
check("labels: Dokument 3 with letter and report", nums(dok3),
      [1, 2, 3, "letter:1", "letter:2", "rapport:1", "rapport:2", "rapport:3", "rapport:4"])
check("labels: a table cell is no page number", nums(["Innst. 5 S\ntekst", "tekst\n17", "tekst"]), ["-:0"] * 3)

_pp = st.pdf_pages
st.pdf_pages = lambda data: mixed
_t, _n, _l = st.pdf_with_pages(b"", (2020, 2021), "2")
check("--page 2: the document's own", (_t.split("\n")[:2], _l), (["[s. 2]", "2 Innst. 503 S – 2020–2021"], [("s. 2", 4)]))
check("--page 2: the hearings are named", "s. 2* = PDF p. 9" in _n[0], True)
check("--page 2*", [x[1] for x in st.pdf_with_pages(b"", (2020, 2021), "2*")[2]], [9, 17])
_t, _n, _l = st.pdf_with_pages(b"", (2020, 2021), "7")
check("--page only in an appendix", (_l, "own pages have no such number" in _n[0]), ([("s. 7*", 14)], True))
try:
    st.pdf_with_pages(b"", (2020, 2021), "99")
    check("--page missing", "no error", "error")
except SystemExit as e:
    check("--page missing", "s. 1-3 (PDF pp. 3-5)" in str(e), True)
st.pdf_pages = _pp

check("api_session", [st.api_session(x) for x in ("199394", "199899", "199900", "202425")],
      ["1993-94", "1998-99", "1999-2000", "2024-2025"])
check("no such session", st.encode_session("(1995-97)"), None)
check("LS and loose forms", [(st.parse_ref(x) or {}).get("id") for x in (
    "Representantforslag 15 LS (2021-2022)", "Dokument 8:15 LS (2021–2022)", "Innst. 250 LS (2021-2022)",
    "Innst. 106 L 2024-2025", "Innstilling 106 L (2024-2025)", "Inst. S. nr 12 (2003-2004)")],
      ["dok8-202122-015ls", "dok8-202122-015ls", "inns-202122-250ls", "inns-202425-106l", "inns-202425-106l",
       "inns-200304-012"])
check("henvisning with one session", st.hv_refs("Ot.prp. nr. 45, innst. O. nr. 72, besl. O. nr. 90 for 1995-96, "
                                               "beslutning. O. nr. 90 (1995-96)"),
      ["Ot.prp. nr. 45 (1995-96)", "innst. O. nr. 72 (1995-96)", "besl. O. nr. 90 (1995-96)",
       "beslutning. O. nr. 90 (1995-96)"])


def _only_api(u, binary=False):
    if "publikasjoner?" in u:
        return ("<publikasjon><dato>2011-01-01</dato><id>dok3-201011-005</id><tittel>Dokument 3:5 (2010–2011)</tittel>"
                "<d4p1:string>https://x/dok3-201011-005-vedlegg.pdf</d4p1:string>"
                "<d4p1:string>https://x/dok3-201011-005.pdf</d4p1:string></publikasjon>")
    raise st.NotFound(u)


_f = st.fetch
st.fetch = _only_api
_r, _u, _p = st.find_doc("Dokument 3:5 (2010-2011)")
check("PDF-only document", (_u, st.page_meta(_p, _r["id"])["title"], st.page_meta(_p, _r["id"])["pdfs"][0]),
      ("https://x/dok3-201011-005.pdf", "Dokument 3:5 (2010–2011)", "https://x/dok3-201011-005.pdf"))
st.fetch = _f

check("page_range", (st.page_range("4"), st.page_range("4-6"), st.page_range("4–6")),
      ((4, 4), (4, 6), (4, 6)))

# ---------------------------------------------------------------- questions

check("question: Dokument nr. 15:N", st.parse_question("Dokument nr. 15:2815 (2025–2026)"),
      {"kind": "skriftlig", "num": 2815, "session": "202526"})
check("question: Dok. 15:N", st.parse_question("Dok. 15:3 (1999-2000)")["num"], 3)
check("question: skriftlig spørsmål", st.parse_question("Skriftlig spørsmål nr. 5 (2024-2025)"),
      {"kind": "skriftlig", "num": 5, "session": "202425"})
check("question: interpellasjon", st.parse_question("Interpellasjon nr. 23 (2024-2025)")["kind"],
      "interpellasjon")
check("question: qnid URL", st.parse_question(st.QPAGE + "?qnid=124271").get("nid"), "124271")
check("question: qid URL", st.parse_question(st.QPAGE + "?qid=43429").get("qid"), "43429")
check("question: not Dok. 4", st.parse_question("Dokument nr. 4 (2001-2002)"), None)

check("question text: <br> paragraphs",
      st._field_text("Person A: Første ledd.<br>Andre &#229;r.<br/>Tredje"),
      "Person A: Første ledd.\n\nAndre år.\n\nTredje")


VOLPAGE = ('<a href="/globalassets/pdf/dokumentserien/2010-2011/dok15-2-201011.pdf">Dokument nr. 15:2 '
           '(2010–2011). Spørsmål nr. 201-400</a>'
           '<a href="/globalassets/pdf/dokumentserien/1999-2000/dok15-199900-samlet.pdf">Dokument nr. 15 '
           '(1999-2000) (4 Mb)</a>')
_fetch = st.fetch
st.fetch = lambda u, binary=False: ("x/no/Saker-og-publikasjoner/Publikasjoner/Dokumentserien/"
                                    "2010-2011/dok15-201011/" if "pdf-av" in u else VOLPAGE)
check("dok15_volumes", [v[:3] for v in st.dok15_volumes("201011")], [(2, 201, 400), (0, 1, 10 ** 6)])

# The page is checked against the number asked for: another question's
# page (the two ids mixed up) is refused.
QP = ('"presentationTitleText":"Skriftlig spørsmål fra Person A (X) til ministeren",'
      '"presentationDocumentTitleText":"Dokument nr. 15:2815 (2025-2026)",'
      '"presentationAnswerText":"Svar.<br>Mer."')
st.fetch = lambda u, binary=False: QP
st.question_id = lambda q: "1"
try:
    st.cmd_question({"kind": "skriftlig", "num": 3234, "session": "202425"},
                    argparse.Namespace(page=None, out=None, full=False))
    check("question: wrong page refused", "accepted", "refused")
except SystemExit as e:
    check("question: wrong page refused", "15:2815" in str(e), True)


def run_question(q, page=None):
    """cmd_question's (exit code, stderr, stdout)."""
    err, out = io.StringIO(), io.StringIO()
    old = sys.stderr, sys.stdout
    sys.stderr, sys.stdout = err, out
    try:
        code = st.cmd_question(q, argparse.Namespace(page=page, out=None, full=False))
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (err.write(str(e.code)) and 1)
    finally:
        sys.stderr, sys.stdout = old
    return code, err.getvalue(), out.getvalue()


# Not on the question pages: the reason names the gap, the volume link
# exits 2 (an answer, not a failure).
st.question_id = lambda q: None
st.volume_link = lambda q: "Dokument nr. 15 (2004-2005): https://x/dok15.pdf"
code, err, _ = run_question({"kind": "skriftlig", "num": 1000, "session": "200405"})
check("gap 2004-05: exit 2", code, 2)
check("gap 2004-05: reason", "lack 2004-2005 nos. 994-1238" in err, True)
code, err, _ = run_question({"kind": "skriftlig", "num": 3, "session": "199798"})
check("gap 1997-98: reason", "start in 1996-97" in err, True)
st.volume_link = lambda q: None
code, err, _ = run_question({"kind": "skriftlig", "num": 99999, "session": "202425"})
check("no question, no volume: exit 1", code, 1)
code, err, _ = run_question({"kind": "skriftlig", "num": 1, "session": "202425"}, page="2")
check("--page on a question: exit 2", code, 2)

# An interpellation answered orally: the page's placeholder in "Svar" is
# left out and the header says so.
IP = ('"presentationTitleText":"Interpellasjon fra Person A (X) til ministeren",'
      '"presentationDocumentTitleText":"Interpellasjon nr. 23 (2024-2025)",'
      '"presentationQuestionText":"Spørsmål.",'
      '"presentationAnswerText":"Svaret er ennå ikke tilgjengelig"')
API_X = "<x>\n  <besvart_dato>2025-03-17T00:00:00</besvart_dato>\n  <dagsorden_saknummer>10</dagsorden_saknummer>\n</x>"
st.fetch = lambda u, binary=False: API_X if "enkeltsporsmal" in u else IP
code, _, out = run_question({"kind": "interpellasjon", "num": 23, "session": "202425", "nid": "101620"})
check("oral: no Svar section", "## Svar" in out, False)
check("oral: header notes the placeholder", "Svar field says only" in out, True)
check("oral: question kept", "## Spørsmål" in out, True)
# A written question not yet answered keeps the placeholder (it is true).
WQ = IP.replace("Interpellasjon nr. 23", "Dokument nr. 15:23")
st.fetch = lambda u, binary=False: WQ
code, _, out = run_question({"kind": "skriftlig", "num": 23, "session": "202425", "nid": "1"})
check("written, unanswered: Svar kept", "## Svar\n\nSvaret er ennå ikke tilgjengelig" in out, True)
st.fetch = _fetch

# ---------------------------------------------------------------- pages elsewhere

r = st.parse_ref("Innst. S. nr. 200 (1995-96)")
check("no_pages: historisk command",
      "pubs --session 1995-96 --type Innstillinger --grep \"^Innst\\. S\\. nr\\. 200\\b\""
      in st.no_pages(r), True)
check("no_pages: lovdata-pro fallback", "lovdata-pro" in st.no_pages(r), True)
check("no_pages: O. pattern",
      "^Innst\\. O\\. nr\\. 3\\b" in st.no_pages(st.parse_ref("Innst. O. nr. 3 (1996-97)")), True)
check("no_pages: after 2005 lovdata-pro only",
      "stortinget-historisk" in st.no_pages(st.parse_ref("Innst. 106 L (2024-2025)")), False)

# #page= counts PDF pages: Dokument 12 starting at printed page 7.
check("page_link same", st.page_link("https://x/a.pdf", 4), "https://x/a.pdf#page=4")

# The search's own sort values.
check("sort values", st.SORTS, {"relevance": "relevance", "newest": "datedesc", "oldest": "dateasc"})

# ---------------------------------------------------------------- Zotero

import contextlib  # noqa: E402
import tempfile  # noqa: E402

SAK = """<sak><tittel>Endringer i de faste komiteers sammensetning</tittel>
<innstillingstekst>Innstilling fra valgkomiteen om endringer i de faste komiteers sammensetning</innstillingstekst>
<henvisning>Innst. 450 S (2023-2024)</henvisning>
<komite><id>VALG</id><navn>Valgkomiteen</navn></komite></sak>"""
SAK8 = """<sak><tittel>Representantforslag fra stortingsrepresentantene Person A og Person B om x (Trukket)</tittel>
<innstillingstekst></innstillingstekst><henvisning>Dokument 8:269 S (2024-2025)</henvisning>
<komite><id>NAER</id><navn>Næringskomiteen</navn></komite></sak>"""


def run_zotero(ref, title, sak, text, pdf=True):
    page = (f"<title>{title} - stortinget.no</title>"
            + ('<a href="/globalassets/pdf/x/doc.pdf">PDF</a>' if pdf else ""))
    saved = st.fetch, st.case_of, st.doc_text
    st.fetch = lambda u, binary=False: b"%PDF-1.4 fake" if binary else (sak if "sakid=" in u else page)
    st.case_of = lambda r, ids: ("1", None)
    st.doc_text = lambda r, url, page, meta: (text, False)
    out = Path(tempfile.mkdtemp())
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            st.cmd_zotero(argparse.Namespace(ref=ref, out=str(out), title=None, date=None))
    finally:
        st.fetch, st.case_of, st.doc_text = saved
    js = json.loads(next(out.glob("*.zotero.json")).read_text(encoding="utf-8"))
    return sorted(p.name for p in out.iterdir()), js, buf.getvalue()


files, js, printed = run_zotero("Innst. 450 S (2023-2024)", "Innst. 450 S (2023-2024)", SAK,
                                "Til Stortinget\n\nOslo, i valgkomiteen, den 14. juni 2024\n\n**Person A** | **Person B**")
check("Innst.: files", files, ["Innst_450_S_2023-2024.pdf", "Innst_450_S_2023-2024.rdf",
                               "Innst_450_S_2023-2024.zotero.json"])
check("Innst.: item as in the library", js["items"][0],
      {"itemType": "bill", "title": "Innstilling fra valgkomiteen om endringer i de faste komiteers sammensetning",
       "creators": [{"creatorType": "sponsor", "name": "Valgkomiteen"}], "code": "Innst.",
       "billNumber": "450 S", "legislativeBody": "Stortinget", "session": "2023–2024",
       "date": "2024-06-14",
       "url": PUB + "Publikasjoner/Innstillinger/Stortinget/2023-2024/inns-202324-450s/",
       "language": "no"})
check("Innst.: PDF url for Zoteus", js["pdf"]["url"], "https://www.stortinget.no/globalassets/pdf/x/doc.pdf")

files, js, printed = run_zotero("Dok. 8:269 S (2024-2025)", "Dokument 8:269 S (2024-2025)", SAK8,
                                "Forslag\n\n10. april 2025\n\n**Person A** | **Person B**", pdf=False)
it = js["items"][0]
check("Dok. 8: case title, no (Trukket), no creators",
      (it["title"], "creators" in it, it["code"], it["billNumber"], it["date"]),
      ("Representantforslag fra stortingsrepresentantene Person A og Person B om x", False,
       "Dokument", "8:269 S", "2025-04-10"))
check("Dok. 8: withdrawn noted", "(Trukket)" in printed, True)
check("Dok. 8: no PDF → notice", "PDF NOT ATTACHED" in printed, True)

saved = st.fetch, st.case_of, st.doc_text
st.fetch = lambda u, binary=False: SAK if "sakid=" in u else "<title>Innst. 450 S (2023-2024) - stortinget.no</title>"
st.case_of = lambda r, ids: ("1", None)
st.doc_text = lambda r, url, page, meta: ("no date here", False)
try:
    st.cmd_zotero(argparse.Namespace(ref="Innst. 450 S (2023-2024)", out=tempfile.mkdtemp(), title=None, date=None))
    check("no signed date → stop and ask for --date", "no exit", "exit")
except SystemExit as e:
    check("no signed date → stop and ask for --date", "--date" in str(e.code), True)
try:
    st.cmd_zotero(argparse.Namespace(ref="Lovvedtak 5 (2024-2025)", out=".", title=None, date=None))
    check("Lovvedtak refused", "no exit", "exit")
except SystemExit as e:
    check("Lovvedtak refused", "only" in str(e.code), True)
st.fetch, st.case_of, st.doc_text = saved

# ---------------------------------------------------------------- versions

manifest = json.loads((SKILL.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
check("VERSION = plugin.json", st.VERSION, manifest["version"])
check("UA carries the version", st.UA, f"stortinget-skill/{manifest['version']} "
      "(+https://github.com/StianOby/claude-legal-tools)")
check("UA is not a browser or urllib UA", bool(re.match(r"(Mozilla|Python-urllib)/", st.UA)), False)

check("Tillegg is its own document", (st.parse_ref("Dokument 1 (2023-2024) Tillegg 1") or {}).get("id"), "dok1-202324-t001")
check("Budsjett-innst. S. I", (st.parse_ref("Budsjett-innst. S. I (2004-2005)") or {}).get("id"), "innb-200405-00I")
# Since 2017-18 a meeting's PDF opens with a cover and a blank page: they must not claim the pages of the meeting before.
_MEET = {"a": ["cover", "", "100 x", "101 Møtet hevet"], "b": ["cover", "", "102 y", "103 z"]}
_keep = st._meetings, st.fetch, st.pdf_pages, st.printed_numbers
st._meetings = lambda s, c="s": [("2025-05-20", "refs-a", "a"), ("2025-05-21", "refs-b", "b")]
st.fetch, st.pdf_pages = (lambda u, binary=False: u), (lambda d: _MEET[d])
st.printed_numbers = lambda pages, years=(): ((98 if "100 x" in pages else 100), set())
for page, want in (("101", ["2025-05-20"]), ("101-102", ["2025-05-20", "2025-05-21"])):
    _o = io.StringIO() if "io" in globals() else __import__("io").StringIO()
    with contextlib.redirect_stdout(_o):
        st.main(["stid", "--session", "2024-2025", "--page", page])
    check(f"stid {page}: the right meetings", [d for d in ("2025-05-20", "2025-05-21") if d in _o.getvalue()], want)
st._meetings, st.fetch, st.pdf_pages, st.printed_numbers = _keep

# ---------------------------------------------------------------- search (0.4.0)

W = "https://www.stortinget.no"
check("clean_link: tracking and highlighting go", st.clean_link(
    W + "/no/X/dok21-202324/?all=true&_t_tags=language%3ano&_t_hit.id=A/_b_no&_t_hit.pos=2&s=Person%20A#match_1"),
    W + "/no/X/dok21-202324/")
check("clean_link: the page's own parameters stay",
      st.clean_link("/no/Horing/horingsinnspill/?dnid=1&h=2&_t_id=x&_t_q=y"), W + "/no/Horing/horingsinnspill/?dnid=1&h=2")
check("clean_link: regjeringen.no", st.clean_link(
    'https://www.regjeringen.no/no/dokumenter/prop/id1/?_t_tags=a,b:c&_t_hit.pos=1&q="Person+A"'),
    "https://www.regjeringen.no/no/dokumenter/prop/id1/")


def out_of(argv, fetch=None):
    """(stdout, exit code or message) of a command, with fetch replaced."""
    keep, o, e = st.fetch, io.StringIO(), io.StringIO()
    st.fetch = fetch or st.fetch
    try:
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            code = st.main(argv)
    except SystemExit as x:
        code = x.code
    finally:
        st.fetch = keep
    return o.getvalue() + e.getvalue(), code


def search_page(hits, total):
    props = {"numberOfHitsLabel": "", "filters": {}, "pagination": {"currentPage": 1, "totalPages": 1, "totalItems": total},
             "hits": hits}
    return "<script>x(" + json.dumps({"child": props}, ensure_ascii=False) + ")</script>"


HITS = [
    {"cardHeaderProps": {"title": {"href": "https://www.regjeringen.no/no/id1/?_t_q=a", "text": "Prop. 1 L"},
                         "hitTypeLabel": "Proposisjon"},
     "cardRelatedLinks": {"linkLists": [{"label": "Sak", "metadataLinks": [{"linkHref": W + "/Sak/?p=77"}]}]}},
    {"cardHeaderProps": {"title": {"href": "/no/Horing/?dnid=1&_t_q=a", "text": "Skriftlig innspill"},
                         "hitTypeLabel": "Skriftlig innspill"},
     "cardTextProps": {"text": "av <em>Person &#216;</em> i dag"}}]
urls = []
o, code = out_of(["search", '"Person A"', "--type", "referater", "--from-session", "2020-21", "--to-date", "2021-05-01"],
                 lambda u, binary=False: urls.append(u) or search_page(HITS, 2))
check("search: the query sent", dict(st.urllib.parse.parse_qsl(urls[0].split("?")[1])),
      {"query": '"Person A"', "publikasjonerstortinget": "referatfrastortinget", "page": "1",
       "frasesjon": "2020-2021", "tildato": "2021-05-01"})
check("search: output", [x in o for x in ("hits: 2", W + "/no/Horing/?dnid=1\n", "sak: 77", "regjeringen skill",
                                          "av Person Ø i dag", "_t_")], [True] * 5 + [False])
out_of(["search", "x"], lambda u, binary=False: urls.append(u) or search_page([], 0))
check("search: no filter by default", "spoersmaal" in urls[-1] or "publikasjoner" in urls[-1], False)
o, code = out_of(["search", "x"], lambda u, binary=False: search_page([], 0))
check("search: 0 hits is no proof", "does not prove" in o, True)
o, code = out_of(["search", "x"], lambda u, binary=False: "<html>feil</html>")
check("search: an unreadable page is not 'no hits'", ("Nothing can be concluded" in str(code), "hits: 0" in o), (True, False))
o, code = out_of(["search", "x", "--from-session", "2025-2026", "--to-session", "2020-2021"], lambda u, binary=False: search_page([], 0))
check("search: from after to is refused", "turn them round" in str(code), True)
o, code = out_of(["search", "x", "--from-date", "1.2.2025"], lambda u, binary=False: search_page([], 0))
check("search: bad date", "a date like" in str(code), True)
out_of(["sporsmal", "x"], lambda u, binary=False: urls.append(u) or search_page([], 0))
check("sporsmal: still the question filter", "spoersmaal=skriftligespoersmaal" in urls[-1], True)

# Links that search prints, read back by get
P = W + "/no/Saker-og-publikasjoner/"
for u, want in ((P + "Publikasjoner/Referater/Horinger/2020-2021/refh-202021-11-27/?all=true#match_1", "refh-202021-11-27"),
                (P + "Publikasjoner/Referater/Europautvalget/2025-2026/refe-202526-11-27/", "refe-202526-11-27"),
                (P + "Publikasjoner/Referater/Odelstinget/1998-1999/981022/?lvl=0", "o981022"),
                (P + "Publikasjoner/Referater/Stortinget/2004-2005/050604/", "s050604")):
    check("URL " + want, (st.parse_ref(u) or {}).get("id"), want)
check("refh round trip", st.web_url(st.parse_ref("refh-202021-11-27")),
      P + "Publikasjoner/Referater/Horinger/2020-2021/refh-202021-11-27/")
for path in ("Interpellasjoner/Interpellasjon/?qnid=33629", "Sporretimesporsmal/et-sporretimesporsmal/?qnid=33629"):
    check("question URL " + path, (st.parse_question(P + "Sporsmal/" + path) or {}).get("nid"), "33629")

OTHER = ('<title>EU/E&#216;S-nytt - stortinget.no</title><main id="m"><div class="action-bar-react"><nav><ul><li>Forsiden</li></ul></nav>'
         '</div><h1>Nytt</h1><p>Artikkel av Person &#216;by, <em>Tidsskrift</em>.</p></main><footer>Bunn</footer>')
o, code = out_of(["get", W + "/no/Hva-skjer/nytt/?_t_q=a"], lambda u, binary=False: OTHER)
check("get URL: another page's text", ("# Nytt\n\nArtikkel av Person Øby, *Tidsskrift*." in o, "Forsiden" in o, "Bunn" in o),
      (True, False, False))
o, code = out_of(["get", W + "/no/Hva-skjer/nytt/", "--find", "øby, tidsskrift"], lambda u, binary=False: OTHER)
check("get URL --find", (code, "found: 1 time in the web text" in o, "# Nytt" in o), (0, True, True))

# --find
SHY = chr(0xAD)
for name, text, needle, n in (
        ("line end", "de fort-\nsatte sakene", "fortsatte saker", 0), ("line end 2", "de fort -\nsatte sakene", "fortsatte sakene", 1),
        ("hyphenated word at a line end", "etter EØS-\navtalen", "EØS-avtalen", 1),
        ("soft hyphen", f"handels{SHY}departementet", "handelsdepartementet", 1),
        ("letter-spaced", "D i s s e  m e d l e m m e r viser", "Disse medlemmer", 1),
        ("no letter-spacing when there is a plain hit", "komiteen og k o m i t e e n", "komiteen", 1),
        ("dash and quotes", "1814–2020, «Tittel»", '1814-2020, "Tittel"', 1),
        ("emphasis and footnote", "**Komiteen**[fn 3] *mener* det", "komiteen mener det", 1),
        ("regex characters", "a.b (c)", "a.b (c)", 1), ("not across letters", "handsak", "DSA", 1)):
    check("find: " + name, len(st.find_in(text, needle)), n)

DOC = {"id": "dok21-202324", "kind": "dok", "session": "202324"}
PDF = "https://x/dok21-202324.pdf"
keep = st.fetch, st.pdf_pages, st.doc_text
st.fetch = lambda u, binary=False: b""
st.pdf_pages = lambda d: ["Dokument 21", "", "Innhold"] + [
    f"{n} Dokument 21 – 2023–2024\nTekst {'av Person A her' if n in (2, 4) else 'uten'}" for n in range(1, 7)]
st.doc_text = lambda *a: ("# Kap\n\nEn setning som går over to sider.", False)


def found(needle, meta=None):
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        code = st.find_passage(DOC, "https://x/", "", meta or {"pdfs": [PDF, "https://x/annet.pdf"]}, needle)
    return code, o.getvalue()


code, o = found("Person A")
check("find: printed page and PDF page", (code, f"s. 2 = {PDF}#page=5" in o, f"s. 4 = {PDF}#page=7" in o), (0, True, True))
check("find: a PDF left out is named", "not searched: https://x/annet.pdf" in o, True)
code, o = found("over to sider")
check("find: only in the web text", (code, "found: 1 time in the web text" in o, "page break" in o, "# Kap" in o), (0, True, True, True))
code, o = found("finnes ikke")
check("find: nothing", (code, "not found" in o, "1 of 9 PDF pages have no text" in o), (2, True, True))
st.fetch, st.pdf_pages, st.doc_text = keep

# The transcript cap, over runs
st.LEDGER.unlink(missing_ok=True)
for k in range(st.MAX_TRANSCRIPTS):
    st.count_transcript(f"refs-{k}")
st.count_transcript("refs-0")  # the same one again is free
o, code = out_of(["get", "refs-202526-11-27"], lambda u, binary=False: check("cap: nothing fetched", u, None))
check("cap: the next transcript stops", (code, "STOPPED" in o, "search" in o), (4, True, True))
o, code = out_of(["debate", "refs-202526-11-27"], lambda u, binary=False: check("cap: nothing fetched", u, None))
check("cap: the message gives the wait and stid", ("fetched in" in o, "`stid`" in o), (True, True))
check("cap: debate too", code, 4)
st.LEDGER.write_text(json.dumps({f"refs-{k}": 0 for k in range(50)}), encoding="utf-8")
st.count_transcript("refs-new")
check("cap: an hour old no longer counts", list(json.loads(st.LEDGER.read_text(encoding="utf-8"))), ["refs-new"])
st.LEDGER.write_text("not json", encoding="utf-8")
st.count_transcript("refs-new")
check("cap: a broken file does not stop a lookup", list(json.loads(st.LEDGER.read_text(encoding="utf-8"))), ["refs-new"])

# list: what is left out, and the other end
_api = st.api_list
st.api_list = lambda t, s: [{"id": f"r{d}", "title": "Møte", "date": f"2026-0{d}-01", "pdfs": [], "formats": []} for d in (3, 1, 2)]
o, _ = out_of(["list", "referat", "--session", "2025-2026", "--limit", "1"])
check("list: oldest first, the rest named", ("r1 " in o, "2 more, the later ones: --limit 3" in o), (True, True))
o, _ = out_of(["list", "referat", "--session", "2025-2026", "--limit", "1", "--newest"])
check("list --newest", ("r3 " in o, "the earlier ones" in o), (True, True))
st.api_list = _api

print(f"{total - errors}/{total} passed")
sys.exit(1 if errors else 0)
