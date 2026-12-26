#!/usr/bin/env python3
"""itlos.py - case law of the International Tribunal for the Law of the Sea,
read live from www.itlos.org. Stdlib only; PDF text comes from `pdftotext`
(poppler) or else `pypdf`. How the site behaves: docs/itlos.md in the repo.

Cache layout (under the resolved cache dir):

  pages/<hash>.html      case list, case pages, search form ... (PAGE_TTL)
  docs/<name>.pdf|.txt   documents and their text (pages split by form feeds)
  downloads.log          times of the last hour's PDF downloads
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from source_text import SPACES, finish, fold, mark_emphasis, mark_lists, mark_superscripts  # noqa: E402

SITE = "https://www.itlos.org"
USER_AGENT = "itlos-skill/0.2.4 (+https://github.com/StianOby/claude-legal-tools)"
PAGE_TTL = 86400
PAGES = {
    "en": {"list": "/en/main/cases/list-of-cases/", "docket": "/en/main/cases/docket/",
           "advisory": "/en/main/cases/advisory-proceedings/",
           "search": "/en/main/advanced-search/"},
    "fr": {"list": "/fr/main/affaires/role-des-affaires/", "search": "/fr/main/recherche-de-documents/"},
}
HEARINGS = "/en/main/cases/schedule-of-hearings/"
DIGEST = "/en/main/resources/digest-of-jurisprudence/"
AGREEMENTS = "/en/main/jurisdiction/international-agreements-conferring-jurisdiction-on-the-tribunal/"
DECLARATIONS = ("/en/main/jurisdiction/declarations-of-states-parties/"
                "declarations-made-by-states-parties-under-article-{}/")

MTDSG = "https://treaties.un.org/Pages/ViewDetailsIII.aspx?src=TREATY&mtdsg_no=XXI-6&chapter=21&Temp=mtdsg3&clang=_en"

# The search form's own filter values, the same on the English and French site.
TYPES = {"judgment": "20", "advisory-opinion": "92", "order": "19", "opinion": "21", "written": "16",
         "oral": "17", "submissions": "18", "application": "6", "institution": "100", "report": "98",
         "request-advisory-opinion": "15", "request-provisional-measures": "102", "special-agreement": "14"}
DECISIONS = ("judgment", "advisory-opinion", "order", "opinion")
# What classify() can give a document on a case page (coarser than the form).
DOC_TYPES = ("judgment", "advisory-opinion", "order", "opinion", "written", "oral", "submissions",
             "special-agreement", "report", "press", "other")
PHASES = {"advisory": "4", "contentious": "7", "counter-claims": "11", "discontinuance": "13",
          "intervention": "12", "preliminary-objections": "10", "prompt-release": "8",
          "provisional-measures": "9"}


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("ITLOS_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "itlos"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "itlos"
    else:
        p = Path.home() / ".cache" / "itlos"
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
    path = urllib.parse.quote(u.path, safe="/%()&,;=+@!'~")
    return urllib.parse.urlunsplit((u.scheme, u.netloc, path, u.query, ""))


def request(url: str, data: bytes | None = None, timeout: int = 60) -> bytes:
    url = absolute(url)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 405, 429):
                raise SystemExit(f"BLOCKED: itlos.org answered HTTP {e.code} for {url}")
            if e.code < 500 or attempt == 2:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == 2:
                raise SystemExit(f"Could not reach {url}: {e}")
        time.sleep(1)
    raise AssertionError


REFRESH = False


def page(path: str) -> str:
    """A page of the site, from the cache when younger than PAGE_TTL."""
    f = cache_dir() / "pages" / (hashlib.sha1(path.encode()).hexdigest()[:16] + ".html")
    if not REFRESH and _has_content(f) and time.time() - f.stat().st_mtime < PAGE_TTL:
        return f.read_text(encoding="utf-8", errors="replace")
    raw = request(path)
    _write(f, raw)
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# Markup -> text


def content(s: str) -> str:
    """The page's own content, without menus and footer."""
    i = s.find('class="fs-content-container"')
    s = s[s.find(">", i) + 1:] if i >= 0 else s
    for end in ("<!-- /CONTENT PART -->", "</main>"):
        if (j := s.find(end)) >= 0:
            return s[:j]
    return s


