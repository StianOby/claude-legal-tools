"""Offline tests for the stortinget-historisk skill's script."""

import json
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "plugins" / "stortinget-historisk" / "skills" / "stortinget-historisk"
sys.path.insert(0, str(SKILL / "scripts"))
import historisk as h  # noqa: E402

total = errors = 0


def check(name, got, want):
    global total, errors
    total += 1
    if got != want:
        errors += 1
        print(f"FAIL {name}\n  got:  {got!r}\n  want: {want!r}")


L = "/no/Saker-og-publikasjoner/Stortingsforhandlinger/"

# ---------------------------------------------------------------- search results

SEARCH = f"""<div class="x" id="list">Søkeresultater periode 1814 - 2005 og søk på &#x27;ord&#x27; (1 - 20 av 102)</div>
<div><h2 class="grey-bar__header">Storting 1911</h2></div>
<ul><li><a href="{L}Saksside/?pid=1911-1924&amp;mtid=93&amp;vt=a&amp;did=DIVL1">Om bev. til noe,</a></li>
<li><a href="{L}Saksside/?pid=1911-1924&amp;mtid=9&amp;vt=a&amp;did=DIVL2">Om annet,</a></li></ul>
<div><h2 class="grey-bar__header">Storting 1912</h2></div>
<ul><li><a href="{L}Saksside/?pid=1911-1924&amp;mtid=93&amp;vt=a&amp;did=DIVL3">Om bev. til noe,</a></li></ul>
<p>Stortinget Postboks 1700</p>"""

check("result_info", h.result_info(SEARCH), "Søkeresultater periode 1814 - 2005 og søk på 'ord' (1 - 20 av 102)")
ev = h.outline(h.results_html(SEARCH))
check("search: headings", [e[1] for e in ev if e[0] == "h2"], ["Storting 1911", "Storting 1912"])
check("search: first case", ev[1], ("item", "Om bev. til noe,",
      [("Om bev. til noe,", h.WEB + L + "Saksside/?pid=1911-1924&mtid=93&vt=a&did=DIVL1")]))

# ---------------------------------------------------------------- case page

CASE = f"""<div class="menu"><h1>Stortinget.no</h1><ul><li>Meny</li></ul></div>
<div class="page-wrapper-react"><div class="digi-saksside-react">
<h1>Om bev. til noe,</h1><h2>Tema: Noe. (Storting 1911)</h2>
<h3>Publikasjoner tilhørende saken: Indstillinger og Beslutninger</h3>
<ul><li>&nbsp;&nbsp;<a href='{L}Lesevisning/?p=1911&paid=6&wid=aI&psid=DIVL1037&pgid=aI_0140'>innst. S. nr. 73</a></li></ul>
<h3>Publikasjoner tilhørende saken: Stortingstidende</h3>
<ul><li>&nbsp;&nbsp;<a href='{L}Lesevisning/?p=1911&paid=7&wid=a&psid=DIVL634&pgid=a_0562'>beh. S.tid. 424—29.</a></li></ul>
<h3>Fra hovedregister:</h3><p>Om bev. til noe, innst. S. nr. 73, beh. S.tid. 424—29. [Bev. til Person A.]</p>
</div></div><p>Stortinget Postboks 1700</p>"""

ev = h.outline(h.content_html(CASE))
check("case: menu left out", any(e[0] == "item" and e[1] == "Meny" for e in ev), False)
check("case: title", ev[0], ("h1", "Om bev. til noe,"))
items = [e for e in ev if e[0] == "item"]
check("case: document label and link", items[1][2][0],
      ("beh. S.tid. 424—29.", h.WEB + L + "Lesevisning/?p=1911&paid=7&wid=a&psid=DIVL634&pgid=a_0562"))
check("case: register entry", items[-1][1].endswith("[Bev. til Person A.]"), True)

# ---------------------------------------------------------------- speaker register (nested lists)

