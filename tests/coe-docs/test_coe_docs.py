#!/usr/bin/env python3
"""Offline tests for scripts/coe_docs.py (no network). The answers have the shape
of search.coe.int in December 2026; titles and texts are invented.
Run: python tests/coe-docs/test_coe_docs.py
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

os.environ["COE_DOCS_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "coe-docs"
sys.path.insert(0, str(PLUGIN / "skills" / "coe-docs" / "scripts"))
import coe_docs as c  # noqa: E402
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


VC, CM = "CORP00062", "CORP00010"


def paper(n, corp, ref, title, date, lang="eng", geo="", text=""):
    y, m, d = date.split("-")
    oid = f"09125948800000{n:02d}"
    return {"contentsitename": "COE_SEARCH_OTHERS", "CoEObjectId": oid, "CoEIdentifier": f"{oid};{oid};0000000000000000", "CoECorporateAuthorId": corp,
            "CoEReference": ref, "Title": title, "CoEValidationDate": f"{d}/{m}/{y} 00:00:00", "iso": date, "CoELanguageId": lang, "CoEGeographyId": geo, "text": text}


ROWS = [
    paper(1, VC, "CDL-AD(2016)007", "Checklist on something, adopted at its 106th Plenary Session (Venice, 11-12 March 2016)", "2016-03-18", text="courts"),
    paper(2, VC, "CDL-AD(2016)007", "Liste des critères", "2016-03-18", "fre", text="courts"),
    paper(3, "CORP00137", "CDL-AD(2016)007", "A booklet", "2017-01-01"),
    paper(4, VC, "CDL-AD(2020)010", "Norway - Opinion on a draft law on courts", "2020-06-20", geo="NOR", text="Opinion No. 900/2020 courts"),
    paper(5, VC, "CDL-AD(2021)011-e", "Joint Opinion on another law of Norway", "2021-06-20", text="courts"),
    paper(6, VC, "CDL-REF(2020)020", "Norway - Draft law on courts", "2020-05-20", geo="NOR"),
    paper(7, VC, "CDL-PI(2022)012", "Norway - Urgent Opinion on courts", "2022-05-20", geo="NOR"),
    paper(8, VC, "CDL-AD(2002)023rev2-cor", "Code of Good Practice in Something", "2018-10-25"),
    paper(10, CM, "Rec(87)3", "on invented rules", "1987-02-12"),
    paper(11, CM, "Rec(2006)2", "Recommendation on invented rules", "2006-01-11", text="Rec(87)3 replaces"),
    paper(12, CM, "Rec(2006)2-rev", "Recommendation on invented rules", "2020-07-01", text="Rec(87)3 replaces"),
    paper(13, CM, "Rec(2006)2", "Rekommandasjon om oppdiktede regler", "2006-01-11", "nor"),
    paper(14, CM, "CM/Rec(2010)5", "Recommendation on another matter", "2010-03-31", text="Rec(87)3"),
    paper(15, CM, "CM(2010)4-add3final", "Recommendation CM/Rec(2010)5 on another matter - Explanatory Memorandum", "2010-03-31"),
    paper(16, CM, "CM(2010)4-add3", "Draft Recommendation CM/Rec(2010)5 - Explanatory Memorandum", "2010-02-01"),
    paper(17, CM, "CM/Rec(2010)50", "Recommendation with a longer number", "2010-12-31"),
    paper(18, CM, "Res(77)31", "on acts", "1977-09-28"),
    paper(19, "CORP00136", "Rec(2006)2", "A booklet on the rules", "2007-01-11"),
]
FILES: dict[str, bytes] = {}
asked: list[str] = []


def fits(r, clause):
    """Enough of the site's query language for the script's own queries."""
    def one(m):
        fld, op, value = m.group(1), m.group(2), (m.group(3) if m.group(3) is not None else m.group(4))
        have = str(r.get("iso") if fld == "CoEValidationDate" else r.get(fld) or "")
        if op == "=":
            return str(value in have.split(";"))
        if op == ":":
            flat = [" ".join(re.findall(r"\w+", x.lower())) for x in (value, have)]
            return str(flat[0] in flat[1])
        return str(have[:10] >= value)
    expr = re.sub(r'(\w+)(>=|=|:)(?:"([^"]*)"|([\w]+))', one, clause)
    expr = re.sub(r'"([^"]*)"', lambda m: str(m.group(1) in r.get("text", "")), expr)
    return eval(expr.replace(" AND ", " and ").replace(" OR ", " or ").replace("NOT ", "not "), {})  # noqa: S307 - our own string


def fake(url, timeout=0, tries=0):
    u = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
    asked.append(url)
    if u.path.endswith("results"):
        got = [r for r in ROWS if fits(r, q["query"])]
        assert q["sort"] or q["start"] == "0", "without a sort, the second page repeats and skips rows"
        if q["sort"]:
            got.sort(key=lambda r: r["iso"], reverse=True)
        a, n = int(q["start"]), int(q["length"])
        keep = q["select"].split(",")
        return json.dumps({"resultcount": len(got), "results": [{"columns": {k: v for k, v in r.items() if k in keep}} for r in got[a:a + n]]}).encode()
    return FILES[u.path.rsplit("/", 1)[-1]]


reader.request = fake


def p(*xs):
    return ("<!DOCTYPE html><html><head><title>A title nobody sees</title></head><body>" + "".join(f"<p>{x}</p>" for x in xs) + "</body></html>").encode()


print("numbers")
for a, b in (("Recommendation No. R (87) 3", "Rec(87)3"), ("R(87)3", "Rec(1987)3"), ("CM/Rec(2010)5", "Recommendation CM/Rec (2010) 5"), ("Rec(2006)2", "CM/Rec(2006)2"),
             ("CDL-AD(2016)007-e", "CDL-AD (2016) 7"), ("Resolution (77) 31", "Res(77)31"), ("Rec(2006)2-rev", "Rec(2006)2 rev"), ("Recommendation 2010/5", "CM/Rec(2010)5"),
             ("https://www.venice.coe.int/webforms/documents/?pdf=CDL-AD(2016)007-e", "CDL-AD(2016)007")):
    check(f"{a} = {b}", c.ref_key(a), c.ref_key(b))
    check("  and not empty", bool(c.ref_key(a)))
check("a memorandum is another document", c.ref_key("ExpRec(97)20"), ("EXP", 1997, 20, ""))
check("so is a revised one", c.ref_key("Rec(2006)2-rev") != c.ref_key("Rec(2006)2"))
check("so is an addendum", c.ref_key("CDL-AD(2005)034add2") != c.ref_key("CDL-AD(2005)034"))
check("no number", c.ref_key("European Prison Rules"), None)
check("a CM paper's number is not a recommendation's", c.ref_key("CM(2022)43-addfinal"), None)

print("lists")
out, _ = run("list", "--state", "Norway")
check("by the State's code or the title", re.findall(r'doc "(.*?)"', out), ["CDL-AD(2021)011-e", "CDL-AD(2020)010"])
out, _ = run("list", "--state", "Norway", "--drafts")
check("--drafts: the text asked about is not the Commission's", re.search(r"CDL-REF\(2020\)020[\s\S]*?NOT THE COMMISSION'S", out) is not None)
check("an urgent opinion before the plenary is told", re.search(r"Urgent opinion, as first issued[\s\S]*?RAPPORTEURS", out) is not None)
out, _ = run("list", "--from", "cm", "--since", "2006")
check("each number once, longer numbers apart", sorted(re.findall(r'doc "(.*?)"', out)), ["CM/Rec(2010)5", "CM/Rec(2010)50", "Rec(2006)2", "Rec(2006)2-rev"])
check("a State makes no sense for recommendations", "all member States" in run("list", "--from", "cm", "--state", "Norway")[1])
check("something must be asked for", "at least one" in run("list")[1])
out, _ = run("search", "courts", "--from", "venice")
check("search: English first, by relevance", "best match first" in out and out.count("CDL-AD(2016)007\n") == 1 and "Liste" not in out)
check("nothing found is not 'does not exist'", 'is not "does not exist"' in run("search", "nowhere")[0])

print("one document")
FILES["0912594880000001"] = p("I. INTRODUCTION", *(f"{n}. Paragraph {n} of the text, which goes on for a while and says what the Commission thinks of courts." for n in range(1, 13)),
                              '44<i>. The State must act by law.</i><a href="#_edn1" id="_ednref1"><sup>[1]</sup></a>') + b'<div id="_edn1"><p><a href="#_ednref1">[1]</a> See the report.</p></div>'
out, _ = run("get", "https://www.venice.coe.int/webforms/documents/?pdf=CDL-AD(2016)007-e")
check("the Commission's own text, not the booklet", "/0912594880000001" in out and "adopted text" in out)
check("the date of adoption is in the title", "Venice, 11-12 March 2016" not in out.split("Checklist")[0] and "11-12 March 2016, by its title" in out)
txt = reader.cache_dir() / reader.DOCS / "CDL-AD(2016)007_0912594880000001.txt"
text = txt.read_text(encoding="utf-8")
check("the page's title and doctype are not text", "DOCTYPE" in text or "nobody sees" in text, False)
check("an endnote is marked", "[fn 1]" in text and "[fn 1] See the report." in text)
check("a paragraph's number", "7. Paragraph 7" in run("para", "CDL-AD(2016)007", "7")[0])
check("44*. is a number too", bool(reader._NUMBERED.match("44*. The State must act by law.*")))
check("a rule's number is for recommendations", "recommendations only" in run("para", "CDL-AD(2016)007", "18.1")[1])
FILES["0912594880000008"] = p("A code.")
check("the only version there is told", "version 'rev2cor'" in run("get", "CDL-AD(2002)023")[0])
check("a file number gives the texts with it", 'doc "CDL-AD(2020)010"' in run("get", "Opinion No. 900/2020")[1])
check("not found", "does not mean that it does not exist" in run("get", "CDL-AD(2030)001")[1])
check("a language that is not there", "There is: ENG, FRE" in run("get", "CDL-AD(2016)007", "--lang", "ger")[1])
check("ResDH", "hudoc" in run("get", "CM/ResDH(2016)5")[1])
check("a name is not a number", "list --title" in run("get", "Prison Rules")[1])

print("a recommendation")
FILES["0912594880000010"] = p("Old rules.")
FILES["0912594880000011"] = p("Recommends that governments be guided by the rules in the appendix to this recommendation, which replaces the above-mentioned "
                              "Recommendation No. R (87) 3 of the Committee of Ministers.", "The rules.")
FILES["0912594880000012"] = FILES["0912594880000011"]
out, _ = run("get", "Recommendation No. R (87) 3")
check("replaced: by the first that says so", "REPLACED, IT SEEMS, by Rec(2006)2 (2006)" in out and "which replaces the above-mentioned Recommendation No. R (87) 3" in out)
check("  the later one only says it too", "Also said in: Rec(2006)2-rev" in out)
check("those that cite it", "cite it (3)" in out)
k = c.ref_key("Rec(92)16")
for s, want in (("Replaces by the text of the present recommendation: - Recommendation Rec(2000)22 on one thing; and - Recommendation Rec(92)16 on another", True),
                ("Recommendation No. R (92) 16 is hereby replaced by the present one", True), ("has prompted the replacement of Recommendation No. R(92)16", True),
                ("Having regard to Recommendation Rec(92)16. It replaces nothing", False), ("which replaces Recommendation Rec(92)1", False)):
    check(f"replaces? {s[:60]}", bool(c.replaced_by(k, s)), want)
FILES["0912594880000014"] = p(
    "<b>Recommendation CM/Rec(2010)5</b>", "Considering that the aim is unity,", "Recommends that member States:", "1. examine measures;", "2. ensure that they work;",
    "<i>Appendix to Recommendation CM/Rec(2010)5</i>", "<b>I. Right to life</b>", "1. Member States should investigate.", "2. They should do so quickly.", "15. of the Statute applies.",
    "<b>II. Prisons</b>", "3.1 Cells should be large.", "3.2 They should be clean:", "a. every day;", "3.2.a They should be light.", "<b>Principle 1 (Sources)</b>",
    "<i>a.</i> Nobody must tell.", "Principle 2 (Limits)", "1. There are none.")
out, _ = run("get", "CM/Rec(2010)5")
check("the final memorandum, not the draft", 'doc "rm:0912594880000015"' in out and "0912594880000016" not in out)
check("none replaces it", "No later recommendation found" in out)
check("the parts", "the recommendation itself: 1-2" in out and "THE NUMBERS BEGIN AGAIN" in out)
out, _ = run("para", "CM/Rec(2010)5", "2")
check("a number in several places: all, with the place", "[2] OCCURS 3 TIMES" in out and "[2] the recommendation itself\n2. ensure" in out
      and "[2] Appendix to Recommendation CM/Rec(2010)5 > I. Right to life\n2. They should" in out)
out, _ = run("para", "CM/Rec(2010)5", "3.2, 3")
check("3.2 has its list and 3.2.a", "a. every day;" in out and "3.2.a They should be light." in out)
check("3 gives 3.1 and 3.2", "[3.1]" in out and "[3.2]" in out)
check("a number that only stands at a line's start is no point", "[15] NOT FOUND" in run("para", "CM/Rec(2010)5", "15")[0])
check("a principle's text", "Nobody must tell" in run("para", "CM/Rec(2010)5", "Principle 1")[0])
out, _ = run("grep", "CM/Rec(2010)5", "large")
check("grep tells the place", "[3.1] Appendix to Recommendation CM/Rec(2010)5 > II. Prisons" in out)
check("outline", "  II. Prisons" in run("outline", "CM/Rec(2010)5")[0])
FILES["0912594880000011"] = p("The rules.")
out, _ = run("get", "Rec(2006)2")
check("a revised version is told", "OTHER VERSIONS OF THIS NUMBER: Rec(2006)2-rev" in out and "/0912594880000011" in out)
FILES["0912594880000013"] = p("Reglene.")
check("a translation is told", "authentic" in run("get", "Rec(2006)2", "--lang", "nor")[0])
paged = "Recommends that:\n1. they act;\n\n                      Appendix to Recommendation No. R (97) 20\n\nScope\n\n1. The rules apply\nto all of\n15. them.\n\f106\n   Recommendation No. R (97) 20\n\n2. They are strict.\n\f"
pts = c.points(c.rec_lines(paged))
check("a PDF: appendix, line ends and page headers", [(x["label"], x["part"][:8]) for x in pts], [("1", "the reco"), ("1", "Appendix"), ("2", "Appendix")])

FILES["0912594880000012"] = p("Recommends that they act.", "Appendix to Recommendation Rec(2006)2-rev",
                              "1. Details.", "2. At admission:", "a. health;", "2A.1 Records are kept.", "2A.2. They hold:", "e. separations.", "3A The following applies.", "4. Allocation.")
out, _ = run("para", "Rec(2006)2-rev", "2A.2, 3a, 2", "--refresh")
check("a rule with a letter is a rule of its own", "[2A.2]" in out and "e. separations." in out and "[3A]" in out and out.count("separations") == 1)
check("grep too", "[2A.2]" in run("grep", "Rec(2006)2-rev", "separations")[0])
FILES["0912594880000004"] = p("CDL-AD(2020)019", "I. INTRODUCTION", *(f"{n}. Paragraph {n} is a comment on courts that goes on for some time." for n in range(1, 9)),
                              "<b>II. Judicial Councils</b>", "i. Is there a council?", "9. A last comment on councils in this text.") \
    + b'<div id="ftn1"><p><a href="#_ftnref1" id="_ftn1">[1]</a> A note.</p></div>'
out, _ = run("grep", "CDL-AD(2020)010", "Is there a council")
check("a question under a new heading has no paragraph number", "NO PARAGRAPH NUMBER: after para. 8" in out and "Judicial Councils" in out)
check("  and is marked in the paragraph above", "[UNDER A NEW HEADING, so perhaps no part of para. 8:]" in run("para", "CDL-AD(2020)010", "8")[0])
check("another number on the first page", "THE FIRST PAGE HAS ANOTHER NUMBER: CDL-AD(2020)019" in out)
check("footnotes in rm.coe.int's own form", "A note." not in run("para", "CDL-AD(2020)010", "9")[0])

FILES["0912594880000012"] = p("Recommends that they act.", "When this recommendation was adopted, the Representative of Atlantis reserved the right of the government to comply or not with Rule 3A "
                              "and Rule 1, paragraph 2.", "Appendix to Recommendation Rec(2006)2-rev", "1.1 One.", "1.2 Two.", "2. At admission.", "3. Three.", "3A The following applies.")
check("a reservation to the rule asked for", "A STATE HAS RESERVED ITS POSITION on 3A" in run("para", "Rec(2006)2-rev", "3A", "--refresh")[0])
check("  also when it is written out", "RESERVED ITS POSITION on 1.2" in run("para", "Rec(2006)2-rev", "1.2")[0])
check("  and to other rules", "on parts of this recommendation" in run("para", "Rec(2006)2-rev", "2")[0])

print("a server that fails is not an empty answer")


def gone(url, *a, **k):
    raise c.Unreachable("HTTP 502 for " + url)


reader.request = gone
out, _ = run("list", "--state", "Norway", "--refresh")
check("list", "COULD NOT CHECK" in out and "NOT CHECKED: VENICE" in out)
check("get", "HTTP 502" in run("get", "CDL-AD(2016)007", "--refresh")[1])
reader.request = lambda *a, **k: b"<html>hello</html>"
check("another form", "may have changed" in run("get", "CDL-AD(2016)007", "--refresh")[1])


def refuse(*_a, **_k):
    raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)


importlib.reload(reader)
importlib.reload(c)
reader.urllib.request.urlopen = refuse
check("BLOCKED", run("get", "CDL-AD(2031)001")[1].startswith("BLOCKED: HTTP 403"))

version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("the User-Agent has the plugin's version", f"coe-docs-skill/{version} " in c.USER_AGENT)

print(f"\n{failures} failure(s)" if failures else "\nall passed")
sys.exit(bool(failures))