def html_to_text(s: str) -> str:
    s = re.sub(r"(?s)<!--.*?-->|<(script|style)\b.*?</\1>", "", s)
    s = re.sub(r"\s+", " ", s)
    s = mark_superscripts(mark_emphasis(mark_lists(s)))
    s = re.sub(r"(?i)</t[dh]>\s*(?=<t[dh]\b)", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</?(p|div|h[1-6]|ul|ol|li|table|tr|hr|header)\b[^>]*>", "\n", s)
    s = finish(html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES))
    return re.sub(r"\n{2,}", "\n", re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", s))).strip()


def inline(s: str) -> str:
    """A title: one line, no emphasis markers."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES)).strip()


APOSTROPHE = chr(0x2019)
_QUOTES = {**dict.fromkeys((0x2018, 0x2019, 0x201B, 0xB4, 0x60, 0x2BC), "'"),
           **dict.fromkeys((0x201C, 0x201D, 0x201E, 0xAB, 0xBB), '"'),
           **dict.fromkeys((0x2010, 0x2011, 0x2012, 0x2013, 0x2014), "-"), 0xAD: None}


def norm(s: str) -> str:
    """For matching only: case, accents, quote and dash forms, whitespace."""
    s = unicodedata.normalize("NFKD", fold(s).translate(_QUOTES))
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).casefold().strip()


# ---------------------------------------------------------------------------
# Cases


_CASE_LINK = re.compile(r'(?s)<h3 class="header">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>\s*<h3[^>]*>(.*?)</h3>')


def parse_case_list(s: str) -> list[dict]:
    out = []
    for href, lab, title in _CASE_LINK.findall(content(s)):
        nums = [int(n) for n in re.findall(r"\d+", inline(lab))]
        if nums:
            out.append({"numbers": nums, "title": inline(title), "url": html.unescape(href)})
    return out


def case_list(lang: str = "en") -> list[dict]:
    out = parse_case_list(page(PAGES[lang]["list"]))
    if not out:
        raise SystemExit(f"No cases found on {absolute(PAGES[lang]['list'])}: has the page changed?")
    return out


def label(c: dict) -> str:
    return "No. " + " & ".join(map(str, c["numbers"]))


_CASE_NO = re.compile(r"\s*(?:cases?|affaires?)?\s*(?:nos?\.?|c|a)?\s*(\d{1,3})(?:\s*(?:&|and|et|-)\s*\d+)?\s*", re.I)


def resolve_case(query: str, cases: list[dict]) -> dict:
    """A number in any form (25, "No. 25", C25) or words of the title."""
    if m := _CASE_NO.fullmatch(query):
        for c in cases:
            if int(m.group(1)) in c["numbers"]:
                return c
        raise SystemExit(f"There is no Case No. {m.group(1)} on the Tribunal's list (it goes to No. "
                         f"{max(max(c['numbers']) for c in cases)}).")
    q = norm(query).replace("ivory coast", "cote d'ivoire")
    if re.fullmatch(r"3\s*(?:/|and|&|-)\s*4", q) or re.fullmatch(r"(?:m/v )?saiga(?: \(?no\.? ?[12]\)?)", q) or q == "cosis":
        want = 31 if q == "cosis" else 3 if q[0] == "3" else 1 if "1" in q else 2
        return next(c for c in cases if want in c["numbers"])
    words = re.findall(r"\w+", q)
    words = [w for w in words if w not in ("v", "c", "the", "case", "m")] or words
    hit = [c for c in cases if all(re.search(r"\b" + re.escape(w), norm(c["title"])) for w in words)]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        raise SystemExit(f"No case title matches {query!r}. Run `cases` for the list.")
    raise SystemExit("More than one case matches; give the number:\n" +
                     "\n".join(f"  {label(c)}  {c['title']}" for c in hit))


_TOKEN = re.compile(r'(?s)<(h[2-6])\b[^>]*>(.*?)</\1>|<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>')


def classify(section: str, title: str) -> str:
    """The document type (DOC_TYPES) from the page's heading and the title."""
    s, t = norm(section), norm(title)
    if s.startswith(("press", "communique")) or t.startswith(("itlos/press", "tidm/presse")):
        return "press"
    for pat, kind in ((r"final submission|conclusions finales", "submissions"),
                      (r"oral|(?:pieces de la )?procedure orale|questions", "oral"),
                      (r"special agreement|compromis", "special-agreement"), (r"rep|rapport", "report")):
        if re.match(pat, s):
            return kind
    if re.match(r"judgment|order|advisory opinion|arret|ordonnance|avis consul?tatif", s):
        if re.search(r"issent|separate|individuel|joint|declaration", t):
            return "opinion"
        for pat, kind in ((r"judgment|arret", "judgment"), (r"order|ordonnance", "order"),
                          (r"advisory opinion|avis consul?tatif", "advisory-opinion")):
            if re.match(pat, t):
                return kind
        return "opinion" if re.search(r"opini?on", t) else "other"
    return "written"


def parse_case_page(s: str, own_url: str = "") -> tuple[str, list[dict], list[tuple[str, str]]]:
    """(overview, documents, sub-pages). The overview's links are not used:
    some of them are dead (Case No. 25)."""
    s = content(s)
    overview = ""
    if m := re.search(r'(?s)<div class="card-body">(.*?)<!-- /TEXT -->', s):
        overview = html_to_text(m.group(1))
        s = s[:m.start()] + s[m.end():]
    docs, subs, section, seen = [], [], "", set()
    for m in _TOKEN.finditer(s):
        if m.group(1):
            if (h := inline(m.group(2))) and "<button" not in m.group(2):
                section = h
            continue
        href, text = html.unescape(m.group(3)), inline(m.group(4))
        path = urllib.parse.urlsplit(href).path
        if path.lower().endswith(".pdf"):
            if path in seen and docs and docs[-1]["url"] == path and docs[-1]["title"].endswith("-"):
                docs[-1]["title"] += " " + text  # one title in two links
            if path in seen or not text:
                continue
            seen.add(path)
            # Case No. 1 has <a>D</a><a>issenting opinion ...</a>
            cut = re.search(r">(\w)</a>$", s[max(m.start() - 60, 0):m.start()])
            docs.append({"section": section, "title": (cut.group(1) if cut else "") + text, "url": path})
        elif (re.search(r"/(list-of-cases|role-des-affaires)/.+/", path) and "#" not in href
              and "webcast" not in path and path != urllib.parse.urlsplit(own_url).path
              and path not in [p for _, p in subs]):
            subs.append((text, path))
    for d in docs:
        d["type"] = classify(d["section"], d["title"])
    return overview, docs, subs


def load_case(c: dict, cases: list[dict]) -> dict:
    overview, docs, subs = parse_case_page(page(c["url"]), c["url"])
    others = {urllib.parse.urlsplit(o["url"]).path for o in cases}
    for text, path in subs:
        if path in others:
            continue
        have = {d["url"] for d in docs}
        docs += [d | {"phase": text} for d in parse_case_page(page(path), path)[1] if d["url"] not in have]
    docs.sort(key=lambda d: d["type"] == "press")  # last, so that the numbers shown without --press have no gaps
    for i, d in enumerate(docs, 1):
        d["n"] = i
    return c | {"overview": overview, "docs": docs}


def print_docs(docs: list[dict]) -> None:
    last = None
    for d in docs:
        head = (d.get("phase", ""), d["section"])
        if head != last:
            print(f"\n{' / '.join(x for x in head if x)}")
            last = head
        print(f"  [{d['n']}] ({d['type']}) {d['title']}")


# ---------------------------------------------------------------------------
# Documents


# More than BULK_LIMIT PDFs within an hour needs the user's word (--bulk).
BULK_LIMIT, BULK_PAUSE = 60, 2.0


def download_brake(bulk: bool) -> None:
    log, now = cache_dir() / "downloads.log", time.time()
    try:
        recent = [float(t) for t in log.read_text().split() if now - float(t) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= BULK_LIMIT:
        if not bulk:
            raise SystemExit(f"STOPPED: {len(recent)} PDFs downloaded from itlos.org in the last hour. Ask the user "
                             "before going on: say how many more documents you would fetch and why. If they agree, "
                             "or asked for exactly these documents, rerun with --bulk.")
        time.sleep(BULK_PAUSE)
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]).encode())


def extract(pdf: Path) -> str:
    """The text, each page ending in a form feed. With poppler (which Cowork
    has) only -layout is faithful: -raw drops spaces between words in many of
    these PDFs, and the default mode drops every hyphen at a line end, also in
    "non-appearance". The spaces -layout indents and aligns with go."""
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=False)
        if r.returncode and not r.stdout.strip():  # not a scan: pdftotext could not read the file
            why = r.stderr.decode("utf-8", "replace").strip() or f"exit code {r.returncode}"
            raise SystemExit(f"NO TEXT: pdftotext could not read {pdf} ({why}). This does not mean that the PDF is a scan.")
        text = r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").translate(SPACES)
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"(?m)(?:^|(?<=\f)) +| +$", "", re.sub(r" {2,}", " ", text)))
    try:
        from pypdf import PdfReader  # type: ignore
    except ModuleNotFoundError:
        raise SystemExit("No PDF text tool: install poppler (pdftotext), or `pip install pypdf`.")
    return "".join((p.extract_text() or "") + "\f" for p in PdfReader(str(pdf)).pages).translate(SPACES)


