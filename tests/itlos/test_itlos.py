#!/usr/bin/env python3
"""Offline tests for scripts/itlos.py (no network). The markup has the shape
of itlos.org in December 2026. Run: python tests/itlos/test_itlos.py
"""

import io
import json
import os
import sys
import tempfile
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path

os.environ["ITLOS_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins" / "itlos" / "skills" / "itlos"
sys.path.insert(0, str(SKILL / "scripts"))
import itlos as it  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def stops(fn):
    """The message of the SystemExit fn raises, or None."""
    try:
        with redirect_stdout(io.StringIO()):
            fn()
    except SystemExit as e:
        return str(e)
    return None


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        it.main(list(argv))
    return out.getvalue()


def wrap(body):
    return f'<nav><h2>Menu</h2></nav><div class="fs-content-container">{body}<!-- /CONTENT PART --></div><footer>x</footer>'


DOCS = "/fileadmin/itlos/documents/cases/"
BASE = "/en/main/cases/list-of-cases/"


def entry(lab, title, url):
    return (f'<div class="fs-list-cases-item"><h3 class="header">\n<a href="{url}">{lab}</a>\n</h3>\n<h3>\n'
            f'<a href="{url}">\n<i>{title}</i></a></h3></div>')


LIST = wrap(
    entry("Case No. 25", 'The M/V "Norstar" Case (Panama <span class="x">v.</span> Italy)', BASE + "case-no-25/")
    + entry("Cases Nos 3 &amp; 4", "Southern Bluefin Tuna Cases (New Zealand v. Japan; Australia v. Japan)", BASE + "case-no-3-4/")
    + entry("Case No. 2", "The M/V &quot;SAIGA&quot; (No. 2) Case (Saint Vincent v. Guinea)", BASE + "case-no-2/")
    + entry("Case No. 1", "The M/V &quot;SAIGA&quot; Case (Saint Vincent v. Guinea), Prompt Release", BASE + "case-no-1/"))
CASE25 = wrap(f"""<h1><i>The M/V "Norstar" Case (Panama v. Italy)</i></h1>
<button><span>Overview of the case</span></button>
<div class="card-body"><p>On 17 December 2015, Panama filed an <a href="{DOCS}25/dead.pdf">Application</a>&nbsp;with judge <i>ad hoc</i>.</p></div></div><!-- /TEXT -->
<h2>Institution of proceedings</h2><ul><li><a href="{DOCS}25/app.pdf">Application submitted by the Republic of&nbsp;Panama</a></li></ul>
<h2>Incidental Proceedings</h2><ul><li><a href="{BASE}case-no-25/case-no-25-preliminary-objections/">Preliminary Objections</a></li></ul>
<h2>Oral Proceedings</h2><p>Verbatim Records</p><ul><li><a href="{DOCS}25/pv1.pdf">ITLOS/PV.18/C25/1/Rev.1 - 10 September 2018 a.m.</a></li></ul>
<p><a href="{BASE}case-no-25/#c7091">final submissions</a> <a href="/en/main/cases/webcast/webcast-archives-case-no-25/">Webcast</a></p>
<h2>Judgment</h2><ul><li><a href="{DOCS}25/j.pdf">Judgment of 10 April 2019</a><ul>
<li><a href="{DOCS}25/d.pdf">Declaration of Judge Jesus</a></li>
<li><a href="{DOCS}25/j.pdf">D</a><a href="{DOCS}25/do.pdf">issenting opinion of Judge X</a></li></ul></li></ul>
<h2>Press Releases</h2><ul><li><a href="/fileadmin/p.pdf">ITLOS/Press 236 - </a><a href="https://www.itlos.org/fileadmin/p.pdf">Norstar</a></li></ul>""")
SUB25 = wrap(f"""<h1>Norstar, Preliminary Objections</h1><h2>Orders</h2><ul><li><a href="{DOCS}25/po_o.pdf">Order 2016/2 of 15 March 2016</a></li></ul>
<h2>Judgment</h2><ul><li><a href="{DOCS}25/po_j.pdf">Judgment of 4 November 2016</a></li></ul>""")
FORM = wrap("""<form action="/en/main/advanced-search/?tx_fsadvancedsearch_search%5Baction%5D=list&amp;cHash=abc" method="post">
<input type="checkbox" name="tx_fsadvancedsearch_search[fs_document_case_filter][]" value="25" id="a"/> Cases Nos 3 &amp; 4 - Southern Bluefin Tuna Cases</label>
<input type="checkbox" name="tx_fsadvancedsearch_search[fs_document_case_filter][]" value="46" id="b"/> Case No. 25 - The M/V Norstar Case (No. 9)</label>
<option value="1996">1996</option><option value="2026">2026</option></form>""")


def hit(url, title, case, kind, day):
    return (f'<a target="_blank" href="{url}">\n<div class="fs-founded-result"><span class="d-block"><b>\nTitle:\n</b> {title}\n</span>'
            f'<span class="d-block my-3"><b>Case:</b>\n{case}\n</span><span class="d-block"><b>Type:</b>  {kind}</span>'
            f'<span class="d-block mb-2"><b>\nDate:\n</b>\n{day}\n</span></div></a>')


HITS = ('<span class="fs-color-light-gray">Displaying results <b>2</b></span>'
        + hit(DOCS + "25/j.pdf", "C25 Judgment 20190410", "Case No. 25", "Judgments", "10 April 2019")
        + hit(DOCS + "25/old.pdf", "C25 Judgment old", "Case No. 25", "Judgments", "9 April 2019"))

JUDGMENT = ("""TRIBUNAL
Official citation:
M/V “Norstar” (Panama v. Italy), Judgment,
ITLOS Reports 2018–2019, p. 10
-----------------
Mode officiel de citation :
x
\f1. Contents 1-2
I. Introduction 1
11
\fNORSTAR (JUDGMENT) 12
delivers the following Judgment:
I. Introduction
1. By an Application Panama instituted pro-
ceedings. The question reads:
1. What is due
diligence?
2. The Tribunal’s view on the genuine
\fNORSTAR (JUDGMENT) 13
link is this.
3. Third.
\fNORSTAR (JUDGMENT) 14
l4. not this one
4. Fourth, genuine link again and genuine link.
\fNORSTAR (JUDGMENT) 15
6. Sixth.
Done.
\f""").translate(it.SPACES)

print("registration")
version = json.loads((ROOT / "plugins/itlos/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
check("UA names skill and plugin version", it.USER_AGENT.startswith(f"itlos-skill/{version} ("), True)

print("cases")
cases = it.parse_case_list(LIST)
check("numbers", [c["numbers"] for c in cases], [[25], [3, 4], [2], [1]])
check("title is plain text", cases[0]["title"], 'The M/V "Norstar" Case (Panama v. Italy)')
for q in ("25", "No. 25", "Case No. 25", "C25", "norstar", "Panama v Italy"):
    check(f"resolve {q!r}", it.resolve_case(q, cases)["numbers"], [25])
check("resolve 4", it.resolve_case("4", cases)["numbers"], [3, 4])
check("resolve '3 & 4'", it.resolve_case("Nos 3 & 4", cases)["numbers"], [3, 4])
check("ambiguous name lists both", stops(lambda: it.resolve_case("SAIGA", cases)).count("SAIGA"), 2)
check("unknown number", "goes to No. 25" in stops(lambda: it.resolve_case("99", cases)), True)

PAGES = {it.PAGES["en"]["list"]: LIST, it.PAGES["fr"]["list"]: wrap(entry("Affaires Nos 3 &amp; 4", "Thon \u00e0 nageoire bleue", "/fr/x/"))}
it.page = lambda path: PAGES[path]
check("title words in the other language", "Southern Bluefin" in run("cases", "thon"), True)

print("case page")
overview, docs, subs = it.parse_case_page(CASE25, BASE + "case-no-25/")
check("overview keeps emphasis", "judge *ad hoc*." in overview, True)
check("documents", [(d["type"], d["title"]) for d in docs], [
    ("written", "Application submitted by the Republic of Panama"),
    ("oral", "ITLOS/PV.18/C25/1/Rev.1 - 10 September 2018 a.m."),
    ("judgment", "Judgment of 10 April 2019"), ("opinion", "Declaration of Judge Jesus"),
    ("opinion", "Dissenting opinion of Judge X"), ("press", "ITLOS/Press 236 - Norstar")])
check("only the sub-page is followed", subs, [("Preliminary Objections", BASE + "case-no-25/case-no-25-preliminary-objections/")])
for section, title, want in (
        ("Advisory Opinion", "Advisory Opinion of 21 May 2024", "advisory-opinion"),
        ("Advisory Opinion", "Declaration of Judge Jesus", "opinion"),
        ("Orders", "Order of 3 December 2001", "order"),
        ("Orders", "Joint separate opinion of Judges A and B", "opinion"),
        ("Institution of Proceedings", "Request for Advisory Opinion", "written"),
        ("Arrêt", "Arrêt du 10 avril 2019", "judgment"),
        ("Ordonnances", "Opinion individuelle de M. Wolfrum", "opinion"),
        ("Avis consultatif", "Avis consultatif du 1er février 2011", "advisory-opinion"),
        ("Reports on Compliance with the Provisional Measures Prescribed", "Report of Italy", "report"),
        ("Communiqués de presse", "TIDM/Presse 12", "press")):
    check(f"classify {title!r}", it.classify(section, title), want)

PAGES = {it.PAGES["en"]["list"]: LIST, BASE + "case-no-25/": CASE25,
         BASE + "case-no-25/case-no-25-preliminary-objections/": SUB25, it.PAGES["en"]["search"]: FORM,
         it.PAGES["en"]["docket"]: wrap(entry("Case No. 2", "x", BASE + "case-no-2/"))}
it.page = lambda path: PAGES[path]
sent, fetched = [], []


def fake_request(url, data=None, timeout=60):
    sent.append(urllib.parse.parse_qsl(data.decode(), keep_blank_values=True))
    return HITS.encode()


def fake_fetch(url, bulk=False):
    fetched.append(url)
    return Path("x/doc.pdf"), JUDGMENT


it.request, it.fetch = fake_request, fake_fetch
out = run("case", "25")
check("sub-page documents carry the phase", "Preliminary Objections / Judgment\n  [7] (judgment) Judgment of 4 November 2016" in out, True)
check("press releases are counted, not listed", ("ITLOS/Press" in out, "1 press releases" in out), (False, True))
out = run("case", "25", "--press")
check("--press lists only press releases, numbered last", ("[8] (press)" in out, "(judgment)" in out), (True, False))
check("pending comes from the docket", "No. 2 " in run("cases", "--pending") and "Norstar" not in run("cases", "--pending"), True)
check("two judgments: asks", "2 documents match" in stops(lambda: it.main(["get", "25"])), True)
out = run("get", "25", "--match", "preliminary", "--type", "judgment")
check("--match narrows by phase", fetched[-1], DOCS + "25/po_j.pdf")
check("get: citation and paragraphs", ("ITLOS Reports 2018–2019, p. 10" in out, "1-6; number not recognised (the text is there, after the paragraph before it): 5" in out), (True, True))

print("citations, pages without text")
check("ligature label", it.official_citation("Of\ufb01cial citation:\nX, p. 10\n----\n"), "X, p. 10")
check("garbled label", it.official_citation("Offf\u0133icial citation:\nX, p. 332\n---Mode offf\u0133iciel"), "X, p. 332")
pages = lambda first: "".join(f"HEAD {n}\ntext\n\f" for n in range(first, first + 6))
C25, C2, J, WP = {"numbers": [25]}, {"numbers": [2]}, {"type": "judgment", "title": "Judgment of 1 May 2019"}, {"type": "written", "title": "Reply"}
check("slip version", "this file's own" in it.citation_lines(C25, J, pages(1)), True)
check("Reports pages without a citation", "starts on printed page 4" in it.citation_lines(C25, J, pages(4)), True)
check("OCR warning only for scanned volumes", ["scanned volume" in it.citation_lines(c, J, JUDGMENT) for c in (C25, C2)], [False, True])
check("no Reports pages for a pleading", it.citation_lines(C25, WP, pages(4)).startswith("Not a decision"), True)
which, it.shutil.which = it.shutil.which, lambda name: None
check("pages without text", it.textless_pages(Path("x"), "x" * 99 + "\f12\f" + "y" * 99 + "\f"), [2])
it.shutil.which = which

print("paragraphs")
ps = it.paragraphs(JUDGMENT)
check("numbers", [n for n, _ in ps], [1, 2, 3, 4, 6])
check("para 1 is the body's, not the contents' or the quoted one", JUDGMENT[ps[0][1]:][:8], "1. By an")
check("printed pages", it.printed_pages(JUDGMENT)[1:5], [11, 12, 13, 14])
check("page break is marked", it.para_text(JUDGMENT, 2, 2),
      "[para. 2, PDF page 3, printed page 12 to 13]\n2. The Tribunal’s view on the genuine\n\n[PDF page 4]\nNORSTAR (JUDGMENT) 13\nlink is this.")
check("unrecognised number", it.para_text(JUDGMENT, 5, 5).startswith("[number not recognised: 5."), True)
check("... shows the text before it", "4. Fourth" in it.para_text(JUDGMENT, 5, 5), True)
check("past the end", it.para_text(JUDGMENT, 9, 9), "The last paragraph number recognised is 6: no para. 9 was found. In a scan, look at the last pages.")
check("OCR digits", [n for n, _ in it.paragraphs("l. A\n2. B\n3. C\n4. D\n5. E\n6. F\n7. G\n8. H\n9. I\n10. J\n1,1,. K\n1.2. L\n13. M\n")],
      list(range(1, 14)))
check("no-break and tab separators", [n for n, _ in it.paragraphs("1. A\n2.\t\x07\nB\n3. C\n")], [1, 2, 3])
check("French body marker", it.paragraphs("1. Obligation 5\n2. Autre 6\nrend l\u2019avis consultatif ci-apr\u00e8s :\n1. Par lettre\n2. B\n3. C\n")[0][1] > 40, True)
check("unnumbered text", it.paragraphs("First.\nSecond.\n"), [])
check("ranges", it.para_ranges("55, 57-58"), [(55, 55), (57, 58)])
check("bad range", stops(lambda: it.para_ranges("x")) is not None, True)
check("scan", (it.is_scan("\f\f\f"), it.is_scan("The Tribunal finds. " * 20 + "\f")), (True, False))

print("search")
action, ids, year = it.parse_form(FORM)
check("form action", action, "/en/main/advanced-search/?tx_fsadvancedsearch_search%5Baction%5D=list&cHash=abc")
check("case ids come from the number, not the title", ids, {3: "25", 4: "25", 25: "46"})
check("latest year", year, "2026")
total, hits = it.parse_hits(HITS)
check("hits", (total, hits[0]), (2, {"url": DOCS + "25/j.pdf", "title": "C25 Judgment 20190410", "case": "Case No. 25",
                                    "type": "Judgments", "date": "10 April 2019"}))
P = "tx_fsadvancedsearch_search"
out = run("search", "genuine  link", "--case", "25", "--excerpts")
form = sent[-1]
check("query, one space", (f"{P}[fs_search_string]", "genuine link") in form, True)
check("decisions only by default", [v for k, v in form if "type_filter" in k], ["20", "92", "19", "21"])
check("case filter", [v for k, v in form if "case_filter" in k], ["fs_case_filter_on", "46"])
check("a paragraph is shown once, all hits counted",
      (out.count("- para. 4-5 (number unclear, check the PDF), PDF page 5, printed page 14: ..."), out.count("(3 occurrences in all;")), (2, 2))  # one runs over a page break
check("a file the case page does not link is marked once", out.count("NOT THE CASE PAGE'S COPY"), 1)
n = len(fetched)
out = run("search", "Tribunal's", "--all-docs", "--since", "2010")
check("no excerpts, no downloads", len(fetched), n)
check("--all-docs sends no type filter", [v for k, v in sent[-1] if "type_filter" in k], [])
check("--since", (f"{P}[fs_year_from]", "2010") in sent[-1], True)
check("--occurrences 0 shows all", run("search", "i", "--excerpts", "1", "--occurrences", "0").count("\n  - ") > 3, True)
check("says where the excerpts stop", "only the first 1 documents were opened" in run("search", "link", "--excerpts", "1"), True)
real, HITS3 = it.parse_hits, (5, it.parse_hits(HITS)[1])
it.parse_hits = lambda s: HITS3
out = run("search", "x")
check("count higher than the list", ("counts 5 but lists only 2" in out, "raise --limit" in out), (True, False))
it.parse_hits = real
out = run("search", "Tribunal's", "--all-docs", "--since", "2010")
check("apostrophe hint", 'Rerun as "Tribunal_s"' in out, True)
check("apostrophes match either way locally", it.excerpts(JUDGMENT, "Tribunal's")[0], 1)
check("_ is a wildcard", it.excerpts(JUDGMENT, "Tribunal_s")[0], 1)
check("a word divided at the line end", it.excerpts(JUDGMENT, "instituted proceedings")[0], 1)
check("a hyphenated word divided at its hyphen", it.excerpts("1. A\n2. the non-\nappearance of\n3. C\n", "non-appearance")[0], 1)
check("a paragraph over two pages counts once", it.excerpts("1. A\n2. the link\n\fand the link\n3. C\n\f", "link")[1:],
      (["para. 2, PDF page 1: ...1. A 2. the link and the link 3. C..."],))
check("phrase across lines", it.excerpts(JUDGMENT, "due diligence")[0], 1)

PAGED = "".join(f"M/V X (JUDGMENT) {n}\n\n{n}. The Tribunal notes point {n} here,\nand then it goes on from {'abcdef'[n]} to the\n\f" for n in range(1, 6)) + "M/V X (JUDGMENT) 6\n\nnext step of the reasoning.\n6. End.\n\f"
check("a phrase over a page break", [(n, x[0].split(": ...")[0].split(", ", 1)[1]) for n, x in [it.excerpts(PAGED, "goes on from f to the next step")]],
      [(1, "PDF page 5, printed page 5, running on to PDF page 6")])

print("digest")
DIGEST = ("2\nTABLE DES MATIÈRES\nPage\nPremière partie : résumé des affaires 6\n\f"
          "2\nTABLE OF CONTENTS\nPage\nFirst Part – Summary of the Cases 6\nCase No. 1: M/V “SAIGA” (Saint Vincent and the\n"
          "Grenadines v. Guinea) 7\n\f"
          "5\n2. Mesures conservatoires de la Cour\n(article 290) 8\n\f"
          "5\nSecond Part – Excerpts of Jurisprudence 8\n2. Provisional measures of the Tribunal (article 290, paragraph 5, of the\n"
          "Convention)\n8\nIndex of Keywords 9\n\f"
          "8\nles mesures et la procédure des affaires\n\f8\nthe measures and the procedure for the cases: due\ndiligence\n\f"
          "9\nDiligence requise 8 et la\n\f9\nStandard of due diligence and the like 8\n\f")
en = it.split_digest(DIGEST, "en")
check("English pages", sorted(en), [2, 5, 8, 9])
check("French pages", it.split_digest(DIGEST, "fr")[8].strip(), "les mesures et la procédure des affaires")
check("contents", it.digest_toc(en), [
    (6, "First Part – Summary of the Cases"), (7, "Case No. 1: M/V “SAIGA” (Saint Vincent and the Grenadines v. Guinea)"),
    (8, "Second Part – Excerpts of Jurisprudence"),
    (8, "2. Provisional measures of the Tribunal (article 290, paragraph 5, of the Convention)"), (9, "Index of Keywords")])
check("a heading that runs on below its page number", it.digest_toc({5: "23. Good faith\n329\n(article 300)\n30. Legal effect of\n340\nresolutions\n\nIndex of Keywords 341\n"}),
      [(329, "23. Good faith (article 300)"), (340, "30. Legal effect of resolutions"), (341, "Index of Keywords")])
PAGES[it.DIGEST] = wrap('<p>The <a href="/fileadmin/digest.pdf">Digest</a></p>')
it.fetch = lambda url, bulk=False: (Path("d.pdf"), DIGEST)
out = run("digest", "due", "diligence")
check("index entry and page", ("Standard of due diligence and the like 8" in out, "(pp. 8-8): 8 (1)" in out), (True, True))

print("jurisdiction pages")


def card(name, text):
    return (f'<h5><button class="btn">\n<span>\n{name}\n</span></button></h5><div><div class="card-body">{text}</div></div>'
            "<!-- /TEXT -->")


PAGES[it.DECLARATIONS.format(287)] = wrap(card("Norway", "<p>chooses the <em>Court</em>.&nbsp;</p>") + card("Nigeria", "<p>x</p>"))
out = run("declarations", "287", "norway")
check("one State", ("# Norway\nchooses the *Court*." in out, "Nigeria" in out), (True, False))
check("no entry", "No entry for 'Atlantis' among the 2" in run("declarations", "287", "Atlantis"), True)
PAGES[it.AGREEMENTS] = wrap("<h2>(A) Multilateral</h2>" + card("Fish Stocks Agreement", "<p>Article 30</p>")
                            + "<h2>(B) Bilateral</h2>" + card("Norfra", "<p>Norway and Belgium</p>"))
check("groups", [c[0] for c in it.parse_cards(PAGES[it.AGREEMENTS])], ["(A) Multilateral", "(B) Bilateral"])
check("falls back to the text", "No title matches. These have the words in their text:\n(B) Bilateral\n  - Norfra" in run("agreements", "Belgium"), True)


print("could A sue B")
PAGES[it.DECLARATIONS.format(287)] = wrap("".join(card(n, f"<p>{t}</p>") for n, t in (
    ("Cabo Verde", "CV287"), ("Congo", "CG287"), ("Democratic Republic of the Congo", "CD287"), ("Guinea-Bissau", "GW287"),
    ("Nigeria", "NG287"), ("Norway", "NO287"), ("Russian Federation", "RU287"), ("Saint Vincent and the Grenadines", "VC287"),
    ("United Kingdom of Great Britain and Northern Ireland", "GB287"), ("United Republic of Tanzania", "TZ287"))))
PAGES[it.DECLARATIONS.format(298)] = wrap(card("Equatorial Guinea", "<p>GQ298</p>") + card("Norway", "<p>NO298</p>"))
PAGES[it.AGREEMENTS] = wrap("<h2>(A) Multilateral</h2>" + card("Fish Stocks Agreement", "<p>Norway and Nigeria</p>")
                            + "<h2>(B) Bilateral</h2>" + card("Treaty between the Republic of Cape Verde and Senegal", "<p>CVSN</p>")
                            + card("Agreement between Norway and Belgium", "<p>NOBE</p>"))
cards = it.declaration_cards("287")
for q, want in (("Congo", ["Congo"]), ("DRC", ["Democratic Republic of the Congo"]), ("UK", ["United Kingdom of Great Britain and Northern Ireland"]),
                ("Russia", ["Russian Federation"]), ("St. Vincent", ["Saint Vincent and the Grenadines"]), ("Cape Verde", ["Cabo Verde"]),
                ("Guinea", []), ("Niger", []), ("Ireland", []), ("United", ["United Kingdom of Great Britain and Northern Ireland",
                                                                        "United Republic of Tanzania"])):
    check(f"State {q!r}", [c[1] for c in it.find_state(q, cards)], want)
out = run("jurisdiction", "Cape Verde", "Senegal")
check("both roles, agreement under the old name", ("# Cabo Verde (applicant)" in out, "CV287" in out, "# Senegal (respondent)" in out, "CVSN" in out, "NOBE" in out),
      (True, True, True, True, False))
check("no declaration: Annex VII, and a warning about the name", ("deemed to have accepted Annex VII" in out, "CAUTION: 'Senegal'" in out, "CAUTION: 'Cape" in out),
      (True, True, False))
out = run("jurisdiction", "Norway", "Russia")
check("all texts, no shared agreement", [x in out for x in ("NO287", "NO298", "RU287", "None on the list has both", "1 multilateral")], [True] * 5)
check("says what is not checked", "NOT CHECKED HERE" in out, True)
check("ambiguous name stops", "matches several States" in stops(lambda: it.main(["jurisdiction", "Norway", "United"])), True)

print("download brake")
it._write(it.cache_dir() / "downloads.log", "\n".join([f"{it.time.time():.0f}"] * it.BULK_LIMIT).encode())
check("stops at the limit", stops(lambda: it.download_brake(False)).startswith("STOPPED"), True)
it.BULK_PAUSE = 0
check("--bulk goes on", stops(lambda: it.download_brake(True)), None)

print("URLs")
check("spaces and accents are encoded", it.absolute("/fileadmin/a b/é.pdf"), "https://www.itlos.org/fileadmin/a%20b/%C3%A9.pdf")
check("query and existing escapes are kept", it.absolute("/x/?a%5Bb%5D=1&c=2"), "https://www.itlos.org/x/?a%5Bb%5D=1&c=2")


# audit of 25 December 2026
GAP = "".join(f"{n}\n{'The Tribunal notes the text. ' * 40}\n\f" for n in (22, 23, 24, 25, 27, 28, 29, 30))
check("a printed page the file lacks", it.missing_pages(GAP), [26])
COVER = "Cover\f\f" + "".join(f"{n}\n{'The Tribunal notes the text. ' * 40}\n\f" for n in range(230, 236))
check("covers are not counted", "printed page 230" in it.citation_lines(C25, J, COVER), True)
check("no numbers recognised", "no page numbers were recognised" in it.citation_lines(C25, J, "Text without numbers\f"), True)
check("the French site's headings", [it.classify("Avis consutatif", "Avis consultatif du 2 avril 2015"), it.classify("Pièces de la procédure orale", "TIDM/PV.1"),
                                     it.classify("Ordonnance", "Opinon dissidente de M. Golitsyn")], ["advisory-opinion", "oral", "opinion"])
SCAN = "".join(f"{n}. The Tribunal notes the text here.\n\n" for n in range(1, 8)) + "B. These observations should not be construed.\n\f"
check("the scans read 8. as B.", it.paragraphs(SCAN)[-1][0], 8)

print(f"\n{failures} failure(s)")
sys.exit(1 if failures else 0)
