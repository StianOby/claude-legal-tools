#!/usr/bin/env python3
"""Offline tests for scripts/nb_pages.py (no network): transient errors are
retried, one failing page does not abort the rest and keeps its place in the
result, a re-run resumes, and the text file names every page. Also
normalize_metadata()'s edition and editor role codes.
Needs Pillow. Run: python tests/nbno/test_pages.py
"""

import io
import json
import sys
import tempfile
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "nbno" / "skills" / "nbno" / "scripts"))
try:
    from PIL import Image
except ImportError:
    print("SKIP: Pillow not installed")
    sys.exit(0)
import nb_pages as np  # noqa: E402
import zotero_book as zb  # noqa: E402

# The fetch_pages tests below replace these; the tile tests use the real ones.
REAL_TILED, REAL_SINGLE = np._fetch_page_tiled, np._fetch_page_singleshot
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


np.time.sleep = lambda s: None  # no real backoff in tests

print("_read_url retries transient errors")
calls = []


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def flaky(errors):
    def urlopen(req, timeout=None):
        calls.append(req.full_url)
        if errors:
            raise errors.pop(0)
        return Resp(b"ok")
    return urlopen


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


np.urllib.request.urlopen = flaky([http(503), TimeoutError("slow")])
check("503 then timeout then success", (np._read_url("https://x/u", {}, 1), len(calls)), (b"ok", 3))
calls.clear()
np.urllib.request.urlopen = flaky([http(403)])
try:
    np._read_url("https://x/u", {}, 1)
    check("403 is not retried", "no error", "HTTPError")
except urllib.error.HTTPError:
    check("403 is not retried", len(calls), 1)
calls.clear()
np.urllib.request.urlopen = flaky([http(429)] * 10)
try:
    np._read_url("https://x/u", {}, 1)
except urllib.error.HTTPError:
    check("gives up after the last retry", len(calls), len(np._RETRY_DELAYS) + 1)


print("fetch_pages")


def jpeg(color):
    buf = io.BytesIO()
    Image.new("RGB", (100, 140), color).save(buf, "JPEG")
    return buf.getvalue()


def manifest(names, **extra):
    return lambda cid, hdr: {"sequences": [{"canvases": [
        {"@id": f"x/{c}", "label": str(i), **extra,
         "images": [{"resource": {"service": {"@id": f"https://iiif/{c}"}}}]}
        for i, c in enumerate(names, start=1)]}]}


def run(folder=None, **kw):
    """(result or the exception, the log)"""
    buf = io.StringIO()
    with redirect_stdout(buf):
        try:
            r = np.fetch_pages("digibok_1", folder or Path(tempfile.mkdtemp()) / "b", **kw)
        except (SystemExit, ValueError) as e:
            r = e
    return r, buf.getvalue()


np._fetch_manifest = FIVE = manifest(["p1", "p2", "p3_C2", "p4", "p5"])
np._fetch_iiif_info = lambda base, hdr, timeout=15.0: {"width": 100, "height": 140, "sizes": [{"width": 100}]}
attempts = {}
BROKEN = {"p2": 1, "p4": 99}  # p2 fails once (then works), p4 never works


def singleshot(base, width, hdr, timeout=30.0):
    name = base.rsplit("/", 1)[1]
    attempts[name] = attempts.get(name, 0) + 1
    if attempts[name] <= BROKEN.get(name, 0):
        raise urllib.error.URLError("connection reset")
    return jpeg("gray"), (100, 140)


np._fetch_page_singleshot = singleshot
np._fetch_page_tiled = lambda base, info, hdr, scale=1: None
folder = Path(tempfile.mkdtemp()) / "b"
pages, log = run(folder, workers=4)
check("page 2 recovered on the second pass", attempts["p2"], 2)
check("one entry per page, the spine left out, the failed page in its place",
      [(p["canvas"], p["label"], p["path"] and Path(p["path"]).name) for p in pages],
      [("p1", "1", "page_0001.jpg"), ("p2", "2", "page_0002.jpg"), ("p4", "4", None),
       ("p5", "5", "page_0005.jpg")])