def fetch(url: str, bulk: bool = False) -> tuple[Path, str]:
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    stem = re.sub(r"[^\w.-]+", "_", Path(path).stem)[:80] + "-" + hashlib.sha1(path.encode()).hexdigest()[:6]
    pdf = cache_dir() / "docs" / (stem + ".pdf")
    txt = cache_dir() / "docs" / (stem + ".txt")
    if REFRESH or not _has_content(pdf):
        download_brake(bulk)
        data = request(url, timeout=180)
        if not data.startswith(b"%PDF"):
            raise SystemExit(f"{absolute(url)} did not return a PDF.")
        _write(pdf, data)
        txt.unlink(missing_ok=True)
    if not _has_content(txt):
        _write(txt, extract(pdf).encode("utf-8"))
    return pdf, txt.read_bytes().decode("utf-8", "replace")


def is_scan(text: str) -> bool:
    return len(text.strip()) < 100 * max(text.count("\f"), 1)


def textless_pages(pdf: Path, text: str) -> list[int]:
    """Pages that hold an image but next to no text: a scan inside an
    otherwise readable PDF, or a map. Blank pages are left out if pdfimages
    can tell."""
    bare = [i for i, p in enumerate(text.split("\f")[:-1], 1) if len("".join(p.split())) < 40]
    if bare and shutil.which("pdfimages"):
        r = subprocess.run(["pdfimages", "-list", str(pdf)], capture_output=True, check=False)
        size: dict[int, float] = {}
        for m in re.finditer(r"(?m)^\s*(\d+)\s+\d+\s.*\s([\d.]+)([BKM])\s+\S+\s*$", r.stdout.decode("ascii", "replace")):
            size[int(m.group(1))] = (size.get(int(m.group(1)), 0)
                                     + float(m.group(2)) * {"B": 1, "K": 1024, "M": 1024 ** 2}[m.group(3)])
        bare = [i for i in bare if size.get(i, 0) > 2000]  # a blank page's scan is smaller
    return bare


def official_citation(text: str) -> str:
    """As printed. The fonts of some PDFs turn "ffi" into a ligature or into
    "fff\N{LATIN SMALL LIGATURE IJ}i", so the label is matched loosely."""
    m = re.search(r"O[^\s:]{1,6}cial\s+citation\s*:?\s*(.+?)\s*(?:-{3,}|Mode\s+o\S{1,6}ciel)",
                  "".join(text.split("\f")[:6]), re.S | re.I)
    return re.sub(r"\s+", " ", m.group(1)) if m else ""


def citation_lines(case: dict, doc: dict, text: str) -> str:
    """The official citation with its caveat, or what to do without one."""
    if doc["type"] not in DECISIONS:
        return ("Not a decision: its page numbers are NOT those of the ITLOS Reports. Cite the pleading or record by "
                "name, date and its own paragraph or page.")
    if cit := official_citation(text):
        scan = " (a scanned volume: check the page number, OCR misreads it)" if min(case["numbers"]) <= 10 else ""
        return f"Official citation as printed{scan}: {cit}"
    pages = printed_pages(text)
    pdf_page, n = next(((i, n) for i, n in enumerate(pages, 1) if n), (0, 0))
    if not n:
        return ("No official citation printed, and no page numbers were recognised: read them off the page images. They may be "
                "those of the ITLOS Reports.")
    # Covers have little text and no number; an opinion's first page is a full page
    covers = sum(len(re.sub(r"\s", "", p)) < 700 for p in text.split("\f")[:pdf_page - 1])
    start = n - (pdf_page - 1 - covers)
    if start > 1:
        whose = "This opinion" if doc["type"] == "opinion" else "The decision"
        return (f"No official citation printed. {whose} starts on printed page {start}, probably its page in the ITLOS "
                "Reports. Confirm it in a later decision: search for the case's name with --since and --excerpts.")
    return ("No official citation printed, and the page numbers are probably this file's own, not those of the ITLOS "
            "Reports: cite the date and paragraph.")


# "ITLOS/PV.27/C37/3 13 11/11/2026 a.m.": the page number stands in the middle.
_PV_FOOTER = re.compile(r"(?m)^(?:ITLOS|TIDM)/PV\.\S+ (\d{1,3}) \d\d/\d\d/\d{2,4}\b")


def printed_pages(text: str) -> list[int | None]:
    """Each page's printed number, from its running head or a line of its own,
    kept only where neighbouring pages confirm it."""
    cand, footers = [], []
    for p in text.split("\f"):
        m = _PV_FOOTER.search(p)
        footers.append(int(m.group(1)) if m else None)
        lines = [x.strip() for x in p.strip().split("\n") if x.strip()]
        near = lines[:3] + lines[-1:]
        cand.append({int(m.group(1)) for x in near if (m := re.search(r"(?:^|\D )(\d{1,4})$", x))}
                    | {int(m.group(1)) for x in lines[:2] if (m := re.match(r"(\d{1,4}) \D", x))})
    if any(footers):  # a verbatim record: the numbers at the line starts are line numbers
        return footers
    out: list[int | None] = []
    for i, c in enumerate(cand):
        score = {n: sum(n + d in cand[i + d] for d in (-3, -2, -1, 1, 2, 3) if 0 <= i + d < len(cand)) for n in c}
        best = max(score, key=lambda n: (score[n], -n), default=None)
        # two or three pages cannot confirm each other twice
        out.append(best if best is not None and score[best] >= (1 if len([x for x in text.split("\f") if x.strip()]) <= 3 else 2) else None)
    return out


def missing_pages(text: str) -> list[int]:
    """Printed pages that the site's file lacks (Volga, No. 11: p. 26)."""
    pages = printed_pages(text)
    return [x for a, b in zip(pages, pages[1:]) if a and b and 1 < b - a <= 4 for x in range(a + 1, b)]


def missing_note(text: str, lang: str) -> str:
    gone = missing_pages(text)
    return (f"PRINTED PAGE {', '.join(map(str, gone))} IS MISSING FROM THIS PDF: the site's own file lacks it, and with it the text there. "
            f"Try --lang {'en' if lang == 'fr' else 'fr'}, and tell the user.") if gone else ""


# Paragraph numbers stand at the start of a line, but so do numbered lists
# inside quotations, and the OCR of 1997-2001 misreads digits ("l2.", "2 2.", "1,1,2.").
# paragraphs() therefore takes the longest run of rising numbers, where a
# skipped number costs a little. Letters alone ("I.", "BB.")
# count half: "I." is more often a heading than a misread "1.". A decision's
# table of contents ends before "delivers the following Judgment:".
_OCR = str.maketrans("lIitL|OoSZB", "11111100528")
_PARA = re.compile(r"^\s*([0-9lIitL|OoSZB]{1,3}|[0-9] [0-9]{1,2}|(?:1[.,] ?){1,2}[0-9]{1,2})[^\S\n]*[.,](?!\d)", re.M)
_SKIP_COST = 0.15
_BODY = re.compile(r"(?i)\b(?:the\s+following\s+(?:judgment|order|advisory)|(?:l.a\S{2,3}t|l.ordonnance|l.avis\s+consultatif)\s+(?:suivante?|ci-après))\b[^.]{0,12}:")


def paragraphs(text: str) -> list[tuple[int, int]]:
    """[(number, offset)] of the numbered paragraphs, in order."""
    whole, body = _number_chain(text, 0), _BODY.search(text, 0, 60000)
    if body:
        part = _number_chain(text, body.end())
        if len(part) >= 0.9 * len(whole):
            whole = part
    whole = _own_numbers(text, whole)
    return whole if _plausible(whole, text) else []


