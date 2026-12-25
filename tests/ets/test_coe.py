#!/usr/bin/env python3
"""Offline tests for scripts/coe.py (no network): aliases, and when a
cached treaty document or the cached index is fetched again.
Run: python tests/ets/test_coe.py
"""

import io
import os
import sys
import tempfile
import time
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace

os.environ["ETS_CACHE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "ets" / "skills" / "ets" / "scripts"))
import coe  # noqa: E402

# No index ships with the skill; tests start from a saved copy of the live one.
FIXTURE_INDEX = Path(__file__).resolve().parent / "fixtures" / "index.json"
coe.CACHE_DIR.mkdir(parents=True, exist_ok=True)
coe.INDEX_PATH.write_bytes(FIXTURE_INDEX.read_bytes())

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def quiet(fn, *a):
    err = io.StringIO()
    with redirect_stderr(err):
        out = fn(*a)
    return out, err.getvalue()


print("aliases")
for q, want in [("FCNM", "157"), ("Framework Convention for the Protection of National Minorities", "157"),
                ("Tromsø Convention", "205"), ("tromso", "205"), ("ECHR", "005"),
                ("Istanbul Convention", "210"), ("anti-trafficking convention", "197")]:
    check(q, quiet(coe.lookup_ref, q)[0][:2], (want, 100))
(ref, _, _), note = quiet(coe.lookup_ref, "Warsaw Convention")
check("Warsaw Convention is 198", ref, "198")
check("… with a note naming 196 and 197", ("196" in note and "197" in note), True)
check("no note for a plain number", quiet(coe.lookup_ref, "198")[1], "")

print("names")


def resolve(q):
    """The number, or the numbers listed when the name fits several treaties."""
    try:
        return quiet(coe.lookup_ref, q)[0][0]
    except SystemExit as e:
        return [ln.split()[0] for ln in str(e).splitlines()[1:]]


for q, want in [("Macolin Convention", "215"), ("Valletta Convention", "143"), ("Granada Convention", "121"),
                ("Nicosia Convention", "221"), ("AI convention", "225"), ("European Landscape Convention", "176"),
                ("European Convention on State Immunity", "074"), ("extradition", "024"), ("torture", "126"),
                ("Convention 108 plus", "223"), ("ECHR Protocol 1", "009"), ("Protocol No. 16 to the ECHR", "214"),
                ("ETS 12A", "012A"), ("ETS005", "005"), ("ETS No. 061B", "061B"), ("EMK", "005"),
                ("European Social Charter (revised)", "163"), ("Protocol No. 1", ["009", "151"]),
                ("archaeological heritage", ["066", "143"]),
                ("extradition protocol", ["086", "098", "209", "212"])]:
    check(q, resolve(q), want)
check("protocols left out are named", "212" in quiet(coe.lookup_ref, "extradition")[1], True)
index = coe._load_json(coe.INDEX_PATH)
wrong = [(t["Numero_traite"], q) for t in index
         for q in (t["Numero_traite"], t["Libelle_titre_ENG"], coe._TITLE_TAIL.sub("", coe._norm(t["Libelle_titre_ENG"])),
                   t["Nom_commun_ENG"])
         if q and resolve(q) != t["Numero_traite"] and t["Numero_traite"] not in ("081", "113")]
check("every title, common name and number finds its own treaty", wrong, [])
check("081 and 113 share a title: both listed",
      resolve(next(t for t in index if t["Numero_traite"] == "081")["Libelle_titre_ENG"]), ["081", "113"])

print("the status table")


def row(name, sig=None, cons=None, eif=None, end=None, how=None, note="Null", sig_how=None):
    return {"LibPaysOrga": name, "DateSignature": sig, "DateConsentement": cons, "DateEntreeVigueur": eif,
            "DateDenonciation": None, "DateEffetDenonciation": end, "AbrevConsent": how, "AbrevSig": sig_how,
            "LibelleRenvoiActe": note}


SIGS = [[row("Greece", "1950-11-28T00:00:00", "1974-11-28T00:00:00", "1974-11-28T00:00:00",
             note="Ratification 28/03/1953 - Denunciation with effect on 13/06/1970."),
         row("Russia", "1996-02-28", "1998-05-05", "1998-05-05", end="2022-09-16")],
        [row("Kazakhstan", None, "2026-10-14", "2027-02-01", how="a"), row("Slovenia", None, "1992-07-02", "1992-07-02",
             how="su"), row("Denmark", "1979-10-11", "1979-10-11", "1979-11-12", how="s", sig_how="s"),
         row("Mexico", "2002-05-15", sig_how="r"), row("Kenya", how="a", note="null")], []]
table = coe._format_signatures(SIGS, "2026-12-25")
lines = {ln.split()[0]: " ".join(ln.split()[1:]) for ln in table.splitlines() if ln.startswith("  ") and ln[2] != " "}
check("rows", [lines[k] for k in ("Greece", "Russia", "Kazakhstan", "Slovenia", "Denmark", "Mexico", "Kenya")],
      ["sig=1950-11-28 rat=1974-11-28 eif=1974-11-28",
       "sig=1996-02-28 rat=1998-05-05 eif=1998-05-05 end=2022-09-16 [no longer a party]",
       "acc=2026-10-14 eif=2027-02-01 [not in force for it yet]", "succ=1992-07-02 eif=1992-07-02",
       "sig=1979-10-11 def.sig=1979-10-11 eif=1979-11-12", "sig(r)=2002-05-15", "(no action)"])
check("footnotes, and none for Null", [ln.strip() for ln in table.splitlines() if "note (" in ln],
      ["note (Greece): Ratification 28/03/1953 - Denunciation with effect on 13/06/1970."])
check("counts", coe._signature_counts(SIGS, "2026-12-25"),
      {"parties": 3, "consented": 1, "signed_only": 1, "former": 1, "no_action": 1})

print("declarations: one entry per declaration")
DECL = {"numero_Declaration": "1", "nature_Dec": "Reservation", "code_Pays": {"Value": "Poland"},
        "date_Effet": "2015-08-01", "date_Effet_Retrait": "2021-01-31", "texte_Decl": "<p>Text</p>"}
later = {**DECL, "texte_Decl": "<p><b>Reservation made at the time of signature - and modified by a letter dated 17 January 1977</b></p><p>Text.</p>"}
check("a reworded reservation is marked", "[reworded later" in coe._format_declarations([later]), True)
check("others are not", "[reworded later" in coe._format_declarations([DECL]), False)
out = coe._format_declarations([{**DECL, "numero_Article": a} for a in ("59", "44", "0")])
check("merged, articles in order", out.splitlines()[1:3],
      ["  [Reservation] art. 44, 59  effect=2015-08-01  until=2021-01-31", "      Text"])

print("cached documents follow the index")


class FakeResponse(io.BytesIO):
    headers = {"Content-Type": "application/pdf"}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


downloads = []


def fake_urlopen(req, **kw):
    downloads.append(req.full_url)
    return FakeResponse(b"%PDF-1.4 " + req.full_url.encode())


coe.urllib.request.urlopen = fake_urlopen
stem = coe.treaty_dir("210") / "text.en"
txt = stem.with_name("text.en.txt")

p, kind = quiet(coe.download_document, "https://rm.coe.int/old", stem)[0]
check("first download", (kind, p.read_bytes().endswith(b"old"), len(downloads)), ("pdf", True, 1))
txt.write_text("extracted from old", encoding="utf-8")
quiet(coe.download_document, "https://rm.coe.int/old", stem)
check("same URL: cached, no request", len(downloads), 1)
(p, _), note = quiet(coe.download_document, "https://rm.coe.int/new", stem)
check("new URL in the index: fetched again", (len(downloads), p.read_bytes().endswith(b"new")), (2, True))
check("… the old extracted text is dropped", txt.exists(), False)
check("… and it says so", "new document" in note, True)
stem.with_name("text.en.url").unlink()
(p, _), note = quiet(coe.download_document, "https://rm.coe.int/new", stem)
check("cache from before this change (no .url): fetched once", (len(downloads), "not recorded" in note), (3, True))
quiet(coe.download_document, "https://rm.coe.int/new", stem)
check("… and then reused", len(downloads), 3)

print("the index is fetched live when there is none, and refreshed when old")
refreshes = []


def fake_refresh(lang="en"):
    refreshes.append(1)
    coe.INDEX_PATH.write_bytes(FIXTURE_INDEX.read_bytes())
    return coe._load_json(coe.INDEX_PATH)


coe.refresh_index = fake_refresh
coe.INDEX_PATH.unlink()
coe._INDEX_REFRESHED = False
quiet(coe.resolve_treaty, "005")
check("no cached index: fetched live on first use", len(refreshes), 1)
coe._INDEX_REFRESHED = False
quiet(coe.resolve_treaty, "005")
check("fresh index: no refresh", len(refreshes), 1)
old = time.time() - (coe.INDEX_MAX_AGE_DAYS + 1) * 86400
os.utime(coe.INDEX_PATH, (old, old))
quiet(coe.resolve_treaty, "005")
check("index older than the limit: refreshed", len(refreshes), 2)

print("a name that matches nothing refreshes once, then says what it searched")
coe._INDEX_REFRESHED = False
try:
    quiet(coe.lookup_ref, "zzqx wyvp")
    got = None
except SystemExit as e:
    got = str(e)
check("one refresh on the miss", len(refreshes), 3)
check("message names the index searched", bool(got and "searched the cached index from" in got), True)


def failing_refresh(lang="en"):
    raise coe.urllib.error.URLError("offline")


coe.refresh_index = failing_refresh
coe._INDEX_REFRESHED = False
old = time.time() - (coe.INDEX_MAX_AGE_DAYS + 1) * 86400
os.utime(coe.INDEX_PATH, (old, old))
(ref, t), note = quiet(coe.resolve_treaty, "005")
check("failed refresh keeps the cached index, with a coverage warning",
      (ref, "COVERAGE WARNING" in note and "using the cached index from" in note), ("005", True))

# The data service redirecting to the coe.int portal (2026-10-07) or answering
# HTML is an outage, reported with the URL that was called, not followed.
import urllib.request  # noqa: E402

api_url = coe.API_BASE + "api/signatures?NumSte=210"
req = urllib.request.Request(api_url)
try:
    coe._NoRedirect().redirect_request(req, None, 301, "Moved", {}, "http://www.coe.int/?NumSte=210")
    got = None
except coe.ServiceUnavailable as e:
    got = (e.url, e.detail)
check("redirect is ServiceUnavailable with the original URL", got,
      (api_url, "HTTP 301 redirect to http://www.coe.int/?NumSte=210"))


class FakeResponse(io.BytesIO):
    headers = {"Content-Type": "text/html"}


try:
    coe._api_json(FakeResponse(b"<!doctype html><title>Portal</title>"), api_url)
    got = None
except coe.ServiceUnavailable as e:
    got = e.detail
check("HTML body is ServiceUnavailable", got, "answered text/html, not JSON")
check("JSON body is parsed", coe._api_json(FakeResponse(b'{"a": 1}'), api_url), {"a": 1})

print("HTML documents: text as the browser shows it")
HTML = ("<html><body><h1>Title</h1>\n<p>Article\n1 of the <i>Convention</i>, see <b>Rule</b>&nbsp;39.</p>"
        '<ol type="a"><li>first</li><li>second</li></ol><ul><li>x</li></ul>'
        "<table><tr><td>A</td><td><em>B</em></td></tr></table><p>wo<span>rd</span></p></body></html>")
check("converted", coe._html_to_text(HTML),
      "Title\n\nArticle 1 of the *Convention*, see **Rule** 39.\n\na. first\nb. second\n\n- x\n\nA | *B*\n\nword\n")
with tempfile.TemporaryDirectory() as d:
    doc = Path(d) / "text.en.html"
    doc.write_text(HTML, encoding="utf-8")
    (Path(d) / "text.en.txt").write_text("Article 1 of the Convention , see Rule 39.\n", encoding="utf-8")
    txt = coe.extract_text(doc, "html")
    check("text from an older converter is made again", "*Convention*" in txt.read_text(encoding="utf-8"), True)
    check("format recorded", (Path(d) / "text.en.format").read_text(encoding="utf-8"), coe.HTML_TEXT_FORMAT)

print("audit of 25 December 2026")
import contextlib  # noqa: E402
import io  # noqa: E402
import tempfile  # noqa: E402

check("closed", [bool(coe.closed({"Date_closed_to_legal_act": "1998-11-01T00:00:00", "Numero_traite_parent": "005"})), coe.closed({})], [True, {}])
check("aliases", [coe.ALIASES[k] for k in ("cedh", "ecrml")], ["005", "148"])
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "s.txt"
    f.write_text("=== Member states ===\n  Norway                [R] sig=1950\n      note (Norway): A note.\n  Türkiye                   sig=1951\n", encoding="utf-8")
    g = Path(d) / "d.txt"
    g.write_text("=== Norway ===\n  [Reservation] art. 9\n      Text of it.\n\n=== Sweden ===\n  [Declaration] art. 1\n", encoding="utf-8")
    out = []
    for path, name in ((f, "norway"), (f, "Turkey"), (g, "Norway"), (g, "Narnia")):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            coe.print_state(path, name)
        out.append(b.getvalue())
_api, coe.api_get = coe.api_get, lambda *a, **k: [[{"LibPaysOrga": "Türkiye", "DateSignature": "2010-01-01T00:00:00"}], [{"LibPaysOrga": "Canada"}], []]
check("a state the treaty's list has", [coe.known_state("209", n, "en") for n in ("Turkey", "canada", "Narnia")], [("Türkiye", "has signed it, but not ratified"), ("Canada", "has neither signed nor ratified it"), None])
coe.api_get = _api
with tempfile.TemporaryDirectory() as d:
    g = Path(d) / "d.txt"
    g.write_text("=== Sweden ===\n  [Declaration] art. 1\n", encoding="utf-8")
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        coe.print_state(g, "Norway", known=lambda n: ("Norway", "is a party to it"))
        coe.print_state(g, "Narnia", known=lambda n: None)
    check("no declarations is not a wrong name", ["Norway has no declarations" in b.getvalue(), b.getvalue().count("Nothing for")], [True, 1])
check("one state's part", ["A note." in out[0] and "1951" not in out[0], "1951" in out[1] and "1950" not in out[1],
                           "Text of it." in out[2] and "Declaration" not in out[2], out[3].strip().startswith("Nothing for")], [True] * 4)


def _no(args):
    raise SystemExit("HTTP 403")


saved = {n: getattr(coe, n) for n in ("cmd_text", "cmd_report", "cmd_signatures", "cmd_declarations", "lookup_ref")}
ran = []
coe.lookup_ref = lambda ref: ("201", 1, "test")
coe.cmd_text = coe.cmd_report = _no
coe.cmd_signatures = coe.cmd_declarations = lambda a: ran.append(a.ref)
b = io.StringIO()
with contextlib.redirect_stdout(b), contextlib.redirect_stderr(io.StringIO()):
    rc = coe.cmd_fetch(SimpleNamespace(ref="201", lang="en"))
check("one refused document does not cost the rest", [rc, ran, "NOT FETCHED: text, report" in b.getvalue()], [1, ["201", "201"], True])
for n, v in saved.items():
    setattr(coe, n, v)

print("the User-Agent carries the plugin's version and the repo link")
_plugin = Path(__file__).resolve().parents[2] / "plugins" / "ets" / ".claude-plugin" / "plugin.json"
_version = __import__("json").loads(_plugin.read_text(encoding="utf-8"))["version"]
check("User-Agent", coe.USER_AGENT.startswith(
    f"ets-skill/{_version} (+https://github.com/StianOby/claude-legal-tools)"), True)

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
