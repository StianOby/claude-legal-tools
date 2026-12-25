#!/usr/bin/env python3
"""How hudoc.py turns a user's reference into a HUDOC query: application
numbers ("no. 14038/88"), ECLIs, Lucene pass-through, and case names
narrowed by respondent state ("Kurt v. Turkey" must not find Kurt v.
Austria). The table in fixtures/references.json is shared with
tests/test_browser.js, so the CLI and the in-page helper query alike.

No network. Run with `python tests/hudoc/test_references.py`.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[1] / "plugins" / "hudoc" / "skills" / "hudoc"
sys.path.insert(0, str(SKILL / "scripts"))

import hudoc  # noqa: E402

# Case names and citations are not all cp1252 (a Windows console).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


refs = json.loads((HERE / "fixtures" / "references.json").read_text(encoding="utf-8"))
for ref, clause, fallback in refs:
    got_clause, _, got_fallback, _ = hudoc.reference_query(ref)
    check(ref, [got_clause, got_fallback], [clause, fallback])

# resolve() retries without the respondent when the narrowed query is empty.
calls = []


def fake_query(clause, **kw):
    calls.append(clause)
    if "respondent" in clause:
        return {"results": []}
    return {"results": [{"columns": {"itemid": "001-1", "docname": "CASE OF KURT v. X",
                                     "doctype": "HEJUD", "languageisocode": "ENG"}}]}


hudoc._query = fake_query
row = hudoc.resolve("Kurt v. Turkey")
check("fallback without respondent", (row["itemid"], calls),
      ("001-1", ['docname:Kurt AND respondent="TUR"', "docname:Kurt"]))

# "Kurt v. Turkey" (live test, 2026-09): docname:Kurt also matches Özkurt,
# Bozkurt …, 213 hits. The 1998 judgment is past the first 50 rows, and a
# newer Özkurt judgment would win on date. Further pages are read, and a
# whole-word name match ranks first.
def kurt_rows():
    rows = [{"itemid": "001-145119", "docname": "CASE OF BELEK AND ÖZKURT v. TURKEY (No. 7)",
             "doctype": "HEJUD", "doctypebranch": "COMMITTEE", "languageisocode": "ENG",
             "kpdate": "2014-07-01T00:00:00"}]
    rows += [{"itemid": f"001-9{i:04d}", "docname": f"CASE OF BOZKURT {i} v. TURKEY",
              "doctype": "HEJUD", "doctypebranch": "CHAMBER", "languageisocode": "ENG",
              "kpdate": "2010-01-01T00:00:00"} for i in range(150)]
    rows.append({"itemid": "001-58198", "docname": "CASE OF KURT v. TURKEY",
                 "doctype": "HEJUD", "doctypebranch": "CHAMBER", "languageisocode": "ENG",
                 "kpdate": "1998-05-25T00:00:00"})
    rows += [{"itemid": f"001-8{i:04d}", "docname": f"CASE OF KIZILKURT {i} v. TURKEY",
              "doctype": "HEJUD", "doctypebranch": "CHAMBER", "languageisocode": "ENG",
              "kpdate": "2012-01-01T00:00:00"} for i in range(61)]
    return rows


KURT = kurt_rows()
starts = []


def paged_query(clause, start=0, length=20, **kw):
    starts.append(start)
    page = KURT[start:start + length]
    return {"resultcount": len(KURT), "results": [{"columns": c} for c in page]}


hudoc._query = paged_query
row = hudoc.resolve("Kurt v. Turkey")
check("Kurt v. Turkey finds the whole-word match past page 1", row["itemid"], "001-58198")
check("pages read up to the hit count", starts, [0, 50, 150])
check("whole-word match", [hudoc.name_matches({"docname": d}, ["Kurt"]) for d in
                           ["CASE OF KURT v. TURKEY", "CASE OF BELEK AND ÖZKURT v. TURKEY", "KURT c. TURQUIE"]],
      [True, False, True])
check("name leaves out 'and Others'", hudoc.reference_query("Lautsi and Others v. Italy [GC]")[3], ["Lautsi"])
check("one-letter applicant", hudoc.reference_query("A v. Norway")[3], ["A"])

# Which judgment a reference means; same rows and answers in test_browser.js.
cf = json.loads((HERE / "fixtures" / "choose.json").read_text(encoding="utf-8"))
for ref, want in cf["cases"]:
    try:
        got = hudoc.choose(ref, cf["rows"], [hudoc.title_side(ref)], ["ENG", "FRE"])["itemid"]
    except hudoc.AmbiguousReference as e:
        listed = [line.split()[0] for line in str(e).splitlines()[1:]]
        got = sorted(listed) if "different cases" in str(e) else "none fits"
    check("choose: " + ref, got, want)
check("other judgments of the case are listed",
      [d["itemid"] for d in hudoc.choose("Ireland v. UK", cf["rows"], ["Ireland"], ["ENG"])["other_documents"]], ["001-181585"])
check("a date that fits nothing is reported",
      "check the date" in hudoc.choose("Ireland v. UK, 1 May 1979", cf["rows"], ["Ireland"], ["ENG"])["resolve_note"], True)
check("initials are searched as a phrase", hudoc.reference_query("E.H. v. Norway")[0],
      '(docname:"E.H. v." OR docname:"E.H. c.") AND respondent="NOR"')
seen_ids = []
hudoc._query = lambda clause, **kw: seen_ids.append(clause) or {"resultcount": 1, "results": [{"columns": dict(cf["rows"][0])}]}
hudoc.resolve("https://hudoc.echr.coe.int/eng?i=001-57506")
check("a HUDOC link is an itemid", seen_ids, ['itemid="001-57506"'])

# A passing error on the HTML must not leave the PDF's text in the cache.
import tempfile  # noqa: E402
hudoc.ITEMS_DIR = Path(tempfile.mkdtemp())
hudoc._save_metadata({"itemid": "001-9"})
hudoc.pdf_to_text, pdf_to_text = lambda p: "from the PDF", hudoc.pdf_to_text


def broken(url, **kw):
    if "html/body" in url:
        raise RuntimeError("HTTP 500")
    return b"%PDF"


hudoc._http_get = broken
first = hudoc.fetch_text("001-9").read_text(encoding="utf-8")
hudoc._http_get = lambda url, **kw: b"<p>1. From the HTML.</p>"
check("the HTML is asked for again after an error", [first, hudoc.fetch_text("001-9").read_text(encoding="utf-8")],
      ["from the PDF", "1. From the HTML.\n"])
hudoc.pdf_to_text = pdf_to_text

# Citations in `scl`: comma lists, French citations, Series A without a
# number. Same table as tests/hudoc/test_browser.js.
for raw, name, appnos, date in json.loads((HERE / "fixtures" / "scl.json").read_text(encoding="utf-8")):
    got = hudoc.parse_scl(raw)[0]
    check("scl: " + name, [got["name"], got["appnos"], got["date"]], [name, appnos, date])
cites = hudoc.parse_scl("Klass and Others v. Germany, 6 September 1978, Series A no. 28; "
                        "Roman Zakharov v. Russia [GC], no. 47143/06, ECHR 2015")
check("other_appnos: the numbers no entry shows", hudoc.other_appnos(cites, "47143/06;5029/71;5029/71"),
      ["5029/71"])

# Placeholders (live, 2026-11-30): Montecuollo v. Italy exists only in
# French; its English row 001-253989 is an empty stub (isplaceholder=True,
# no HTML, no PDF) and must not win on the English preference.
STUB = {"itemid": "001-253989", "docname": "CASE OF MONTECUOLLO v. ITALY", "doctype": "HEJUD",
        "doctypebranch": "COMMITTEE", "languageisocode": "ENG", "isplaceholder": "True",
        "appno": "22025/24", "kpdate": "2026-11-26T00:00:00"}
REAL = {"itemid": "001-253646", "docname": "AFFAIRE MONTECUOLLO c. ITALIE", "doctype": "HFJUD",
        "doctypebranch": "COMMITTEE", "languageisocode": "FRE", "isplaceholder": "False",
        "appno": "22025/24", "kpdate": "2026-11-26T00:00:00"}
PR = {"itemid": "003-1", "docname": "Judgments of 26.11.2026", "doctype": "PR",
      "languageisocode": "ENG", "isplaceholder": "False", "appno": "22025/24"}


def stub_query(clause, **kw):
    rows = [STUB] if clause.startswith("itemid=") else [STUB, PR, REAL]
    return {"resultcount": len(rows), "results": [{"columns": dict(c)} for c in rows]}


hudoc._query = stub_query
check("placeholder loses to the French text", hudoc.resolve("22025/24")["itemid"], "001-253646")
check("placeholder itemid falls back to the real version", hudoc.resolve("001-253989")["itemid"], "001-253646")
check("is_placeholder", [hudoc.is_placeholder(STUB), hudoc.is_placeholder(REAL), hudoc.is_placeholder({})],
      [True, False, False])

# Advisory opinions (live, P16-2018-001): the opinion, its legal summary
# (same doctype, ADVPRO16OPENG) and a press release share the request number.
AO = [{"itemid": "003-6380685-8364782", "docname": "Advisory opinion P16-2018-001 ", "doctype": "PR",
       "languageisocode": "ENG"},
      {"itemid": "003-6380799-8365006", "docname": "Legal summary - Advisory opinion concerning the recognition",
       "doctype": "ADVPRO16OPENG", "doctypebranch": "OPINIONS", "languageisocode": "ENG"},
      {"itemid": "003-6380464-8364383", "docname": "Advisory opinion concerning the recognition",
       "doctype": "ADVPRO16OPENG", "doctypebranch": "OPINIONS", "languageisocode": "ENG"}]
hudoc._query = lambda clause, **kw: {"resultcount": 3, "results": [{"columns": dict(c)} for c in AO]}
check("advisory opinion beats its summary and press release", hudoc.resolve("P16-2018-001")["itemid"],
      "003-6380464-8364383")

# Links to HUDOC's search page; same table as tests/hudoc/test_browser.js.
for opts, url in json.loads((HERE / "fixtures" / "links.json").read_text(encoding="utf-8")):
    check("link " + ",".join(opts), hudoc.search_link(opts), url)

# Section search as HUDOC's interface builds it (same strings in test_browser.js).
check("zone: law", hudoc.zone_clause("law", ' "margin of appreciation" '),
      '("THE LAW" ONEAR(n=1000) "margin of appreciation" OR "EN DROIT" ONEAR(n=1000) "margin of appreciation")')
check("zone: separate opinion", hudoc.zone_clause("opinion", "dissent"),
      '(("SEPARATE OPINION" OR "SEPARATE OPINIONS") ONEAR(n=5000) dissent OR "OPINION SÉPARÉE" ONEAR(n=5000) dissent)')

# Counting judgments (same rows and result in test_browser.js): the EN/FR
# pair counts once, the stub not at all, a later GC judgment separately.
TALLY = [{"appno": "1/20", "kpdate": "2021-05-25T00:00:00", "isplaceholder": "False"},
         {"appno": "1/20", "kpdate": "2021-05-25T00:00:00", "isplaceholder": "False"},
         {"appno": "1/20", "kpdate": "2023-01-10T00:00:00", "isplaceholder": "False"},
         {"appno": "2/20", "kpdate": "2022-01-01T00:00:00", "isplaceholder": "True"}]
check("tally_judgments", hudoc.tally_judgments(TALLY), {"rows": 4, "stubs": 1, "judgments": 2})

# Code-list labels, from a stubbed taxonomy (no network, no cache).
TAX = {"ECHR Keywords": {"451": {"label": "(Art. 8) Right to respect for private and family life", "parent": None},
                         "429": {"label": "(Art. 8-1) Respect for private life", "parent": "451"}},
       "OriginatingBody": {"8": {"label": "Court (Grand Chamber)", "parent": None}}}
hudoc.taxonomy = lambda name: TAX.get(name, {})
check("labels", hudoc.labels({"importance": "2", "kpthesaurus": "451;429;999", "originatingbody": "8"}),
      {"importance": "level 1 (high)",
       "keywords": ["(Art. 8) Right to respect for private and family life", "(Art. 8-1) Respect for private life", "999"],
       "originatingbody": "Court (Grand Chamber)"})

check("CASE OF V. v.: the initial is not the versus", [hudoc.title_side(x) for x in (
    "CASE OF V. v. THE UNITED KINGDOM", "AFFAIRE C. c. ITALIE", "CASE OF KURT v. TURKEY")], ["V.", "C.", "KURT"])
_rows = ('<table><tr><td><p>1.</p></td><td></td><td><p>EUR 5</p></td></tr><tr><td><p>7.</p></td><td><p>The Court notes.</p></td></tr></table>')
check("table rows on one line, empty cells kept", hudoc.html_to_text(_rows), "1. |  | EUR 5\n\n7. The Court notes.\n")
_asked = []


def _paged(clause, fields=None, start=0, length=500, sort=""):
    _asked.append(sort)
    return {"resultcount": 600, "results": [{"columns": {"itemid": f"001-{i}", "appno": f"{i}/01", "kpdate": "2001-01-01T00:00:00",
                                                           "isplaceholder": "False"}} for i in range(start, min(start + length, 600))]}


_real, hudoc._query = hudoc._query, _paged
check("counting asks for a fixed order", (hudoc.count_judgments("x")["judgments"], set(_asked)), (600, {"itemid Ascending"}))
hudoc._query = _real
check("application numbers in loose forms", [hudoc.parse_scl(x)[0]["appnos"] for x in (
    "X v. Italy (dec.), 964/07", "Y v. France, no50015/99", "Z v. Turkey, nos. 1/01, et 32759/03")], [["964/07"], ["50015/99"], ["1/01", "32759/03"]])

print("%d failure(s)" % len(failures) if failures else "all ok")
sys.exit(1 if failures else 0)