check("the failed page says why", pages[2]["why"].startswith("network error"), True)
check("so does the log", "canvas p4 not fetched: network error" in log, True)
check("the spine is named, not counted as a lost page",
      ("left out by design: p3_C2 (the spine" in log, "[iiif] 3/4 pages" in log), (True, True))

print("fetch_pages: a re-run resumes")
BROKEN.clear()
attempts.clear()
pages, log = run(folder, workers=4)
check("only the missing page fetched", sorted(attempts), ["p4"])
check("says it resumed", "resuming: 3 of 5 pages already in" in log, True)
check("nothing missing now", [p["canvas"] for p in pages if not p["path"]], [])
check("no .part file left", list(folder.glob("*.part")), [])

print("fetch_pages: the folder's pages of other canvases are not reused")
attempts.clear()
pages, log = run(folder, workers=2, start=2, stop=2)
check("says it starts afresh", "for other canvases" in log, True)
check("fetched the right one", (sorted(attempts), "resuming" in log), (["p2"], False))

print("fetch_pages: start/stop range")
BROKEN["p4"] = 99
attempts.clear()
pages, _ = run(workers=2, start=2, stop=99)  # stop clamped to 5 canvases
check("range 2..end: only those canvases fetched", sorted(attempts), ["p2", "p4", "p5"])
check("in order, with the failed one", [(p["canvas"], bool(p["path"])) for p in pages],
      [("p2", True), ("p4", False), ("p5", True)])
check("stop only", [p["canvas"] for p in run(workers=2, stop=2)[0]], ["p1", "p2"])
for kw, kind in (({"start": 0}, "ValueError"), ({"start": 3, "stop": 2}, "ValueError"),
                 ({"size": "huge"}, "ValueError"), ({"start": 9}, "SystemExit")):
    check(f"rejects {kw}", type(run(**kw)[0]).__name__, kind)

print("fetch_pages: page size and tiles")
seen = {"single": [], "tiled": []}


def single_rec(base, scale, hdr, timeout=30.0):
    seen["single"].append(scale)
    return jpeg("gray"), (100, 140)


def single_refused(base, scale, hdr, timeout=30.0):
    seen["single"].append(scale)
    return None, None


def tiled_rec(base, info, hdr, scale=1):
    seen["tiled"].append(scale)
    return jpeg("gray")


def sizes(**kw):
    seen["single"].clear()
    seen["tiled"].clear()
    run(**kw)
    return list(seen["single"]), list(seen["tiled"])


np._fetch_page_tiled = tiled_rec
np._fetch_page_singleshot = single_rec
check("default: half size, one request per page", sizes(workers=2, stop=2), ([2, 2], []))
check("--size full --tiles always: full-size tiles",
      sizes(workers=2, stop=1, size="full", tiles="always"), ([], [1]))
np._fetch_manifest = manifest([f"p{i}" for i in range(1, 7)])
np._fetch_page_singleshot = single_refused
check("refused one request: tiles, and after 3 refusals no more one requests",
      tuple(map(len, sizes(workers=1))), (3, 6))
# A canvas 400 px wide: half size should be 200, so a 100 px answer is a
# silent downsample and the page is fetched again as tiles.
np._fetch_manifest = manifest(["p1"], width=400)
np._fetch_page_singleshot = single_rec
check("downsampled answer -> tiles", sizes(workers=1), ([2], [2]))

print("fetch_pages: tiles without info.json, which nb.no answers empty")
keep_info, infos = np._fetch_iiif_info, []
np._fetch_iiif_info = lambda *a, **k: json.loads("")
np._fetch_page_tiled = lambda base, info, hdr, scale=1: infos.append(info) or jpeg("gray")
np._fetch_manifest = manifest(["p1"], width=400, height=600)
check("the manifest's size is used", (bool(run(workers=1, tiles="always")[0][0]["path"]), infos),
      (True, [{"width": 400, "height": 600}]))