_SENTENCE_END = re.compile(r"[.;:,?!\"'\]\u201d\u2019][ \d]{0,4}$")


def _plausible(ps: list[tuple[int, int]], text: str) -> bool:
    """False for numbers that are not the document's own paragraphs. Many opinions have none, and then a quoted
    article, a list of questions, section headings or the ends of references ("ll. 9-13") can look like a run."""
    if not ps or len(ps) / ps[-1][0] < 0.7:
        return False
    last = ps[-1][1]
    if last < 0.5 * len(text) and text.count("\f", last) > 4:  # a short run, then page after page without a number
        return False
    headings = 0
    for _, p in ps:  # "2. The Disposal of the Case" on a line of its own
        m = re.match(r"(?s)(.{1,200}?)\n[^\S\n]*\n", text[p:p + 210])
        headings += bool(m and not _SENTENCE_END.search(m.group(1).strip()))
    return headings <= len(ps) / 2


def _own_numbers(text: str, run: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The run, with the document's own paragraph where a quoted list has the
    same numbers (No. 17: the Council's questions 1-3 stand in para. 1)."""
    if len(run) < 3:
        return run
    better = dict(pt.paragraphs(text))
    out = [(n, better.get(n, p)) for n, p in run]
    return out if all(a[1] < b[1] for a, b in zip(out, out[1:])) else run


def _number_chain(text: str, start: int) -> list[tuple[int, int]]:
    cand, worth = [], []
    for m in _PARA.finditer(text, start):
        raw = re.sub(r"[ .,]", "", m.group(1))
        sure = bool(re.search(r"\d", raw))
        if sure or raw in ("l", "I", "ll", "lI", "Il", "B", "BB"):
            t = raw.translate(_OCR)
            if t.isdigit() and 0 < int(t) < 900:
                cand.append((int(t), m.start(1)))
                worth.append(1 if sure and not re.search(r"[.,]", m.group(1)) else 0.5)
    best, prev = [0.0] * len(cand), [-1] * len(cand)
    for j, (n, _) in enumerate(cand):
        best[j] = worth[j] - _SKIP_COST * (n - 1)
        for i in range(j):
            if cand[i][0] < n:
                v = best[i] + worth[j] - _SKIP_COST * (n - cand[i][0] - 1)
                if v > best[j] + 1e-9:
                    best[j], prev[j] = v, i
    if not cand:
        return []
    j, out = max(range(len(cand)), key=lambda x: best[x]), []
    while j >= 0:
        out.append(cand[j])
        j = prev[j]
    return out[::-1] if len(out) >= 3 else []


def locate(text: str, pos: int, paras: list[tuple[int, int]], printed: list[int | None]) -> str:
    pg = text.count("\f", 0, pos)
    before = [n for n, p in paras if p <= pos]
    after = [n for n, p in paras if p > pos]
    if not before:
        where = "before para. 1" if paras else "no numbered paragraphs"
    elif after and after[0] > before[-1] + 1:
        where = f"para. {before[-1]}-{after[0] - 1} (number unclear, check the PDF)"
    else:
        where = f"para. {before[-1]}"
    where += f", PDF page {pg + 1}"
    return where + (f", printed page {printed[pg]}" if pg < len(printed) and printed[pg] else "")


def show_pages(chunk: str, first: int) -> str:
    """Mark page breaks inside a passage."""
    parts = chunk.rstrip("\f\n ").split("\f")
    return "".join(p if i == 0 else f"\n[PDF page {first + i}]\n{p}" for i, p in enumerate(parts)).strip()


def pick(case: dict, a: argparse.Namespace) -> dict:
    docs = case["docs"]
    if a.doc:
        if not 1 <= a.doc <= len(docs):
            raise SystemExit(f"Case {label(case)} has documents 1-{len(docs)}.")
        return docs[a.doc - 1]
    if a.type or a.match:
        words = norm(a.match or "").split()
        sel = [d for d in docs if (d["type"] == a.type if a.type else d["type"] != "press")
               and all(w in norm(d.get("phase", "") + " " + d["title"]) for w in words)]
    else:
        sel = [d for d in docs if d["type"] in ("judgment", "advisory-opinion")]
        if not sel:
            sel = [d for d in docs if d["type"] == "order"]
            print(f"{label(case)} has no judgment or advisory opinion, only orders. The main one is usually the one with "
                  "opinions attached.")
    if len(sel) == 1:
        return sel[0]
    print_docs(sel or [d for d in docs if d["type"] != "press"])
    raise SystemExit(f"\n{len(sel) or 'No'} documents match; choose one with --doc N.")


def open_doc(a: argparse.Namespace) -> tuple[Path, str]:
    """Choose, fetch and introduce a document."""
    cases = case_list(a.lang)
    case = load_case(resolve_case(a.case, cases), cases)
    d = pick(case, a)
    pdf, text = fetch(d["url"], a.bulk)
    print(f"{label(case)}  {case['title']}")
    print(f"{' / '.join(x for x in (d.get('phase'), d['section']) if x)}: {d['title']}")
    print(f"URL: {absolute(d['url'])}")
    if is_scan(text):
        print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images, or give the user the link.")
    elif bare := textless_pages(pdf, text):
        print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare))} (scanned pages or maps). Their content is missing "
              "below: look at them as images (pdftoppm -r 110 -png -f N -l N).")
    print(citation_lines(case, d, text))
    return pdf, text


# ---------------------------------------------------------------------------
# Search


def parse_hits(s: str) -> tuple[int, list[dict]]:
    m = re.search(r'fs-color-light-gray">[^<]*<b>\s*(\d+)', s)
    hits = []
    for href, body in re.findall(r'(?s)<a target="_blank" href="([^"]+)">\s*<div class="fs-founded-result">(.*?)</a>', s):
        f = [re.sub(r"^[^:]{2,12}:\s*", "", inline(x)) for x in re.findall(r"(?s)<span[^>]*>(.*?)</span>", body)]
        f += [""] * 4
        hits.append({"url": html.unescape(href), "title": f[0], "case": f[1], "type": f[2], "date": f[3]})
    return int(m.group(1)) if m else 0, hits


def form_data(query: str, types, phases, case_ids, since: str, until: str, pg: int) -> bytes:
    p = "tx_fsadvancedsearch_search"
    d = [(f"{p}[fs_search_string]", query),
         (f"{p}[fs_case_filter]", "fs_case_filter_on" if case_ids else "fs_case_filter_off"),
         (f"{p}[fs_year_from]", since), (f"{p}[fs_year_to]", until)]
    d += [(f"{p}[fs_document_case_filter][]", i) for i in case_ids]
    d += [(f"{p}[fs_document_type_filter][]", TYPES[t]) for t in types]
    d += [(f"{p}[fs_document_phase_filter][]", PHASES[x]) for x in phases]
    if pg:
        d.append((f"{p}[page]", str(pg)))
    return urllib.parse.urlencode(d).encode()


