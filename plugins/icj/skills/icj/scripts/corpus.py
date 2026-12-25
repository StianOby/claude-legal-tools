"""
Judgments from the open research corpora CD-ICJ and CD-PCIJ on Zenodo.

icj-cij.org's PDFs sit behind a Cloudflare challenge that no script passes.
Seán Fobbe's corpora (CC0) hold the same documents: every ICJ judgment, order
and advisory opinion up to 16 October 2023 with the opinions appended, and
PCIJ Series A, B and A/B. CD-ICJ is no longer updated, because of the same
challenge.

The corpora are large zip archives, but Zenodo answers HTTP Range requests, so
nothing is downloaded whole. Two requests per document:
  1. the end of the archive, with the zip's central directory (~0.5 MB; kept in
     the cache, as a Zenodo version never changes);
  2. the bytes of the one document.

Two renditions:
  - text (default): the corpus's text, pages separated by form feeds. New OCR
    for scanned decisions (ICJ to 2004, PCIJ), much better than the text layer
    of the Court's PDFs; the PDF's own text for later ones.
  - pdf: the Court's own file, unchanged. PCIJ files are bilingual.

Document ids follow the Court's file names without the language:
  070-19860627-JUD-01-00        ICJ case 70, judgment (00 = the decision itself,
                                01, 02 … = declarations and opinions)
  A10-19270907-JUD-01-00        PCIJ Series A, No. 10
  A10-19270907-ANX-01           annex (no opinion number)
"""

from __future__ import annotations

import io
import json
import os
import re
import struct
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from _common import CACHE_DIR, USER_AGENT
from cases import NICKNAMES, _fold, _query_words
from pcij import _normalise_code

ICJ_END = "2023-10-16"  # last decision in CD-ICJ 2023-10-22
TAIL = 512 * 1024       # holds the central directory of every archive used

CORPORA = {
    "icj": {
        "record": "10030647",
        "source": "Seán Fobbe, Corpus of Decisions: International Court of Justice (CD-ICJ), "
                  "version 2023-10-22, https://doi.org/10.5281/zenodo.10030647",
        "text": "CD-ICJ_2023-10-22_{lang}_TXT_BEST_FULL.zip",
        "pdf": "CD-ICJ_2023-10-22_{lang}_PDF_ORIGINAL_FULL.zip",
    },
    "pcij": {
        "record": "7051934",
        "source": "Seán Fobbe, Corpus of Decisions: Permanent Court of International Justice "
                  "(CD-PCIJ), version 1.1.0, https://doi.org/10.5281/zenodo.7051934",
        "text": "CD-PCIJ_1-1-0_{lang}_TXT_TESSERACT_FULL.zip",
        "pdf": "CD-PCIJ_1-1-0_MULT_PDF_ORIGINAL_FULL.zip",
    },
}

TYPES = {"JUD": "Judgment", "ADV": "Advisory opinion", "ORD": "Order",
         "DEC": "Decision", "APP": "Application", "ANX": "Annex"}

