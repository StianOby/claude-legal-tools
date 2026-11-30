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

VERSION = "0.1.0"
UA = "stortinget-historisk-skill/0.1.0 (+https://github.com/StianOby/claude-legal-tools)"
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
        if len(links) == 1 and links[0][0] == text:
            print(f"- {text}\n    {links[0][1]}")
            continue
        print(f"- {text}")
        for lab, u in links:
            print(f"    {lab or '→'}: {u}")


# ---------------------------------------------------------------- search

def search_url(tab, text, frm=None, to=None, page=1, extra=None):
    q = {"tab": tab, "s": text}
    if frm or to:
        q.update(y=str(frm or 1814), yw=str(to or 2005))
    if page and page > 1:
        q["page"] = str(page)
    q.update(extra or {})
    return BASE + "?" + urllib.parse.urlencode(q)


def cmd_find(a):
    url = search_url("Index", a.text, a.frm, a.to, a.page)
    page = fetch(url)
    print(f"search: {url}")
    print(f"result: {result_info(page) or 'none'}  (20 per page; --page N for more)")
    print_events(outline(results_html(page)), want=("Saksside",))
    return 0


def cmd_speaker(a):
    url = search_url("Speaker", a.name, a.frm, a.to, a.page)
    page = fetch(url)
    print(f"search: {url}")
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
    for g in data.get("resultGroups") or []:
        print(f"\n## {clean(g.get('groupHeaderText'))}")
        for it in g.get("items") or []:
            print(f"- {clean(it.get('text'))}\n    {absolute(it.get('href', ''))}")
    return 0


# ---------------------------------------------------------------- case page

def cmd_case(a):
    page = fetch(a.url)
    print(f"url: {a.url}")
    events = outline(content_html(page))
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
          "--at <that page number> to anchor printed pages.")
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
    y = int(re.match(r"\s*(\d{4})", session)[1])
    for pid in _periods():
        lo, hi = _span(pid)
        if not lo <= y <= hi:
            continue
        page = fetch(search_url("Publication", "", extra={"pid": pid}))
        for it in _dropdown(page, "Velg sesjon"):
            v = it.get("value") or ""
            if v.startswith(str(y)):
                return pid, v
    raise SystemExit(f"no session {session!r} in the historical archive (1814-2005)")


def cmd_pubs(a):
    pid, sess = session_param(a.session)
    first = fetch(search_url("Publication", "", extra={"pid": pid, "p": sess, "ptid": "-1"}))
    types = [(it["value"], it["text"]) for it in _dropdown(first, "Velg publikasjonstype")]
    ptid = "-1"
    if a.type:
        hit = [v for v, t in types if re.search(a.type, t, re.I)]
        if not hit:
            raise SystemExit(f"no publication type matching {a.type!r}; types: "
                             + "; ".join(f"{t}" for v, t in types))
        ptid = hit[0]
    print(f"session: {sess} (register period {pid})")
    print("types: " + "; ".join(t for v, t in types if v != "-1"))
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
            if a.grep and not re.search(a.grep, lab or text, re.I):
                continue
            print(f"- {lab or text}\n    {u}")
            shown += 1
        m = re.search(r"\(\d+\s*-\s*(\d+)\s*av\s*(\d+)\)", info)
        if not m or int(m[1]) >= int(m[2]) or n >= a.max_pages:
            break
        n += 1
    if shown == 0:
        print("(nothing matched)")
    return 0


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
    if at is not None and q.get("pgid") in ids:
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


def ocr_numbers(img):
    """Numbers tesseract reads in a strip; None without tesseract."""
    exe = shutil.which("tesseract")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "strip.png"
        img.save(f)
        try:
            out = subprocess.run([exe, str(f), "stdout", "--psm", "6"], capture_output=True,
                                 text=True, timeout=60).stdout
        except (subprocess.SubprocessError, OSError):
            return None
    return printed_candidates(out)


def printed_candidates(text):
    """Page-number candidates in OCR'd header text: free-standing 1-4 digit
    numbers (a year such as 1911 is kept; the caller compares)."""
    return [int(n) for n in re.findall(r"(?<![\d.,])(\d{1,4})(?![\d.,])", text or "")]


