#!/usr/bin/env python3
"""stortinget.py — Storting documents, cases, decisions and debates from
stortinget.no and its open data (data.stortinget.no, NLOD).

  stortinget.py resolve REF
  stortinget.py get     REF [--page P] [--out DIR] [--full]
  stortinget.py pdf     REF
  stortinget.py sak     REF|SAKID
  stortinget.py list    TYPE --session S [--grep TEXT] [--limit N]
  stortinget.py vedtak  --session S [--sak ID] [--number N] [--grep TEXT] [--type T]
  stortinget.py debate  DATE|ID [--chamber C] [--out DIR] [--full]
  stortinget.py stid    --session S --page P
  stortinget.py sporsmal TEXT [--type T] [--from-session S] [--to-session S] [--page N]
  stortinget.py zotero  REF --out DIR [--title T] [--date D]   (innstillinger, Dok. 8/12)

REF is a citation (Innst. 106 L (2024-2025), Innst. S. nr. 200 (1995-96),
Budsjett-innst. S. nr. 6 (2001-2002), Dok. 8:5 S (2024-2025), Dokument 12:2
(2003-2004), Dokument nr. 4 (2001-2002), Dokument 4:1 (2024-2025),
Lovvedtak 5 (2024-2025), Besl. O. nr. 51 (2006-2007), Innberetning 3
(2024-2025)), a Stortinget id (inns-202425-106l, dok4-200102), or a
stortinget.no URL.

Text comes from the reading view on stortinget.no (what the reader sees),
written out by the repo's source-text rules; page pinpoints come from the
printed page numbers in the document's PDF. Standard library, plus pypdf for
PDFs (installed from the lock in this folder when missing).
"""

from __future__ import annotations

import argparse
import html
import io
import json
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from source_text import (EM, EM_END, SPACES, STRONG, STRONG_END, emphasis,
                         finish, list_label, ol_kind, ol_start, plain,
                         superscript)

VERSION = "0.3.10"
UA = "stortinget-skill/0.3.10 (+https://github.com/StianOby/claude-legal-tools)"
WEB = "https://www.stortinget.no"
API = "https://data.stortinget.no/eksport/"
PUB = WEB + "/no/Saker-og-publikasjoner/"
SCRIPTS = Path(__file__).resolve().parent
CONSTRAINTS = SCRIPTS / "requirements.txt"

# Text longer than this goes to a file; the answer prints the outline.
INLINE_LIMIT = 40000
# stortinget.no asks robots for 5 s; this is an interactive tool making a
# handful of requests, so it keeps a 1 s gap (data.stortinget.no: 100/min).
WEB_GAP = 1.0

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass


class NotFound(Exception):
    pass


# ---------------------------------------------------------------- fetching

_last_web = [0.0]


def fetch(url, binary=False, tries=3):
    if url.startswith(WEB):
        wait = _last_web[0] + WEB_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_web[0] = time.time()
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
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


# ---------------------------------------------------------------- citations

_YEAR_PAIR = re.compile(r"(1[89]\d\d|20\d\d)\s*[-–/]\s*(\d{2,4})")


def encode_session(text):
    """'2024-2025', '(1995-96)', '1999-2000' -> '202425', '199596', '199900'."""
    m = _YEAR_PAIR.search(text or "")
    if not m:
        return None
    return m.group(1) + m.group(2)[-2:]


def long_session(sess):
    y = int(sess[:4])
    return f"{y}-{y + 1}"


def session_of_date(d):
    """The session (starting 1 October) a meeting date belongs to: '202425'."""
    y = d.year if d.month >= 10 else d.year - 1
    return f"{y}{str(y + 1)[-2:]}"


# id prefix -> (web path, API publication type)
KINDS = {
    "inns": ("Publikasjoner/Innstillinger/Stortinget", "innstilling"),
    "inno": ("Publikasjoner/Innstillinger/Odelstinget", "innstilling"),
    "innb": ("Publikasjoner/Innstillinger/Budsjett", "innstilling"),
    "dok8": ("Publikasjoner/Representantforslag", "dok8"),
    "dok12": ("Publikasjoner/Grunnlovsforslag", "dok12"),
    "dok": ("Publikasjoner/Dokumentserien", "dokumentserie"),
    "vedtak": ("Vedtak/Beslutninger/Lovvedtak", "lovvedtak"),
    "beso": ("Vedtak/Beslutninger/Odelstinget", "lovvedtak"),
    "iber": ("Publikasjoner/Innberetninger", "innberetning"),
    "refs": ("Publikasjoner/Referater/Stortinget", "referat"),
}
CHAMBERS = {"s": "Stortinget", "o": "Odelstinget", "l": "Lagtinget"}


def _num(n, letter, sess):
    # From 2016-17 the id carries the citation's letter (inns-202425-106l);
    # before, none (inns-201213-010): L and S share one number series.
    letter = (letter or "").lower()
    if int(sess[:4]) < 2016 or letter not in ("l", "s"):
        letter = ""
    return f"{int(n):03d}{letter}"


def _norm(s):
    return re.sub(r"\s+", " ", s.replace("–", "-").replace("—", "-")).strip()


def parse_ref(ref):
    """Citation, id or URL -> dict(id, kind, session); None if not understood."""
    s = _norm(ref)
    m = re.search(r"stortinget\.no/no/Saker-og-publikasjoner/(?:Publikasjoner|Vedtak)/.*?/"
                  r"((?:inns|inno|innb|dok\d+|vedtak|beso|iber|refs)-\d{6}[-\w]*)", s, re.I)
    if m:
        return _from_id(m.group(1))
    m = re.fullmatch(r"(inns|inno|innb|dok\d+|vedtak|beso|iber|refs)-\d{6}(?:-[\w-]+)?", s, re.I)
    if m:
        return _from_id(s)
    m = re.fullmatch(r"([sol])(\d{6})", s, re.I)
    if m:
        return {"id": s.lower(), "kind": "ref-old", "session": _old_meeting_session(s)}

    def mk(prefix, num, sess, letter=""):
        return {"id": f"{prefix}-{sess}-{_num(num, letter, sess)}",
                "kind": prefix, "session": sess}

    pats = [
        (r"Budsjett-?\s*innst\.?\s*S\.?\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", lambda m, se: mk("innb", m[1], se)),
        (r"Innst\.?\s*([OS])\.?\s*nr\.?\s*(\d+)\s*\(([^)]+)\)",
         lambda m, se: mk("inno" if m[1].upper() == "O" else "inns", m[2], se)),
        (r"Innst\.?\s*(\d+)\s*([LSE]?)\s*\(([^)]+)\)", lambda m, se: mk("inns", m[1], se, m[2])),
        (r"(?:Dok(?:ument)?\.?\s*(?:nr\.?\s*)?8\s*:\s*|Representantforslag\s*(?:nr\.?\s*)?)(\d+)\s*([LS]?)\s*\(([^)]+)\)",
         lambda m, se: mk("dok8", m[1], se, m[2])),
        (r"(?:Dok(?:ument)?\.?\s*(?:nr\.?\s*)?12\s*:\s*|Grunnlovsforslag\s*(?:nr\.?\s*)?)(\d+)\s*\(([^)]+)\)",
         lambda m, se: mk("dok12", m[1], se)),
        (r"Lovvedtak\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", lambda m, se: mk("vedtak", m[1], se)),
        (r"(?:Besl|beslutning)\.?\s*O\.?\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", lambda m, se: mk("beso", m[1], se)),
        (r"Innberetning\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", lambda m, se: mk("iber", m[1], se)),
    ]
    for pat, build in pats:
        m = re.match(pat, s, re.I)
        if m:
            sess = encode_session(m.groups()[-1])
            if sess:
                return build(m, sess)
    m = re.match(r"Dok(?:ument)?\.?\s*(?:nr\.?\s*)?(\d+)(?:\s*:\s*(\d+))?\s*\(([^)]+)\)", s, re.I)
    if m and m[1] not in ("8", "12"):
        sess = encode_session(m[3])
        if sess:
            sub = f"-{int(m[2]):03d}" if m[2] else ""
            return {"id": f"dok{m[1]}-{sess}{sub}", "kind": "dok", "session": sess}
    return None


def _from_id(pid):
    pid = pid.lower().rstrip("/")
    m = re.match(r"([a-z]+?)(\d*)-(\d{6})", pid)
    prefix = m[1] + m[2]
    kind = prefix if prefix in KINDS else ("dok" if m[1] == "dok" else None)
    if kind is None:
        return None
    return {"id": pid, "kind": kind, "session": m[3]}


def _old_meeting_session(mid):
    d = date(2000 + int(mid[1:3]) if int(mid[1:3]) < 80 else 1900 + int(mid[1:3]),
             int(mid[3:5]), int(mid[5:7]))
    return session_of_date(d)


def web_url(r):
    if r["kind"] == "ref-old":
        chamber = CHAMBERS[r["id"][0]]
        return f"{PUB}Publikasjoner/Referater/{chamber}/{long_session(r['session'])}/{r['id'][1:]}/"
    path = KINDS[r["kind"]][0]
    return f"{PUB}{path}/{long_session(r['session'])}/{r['id']}/"


