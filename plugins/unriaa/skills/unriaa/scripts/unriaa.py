#!/usr/bin/env python3
"""unriaa.py - the UN's Reports of International Arbitral Awards, read live
from legal.un.org/riaa. Stdlib only; PDF text comes from `pdftotext`
(poppler) or else `pypdf`. How the site behaves: docs/unriaa.md in the repo.

Cache layout (under the resolved cache dir):

  pages/<hash>.html      volume and party pages (PAGE_TTL)
  docs/<name>.pdf|.txt   awards and their text (pages split by form feeds)
  downloads.log          times of the last hour's PDF downloads
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
import http.client
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from pdf_text import norm  # noqa: E402
from source_text import SPACES  # noqa: E402

SITE = "https://legal.un.org/riaa/"
USER_AGENT = "unriaa-skill/0.1.10 (+https://github.com/StianOby/claude-legal-tools)"
PAGE_TTL = 86400
BULK_LIMIT, BULK_PAUSE = 60, 2.0  # more PDFs than this in an hour needs the user's word (--bulk)
# Volumes that hold only decisions of claims commissions and the like, and
# those where the heading tells.
COMMISSION_VOLUMES, MIXED_VOLUMES = range(4, 9), (9, 10, *range(11, 17), 29)


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("UNRIAA_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "unriaa"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "unriaa"
    else:
        p = Path.home() / ".cache" / "unriaa"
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


def request(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 405, 429):
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry. Give the user this link.")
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
    raw = request(SITE + path)
    _write(f, raw)
    return raw.decode("utf-8", "replace")


def inline(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES).replace("\xad", "")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------
# Volumes


LAST_SCAN = 23  # later volumes have the typeset text
ROMAN = [(50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def roman(n: int) -> str:
    out = ""
    for v, r in ROMAN:
        while n >= v:
            out, n = out + r, n - v
    return out


def volume_number(s: str) -> int:
    s = s.strip().upper()
    if s.isdigit():
        return int(s)
    return next((n for n in range(1, 90) if roman(n) == s), 0)


class Node:
    """A row of a volume's table of contents."""

    def __init__(self, vol, depth, title, start, end, pdf, parent):
        self.vol, self.depth, self.title, self.start, self.end = vol, depth, title, start, end
        self.pdf, self.parent, self.alt, self.kids = pdf, parent, [], []

    @property
    def path(self) -> list["Node"]:
        """From the top heading down to this row."""
        return (self.parent.path if self.parent else []) + [self]

    @property
    def commission(self) -> bool:
        return self.vol in COMMISSION_VOLUMES or (
            self.vol in MIXED_VOLUMES and "commission" in norm(self.path[0].title))

    def pages(self) -> str:
        if self.start is None:
            return ""
        return f"p. {self.start}" if self.end in (None, self.start) else f"pp. {self.start}-{self.end}"


_FRONT = re.compile(r"(?i)foreword|avant-propos|table of (abbrev|contents)|complete pdf|table des|\[?(maps?|figures?|cartes?)\b")
_FILE = re.compile(r"riaa/cases/(vol_[IVXL]+/[^\"&?]+\.pdf)", re.I)


def file_range(name: str) -> tuple[int | None, int | None]:
    m = re.match(r"([ivxl]+|\d+)(?:-(\d+))?(?=[-_. ])", name.rsplit("/", 1)[-1], re.I)
    if not m:
        return None, None
    lo = int(m.group(1)) if m.group(1).isdigit() else 1
    return lo, int(m.group(2)) if m.group(2) else lo


def _words(title: str) -> set[str]:
    return set(re.findall(r"\w+", norm(title)))


