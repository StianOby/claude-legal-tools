#!/usr/bin/env python3
"""Offline tests for the two readers of the Secretary-General's depositary
notifications pages in scripts/untc.py:
- lookup: a treaty in neither the index nor the UNTS is looked for in the
  notifications of the last six months (deposited since the index was
  made) before NO MATCH;
- the index crawl adds the refs the chapter pages leave out, from the full
  list of refs, reading each title from its status document.
The pages are stubbed with markup copied from treaties.un.org (2026-12-09).
Run: python tests/untc/test_recent_treaties.py
"""

import io
import json
import os
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

os.environ["UNTC_CACHE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "untc" / "skills" / "untc" / "scripts"))
import untc  # noqa: E402

untc._fetch_repo_index = lambda: None   # offline: never ask GitHub for the index

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def row(date, action, ref, title):
    """One row of the notifications table, as treaties.un.org writes it."""
    return (f'<tr><td width="15%">{date}</td><td width="15%">546 </td><td width="15%">Uganda</td>'
            f'<td width="10%">{action}</td><td title="Uganda" width="15%"><a title="{title}" '
            f'href="ViewDetails.aspx?src=TREATY&amp;mtdsg_no={ref}&amp;chapter=21&amp;clang=_en">{ref}</a></td>'
            f'<td width="15%"> <div> <a class="lnklink" href="/doc/Publication/CN/2026/CN.546.2026-Eng.pdf">'
            f'English</a> </div></td><td class="invisible">{title}</td></tr>')


FORM = ('<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc" />'
        '<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="def" />'
        '<input name="ctl00$ctl00$hdnLanguage" type="hidden" value="_en" />')


class Resp:
    def __init__(self, body):
        self.body = body.encode("utf-8")

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


posted = []


def stub_opener(result_rows):
    class Opener:
        def open(self, req, timeout=60):
            if req.data is None:
                return Resp("<html>" + FORM + "</html>")
            posted.append(dict(__import__("urllib.parse").parse.parse_qsl(req.data.decode())))
            return Resp("<table>" + "".join(result_rows) + "</table>")
    untc.urllib.request.build_opener = lambda *a: Opener()


NEW = "Agreement on the Protection of Deep-Sea Corals"
ROWS = [row("08/12/2026", "Signature", "XXVII-30", NEW),
        row("01/12/2026", "Adoption", "XXVII-30", NEW),
        row("07/12/2026", "Accession", "XXI-10", "Agreement under the United Nations Convention on the Law of the Sea"),
        row("06/12/2026", "Communication", "PARTII-1", "League of Nations treaty")]

print("recent_notifications(): the page's own 6-month search, rows parsed")
orig_build = untc.urllib.request.build_opener
stub_opener(ROWS)
got = untc.recent_notifications()
P = untc._CN_FORM
check("asked for the last 6 months", posted[-1].get(P + "ddlDate"), "Last6M")
check("the page's own fields sent back", (posted[-1].get("__VIEWSTATE"), posted[-1].get("ctl00$ctl00$hdnLanguage")), ("abc", "_en"))
check("rows (League of Nations ref left out)", [(n["ref"], n["action"], n["date"]) for n in got],
      [("XXVII-30", "Signature", "08/12/2026"), ("XXVII-30", "Adoption", "01/12/2026"),
       ("XXI-10", "Accession", "07/12/2026")])
check("title from the link", got[0]["title"], NEW)

print("recent_treaties_not_in_index(): one entry per new treaty, its newest notification")
payload = {"fetched_utc": "2026-12-01T00:00:00Z", "treaties": [{"ref": "XXI-10", "title": "BBNJ"}]}
new = untc.recent_treaties_not_in_index(payload)
check("only the treaty the index lacks", [(n["ref"], n["action"]) for n in new], [("XXVII-30", "Signature")])

print("title_matches()")
check("phrase", untc.title_matches("deep-sea corals", NEW), True)
check("all words, any order", untc.title_matches("corals protection agreement", NEW), True)
check("one word missing", untc.title_matches("corals fisheries", NEW), False)

print("lookup: a treaty deposited since the index was made is found in the notifications")


def write_index(treaties):
    untc.INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    untc.INDEX_PATH.write_text(json.dumps({
        "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 10 * 86400)),
        "source": "x", "treaties": treaties}), encoding="utf-8")


write_index([{"ref": "IV-4", "title": "International Covenant on Civil and Political Rights",
              "place_date": "New York, 16 December 1966"}])
untc.unts_find = lambda q, limit=10: ("phrase", "0", [])
rebuilds = []
untc.build_index = lambda refresh=False, **kw: rebuilds.append(refresh) or untc._read_json(untc.INDEX_PATH)


def lookup(query):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        untc.cmd_lookup(SimpleNamespace(query=query, limit=5))
    return out.getvalue(), err.getvalue()


out, err = lookup("deep-sea corals")
check("found", "XXVII-30" in out and NEW in out, True)
check("says why it is not in the index", "depositary notifications of the last six months" in out, True)
check("points to the status document", "untc.py status XXVII-30" in out, True)
check("no live rebuild (index under 70 days)", rebuilds, [])

print("lookup: no match there either - NO MATCH says the notifications were searched")
out, err = lookup("zzqx nothing")
check("NO MATCH", "NO MATCH" in out, True)
check("names the notifications", "the depositary notifications of the last six months" in out, True)

print("lookup: the notifications page down - NO MATCH as before, and a notice")


def down():
    raise untc.urllib.error.URLError("timed out")


untc.recent_notifications = down
out, err = lookup("deep-sea corals")
check("NO MATCH", "NO MATCH" in out, True)
check("no claim to have searched them", "depositary notifications" in out, False)
check("notice", "could not be checked" in err, True)
untc.urllib.request.build_opener = orig_build

print("lookup: an index hit never asks for the notifications")
asked = []
untc.recent_notifications = lambda: asked.append(1) or []
out, err = lookup("International Covenant on Civil and Political Rights")
check("IV-4", "IV-4" in out, True)
check("not asked", asked, [])

print("all_mtdsg_refs(): the treaty list of the notifications search")
untc.http_get = lambda url, **kw: (
    '<select name="ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolderInnerPage$drpTreaty">'
    '<option value="">-- Select All Treaties --</option><option value="I-1">I-1</option>'
    '<option value="III-2-12a">III-2-12a</option><option value="PARTII-1">PARTII-1</option>'
    '<option value="XI-B-16-185">XI-B-16-185</option></select>')
check("refs in UNTC's spelling, League of Nations left out", untc.all_mtdsg_refs(),
      ["I-1", "III-2-12A", "XI-B-16-185"])
untc.http_get = lambda url, **kw: "<html>no list</html>"
try:
    untc.all_mtdsg_refs()
    check("no list -> error", "no error", "ValueError")
except ValueError:
    check("no list -> error", "ValueError", "ValueError")

print("_entries_from_status(): titles from the status documents")


def fake_status(ref):
    if ref.slug == "XIX-99":
        raise SystemExit("no MTDSG status document")
    return {"title": "185) United Nations Regulation No. 185. Uniform provisions concerning "
                     "Automated Driving Systems", "place": "Geneva", "date": "19 June 2026"}


untc.fetch_status = fake_status
with redirect_stderr(io.StringIO()):
    entries = untc._entries_from_status(["XI-B-16-185", "XIX-99"])
check("one entry, the other skipped", [e["ref"] for e in entries], ["XI-B-16-185"])
check("regulation number prefix dropped", entries[0]["title"],
      "United Nations Regulation No. 185. Uniform provisions concerning Automated Driving Systems")
check("place and date", entries[0]["place_date"], "Geneva, 19 June 2026")
check("chapter and sub-chapter", (entries[0]["chapter_int"], entries[0]["subchapter"]), (11, "B"))

print("build_index(): the refs the chapter pages leave out are added")
import importlib  # noqa: E402
untc = importlib.reload(untc)
untc._fetch_repo_index = lambda: None
untc.http_get = lambda url, **kw: "page"
untc.parse_chapter_index = lambda page, ch: [untc.IndexEntry(ref="IV-4", chapter_int=4, subchapter="",
                                                             title="ICCPR", place_date="x")] if ch == 4 else []
untc.all_mtdsg_refs = lambda: ["IV-4", "XI-B-16-185"]
untc.fetch_status = fake_status
shutil_rm = __import__("shutil").rmtree
shutil_rm(untc.CACHE_DIR, ignore_errors=True)
with redirect_stderr(io.StringIO()):
    payload = untc.build_index(refresh=True, polite_delay=0, chapter_range=[4])
check("index = chapter pages + the missing ref", sorted(e["ref"] for e in payload["treaties"]),
      ["IV-4", "XI-B-16-185"])


def no_list():
    raise untc.urllib.error.URLError("down")


untc.all_mtdsg_refs = no_list
err = io.StringIO()
with redirect_stderr(err):
    payload = untc.build_index(refresh=True, polite_delay=0, chapter_range=[4])
check("list down: the chapter pages only, and a notice",
      ([e["ref"] for e in payload["treaties"]], "could not be read" in err.getvalue()), (["IV-4"], True))

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