np._fetch_manifest = manifest(["p1"])
np.time.sleep, keep_sleep = (lambda s: None), np.time.sleep
check("no size anywhere: the reason is given", "info.json without content" in str(run(workers=1, tiles="always")[0]), True)
np.time.sleep = keep_sleep
np._fetch_iiif_info, np._fetch_page_tiled = keep_info, tiled_rec

print("fetch_pages: stops early when the first pages all fail")
attempts.clear()


def single_dead(base, scale, hdr, timeout=30.0):
    name = base.rsplit("/", 1)[1]
    attempts[name] = attempts.get(name, 0) + 1
    raise urllib.error.URLError("refused")


np._fetch_page_singleshot = single_dead
np._fetch_manifest = manifest([f"p{i}" for i in range(1, 31)])
e, _ = run(workers=4)
check("aborts with the access hint", "first 8 pages all failed" in str(e) and "own viewer" in str(e), True)
check("only the first 8 pages tried, once each", (len(attempts), max(attempts.values())), (8, 1))
np._fetch_manifest = FIVE
np._fetch_page_singleshot = single_rec

print("_fetch_page_tiled against a resolver that acts like nb.no on 2026-11-26")
import re  # noqa: E402

_real_read_url = np._read_url
FULL_W, FULL_H = 2938, 4041
requested = []


def fake_resolver(behaviour):
    def read(url, hdr, timeout):
        if behaviour == "empty":
            return b""
        m = re.search(r"/(\d+),(\d+),(\d+),(\d+)/([^/]+)/0/default\.jpg$", url)
        x, y, w, h = map(int, m.groups()[:4])
        requested.append((x, y, w, h))
        if behaviour == "empty" or (behaviour == "narrow_edge_empty"
                                    and x + w == FULL_W and w < 2048):
            return b""
        size = m.group(5)
        if behaviour == "ignores_size" or size == "full":
            ow, oh = w, h
        else:
            ow = int(size.rstrip(","))
            oh = round(h * ow / w)
        buf = io.BytesIO()
        # Shade by region origin, so a misplaced tile shows.
        Image.new("RGB", (ow, oh), (x % 251, y % 251, 100)).save(buf, "JPEG")
        return buf.getvalue()
    return read


info = {"width": FULL_W, "height": FULL_H}
check("tile origins: last one moved back to keep the full step",
      (np._tile_starts(FULL_W, 2048), np._tile_starts(FULL_H, 2048), np._tile_starts(1500, 2048)),
      ([0, 890], [0, 1993], [0]))
np._read_url = fake_resolver("narrow_edge_empty")
requested.clear()
page = REAL_TILED("https://iiif/p1", info, {}, scale=2)
check("every region the full 2048 px a side", {(w, h) for _, _, w, h in requested}, {(2048, 2048)})
with Image.open(io.BytesIO(page)) as im:
    check("half-size page: 1469x2021", im.size, (1469, 2021))
    check("right and bottom edges are filled, not white",
          (im.getpixel((1468, 10))[2] < 200, im.getpixel((10, 2020))[2] < 200), (True, True))
for behaviour, why in (("ignores_size", "tile at full size"), ("empty", "empty body")):
    np._read_url = fake_resolver(behaviour)
    try:
        REAL_TILED("https://iiif/p1", info, {}, scale=2)
        check(f"{why} fails the page", "no error", "PageImageError")
    except np.PageImageError:
        check(f"{why} fails the page", True, True)
np._read_url = fake_resolver("empty")
check("empty one-request answer counts as refused",
      REAL_SINGLE("https://iiif/p1", 2, {}), (None, None))
np._read_url = _real_read_url

print("--pages: printed pages to canvases")
check("A-B", np.parse_page_range("27-76"), (27, 76))
check("en dash", np.parse_page_range("27" + chr(0x2013) + "76"), (27, 76))
check("one page", np.parse_page_range("399"), (399, 399))
for bad in ("76-27", "0-3", "x", "1-2-3"):
    try:
        np.parse_page_range(bad)
        check(f"rejects {bad!r}", "accepted", "ValueError")
    except ValueError:
        check(f"rejects {bad!r}", "ValueError", "ValueError")