def api_list(ptype, sess):
    """The API's publication list for a type and session: [{id, title, date, pdfs, formats}]."""
    x = fetch(f"{API}publikasjoner?publikasjontype={ptype}&sesjonid={long_session(sess)}")
    out = []
    for rec in re.findall(r"<publikasjon>(.*?)</publikasjon>", x, re.S):
        g = lambda t: (re.search(rf"<{t}>([^<]*)</{t}>", rec) or [None, ""])[1]
        out.append({"id": g("id"), "title": html.unescape(g("tittel")),
                    "date": g("dato")[:10] if not g("dato").startswith("0001") else "",
                    "pdfs": re.findall(r"<d4p1:string>(https?://[^<]+\.pdf)</d4p1:string>", rec),
                    "formats": re.findall(r"<d4p1:string>(HTML|XML)</d4p1:string>", rec)})
    return out


def _by_title(r, ref):
    """Find the id in the session list when the built id has no page
    (a few 2016-17 documents are cited without L/S, e.g. Innst. 253)."""
    if r["kind"] == "ref-old":
        return None
    ptype = KINDS[r["kind"]][1]
    want = _norm(ref).lower()
    for p in api_list(ptype, r["session"]):
        if _norm(p["title"]).lower() == want and p["id"].lower() != r["id"]:
            return _from_id(re.sub(r"[^\w-].*$", "", p["id"]))
    return None


def _letter_variants(r):
    """From 2016-17 a page id carries L/S even where the citation (and the
    API id) has none: Innst. 253 (2016-2017) is at inns-201617-253s."""
    if r["kind"] in ("inns", "dok8") and int(r["session"][:4]) >= 2016 \
            and re.search(r"-\d{3}$", r["id"]):
        return [dict(r, id=r["id"] + x) for x in ("s", "l")]
    return []


# ---------------------------------------------------------------- HTML → text

BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote",
         "section", "table", "ul", "ol", "dd", "dt", "dl", "pre", "article"}
SKIP_CLASSES = ("video", "sr-only", "footnote-back", "table-of-content", "xmlimport-navigation")


class _Conv(HTMLParser):
    """The reading view (div.bigdoc-content) to text, by the source-text
    rules: paragraphs as lines, #/## headings, [fn N] footnotes, list
    numbers as drawn, tables as ' | ' rows, *italic* and **bold**."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []          # finished lines (None = paragraph break)
        self.buf = []          # current block text
        self.stack = []        # (tag, closer, attrs-class)
        self.skip = 0
        self.lists = []        # [kind, n] per open list
        self.pending_label = ""
        self.row = None        # current table row: list of cells
        self.cell = None
        self.heading = 0
        self.in_fn_container = 0
        self.fn_ref = 0
        self.seen_sections = set()

    # -- helpers
    def _flush(self):
        text = "".join(self.buf)
        self.buf = []
        if self.cell is not None:
            self.cell.append(text)
            return
        text = re.sub(r"[ \t\r\n\f]+", " ", text.translate(SPACES)).strip()
        if not text or not re.search(r"[^\x02-\x05 ]", text):
            return
        if self.pending_label:
            text = self.pending_label + text
            self.pending_label = ""
        if self.heading:
            text = "#" * min(self.heading, 3) + " " + plain(text)
        self.out.append(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if self.skip or tag in ("script", "style", "button", "noscript", "svg") or \
                any(c in cls for c in SKIP_CLASSES) or a.get("hidden") is not None:
            if tag not in ("br", "img", "input", "hr"):
                self.skip += 1
            return
        if "data-bigdoc-section" in a:
            # Short documents repeat their only section as an intro block.
            sid = a.get("id")
            if sid in self.seen_sections:
                self.skip += 1
                return
            self.seen_sections.add(sid)
        closer = None
        if "footnotecontainer" in cls:
            self._flush()
            self.in_fn_container += 1
            closer = "fnc"
        if tag in BLOCK:
            self._flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            # Chapter headings are h2 with class "h1"; sub-sections h2/h3.
            lvl = 1 if "h1" in cls.split() else int(tag[1])
            self.heading = lvl
        elif tag == "br":
            self.buf.append("\n") if self.cell is not None else self._flush()
        elif tag == "ol":
            kind = ol_kind(" ".join(f'{k}="{v}"' for k, v in attrs if v is not None))
            self.lists.append(["ol", ol_start(" ".join(f'{k}="{v}"' for k, v in attrs if v is not None)) - 1, kind])
        elif tag == "ul":
            bullet = "" if "type_fri" in cls else "- "
            self.lists.append(["ul", 0, bullet])
        elif tag == "li" and self.lists:
            L = self.lists[-1]
            if L[0] == "ol":
                v = a.get("value")
                L[1] = int(v) if v and v.isdigit() else L[1] + 1
                # The browser's default marker: the number and a full stop.
                self.pending_label = list_label(L[1], L[2]) + ". "
            else:
                self.pending_label = L[2]
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "span" and "krnl_footnote" in cls:
            self.fn_ref = 1
        elif tag == "sup" and self.fn_ref:
            closer = "fnsup"
        elif tag == "sup":
            closer = "sup"
            self._sup_start = len(self.buf)
        elif tag == "a" and self.in_fn_container and "data-footnote-link" in a:
            closer = "fnlabel"
            self._lab_start = len(self.buf)
        else:
            em = None
            if "type_kursiv" in cls or "ref-italic" in cls:
                em = (EM, EM_END)
            elif "type_halvfet" in cls or "type_sperret" in cls:
                # Sperret (letter-spaced, marks who speaks: "Komiteen",
                # "medlemmene fra …") is written as bold: maintainer's
                # decision 2026-11-30, docs/stortinget.md.
                em = (STRONG, STRONG_END)
            elif emphasis(tag, False):
                em = (emphasis(tag, False), emphasis(tag, True))
            if em:
                self.buf.append(em[0])
                closer = em[1]
        self.stack.append((tag, closer))

    def handle_endtag(self, tag):
        if self.skip:
            if tag not in ("br", "img", "input", "hr"):
                self.skip -= 1
            return
        # pop to the matching tag (tolerate sloppy markup)
        idx = next((i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i][0] == tag), None)
        if idx is None:
            return
        while len(self.stack) > idx:
            t, closer = self.stack.pop()
            self._close(t, closer)

    def _close(self, tag, closer):
        if closer == "fnsup":
            n = "".join(self.buf[-1:]) if self.buf else ""
            # replace the sup digits with [fn N]
            txt = "".join(self.buf)
            m = re.search(r"(\d+)\s*$", txt)
            if m:
                self.buf = [txt[:m.start()] + f"[fn {m[1]}]"]
            self.fn_ref = 0
        elif closer == "sup":
            txt = "".join(self.buf[self._sup_start:])
            self.buf[self._sup_start:] = [superscript(txt)] if txt.strip() else []
        elif closer == "fnlabel":
            lab = "".join(self.buf[self._lab_start:]).strip().rstrip(".")
            self.buf[self._lab_start:] = [f"[fn {lab}] "]
        elif closer == "fnc":
            self._flush()
            self.in_fn_container -= 1
        elif closer:
            self.buf.append(closer)
        if tag in ("td", "th") and self.cell is not None:
            self._flush()
            cell = re.sub(r"[ \t\r\n\f]+", " ", " ".join(self.cell).translate(SPACES)).strip()
            self.row.append(cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(re.search(r"[^\x02-\x05 ]", c) for c in self.row):
                self.out.append(" | ".join(self.row))
            self.row = None
        elif tag in ("ol", "ul") and self.lists:
            self._flush()
            self.lists.pop()
        elif tag in BLOCK:
            self._flush()
            if tag.startswith("h") and len(tag) == 2:
                self.heading = 0
            if tag == "div" and self.in_fn_container:
                pass
        if tag == "div" and self.in_fn_container and not any(t == "div" for t, _ in self.stack[-1:]):
            pass

    def handle_data(self, data):
        if self.skip:
            return
        self.buf.append(data)

    def text(self):
        self._flush()
        # finish() moves a space at an emphasis edge outside the marker, next
        # to the space that follows: collapse again, as the browser does.
        out = finish("\n\n".join(self.out))
        return "\n".join(re.sub(r"(?<=\S) {2,}", " ", ln).rstrip(" ") for ln in out.split("\n"))


_DIV = re.compile(r"<(/?)div\b[^>]*>", re.I)


def content_html(page):
    """The reading-view parts of a page: every div.bigdoc-content (a page
    can have several, e.g. "Til Stortinget" and then the chapters), each up
    to its end, in page order."""
    parts, pos = [], 0
    while True:
        i = page.find('class="bigdoc-content"', pos)
        if i < 0:
            break
        i = page.rfind("<", 0, i)
        depth, end = 0, len(page)
        for m in _DIV.finditer(page, i):
            depth += -1 if m[1] else 1
            if depth == 0:
                end = m.end()
                break
        parts.append(page[i:end])
        pos = end
    return "\n".join(parts)


def html_to_text(page):
    c = _Conv()
    c.feed(content_html(page))
    c.close()
    return c.text()


def react_component(page):
    """The page's main React component props (the last hydrate call)."""
    calls = list(re.finditer(r"ReactDOM\.hydrate\(React\.createElement\(Components\.\w+, ", page))
    if not calls:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(page[calls[-1].end():])
    except ValueError:
        return {}
    child = obj.get("child") or {}
    return child.get("component") or {}


