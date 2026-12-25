"""nb_file.py and the PDF of a Zotero item (offline; nb.no is faked): the file
is fetched only where nb.no offers a download."""
import io
import json
import sys
import tempfile
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPTS = Path(__file__).resolve().parents[2] / "plugins" / "nbno" / "skills" / "nbno" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import nb_file as nf  # noqa: E402
import nb_pages as np  # noqa: E402
import zotero_book as zb  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))


ID = "digibok_2008091603027"
PAGES = 12
DPI = {3: 100, 4: 200, 5: 400}   # what each level gives; more is the same
asked = []
answer = {"code": 200, "cut": False, "pages": None}


def fake_pdf(level, pages):
    dpi = DPI.get(level, 400)
    page = f"<</Type/Page/MediaBox[0 0 360 576]>> <</Width {dpi * 5}/Height 1>>\n"
    return ("%PDF-2.0\n<</Type/Pages>>\n" + page * pages + "%%EOF\n").encode()


def fake_urlopen(req, timeout=None):
    q = parse_qs(urlparse(req.full_url).query)
    asked.append({k: v[0] for k, v in q.items()})
    if answer["code"] != 200:
        raise urllib.error.HTTPError(req.full_url, answer["code"], "no", {}, None)
    pg = q.get("pg", [f"1-{PAGES}"])[0].split("-")
    n = int(pg[-1]) - int(pg[0]) + 1
    if answer["pages"] and "pg" not in q:
        n = answer["pages"]
    data = fake_pdf(int(q["resolutionlevel"][0]), n)
    if answer["cut"] and "-" in q.get("pg", ["1-9"])[0]:
        data = data[:-8]
    return io.BytesIO(data)


def blob(allowed="EVERYWHERE", actions=("download", "text"), licence="publicdomain"):
    return {"metadata": {"title": "Jyske lov", "originInfo": {"issued": "1850"}},
            "accessInfo": {"accessAllowedFrom": allowed, "viewability": "ALL",
                           "license": licence, "actions": list(actions)}}


# canvas 3 is printed p. 1
manifest = {"sequences": [{"canvases": [
    {"@id": f"x/URN:NBN:no-nb_{ID}_{i:04d}", "label": str(i - 2) if i > 2 else ""}
    for i in range(1, PAGES + 1)]}]}
nf.urllib.request.urlopen = fake_urlopen
np._fetch_manifest = lambda cid, hdr, timeout=30.0: manifest


def run(main, item, *argv, out=None):
    asked.clear()
    nf.fetch_nb_metadata = zb.fetch_nb_metadata = lambda cid: item
    out = out or tempfile.mkdtemp()
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        code = main(["--id", ID, "--out", out, *argv])
    return code, buf.getvalue(), sorted(p.name for p in Path(out).iterdir()), out


def _exit(main, argv):
    try:
        return main(argv)
    except SystemExit as e:
        return "only counts the scans" if "only counts the scans" in str(e) else str(e)


print("nb_file: the whole item")
code, log, files, out = run(nf.main, blob())
check("exit 0, one PDF", (code, len(files), files[0].endswith(".pdf")), (0, 1, True))
check("levels tried on one page until 150 dpi",
      [(a["resolutionlevel"], a.get("pg")) for a in asked], [("3", "6"), ("4", "6"), ("4", None)])
check("with nb.no's text layer", all(a["text"] == "true" for a in asked), True)
check("page count checked", "WARNING" in log, False)
run(nf.main, blob(), out=out)
check("a file of the same name is not taken for this item", len([a for a in asked if "pg" not in a]), 1)
check("a newspaper issue is named by its date",
      zb.compute_basename(zb.NormalizedBook(title="Nordmanden", year="1900", date="1900-11-14")),
      "Nordmanden_(1900-11-14)")

check("two issues of one day, two volumes of one year, Storting volumes",
      [zb.issue_id_of(x) for x in ("URN:NBN:no-nb_digavis_aftenposten_null_null_19051218_46_720_2", "URN:NBN:no-nb_digitidsskrift_2019100481290_001",
                                   "URN:NBN:no-nb_digistorting_1945_part1_vol-O", "URN:NBN:no-nb_digibok_2008051600041", None)],
      ["46-720-2", "481290-001", "1945-part1-vol-O", "", ""])
check("... are in the name", [zb.compute_basename(zb.NormalizedBook(title="Aftenposten", date="1905-12-18", issue_id="46-720-2")),
                              zb.compute_basename(zb.NormalizedBook(title="Ret", year="1909", volume="2"))], ["Aftenposten_(1905-12-18)_46-720-2", "Ret_(1909)_b2"])
check("Storting ids", zb.normalise_id("digistorting_1945_part1_vol-O"), "digistorting_1945_part1_vol-O")