def parse_volume(s: str, vol: int) -> list[Node]:
    s = re.sub(r"(?s)<!--.*?-->", "", s)
    i = s.find('class="tbl"')
    if i < 0:
        raise SystemExit(f"Volume {roman(vol)} has no table of contents on its page: has the site changed?")
    s = s[i:]
    s = s[:s.find("</table>")] if "</table>" in s else s
    out: list[Node] = []
    stack: list[Node] = []
    twin = 0  # rows left that give the row above in the other language
    for attrs, row in re.findall(r"(?is)<tr([^>]*)>(.*?)(?=<tr\b|\Z)", s):
        cells = [(a, inline(c), c) for a, c in re.findall(r"(?is)<td([^>]*)>(.*?)(?=<td\b|</tr|\Z)", row)]
        if not cells:
            continue
        pdf = next((m.group(1) for _, _, c in cells if (m := _FILE.search(c))), "")
        last = cells[-1]
        number = int(last[1]) if len(cells) > 1 and re.fullmatch(r"\d{1,4}", last[1]) else None
        words = [t for _, t, _ in (cells[:-1] if number is not None or pdf and not last[1] else cells) if t]
        title = " ".join(words)
        span = next((int(m.group(1)) for a, _, _ in reversed(cells) if (m := re.search(r'rowspan="?(\d+)', a))), 1)
        if _FRONT.match(title) or not title:
            twin = max(span - 1, twin - 1, 0)
            continue
        if twin and number is None and not pdf:
            twin -= 1
            if out:
                out[-1].alt.append(title)
            continue
        twin = span - 1 if number is not None or pdf else 0
        if number is not None:  # "Award, 1953 19 | 19"
            title = re.sub(rf"\s+{number}$", "", title)
        if "part" in attrs:
            stack = []
            if re.fullmatch(r"(?i)(part(ie)?\s+[IVXL]+\W*)+", title):
                continue
        depth = -1 if "part" in attrs else next((k for k, c in enumerate(cells) if c[1]), 0)
        lo, hi = file_range(pdf) if pdf else (number, None)
        while stack and stack[-1].depth >= depth:
            stack.pop()
        n = Node(vol, depth, title, lo, hi, pdf, stack[-1] if stack else None)
        if n.parent:
            n.parent.kids.append(n)
        stack.append(n)
        out.append(n)
    # "Territorial Sovereignty (Eritrea and Yemen)", 209-332, and on its level
    # "Award ... (Territorial Sovereignty ...)", 211: one award, listed twice
    for n, m in zip(out, out[1:]):
        if (n.pdf and not m.pdf and m.depth == n.depth and m.parent is n.parent and None not in (n.start, m.start)
                and n.start <= m.start <= n.end and _words(n.title) <= _words(m.title)):
            m.parent, m.depth = n, n.depth + 0.5
            n.kids.append(m)
    # a row with a page but no file runs to the next row on its level
    for k, n in enumerate(out):
        if n.start is not None and n.end is None:
            nxt = next((m.start for m in out[k + 1:] if m.start is not None and m.depth <= n.depth), None)
            top = next((m.end for m in out if m.pdf and m.end and m.start <= n.start <= m.end), None)
            n.end = max(n.start, nxt - 1) if nxt and nxt >= n.start and not (top and nxt > top) else top
    return out


_VOLS: dict[int, list[Node]] = {}


def volumes() -> list[int]:
    s = re.sub(r"(?s)<!--.*?-->", "", page(""))
    if (m := re.search(r'(?is)<a href="([^"]+)"[^>]*>\s*Full-text Search', s)) and "unavailable" not in m.group(1):
        note(f"The site's full-text search seems to be back: {m.group(1)}. This skill cannot use it yet. Tell the user, and that "
             "issue #63 at github.com/StianOby/claude-legal-tools is about adding it.")
    vols = sorted({int(n) for n in re.findall(r"vol_(\d+)\.shtml", s)})
    if not vols:
        raise SystemExit(f"No volumes found on {SITE}: has the page changed?")
    # all of them at once on first use: 34 pages, a few seconds
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda n: page(f"vol_{n}.shtml"), vols))
    return vols


def volume(n: int) -> list[Node]:
    if n not in _VOLS:
        _VOLS[n] = parse_volume(page(f"vol_{n}.shtml"), n)
    return _VOLS[n]


def check_volume(s: str) -> int:
    n = volume_number(s)
    vols = volumes()
    if n not in vols:
        raise SystemExit(f"There is no volume {s} online; the site has volumes {roman(vols[0])}-{roman(vols[-1])}.")
    return n


def show(n: Node, indent: str = "", width: int = 220) -> str:
    title = n.title + "".join(f" / {a}" for a in n.alt[:1])
    title = title if len(title) <= width else title[:width - 3] + "..."
    return f"{indent}{title}" + (f" | {n.pages()}" if n.start is not None else "")


# ---------------------------------------------------------------------------
# Finding an award


