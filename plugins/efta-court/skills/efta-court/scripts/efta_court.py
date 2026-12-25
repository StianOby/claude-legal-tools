#!/usr/bin/env python3
"""efta_court.py — EFTA Court case law and procedural texts from eftacourt.int.

The site (relaunched October 2026) is a Vue app over an open JSON API at
api.eftacourt.int (the address comes from https://eftacourt.int/config.js).
The API returns every case and document in one response each, and has a
server-side full-text index over the documents' PDFs. Stdlib only; PDF text
comes from `pdftotext` (poppler) or else `pypdf`.

Cache layout (under the resolved cache dir):

  data.json                                  # the API collections, refreshed hourly
  downloads.log                              # times of the last hour's PDF downloads
  cases/<KEY>/<type>-<LANG>.pdf|.txt|.json   # case documents (.json: source + method)
  texts/<slug>-<LANG>.pdf|.txt|.json         # procedural texts

All text files are UTF-8 regardless of the platform locale, and writes are
atomic (temp file + rename).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_text import SPACES, finish, fold, mark_emphasis, mark_lists, mark_superscripts  # noqa: E402

SITE = "https://eftacourt.int"
DEFAULT_API = "https://api.eftacourt.int/api"
USER_AGENT = "efta-court-skill/2.1.3 (+https://github.com/StianOby/claude-legal-tools)"
FIRST_YEAR = 1994  # the EFTA Court's first case is E-1/94
DATA_TTL = 3600
# The API collections the skill reads. Others (press, members …) are not used.
COLLECTIONS = ("cases", "downloads", "procedures", "events", "settings", "eeftacourt")
SEARCH_CAP = 1000  # /search/documents never returns more IDs than this
SNIPPET_BATCH = 60  # the site's own batch size for /search/snippets

LANGS = {"English": "EN", "Norwegian": "NO", "German": "DE", "Icelandic": "IS",
         "Finnish": "FI", "Swedish": "SV", "French": "FR"}
COUNTRIES = {"Norway": "NO", "Iceland": "IS", "Liechtenstein": "LI", "Sweden": "SE", "Finland": "FI"}
# docType -> --type key. Press releases are left out on purpose (maintainer).
DOC_TYPES = {
    "Judgment": "judgment",
    "Report for the Hearing": "report",
    "Request for an Advisory Opinion": "request",
    "Notification": "notification",
    "Order of the Court": "order-court",
    "Order of the President": "order-president",
    "Information Note": "information-note",
    "Decision": "decision",
}
TYPE_ALIASES = {
    "advisory-opinion": "judgment", "opinion": "judgment", "ao": "judgment",
    "hearing-report": "report", "report-for-the-hearing": "report", "rh": "report",
    "request-ao": "request", "written-observations": "observations", "obs": "observations",
}
# Types that are the Court's own decisions, for cited-by.
DECISION_TYPES = {"judgment", "order-court", "order-president", "decision"}

# ---------------------------------------------------------------------------
# Cache directory, files


def cache_dir() -> Path:
    if env := os.environ.get("EFTA_COURT_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "efta-court"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "efta-court"
    else:
        p = Path.home() / ".cache" / "efta-court"
    p.mkdir(parents=True, exist_ok=True)
    # 1.x (the WordPress site) kept index.json and per-case raw.html/meta.json;
    # none of it matches the new site, so it is removed once.
    if (p / "index.json").exists():
        (p / "index.json").unlink()
        shutil.rmtree(p / "cases", ignore_errors=True)
    return p


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def _write_bytes(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _has_content(p: Path) -> bool:
    try:
        return p.stat().st_size > 0
    except OSError:
        return False


# ---------------------------------------------------------------------------
# HTTP


def _request(url: str, *, accept: str = "application/json", timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in (502, 503, 504) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == 2:
                raise e if isinstance(e, urllib.error.URLError) else urllib.error.URLError(e) from e
        time.sleep(2)
    raise AssertionError


def fetch_json(url: str) -> Any:
    return json.loads(_request(url))


_CONFIG_RE = re.compile(r"EFTA_API_URL\s*=\s*[\"']([^\"']+)[\"']")


def api_base_from_config(js: str) -> str | None:
    m = _CONFIG_RE.search(js)
    return m.group(1).rstrip("/") if m else None


def discover_api() -> str:
    """The API address the site itself uses (config.js is rewritten at each
    deploy), else the known one."""
    try:
        js = _request(f"{SITE}/config.js", accept="*/*", timeout=20).decode("utf-8", "replace")
        return api_base_from_config(js) or DEFAULT_API
    except (urllib.error.URLError, OSError):
        return DEFAULT_API


def storage_url(file_url: str, api: str) -> str:
    """Document files are always fetched from the API host's /storage path
    (maintainer's rule), whatever host the record names (the records say
    efta_back.on-forge.com)."""
    origin = re.sub(r"/api/?$", "", api)
    path = urllib.parse.urlsplit(file_url).path
    if not path.startswith("/storage/"):
        path = "/storage/imports/" + path.rsplit("/", 1)[-1]
    return origin + path


# ---------------------------------------------------------------------------
# Data: all collections, cached for an hour


def _slim(name: str, rows: Any) -> Any:
    """Drop what the skill never reads (event page modules, page images)."""
    if name == "events" and isinstance(rows, list):
        return [{k: v for k, v in e.items() if k not in ("modules", "image")} for e in rows]
    return rows


def load_data(refresh: bool = False) -> dict:
    p = cache_dir() / "data.json"
    old = None
    if _has_content(p):
        try:
            old = json.loads(_read(p))
        except json.JSONDecodeError:
            old = None
    if old and not refresh and time.time() - old.get("fetched_at", 0) < DATA_TTL:
        return old
    api = discover_api()
    try:
        with ThreadPoolExecutor(len(COLLECTIONS)) as ex:
            rows = list(ex.map(lambda n: fetch_json(f"{api}/{n}"), COLLECTIONS))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        if old:
            age = (time.time() - old.get("fetched_at", 0)) / 3600
            print(f"[warn] could not refresh from {api} ({e}); using the cached data from {age:.1f} h ago.",
                  file=sys.stderr)
            return old
        if isinstance(e, urllib.error.HTTPError) and e.code in (403, 405, 429, 503):
            raise SystemExit(f"{api} answered HTTP {e.code}. This source may be blocked from here.")
        raise SystemExit(f"Could not reach the EFTA Court API at {api}: {e}")
    data = {"fetched_at": time.time(), "api": api}
    data.update({n: _slim(n, r) for n, r in zip(COLLECTIONS, rows)})
    correct_dates(data)
    _write(p, json.dumps(data, ensure_ascii=False))
    return data


# A judgment opens with its date: "JUDGMENT OF THE COURT 29 October 2008",
# "ADVISORY OPINION OF THE COURT 27 June 1997*" (until 1999).
_FIRST_PAGE_RE = re.compile(r"\W{0,3}(?:JUDGMENT|ADVISORY OPINION) OF THE COURT\s*(?:\([\w ]+\)\s*)?(\d{1,2}\s+[A-Za-z]+\s+\d{4})")
_FIRST_PAGE_QUERIES = ('"judgment of the court"', '"advisory opinion of the court"')


def correct_dates(data: dict) -> None:
    """The site's judgmentDate is typed by hand and sometimes wrong (E-6/96,
    E-3/08, E-4/97, E-5/05 to E-9/05, December 2026). The server's snippet for
    "judgment of the court" is the first page of the judgment, so all dates
    are checked with some 15 small requests and no download; what was read is
    kept, and later refreshes ask only for new judgments. The site's own date
    moves to `siteJudgmentDate`."""
    p = cache_dir() / "judgment-dates.json"
    try:
        read = json.loads(_read(p)) if _has_content(p) else {}
    except json.JSONDecodeError:
        read = {}
    best = {}
    for c in data.get("cases") or []:
        docs = [d for d in case_documents(c, data) if d["type"] == "judgment"]
        if docs and not withdrawn(c):
            best[c["id"]] = sorted(docs, key=lambda d: d["lang"] != "EN")[0]["id"]
    known = len(read)
    for q in _FIRST_PAGE_QUERIES:
        ask = sorted({i for i in best.values() if i not in read})
        for i, snip in (snippets(q, ask, data["api"]) if ask else {}).items():
            if (m := _FIRST_PAGE_RE.match(strip_html(snip))) and (d := text_date(m.group(1))):
                read[i] = d
    if len(read) > known:
        _write(p, json.dumps(read))
    # Records whose only decision is an order: their "judgmentDate" is its date.
    kinds = {c["id"]: {d["type"] for d in case_documents(c, data)} for c in data.get("cases") or []}
    judged = {n for c in data.get("cases") or [] if "judgment" in kinds[c["id"]] for n in ref_numbers(c["ref"])}
    for c in data.get("cases") or []:
        if any(k.startswith("order") for k in kinds[c["id"]]) and not judged & set(ref_numbers(c["ref"])):
            c["orderOnly"] = True
    for c in data.get("cases") or []:
        d = read.get(best.get(c["id"], ""))
        if d and d != (c.get("judgmentDate") or ""):
            c["siteJudgmentDate"], c["judgmentDate"] = c.get("judgmentDate") or "", d


# ---------------------------------------------------------------------------
# Case numbers

_CASE_RE = re.compile(r"e?\s*-?\s*0*(\d+)\s*[-/_\s]\s*0*(\d+)", re.IGNORECASE)
# Compact form with no separator at all: E0825, E1415 -> number + 2-digit year
_COMPACT_RE = re.compile(r"^\s*e?\s*-?\s*(\d{1,2})(\d{2})\s*$", re.IGNORECASE)
_REF_NUM_RE = re.compile(r"E-0*(\d+)/(\d{2,4})", re.IGNORECASE)


def full_year(yy: int) -> int:
    """Map a 2-digit case year to a 4-digit year (94–99 -> 1990s)."""
    if yy >= 100:
        return yy
    return 1900 + yy if yy >= FIRST_YEAR % 100 else 2000 + yy


def normalise(case: str) -> str:
    """'E-08/26', 'e14-15', '14/15', 'E0825' -> canonical 'E-N/YY'."""
    m = _CASE_RE.search(case) or _COMPACT_RE.match(case)
    if not m:
        raise ValueError(f"Cannot parse case number: {case!r}")
    return f"E-{int(m.group(1))}/{int(m.group(2)) % 100:02d}"


def ref_numbers(ref: str) -> list[str]:
    """Every case number in a record's ref, canonical: 'Joined Cases E-31/24
    and E-32/24' -> ['E-31/24', 'E-32/24']; 'E-9/04 COSTS' -> ['E-9/04']."""
    out: list[str] = []
    for m in _REF_NUM_RE.finditer(ref or ""):
        c = f"E-{int(m.group(1))}/{int(m.group(2)) % 100:02d}"
        if c not in out:
            out.append(c)
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().casefold()