SPK = f"""<div id="list">Søkeresultater (1 - 20 av 263)</div>
<h2>Person A (1821—1902). Repr. for Bergen.</h2><h3>Storting 1868/1869</h3>
<ul><li><h4>Stortinget 1868—69 (Bd. 1).</h4><ul>
<li><div>Utgifter ved noe:<span>&nbsp;<a href='{L}Lesevisning/?p=1868-69&paid=-stid&wid=1&psid=DIVL209&pgid=1_0043'>23</a></span></div></li>
<li><div>— budsjettet:<span>&nbsp;&nbsp;<a href='{L}Lesevisning/?p=1868-69&paid=-stid&wid=1&psid=DIVL209&pgid=1_0073'>53</a>
<a href='{L}Lesevisning/?p=1868-69&paid=-stid&wid=1&psid=DIVL209&pgid=1_0074'>54</a></span></div></li>
</ul></li></ul><p>Postboks 1700</p>"""

ev = h.outline(h.results_html(SPK))
check("speaker: heading order", [e[1] for e in ev if e[0] != "item"],
      ["Person A (1821—1902). Repr. for Bergen.", "Storting 1868/1869", "Stortinget 1868—69 (Bd. 1)."])
items = [e for e in ev if e[0] == "item"]
check("speaker: one item per entry", [(e[1], [x[0] for x in e[2]]) for e in items],
      [("Utgifter ved noe: 23", ["23"]), ("— budsjettet: 53 54", ["53", "54"])])

# ---------------------------------------------------------------- pages and positions

check("page_range", (h.page_range("425"), h.page_range("425-429"), h.page_range("425–429")),
      ((425, 425), (425, 429), (425, 429)))
check("_span", (h._span("1814-1870"), h._span("1900-10"), h._span("1892-1900")),
      ((1814, 1870), (1900, 1910), (1892, 1900)))

ids = [f"a_{n:04d}" for n in range(139, 139 + 600)]   # position 1 = a_0139
q = {"p": "1911", "paid": "7", "wid": "a", "psid": "DIVL634", "pgid": "a_0562"}
check("offset: anchored", h.offset_of(q, ids, 424, 0), (0, True))      # a_0562 is position 424
check("offset: anchored + shift", h.offset_of(q, ids, 420, 2), (6, True))
check("offset: no anchor", h.offset_of(dict(q, pgid=None), ids, None, -23), (-23, False))

# Page numbers count only where page numbers stand.
check("header_numbers: edges of a line",
      h.header_numbers("3710 1990. 30. mai — Spørretime\nSpørsmål 19"), [3710, 19])
check("header_numbers: 1911. and 54). do not count",
      h.header_numbers("Forhandlinger i Stortinget (nr. 54). 425\n1911. Efterm. 27 februar"), [425])
check("footer_numbers: only a line that is a number",
      h.footer_numbers("10. juli 1999 nr. 67 i kraft.\n— 12 —\n4 1 4"), [12])

# judge: a reading counts when the next page shows the next number.
check("judge: ok", h.judge(425, [425, 27], [426]), ("ok", 425))
check("judge: misread digit does not move (test report H1/H2)",
      h.judge(425, [426, 27], [9, 426, 27, 92]), ("look", None))
check("judge: off when the pair agrees", h.judge(3687, [3710], [3711]), ("off", 3710))
check("judge: single", h.judge(425, [425], []), ("single", 425))
check("judge: title page without number (H7)", h.judge(1, [], [2]), ("none", None))
check("judge: no tesseract", h.judge(425, None, None), ("look", None))

_orig = h.check_position
calls = []


def run(fake, at=None, first=400, last=402, qq=None):
    calls.clear()
    h.check_position = fake
    try:
        return h.resolve_positions(qq or dict(q, pgid=None), ids, first, last, at, 0, Path("."))
    finally:
        h.check_position = _orig


