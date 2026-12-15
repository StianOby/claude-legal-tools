#!/usr/bin/env python3
"""Offline tests for the icj skill's corpus lookup: a fake archive served in
ranges, ids and URLs, and errors. File names are real ones from CD-ICJ and
CD-PCIJ; the texts are made up.
Run: python tests/icj/test_corpus.py
"""

import io
import os
import sys
import tempfile
import urllib.error
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

os.environ["ICJ_CACHE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "icj" / "skills" / "icj" / "scripts"))

import _common  # noqa: E402
import corpus  # noqa: E402
import icj  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def error(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except corpus.CorpusError as e:
        return str(e)
    return None


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("DIR/", b"")
        for name, data in files.items():
            z.writestr("DIR/" + name, data)
    return buf.getvalue()


NIC = "ICJ_070_MilitaryParamilitaryActivitiesNicaragua_NIC_USA_1986-06-27_JUD_01_ME_"
TEXT = "page one\fpage two, “inherent right”".encode()
ICJ_ZIP = archive({
    "ICJ_131_ConstructionWallOPT_UNGA_NA_2004-07-09_ADV_01_NA_00_EN.txt": os.urandom(5000),
    NIC + "00_EN.txt": TEXT,
    NIC + "01_EN.txt": b"\n 151\n\nSEPARATE OPINION OF\n  JUDGE A\n\nI agree",
    "ICJ_148_WhalingAntarctic_AUS_JPN_2014-03-31_JUD_01_ME_00_EN.txt": b"no page breaks",
})
PCIJ_ZIP = archive({
    "PCIJ_A_10_Lotus_FRA_TUR_1927-09-07_JUD_01_ME_00_EN.txt": b"Lotus",
    "PCIJ_A_10_Lotus_FRA_TUR_1927-09-07_ANX_01_NA_NA_EN.txt": b"annex",
    "PCIJ_AB_53_EasternGreenland_DNK_NOR_1933-04-05_JUD_01_ME_00_EN.txt": b"Greenland",
})
PCIJ_PDF = archive({
    "PCIJ_B_15_DanzigCourts_LNC_NA_1928-03-03_ANX_02_NA_NA_BI.pdf": b"%PDF bi",
    "PCIJ_B_15_DanzigCourts_LNC_NA_1928-03-03_ANX_02_NA_NA_DE.pdf": b"%PDF de",
})
requests = []


def fake_range(url, rng, **kw):
    requests.append(rng)
    data = PCIJ_PDF if "MULT_PDF" in url else PCIJ_ZIP if "PCIJ" in url else ICJ_ZIP
    if rng.startswith("-"):
        return data[-int(rng[1:]):], len(data)
    a, b = map(int, rng.split("-"))
    return data[a:b + 1], len(data)


real_range = corpus._get_range
corpus._get_range = fake_range
corpus.TAIL = 1200  # shorter than the archive: the index must work from its end alone
out = tempfile.mkdtemp()

print("list")
check("the archive is larger than the tail read", len(ICJ_ZIP) > corpus.TAIL, True)
docs = corpus.list_docs("70")
check("one case, in order", [d["id"] for d in docs["documents"]],
      ["070-19860627-JUD-01-00", "070-19860627-JUD-01-01"])
check("labels", [d["label"] for d in docs["documents"]],
      ["Judgment", "Judgment: appended opinion or declaration 1"])
check("says where the corpus ends", "2023-10-16" in docs["note"], True)
for code in ("A/B53", "AB 53", "a/b 53"):
    check(f"PCIJ code {code}", [d["id"] for d in corpus.list_docs(code)["documents"]], ["AB53-19330405-JUD-01-00"])
check("annexes have no opinion number", [d["id"] for d in corpus.list_docs("A10")["documents"]],
      ["A10-19270907-ANX-01", "A10-19270907-JUD-01-00"])
check("unknown case is an error", "error" in corpus.list_docs("999"), True)
check("not a case", "not a case number" in error(corpus.list_docs, "Lotus"), True)

print("fetch")
requests.clear()
f = corpus.fetch(["070-19860627-JUD-01-00"], out_dir=out)["files"][0]
check("the bytes are unchanged", Path(f["path"]).read_bytes(), TEXT)
check("file name", Path(f["path"]).name, "070-19860627-JUD-01-00-EN.txt")
check("pages from form feeds", f["pages"], 2)
check("the index is cached: one request", len(requests), 1)
f = corpus.fetch(["https://www.icj-cij.org/sites/default/files/case-related/148/148-20140331-jud-01-00-en.pdf"],
                 out_dir=out)["files"][0]
check("by the Court's PDF URL", f["id"], "148-20140331-JUD-01-00")
check("no page count without page breaks", "pages" in f, False)
check("two files with one id are both saved",
      [Path(f["path"]).name for f in corpus.fetch(["B15-19280303-ANX-02"], pdf=True, out_dir=out)["files"]],
      ["B15-19280303-ANX-02-BI.pdf", "B15-19280303-ANX-02-DE.pdf"])
res = corpus.fetch(["192-20240126-ORD-01-00", "070-19990101-JUD-01-00",
                    "https://www.icj-cij.org/sites/default/files/case-related/70/6503.pdf",
                    "A10-19270907-JUD-01-00"], out_dir=out)["files"]
check("too new", "ends on 2023-10-16" in res[0].get("error", ""), True)
check("not in the corpus", "is not in" in res[1].get("error", ""), True)
check("URL with a bare number", "corpus list" in res[2].get("error", ""), True)
check("errors do not stop the rest", res[3]["bytes"], 5)

f = corpus.fetch(["070-19860627-JUD-01-00"], opinions=True, out_dir=out)["files"]
check("--opinions adds the appended ones", [x["id"] for x in f],
      ["070-19860627-JUD-01-00", "070-19860627-JUD-01-01"])
check("and shows how they begin", [x.get("begins") for x in f],
      [None, "151 / SEPARATE OPINION OF / JUDGE A / I agree"])
check("--opinions with a bad id still reports it",
      "error" in corpus.fetch(["070-19990101-JUD-01-00"], opinions=True, out_dir=out)["files"][0], True)

print("search")


def found(q):
    return [c["case"] for c in corpus.search(q)["cases"]]


check("word of the short name", found("nicaragua"), ["070"])
check("nickname", found("Israeli Wall"), ["131"])
check("party codes", found("AUS JPN"), ["148"])
check("PCIJ", found("Lotus case"), ["A10"])
check("inside a run-together name", found("eastern greenland"), ["AB53"])
check("abbreviation in a name", found("OPT construction"), ["131"])
check("country names", (found("Nicaragua v. USA"), found("Australia Japan"), found("Norway")),
      (["070"], ["148"], ["AB53"]))
check("no hit", found("Colombia"), [])

print("damage and network errors")
entry = next(e for e in corpus._index("icj", "text", "en")[1] if e["name"] == NIC + "00_EN.txt")
raw = bytearray(ICJ_ZIP[entry["offset"]:])
check("intact", corpus._unpack(bytes(raw), entry), TEXT)
check("wrong checksum", "damaged" in error(corpus._unpack, bytes(raw), {**entry, "crc": 1}), True)
check("wrong place", "no zip entry" in error(corpus._unpack, bytes(raw[1:]), entry), True)

corpus._get_range = real_range
corpus.time.sleep = lambda s: None
calls = []


class Reply(io.BytesIO):
    def __init__(self, status):
        super().__init__(b"abc")
        self.status, self.headers = status, {"Content-Range": "bytes 0-2/99"}


def opener(*replies):
    calls.clear()

    def urlopen(req, timeout=None):
        calls.append(req.headers.get("Range"))
        r = replies[len(calls) - 1]
        if r == 206 or r == 200:
            return Reply(r)
        raise urllib.error.HTTPError(req.full_url, r, "x", {}, None)
    corpus.urllib.request.urlopen = urlopen


opener(504, 206)
check("a 504 is retried", (corpus._get_range("https://x", "0-2"), len(calls)), ((b"abc", 99), 2))
opener(404, 206)
check("a 404 is not", ("could not reach" in error(corpus._get_range, "https://x", "0-2"), len(calls)), (True, 1))
opener(200)
check("a whole archive is refused", "ignored the range" in error(corpus._get_range, "https://x", "0-2"), True)
opener(504, 504, 504)
buf = io.StringIO()
with redirect_stdout(buf):
    code = icj.main(["corpus", "fetch", "070-19860627-JUD-01-00", "--lang", "fr", "--out", out])
check("CLI: one line and exit 1", (code, buf.getvalue().startswith("ERROR: 070-")), (1, True))

calls.clear()


def reset(req, timeout=None):
    calls.append(1)
    raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))


corpus.urllib.request.urlopen = reset
try:
    _common.http_get("https://www.icj-cij.org/decisions")
    msg = ""
except RuntimeError as e:
    msg = str(e)
check("the Court's site resets: one try, and a pointer to corpus", (len(calls), "`corpus`" in msg), (1, True))

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