def case_year(rec: dict) -> int:
    nums = ref_numbers(rec.get("ref", ""))
    if nums:
        return full_year(int(nums[0].split("/")[1]))
    return int((rec.get("dateSubmitted") or "0")[:4] or 0)


def _sort_key(rec: dict):
    nums = ref_numbers(rec.get("ref", ""))
    n = int(nums[0][2:].split("/")[0]) if nums else 0
    return (-case_year(rec), -n, len(rec.get("ref", "")))


# ---------------------------------------------------------------------------
# Derived case fields


def procedure_code(rec: dict) -> str:
    """AO / INF / DA. The API's `type` says "Direct Action" for infringement
    actions too, so infringement is read from the procedure and the parties."""
    proc = (rec.get("procedure") or "").lower()
    parties = (rec.get("parties") or "").lower().strip()
    if rec.get("type") == "Advisory Opinion" or "advisory" in proc:
        return "AO"
    # E-2/13, an action against ESA, is "Infringement Proceedings" on the site.
    if parties.endswith("v efta surveillance authority"):
        return "DA"
    if "infringement" in proc or parties.startswith("efta surveillance authority v"):
        return "INF"
    if rec.get("type") == "Direct Action" or "annulment" in proc or "failure to act" in proc:
        return "DA"
    return ""


# Fallback for an AO's country when the site leaves `source` empty: words in
# the referring court's name (or the keywords/description) that only one
# State uses. Generic court terms, not a list of courts: every Norwegian
# district court is a "tingrett", every court of appeal a "lagmannsrett".
_COURT_KEYS = (
    ("NO", ("norway", "norwegian", "norges", "høyesterett", "lagmannsrett", "tingrett", "trygderett",
            "arbeidsrett", "jordskifterett", "oslo")),
    ("IS", ("iceland", "icelandic", "hæstiréttur", "landsréttur", "héraðsdóm", "félagsdóm", "reykjav")),
    ("LI", ("liechtenstein", "fürstlich", "vaduz")),
)
# "Request for an Advisory Opinion from the EFTA Court by the Haugaland and
# Sunnhordland District Court (Haugaland og Sunnhordland Tingrett) in the case …"
_REFERRING_RE = re.compile(r"Advisory Opinion from the EFTA Court by (?:the )?(.+?)(?:,? received| in the case|$)",
                           re.IGNORECASE | re.MULTILINE)


def _about_text(rec: dict) -> str:
    return f"{rec.get('keywords') or ''}\n{strip_html(rec.get('description') or '')}"


def referring_court(rec: dict) -> str:
    """The referring court; new cases have it only in the keywords or the
    description."""
    if rec.get("referringCourt") or rec.get("type") != "Advisory Opinion":
        return rec.get("referringCourt") or ""
    m = _REFERRING_RE.search(_about_text(rec))
    return m.group(1).strip(" ,.") if m else ""


def case_language(rec: dict, data: dict) -> tuple[str, str]:
    """(language of the case, note). The site's field defaults to English for
    many older advisory opinions (E-1/99, E-3/06 and E-4/09 say English; their
    judgments say Norwegian, Norwegian, German). A non-English version of the
    request, judgment or hearing report shows the real language; with only
    English documents and no request, the field is passed on as unverified."""
    lang = rec.get("language") or ""
    if rec.get("type") != "Advisory Opinion":
        return lang, ""
    by_id = {d["id"]: d for d in data.get("downloads", [])}
    docs = [by_id[i] for i in rec.get("documents") or [] if i in by_id]
    others = {d.get("language") for d in docs
              if d.get("docType") in ("Request for an Advisory Opinion", "Judgment", "Report for the Hearing")
              and d.get("language") not in (None, "", "English")}
    if len(others) == 1:
        found = others.pop()
        if lang == "English" and case_year(rec) >= 2015 and not any(
                d.get("docType") == "Request for an Advisory Opinion" and d.get("language") == found for d in docs):
            # E-18/24: a request in English, and a translated judgment
            return lang, f"as the site says; the judgment also exists in {found}: check 'Language of the request' at its top"
        return found, "" if found == lang else f"from the document versions; the site says {lang or 'nothing'}"
    if lang == "English" and not any(d.get("docType") == "Request for an Advisory Opinion" for d in docs):
        return lang, "as the site says, unverified: check 'Language of the request' at the top of the judgment"
    return lang, ""


def country_code(rec: dict) -> str:
    """The EFTA State concerned: the referring court's country for AOs, else
    the State named in the parties (only when one is clearly named)."""
    if rec.get("source") in COUNTRIES:
        return COUNTRIES[rec["source"]]
    if rec.get("type") == "Advisory Opinion":
        # Some AOs have no source or referring court; the keywords or the
        # description name it.
        text = f"{rec.get('referringCourt') or ''} {_about_text(rec)}".lower()
        for code, keys in _COURT_KEYS:
            if any(k in text for k in keys):
                return code
    p = (rec.get("parties") or "").lower()
    hits = [c for k, c in (("norway", "NO"), ("norwegian", "NO"), ("iceland", "IS"),
                           ("icelandic", "IS"), ("liechtenstein", "LI")) if k in p]
    return hits[0] if len(set(hits)) == 1 else ""


def case_page(rec: dict) -> str:
    """The public page for a case: the only link the skill gives to users."""
    return f"{SITE}/cases/{rec['id']}"


ENDED_WITHOUT_JUDGMENT = ("withdrawal", "discontinuance of proceedings")
# A diary entry that ends the case without a judgment. E-13/26 (withdrawn
# 23 Nov 2026) has no procedure, a judgmentDate that is the date of the
# President's order, and only this diary line to show it.
_WITHDRAWN_RE = re.compile(r"^\s*withdrawal of (?:a |an |the )?(?:request|action|case|application initiating)"
                           r"|\b(?:removed|removal) from the register\b"
                           r"|\b(?:request for an advisory opinion|the action|the case) (?:has been|was|is) withdrawn\b",
                           re.I)


def diary(rec: dict) -> list[dict]:
    """The diary, exact duplicates (same date and text) removed: the site
    repeats some lines (E-4/12 and E-5/12, 'Service of the application …')."""
    out, seen = [], set()
    for e in rec.get("diary") or []:
        key = (e.get("date") or "", _squash(strip_html(e.get("description") or "")))
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


def withdrawn(rec: dict) -> bool:
    if (rec.get("procedure") or "").lower() in ENDED_WITHOUT_JUDGMENT:
        return True
    return any(_WITHDRAWN_RE.search(strip_html(e.get("description") or "")) for e in rec.get("diary") or [])


def status_label(rec: dict) -> str:
    """The site says Decided for withdrawn cases too."""
    if withdrawn(rec):
        return "Withdrawn"
    return rec.get("status") or ""


_GENERIC_COURT_WORDS = {"the", "of", "court", "appeal", "appeals", "district", "supreme", "for", "and", "city",
                        "county", "princely"}


