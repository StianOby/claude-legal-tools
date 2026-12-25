#!/usr/bin/env python3
"""historisk.py — the Storting's historical archive (Stortingsforhandlinger
1814-2005, scanned) on stortinget.no: registers, cases, publications, page
images and PDFs of printed page ranges.

  historisk.py find     TEXT [--from Y] [--to Y] [--page N]
  historisk.py topic    TEXT
  historisk.py speaker  NAME [--from Y] [--to Y] [--page N]
  historisk.py case     URL
  historisk.py list     URL
  historisk.py pubs     --session S [--type T] [--grep REGEX]
  historisk.py pages    LINK (--printed A[-B] | --positions A[-B]) [--at N] [--shift K] [--out DIR]
  historisk.py image    LINK (--printed N | --position N) [--at N] [--out DIR] [--head]
  historisk.py zotero   LINK --cite C --title T --date D [--sponsor S] [--positions A-B | --no-pdf]

The archive has page images only (no text). A page's "side N" on the site is
its position in the publication's image list, not the printed page number;
`pages` and `image` map printed pages to positions and check the result
against the page header. Standard library, plus Pillow for crops (installed
from the lock in this folder when missing); tesseract, when present, reads
the page numbers.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

VERSION = "0.2.11"
UA = "stortinget-historisk-skill/0.2.11 (+https://github.com/StianOby/claude-legal-tools)"
WEB = "https://www.stortinget.no"
BASE = WEB + "/no/Saker-og-publikasjoner/Stortingsforhandlinger/"
SCRIPTS = Path(__file__).resolve().parent
CONSTRAINTS = SCRIPTS / "requirements.txt"
# The site's PDF export takes at most 250 images.
MAX_PDF = 250
# www.stortinget.no asks crawlers for 5 s; this is an interactive tool
# making a handful of requests, so it keeps a 1 s gap.
WEB_GAP = 1.0

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass


class NotFound(Exception):
    pass


_last = [0.0]


def fetch(url, binary=False, tries=3):
    wait = _last[0] + WEB_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(url)
            last = e
            if e.code == 429:
                time.sleep(20)
            elif e.code < 500:
                break
        except Exception as e:  # network hiccup
            last = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def absolute(href):
    return urllib.parse.urljoin(WEB, html.unescape(href))


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


# ---------------------------------------------------------------- page structure

class Outline(HTMLParser):
    """The result area of an archive page as a list of events:
    ("h2"/"h3"/"h4", text) for headings and ("item", text, [(label, url)])
    for list items and paragraphs, in page order."""

    HEAD = ("h1", "h2", "h3", "h4")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events = []
        self.head = None
        self.stack = []       # open li/p items: [text parts, links, position in events]
        self.link = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.HEAD:
            self.head = [tag, []]
        elif tag in ("li", "p"):
            # Reserve the item's place, so a list item comes before the
            # headings and items nested in it.
            self.events.append(None)
            self.stack.append([[], [], len(self.events) - 1])
        elif tag == "a" and self.stack:
            self.link = [a.get("href", ""), []]
        elif tag == "br" and self.stack:
            self.stack[-1][0].append(" ")

    def handle_endtag(self, tag):
        if tag in self.HEAD and self.head and self.head[0] == tag:
            t = clean("".join(self.head[1]))
            if t:
                self.events.append((tag, t))
            self.head = None
        elif tag == "a" and self.link is not None and self.stack:
            label = clean("".join(self.link[1]))
            if self.link[0]:
                self.stack[-1][1].append((label, absolute(self.link[0])))
            self.link = None
        elif tag in ("li", "p") and self.stack:
            parts, links, at = self.stack.pop()
            t = clean("".join(parts))
            if t or links:
                self.events[at] = ("item", t, links)

    def handle_data(self, data):
        if self.head is not None:
            self.head[1].append(data)
            return
        if self.stack:
            self.stack[-1][0].append(data)
            if self.link is not None:
                self.link[1].append(data)

    def close(self):
        super().close()
        self.events = [e for e in self.events if e is not None]


def content_html(page):
    """The page's own content, without the site menu."""
    i = page.find('class="page-wrapper-react"')
    i = i if i >= 0 else 0
    end = page.find("Postboks 1700", i)
    return page[i:end if end > 0 else len(page)]


def results_html(page):
    """The part of a search page after its result count (id="list")."""
    i = page.find('id="list"')
    if i < 0:
        return ""
    end = page.find("Postboks 1700", i)
    return page[i:end if end > 0 else len(page)]


def result_info(page):
    m = re.search(r'id="list"[^>]*>([^<]*)<', page)
    return clean(m[1]) if m else ""


def outline(fragment):
    o = Outline()
    o.feed(fragment)
    o.close()
    return o.events


def print_events(events, want=("Saksside", "Lesevisning", "Saksliste")):
    for ev in events:
        if ev[0] in Outline.HEAD:
            level = {"h1": "#", "h2": "##", "h3": "###", "h4": "####"}[ev[0]]
            print(f"\n{level} {ev[1]}")
            continue
        _, text, links = ev
        links = [(lab, u) for lab, u in links if any(w in u for w in want)]
        if not text and not links:
            continue
        if not links and re.fullmatch(r"\d{1,3}|Neste|Forrige|Første|Siste", text):
            continue  # the site's result-page links: use --page N
        if len(links) == 1 and links[0][0] == text:
            print(f"- {text}\n    {links[0][1]}")
            continue
        print(f"- {text}")
        for lab, u in links:
            print(f"    {lab or '→'}: {u}")


