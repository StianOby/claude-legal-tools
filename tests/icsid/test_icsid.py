#!/usr/bin/env python3
"""Offline tests for scripts/icsid.py (no network). The markup has the shape of
icsid.worldbank.org in December 2026; names are invented. Run: python tests/icsid/test_icsid.py
"""

import io
import json
import os
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path

os.environ["ICSID_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins" / "icsid" / "skills" / "icsid"
sys.path.insert(0, str(SKILL / "scripts"))
import icsid as i  # noqa: E402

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
            i.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


def row(no, claimant, respondent, status, day):
    return {"caseno": no, "claimant": claimant + " ", "respondent": respondent, "status": status,
            "caseproceedings": [{"dateregistered": f"{day} 12:00:00 AM"}]}


LIST = {"data": {"GetAllCasesResult": [
    row("ARB/03/9", "Aland Casualty Company", "Republic of Beland", "Concluded", "5/22/2003"),
    row("ARB(AF)/99/1", "Person A", "United Celand States", "Concluded", "5/27/1999"),
    row("ARB/12/40 and 12/14", "Mining Plc", "Republic of Deland", "Concluded", "6/22/2012"),
    row("ARB/12/14 and 12/40", "Mining Plc, formerly", "Republic of Deland", "Concluded", "6/21/2012"),
    row("ARB/24/38", "Aland Energy B.V.", "Kingdom of Eland", "Pending", "10/1/2024"),
    row("UNCT/14/1", "Fish AS", "Kingdom of Eland", "Concluded", "1/2/2014")]}, "method": "x"}
F = "https://icsidfiles.worldbank.org/icsid/ICSIDBLOBS/OnlineAwards/"


def field(label, value):
    return (f'<li class="row"><div class="leftcol txtbold"><label>{label}:</label><button title="note">(i)</button></div>'
            f'<div class="col-xs-12 rightcol ng-binding"> {value}</div></li>')


def doc(title, *files):
    return f"<p><span>{title}</span> " + ";  ".join(f'<a target="_blank" href="{F}{u}">{t}</a>' for t, u in files) + "</p>"


def case_page(title, materials, more=""):
    return (f'<h2>Languages</h2><h1>{title}</h1><div class="tab-content"><div id="proceeding"><h3></h3>'
            + field("Instrument(s) Invoked", "BIT Aland - Beland 1991") + "<h3>(a) Original Proceeding</h3><h4></h4>"
            + field("Claimant(s)/Nationality(ies)", "Aland Casualty Company  (Alander)") + "<h4>Composition of Tribunal</h4>"
            + field("Arbitrators", "<a href='/x'>P. ONE</a> (Celander)<br/><a href='/y'>P. TWO</a> (Delander)")
            + "<h4>Party Representatives</h4>" + field("Claimant(s)", "Counsel LLP") + field("Status of Proceeding", "Concluded")
            + field("Outcome of Proceeding", "September 5, 2008 - The Tribunal renders its award.") + more
            + f'</div><div id="materials">{materials}</div><div id="procedural_details"><h3>(a) Original Proceeding</h3><table><tr><th>Date</th>'
              "<th>Development</th></tr><tr><td width='25%'>May 22, 2003</td><td>A request is registered.</td></tr></table></div></div><h2></h2>")


ANNUL = "<h3>(b) Annulment Proceeding</h3>" + field("Status of Proceeding", "Concluded") + field(
    "Outcome of Proceeding", "September 16, 2011 - The <i>ad hoc</i> Committee issues its decision.")
NO_AWARD = case_page("Aland Casualty Company v. Republic of Beland (ICSID Case No. ARB/03/9)", (
    '<h3>(a) Original Proceeding</h3><h4>Published Decisions</h4><p><span><a title="x" href="http://www.italaw.com/cases/329">'
    "Award - English (Original) (September 5, 2008)</a></span><br/></p><h3>(b) Annulment Proceeding</h3><h4>Published Decisions</h4>"
    "<p><span>Decision on Annulment</span></p><h4>Available on the ICSID Website</h4>"
    + doc("Decision on Beland&#8217;s Application for a Stay of Annulment (October 23, 2009)", ("English (Original)", "C13/DC1_En.pdf"))
    + doc("Decision on Annulment (September 16, 2011)", ("Spanish (Original)", "C13/DC2_Sp.pdf"), ("English (Original)", "C13/DC2_En.pdf"),
          ("French (Translated)", "C13/DC2_Fr.pdf"))), ANNUL)
AWARD = case_page("Mining Plc v. Republic of Deland (ICSID Case No. ARB/12/40 and 12/14)", (
    "<h3>(a) Original Proceeding</h3><h4>Available on the ICSID Website</h4>"
    + doc("Procedural Order No. 1 (May 1, 2013)", ("English (Original)", "C2/DC3_En.pdf"))
    + doc("Excerpts of Award (December 6, 2016)", ("English (Original)", "C2/DC4_En.pdf"))
    + doc("Claimant's Memorial", ("English (Original)", "C2/DC5_En.pdf"))), ANNUL)
EMPTY = case_page("Aland Energy B.V. v. Kingdom of Eland (ICSID Case No. ARB/24/38)", "")
TABLE = ('<table class="table"><tr><td><strong>Case name</strong></td><td>decision or Award</td><td>date</td></tr>'
         f'<tr><td>\u200bMining Plc v. Deland (ICSID Case No. ARB/12/40)</td><td>Award (<a href="{F}C2/DC4_En.pdf">English</a>)</td><td>2016</td></tr>'
         "<tr><td>Other v. Beland (ICSID Case No. ARB/01/1)</td><td>Decision (English)</td><td>2002</td></tr></table>")
TEXT = "".join(f"{n}. Paragraph {n} on fair\ntreatment here.\n" for n in range(1, 6)) + "1\f"
asked = []


def fake_request(url, timeout=60):
    asked.append(url)
    path = url.replace(i.SITE, "")
    if path.startswith("https://icsidfiles"):
        return b"%PDF-1.4 " + path.encode()
    if path.startswith(i.KEYWORD):
        return json.dumps([{"caseno": "ARB/03/9"}] if "BIT" in path else []).encode()
    if path.startswith(i.TABLES):
        return TABLE.encode()
    if path == "/robots.txt":
        return b"User-agent: *"
    return {i.LIST: json.dumps(LIST), i.CASE + "ARB/03/9": NO_AWARD, i.CASE + "ARB/12/40%20and%2012/14": AWARD, i.CASE + "ARB/24/38": EMPTY}[path].encode()


i.request = fake_request
i.pt.extract = lambda pdf: TEXT
i.pt.textless_pages = lambda pdf, text: []

print("list and case numbers")
cases = i.case_list()
for q, want in (("ARB/03/9", "ARB/03/9"), ("ICSID Case No. ARB/03/9", "ARB/03/9"), ("arb/03/09", "ARB/03/9"), ("ARB 03 9", "ARB/03/9"),
                ("Caso CIADI No. ARB/03/9", "ARB/03/9"), ("ARB(AF)/99/1", "ARB(AF)/99/1"), ("ARB/12/14", "ARB/12/14 and 12/40"), ("ARB/12/40", "ARB/12/40 and 12/14"),
                ("ARB/12/40 and 12/14", "ARB/12/40 and 12/14"), ("ICSID Case No. ARB/12/14 and 12/40", "ARB/12/14 and 12/40"),
                ("unct/14/1", "UNCT/14/1"), ("Aland Casualty v. Beland", "ARB/03/9"), ("mining formerly", "ARB/12/14 and 12/40")):
    check(q, i.resolve_case(q, cases)["no"], want)
check("ARB is not ARB(AF)", run("case", "ARB/99/1")[1].startswith("No case ARB/99/1"), True)
check("several", run("case", "aland")[1].startswith("2 cases match"), True)
o = run("cases", "eland", "--pending")[0]
check("--pending", ("ARB/24/38" in o, "UNCT" in o, "registered 2024-10-01" in o), (True, False, True))
o = run("cases", "--data", "BIT Aland - Beland 1991")[0]
check("--data", ("1 cases" in o, "not in the documents" in o), (True, True))
check("--since", "ARB/24/38" in run("cases", "--since", "2020")[0] and "1 cases" in run("cases", "--since", "2020")[0], True)

print("case page")
c = i.parse_case(NO_AWARD)
check("title", c["title"], "Aland Casualty Company v. Republic of Beland (ICSID Case No. ARB/03/9)")
check("documents", [(d["type"], d["title"], d["date"], len(d["files"])) for d in c["docs"]],
      [("decision", "Decision on Beland\u2019s Application for a Stay of Annulment", "October 23, 2009", 1), ("decision", "Decision on Annulment", "September 16, 2011", 3)])
check("only what is not on the site", [(x["title"], x["links"]) for x in c["elsewhere"]], [("Award - English (Original)", ["http://www.italaw.com/cases/329"])])
o = run("case", "ARB/03/9")[0]
check("two arbitrators", "Arbitrators: P. ONE (Celander); P. TWO (Delander)" in o, True)
check("outcome shown, counsel not", ("Outcome of Proceeding: September 5, 2008" in o, "Counsel LLP" in o), (True, False))
check("counsel with --full", "Counsel LLP" in run("case", "ARB/03/9", "--full")[0], True)
check("no award, with the link", "NO AWARD on ICSID's site" in o and "italaw.com/cases/329" in o, True)
check("history", "May 22, 2003 | A request is registered." in run("case", "ARB/03/9", "--history")[0], True)
for t, want in {"Award of the Tribunal": "award", "Final Award": "award", "REDACTED Award": "award", "Excerpts of the Award": "award", "Laudo": "award",
                "Partial Award on Jurisdiction": "award", "Award and Dissenting Opinion by arbitrator X": "award",
                "Dissenting Opinion (Attached to the Award)": "opinion", "Partial Dissenting Opinion": "opinion", "Decision on Annulment": "decision",
                "Amended Decision on X": "decision", "Ad hoc Committee\u2019s Decision on the Hearing": "decision", "Order Taking Note of the Discontinuance": "decision", "Decisi\u00f3n sobre la Solicitud": "decision",
                "Procedural Order No. 3": "order", "Annex A to Procedural Order No. 3": "order", "Annexes (Attached to the Award)": "other",
                "Expert Report of Person B": "pleading", "Claimants\u2019 Letter regarding corrections": "pleading", "Submission of Aland": "pleading",
                "Request for Arbitration": "pleading", "Hearing on Jurisdiction - Day 1": "transcript", "Introductory Note": "other"}.items():
    check(t, i.kind_of(t), want)

print("documents")
o, m = run("get", "ARB/03/9")
check("no award: decisions listed", ("NO AWARD" in o and "[2] Decision on Annulment" in o, m.startswith("\nChoose one")), (True, True))
o, m = run("para", "ARB/03/9", "2", "--match", "decision on annulment")
check("the exact title wins", "Decision on Annulment, September 16, 2011" in o and "[para. 2, PDF page 1" in o, True)
check("English original first", "DC2_En.pdf" in o and "Also in: Spanish (Original), French (Translated)" in o, True)
check("--lang, a translation", "A TRANSLATION" in run("get", "ARB/03/9", "--doc", "2", "--lang", "fr")[0], True)
check("language not there", run("get", "ARB/03/9", "--doc", "1", "--lang", "es")[1].startswith("Not in es"), True)
o = run("get", "ARB/12/40")[0]
check("the award; excerpts, annulment", all(x in o for x in ("EXCERPTS ONLY", "LATER PROCEEDINGS", "`table annulment <party>`", "(b) Annulment Proceeding: September 16, 2011", "paragraphs: 1-5")), True)
check("a pleading", "NOT A DECISION" in run("get", "ARB/12/40", "--type", "pleading")[0], True)
check("nothing published", "ICSID has no documents on its site in ARB/24/38" in run("get", "ARB/24/38")[1], True)
check("grep", "5 occurrences" in run("grep", "ARB/12/40", "fair", "treatment")[0], True)
check("options anywhere", "2. Paragraph 2" in run("para", "ARB/03/9", "--doc", "2", "2")[0], True)
i.pt.extract, real = (lambda pdf: "No numbers.\n\f" * 9), i.pt.extract
check("no numbers: try the other language", "--lang spanish" in run("para", "ARB/03/9", "2", "--doc", "2", "--refresh")[0], True)
i.pt.extract = real
f = Path(os.environ["ICSID_CACHE_DIR"]) / "mine.pdf"
f.write_bytes(b"%PDF-1.4")
check("--file", "3. Paragraph 3" in run("para", "--file", str(f), "3")[0], True)
for u in ("http://www.italaw.com/a.pdf", "https://icsidfiles.worldbank.org.example.org/a.pdf"):
    try:
        i.fetch(u)
        check(f"{u} refused", False, True)
    except SystemExit as e:
        check(f"{u} refused", "Not a PDF on ICSID's own site" in str(e), True)

case = i.parse_case(NO_AWARD.replace(ANNUL, "<h3>(b) Rectification Proceeding</h3>" + ANNUL.replace("(b)", "(c)")))
check("the case data's letters", {d["proceeding"] for d in case["docs"]}, {"(c) Annulment Proceeding"})
check("status asks both hosts", run("status")[0].count(": answers"), 2)

print("tables")
o = run("table", "annulment", "deland")[0]
check("row, marked", "- Mining Plc v. Deland (ICSID Case No. ARB/12/40) | Award (English) | 2016 [PDF linked]" in o and "1 rows" in o, True)
check("no heading row", "2 rows" in run("table", "annulment")[0], True)

print("limits, version")
log = Path(os.environ["ICSID_CACHE_DIR"]) / "downloads.log"
log.write_text("\n".join([str(int(time.time()))] * i.BULK_LIMIT))
check("stops", run("get", "ARB/12/40", "--doc", "1")[1].startswith("STOPPED"), True)
check("cached documents still work", "2. Paragraph 2" in run("para", "ARB/12/40", "2")[0], True)
i.BULK_PAUSE = 0
check("--bulk", run("get", "ARB/12/40", "--doc", "1", "--bulk")[1], "")
version = json.loads((ROOT / "plugins" / "icsid" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("User-Agent", i.USER_AGENT.startswith(f"icsid-skill/{version} (+https://"), True)

print("States by their usual names")
check("CMS v Argentina", [i.has_words([w for w in q.split() if w not in i._FORMS], "cms gas transmission company v. argentine republic")
                          for q in ("cms v argentina", "cms corp v argentine", "cms v chile")], [True, True, False])
check("Turkey under both names", [i.has_words(["turkey"], x) for x in ("a v. republic of turkiye", "a v. republic of turkey")], [True, True])


# audit of 25 December 2026
check("days", [i.day_of(x) for x in ("September 13, 2016", "Registered: May 8, 2020", "undated")], ["2016-09-13", "2020-05-08", ""])
ORIGINAL = {"name": "Original Proceeding", "rows": [("", "Date Registered", "April 20, 1998")]}
ANNULMENT = {"name": "Annulment Proceeding", "rows": [("", "Date Registered", "May 8, 2020"), ("", "Outcome of Proceeding", "Annulled in part")]}
AFTER = {"proceedings": [ORIGINAL, ANNULMENT]}
check("proceedings begun after the document", [i.later(AFTER, {"date": d, "proceeding": "Resubmission Proceeding"}) for d in ("September 13, 2016", "June 1, 2021")],
      [["Annulment Proceeding: Annulled in part"], []])

print("FAILED" if failures else "all ok")
sys.exit(1 if failures else 0)