def _court_words(s: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w+", fold(s).casefold()) if w not in _GENERIC_COURT_WORDS and len(w) > 2}


def court_mismatch(rec: dict) -> str:
    """The court the description names, when it differs from the
    referring-court field (the site gives Borgarting lagmannsrett for E-16/20,
    referred by Oslo tingrett, and E-17/20, by Héraðsdómur Reykjavíkur).
    A description may name several requests (E-1/08, joined with cases
    referred by Borgarting, names that court first and Oslo tingrett, its
    own, second): any named court that matches the field is enough. Joined
    records and placeholder fields ('Other District Courts') are not
    compared."""
    field = rec.get("referringCourt") or ""
    if not field or field.lower().startswith("other") or len(ref_numbers(rec.get("ref", ""))) > 1:
        return ""
    named = [re.split(r"\s+(?:dated|by decisions?|received)\b", m.group(1))[0].strip(" ,.")
             for m in _REFERRING_RE.finditer(_about_text(rec))]
    if not named or any(_court_words(field) & _court_words(n) for n in named):
        return ""
    return named[0]


def joined_judgments(cases: list[dict]) -> dict[str, tuple[str, str]]:
    """case number -> (judgment date, joined ref) for the components of joined
    cases, whose own records carry no judgment date."""
    out: dict[str, tuple[str, str]] = {}
    for c in cases:
        nums = ref_numbers(c["ref"])
        if len(nums) > 1 and c.get("judgmentDate"):
            for n in nums:
                out.setdefault(n, (c["judgmentDate"], c["ref"]))
    return out


def strip_html(s: str) -> str:
    """Metadata HTML -> plain text, one paragraph per line."""
    s = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", s or "", flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES)
    return "\n".join(x for x in (re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")) if x)


# ---------------------------------------------------------------------------
# Documents: three buckets, never mixed
#
# case  = listed in some case's `documents` (press releases dropped), plus the
#         written observations linked from case diaries
# text  = listed by a /procedures page or the e-EFTACourt page
# other = everything else (press) — never shown


def _lang_code(name: str | None) -> str:
    return LANGS.get(name or "", (name or "")[:2].upper())


def partition(data: dict) -> dict[str, str]:
    """doc id -> 'case' | 'text' for every document the skill shows."""
    by_id = {d["id"]: d for d in data.get("downloads", [])}
    out: dict[str, str] = {}
    for c in data.get("cases", []):
        for i in c.get("documents") or []:
            if i in by_id and by_id[i].get("docType") in DOC_TYPES:
                out[i] = "case"
    for p in data.get("procedures", []):
        for i in p.get("documents") or []:
            out.setdefault(i, "text")
    for e in data.get("eeftacourt", []):
        if e.get("document"):
            out.setdefault(e["document"], "text")
    return out


def _obs_id(url: str) -> str:
    return "obs-" + hashlib.md5(url.encode()).hexdigest()[:10]


def case_documents(rec: dict, data: dict) -> list[dict]:
    """The documents of one case record, in the API's order, then the
    written observations from the diary."""
    by_id = {d["id"]: d for d in data.get("downloads", [])}
    docs = []
    for i in rec.get("documents") or []:
        d = by_id.get(i)
        if not d or d.get("docType") not in DOC_TYPES:
            continue
        docs.append({"id": i, "type": DOC_TYPES[d["docType"]], "type_label": d["docType"],
                     "lang": _lang_code(d.get("language")), "date": d.get("date") or "",
                     "title": d.get("title") or "", "file": d.get("file") or "",
                     "record": rec["ref"], "record_id": rec["id"]})
    for e in rec.get("diary") or []:
        for o in e.get("docs") or []:
            if not isinstance(o, dict) or not o.get("url"):
                continue
            party = o.get("label", "")
            if re.fullmatch(r"(?i)\s*written observations?\s*", party):  # E-1/21: the diary line has the name
                party = next(iter(observers({"diary": [e]})), "") or party
            docs.append({"id": _obs_id(o["url"]), "type": "observations", "type_label": "Written observations",
                         "lang": "", "date": e.get("date") or "", "title": f"Written observations: {party}",
                         "party": party, "file": o["url"],
                         "record": rec["ref"], "record_id": rec["id"]})
    return docs


# ---------------------------------------------------------------------------
# Resolving a case


def resolve(query: str, data: dict) -> dict:
    """-> {'main': record, 'joined': [records], 'related': [records]}.

    An exact ref ('E-9/04 COSTS', 'Joined Cases E-31/24 and E-32/24') picks
    that record. A case number picks its own record; joined-case records
    that include it come along (the judgment of joined cases is only on the
    joined record), and COSTS / INT / revision records are named as related.
    """
    cases = data.get("cases", [])
    q = _squash(query)
    exact = [c for c in cases if _squash(c["ref"]) == q and not re.fullmatch(r"E-\d+/\d\d", c["ref"])]
    if exact:
        return {"main": exact[0], "joined": [], "related": []}
    canon = normalise(query)
    own = [c for c in cases if c["ref"] == canon]
    joined = [c for c in cases if len(ref_numbers(c["ref"])) > 1 and canon in ref_numbers(c["ref"])]
    related = [c for c in cases if c["ref"] != canon and ref_numbers(c["ref"]) == [canon]]
    if own:
        return {"main": own[0], "joined": joined, "related": related}
    if joined:
        return {"main": joined[0], "joined": joined[1:], "related": related}
    if related:
        return {"main": related[0], "joined": [], "related": related[1:]}
    raise SystemExit(f"No EFTA Court case {canon}. Check the number; `list` shows what exists.")


def documents_for(res: dict, data: dict) -> list[dict]:
    """The case's documents, then the joined records' ones; a file the joined
    record carries too (a component's notification) is listed once."""
    docs, seen = [], set()
    for rec in [res["main"]] + res["joined"]:
        for d in case_documents(rec, data):
            path = urllib.parse.urlsplit(d["file"]).path
            if path not in seen:
                seen.add(path)
                docs.append(d)
    for n, d in enumerate(docs, 1):
        d["n"] = n
    return docs


# ---------------------------------------------------------------------------
# Output


def judgment_date_from_text(rec: dict, data: dict) -> tuple[str, str]:
    """(date, note) for a decided case whose record has no judgmentDate
    (E-3/12: none, and its document records say 2013-04-09, the upload
    date). The server's snippet for "judgment of the court" in the judgment
    shows its first page ("JUDGMENT OF THE COURT 20 March 2013"): one
    request, no download. Else the judgment document's date, marked."""
    jdocs = [d for d in case_documents(rec, data) if d["type"] == "judgment"]
    if not jdocs:
        return "", ""
    best = sorted(jdocs, key=lambda d: d["lang"] != "EN")[0]
    snip = snippets('"judgment of the court"', [best["id"]], data["api"]).get(best["id"], "")
    m = re.search(r"JUDGMENT OF THE COURT\s*(?:\(\w+\)\s*)?(\d{1,2}\s+\w+\s+\d{4})", snip, re.I)
    found = text_date(m.group(1)) if m else ""
    if found:
        return found, "from the judgment's first page; the site's record has no date"
    if best["date"]:
        return best["date"], "date of the document record, unverified: check the judgment's first page"
    return "", ""


def side_record_note(rec: dict, data: dict) -> str:
    """A COSTS / INT / revision record lodged before its main case's judgment
    is suspect (E-2/12 INT: lodged 2012-10-11 on the site, before the
    judgment of 11 December 2012; the order says 11 October 2013)."""
    nums = ref_numbers(rec.get("ref", ""))
    if len(nums) != 1 or rec["ref"] == nums[0]:
        return ""
    main = next((c for c in data["cases"] if c["ref"] == nums[0]), None)
    lodged, mj = rec.get("dateSubmitted") or "", (main or {}).get("judgmentDate") or ""
    if lodged and mj and lodged < mj:
        return f"date unverified: check the document; this is before the judgment in {nums[0]} of {mj}"
    own = rec.get("judgmentDate") or ""
    if lodged and own and lodged > own:
        return f"date unverified: check the document; this is after the decision of {own}"
    return ""


def case_summary(rec: dict, data: dict, lookup: bool = False) -> dict:
    """`lookup`: a decided case with no judgment date anywhere in the data
    may cost one server search (`case` only, never `list`)."""
    lang, lang_note = case_language(rec, data)
    jdate, jref, jnote = rec.get("judgmentDate") or "", "", ""
    if not jdate:
        jdate, jref = next((joined_judgments(data["cases"]).get(n, ("", "")) for n in ref_numbers(rec["ref"])[:1]),
                           ("", ""))
    if "siteJudgmentDate" in rec:
        jnote = "from the judgment's first page; the site's record " + (
            f"says {rec['siteJudgmentDate']}, which is wrong" if rec["siteJudgmentDate"] else "has no date")
    is_withdrawn = withdrawn(rec)
    if not jdate and lookup and rec.get("status") == "Decided" and not is_withdrawn:
        try:
            jdate, jnote = judgment_date_from_text(rec, data)
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            pass
    # A withdrawn case's "judgment date" is the date of the order ending it.
    order_date = jdate if is_withdrawn or rec.get("orderOnly") else ""
    if order_date:
        jdate = jref = ""
    keywords = strip_html(rec.get("keywords") or "")
    description = strip_html(rec.get("description") or "")
    return {
        "ref": rec["ref"], "parties": rec.get("parties") or "", "status": status_label(rec),
        "site_status": rec.get("status") or "",
        "procedure_code": procedure_code(rec), "type": rec.get("type") or "",
        "procedure": rec.get("procedure") or "", "country": country_code(rec),
        "referring_court": referring_court(rec), "court_mismatch": court_mismatch(rec),
        "language_of_case": lang, "language_note": lang_note,
        "subject_matter": rec.get("subjectMatter") or [],
        # ESA actions repeat the description as their keywords.
        "keywords": "" if keywords and _squash(keywords) in _squash(description) else keywords,
        "description": description,
        "date_submitted": rec.get("dateSubmitted") or "", "date_note": side_record_note(rec, data),
        "hearing_date": rec.get("hearingDate") or "",
        "judgment_date": jdate, "judgment_on": jref, "judgment_note": jnote, "order_date": order_date,
        "published_in": rec.get("publishedIn") or "",
        "case_page": case_page(rec),
        "diary": [{"date": e.get("date") or "", "event": strip_html(e.get("description") or "")}
                  for e in diary(rec)],
    }


def format_documents(docs: list[dict]) -> str:
    lines = []
    for d in docs:
        extra = f"  [{d['record']}]" if d.get("joined_from") else ""
        lines.append(f"  {d['n']:>2}. {d['type']:<16} {d['lang'] or '--':<3} {d['date'] or '':<10}  {d['title']}{extra}")
    return "\n".join(lines) or "  (no documents)"


def print_case(res: dict, data: dict) -> None:
    s = case_summary(res["main"], data, lookup=True)
    docs = documents_for(res, data)
    for d in docs:
        d["joined_from"] = d["record_id"] != res["main"]["id"]
    print(f"{s['ref']}  {s['parties']}")
    site = f" (site says {s['site_status']})" if s["site_status"] and s["site_status"] != s["status"] else ""
    print(f"  Status: {s['status']}{site}   Procedure: {s['procedure_code'] or '?'} ({s['procedure'] or s['type']})"
          + (f"   Country: {s['country']}" if s["country"] else ""))
    if s["referring_court"]:
        print(f"  Referring court: {s['referring_court']}")
    if s["court_mismatch"]:
        print(f"  [warn] the case description names another court: {s['court_mismatch']}. "
              "The site's field may be wrong; check the request.")
    if s["language_of_case"]:
        print(f"  Language of the case: {s['language_of_case']}"
              + (f" ({s['language_note']})" if s["language_note"] else ""))
    if s["date_submitted"]:
        print(f"  Lodged: {s['date_submitted']}" + (f" ({s['date_note']})" if s["date_note"] else ""))
    if s["hearing_date"]:
        print(f"  Hearing: {s['hearing_date']}")
    if s["judgment_date"]:
        note = f"on {s['judgment_on']}" if s["judgment_on"] else s["judgment_note"]
        print(f"  Judgment: {s['judgment_date']}" + (f" ({note})" if note else ""))
    if s["order_date"]:
        print(f"  Order ending the case: {s['order_date']}" + (" (there is no judgment: cite it as an order)" if s["status"] != "Withdrawn" else ""))
    if s["status"] == "Withdrawn":
        print("  Ended without a judgment (withdrawn or discontinued); see the order in the documents.")
    if s["subject_matter"]:
        print(f"  Subject matter: {', '.join(s['subject_matter'])}")
    if s["keywords"]:
        print(f"  Keywords: {s['keywords']}")
    if s["published_in"]:
        print(f"  Published in: {s['published_in']} (no volume/page in the data)")
    print(f"  Case page: {s['case_page']}")
    for j in res["joined"]:
        print(f"  Joined: {j['ref']} — page {case_page(j)}")
    for r in res["related"]:
        print(f"  Related record: {r['ref']} (pass this ref to see it)")
    if s["description"]:
        print("\nAbout:\n  " + s["description"].replace("\n", "\n  "))
    if s["diary"]:
        print("\nDiary (exact duplicate lines removed):" if len(s["diary"]) < len(res["main"].get("diary") or [])
              else "\nDiary:")
        for e in s["diary"]:
            print(f"  {e['date']}  {e['event']}")
    print("\nDocuments (get with --doc N or --type T [--lang L]):")
    print(format_documents(docs))


# ---------------------------------------------------------------------------
# Download + text extraction

# How a cached .txt was made; a .txt made another way is extracted again.
# pdftotext (poppler) first: on the 1990s judgments pypdf splits words at
# irregular letter spacing ("statut ory", "intr a-EEA"). -raw keeps the PDF's
# lines and hyphens as printed.
EXTRACT_METHOD = "pdftotext -raw"


def extract_pdf_text(pdf: Path) -> tuple[str | None, str]:
    if shutil.which("pdftotext"):
        out = pdf.with_suffix(f".txt.{os.getpid()}.tmp")
        subprocess.run(["pdftotext", "-raw", "-enc", "UTF-8", str(pdf), str(out)], check=False,
                       stderr=subprocess.DEVNULL)
        text = _read(out) if _has_content(out) else ""
        out.unlink(missing_ok=True)
        if text.strip():
            return text, EXTRACT_METHOD
        if text:  # only page breaks: a scan, which pypdf cannot read either
            return None, ""
    try:
        from pypdf import PdfReader  # type: ignore
    except ModuleNotFoundError:
        return None, ""
    try:
        reader = PdfReader(str(pdf))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        return (text, "pypdf") if text.strip() else (None, "")
    except Exception as e:  # corrupt / encrypted PDF
        print(f"[pdf] pypdf failed on {pdf.name}: {e}", file=sys.stderr)
        return None, ""


# A brake on bulk downloads (maintainer, 2026-11-02): a session once fetched
# every PDF on the site to work round a search miss. More than BULK_LIMIT
# downloads within BULK_WINDOW stops with a message telling Claude to ask the
# user; `get --bulk` goes on, BULK_PAUSE seconds apart.
BULK_LIMIT = 60
BULK_WINDOW = 3600
BULK_PAUSE = 2.0


def download_brake(bulk: bool) -> None:
    """Log one download; refuse it when the last hour already holds BULK_LIMIT
    and the user has not approved a bulk run."""
    log = cache_dir() / "downloads.log"
    now = time.time()
    try:
        recent = [float(t) for t in _read(log).split() if now - float(t) < BULK_WINDOW]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= BULK_LIMIT:
        if not bulk:
            raise SystemExit(
                f"STOPPED: {len(recent)} PDFs downloaded from eftacourt.int in the last hour. More is a bulk "
                "download. Ask the user before going on: say how many documents you would fetch and why "
                "(a search alone may answer it), and warn that this loads the Court's server and could get "
                "the connection blocked or blacklisted. If the user agrees, or asked for exactly these "
                "documents (e.g. a kildesjekk), rerun with `get … --bulk`.")
        time.sleep(BULK_PAUSE)
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]))


