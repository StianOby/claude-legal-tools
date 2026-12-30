#!/usr/bin/env python3
"""esa.py - documents and decisions of the EFTA Surveillance Authority, read
live from eftasurv.int. Stdlib only; PDF text comes from `pdftotext` (poppler)
or else `pypdf`. How the site and its filters behave: docs/esa.md in the repo.

The site is a JavaScript front on a JSON interface, which this script asks the
same questions as the page does:

  /cms/api/node?url=<page>&search=<the page's own query string>

Cache layout (under the resolved cache dir):

  pages/<hash>.json      answers of the interface (PAGE_TTL)
  docs/<name>.pdf|.txt   documents and their text (pages split by form feeds)
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from pdf_text import norm  # noqa: E402
from source_text import SPACES, finish, mark_emphasis, mark_lists, mark_superscripts  # noqa: E402

SITE = "https://www.eftasurv.int"
API = SITE + "/cms/api/node"
USER_AGENT = "esa-skill/0.2.1 (+https://github.com/StianOby/claude-legal-tools)"
DOCS = "/esa-at-a-glance/publications/public-access-to-documents/public-documents"
AID = "/state-aid/state-aid-register"
COMP = "/competition/competition-cases"
NEWS = "/newsroom/updates"
GUIDELINES = "/state-aid/state-aid-guidelines"
ACTS = "/internal-market/implementing-eea-law-national-law/implementation-status-database"
PAGE_TTL = 6 * 3600
GAP = 0.3            # seconds between requests
MAX_PAGES = 12       # pages of one listing (50 documents each) read for one question
AID_PAGES = 40       # the state aid register is small (806 in December 2026): read all of it
MAX_READ = 100       # press releases opened for one `news --word`
WORDS_PER_NUMBER = 250  # more than this between two numbers: not paragraphs (docs/esa.md)
LATE = 0.4  # a short run that begins after this share of the words: a list, not paragraphs (docs/esa.md)

COUNTRIES = {"NO": "Norway", "IS": "Iceland", "LI": "Liechtenstein"}
OLD_STATES = {"AT": "Austria", "FI": "Finland", "SE": "Sweden"}  # in the state aid register, 1994

# --type -> what is sent to the site's type filter, which matches any part of
# the type. The types are typed by hand there ("Correspondance out").
TYPES = {
    "decision": "decision", "closure": "closure", "reasoned-opinion": "reasoned opinion",
    "formal-notice": "formal notice", "pre-article-31": "article 31", "referral": "referral",
    "information-request": "request for information", "observations": "observations",
    "letter-out": "e out", "letter-in": "e in", "reply": "reply", "internal": "internal", "report": "report",
}

# Whose document it is, from its type. Only types that settle it: most of the
# database is "General", where only the document itself tells.
_IN = re.compile(r"^(re?ply|rely) (to|from)|^corr?\w* inn?1?$|^cin$|^complaint|^form 1|^statement|^satement|"
                 r"^information from|request for access|^access request")
_ESA = re.compile(r"college|^closure|^reasoned opinion|^(preliminary )?request for information|^letter of formal notice|"
                  r"^pre.article 31|^referral to efta court|^corr?\w* out$|^cou$|^comments (by|from) esa|"
                  r"^acknowledgement|^letter of acknowledgement|^letter from the president|^access (denied|given)")
_ANY_COL = re.compile(r"(?i)\d[\s/_-]*\d\d[\s/_-]*COL(?![a-z])")
IN, ESA, INTERNAL, UNKNOWN = "incoming", "esa", "internal", "unknown"
# ESA's own pleadings: what the applicant files in "ESA v State", what the
# defendant files in "X v ESA", and observations that the title calls ESA's
_ESA_NAME = r"(?:the )?(?:EFTA Surveillance Authority|ESA)\b"
_ESA_SUES = re.compile(rf"(?i){_ESA_NAME}\s+v")
_ESA_SUED = re.compile(rf"(?i)\bvs?\.? {_ESA_NAME}|application for annulment")
_ESA_WROTE = re.compile(r"(?i)\bESA['\u2019]?s? written observations")
# "General", but by its title a College Decision itself
_COLLEGE = re.compile(r"(?i)college[\s_-]*decision")
_ABOUT = re.compile(r"(?i)comments|observations|reply|request|appeal|response|letter from")
AUTHOR_LINE = {
    IN: "NOT ESA'S VIEW: a document sent to ESA. It states the view of its author (a government, a complainant, a company).",
    ESA: "From ESA.",
    "letter": "From ESA, but a letter from its staff: not a decision, and not a formal step against the State.",
    INTERNAL: "INTERNAL DOCUMENT: not a decision, and not ESA's final view.",
    UNKNOWN: "AUTHOR NOT GIVEN by the database: read the document's head and signature before you say whose view it is.",
}
_LETTER = re.compile(r"(?i)^corr?\w* out$|^cou$|request for information|acknowledgement")
AUTHOR_TAG = {IN: "NOT ESA'S VIEW", ESA: "from ESA", INTERNAL: "internal", UNKNOWN: "author not given"}

STATUS = {
    "FUL": "full implementation notified",
    "PAR": "partial implementation notified",
    "NON": "implementation NOT notified to ESA",
    "NAN": "no national legislation needed",
}


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("ESA_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "esa"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "esa"
    else:
        p = Path.home() / ".cache" / "esa"
    p.mkdir(parents=True, exist_ok=True)
    # Python from the Microsoft Store redirects AppData: other programs
    # (pdftotext) find the files only under the real path.
    return Path(os.path.realpath(p))


def _write(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _has_content(p: Path) -> bool:
    try:
        return p.stat().st_size > 0
    except OSError:
        return False


def note(msg: str) -> None:
    print(f"[note] {msg}")


def absolute(url: str) -> str:
    """Percent-encode the path (some file names hold spaces or accents)."""
    u = urllib.parse.urlsplit(urllib.parse.urljoin(SITE, url))
    return urllib.parse.urlunsplit((u.scheme, u.netloc, urllib.parse.quote(u.path, safe="/%()&,;=+@!'~"), u.query, ""))


_last = 0.0
REFRESH = False


def request(url: str, timeout: int = 60, tries: int = 3) -> bytes:
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, tries + 1):
        time.sleep(max(0.0, _last + GAP * attempt - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 405, 429):
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry or look for a way around it. Give the user "
                                 "the link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == tries:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == tries:
                raise SystemExit(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def node(path: str, params: dict | None = None) -> dict:
    """What the site's interface answers for a page and its query string."""
    q = {"url": path}
    if params:
        q["search"] = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = API + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
    f = cache_dir() / "pages" / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")
    if not REFRESH and _has_content(f) and time.time() - f.stat().st_mtime < PAGE_TTL:
        return json.loads(f.read_text(encoding="utf-8"))
    raw = request(url)
    try:
        out = json.loads(raw)
        if not isinstance(out, dict) or "title" not in out:
            raise ValueError
    except ValueError:
        raise SystemExit(f"The site did not answer in its usual form for {SITE}{path}: has it changed? Tell the user that the "
                         "skill may need an update.")
    _write(f, raw)
    return out


def listing(path: str, params: dict, since: int | None = None, most: int = 0) -> tuple[list[dict], int]:
    """(the records, how many the site has). Newest first; the undated come
    last. With since, reading stops at the first older record."""
    out: list[dict] = []
    total = 0
    for p in range(1, (most or MAX_PAGES) + 1):
        try:
            data = node(path, params | ({"page": p} if p > 1 else {}))["listing"]["data"]
            total, got = data["nodesCount"], data["nodes"]
        except (KeyError, TypeError):
            raise SystemExit(f"{SITE}{path} has another form than expected: has the site changed?")
        out += got
        # a page number past the end gives the last page again
        if not got or p * data["nodesPerPage"] >= total or (since and got[-1].get("date") and year(got[-1]) < since):
            break
    return out, total


# ---------------------------------------------------------------------------
# Records


