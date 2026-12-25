#!/usr/bin/env python3
"""Offline tests for scripts/hudoc_exec.py and coe_html.py (no network). The
answers have the shape of hudoc.exec.coe.int in December 2026; names and
numbers are invented.
Run: python tests/hudoc-exec/test_hudoc_exec.py
"""

import io
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path

os.environ["HUDOC_EXEC_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "hudoc-exec"
sys.path.insert(0, str(PLUGIN / "skills" / "hudoc-exec" / "scripts"))
import hudoc_exec as h  # noqa: E402
from coe_html import html_to_text  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
failures = 0


def check(name, got, want=True):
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
            h.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


# ---------------------------------------------------------------------------
# A small HUDOC-EXEC


def record(no, name, appno, lang="ENG", closed="True", sup="CLOSED", type_="L", lead=None, group="77"):
    return {"execidentifier": no, "exectitle": name, "execappno": appno, "execlanguage": lang, "execstate": "NOR",
            "execdocumenttypecollection": "CEC;all", "execisclosed": closed, "execsupervision": sup, "exectype": type_,
            "execmastergroupid": group, "execfinaljudgmentdate": "2020-01-02T00:00:00", "execcontentstoreid": no + ".docx",
            "execcontentstoretype": "DOCX", "execcmmeetingnumber": "1500;1499", "execpublisheddate": "2020-03-01T10:00:00", "execprecedentcases":
            json.dumps({"cases": [{"appno": lead[0], "casename": lead[1]}]}) if lead else "",
            "execprecedentappnos": lead[0] if lead else ""}


def paper(ident, ref, coll, title, appno, date, lang="ENG", type_="PDF"):
    return {"execidentifier": ident, "execdocumentreference": ref, "execdocumenttypecollection": coll + ";all", "exectitle": title,
            "execappno": appno, "execpublisheddate": date and date + "T00:00:00", "execlanguage": lang, "execstate": "NOR",
            "execcontentstoreid": "09" + re.sub(r"\W", "", ident), "execcontentstoretype": type_, "execcmmeetingnumber": "1500"}


LEAD = ("100/10", "Aland and Others v. Norway")
ROWS = [
    record("004-1", "ALAND AND OTHERS v. Norway", "100/10"),
    record("004-2", "ALAND ET AUTRES c. Norvège", "100/10", "FRE"),
    record("004-3", "BELAND v. Norway", "200/20", closed="False", sup="STAND", type_="R", lead=LEAD),
    record("004-4", "BELAND c. Norvège", "200/20", "FRE", closed="False", sup="STAND", type_="R", lead=LEAD),
    record("004-5", "CELAND v. Norway", "300/20", type_="R", lead=LEAD),
    record("004-6", "BELAND v. Norway (no. 2)", "1200/20", group=""),
    record("004-7", "E.H. AND OTHERS v. Norway", "400/20", group=""),
    record("004-8", "E.H. ET AUTRES c. Norvège", "400/20", "FRE", group=""),
    record("004-9", "DELAND v. Norway", "500/20", type_="R", lead=LEAD),
    {"execidentifier": "001-6", "execresolutionnumber": "DH (91) 16;", "execdocumenttypecollection": "EXECUTION;res;all",
     "exectitle": "CASE OF E. AGAINST NORWAY", "execappno": "117/85", "execpublisheddate": "1991-06-06T00:00:00", "execlanguage": "ENG", "execstate": "NOR"},
    paper("DH-DD(2021)10E", "DH-DD(2021)10", "acp", "Action plan (01/02/2021)", "100/10", "2021-02-02"),
    paper("DH-DD(2022)20revF", "DH-DD(2022)20-rev", "ngo;obs", "Communication d'une ONG", "100/10", "2022-02-02", "FRE"),
    paper("CM/Del/Dec(2022)1500/H46-1E", "CM/Del/Dec(2022)1500/H46-1", "CMDEC", "1500th meeting", "100/10", "2022-09-01", type_="DOCX"),
    paper("CM/Del/Dec(2022)1500/H46-1F", "CM/Del/Dec(2022)1500/H46-1", "CMDEC", "1500e réunion", "100/10", "2022-09-01", "FRE", "DOCX"),
    paper("CMNotes(2022)1500_H46-1E", "CM/Notes/1500/H46-1", "CMNOT", "Notes 1500", "100/10", "2022-09-01", type_="DOCX"),
    paper("HEXEC(2022)5-NOR-ALAND-ENG", "", "HEXEC", "H/Exec(2022)5 - Memorandum", "100/10", "2022-08-01", type_="DOCX"),
    paper("HEXEC(2022)5-NOR-ALAND-FRE", "", "HEXEC", "H/Exec(2022)5 - Mémorandum", "100/10", "2022-08-01", "FRE", "DOCX"),
    paper("HEXEC(2022)55-NOR-OTHER-ENG", "", "HEXEC", "H/Exec(2022)55 - Memorandum", "900/10", "2022-08-02", type_="DOCX"),
    paper("DH-DD(2026)30E", "DH-DD(2026)30", "acr", "Action report (01/03/2026)", "200/20", "2026-03-02"),
    {"execidentifier": "001-9", "execresolutionnumber": "CM/ResDH(2023)7;", "execdocumenttypecollection": "EXECUTION;res;all",
     "exectitle": "CASE OF ALAND", "execappno": "100/10;300/20", "execpublisheddate": "2023-03-03T00:00:00", "execlanguage": "ENG",
     "contentsitename": "ECHR", "execstate": "NOR"},
    {"execidentifier": "001-8", "execresolutionnumber": "(Interim Resolution) CM/ResDH(2011)29;", "execdocumenttypecollection": "EXECUTION;res;all",
     "exectitle": "OTHER", "execappno": "900/10", "execpublisheddate": "2011-03-03T00:00:00", "execlanguage": "ENG", "contentsitename": "ECHR"},
    {"execidentifier": "001-7", "execresolutionnumber": "CM/ResDH(2011)293;", "execdocumenttypecollection": "EXECUTION;res;all",
     "exectitle": "THIRD", "execappno": "901/10", "execpublisheddate": "2011-03-03T00:00:00", "execlanguage": "ENG", "contentsitename": "ECHR"},
]
ROWS[0]["execthemedomain"], ROWS[4]["execthemedomain"], ROWS[5]["execthemedomain"] = "8; 31", "38", "8"
ROWS[2].update(execshortstatusexecution="2", execapstatus="2")
ROWS[5]["exectype"] = "L;R"
CODES = [("Country Codes", "NOR", "Norway"), ("Country Codes", "ISL", "Iceland"), ("Country Codes", "GBR", "United Kingdom"),
         ("Supervision", "STAND", "Standard Procedure"), ("Supervision", "CLOSED", "Closed"), ("Type", "L", "Leading"),
         ("Type", "R", "Repetitive"), ("ThemeDomain", "31", "Inter-State"), ("ThemeDomain", "38", "Family life: care"),
         ("ThemeDomain", "8", "Enforcement"), ("CMMeetingNumber", "1500", "1500 - 05/09/2022"), ("ShortStatusExecution", "2", "Action plan/report awaited"),
         ("APStatus", "2", "Action Plan/Report Received"), ("Language Codes", "ENG", "English"), ("Language Codes", "FRE", "French")]
DECISION = ("<style>.a { font-weight:bold } .i { font-style:italic }</style><table><tr><td><p>Decisions</p></td><td><p>CM/Del</p></td></tr></table>"
            "<p>The Deputies</p><p><span class=\"i\">As regards individual measures</span></p><p>1.&#xa0;noted <i>Aland</i>;</p>"
            "<p><span class=\"i\">As regards general measures</span></p><p>2. urged the authorities;</p><p>3. decided to close.</p>")
asked = []


def fits(r, clause):
    """Enough of the site's query language for the script's own queries."""
    def one(m):
        field, op, value = m.group(1), m.group(2), m.group(3)
        have = str(r.get(field) or "")
        if op == "=":
            return str(value in have.split(";"))  # "8; 31" is one value, as on the site
        if op == ":":
            return str(value.lower() in have.lower())
        return str(have >= value if op == ">=" else have <= value)
    expr = re.sub(r'(\w+)(>=|<=|=|:)"([^"]*)"', one, clause)
    expr = re.sub(r'"[^"]*"|\w+\*', "True", expr)  # full text: anything goes
    return eval(expr.replace(" AND ", " and ").replace(" OR ", " or "), {})  # noqa: S307 - our own string


def fake(url, timeout=0, tries=0):
    u = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
    asked.append(q)
    if u.path.endswith("resources"):
        return json.dumps([{"Title": t, "TermValue": v, "TermName": n} for t, v, n in CODES]).encode()
    if u.path.endswith("results"):
        assert q["query"].startswith(h.EVERYTHING), q["query"]
        clause = q["query"][len(h.EVERYTHING) + 5:]
        if re.search(r"(?i)exec\s*\(", clause):
            raise SystemExit("BLOCKED: the firewall")
        got = [r for r in ROWS if fits(r, clause)]
        a, n = int(q["start"]), int(q["length"])
        return json.dumps({"resultcount": len(got), "results": [{"columns": r} for r in got[a:a + n]]}).encode()
    if u.path.endswith("html/body"):
        return DECISION.encode()
    return b"%PDF-1.4 " + q["id"].encode()


h.request = fake
PLAN = "Cover page of the plan, with enough words to count as text on this page, and then some more of them here.\f" + "\n\n".join(
    f"{n}. The Government note, on point {n}, that the contact rights of parents have been strengthened by law and in practice." for n in range(1, 13)) + "\f"
LETTER = "\f".join("The applicant submits that nothing has changed and that the measures are insufficient in every respect. " * 3 for _ in range(2)) + "\f"
h.pt.extract = lambda pdf: PLAN if b"2021" in Path(pdf).read_bytes() else LETTER

# ---------------------------------------------------------------------------
print("case")
out, msg = run("case", "Aland")
check("one case, though it has an English and a French record", "ALAND AND OTHERS v. Norway (100/10)" in out and not msg)
check("closed", "Status: CLOSED" in out)
check("a pending case in a closed group is flagged", "pending: BELAND v. Norway (200/20), standard procedure" in out and "THE GROUP STILL HAS PENDING CASES" in out)
check("the file has each document once", "The file: 6 documents" in out)
body = out.split("The file:")[1]
check("in date order", [body.index(x) for x in ("DH-DD(2021)10", "DH-DD(2022)20-rev", "HEXEC(2022)5", "CM/Del/Dec(2022)", "CM/ResDH(2023)7")]
      == sorted(body.index(x) for x in ("DH-DD(2021)10", "DH-DD(2022)20-rev", "HEXEC(2022)5", "CM/Del/Dec(2022)", "CM/ResDH(2023)7")))
check("a document only in French is kept and marked", "THE NGO'S VIEW | in French" in out)
check("whose text", "Action plan | THE STATE'S VIEW" in out and "Decision | THE COMMITTEE OF MINISTERS" in out)
check("a resolution points to hudoc", "text with the hudoc skill: 001-9" in out)
check("the pending case's own report is left out, and that is said", "DH-DD(2026)30" not in out and "--group adds them" in out)
check("--group adds it", "DH-DD(2026)30" in run("case", "100/10", "--group")[0])

out, _ = run("case", "200/20")
check("a repetitive case: pending", "Status: PENDING, standard procedure" in out)
check("it brings the leading case's documents", "REPETITIVE CASE: it follows Aland and Others v. Norway (100/10)" in out
      and "DH-DD(2026)30" in out and "Action plan | THE STATE'S VIEW | filed under 100/10" in out)
check("1200/20 is not 200/20", "no. 2" not in out.split("The file")[0].split("Group:")[0])
check("an exact name wins over a longer one", "CELAND v. Norway (300/20)" in run("case", "celand v. Norway")[0])
out, _ = run("case", "Beland")
check("several cases are listed to choose from", "Choose one by its application number" in out and "1200/20" in out)
check("unknown case", "No case record found" in run("case", "999/99")[0])
check("no name", "Give an application number" in run("case", "case of the")[1])

out, _ = run("case", "Aland")
check("the others in the group: closed by what", "closed by CM/ResDH(2023)7 (2023-03-03): CELAND v. Norway (300/20)" in out)
check("... or by nothing listed", "CLOSED, BUT NO CLOSING RESOLUTION LISTED: DELAND v. Norway (500/20), last listed for meeting 1500 (2022-09-05)" in out)
check("the meetings", "meetings (first day): 1499, 1500 (2022-09-05)" in out)
out, _ = run("case", "E.H. v. Norway")
check("initials", "E.H. AND OTHERS v. Norway (400/20)" in out)
check("... are not letters in any word, and an old case has its resolution", "No case record found" in (o := run("case", "E. v. Norway")[0]) and "doc DH (91) 16" in o and "CLOSED" not in o)
check("... also by number", "doc DH (91) 16" in run("case", "117/85")[0])
check("the English record, though only the French title fits", "E.H. AND OTHERS v. Norway" in run("case", "E.H.", "c.", "Norvège")[0])
check("two parties, one of them C.", h.split_name("A. and C. v. Norway"), ("A. and C.", "Norway"))

print("cases and docs")
out, _ = run("cases", "--state", "NO", "--pending")
check("pending cases, English records only", "1 case\n" in out and "BELAND v. Norway | 200/20 | PENDING" in out and "Norvège" not in out)
check("State by name", "6 cases" in run("cases", "--state", "norway")[0])
check("unknown State", "Which State" in run("cases", "--state", "Atlantis")[1])
check("unknown theme", "No theme contains" in run("cases", "--theme", "zebra")[1])
check("a filter is needed", "Give --state" in run("cases")[1])
out, _ = run("docs", "--type", "decision")
check("a decision once, in English", "1 hit\n" in out and "1500th meeting" in out)
check("in French on request", "1500e réunion" in run("docs", "--type", "decision", "--lang", "fre")[0])
out, _ = run("docs", "child welfare", "adopt*", "--state", "NO")
q = asked[-1]["query"]
check("phrase and prefix", '("child welfare") AND (adopt*)' in q)
check("French communications are included without asking", "Communication d'une ONG" in out)
run("docs", 'a "quoted" (Exec(x) word')
check("quotes and brackets cannot break the query", '("a quoted Exec x) word")' in asked[-1]["query"])
run("docs", "--type", "plan", "--since", "2024", "--until", "2025-06-30")
check("period", 'execpublisheddate>="2024-01-01T00:00:00.0Z") AND (execpublisheddate<="2025-06-30T23:59:59.0Z"' in asked[-1]["query"])
check("bad date", "Give a date as" in run("docs", "--since", "June")[1])

out, _ = run("cases", "--theme", "enforcement")
check("a theme among several, and 8 is not 38", "2 cases" in out and "ALAND" in out and "no. 2" in out and "CELAND" not in out)
check("... with a warning about themes", "themes are broad" in out)
check("the limit still gives the full number", "2 cases, the 1 newest" in run("cases", "--theme", "enforcement", "--limit", "1")[0])
check("leading and repetitive explained", '"Leading, Repetitive"' in run("cases", "--type", "leading", "--state", "NO")[0])
run("cases", "--type", "friendly-settlement")
check("friendly settlements with undertakings too", 'exectype="FS" OR exectype="FSU"' in asked[-1]["query"])

out, _ = run("cases", "--state", "NO", "--type", "friendly-settlement")
check("nothing found can be right, and is dated", "0 cases" in out and "can be the right answer. Read on 20" in out)

print("whose text: replies")
TITLES = [
    ("ngo;obs;all", "Rule 9.6 - Reply from the authorities (05/03/2026) following a communication from an NGO (X) in the case of A v. Norway", "Government's reply", "THE GOVERNMENT'S VIEW ("),
    ("ngo;obs;all", "Règle 9.6 - Réponse des autorités (24/06/2021) suite à une communication d'une ONG (X) dans l’affaire A c. Norvège", "Government's reply", "THE GOVERNMENT'S VIEW ("),
    ("ngo;obs;all", "Rules 9.2 and 9.6 - Communication from an NGO (X) in the case of A v. Norway and response from the Norwegian authorities", "NGO communication and the government's reply", "THE NGO'S VIEW AND"),
    ("ngo;obs;all", "Règle 9.2 - Communication d’une ONG (X) relative à l'affaire A c. Norvège et réponse des autorités", "NGO communication and the government's reply", "THE NGO'S VIEW AND"),
    ("ngo;obs;all", "Rule 9.2 - Communication from an NGO (X) in the case of A v. Norway", "NGO communication", "THE NGO'S VIEW"),
    ("gvo;obs;all", "Communication from the authorities (01/02/2020) in the case of A v. Norway", "Government communication", "THE GOVERNMENT'S VIEW"),
    ("apo;obs;all", "Rule 9.5 Communication from Norway (11/06/2020) in reply to the applicant's communication in the case of A v. Norway", "Government's reply", "THE GOVERNMENT'S VIEW ("),
    ("ngo;obs;all", "Communication from an NGO (X) in reply to the authorities' action plan", "NGO communication", "THE NGO'S VIEW"),
    ("acr;all", "Action report and reply from the authorities", "Action report", "THE STATE'S VIEW"),
]
for coll, title, what, whose in TITLES:
    k = h.kind({"execdocumenttypecollection": coll, "exectitle": title})
    check(title[:50], (k[1], k[2].startswith(whose)), (what, True))
run("docs", "--type", "government", "--state", "NO")
check("--type government asks for replies filed under others", 'exectitle:"reply from"' in asked[-1]["query"])
check("'mot' between the parties", h.split_name("Aland mot Norge"), ("Aland", "Norge"))

print("closing resolution, dates")
out, _ = run("case", "100/10")
check("what closed the case", "Closed by: CM/ResDH(2023)7 (2023-03-03; text with the hudoc skill: 001-9)" in out)
check("violations missing are not passed over", "Violations found (Articles): not given in this record" in out)
out, _ = run("case", "1200/20")
check("closed without a resolution", "NO CLOSING RESOLUTION LISTED" in out and "Closed by" not in out)
out, _ = run("case", "200/20")
check("pending: neither line", "LISTED: HUDOC-EXEC marks" not in out and "Closed by" not in out)
check("awaited and received explained", "do not contradict each other" in out)


def when(coll, title, db):
    return h.dated(paper("X", "X", coll, title, "1/10", db))


check("a letter's own date, and the late one", when("nhri;obs", "1500th meeting (September 2026) (DH) - Communication (24/06/2026) in the case", "2026-09-17"),
      "2026-06-24 (in the database: 2026-09-17)")
check("a few days are not worth telling", when("acp", "Action Plan (05/01/2026)", "2026-01-12"), "2026-01-05")
check("a reply: its date, not that of the letter", when("obs", "Reply (07/12/2026) following a communication (22/10/2026)", "2026-12-08"), "2026-12-07")
check("a decision: the meeting's last day", when("CMDEC", "1443rd meeting (DH) (20-22 September 2022) - H46-18", "2022-09-21"), "2022-09-22")
check("... in French", when("CMDEC", "1537e réunion (15-17 septembre 2025) (DH)", "2025-09-17"), "2025-09-17")
check("... without the days", when("CMDEC", "1483rd meeting (December 2023) (DH)", "2023-12-06"), "2023-12-06 (database date)")
check("a slip in the title", when("acp", "Action Plan (220/01/2026)", "2026-01-22"), "2026-01-22 (database date)")
check("a date after publication", when("acp", "Action Plan (05/01/2027)", "2026-01-12"), "2026-01-12 (database date)")

print("documents")
out, _ = run("get", "CM/Del/Dec(2022)1500/H46-1")
check("a decision is printed", "Whose text: THE COMMITTEE OF MINISTERS" in out and "2. urged the authorities;" in out and "Numbered paragraphs: 1-3" in out)
check("the French version by its identifier", "| French" in run("get", "CM/Del/Dec(2022)1500/H46-1F")[0])
check("... or --lang", "| French" in run("get", "CM/Del/Dec(2022)1500/H46-1", "--lang", "fr")[0])
out, _ = run("para", "CM/Del/Dec(2022)1500/H46-1", "2")
check("a paragraph with its heading", "[para. 2] [under: As regards general measures]\n2. urged the authorities;" in out)
check("the next heading is not part of para. 1", "general" not in run("para", "CM/Del/Dec(2022)1500/H46-1", "1")[0])
check("beyond the last", "there is no para. 9" in run("para", "CM/Del/Dec(2022)1500/H46-1", "9")[0])
check("the numbers in Notes are not offered as paragraphs", "No numbered paragraphs" in run("para", "CM/Notes/1500/H46-1", "2")[1])
check("grep in a Word document", "1 occurrence of 'urged'" in run("grep", "CM/Del/Dec(2022)1500/H46-1", "urged")[0])
check("no pages in a Word document", "without pages" in run("page", "CM/Notes/1500/H46-1", "1")[1])
for ref in ("H/Exec(2022)5", "HEXEC(2022)5-NOR-ALAND-ENG"):
    out, msg = run("get", ref)
    check(f"memorandum {ref} without tripping the firewall", "HEXEC(2022)5-NOR-ALAND-ENG | English" in out and not msg)
out, _ = run("get", "DH-DD(2021)10")
check("a plan with numbered paragraphs", "Numbered paragraphs: 1-12" in out and "THE STATE'S VIEW" in out)
check("para in a PDF", "[para. 7, PDF page 2]" in run("para", "DH-DD(2021)10", "7")[0])
check("page", "[PDF page 1]\nCover page" in run("page", "DH-DD(2021)10", "1")[0])
check("grep in a PDF", "para. 3" in run("grep", "DH-DD(2021)10", "on point 3")[0])
check("a letter without numbers", "No numbered paragraphs" in run("get", "DH-DD(2026)30")[0])
check("grep there gives the page only", "PDF page 1" in (o := run("grep", "DH-DD(2026)30", "insufficient")[0]) and "para" not in o)
check("DH-DD(2022)20rev without the hyphen", "Whose text: THE NGO'S VIEW" in run("get", "DH-DD(2022)20rev")[0])
check("a link", "Action plan" in run("get", "https://hudoc.exec.coe.int/eng?i=DH-DD(2021)10E")[0])
check("a resolution sends you to hudoc", "use the hudoc skill with 001-9" in run("get", "CM/ResDH(2023)7")[1])
out, msg = run("get", "CM/ResDH(2011)29")
check("an interim resolution, not the longer number", "INTERIM resolution" in out and "001-8" in msg)
check("unknown document", "No document 'DH-DD(1999)1'" in run("get", "DH-DD(1999)1")[1])

print("paragraph numbers in PDFs")
listing = "\f".join(["words " * 900] * 4) + "\n\n" + "\n".join(f"{n}. Annex {n}" for n in range(1, 9)) + "\f"
check("a list of annexes at the end is not paragraphs", h.dense(listing), [])
check("numbered paragraphs", len(h.dense(PLAN)), 12)

toc = "1 Contact rights ................ 14\n2 Research .............. 15\nthe parents ... had 14 visits ... and 3\f"
check("a table of contents is known by its dots", h.CONTENTS.sub("", toc), "\n\nthe parents ... had 14 visits ... and 3\f")

print("whose view")
NOTES = ["**Case description**", "x", "**Status of execution**", "*General measures*", "they say", "**Analysis of the Secretariat**[fn 2]", "own", "*General measures*:",
         "it finds", "FOOTNOTES", "[fn 1] a note"]
check("the authorities' account", h.place_of(NOTES, 4, {}), "[under: Status of execution > General measures]")
check("the Secretariat's analysis", h.place_of(NOTES, 8, {}), "[under: Analysis of the Secretariat > General measures:]")
check("the limit does not hide the analysis", h.choose(list("abcde"), ["Status of execution"] * 3 + ["Analysis by the Secretariat"] * 2, 1),
      (["a", "d", "e"], "2 under Status of execution"))
check("French", h.part_of(["**Analyse du Secrétariat**", "x"], 1), "Analyse du Secrétariat")
check("a footnote is nobody's part", h.place_of(NOTES, 10, {}).startswith("[under: FOOTNOTES"))
check("a decision has no parts", h.place_of(["**H46-1 Aland v. Norway**", "*As regards general measures*", "1. x"], 2, {}), "[under: As regards general measures]")
check("the date in a heading", h.written_date("CM/Del/Dec(2022)1443/H46-18 | 22 September 2022 ... 10 December 2019"), "2022-09-22")
check("several documents", (o := run("get", "CM/Del/Dec(2022)1500/H46-1", "DH-DD(1999)1", "DH-DD(2021)10")[0]).count("\n=== ") == 3 and "NOT READ: DH-DD(1999)1" in o)
check("a text that is not printed says so", "NOT PRINTED" in run("get", "CM/Notes/1500/H46-1")[0])

print("html")
t = html_to_text('<p>a <span class="hasVerticalAlignSuper" style="vertical-align:super">2</span></p><table><tr><td><p>Case</p></td><td><p>Date</p><p>final</p></td></tr>'
                 '<tr><td><p>X</p></td><td></td></tr><tr><td><p>Y</p></td><td><p>1</p></td></tr></table><table><tr><td><p>One</p><p>Two</p></td></tr></table><p>end</p>')
check("rows are lines, and a frame keeps its paragraphs", t, "a ²\n\nCase | Date final\n\nX\n\nY | 1\n\nOne\n\nTwo\n\nend\n")

print("refused, and changed")


def refuse(*_a, **_k):
    raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)


import importlib  # noqa: E402

importlib.reload(h)
h.urllib.request.urlopen = refuse
_, msg = run("get", "DH-DD(2030)1")
check("BLOCKED", msg.startswith("BLOCKED: HTTP 403") and "not a missing document" in msg)
h.request = lambda *a, **k: b"<html>hello</html>"
check("another form", "may have changed" in run("get", "DH-DD(2031)1")[1])

version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("the User-Agent has the plugin's version", f"hudoc-exec-skill/{version} " in h.USER_AGENT)

print(f"\n{failures} failure(s)" if failures else "\nall passed")
sys.exit(bool(failures))