# Names in use that the titles lack
KNOWN = {"naulilaa incident arbitration": "vol. II, p. 1011 (Portugal v. Germany, 31 July 1928): `get II 1011`",
         "saint st pierre miquelon delimitation canada france": "vol. XXI, p. 265 (Canada/France, 10 June 1992): `get XXI 265`",
         "eritrea ethiopia eecc claims commission": "vol. XXVI, which holds the Commission's awards: `volume XXVI`"}
_BOTH = {"ile": "island", "island": "ile", "fonds": "fund", "pieux": "pious", "saint": "st", "affaire": "case", "detroit": "strait", "canal": "channel"}


def has(word: str, text: str) -> bool:
    return any(re.search(r"\b" + re.escape(w), text) for w in (word, _BOTH.get(word)) if w)


def partly(words: list[str], where: list[int], most: int = 6) -> list[Node]:
    """The rows that have most of the words, when none has them all."""
    good = []
    for v in where if len(words) > 1 else []:
        for n in volume(v):
            text = norm(" ".join([n.title, *n.alt]))
            got = [w for w in words if has(w, text)]
            if len(got) * 2 >= len(words) and any(len(w) > 4 for w in got):
                good.append((-len(got), v, n))
    best = min((g[0] for g in good), default=0)
    return [n for k, _, n in good if k == best][:most]


def cmd_find(a: argparse.Namespace) -> None:
    words = [w for w in re.findall(r"\w+", norm(" ".join(a.words))) if w not in ("v", "c", "the", "case", "of", "and", "de", "du", "des", "la", "le", "les", "et")]
    if not words:
        raise SystemExit("Give words of the title: a ship, a party, a place.")
    hits: list[Node] = []
    for v in [check_volume(a.volume)] if a.volume else volumes():
        for n in volume(v):
            text = norm(" ".join(" ".join([m.title, *m.alt]) for m in n.path))
            if all(has(w, text) for w in words) and not any(p in hits for p in n.path[:-1]):
                hits.append(n)
    hits.sort(key=lambda n: n.commission)  # stable: by volume within each group
    group = None
    for n in hits[:a.limit]:
        if n.commission != group:
            group = n.commission
            print("\nClaims and conciliation commissions:" if group else "\nArbitrations:")
        above = " > ".join(m.title[:80] for m in n.path[:-1] if re.search(r"\w{4}", m.title) and not re.match(r"(?i)(decisions?|section|opinions)\b", m.title))
        print(f"\nVol. {roman(n.vol)}" + (f", {above}" if above else "") + "\n" + show(n, "  "))
        kids = n.kids[:12] if len(hits) <= 12 else []
        for k in kids:
            print(show(k, "    - ", 150))
        if kids and len(n.kids) > len(kids):
            print(f"    ... {len(n.kids) - len(kids)} more: `volume {roman(n.vol)}`")
    if not hits:
        if known := next((x for k, x in KNOWN.items() if all(w in k.split() for w in words)), None):
            print(f"\nNo title has these words, but the award is probably this: {known}")
        near = partly(words, [check_volume(a.volume)] if a.volume else volumes())
        if near:
            print("\nNo title has all the words. PARTIAL MATCHES, with some of them:")
            for n in near:
                print(f"\nVol. {roman(n.vol)}\n" + show(n, "  "))
    print(f"\n{len(hits)} found" + (f", {a.limit} shown: add a word, or raise --limit" if len(hits) > a.limit else "")
          + ". The words are looked for in the titles only, English or French, not in the text of the awards.")
    if not hits:
        note("Try one distinctive word, the French name, or `party <State>`. UNRIAA has no awards between a State and a private "
             "party, and is years behind: a missing award may still exist. For cases at the PCA, use the pca skill.")


def cmd_volume(a: argparse.Namespace) -> None:
    v = check_volume(a.volume)
    nodes = volume(v)
    print(f"UNRIAA vol. {roman(v)}, {SITE}vol_{v}.shtml")
    shown = [n for n in nodes if a.all or n.depth <= 0 or n.pdf]
    base = min((n.depth for n in shown), default=0)
    for n in shown[:a.limit]:
        print(show(n, "  " * int(n.depth - base + 1), 150))
    if len(shown) > a.limit:
        print(f"{len(shown) - a.limit} more rows: raise --limit, or use `find <words> --volume {roman(v)}`.")
    if len(shown) < len(nodes):
        print(f"({len(nodes) - len(shown)} rows for parts of an award left out: --all)")