NAMES = ["b_C1", "b_I1"] + [f"b_{n:04d}" for n in range(1, 31)] + ["b_I2"] +         [f"b_{n:04d}" for n in range(31, 41)] + ["b_I3", "b_C3", "b_C2"]
check("names = printed pages", np.canvas_range_for_pages(NAMES, 5, 8), (7, 10))
check("an insert between them is included", np.canvas_range_for_pages(NAMES, 29, 32), (31, 35))
check("offset", np.canvas_range_for_pages(NAMES, 1, 2, offset=4), (7, 8))
try:
    np.canvas_range_for_pages(NAMES, 39, 45)
    check("past the end", "accepted", "ValueError")
except ValueError as e:
    check("past the end names the canvas", "_0045" in str(e), True)

print("labels that only count the scans")
ONE_TO_N = ["1", "2", "3"]
check("a journal", np.labels_are_scan_numbers("digitidsskrift_1_001", ONE_TO_N), True)
check("not a newspaper", np.labels_are_scan_numbers("digavis_x_1", ONE_TO_N), False)
check("not a book with covers", np.labels_are_scan_numbers("digibok_1", ["-", "1", "2"]), False)


def headings(offset, explicit, confirmed, scan=True):
    ps = [{"canvas": "j_0451", "label": "451" if scan else "425", "path": None, "scan_numbers": scan}]
    np.set_printed_numbers(ps, offset, explicit, confirmed)
    return np.page_heading(ps[0]).split(" (canvas")[0]


check("a scan number is not a printed page", headings(None, False, False),
      "=== scan 451, printed page not known: look at the image")
check("nor with --pages when the check fails", headings(0, False, False).startswith("=== scan 451"), True)
check("--page-offset shifts the heading", headings(26, True, True), "=== printed p. 425")
check("... and says when it was not confirmed", "not confirmed" in headings(26, True, False), True)
check("real labels stand", headings(None, False, False, scan=False), "=== printed p. 425")

print("printed pages by nb.no's labels")
LABELS = ["-", "-", "-", "I", "II", "1", "2", "-", "3", "3", "4"]
check("labels give the pages", np.canvas_range_for_labels(LABELS, 1, 4), (6, 11))
check("a page without a label is not guessed", np.canvas_range_for_labels(LABELS, 1, 9), None)
check("nor is a repeated one", np.canvas_range_for_labels(LABELS, 3, 4), None)
MANIFEST = {"sequences": [{"canvases": [{"@id": f"c{n}"} for n in range(1, 8)]}],
            "structures": [{"label": "Framside", "canvases": ["c1"]}, {"label": "Tittelside", "canvases": ["c5"]}]}
check("title page, stopping at the last page", np.title_page_range(MANIFEST), (5, 7))
check("title page two pages after a marked half-title", np.title_page_range(
    {**MANIFEST, "structures": [{"label": "Tittelside", "canvases": ["c2"]}]}), (2, 5))
check("no title page marked", np.title_page_range({"sequences": MANIFEST["sequences"]}), None)
TSV = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext\n"
check("only confident words count", np.confident_words(
    TSV + "".join("5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t%s\t%s\n" % w
                  for w in [("91.5", "folkerett"), ("12", "mønster"), ("95", "1"), ("-1", ""), ("80", "ære")])), 2)

print("check_printed_pages: the [pages] line")
real_has_text = np.has_text
text_on = {"a": True, "b": True}
np.has_text = lambda image, timeout=60.0: text_on[image]
real_pn = np.printed_numbers
reads = {}
np.printed_numbers = lambda image, timeout=60.0: reads[image]
reads.update({"a": [27, 1992], "b": [76]})
buf = io.StringIO()
with redirect_stdout(buf):
    r = np.check_printed_pages("a", "b", 27, 76)
check("both found", (r["first"], r["last"], "checked:" in buf.getvalue()), (True, True, True))
text_on["a"] = False
buf = io.StringIO()
with redirect_stdout(buf):
    r = np.check_printed_pages("a", "b", 27, 76)
check("a number on a page without text does not count", (r["first"], "almost no readable text" in buf.getvalue(),
                                                         "checked:" in buf.getvalue()), (False, True, False))