# ---------------------------------------------------------------- search

def years_wide(frm, to):
    """The years to ask for. The site leaves out a session that is only partly
    inside them, so 1905-1905 finds neither 1904-05 nor 1905-06: where sessions
    span two years, ask for one year more on each side."""
    def split(y):  # the session that ends in year y began the year before
        return y == 1899 or 1902 <= y <= 1907 or y == 1946 or 1960 <= y <= 2005
    frm, to = int(frm or 1814), int(to or 2005)
    return (frm - 1 if split(frm) else frm), (to + 1 if split(to + 1) else to)


def search_url(tab, text, frm=None, to=None, page=1, extra=None):
    q = {"tab": tab, "s": text}
    if frm or to:
        y, yw = years_wide(frm, to)
        q.update(y=str(y), yw=str(yw))
    if page and page > 1:
        q["page"] = str(page)
    q.update(extra or {})
    return BASE + "?" + urllib.parse.urlencode(q)


def say_years(a):
    if (a.frm or a.to) and years_wide(a.frm, a.to) != (int(a.frm or 1814), int(a.to or 2005)):
        print("NOTE: sessions spanned two years then, so every session that touches the years asked for is searched: see each hit's session.")


def cmd_find(a):
    url = search_url("Index", a.text, a.frm, a.to, a.page)
    page = fetch(url)
    print(f"search: {url}")
    say_years(a)
    print(f"result: {result_info(page) or 'none'}  (20 per page; --page N for more)")
    print_events(outline(results_html(page)), want=("Saksside",))
    return 0


def cmd_speaker(a):
    url = search_url("Speaker", a.name, a.frm, a.to, a.page)
    page = fetch(url)
    print(f"search: {url}")
    say_years(a)
    print(f"result: {result_info(page) or 'none'}  (20 per page; --page N for more)")
    print("Each link is a printed page (the number) of the publication named above it.")
    print_events(outline(results_html(page)), want=("Lesevisning",))
    return 0


def cmd_topic(a):
    if len(a.text) < 3:
        raise SystemExit("topic search needs at least 3 characters")
    url = WEB + "/DigiStartside/LiveSearch?" + urllib.parse.urlencode({"s": a.text, "pid": "", "m": ""})
    d = json.loads(fetch(url))
    print(f"search: {url}")
    print(f"hits: {d.get('totalNumberOfHits')}")
    for grp in d.get("resultList") or []:
        for key, lst in grp.items():
            if not isinstance(lst, list):
                continue
            for t in lst:
                title = t.get("TopicTitle") or t.get("KeywordTitle") or t.get("Title") or ""
                print(f"\n## {title}  ({key.replace('ResultList', '')})")
                for ln in t.get("LinkList") or []:
                    print(f"- {ln.get('Text')}: {absolute(ln.get('Href', ''))}")
    print("\nA link is the topic's list of cases in one register period: run `list URL`.")
    return 0


def cmd_list(a):
    """A list page (a topic's cases in a period: Saksliste)."""
    page = fetch(a.url)
    print(f"url: {a.url}")
    i = page.find('"digiProceedingListPageProccedings":')  # sic: the site's spelling
    if i < 0:
        print_events(outline(content_html(page)), want=("Saksside",))
        return 0
    data, _ = json.JSONDecoder().raw_decode(page[i + len('"digiProceedingListPageProccedings":'):])
    if not any(g.get("items") for g in data.get("resultGroups") or []):
        print("No cases at this link: it may be wrong or out of date. Get a new one from `find` or `topic`.")
    for g in data.get("resultGroups") or []:
        print(f"\n## {clean(g.get('groupHeaderText'))}")
        for it in g.get("items") or []:
            print(f"- {clean(it.get('text'))}\n    {absolute(it.get('href', ''))}")
    return 0


# ---------------------------------------------------------------- case page

def _case_from_props(page):
    """A cross-reference entry ("Ang. regjeringsskiftet i 1905"): the page
    draws no documents, and its title, topic and register page are only in
    its data. Prints them; False when there are none."""
    i = page.find('"digiProceedingItem":')
    if i < 0:
        return False
    try:
        o, _ = json.JSONDecoder().raw_decode(page[i + len('"digiProceedingItem":'):])
    except ValueError:
        return False
    if not o.get("proceedingTitleText"):
        return False
    print(f"\n# {clean(o['proceedingTitleText'])}")
    if o.get("proceedingTopicAndPeriodInfo"):
        print(clean(o["proceedingTopicAndPeriodInfo"]))
    link = (o.get("proceedingIndexPageLink") or {}).get("href")
    if link:
        print(f"register page (scan): {absolute(link)}")
    print("\nThe site links no documents to this entry; it is often a cross-reference to another "
          "entry. Read the register page for what it refers to, or run `find` with other words "
          "from the title.")
    return True