def cmd_party(a: argparse.Namespace) -> None:
    index = page("states/")
    links = {norm(inline(t)): (inline(t), h) for h, t in re.findall(r'(?is)<a href="([\w-]+\.shtml)"[^>]*>(.*?)</a>', index)}
    q = re.sub(r"^the ", "", norm(" ".join(a.state)))
    q = {"usa": "united states", "us": "united states", "united states of america": "united states", "uk": "united kingdom",
         "great britain": "united kingdom", "russian federation": "russia"}.get(q, q)
    hit = [links[q]] if q in links else [v for k, v in links.items() if re.match(re.escape(q) + r"\b", k)]
    if len(hit) != 1:
        raise SystemExit(("Several match: " + ", ".join(t for t, _ in hit) if hit else f"No party {' '.join(a.state)!r}. The site's list: "
                          + ", ".join(t for t, _ in links.values())) + ".")
    name, href = hit[0]
    s = re.sub(r"(?s)<!--.*?-->", "", page("states/" + href))
    print(f"Awards with {name} as a party, {SITE}states/{href}")
    count = 0
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)(?=<tr\b|</table)", s):
        c = [inline(x) for x in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
        if len(c) < 3:
            continue
        lo, hi = file_range(m.group(1)) if (m := _FILE.search(row)) else (None, None)
        count += 1
        if count <= a.limit:
            where = f", {'p.' if lo == hi else 'pp.'} {lo}" + (f"-{hi}" if hi != lo else "") if lo else ""
            print(f"  {c[0]} | {c[1]} | vol. {c[2]}{where}")
    print(f"{count} entries" + (f", {a.limit} shown: raise --limit" if count > a.limit else ""))
    note("The UN updates these lists by hand, so the newest volumes can be missing: use `find` as well.")


# ---------------------------------------------------------------------------
# Citations


_VOL = r"(?:[ivxl]+|\d{1,2})"


def parse_citation(s: str) -> tuple[int, int, int | None]:
    """(volume, first page, pinpoint) of "2 RIAA 829, 838", "UNRIAA vol. II, p. 829" ..."""
    t = norm(s)
    t = re.sub(r"r\.? ?i\.? ?a\.? ?a\.?|reports of international arbitral awards|recueil des sentences arbitrales|\brsa\b|\br\. ?s\. ?a\.|\brep(?:orts|\.)? (?:of )?int'?l\.? arb(?:itral|\.)? awards", " riaa ", t)
    t = re.sub(r"\b(?:bind|tome|t\.)\s*(?=[ivxl\d])", "vol. ", t)
    t = re.sub(r"\bu\.? ?n\.? ?(?= riaa)|\(\d{4}\)|\[\d{4}\]", " ", t)
    m = (re.search(rf"\bvol(?:ume|\.)?\s*({_VOL})\b", t) or re.search(rf"\b({_VOL})\s+riaa\b", t)
         or re.search(rf"\briaa\W+({_VOL})\b", t) or re.match(rf"\s*({_VOL})\b", t))
    if m:
        after = re.sub(r"^\W*riaa\b", "", t[m.end():])
        # the date or tribunal in brackets, a note, and another series' reference are no pages
        after = re.sub(r"\((?!\s*(?:at |pp?\.? ?)?\d{1,4}\s*\))[^)]*\)?", " ", after)
        after = re.sub(r"\b(?:foot)?(?:notes?|n\.|nn\.|fn\.?)\s*\d+.*|[,;]\s*\d+ (?:ilr|ilm|icj|pcij|ajil|rgdip|lgdj)\b.*", " ", after)
        nums = re.match(r"\W*(?:(?:pp?|pages?|s|at)\b\.?\s*)?(\d{1,4})\b", after) or re.search(
            r"\b(?:pp?|pages?|s|at)\.?\s*(\d{1,4})", after) or re.search(r"(?<![\d.])(\d{1,4})\b", after)
        if nums and volume_number(m.group(1)):
            rest = re.sub(r"^\s*-\s*\d+", "", after[nums.end():])
            pin = re.search(r"\d{1,4}", re.sub(r"(?:paras?\.?|¶+|§+)\s*\d+.*", "", rest))
            return volume_number(m.group(1)), int(nums.group(1)), int(pin.group(0)) if pin else None
    raise SystemExit(f"No volume and page found in {s!r}. Write it as \"RIAA II 829\" or \"RIAA vol. II, p. 829\".")


def span_of(v: int) -> tuple[int, int]:
    ends = [(n.start, n.end or n.start) for n in volume(v) if n.start is not None]
    return min(a for a, _ in ends), max(b for _, b in ends)


def candidates(v: int, p: int, upto: int = 0) -> list[Node]:
    """The rows with their own file for a page: those that begin there, else
    the narrowest that contain it. upto: the last page wanted, if a file has
    them all."""
    files = [n for n in volume(v) if n.pdf and n.start is not None]
    files = [n for n in files if n.start <= p and upto <= n.end] or files
    here = [n for n in files if n.start == p]
    if not here:
        # a page-only row that begins here (a dissent, a decision inside a larger file)
        around = [n for n in files if n.start <= p <= (n.end or n.start)]
        least = min((n.end - n.start for n in around), default=0)
        here = [n for n in around if n.end - n.start == least]
    out: list[Node] = []
    for n in sorted(here, key=lambda n: ((n.end or n.start) - n.start, -n.depth)):
        if n.pdf not in [m.pdf for m in out]:
            out.append(n)
    return out


def outside(v: int, p: int) -> str:
    lo, hi = span_of(v)
    msg = f"Volume {roman(v)} has no page {p} in its table of contents (pp. {lo}-{hi})."
    if v <= 3 or not lo <= p <= hi:
        others = [roman(x) for x in (1, 2, 3) if x != v and x in volumes() and span_of(x)[0] <= p <= span_of(x)[1]]
        if others and p > 600:
            msg += f" Volumes I-III are paged through: p. {p} is in volume {others[0]}."
    return msg


def cmd_cite(a: argparse.Namespace) -> None:
    v, first, pin = parse_citation(" ".join(a.citation))
    v = check_volume(str(v))
    print(f"Read as: volume {roman(v)}, first page {first}" + (f", pinpoint p. {pin}" if pin else ""))
    begin = [n for n in volume(v) if n.start == first]
    hits = begin or candidates(v, first)
    if not hits:
        raise SystemExit(outside(v, first))
    if begin:
        print(f"Begins on p. {first}:")
    else:
        print(f"NOTHING BEGINS on p. {first}. The page is inside:")
    for n in hits:
        above = " > ".join(m.title[:90] for m in n.path[:-1])
        print(show(n, "  ") + (f"\n      in: {above}" if above else ""))
    if pin and not any(n.start <= pin <= (n.end or n.start) for n in hits):
        print(f"THE PINPOINT p. {pin} IS OUTSIDE these pages.")
    print(f"\nRead it: `get {roman(v)} {first}`, `page {roman(v)} {pin or first}`")


# ---------------------------------------------------------------------------
# Documents


def download_brake(bulk: bool) -> None:
    log, now = cache_dir() / "downloads.log", time.time()
    try:
        recent = [float(t) for t in log.read_text().split() if now - float(t) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= BULK_LIMIT:
        if not bulk:
            raise SystemExit(f"STOPPED: {len(recent)} PDFs downloaded from legal.un.org in the last hour. Ask the user before "
                             "going on: say how many more you would fetch and why. If they agree, rerun with --bulk.")
        time.sleep(BULK_PAUSE)
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]).encode())