# The volume's pages are printed 23 higher than their position.
def offset23(q_, ids_, pos, want, out_dir, tag):
    calls.append(pos)
    return ("ok", want, []) if pos + 23 == want else ("off", pos + 23, [Path(f"{tag}.png")])


p1, p2, notes = run(offset23)
check("resolve: corrected", (p1, p2), (377, 379))
check("resolve: first, corrected, last", calls, [400, 377, 379])
check("resolve: says so", any("corrected by -23" in n for n in notes), True)


# A correction that does not then read right is not applied.
def never(q_, ids_, pos, want, out_dir, tag):
    calls.append(pos)
    return ("off", 426, [Path(f"{tag}.png")])


p1, p2, notes = run(never, first=425, last=429)
check("resolve: failed correction reverted", (p1, p2), (425, 429))
check("resolve: failed correction asks for a look", any(n.startswith("CHECK") for n in notes), True)

# An --at anchor is never moved (test report H1).
p1, p2, notes = run(never, at=425, first=425, last=425, qq=dict(q, pgid="a_0563"))
check("resolve: anchor kept", (p1, p2), (425, 425))
check("resolve: anchor disagreement flagged", any("NOT changed" in n for n in notes), True)


# The last page is checked too (test report H2).
def last_off(q_, ids_, pos, want, out_dir, tag):
    calls.append(pos)
    return ("ok", want, []) if pos == 425 else ("look", None, [Path(f"{tag}.png")])


p1, p2, notes = run(last_off, first=425, last=429)
check("resolve: last page checked", calls, [425, 429])
check("resolve: last page CHECK", any("last page" in n and n.startswith("CHECK") for n in notes), True)


# Pillow missing is said only when it is.
def nopil(q_, ids_, pos, want, out_dir, tag):
    return ("nopil", None, [])


check("resolve: nopil", run(nopil)[2], ["unchecked: Pillow is not available"])

# Re-test report 0.1.1, I-4: the OCR texts tesseract gave for these heads.
check("header_numbers: rule read as | (Innst. p. 123)",
      h.header_numbers("Indst. S. nr. 73 — 1911 123 |\nSom ekstraordinzr bevilgning\n6 825.00, der fordeler sig"),
      [123])
check("header_numbers: speck read as : (S.tid. p. 424)",
      h.header_numbers(": 424 1914. Efterm: 27 februar — : Bev. til fattigvæsenet\nkap. 9 noe"), [424])
check("header_numbers: body lines below the head do not count",
      h.header_numbers("Forhandlinger 1 Stortinget (nr.54). ~ 426\nfoo bar\n9 kap. 6"), [426])
check("header_numbers: Ot.prp. p. 2", h.header_numbers("2 Ot.prp. nr. 57 1999-2000\nOm lov"), [2])
check("footer_numbers: only the last two lines",
      h.footer_numbers("12\nbody text 1999\nmore body\n— 7 —"), [7])


# I-3: the last page is read even when the first needs a look.
def first_look(q_, ids_, pos, want, out_dir, tag):
    calls.append(pos)
    return ("ok", want, []) if pos == 429 else ("look", None, [Path(f"{tag}.png")])


p1, p2, notes = run(first_look, first=425, last=429)
check("resolve: last page read after a first-page look", calls, [425, 429])
check("resolve: last page reported, first still CHECK",
      (any(n.startswith("CHECK") for n in notes),
       any("reads printed page 429" in n and "still needs the look" in n for n in notes)), (True, True))


# I-5: no number at all on the page.
def title_page(q_, ids_, pos, want, out_dir, tag):
    return ("none", None, [Path(f"{tag}.png")])


notes = run(title_page, first=1, last=1)[2]
check("resolve: title page says so", any("No page number could be read" in n for n in notes), True)

u = h.pdf_url(q, "a", 425, 429, "x")
check("pdf_url", dict(re.findall(r"(\w+)=([^&]*)", u.split("?", 1)[1])),
      {"fromPage": "425", "toPage": "429", "indexPeriodId": "", "periodId": "1911", "partId": "7",
       "volumeId": "a", "divId": "DIVL634", "fileName": "x"})