# Names for the state codes in the corpora's file names, for `search`.
COUNTRIES = {
    "ALB": "Albania", "ARE": "United Arab Emirates UAE", "ARG": "Argentina", "ARM": "Armenia",
    "AUS": "Australia", "AZE": "Azerbaijan", "BDI": "Burundi", "BEL": "Belgium", "BEN": "Benin",
    "BFA": "Burkina Faso", "BGR": "Bulgaria", "BHR": "Bahrain", "BIH": "Bosnia and Herzegovina",
    "BLZ": "Belize", "BOL": "Bolivia", "BRA": "Brazil", "BWA": "Botswana", "CAN": "Canada",
    "CHE": "Switzerland", "CHL": "Chile", "CHN": "China", "CMR": "Cameroon",
    "COD": "Democratic Republic of the Congo Zaire", "COL": "Colombia", "CRI": "Costa Rica",
    "CSK": "Czechoslovakia", "DEU": "Germany", "DJI": "Djibouti", "DMA": "Dominica", "DNK": "Denmark",
    "ECU": "Ecuador", "EGY": "Egypt", "ESP": "Spain", "EST": "Estonia", "ETH": "Ethiopia", "FIN": "Finland",
    "FRA": "France", "GAB": "Gabon", "GBR": "United Kingdom Great Britain", "GEO": "Georgia", "GIN": "Guinea",
    "GMB": "Gambia", "GNB": "Guinea-Bissau", "GNQ": "Equatorial Guinea", "GRC": "Greece", "GTM": "Guatemala",
    "GUY": "Guyana", "HND": "Honduras", "HRV": "Croatia", "HUN": "Hungary", "IDN": "Indonesia", "IND": "India",
    "IRN": "Iran", "ISL": "Iceland", "ISR": "Israel", "ITA": "Italy", "JPN": "Japan", "KEN": "Kenya",
    "KHM": "Cambodia", "LBN": "Lebanon", "LBR": "Liberia", "LBY": "Libya Libyan", "LIE": "Liechtenstein",
    "LTU": "Lithuania", "MEX": "Mexico", "MHL": "Marshall Islands", "MKD": "North Macedonia", "MLI": "Mali",
    "MLT": "Malta", "MMR": "Myanmar Burma", "MYS": "Malaysia", "NAM": "Namibia", "NER": "Niger",
    "NGA": "Nigeria", "NIC": "Nicaragua", "NLD": "Netherlands", "NOR": "Norway", "NRU": "Nauru",
    "NZL": "New Zealand", "PAK": "Pakistan", "PER": "Peru", "POL": "Poland", "PRT": "Portugal",
    "PRY": "Paraguay", "PSE": "Palestine", "QAT": "Qatar", "ROU": "Romania", "RUS": "Russia Russian Federation",
    "RWA": "Rwanda", "SAU": "Saudi Arabia", "SCG": "Serbia and Montenegro Yugoslavia", "SEN": "Senegal",
    "SGP": "Singapore", "SLV": "El Salvador", "SOM": "Somalia", "SRB": "Serbia", "SUN": "Soviet Union USSR",
    "SVK": "Slovakia", "SWE": "Sweden", "TCD": "Chad", "THA": "Thailand", "TLS": "Timor-Leste East Timor",
    "TUN": "Tunisia", "TUR": "Turkey Türkiye", "UGA": "Uganda", "UKR": "Ukraine", "URY": "Uruguay",
    "USA": "United States of America", "VEN": "Venezuela", "YUG": "Yugoslavia", "ZAF": "South Africa",
}

_NAME = re.compile(
    r"(?:ICJ_(?P<icj>\d+)|PCIJ_(?P<series>AB|A|B)_(?P<no>\d+))_(?P<name>[^_]+)_(?P<p1>[^_]+)_(?P<p2>[^_]+)"
    r"_(?P<date>\d{4}-\d\d-\d\d)_(?P<type>[A-Z]+)_(?P<serial>\d\d)_(?P<stage>[A-Z-]+)_(?P<op>\d\d|NA)"
    r"_(?P<lang>[A-Z]+)\.(?:txt|pdf)$")
_ID = re.compile(r"^(\d{1,3}|(?:AB|A|B)\d{1,2})-(\d{8})-([A-Z]+)-(\d\d)(?:-(\d\d))?$")
_URL = re.compile(r"/(\d+-\d{8}-[a-z]+-\d\d-\d\d)-[a-z]+\.pdf$", re.IGNORECASE)


class CorpusError(RuntimeError):
    """A corpus lookup that failed; icj.main prints it as one line."""


# --- HTTP range and zip -------------------------------------------------