def fetch(name: str, bulk: bool = False) -> tuple[Path, str]:
    stem = re.sub(r"[^\w.-]+", "_", name[:-4])
    pdf, txt = cache_dir() / "docs" / (stem + ".pdf"), cache_dir() / "docs" / (stem + ".txt")
    if REFRESH or not _has_content(pdf):
        download_brake(bulk)
        data = request(url_of(name), timeout=150)
        if b"%PDF" not in data[:1024]:
            raise SystemExit(f"MISSING on the UN's site: {url_of(name)} gives no PDF. The whole volume, which is large, is at "
                             f"{SITE}volumes/riaa_{name.split('/')[0][4:]}.pdf: give the user the link.")
        _write(pdf, data)
        txt.unlink(missing_ok=True)
    if not _has_content(txt):
        _write(txt, pt.extract(pdf).encode("utf-8"))
    return pdf, txt.read_bytes().decode("utf-8", "replace")


def url_of(name: str) -> str:
    return SITE + "cases/" + urllib.parse.quote(name, safe="/%-_.~()',")


class Doc:
    def __init__(self, n: Node, bulk: bool):
        self.node = n
        self.pdf, self.text = fetch(n.pdf, bulk)
        self.parts = self.text.split("\f")[:-1] or [self.text]
        self.title, self.date, self.first, self.last = cover(self.parts[0])
        self.has_cover = self.first is not None
        if self.first is None:
            self.first, self.last = n.start, n.end
        self.printed = pt.printed_pages(self.text)
        # The cover's page range decides, unless most numbers read on the
        # pages speak against it: a single one can be a footnote's.
        off = [p - i for i, p in enumerate(self.printed) if p]
        self.base = self.first - self.has_cover
        self.by_range = self.has_cover and (not off or max(set(off), key=off.count) == self.base)
        if not self.by_range and off:
            self.base = max(set(off), key=off.count)
        self.numbers = [self.base + i if self.first <= self.base + i <= (self.last or self.first) else None
                        for i in range(len(self.parts))]

    def index(self, p: int) -> tuple[int | None, bool]:
        """(position of printed page p, whether the page itself confirms it)"""
        i = p - self.base
        if not self.has_cover <= i < len(self.parts):
            return None, False
        lines = [x for x in self.parts[i].split("\n") if x.strip()]
        return i, bool(re.search(rf"(?<!\d){p}(?!\d)", "\n".join(lines[:2] + lines[-2:])))

    def offset(self, i: int) -> int:
        return sum(len(x) + 1 for x in self.parts[:i])