def cmd_case(a):
    page = fetch(a.url)
    print(f"url: {a.url}")
    events = [e for e in outline(content_html(page))
              if not (e[0] == "item" and "gammel nettleser" in e[1])]
    if not any("Lesevisning" in u for e in events if e[0] == "item" for _, u in e[2]) \
            and _case_from_props(page):
        return 0
    out, register = [], False
    for ev in events:
        if ev[0] in Outline.HEAD:
            register = "hovedregister" in ev[1].lower()
        elif register:
            # The register entry repeats the document links above: text only.
            ev = ("item", ev[1], [])
        out.append(ev)
    print_events(out, want=("Lesevisning", "Saksliste"))
    print("\nA document link opens the publication at that printed page: its label is the "
          "printed reference (S.tid. 425, innst. S. nr. 73). Pass the link to `pages` with "
          "--at <that page number> to anchor printed pages. A bare number (759 786) belongs "
          "to the document named before it in the register entry above. A label without a "
          "page number (innst. S. nr. 73) opens the document's first page: read its number "
          "with `image LINK --here --head` first, then anchor with --at.")
    return 0


# ---------------------------------------------------------------- publications

def _dropdown(page, label):
    i = page.find('"labelText":"%s"' % label)
    if i < 0:
        return []
    j = page.find('"items":', i)
    items, _ = json.JSONDecoder().raw_decode(page[j + 8:])
    return items


def _periods():
    page = fetch(search_url("Publication", ""))
    return [it["value"] for it in _dropdown(page, "Fra hovedregisterperiode") if it.get("value")]


def _span(pid):
    a, b = pid.split("-")
    a = int(a)
    b = int(b) if len(b) == 4 else int(str(a)[:2] + b)
    return a, b


def session_param(session):
    """'1989-90', '1989-1990', '1911' -> (register period, the site's session value)."""
    m = re.match(r"\s*(\d{4})\s*(?:[-–—/]\s*(\d{2,4}))?\s*$", session)
    if not m:
        raise SystemExit(f"session {session!r}: write 1911, 1989-90 or 1989-1990")
    y = int(m[1])
    want = {y} if not m[2] else {y, y + 1 if int(m[2][-2:]) == (y + 1) % 100 else -1}
    found = []  # every session that has the year y: [(period, value, its years)]
    for pid in _periods():
        lo, hi = _span(pid)
        if not lo <= y <= hi + 1:
            continue
        page = fetch(search_url("Publication", "", extra={"pid": pid}))
        for it in _dropdown(page, "Velg sesjon"):
            v = it.get("value") or ""
            s = re.match(r"(\d{4})(?:-(\d{2,4}))?", v)
            years = {int(s[1])} | ({int(s[1]) + 1} if s[2] else set()) if s else set()
            if y in years and v not in [f[1] for f in found]:
                found.append((pid, v, years))
    # 1898, 1945 and 1959 each start two sessions ("1945" and "1945-46"), so
    # two years given must both match; one year takes the session of that
    # year alone, else the one that starts in it, and names the others.
    hit = [f for f in found if f[2] == want]
    if not hit and not m[2]:
        hit = [f for f in found if min(f[2]) == y] or found
    if not hit:
        near = ", ".join(f[1] for f in found)
        raise SystemExit(f"no session {session!r} in the historical archive (1814-2005)"
                         + (f"; it has {near}" if near else ""))
    others = [f[1] for f in found if f is not hit[0]]
    if not m[2] and others:
        print(f"NOTE: {y} is also in the session {' and '.join(others)}; this is {hit[0][1]}. "
              "For a date in the other one, run again with that --session.")
    return hit[0][:2]


# The archive's titles often drop the dots and use a long dash: "St prp nr 40
# (1998—99)", where a user types "St.prp. nr. 40 (1998-99)" (regjeringen
# Cowork test, 2026-12-01). The fold reads a dot as a space and every dash
# as "-", in the title and in the pattern alike.
_DASHES = {ord(c): "-" for c in "‐‑‒–—"}


def _fold_title(s):
    return re.sub(r"\s+", " ", s.translate(_DASHES).replace(".", " "))


def _fold_pattern(p):
    # an escaped dot, or a bare dot that is not part of ".*", ".+", ".?", ".{n}"
    p = re.sub(r"\\\.|(?<!\\)\.(?![*+?{])", " ", p.translate(_DASHES))
    return re.sub(r" {2,}", " ", p)


def title_matches(pattern, title):
    """--grep: the regex as given, else on the folded title. An invalid
    regex stops with a message."""
    try:
        if re.search(pattern, title, re.I):
            return True
    except re.error as e:
        raise SystemExit(f"--grep {pattern!r} is not a valid regular expression: {e}")
    try:
        return bool(re.search(_fold_pattern(pattern), _fold_title(title), re.I))
    except re.error:
        return False