def parse_form(s: str) -> tuple[str, dict[int, str], str]:
    """(action, {case number: filter value}, latest year)"""
    m = re.search(r'<form action="([^"]*fsadvancedsearch[^"]*)"', s)
    if not m:
        raise SystemExit("The document search form was not found: has the page changed?")
    ids = {}
    for v, text in re.findall(r'(?s)name="[^"]*fs_document_case_filter\]\[\]" value="(\d+)"[^>]*>(.*?)</label>', s):
        ids |= {int(n): v for n in re.findall(r"\d+", inline(text).split(" - ")[0])}
    years = re.findall(r'<option value="(\d{4})"', s)
    return html.unescape(m.group(1)), ids, max(years, default=str(date.today().year))


_WILD = {"_": ".", "%": ".{0,200}?"}


def query_regex(query: str) -> re.Pattern:
    """The site's LIKE pattern, over normed() text, where a hyphen at a line
    end is gone."""
    return re.compile("".join("-?" if c == "-" else _WILD.get(c, re.escape(c)) for c in norm(query)))


def normed(text: str) -> tuple[str, list[int]]:
    """norm(text) and, for each of its characters, the offset in text. A word
    divided at a line end is joined."""
    out, pos, space = [], [], True
    for m in re.finditer(r"(?<=\w)-\n(?=[a-zß-öø-ÿœ])|\S|\s", text):
        ch = m.group(0)
        if len(ch) > 1:
            continue
        if ch.isspace():
            if not space:
                out.append(" ")
                pos.append(m.start())
            space = True
            continue
        space = False
        for c in unicodedata.normalize("NFKD", ch.translate(_QUOTES)):
            for x in "" if unicodedata.combining(c) else c.casefold():
                out.append(x)
                pos.append(m.start())
    return "".join(out), pos


def excerpts(text: str, query: str, most: int = 3) -> tuple[int, list[str]]:
    """(occurrences, the first passages with their place), one per paragraph."""
    t, pos = normed(text)
    rx = query_regex(query)
    paras, printed, out, last = paragraphs(text), printed_pages(text), [], None  # last: the paragraph shown
    hits = [(pos[m.start()], 0, text[pos[max(m.start() - 160, 0)]:pos[min(m.end() + 160, len(pos) - 1)]]) for m in rx.finditer(t)]
    t2, pos2 = pt.normed(text, loose=True)  # past footnote numbers and divided words
    t2 = t2.replace(pt.DIVIDED, "-")
    hits += [(pos2[m.start()], 0, text[pos2[max(m.start() - 160, 0)]:pos2[min(m.end() + 160, len(pos2) - 1)]]) for m in rx.finditer(t2)
             if pos2[m.start()] not in {h[0] for h in hits}]
    once = {h[0] for h in hits}
    hits += [h for h in pt.across(text, rx, 2 * len(query) + 80 + 200 * query.count("%"), own=[p for _, p in paras]) if h[0] not in once]
    for a, b, cut in sorted(hits):
        where = locate(text, a, paras, printed) + (f", running on to PDF page {text.count(chr(12), 0, b) + 1}" if b else "")
        unit = where.split(", PDF page")[0] if paras else where
        if unit != last and len(out) < most:
            out.append(f"{where}: ...{' '.join(cut.split())}...")
        last = unit
    return len(hits), out


def add_excerpts(hits: list[dict], query: str, a: argparse.Namespace) -> None:
    cases = case_list(a.lang)
    nums = {int(n) for h in hits for n in re.findall(r"\d+", h["case"])}
    wanted = [c for c in cases if nums & set(c["numbers"])]
    with ThreadPoolExecutor(4) as ex:
        current = {d["url"] for c in ex.map(lambda c: load_case(c, cases), wanted) for d in c["docs"]}
    for h in hits:  # one by one, for the download brake
        h["listed"] = h["url"] in current
        try:
            h["n"], h["excerpts"] = excerpts(fetch(h["url"], a.bulk)[1], query, a.occurrences or 10 ** 6)
        except SystemExit as e:
            if str(e).startswith(("STOPPED", "BLOCKED")):
                note(str(e))
                return
            h["error"] = str(e)


def cmd_search(a: argparse.Namespace) -> None:
    action, ids, last_year = parse_form(page(PAGES[a.lang]["search"]))
    query = " ".join(a.query.split())
    if not query:
        raise SystemExit("Give a word or phrase.")
    types = a.type or ([] if a.all_docs else list(DECISIONS))
    case_ids = []
    if a.case:
        c = resolve_case(a.case, case_list(a.lang))
        case_ids = sorted({ids[n] for n in c["numbers"] if n in ids})
        if not case_ids:
            raise SystemExit(f"{label(c)} is not among the search form's cases yet; see `case {c['numbers'][0]}`.")
    total, hits, pg, done = 0, [], 0, False
    while len(hits) < a.limit:
        s = request(action, form_data(query, types, a.phase or [], case_ids, str(a.since or 1996),
                                      str(a.until or last_year), pg)).decode("utf-8", "replace")
        done = False
        total, got = parse_hits(s)
        have = {h["url"] for h in hits}
        new = [h for h in got if h["url"] not in have]
        hits += new
        pg += 1
        if not new or len(hits) >= total:
            done = True
            break
    done = done and len(hits) <= a.limit
    hits = hits[:a.limit]
    if done and len(hits) < total:
        note(f"the site counts {total} but lists only {len(hits)}; these are all of them.")
    print(f'{total} documents contain "{query}" ({", ".join(types) or "all document types"}; '
          f'{"French" if a.lang == "fr" else "English"} documents); showing {len(hits)}, newest first')
    if "'" in query or APOSTROPHE in query:
        alt = query.replace("'", "_").replace(APOSTROPHE, "_")
        note(f"the site tells ' and {APOSTROPHE} apart, so this misses documents. Rerun as \"{alt}\" to find both.")
    if not total:
        note("the site matches the query as one unbroken string. Try a shorter phrase or a single word"
             + ("." if a.all_docs or a.type else ", or --all-docs."))
    if a.excerpts and hits:
        add_excerpts(hits[:a.excerpts], query, a)
    for i, h in enumerate(hits):
        if a.excerpts and i == a.excerpts:
            print(f"\n--- no excerpts below: only the first {a.excerpts} documents were opened (--excerpts N) ---")
        print(f"\n{h['case']} | {h['date']} | {h['type']} | {h['title']}\n  {absolute(h['url'])}")
        if h.get("listed") is False:
            print("  NOT THE CASE PAGE'S COPY: the case page links another file for this document, or none. "
                  "See `case` and quote from that one.")
        for e in h.get("excerpts", []):
            print(f"  - {e}")
        if h.get("n") == 0:
            print("  - not found in the extracted text (a footnote number inside the phrase, or an OCR error): try one word of it")
        elif h.get("n", 0) > len(h.get("excerpts", [])):
            print(f"  ({h['n']} occurrences in all" + ("; --occurrences 0 shows every paragraph)" if a.occurrences else ")"))
        if "error" in h:
            print(f"  - {h['error']}")
    if total > len(hits) and not done:
        print(f"\n{total - len(hits)} more: raise --limit (about 1.5 s per 10).")


