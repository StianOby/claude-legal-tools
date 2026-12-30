#!/usr/bin/env python3
"""Offline tests for scripts/esa.py (no network). The answers have the shape of
eftasurv.int's interface in December 2026; names and numbers are invented.
Run: python tests/esa/test_esa.py
"""

import io
import json
import os
import sys
import tempfile
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path

os.environ["ESA_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins" / "esa" / "skills" / "esa"
sys.path.insert(0, str(SKILL / "scripts"))
import esa  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def run(*argv):
    """(output, the message it stopped with)"""
    out, msg = io.StringIO(), ""
    with redirect_stdout(out):
        try:
            esa.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


def doc(no, title, type_, case="90001", date=1700000000, country="NO", file=None, **more):
    r = {"title": title, "type": type_, "caseNumber": case, "caseName": "Aland - Widgets", "number": no, "date": date,
         "attachment": {"url": f"/cms/sites/default/files/documents/gopro/{file or no.strip()}.pdf", "description": ""}, **more}
    if country:
        r["country"] = {"code": country, "name": esa.COUNTRIES[country]}
    if date is None:
        del r["date"]
    return r


DOCUMENTS = [
    doc("1000009", "Case 90009: College Decision 168/25/COL - Closure", "College Decision ", "90009", 1760000000, "IS"),
    doc("1000003", "College Decision No 070/25/COL - Corrigendum to College Decision No 068/25/COL", "College Decision", date=1750000000),
    doc("1000002", "Case 90001: College Decision 068/25/COL - Aid to widgets", "College Decision", date=1740000000),
    doc("1000012", "Consolidated version of College Decision 06825COL", "Correspondence Out", date=1739000000),
    doc("1000004", "Annex I to College Decision 068/25/COL", "General", date=1740000000),
    doc("1000001", "Reply to letter of formal notice", "Correspondence inn ", date=1730000000),
    doc("1000005", "GBER 1/2025/ENV", "Correspondence Out", "90005", 1729000000, file="ENV_1"),
    doc("1000005 ", "GBER 1/2025/ENV", "Correspondence Out", "90005", 1729000000, file="ENV_2"),
    doc("1000007", "Note on R&D aid", "General", "90001, 90007", None, None),
    doc("1000008", "Unrelated", "General", "190001", 1600000000),
]
REGISTER = [
    {"title": "Aid to widgets", "alias": "/r/widgets", "number": "068/25/COL", "date": 1740000000, "decisionType": "Negative"},
    {"title": "Aid to gadgets", "alias": "/r/gadgets", "number": " 168/1995/COL ", "date": 800000000, "decisionType": "No objections",
     "decisionEftaProcedure": "<p>E-1/96</p>"},
    {"title": "Aid to coasts", "alias": "/r/coasts", "number": "072/18/COL", "date": 1530000000},
    {"title": "Aid to ships", "alias": "/r/ships", "number": "215/06/COL", "date": 1150000000},
    {"title": "Aid to barns", "alias": "/r/barns", "number": "106/95/COL", "date": 800000000, "decisionType": "Negative"},
]
NEWS = [{"title": "ESA tells Norway about widgets", "alias": "/newsroom/updates/widgets", "summary": "A reasoned opinion.", "date": 1760000000},
        {"title": "ESA tells Iceland about widgets", "alias": "/newsroom/updates/old", "summary": "A reasoned opinion.", "date": 1600000000}]
ACTS = [
    {"eftasurvEuReference": "95/467/D", "eftasurvCelexNumber": "31995D0467", "eftasurvActType": "Decision", "title": "Decision X",
     "eftasurvImplStatusIceland": "NAN", "eftasurvImplStatusLiechtenstein": "NAN", "eftasurvImplStatusNorway": "NAN"},
    {"eftasurvEuReference": "96/71", "eftasurvCelexNumber": "31996L0071", "eftasurvActType": "Directive", "title": "Directive Y",
     "eftasurvImplStatusIceland": "NON", "eftasurvImplStatusLiechtenstein": "FUL", "eftasurvImplStatusNorway": "FUL",
     "eftasurvNationalMeasuresNor": '<div class="national-measures-wrapper"><div><strong> National measures in English: </strong>Widget '
                                    'Act</div><div><strong> National measures - original language: </strong></div></div>',
     "eftasurvComplianceDate": "16.12.1999"},
]
# the markup of ESA's page in December 2026, shortened
GUIDELINES = """<p>ESA adopts guidelines (*).</p><h2>List of guidelines</h2><h3><strong>Procedural Rules</strong></h3><table><thead><tr><th>Document
name</th><th>Date of adoption</th></tr></thead><tbody><tr><td><a class="external" href="http://eur-lex.europa.eu/legal-content/EN/TXT/?uri=uriserv:OJ.L_.2012.082.01.0007.01.ENG&amp;toc=OJ:L:2012:082:TOC">Guidelines
on Best Practice</a></td><td>16.12.2009</td></tr><tr><td><a href="/cms/sites/default/files/documents/Recovery.pdf">Recovery of aid</a></td><td>17.12.2008</td></tr></tbody></table>
<h3><strong>&nbsp;Horizontal Rules</strong></h3><table><thead><tr><th>Document name</th><th>Date of adoption</th></tr></thead><tbody>
<tr><td><a href="https://www.eftasurv.int/cms/sites/default/files/documents/C_2022.pdf">Guidelines for broadband</a> <a href="https://www.eftasurv.int/cms/sites/default/files/documents/Annex.pdf">(Annex&nbsp;I - IV)</a>&nbsp;(*)</td>
<td>8.2.2023&nbsp;(<a class="external" href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=uriserv%3AOJ.L_.2023.214.01.0177.01.ENG&amp;toc=OJ%3AL%3A2023%3A214%3ATOC">amended 31.8.2023</a>)</td></tr>
<tr><td><a href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ:L_202502525"><span>Clean deal </span>(*)</a></td><td><a href="https://www.eftasurv.int/cms/sites/default/files/documents/D%20121.pdf">9.7.2025</a></td></tr>
<tr><td><a class="external" href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3AE2023C0152&amp;qid=1">Airports</a><a href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3AE2023C0152&amp;qid=2">&nbsp;</a></td><td>28.5.2014<br>(amended)</td></tr>
<tr><td>See also: <a class="external" href="http://ec.europa.eu/grids.html">Grids</a></td><td>2016-2017</td></tr></tbody></table>"""
asked = []


def filtered(rows, q, fields):
    for key, get in fields.items():
        if key in q:
            rows = [r for r in rows if q[key].lower() in str(get(r) or "").lower()]
    return rows


def answer(url, timeout=60, tries=3):
    """The interface: filters match a substring, an unknown one is ignored."""
    asked.append(url)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    s = dict(urllib.parse.parse_qsl(q.get("search", "")))
    path, size = q["url"], 4
    if path == esa.GUIDELINES:
        return json.dumps({"title": "State aid guidelines", "body": GUIDELINES}).encode()
    if path == "/r/widgets":
        return json.dumps(REGISTER[0] | {"decisionOjReference": '<a href="https://example.org/oj?a=1&amp;b=2">L 1 p. 1</a>', "country": {"name": "Norway"},
                                         "body": "<p>ESA <em>found</em> aid.</p>", "relatedDocuments": [DOCUMENTS[2]]}).encode()
    if path == "/r/coasts":
        return json.dumps(REGISTER[2] | {"relatedDocuments": [doc("1000020", "College Decision 072.2018 - 72-18-COL", "General")]}).encode()
    if path == "/r/ships":
        return json.dumps(REGISTER[3] | {"decisionOjReference": '<a href="https://example.org/?uri=CELEX:E2006C1221(04)">C 314 p. 115</a>'}).encode()
    if path == "/newsroom/updates/widgets":
        return json.dumps(NEWS[0] | {"number": "PR(25)1", "body": "<p>ESA has delivered a <strong>reasoned opinion</strong>.</p>"}).encode()
    if path == "/newsroom/updates/old":
        return json.dumps(NEWS[1] | {"body": "<p>Text.</p>"}).encode()
    if path == esa.NEWS:
        rows = filtered(NEWS, s, {"q": lambda r: r["title"] + r["summary"]})
    elif path == esa.DOCS:
        rows = filtered(DOCUMENTS, s, {"name": lambda r: r["title"], "caseName": lambda r: r["caseName"], "caseNumber": lambda r: r["caseNumber"],
                                       "number": lambda r: r["number"], "type": lambda r: r["type"], "country": lambda r: (r.get("country") or {}).get("code")})
    elif path == esa.AID:
        rows = filtered(REGISTER, s, {"q": lambda r: r["title"] + r["number"]})
    else:
        rows = filtered(ACTS, s, {"q": lambda r: r["title"], "eu_ref": lambda r: r["eftasurvEuReference"], "celex_num": lambda r: r["eftasurvCelexNumber"],
                                  "impl_status_icel": lambda r: r["eftasurvImplStatusIceland"]})
    page = min(int(s.get("page", 1)), max(1, -(-len(rows) // size)))
    return json.dumps({"title": "t", "listing": {"data": {"page": page, "nodesPerPage": size, "nodesCount": len(rows),
                                                          "nodes": rows[(page - 1) * size:page * size]}}}).encode()


esa.request = answer
# the text of a PDF, without needing one
TEXT = "Page 1\n(1) First.\n(2) The State argues.\n(3) ESA finds aid.\n(4) Done.\n" + "word " * 60 + "\n\f"
esa.fetch = lambda url: (Path(url), TEXT)

print("versions")
version = json.loads((ROOT / "plugins/esa/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
check("User-Agent has the plugin's version", f"esa-skill/{version} " in esa.USER_AGENT, True)

print("decision numbers")
for s, want in {"068/25/COL": (68, "25"), "68/25": (68, "25"), "Decision No 68/2025/COL": (68, "25"), "College Decision 90/94/COL": (90, "94"),
                "68-25-COL": (68, "25"), "91314": None, "Hurtigruten": None}.items():
    check(s, esa.col_number(s), want)
pat = esa.col_pattern(68, "25")
check("forms in titles", [bool(pat.search(t)) for t in ("068/25/COL", "77 068 25 COL", "Decision_068-25-COL", "06825COL", "68/2025/COL")], [True] * 5)
check("not in others", [bool(pat.search(t)) for t in ("168/25/COL", "068/24/COL", "16825COL", "68/25")], [False] * 4)

print("whose document")
for t, title, want in (("Correspondence In1", "", esa.IN), ("Corresondence in", "", esa.IN), ("Rely to LFN and RDO", "", esa.IN), ("Corespondenec out", "", esa.ESA),
                       ("Correspondance out", "", esa.ESA), ("Correspondence Out", "GBER 1/2025/ENV", esa.IN), ("Reasoned opinion ", "", esa.ESA),
                       ("Reply from NOR re. Letter of Formal Notice", "", esa.IN), ("Reply", "", esa.UNKNOWN), ("Written Observations", "", esa.UNKNOWN),
                       ("Decision", "207-15-COL", esa.ESA), ("Decision", "Ministry decision", esa.UNKNOWN), ("Request for Information", "", esa.ESA),
                       ("Request for access to document(s)", "", esa.IN), ("Internal Memorandum", "", esa.INTERNAL), ("General", "College Decision 1/20/COL", esa.ESA),
                       ("General", "Annex I to College Decision 1/20/COL", esa.UNKNOWN), ("Written Observations", "Case E-1/20 - ESA Written Observations", esa.ESA),
                       ("Reply", "Case E-1/20 - ESA v Norway - Reply", esa.ESA), ("Rejoinder", "Case E-1/20 - ESA v Norway", esa.UNKNOWN),
                       ("Defence", "Case E-1/20 - Widgets AS v ESA", esa.ESA), ("Application", "Case E-1/20 - Widgets AS v ESA", esa.UNKNOWN)):
    check(f"{t} / {title}", esa.author({"type": t, "title": title}), want)

check("title and record", (esa.disagrees(doc("1", "Case 90002: College Decision 1/25/COL - Iceland", "Reasoned opinion")),
                          esa.disagrees(doc("1", "Case 90001: College Decision 1/25/COL - Norway", "Reasoned opinion"))),
      ("the title says Case 90002, the database Case 90001; the title says Iceland, the database Norway", ""))
check("annexes", [esa.annexed({"title": t}) for t in ("Annex I to College Decision 1/25/COL", "Case 1: College Decision 1/25/COL - Annex II - Methodology",
                                                     "Follow-up letter - Annex VI - Social Security")], [True, True, False])

print("find")
out, _ = run("find", "R&D")
check("an ampersand reaches the filter", "doc 1000007" in out, True)
out, _ = run("find", "aland")
check("every page is read, once per file", out.count("    doc "), 10)
check("files that share a number", ("doc 1000005#1" in out, "doc 1000005#2" in out), (True, True))
check("undated last", out.rfind("undated") > out.rfind("2020-09-13"), True)
out, _ = run("find", "aland", "--since", "2025")
check("--since", ("1000002" in out, "1000001" in out, "1 of them can be from the period" in out, out.count("1000007")), (True, False, True, 1))
check("--word", (": 0 documents" in run("find", "widget", "--word")[0], ": 0 documents" in run("find", "widgets", "--word")[0]), (True, False))
check("formal steps point to the news", "`news reasoned opinion --since 2025`" in run("find", "--type", "reasoned-opinion", "--since", "2025")[0], True)
most, esa.MAX_PAGES = esa.MAX_PAGES, 1
check("a cut search says so", "READ SO FAR" in run("find", "aland", "--refresh")[0], True)
check("the state aid register is read to the end all the same", "2 decisions" in run("stateaid", "--decision", "negative", "--refresh")[0], True)
esa.MAX_PAGES = most
most, esa.AID_PAGES = esa.AID_PAGES, 1
check("or says that it is not", "READ SO FAR" in run("stateaid", "--decision", "negative", "--limit", "5", "--refresh")[0], True)
esa.AID_PAGES = most
check("no hit is not proof", "does not mean" in run("find", "zzz")[0], True)
check("nothing asked", "Give a word" in run("find")[1], True)

print("case")
out, _ = run("case", "90001")
check("only that number, also in a list of numbers", ("1000007" in out, "1000008" in out, "6 public documents" in out), (True, False, True))
check("oldest first", out.index("doc 1000001") < out.index("doc 1000002") < out.index("doc 1000003"), True)
out, _ = run("case", "ESA Case 90001", "--esa-only")
check("--esa-only", ("doc 1000001" in out, "doc 1000002" in out, f"{out.count('    doc ')} public documents from ESA by type, of 6 in all" in out), (False, True, True))
check("a decision number is refused", "use `decision`" in run("case", "068/25/COL")[1], True)

print("decision")
out, _ = run("decision", "68/25/COL")
check("the register and every form of the title", [n in out for n in ("Negative", "1000002", "1000003", "1000004", "1000012", "1000009")], [True] * 5 + [False])
check("OJ link unescaped, description kept", ("https://example.org/oj?a=1&b=2" in out, "ESA *found* aid." in out), (True, True))
check("a year of four digits in the register", [e["alias"] for e in esa.register_entries(168, "95")], ["/r/gadgets"])
check("the register's related document, when no title search finds it", "Document No 1000020" in run("get", "72/18/COL")[0], True)
check("only in the Official Journal", "E2006C1221(04)" in run("get", "215/06/COL")[1], True)
check("a case number before 'College' is no decision number", bool(esa.col_pattern(923, "24").search("Case 92324 College letter")), False)
check("unknown", "No College Decision 999/25/COL" in run("decision", "999/25/COL")[0], True)

print("documents")
out, _ = run("para", "068/25/COL", "3")
check("the decision, not its corrigendum, annex or consolidated version", ("Document No 1000002" in out, "(3) ESA finds aid." in out or "3) ESA finds aid." in out), (True, True))
check("the others are named", ("doc 1000003" in out, "doc 1000012" in out), (True, True))
check("a State's letter is marked", "NOT ESA'S VIEW" in run("get", "1000001")[0], True)
check("a number that two files share", "1000005#2" in run("get", "1000005")[1], True)
check("the second of them", "ENV_2" in run("get", "1000005#2")[0], True)
check("another site is refused", "Only files on eftasurv.int" in run("get", "https://example.org/cms/sites/x.pdf")[1], True)
check("a case number", "case 90001" in run("get", "90001")[1], True)

check("several documents, one missing", [x in run("grep", "1000001,999999,1000002", "aid")[0] for x in ("=== 1000001", "NOT SEARCHED: 999999", "=== 1000002")], [True] * 3)
check("a comma list keeps the phrase", run("grep", "1000001", "ESA finds")[0].count("1 occurrence of 'ESA finds'"), 1)

print("numbers and headings in the text")
body = "word " * 40
text = ("I. FACTS\n1. Procedure\n(1) " + body + "\nsuch as:\n4) Land fee\n5) Zoning fee\n(2) " + body + "end.\n5.5 Selectivity and competitive\ndistortions\n(3) " + body
        + "\n\n2. Assessment\n2.1.2 Selectivity\n(4) The measure is selective. " + body + "\n\f")
check("a paragraph begins at its bracket", [text[p:p + 3] for _, p in esa.pt.paragraphs(text)], ["(1)", "(2)", "(3)", "(4)"])
check("headings, not list items", [h for _, h in esa.pt.headings(text, 0, len(text), esa.pt.paragraphs(text))],
      ["I. FACTS", "1. Procedure", "5.5 Selectivity and competitive distortions", "2. Assessment", "2.1.2 Selectivity"])
check("no bracket left behind", esa.pt.para_text(text, 1, 2).count("(\n"), 0)
para = esa.pt.para_text(text, 2, 4)
check("a heading is marked, not left in the paragraph", ("[heading: 5.5 Selectivity and competitive distortions]" in para, "end.\n5.5" in para,
                                                         "[heading: 2. Assessment]\n[heading: 2.1.2 Selectivity]" in para), (True, False, True))
check("the heading of a passage", "[under: 2.1.2 Selectivity] para. 4" in esa.pt.excerpts(text, "selective", heads=True)[1][0], True)
letter = "".join(f"{n}. Please explain this\n" + "word " * 300 + "\n" for n in range(1, 6)) + "\f"
check("questions are not paragraphs", (esa.pt.paragraphs(letter), "numbers 1-5" in esa.other_numbers(letter)), ([], True))

late = "word " * 900 + "\n" + "".join(f"{n}. a quoted item\n" for n in range(1, 9)) + "word " * 300 + "\f"
check("a list late in the text is not paragraphs", (esa.pt.paragraphs(late), "numbers 1-8" in esa.other_numbers(late)), ([], True))
real = "".join(f"({n}) The Authority finds this.\n" + {3: "2.1.3.7 25% tax on new buildings\n", 5: "Was a bidding procedure followed - or comparable?\n",
                                                       7: "Total amount NOK 34 285\n"}.get(n, "") for n in range(1, 31)) + "\f"
heads = [h for _, h in esa.pt.headings(real, 0, len(real), esa.pt.paragraphs(real))]
check("headings with a figure or a question mark, not a sum", heads, ["2.1.3.7 25% tax on new buildings", "Was a bidding procedure followed - or comparable?"])
plain = "Text.\n\n6 Conclusion\n\nThe State has failed.\n\n7 Case C-1/14, para. 5.\n\f"
check("a heading with a number and no full stop", [h for _, h in esa.pt.headings(plain, 0, len(plain), [])], ["6 Conclusion"])
check("the heading is not in the paragraph", "bidding" in esa.pt.para_text(real, 5, 5).split("[heading")[0], False)

notes = ("The States (1) and the framework (2) are meant.\n\n(1) Iceland and Norway.\n(2) OJ L 73, p. 23.\n\f"
         "ESA will apply (3) the rules (4) to aid.\nArticle 1\n(3) OJ C 101, p. 3.\n(4) Not yet published.\n\f")
check("footnotes are not paragraphs", (esa.pt.paragraphs(notes), "footnotes" in esa.other_numbers(notes)), ([], True))
real = "(1) ESA opened the case.\n(2) See paragraph (1) above.\n(3) Norway replied.\n(4) ESA assesses the aid.\n\f"
check("paragraphs that refer to one another are", len(esa.pt.paragraphs(real)), 4)
dated = "1. The Authority finds aid.\n\f15 October 2025\n2. It is new aid.\n\f15 October 2025\n3. It is unlawful.\n\f"
check("the date at the head of a page is no heading", [h for _, h in esa.pt.headings(dated, 0, len(dated), esa.pt.paragraphs(dated))], [])

print("news")
out, _ = run("news", "reasoned opinion")
check("a list", ("widgets" in out, "/updates/old" in out), (True, True))
check("one hit shows the text", "ESA has delivered a **reasoned opinion**." in run("news", "reasoned opinion", "--since", "2025")[0], True)
check("--word", (": 2" in run("news", "opinion", "--word")[0], ": 0" in run("news", "opinio", "--word")[0]), (True, True))
check("a link", "PR(25)1" in run("news", "https://www.eftasurv.int/newsroom/updates/widgets")[0], True)
check("nothing asked", "Give a word" in run("news")[1], True)

print("date on the first page")
check("a College Decision", esa.first_page_date("Dec No: 1/14/COL\n\nEFTA SURVEILLANCE AUTHORITY DECISION\n\nof 8 May 2014\n\nconcerning"), "8 May 2014")
check("not a decision", esa.first_page_date("Letter referring to a decision of 8 May 2014"), "")

letter = "    Brussels, 4 June 2020\n    Case No: 85200\n    Document No: 1135571\n    Decision No 050/20/CCL\n\nMinistry\n\nSubject: Aid\n"
check("a decision written as a letter", esa.first_page(letter), ("050/20", "4 June 2020", "1135571"))
check("a cover letter", esa.first_page("Brussels, 4 June 2020\nDocument No: 1135571\nSubject: Reasoned opinion\nDecision No 050/20/COL is attached.\n")[0], "")
check("also with the number in its head", esa.first_page(letter, "Reasoned Opinion Cover Letter - College Decision 050/20/COL")[0], "")
check("the record has another date and number", esa.record_differs({"date": 1597708800, "number": "1148286"}, "4 June 2020", "1135571"),
      "4 June 2020, Document No 1135571")
check("the same", esa.record_differs({"date": 1591228800, "number": "1135571"}, "4 June 2020", "1135571"), "")
check("page 0", "counted from 1" in run("page", "1000001", "0")[1], True)

print("acts")
check("95/46 is not 95/467", "0 acts" in run("acts", "95/46")[0], True)
out, _ = run("acts", "1996/71")
check("1996/71 finds 96/71", "31996L0071" in out, True)
check("measures, without empty labels", ("Widget Act" in out, "original language" in out), (True, False))
check("FUL in Liechtenstein, a directive", "directly applicable" in out, False)
one, _ = run("acts", "1996/71", "--country", "NO")
check("--country shows one State", ("  Norway:" in one, "  Iceland:" in one, "  Liechtenstein:" in one), (True, False, False))
check("status filter", "31995D0467" in run("acts", "--iceland", "non")[0], False)
check("nothing asked", "Give an act" in run("acts")[1], True)

print("the Official Journal")
for text, url, want in (
        ("", "http://eur-lex.europa.eu/legal-content/EN/TXT/?qid=1513074522991&uri=CELEX:E2006C1221(04)", ("celex_id", "E2006C1221(04)")),
        ("", "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:E2021C0269&from=EN", ("celex_id", "E2021C0269")),
        ("C 2025/4340, 31.7.2025", "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3AE2025C04340&qid=1", ("celex_id", "E2025C04340")),
        ("C 2025/1424 6.3.2025", "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ:C_202501494", ("oj_ref", "OJ:C_202501494")),
        ("", "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=uriserv%3AOJ.L_.2022.277.01.0218.01.ENG&toc=x", ("page", "L", 2022, 277, 218)),
        ("C 53, p.11, 18.2.2021", "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=OJ:JOC_2021_058_R_0009&from=EN", ("page", "C", 2021, 58, 11)),
        ("C 64 19.3.2009 p. 37", "http://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:C2009/064/10", ("page", "C", 2009, 64, 37)),
        ("C 241 8.10.2009 p. 16", "", ("page", "C", 2009, 241, 16)), ("L 82 22.3.2012 p.16", "", ("page", "L", 2012, 82, 16)),
        ("C 262, p. 9-10, 7.7.2022", "", ("page", "C", 2022, 262, 9)), ("C, 123, p. 12, 5.4.2023", "", ("page", "C", 2023, 123, 12)),
        ("C41 10.2.2011 p. 51", "", ("page", "C", 2011, 41, 51)), ("L/2026/740, 26.3.2026", "", ("oj_ref", "OJ:L_202600740")),
        ("IS, NO", "https://www.efta.int/su-nr-29.pdf", None), ("-", "", None)):
    check(f"{text} {url[-30:]}", esa.oj_ref(text, url), want)
query = esa.oj_query([("page", "L", 2012, 82, 7), ("page", "L", 2012, 82, 16), ("page", "C", 2006, 314, 115), ("celex_id", "E2021C0269")])
check("one line per issue in the query", (query.count("^^xsd:gYear"), 'OJ-C> "2006"^^xsd:gYear 314 "C 314, 2006"' in query), (2, True))
check("no query when none is needed", esa.oj_query([("celex_id", "E2021C0269")]), "")
check("a decision only in the OJ goes to eurlex", 'eurlex_fetch with celex_id "E2006C1221(04)"' in run("get", "215/06/COL")[1], True)
check("also in `decision`", 'eurlex_fetch with celex_id "E2006C1221(04)"' in run("decision", "215/06/COL")[0], True)

print("guidelines")
rows = esa.guidelines()
check("sections and names", [(r["section"], r["name"], r["star"]) for r in rows], [
    ("Procedural Rules", "Guidelines on Best Practice", False), ("Procedural Rules", "Recovery of aid", False),
    ("Horizontal Rules", "Guidelines for broadband (Annex I - IV)", True), ("Horizontal Rules", "Clean deal", True),
    ("Horizontal Rules", "Airports", False), ("Horizontal Rules", "See also: Grids", False)])
check("a link given twice is shown once", rows[4]["links"][0], [("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:E2023C0152&qid=1".replace("CELEX:", "CELEX%3A").split("&qid")[0], "Airports")])
out, _ = run("guidelines")
check("the whole list", ("## Horizontal Rules" in out, "Clean deal (*) | 9.7.2025" in out, "PREFIX" in out), (True, True, False))
out, _ = run("guidelines", "broadband")
check("a PDF at ESA and an OJ page", ('get "https://www.eftasurv.int/cms/sites/default/files/documents/C_2022.pdf"' in out, "OJ L 214, 2023, p. 177" in out,
                                       "adopted the Commission's text by reference" in out, 'gYear 214 "L 214, 2023"' in out), (True,) * 4)
check("words in any order, also of the section", "Clean deal\n" in run("guidelines", "deal", "horizontal")[0], True)
check("another site", "not read by this skill: http://ec.europa.eu/grids.html" in run("guidelines", "grids")[0], True)
out, _ = run("guidelines", "xyz")
check("no hit gives the whole list, and is not proof", ('No name on the list has "xyz"' in out, "does not mean" in out, "Airports" in out), (True,) * 3)
check("counted without 'See also'", ("## Horizontal Rules (3)" in out, "5 guidelines" in out), (True, True))
check("short and Norwegian names", ["Airports\n" in run("guidelines", w)[0] for w in ("aviation", "Luftfart")] + ["for broadband" in run("guidelines", "bredb\xe5nd")[0]], [True] * 3)
check("a link that is not the text", 'NOTE: only an amendment. The guidelines: eurlex_fetch with celex_id "E2014C0216"' in run("guidelines", "airports")[0], True)
check("the last year in a name", [esa.last_year(n) for n in ("Aid 2014-2026", "Aid 2022" + chr(0x2013) + "2027 (Annex)", "Aid post 2021")], [2026, 2027, 0])
out, _ = run("get", "https://www.eftasurv.int/cms/sites/default/files/documents/C_2022.pdf")
check("a PDF on the list is introduced as such", ("On ESA's list of state aid guidelines" in out, "AUTHOR NOT GIVEN" in out), (True, False))
check("another PDF is not", "On ESA's list" in run("get", "https://www.eftasurv.int/cms/sites/default/files/documents/other.pdf")[0], False)

print("the site has changed")
esa.request = lambda *a, **k: b"<html></html>"
check("not JSON", "did not answer in its usual form" in run("find", "new words")[1], True)
esa.request = lambda *a, **k: json.dumps({"title": "t", "body": "<p>Moved</p>"}).encode()
check("no guidelines on the page", "has the page changed?" in run("guidelines", "--refresh")[1], True)

print("annexes to the EEA Agreement, short numbers, impossible dates")
check("a decision on an act in Annex XVIII is no annex", [esa.annexed({"title": x}) for x in (
    "Letter of formal notice 248/01/COL - non-implementation of the act at point 29 of Annex XVIII to the EEA Agreement",
    "Annex I to College Decision 070/20/COL")], [False, True])
check("1/2005 is a number", esa.act_params(["1/2005"])[1], {"eu_ref": "1/2005"})
check("a date long after the number", "from 1994" in esa.disagrees({"title": "Decision 45/94/COL", "date": 1526601600, "caseNumber": ""}), True)

print(f"\n{failures} failures" if failures else "\nall passed")
sys.exit(bool(failures))