def _rich(area):
    """Text of a RichText content area in React props."""
    if isinstance(area, str):  # some pages give a plain title string
        return re.sub(r"\s+", " ", html.unescape(area)).strip()
    items = (area or {}).get("items") or []
    html_ = "".join((it.get("component") or {}).get("html", "") for it in items)
    return html_to_text(f'<div class="bigdoc-content">{html_}</div>') if html_ else ""


def item_page_text(page):
    """An older meeting's agenda-item page: number, title and note (React
    props, e.g. "Sakene 1-3 ble behandlet under ett, se 3k"), then the
    reading view (speeches, voting)."""
    c = react_component(page)
    parts = []
    if c.get("proceedingNo"):
        parts.append("### " + c["proceedingNo"])
    for key in ("title", "mainBody"):
        t = _rich(c.get(key))
        if t:
            parts.append(t)
    body = html_to_text(page)
    if body:
        parts.append(body)
    return "\n\n".join(parts)


def page_meta(page, pid=None):
    t = re.search(r"<title>([^<]*)</title>", page)
    title = html.unescape(t[1]).replace(" - stortinget.no", "").strip() if t else ""
    # The case only from the page's "Tilhører sak" block: the share widget
    # sometimes carries an unrelated case link (Cowork test, 2026-11-30).
    sak = []
    for block in re.findall(r'"relatedProceeding":\{.*?\]', page, re.S):
        for i in re.findall(r"Saker/Sak/\?p=(\d+)", block):
            if i not in sak:
                sak.append(i)
    pdfs = []
    for p in re.findall(r'href="([^"]+\.pdf)"', page):
        u = urllib.parse.urljoin(WEB, html.unescape(p))
        if u not in pdfs:
            pdfs.append(u)
    if pid:
        # A page can also link other PDFs (a meeting page links the day's
        # hearings): the document's own PDF is named by its id.
        own = [u for u in pdfs if u.rsplit("/", 1)[-1].lower().startswith(pid.lower())]
        pdfs = own + [u for u in pdfs if u not in own] if own else pdfs
    return {"title": re.sub(r"\s+", " ", title), "sak": sak, "pdfs": pdfs}


# ---------------------------------------------------------------- PDF pages

def _ensure_pypdf():
    try:
        import pypdf  # noqa: F401
        return True
    except ImportError:
        pass
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--user"]
    rc = subprocess.call(base + ["-c", str(CONSTRAINTS), "pypdf"]) if CONSTRAINTS.exists() else 1
    if rc != 0:
        print(f"[pip] WARNING: the pinned pypdf in {CONSTRAINTS.name} could not be installed "
              f"on Python {sys.version.split()[0]}; retrying without the pin", file=sys.stderr)
        rc = subprocess.call(base + ["pypdf"])
    try:
        import site
        import importlib
        sys.path.append(site.getusersitepackages())
        importlib.invalidate_caches()
        import pypdf  # noqa: F401
        return True
    except Exception:
        return False


def pdf_pages(data):
    """Per-page text of a PDF (pypdf), non-breaking spaces as spaces."""
    if not _ensure_pypdf():
        raise RuntimeError("pypdf is not available: pip install -c "
                           f"{CONSTRAINTS} pypdf")
    import pypdf
    r = pypdf.PdfReader(io.BytesIO(data))
    return [(p.extract_text() or "").translate(SPACES) for p in r.pages]


def printed_numbers(pages, years=()):
    """Map PDF page index -> printed page number, from the numbers in each
    page's first and last lines. The number is often glued to a year or a
    title ('2005746', '15532010', '2001–2002 11Dokument nr. 4'), so every
    digit run yields candidates, and the offset (printed - index) most pages
    agree on wins. Returns (offset, confirmed indexes) or (None, set())."""
    years = {str(y) for y in years}
    votes = Counter()
    per_page = []
    for i, t in enumerate(pages):
        lines = [ln for ln in t.splitlines() if ln.strip()]
        edge = lines[:3] + lines[-3:]
        cands = set()
        for ln in edge:
            for run in re.findall(r"\d+", ln):
                if run not in years and len(run) <= 4 and int(run) > 0:
                    cands.add(int(run))
                for y in years:
                    if len(run) > 4 and run.startswith(y):
                        cands.add(int(run[4:] or 0))
                    if len(run) > 4 and run.endswith(y):
                        cands.add(int(run[:-4] or 0))
        cands.discard(0)
        per_page.append(cands)
        for c in cands:
            votes[c - i] += 1
    if not votes:
        return None, set()
    n = max(votes.values())
    # On a tie, the PDF's own numbering (offset 1) wins: document numbers
    # and dates in a header ("Representantforslag 6 S") tie with it.
    offset = 1 if votes.get(1) == n else votes.most_common(1)[0][0]
    texted = sum(1 for t in pages if t.strip())
    # A short document may print its number on one page only (Dok. 8: cover,
    # page 2, back): one vote is enough when it agrees with the PDF's own
    # numbering (offset 1), never for a shifted one.
    if n < max(2, 0.3 * texted) and not (n >= 1 and offset == 1 and votes[1] == n):
        return None, set()
    confirmed = {i for i, c in enumerate(per_page) if (i + offset) in c}
    return offset, confirmed


def page_range(spec):
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*", str(spec))
    if not m:
        raise SystemExit(f"bad page spec: {spec!r} (use 4 or 4-6)")
    a = int(m[1])
    return a, int(m[2] or a)


def pdf_with_pages(data, years, first=None, last=None):
    """Text of a PDF with '[s. N]' before each page (printed numbers when they
    can be read, else PDF page numbers, said so)."""
    pages = pdf_pages(data)
    offset, confirmed = printed_numbers(pages, years)
    note = ""
    if offset is None:
        offset = 1  # PDF page numbers, 1-based
        note = ("NOTE: no printed page numbers found; [s. N] are PDF page numbers; "
                "for printed page numbers use lovdata-pro: its text marks the pages (\"Side N\") where Lovdata has them.")
    out = []
    for i, t in enumerate(pages):
        n = i + offset
        if first is not None and not (first <= n <= last):
            continue
        out.append(f"[s. {n}]\n{t.strip()}")
    if first is not None and not out:
        lo, hi = offset, len(pages) - 1 + offset
        raise SystemExit(f"page {first}-{last} is not in this PDF (printed pages {lo}-{hi})")
    return "\n\n".join(out), note, offset


def page_link(pdf, n, offset):
    """The PDF link that opens printed page n: #page= counts PDF pages,
    which differ from printed ones when the PDF has a cover or the series
    continues its numbering (Dokument 12)."""
    return f"{pdf}#page={n - offset + 1}"


# ---------------------------------------------------------------- output

def outline(text, limit=60):
    """The headings; an agenda item ("## Sak nr. 3 [10:01:06]") also gets its
    title, the first paragraph under it, so an item can be found by subject."""
    lines = text.split("\n")
    heads = []
    for i, ln in enumerate(lines):
        if not ln.startswith("#"):
            continue
        if re.match(r"#+ Sak nr\.", ln):
            nxt = next((x for x in lines[i + 1:i + 4] if x.strip() and not x.startswith("#")), "")
            if nxt:
                # a summary, not a quotation: without the emphasis markers
                nxt = re.sub(r"(?<!\w)\*+|\*+(?!\w)", "", nxt)
                ln += " — " + (nxt[:160] + "…" if len(nxt) > 160 else nxt)
        heads.append(ln)
    return heads[:limit] + ([f"… {len(heads) - limit} more headings"] if len(heads) > limit else [])


LOVDATA_PAGES = ("lovdata-pro: its text marks the pages (\"Side N\") where Lovdata has "
                 "them; if it has none either, cite the section.")

# The scanned Stortingsforhandlinger hold 1993-2005 too, so for a document
# with no PDF here they give the printed page itself; Lovdata Pro is the
# fallback (maintainer, 2026-11-30: stortinget-historisk first; in the test
# run Lovdata held only metadata for Innst. S. nr. 200 (1995-96)). The
# patterns match the archive's titles ("Innst. S. nr. 200. (1995—96) …").
HIST_TITLE = {"inns": r"^Innst\. S\. nr\. {n}\b", "inno": r"^Innst\. O\. nr\. {n}\b",
              "innb": r"^Budsjett-innst\. S\. nr\. {n}\b"}