def cmd_pubs(a):
    pid, sess = session_param(a.session)
    first = fetch(search_url("Publication", "", extra={"pid": pid, "p": sess, "ptid": "-1"}))
    types = [(it["value"], it["text"]) for it in _dropdown(first, "Velg publikasjonstype")]
    chosen = [("-1", "")]
    if a.type:
        hit = [(v, t) for v, t in types if v != "-1" and re.search(a.type, t, re.I)]
        if not hit:
            raise SystemExit(f"no publication type matching {a.type!r}; types: "
                             + "; ".join(f"{t}" for v, t in types))
        chosen = hit
    print(f"session: {sess} (register period {pid})")
    print("types: " + "; ".join(t for v, t in types if v != "-1"))
    shown, heads = 0, []
    for ptid, name in chosen:
        if len(chosen) > 1:
            print(f"\n## {name}")
        shown += _list_pubs(a, pid, sess, ptid, first, heads)
    if shown == 0:
        print("(nothing matched)" + (
            " This does not mean that the archive lacks it: the site files some volumes under no "
            "type or another one. Try again without --type." if a.type else ""))
    if heads:
        save_heads(heads, default_out(a.out))
    return 0


def _list_pubs(a, pid, sess, ptid, first, heads):
    """Print one publication type's list; -> the number shown."""
    n, shown = 1, 0
    while True:
        url = search_url("Publication", "", page=n, extra={"pid": pid, "p": sess, "ptid": ptid})
        page = first if (n == 1 and ptid == "-1") else fetch(url)
        info = result_info(page)
        items = [ev for ev in outline(results_html(page)) if ev[0] == "item" and ev[2]]
        if n == 1:
            print(f"result: {info}")
        for _, text, links in items:
            lab, u = links[0]
            if "Lesevisning" not in u:
                continue  # the site's own result-page links
            if a.grep and not title_matches(a.grep, lab or text):
                continue
            print(f"- {lab or text}\n    {u}")
            shown += 1
            if a.heads:
                heads.append(u)
        m = re.search(r"\(\d+\s*-\s*(\d+)\s*av\s*(\d+)\)", info)
        limit = a.max_pages or (100 if a.grep else 10)
        if not m or int(m[1]) >= int(m[2]):
            break
        if n >= limit:
            print(f"(read {m[1]} of {m[2]}: stopped at {limit} result pages; "
                  f"--max-pages {-(-int(m[2]) // 20)} reads all)")
            break
        n += 1
    return shown


def save_heads(links, out):
    """The top of an early page of each publication, for Claude to read: in
    1814-1842 the volumes share one title, and the running head names the
    month ("Storthinget 2den Marts")."""
    if not _ensure_pil():
        raise SystemExit("--heads needs Pillow")
    import io
    from PIL import Image
    out.mkdir(parents=True, exist_ok=True)
    print("\nheads (look at each to see what the publication holds, e.g. the month):")
    for u in links[:20]:
        q, ids, _, vol = reading_view(u)
        pos = min(5, len(ids))
        im = Image.open(io.BytesIO(fetch(image_url(q, ids[pos - 1]), binary=True))).convert("L")
        im = im.crop((0, 0, im.size[0], int(im.size[1] * 0.12)))
        im.thumbnail((1600, 400))
        f = out / f"head-{q['p']}-{q['paid']}-{q['psid']}.png"
        im.save(f)
        print(f"- {f}  ({len(ids)} pages; position {pos})\n    {u}")
    if len(links) > 20:
        print(f"(heads of the first 20 of {len(links)} publications; narrow with --type or --grep)")


# ---------------------------------------------------------------- reading view

def reading_view(link):
    """A publication's reading view: its query, image list and title."""
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(html.unescape(link)).query))
    if "psid" not in q:
        raise SystemExit("the link has no publication (psid=…): use a document link from `case`, "
                         "`speaker` or `pubs`")
    page = fetch(link)
    dec = json.JSONDecoder()
    i = page.find('"pageListIds":')
    if i < 0:
        raise SystemExit(f"no page list at {link}")
    ids, _ = dec.raw_decode(page[i + len('"pageListIds":'):])
    title = ""
    m = re.search(r'"publicationTitleLink":\{"href":"[^"]*","text":("(?:[^"\\]|\\.)*")', page)
    if m:
        title = json.loads(m[1])
    vol = re.search(r'"volumeId":"([^"]*)"', page)
    return q, ids, clean(title), (vol[1] if vol else q.get("wid", ""))


def image_url(q, pgid):
    return WEB + "/DigiLesevisningImage/Get?" + urllib.parse.urlencode(
        {"pageId": pgid, "indexPeriodId": "", "periodId": q["p"], "partId": q["paid"]})


def pdf_url(q, vol, first, last, name):
    return WEB + "/api/DigiLesevisningApi/GetPdf?" + urllib.parse.urlencode(
        {"fromPage": first, "toPage": last, "indexPeriodId": "", "periodId": q["p"],
         "partId": q["paid"], "volumeId": vol, "divId": q["psid"], "fileName": name})


def page_range(spec):
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*", str(spec))
    if not m:
        raise SystemExit(f"bad page spec: {spec!r} (use 4 or 4-6)")
    return int(m[1]), int(m[2] or m[1])