check("image_url", h.image_url(q, "a_0563").split("?", 1)[1],
      "pageId=a_0563&indexPeriodId=&periodId=1911&partId=7")

# ---------------------------------------------------------------- versions

manifest = json.loads((SKILL.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
check("VERSION = plugin.json", h.VERSION, manifest["version"])
check("UA carries the version", h.UA, f"stortinget-historisk-skill/{manifest['version']} "
      "(+https://github.com/StianOby/claude-legal-tools)")
check("UA is not a browser or urllib UA", bool(re.match(r"(Mozilla|Python-urllib)/", h.UA)), False)

# --grep on titles without dots and with a long dash (regjeringen Cowork
# test, 2026-12-01): "St prp nr 40 (1998—99)".
T = "DET KONGELIGE UTENRIKSDEPARTEMENT St prp nr 40 (1998—99) Om samtykke"
for pat, want in [
    (r"St.prp. nr. 40\b", True),
    (r"St\.prp\. nr\. 40\b", True),
    (r"St.prp. nr. 4\b", False),
    (r"nr 40 \(1998-99\)", True),
    (r"St.*nr 40", True),
    (r"Ot.prp. nr. 40\b", False),
    (r"St.prp.nr.40\b", True),
]:
    check(f"title_matches({pat!r})", h.title_matches(pat, T), want)
check("title_matches: dotted title still", h.title_matches(r"Ot.prp. nr. 3\b", "Ot.prp. nr. 3 (1998-99)"), True)
try:
    h.title_matches(r"nr (", T)
    check("title_matches: bad regex stops", "no exit", "SystemExit")
except SystemExit:
    check("title_matches: bad regex stops", "SystemExit", "SystemExit")

# ---------------------------------------------------------------- Zotero

import argparse  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
import tempfile  # noqa: E402

LINK = h.BASE + "Lesevisning/?p=1961-62&paid=4&wid=a&psid=DIVL289&pgid=a_0115"


def zot(**kw):
    args = dict(link=LINK, cite="Ot.prp. nr. 23 (1961–62)", title="Om lov om x", date="1962-01-05",
                sponsor="Justis- og politidepartementet", positions=None, no_pdf=False,
                out=tempfile.mkdtemp())
    args.update(kw)
    return argparse.Namespace(**args)


def stopped(name, ns, needle):
    try:
        h.cmd_zotero(ns)
        check(name, "no exit", "exit")
    except SystemExit as e:
        check(name, needle in str(e.code), True)


stopped("unknown series refused", zot(cite="Lovvedtak 5 (2001-2002)"), "not a series")
stopped("session required", zot(cite="Ot.prp. nr. 23"), "no session")
stopped("date must be ISO", zot(date="5. januar 1962"), "YYYY-MM-DD")

saved = h.reading_view, h.fetch
h.reading_view = lambda link: ({"p": "1961-62", "paid": "4", "wid": "a", "psid": "DIVL289", "pgid": "a_0115"},
                               [f"a_{i:04d}" for i in range(115, 122)], "Justis- og politidepartementet. "
                               "Ot. prp. nr. 23. (1961—62) Om lov om x.", "a")
fetched = []
h.fetch = lambda u, binary=False: (fetched.append(u), b"%PDF-1.4 fake")[1]
try:
    stopped("positions outside the publication", zot(positions="5-9"), "outside")
    ns = zot()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        h.cmd_zotero(ns)
    out = Path(ns.out)
    js = json.loads((out / "Ot_prp_nr_23_1961-62.zotero.json").read_text(encoding="utf-8"))
    check("item as in the library", js["items"][0],
          {"itemType": "bill", "title": "Om lov om x",
           "creators": [{"creatorType": "sponsor", "name": "Justis- og politidepartementet"}],
           "code": "Ot.prp. nr.", "billNumber": "23", "legislativeBody": "Odelstinget",
           "session": "1961–1962", "date": "1962-01-05",
           "url": h.BASE + "Lesevisning/?p=1961-62&paid=4&wid=a&psid=DIVL289", "language": "no"})
    check("PDF beside the .rdf", (out / "Ot_prp_nr_23_1961-62.pdf").exists(), True)
    check("whole publication by default", "fromPage=1&toPage=7" in fetched[-1], True)
    check("whole publication: CHECK line", "CHECK: the whole publication" in buf.getvalue(), True)
    with contextlib.redirect_stdout(io.StringIO()):
        h.cmd_zotero(zot(positions="2-3"))
    check("--positions picks the pages", "fromPage=2&toPage=3" in fetched[-1], True)
    n, buf = len(fetched), io.StringIO()
    ns = zot(no_pdf=True)
    with contextlib.redirect_stdout(buf):
        h.cmd_zotero(ns)
    check("--no-pdf: nothing fetched but the view", len(fetched), n)
    check("--no-pdf: notice", "PDF NOT ATTACHED" in buf.getvalue(), True)
    check("--no-pdf: no PDF file", sorted(p.suffix for p in Path(ns.out).iterdir()), [".json", ".rdf"])
finally:
    h.reading_view, h.fetch = saved

# Sessions: two that start in the same year, and a year in two sessions.
MENUS = {"": ["1900-10", "1935-1945", "1945-1955"], "1900-10": ["1904-05", "1905-06"],
         "1935-1945": ["1939", "1945"], "1945-1955": ["1945-46", "1947"]}


def _menu(u, binary=False):
    pid = dict(h.urllib.parse.parse_qsl(h.urllib.parse.urlparse(u).query)).get("pid", "")
    label = "Velg sesjon" if pid else "Fra hovedregisterperiode"
    return '"labelText":"%s","items":%s' % (label, json.dumps([{"value": v} for v in MENUS[pid]]))


def _sess(s):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            return h.session_param(s)[1], "NOTE" in out.getvalue()
        except SystemExit as e:
            return str(e).split(";")[-1].strip(), None


saved = h.fetch
h.fetch = _menu
check("sessions", [_sess(x) for x in ("1945-46", "1945-1946", "1945", "1905", "1904-05", "1939", "1939-40")],
      [("1945-46", False), ("1945-46", False), ("1945", True), ("1905-06", True), ("1904-05", False),
       ("1939", False), ("it has 1939", None)])
PROPS = ('<div class="page-wrapper-react"><p>Du bruker en gammel nettleser.</p></div>{"digiProceedingItem":'
         '{"proceedingTitleText":"Ang. noe,","proceedingTopicAndPeriodInfo":"Tema: X",'
         '"proceedingIndexPageLink":{"href":"/x/Lesevisning/?pgid=a_1"}}}')
h.fetch = lambda u, binary=False: PROPS
_o = io.StringIO()
with contextlib.redirect_stdout(_o):
    h.cmd_case(argparse.Namespace(url="https://x/"))
check("case without documents", ["Ang. noe," in _o.getvalue(), "pgid=a_1" in _o.getvalue(),
                                 "nettleser" in _o.getvalue()], [True, True, False])
h.fetch = saved
try:
    h.offset_of({"psid": "D"}, ["a_1"], 3000, None)
    check("--at without pgid", "no error", "error")
except SystemExit as e:
    check("--at without pgid", "--at needs a link" in str(e), True)
check("--at with pgid", h.offset_of({"pgid": "a_2"}, ["a_1", "a_2"], 425, None), (2 - 425, True))

check("sessions over two years are asked for whole", [h.years_wide(*x) for x in ((1905, 1905), (1911, 1911), (1990, 1990), (1959, 1959), (None, 1850))],
      [(1904, 1906), (1911, 1911), (1989, 1991), (1959, 1960), (1814, 1850)])

print(f"{total - errors}/{total} passed")
sys.exit(1 if errors else 0)