def _get_range(url: str, rng: str, *, timeout: int = 60, tries: int = 3) -> tuple[bytes, int]:
    """(bytes, total size) for one Range request. Zenodo answers 504 now and
    then, so transient errors are retried. A 200 would mean the whole archive
    (up to 1.3 GB) is on its way: refuse it unread."""
    err: object = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={rng}"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status != 206:
                    raise CorpusError(f"Zenodo ignored the range request ({r.status}) for {url}")
                return r.read(), int(r.headers["Content-Range"].rsplit("/", 1)[1])
        except urllib.error.HTTPError as e:
            err = e
            if e.code < 500 and e.code != 429:
                break
        except OSError as e:  # URLError, timeouts, resets
            err = e
        if attempt < tries - 1:
            time.sleep(3 * (attempt + 1))
    raise CorpusError(f"could not reach the corpus on Zenodo ({url}): {err}")


def _read_directory(tail: bytes, size: int) -> list[dict]:
    """The zip's entries, from the last bytes of an archive of `size` bytes.

    Offsets in the directory count from the start of the archive. zipfile takes
    the missing part before `tail` for a prepended stub cut off, and shifts
    every offset by its length; add it back."""
    with zipfile.ZipFile(io.BytesIO(tail)) as z:
        shift = size - len(tail)
        return [{"name": i.filename.rsplit("/", 1)[-1], "offset": i.header_offset + shift,
                 "csize": i.compress_size, "size": i.file_size, "crc": i.CRC, "method": i.compress_type}
                for i in z.infolist() if not i.is_dir()]


def _url(corpus: str, archive: str) -> str:
    return f"https://zenodo.org/api/records/{CORPORA[corpus]['record']}/files/{archive}/content"