def check_position(q, ids, pos, want, out_dir, tag):
    """Fetch the image at a position and look for the printed number `want`
    in its header and footer. Returns (status, found, crop paths)."""
    if not 1 <= pos <= len(ids):
        return "outside", None, []
    data = fetch(image_url(q, ids[pos - 1]), binary=True)
    if not _ensure_pil():
        return "unchecked", None, []
    head, foot = strips(data)
    seen = []
    for img in (head, foot):
        nums = ocr_numbers(img)
        if nums is None:
            break
        if want in nums:
            return "ok", want, []
        seen += [n for n in nums if abs(n - want) <= 60]
    else:
        found = seen[0] if len(set(seen)) == 1 else None
        if found is not None:
            return "off", found, []
    # No tesseract, or nothing certain: save the crops for Claude to read.
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, img in (("head", head), ("foot", foot)):
        p = out_dir / f"check-{tag}-{name}.png"
        img.thumbnail((1600, 400))
        img.save(p)
        paths.append(p)
    return "look", None, paths


def resolve_positions(q, ids, first, last, at, shift, out_dir, check=True):
    """Printed range -> positions, checked at the first page (and corrected
    once if the header shows another number)."""
    off, anchored = offset_of(q, ids, at, shift)
    note = []
    if not check:
        return first + off, last + off, ["not checked (--no-check)"]
    status, found, crops = check_position(q, ids, first + off, first, out_dir, f"p{first}")
    if status == "off":
        off += first - found
        note.append(f"the page at the first guess was printed page {found}; corrected by "
                    f"{first - found:+d}")
        status, found, crops = check_position(q, ids, first + off, first, out_dir, f"p{first}")
    if status == "ok":
        note.append(f"checked: the image at position {first + off} shows printed page {first}")
    elif status == "look":
        note.append("CHECK: the page number could not be read automatically. Look at "
                    + " and ".join(str(p) for p in crops)
                    + f": the page number printed there should be {first}. If it shows another "
                    f"number M, rerun with --shift D where D = {first} - M (current shift "
                    f"{shift or 0}: add D to it). Example: asked for 3687, the crop shows 3710 "
                    "→ --shift -23.")
    elif status == "outside":
        raise SystemExit(f"printed page {first} would be at position {first + off}, outside "
                         f"this publication (1-{len(ids)}). Check the publication and --at.")
    else:
        note.append("unchecked (Pillow unavailable)")
    if anchored:
        note.append(f"anchored by --at {at} on {q.get('pgid')}")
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
    print(f"page view: {BASE}Lesevisning/?" + urllib.parse.urlencode(
        {"p": q["p"], "paid": q["paid"], "wid": q.get("wid", vol), "psid": q["psid"],
         "pgid": ids[p1 - 1]}))
    return 0


def cmd_image(a):
    q, ids, title, vol = reading_view(a.link)
    out = default_out(a.out)
    if a.position:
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
    print("Read the page by looking at the image (it has no text layer).")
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
    sp.add_argument("--max-pages", type=int, default=10, help="result pages to read (20 each)")
    for name in ("pages", "image"):
        sp = sub.add_parser(name)
        sp.add_argument("link", help="a Lesevisning link (from case, speaker or pubs)")
        if name == "pages":
            sp.add_argument("--printed", help="printed pages: 425 or 425-429")
            sp.add_argument("--positions", help="positions in the image list instead")
        else:
            sp.add_argument("--printed", type=int)
            sp.add_argument("--position", type=int)
            sp.add_argument("--head", action="store_true", help="only the top of the page")
        sp.add_argument("--at", type=int, help="the link's own page is this printed page")
        sp.add_argument("--shift", type=int, default=0, help="add to the position")
        sp.add_argument("--no-check", action="store_true")
        sp.add_argument("--out", help="folder (default /mnt/user-data/outputs, else cwd)")
    a = p.parse_args(argv)
    return {"find": cmd_find, "speaker": cmd_speaker, "topic": cmd_topic, "case": cmd_case,
            "list": cmd_list, "pubs": cmd_pubs, "pages": cmd_pages, "image": cmd_image}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