# ---------------------------------------------------------------------------
# Commands: cases and documents


def cmd_cases(a: argparse.Namespace) -> None:
    cases = case_list(a.lang)

    def on(kind: str, c: dict) -> bool:
        return bool({n for x in parse_case_list(page(PAGES["en"][kind])) for n in x["numbers"]} & set(c["numbers"]))

    if a.pending:
        cases = [c for c in cases if on("docket", c)]
        print(f"Pending, from the Tribunal's docket ({absolute(PAGES['en']['docket'])}). A request for provisional measures "
              "pending an Annex VII tribunal leaves it once the order is given:")
    if a.advisory or a.contentious:
        cases = [c for c in cases if on("advisory", c) == a.advisory]
    words = norm(" ".join(a.words)).split()
    hits = [c for c in cases if all(w in norm(c["title"]) for w in words)]
    if not hits and words:  # the words may be in the other language's title
        other = case_list("en" if a.lang == "fr" else "fr")
        nums = {n for c in other if all(w in norm(c["title"]) for w in words) for n in c["numbers"]}
        hits = [c for c in cases if nums & set(c["numbers"])]
    cases = hits
    for c in cases:
        print(f"{label(c):<12} {c['title']}")
    print(f"{len(cases)} entries")


def cmd_case(a: argparse.Namespace) -> None:
    cases = case_list(a.lang)
    c = load_case(resolve_case(a.case, cases), cases)
    docs = [d for d in c["docs"] if (d["type"] == "press") == a.press]
    if a.json:
        print(json.dumps(c | {"url": absolute(c["url"]), "docs": docs}, ensure_ascii=False, indent=1))
        return
    print(f"{label(c)}  {c['title']}\nCase page: {absolute(c['url'])}")
    if a.overview:
        print("\n" + (c["overview"] or "(The case page has no overview.)"))
        return
    print_docs(docs)
    press = 0 if a.press else len(c["docs"]) - len(docs)
    print()
    if c["overview"]:
        print("The Registry's account of the proceedings: --overview")
    if press:
        print(f"{press} press releases: --press")


def cmd_get(a: argparse.Namespace) -> None:
    pdf, text = open_doc(a)
    ps = paragraphs(text)
    print(f"PDF:  {pdf}\nText: {pdf.with_name(pdf.name[:-4] + '.txt')}  ({text.count(chr(12))} pages)")
    if ps:
        miss = sorted(set(range(1, ps[-1][0])) - {n for n, _ in ps})
        gone = missing_note(text, a.lang)
        where = "" if gone else " (the text is there, after the paragraph before it)"
        print(f"Numbered paragraphs: 1-{ps[-1][0]}"
              + (f"; number not recognised{where}: {', '.join(map(str, miss))}" if miss else ""))
    if gone := missing_note(text, a.lang):
        print(gone)


def para_ranges(spec: str) -> list[tuple[int, int]]:
    out = []
    for part in spec.replace(chr(0x2013), "-").replace(" ", "").split(","):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise SystemExit(f"Give numbers as 55, 55-58 or 55,60, not {spec!r}.")
        out.append((int(m.group(1)), int(m.group(2) or m.group(1))))
    return out


def _drop_headings(passage: str) -> str:
    """Without a last page that holds only a running head and headings: they belong to the next paragraph.
    In doubt (a line that ends a sentence, a block that goes on in lower case) the page stays."""
    while "\f" in passage:
        body, tail = passage.rsplit("\f", 1)
        blocks = [x.strip() for x in re.split(r"\n\s*\n", tail) if x.strip()]
        if (len(tail) > 400 or any(_SENTENCE_END.search(x.strip()) for x in tail.split("\n"))
                or any(x[0].islower() or x[0] == "[" or x.endswith(")") for x in blocks[1:])):
            break
        passage = body.rstrip()
    return passage


def para_text(text: str, lo: int, hi: int) -> str:
    """Paragraphs lo-hi with their place, or why they cannot be given."""
    ps = paragraphs(text)
    if not ps:
        return "No numbered paragraphs recognised: read the .txt from `get`."
    if lo > ps[-1][0]:
        return f"The last paragraph number recognised is {ps[-1][0]}: no para. {lo} was found. In a scan, look at the last pages."
    found = {n for n, _ in ps}
    missing = [n for n in range(lo, min(hi, ps[-1][0]) + 1) if n not in found]
    # an unrecognised number's text runs on from the paragraph before it
    start = next((p for n, p in ps if n == lo), None)
    if start is None:
        start = max((p for n, p in ps if n < lo), default=0)
    after = next((p for n, p in ps if n > hi), None)
    out = []
    if missing:
        out.append(f"[number not recognised: {', '.join(map(str, missing))}. The text below starts at the paragraph "
                   "before or runs on into the next; check the PDF]")
    printed = printed_pages(text)
    passage = text[start:after].rstrip()
    if after is not None:
        passage = _drop_headings(passage)
    last = text.count("\f", 0, start) + passage.count("\f")
    until = f" to {printed[last]}" if last > text.count("\f", 0, start) and printed[last] else ""
    out.append(f"[{locate(text, start, ps, printed)}{until}]")
    if gone := [x for x in missing_pages(text) if printed[text.count("\f", 0, start)] and printed[last] and printed[text.count("\f", 0, start)] < x < printed[last]]:
        out.append(f"PRINTED PAGE {', '.join(map(str, gone))} IS MISSING FROM THIS PDF (the site's own file): this passage is incomplete. "
                   "Try the other language (--lang), and tell the user.")
    out.append(show_pages(passage, text.count("\f", 0, start) + 1))
    if after is None:
        out.append("[the last numbered paragraph: everything after it is shown, signatures included]")
    return "\n".join(out)


def cmd_para(a: argparse.Namespace) -> None:
    ranges = para_ranges(a.paras)
    _, text = open_doc(a)
    for lo, hi in ranges:
        print("\n" + para_text(text, lo, hi))


# ---------------------------------------------------------------------------
# Digest of Jurisprudence (bilingual: each printed page is a French PDF page
# followed by an English one)


def split_digest(text: str, lang: str) -> dict[int, str]:
    """{printed page: text} in one language."""
    out: dict[int, str] = {}
    for p in text.split("\f"):
        m = re.match(r"\s*(\d{1,3})\s*\n", p)
        if not m:
            continue
        fr = len(re.findall(r"(?i)\b(?:du|des|les|la|et|par)\b", p))
        en = len(re.findall(r"(?i)\b(?:the|of|and|for|to|by)\b", p))
        if (fr > en) == (lang == "fr"):
            out.setdefault(int(m.group(1)), p[m.end():])
    return out


_HEADING = re.compile(r"(?i)(?:\d{1,2}|[IVX]+|[A-Z])\. |(?:cases?|affaires?) no|first |second |premi|deuxi|index")