def text_of_html(s: str) -> str:
    s = re.sub(r"(?s)<!--.*?-->|<(script|style)\b.*?</\1>", "", s or "")
    s = mark_superscripts(mark_emphasis(mark_lists(re.sub(r"\s+", " ", s))))
    s = re.sub(r"(?i)</t[dh]>\s*(?=<t[dh]\b)", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>|</?(p|div|h[1-6]|ul|ol|li|table|tr|hr)\b[^>]*>", "\n", s)
    s = finish(html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES))
    return re.sub(r"\n{2,}", "\n", re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", s))).strip()


def inline(s: str | None) -> str:
    """A title or metadata field: one line, no emphasis markers."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or "")).translate(SPACES)).strip()


def links(s: str | None) -> list[str]:
    return [html.unescape(u) for u in re.findall(r'href="([^"]+)"', s or "")]


def day(r: dict) -> str:
    try:
        return datetime.fromtimestamp(int(r["date"]), timezone.utc).strftime("%Y-%m-%d")
    except (KeyError, TypeError, ValueError):
        return "undated"


def year(r: dict) -> int:
    d = day(r)[:4]
    return int(d) if d.isdigit() else 0


def number(r: dict) -> str:
    return str(r.get("number") or "").strip()


def url_of(r: dict) -> str:
    return (r.get("attachment") or {}).get("url") or ""


def author(r: dict) -> str:
    t = " ".join((r.get("type") or "").split()).lower()
    # GBER sheets are the States' own reports, also those filed as "Correspondence Out"
    if _IN.search(t) or (r.get("title") or "").startswith("GBER"):
        return IN
    title = r.get("title") or ""
    if _ESA.search(t) or "decision" in t and _ANY_COL.search(title):
        return ESA
    names = f"{title} | {r.get('caseName') or ''}"
    if (t in ("application", "reply") and _ESA_SUES.search(names) or t in ("defence", "rejoinder") and _ESA_SUED.search(names)
            or t == "written observations" and _ESA_WROTE.search(title)):
        return ESA
    if t == "general" and _COLLEGE.search(title) and _ANY_COL.search(title) and not annexed(r) and not _ABOUT.search(title):
        return ESA
    return INTERNAL if t.startswith("internal") else UNKNOWN


def annexed(r: dict) -> bool:
    """By its title an annex to a decision. "Annex VI - Social Security" in a
    letter's title is an annex to the EEA Agreement."""
    title = r.get("title") or ""
    title = re.sub(r"(?i)\b(?:of|to|impl\.|closure\s*-)\s+Annex(?:es)?\s+[IVXL]+\b|\bAnnex(?:es)?\s+[IVXL]+(?=\s+(?:to|of) the (?:EEA )?Agreement)", "", title)
    if not _ANY_COL.search(title):
        title = re.sub(r"\bAnnex(es)?\s+[IVXL]+\b", "", title)
    return bool(_ANNEXED.search(title))


def disagrees(r: dict) -> str:
    """Where the title and the database's own fields name different cases or States."""
    title, out = r.get("title") or "", []
    m = re.search(r"(?i)\bcase (\d{5,6})\b[\s:-]*college", title)
    if m and m.group(1) not in re.findall(r"\d+", r.get("caseNumber") or m.group(1)):
        out.append(f"the title says Case {m.group(1)}, the database Case {inline(r['caseNumber'])}")
    named = [x for x in COUNTRIES.values() if re.search(rf"\b{x}\b", title)]
    land = (r.get("country") or {}).get("name")
    if land and len(named) == 1 and land != named[0]:
        out.append(f"the title says {named[0]}, the database {land}")
    # 45/94/COL of 3 June 1994 has the date it was put online, in 2018
    if (m := re.search(r"(?<!\d)\d{1,4}/(\d\d)/COL", title)) and r.get("date"):
        said = int(m.group(1)) + (1900 if int(m.group(1)) > 90 else 2000)
        if year(r) > said + 1:
            out.append(f"the decision number is from {said}, the database's date from {year(r)}")
    return "; ".join(out)


def ref_of(r: dict, among: list[dict]) -> str:
    """The document number, with #k when several files share it."""
    same = sorted({url_of(x) for x in among if number(x) == number(r)})
    return number(r) + (f"#{same.index(url_of(r)) + 1}" if len(same) > 1 else "")


def doc_lines(r: dict, among: list[dict], case: bool = True) -> str:
    country = (r.get("country") or {}).get("name") or ""
    head = " | ".join(x for x in (day(r), " ".join((r.get("type") or "").split()), AUTHOR_TAG[author(r)], country) if x)
    out = f"  {head}\n    {inline(r.get('title'))}\n    doc {ref_of(r, among)}"
    if case:
        name = inline(r.get("caseName"))
        out += f" | case {inline(r.get('caseNumber'))}" + (f": {name}" if name and name not in inline(r.get("title")) else "")
    if not url_of(r).lower().endswith(".pdf"):
        out += f" | not a PDF: {absolute(url_of(r))}"
    if x := disagrees(r):
        out += f"\n    CHECK THE DOCUMENT: {x}."
    return out


def unique(records: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in records:
        if url_of(r) not in seen:
            seen.add(url_of(r))
            out.append(r)
    return sorted(out, key=lambda r: r.get("date") or 0, reverse=True)


NOT_COMPLETE = ("The database holds only documents that ESA has published or released after a request for access. No hit does not "
                "mean that there is no such case or document. Say so to the user.")


# ---------------------------------------------------------------------------
# College decisions by number


_COL = re.compile(r"(?i)\s*(?:esa |efta surveillance authority )?(?:college )?(?:decision )?(?:no\.? ?|nr\.? ?)?"
                  r"(\d{1,4})\s*[/\-]\s*(\d{4}|\d{2})\s*/{0,2}-?\s*(?:COL)?\s*")


def col_number(s: str) -> tuple[int, str] | None:
    """"068/25/COL", "68/25", "Decision No 68/2025/COL" -> (68, "25")"""
    m = _COL.fullmatch(s)
    return (int(m.group(1)), m.group(2)[-2:]) if m else None


def col_pattern(n: int, yy: str) -> re.Pattern[str]:
    """The number as titles write it: 068/25/COL, 68-25-COL, 068 25 COL,
    06825COL, 068/2025/COL."""
    return re.compile(rf"(?<!\d)0*{n}[\s/_-]*(?:19|20)?{yy}[\s/_-]*COL(?![a-z])", re.I)


_ANY_NO = re.compile(r"(?i)(?<!\d)\d{1,4}[\s/_-]*((?:19|20)?\d\d)[\s/_-]*COL(?![a-z])")
_ANNEXED = re.compile(r"(?i)\bannex|accompanying text|comments by")


def century(yy: str) -> str:
    return "19" if int(yy) > 90 else "20"


def decision_docs(n: int, yy: str) -> list[dict]:
    """Every document that names the decision. The usual forms are all asked
    for: a corrigendum or a consolidated version can be written in another
    form than the decision. The rare ones only if those give nothing."""
    pat, long = col_pattern(n, yy), century(yy) + yy
    for forms in ((f"{n}/{yy}/COL", f"{n} {yy} COL", f"{n}-{yy}-COL", f"{n}{yy}COL"),
                  (f"{n}_{yy}_COL", f"{n}_{long}_COL", f"{n}/{long}/COL")):
        found = [r for form in forms for r in listing(DOCS, {"name": form})[0]
                 if pat.search(r.get("title") or "") or pat.search(r.get("collegeDecision") or "")]
        if found:
            break
    return unique(found)


def register_entries(n: int, yy: str) -> list[dict]:
    pat = re.compile(rf"\s*0*{n}/(?:19|20)?{yy}\b")
    found = {}
    for form in (f"{n}/{yy}", f"{n}/{century(yy)}{yy}"):
        found |= {r["alias"]: r for r in listing(AID, {"q": form})[0] if pat.match(r.get("number") or "")}
    return list(found.values())


# ---------------------------------------------------------------------------
# Commands: finding


def show_docs(found: list[dict], limit: int, case: bool = True, narrow: str = ", or narrow with --type, --country, --year or a longer phrase") -> None:
    for r in found[:limit]:
        print(doc_lines(r, found, case))
    if len(found) > limit:
        print(f"\n{len(found) - limit} more: raise --limit{narrow}.")


def whole_word(phrase: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(norm(phrase))}(?!\w)")


def undated_hits(params: dict) -> list[dict]:
    """The hits without a date. They come last, so the listing is read from
    its end; the site's year filter would leave them out."""
    params = {k: v for k, v in params.items() if k != "year"}
    out: list[dict] = []
    p = first = None
    while p != 0 and (p is None or first - p < MAX_PAGES):
        data = node(DOCS, params | ({"page": p} if p and p > 1 else {}))["listing"]["data"]
        if p is None:
            p = first = max(1, -(-data["nodesCount"] // data["nodesPerPage"]))
            if p > 1:
                continue
        out += (bare := [r for r in data["nodes"] if not r.get("date")])
        if len(bare) < len(data["nodes"]):
            break
        p -= 1
    return out


def title_year(r: dict) -> int:
    """The year in the decision number of an undated document's title, or 0."""
    m = _ANY_NO.search(r.get("title") or "")
    return int(century(m.group(1)[-2:]) + m.group(1)[-2:]) if m else 0


def show_undated(rows: list[dict], a: argparse.Namespace) -> None:
    rows = unique(rows)
    if not rows:
        return
    can = [r for r in rows if not (y := title_year(r)) or (y == a.year if a.year else y >= a.since)]
    print(f"\nUNDATED: {len(rows)} more hit{'s' * (len(rows) != 1)} without a date in the database. "
          + (f"{len(can)} of them can be from the period; read the date in the document:" if can else
             "The decision numbers in their titles are all from other years."))
    for r in can[:15]:
        print(doc_lines(r, can))
    if len(can) > 15:
        print(f"  ... and {len(can) - 15} more: the same search without --since and --year lists them last.")


NEWS_TOO = {"reasoned opinion": "reasoned opinion", "formal notice": "formal notice", "referral": "EFTA Court", "efta court": "EFTA Court"}


def cmd_find(a: argparse.Namespace) -> None:
    phrase = " ".join(" ".join(a.words).split())
    if a.type and a.type not in TYPES and len(a.type) < 3:
        raise SystemExit("Give a longer --type.")
    params = {k: v for k, v in (("type", TYPES.get(a.type, a.type)), ("country", a.country), ("year", a.year)) if v}
    if a.word and not phrase:
        raise SystemExit("--word needs a word to look for.")
    if not phrase and not params:
        raise SystemExit("Give a word or phrase, or one of --type, --country, --year.")
    found, cut, bare = [], False, []
    for q in ([{"name": phrase}, {"caseName": phrase}] if phrase else [{}]):
        got, total = listing(DOCS, q | params, a.since)
        cut |= len(got) < total and not (a.since and got and year(got[-1]) < a.since)
        found += got
        if a.since or a.year:
            bare += undated_hits(q | params)
    found = unique(found)
    if a.since:
        found = [r for r in found if year(r) >= a.since]
    if a.word:
        whole = whole_word(phrase)
        found, bare = ([r for r in x if whole.search(norm(f"{r.get('title') or ''} | {r.get('caseName') or ''}"))] for x in (found, bare))
    what = " ".join(filter(None, (f'"{phrase}" {"as a whole word " if a.word else ""}in the title or the case name' if phrase else "", f"type ~ {params['type']!r}" if a.type else "",
                                  COUNTRIES.get(a.country, ""), str(a.year or ""), f"since {a.since}" if a.since else "")))
    print(f"ESA's public document database, {what}: {len(found)} document{'s' * (len(found) != 1)}"
          + (" READ SO FAR; there are more, so do not give this as a total. Narrow the search" if cut else "") + "\n")
    show_docs(found, a.limit)
    show_undated(bare, a)
    print()
    if topic := next((v for k, v in NEWS_TOO.items() if k in norm(f"{phrase} {params.get('type', '')}")), ""):
        note("NOT A COMPLETE LIST of the steps ESA has taken: some are announced only in a press release. Compare with "
             f"`news {topic}" + (f" --since {a.since}" if a.since else f" --year {a.year}" if a.year else "") + "` before you give a list or a number.")
    if phrase:
        note("only titles and case names are searched, never the documents' text, and the words count as one phrase in that "
             "order. " + ("" if found else "Try one word, another form of it, or the Norwegian or Icelandic word."))
    if a.type:
        note("many documents have the type \"General\" or a misspelt one: search the titles too (`find reasoned opinion "
             "--country NO`, without --type).")
    if a.country:
        note("some documents have no country in the database, some a wrong one (that of another State than the letter's author): "
             "search without --country too.")
    if not found:
        note(NOT_COMPLETE)


def cmd_case(a: argparse.Namespace) -> None:
    no = re.sub(r"(?i)^\s*(esa )?case( no\.?)?\s*", "", a.number).strip()
    if not re.fullmatch(r"\d{4,6}(-\d{1,4})?", no):
        raise SystemExit("Give ESA's case number (91314). For a decision number (068/25/COL) use `decision`; for words, `find`.")
    got, _ = listing(DOCS, {"caseNumber": no})
    # the filter matches part of a number, and one field can hold several numbers
    found = [r for r in unique(got) if no in re.findall(r"\d[\d-]*", r.get("caseNumber") or "")]
    if not found:
        print(f"No public documents in Case {no}.")
        note(NOT_COMPLETE + " An older state aid case may still be in the register: `stateaid <words>`.")
        return
    names = list(dict.fromkeys(inline(r.get("caseName")) for r in found if r.get("caseName")))
    everything = len(found)
    if a.esa_only:
        found = [r for r in found if author(r) == ESA]
    dated, undated = [r for r in found if r.get("date")][::-1], [r for r in found if not r.get("date")]
    print(f"ESA Case {no}: {' / '.join(names[:3])}\n{len(found)} public document{'s' * (len(found) != 1)}"
          + (f" from ESA by type, of {everything} in all" if a.esa_only else "") + ", oldest first"
          + (f"; {len(undated)} undated at the end" if undated else "") + "\n")
    show_docs(dated + undated, a.limit, case=False, narrow="")
    print()
    note("only the documents that are public, not the whole file. Whether the case is closed shows only from a closure decision "
         "or an EFTA Court case: check the last documents before you say anything of its status.")


def cmd_decision(a: argparse.Namespace) -> None:
    c = col_number(" ".join(a.number))
    if not c:
        raise SystemExit("Give the decision's number: 068/25/COL.")
    label = f"{c[0]:03d}/{c[1]}/COL"
    docs, entries = decision_docs(*c), register_entries(*c)
    if not docs and not entries:
        print(f"No College Decision {label} in the document database or the state aid register.")
        note(NOT_COMPLETE)
        return
    for e in entries:
        show_register(e)
    if docs:
        print(f"Documents that name {label} in the title:\n")
        show_docs(docs, a.limit)
        if len(docs) > 1:
            note("annexes, letters and other versions name the decision too: take the one that is the decision itself.")


def show_related(o: dict) -> None:
    rel, att = o.get("relatedDocuments") or [], o.get("attachments") or []
    if rel or att:
        print("\nDocuments:")
    for r in rel:
        print(doc_lines(r, rel))
    for x in att:
        print(f"  {inline(x.get('description'))}\n    {absolute(x['url'])}")
    files = [x for x in o.get("relatedLinks") or [] if re.match(r"(?i)(https?://(www\.)?eftasurv\.int)?/cms/sites/", x.get("url") or "")]
    if files and not rel and not att:
        print("\nDocuments (open with `get <link>`):")
        for x in files:
            print(f"  {inline(x.get('title')) or 'file'}\n    {absolute(x['url'])}")
    if not rel and not att and not files:
        print("\nNo document on this page. Look for it with `find` or `decision`; otherwise tell the user that ESA has not put it "
              "online here." + (f"\n{oj_help(o)}" if oj_lines(o) else ""))
    more = [f"  {inline(x.get('title')) or 'link'} | {x['url']}" for x in o.get("relatedLinks") or [] if x.get("url") and (rel or att or x not in files)]
    more += [f"  {day(x)} {inline(x.get('title'))} | {SITE}{x['alias']}" for x in o.get("relatedContent") or [] if x.get("alias")]
    if more:
        print("\nPress releases and links:\n" + "\n".join(more))


# Texts that are only in the Official Journal are read with the eurlex MCP
# server, never from here. A link or a printed reference gives either an
# identifier that `eurlex_fetch` takes, or the issue and page, which one query
# turns into a CELEX number (docs/esa.md).


def oj_ref(text: str, url: str = "") -> tuple[str, str] | tuple[str, str, int, int, int] | None:
    """("celex_id", E...), ("oj_ref", OJ:...) or ("page", series, year, issue, page)."""
    u = urllib.parse.unquote(url)
    if m := re.search(r"(?i)CELEX:(E\d{4}[A-Z]\d{4,5}(?:\(\d\d\))?(?:R\(\d\d\))?)", u):
        return "celex_id", m.group(1).upper()
    if m := re.search(r"OJ:([LC])_(\d{9})", u):
        return "oj_ref", f"OJ:{m.group(1)}_{m.group(2)}"
    if m := re.search(r"OJ\.([LC])_?\.(\d{4})\.(\d+)\.\d\d\.(\d+)", u):
        return "page", m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    if m := re.search(r"\b([LC])[ ,/]+(20[2-9]\d)/(\d{1,5})\b", text):  # one act, one number, since October 2023
        return "oj_ref", f"OJ:{m.group(1)}_{m.group(2)}{int(m.group(3)):05d}"
    issue = re.search(r"\b([LC])[ ,]*(\d{1,3})\b(?!\.)", text)
    date = re.search(r"\b\d{1,2}[.,] ?\d{1,2}\.((?:19|20)\d\d)\b", text)
    page = re.search(r"\bp\. ?(\d+)", text)
    if m := re.search(r"OJ:JO([LC])_(\d{4})_(\d+)", u):
        return "page", m.group(1), int(m.group(2)), int(m.group(3)), int(page.group(1)) if page else 0
    if issue and date:
        return "page", issue.group(1), int(date.group(1)), int(issue.group(2)), int(page.group(1)) if page else 0
    return None


def oj_name(ref: tuple) -> str:
    if ref[0] != "page":
        return f'eurlex_fetch with {ref[0]} "{ref[1]}"'
    return f"OJ {ref[1]} {ref[3]}, {ref[2]}" + (f", p. {ref[4]}" if ref[4] else "") + " (CELEX number: see the query below)"


OJ_QUERY = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?oj_issue ?page ?celex ?title WHERE {
  VALUES (?series ?year ?no ?oj_issue) {
%s
  }
  ?oj cdm:official-journal_part_of_collection_document ?series ; cdm:official-journal_year ?year ; cdm:official-journal_number ?n .
  FILTER(xsd:integer(?n) = ?no)
  ?w cdm:resource_legal_published_in_official-journal ?oj ; cdm:resource_legal_id_celex ?celex .
  FILTER(STRSTARTS(STR(?celex), "E"))
  OPTIONAL { ?e cdm:expression_belongs_to_work ?w ; cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> .
    OPTIONAL { ?e cdm:expression_title ?title }
    OPTIONAL { ?m cdm:manifestation_manifests_expression ?e ; cdm:manifestation_official-journal_part_page_first ?page } }
} ORDER BY ?oj_issue ?page LIMIT 100"""


def oj_query(refs: list[tuple]) -> str:
    """How to get from issues and pages to CELEX numbers; "" if none needs it."""
    issues = sorted({r[1:4] for r in refs if r[0] == "page"})
    if not issues:
        return ""
    rows = "\n".join(f'    (<http://publications.europa.eu/resource/authority/document-collection/OJ-{s}> "{y}"^^xsd:gYear {n} "{s} {n}, {y}")'
                     for s, y, n in issues)
    return ("\nCELEX numbers for the OJ pages above: run this with eurlex_sparql, take the row with the right issue and page, and "
            "fetch it with eurlex_fetch. No row: give the user the link or the OJ reference.\n\n" + OJ_QUERY % rows)


def oj_help(o: dict) -> str:
    """How to read a decision that is only in the Official Journal."""
    v, urls = inline(o.get("decisionOjReference")), links(o.get("decisionOjReference"))
    ref = next((r for u in urls or [""] if (r := oj_ref(v, u))), None)
    if not ref:
        return "Give the user the Official Journal reference; if they download the PDF, read it with --file."
    return (f"Read it in the Official Journal with the eurlex skill: {oj_name(ref)}. Check that the text is this decision: the OJ often "
            "has only a short notice of it, and a page can hold two. If eurlex does not have it, give the user the link; if they "
            "download the PDF, read it with --file." + ("\n" + q if (q := oj_query([ref])) else ""))


def guidelines() -> list[dict]:
    """The rows of ESA's list of state aid guidelines: section, name, adopted,
    star, and the links of the two cells as (label, url)."""
    body = node(GUIDELINES).get("body") or ""
    out, section = [], ""
    for m in re.finditer(r"(?is)<h3\b[^>]*>(.*?)</h3>|<tr\b[^>]*>(.*?)</tr>", body):
        if m.group(1) is not None:
            section = inline(m.group(1))
            continue
        cells = re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", m.group(2))
        if len(cells) != 2:  # the head of the table
            continue
        found = []
        for cell in cells:
            these: dict[str, str] = {}
            for u, label in re.findall(r'(?is)<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', cell):
                u, label = html.unescape(u), inline(label).replace("(*)", "").strip()
                if label.count("(") != label.count(")"):  # a bracket that the link cuts off
                    label = label.strip(" ()")
                key = re.sub(r"[&?]qid=\d+", "", u)
                these[key] = these.get(key) or label
            found.append(list(these.items()))
        name = inline(re.sub(r"(?i)<br\s*/?>", " ", cells[0]))
        out.append({"section": section, "name": re.sub(r"\s*\(\*\)", "", name), "star": "(*)" in name,
                    "adopted": inline(re.sub(r"(?i)<br\s*/?>", " ", cells[1])), "links": found})
    if not out:
        raise SystemExit(f"No guidelines were found on {SITE}{GUIDELINES}: has the page changed? Give the user the link, and tell them "
                         "that the skill may need an update.")
    return out


STAR = ("(*) ESA has adopted the Commission's text by reference. Read both: ESA's decision has the adaptations and the date from "
        "which it applies.")


# Links on the list that do not lead to the guidelines' own text, and rows that
# lack the original decision (December 2026). Tied to the link, so that a line
# disappears when ESA changes the link.
ELSEWHERE = {
    "E2023C0152": 'only an amendment. The guidelines: eurlex_fetch with celex_id "E2014C0216" (216/14/COL), amended by "E2014C0302" (302/14/COL)',
    "OJ:L_202502525": 'only ESA\'s decision. The framework is the Commission\'s: eurlex_fetch with celex_id "52025XC03602"',
    "Consolidated-version_-R-R-Guidelines_0.pdf": 'the original decision is not on the list: eurlex_fetch with celex_id "E2014C0321" (321/14/COL)',
    "Consolidated_version_-_Film_and_audiovisual_guidelines.pdf": 'the original decision is not on the list: eurlex_fetch with celex_id "E2014C0134" (134/14/COL)',
}
# What users call them, and a part of the name on the list.
ALSO = {
    "ipcei": "common european interest", "cisaf": "clean industrial", "ceeag": "climate", "eeag": "climate", "miljo": "environmental protection",
    "klima": "climate", "energi": "energy", "r&d": "research and development", "r&d&i": "research and development", "rdi": "research and development",
    "fou": "research and development", "forskning": "research and development", "r&r": "rescuing", "rescue": "rescuing", "aviation": "airports",
    "luftfart": "airports", "airlines": "airports", "sgei": "general economic interest", "ets": "emission allowance", "co2": "emission allowance",
    "film": "films", "cinema": "films", "bredband": "broadband", "regionalstotte": "regional", "kringkasting": "broadcasting", "rail": "railway",
    "jernbane": "railway", "shipping": "maritime", "skipsfart": "maritime", "garanti": "guarantees", "guarantee": "guarantees", "banks": "bank",
    "noa": "notion", "stottebegrepet": "notion", "sme": "smes", "smb": "smes",
}


def plain(s: str) -> str:
    """Lower case, without accents: "bredb\xe5nd" is "bredband"."""
    s = unicodedata.normalize("NFKD", norm(s)).translate({0xF8: "o", 0xE6: "ae"})
    return "".join(c for c in s if not unicodedata.combining(c))


def last_year(name: str) -> int:
    """2026 for "... 2014-2026": the name says how long they apply."""
    m = re.search(r"\b20\d\d ?[-\u2013] ?(20\d\d)\b", name)
    return int(m.group(1)) if m else 0


def cmd_guidelines(a: argparse.Namespace) -> None:
    rows, words = guidelines(), [plain(w) for w in " ".join(a.words).split()]
    hits = [r for r in rows if all(any(x in plain(r["name"] + " " + r["section"]) for x in (w, ALSO.get(w, w))) for w in words)] if words else []
    print(f"ESA's state aid guidelines, as listed at {SITE}{GUIDELINES}\n")
    if not hits:
        if words:
            print(f'No name on the list has "{" ".join(a.words)}". That does not mean that ESA has no such guidelines: look for the full name below.')
        section = None
        for r in rows:
            if r["section"] != section:
                section = r["section"]
                print(f"\n## {section} ({sum(x['section'] == section and not see_also(x) for x in rows)})")
            print(f"  {r['name']}{' (*)' if r['star'] else ''} | {r['adopted']}")
        print(f"\n{sum(not see_also(r) for r in rows)} guidelines, links that begin with \"See also\" not counted.")
        print("(*) adopted by reference to the Commission's text.\nThe texts of one: `guidelines <words of its name>`")
    refs = []
    for r in hits:
        print(f"{r['name']}\n  Section: {r['section']}\n  Adopted, according to the list: {r['adopted']}")
        if r["star"]:
            print(f"  {STAR}")
        if 0 < (y := last_year(r["name"])) <= datetime.now(timezone.utc).year:
            print(f"  CHECK WHETHER THEY STILL APPLY: the name ends with {y}. Look for a prolongation or new guidelines, and tell the user the last day.")
        for part, cell in zip(("Text", "Decision"), r["links"]):
            for u, label in cell:
                host = urllib.parse.urlsplit(absolute(u))
                if host.hostname in ("www.eftasurv.int", "eftasurv.int") and host.path.startswith("/cms/sites/"):
                    how = f'get "{absolute(u)}"'
                elif ref := oj_ref("", u):
                    refs.append(ref)
                    how = oj_name(ref) + ("" if ref[0] != "page" else f" | {u}")
                else:
                    how = f"not read by this skill: {u}"
                print(f"  {part}: {label or '(link without a name; can be an older version)'}\n    {how}")
                for key, where in ELSEWHERE.items():
                    if key in u:
                        print(f"    NOTE: {where}")
        print()
    if hits:
        note("the dates on the list are sometimes wrong: cite the date in the decision itself.")
        note("a link can lead to ESA's decision alone, or to a later amendment, without the guidelines' own text. Check that before you "
             "say what the guidelines contain (SKILL.md, \"State aid guidelines\").")
        if q := oj_query(refs):
            print(q)


def see_also(r: dict) -> bool:
    return r["name"].lower().startswith("see also")


def guideline_line(url: str) -> str:
    """What the list says about a PDF that was opened by its link."""
    try:
        rows = guidelines()
    except SystemExit:  # only an extra: the document itself can be read
        return ""
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    for r in rows:
        for u, _ in r["links"][0]:
            if urllib.parse.unquote(urllib.parse.urlsplit(u).path) == path and "eftasurv" in absolute(u):
                return f"On ESA's list of state aid guidelines, under \"{r['name']}\"." + (f" {STAR}" if r["star"] else "")
    return ""


def oj_lines(o: dict) -> list[str]:
    v = inline(o.get("decisionOjReference"))
    return [f"OJ: {v}" + "".join(f" | {u}" for u in links(o["decisionOjReference"]))] if v and v != "-" else []


def show_register(e: dict) -> None:
    o = node(e["alias"])
    print(f"State aid register: {inline(o.get('title'))}\nDecision: {number(o)}, {day(o)}"
          + (f", {c}" if (c := (o.get("country") or {}).get("name")) else "")
          + f"\nType of decision: {inline(o.get('decisionType')) or 'not given'}")
    for x in oj_lines(o):
        print(x)
    for key, name in (("decisionEeaSupplement", "EEA Supplement"), ("decisionEftaProcedure", "EFTA Court")):
        v = inline(o.get(key))
        if v and v != "-":
            print(f"{name}: {v}" + "".join(f" | {u}" for u in links(o[key])))
    print(f"Page: {SITE}{e['alias']}")
    if body := text_of_html(o.get("body", "")):
        print(f"\nESA's description:\n{body}")
    show_related(o)
    print()


def cmd_stateaid(a: argparse.Namespace) -> None:
    phrase = " ".join(a.words)
    if c := col_number(phrase):
        found = register_entries(*c)
        total = len(found)
    else:
        params = {k: v for k, v in (("q", phrase), ("country", a.country), ("year", a.year)) if v}
        found, total = listing(AID, params, a.since, AID_PAGES)
    read = len(found)
    cut = read < total and not (a.since and found and found[-1].get("date") and year(found[-1]) < a.since)
    if a.since:
        found = [r for r in found if year(r) >= a.since]
    if a.decision:
        found = [r for r in found if norm(a.decision) in norm(r.get("decisionType") or "")]
    if len(found) == 1 and not cut:
        return show_register(found[0])
    print(f"State aid register: {len(found)} decision{'s' * (len(found) != 1)}"
          + (f" (READ SO FAR: {read} of {total} in the register; the oldest are missing)" if cut else "") + "\n")
    for r in found[:a.limit]:
        court = inline(r.get("decisionEftaProcedure"))
        print(f"  {number(r):<14} {day(r)} | {inline(r.get('decisionType')) or 'type not given'} | {inline(r.get('title'))}"
              + (f" | EFTA Court: {court}" if court and court != "-" else ""))
    if len(found) > a.limit:
        print(f"\n{len(found) - a.limit} more: raise --limit, or narrow.")
    if found:
        print("\nOne decision with its documents: `decision <number>`")
    else:
        note("the words are matched as one phrase in the title and number. Try one word. New decisions can be in the document "
             "database before the register: `find <words> --type decision`.")


def cmd_competition(a: argparse.Namespace) -> None:
    cases, _ = listing(COMP, {})
    words = norm(" ".join(a.words)).split()
    hit = [c for c in cases if all(w in norm(f"{c['title']} {c.get('summary') or ''}") for w in words)]
    hit = [c for c in hit if all(w in norm(c["title"]) for w in words)] or hit
    if words and len(hit) == 1:
        o = node(hit[0]["alias"])
        print(f"Competition case: {inline(o['title'])}" + (f" (Case {number(o)})" if number(o) else "")
              + f"\nPage: {SITE}{hit[0]['alias']}\n\nESA's description:\n{text_of_html(o.get('body', ''))}")
        show_related(o)
        if number(o):
            print(f"\nAll public documents: `case {number(o)}`")
        return
    print(f"ESA's competition cases: {len(hit)}\n")
    for c in hit:
        print(f"  {inline(c['title'])}: {inline(c.get('summary'))[:160]}")
    print()
    note("a selection of cases that ESA has put on a page of its own, not all of them. For others: `find <company>`.")


def cmd_news(a: argparse.Namespace) -> None:
    phrase = " ".join(" ".join(a.words).split())
    if m := re.fullmatch(r"(?:https?://(?:www\.)?eftasurv\.int)?(/newsroom/updates/[^?#\s]+)", phrase):
        return show_news(node(m.group(1)))
    params = {k: v for k, v in (("q", phrase), ("year", a.year)) if v}
    if not params and not a.since:
        raise SystemExit("Give a word or phrase, --year or --since.")
    got, total = listing(NEWS, params, a.since)
    cut = len(got) < total and not (a.since and year(got[-1]) < a.since)
    found = [r for r in got if not a.since or year(r) >= a.since]
    if a.word:
        if not phrase:
            raise SystemExit("--word needs a word to look for.")
        cut |= len(found) > MAX_READ
        whole = whole_word(phrase)
        # the word can stand in the text only, which the list does not give
        found = [r for r in found[:MAX_READ] if whole.search(norm(f"{r.get('title') or ''} | {r.get('summary') or ''}"))
                 or whole.search(norm(text_of_html(node(r["alias"]).get("body", ""))))]
    print(f"ESA's press releases and other news{f', {phrase!r}' if phrase else ''}{' as a whole word' if a.word else ''}: {len(found)}"
          + (" READ SO FAR; there are more, so do not give this as a total. Narrow the search" if cut else "") + "\n")
    if len(found) == 1:
        return show_news(node(found[0]["alias"]))
    for r in found[:a.limit]:
        print(f"  {day(r)} | {inline(r.get('title'))}\n    {inline(r.get('summary'))[:230]}\n    {SITE}{r['alias']}")
    if len(found) > a.limit:
        print(f"\n{len(found) - a.limit} more: raise --limit, or narrow.")
    print()
    note("the words count as one phrase, looked for in the title and the text. A hit may only mention the words: read it (`news <link>`)."
         if found else "the words count as one phrase: try one word. Case numbers are mostly not in the press releases.")


def show_news(o: dict) -> None:
    print(f"{inline(o.get('title'))}\n{day(o)}" + (f" | {inline(o.get('number'))}" if o.get("number") else "")
          + f"\nURL: {SITE}{o.get('alias') or ''}\n\n{text_of_html(o.get('body', ''))}\n")
    note("a press release sums up ESA's view and is not the decision: look for the document with `find <subject>`, and say so if it is not public.")


# ---------------------------------------------------------------------------
# Implementation status


def act_params(words: list[str]) -> tuple[str, dict]:
    s = " ".join(words).strip()
    if m := re.fullmatch(r"(?i)(?:CELEX:?\s*)?(3\d{4}[A-Z]{1,2}\d{4}.*)", s):
        return f"CELEX {m.group(1).upper()}", {"celex_num": m.group(1).upper()}
    if m := re.search(r"(?<!\d)(\d{1,4})/(\d{1,4})(?!\d)", s):
        return f"EU reference {m.group(0)}", {"eu_ref": m.group(0)}
    return (f'"{s}" in the title', {"q": s}) if s else ("all acts", {})


def cmd_acts(a: argparse.Namespace) -> None:
    if a.country and a.country not in COUNTRIES:
        raise SystemExit("The database covers Norway, Iceland and Liechtenstein only: --country NO, IS or LI.")
    what, params = act_params(a.words)
    for key, v in (("impl_status_nor", a.norway), ("impl_status_icel", a.iceland), ("impl_status_liech", a.liechtenstein), ("year", a.year)):
        if v:
            params[key] = v
            what += f", EEA compliance date in {v}" if key == "year" else f", {key.removeprefix('impl_status_')} {v}"
    if not params:
        raise SystemExit("Give an act (32016R0679, 2016/679), words of its title, or a status such as --norway NON.")
    # 25 acts a page: read as many as are asked for
    found, total = listing(ACTS, params, most=max(MAX_PAGES, min(a.limit // 25 + 1, 80)))
    read = len(found)
    if ref := params.get("eu_ref"):
        if not found and (m := re.fullmatch(r"19(\d\d/\d+)", ref)):  # the site writes 96/71, not 1996/71
            ref = m.group(1)
            found, total = listing(ACTS, params | {"eu_ref": ref})
        # the filter matches part of a number: 95/46 also finds 95/467
        found = [r for r in found if re.match(rf"(19|20)?{re.escape(ref)}(?!\d)", r.get("eftasurvEuReference") or "")]
        total = len(found)
    print(f"ESA's Implementation Status Database, {what}: {total} act{'s' * (total != 1)} (looked up {datetime.now():%Y-%m-%d})\n")
    for r in found[:a.limit]:
        print(f"{r['eftasurvEuReference']} | CELEX {r['eftasurvCelexNumber']} | {r.get('eftasurvActType') or ''} | EEA compliance date "
              f"{r.get('eftasurvComplianceDate') or 'not given'}\n  {inline(r['title'])}")
        for land, short in (("Norway", "Nor"), ("Iceland", "Ice"), ("Liechtenstein", "Lie")):
            if a.country and land != COUNTRIES[a.country]:
                continue
            code = r.get(f"eftasurvImplStatus{land}") or ""
            print(f"  {land}: {code or 'no status given'}" + (f", {STATUS[code]}" if code in STATUS else "")
                  + (" (or a regulation, directly applicable there)" if code == "FUL" and land == "Liechtenstein" and r.get("eftasurvActType") == "Regulation" and not r.get("eftasurvNationalMeasuresLie") else ""))
            measures = r.get(f"eftasurvNationalMeasures{short}") or ""
            if measures and (len(found) <= 3 or a.measures):
                for line in dict.fromkeys(text_of_html(m) for m in measures.split('<div class="national-measures-wrapper">')):
                    for x in line.replace("**", "").split("\n"):
                        if x and not x.endswith(":"):  # a label with nothing after it
                            print(f"      {x}")
        print()
    if total > min(a.limit, len(found)):
        print(f"THE FIRST {min(a.limit, len(found))} OF {total} ARE SHOWN" + (f" (only {read} were read)" if read < total else "")
              + f": raise --limit to {total}, or narrow (--year, a word of the title).\n")
    if found:
        note("the status is what the State has NOTIFIED to ESA. FUL does not mean that the implementation is right: ESA or the EFTA "
             "Court can have found a breach all the same. NON does not prove a breach either: compare the compliance date.")
        note("before you say that an act is correctly implemented, look for cases: `find <act number>`, then `find <subject>` (titles "
             "often name the subject and not the act), and the EFTA Court's judgments on the act with the efta-court skill.")
    else:
        note("only acts in force that are part of the EEA Agreement are here. Whether an act has been incorporated: the eea-lex "
             "skill. An EU reference is written as in the act's own number (2016/679, 96/71, 261/2004); a CELEX number is safer.")


# ---------------------------------------------------------------------------
# Documents


def resolve(ref: str) -> dict:
    """A document number (1504424, 1618475#2), a decision number that leads to
    one document, or a link to a file on eftasurv.int."""
    if re.match(r"(?i)https?://|/cms/", ref):
        u = urllib.parse.urlsplit(absolute(ref))
        if u.hostname not in ("www.eftasurv.int", "eftasurv.int") or not u.path.startswith("/cms/sites/"):
            raise SystemExit("Only files on eftasurv.int (/cms/sites/...) are read. Give the user the link.")
        return {"title": urllib.parse.unquote(Path(u.path).name), "attachment": {"url": u.path}, "type": "", "from_url": True}
    if m := re.fullmatch(r"(?i)(?:doc(?:ument)?(?: no\.?)?\s*)?(\d{4,8})(?:#(\d+))?", ref.strip()):
        # the filter matches part of a number
        found = [r for r in listing(DOCS, {"number": m.group(1)})[0] if number(r) == m.group(1)]
        found = sorted({url_of(r): r for r in found}.values(), key=url_of)
        if m.group(2) and 0 < int(m.group(2)) <= len(found):
            return found[int(m.group(2)) - 1]
        if len(found) == 1:
            return found[0]
        if found:
            raise SystemExit(f"{len(found)} files have the number {m.group(1)}; choose one:\n"
                             + "\n".join(f"  {m.group(1)}#{i}  {inline(r['title'])} | {url_of(r).rsplit('/', 1)[-1]}" for i, r in enumerate(found, 1)))
        raise SystemExit(f"No document {m.group(1)} in the database. Is it a case number? Then: `case {m.group(1)}`. {NOT_COMPLETE}")
    if c := col_number(ref):
        docs, pages = decision_docs(*c), []
        if not docs:  # newer entries in the state aid register have their file as a related document
            pages = [node(e["alias"]) for e in register_entries(*c)]
            docs = unique([r for o in pages for r in o.get("relatedDocuments") or [] if col_pattern(*c).search(r.get("title") or "")])
        # the first number in the title is the document's own: a corrigendum
        # and an amendment name the decision that they change second
        own = [r for r in docs if (m := _ANY_NO.search(r["title"])) and col_pattern(*c).match(r["title"], m.start())]
        main = [r for r in own if not re.search(r"(?i)consolidated|corrigendum", r["title"]) and not annexed(r) and author(r) != IN]
        if len(main) == 1:
            if rest := [r for r in docs if r is not main[0]]:
                print("Other documents that name this decision (a corrigendum, an amendment or a consolidated version may matter):\n"
                      + "\n".join(f"  doc {ref_of(r, docs)}  {day(r)}  {inline(r['title'])}" for r in rest) + "\n")
            return main[0]
        if docs:
            print("\n".join(doc_lines(r, docs) for r in docs))
            raise SystemExit("\nMore than one document names this decision; choose by its doc number.")
        files = [x for o in pages for x in o.get("attachments") or []]
        if len(files) == 1:
            return {"title": files[0].get("description") or "", "attachment": {"url": files[0]["url"]}, "type": "College Decision"}
        others = unique([r for o in pages for r in o.get("relatedDocuments") or []])
        if others and not files:
            print("\n".join(doc_lines(r, others) for r in others))
            raise SystemExit("\nThe register links to these documents, but none names the decision's number in its title. Choose by doc number.")
        if pages and not files and (oj := [x for o in pages for x in oj_lines(o)]):
            raise SystemExit(f"ESA's site has no PDF of {c[0]:03d}/{c[1]}/COL, but the decision is in the Official Journal:\n  "
                             + "\n  ".join(oj) + "\n" + "\n".join(oj_help(o) for o in pages if oj_lines(o)))
        raise SystemExit((f"The register has {len(files)} files for it; open one by its link:\n"
                          + "\n".join("  " + absolute(x["url"]) for x in files)) if files else
                         f"No document found for {c[0]:03d}/{c[1]}/COL. Try `decision`. {NOT_COMPLETE}")
    raise SystemExit("Give a document number (as `find` and `case` print it), a decision number (068/25/COL) or a link to the file.")


def text_of(pdf: Path, txt: Path) -> str:
    if not _has_content(txt):
        _write(txt, pt.extract(pdf).encode("utf-8"))
    return txt.read_bytes().decode("utf-8", "replace")


def fetch(url: str) -> tuple[Path, str]:
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    name = re.sub(r"[^\w.-]+", "_", Path(path).stem)[:80] + "-" + hashlib.sha1(path.encode()).hexdigest()[:6]
    pdf, txt = cache_dir() / "docs" / (name + ".pdf"), cache_dir() / "docs" / (name + ".txt")
    if REFRESH or not _has_content(pdf):
        data = request(absolute(url), timeout=150)
        if b"%PDF" not in data[:1024]:
            raise SystemExit(f"Not a PDF, so this script does not read it. Give the user the link:\n{absolute(url)}")
        _write(pdf, data)
        txt.unlink(missing_ok=True)
    return pdf, text_of(pdf, txt)


_DECISION_HEAD = re.compile(r"EFTA\s+SURVEILLANCE\s+AUTHORITY\s+(?:DELEGATED\s+)?DECISION\s+(?:\*\s*)?of\s+(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})")


def first_page_date(text: str) -> str:
    """The date in the head of a College Decision, or ""."""
    m = _DECISION_HEAD.search(text[:1500])
    return " ".join(m.group(1).split()) if m else ""


# "Decision No: 083/20/COL" on a line of its own in the head: the document is a
# College Decision (or a formal step or annex adopted by one), also when it is
# written as a letter ("Brussels, 4 June 2020 ... Subject: ..."). A cover letter
# can name the decision there too: only its title tells.
_HEAD_NO = re.compile(r"(?mi)^[ \t]*Dec(?:ision|\.)?[ \t]*No[:.]?[ \t]*(\d{1,4}/\d{2,4})/C.L\b[ \t]*$")
_HEAD_DOC = re.compile(r"(?mi)^[ \t]*(?:Document|Event)[ \t]+No[:.]?[ \t]*(\d{5,8})[ \t]*$")
_HEAD_DATE = re.compile(r"(?m)\bBrussels,[ \t]+(\d{1,2}[ \t]+[A-Z][a-z]+[ \t]+\d{4})\b")


def first_page(text: str, title: str = "") -> tuple[str, str, str]:
    """(decision number, date, document number) in the head of a College
    Decision, or empty strings."""
    head = text.split("\f")[0][:1500]
    if not (m := _HEAD_NO.search(head)):
        return "", first_page_date(text), ""
    date, no = first_page_date(text) or (d.group(1) if (d := _HEAD_DATE.search(head)) else ""), _HEAD_DOC.search(head)
    if re.search(r"(?i)cover letter", title):
        return "", "", ""
    return m.group(1), " ".join(date.split()), no.group(1) if no else ""


def record_differs(r: dict, date: str, doc_no: str) -> str:
    """Where the head of a decision gives another date or document number than
    the database, which often has those of the published version."""
    out = []
    try:
        if date and r.get("date") and datetime.strptime(date, "%d %B %Y").strftime("%Y-%m-%d") != day(r):
            out.append(date)
    except ValueError:  # a misread month
        pass
    if doc_no and number(r) and doc_no != number(r):
        out.append(f"Document No {doc_no}")
    return ", ".join(out)


def open_doc(a: argparse.Namespace, ref: str | None) -> tuple[Path, str]:
    """Fetch and introduce a document (or the user's own PDF)."""
    if a.file:
        pdf = Path(a.file)
        if not pdf.is_file():
            raise SystemExit(f"No such file: {pdf}")
        st = pdf.stat()
        key = hashlib.sha1(f"{pdf.resolve()}{st.st_size}{st.st_mtime}".encode()).hexdigest()[:10]
        text = text_of(pdf, cache_dir() / "docs" / f"file-{key}.txt")
        print(f"The user's file: {pdf}")
    else:
        if not ref:
            raise SystemExit("Give the document, or --file with a PDF.")
        r = resolve(ref)
        pdf, text = fetch(url_of(r))
        print(inline(r["title"]))
        dec_no, head_date, head_doc = first_page(text, r.get("title") or "")
        dated = "" if r.get("date") else head_date
        listed = guideline_line(url_of(r)) if r.get("from_url") and not dated else ""
        if not r.get("from_url"):
            print(" | ".join(x for x in (" ".join(r["type"].split()), "" if dated else day(r), f"case {inline(r['caseNumber'])}" if r.get("caseNumber") else "",
                                         f"Document No {number(r)}" if number(r) else "") if x))
        print(f"URL: {absolute(url_of(r))}\n"
              + (f"Decision of {dated}, from its first page. " if dated else "")
              + (listed or AUTHOR_LINE[ESA if dec_no and author(r) in (ESA, UNKNOWN) or dated and author(r) == UNKNOWN else "letter" if author(r) == ESA and _LETTER.search(" ".join(r["type"].split())) else author(r)]))
        if dec_no and (x := record_differs(r, head_date, head_doc)):
            print(f"THE FIRST PAGE SAYS: {x}. Cite that; the database's own date and number can be those of the published version.")
        if x := disagrees(r):
            print(f"TITLE AND DATABASE DISAGREE: {x}. Go by the document itself, and tell the user.")
        if annexed(r):
            print("By its title an annex or an accompanying text, not the decision itself.")
    if pt.is_ocr(pdf, text):
        print(pt.OCR_TEXT)
    if pt.is_scan(text):
        print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images (pdftoppm -r 110 -png), or give the "
              "user the link.")
    elif bare := pt.textless_pages(pdf, text):
        more = f" and {len(bare) - 30} more" if len(bare) > 30 else ""
        print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))}{more} (scanned or blacked out). Their content is "
              "missing below: look at them as images (pdftoppm -r 110 -png -f N -l N).")
    return pdf, text


# What pdf_text.py needs to know about ESA's documents.
#
# Section headings are "2.1.2 Selectivity" or "II. ASSESSMENT"; a line that
# opens with "5)" or "(e)" is an item in a list and must not pass for one.
# In letters and older decisions the only numbers are those of sections, of
# questions or of a list: they are not paragraphs.

pt._HEADING = re.compile(r"(?!pp?\.)(?:[IVXL]{1,6}\.|[A-Za-z]\.|\d{1,2}(?:\.\d{1,2})+\.?|\d{1,2}\.)\s+\S")
pt._CAPITAL = re.compile(r"\W*[\w.]+\W+[^\W\d_a-z\u00DF-\u00F6\u00F8-\u00FF]")
_checked, _headings, _own_end = pt._checked, pt.headings, pt._own_end
_SECTION = re.compile(r"(?:\d{1,2}(?:\.\d{1,2})*\.?|[IVXL]{1,6}\.)\s+[^\W\d_a-z]\w|\d{1,2}(?:\.\d{1,2})+\.?\s+\d+ ?%?\s+[^\W\d_]")
# A heading without a number: a capital first, no digit or full stop last, and
# above it the end of a sentence (perhaps with a footnote mark) or nothing.
_BARE_HEADING = re.compile(r"(?!(?:Table|Figure|Total)\b)[^\W\d_a-z].{3,}[^\W\d_][?)]?$")
# "6 Conclusion": a line of its own, after a blank line. Footnotes look alike,
# but end in a full stop or a figure, or fill the line and go on below.
_PLAIN_NUMBER = re.compile(r"(?m)(?:(?<=\n\n)|(?<=\f))\d{1,2} [^\W\d_a-z](?:[^\n.;:,]{3,70}[^\W\d_][?)]?(?=\n\n)|[^\n.;:,]{3,45}[^\W\d_][?)]?(?=\n[^\W\d_a-z]))")
_SENTENCE_END = re.compile(r"[.?!:][\"”')\]]*\s?\d{0,3}$")


_DATE_LINE = re.compile(r"\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}")


def _are_notes(text, run):
    """Footnotes "(1) ..." look like paragraphs, but most of them have their
    mark "... States (1)" above them on the same page."""
    marked = 0
    for n, p in run:
        page = text[text.rfind("\f", 0, p) + 1:p]
        marked += bool(re.search(rf"[^\s(][ \xa0]?\({n}\)", page) and re.match(r"\s*\(", text[p:p + 9]))
    return 2 * marked > len(run)


def _only_paragraphs(text, start, end):
    out, bare = _checked(text, start, end)
    if out:
        if _are_notes(text, out):
            return [], False
        between = len(text[out[0][1]:out[-1][1]].split()) / max(len(out) - 1, 1)
        if between > WORDS_PER_NUMBER or len(out) < 8 and len(text[start:end].split()) / len(out) > WORDS_PER_NUMBER:
            return [], False
        if len(out) < 25 and len(text[start:out[0][1]].split()) > LATE * len(text[start:end].split()):
            return [], False  # a quoted list, questions, an enclosure or the operative part
    return out, bare


def _with_sections(text, start, end, paras):
    """Also the headings right above a numbered paragraph with no blank line
    before them, several in a row, or over two lines."""
    found, own = dict(_headings(text, start, end, paras)), {p for _, p in paras}
    for m in _PLAIN_NUMBER.finditer(text, start, end):
        if m.start() not in own:
            found.setdefault(m.start(), m.group(0))
    for _, p in paras:
        if not start <= p <= end:
            continue
        below: list[str] = []
        at = p
        above = text[max(start, p - 700):p].rstrip().split("\n")
        line, before = above[-1].strip(), above[-2].strip() if len(above) > 1 else "."
        begin = text.rfind(above[-1], 0, p) + len(above[-1]) - len(above[-1].lstrip())
        if len(line) <= 110 and "\f" not in above[-1] and begin not in own and _BARE_HEADING.match(line) and (not before or _SENTENCE_END.search(before)):
            found.setdefault(begin, line)
        for line in reversed(text[max(start, p - 700):p].rstrip().split("\n")):
            at = text.rfind(line, 0, at)
            words, begin = line.strip(" \f"), at + len(line) - len(line.lstrip())
            if not words or begin in own or "\f" in line or re.search(r"[.,;:]\W*$", words) or len(below) > 2:
                break
            below.insert(0, words)
            if _SECTION.match(words):
                found[begin] = " ".join(below)
                below = []
    return sorted((p, h) for p, h in found.items() if not _DATE_LINE.fullmatch(h.strip()))  # the date at the head of each page


@lru_cache(maxsize=4)
def _all_headings(text: str) -> tuple[tuple[int, str], ...]:
    return tuple(pt.headings(text, 0, len(text), [x for run in pt.parts(text) for x in run]))


def _without_next_heading(text, a, b):
    """A paragraph ends before the headings of the next one: pdf_text.py then
    prints them apart, as "[heading: ...]"."""
    b = _own_end(text, a, b)
    for p, h in reversed([x for x in _all_headings(text) if a < x[0] < b]):
        if " ".join(text[p:b].split()) != h:
            break
        b = p
    return b


pt._own_end = _without_next_heading
pt._checked, pt.headings = _only_paragraphs, _with_sections


def other_numbers(text: str) -> str:
    """What to say when the text has numbers, but not of paragraphs."""
    run = _checked(text, 0, None)[0]
    return (f"NO NUMBERED PARAGRAPHS: the numbers {run[0][0]}-{run[-1][0]} that open lines here are footnotes, section headings, questions, a list or the operative part. "
            "Never cite them as \"para.\"; cite by section or question and page (`page`)." if run else
            "No numbered paragraphs, as in most reasoned opinions and letters: cite by section and page (`page`).")


BARE = ("CHECK THE NUMBERS: they have no full stop or bracket here, so they may be footnotes or line numbers instead of paragraphs. "
        "Look at the page before citing one.")


def cmd_get(a: argparse.Namespace) -> None:
    pdf, text = open_doc(a, a.doc)
    out = cache_dir() / "docs" / (pdf.stem + ".txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    print(f"PDF:  {pdf}\nText: {out}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if pt.is_scan(text):
        return
    if pt.paragraphs(text):
        print(pt.numbering(text))
        if pt.bare_numbers(text):
            print(BARE)
    else:
        print(other_numbers(text))


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para DOC 55` or, with --file, `para 55`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the document and the numbers; with --file, the numbers only.")


def cmd_para(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    _, text = open_doc(a, ref)
    if not pt.paragraphs(text):
        raise SystemExit("\n" + other_numbers(text))
    if pt.bare_numbers(text):
        print(BARE)
    for i, (lo, hi) in enumerate(wanted):
        print("\n" + pt.para_text(text, lo, hi, part=a.part, note=not i))


def cmd_page(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    if any(lo < 1 for lo, _ in wanted):
        raise SystemExit("PDF pages are counted from 1.")
    _, text = open_doc(a, ref)
    pages, printed = text.split("\f"), pt.printed_pages(text)
    for lo, hi in wanted:
        for n in range(lo, min(hi, lo + 19) + 1):
            if n > len(pages) - 1:
                print(f"\nThe PDF has {len(pages) - 1} pages.")
                break
            p = pt.page_name(text, sum(len(x) + 1 for x in pages[:n - 1]), printed)
            print(f"\n[PDF page {n}{f', printed page {p}' if p else ''}]\n{pages[n - 1].strip()}")
        if hi > lo + 19 and len(pages) - 1 > lo + 19:
            print(f"\n[STOPPED at PDF page {lo + 19}, at most 20 at a time: go on with {lo + 20}-{min(hi, len(pages) - 1)}]")


def cmd_grep(a: argparse.Namespace) -> None:
    phrase = " ".join(a.target if a.file else a.target[1:])
    if not norm(phrase):
        raise SystemExit("Give the document and the phrase; with --file, the phrase only.")
    refs = [None] if a.file else [x for x in a.target[0].split(",") if x]
    limit, hits, failed = a.limit or (10 if len(refs) == 1 else 4), 0, []
    for ref in refs:
        if len(refs) > 1:
            print(f"\n=== {ref}")
        try:
            hits += grep_one(a, ref, phrase, limit)
        except SystemExit as e:
            if len(refs) == 1 or str(e).startswith("BLOCKED"):
                raise
            print(e)
            failed.append(ref)
    print()
    if failed:
        note(f"NOT SEARCHED: {', '.join(failed)}. Say so to the user.")
    if hits:
        note("[under: ...] is the nearest heading above, guessed from the layout. Decisions give the arguments of the State and the "
             "complainant at length: read upwards before you say whose view it is.")
    else:
        note("only this form of the words was looked for: try another form, or one word of it.")


def grep_one(a: argparse.Namespace, ref: str | None, phrase: str, limit: int) -> int:
    _, text = open_doc(a, ref)
    if pt.is_scan(text):
        raise SystemExit("A scan without text cannot be searched.")
    n, found = pt.excerpts(text, phrase, 10 ** 6, heads=True)
    ex, groups = pt.spread(found, limit)
    print(f"\n{pt.times(n)} of {phrase!r} in this document" + (f", in {len(found)} passage{'s' * (len(found) != 1)} (those in one paragraph count as one)"
                                                              if len(found) < n and len(ex) == len(found) else "") + (f"; {len(ex)} of {len(found)} passages shown (--limit N shows more):"
                                                              if len(found) > len(ex) else ":" if ex else "."))
    for x in groups[:40]:
        print(f"    {x}")
    for x in ex:
        print(f"  - {x}")
    return n


def cmd_cache(a: argparse.Namespace) -> None:
    docs = list((cache_dir() / "docs").glob("*.pdf"))
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; answers of "
          f"the site are kept {PAGE_TTL // 3600} hours (--refresh asks again)")


# ---------------------------------------------------------------------------


def country(s: str) -> str:
    v = norm(s)
    for code, name in (COUNTRIES | OLD_STATES).items():
        if v in (code.lower(), name.lower()) or v == {"NO": "norge", "IS": "island"}.get(code):
            return code
    raise argparse.ArgumentTypeError(f"unknown country {s!r}: use NO, IS or LI")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ignore the cache")
    doc = argparse.ArgumentParser(add_help=False)
    doc.add_argument("--file", help="a PDF the user downloaded, instead of a document number")
    when = argparse.ArgumentParser(add_help=False)
    when.add_argument("--country", type=country, metavar="NO|IS|LI")
    when.add_argument("--year", type=int)
    when.add_argument("--since", type=int, metavar="YEAR")
    ap = argparse.ArgumentParser(prog="esa.py", description="Documents of the EFTA Surveillance Authority")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *parents, limit=0):
        p = sub.add_parser(name, parents=[common, *parents], help=help_)
        p.set_defaults(fn=fn)
        if limit:
            p.add_argument("--limit", type=int, default=limit)
        return p

    p = add("find", cmd_find, "the public document database, by title or case name", when, limit=20)
    p.add_argument("words", nargs="*")
    p.add_argument("--type", help="one of: " + ", ".join(TYPES) + "; or a part of the type's name")
    p.add_argument("--word", action="store_true", help="only whole words: NAV, but not navigation")
    p = add("news", cmd_news, "ESA's press releases, by words in the title and text; or one by its link", limit=20)
    p.add_argument("words", nargs="*")
    p.add_argument("--year", type=int)
    p.add_argument("--since", type=int, metavar="YEAR")
    p.add_argument("--word", action="store_true", help="only whole words; opens each hit, so it can take a minute")
    p = add("case", cmd_case, "every public document in a case, in order of date", limit=100)
    p.add_argument("number")
    p.add_argument("--esa-only", action="store_true", help="only documents whose type says that they are from ESA")
    p = add("decision", cmd_decision, "a College Decision by its number", limit=20)
    p.add_argument("number", nargs="+")
    p = add("stateaid", cmd_stateaid, "the state aid register", when, limit=30)
    p.add_argument("words", nargs="*")
    p.add_argument("--decision", metavar="TYPE", help='part of the type of decision ("opening", "negative", "no objections")')
    p = add("guidelines", cmd_guidelines, "ESA's state aid guidelines, and how to read each")
    p.add_argument("words", nargs="*", help="words of the name, in any order")
    p = add("competition", cmd_competition, "ESA's pages on competition cases")
    p.add_argument("words", nargs="*")
    p = add("acts", cmd_acts, "implementation status of an EEA act in the three States", limit=10)
    p.add_argument("words", nargs="*", help="CELEX number, EU number or words of the title")
    for land in ("norway", "iceland", "liechtenstein"):
        p.add_argument(f"--{land}", choices=list(STATUS), type=str.upper)
    p.add_argument("--country", type=country, metavar="NO|IS|LI", help="show only this State")
    p.add_argument("--year", type=int, help="year of the EEA compliance date, not of the act")
    p.add_argument("--measures", action="store_true", help="show the national measures also in a long list")
    p = add("get", cmd_get, "download a document and its text", doc)
    p.add_argument("doc", nargs="?")
    p = add("para", cmd_para, "print numbered paragraphs", doc)
    p.add_argument("target", nargs="+", metavar="DOC 55-58")
    p.add_argument("--part", type=int, default=0, help="another numbered part of the same PDF, as `get` lists them")
    p = add("page", cmd_page, "print pages of the PDF", doc)
    p.add_argument("target", nargs="+", metavar="DOC 4-6")
    p = add("grep", cmd_grep, "passages with a phrase in one document or several", doc)
    p.add_argument("--limit", type=int, default=0, help="passages per document (10; 4 when several)")
    p.add_argument("target", nargs="+", metavar="DOC[,DOC] phrase")
    add("cache", cmd_cache, "where the downloaded files are")
    ap.commands = sub.choices
    return ap


def main(argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap, argv = build_parser(), sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ap.commands:  # options may stand anywhere, also between the words
        a = ap.commands[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = ap.parse_args(argv)
    REFRESH = a.refresh
    try:
        a.fn(a)
        sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main())