def no_pages(r):
    """Where to get a printed page for a document with no PDF here."""
    y = int(r["session"][:4])
    if y > 2004:
        return "For a page pinpoint use " + LOVDATA_PAGES
    sess = f"{y}-{str(y + 1)[2:]}"
    m = re.search(r"-0*(\d+)$", r["id"])
    pat = HIST_TITLE.get(r["kind"])
    if pat and m:
        find = (f"pubs --session {sess} --type Innstillinger --grep "
                f"\"{pat.format(n=m[1])}\" --max-pages 30")
    else:
        find = f"pubs --session {sess} --max-pages 30 (then pick it by its title)"
    return ("For a page pinpoint use stortinget-historisk (the printed volume, scanned): "
            f"`{find}` gives its link; then `image LINK --printed N`. Quote from this "
            "skill's text and take only the page from the scan. If the scan is not "
            "there, use " + LOVDATA_PAGES)


def not_here(msg):
    """Exit 2: the material is not on stortinget.no, and the message says
    where it is or how to cite it (not a network or parse failure, exit 1)."""
    sys.stderr.write(msg.rstrip() + "\n")
    raise SystemExit(2)


def deliver(text, name, out_dir, full, header):
    print(header)
    short = full or len(text) <= INLINE_LIMIT
    f = None
    if out_dir or not short:
        # --out always gets the file. Without --out: Cowork's outputs folder
        # when there is one, never the skill's own folder.
        default = Path("/mnt/user-data/outputs")
        d = Path(out_dir) if out_dir else (default if default.is_dir() else Path.cwd())
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{name}.md"
        f.write_text(header + "\n\n" + text + "\n", encoding="utf-8")
    if short:
        if f:
            print(f"text: {len(text)} chars, also written to {f}")
        print()
        print(text)
        return
    print(f"text: {len(text)} chars, written to {f}")
    print("outline:")
    for h in outline(text):
        print("  " + h)
    print("Read the parts you need from the file (grep, or by heading); "
          "do not print it whole.")


def _years(sess):
    y = int(sess[:4])
    return (y, y + 1)


# ---------------------------------------------------------------- commands