def digest_toc(pages: dict[int, str]) -> list[tuple[int, str]]:
    """[(printed page, heading)] from the table of contents (pages 2-5)."""
    out, buf = [], ""
    for line in "\n".join(pages.get(n, "") for n in range(2, 6)).split("\n"):
        line = line.strip()
        if not line or re.match(r"(?i)table (of|des) |page$", line):
            continue
        if not buf and out and not _HEADING.match(line):  # a long heading runs on below its page number
            out[-1] = (out[-1][0], f"{out[-1][1]} {line}")
            continue
        buf = f"{buf} {line}".strip()
        m = re.fullmatch(r"(.*\S) (\d{1,3})", buf)
        if m and not re.search(r"\b(?:Nos?\.?|[Aa]rticles?|[Pp]aragraph\w*)$", m.group(1)):
            out.append((int(m.group(2)), m.group(1)))
            buf = ""
    return out


def cmd_digest(a: argparse.Namespace) -> None:
    m = re.search(r'href="([^"]+\.pdf)"', content(page(DIGEST)), re.I)
    if not m:
        raise SystemExit(f"The Digest's PDF was not found on {absolute(DIGEST)}")
    url = html.unescape(m.group(1))
    pages = split_digest(fetch(url, a.bulk)[1], a.lang)
    toc = digest_toc(pages)
    print(f"Digest of Jurisprudence, {absolute(url)}\nPrepared by the Registry, not authoritative: use it to find "
          "decisions, then quote the decision itself.\n")
    if a.page:
        for lo, hi in para_ranges(a.page):
            for n in range(lo, hi + 1):
                print(f"[Digest p. {n}]\n{pages.get(n, '(page not found)').strip()}\n")
        return
    if not a.words:
        for n, t in toc:
            print(f"  p. {n:<4} {t}")
        print("\n`digest <words>` finds headings, index entries and pages; `digest --page 320-321` reads them.")
        return
    q = norm(" ".join(a.words))
    part2 = next((n for n, t in toc if re.match(r"(?i)(second part|deuxi)", t)), 0)
    index = next((n for n, t in toc if t.startswith("Index")), max(pages, default=0) + 1)
    for name, found in (("Headings", [f"p. {n:<4} {t}" for n, t in toc if q in norm(t)]),
                        ("Keyword index", [line.strip() for n in sorted(pages) if n >= index
                                           for line in pages[n].split("\n") if q in norm(line)])):
        print(f"{name}:" + ("".join(f"\n  {x}" for x in found) or " none"))
    count = {n: norm(p).count(q) for n, p in sorted(pages.items()) if part2 <= n < index}
    print(f"Excerpt pages with the words (pp. {part2}-{index - 1}): "
          + (", ".join(f"{n} ({k})" for n, k in count.items() if k) or "none"))


# ---------------------------------------------------------------------------
# Jurisdiction pages, hearings


def parse_cards(s: str) -> list[tuple[str, str, str]]:
    """[(group heading, card title, text)] of a page of fold-out cards."""
    out, group = [], ""
    for m in re.finditer(r'(?s)<h2[^>]*>(.*?)</h2>|<button[^>]*>(.*?)</button>.*?<div class="card-body">(.*?)'
                         r'<!-- /TEXT -->', content(s)):
        if m.group(1) is not None:
            group = inline(m.group(1))
        else:
            out.append((group, inline(m.group(2)), html_to_text(m.group(3))))
    return out


# Names people type -> the name on the page. A name that is only part of another State's
# (Guinea, Niger, Ireland, Dominica) must not match it, so nothing matches by substring.
STATE_NAMES = {
    "uk": "united kingdom", "great britain": "united kingdom", "britain": "united kingdom", "russia": "russian federation",
    "south korea": "republic of korea", "korea": "republic of korea", "tanzania": "united republic of tanzania",
    "drc": "democratic republic of the congo", "dr congo": "democratic republic of the congo",
    "republic of the congo": "congo", "cape verde": "cabo verde", "east timor": "timor-leste",
    "kingdom of the netherlands": "netherlands",
    "norge": "norway", "sverige": "sweden", "danmark": "denmark", "island": "iceland", "tyskland": "germany",
    "frankrike": "france", "spania": "spain", "nederland": "netherlands", "russland": "russian federation",
    "storbritannia": "united kingdom", "kina": "china",
}


def state_name(query: str) -> str:
    q = re.sub(r"^the ", "", norm(query))
    q = re.sub(r"^st\.? ", "saint ", q)
    return STATE_NAMES.get(q, q)


