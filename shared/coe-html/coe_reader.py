"""What the skills for the Council of Europe's documents share: fetching with
its limits and cache, the two search services' answers, States and languages,
the paragraph numbers of texts made from Word files, and the commands that read
one document (get, outline, para, page, grep).

Canonical copy in shared/coe-html/; coe-monitoring and coe-docs carry copies
(.github/scripts/check-shared.py). Needs coe_html.py, columns.py, pdf_text.py
and source_text.py beside it. A skill's script sets NAME and USER_AGENT, and puts its
own open_doc and pdf_url here.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

import columns
import pdf_text as pt
from pdf_text import norm

NAME = ""           # the skill's: names the cache
USER_AGENT = ""
PDF_NOTE = ""       # what to tell with the link to the site's PDF
GENERAL = "https://search.coe.int"
FILES = "https://rm.coe.int"
DOCS = "docs-3"      # the folder for documents: a new name when texts are read in a new way
QUERY_TTL = 6 * 3600
GAP = 0.3           # seconds between requests
PAGE = 500          # rows asked for at a time
MAX_ROWS = 3000     # rows read for one question
SHORT = 1500        # words; a text up to this is printed whole
STATES = {
    "Albania": "ALB", "Andorra": "AND", "Armenia": "ARM", "Austria": "AUT", "Azerbaijan": "AZE", "Belarus": "BLR", "Belgium": "BEL",
    "Bosnia and Herzegovina": "BIH", "Bulgaria": "BGR", "Croatia": "HRV", "Cyprus": "CYP", "Czech Republic": "CZE", "Denmark": "DNK",
    "Estonia": "EST", "Finland": "FIN", "France": "FRA", "Georgia": "GEO", "Germany": "DEU", "Greece": "GRC", "Hungary": "HUN",
    "Iceland": "ISL", "Ireland": "IRL", "Italy": "ITA", "Israel": "ISR", "Kazakhstan": "KAZ", "Kosovo": "KOS", "Latvia": "LVA", "Liechtenstein": "LIE",
    "Lithuania": "LTU", "Luxembourg": "LUX", "Malta": "MLT", "Moldova": "MDA", "Monaco": "MCO", "Montenegro": "MNE",
    "Netherlands": "NLD", "North Macedonia": "MKD", "Norway": "NOR", "Poland": "POL", "Portugal": "PRT", "Romania": "ROU",
    "Russian Federation": "RUS", "San Marino": "SMR", "Serbia": "SRB", "Slovak Republic": "SVK", "Slovenia": "SVN", "Spain": "ESP",
    "Sweden": "SWE", "Switzerland": "CHE", "Türkiye": "TUR", "Tunisia": "TUN", "Ukraine": "UKR", "United Kingdom": "GBR", "United States": "USA",
}
ALIASES = {"NO": "NOR", "NORGE": "NOR", "IS": "ISL", "ISLAND": "ISL", "SE": "SWE", "SVERIGE": "SWE", "DK": "DNK", "DANMARK": "DNK", "FI": "FIN",
           "UK": "GBR", "GB": "GBR", "DE": "DEU", "TYSKLAND": "DEU", "FR": "FRA", "FRANKRIKE": "FRA", "IT": "ITA", "ES": "ESP", "PL": "POL", "NL": "NLD",
           "TURKEY": "TUR", "TURKIYE": "TUR", "RUSSIA": "RUS", "SLOVAKIA": "SVK", "CZECHIA": "CZE", "MACEDONIA": "MKD", "CH": "CHE", "LI": "LIE",
           "THE NETHERLANDS": "NLD", "REPUBLIC OF MOLDOVA": "MDA", "BOSNIA": "BIH", "USA": "USA", "IE": "IRL", "BE": "BEL", "AT": "AUT"}
LANGS = {"EN": "ENG", "FR": "FRE", "FRA": "FRE", "DE": "GER", "DEU": "GER", "NO": "NOR", "ENGLISH": "ENG", "FRENCH": "FRE", "NORWEGIAN": "NOR"}


def open_doc(a: argparse.Namespace, ref: str | None) -> tuple[dict, Path, str]:
    """Fetch and introduce a document: (what it is, its file, its text). The skill's own."""
    raise NotImplementedError