print("nb_file: a range")
code, _, files, _ = run(nf.main, blob(), "--pages", "2-5")
check("printed pages become positions", (code, asked[-1]["pg"]), (0, "4-7"))
check("the range is in the name", files[0].endswith("_p2-5.pdf"), True)
code, _, _, _ = run(nf.main, blob(), "--start", "10")
check("--start alone runs to the end", asked[-1]["pg"], "10-12")

saved = [c["label"] for c in manifest["sequences"][0]["canvases"]]
for i, c in enumerate(manifest["sequences"][0]["canvases"], start=1):
    c["label"] = str(i)
code, log, files, _ = run(lambda argv: _exit(nf.main, argv), blob(), "--pages", "4-6")
check("labels that only count the scans: refused, no file", (code, files), ("only counts the scans", []))
for c, label in zip(manifest["sequences"][0]["canvases"], saved):
    c["label"] = label
manifest["sequences"][0]["canvases"][0]["label"] = "4"
try:
    run(nf.main, blob(), "--pages", "4-6")
    check("two pages numbered 4: stops", "went on", "stopped")
except SystemExit as e:
    check("two pages numbered 4: stops and lists them", ("position 1 and 6" in str(e), asked), (True, []))
code, _, _, _ = run(nf.main, blob(), "--pages", "4-6", "--page-offset", "2")
check("... an offset settles it", (code, asked[-1]["pg"]), (0, "6-8"))
manifest["sequences"][0]["canvases"][0]["label"] = ""

print("nb_file: quality")
run(nf.main, blob(), "--quality", "high")
check("high: the scan's own size, no sampling", [a["resolutionlevel"] for a in asked], ["9"])
check("a map is always high", nf.choose_level("digikart_x", 1), 9)

print("nb_file: what nb.no does not offer is never asked for")
for what, item in [("Bokhylla", blob("NORWAY", ())), ("legal deposit", blob("NB", ())),
                   ("open, but copyrighted", blob("EVERYWHERE", (), "copyrighted")),
                   ("a library item in the cloud", blob("LIBRARY"))]:
    code, log, files, _ = run(nf.main, item)
    check(what, (code, "NO DOWNLOAD" in log, files, asked), (4, True, [], []))
code, _, files, _ = run(nf.main, blob("LIBRARY"), "--library-network")
check("a library item on a library's network", (code, len(files)), (0, 1))
code, log, files, _ = run(nf.main, blob("NB", ()), "--library-network")
check("--library-network opens nothing else", (code, files, asked), (4, [], []))
answer["code"] = 401
code, log, files, _ = run(nf.main, blob())
check("nb.no says 401 after all", (code, "NO DOWNLOAD" in log, files), (4, True, []))
answer["code"] = 200

print("nb_file: a bad download")
answer["cut"] = True
code, log, files, _ = run(nf.main, blob())
check("cut off: an error, no file left", (code, files), (1, []))
answer["cut"] = False
answer["pages"] = 9
_, log, _, _ = run(nf.main, blob())
check("too few pages: a warning", "has 9 pages, the item 12" in log, True)
answer["pages"] = None

print("zotero_book: the PDF is attached where nb.no offers it")


def zotero(item, *argv):
    code, log, files, out = run(zb.main, item, *argv)
    rdf = next(Path(out).glob("*.rdf")).read_text(encoding="utf-8")
    data = json.loads(next(Path(out).glob("*.zotero.json")).read_text(encoding="utf-8"))
    return code, log, [f for f in files if f.endswith(".pdf")], rdf, data


code, log, pdfs, rdf, data = zotero(blob())
check("PDF beside the .rdf, and in it", (code, len(pdfs), pdfs[0] in rdf), (0, 1, True))
check("no notice", "PDF NOT ATTACHED" in log, False)
check("Zoteus gets the public address",
      (data["pdf"]["filename"], data["pdf"]["url"]), (pdfs[0], nf.generate_url(ID, 4)))
for what, item, argv in [("Bokhylla", blob("NORWAY", ()), ()), ("--no-pdf", blob(), ("--no-pdf",)),
                         ("legal deposit", blob("NB", ()), ()),
                         ("a library item in the cloud", blob("LIBRARY"), ())]:
    code, log, pdfs, rdf, data = zotero(item, *argv)
    check(f"{what}: link only, and says so",
          (code, pdfs, "pdf" in data, "PDF NOT ATTACHED" in log, "eBok (nb.no)" in rdf, asked),
          (0, [], False, True, True, []))
_, _, pdfs, _, data = zotero(blob("LIBRARY"), "--library-network")
check("library item: the file, but no public address", (len(pdfs), "url" in data["pdf"]), (1, False))
real = nf.fetch
nf.fetch = lambda url, path: (_ for _ in ()).throw(OSError("cut off"))
code, log, pdfs, _, _ = zotero(blob())
check("failed download: the item is still made, with the reason",
      (code, pdfs, "cut off" in log), (0, [], True))
nf.fetch = real

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