def fetch_document(file_url: str, stem: Path, api: str, bulk: bool = False) -> tuple[Path, Path | None]:
    """Download (if the cached copy is from another file) and extract.
    The sidecar <stem>.json records the source file and extraction method."""
    pdf, txt, side = stem.with_suffix(".pdf"), stem.with_suffix(".txt"), stem.with_suffix(".json")
    url = storage_url(file_url, api)
    meta = {}
    if _has_content(side):
        try:
            meta = json.loads(_read(side))
        except json.JSONDecodeError:
            meta = {}
    if meta.get("file") != urllib.parse.urlsplit(url).path or not _has_content(pdf):
        download_brake(bulk)
        try:
            data = _request(url, accept="application/pdf,*/*", timeout=180)
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Download failed: HTTP {e.code} for {url}")
        if not data.startswith(b"%PDF"):
            if b"<html" in data[:2000].lower():
                raise SystemExit("The Court's site has a broken file for this document (a web page instead of the PDF). This is not a "
                                 "block: try another language version or document, and give the user the case page.")
            raise SystemExit("The Court's site did not return a PDF for this document. Give the user the case page.")
        _write_bytes(pdf, data)
        meta = {"file": urllib.parse.urlsplit(url).path}
    if _has_content(txt) and not _read(txt).strip():
        txt.unlink()  # left by a version that took a scan's page breaks for text
    if not _has_content(txt) or meta.get("method") != EXTRACT_METHOD:
        text, method = extract_pdf_text(pdf)
        if text:
            _write(txt, text)
            meta["method"] = method
        elif not _has_content(txt):
            txt = None
    _write(side, json.dumps(meta))
    return pdf, txt


