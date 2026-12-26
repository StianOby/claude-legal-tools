#!/usr/bin/env python3
"""Offline tests for scripts/coe_monitoring.py (no network). The answers have
the shape of the HUDOC databases and search.coe.int in December 2026; titles,
numbers and texts are invented.
Run: python tests/coe-monitoring/test_coe_monitoring.py
"""

import importlib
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

os.environ["COE_MONITORING_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "coe-monitoring"
sys.path.insert(0, str(PLUGIN / "skills" / "coe-monitoring" / "scripts"))
import coe_monitoring as c  # noqa: E402
import coe_reader as reader  # noqa: E402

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
            c.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


# ---------------------------------------------------------------------------
# Small databases


def cpt(doc, ref, title, date, n=1, sec="I. INTRODUCTION", lang="ENG", state="NOR", text=""):
    return {"contentsitename": "CPT", "cptdocumentid": doc, "cptsectionid": f"{doc}-{n}", "cptdocumentreference": ref, "cptshorttitle": title,
            "cptdocumenttype": "vr", "cptlanguage": lang, "cptstate": state, "cptpublicationdate": date + "T00:00:00",
            "cptdocumentdate": "0001-01-01T00:00:00", "cptsectiontitle": sec, "cptsectionnumber": f"{n:04d}", "text": text}


def ecri(ident, title, type_, date, lang="ENG"):
    return {"contentsitename": "ECRI", "ecriidentifier": ident, "ecrititle": title, "ecridocumenttype": type_, "ecrilanguage": lang, "ecristate": "NOR",
            "ecricycle": "7", "ecripublicationdate": date + "T00:00:00", "ecriadoptiondate": "2025-06-30T00:00:00"}


def esc(ident, title, type_, date, no="", lang="ENG", **more):
    return {"contentsitename": "ESC", "escdcidentifier": ident, "esctitle": title, "escrawdctype": type_, "escdctype": "all;DEC;" + type_ if no else "all;CON;" + type_,
            "escdclanguage": lang, "escstateparty": "NOR", "escdatedec": date + "T00:00:00", "escpublicationdate": "2024-02-02T00:00:00", "esccomplnum": no,
            "esccontentstoretype": "DOCX", **{"esc" + k: v for k, v in more.items()}}


ROWS = [
    cpt("p-nor-20180101-en", "CPT/Inf (2019) 1", "Norway: Visit 2018", "2019-01-17", text="isolation"),
    cpt("p-nor-20180101-en", "CPT/Inf (2019) 1", "Norway: Visit 2018", "2019-01-17", 12, "II. FACTS / B. Prisons", text="isolation"),
    cpt("p-nor-20180101-en", "CPT/Inf (2019) 1", "Norway: Visit 2018", "2019-01-17", 2, "II. FACTS / A. Police"),
    cpt("p-swe-20180101-en", "CPT/Inf (2019) 12", "Sweden: Visit 2018", "2019-05-01", state="SWE"),
    cpt("p-xxx-1-en", "CPT/Inf (2018) 9", "A date that cannot be right", "3023-03-22", state="FIN"),
    ecri("NOR-CbC-VII-2025-29-ENG", "Seventh report on Norway", "CbC", "2025-10-28"),
    ecri("NOR-CbC-VII-2025-29-FRE", "Septième rapport sur la Norvège", "CbC", "2025-10-28", "FRE"),
    ecri("NOR-CbC-VII-2025-29-NOR", "Seventh report on Norway (Norwegian translation)", "CbC", "2025-10-28", "NOR"),
    ecri("NOR-COM-VII-2025-29-ENG", "Government comments", "COM", "2025-10-28"),
    esc("cc-10-2020-dmerits-en", "Decision on the merits: Aland Union v. Norway, Complaint No. 10/2020", "FOND", "2022-03-04", "10/2020",
        articleviolated="01-02-000;24-00-163", articlenotviolated="24-00-163"),
    esc("cc-110-2020-dadmiss-en", "Decision on admissibility: Beland v. Norway, Complaint No. 110/2020", "ADMIS", "2021-03-04", "110/2020"),
    esc("2023/def/NOR/7/1/EN", "Conclusions 2023 - Norway - Article 7-1", "Conclusion", "2023-01-27", cycle="2023", article="07-01-000", decisiontype="NC"),
    esc("2023/def/NOR/7/10/EN", "Conclusions 2023 - Norway - Article 7-10", "Conclusion", "2023-01-27", cycle="2023", article="07-10-000", decisiontype="C"),
    esc("2011/def/NOR/7/1/EN", "Conclusions 2011 - Norway - Article 7-1", "Conclusion", "2011-12-09", cycle="2011", article="07-01-000", decisiontype="C"),
]


def paper(oid, corp, ref, title, date, lang="eng", geo="NOR", text=""):
    y, m, d = date.split("-")
    return {"contentsitename": "COE_SEARCH_OTHERS", "CoEObjectId": oid, "CoEIdentifier": f"{oid};{oid};0000000000000000", "CoECorporateAuthorId": corp,
            "CoEReference": ref, "Title": title, "CoEValidationDate": f"{d}/{m}/{y} 00:00:00", "iso": date, "CoELanguageId": lang, "CoEGeographyId": geo, "text": text}


GENERAL = [
    paper("0912594880000001", "CORP00065", "CPT/Inf (2025) 03", "Report to the Norwegian Government on the visit to Norway", "2025-01-21"),
    paper("0912594880000002", "CORP00065", "CPT/Inf(2019)1", "Report on the visit to Norway", "2019-01-17", text="isolation"),
    paper("0912594880000003", "CORP00065", "CPT/Inf (2025) 16", "Response of the Norwegian Government to the report", "2025-06-19"),
    paper("0912594880000004", "CORP00065", "", "Shadow report by an NGO on Norway", "2025-07-01"),
    paper("0912594880000005", "CORP00065", "", "Prison report 2025", "2025-07-02"),
    paper("0912594880000006", "CORP00065", "", "Newsletter December", "2025-12-18"),
    paper("0912594880000007", "CORP00061", "", "Seventh report on Norway (translation in Norwegian)", "2025-10-28", "nor", ""),
    paper("0912594880000008", "CORP00133", "", "No. 10/2020 Aland Union v. Norway. Case Document no. 9, Response by Aland on the observations of the Government", "2021-09-09"),
    paper("0912594880000009", "CORP00133", "", "CC 10-2020 Decision on just nothing", "2025-09-09"),
]
ARTICLES = {"07-01-000": "Art. 7-1", "07-10-000": "Art. 7-10", "01-02-000": "Art. 1-2", "24-00-163": "Art. 24"}
TEXTS: dict[str, bytes] = {}
asked = []


def fits(r, clause):
    """Enough of the sites' query language for the script's own queries."""
    def one(m):
        fld, op, value = m.group(1), m.group(2), (m.group(3) if m.group(3) is not None else m.group(4))
        have = str(r.get("iso") if fld == "CoEValidationDate" else r.get(fld) or "")
        if op == "=":
            return str(value in have.split(";"))
        if op == ":":
            flat = [" ".join(re.findall(r"\w+", x.lower())) for x in (value, have)]
            return str(flat[0] in flat[1])
        return str(have[:10] >= value if op == ">=" else have[:10] <= value)
    expr = re.sub(r'(\w+)(>=|<=|=|:)(?:"([^"]*)"|([\w]+))', one, clause)
    expr = re.sub(r'"([^"]*)"', lambda m: str(m.group(1) in r.get("text", "")), expr)
    return eval(expr.replace(" AND ", " and ").replace(" OR ", " or ").replace("NOT ", "not "), {})  # noqa: S307 - our own string


def fake(url, timeout=0, tries=0):
    u = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
    asked.append(url)
    if u.path.endswith("resources"):
        return json.dumps([{"Title": "ArticleCode", "TermValue": k, "TermName": v} for k, v in ARTICLES.items()]).encode()
    table = GENERAL if "search.coe.int" in u.netloc else ROWS
    if u.path.endswith("refiners"):
        got = [r for r in table if fits(r, q["query"])]
        return json.dumps([{"refinername": q["refiners"], "refinementname": x, "refinementcount": 1} for x in sorted({r.get(q["refiners"], "") for r in got})]).encode()
    if u.path.endswith("results"):
        assert q["select"], "an empty select is refused by the site"
        assert "rankingModelId" not in q
        got = [r for r in table if fits(r, q["query"])]
        if q["sort"]:
            f = q["sort"].split()[0]
            got.sort(key=lambda r: r.get("iso") if f == "CoEValidationDate" else r.get(f, ""), reverse=True)
        a, n = int(q["start"]), int(q["length"])
        keep = q["select"].split(",")
        return json.dumps({"resultcount": len(got), "results": [{"columns": {k: v for k, v in r.items() if k in keep}} for r in got[a:a + n]]}).encode()
    return TEXTS[q.get("id") or u.path.rsplit("/", 1)[-1]]


real_request, reader.request = reader.request, fake

print("document numbers")
for a, b in (("CPT/Inf (2019) 1", "CPT/Inf(2019)01"), ("CPT/Inf (93) 13", "CPT/Inf(1993)13"), ("Greco-Eval-IV-Rep-2013-10E-Final-X-PUBLIC", "GrecoEvalIVRep(2013)10"),
             ("GrecoRC5-2022-2-Final-eng-X", "GrecoRC5(2022)2"), ("NOR-CbC-VII-2026-29-ENG", "CRI(2026)29"), ("GRETA(2022_07)_X_3_Report_en.docx", "GRETA(2022)07"),
             ("NOR-8th-CM-RecChL-2022-3", "CM/RecChL(2022)3"), ("MIN-LANG (2026) 1", "MIN-LANG(2026)1_9th report"), ("ACFC/OP/V(2021)7", "ACFC/OP/V(2021)007"),
             ("cc-198-2021-dmerits-en", "Complaint No. 198/2021")):
    check(f"{a} = {b}", c.ref_key(a), c.ref_key(b))
    check("  and not empty", bool(c.ref_key(a)))
for a, want in (("REC-17-2023-30-ENG", "CRI(2023)30"), ("REC-05rev-2022-06-ENG", "CRI(2022)6"), ("198/2021", "CC(2021)198"), ("No. 74/2011 Aland v. Norway", "CC(2011)74"),
                ("Décision_CC 224-2023", "CC(2023)224"), ("Visit 12-2023 to the prison", "")):
    check(f"{a} is {want or 'no number'}", c.ref_key(a), want)
check("a part is another document", c.ref_key("CPT/Inf (2025) 03 - Part") != c.ref_key("CPT/Inf (2025) 03"))
check("a questionnaire reply too", c.ref_key("GRETA (2023)11_NOR_rep") != c.ref_key("GRETA(2023)11"))
check("1 is not 12", c.ref_key("CPT/Inf (2019) 1") != c.ref_key("CPT/Inf (2019) 12"))
check("a title without a number", c.ref_key("Seventh report on Norway"), "")
check("dates that cannot be right", [c.day(x) for x in ("0001-01-01T00:00:00", "1011-03-30T00:00:00", "3023-03-22T00:00:00", "21/01/2025 00:00:00")], ["", "", "", "2025-01-21"])

print("reports")
out, _ = run("reports", "--state", "Norway", "--body", "cpt")
only, own = out.split("IN HUDOC-CPT (")[0], out.split("IN HUDOC-CPT (")[1]
check("the newer report is found", "CPT/Inf (2025) 03" in only and 'doc "rm:0912594880000001"' in only)
check("a report in both is listed once", out.count("on the visit to Norway"), 1)
check("sections make one document", own.count("p-nor-20180101-en"), 1)
check("the database is behind", "THE DATABASE IS BEHIND" in out)
check("the newest date skips one that cannot be right", "newest document is of 2019-05-01" in out)
check("the State's reply is the State's", re.search(r"Government response.*THE STATE'S VIEW", out) is not None)
check("an NGO's report is not the CPT's", re.search(r"Submission by others.*THE SENDER'S VIEW", out) is not None)
check("nor is one without a number", re.search(r"Paper without a number.*UNCERTAIN", out) is not None)
check("the newsletter is counted, not listed", "Newsletter" not in out and "1 other papers only in the general search (1 Other paper)" in out)
check("--all lists it", "Newsletter" in run("reports", "--state", "Norway", "--body", "cpt", "--all")[0])
out, _ = run("reports", "--state", "NO", "--body", "ecri")
check("languages are paired", out.count("CRI(2025)29: Seventh report") == 1 and "also FRE, NOR" in out)
check("the comments have the same number, and are kept", "Government comments" in out)
check("a paper without a number, of the same day, is the same", "ONLY IN" not in out)
check("--lang", "NOR-CbC-VII-2025-29-NOR" in run("reports", "--state", "Norway", "--body", "ecri", "--lang", "nor")[0])
out, _ = run("reports", "--state", "Norway", "--body", "esc")
check("conclusions are left to their own command", "def/NOR" not in out and "use `conclusions`" in out)
check("a decision has its own date", "- 2022-03-04 | ESC | Decision on the merits" in out)
check("unknown State", "Unknown State" in run("reports", "--state", "Atlantis")[1])
check("--since", "Visit 2018" not in run("reports", "--body", "cpt", "--state", "Norway", "--since", "2020")[0])
check("a type the general search cannot give", "newer ones may exist" in run("reports", "--body", "cpt", "--type", "statement")[0])

print("search")
out, _ = run("search", "isolation", "--state", "Norway", "--body", "cpt")
check("the sections with the words, in order", re.findall(r"in: (.*)", out), ["I. INTRODUCTION", "II. FACTS / B. Prisons"])
check("a newer report not searched to the end is named", "NOT SEARCHED TO THE END: 1 report that" in out and 'grep "rm:0912594880000001" "isolation"' in out)
out, _ = run("search", "nothing", "--state", "Norway", "--body", "cpt")
check("nothing found: the report is still named", "0 documents in the database" in out and "NOT SEARCHED TO THE END" in out)

print("a server that fails is not an empty answer")


def half(url, *a, **k):
    if "search.coe.int" in url:
        raise c.Unreachable("HTTP 502 for " + url)
    return fake(url)


reader.request = half
out, _ = run("reports", "--state", "Norway", "--body", "cpt", "--refresh")
check("the general search", "COULD NOT CHECK the general search" in out and "Visit 2018" in out)


def gone(url, *a, **k):
    raise c.Unreachable("HTTP 502 for " + url)


reader.request = gone
out, _ = run("reports", "--state", "Norway", "--body", "cpt,ecri", "--refresh")
check("the databases", "NOT CHECKED: CPT, ECRI" in out)
reader.request = lambda *a, **k: b"<html>hello</html>"
check("another form", "may have changed" in run("conclusions", "--state", "Sweden", "--refresh")[1])
reader.request = fake

print("Social Charter")
out, _ = run("conclusions", "--state", "Norway", "--article", "7§1", "--refresh")
check("7§1 is not 7§10", re.findall(r'doc "(.*)"', out), ["2023/def/NOR/7/1/EN", "2011/def/NOR/7/1/EN"])
check("result and article", "Conclusions 2023 | Norway | Art. 7§1 | NON-CONFORMITY" in out)
check("--result", re.findall(r'doc "(.*)"', run("conclusions", "--state", "Norway", "--result", "c", "--cycle", "2023")[0]), ["2023/def/NOR/7/10/EN"])
check("an article the Charter lacks", "no Article 99" in run("conclusions", "--article", "99")[1])
out, _ = run("complaint", "10/2020")
check("10/2020 is not 110/2020", "Beland" not in out and "cc-10-2020-dmerits-en" in out)
check("both labels, and a warning", "violation of Art. 1§2, Art. 24" in out and "no violation of Art. 24" in out and "under both labels" in out)
check("a party's paper is not the State's or the Committee's", re.search(r"Paper in a complaint.*UNCERTAIN: a party's", out) is not None and "STATE'S VIEW" not in out)
check("by name", "cc-10-2020-dmerits-en" in run("complaint", "Aland", "Union")[0])
check("several by name", "2 complaints match" in run("complaint", "Norway")[0])

print("paragraph numbers")


def p(*xs):
    return "".join(f"<p>{x}</p>" for x in xs).encode()


body = ["The authorities have taken several steps, and the Committee welcomes them, but the situation is far from satisfactory in many places."] * 2
paras = []
for n in range(1, 31):
    if n == 1:
        paras.append("<b>I. INTRODUCTION</b>")
    if n == 4:
        paras += ["<b>II. FINDINGS</b>", "<b>A. Prisons</b>", "<b>1. Material conditions</b>"]
    if n == 20:
        paras += ["<b>2. Isolation</b>"]
    if n == 25:
        paras.append("25. <b>The Prisons Act</b>")  # looks like a heading, introduces a quotation
    elif n != 28:
        paras.append(f"{n}. Paragraph {n} of the report. {' '.join(body)}")
    if n == 9:
        paras += [f"{k}. item {k} of a quoted list;" for k in range(1, 13)]
    if n == 22:
        paras.append("Isolation goes on in an unnumbered passage.")
tail = ["<b>LIST OF RECOMMENDATIONS</b>"] + [f"{k}. (para. {k + 3}) A recommendation, repeated in the appendix." for k in range(1, 8)]
tail += ["<b>BIBLIOGRAPHY</b>"] + [f"{k}. Author {k} (2024), A work with a title." for k in range(1, 41)]
TEXTS["p-nor-20180101-en"] = p("<b>CONTENTS</b>", "I. INTRODUCTION 5", "II. FINDINGS 7", *paras, *tail)
out, _ = run("get", "CPT/Inf (2019) 1")
check("the report's own numbers, not the longer bibliography's", "Numbered paragraphs: 1-30" in out)
check("a number without a paragraph is told", "not found as paragraphs of their own: 28" in out)
check("the other series are named", "ANOTHER SERIES, 1-40, after these: [under: BIBLIOGRAPHY]" in out and "ANOTHER SERIES, 1-7, after" in out)
out, _ = run("para", "CPT/Inf (2019) 1", "10,22,28")
check("para. 10, after a list with a 10", "10. Paragraph 10 of the report" in out)
check("its headings", "[para. 10] [under: II. FINDINGS > A. Prisons > 1. Material conditions]" in out)
check("the bibliography's 10 is warned of", "another series of numbers has a 10 too, [under: BIBLIOGRAPHY]" in out)
check("an unnumbered passage belongs to the paragraph above", "Isolation goes on" in out)
check("a missing one is not replaced", "[para. 28] NOT FOUND" in out)
check("past the end", "there is no para. 99" in run("para", "CPT/Inf (2019) 1", "99")[0])
check("a heading-like paragraph is a paragraph", "[para. 25]" in run("para", "p-nor-20180101-en", "25")[0])
out, _ = run("grep", "p-nor-20180101-en", "unnumbered passage")
check("grep tells the place", "[under: II. FINDINGS > A. Prisons > 2. Isolation], para. 22" in out)
out, _ = run("outline", "p-nor-20180101-en")
check("outline", "from para. 4: A. Prisons" in out and "I. INTRODUCTION 5" not in out)
check("a section's link gives the document", "Norway: Visit 2018" in run("get", "https://hudoc.cpt.coe.int/eng?i=p-nor-20180101-en-12")[0])

spread = [f"{n}. Paragraph {n}. {' '.join(body)}" for n in range(1, 21)]
sparse = [f"{k}. a short item;" for k in range(1, 7)]
got, _ = reader.paragraphs([sparse[0], *spread[:4], sparse[1], *spread[4:9], sparse[2], sparse[3], *spread[9:], sparse[4], sparse[5]])
check("a few scattered numbers do not beat the report's own", (min(got), max(got), len(got)), (1, 20, 20))
got, _ = reader.paragraphs([x for x in spread if not x.startswith(("8.", "9.", "10.", "11."))])
check("a gap of four does not end the series", max(got), 20)

TEXTS["2023/def/NOR/7/1/EN"] = p("Article 7", *["The Committee concludes that the situation is not in conformity with the Charter on this ground. "] * 12)
out, _ = run("get", "2023/def/NOR/7/1/EN")
check("a short text is printed, without paragraphs", "No numbered paragraphs" in out and "not in conformity" in out)
TEXTS["0912594880000001"] = p("Report", "1. One word.") + b"<script src='/cdn-cgi/challenge-platform/x.js'></script>"
out, msg = run("get", "CPT/Inf (2025) 03")
check("  and a paper's number in another form", c.ref_key("GREVIO-Inf(2026)16"), c.ref_key("GREVIO/Inf(2026)16"))
check("a number found only in the general search", "https://rm.coe.int/0912594880000001" in out and "Whose text: CPT" in out)
check("Cloudflare's script on a page is no challenge", (msg, "One word." in out), ("", True))
TEXTS["0912594880000003"] = b"<html><title>Just a moment...</title><div>x</div></html>"
check("a challenge is", "gave no text" in run("get", "rm:0912594880000003")[1])
TEXTS["NOR-CbC-VII-2025-29-ENG"] = p(*[f"{k}. ECRI notes the point. {' '.join(body)}" for k in range(1, 9)])
out, _ = run("get", "CRI(2025)29")
check("report and comments share a number: the report, and a note", "Seventh report on Norway" in out and "NOR-COM-VII-2025-29-ENG" in out)
check("a complaint's number", "`complaint" in run("get", "10/2020")[1])
_, msg = run("get", "CPT/Inf (2030) 1")
check("not found is not 'does not exist'", "does not mean that it does not exist" in " ".join(msg.split()))

out, _ = run("reports", "--state", "Norway", "--body", "cpt", "--type", "comments")
check("the CPT's database has no responses: the general search is asked", "CPT/Inf (2025) 16" in out and "https://www.coe.int/en/web/cpt" in out)
d = {"general": True, "body": "greco", "id": "0912594880000099", "ref": "", "title": "GrecoRC5(2025)4-Final-eng-Norway-PUBLIC"}
check("a number that only the title has", c.human_ref(d), "GrecoRC5(2025)4")
d = {"general": True, "body": "fcnm", "id": "0912594880000098", "ref": "", "title": "6th Opinion Atlantis_EN"}
check("an opinion of the Advisory Committee without a number", (c.type_of(d)[1], c.type_of(d)[2][:22]), ("report", "THE ADVISORY COMMITTEE"))
check("the date of a conclusion is not to be trusted", "Cite the cycle" in run("get", "2023/def/NOR/7/1/EN")[0])
TEXTS["0912594880000001"] = p("CPT/Inf (2025) 04", "Report", "1. One word.")
check("a paper filed under a wrong number", "THE FIRST PAGE HAS ANOTHER NUMBER: CPT/Inf (2025) 04, not CPT/Inf (2025) 03" in run("get", "CPT/Inf (2025) 03", "--refresh")[0])
d = {"general": True, "body": "greta", "id": "0912594880000097", "ref": "GREVIO/Inf(2025)3", "title": "GREVIO report on Atlantis"}
check("a paper filed under another body", (c.type_of(d)[1], "GREVIO, by its number" in c.type_of(d)[2]), ("other", True))
own = lambda s: k if (k := c.ref_key(s)).startswith("ACFCOP") else ""  # noqa: E731
check("the number is on the second page, after a cover", reader.other_number("FIFTH OPINION\n\nX\fACFC/OP/V(2022)8\n\nPublished\fTEXT", own, ""), "ACFC/OP/V(2022)8")
GENERAL.append(paper("0912594880000021", "CORP00061", "CRI(2025)30", "Seventh report on Norway, a copy", "2025-12-02"))
TEXTS["0912594880000021"] = p("CRI(2025)29", "Report")
check("a copy points to HUDOC's own", "rather use `CRI(2025)29`" in run("get", "rm:0912594880000021")[0])
check("a part in Serbian is a part", c.ref_key("CPT/Inf (2026) 13 - Deo") != c.ref_key("CPT/Inf (2026) 13"))
GENERAL.append(paper("0912594880000020", "CORP00065", "CPT/Inf (2026) 77 - Part", "Summary of the report on Norway", "2025-12-01"))
check("a summary is not given for the report", "Only a part or summary" in run("get", "CPT/Inf (2026) 77")[1])
blocks = ["<x>", "Strasbourg Cedex F-67075", "EXECUTIVE SUMMARY", "1. One is a paragraph of the summary.", "2. Two is as well.", "Priority recommendations", "1. The Committee urges them.",
          "2. The Committee urges them again.", "3. Three goes on."]
where = reader.place_of(blocks, 7, {1: 3, 2: 4, 3: 8})
check("a list's item is not the paragraph before it", "NOT A PARAGRAPH: no. 2 of a list, after para. 2" in where and "Priority" in where)
check("an address is no heading", "Cedex" not in reader.place_of(blocks, 3, {1: 3, 2: 4, 3: 8}))
books = ["LIST OF WORKS", "74. Author, A work.", "75. Directorate of Health, Information in Languages", "76. Author, Another work on isolation."]
check("nor is a line of a bibliography", reader.place_of(books, 3, {}), "[under: LIST OF WORKS]")

print("refused")


def refuse(*_a, **_k):
    raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)


importlib.reload(reader)
importlib.reload(c)
reader.urllib.request.urlopen = refuse
def closed(*_a, **_k):
    raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)


reader.urllib.request.urlopen = closed
try:
    reader.request(reader.FILES + "/0912594880000001")
    got = ""
except SystemExit as e:
    got = str(e)
check("a file closed to the public is not a block", got.startswith("NOT PUBLIC"))
reader.urllib.request.urlopen = refuse
check("BLOCKED", run("get", "CPT/Inf (2031) 1")[1].startswith("BLOCKED: HTTP 403"))

version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("the User-Agent has the plugin's version", f"coe-monitoring-skill/{version} " in c.USER_AGENT)

print(f"\n{failures} failure(s)" if failures else "\nall passed")
sys.exit(bool(failures))