def cover(first: str) -> tuple[str, str, int | None, int | None]:
    """(title, date, first page, last page) from the cover page the UN puts in
    front of every file."""
    m = re.search(r"(?s)SENTENCES\s+ARBITRAL\w*\s+(.*?)\s*VOLUME\s+[IVXL]+\s*,?\s*pp?\.?\s*([ivxl\d]+)(?:\s*[-\u2013]\s*(\d+))?", first)
    if not m:
        return "", "", None, None
    lines = [" ".join(x.split()) for x in m.group(1).split("\n") if x.strip()]
    date = lines.pop() if len(lines) > 1 and re.search(r"\b1[789]\d\d|\b20\d\d", lines[-1]) and not re.match(r"(?i)(?:du|de|des|of|the)\b", lines[-1]) else ""
    lo = int(m.group(2)) if m.group(2).isdigit() else None
    return " ".join(lines), date, lo, (int(m.group(3)) if m.group(3) else lo) if lo else None


def open_award(a: argparse.Namespace, upto: int = 0) -> tuple[Doc, int]:
    v = check_volume(a.volume)
    if not re.fullmatch(r"\d{1,4}", a.page):
        raise SystemExit(f"Give one page number, not {a.page!r}.")
    p = int(a.page)
    found = candidates(v, p, upto)
    if not found:
        raise SystemExit(outside(v, p))
    if a.pick and a.pick > len(found):
        raise SystemExit(f"--pick goes to {len(found)}.")
    if len(found) > 1 and not a.pick:
        print(f"More than one file has p. {p}; reading [1]. For another, add --pick N:")
        for k, n in enumerate(found, 1):
            print(f"  [{k}] {show(n)}")
    d = Doc(found[(a.pick or 1) - 1], a.bulk)
    n = d.node
    print(f"UNRIAA vol. {roman(v)}, {n.pages()}")
    print(f"Contents page: {' > '.join(m.title for m in n.path)}")
    if d.title:
        print(f"Cover page: {d.title}" + (f" | {d.date}" if d.date else ""))
    print(f"URL: {url_of(n.pdf)}")
    if pt.is_scan(d.text):
        print("SCAN WITHOUT TEXT: read its pages as images (pdftoppm -r 110 -png), or give the user the link.")
    elif bare := textless(d):
        print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))} (scanned pages or maps): look at them as images "
              "(pdftoppm -r 110 -png -f N -l N).")
    if v <= LAST_SCAN:
        print("A SCANNED VOLUME: the text has recognition errors. Check every quotation against the page image: "
              f"pdftoppm -r 110 -png -f N -l N \"{d.pdf}\" out")
    return d, p


# A row for the agreement that an award quotes: it stands inside the award, on its
# own level, and does not end it (Air Service Agreement, Guinea/Guinea-Bissau).
_QUOTED = re.compile(r"(?i)\W*(?:\w+ )?(?:agreement|accord|compromis|exchanges? of (?:notes|letters)|échange de)\b")


def textless(d: Doc) -> list[int]:
    """pt.textless_pages, kept beside the text: it takes 14 s for a file of 460 pages."""
    kept = d.pdf.with_suffix(".bare")
    if not kept.is_file():
        _write(kept, " ".join(map(str, pt.textless_pages(d.pdf, d.text))).encode())
    return [int(x) for x in kept.read_text().split()]