def offset_of(q, ids, at, shift):
    """position = printed + offset. --at N says the link's own page (pgid)
    is printed page N, which anchors the offset; otherwise position and
    printed page are assumed equal, then checked."""
    off = 0
    anchored = False
    if at is not None and q.get("pgid") not in ids:
        raise SystemExit("--at needs a link that opens a page (with pgid=…, from `case` or `speaker`): "
                         "this one opens the publication only. Leave --at out; the position is then "
                         "checked against the page header.")
    if at is not None:
        off = ids.index(q["pgid"]) + 1 - at
        anchored = True
    return off + (shift or 0), anchored


# ---------------------------------------------------------------- page-number check

def _ensure_pil():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        pass
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--user"]
    rc = subprocess.call(base + ["-c", str(CONSTRAINTS), "pillow"]) if CONSTRAINTS.exists() else 1
    if rc != 0:
        print(f"[pip] WARNING: the pinned Pillow in {CONSTRAINTS.name} could not be installed on "
              "this Python; installing the newest instead.", file=sys.stderr)
        rc = subprocess.call(base + ["pillow"])
    if rc != 0:
        return False
    import site
    import importlib
    sys.path.append(site.getusersitepackages())
    importlib.invalidate_caches()
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def strips(jpeg):
    """The header and footer strips of a page image (PIL images)."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg)).convert("L")
    w, h = im.size
    return im.crop((0, 0, w, int(h * 0.12))), im.crop((0, int(h * 0.90), w, h))


def ocr_text(img):
    """What tesseract reads in a strip (upscaled: small bold page numbers are
    misread at scan size); None without tesseract."""
    exe = shutil.which("tesseract")
    if not exe:
        return None
    from PIL import Image
    w, h = img.size
    if w < 4000:
        img = img.resize((w * 2, h * 2), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "strip.png"
        img.save(f)
        try:
            return subprocess.run([exe, str(f), "stdout", "--psm", "6"], capture_output=True,
                                  text=True, timeout=60).stdout
        except (subprocess.SubprocessError, OSError):
            return None


_NUM = re.compile(r"^[\W_]*?(\d{1,4})[\W_]*?$")


def _words(line):
    """A line's words without the OCR noise at its edges: a column rule or a
    speck read as "|", ":" or "~" must not hide the page number."""
    words = line.split()
    while words and not re.search(r"\w", words[0]):
        words.pop(0)
    while words and not re.search(r"\w", words[-1]):
        words.pop()
    return words


def header_numbers(text):
    """Page-number candidates in a header: a number that is the first or last
    word of the running head, i.e. the strip's first two lines ("3710 1990.
    30. mai — Spørretime", "… (nr. 54). 425"). Words such as "1911." or
    "54)." do not count, nor do body lines below the head."""
    out = []
    lines = [ln for ln in (text or "").splitlines() if _words(ln)][:2]
    for line in lines:
        words = _words(line)
        for w in dict.fromkeys(words[:1] + words[-1:]):
            if re.fullmatch(r"\d{1,4}", w):
                out.append(int(w))
    return out


def footer_numbers(text):
    """Page-number candidates in a footer: one of the strip's last two lines
    that is only a number ("12", "— 12 —"). Body text does not count."""
    out = []
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()][-2:]
    for line in lines:
        m = _NUM.match(line)
        if m:
            out.append(int(m[1]))
    return out


def page_numbers(q, ids, pos):
    """(numbers read at a position, crops) — numbers None without tesseract."""
    data = fetch(image_url(q, ids[pos - 1]), binary=True)
    head, foot = strips(data)
    th, tf = ocr_text(head), ocr_text(foot)
    nums = None if th is None else sorted(set(header_numbers(th) + footer_numbers(tf or "")))
    return nums, (head, foot)


def judge(want, here, nxt):
    """Compare readings with the printed page wanted. A reading counts only
    when the next page shows the next number, so one misread digit (425 read
    as 426) cannot move a range. Returns ("ok"|"single"|"off"|"look", n)."""
    if here is None:
        return "look", None
    if not here:
        return "none", None
    nxt = nxt or []
    if want in here and want + 1 in nxt:
        return "ok", want
    pairs = [n for n in here if n + 1 in nxt and n != want]
    if len(pairs) == 1 and abs(pairs[0] - want) <= 400:
        return "off", pairs[0]
    if want in here and not pairs:
        return "single", want
    return "look", None


def save_crops(crops, out_dir, tag):
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, img in zip(("head", "foot"), crops):
        p = out_dir / f"check-{tag}-{name}.png"
        img = img.copy()
        img.thumbnail((1600, 400))
        img.save(p)
        paths.append(p)
    return paths


def check_position(q, ids, pos, want, out_dir, tag):
    """Read the printed number at a position (and the next one).
    Returns (status, found, crop paths); status ok | single | off | look |
    outside | nopil."""
    if not 1 <= pos <= len(ids):
        return "outside", None, []
    if not _ensure_pil():
        return "nopil", None, []
    here, crops = page_numbers(q, ids, pos)
    nxt = page_numbers(q, ids, pos + 1)[0] if here is not None and pos < len(ids) else []
    status, found = judge(want, here, nxt)
    paths = save_crops(crops, out_dir, tag) if status in ("look", "off", "none") else []
    return status, found, paths


LOOK = ("CHECK: the page number could not be confirmed automatically. Look at {crops}: the "
        "page number printed there should be {want}. If it shows another number M, rerun "
        "with --shift D where D = {want} - M (current shift {shift}: add D to it). Example: "
        "asked for 3687, the crop shows 3710 → --shift -23.")


NEAR = 20  # pages from an anchor within which its offset holds; in 1993-94 it moves by 3 over 700 pages


def resolve_positions(q, ids, first, last, at, shift, out_dir, check=True):
    """Printed range -> positions. Checks the first and the last page; corrects
    an unanchored guess once, and only when the corrected page then reads
    right. An --at anchor is never moved: a disagreement prints CHECK."""
    off, anchored = offset_of(q, ids, at, shift)
    note = [f"anchored by --at {at} on {q.get('pgid')}"] if anchored else []
    if not check:
        return first + off, last + off, note + ["not checked (--no-check)"]
    st, found, crops = check_position(q, ids, first + off, first, out_dir, f"p{first}")
    nonum = st == "none"
    if nonum:
        st = "look"
    if st == "outside":
        raise SystemExit(f"printed page {first} would be at position {first + off}, outside "
                         f"this publication (1-{len(ids)}). Check the publication and --at.")
    if st == "nopil":
        return first + off, last + off, note + ["unchecked: Pillow is not available"]
    if st == "off" and not anchored:
        st2, _, crops2 = check_position(q, ids, first + off + first - found, first, out_dir,
                                        f"p{first}-corrected")
        if st2 in ("ok", "single"):
            note.append(f"the page at the first guess (position {first + off}) was printed page "
                        f"{found}; corrected by {first - found:+d}")
            off += first - found
            st = st2
        else:
            st, crops = "look", crops + crops2
    if st == "off":  # anchored: keep the anchor, ask for a look
        note.append(f"the header seems to read {found}, not {first}, although --at anchors it: "
                    "the position was NOT changed.")
        st = "look"
    elif st == "look" and anchored:
        note.append("the page number was not confirmed from the header; the position rests on "
                    "the --at anchor" + (f" (crops: {' and '.join(str(p) for p in crops)})"
                                         if crops else ""))
        if abs(first - at) > NEAR:
            note.append(f"CHECK: page {first} is {abs(first - at)} pages from the anchor, and the numbering can shift inside a "
                        "publication: look at the page's number before you cite it, or anchor nearer.")
        st = "anchored"
    if st == "ok":
        note.append(f"checked: the image at position {first + off} shows printed page {first}, "
                    f"and the next one {first + 1}")
    elif st == "single":
        note.append(f"checked (this page only): the image at position {first + off} shows "
                    f"printed page {first}; the next page's number was not read")
    elif st == "look":
        note.append(LOOK.format(crops=" and ".join(str(p) for p in crops), want=first,
                                shift=shift or 0)
                    + (" No page number could be read on this page: a title page has "
                       "none, or the reading missed it: look at it rather than shifting." if nonum else ""))
    if last != first and st == "look":
        # I-3: the last page is evidence too, though it never confirms the first.
        st3, found3, crops3 = check_position(q, ids, last + off, last, out_dir, f"p{last}")
        if st3 in ("ok", "single"):
            note.append(f"the last page, position {last + off}, reads printed page {last} (the "
                        "first page still needs the look above)")
        elif st3 == "outside":
            raise SystemExit(f"printed page {last} would be at position {last + off}, outside "
                             f"this publication (1-{len(ids)}): the range runs past its end")
        else:
            note.append(f"the last page, position {last + off}, was not confirmed as printed page "
                        f"{last} either: look at " + " and ".join(str(p) for p in crops3))
    if last != first and st in ("ok", "single", "anchored"):
        st3, found3, crops3 = check_position(q, ids, last + off, last, out_dir, f"p{last}")
        st3 = "look" if st3 == "none" else st3
        if st3 in ("ok", "single"):
            note.append(f"checked: the last page, position {last + off}, shows printed page {last}")
        elif st3 == "outside":
            raise SystemExit(f"printed page {last} would be at position {last + off}, outside "
                             f"this publication (1-{len(ids)}): the range runs past its end")
        elif st == "anchored" and st3 == "look":
            note.append(f"the last page (position {last + off}) was not confirmed from the header "
                        "either; the range rests on the anchor")
        else:
            got = f" (it seems to read {found3})" if found3 else ""
            note.append(f"CHECK: the first page is right, but the last page (position "
                        f"{last + off}) was not confirmed as printed page {last}{got}: the "
                        "numbering may jump (a plate, a new volume). Look at "
                        + " and ".join(str(p) for p in crops3) + " and shorten or split the range.")
    return first + off, last + off, note


# ---------------------------------------------------------------- pages and images

def default_out(out):
    d = Path("/mnt/user-data/outputs")
    return Path(out) if out else (d if d.is_dir() else Path.cwd())


def cmd_pages(a):
    q, ids, title, vol = reading_view(a.link)
    out = default_out(a.out)
    if a.positions:
        p1, p2 = page_range(a.positions)
        notes = ["positions given directly: not mapped to printed pages"]
    else:
        if not a.printed:
            raise SystemExit("give --printed A-B (printed pages) or --positions A-B")
        f, l = page_range(a.printed)
        p1, p2, notes = resolve_positions(q, ids, f, l, a.at, a.shift, out, not a.no_check)
    if p2 < p1:
        raise SystemExit("the range ends before it starts")
    if not (1 <= p1 and p2 <= len(ids)):
        raise SystemExit(f"positions {p1}-{p2} are outside this publication (1-{len(ids)})")
    if p2 - p1 + 1 > MAX_PDF:
        raise SystemExit(f"{p2 - p1 + 1} pages: the site's PDF export takes at most {MAX_PDF}; "
                         "split the range")
    label = (f"s{a.printed}" if a.printed and not a.positions else f"pos{p1}-{p2}").replace("–", "-")
    name = re.sub(r"[^\w.-]+", "-", f"stortingsforhandlinger-{q['p']}-{q['paid']}-{q['psid']}-{label}")
    data = fetch(pdf_url(q, vol, p1, p2, name), binary=True)
    if not data.startswith(b"%PDF"):
        raise SystemExit("the site did not return a PDF")
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"{name}.pdf"
    f.write_bytes(data)
    print(f"# {title}")
    print(f"session: {q['p']}  part: {q['paid']}  volume: {vol}  publication: {q['psid']}")
    if a.printed and not a.positions:
        print(f"printed pages: {a.printed}")
    print(f"positions: {p1}-{p2} of {len(ids)}")
    for n in notes:
        print(n)
    print(f"pdf: {f}  ({len(data) // 1024} KB, {p2 - p1 + 1} page images, no text layer)")
    print(f"page view: {page_view(q, vol, ids[p1 - 1])}")
    return 0


def page_view(q, vol, pgid):
    """The reading-view link to one page: the link to give the user."""
    return f"{BASE}Lesevisning/?" + urllib.parse.urlencode(
        {"p": q["p"], "paid": q["paid"], "wid": q.get("wid", vol), "psid": q["psid"], "pgid": pgid})


def cmd_image(a):
    q, ids, title, vol = reading_view(a.link)
    out = default_out(a.out)
    if a.here:
        if q.get("pgid") in ids:
            pos, notes = ids.index(q["pgid"]) + 1, ["the link's own page"]
        else:
            pos, notes = 1, ["the link names no page: the publication's first page (position 1)"]
    elif a.position:
        pos, notes = a.position, ["position given directly"]
    else:
        if a.printed is None:
            raise SystemExit("give --printed N or --position N")
        pos, _, notes = resolve_positions(q, ids, a.printed, a.printed, a.at, a.shift, out,
                                          not a.no_check)
    if not 1 <= pos <= len(ids):
        raise SystemExit(f"position {pos} is outside this publication (1-{len(ids)})")
    data = fetch(image_url(q, ids[pos - 1]), binary=True)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"stortingsforhandlinger-{q['p']}-{q['paid']}-{ids[pos - 1]}.jpg"
    if _ensure_pil():
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        if a.head:
            im = im.crop((0, 0, im.size[0], int(im.size[1] * 0.12)))
        im.thumbnail((1800, 2600))
        im.convert("L").save(f, quality=85)
    else:
        f.write_bytes(data)
    print(f"# {title}")
    print(f"position: {pos} of {len(ids)}  image: {ids[pos - 1]}")
    for n in notes:
        print(n)
    print(f"image: {f}")
    print(f"page view: {page_view(q, vol, ids[pos - 1])}")
    print("Read the page by looking at the image (it has no text layer).")
    return 0


# ---------------------------------------------------------------- Zotero

def cmd_zotero(a):
    """A Zotero `bill` item for a scanned document, entered as in the group
    library (docs/zotero-ready.md). Thin on purpose (maintainer, 2026-12-02):
    the scans have no text, so Claude reads the title, date and sponsor off
    the pages and passes them; the script takes the series fields from
    --cite, the URL from the link, and the PDF from the site's own export."""
    import norwegian_bill as nb
    import zotero_rdf
    fields = nb.bill_fields(a.cite)
    if not fields:
        raise SystemExit(f"--cite {a.cite!r}: not a series the Zotero item knows (Prop., Ot.prp., "
                         "St.prp., St.meld., Ot.meld., NOU, Innst., Innst. O./S. nr., "
                         "Budsjett-innst. S., Dokument 8/12)")
    if "legislativeBody" in fields and "session" not in fields:
        raise SystemExit(f"--cite {a.cite!r} has no session: write it as printed, "
                         "e.g. 'Ot.prp. nr. 23 (1961–62)'")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        raise SystemExit("--date must be YYYY-MM-DD (the date the document carries)")
    q, ids, pub_title, vol = reading_view(a.link)
    p1, p2 = page_range(a.positions) if a.positions else (1, len(ids))
    if not (1 <= p1 <= p2 <= len(ids)):
        raise SystemExit(f"positions {p1}-{p2} are outside this publication (1-{len(ids)})")
    if p2 - p1 + 1 > MAX_PDF:
        raise SystemExit(f"{p2 - p1 + 1} pages: the site's PDF export takes at most {MAX_PDF}; "
                         "pass --positions for this document's pages")
    link = f"{BASE}Lesevisning/?" + urllib.parse.urlencode(
        {"p": q["p"], "paid": q["paid"], "wid": q.get("wid", vol), "psid": q["psid"]})
    item = nb.bill_item(a.cite, a.title, a.date, url=link, sponsor=a.sponsor)
    out = default_out(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = nb.file_base(a.cite)
    src = None if a.no_pdf else pdf_url(q, vol, p1, p2, base)
    data = fetch(src, binary=True) if src else b""
    pdf_name = None
    missing = ("--no-pdf: the document's pages in the bound volume were not picked" if a.no_pdf
               else "the site did not return a PDF")
    if data.startswith(b"%PDF"):
        pdf_name = base + ".pdf"
        (out / pdf_name).write_bytes(data)
        print(f"[pdf] {out / pdf_name}  ({len(data) // 1024} KB, positions {p1}-{p2} of {len(ids)}, "
              "page images, no text layer)")
    print(f"publication: {pub_title}  ({len(ids)} pages)")
    if not a.positions and not a.no_pdf and len(ids) > 1:
        print("CHECK: the whole publication is attached. If it holds more than this document "
              "(a bound volume: Dokument nr. 8, several innstillinger), rerun with --positions A-B.")
    print(f"# {nb.citation(fields) if fields['code'] != 'NOU' else a.cite} – {item['title']}")
    for k in ("code", "billNumber", "legislativeBody", "session", "date", "url"):
        if item.get(k):
            print(f"{k}: {item[k]}")
    print(f"sponsor: {a.sponsor}" if a.sponsor else "sponsor: (none)")
    zotero_rdf.write_zotero_files(item, out, base, pdf_filename=pdf_name, missing_reason=missing,
                                  item_id=base.lower(), pdf_url=src)
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("find", "speaker"):
        sp = sub.add_parser(name)
        sp.add_argument("text" if name == "find" else "name")
        sp.add_argument("--from", dest="frm", type=int)
        sp.add_argument("--to", type=int)
        sp.add_argument("--page", type=int, default=1)
    sp = sub.add_parser("topic")
    sp.add_argument("text")
    for name in ("case", "list"):
        sp = sub.add_parser(name)
        sp.add_argument("url")
    sp = sub.add_parser("pubs")
    sp.add_argument("--session", required=True, help="1911, 1868-69, 1989-90 …")
    sp.add_argument("--type", help="regex on the publication type (Stortingstidende, Indstillinger …)")
    sp.add_argument("--grep", help="regex on the publication title")
    sp.add_argument("--max-pages", type=int,
                    help="result pages to read, 20 each (default 10; all with --grep)")
    sp.add_argument("--heads", action="store_true",
                    help="save the top of an early page of each listed publication (1814-1842: the month)")
    sp.add_argument("--out", help="folder for --heads (default /mnt/user-data/outputs, else cwd)")
    for name in ("pages", "image"):
        sp = sub.add_parser(name)
        sp.add_argument("link", help="a Lesevisning link (from case, speaker or pubs)")
        if name == "pages":
            sp.add_argument("--printed", help="printed pages: 425 or 425-429")
            sp.add_argument("--positions", help="positions in the image list instead")
        else:
            sp.add_argument("--printed", type=int)
            # --positions too: pages takes --positions A-B, and an agent
            # carried it over to image (regjeringen Cowork test, 2026-12-01).
            sp.add_argument("--position", "--positions", dest="position", type=int,
                            help="one position in the image list instead of a printed page")
            sp.add_argument("--head", action="store_true", help="only the top of the page")
            sp.add_argument("--here", action="store_true", help="the page the link itself opens")
        sp.add_argument("--at", type=int, help="the link's own page is this printed page")
        sp.add_argument("--shift", type=int, default=0, help="add to the position")
        sp.add_argument("--no-check", action="store_true")
        sp.add_argument("--out", help="folder (default /mnt/user-data/outputs, else cwd)")
    sp = sub.add_parser("zotero", help="a Zotero item (.rdf, .zotero.json) and the PDF")
    sp.add_argument("link", help="the document's Lesevisning link (from case or pubs)")
    sp.add_argument("--cite", required=True, help="as printed: 'Ot.prp. nr. 23 (1961–62)'")
    sp.add_argument("--title", required=True, help="the title, as printed on the first page")
    sp.add_argument("--date", required=True, help="YYYY-MM-DD, the date the document carries")
    sp.add_argument("--sponsor", help="the ministry (propositions) or committee (innstillinger)")
    sp.add_argument("--positions", help="this document's pages, when the publication holds more")
    sp.add_argument("--no-pdf", action="store_true",
                    help="no PDF (a bound volume whose pages for this document were not picked)")
    sp.add_argument("--out", help="folder (default /mnt/user-data/outputs, else cwd)")
    a = p.parse_args(argv)
    return {"find": cmd_find, "speaker": cmd_speaker, "topic": cmd_topic, "case": cmd_case,
            "list": cmd_list, "pubs": cmd_pubs, "pages": cmd_pages, "image": cmd_image,
            "zotero": cmd_zotero}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