def pdf_url(d: dict) -> str:
    """The site's PDF of a document read as a Word file, or ""."""
    raise NotImplementedError


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get(NAME.upper().replace("-", "_") + "_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / NAME
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / NAME
    else:
        p = Path.home() / ".cache" / NAME
    p.mkdir(parents=True, exist_ok=True)
    # Python from the Microsoft Store redirects AppData: other programs
    # (pdftotext) find the files only under the real path.
    return Path(os.path.realpath(p))


def _write(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _fresh(p: Path, ttl: float | None = None) -> bool:
    try:
        st = p.stat()
    except OSError:
        return False
    return not REFRESH and st.st_size > 0 and (ttl is None or time.time() - st.st_mtime < ttl)


def note(msg: str) -> None:
    print(f"[note] {msg}")


class Unreachable(SystemExit):
    """A server that gave no usable answer: never to be read as "not found"."""


_last = 0.0
REFRESH = False
CHANGED = "The site did not answer in its usual form: it may have changed. Tell the user that the skill may need an update."


def request(url: str, timeout: int = 90, tries: int = 3) -> bytes:
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, tries + 1):
        time.sleep(max(0.0, _last + GAP * attempt ** 2 - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 401 and url.startswith(FILES):  # it answers with its "documentAccessError" page
                raise Unreachable(f"NOT PUBLIC: HTTP 401 for {url}\nThe Council of Europe's document store has the file but does not give it to the "
                                  "public. Trying again does not help. Tell the user that this document was not read.")
            if e.code in (401, 403, 429):
                raise Unreachable(f"BLOCKED: HTTP {e.code} for {url}\nThis is the site's protection against automated requests, not a "
                                  "missing document. Try once more in a few minutes; do not look for a way around it. If it is still "
                                  "blocked, tell the user and give the link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == tries:
                raise Unreachable(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == tries:
                raise Unreachable(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def ask(url: str, ttl: float = QUERY_TTL):
    """The JSON at url, kept for a while."""
    f = cache_dir() / "queries" / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")
    fresh = _fresh(f, ttl)
    raw = f.read_bytes() if fresh else request(url)
    try:
        data = json.loads(raw)
    except ValueError:
        raise Unreachable(CHANGED)
    if not fresh:
        _write(f, raw)
    return data


def _params(**p: object) -> str:
    return urllib.parse.urlencode(p, quote_via=urllib.parse.quote)


def rows_of(site: str, query: str, select: str, sort: str = "", most: int = MAX_ROWS) -> tuple[list[dict], int]:
    """(rows, how many the site has)."""
    out: list[dict] = []
    while True:
        want = min(PAGE, most - len(out))
        data = ask(f"{site}/app/query/results?" + _params(query=query, select=select, sort=sort, start=len(out), length=want))
        try:
            total, got = int(data["resultcount"]), [r["columns"] for r in data["results"]]
        except (KeyError, TypeError, ValueError):
            raise Unreachable(CHANGED)
        if total < 0:
            raise Unreachable(f"The site could not read the query: {query}")
        out += got
        if not got or len(out) >= min(total, most):
            return out, total


def quoted(s: str) -> str:
    return '"' + " ".join(s.replace('"', " ").split()) + '"'


# ---------------------------------------------------------------------------
# Dates, languages, States, the words of a search


def day(s: str) -> str:
    """2024-07-18, or "" for a date that cannot be right (0001-01-01, 1011-03-30, 3023-03-22)."""
    if m := re.match(r"(\d\d)/(\d\d)/(\d{4})", s or ""):  # the general search's form
        s = "-".join(m.group(3, 2, 1))
    s = (s or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d\d-\d\d", s) and "1960" < s <= datetime.date.today().isoformat() else ""


def state_code(s: str) -> str:
    k = " ".join(s.split())
    names = {norm(n): c for n, c in STATES.items()}
    if k.upper() in STATES.values():
        return k.upper()
    if c := ALIASES.get(k.upper()) or names.get(norm(k)):
        return c
    raise SystemExit(f"Unknown State {s!r}. Use the English name or the three-letter code: " + ", ".join(sorted(STATES)))


def state_name(code: str) -> str:
    names = {c: n for n, c in STATES.items()}
    return "; ".join(names.get(c, c) for c in code.split(";"))


def language(s: str) -> str:
    k = s.strip().upper()
    k = LANGS.get(k, k)
    if k and not re.fullmatch(r"[A-Z]{3}", k):
        raise argparse.ArgumentTypeError("a language code: eng, fre, nor, ger ...")
    return k


def bounds(a: argparse.Namespace) -> tuple[str, str]:
    for s in (a.since, a.until):
        if s and not re.fullmatch(r"\d{4}(-\d\d){0,2}", s):
            raise SystemExit("Give dates as 2025, 2025-06 or 2025-06-30.")
    return a.since, a.until + "-99" if a.until else ""


def first_day(s: str) -> str:
    return (s + "-01-01")[:10]


def within(d: dict, lo: str, hi: str) -> bool:
    return not (lo or hi) or bool(d["when"]) and d["when"] >= lo and (not hi or d["when"][:len(hi)] <= hi)


def text_clause(words: list[str]) -> list[str]:
    out = []
    for w in words:
        w = " ".join(re.sub(r'["()]', " ", w).split())
        if w:
            out.append(w if re.fullmatch(r"\w+\*", w) else quoted(w))
    if not out:
        raise SystemExit("Give the words to look for.")
    return out


# ---------------------------------------------------------------------------
# One document


def read_pdf(pdf: Path) -> str:
    """The pages' text. `pdftotext -layout` mixes the columns of a page that has
    two; columns.py reads them one by one, but loses a few numbers in ordinary
    reports, so it is used only where it finds more of the paragraphs, or
    where nearly the whole paper is in columns."""
    text = pt.extract(pdf)
    r = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True)
    if r.returncode or pt.is_scan(text):
        return text
    data = r.stdout.decode("utf-8", errors="replace")
    share = columns.share_in_columns(data)
    if share < 0.15:
        return text

    def found(t: str) -> int:
        return len(p) - len(pt.missing(p)) if (p := pt.paragraphs(t)) else 0

    other = columns.from_bbox(data)
    return other if found(other) > found(text) or share >= 0.6 and found(other) == found(text) else text


def pdf_text(pdf: Path, txt: Path) -> str:
    if not (txt.is_file() and txt.stat().st_size):
        _write(txt, read_pdf(pdf).encode("utf-8"))
    return txt.read_bytes().decode("utf-8", "replace")


def other_number(text: str, own: Callable[[str], str], filed: str) -> str:
    """The number on the first page (or the second, after a cover), if it is not the one that the document is
    filed under. own(s): one form for a number of the series in question, or ""."""
    pages = text.split("\f") if "\f" in text else [text]
    if len(pages) > 1 and len(pages[0].split()) < 120 and not any(own(m) for m in re.findall(r"[A-Za-z][\w/.-]* ?\(\d{2,4}\) ?\d{1,4}", pages[0])):
        pages[0] += " " + pages[1]  # a cover without a number
    top = " ".join(pages[0][:2500].split())
    seen = [(k, m.group().strip()) for m in re.finditer(r"[A-Za-z][\w/.-]*(?: ?/ ?\w+)*(?: No\.? ?R)? ?\(\d{2,4}\) ?\d{1,4}", top) if (k := own(m.group()))]
    return "" if not seen or any(k == filed for k, _ in seen) else seen[0][1]


def open_file(a: argparse.Namespace) -> tuple[dict, Path, str]:
    """The user's own PDF."""
    path = Path(a.file)
    if not path.is_file():
        raise SystemExit(f"No such file: {path}")
    st = path.stat()
    key = hashlib.sha1(f"{path.resolve()}{st.st_size}{st.st_mtime}".encode()).hexdigest()[:10]
    text = pdf_text(path, cache_dir() / DOCS / f"file-{key}.txt")
    print(f"The user's file: {path}")
    return {}, path, text


def tell_scan(path: Path, text: str) -> None:
    if "\f" not in text:
        return
    if pt.is_scan(text):
        print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images (pdftoppm -r 110 -png), or give the user the link.")
    elif bare := pt.textless_pages(path, text):
        print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))}{' ...' if len(bare) > 30 else ''} (scanned). Their content is "
              "missing below: look at them as images (pdftoppm -r 110 -png -f N -l N), and never say that the document lacks something before you have.")


# Text from Word documents: blocks divided by blank lines, no pages

_NUMBERED = re.compile(r"[\W_]{0,4}(\d{1,4})\*{0,3}\.(?=[*\s]|$)")  # also "44*. The State": the italics begin before the point
_OWN_SERIES = 15  # a list inside a paragraph is shorter; from here on it is another series of numbers


def blocks_of(text: str) -> list[str]:
    return [b for b in text.split("\n\n") if b.strip()]


def _bare(b: str) -> str:
    return " ".join(re.sub(r"\*|\s*\[fn [^\]]+\]", "", b).split())


def looks_like_heading(b: str) -> bool:
    """Short, starts as a title does, no full stop. The site's headings have no
    markup that survives in all eight databases, so this goes by form."""
    s = _bare(b)
    if re.search(r"[^\W\d]\W? ?\d{1,3}$", s) and not re.search(r"(?i)\b(?:art\.?|articles?|chapter|part|appendix|annex|section|no\.?|recommendation|theme|protocol|and|&|et|og) ?\d+$", s):
        return False  # a line in the table of contents
    return (2 < len(s) < 160 and "\n" not in b.strip() and " | " not in b and not re.search(r"[.;:,][\"”’')\]]*$|\.{4,}", s) and not s.startswith(("[fn", "•", "- ", "–", "“", "\"", "("))
            and bool(re.match(r"[\W\d]*[^\W\d_]", s)) and (m := re.search(r"[^\W\d_]", s)) is not None and m.group().isupper())


def series(blocks: list[str]) -> list[list[tuple[int, int]]]:
    """Every run of numbered paragraphs, [(index, number)], the longest first.
    Reports number their paragraphs straight through, but numbered headings,
    lists inside a paragraph, recommendations in an appendix and a
    bibliography have numbers too."""
    stop = next((i for i, b in enumerate(blocks) if b.strip() == "FOOTNOTES"), len(blocks))
    left = [(i, int(m.group(1))) for i, b in enumerate(blocks[:stop]) if (m := _NUMBERED.match(b)) and int(m.group(1))]
    # "29. Employment Act 2005" can be a heading, or a paragraph that introduces a quotation: it counts for less.
    # A long text counts for more: paragraphs are longer than a list's items.
    worth = {i: 0.3 if looks_like_heading(blocks[i]) else 1 + min(len(blocks[i].split()), 100) / 200 for i, _ in left}
    out: list[list[tuple[int, int]]] = []
    while len(left) > 2 and len(out) < 8:
        at: dict[int, list[int]] = {}      # number -> positions in `left`
        begins: list[int] = []             # where the run of nearest predecessors began
        length: list[int] = []
        score: list[float] = []
        back: list[int] = []
        for k, (i, n) in enumerate(left):
            near = at.get(n - 1, [])
            begins.append(begins[near[-1]] if near else i)
            length.append(length[near[-1]] + 1 if near else 1)
            best, prev = (worth[i] if n <= 3 else -99.0), -1
            for step in range(1, 6):
                options = at.get(n - step, [])
                last = options[-1] if options else -1
                for o in reversed(options):
                    # `last` stands between and belongs to a series of its own: do not jump over it
                    if o != last and length[last] >= _OWN_SERIES and begins[last] > left[o][0]:
                        continue
                    # Another n stands between: the longer the way past it, the likelier that this one
                    # is of another series (a bibliography). Without one, tables may stand between.
                    passed = any(left[x][0] > left[o][0] for x in at.get(n, [])[-1:])
                    if (s := score[o] + worth[i] - 0.5 * (step - 1) - (max(0, i - left[o][0] - 10) / 10 if passed else 0)) > best:
                        best, prev = s, o
            score.append(best)
            back.append(prev)
            at.setdefault(n, []).append(k)
        k = max(range(len(left)), key=lambda x: score[x])
        if score[k] < 3:
            break
        run = []
        while k >= 0:
            run.append(left[k])
            k = back[k]
        run.reverse()
        used = set(run)
        left = [x for x in left if x not in used]
        out.append(run)
    return out


def paragraphs(blocks: list[str]) -> tuple[dict[int, int], list[list[tuple[int, int]]]]:
    """({number: block} of the document's own paragraphs, other series after or before them)."""
    runs = [r for r in series(blocks) if len(r) >= 5 and sum(not looks_like_heading(blocks[i]) for i, _ in r) * 2 > len(r)]
    if not runs:
        return {}, []

    def size(r: list[tuple[int, int]]) -> int:
        return sum(len(b.split()) for b in blocks[r[0][0]:r[-1][0] + 1])

    # By the words of the numbered blocks themselves: a few scattered numbers can span the whole text
    main = max(runs, key=lambda r: sum(len(blocks[i].split()) for i, _ in r))
    if size(main) * 4 < sum(len(b.split()) for b in blocks if not b.startswith("[fn ")) and len(main) < 12:
        return {}, sorted(runs)
    lo, hi = main[0][0], main[-1][0]
    return {n: i for i, n in main}, [r for r in runs if r is not main and (r[0][0] > hi or r[-1][0] < lo)]


_MAJOR = re.compile(r"(?:PART|CHAPTER|APPENDIX|ANNEX|Part|Chapter|Appendix|Annex|APPENDICE|ANNEXE)\b|(?=[IVX])[IVX]{1,5}\s?[.–-]\s?|Comments from the national authorities")
_MIDDLE = re.compile(r"[A-Z]\s?[.–-]\s?\S")


def _in_list(blocks: list[str], k: int) -> bool:
    """A bibliography's "75. Norwegian Directorate of Health, Information", between 74 and 76, is no heading."""
    if not (m := _NUMBERED.match(blocks[k])):
        return False
    n = int(m.group(1))
    return any(0 <= j < len(blocks) and (x := _NUMBERED.match(blocks[j])) and int(x.group(1)) == n + j - k for j in (k - 1, k + 1))


def place_of(blocks: list[str], i: int, paras: dict[int, int]) -> str:
    """The headings above a block: the part, the section, and the nearest one.
    The part can tell whose view it is ("SUBMISSIONS OF THE PARTIES")."""
    inside = set(paras.values())
    near = middle = major = ""
    for k in range(i - 1 if _NUMBERED.match(blocks[i]) else i, -1, -1):
        if k in inside or not looks_like_heading(blocks[k]):
            continue
        s = _bare(blocks[k])
        if re.search(r"\bF-67075\b|Strasbourg Cedex", s) or _in_list(blocks, k):
            continue
        letters = re.sub(r"[\W\d_]", "", s)
        near = near or s
        if _MAJOR.match(s) or len(letters) > 5 and letters.isupper():
            major = s
            break
        if not middle and _MIDDLE.match(s):
            middle = s
    head = " > ".join(dict.fromkeys(x for x in (major, middle, near) if x))
    if any(b.strip() == "FOOTNOTES" for b in blocks[:i + 1]):
        head = "FOOTNOTES: see where the note's number stands in the text"
        return f"[under: {head}]"
    n = max((n for n, k in paras.items() if k <= i), default=0)
    last = max(paras, default=0)
    if n and i != paras[n] and (m := _NUMBERED.match(blocks[i])):  # a recommendation in a list of its own is not para. n
        return ", ".join(x for x in (f"[under: {head}]" if head else "", f"NOT A PARAGRAPH: no. {m.group(1)} of a list, after para. {n}") if x)
    if n and i > paras[n] and near and any(looks_like_heading(blocks[j]) and not _in_list(blocks, j) for j in range(paras[n] + 1, i + 1)):
        # a question in a checklist stands under a heading of its own, after the paragraphs of the one before
        return f"[under: {head}], NO PARAGRAPH NUMBER: after para. {n}, under a new heading. Cite the heading"
    where = "" if not n else f"para. {n}" if n < last or i == paras[n] else f"after the last numbered paragraph ({last})"
    return ", ".join(x for x in (f"[under: {head}]" if head else "", where) if x)


NOT_PRINTED = f"NOT PRINTED, because it is longer than {SHORT:,} words: use `outline`, `para` or `grep`, or read the .txt."
UNNUMBERED = "No numbered paragraphs: cite by heading{}, never as \"para.\""


def describe_numbers(blocks: list[str], paras: dict[int, int], others: list[list[tuple[int, int]]]) -> str:
    if not paras and others:
        return ("NO SINGLE SERIES OF PARAGRAPH NUMBERS. Numbered passages, which can be quoted provisions or a part's own paragraphs (cite with the heading): "
                + "; ".join(f"{r[0][1]}-{r[-1][1]} {place_of(blocks, r[0][0], {})} \"{_bare(blocks[r[0][0]])[:60]}\"" for r in others))
    if not paras:
        return UNNUMBERED.format("") + "."
    first, last = min(paras), max(paras)
    gone = [str(n) for n in range(first, last) if n not in paras]
    s = f"Numbered paragraphs: {first}-{last}"
    if gone:
        s += f"\n  not found as paragraphs of their own: {', '.join(gone[:20])} (look at the text around them)"
    for r in others:
        s += (f"\n  ANOTHER SERIES, {r[0][1]}-{r[-1][1]}, {'after' if r[0][0] > paras[last] else 'before'} these: {place_of(blocks, r[0][0], {}) or 'no heading'} "
              f"\"{_bare(blocks[r[0][0]])[:80]}\". Do not cite those numbers as the document's paragraphs.")
    return s


# ---------------------------------------------------------------------------
# Commands


def cmd_get(a: argparse.Namespace) -> None:
    if len(a.doc) < 2:
        return get_one(a, a.doc[0] if a.doc else None)
    failed = []
    for ref in a.doc:
        print(f"\n=== {ref}")
        try:
            get_one(a, ref)
        except SystemExit as e:
            if str(e).startswith("BLOCKED"):
                raise
            print(e)
            failed.append(ref)
    if failed:
        print()
        note(f"NOT READ: {', '.join(failed)}. Say so to the user.")


def get_one(a: argparse.Namespace, ref: str | None) -> None:
    d, path, text = open_doc(a, ref)
    out = path.with_suffix(".txt") if not a.file else cache_dir() / DOCS / (path.stem + ".txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    pages = f"{text.count(chr(12))} pages, " if "\f" in text else ""
    print(f"File: {path}\nText: {out}  ({pages}{len(text.split())} words)")
    if "\f" in text:
        if not pt.is_scan(text):
            print(pt.numbering(text) if len(pt.paragraphs(text)) >= 5 else UNNUMBERED.format(" and page (`page`)") + ".")
            print("\n" + text.replace("\f", "\n").strip() if len(text.split()) <= SHORT else NOT_PRINTED)
        return
    if d and pdf_url(d):
        print(f"PDF:  {pdf_url(d)}{PDF_NOTE}")
    blocks = blocks_of(text)
    paras, others = paragraphs(blocks)
    print(describe_numbers(blocks, paras, others))
    if len(text.split()) <= SHORT:
        print("\n" + text.strip())
    else:
        print(NOT_PRINTED)


def cmd_outline(a: argparse.Namespace) -> None:
    d, _, text = open_doc(a, a.doc)
    print()
    if "\f" in text:
        paras = pt.paragraphs(text)
        heads = pt.headings(text, 0, len(text), paras)
        for at, h in heads[:a.limit or 120]:
            after = next((n for n, p in paras if p > at), 0)
            print(f"  PDF page {text.count(chr(12), 0, at) + 1}{f', from para. {after}' if after else ''}: {h}")
        left = len(heads) - (a.limit or 120)
    else:
        blocks = blocks_of(text)
        paras, _ = paragraphs(blocks)
        inside, start = set(paras.values()), min(paras.values(), default=0)
        stop = next((i for i, b in enumerate(blocks) if b.strip() == "FOOTNOTES"), len(blocks))
        lines = []
        for i, b in enumerate(blocks[:stop]):
            if i in inside or not looks_like_heading(b) or i < start - 3:  # before that: the cover and the contents
                continue
            n = min((n for n, k in paras.items() if k > i), default=0)
            lines.append((f"  from para. {n}: " if n else "  ") + _bare(b))
        for x in lines[:a.limit or 120]:
            print(x)
        left = len(lines) - (a.limit or 120)
        print("[The headings are recognised by their form: one can be missing.]")
    if left > 0:
        print(f"  ... {left} more headings: --limit {left + (a.limit or 120)}")


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para DOC 5` or, with --file, `para 5`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the document (in quotes) and the numbers; with --file, the numbers only.")


def cmd_para(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    _, _, text = open_doc(a, ref)
    if "\f" in text:
        if len(pt.paragraphs(text)) < 5:
            raise SystemExit(UNNUMBERED.format(" and page (`page`)") + ".")
        for i, (lo, hi) in enumerate(wanted):
            print("\n" + pt.para_text(text, lo, hi, part=a.part, note=not i, tidy=True))
        return
    blocks = blocks_of(text)
    paras, others = paragraphs(blocks)
    if not paras:
        raise SystemExit(UNNUMBERED.format("") + ". `grep` finds a passage.")
    order, last = sorted(paras), max(paras)
    for lo, hi in wanted:
        if hi > last:
            print(f"\nThe last numbered paragraph is {last}" + (f"; there is no para. {lo}." if lo > last else "."))
        for n in range(max(lo, 1), min(hi, last) + 1):
            if n not in paras:
                before = max((x for x in order if x < n), default=0)
                print(f"\n[para. {n}] NOT FOUND as a paragraph of its own: its text may stand at the end of para. {before}. Read around it in the .txt.")
                continue
            after = next((x for x in order if x > n), 0)
            end = paras[after] if after else next((i for i in range(paras[n] + 1, len(blocks)) if looks_like_heading(blocks[i]) or blocks[i].strip() == "FOOTNOTES"), len(blocks))
            body = blocks[paras[n]:end]
            while len(body) > 1 and looks_like_heading(body[-1]) and after:
                body.pop()  # the headings of what comes next
            head = place_of(blocks, paras[n], {})
            if new := next((j for j in range(1, len(body)) if looks_like_heading(body[j])), 0):
                body.insert(new, f"[UNDER A NEW HEADING, so perhaps no part of para. {n}:]")
            print(f"\n[para. {n}]" + (f" {head}" if head else "") + "\n" + "\n\n".join(body[:40]))
            if len(body) > 40:
                print(f"[{len(body) - 40} more blocks follow: read them in the .txt]")
            for r in others:
                if at := next((i for i, m in r if m == n), None):
                    note(f"another series of numbers has a {n} too, {place_of(blocks, at, {}) or 'without a heading'}: \"{_bare(blocks[at])[:90]}\"")
    if notes := dict.fromkeys(m for lo, hi in wanted for n in range(lo, hi + 1) if n in paras for m in re.findall(r"\[fn ([^\]]+)\]", "\n".join(
            blocks[paras[n]:next((paras[x] for x in order if x > n), paras[n] + 1)]))):
        print("\nFootnotes:")
        for m in notes:
            for b in blocks[paras[last]:]:
                if b.startswith(f"[fn {m}] "):
                    print("  " + b)


def cmd_page(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    d, _, text = open_doc(a, ref)
    if "\f" not in text:
        more = f" For its page numbers, download the site's PDF and use --file: {pdf_url(d)}" if pdf_url(d) else ""
        raise SystemExit("This document is read as a Word file, without pages: use `para` or `grep`." + more)
    pages, printed = text.split("\f"), pt.printed_pages(text)
    for lo, hi in wanted:
        for n in range(max(lo, 1), min(hi, lo + 19) + 1):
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
        raise SystemExit("Give the document (in quotes) and the phrase; with --file, the phrase only.")
    refs = [None] if a.file else [x.strip() for x in a.target[0].split(",") if x.strip()]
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
            failed.append(str(ref))
    print()
    if failed:
        note(f"NOT SEARCHED: {', '.join(failed)}. Say so to the user.")
    if not hits:
        note("only this form of the words was looked for: try another form, or one word of it.")


def grep_one(a: argparse.Namespace, ref: str | None, phrase: str, limit: int) -> int:
    _, _, text = open_doc(a, ref)
    if "\f" in text:
        if pt.is_scan(text):
            raise SystemExit("A scan without text cannot be searched.")
        n, found = pt.excerpts(text, phrase, 10 ** 6, heads=True, notes=True)
    else:
        blocks, pat = blocks_of(text), re.compile(r"(?<!\w)" + re.escape(norm(phrase)))
        paras, _ = paragraphs(blocks)
        n, found = 0, []
        for i, b in enumerate(blocks):
            if k := len(pat.findall(norm(re.sub(r"\*", "", b)))):
                n += k
                found.append(f"{place_of(blocks, i, paras)}\n    {b}".strip())
    print(f"\n{pt.times(n)} of {phrase!r} in this document"
          + (f"; the first {limit} of {len(found)} passages (--limit {len(found)} shows all):" if len(found) > limit else ":" if found else "."))
    for x in found[:limit]:
        print(f"  - {x}")
    return n


def cmd_cache(a: argparse.Namespace) -> None:
    docs = [p for p in (cache_dir() / DOCS).glob("*") if p.suffix in (".pdf", ".html")]
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; answers of "
          f"the sites are kept {QUERY_TTL // 3600} hours (--refresh asks again)")


def common_options() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--refresh", action="store_true", help="ask the sites again instead of using the cache")
    return p


def add_reading(add: Callable, get: Callable = cmd_get, outline: Callable = cmd_outline, para: Callable = cmd_para,
                page: Callable = cmd_page, grep: Callable = cmd_grep) -> None:
    """The commands that read one document. add(name, function, help) makes a subparser."""
    p = add("get", get, "download a document and its text")
    p.add_argument("doc", nargs="*")
    p.add_argument("--file")
    p.add_argument("--lang", type=language, default="")
    p = add("outline", outline, "a document's headings with paragraph numbers")
    p.add_argument("doc", nargs="?")
    p.add_argument("--file")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)
    for name, fn, help_ in (("para", para, "numbered paragraphs"), ("page", page, "pages of a PDF"), ("grep", grep, "passages with a phrase")):
        p = add(name, fn, help_)
        p.add_argument("target", nargs="+")
        p.add_argument("--file")
        p.add_argument("--lang", type=language, default="")
        if name == "para":
            p.add_argument("--part", type=int, default=0)
        if name == "grep":
            p.add_argument("--limit", type=int, default=0)
    add("cache", cmd_cache, "where the downloaded files are")


def main(ap: argparse.ArgumentParser, argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ap.commands:  # options may stand anywhere, also between the words
        a = ap.commands[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = ap.parse_args(argv)
    REFRESH = a.refresh
    a.fn(a)
    return 0


def run(entry: Callable[[], int]) -> None:
    try:
        code = entry()
        sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = 0
    sys.exit(code)