def find_state(query: str, cards: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """The cards of one State: its exact name, else names that begin with the whole words typed."""
    q = state_name(query)
    return ([c for c in cards if norm(c[1]) == q]
            or [c for c in cards if re.match(re.escape(q) + r"(?![\w-])", norm(c[1]))])


def declaration_cards(article: str) -> list[tuple[str, str, str]]:
    path = DECLARATIONS.format(article)
    cards = parse_cards(page(path))
    if not cards:
        raise SystemExit(f"No declarations found on {absolute(path)}: has the page changed?")
    return cards


def cmd_declarations(a: argparse.Namespace) -> None:
    cards = declaration_cards(a.article)
    print(f"Declarations under article {a.article} UNCLOS, {absolute(DECLARATIONS.format(a.article))}\nA courtesy copy. "
          f"The UN Secretary-General is the depositary: check there (untc skill, MTDSG XXI-6, {MTDSG}) before relying "
          "on it.\n")
    want = " ".join(a.state)
    sel = find_state(want, cards) if want else []
    if sel:
        print("\n\n".join(f"# {name}\n{text}" for _, name, text in sel))
        return
    if want:
        print(f"No entry for {want!r} among the {len(cards)} on this page (English names, as the UN writes them):")
    print("; ".join(c[1] for c in cards) + f"\n{len(cards)} entries")


NO_ENTRY = {
    "287": "No declaration on the Tribunal's page. A State Party without a declaration in force that covers the dispute is "
           "deemed to have accepted Annex VII arbitration (article 287(3)).",
    "298": "No declaration on the Tribunal's page, so no optional exceptions. Article 297 still applies.",
}


def cmd_jurisdiction(a: argparse.Namespace) -> None:
    """The texts needed for "could A bring B before the Tribunal?". No verdict: the declarations are too
    varied to classify (one dispute only, one kind of dispute, one procedure only, conditions)."""
    cards = {art: declaration_cards(art) for art in ("287", "298")}
    found = {}
    for q in (a.applicant, a.respondent):
        found[q] = {art: find_state(q, cs) for art, cs in cards.items()}
        names = {c[1] for sel in found[q].values() for c in sel}
        if len(names) > 1:
            raise SystemExit(f"{q!r} matches several States: {'; '.join(sorted(names))}. Give the full name.")
    print("Declarations under articles 287 and 298 UNCLOS, from the Tribunal's pages:")
    for art in cards:
        print(f"  {absolute(DECLARATIONS.format(art))}")
    print("Courtesy copies, without dates of deposit. NOT CHECKED HERE: whether both States are parties to UNCLOS, and "
          f"whether a declaration has been withdrawn or replaced. Check the depositary (untc skill, MTDSG XXI-6, {MTDSG}).")
    missing = False
    for role, q in (("applicant", a.applicant), ("respondent", a.respondent)):
        name = next((c[1] for sel in found[q].values() for c in sel), q)
        print(f"\n# {name} ({role})")
        for art, sel in found[q].items():
            if any(found[q].values()):
                print(f"\n## Article {art}\n" + ("\n\n".join(c[2] for c in sel) or NO_ENTRY[art]))
        if not any(found[q].values()):
            missing = True
            print(f"\nCAUTION: {q!r} is on neither page. Either it is not the State's English name as the UN writes it, and "
                  "nothing can be said yet, or the State has no declaration. Compare it with the names below and run the "
                  "command again if it is there under another name.\nOnly if it is the right name of a State Party:\n"
                  f"- Article 287: {NO_ENTRY['287']}\n- Article 298: {NO_ENTRY['298']}")
    if missing:
        print("\nStates on the pages: " + "; ".join(sorted({c[1] for cs in cards.values() for c in cs})))

    def names(q: str) -> list[str]:
        on_page = {norm(c[1]) for sel in found[q].values() for c in sel}
        return [n for n in {norm(q), state_name(q), *on_page,
                            *(k for k, v in STATE_NAMES.items() if v == state_name(q))} if n]

    def mentions(q: str, title: str) -> bool:
        return any(re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", norm(title)) for n in names(q))

    agreements = parse_cards(page(AGREEMENTS))
    if not agreements:
        raise SystemExit(f"No agreements found on {absolute(AGREEMENTS)}: has the page changed?")
    both = [c for c in agreements if mentions(a.applicant, c[1]) and mentions(a.respondent, c[1])]
    multi = sum(c[0].startswith("(A)") for c in agreements)
    print(f"\n# Agreements conferring jurisdiction on the Tribunal\n{absolute(AGREEMENTS)}")
    for _, name, text in both:
        print(f"\n## {name}\n{text}")
    if not both:
        print("None on the list has both States in its title. The list is not necessarily exhaustive.")
    print(f"\nThe list also has {multi} multilateral agreements (`agreements`), which can give jurisdiction when both States "
          "are parties and the dispute concerns that agreement.")


def cmd_agreements(a: argparse.Namespace) -> None:
    cards = parse_cards(page(AGREEMENTS))
    if not cards:
        raise SystemExit(f"No agreements found on {absolute(AGREEMENTS)}: has the page changed?")
    print(f"Agreements conferring jurisdiction on the Tribunal, {absolute(AGREEMENTS)}\n"
          "The Tribunal says the list is not necessarily exhaustive.\n")
    words = norm(" ".join(a.words)).split()
    sel = [c for c in cards if all(w in norm(c[1]) for w in words)]
    if words and not sel:
        sel = [c for c in cards if all(w in norm(c[2]) for w in words)]
        print("No title matches." + (" These have the words in their text:" if sel else ""))
    group = None
    for g, name, text in sel:
        if g != group:
            group = g
            print(g)
        print(f"  - {name}")
        if words and len(sel) <= 3:
            print(f"\n{text}\n")
    print(f"{len(sel)} agreements")


def cmd_hearings(a: argparse.Namespace) -> None:
    text = html_to_text(content(page(HEARINGS))).split("Attending a public sitting")[0].strip("*# \n")
    print(f"{absolute(HEARINGS)}\nToday is {date.today().isoformat()}; past sittings can stay on this page, so compare "
          f"the dates.\n\n{text}")


def cmd_status(a: argparse.Namespace) -> None:
    docs = list((cache_dir() / "docs").glob("*.pdf"))
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; "
          f"pages are kept {PAGE_TTL // 3600} hours (--refresh fetches again)")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=("en", "fr"), default="en")
    common.add_argument("--refresh", action="store_true", help="ignore the cache")
    common.add_argument("--bulk", action="store_true", help="go past the hourly download limit; ask the user first")
    doc = argparse.ArgumentParser(add_help=False)
    doc.add_argument("--doc", type=int, help="the [N] in `case`")
    doc.add_argument("--type", choices=DOC_TYPES)
    doc.add_argument("--match", help='words of the title or phase ("Wolfrum", "preliminary")')
    ap = argparse.ArgumentParser(prog="itlos.py", description="ITLOS case law from www.itlos.org")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *parents):
        p = sub.add_parser(name, parents=[common, *parents], help=help_)
        p.set_defaults(fn=fn)
        return p

    p = add("cases", cmd_cases, "the list of cases")
    p.add_argument("words", nargs="*", help="words of the title")
    p.add_argument("--pending", action="store_true")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--advisory", action="store_true")
    g.add_argument("--contentious", action="store_true")

    p = add("case", cmd_case, "one case and its documents")
    p.add_argument("case")
    p.add_argument("--overview", action="store_true", help="the Registry's account of the proceedings")
    p.add_argument("--press", action="store_true", help="list the press releases instead")
    p.add_argument("--json", action="store_true")

    p = add("get", cmd_get, "download a document and its text", doc)
    p.add_argument("case")
    p = add("para", cmd_para, "print numbered paragraphs", doc)
    p.add_argument("case")
    p.add_argument("paras", help="55, 55-58 or 55,60")

    p = add("search", cmd_search, "the site's full-text document search")
    p.add_argument("query")
    p.add_argument("--case")
    p.add_argument("--type", action="append", choices=list(TYPES))
    p.add_argument("--all-docs", action="store_true", help="pleadings and hearing records too")
    p.add_argument("--phase", action="append", choices=list(PHASES))
    p.add_argument("--since", type=int, metavar="YEAR")
    p.add_argument("--until", type=int, metavar="YEAR")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--excerpts", type=int, nargs="?", const=10, default=0, metavar="N",
                   help="passages with paragraph numbers from the first N hits (default 10)")

    p.add_argument("--occurrences", type=int, default=3, metavar="N", help="paragraphs shown per document (0 = all)")

    p = add("digest", cmd_digest, "the Registry's Digest of Jurisprudence, by topic")
    p.add_argument("words", nargs="*")
    p.add_argument("--page", help="printed pages, e.g. 320-321")
    p = add("declarations", cmd_declarations, "declarations under UNCLOS article 287 or 298")
    p.add_argument("article", choices=("287", "298"))
    p.add_argument("state", nargs="*")
    p = add("jurisdiction", cmd_jurisdiction, "the texts for: could State A bring State B before the Tribunal?")
    p.add_argument("applicant")
    p.add_argument("respondent")
    p = add("agreements", cmd_agreements, "agreements conferring jurisdiction on the Tribunal")
    p.add_argument("words", nargs="*")
    add("hearings", cmd_hearings, "the schedule of hearings")
    add("status", cmd_status, "cache location and size")
    return ap


def main(argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    a = build_parser().parse_args(argv)
    REFRESH = a.refresh
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