def _index(corpus: str, kind: str, lang: str) -> tuple[str, list[dict]]:
    archive = CORPORA[corpus][kind].format(lang=lang.upper())
    path = CACHE_DIR / f"corpus-{archive}.json"
    try:
        return archive, json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    tail, size = _get_range(_url(corpus, archive), f"-{TAIL}")
    try:
        entries = _read_directory(tail, size)
    except zipfile.BadZipFile as e:
        raise CorpusError(f"unreadable index of {archive}: {e}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(entries), encoding="utf-8")
    os.replace(tmp, path)
    return archive, entries


def _unpack(raw: bytes, entry: dict) -> bytes:
    """One document from its local header and data, checked by CRC."""
    if raw[:4] != b"PK\x03\x04":
        raise CorpusError(f"no zip entry where {entry['name']} should be")
    n, x = struct.unpack("<HH", raw[26:30])
    data = raw[30 + n + x:30 + n + x + entry["csize"]]
    if entry["method"] == zipfile.ZIP_DEFLATED:
        try:
            data = zlib.decompress(data, -15)
        except zlib.error as e:
            raise CorpusError(f"damaged download of {entry['name']}: {e}")
    if len(data) != entry["size"] or zlib.crc32(data) != entry["crc"]:
        raise CorpusError(f"damaged download of {entry['name']}: try again")
    return data


def _read(corpus: str, archive: str, entry: dict) -> bytes:
    # The local header's extra field can differ in length from the
    # directory's, so ask for a little more than needed.
    end = entry["offset"] + 30 + len(entry["name"]) + 1024 + entry["csize"]
    raw, _ = _get_range(_url(corpus, archive), f"{entry['offset']}-{end}", timeout=120)
    return _unpack(raw, entry)


# --- Documents ----------------------------------------------------------

def _document(entry: dict) -> Optional[dict]:
    m = _NAME.match(entry["name"])
    if not m:
        return None
    case = f"{int(m['icj']):03d}" if m["icj"] else f"{m['series']}{int(m['no']):02d}"
    parts = [case, m["date"].replace("-", ""), m["type"], m["serial"]]
    label = TYPES.get(m["type"], m["type"])
    if m["op"] != "NA":
        parts.append(m["op"])
        if m["op"] != "00":
            label += f": appended opinion or declaration {int(m['op'])}"
    return {"id": "-".join(parts), "case": case, "case_name": m["name"],
            "parties": [p for p in (m["p1"], m["p2"]) if p != "NA"], "date": m["date"],
            "label": label, "lang": m["lang"].lower(), "bytes": entry["size"], "entry": entry}


def _case(s: str) -> tuple[str, str]:
    """('icj', '070') or ('pcij', 'A10') from 70, A10, A/B 53, AB53 …"""
    s = s.strip()
    if s.isdigit():
        return "icj", f"{int(s):03d}"
    code = _normalise_code(s)
    if code is None:
        raise CorpusError(f"not a case number or PCIJ code: {s!r} (examples: 70, A10, A/B53)")
    return "pcij", code.replace("/", "")


def _parse_id(s: str) -> tuple[str, str, str]:
    """(corpus, case, id) from a document id or a PDF URL on icj-cij.org."""
    s = s.strip()
    m = _URL.search(s)
    if "/" in s and not m:
        raise CorpusError(f"this URL does not say which document it is: {s}\n"
                          "Run `corpus list <case>` (e.g. 70, A10) and use the id shown there.")
    m = _ID.match((m.group(1) if m else s).upper())
    if not m:
        raise CorpusError(f"not a document id: {s!r} (example: 070-19860627-JUD-01-00); "
                          "`corpus list <case>` shows the ids")
    corpus, case = _case(m.group(1))
    return corpus, case, "-".join([case, *[g for g in m.groups()[1:] if g]])


def _documents(corpus: str, kind: str, lang: str) -> tuple[str, list[dict]]:
    archive, entries = _index(corpus, kind, lang)
    docs = [d for d in map(_document, entries) if d]
    # The corpus has B04's two files swapped: the "Application" is Advisory
    # Opinion No. 4 (26 pages), the "Advisory opinion" the two-page request.
    b04 = {d["id"]: d for d in docs if d["case"] == "B04"}
    app, adv = b04.get("B04-19221106-APP-01"), b04.get("B04-19230207-ADV-01-00")
    if app and adv and app["bytes"] > adv["bytes"]:
        for k in ("entry", "bytes"):
            app[k], adv[k] = adv[k], app[k]
    return archive, docs


def search(query: str) -> dict:
    """Cases by the corpora's short names ("ConstructionWallOPT") and parties
    ("Nicaragua Colombia", "NIC COL"), or by the nicknames `cases search` knows. Needs no
    access to icj-cij.org, where the full titles are. Every word must start a
    word of the name or of a party, or be a party's code."""
    words = _query_words(query)
    found = []
    nick = [f"{n:03d}" for n in NICKNAMES.get(" ".join(words), [])]
    for corpus in CORPORA:
        cases: dict[str, dict] = {}
        for d in _documents(corpus, "text", "en")[1]:
            c = cases.setdefault(d["case"], {"case": d["case"], "name": d["case_name"], "parties": d["parties"],
                                             "first": d["date"], "last": d["date"]})
            c["first"], c["last"] = min(c["first"], d["date"]), max(c["last"], d["date"])
        for c in cases.values():
            name = [_fold(w) for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", c["name"])]
            codes = "-".join(c["parties"]).split("-")
            name += re.findall(r"\w+", _fold(" ".join(COUNTRIES.get(x, "") for x in codes)))
            codes = [x.lower() for x in codes]
            if c["case"] in nick or (words and all(w in codes or any(n.startswith(w) for n in name)
                                                   for w in words)):
                found.append(c)
    found.sort(key=lambda c: (c["case"] not in nick, c["case"]))
    return {"query": query, "cases": found,
            "note": f"Searches short names and parties, not full titles, and only ICJ cases with a decision by {ICJ_END}, and the PCIJ."}


def list_docs(case: str, *, lang: str = "en") -> dict:
    """The documents of one case that the corpus has as text."""
    corpus, key = _case(case)
    _, docs = _documents(corpus, "text", lang)
    hits = sorted((d for d in docs if d["case"] == key), key=lambda d: (d["date"], d["id"]))
    for d in hits:
        del d["entry"]
    out = {"case": key, "corpus": corpus, "source": CORPORA[corpus]["source"], "documents": hits}
    if corpus == "icj":
        out["note"] = (f"The corpus ends on {ICJ_END}. Later decisions in this case are not listed; "
                       "check `cases show` for them.")
    if not hits:
        out["error"] = f"no documents for {case} in the corpus"
    return out


def fetch(ids: list[str], *, lang: str = "en", pdf: bool = False, out_dir: str = ".",
          opinions: bool = False) -> dict:
    """Save documents as text, or as the Court's own PDF; with `opinions`, the
    declarations and opinions appended to each as well. One failure does not
    stop the rest."""
    def one(given: str) -> list[dict]:
        try:
            return _fetch_one(given, lang, pdf, Path(out_dir))
        except CorpusError as e:
            return [{"id": given, "error": str(e)}]

    if opinions:
        ids = [x for given in ids for x in _with_opinions(given, lang, pdf)]
    # The first on its own, so that the index is in the cache for the others;
    # then four at a time (Zenodo can take 10 s per request).
    results = one(ids[0])
    with ThreadPoolExecutor(4) as pool:
        for r in pool.map(one, ids[1:]):
            results += r
    return {"files": results}


def _with_opinions(given: str, lang: str, pdf: bool) -> list[str]:
    try:
        corpus, _, wanted = _parse_id(given)
        _, docs = _documents(corpus, "pdf" if pdf else "text", lang)
    except CorpusError:
        return [given]  # fetched as it is, and reported there
    stem = wanted.rsplit("-", 1)[0] + "-"
    more = {d["id"] for d in docs if wanted.endswith("-00") and wanted.count("-") == 4 and d["id"].startswith(stem)}
    return [given, *sorted(more - {wanted})]


def _beginning(text: str) -> str:
    """The first lines of an appended opinion, which name its author."""
    lines = [" ".join(x.split()) for x in text[:3000].splitlines() if x.strip()]
    for i, x in enumerate(lines):
        if re.search(r"(?i)\b(opinion|declaration|observations)\b.{0,20}\b(of|by)\b", x):
            return " / ".join(lines[i:i + 3])[:160]
    return " / ".join(lines[:4])[:160]


def _fetch_one(given: str, lang: str, pdf: bool, out_dir: Path) -> list[dict]:
    corpus, case, wanted = _parse_id(given)
    digits = wanted.split("-")[1]
    date = f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"
    if corpus == "icj" and date > ICJ_END:
        raise CorpusError(f"the corpus ends on {ICJ_END}, and this decision is from {date}: "
                          "get the PDF from icj-cij.org (SKILL.md, \"From the Court's site\")")
    archive, docs = _documents(corpus, "pdf" if pdf else "text", lang)
    hits = [d for d in docs if d["id"] == wanted]
    if not hits:
        raise CorpusError(f"{wanted} is not in {archive}; `corpus list {case}` shows what is")
    saved = []
    for d in hits:
        data = _read(corpus, archive, d["entry"])
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{d['id']}-{d['lang'].upper()}.{'pdf' if pdf else 'txt'}"
        path.write_bytes(data)
        rec = {"id": d["id"], "label": d["label"], "case_name": d["case_name"], "date": d["date"],
               "path": str(path), "bytes": len(data), "source": CORPORA[corpus]["source"]}
        # Only the OCRed texts have page breaks (ICJ to 2004, PCIJ).
        if not pdf and b"\f" in data:
            rec["pages"] = data.count(b"\f") + 1
        if not pdf and "appended" in d["label"]:
            rec["begins"] = _beginning(data.decode("utf-8", errors="replace"))
        saved.append(rec)
    return saved
