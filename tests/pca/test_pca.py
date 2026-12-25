#!/usr/bin/env python3
"""Offline tests for scripts/pca.py (no network). The markup has the shape of
pca-cpa.org in December 2026; names are invented. Run: python tests/pca/test_pca.py
"""

import io
import json
import os
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path

os.environ["PCA_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins" / "pca" / "skills" / "pca"
sys.path.insert(0, str(SKILL / "scripts"))
import pca  # noqa: E402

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
            pca.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


LIST = """<h6 id="pending_inter_state">Interstate arbitrations</h6><div><ul class="pointer-list lines-list"><li><a href="284/">[2023-01] River Arbitration (Aland v. Beland)</a></li></ul></div>
<h6 id="pending_investor_state">Investor-state arbitrations</h6><ul><li><a href="379/">[2026-30 ] Person A (Aland) v. The Kingdom of Beland</a></li></ul>
<h6 id="past_cases">Past Cases</h6><div class="fold-out-content"><h5 id="concluded_inter_state">Interstate arbitrations</h5>
<ul><li><a href="7/">[2013-19] The Southern Sea Arbitration (Aland v. Beland&#8217;s Republic)</a></li></ul>
<h5 id="concluded_investor_state">Investor-state arbitrations</h5><ul><li><a href="61/">[2005-04/AA227] Oil Universal Limited (Isle of Man) v. Beland</a></li>
<li><a href="60/">[2005-03/AA226] Oil Enterprises Limited v. Beland</a></li><li><a href="99/">[2004-04] Celand c. D\u00e9land</a></li></ul></div>"""


def doc(title, url, meta):
    return (f'<div class="download"><div class="download-label">\n{title}</a>\n</div>\n<div class="download-links">\n'
            f'<a target="_blank" href="{url}">download</a> |\n{meta}\n</div></div>')


A = "https://pcacases.com/web/sendAttach/"
CASE = f"""<h1>The Southern Sea Arbitration (Aland v. Beland&#8217;s Republic)</h1><p>On 22 January 2013, Aland began <i>ad&nbsp;hoc</i> proceedings.</p><hr>
<h4>Case information</h4> <table class="alt-style case"><tr><td>Name(s) of Claimant(s)</td><td>Aland (State)<br> </td></tr>
<tr><td>Case number</td><td>2013-19</td></tr><tr><td>Case status</td><td>Concluded</td></tr><tr><td>Names of Parties</td><td>-</td></tr>
<tr><td>Representatives of the Claimant(s)</td><td><p><strong>Agent</strong><br/>Person B</p></td></tr>
<tr><td>Additional notes</td><td><p>None.</p></td
</tr></table><hr> <h4>Documents</h4><div class="fold-out"><h6 id="sub-0">Written submission</h6><div>
{doc("Memorial", "https://files.pca-cpa.org/pcadocs/Memorial%20I.pdf", "30 March 2014 | English | filesize missing")}</div>
<h6 id="sub-1">Award or other decision</h6><div>{doc("Award", A + "2086", "12 July 2016 | English | 9.79MB")}
{doc("Award", A + "2086", "12 July 2016 | English | 9.79MB")}
{doc("Award (unofficial translation)", A + "2397", "12 July 2016 | Chinese | 10MB")}
{doc("Dissenting Opinion of Judge C", A + "2088", "12 July 2016 | English | 1MB")}</div>
<h6 id="sub-2">Video</h6><div>{doc("Day 1", "https://files.pca-cpa.org/day1.mp4", "1 July 2015 | N/A | filesize missing")}</div></div>"""
TWO = CASE.replace("(unofficial translation)", "on Jurisdiction and Admissibility")
BARE = CASE.split("<h4>Documents</h4>")[0] + "<h4>Documents</h4>"

TEXT = "".join(f"{n}. Paragraph {n} on historic\nrights here.\n" for n in range(1, 6)) + "PCA 1 1\f"
HITS = [{"id": 7, "case_name": "Southern Sea", "case_number": no, "attachment_date": d + "T00:00:00+02:00", "attachment_language": "English",
         "attachment_title": t, "attachment_type_document": k, "attachment_download_link": A + u}
        for no, d, t, k, u in (("2013-19", "2015-10-29", "Award on Jurisdiction", "Award or other decision", "1"),
                               ("2013-19", "2016-07-12", "Award", "Award or other decision", "2086"),
                               ("2013-19", "2016-07-12", "Award", "Award or other decision", "2086"),
                               ("2013-1", "2014-01-01", "Memorial", "Written submission", "3"))]
sent = []


DOWN = False


def fake_request(url, timeout=60, tries=2):
    sent.append(url)
    if url.startswith(pca.SEARCH):
        return json.dumps(HITS if not DOWN and ("historic" in url or "nine-dash" in url) else []).encode()
    if "sendAttach" in url:
        return b"%PDF-1.4 " + url.encode()
    page = {"/en/cases/": LIST, "/en/cases/7/": CASE, "/en/cases/61/": TWO, "/en/cases/284/": BARE}
    return page[url].encode()


pca.request = fake_request
pca.pt.extract = lambda pdf: TEXT
pca.pt.textless_pages = lambda pdf, text: []

print("list and case numbers")
cases = pca.parse_list(LIST)
check("all cases", [(c["id"], c["no"], c["state"]) for c in cases][:3], [("284", "2023-01", "pending"), ("379", "2026-30", "pending"), ("7", "2013-19", "concluded")])
for q, want in (("2013-19", "7"), ("PCA Case No. 2013-19", "7"), ("2013\u201319", "7"), ("AA 227", "61"), ("PCA Case No. AA 226", "60"), ("2005-04/AA227", "61"),
                ("2004-4", "99"), ("Caso CPA N\u00b0 2013-19", "7"), ("southern sea", "7"), ("Deland", "99")):
    check(q, pca.resolve_case(q, cases)["id"], want)
check("several", run("case", "oil")[1].startswith("More than one case matches"), True)
check("unknown number says why", "does not mean that there is no such case" in run("case", "2099-01")[1], True)
check("--pending --type", "River" in (o := run("cases", "--pending", "--type", "inter-state")[0]) and "Person A" not in o, True)

print("case page")
c = pca.parse_case(CASE)
check("title", c["title"], "The Southern Sea Arbitration (Aland v. Beland\u2019s Republic)")
check("description", c["description"], "On 22 January 2013, Aland began *ad hoc* proceedings.")
check("fields, one with a broken tag", (c["fields"]["Case status"], c["fields"]["Additional notes"]), ("Concluded", "None."))
check("documents, no duplicate", [(d["n"], d["type"], d["title"]) for d in c["docs"]],
      [(1, "written", "Memorial"), (2, "decision", "Award"), (3, "decision", "Award (unofficial translation)"),
       (4, "decision", "Dissenting Opinion of Judge C"), (5, "video", "Day 1")])
check("size", [d["size"] for d in c["docs"][:2]], ["", "9.79MB"])
o = run("case", "2013-19")[0]
check("counsel only with --full", ("Person B" in o, "Person B" in run("case", "2013-19", "--full")[0]), (False, True))
check("other types counted", "Also: written (1), video (1)" in o, True)
check("no documents", "has published no documents" in run("get", "2023-01")[1], True)

print("documents")
o, m = run("get", "2013-19")
check("the award, not the opinion", ("other decision: Award (12 July 2016" in o, m), (True, ""))
check("paragraph range", "Numbered paragraphs: 1-5" in o, True)
check("two awards: choose", "2 documents match" in run("get", "AA227")[1], True)
check("--match", "Admissibility" in run("get", "AA227", "--match", "jurisdiction")[0], True)
check("opinion flagged", "not the award itself" in run("get", "2013-19", "--doc", "4")[0], True)
check("para", "[para. 2, PDF page 1]\n2. Paragraph 2" in run("para", "2013-19", "2")[0], True)
check("page", "[PDF page 1]\n1. Paragraph 1" in run("page", "2013-19", "1")[0], True)
check("video is a link", "mp4 file" in run("get", "2013-19", "--doc", "5")[1], True)
f = Path(os.environ["PCA_CACHE_DIR"]) / "mine.pdf"
f.write_bytes(b"%PDF-1.4")
check("--file", "3. Paragraph 3" in run("para", "--file", str(f), "3")[0], True)
try:
    pca.fetch("https://example.org/a.pdf")
    check("other hosts refused", False, True)
except SystemExit as e:
    check("other hosts refused", "another site" in str(e), True)

print("search")
sent.clear()
o = run("search", "historic", "rights", "--case", "2013-19", "--excerpts", "1")[0]
q = next(u for u in sent if u.startswith(pca.SEARCH))
check("sent as a phrase", "text=%22historic+rights%22&resultOrder=date&casenumber=2013-19" in q, True)
check("newest first, once, this case only", (o.index("2016-07-12") < o.index("2015-10-29"), "Showing 2 of 2" in o), (True, True))
check("excerpt", "para. 1, PDF page 1: ...1. Paragraph 1 on historic rights here." in o, True)
check("excerpts only for the first", "no excerpts from here on" in o, True)
run("search", "historic", "rights", "--any")
check("--any", "text=historic+rights&" in sent[-1], True)
run("search", '"historic rights" sea')
check("own quotation marks kept", "text=%22historic+rights%22+sea&" in sent[-1], True)
check("other types counted", "written 1" in run("search", "historic")[0], True)
check("--since", "Showing 1 of 1" in run("search", "historic", "--since", "2016")[0], True)
o = run("search", "Tribunal's view")[0]
check("apostrophe note", "Tribunal\u2019s view" in o and "exact words" in o, True)

check("a real zero, tested with the control", "nine-dash" in sent[-1] and "0 documents" in o, True)
DOWN = True
o, m = run("search", "historic", "rights")
check("search down: never 'no hits'", (m.startswith("SEARCH FAILED"), "0 documents" in o), (True, False))
sent.clear()
pca.SLOW = -1
m = run("search", "historic", "rights")[1]
check("slow and empty: failed, no control", (m.startswith("SEARCH FAILED"), len([u for u in sent if u.startswith(pca.SEARCH)])), (True, 1))
DOWN, pca.SLOW = False, 30


def timed_out(url, timeout=60, tries=2):
    raise SystemExit(f"Could not reach {url}: timed out")


pca.request, real = timed_out, pca.request
check("timeout", run("search", "historic")[1].startswith("SEARCH FAILED"), True)
pca.request = real
check("given up before the server's 120 s", pca.SEARCH_TIMEOUT < 100, True)

o = run("search", "historic", "--case", "2013-19", "--since", "2016")[0]
check("decisions without a hit are named", ("WITHOUT a hit" in o, "[4] Dissenting Opinion" in o, "[2] Award |" in o), (True, True, False))
check("not in a search of all cases", "WITHOUT a hit" in run("search", "historic")[0], False)

print("grep")
o = run("grep", "2013-19", "historic", "rights", "--limit", "2")[0]
check("over a line break", "5 occurrences" in o and "2 shown" in o and "para. 2, PDF page 1" in o, True)
check("--file", "5 occurrences" in run("grep", "--file", str(f), "historic", "rights")[0], True)
check("options between the case and the phrase", "5 occurrences" in run("grep", "2013-19", "--doc", "2", "historic", "rights")[0], True)
check("and the number", "2. Paragraph 2" in run("para", "2013-19", "--doc", "2", "2")[0], True)
check("several awards: a ready command", "For example: para 2005-04/AA227 2 --doc 2" in run("para", "AA227", "2")[1], True)
check("no phrase", "Give the case and the phrase" in run("grep", "2013-19")[1], True)

print("limits")
log = Path(os.environ["PCA_CACHE_DIR"]) / "downloads.log"
log.write_text("\n".join([str(int(time.time()))] * pca.MAX_DOCS))
m = run("get", "AA227", "--doc", "4", "--refresh")[1]
check("stops at the limit", m.startswith("STOPPED"), True)
check("cached documents still work", "2. Paragraph 2" in run("para", "2013-19", "2")[0], True)
check("no way past it", "--bulk" in (SKILL / "scripts" / "pca.py").read_text(encoding="utf-8"), False)
log.write_text("\n".join([str(int(time.time()) - 3700)] * pca.MAX_DOCS))
check("an hour later", run("get", "AA227", "--doc", "4", "--refresh")[1], "")

print("version")
version = json.loads((ROOT / "plugins" / "pca" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("User-Agent", pca.USER_AGENT.startswith(f"pca-skill/{version} (+https://"), True)


# audit of 25 December 2026
check("an award with opinions in the file is the award",
      [pca.not_the_award(t) for t in ("Final Award Incl. Dissenting Opinions", "Dissenting Opinion of Judge X", "Final Award", "Separate Opinion to the Award")],
      [False, True, False, True])
check("the document's own date", [pca.front_date("AWARD\n17 December 2003\f", "28 April 2004"), pca.front_date("AWARD\nApril 28, 2004\f", "28 April 2004"),
                                  pca.front_date("AWARD\f", "28 April 2004")], ["17 December 2003", "", ""])

print("FAILED" if failures else "all ok")
sys.exit(1 if failures else 0)