text_on["a"] = True
reads.update({"a": [2, 31], "b": [80]})
buf = io.StringIO()
with redirect_stdout(buf):
    r = np.check_printed_pages("a", "b", 27, 76)
log = buf.getvalue()
check("mismatch reported", (r["first"], "WARNING: printed p. 27" in log), (False, True))
check("offset suggested from the one near number", "--page-offset -4" in log, True)
reads.update({"a": None, "b": None})
buf = io.StringIO()
with redirect_stdout(buf):
    r = np.check_printed_pages("a", "b", 27, 76)
check("no tesseract: says so", (r["first"], "no tesseract" in buf.getvalue()), (None, True))
np.printed_numbers = real_pn
np.has_text = real_has_text
real_which = np.shutil.which
np.shutil.which = lambda name: None
check("printed_numbers without tesseract", np.printed_numbers("x.jpg"), None)
np.shutil.which = real_which

print("read_pages and write_text")
folder = Path(tempfile.mkdtemp())
P = []
for n, (canvas, label) in enumerate([("b_0027", "27"), ("b_0028", "28"), ("b_I1", "-")], start=1):
    (folder / f"page_{n:04d}.jpg").write_bytes(b"x")
    P.append({"canvas": canvas, "label": label, "path": str(folder / f"page_{n:04d}.jpg"), "why": ""})
P.append({"canvas": "b_0029", "label": "29", "path": None, "why": "refused"})
ocred = []


def fake_ocr(image, languages, env, timeout=150.0):
    ocred.append(Path(image).name)
    if image.endswith("3.jpg"):
        raise RuntimeError("broken image")
    return "lest av Tesseract"


def fresh():
    return [dict(p) for p in P]


np.nb_page_texts = lambda cid, canvases, workers=8: {"b_0027": "nb.nos egen tekst"}
np.ocr_image = fake_ocr
np.tesseract_preflight = lambda langs: langs
real_which = np.shutil.which
np.shutil.which = lambda name: "tesseract"
pages = fresh()
with redirect_stdout(io.StringIO()):
    failed = np.read_pages("digibok_1", pages)
check("nb.no's text where it has it, else Tesseract",
      [p.get("text") for p in pages], ["nb.nos egen tekst", "lest av Tesseract", None, None])
check("the unread page is reported", failed, {"b_I1": "broken image"})
ocred.clear()
with redirect_stdout(io.StringIO()):
    np.read_pages("digibok_1", fresh())
check("a re-run reads only the rest", ocred, ["page_0003.jpg"])
ocred.clear()
with redirect_stdout(io.StringIO()):
    np.read_pages("digibok_1", fresh(), "tesseract")
check("--ocr tesseract does not reuse nb.no's text", sorted(ocred), ["page_0001.jpg", "page_0003.jpg"])
np.write_text(pages, folder / "t.txt")
check("the text file", (folder / "t.txt").read_text(encoding="utf-8"), """=== printed p. 27 (canvas b_0027, page_0001.jpg) ===
nb.nos egen tekst

=== printed p. 28 (canvas b_0028, page_0002.jpg) ===
lest av Tesseract

=== no printed page number (canvas b_I1, page_0003.jpg) ===
[no text: look at the image]

=== printed p. 29 (canvas b_0029, not fetched) ===
[PAGE NOT FETCHED: refused]
""")
np.shutil.which = lambda name: None
with redirect_stdout(io.StringIO()):
    failed = np.read_pages("digibok_1", [dict(P[1], path=str(folder / "other.jpg"))])
check("no tesseract: reported, not a crash", failed, {"b_0028": "no tesseract here"})
np.shutil.which = real_which

print("main(): a legal-deposit item needs the user's loan")
calls = []


def fake_fetch(canonical, folder, **kw):
    calls.append(kw)
    return [{"canvas": "x", "label": "1", "path": "page_0001.jpg", "why": ""}]


def nb_meta(cid):
    ai = {"accessAllowedFrom": "NB", "viewability": "NONE", "license": "copyrighted"}
    return {"metadata": {"title": "Bok", "originInfo": {"issued": "2019"}}, "accessInfo": ai}