def shared_pages(d: Doc) -> str:
    """The UN's file for one award has whole pages, and another award can
    begin or end on them (Roberts and Nason, p. 81)."""
    out = []
    for m in volume(d.node.vol):
        if m.pdf and m is not d.node and m.title != d.node.title and m.start is not None:
            if m.start == d.last:
                out.append(f"p. {d.last} also has the beginning of {m.title}")
            elif m.end == d.first and m.start < d.first:
                out.append(f"p. {d.first} also has the end of {m.title}")
    return f"SHARED PAGES: {'; '.join(out)}. Do not take that text for this award's." if out else ""


def section(d: Doc, p: int) -> tuple[int, int | None, Node | None]:
    """The text range of the row that begins on page p (an award, a dissent)
    inside the document, so that para. 5 is that row's para. 5."""
    rows = [n for n in volume(d.node.vol) if n.start == p and (n.end or p) <= (d.last or p)]
    if not rows:
        return 0, None, None
    # Rows with a PDF of their own are other files, unless it is this one. And
    # this file's own row is the whole file: the next award begins on its last
    # page (Roberts, p. 81), or its chapters are rows beside it (Rann of Kutch).
    rows = [n for n in rows if not n.pdf or n is d.node or n.title == d.node.title] or rows
    n = max(rows, key=lambda n: n.depth)
    if n.pdf:
        return 0, None, n
    # what follows on the same level inside the same file ends it (a dissent after the award)
    nodes = volume(n.vol)
    if _QUOTED.match(n.title):
        above = [m for m in nodes[:nodes.index(n)] if m.start is not None and m.start >= d.first and m.depth == n.depth and not m.pdf]
        while above and _QUOTED.match(above[-1].title):
            above.pop()
        n = above[-1] if above else n
    skipped = [m for m in nodes[nodes.index(n) + 1:] if m.start is not None and not m.pdf and m.depth <= n.depth and m.start > n.start]
    later = [m.start for m in skipped if not _QUOTED.match(m.title)]
    i, _ = d.index(n.start)
    j = d.index(later[0])[0] if later and later[0] <= (d.last or 0) else None
    if skipped and _QUOTED.match(skipped[0].title):  # the row's own last page is the page before the agreement
        n = copy.copy(n)
        n.end = later[0] - 1 if j else d.last
    return d.offset(i) if i else 0, d.offset(j) if j else None, n


def cmd_get(a: argparse.Namespace) -> None:
    d, p = open_award(a)
    print(f"PDF:  {d.pdf}\nText: {d.pdf.with_suffix('.txt')}  ({len(d.parts)} PDF pages; "
          + (f"PDF page 1 is the UN's cover, PDF page 2 is p. {d.first}" if d.has_cover else "no cover page") + ")")
    inside = [n for n in volume(d.node.vol) if n is not d.node and n.start is not None and d.first <= n.start <= (d.last or d.first)
              and d.node in n.path]
    if not inside:  # rows after the award on its own level, such as dissents
        inside = [n for n in volume(d.node.vol) if not n.pdf and n.start is not None and d.first <= n.start <= (d.last or d.first)]
    if inside:
        print("Parts:")
        for n in inside[:40]:
            print(show(n, "  ", 150))
    a0, b0, n = section(d, p)
    if last := pt.chapter_numbered(d.text):
        print(f"Paragraphs numbered by chapter, up to {last}: ask for them as `para {roman(d.node.vol)} {d.first} 4.12`, one at a time.")
        return
    print((f"From p. {p}: " if a0 or b0 else "") + pt.numbering(d.text, a0, b0))
    if pt.bare_numbers(d.text, a0, b0):
        print(BARE)


BARE = ("CHECK THE NUMBERS: they have no full stop here, so they may be footnotes instead of paragraphs. Look at the page before "
        "citing one.")