def _key(ref: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", ref).strip("-")


def doc_stem(docs: list[dict], d: dict) -> str:
    """'judgment-EN'; a second document of the same type and language gets
    its date, else its list number; observations are named by party."""
    if d["type"] == "observations":
        def name(x: dict) -> str:
            return re.sub(r"[^A-Za-z0-9]+", "-", x.get("party", "")).strip("-")[:40]
        twin = sum(x["type"] == "observations" and name(x) == name(d) for x in docs) > 1
        return "observations-" + (f"{name(d)}-{d['n']}" if name(d) and twin else name(d) or str(d["n"]))
    base = f"{d['type']}-{d['lang'] or 'XX'}"
    same = [x for x in docs if x["type"] == d["type"] and x["lang"] == d["lang"]]
    if len(same) == 1:
        return base
    if d["date"] and sum(x["date"] == d["date"] for x in same) == 1:
        return f"{d['type']}-{d['date']}-{d['lang'] or 'XX'}"
    return f"{base}-{d['n']}"


def norm_type(t: str) -> str:
    t = re.sub(r"[\s_]+", "-", t.strip().lower())
    return TYPE_ALIASES.get(t, t)


def choose_doc(docs: list[dict], doc_type: str, lang: str, party: str | None = None) -> dict | None:
    """The document of this type in `lang` (else EN, else any, with a note).
    'order' matches both kinds of order; --party narrows observations."""
    want = norm_type(doc_type)
    cands = [d for d in docs if d["type"] == want or (want == "order" and d["type"].startswith("order-"))]
    if party:
        cands = [d for d in cands if party.casefold() in d.get("party", d["title"]).casefold()]
    if not cands:
        return None
    if want == "observations":
        if len(cands) > 1:
            print(f"[note] {len(cands)} sets of observations match; using the first. "
                  "Narrow with --party NAME or pick with --doc N.", file=sys.stderr)
        return cands[0]
    lang = lang.upper()
    # The case's own documents first (documents_for lists them first): the
    # joined record E-13/22 and E-1/23 holds the other case's request too.
    own = [d for d in cands if d["record_id"] == docs[0]["record_id"]] if docs else []
    if own and any(d["lang"] in (lang, "EN") for d in own):
        cands = own
    elif cands and docs and cands[0]["record_id"] != docs[0]["record_id"] and len(cands) > 1:
        print("[note] these stand under the joined case and may belong to the other one: check the case number in the title.", file=sys.stderr)
    for L in (lang, "EN"):
        same = [d for d in cands if d["lang"] == L]
        if same:
            if len(same) > 1:
                print(f"[note] {len(same)} {want!r} documents in {L}; using the last "
                      "(see the list without --type, and pick another with --doc N).", file=sys.stderr)
            if L != lang:
                print(f"[note] no {lang} version of {want!r}; using {L} "
                      f"(available: {', '.join(sorted({d['lang'] for d in cands if d['lang']}))}).", file=sys.stderr)
            return same[-1]
    print(f"[note] no {lang} or EN version of {want!r}; using {cands[0]['lang'] or '?'}.", file=sys.stderr)
    return cands[0]


# ---------------------------------------------------------------------------
# Server search


def server_search(q: str, api: str, lang: str | None = None) -> list[str]:
    url = f"{api}/search/documents?q={urllib.parse.quote(q)}"
    if lang:
        url += f"&lang={urllib.parse.quote(lang.upper())}"
    ids = fetch_json(url)
    return ids if isinstance(ids, list) else []


def snippets(q: str, ids: list[str], api: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for i in range(0, len(ids), SNIPPET_BATCH):
        batch = ids[i:i + SNIPPET_BATCH]
        url = f"{api}/search/snippets?q={urllib.parse.quote(q)}&ids={','.join(batch)}"
        try:
            for s in fetch_json(url) or []:
                out[s["id"]] = re.sub(r"\s+", " ", s.get("snippet") or "").strip()
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            pass
    return out


def cap_warning(ids: list[str]) -> None:
    if len(ids) >= SEARCH_CAP:
        print(f"[warn] the server stops at {SEARCH_CAP} matching documents; results are incomplete. "
              "Narrow the query (a \"phrase\", more words, --lang).", file=sys.stderr)


_TERM_RE = re.compile(r'"([^"]+)"|(\S+)')


def meta_match(text: str, q: str) -> bool:
    """Local match with the server's rules: whole words, all terms,
    "phrases", prefix*."""
    t = fold(text).casefold()
    for phrase, word in _TERM_RE.findall(q):
        term = (phrase or word).casefold()
        if term.endswith("*"):
            pat = r"(?<!\w)" + re.escape(term[:-1])
        else:
            pat = r"(?<!\w)" + r"\s+".join(map(re.escape, term.split())) + r"(?!\w)"
        if not re.search(pat, t):
            return False
    return True


# ---------------------------------------------------------------------------
# Filters


_OBS_RE = re.compile(r"\s*written observations (?:\w+ )*?(?:received |lodged )?from (?P<a>.+)"
                     r"|\s*(?P<b>(?:the )?(?:Go\w+ment|European|EFTA|ESA|Kingdom|Principality)\b.{0,80}?)\s+[-\u2013]\s+written observations", re.I)
_STATE_PREFIX = re.compile(r"^(?:the )?(?:government of |kingdom of |principality of |republic of )*(?:the )?", re.I)


def observers(rec: dict) -> list[str]:
    """Who submitted written observations, from the diary ("Written
    observations received from the Government of Norway")."""
    out = []
    for e in diary(rec):
        m = _OBS_RE.match(strip_html(e.get("description") or ""))
        if m:
            out.append(re.sub(r"(?i)\bGor?vernment\b", "Government", (m["a"] or m["b"])).replace("Auhtority", "Authority").strip(" ."))
    return out


def observer_match(name: str, want: str) -> bool:
    """'Liechtenstein' matches 'the Government of Liechtenstein' but not
    'the University of Liechtenstein'."""
    core = _STATE_PREFIX.sub("", name).casefold()
    w = _STATE_PREFIX.sub("", want).casefold()
    return core == w or core.startswith(w + " ") or core.startswith(w + ",") or name.casefold() == want.casefold()


def _filter(data: dict, a: argparse.Namespace) -> list[dict]:
    out = []
    for c in data["cases"]:
        y = case_year(c)
        if getattr(a, "year", None) and y != full_year(a.year):
            continue
        if getattr(a, "since", None) and y < full_year(a.since):
            continue
        if getattr(a, "until", None) and y > full_year(a.until):
            continue
        if getattr(a, "country", None) and country_code(c) != a.country.upper():
            continue
        if getattr(a, "procedure", None) and procedure_code(c) != a.procedure.upper():
            continue
        if getattr(a, "status", None) and status_label(c).lower() != a.status.lower():
            continue
        if getattr(a, "subject", None) and not any(a.subject.casefold() in s.casefold() for s in c.get("subjectMatter") or []):
            continue
        if getattr(a, "court", None) and a.court.casefold() not in referring_court(c).casefold():
            continue
        if getattr(a, "party", None) and a.party.casefold() not in (c.get("parties") or "").casefold():
            continue
        if getattr(a, "language", None) and a.language.casefold() not in case_language(c, data)[0].casefold():
            continue
        if getattr(a, "observer", None) and not any(observer_match(o, a.observer) for o in observers(c)):
            continue
        out.append(c)
    return sorted(out, key=_sort_key)


ROW_HEADER = f"{'case':<14} {'lodged':<10} {'judgment':<10} {'status':<9} {'pr':<3} {'st':<2}  parties  [subject matter]"


def _row(c: dict, jj: dict | None = None, court: bool = False) -> str:
    """One line per case. The judgment date of a joined case's component
    comes from the joined record. `court`: flag a referring court the
    description contradicts (list --court)."""
    j = c.get("judgmentDate") or ""
    if not j and jj:
        j = next((jj[n][0] for n in ref_numbers(c["ref"])[:1] if n in jj), "")
    if withdrawn(c):
        j = ""  # the date of the order ending the case, not a judgment
    flag_order = "  [decided by order]" if c.get("orderOnly") and j else ""
    subj = ", ".join(c.get("subjectMatter") or [])
    parties = " ".join((c.get("parties") or "").split())
    flag = f"  [court? description names {other}]" if court and (other := court_mismatch(c)) else ""
    return (f"{c['ref']:<14} {c.get('dateSubmitted') or '':<10} {j:<10} {status_label(c):<9} "
            f"{procedure_code(c) or '-':<3} {country_code(c) or '-':<2}  {parties[:90]}"
            + (f"  [{subj}]" if subj else "") + flag + flag_order)


def _state(s: str) -> str:
    """NO, IS or LI from a code or a name."""
    names = {"no": "NO", "nor": "NO", "norway": "NO", "norge": "NO", "noreg": "NO", "is": "IS", "isl": "IS", "iceland": "IS",
             "island": "IS", "li": "LI", "lie": "LI", "liechtenstein": "LI"}
    if (k := fold(s).strip().casefold()) not in names:
        raise argparse.ArgumentTypeError(f"{s!r}: give NO, IS or LI")
    return names[k]


NO_STATE = "Actions against ESA carry no State in the site's data"
OBSERVER_NOTE = ("[warn] INCOMPLETE before about 2015: the site's diaries hardly record written observations in older cases. For those, "
                 "use the EFTA Court MCP (actor_profile, find_cases) if it is installed; otherwise the first pages of the judgment or the "
                 "report for the hearing name who submitted observations.")


def _without_country(a: argparse.Namespace) -> argparse.Namespace:
    return argparse.Namespace(**{**vars(a), "country": None})


def _add_filters(p: argparse.ArgumentParser) -> None:
    p.add_argument("--year", type=int, help="year of the case number (2024 or 24)")
    p.add_argument("--since", type=int, help="case-number year from (2022 or 22)")
    p.add_argument("--until", type=int, help="case-number year up to")
    p.add_argument("--country", type=_state, metavar="NO|IS|LI", help="NO, IS or LI (referring court's State; for ESA actions the State sued)")
    p.add_argument("--procedure", choices=["AO", "INF", "DA"], type=str.upper, help="AO, INF or DA")
    p.add_argument("--status", choices=["pending", "decided", "withdrawn"], type=str.lower)
    p.add_argument("--pending", dest="status", action="store_const", const="pending")
    p.add_argument("--decided", dest="status", action="store_const", const="decided")
    p.add_argument("--subject", help="subject-matter tag, substring (see `subjects`)")
    p.add_argument("--court", help="referring court, substring (Høyesterett, Borgarting, Landsréttur …)")
    p.add_argument("--party", help="substring of the parties")
    p.add_argument("--language", help="language of the case (Norwegian, German, Icelandic …)")
    p.add_argument("--observer", help="cases where written observations came from this (Liechtenstein, European Commission …)")


# ---------------------------------------------------------------------------
# Commands: cases


def cmd_case(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    res = resolve(a.case, data)
    if a.json:
        out = case_summary(res["main"], data, lookup=True)
        out["joined"] = [{"ref": j["ref"], "case_page": case_page(j)} for j in res["joined"]]
        out["related"] = [r["ref"] for r in res["related"]]
        out["documents"] = [{k: d[k] for k in ("n", "type", "lang", "date", "title", "record")}
                            for d in documents_for(res, data)]
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print_case(res, data)


def cmd_list(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    rows = _filter(data, a)
    if a.observer:
        print(OBSERVER_NOTE, file=sys.stderr)
    if a.country and (left := [c for c in _filter(data, _without_country(a)) if not country_code(c)]):
        print(f"[note] {NO_STATE}: --country left out {len(left)} case(s) that match the other filters ({', '.join(c['ref'] for c in left[:12])}"
              + (" …" if len(left) > 12 else "") + ").", file=sys.stderr)
    if a.json:
        if len(rows) > a.limit:
            print(f"[note] {a.limit} of {len(rows)} records; raise --limit.", file=sys.stderr)
        print(json.dumps([case_summary(c, data) | {"diary": None} for c in rows[:a.limit]], ensure_ascii=False, indent=1))
        return
    jj = joined_judgments(data["cases"])
    print(f"{len(rows)} case record(s){f'; showing {a.limit}' if len(rows) > a.limit else ''}.")
    print(ROW_HEADER)
    for c in rows[:a.limit]:
        print(_row(c, jj, court=bool(a.court)))


def cmd_subjects(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    counts: dict[str, int] = {}
    for c in _filter(data, a):
        for s in c.get("subjectMatter") or []:
            counts[s] = counts.get(s, 0) + 1
    for s, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        print(f"{n:>4}  {s}")


def _cases_by_doc(data: dict) -> dict[str, dict]:
    return {i: c for c in data["cases"] for i in c.get("documents") or []}


def dedupe_hits(hits: list[dict]) -> list[dict]:
    """Joined cases from the 1990s carry the same PDF on the joined record
    and on each component (E-8/94, E-9/94, 'E-8/94 and E-9/94'). Keep each
    file once, on the record with the most case numbers; a record left
    with no documents (and no match in its own details) drops out."""
    owner: dict[str, dict] = {}
    for h in hits:
        for d in h["docs"]:
            key = urllib.parse.urlsplit(d["file"]).path
            cur = owner.get(key)
            if cur is None or len(ref_numbers(h["case"]["ref"])) > len(ref_numbers(cur["case"]["ref"])):
                owner[key] = h
    out = []
    for h in hits:
        h["docs"] = [d for d in h["docs"] if owner[urllib.parse.urlsplit(d["file"]).path] is h]
        if h["docs"] or h.get("meta"):
            out.append(h)
    return out


def _other_bucket_note(ids: list[str], buckets: dict[str, str], want: str, q: str) -> None:
    other = "text" if want == "case" else "case"
    n = sum(buckets.get(i) == other for i in ids)
    if n:
        cmd = f"texts search {shlex.quote(q)}" if other == "text" else f"search {shlex.quote(q)}"
        what = "procedural texts" if other == "text" else "case documents"
        print(f"\n(also {n} hit(s) in {what}: {cmd})")


def cmd_search(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    api = data["api"]
    pool = _filter(data, _without_country(a))
    by_doc = _cases_by_doc(data)
    buckets = partition(data)
    type_want = norm_type(a.type) if a.type else None
    hits: dict[str, dict] = {}  # case id -> {"case", "meta", "docs"}
    for c in pool:
        text = " ".join([c["ref"], c.get("parties") or "", " ".join(c.get("subjectMatter") or []),
                         referring_court(c), _about_text(c)])
        if meta_match(text, a.query):
            hits[c["id"]] = {"case": c, "meta": True, "docs": []}
    ids: list[str] = []
    if not a.meta_only:
        ids = server_search(a.query, api, a.lang)
        cap_warning(ids)
        pool_ids = {c["id"] for c in pool}
        docs_by_id = {d["id"]: d for c in pool for d in case_documents(c, data)}
        for i in ids:
            if buckets.get(i) != "case" or i not in docs_by_id:
                continue
            c = by_doc.get(i)
            if not c or c["id"] not in pool_ids:
                continue
            d = docs_by_id[i]
            if type_want and not (d["type"] == type_want or (type_want == "order" and d["type"].startswith("order-"))):
                continue
            hits.setdefault(c["id"], {"case": c, "meta": False, "docs": []})["docs"].append(d)
    found = dedupe_hits(list(hits.values()))
    if type_want:
        found = [h for h in found if h["docs"]]
    if a.observer:
        print(OBSERVER_NOTE, file=sys.stderr)
    if a.country:
        if left := [h["case"] for h in found if not country_code(h["case"])]:
            print(f"[note] {NO_STATE}: --country left out {len(left)} match(es). See whether they concern the State:\n"
                  + "\n".join(f"  {c['ref']}  {(c.get('parties') or '')[:90]}" for c in sorted(left, key=_sort_key)[:20])
                  + ("\n  …" if len(left) > 20 else ""), file=sys.stderr)
        found = [h for h in found if country_code(h["case"]) == a.country]
    ordered = sorted(found, key=lambda h: _sort_key(h["case"]), reverse=a.oldest)
    shown = ordered[:a.limit]
    if a.json and len(ordered) > a.limit:
        print(f"[note] {a.limit} of {len(ordered)} cases; raise --limit.", file=sys.stderr)
    want_snip = []
    for h in shown:
        if h["docs"]:
            best = sorted(h["docs"], key=lambda d: (d["type"] != "judgment", d["lang"] != "EN"))[0]
            h["best"] = best
            want_snip.append(best["id"])
    snip = snippets(a.query, want_snip, api) if want_snip else {}
    if a.json:
        print(json.dumps([{"ref": h["case"]["ref"], "parties": h["case"].get("parties"),
                           "case_page": case_page(h["case"]), "metadata_match": h["meta"],
                           "documents": [f"{d['type']} {d['lang']}".strip() for d in h["docs"]],
                           "snippet": snip.get(h.get("best", {}).get("id", ""), "")} for h in shown],
                         ensure_ascii=False, indent=1))
        return
    n_docs = sum(len(h["docs"]) for h in found)
    print(f"{len(ordered)} case(s) match{f'; showing {a.limit}' if len(ordered) > a.limit else ''}"
          f"{'' if a.meta_only else f' ({n_docs} matching case document(s))'}.")
    jj = joined_judgments(data["cases"])
    print(ROW_HEADER)
    for h in shown:
        print("\n" + _row(h["case"], jj))
        where = (["case details"] if h["meta"] else []) + sorted({f"{d['type']} {d['lang']}".strip() for d in h["docs"]})
        print(f"    matches in: {', '.join(where)}")
        s = snip.get(h.get("best", {}).get("id", ""))
        if s:
            print(f"    {h['best']['type']} {h['best']['lang']}: {s}")
    if not a.meta_only:
        _other_bucket_note(ids, buckets, "case", a.query)


# "[1994-1995] EFTA Ct. Rep. 15", "[1994−95] EFTA Court Report 17",
# "[1994] EFTArep 15", and the Norwegian "Sml. 1994–1995 s. 15".
_DASH = "[-–−]"
_REP_RES = (
    re.compile(r"\[(\d{4}(?:\s*" + _DASH + r"\s*\d{2,4})?)\]\s*EFTA\s*(?:Ct\.?\s*Rep(?:orts?)?\.?|Court\s+Reports?|rep\.?)\s*(\d+)",
               re.IGNORECASE),
    re.compile(r"\bSml\.?\s*(\d{4}(?:\s*" + _DASH + r"\s*\d{2,4})?)\s*s\.?\s*(\d+)", re.IGNORECASE),
)


def _volume(v: str) -> str:
    """'1994−95' / '1994 – 1995' -> '1994-1995'."""
    v = re.sub(r"\s+", "", v)
    m = re.fullmatch(r"(\d{4})" + _DASH + r"(\d{2,4})", v)
    if not m:
        return v
    end = m.group(2)
    return f"{m.group(1)}-{m.group(1)[:4 - len(end)] + end}"


def report_refs(snips: list[str], ref: str) -> dict[str, int]:
    """EFTA Court Report references that follow `ref` in the snippets, in one
    form ('[1994-1995] EFTA Ct. Rep. 15'), tallied (citing documents do not
    always agree)."""
    tally: dict[str, int] = {}
    pat = re.compile(re.escape(ref).replace("/", r"\s*/\s*") + r"(?!\d)", re.I)
    for s in snips:
        for m in pat.finditer(s):
            hits = [r for r in (rx.search(s, m.end(), m.end() + 160) for rx in _REP_RES) if r]
            if hits:
                r = min(hits, key=lambda x: x.start())
                key = f"[{_volume(r.group(1))}] EFTA Ct. Rep. {r.group(2)}"
                tally[key] = tally.get(key, 0) + 1
    return dict(sorted(tally.items(), key=lambda x: -x[1]))


def spaced_forms(canon: str) -> list[str]:
    """Miscited spellings of a case number that the server indexes as other
    tokens: E-6/12 writes 'E- 4/01', E-5/16 'E- 1/94', E-2/02 'E -9/97'."""
    num, yy = canon[2:].split("/")
    return [f"E- {num}/{yy}", f"E -{num}/{yy}", f"E - {num}/{yy}", f"E {num}/{yy}"]


# Words that follow a case number in citations but are not its short name.
_NAME_STOP = {"efta", "surveillance", "authority", "esa", "case", "cases", "and", "the", "joined", "judgment",
              "order", "paragraph", "paragraphs", "para", "sak", "saken", "see", "report", "reports", "court",
              "commission", "norway", "iceland", "liechtenstein", "state", "staten", "government", "kingdom",
              "republic", "principality", "others", "cited", "above", "at", "in", "of", "v", "og", "i", "und"}
_NAME_WORD = re.compile(r"[^\W\d_][\w'’.-]*")


def short_name(snips: list[str], canon: str, rec: dict) -> str:
    """The cited case's short name as citing documents write it after the
    number ('E-1/94 Restamark', 'E-9/97 Sveinbjörnsdóttir', 'E-14/15
    Holship'): the most frequent word there, preferring one from the
    parties; two words, quoted, when they nearly always come together
    ('"Fokus Bank"'). '' if nothing recurs (an ESA action v a State)."""
    num, yy = canon[2:].split("/")
    # ... after the last number of a joined case: "E-5/04, E-6/04 and E-7/04 Fesil"
    pat = re.compile(r"E\s*-\s*0*" + num + r"\s*/\s*" + yy + r"(?!\d)(?:\s*(?:,|and|og|und|&)\s*E\s*-\s*\d+\s*/\s*\d\d)*[\s,]+((?!E\s*-\s*\d)(?:" + _NAME_WORD.pattern + r")"
                     r"(?:\s+" + _NAME_WORD.pattern + r")?)")
    one: dict[str, int] = {}
    two: dict[str, int] = {}
    for s in snips:
        for m in pat.finditer(s):
            words = m.group(1).split()
            w = words[0].strip(".,;:’'")
            if not w[:1].isupper() or w.casefold() in _NAME_STOP or len(w) < 2:
                continue
            one[w] = one.get(w, 0) + 1
            if len(words) > 1:
                w2 = words[1].strip(".,;:’'")
                if w2[:1].isupper() and w2.casefold() not in _NAME_STOP:
                    two[f"{w} {w2}"] = two.get(f"{w} {w2}", 0) + 1
    if not one:
        return ""
    party = {fold(x).casefold() for x in _NAME_WORD.findall(rec.get("parties") or "")}
    ranked = sorted(one, key=lambda w: (fold(w).casefold() not in party, -one[w]))
    best = ranked[0]
    if fold(best).casefold() not in party and one[best] < 3:
        return ""
    pair = max((p for p in two if p.split()[0] == best), key=lambda p: two[p], default="")
    if pair and two[pair] >= 0.6 * one[best] and two[pair] >= 2:
        return f'"{pair}"'
    return best


_STRONG_CITE = r"EFTA\s*Ct|Court\s+Rep|\bSml\b|\bparagraphs?\b|\bpara\.|\bavsnitt|\bRn\.|cited above|\[\d{4}"
_CITE_HINT = re.compile(_STRONG_CITE + r"|\b(?:Cases?|Sak(?:ene)?|Rechtssachen?|Mál)\b", re.I)
_COVER_HINT = re.compile(r"represented by|acting as|\bAgents?\b|\bAdvis[eo]rs?\b|\bDirector\b|\battorney|\badvocate"
                         r"|Rechtsanwalt|vertreten durch|\bCounsel\b|\bOfficer\b|\bved\b|\bbarrister|\bsolicitor"
                         r"|\blawyer|\bRegistrar|\blögmaður|\badvokat", re.I)


def name_hit_kind(snip: str, name: str, canon: str) -> str:
    """'citation', 'cover' (the name is an agent's or a party's on the cover
    page: E-4/21, agent Sveinbjörnsdóttir; E-10/14, agent Emil Karlsson) or
    'unknown', judged from the words around the name in the snippet."""
    key = fold(name.strip('"').split()[0]).casefold()
    low = fold(snip).casefold()
    i = low.find(key)
    if i < 0:
        return "unknown"
    win = snip[max(0, i - 90): i + len(key) + 90]
    num, yy = canon[2:].split("/")
    strong = re.search(_STRONG_CITE + r"|E\s*-\s*0*" + num + r"\s*/\s*" + yy + r"(?!\d)", win, re.I)
    if _COVER_HINT.search(win) and not strong:
        return "cover"
    if strong or _CITE_HINT.search(win):
        return "citation"
    return "unknown"


def cmd_cited_by(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    api = data["api"]
    res = resolve(a.case, data)
    nums = ref_numbers(a.case)
    canon = nums[0] if nums else normalise(a.case)
    own_ids = {res["main"]["id"]} | {c["id"] for c in res["joined"] + res["related"]}
    # The other cases of a joined judgment carry the same PDF (E-5/04, E-6/04, E-7/04).
    own_nos = {n for c in [res["main"]] + res["joined"] for n in ref_numbers(c["ref"])}
    own_files = {urllib.parse.urlsplit(d["file"]).path for c in [res["main"]] + res["joined"] for d in case_documents(c, data) if d["file"]}
    own_ids |= {c["id"] for c in data["cases"] if own_nos & set(ref_numbers(c["ref"]))
                or any(urllib.parse.urlsplit(d["file"]).path in own_files for d in case_documents(c, data) if d["type"] == "judgment")}
    forms = [canon]
    num, yy = canon[2:].split("/")
    if len(num) == 1:
        forms.append(f"E-0{num}/{yy}")  # 2026 citations write E-08/26
    ids: list[str] = []
    for f in forms:
        for i in server_search(f'"{f}"', api):
            if i not in ids:
                ids.append(i)
    cap_warning(ids)
    by_doc = _cases_by_doc(data)
    buckets = partition(data)

    def wanted(i: str) -> tuple[dict, dict] | None:
        c = by_doc.get(i)
        if buckets.get(i) != "case" or not c or c["id"] in own_ids:
            return None
        d = next((x for x in case_documents(c, data) if x["id"] == i), None)
        if not d or (not a.all and d["type"] not in DECISION_TYPES) or (a.judgments and d["type"] != "judgment"):
            return None
        return c, d

    citing: dict[str, dict] = {}
    for i in ids:
        if w := wanted(i):
            citing.setdefault(w[0]["id"], {"case": w[0], "docs": []})["docs"].append(w[1])
    ordered = sorted(dedupe_hits(list(citing.values())), key=lambda h: _sort_key(h["case"]), reverse=True)
    pick = []
    for h in ordered:
        h["best"] = sorted(h["docs"], key=lambda d: (d["type"] != "judgment", d["lang"] != "EN"))[0]
        pick.append(h["best"]["id"])
    snip = snippets(f'"{canon}"', pick[:a.snippets], api)

    # Fallback (server search only, no downloads): spaced forms of the
    # number, then the short name. A case already found keeps its row.
    extra: list[dict] = []
    dropped: list[str] = []
    name = ""
    if a.fallback:
        found = {h["case"]["id"] for h in ordered}
        # The same PDF on another record (1990s joined cases) is no new hit.
        seen_files = {urllib.parse.urlsplit(d["file"]).path for h in citing.values() for d in h["docs"]}
        _wanted = wanted

        def wanted(i: str) -> tuple[dict, dict] | None:  # noqa: F811
            w = _wanted(i)
            return w if w and urllib.parse.urlsplit(w[1]["file"]).path not in seen_files else None

        fb: dict[str, dict] = {}
        for f in spaced_forms(canon):
            for i in server_search(f'"{f}"', api):
                if (w := wanted(i)) and w[0]["id"] not in found:
                    h = fb.setdefault(w[0]["id"], {"case": w[0], "docs": [], "mark": f"[found as '{f}']", "q": f'"{f}"'})
                    if w[1] not in h["docs"]:
                        h["docs"].append(w[1])
        name = a.name or short_name(list(snip.values()), canon, res["main"])
        if name:
            name_docs: dict[str, list[dict]] = {}
            for i in server_search(name, api):
                if (w := wanted(i)) and w[0]["id"] not in found and w[0]["id"] not in fb:
                    name_docs.setdefault(w[0]["id"], []).append(w[1])
            nsnip = snippets(name, [d["id"] for ds in name_docs.values() for d in ds], api)
            for cid, ds in name_docs.items():
                kinds = {d["id"]: name_hit_kind(nsnip.get(d["id"], ""), name, canon) for d in ds}
                keep = [d for d in ds if kinds[d["id"]] != "cover"]
                if not keep:
                    dropped.append(by_doc[ds[0]["id"]]["ref"])
                    continue
                sure = any(kinds[d["id"]] == "citation" for d in keep)
                fb[cid] = {"case": by_doc[ds[0]["id"]], "docs": keep, "q": name, "snips": nsnip,
                           "mark": "[name match: verify]" if sure else "[name match: verify; possible cover-page hit]"}
        extra = sorted(dedupe_hits(list(fb.values())), key=lambda h: _sort_key(h["case"]), reverse=True)
        need: dict[str, list[str]] = {}
        for h in extra:
            h["best"] = sorted(h["docs"], key=lambda d: (d["type"] != "judgment", d["lang"] != "EN"))[0]
            if h["best"]["id"] not in h.get("snips", {}):
                need.setdefault(h["q"], []).append(h["best"]["id"])
        for q, want_ids in need.items():
            got = snippets(q, want_ids, api)
            for h in extra:
                if h["best"]["id"] in got:
                    h.setdefault("snips", {})[h["best"]["id"]] = got[h["best"]["id"]]

    print(f"{res['main']['ref']} {res['main'].get('parties', '')}")
    scope = ("judgments only" if a.judgments else "any document" if a.all
             else "judgments, orders and decisions; --judgments for judgments only, --all adds hearing reports, requests …")
    more = f"; {len(extra)} more by name/spacing fallback" if a.fallback else ""
    print(f"Cited in {len(ordered)} other case(s) ({scope}){more}:")
    if a.fallback:
        print(f"  (fallback searched {', '.join(repr(f) for f in spaced_forms(canon))}"
              + (f" and the name {name}" if name else "; no short name found, pass --name WORD")
              + (f"; dropped as cover-page hits: {', '.join(dropped)}" if dropped else "") + ")")
    jj = joined_judgments(data["cases"])
    print(ROW_HEADER)
    rows = sorted(ordered + extra, key=lambda h: _sort_key(h["case"]), reverse=True)
    if len(rows) > a.limit:
        print(f"[note] the newest {a.limit} of {len(rows)} are shown; raise --limit.")
    for h in rows[:a.limit]:
        print("\n" + _row(h["case"], jj) + (f"  {h['mark']}" if h.get("mark") else ""))
        kinds = sorted({f"{d['type']} {d['lang']}".strip() for d in h["docs"]})
        print(f"    in: {', '.join(kinds)}")
        s = (h.get("snips") or snip).get(h["best"]["id"])
        if s:
            print(f"    {s}")
    reps = report_refs(list(snip.values()), canon)
    if reps:
        print("\nEFTA Court Report references for it in those snippets (as the citing documents give them; "
              "not verified, and they may disagree):")
        for k, n in reps.items():
            print(f"  {k}  ×{n}")


def cmd_get(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    res = resolve(a.case, data)
    docs = documents_for(res, data)
    if a.doc is None and not a.type:
        print(f"Documents for {res['main']['ref']} — pick one with --type T [--lang L] or --doc N:")
        print(format_documents(docs))
        return
    if a.doc is not None:
        if not 1 <= a.doc <= len(docs):
            raise SystemExit(f"--doc {a.doc}: {res['main']['ref']} has {len(docs)} document(s).")
        chosen = docs[a.doc - 1]
    else:
        chosen = choose_doc(docs, a.type, a.lang, a.party)
        if not chosen:
            raise SystemExit(f"No {a.type!r} document for {res['main']['ref']}. Available:\n" + format_documents(docs))
    stem = cache_dir() / "cases" / _key(chosen["record"]) / doc_stem(docs, chosen)
    pdf, txt = fetch_document(chosen["file"], stem, data["api"], a.bulk)
    if not txt and a.doc is None:  # E-8/94: the newest copy is a scan, an older one has text
        others = [d for d in docs if d is not chosen and (d["type"], d["lang"], d["record_id"]) == (chosen["type"], chosen["lang"], chosen["record_id"])]
        for d in reversed(others):
            pdf2, txt2 = fetch_document(d["file"], cache_dir() / "cases" / _key(d["record"]) / doc_stem(docs, d), data["api"], a.bulk)
            if txt2:
                print(f"[note] --doc {chosen['n']} is a scan without text; using --doc {d['n']}, another copy of the same document.", file=sys.stderr)
                chosen, pdf, txt = d, pdf2, txt2
                break
    rec = next(c for c in data["cases"] if c["id"] == chosen["record_id"])
    kind = f"{chosen['type']} {chosen['lang']}".strip()
    decided = case_summary(rec, data)["judgment_date"] if chosen["type"] == "judgment" else ""
    print(f"{chosen['title']}  ({kind}, " + (f"judgment of {decided}; " if decided else "") + f"file dated {chosen['date'] or '-'} on the site)")
    print(f"PDF:  {pdf}")
    print(f"Text: {txt}" if txt else "Text: NOT EXTRACTED (a scanned PDF, or no pdftotext or pypdf here): read its pages as images (pdftoppm -r 110 -png). Do not "
                                      "say that the document lacks something before you have.")
    if txt and (bare := [i for i, x in enumerate(_read(txt).split("\f")[:-1], 1) if len(x.strip()) < 20]):
        print(f"Pages without text: {', '.join(map(str, bare[:20]))}: look at them as images.")
    print(f"Case page: {case_page(rec)}")


_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december")
_TEXT_DATE_RE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})\b", re.IGNORECASE)


def text_date(text: str) -> str:
    """The last '4 August 2026' in a diary text, as an ISO date ('' if none)."""
    found = _TEXT_DATE_RE.findall(text)
    if not found:
        return ""
    d, m, y = found[-1]
    try:
        return date(int(y), _MONTHS.index(m.lower()) + 1, int(d)).isoformat()
    except ValueError:
        return ""


def cmd_calendar(a: argparse.Namespace) -> None:
    """Hearings, judgment dates, deadlines and court events, as the site's
    judicial calendar builds them."""
    data = load_data(a.refresh)
    start = date.today() - timedelta(days=a.past)
    end = date.today() + timedelta(days=a.days)
    items = []
    for c in data["cases"]:
        seen = set()
        gone = withdrawn(c)
        for k, kind in (("hearingDate", "hearing"), ("judgmentDate", "judgment")):
            if c.get(k):
                # A withdrawn case's judgmentDate is the order ending it.
                by_order = kind == "judgment" and (gone or c.get("orderOnly"))
                label = "order (case withdrawn)" if gone and by_order else "order" if by_order else kind
                kind = "order" if by_order else kind
                items.append((c[k], kind, f"{c['ref']} — {label}: {c.get('parties', '')[:80]}", case_page(c)))
                seen.add(c[k])
        for e in diary(c):
            desc = strip_html(e.get("description") or "")
            if not e.get("date"):
                continue
            if e.get("calendar") or e.get("category") == 1 or re.match(r"\s*deadline\b", desc, re.I):
                # Entries are dated when posted; the text gives the real date
                # ("Deadline …: Tuesday, 4 August 2026").
                when = text_date(desc) or e["date"]
                if when in seen:
                    continue
                kind = "hearing" if re.search(r"\boral hearing\b", desc, re.I) or e.get("category") == 1 else "deadline"
                items.append((when, kind, f"{c['ref']} — {desc}", case_page(c)))
    for e in data.get("events", []):
        if e.get("hidden") or not e.get("eventDate"):
            continue
        t = e.get("type") or ""
        kind = "hearing" if re.search(r"oral hearing|public sitting", t, re.I) else \
            "judgment" if re.search(r"delivery of judgment", t, re.I) else "event"
        if kind == "event" and not a.all:
            continue
        m = re.search(r"E-\d+/\d+", e.get("title") or "")
        if m and any(i[0] == e["eventDate"] and i[2].startswith(m.group(0) + " ") for i in items):
            continue
        items.append((e["eventDate"], kind, e.get("title") or "", f"{SITE}/events/{e['id']}"))
    for v in (data.get("settings") or {}).get("calendar_entries") or []:
        if v.get("date") and v.get("label"):
            items.append((v["date"], v.get("type") or "vacation", v["label"], f"{SITE}/calendar"))
    items = sorted(i for i in items if start.isoformat() <= i[0] <= end.isoformat())
    print(f"Calendar {start} – {end} ({len(items)} item(s)):")
    for d, kind, label, link in items:
        print(f"  {d}  {kind:<9} {label}\n              {link}")


# ---------------------------------------------------------------------------
# Procedural texts


def html_to_text(fragment: str) -> str:
    """A procedural page's HTML -> text under the repo's source-text rules:
    #/##/### headings, *italic*/**bold**, list markers, browser whitespace."""
    s = re.sub(r"<(script|style)\b.*?</\1>", "", fragment, flags=re.S | re.I)
    # HTML whitespace collapses as in a browser (a line break in the markup
    # is a space); U+00A0 is not HTML whitespace, SPACES handles it below.
    s = re.sub(r"[ \t\n\r\f]+", " ", s)

    def heading(m: re.Match) -> str:
        inner = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).translate(SPACES)
        inner = re.sub(r" +", " ", inner).strip()
        return f"\n\n{'#' * (max(2, int(m.group(1))) - 1)} {inner}\n\n" if inner else "\n\n"

    s = re.sub(r"<h([1-6])[^>]*>(.*?)</h\1>", heading, s, flags=re.S | re.I)
    s = mark_superscripts(mark_lists(mark_emphasis(s)))
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?(p|div|ul|ol|table|tr|blockquote|li)\b[^>]*>", "\n\n", s, flags=re.I)
    s = re.sub(r"</t[dh]>", " | ", s, flags=re.I)
    s = finish(html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES))
    out, blank = [], True
    for line in (re.sub(r"[ \t]+", " ", x).strip() for x in s.split("\n")):
        if not line:
            if not blank:
                out.append("")
            blank = True
            continue
        out.append(line)
        blank = False
    return "\n".join(out).strip() + "\n"


def _base_title(t: str) -> str:
    return re.sub(r"\s*\((EN|NO|IS|DE|FI|SV|FR)\)\s*$", "", t or "").strip()


def texts_catalogue(data: dict) -> list[dict]:
    """The procedural texts, one entry per text with its language versions.
    A page whose own body is the text (the Surveillance and Court Agreement)
    is an HTML entry."""
    by_id = {d["id"]: d for d in data.get("downloads", [])}
    out: list[dict] = []

    def add(title: str, page: str, version: dict) -> None:
        for t in out:
            if t["title"] == title and t["page"] == page:
                t["versions"].append(version)
                return
        # The site's "Previous Rules of Procedure" page holds the superseded Rules.
        out.append({"title": title, "page": page, "versions": [version], "previous": "/pr-previous-" in page})

    for p in sorted(data.get("procedures", []), key=lambda p: p.get("order") or 0):
        page = f"{SITE}/procedure/{p['id']}"
        docs = [by_id[i] for i in p.get("documents") or [] if i in by_id]
        for d in docs:
            add(_base_title(d["title"]), page, {"id": d["id"], "lang": _lang_code(d.get("language")), "file": d["file"]})
        body = p.get("body") or ""
        if not docs and len(re.sub(r"<[^>]+>", "", body)) > 2000:
            add(p["title"], page, {"id": p["id"], "lang": "EN", "html": body})
    for e in data.get("eeftacourt", []):
        d = by_id.get(e.get("document") or "")
        if d:
            add(_base_title(d["title"]), f"{SITE}/e-eftacourt",
                {"id": d["id"], "lang": _lang_code(d.get("language")), "file": d["file"]})
    for n, t in enumerate(out, 1):
        t["n"] = n
    return out


def choose_text(cat: list[dict], sel: str) -> dict:
    if sel.isdigit():
        n = int(sel)
        if not 1 <= n <= len(cat):
            raise SystemExit(f"There are {len(cat)} texts; see `texts list`.")
        return cat[n - 1]
    exact = [t for t in cat if _squash(t["title"]) == _squash(sel)]
    if exact:
        return exact[0]
    words = _squash(sel).split()
    hits = [t for t in cat if all(w in _squash(t["title"]) for w in words)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"No procedural text matches {sel!r}; see `texts list`.")
    hits.sort(key=lambda t: ("previous" in t["title"].lower(), len(t["title"])))
    raise SystemExit("Several texts match; pick one by number:\n"
                     + "\n".join(f"  {t['n']:>2}. {t['title']}" for t in hits))


def _text_stem(t: dict, lang: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", t["title"].lower()).strip("-")[:60]
    return cache_dir() / "texts" / f"{slug}-{lang}"


def _text_file(t: dict, v: dict, api: str) -> tuple[Path | None, Path]:
    stem = _text_stem(t, v["lang"])
    if "html" in v:
        txt = stem.with_suffix(".txt")
        _write(txt, html_to_text(v["html"]))
        return None, txt
    pdf, txt = fetch_document(v["file"], stem, api)
    return pdf, txt


def cmd_texts(a: argparse.Namespace) -> None:
    data = load_data(a.refresh)
    cat = texts_catalogue(data)
    if a.action == "list":
        for t in cat:
            langs = ", ".join(v["lang"] for v in t["versions"])
            notes = (["superseded"] if t["previous"] else []) + (["web page text"] if "html" in t["versions"][0] else [])
            print(f"  {t['n']:>2}. {t['title']}  [{langs}]" + (f"  ({', '.join(notes)})" if notes else ""))
        return
    if a.action == "get":
        if not a.arg:
            raise SystemExit("texts get needs a number or title words (see `texts list`).")
        t = choose_text(cat, a.arg)
        lang = a.lang.upper()
        v = next((v for v in t["versions"] if v["lang"] == lang), None) or \
            next((v for v in t["versions"] if v["lang"] == "EN"), t["versions"][0])
        if v["lang"] != lang:
            print(f"[note] no {lang} version of {t['title']!r}; using {v['lang']} "
                  f"(available: {', '.join(x['lang'] for x in t['versions'])}).", file=sys.stderr)
        pdf, txt = _text_file(t, v, data["api"])
        print(f"{t['title']} ({v['lang']})")
        if pdf:
            print(f"PDF:  {pdf}")
        print(f"Text: {txt}" if txt else "Text: not extracted (no pdftotext or pypdf)")
        print(f"Page: {t['page']}")
        return
    # search
    if not a.arg:
        raise SystemExit('texts search needs a query, e.g. texts search "oral hearing"')
    buckets = partition(data)
    ids = server_search(a.arg, data["api"], a.lang if a.lang_given else None)
    cap_warning(ids)
    vid = {v["id"]: (t, v) for t in cat for v in t["versions"]}
    found = [vid[i] for i in ids if buckets.get(i) == "text" and i in vid]
    # The HTML texts are not in the server's index: search them here.
    for t in cat:
        for v in t["versions"]:
            if (t, v) not in found and (meta_match(t["title"], a.arg) or "html" in v and meta_match(html_to_text(v["html"]), a.arg)):
                found.append((t, v))
    snip = snippets(a.arg, [v["id"] for _, v in found if "html" not in v], data["api"])
    print(f"{len(found)} procedural text version(s) match:")
    for t, v in found:
        print(f"\n  {t['n']:>2}. {t['title']} ({v['lang']})  {t['page']}")
        if v["id"] in snip:
            print(f"      {snip[v['id']]}")
    _other_bucket_note(ids, buckets, "text", a.arg)


# ---------------------------------------------------------------------------
# Misc


def cmd_update(a: argparse.Namespace) -> None:
    data = load_data(refresh=True)
    print(f"{len(data['cases'])} cases, {len(data['downloads'])} document records from {data['api']}.")


def cmd_status(a: argparse.Namespace) -> None:
    p = cache_dir()
    print(f"Cache: {p}")
    d = p / "data.json"
    if _has_content(d):
        data = json.loads(_read(d))
        age = (time.time() - data.get("fetched_at", 0)) / 60
        print(f"Data:  {len(data.get('cases', []))} cases from {data.get('api')}, fetched {age:.0f} min ago "
              f"(refreshed after {DATA_TTL // 60} min)")
    else:
        print("Data:  not fetched yet")
    print(f"PDF text: {'pdftotext' if shutil.which('pdftotext') else 'pypdf (if installed)'}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="efta_court.py", description="EFTA Court case law and procedural texts (eftacourt.int).")
    ap.add_argument("--refresh", action="store_true", help="re-fetch the API data even if the cache is fresh")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("case", aliases=["fetch"], help="one case: parties, status, dates, diary, documents")
    p.add_argument("case")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_case)

    p = sub.add_parser("list", help="filter all cases")
    _add_filters(p)
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("subjects", help="subject-matter tags with case counts (takes the list filters)")
    _add_filters(p)
    p.set_defaults(func=cmd_subjects)

    p = sub.add_parser("search", help="full-text search of case documents (server) + case details")
    p.add_argument("query", help='words (all must match), "a phrase", prefix*')
    _add_filters(p)
    p.add_argument("--type", help="only hits in this document type (judgment, report, request, order …)")
    p.add_argument("--lang", help="only documents in EN, NO, IS or DE")
    p.add_argument("--meta-only", action="store_true", help="case details only, no full text")
    p.add_argument("--oldest", action="store_true", help="oldest cases first")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("cited-by", help="later cases whose judgments (or, with --all, any document) cite a case")
    p.add_argument("case")
    p.add_argument("--all", action="store_true", help="any document, hearing reports and requests too")
    p.add_argument("--judgments", action="store_true", help="judgments (and advisory opinions) only")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--snippets", type=int, default=60, help="how many citing cases get a snippet (default 60)")
    p.add_argument("--no-fallback", dest="fallback", action="store_false",
                   help="number search only: skip the spaced-number and short-name searches")
    p.add_argument("--fallback", dest="fallback", action="store_true", default=True,
                   help="(default) also search spaced forms of the number ('E- 1/94') and the case's short name")
    p.add_argument("--name", help="short name for the fallback, if the derived one is wrong (Restamark, '\"Fokus Bank\"')")
    p.set_defaults(func=cmd_cited_by)

    p = sub.add_parser("get", help="download a case document and extract its text")
    p.add_argument("case")
    p.add_argument("--type", help="judgment, report, request, notification, order, order-court, order-president, "
                                  "information-note, decision, observations")
    p.add_argument("--lang", default="EN", help="EN (default), NO, IS, DE")
    p.add_argument("--party", help="with --type observations: whose (Norway, Commission, ESA …)")
    p.add_argument("--doc", type=int, help="document number from the list")
    p.add_argument("--bulk", action="store_true",
                   help=f"the user approved more than {BULK_LIMIT} downloads an hour (slower, {BULK_PAUSE:g} s apart)")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("calendar", help="hearings, judgments and deadlines ahead (and --past days back)")
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--past", type=int, default=0)
    p.add_argument("--all", action="store_true", help="include conferences and talks")
    p.set_defaults(func=cmd_calendar)

    p = sub.add_parser("texts", help="the Court's procedural texts: texts list | get N|WORDS [--lang] | search QUERY")
    p.add_argument("action", choices=["list", "get", "search"])
    p.add_argument("arg", nargs="?")
    p.add_argument("--lang", default=None)
    p.set_defaults(func=cmd_texts)

    sub.add_parser("update", help="re-fetch the API data now").set_defaults(func=cmd_update)
    sub.add_parser("status", help="cache location and age").set_defaults(func=cmd_status)
    return ap


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    if args.cmd == "texts":
        args.lang_given = args.lang is not None
        args.lang = args.lang or "EN"
    try:
        args.func(args)
        sys.stdout.flush()
    except BrokenPipeError:
        # Output piped into `head`: stop quietly.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except ValueError as e:
        raise SystemExit(str(e))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code} from {e.url}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Could not reach the EFTA Court's server ({e.reason}). Nothing can be concluded from this; try again later.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