def gov_doc(ref):
    """A government document (Prop., Ot.prp., St.prp., Meld. St., St.meld.,
    NOU): dict(citation key, session, regjeringen.no link), else None. These
    are not on stortinget.no; regjeringen.no blocks Anthropic's cloud, so
    the link is built from its id scheme, never fetched (checked from a
    residential IP 2026-11-30: PRP…, STM…, OTP…, STP…, NOU… ids resolve)."""
    s = _norm(ref)
    pats = [
        (r"Prop\.?\s*(\d+)\s*(LS|L|S)?\s*\(([^)]+)\)", "PRP", "prop"),
        (r"Ot\.?\s*prp\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "OTP", "otprp"),
        (r"St\.?\s*prp\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STP", "stprp"),
        (r"Meld\.?\s*St\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STM", "meld"),
        (r"St\.?\s*meld\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STM", "meld"),
    ]
    for pat, code, kind in pats:
        m = re.match(pat, s, re.I)
        if m:
            sess = encode_session(m[3])
            if not sess:
                return None
            y, n, letter = int(sess[:4]), int(m[1]), (m[2] or "").upper()
            g = {"key": (kind, n, sess), "letter": letter, "session": sess,
                 "link": f"https://www.regjeringen.no/id/{code}{y}{y + 1}{n:04d}000DDDEPIS"}
            # The budget documents are the exception (probed 2026-12-01):
            # the three digits after the number are a sub-code. Prop. 1 LS
            # is …0001LS0DDDEPIS; Prop. 1 S and St.prp. nr. 1 are one
            # document per ministry (…0001BFDDDDEPIS), so there is no
            # single id: give the site's search, which lists them all.
            if n == 1 and code == "PRP" and letter == "LS":
                g["link"] = f"https://www.regjeringen.no/id/PRP{y}{y + 1}0001LS0DDDEPIS"
            elif n == 1 and ((code == "PRP" and letter != "L") or code == "STP"):
                cite = (f"Prop. 1 S ({y}–{y + 1})" if code == "PRP"
                        else f"St.prp. nr. 1 ({y}-{y + 1})")
                g["link"] = ("https://www.regjeringen.no/no/sok/id86008/?term="
                             + urllib.parse.quote_plus(cite))
                g["per_ministry"] = True
            return g
    m = re.match(r"NOU\s*(\d{4})\s*[:\s]\s*(\d+)", s, re.I)
    if m:
        y = int(m[1])
        return {"key": ("nou", int(m[2]), str(y)), "session": None,
                "link": f"https://www.regjeringen.no/id/NOU{y}{y}{int(m[2]):04d}000DDDEPIS"}
    return None


def gov_link_text(g):
    """How to show a government document's regjeringen.no link."""
    if g.get("per_ministry"):
        return ("one document per ministry, so no single link; regjeringen.no's search "
                f"lists them: {g['link']}")
    return f"{g['link']} (link only; not fetched)"


def same_gov_doc(a, b):
    """Same document: same kind, number and session, and the same letter
    when both give one (Prop. 1 S and Prop. 1 LS are different documents;
    "Prop. 95 (2023-2024)" without a letter still matches Prop. 95 L)."""
    return (a["key"] == b["key"]
            and (not a.get("letter") or not b.get("letter") or a["letter"] == b["letter"]))


def find_cases_by_doc(g):
    """The Storting cases a government document went to, as [(id, short
    title)]: the case list's `henvisning` names it ("Prop. 95 L
    (2023-2024), Innst. 106 L …"). Usually one; the budget (Prop. 1 S) goes
    to many committees. The cases are listed in the session it was
    submitted, so try that one, then the next."""
    if not g["session"]:
        return []
    y = int(g["session"][:4])
    for sy in (y, y + 1):
        x = fetch(f"{API}saker?sesjonid={sy}-{sy + 1}")
        found = []
        for rec in re.findall(r"<sak>(.*?)\n    </sak>", x, re.S):
            hv = _x(rec, "henvisning")
            if any(same_gov_doc(p, g) for p in filter(None, map(gov_doc, hv.split(",")))):
                m = re.search(r"\n      <id>(\d+)</id>", rec)
                if m and m[1] not in (f[0] for f in found):
                    found.append((m[1], _x(rec, "korttittel")))
        if found:
            return found
    return []


def find_case_by_ref(r):
    """The case a Storting document belongs to, when its page names none
    (Besl. O.): the case list's `henvisning` names it ("Ot.prp. nr. 75
    (2006-2007), Innst. O. nr. 42 (2007-2008), beslutning. O. nr. 51
    (2007-2008)"). The case is listed in the session it was submitted, so
    try the document's session and the one before."""
    if not r.get("session"):
        return None
    y = int(r["session"][:4])
    for sy in (y, y - 1):
        x = fetch(f"{API}saker?sesjonid={sy}-{sy + 1}")
        for rec in re.findall(r"<sak>(.*?)\n    </sak>", x, re.S):
            hv = _x(rec, "henvisning")
            if any((parse_ref(p.strip()) or {}).get("id") == r["id"] for p in hv.split(",")):
                m = re.search(r"\n      <id>(\d+)</id>", rec)
                if m:
                    return m[1]
    return None


def case_of(r, page_ids):
    """The document's case and, when the page disagrees, a note. The open
    data's `henvisning` comes first: stortinget.no links Dokument 12:2
    (2003-2004) to 27705, the case of Dokument nr. 12:2 (1999-2000); the
    case list ties it to 30220. The page's link is used when the list
    names no case (Besl. O. pages name none; the 1990s lists are empty)."""
    try:
        hv = find_case_by_ref(r)
    except (NotFound, RuntimeError, OSError):
        hv = None
    if not hv:
        return (page_ids[0] if page_ids else None), None
    if page_ids and hv not in page_ids:
        return hv, (f"NOTE: the stortinget.no page links case {', '.join(page_ids)}, but the open "
                    f"data's case list ties this document to case {hv}; {hv} is used.")
    return hv, None


def find_doc(ref):
    r = parse_ref(ref)
    if not r:
        g = gov_doc(ref)
        if g:
            # An answer, not a failure: exit 0.
            print(f"{ref} is the government's document, published on regjeringen.no, not on "
                  f"stortinget.no: {gov_link_text(g)}. For its handling in the "
                  f"Storting run: sak \"{ref}\". For its text, use the regjeringen skill "
                  f"(or lovdata-pro if it is not installed).")
            sys.exit(0)
        raise SystemExit(f"not understood: {ref!r}. Give a citation such as "
                         "'Innst. 106 L (2024-2025)', an id such as inns-202425-106l, or a URL.")
    url = web_url(r)
    try:
        return r, url, fetch(url + "?all=true")
    except NotFound:
        pass
    for alt in _letter_variants(r):
        try:
            return alt, web_url(alt), fetch(web_url(alt) + "?all=true")
        except NotFound:
            continue
    alt = _by_title(r, ref)
    if alt:
        try:
            return alt, web_url(alt), fetch(web_url(alt) + "?all=true")
        except NotFound:
            pass
    raise SystemExit(f"not found on stortinget.no: {ref} ({url}). Check the number and "
                     "session; documents before 1993-94 are only in the historical archive (stortinget-historisk).")


def cmd_resolve(a):
    q = parse_question(a.ref)
    if q:
        print(json.dumps(dict(q, input=a.ref), ensure_ascii=False, indent=2))
        return 0
    r = parse_ref(a.ref)
    if not r:
        print(json.dumps({"input": a.ref, "parsed": False}, ensure_ascii=False))
        return 1
    r = dict(r, url=web_url(r), input=a.ref)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


def cmd_get(a):
    q = parse_question(a.ref)
    if q:
        return cmd_question(q, a)
    r, url, page = find_doc(a.ref)
    meta = page_meta(page, r["id"])
    head = [f"# {meta['title']}", f"id: {r['id']}", f"url: {url}"]
    sakid, note = case_of(r, meta["sak"])
    if sakid:
        head.append(f"sak: {sakid}")
    if note:
        head.append(note)
    if meta["pdfs"]:
        head.append("pdf: " + " ".join(meta["pdfs"]))
    else:
        head.append("pages: none on stortinget.no (no PDF). " + no_pages(r))
    if a.page:
        if not meta["pdfs"]:
            not_here("this document has no PDF on stortinget.no, so it has no printed pages "
                     "here (web text only). " + no_pages(r))
        first, last = page_range(a.page)
        text, note, offset = pdf_with_pages(fetch(meta["pdfs"][0], binary=True),
                                            _years(r["session"]), first, last)
        head.append("source: PDF text, printed pages (line-end hyphens and running heads as printed)")
        head.append(f"page link: s. {first} = {page_link(meta['pdfs'][0], first, offset)}"
                    " (#page= counts PDF pages: use this, do not put the printed number there)")
        print("\n".join(head + ([note] if note else [])))
        print()
        print(text)
        return 0
    text, from_pdf = doc_text(r, url, page, meta)
    if from_pdf:
        head.append("source: PDF text (no web text for this document)")
    if not text.strip():
        raise SystemExit(f"no text found at {url}")
    deliver(text, r["id"], a.out, a.full, "\n".join(head))
    return 0


def doc_text(r, url, page, meta):
    """The document's text: the web text, else the PDF's. -> (text, from_pdf)."""
    text = html_to_text(page)
    # Older documents are split into chapter pages; the whole publication
    # is behind the page's own "?lvl=0" link ("Vis hele publikasjonen på
    # en side"), not "?all=true".
    if "?lvl=0" in page or len(text) < 300:
        try:
            alt = html_to_text(fetch(url + "?lvl=0"))
            if len(alt) > len(text):
                text = alt
        except NotFound:
            pass
    if len(text) < 300 and meta["pdfs"]:
        parts = []
        for i, p in enumerate(meta["pdfs"]):
            t, note, _ = pdf_with_pages(fetch(p, binary=True), _years(r["session"]))
            parts.append((f"## PDF {i + 1}: {p}\n" if len(meta["pdfs"]) > 1 else "") +
                         (note + "\n\n" if note else "") + t)
        return "\n\n".join(parts), True
    return text, False


# Zotero items: the kinds with an example in the group library (docs/zotero-ready.md).
ZOTERO_KINDS = ("inns", "inno", "innb", "dok8", "dok12")


def case_record(sakid):
    """The case API's title, innstilling title, committee and references."""
    x = fetch(f"{API}sak?sakid={sakid}")
    top = re.sub(r"<(publikasjon_referanse_liste|sak_opphav|saksgang|emne_liste|"
                 r"sak_relasjon_liste)>.*?</\1>", "", x, flags=re.S)
    kom = re.search(r"<komite>.*?<navn>([^<]*)</navn>", x, re.S)
    return {"tittel": html.unescape(_x(top, "tittel")),
            "innstillingstekst": html.unescape(_x(top, "innstillingstekst")),
            "henvisning": html.unescape(_x(top, "henvisning")),
            "komite": html.unescape(kom[1]) if kom else ""}


def cmd_zotero(a):
    """One Zotero `bill` item, entered as in the group library: .rdf +
    .zotero.json, and the PDF beside them."""
    import norwegian_bill as nb
    import zotero_rdf
    r, url, page = find_doc(a.ref)
    if r["kind"] not in ZOTERO_KINDS:
        raise SystemExit("Zotero items are made for innstillinger and Dokument 8 and 12 "
                         "(representantforslag, grunnlovsforslag) only.")
    meta = page_meta(page, r["id"])
    cite = meta["title"]
    fields = nb.bill_fields(cite)
    if not fields:
        raise SystemExit(f"{cite!r}: the citation is not one the Zotero item knows")
    notes = []
    sakid, note = case_of(r, meta["sak"])
    case = case_record(sakid) if sakid else {}
    if note:
        notes.append(note)
    innst = r["kind"] in ("inns", "inno", "innb")
    # An innstilling's title is the case's innstilling title ("Innstilling fra
    # næringskomiteen om …"); a Dokument 8/12's is the case title.
    title = a.title or case.get("innstillingstekst" if innst else "tittel", "")
    # The case list marks a withdrawn proposal in its title: "… (Trukket)".
    if not a.title and re.search(r"\s*\(Trukket\)\s*$", title):
        title = re.sub(r"\s*\(Trukket\)\s*$", "", title)
        notes.append("NOTE: the case is marked \"(Trukket)\": the proposal was withdrawn. Tell the user.")
    if not title:
        raise SystemExit(f"no title for {cite}: the case API gives none. Read it from the "
                         "document's first page and pass --title \"…\".")
    if not a.title and case and not any(
            (parse_ref(p.strip()) or {}).get("id") == r["id"] for p in case["henvisning"].split(",")):
        notes.append(f"CHECK: case {sakid} does not list {cite}; check the title against the "
                     "document's first page (--title to correct).")
    date = a.date
    if not date:
        text, _ = doc_text(r, url, page, meta)
        date = nb.signed_date(text)
    if not date:
        raise SystemExit(f"no signed date found in {cite} (the committee's \"Oslo, i …komiteen, "
                         "den …\" line or the proposers' dated line). Read it from the end of the "
                         "document and pass --date YYYY-MM-DD.")
    sponsor = case.get("komite") if innst else None
    item = nb.bill_item(cite, title, date, url=url, sponsor=sponsor or None)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = nb.file_base(cite)
    pdf_url = meta["pdfs"][0] if meta["pdfs"] else None
    pdf_name = None
    missing = "stortinget.no has no PDF of this document (common for 1993-1999)"
    if pdf_url:
        data = fetch(pdf_url, binary=True)
        if data.startswith(b"%PDF"):
            pdf_name = base + ".pdf"
            (out / pdf_name).write_bytes(data)
            print(f"[pdf] {out / pdf_name}  ({len(data) // 1024} KB, from {pdf_url})")
        else:
            missing = f"{pdf_url} did not return a PDF"
    print(f"# {nb.citation(fields)} – {item['title']}")
    for k in ("code", "billNumber", "legislativeBody", "session", "date", "url"):
        if item.get(k):
            print(f"{k}: {item[k]}")
    print(f"sponsor: {sponsor}" if sponsor else "sponsor: (none)" + (
        "" if innst else ": the proposers are named in the title, as in the group library"))
    zotero_rdf.write_zotero_files(item, out, base, pdf_filename=pdf_name, missing_reason=missing,
                                  item_id=base.lower(), pdf_url=pdf_url)
    for n in notes:
        print(n)
    return 0


def cmd_pdf(a):
    r, url, page = find_doc(a.ref)
    meta = page_meta(page, r["id"])
    print(json.dumps({"id": r["id"], "title": meta["title"], "url": url, "pdfs": meta["pdfs"]},
                     ensure_ascii=False, indent=2))
    return 0


def _x(rec, tag):
    m = re.search(rf"<{tag}(?: [^>]*)?>([^<]*)</{tag}>", rec)
    return html.unescape(m[1]) if m else ""


def cmd_sak(a):
    ref = a.ref.strip()
    g = None if ref.isdigit() or parse_ref(ref) else gov_doc(ref)
    if ref.isdigit():
        sakid = ref
    elif g:
        cases = find_cases_by_doc(g)
        if not cases:
            not_here(f"no Storting case found that names {ref} (an NOU is not sent to the "
                     f"Storting). regjeringen.no: {gov_link_text(g)}")
        if len(cases) > 1:
            print(f"{ref} went to {len(cases)} Storting cases. Run sak <id> for one:")
            for cid, title in cases:
                print(f"  {cid:8} {title}  ({PUB}Saker/Sak/?p={cid})")
            print(f"regjeringen.no: {gov_link_text(g)}")
            return 0
        sakid = cases[0][0]
    else:
        r, _, page = find_doc(ref)
        sakid, note = case_of(r, page_meta(page)["sak"])
        if note:
            print(note)
        if not sakid:
            raise SystemExit("no case found: the document's page links to none, and no case "
                             "in the case list names it")
    try:
        x = fetch(f"{API}sak?sakid={sakid}")
    except (NotFound, RuntimeError):
        print(f"The case API failed for {sakid}; the case page is "
              f"{PUB}Saker/Sak/?p={sakid}")
        return 1
    top = re.sub(r"<(publikasjon_referanse_liste|sak_opphav|saksgang|emne_liste|"
                 r"sak_relasjon_liste)>.*?</\1>", "", x, flags=re.S)
    print(f"# {_x(top, 'korttittel')}")
    print(f"sak: {sakid}  ({PUB}Saker/Sak/?p={sakid})")
    for lab, tag in (("tittel", "tittel"), ("innstilling", "innstillingstekst"),
                     ("henvisning", "henvisning"), ("sesjon", "sak_sesjon"),
                     ("dokumentgruppe", "dokumentgruppe"), ("status", "status"),
                     ("ferdigbehandlet", "ferdigbehandlet"), ("vedtak i korthet", "kortvedtak")):
        v = _x(top, tag)
        if v:
            print(f"{lab}: {v}")
    kom = re.search(r"<komite>.*?<navn>([^<]*)</navn>", x, re.S)
    if kom:
        print(f"komité: {html.unescape(kom[1])}")
    emner = re.findall(r"<emne>.*?<navn>([^<]*)</navn>", x, re.S)
    if emner:
        print("emner: " + ", ".join(sorted(set(html.unescape(e) for e in emner))))
    # Proposers: name and party only (the API also carries dates of birth).
    reps = re.findall(r"<representant>(.*?)</representant>", (re.search(r"<sak_opphav>(.*?)</sak_opphav>", x, re.S) or [None, ""])[1], re.S)
    if reps:
        names = [f"{_x(p, 'fornavn')} {_x(p, 'etternavn')} ({(re.search(r'<parti>.*?<id>([^<]*)', p, re.S) or [None, '?'])[1]})" for p in reps]
        print("forslagstillere: " + ", ".join(names))
    print("\ndokumenter:")
    for rec in re.findall(r"<publikasjon_referanse>(.*?)</publikasjon_referanse>", x, re.S):
        u = _x(rec, "lenke_url")
        u = ("https:" + u) if u.startswith("//") else u
        if "regjeringen.no" in u:
            u = u.replace("http://", "https://")
        note = "  (regjeringen.no: not fetched by this skill)" if "regjeringen.no" in u else ""
        print(f"  {_x(rec, 'type'):13} {_x(rec, 'lenke_tekst')}  {u}{note}")
    return 0


def cmd_list(a):
    sess = encode_session(a.session)
    if not sess:
        raise SystemExit("session like 2024-2025")
    items = api_list(a.type, sess)
    if a.grep:
        rx = re.compile(a.grep, re.I)
        items = [p for p in items if rx.search(p["title"]) or rx.search(p["id"])]
    for p in items[: a.limit]:
        fm = "+".join(p["formats"]) or ("PDF" if p["pdfs"] else "web")
        print(f"{p['id']:24} {p['date']:10} {fm:9} {p['title']}")
    if len(items) > a.limit:
        print(f"… {len(items) - a.limit} more (--limit)")
    if not items and a.grep:
        print(f"nothing matched {a.grep!r}: titles here are citations only "
              "(Innst. 106 L (2024–2025)), so match a number or id, not a subject")
    elif not items:
        print("nothing listed (the API covers 1993-94 onwards, fully from 1999-2000)")
    return 0


def cmd_vedtak(a):
    sess = encode_session(a.session)
    if not sess:
        raise SystemExit("session like 2024-2025")
    x = fetch(f"{API}stortingsvedtak?sesjonid={long_session(sess)}")
    recs = re.findall(r"<stortingsvedtak>(.*?)</stortingsvedtak>", x, re.S)
    shown = 0
    seen = set()
    for rec in recs:
        vid = _x(rec, "id")
        if vid in seen:  # the API repeats some records (1999-2000)
            continue
        seen.add(vid)
        if a.sak and _x(rec, "sak_id") != a.sak:
            continue
        if a.number and _x(rec, "stortingsvedtak_nummer") != str(a.number):
            continue
        typ = re.search(r"<stortingsvedtak_type>.*?<id>([^<]*)</id>.*?<navn>([^<]*)</navn>", rec, re.S)
        if a.type and not (typ and a.type.lower() in (typ[1] + " " + typ[2]).lower()):
            continue
        raw = _x(rec, "stortingsvedtak_tekst")
        body = html_to_text(f'<div class="bigdoc-content">{raw}</div>') if "<" in raw \
            else re.sub(r"\s+", " ", html.unescape(raw)).strip()
        if a.grep and not re.search(a.grep, body + " " + _x(rec, "stortingsvedtak_tittel"), re.I):
            continue
        shown += 1
        print(f"## Vedtak nr. {_x(rec, 'stortingsvedtak_nummer')} ({_x(rec, 'stortingsvedtak_dato_tid')[:10]})"
              f" — {typ[2] if typ else 'uten type'}")
        print(f"sak: {_x(rec, 'sak_id')}  tittel: {_x(rec, 'stortingsvedtak_tittel')}")
        print(body)
        print()
        if shown >= a.limit:
            print(f"(stopped at --limit {a.limit})")
            break
    if not shown:
        print("no decision matched. Stortingsvedtak are in the API from 1999-2000 and "
              "are listed by the session in which they were made. A law case ends in a "
              "Lovvedtak instead (`sak` shows it).")
    return 0


def _meetings(sess, chamber="s"):
    """The chamber's meetings in a session: [(date, id, pdf)] sorted by date."""
    out = []
    for p in api_list("referat", sess):
        pid = p["id"]
        if chamber == "s" and not (pid.startswith("refs-") or re.fullmatch(r"s\d{6}", pid)):
            continue
        if chamber in "ol" and not re.fullmatch(rf"{chamber}\d{{6}}", pid):
            continue
        out.append((p["date"], pid, p["pdfs"][0] if p["pdfs"] else ""))
    return sorted(out)


def _meeting_url(pid, sess):
    if pid.startswith("refs-"):
        return f"{PUB}Publikasjoner/Referater/Stortinget/{long_session(sess)}/{pid}/"
    return web_url({"id": pid, "kind": "ref-old", "session": sess})


def cmd_debate(a):
    ref = a.ref.strip()
    chamber = (a.chamber or "s")[0].lower()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", ref)
    if m:
        d = date(int(m[1]), int(m[2]), int(m[3]))
        sess = session_of_date(d)
        hits = [x for x in _meetings(sess, chamber) if x[0] == ref]
        if not hits:
            raise SystemExit(f"no {CHAMBERS[chamber]} meeting listed on {ref}")
        pid = hits[0][1]
    else:
        pid = ref.lower()
        sess = (re.search(r"-(\d{6})", pid) or [None, None])[1] or _old_meeting_session(pid)
    url = _meeting_url(pid, sess)
    page = fetch(url + "?all=true")
    meta = page_meta(page, pid)
    head = [f"# {meta['title']}", f"id: {pid}", f"url: {url}"]
    if meta["pdfs"]:
        head.append("pdf: " + meta["pdfs"][0])
    text = html_to_text(page)
    if len(text) < 300:
        # Older meetings: one page per agenda item.
        base = urllib.parse.urlparse(url).path
        items, agenda = [], []
        links = list(re.finditer(r'<a [^>]*href="(' + re.escape(base) + r'[^"#?]+/)"[^>]*>(.*?)</a>',
                                 page, re.S))
        for k, m in enumerate(links):
            h = m[1]
            if h in items:
                continue
            items.append(h)
            # The agenda prints each item's title after its link.
            # (the last link's own text only: after it come the page footer)
            end = links[k + 1].start() if k + 1 < len(links) else m.end()
            seg = re.sub(r"<[^>]+>", " ", page[m.start():end])
            seg = re.sub(r"\s+", " ", html.unescape(seg)).strip()
            agenda.append(f"  {h.rstrip('/').rsplit('/', 1)[1]}: {seg[:400]}")
        if a.agenda:
            print("\n".join(head + ["agenda:"] + agenda))
            return 0
        parts = []
        for h in items:
            # --item 3 also takes 3k: "k" is the item's continuation in a
            # later (evening) meeting ("videre behandling av sak nr. 3").
            name = h.rstrip("/").rsplit("/", 1)[1]
            if a.item and name not in (a.item, a.item + "k"):
                continue
            t = item_page_text(fetch(WEB + h))
            if t.strip():
                parts.append(f"## [{h.rstrip('/').rsplit('/', 1)[1]}]\n\n{t}")
        text = "\n\n".join(parts)
        head += ["agenda:"] + agenda
    deliver(text, pid, a.out, a.full, "\n".join(head))
    return 0


def cmd_stid(a):
    """Find the Storting meeting that holds a Stortingstidende page and print it."""
    sess = encode_session(a.session)
    if not sess:
        raise SystemExit("session like 2024-2025")
    want = page_range(a.page)
    meets = [m for m in _meetings(sess, "s") if m[2]]
    if not meets:
        raise SystemExit("no Storting meeting PDFs listed for that session")
    years = _years(sess)
    cache = {}

    def span(k):
        if k not in cache:
            pages = pdf_pages(fetch(meets[k][2], binary=True))
            off, _ = printed_numbers(pages, years)
            cache[k] = (pages, off)
        pages, off = cache[k]
        if off is None:
            return pages, None, None
        # A meeting PDF can end with a blank page: the span ends at the last
        # page with text, or the blank would claim the next meeting's page.
        last_text = max((i for i, t in enumerate(pages) if t.strip()), default=0)
        return pages, off, last_text + off

    # Estimate search: the first probe is the middle meeting (the last one
    # is often the session's largest PDF); after each probe, pages per
    # meeting so far gives the next guess. Falls back to halving.
    lo, hi = 0, len(meets) - 1

    rate = None
    tried = 0
    while lo <= hi and tried < 14:
        mid = (lo + hi) // 2
        if rate:
            guess = int((want[0] - 1) / rate)
            if lo <= guess <= hi and guess not in cache:
                mid = guess
        tried += 1
        pages, first, last = span(mid)
        if first is None:
            # an unreadable meeting PDF: drop it from the range
            if mid == hi:
                hi -= 1
            else:
                lo = mid + 1
            continue
        rate = last / (mid + 1)
        if want[0] < first:
            hi = mid - 1
        elif want[0] > last:
            lo = mid + 1
        else:
            hits = [(i, t) for i, t in enumerate(pages) if want[0] <= i + first <= want[1]]
            out = [f"[s. {i + first}]\n{t.strip()}" for i, t in hits]
            d, pid, pdf = meets[mid]
            # The running head (top or, in older PDFs, bottom of the page)
            # names the date and the agenda item: the edge line that holds
            # the page number.
            heads = []
            if hits:
                i0, t0 = hits[0]
                lines = [ln.strip() for ln in t0.splitlines() if ln.strip()]
                n = str(i0 + first)
                # A long title at the top wraps onto the next line: take it
                # too. Older PDFs print a one-line head at the bottom.
                for j in list(range(min(3, len(lines)))) + list(range(max(0, len(lines) - 3), len(lines))):
                    if n in lines[j]:
                        heads = lines[j:j + 2] if j < 3 else [lines[j]]
                        break
            print(f"# Stortingstidende {long_session(sess)} s. {a.page}")
            print(f"meeting: {d} ({pid})  pages {first}-{last}")
            if heads:
                print("running head: " + " ".join(heads))
            print(f"url: {_meeting_url(pid, sess)}")
            print(f"pdf: {pdf}")
            print()
            print("\n\n".join(out))
            return 0
    raise SystemExit(f"page {a.page} not found in the {long_session(sess)} meeting PDFs "
                     f"(searched {tried})")


# ---------------------------------------------------------------- questions
#
# Written questions (Dokument 15), interpellations and question time. One
# page serves all three: …/Skriftlig-sporsmal/?qnid=<id> (the open data's
# <id>) or ?qid=<legacy_id>. Mixing the two ids silently gives another
# question (probe 2026-11-30), so every answer is checked against the
# number asked for.

# kind -> (API list, search facet)
QKINDS = {
    "skriftlig": ("skriftligesporsmal", "skriftligespoersmaal"),
    "interpellasjon": ("interpellasjoner", "interpellasjoner"),
    "sporretime": ("sporretimesporsmal", "spoerretimespoersmaal"),
}
QPAGE = PUB + "Sporsmal/Skriftlige-sporsmal-og-svar/Skriftlig-sporsmal/"
DOK15_INDEX = PUB + "Sporsmal/Skriftlige-sporsmal-og-svar/pdf-av-skriftlige-sporsmal-og-svar/"
SEARCH = WEB + "/no/sok/"
FACETS = {"skriftlige": "skriftligespoersmaal", "interpellasjoner": "interpellasjoner",
          "muntlige": "muntligespoersmaal", "sporretime": "spoerretimespoersmaal",
          "alle": "allespoersmaal"}


def parse_question(ref):
    """A question citation or URL -> dict(kind, num, session[, nid|qid]); None.
    "Dokument 15:N" is written question N (the web page's title, "Dokument
    nr. 15:2815 (2025-2026)")."""
    s = _norm(ref)
    m = re.search(r"Skriftlig-sporsmal/?\?(qn?id)=(\d+)", s, re.I)
    if m:
        key = "nid" if m[1].lower() == "qnid" else "qid"
        return {"kind": None, "num": None, "session": None, key: m[2]}
    pats = [
        (r"Dok(?:ument)?\.?\s*(?:nr\.?\s*)?15\s*:\s*(\d+)\s*\(([^)]+)\)", "skriftlig"),
        (r"Skriftlig(?:e)?\s+spørsmål\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", "skriftlig"),
        (r"Interpellasjon\s*(?:nr\.?\s*)?(\d+)\s*\(([^)]+)\)", "interpellasjon"),
    ]
    for pat, kind in pats:
        m = re.match(pat, s, re.I)
        if m:
            sess = encode_session(m[2])
            if sess:
                return {"kind": kind, "num": int(m[1]), "session": sess}
    return None


def _field(rec, tag, indent):
    """A field at the record's own level (nested people carry <id> too)."""
    m = re.search(rf"\n{' ' * indent}<{tag}>([^<]*)</{tag}>", rec)
    return html.unescape(m[1]) if m else ""


def question_id(q):
    """Number + session -> the open data's id, from the session's list
    (written questions: 2-11 MB, from 1999-2000)."""
    try:
        x = fetch(f"{API}{QKINDS[q['kind']][0]}?sesjonid={long_session(q['session'])}")
    except (NotFound, RuntimeError):  # HTTP 400 for sessions before 1999-2000
        return None
    for rec in x.split("<sporsmal>")[1:]:
        if _field(rec, "sporsmal_nummer", 6) == str(q["num"]):
            return _field(rec, "id", 6)
    return None


def _prop(page, key):
    m = re.search(r'"%s":("(?:[^"\\]|\\.)*"|null)' % key, page)
    return (json.loads(m[1]) or "") if m else ""


def _field_text(s):
    """A question page's text field (HTML with <br> between paragraphs)."""
    s = re.sub(r"<br\s*/?>", "</p><p>", s, flags=re.I)
    c = _Conv()
    c.feed(f'<div class="bigdoc-content"><p>{s}</p></div>')
    c.close()
    return c.text()


def dok15_volumes(sess):
    """The printed Dokument 15 volumes of a session (1996-97 to 2023-24):
    [(volume, first, last, pdf url)]."""
    idx = fetch(DOK15_INDEX)
    m = re.search(r"(/no/Saker-og-publikasjoner/Publikasjoner/Dokumentserien/%s/dok15-\d+/?)"
                  % long_session(sess), idx, re.I)
    if not m:
        return []
    page = fetch(urllib.parse.urljoin(WEB, m[1]))
    out = []
    for href, label in re.findall(r'<a[^>]*href="([^"]*\.pdf)"[^>]*>(.*?)</a>', page, re.S):
        t = html.unescape(re.sub(r"<[^>]+>|\s+", " ", label))
        v = re.search(r"15\s*:\s*(\d+)", t)
        r = re.search(r"Spørsmål\s*nr\.?\s*(\d+)\s*[-–]\s*(\d+)", t)
        if v and r:
            out.append((int(v[1]), int(r[1]), int(r[2]), urllib.parse.urljoin(WEB, href)))
        elif re.search(r"Dokument\s*nr\.?\s*15\s*\(", t):
            # 1999-2000 to about 2008-09: one combined PDF ("samlet"),
            # volume 0 here, all questions.
            out.append((0, 1, 10 ** 6, urllib.parse.urljoin(WEB, href)))
    return out


def volume_link(q):
    """A question missing from the open data (1996-1999; 2004-2005 nos.
    994-1238): the printed Dokument 15 volume that holds it, as a link
    (maintainer, 2026-11-30: link only, no PDF text or pages)."""
    try:
        vols = dok15_volumes(q["session"])
    except (NotFound, RuntimeError):
        vols = []
    hit = [v for v in vols if v[1] <= q["num"] <= v[2]]
    if not hit:
        return None
    v, lo, hi, pdf = hit[0]
    name = f"Dokument nr. 15:{v}" if v else "Dokument nr. 15"
    return f"{name} ({long_session(q['session'])}): {pdf}"



ORAL_PLACEHOLDER = "Svaret er ennå ikke tilgjengelig"


def cmd_question(q, a):
    if a.page:
        not_here("questions have no page numbers on stortinget.no: cite them by number "
                 "(Dokument nr. 15:N (session)).")
    if q.get("qid"):
        url = f"{QPAGE}?qid={q['qid']}"
    else:
        nid = q.get("nid") or question_id(q)
        if not nid:
            sess = long_session(q["session"])
            if q["session"] < "199900":
                why = "stortinget.no's question pages start in 1999-2000"
            elif q["session"] == "200405" and 994 <= q["num"] <= 1238:
                why = "stortinget.no's question pages lack 2004-2005 nos. 994-1238"
            else:
                why = "check the number and session"
            msg = f"no {q['kind']} question nr. {q['num']} in {sess} on stortinget.no ({why})."
            link = volume_link(q) if q["kind"] == "skriftlig" else None
            if link:
                # Checked 2026-12-01: the 1996-97 and 1997-98 volumes have no
                # text layer; from 1998-99 they have one.
                kind = ("a scanned PDF, no text layer" if q["session"] < "199899"
                        else "a PDF with text")
                not_here(msg + f" It is in the printed volume {link} ({kind}): give the user "
                         "the link.")
            raise SystemExit(msg)
        url = f"{QPAGE}?qnid={nid}"
    page = fetch(url)
    doc = _prop(page, "presentationDocumentTitleText")
    if q["num"] is not None:
        want = rf"(?:[:\s]){q['num']}\s*\({long_session(q['session'])}\)"
        if not re.search(want, _norm(doc)):
            raise SystemExit(f"stortinget.no returned {doc or 'another page'!r} for question "
                             f"{q['num']} ({long_session(q['session'])}); not used.")
    title = _prop(page, "presentationTitleText")
    if not title:
        raise SystemExit(f"no question at {url}")
    nid = q.get("nid") or (re.search(r"qnid=(\d+)", page) or [None, None])[1]
    head = [f"# {title}", f"citation: {doc}" if doc else None, f"url: {url}",
            _prop(page, "presentationSentText") or None,
            _prop(page, "presentationAnsweredText") or None]
    oral = False
    if not doc.startswith("Dokument") and nid:
        # Oral questions and interpellations: the answer is in the referat.
        try:
            x = fetch(f"{API}enkeltsporsmal?NSporsmalId={nid}")
            day = _field(x, "besvart_dato", 2)[:10]
            item = _field(x, "dagsorden_saknummer", 2)
            if day:
                oral = True
                where = f", agenda item {item}" if item and item != "-1" else ""
                head.append(f"answer: given orally in the Storting meeting on {day}{where}: read it "
                            f"with `debate {day}`" + (f" (older meetings: --item {item})" if where else ""))
        except (NotFound, RuntimeError):
            pass
    parts = []
    for label, key in (("Spørsmål", "presentationQuestionText"),
                       ("Begrunnelse", "presentationQuestionReasonText"),
                       ("Svar", "presentationAnswerText")):
        t = _field_text(_prop(page, key))
        if t and oral and label == "Svar" and t.strip() == ORAL_PLACEHOLDER:
            # An answered interpellation's page still shows this; printed as
            # the answer it reads as "unanswered" (test run, 2026-11-30).
            head.append(f"(the page's Svar field says only «{ORAL_PLACEHOLDER}»: left out, "
                        "since the answer was given orally)")
            continue
        if t:
            parts.append(f"## {label}\n\n{t}")
    for key in sorted(set(re.findall(r'"(presentation\w*Additional\w*Text|presentationAdditional\w*)"',
                                     page))):
        t = _field_text(_prop(page, key))
        if t:
            parts.append(f"## Tilleggssvar\n\n{t}")
    name = re.sub(r"\W+", "-", doc or f"sporsmal-{nid}").strip("-").lower()
    deliver("\n\n".join(parts), name, a.out, a.full, "\n".join(h for h in head if h))
    return 0


def _search_props(page):
    """The search page's props object (pagination and hits)."""
    dec = json.JSONDecoder()
    i = page.find('"pagination":')
    j = page.rfind("{", 0, i)
    while j > 0:
        try:
            obj, _ = dec.raw_decode(page[j:])
            if isinstance(obj, dict) and "hits" in obj:
                return obj
        except ValueError:
            pass
        j = page.rfind("{", 0, j)
    return None


# The search page's own "Sortering" menu: Beste treff, Nyeste, Eldste.
SORTS = {"relevance": "relevance", "newest": "datedesc", "oldest": "dateasc"}


def cmd_sporsmal(a):
    """Search questions as stortinget.no's own search does (/no/sok/ with the
    question facet)."""
    q = {"query": a.query, "spoersmaal": FACETS[a.type], "page": a.page}
    if a.from_session:
        q["frasesjon"] = long_session(encode_session(a.from_session))
    if a.to_session:
        q["tilsesjon"] = long_session(encode_session(a.to_session))
    if a.sort != "relevance":
        q["sort"] = SORTS[a.sort]
    url = SEARCH + "?" + urllib.parse.urlencode(q)
    o = _search_props(fetch(url))
    if not o:
        raise SystemExit(f"no search results could be read from {url}")
    pg = o.get("pagination") or {}
    print(f"search: {url}")
    print(f"hits: {pg.get('totalItems', '?')}  page {pg.get('currentPage', '?')} of "
          f"{pg.get('totalPages', '?')} (20 per page; --page N for more)")
    for h in o["hits"]:
        t = (h.get("cardHeaderProps") or {}).get("title") or {}
        meta = {}
        for ll in (h.get("cardMetaLinks") or {}).get("linkLists", []):
            meta[ll.get("label")] = "; ".join(x.get("text", "") for x in ll.get("metadataLinks", []))
        snip = html.unescape(re.sub(r"<[^>]+>", "", (h.get("cardTextProps") or {}).get("text", "")))
        print()
        print(f"{meta.get('Nummer', '')}  {t.get('text', '')}")
        print(f"  {t.get('href', '')}")
        if meta.get("Status"):
            print(f"  {meta['Status']}")
        if snip:
            print("  " + re.sub(r"\s+", " ", snip).strip()[:300])
    return 0


def main(argv=None):
    if hasattr(signal, "SIGPIPE"):
        # `… | head` ends quietly, without a BrokenPipeError traceback.
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("resolve")
    sp.add_argument("ref")
    for name in ("get", "pdf", "sak"):
        sp = sub.add_parser(name)
        sp.add_argument("ref")
        if name == "get":
            sp.add_argument("--page", help="printed page(s) from the PDF: 4 or 4-6")
            sp.add_argument("--out", help="folder for long texts (default: current folder)")
            sp.add_argument("--full", action="store_true", help="print long texts too")
    sp = sub.add_parser("sporsmal", help="search questions as stortinget.no's search does")
    sp.add_argument("query")
    sp.add_argument("--type", choices=sorted(FACETS), default="skriftlige")
    sp.add_argument("--from-session")
    sp.add_argument("--to-session")
    sp.add_argument("--sort", choices=["relevance", "newest", "oldest"], default="relevance",
                    help="the site's own order: best hits (default), newest or oldest first")
    sp.add_argument("--page", type=int, default=1)
    sp = sub.add_parser("list")
    sp.add_argument("type", choices=["innstilling", "referat", "dok8", "dok12", "dokumentserie",
                                     "lovvedtak", "innberetning"])
    sp.add_argument("--session", required=True)
    sp.add_argument("--grep")
    sp.add_argument("--limit", type=int, default=50)
    sp = sub.add_parser("vedtak")
    sp.add_argument("--session", required=True)
    sp.add_argument("--sak")
    sp.add_argument("--number", type=int)
    sp.add_argument("--grep")
    sp.add_argument("--type", help="ANMOD, Budsjett, Grunnlov … (part of id or name)")
    sp.add_argument("--limit", type=int, default=30)
    sp = sub.add_parser("debate")
    sp.add_argument("ref", help="meeting date YYYY-MM-DD, or id (refs-202425-05-15, s051212)")
    sp.add_argument("--chamber", choices=["stortinget", "odelstinget", "lagtinget"])
    sp.add_argument("--item", help="older meetings: only this agenda item (1, 3k, voteringer …)")
    sp.add_argument("--agenda", action="store_true",
                    help="older meetings: list the agenda items with titles, fetch nothing more")
    sp.add_argument("--out")
    sp.add_argument("--full", action="store_true")
    sp = sub.add_parser("stid")
    sp.add_argument("--session", required=True)
    sp.add_argument("--page", required=True)
    sp = sub.add_parser("zotero", help="a Zotero item (.rdf, .zotero.json) and the PDF")
    sp.add_argument("ref")
    sp.add_argument("--out", required=True, help="folder to save into")
    sp.add_argument("--title", help="the title, when the case API gives none or the wrong one")
    sp.add_argument("--date", help="YYYY-MM-DD, when no signed date is found in the text")
    a = p.parse_args(argv)
    return {"resolve": cmd_resolve, "get": cmd_get, "pdf": cmd_pdf, "sak": cmd_sak,
            "list": cmd_list, "vedtak": cmd_vedtak, "debate": cmd_debate,
            "stid": cmd_stid, "sporsmal": cmd_sporsmal, "zotero": cmd_zotero}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