def cmd_page(a: argparse.Namespace) -> None:
    ranges = pt.ranges(a.page)
    a.page = str(ranges[0][0])
    d, _ = open_award(a, ranges[-1][1])
    for lo, hi in ranges:
        for p in range(lo, min(hi, lo + 19) + 1):
            if not d.first <= p <= (d.last or d.first):
                print(f"\np. {p} is outside this file (pp. {d.first}-{d.last}): run `page {roman(d.node.vol)} {p}`.")
                break
            i, sure = d.index(p)
            if i is None:
                print(f"\np. {p} was not found in the file.")
                continue
            how = "" if sure else "; worked out from the page range, no number could be read on the page: check it"
            print(f"\n[p. {p}, PDF page {i + 1}{how}]\n{d.parts[i].strip()}")
        if min(hi, d.last or hi) > lo + 19:
            print(f"\n[STOPPED at p. {lo + 19}, at most 20 at a time: go on with {lo + 20}-{min(hi, d.last or hi)}]")


def cmd_para(a: argparse.Namespace) -> None:
    dotted = re.fullmatch(r"\d+(\.\d+)+", a.paras.strip())
    ranges = [] if dotted else pt.ranges(a.paras)
    d, p = open_award(a)
    if dotted:
        print("\n" + pt.dotted_text(d.text, a.paras.strip()))
        return
    a0, b0, n = section(d, p)
    if n:
        if note := shared_pages(d):
            print(note)
        print(f"Paragraphs of: {n.title} ({n.pages()})")
    if pt.bare_numbers(d.text, a0, b0):
        print(BARE)
    for i, (lo, hi) in enumerate(ranges):
        print("\n" + pt.para_text(d.text, lo, hi, a0, b0, d.numbers, a.part, note=not i))


def cmd_grep(a: argparse.Namespace) -> None:
    d, p = open_award(a)
    phrase = " ".join(a.phrase)
    a0, b0, row = section(d, p)
    n, ex = pt.excerpts(d.text, phrase, a.limit, a0, b0, d.numbers, heads=d.node.vol > LAST_SCAN)
    print(f"\n{pt.times(n)} of {phrase!r} in " + (f"{row.title} ({row.pages()})" if row else "this award")
          + (f", {len(ex)} passages shown (one per paragraph or page; --limit N shows more):" if n > len(ex) else ":"))
    for x in ex:
        print(f"  - {x}")
    if not n:
        note("recognition errors hide words in the scanned volumes: try another word of the passage.")


def cmd_status(a: argparse.Namespace) -> None:
    docs = list((cache_dir() / "docs").glob("*.pdf"))
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; "
          f"pages are kept {PAGE_TTL // 3600} hours (--refresh fetches again)")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ignore the cache")
    common.add_argument("--bulk", action="store_true", help="go past the hourly download limit; ask the user first")
    award = argparse.ArgumentParser(add_help=False)
    award.add_argument("volume", help="II or 2")
    award.add_argument("page", help="the award's first page, or any page in it")
    award.add_argument("--pick", type=int, help="which one, when several files have the page")
    ap = argparse.ArgumentParser(prog="unriaa.py", description="UN Reports of International Arbitral Awards")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *parents):
        p = sub.add_parser(name, parents=[common, *parents], help=help_)
        p.set_defaults(fn=fn)
        return p

    p = add("find", cmd_find, "awards by words of the title")
    p.add_argument("words", nargs="+")
    p.add_argument("--volume")
    p.add_argument("--limit", type=int, default=25)
    p = add("party", cmd_party, "the site's list of awards for one State")
    p.add_argument("state", nargs="+")
    p.add_argument("--limit", type=int, default=60)
    p = add("volume", cmd_volume, "the contents of a volume")
    p.add_argument("volume")
    p.add_argument("--all", action="store_true", help="also the rows for parts of an award")
    p.add_argument("--limit", type=int, default=80)
    p = add("cite", cmd_cite, "what a citation refers to")
    p.add_argument("citation", nargs="+")
    add("get", cmd_get, "download an award and its text", award)
    add("page", cmd_page, "print printed pages, e.g. page II 838-839", award)
    p = add("para", cmd_para, "print numbered paragraphs", award)
    p.add_argument("paras", help="55, 55-58 or 55,60")
    p.add_argument("--part", type=int, default=0, help="another numbered part of the same text, as `get` lists them")
    p = add("grep", cmd_grep, "passages with a phrase in one award", award)
    p.add_argument("phrase", nargs="+")
    p.add_argument("--limit", type=int, default=10)
    add("status", cmd_status, "cache location and size")
    ap.commands = sub.choices
    return ap


def main(argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap, argv = build_parser(), sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ap.commands:  # options may stand anywhere, also between the case and the number
        a = ap.commands[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = ap.parse_args(argv)
    REFRESH = a.refresh
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