np.fetch_pages = fake_fetch
np.fetch_nb_metadata = nb_meta
np.probe_page_image = lambda cid, timeout=20.0: 200


def run_main(*extra):
    calls.clear()
    d = tempfile.mkdtemp()
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            rc = np.main(["--id", "digibok_2026030948010", "--out", d, "--ocr", "none", *extra])
    except SystemExit as e:
        rc = str(e)
    return rc, buf.getvalue()


rc, _ = run_main()
check("no confirmation: refused, nothing fetched",
      ("own digital loan" in str(rc), calls), (True, []))
rc, _ = run_main("--force-auth")
check("--force-auth does not skip the loan", "own digital loan" in str(rc), True)
fresh = Path(tempfile.mkdtemp()) / "never"
try:
    with redirect_stdout(io.StringIO()):
        np.main(["--id", "digibok_2026030948010", "--out", str(fresh), "--ocr", "none"])
except SystemExit:
    pass
check("a refused item leaves no --out folder behind", fresh.exists(), False)
rc, log = run_main("--loan-confirmed")
check("--loan-confirmed: fetches", (rc, len(calls)), (0, 1))
check("... and says it relied on the loan", "the user holds one" in log, True)
rc, _ = run_main("--token", "x")
check("--token is gone", "unrecognized arguments" in str(rc) or rc == "2", True)
np.probe_page_image = lambda cid, timeout=20.0: 403
rc, _ = run_main("--loan-confirmed")
check("loan confirmed but nb.no refuses the pages: says why",
      "only to its own viewer" in str(rc), True)

print("main(): a library item needs a library's network, not a loan")


def item_meta(**ai):
    return lambda cid: {"metadata": {"title": "Avis", "originInfo": {"issued": "1960"}}, "accessInfo": ai}


np.probe_page_image = lambda cid, timeout=20.0: 200
np.fetch_nb_metadata = item_meta(accessAllowedFrom="LIBRARY", viewability="NONE", license="copyrighted")
for extra in ([], ["--loan-confirmed"], ["--force-auth"]):
    rc, _ = run_main(*extra)
    check(f"another network {extra}: refused, nothing fetched",
          ("library's network" in str(rc), calls), (True, []))
np.fetch_nb_metadata = item_meta(accessAllowedFrom="LIBRARY", viewability="ALL", license="copyrighted")
rc, _ = run_main()
check("a library's network: fetches", (rc, len(calls)), (0, 1))

print("main(): the log says the licence and whether nb.no offers the file")
np.fetch_nb_metadata = item_meta(accessAllowedFrom="EVERYWHERE", viewability="ALL",
                                 license="publicdomain", actions=["download", "text"])
_, log = run_main()
check("offered", "license=publicdomain; nb.no's own download: offered" in log, True)
np.fetch_nb_metadata = item_meta(accessAllowedFrom="EVERYWHERE", viewability="ALL", license="copyrighted")
_, log = run_main()
check("not offered", "license=copyrighted; nb.no's own download: not offered" in log, True)

print("normalize_metadata: edition and editor roles")
for raw, want in [("5. utg. [redigert av] Jan E. Helgesen", "5"), ("[2. utg.]", "2"),
                  ("6. utgave", "6"), ("Ny utg.", "Ny utg."), ("Rev.  utg.", "Rev. utg."), (None, "")]:
    check(f"edition {raw!r}", zb._edition(raw), want)
# Eckhoff, Rettskildelære, 4. utg. (digibok_2009010704007), trimmed.
book = zb.normalize_metadata({"metadata": {
    "title": "Rettskildelære",
    "originInfo": {"issued": "1997", "edition": "4. utg. [revidert av] Jan E. Helgesen"},
    "people": [{"name": "Eckhoff, Torstein", "roles": [{"name": "cre"}]},
               {"name": "Helgesen, Jan E.", "roles": [{"name": "red"}]}],
}})
check("edition field", book.edition, "4")
check("'red' alone is an editor", [c.creator_type for c in book.creators], ["author", "editor"])

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
