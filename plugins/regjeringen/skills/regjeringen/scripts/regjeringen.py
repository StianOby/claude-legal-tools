#!/usr/bin/env python3
"""regjeringen — the government's documents from www.regjeringen.no.

Propositions (Prop. L/S/LS, Ot.prp., St.prp.), white papers (Meld. St.,
St.meld.), NOUs and rundskriv: metadata, the reading view's text by chapter
or section, printed pages from the PDF, the PDF itself, and the site's own
search. Design notes: docs/regjeringen.md in the repo.

Runs on the LOCAL ROUTE only (device_bash, the user's own connection):
regjeringen.no answers Anthropic's cloud with a Cloudflare challenge on
every path (tested 2026-12-01). A challenge is reported as exit 6.

Not for crawling or mass lookup (maintainer, 2026-12-01): every command
serves one research question. No command takes a list or range of
documents; a run stops after MAX_REQUESTS requests to the site; search
pages beyond MAX_SEARCH_PAGE are refused; requests keep a 1 s gap.

Commands:
  doc REF                 metadata, files, Storting link, table of contents
  text REF --ch N | --section 3.1 | --all   the reading view as text
  pages REF 33-35         printed pages from the PDF, with [s. N] markers
  pdf REF --out DIR       save the PDF (or --pages A-B of it)
  search TEXT [--type prop|meld|nou|rundskriv|horing|all] [--page N] [--newest]
  responses HEARING [--name NAME] [--page N]   a hearing's published
                          responses; --name reads one response
  zotero REF --out DIR    a Zotero bill item (.rdf, .zotero.json) and the PDF

REF: a citation (Prop. 171 L (2012–2013), Meld. St. 1 (2024–2025),
NOU 2023: 1, Ot.prp. nr. 3 (1998–99), St.meld. nr. 42 (1999–2000),
rundskriv G-05/2025), a hearing's case number (høring 17/4200, the
ministry's "Vår ref."), a regjeringen.no URL, or an /id/ link.

Exit codes: 0 ok; 1 network or parse failure; 2 not found / not on
regjeringen.no; 3 ambiguous (candidates listed); 4 request cap reached;
6 blocked by Cloudflare (not on the local route).
"""

from __future__ import annotations

import argparse
import html
import io
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from source_text import (clean_controls, EM, EM_END, SPACES, STRONG, STRONG_END, emphasis,
                         finish, list_label, ol_kind, ol_start, plain,
                         superscript)

VERSION = "0.3.14"
UA = "regjeringen-skill/0.3.14 (+https://github.com/StianOby/claude-legal-tools)"
BASE = "https://www.regjeringen.no"
SCRIPTS = Path(__file__).resolve().parent
CONSTRAINTS = SCRIPTS / "requirements.txt"

GAP = 1.0               # seconds between requests to the site
MAX_REQUESTS = 60       # per run: one long document read in full, plus lookups
MAX_SEARCH_PAGE = 5     # result pages one search may reach (20 or 50 hits each)
INLINE_LIMIT = 40000    # longer text goes to a file; the outline is printed

LISTS = {
    "prop": "/no/dokument/prop/id1753/",        # Prop., Ot.prp., St.prp.
    "meld": "/no/dokument/meldst/id1754/",      # Meld. St., St.meld.
    "nou": "/no/dokument/nou-ar/id1767/",
    "rundskriv": "/no/dokument/lover_regler/rundskriv/id1762/",
    "horing": "/no/dokument/hoyringar/id1763/",  # høringer (DC.Type "Horing")
    "all": "/no/sok/id86008/",
}
RESPONSES_PER_PAGE = 100    # the site's own page size for a hearing's responses
MAX_ATTACHMENTS = 3         # files read for one response

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass


class NotFound(Exception):
    pass


# ---------------------------------------------------------------- fetching

_state = {"last": 0.0, "count": 0}


def fetch(url, binary=False, tries=3):
    """GET with the honest UA, a 1 s gap and the per-run cap. Returns
    (body, final URL): /id/ links redirect to the document page."""
    if not url.startswith("http"):
        url = BASE + url
    if _state["count"] >= MAX_REQUESTS:
        sys.stderr.write(
            f"STOPPED: this run reached its cap of {MAX_REQUESTS} requests to regjeringen.no. "
            "The skill is for research lookups, not for crawling or mass download: narrow the "
            "request (one chapter or section, one document).\n")
        raise SystemExit(4)
    last = None
    for i in range(tries):
        wait = _state["last"] + GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _state["last"] = time.time()
        _state["count"] += 1
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data, final = r.read(), r.geturl()
            return (data if binary else data.decode("utf-8", "replace")), final
        except urllib.error.HTTPError as e:
            body = e.read()[:20000]
            if e.code in (403, 503) and (e.headers.get("cf-mitigated") or b"Just a moment" in body):
                sys.stderr.write(
                    f"BLOCKED: regjeringen.no answered with a Cloudflare challenge ({e.code}). "
                    "This happens from Anthropic's cloud: run the script in the local shell "
                    "(device_bash, the local route), never in the cloud Bash.\n")
                raise SystemExit(6)
            if e.code == 404:
                raise NotFound(url)
            last = e
            if e.code < 500 and e.code != 429:
                break
        except Exception as e:  # network hiccup
            last = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def abs_url(href):
    return urllib.parse.urljoin(BASE + "/", html.unescape(href))


def strip_tags(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).translate(SPACES)
    return re.sub(r"\s+", " ", s).strip()


def norm_dash(s):
    return re.sub(r"\s*[‐‑‒–—-]\s*", "-", s)


# ---------------------------------------------------------------- citations

def encode_session(text):
    """'2012–2013', '(1998-99)', '1999/2000' -> '20122013'."""
    m = re.search(r"(1[89]\d\d|20\d\d)\s*[-–/]\s*(\d{2,4})", text)
    if not m:
        return None
    y = int(m[1])
    y2 = m[2]
    y2 = int(y2) if len(y2) == 4 else int(str(y)[:4 - len(y2)] + y2)
    if y2 < y and len(m[2]) == 2:  # 1999-00
        y2 += 100
    if y2 != y + 1:
        return None
    return f"{y}{y + 1}"


def gov_ref(ref):
    """A government document citation -> dict(cite, link) or dict(cite,
    budget) for the documents published one per ministry. The /id/ scheme:
    <TYPE><session><number, 4 digits>000DDDEPIS; for number 1 the three
    digits after the number are a sub-code (Prop. 1 LS: LS0; Prop. 1 S and
    St.prp. nr. 1: the ministry), docs/regjeringen.md."""
    s = re.sub(r"\s+", " ", ref.strip())
    # The session's parentheses are often left out: "Prop 171 L 2012-2013",
    # "Ot.prp. nr. 3 for 1998-99".
    s = re.sub(r"(?i)\s+(?:for\s+)?(\d{4}\s*[-–/]\s*\d{2,4})$", r" (\1)", s)
    # A page or section after the citation is not part of it.
    pin = re.fullmatch(r"(?i)((?:[^()]*\([^)]*\))|NOU\s*\d{4}\s*(?::|\s|,?\s*nr\.?)\s*\d+(?:\s*(?:bind\s*)?[AB])?)\s*,?\s*"
                       r"((?:på\s+)?(?:s\.|side|punkt|pkt\.?|kap\.?|kapittel)\s*\d.*)", s)
    if pin:
        s = pin[1].strip()
        sys.stderr.write(f"[ref] {pin[2]!r} is not part of the citation and is not used here: pages REF N, or text REF --section N\n")
    pats = [
        (r"Prop\.?\s*(\d+)\s*(LS|L|S)?\s*\(([^)]+)\)", "PRP", "Prop. {n}{l} ({s})"),
        (r"Ot\.?\s*prp\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "OTP", "Ot.prp. nr. {n} ({s})"),
        (r"St\.?\s*prp\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STP", "St.prp. nr. {n} ({s})"),
        (r"Meld\.?\s*St\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STM", "Meld. St. {n} ({s})"),
        (r"St\.?\s*meld\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "STM", "St.meld. nr. {n} ({s})"),
        (r"Ot\.?\s*meld\.?\s*(?:nr\.?\s*)?(\d+)()\s*\(([^)]+)\)", "OTM", "Ot.meld. nr. {n} ({s})"),
    ]
    for pat, code, form in pats:
        m = re.fullmatch(pat, s, re.I)
        if not m:
            continue
        sess = encode_session(m[3])
        if not sess:
            return None
        n, letter = int(m[1]), (m[2] or "").upper()
        y = int(sess[:4])
        cite = form.format(n=n, l=" " + letter if letter else "", s=f"{y}–{y + 1}")
        if n == 1 and ((code == "PRP" and letter in ("", "S")) or code == "STP"):
            pre = f"Prop. 1 S ({y}–{y + 1})" if code == "PRP" else f"St.prp. nr. 1 ({y}-{y + 1})"
            return {"cite": cite, "budget": pre, "list": "prop"}
        sub = "LS0" if (n == 1 and letter == "LS") else "000"
        return {"cite": cite, "link": f"{BASE}/id/{code}{sess}{n:04d}{sub}DDDEPIS"}
    m = re.fullmatch(r"NOU\s*(\d{4})\s*(?::|\s|,?\s*nr\.?)\s*(\d+)(?:\s*(?:bind\s*)?([AB]))?", s, re.I)
    if m:
        y, n = int(m[1]), int(m[2])
        if m[3]:
            sys.stderr.write(f"[ref] volume {m[3].upper()}: both volumes are on one page of regjeringen.no; doc REF lists the PDFs, and --file N picks one\n")
        return {"cite": f"NOU {y}: {n}", "link": f"{BASE}/id/NOU{y}{y}{n:04d}000DDDEPIS"}
    return None


_RS = re.compile(r"(?<![A-Za-zÆØÅæøå])([A-ZÆØÅ]{1,4})\s*[- ]\s*(\d{1,3})(?:\s*[/-]\s*(\d{2}|\d{4}))?(?!\d)")


def session_problem(ref):
    """Why a citation that names a document type was not understood, or ""."""
    if re.match(r"\s*[A-ZÆØÅ]{1,4}\s*-\s*\d{4}\b(?!-\d)", ref):
        return "a four-digit number (T-1442/2021) cannot be looked up: find it with search \"<subject>\" --type all. "
    if not re.match(r"(?i)\s*(Prop|Ot\.?\s*prp|St\.?\s*prp|Meld|St\.?\s*meld|Ot\.?\s*meld)\b", ref):
        return ""
    if re.search(r"(?i)\btillegg\b", ref):
        return "a Tillegg is a document of its own, without a fixed address: find it with search \"tillegg <title words>\" --type prop. "
    if not re.search(r"\d{4}\s*[-–/]\s*\d{2,4}", ref):
        return "the session is missing: numbers start again every session, so give it, as in Prop. 171 L (2012–2013). "
    if not encode_session(ref):
        return "a session is two consecutive years, as in (2012–2013). "
    return ""


def rundskriv_key(text):
    """'GI-08/2026' -> ('GI', 8, 2026); 'H-25/92' -> ('H', 25, 1992);
    'F-01-26' -> ('F', 1, 2026); no year -> year None."""
    m = _RS.fullmatch(text.strip())
    if not m:
        return None
    y = m[3]
    if y and len(y) == 2:
        y = (2000 if int(y) <= 40 else 1900) + int(y)
    return (m[1], int(m[2]), int(y) if y else None)


def rundskriv_keys_in(title):
    out = []
    for m in _RS.finditer(title):
        y = m[3]
        if y and len(y) == 2:
            y = (2000 if int(y) <= 40 else 1900) + int(y)
        out.append((m[1], int(m[2]), int(y) if y else None))
    return out


_DATE = r"(\d{1,2}\.\s?\d{1,2}\.\s?(?:19|20)\d\d)"


def rundskriv_own_date(text, nr=""):
    """A rundskriv's own date from its text: the date on the line that
    holds its number ("G-05/2025 25/7296 18.12.2025"; "H-25/92 … | 93/480 |
    01.06.1993"), else a "Dato: …" field. regjeringen.no's date is when it
    was put on the web (G-05/2025: 19.12.2025, dated 18.12.2025; comparison
    test C5, 2026-12-01). None when not found."""
    key = rundskriv_keys_in(nr)
    for ln in text.splitlines()[:80]:
        # "… erstatter rundskriv av 12.03.2010" gives another one's date
        if re.search(r"(?i)\b(erstatter|opphev\w*|avløser|endrer|viser til|jf\.?)\b", ln):
            continue
        if key and any(same_rundskriv(key[0], k) for k in rundskriv_keys_in(ln)):
            m = re.search(_DATE, ln)
            if m:
                return re.sub(r"\s", "", m[1])
    m = re.search(r"\bDato:?\s*" + _DATE, text[:6000])
    return re.sub(r"\s", "", m[1]) if m else None


def same_rundskriv(a, b):
    return a[0] == b[0] and a[1] == b[1] and (a[2] is None or b[2] is None or a[2] == b[2])


# ---------------------------------------------------------------- search

def search_page(text, kind="all", page=1, newest=False):
    """One page of the site's own search: (count, [hit]). A hit is a dict
    with title, url, date, type, ministry, sub (e.g. "Foreløpig utgave"),
    excerpt."""
    if page > MAX_SEARCH_PAGE:
        sys.stderr.write(
            f"STOPPED: page {page} is beyond the {MAX_SEARCH_PAGE} result pages one search may "
            "read (the skill is not for crawling). Narrow the search terms or the --type.\n")
        raise SystemExit(4)
    q = {"term": text}
    if page > 1:
        q["page"] = str(page)
    if newest:
        q["sortby"] = "1"   # the page's own links: 1 = "Dato", 0 = "Beste treff"
    body, _ = fetch(LISTS[kind] + "?" + urllib.parse.urlencode(q))
    return parse_list(body)


LAST_SHOWN = {}  # the last hit's number on the page read last


def parse_list(body):
    """A result list page: (count, [hit]). Hearings also carry deadline
    and status (<p class="event-details">)."""
    m = re.search(r"([\d  ]+)\s*treff", html.unescape(body))
    count = int(re.sub(r"\D", "", m[1])) if m else 0
    shown = re.search(r"Viser\s+\d+\s*[-–]\s*(\d+)\s+av\s", body)
    LAST_SHOWN.clear()
    if shown:
        LAST_SHOWN["to"] = int(shown[1])
    hits = []
    for li in re.findall(r'<li class="listItem"[^>]*>(.*?)</li>', body, re.S):
        a = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', li, re.S)
        if not a:
            continue
        g = lambda cls: strip_tags((re.search(rf'class="{cls}"[^>]*>(.*?)</(?:span|h3|p)>', li, re.S) or [None, ""])[1])
        ev = strip_tags(" ".join(re.findall(r'<span class="event-details[^"]*">(.*?)</span>', li, re.S)))
        dl = re.search(r"Høringsfrist:?\s*(\d{1,2}\.\d{1,2}\.\d{4})", ev)
        st = re.search(r"Status:\s*(.+?)\s*$", ev)
        hits.append({"title": strip_tags(a[2]), "url": abs_url(a[1]), "date": g("date"),
                     "type": g("type"), "ministry": g("department"), "sub": g("sub-title"),
                     "excerpt": g("excerpts"), "deadline": dl[1] if dl else "",
                     "status": st[1] if st else ""})
    return count, hits


def cmd_search(a):
    count, hits = search_page(a.text, a.type, a.page, a.newest)
    # The lists show 50 hits a page, the general search 20: count from
    # the page itself.
    print(f"regjeringen.no search ({a.type}): \"{a.text}\": {count} treff"
          + (f"; page {a.page}, {len(hits)} hits" if hits else ""))
    for h in hits:
        sub = f" [{h['sub']}]" if h["sub"] else ""
        hear = "".join(f" | {x}" for x in (f"frist {h['deadline']}" if h["deadline"] else "",
                                           h["status"]) if x)
        print(f"- {h['date']} | {h['type']} | {h['ministry']} | {h['title']}{sub}{hear}\n  {h['url']}")
        if a.excerpts and h["excerpt"]:
            print(f"  {h['excerpt'][:240]}")
    # "Viser 21-40 av 44": pages have 10, 20 or 50 hits, and the last has fewer
    if hits and count > LAST_SHOWN.get("to", a.page * len(hits)):
        nxt = a.page + 1
        if nxt <= MAX_SEARCH_PAGE:
            print(f"More: --page {nxt}. Or narrow the terms.")
        else:
            print("More hits than one search may page through: narrow the terms or --type.")
    return 0


# ---------------------------------------------------------------- resolving

def find_budget(g):
    """Prop. 1 S / St.prp. nr. 1: one document per ministry. List them from
    the site's search (titles that start with the citation, not Tillegg)."""
    want = norm_dash(g["budget"]).lower()
    found = []
    for page in (1, 2, 3):
        _, hits = search_page(g["budget"], g["list"], page)
        for h in hits:
            t = norm_dash(h["title"]).lower()
            if t.startswith(want) and "tillegg" not in t[:len(want) + 12]:
                found.append(h)
        if len(hits) < 20:
            break
    return found


def find_rundskriv(key, raw):
    """A rundskriv by number. The site's search misses some numbers
    (GI-08/2026: 0 hits, 2026-12-01), so: the number as given, then
    prefix + number alone, then the Nr: field of the first hits."""
    terms = [raw, f"{key[0]}-{key[1]:02d}"]
    seen, cands = set(), []
    for term in terms:
        _, hits = search_page(term, "rundskriv")
        for h in hits:
            if h["url"] in seen:
                continue
            seen.add(h["url"])
            cands.append(h)
            if any(same_rundskriv(key, k) for k in rundskriv_keys_in(h["title"])):
                return h["url"], None
    for h in cands[:3]:
        body, _ = fetch(h["url"])
        nr = rundskriv_fields(body).get("Nr")
        if nr and any(same_rundskriv(key, k) for k in rundskriv_keys_in(nr)):
            return h["url"], None
    # A recent one: the list itself, newest first (two pages, 40 rundskriv).
    if key[2] and key[2] >= time.localtime().tm_year - 1:
        for page in (1, 2):
            q = "" if page == 1 else f"?page={page}"
            body, _ = fetch(LISTS["rundskriv"] + q)
            for li in re.findall(r'<li class="listItem"[^>]*>(.*?)</li>', body, re.S):
                a = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', li, re.S)
                if a and any(same_rundskriv(key, k) for k in rundskriv_keys_in(strip_tags(a[2]))):
                    return abs_url(a[1]), None
    return None, cands[:5]


def resolve(ref):
    """REF -> (front page URL, citation or None, chapter or None). Exits 2
    or 3 with a message when it cannot."""
    ref = ref.strip()
    if "regjeringen.no" in ref or ref.startswith("/"):
        if "://" not in ref:
            ref = ("https://" + ref) if "regjeringen.no" in ref else BASE + ref
        u = urllib.parse.urlsplit(ref)
        ch = urllib.parse.parse_qs(u.query).get("ch", [None])[0]
        return f"{BASE}{u.path}", None, (int(ch) if ch and ch.isdigit() else None)
    g = gov_ref(ref)
    if g and "budget" in g:
        found = find_budget(g)
        if not found:
            sys.stderr.write(f"{g['cite']} is published one document per ministry, and the "
                             "site's search found none of them.\n")
            raise SystemExit(2)
        print(f"{g['cite']} is published as one document per ministry ({len(found)} found). "
              "Pick one and pass its URL:")
        for h in found:
            print(f"- {h['title']} | {h['ministry']}\n  {h['url']}")
        raise SystemExit(3)
    if g:
        return g["link"], g["cite"], None
    hr = hearing_refnum(ref)
    if hr:
        url, cands = find_hearing(hr)
        if url:
            return url, None, None
        msg = (f"No hearing with case number {hr} (\"Vår ref.\") was found: the number is "
               "searched as the site searches. Search by subject (search \"…\" --type horing).")
        if cands:
            msg += " Hits whose page carries another number:\n" + "\n".join(
                f"- {h['title']} | {h['ministry']} | {h['url']}" for h in cands)
        sys.stderr.write(msg + "\n")
        raise SystemExit(2)
    num = re.sub(r"(?i)^\s*rundskriv\s+(nr\.?\s*)?", "", ref).strip()
    # Lovdata's form, G-2019-3, is the ministry's G-3/2019.
    num = re.sub(r"^([A-ZÆØÅa-zæøå]{1,4})\s*-\s*((?:19|20)\d\d)\s*-\s*(\d{1,3})$", r"\1-\3/\2", num)
    k = rundskriv_key(num)
    if k:
        url, cands = find_rundskriv(k, num)
        if url:
            return url, None, None
        msg = (f"Rundskriv {num} was not found by number: the site's search misses some "
               "numbers. Search by subject (search \"…\" --type rundskriv) or name the ministry.")
        if cands:
            msg += " Closest hits:\n" + "\n".join(f"- {h['title']} | {h['ministry']} | {h['url']}" for h in cands)
        sys.stderr.write(msg + "\n")
        raise SystemExit(2)
    sys.stderr.write(f"not understood: {ref!r}: {session_problem(ref)}Give a citation (Prop. 171 L (2012–2013), "
                     "Meld. St. 1 (2024–2025), NOU 2023: 1, Ot.prp. nr. 3 (1998–99), "
                     "rundskriv G-05/2025, høring 17/4200), a regjeringen.no URL, or use search.\n")
    raise SystemExit(2)


def prop_letter_note(cite, h1):
    """A NOTE when the Prop. letter asked for is not the page's. L, S and LS
    share one number series per session and the /id/ link has no letter, so
    "Prop. 70 S" opens Prop. 70 LS."""
    want = re.match(r"Prop\. (\d+) (LS|L|S) \((.+)\)", cite or "")
    got = re.match(r"\s*Prop\.?\s*\d+\s*(LS|L|S)\b", h1 or "", re.I)
    if want and got and got[1].upper() != want[2]:
        return (f"NOTE: Prop. {want[1]} ({want[3]}) is Prop. {want[1]} {got[1].upper()}, "
                f"not {want[2]}: the page shown is {got[1].upper()}.")
    return None


def nou_series(cite):
    """For a NOU that is not there: where its year's series ends, as a
    sentence, or "". From 1999 on regjeringen.no has the series without gaps
    (six years checked 2026-12-25), so a few lookups find the last number."""
    m = re.fullmatch(r"NOU (\d{4}): (\d+)", cite or "")
    if not m or int(m[1]) < 1999:
        return ""
    year, asked = int(m[1]), int(m[2])

    def there(n):
        try:
            fetch(gov_ref(f"NOU {year}: {n}")["link"])
            return True
        except NotFound:
            return False

    try:
        lo, hi = 0, min(asked, 128)     # lo exists (or is 0), hi does not
        if hi < asked and there(hi):
            return ""
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if there(mid) else (lo, mid)
        if not lo or any(there(n) for n in range(lo + 1, lo + 4) if n != asked):
            return ""
        if there(asked + 1):
            return f" NOU {year}: {asked + 1} is there, so this number is missing on the site and may still exist: try lovdata-pro."
    except (RuntimeError, SystemExit):
        return ""
    if year >= time.localtime().tm_year:
        return f" The last one there so far is NOU {year}: {lo}, but the year's series is not closed."
    return f" BEYOND THE SERIES: the last NOU of {year} there is NOU {year}: {lo}, so there is no NOU {year}: {asked}."


def load(ref):
    """Resolve and fetch the front page: (page html, final URL, cite, ch)."""
    url, cite, ch = resolve(ref)
    try:
        body, final = fetch(url)
    except NotFound:
        what = cite or url
        hint = ""
        if cite and re.search(r"\((19[89]\d|200[0-4])", cite):
            hint = (" regjeringen.no's documents start around 1995–96 (some NOUs earlier). "
                    "Older bills: lovdata-pro; the printed volumes to 2005: stortinget-historisk.")
        sys.stderr.write(f"{what} is not on regjeringen.no ({url} → 404).{hint}{nou_series(cite)}\n")
        raise SystemExit(2)
    final = final.split("?")[0].split("#")[0]
    note = prop_letter_note(cite, front_facts(body, final)["h1"]) if cite else None
    if note:
        print(note)
        cite = None     # the page's own citation from here on
    return body, final, cite, ch


# ---------------------------------------------------------------- page facts

def meta_tag(page, name):
    m = re.search(rf'<meta name="{re.escape(name)}" content="([^"]*)"', page)
    return html.unescape(m[1]).strip() if m else ""


def main_html(page):
    i, j = page.find("<main"), page.find("</main>")
    return page[i:j] if i >= 0 else page


def rundskriv_fields(page):
    """The article-info block: Nr, Vår referanse, Mottaker, Opprinnelig
    utgitt av, Dato."""
    m = re.search(r'<div class="article-info">(.*?)</div>\s*(?:<div|</div)', page, re.S)
    info = m[1] if m else ""
    out = {}
    for lab, val in re.findall(r"<span>\s*([^<:]+):\s*</span>\s*([^<]*)", info):
        out[html.unescape(lab).strip()] = html.unescape(val).strip()
    rec = re.search(r"<p>\s*Mottaker:\s*</p>\s*<ul>(.*?)</ul>", info, re.S)
    if rec:
        out["Mottaker"] = "; ".join(strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", rec[1], re.S))
    d = re.search(r'class="date">\s*Dato:\s*([^<]+)<', info)
    if d:
        out["Dato"] = d[1].strip()
    # <span class="date">Opprinnelig utgitt av: Kommunal- og regionaldepartementet</span>
    o = re.search(r"Opprinnelig utgitt av:\s*([^<]+)", info)
    if o:
        out["Opprinnelig utgitt av"] = html.unescape(o[1]).strip()
    return out


def files_of(page):
    """The downloads: [(label, URL)], PDFs and EPUBs from the main area."""
    out, seen = [], set()
    for href, label in re.findall(r'<a[^>]*?\shref="([^"]+\.(?:pdf|epub|docx?|xlsx?|odt))"[^>]*>(.*?)</a>',
                                  main_html(page), re.S | re.I):
        u = abs_url(href)
        if u in seen:
            continue
        seen.add(u)
        out.append((strip_tags(label) or Path(u).name, u))
    return out


def is_rettebrev(u):
    return "/rett/" in u or "rettebrev" in u.lower()


def is_original(u):
    """'Opprinnelig utgave': the edition before corrections (/opri/)."""
    return "/opri/" in u


def main_pdf(files, unik_id=""):
    """The document's own PDF: the one named after the id, else under
    /pdfs/ or /pdfa/, else the first PDF; never a correction letter or the
    original edition when there is another."""
    pdfs = [f for f in files if f[1].lower().endswith(".pdf")]
    pdfs = [f for f in pdfs if not (is_rettebrev(f[1]) or is_original(f[1]))] or pdfs
    uid = unik_id.lower().replace("epis", "")
    for f in pdfs:
        if uid and uid in f[1].lower():
            return f
    for f in pdfs:
        if re.search(r"/(pdfs|pdfa)/", f[1]) and "/rett/" not in f[1]:
            return f
    return pdfs[0] if pdfs else None


def front_facts(page, url):
    m = main_html(page)
    facts = {
        "url": url,
        "id": meta_tag(page, "unik_id"),
        "title": meta_tag(page, "DC.Title"),
        "type": meta_tag(page, "DC.Type"),
        "ministry": meta_tag(page, "DC.Creator"),
        "date": meta_tag(page, "DC.Date"),
        "h1": strip_tags((re.search(r"<h1[^>]*>(.*?)</h1>", m, re.S) or [None, ""])[1]),
        "preliminary": bool(re.search(r"<h3>\s*Forel(?:ø|&#xF8;)pig utgave\s*</h3>", m)),
        "info": [strip_tags(p) for p in re.findall(r"<p>(.*?)</p>",
                 (re.search(r'<div class="article-info">(.*?)</div>', m, re.S) or [None, ""])[1], re.S)],
        "storting": [abs_url(h) for h in re.findall(r'href="(https?://(?:www\.)?stortinget\.no/[^"]+)"', m)],
        "related": [(strip_tags(t), abs_url(h)) for h, t in re.findall(
            r'<a[^>]*?\shref="(/[^"]+)"[^>]*>(.*?)</a>',
            (re.search(r'class="article-related"(.*?)</aside>', m, re.S) or [None, ""])[1], re.S)],
        "files": files_of(page),
        "longdoc": "?ch=1" in m,
    }
    facts["info"] = [x for x in facts["info"] if x and not x.endswith(":")]
    if facts["type"] == "Rundskriv":
        facts["rundskriv"] = rundskriv_fields(page)
    if facts["type"] == HEARING:
        facts["hearing"] = hearing_fields(page)
    facts["old_chapters"] = old_chapters(page, url) if not facts["longdoc"] else []
    return facts


def old_chapters(page, url):
    """The 1995–96 layout: each chapter is its own page, linked from the
    front page as …/<slug>/<n>/id<N>/."""
    slug = re.search(r"/([^/]+)/id\d+/?$", url)
    if not slug:
        return []
    out = []
    for h, t in re.findall(rf'<a href="([^"]*/{re.escape(slug[1])}/\d+/id\d+/)"[^>]*>(.*?)</a>', main_html(page)):
        u = abs_url(h)
        if u not in (x[1] for x in out):
            out.append((strip_tags(t), u))
    return out


def toc_of(chapter_page):
    """The reading view's table of contents: [(ch, anchor, title)]."""
    out = []
    for href, title in re.findall(r'<a title="[^"]*" href="[^"]*\?ch=(\d+#?[^"]*)" data-longdoc-hash="[^"]*">(.*?)</a>',
                                  chapter_page, re.S):
        ch, _, anchor = href.partition("#")
        out.append((int(ch), anchor, re.sub(r"\s+", " ", strip_tags(title))))
    return out


def depth_of(title):
    m = re.match(r"(\d+(?:\.\d+)*)\s", title)
    return m[1].count(".") + 1 if m else 1


# ---------------------------------------------------------------- hearings
#
# Probed 2026-12-02 (docs/regjeringen.md, "Høringer"). A hearing's page has
# DC.Type "Horing", a status/deadline block, the ministry's case number
# ("Vår ref."), the result once closed, the letter, the consultation
# paper's PDFs and a link to the published responses (?showSvar=true).
# Responses are read one at a time, never a hearing's responses in bulk
# (maintainer, 2026-12-02): private people answer hearings too.

HEARING = "Horing"
_ATTACHMENT = re.compile(r"\s*\d{1,2}\.\d{1,2}\.\d{4}\s+Vedlegg\b", re.I)


def hearing_refnum(ref):
    """'høring 17/4200', 'Vår ref. 17/4200 ES ØMO/bj', '25/4381' -> the
    case number ('17/4200'), else None. Rundskriv numbers start with
    letters, so they never match."""
    m = re.fullmatch(r"(?i)\s*(?:h[øo]e?ring(?:en|sbrev)?\s*)?(?:(?:v[åa]r\s+)?ref(?:eranse)?\.?:?\s*)?"
                     r"((?:\d{2}|\d{4})\s*/\s*\d{1,7}(?:-\d+)?)(?:\s+[^\d].*)?\s*", ref)
    return re.sub(r"\s+", "", m[1]) if m else None


def hearing_fields(page):
    """Status, deadline, case number, the result (e.g. the Prop.), whether
    responses are linked, and an old hearing's attachment pages."""
    m = main_html(page)
    out = {}
    meta = re.search(r'<div class="horing-meta[^"]*">(.*?)</div>', m, re.S)
    for lab, val in re.findall(r"<strong>\s*([^<:]+):?\s*</strong>\s*([^<]*)", meta[1] if meta else ""):
        out[html.unescape(lab).strip().rstrip(":")] = html.unescape(val).strip()
    if "Høringsfrist" not in out:
        # Older pages: the deadline in prose above the date ("Høringsfrist:
        # 22. mars 2002").
        d = re.search(r"Høringsfrist:?\s*(\d{1,2}\.\s*(?:\w+|\d{1,2}\.)\s*\d{4})",
                      strip_tags(m.split('class="article-body"')[0]))
        if d:
            out["Høringsfrist"] = d[1]
    ref = re.search(r'<div class="horing-ref">(.*?)</div>', m, re.S)
    if ref:
        out["Vår ref."] = re.sub(r"(?i)^Vår ref\.?:?\s*", "", strip_tags(ref[1]))
    res = re.search(r'id="horingsresultat"[^>]*>(.*?)</div>', m, re.S)
    out["result"] = [(strip_tags(t), abs_url(h)) for h, t in
                     re.findall(r'<a[^>]*?\shref="([^"]+)"[^>]*>(.*?)</a>', res[1], re.S)] if res else []
    out["responses"] = "showSvar=true" in m
    body = content_region(page)
    seen, att = set(), []
    for h, t in re.findall(r'<a[^>]*?\shref="(/no/dokumenter/[^"?#]*vedlegg[^"?#]*/id\d+/)"[^>]*>(.*?)</a>',
                           body, re.S | re.I):
        if h not in seen:
            seen.add(h)
            att.append((strip_tags(t), abs_url(h)))
    out["attachment_pages"] = att
    return out


def is_attachment_page(f):
    """Old hearings (about 2000–2008) put each attachment on a page of its
    own, typed as a hearing and titled '21.12.2001 Vedlegg 1 …'."""
    return f["type"] == HEARING and bool(_ATTACHMENT.match(f["h1"] or f["title"]))


def hearing_of_attachment(f):
    """The hearing an old attachment page belongs to: the hearings list on
    its date (the filter needs to = date + 1), same ministry, not itself an
    attachment. [hit]."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", f["date"] or "")
    if not m:
        return []
    import datetime
    d = datetime.date(int(m[1]), int(m[2]), int(m[3]))
    q = {"from": d.strftime("%d.%m.%Y"), "to": (d + datetime.timedelta(days=1)).strftime("%d.%m.%Y"),
         "term": ""}
    body, _ = fetch(LISTS["horing"] + "?" + urllib.parse.urlencode(q))
    _, hits = parse_list(body)
    return [h for h in hits if not _ATTACHMENT.match(h["title"])
            and (not f["ministry"] or h["ministry"] == f["ministry"])]


def find_hearing(refnum):
    """A hearing by its case number: the hearings list's search, each hit
    checked against its page's "Vår ref." (url, None) or (None, [hit])."""
    _, hits = search_page(refnum, "horing")
    for h in hits[:3]:
        body, final = fetch(h["url"])
        own = hearing_fields(body).get("Vår ref.", "")
        if re.sub(r"\s+", "", own).startswith(refnum):
            return final.split("?")[0], None
    return None, hits[:3]


def response_list(hearing_url, name="", page=1):
    """One page of a hearing's published responses: (total, [response]).
    A response is a PDF uploaded by the ministry or a form submission
    (?uid=…, a page of its own). `name` filters by respondent name, as the
    page's own filter does (it does not search the responses' text)."""
    q = {"showSvar": "true", "consterm": name, "page": str(page), "isFilterOpen": "true"}
    body, _ = fetch(hearing_url + "?" + urllib.parse.urlencode(q))
    return parse_responses(body, hearing_url)


def parse_responses(body, hearing_url):
    out = []
    for cat, href, label in re.findall(
            r"<li id\s*=\s*'[^']*'\s+data-instans='([^']*)'>\s*<a href='([^']*)'[^>]*>(.*?)</a>", body, re.S):
        label = strip_tags(label)
        size = re.search(r"\((PDF|DOCX?|ODT|XLSX?|RTF|TXT)\b[^)]*\)\s*$", label, re.I)
        name = label[:size.start()].strip() if size else label
        href = html.unescape(href)
        if href.startswith("?"):
            url, kind = hearing_url + href, "form"
        else:
            url = abs_url(re.sub(r"\?uid=.*$", "", href))
            kind = size[1].lower() if size else "file"
        group = html.unescape(cat).strip()
        out.append({"name": name, "group": "" if group == "Ugrupperte svar" else group,
                    "url": url, "kind": kind, "size": size[0].strip("()") if size else "",
                    "no_comment": "uten merknad" in name.lower()})
    m = re.search(r"Viser\s+\d+\s*-\s*\d+\s+av\s+(\d+)\s+treff", html.unescape(body))
    return (int(m[1]) if m else len(out)), out


def form_response(page):
    """A form submission's page: date, answer type, the text typed into
    the form, and its attachments [(label, url)]."""
    m = main_html(page)
    i = m.find('class="hearing-answer"')
    box = div_at(m, i) if i >= 0 else m
    d = re.search(r"Dato:\s*</b>\s*([^<]+)", box)
    t = re.search(r"Svartype:\s*</strong>\s*([^<]+)", box)
    j = box.find('class="article-body"')
    text = to_text(div_at(box, j)) if j >= 0 else ""
    files = [(strip_tags(lab), abs_url(h)) for h, lab in
             re.findall(r'<a[^>]*?\shref="([^"]*/Download/\?vedleggId=[^"]+)"[^>]*>(.*?)</a>', box, re.S)]
    return {"title": strip_tags((re.search(r"<h1[^>]*>(.*?)</h1>", m, re.S) or [None, ""])[1]),
            "ingress": strip_tags((re.search(r'class="article-ingress"[^>]*>(.*?)</div>', box, re.S) or [None, ""])[1]),
            "date": d[1].strip() if d else "", "type": t[1].strip() if t else "",
            "text": text, "files": files}


# ---------------------------------------------------------------- HTML → text

BLOCK = {"p", "div", "section", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol",
         "table", "tr", "blockquote", "figure", "figcaption", "header", "article", "dl", "dt", "dd"}
SKIP = ("longdoc-paging", "download-container-wrapper", "longdoc-tools-area",
        "longdoc-linktool", "visuallyhidden", "resize-img")
CHAPTER_CLASSES = ("K-DEL-KAPITTEL", "K-DEL-VEDLEGG", "K-DEL-VEDTAK", "K-DEL-TILRSTAD",
                   "K-DEL-OVERSENDELSE", "O-TIT-KAPITTEL")


# What the site's CSS draws for a <ul class="krnl_list_…"> (read from its
# stylesheet 2026-12-01): two draw their own marker in li:before ("- ",
# "a) "), the rest are CSS list styles. A plain <ul> draws a bullet.
_UL_COUNTED = {"decimal": "1", "decimal-leading-zero": "01", "lower-alpha": "a",
               "lower-latin": "a", "upper-alpha": "A", "upper-latin": "A",
               "lower-roman": "i", "upper-roman": "I"}


def ul_style(cls):
    """A list entry for a <ul>: ["ul", 0, marker] or a counted
    ["ol", 0, kind, suffix]."""
    m = re.search(r"krnl_list_([a-z-]+)", cls)
    style = m[1] if m else ""
    if style == "none":
        return ["ul", 0, ""]
    if style == "lower-alpha-parenthesis":
        return ["ol", 0, "a", ") "]
    if style in _UL_COUNTED:
        return ["ol", 0, _UL_COUNTED[style], ". "]
    return ["ul", 0, "- "]   # line ("- "), disc, circle, square, plain


class Conv(HTMLParser):
    """The reading view (div.longdoc-content) or a single page's body
    (div.article-body) to text, by the source-text rules: paragraphs as
    lines, # headings, [fn N] footnotes, list numbers as drawn, tables as
    ' | ' rows, *italic* and **bold**."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.stack = [], [], []
        self.skip = 0
        self.lists = []
        self.pending = ""
        self.row = self.cell = None
        self.heading = 0
        self.last_depth = 1
        self.fn_ref = None
        self.fn_label = None

    def _flush(self):
        text = "".join(self.buf)
        self.buf = []
        if self.cell is not None:
            self.cell.append(text)
            return
        text = re.sub(r"[ \t\r\n\f]+", " ", text.translate(SPACES)).strip()
        if not text or not re.search(r"[^\x02-\x05 ]", text):
            # an end of italics must not be lost with an empty paragraph
            self.buf = [c for c in text if "\x02" <= c <= "\x05"]
            return
        if self.fn_label is not None:  # a note whose text has no <p> of its own
            self.pending, self.fn_label = self.fn_label, None
        if self.pending:
            text = self.pending + text
            self.pending = ""
        if self.heading:
            t = plain(text)
            if self.heading == 1:
                d = 1
            elif re.match(r"\d+(\.\d+)*\s", t):
                d = depth_of(t)
            else:
                d = min(self.last_depth + 1, 4)
            if self.heading == 1 or re.match(r"\d+(\.\d+)*\s", t):
                self.last_depth = d
            text = "#" * min(d, 4) + " " + t
        self.out.append(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if self.skip or tag in ("script", "style", "button", "noscript", "svg", "title", "img") \
                or any(c in cls for c in SKIP):
            if tag not in ("br", "img", "input", "hr", "meta", "link"):
                self.skip += 1
            return
        closer = None
        if tag in BLOCK:
            # A footnote's label stays on the line of the note's text.
            if self.fn_label is not None:
                self.pending = self.fn_label
                self.fn_label = None
            self._flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.heading = 1 if (tag == "h1" or any(c in cls for c in CHAPTER_CLASSES)) else int(tag[1])
        elif tag == "br":
            if self.cell is not None:
                self.buf.append(" ")
            else:
                self._flush()
        elif tag == "ol":
            at = " ".join(f'{k}="{v}"' for k, v in attrs if v is not None)
            self.lists.append(["ol", ol_start(at) - 1, ol_kind(at), ". "])
        elif tag == "ul":
            self.lists.append(ul_style(cls))
        elif tag == "li" and self.lists:
            L = self.lists[-1]
            if L[0] == "ol":
                v = a.get("value")
                L[1] = int(v) if v and v.isdigit() else L[1] + 1
                lab = f"{L[1]:02d}" if L[2] == "01" else list_label(L[1], L[2])
                self.pending = lab + L[3]
            else:
                self.pending = L[2]
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "span" and "krnl_footnote" in cls:
            closer = "fnref"
            self.fn_ref = len(self.buf)
        elif tag == "a" and "footnoteitem" in cls:
            closer = "fnlabel"
            self.fn_ref = len(self.buf)
        elif tag == "sup":
            closer = "sup"
            self._sup = len(self.buf)
        else:
            em = (emphasis(tag, False), emphasis(tag, True)) if emphasis(tag, False) else None
            if em:
                self.buf.append(em[0])
                closer = em[1]
        self.stack.append((tag, closer))

    def handle_endtag(self, tag):
        if self.skip:
            if tag not in ("br", "img", "input", "hr", "meta", "link"):
                self.skip -= 1
            return
        idx = next((i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i][0] == tag), None)
        if idx is None:
            return
        while len(self.stack) > idx:
            t, closer = self.stack.pop()
            self._close(t, closer)

    def _close(self, tag, closer):
        if closer == "fnref":
            n = "".join(self.buf[self.fn_ref:]).strip()
            self.buf[self.fn_ref:] = [f"[fn {n}]"] if n else []
        elif closer == "fnlabel":
            n = "".join(self.buf[self.fn_ref:]).strip().rstrip(".")
            self.buf[self.fn_ref:] = []
            self.fn_label = f"[fn {n}] "
        elif closer == "sup":
            txt = "".join(self.buf[self._sup:])
            self.buf[self._sup:] = [superscript(txt)] if txt.strip() else []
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
            if re.fullmatch(r"h[1-6]", tag):
                self.heading = 0

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)

    def text(self):
        self._flush()
        out = finish("\n\n".join(self.out))
        return "\n".join(re.sub(r"(?<=\S) {2,}", " ", ln).rstrip(" ") for ln in out.split("\n"))


_DIV = re.compile(r"<(/?)div\b[^>]*>", re.I)


def div_at(page, i):
    """The div that starts at or before index i, to its end."""
    i = page.rfind("<div", 0, i + 4)
    depth = 0
    for m in _DIV.finditer(page, i):
        depth += -1 if m[1] else 1
        if depth == 0:
            return page[i:m.end()]
    return page[i:]


def content_region(page):
    i = page.find('class="longdoc-content"')
    if i >= 0:
        return div_at(page, i)
    i = page.find('class="article-body"')
    if i >= 0:
        return div_at(page, i)
    return ""


def section_divs(region, anchor):
    """The section's own div and its subsections' (kap3-1, kap3-1-…),
    plus the chapter's footnotes that its text cites."""
    parts = []
    for m in re.finditer(r'<div id="([^"]+)" data-longdoc-section>', region):
        sid = m[1]
        if sid == anchor or sid.startswith(anchor + "-"):
            parts.append(div_at(region, m.start()))
    return "\n".join(parts)


def to_text(fragment):
    c = Conv()
    c.feed(clean_controls(fragment))
    c.close()
    return c.text()


def footnotes_for(region, text):
    """The chapter's footnotes that `text` cites, as text."""
    nums = re.findall(r"\[fn (\w+)\]", text)
    if not nums:
        return ""
    i = region.find('class="footnotecontainer"')
    if i < 0:
        return ""
    notes = to_text(div_at(region, i))
    keep, wanted = [], False
    for ln in notes.split("\n\n"):
        if m := re.match(r"\[fn (\w+)\]", ln):
            wanted = m[1] in nums
        if wanted and not ln.startswith("#"):  # a note can have several paragraphs
            keep.append(ln)
    return "# Fotnoter\n\n" + "\n\n".join(keep) if keep else ""


# ---------------------------------------------------------------- output

def outline(text, limit=80):
    heads = [ln for ln in text.split("\n") if ln.startswith("#")]
    return heads[:limit] + ([f"… {len(heads) - limit} more headings"] if len(heads) > limit else [])


def deliver(text, name, out_dir, header):
    print(header)
    long = len(text) > INLINE_LIMIT
    f = None
    # --out only when the user wants a file in their folder. Text too long
    # to print goes to the run directory (removed with it at the end), so
    # nothing lands in the user's folder unasked (Cowork test R8).
    d = Path(out_dir) if out_dir else (SCRIPTS.parent / "out" if long else None)
    if d:
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{name}.md"
        f.write_text(header + "\n\n" + text + "\n", encoding="utf-8")
    if not long:
        if f:
            print(f"text: {len(text)} chars, also written to {f}")
        print()
        print(text)
        return 0
    print(f"text: {len(text)} chars, too long to print: written to {f}")
    heads = outline(text)
    if heads:
        print("outline:")
        for h in heads:
            print("  " + h)
    print("Read the parts you need from the file (grep, or sed -n by line), in the same shell; "
          "do not print it whole.")
    return 0


def safe_name(s):
    s = norm_dash(s)
    return re.sub(r"[^\w.-]+", "_", s).strip("_")[:80] or "regjeringen"


# ---------------------------------------------------------------- commands

def header_lines(f, cite=None, own_text=None):
    """The header every command prints. `own_text`: the rundskriv's own
    text (HTML body or first PDF pages), to find its own date."""
    lines = [f"# {f['title'] or f['h1']}"]
    lines.append(f"type: {'Høring' if f['type'] == HEARING else f['type']}"
                 + (f"  |  id: {f['id']}" if f["id"] else ""))
    if f["ministry"]:
        lines.append(f"ministry (as named at the time): {f['ministry']}")
    r = f.get("rundskriv")
    own = rundskriv_own_date(own_text, (r or {}).get("Nr", "") or f["h1"]) if (r is not None and own_text) else None
    hr = f.get("hearing")
    if hr is not None:
        if f["date"]:
            lines.append(f"date: {f['date']} (sent on hearing)")
        for k, label in (("Høringsfrist", "deadline (Høringsfrist)"), ("Status", "status"),
                         ("Vår ref.", "case number (Vår ref.)")):
            if hr.get(k):
                lines.append(f"{label}: {hr[k]}")
        for t, u in hr.get("result", []):
            lines.append(f"result of the hearing: {t}: {u}")
        lines.append(f"url: {f['url']}")
        return lines
    if f["date"] and r is not None:
        lines.append(f"date: {f['date']} (when it was put on regjeringen.no)")
        if own:
            lines.append(f"date in the rundskriv itself: {own}: cite this date")
    elif f["date"]:
        lines.append(f"date: {f['date']}")
    lines.append(f"url: {f['url']}")
    if f["id"]:
        lines.append(f"permanent link: {BASE}/id/{f['id']}")
    if f["preliminary"]:
        lines.append("NOTE: Foreløpig utgave (preliminary edition): the final edition may differ; "
                     "say so when quoting it.")
    if r is not None:
        for k in ("Nr", "Vår referanse", "Mottaker", "Opprinnelig utgitt av"):
            if r.get(k):
                lines.append(f"{k}: {r[k]}")
        if not own:
            lines.append("NOTE: regjeringen.no's date is when it was put on the web; take the "
                         "rundskriv's own date from its text (often the first page).")
    return lines


def cmd_doc(a):
    page, url, cite, _ = load(a.ref)
    f = front_facts(page, url)
    own = to_text(content_region(page)) if f.get("rundskriv") is not None else None
    for ln in header_lines(f, cite, own):
        print(ln)
    if f.get("hearing") is not None:
        return doc_hearing(page, f)
    if not f.get("rundskriv"):
        for x in f["info"]:
            print(f"  {x}")
    if f["files"]:
        main = main_pdf(f["files"], f["id"])
        print("files (--file N picks a PDF for pages/pdf):")
        for n, (label, u) in enumerate(f["files"], 1):
            tag = ("  (correction letter / rettebrev)" if is_rettebrev(u)
                   else "  (original edition, before corrections)" if is_original(u)
                   else "  (main PDF: the default)" if main and u == main[1] else "")
            if web_edition(u, [], f):
                tag += "  (web edition: its page numbers are NOT the printed ones)"
            print(f"  [{n}] {label}: {u}{tag}")
    if any(is_rettebrev(u) for _, u in f["files"]):
        print("NOTE: a correction letter (rettebrev) is published with this document: check it "
              "before quoting.")
    if any(is_original(u) for _, u in f["files"]):
        print("NOTE: the original edition (Opprinnelig utgave) is also published; the main PDF is "
              "the corrected edition: quote and cite that.")
    if f["type"] != "Rundskriv" and not any(u.lower().endswith(".pdf") for _, u in f["files"]):
        print("NOTE: no PDF on regjeringen.no, so no printed page numbers here: cite by "
              "chapter/section, or take the printed page from stortinget-historisk (scans to "
              "2005) or lovdata-pro.")
    for s in f["storting"]:
        print(f"Storting: {s}  (the case: stortinget skill, sak \"{cite or f['h1']}\")")
    if f["related"]:
        print("related:")
        for t, u in f["related"]:
            print(f"  - {t}: {u}")
    if f["longdoc"]:
        ch1, _ = fetch(f["url"] + "?ch=1")
        toc = toc_of(ch1)
        print(f"contents (reading view, {max((c for c, _, _ in toc), default=0)} chapters; "
              "text --ch N or --section 3.1):")
        for ch, anchor, title in toc:
            if depth_of(title) <= a.depth:
                print(f"  {'  ' * (depth_of(title) - 1)}[ch {ch}] {title}")
    elif f["old_chapters"]:
        print(f"contents (older layout, {len(f['old_chapters'])} pages; text --ch N):")
        for i, (t, _) in enumerate(f["old_chapters"], 1):
            print(f"  [ch {i}] {t}")
    else:
        body = to_text(content_region(page))
        print(f"text: on this page ({len(body)} chars): text REF" if body.strip() else
              "text: no text on the page itself; the document is in the file(s) above "
              "(pages REF N for its text).")
    return 0


def doc_hearing(page, f):
    hr = f["hearing"]
    if is_attachment_page(f):
        print("NOTE: this page is an attachment (Vedlegg) of an older hearing, published as a page "
              "of its own; cite the hearing.")
        cands = hearing_of_attachment(f)
        for h in cands:
            print(f"  the hearing: {h['title']} | {h['date']} | {h['ministry']}\n    {h['url']}")
        if not cands:
            print("  The hearing was not found on the same date: search the hearings by subject "
                  "(search \"…\" --type horing).")
    if f["files"]:
        main = main_pdf(f["files"])
        print("files: the consultation paper (Høringsnotat) and its attachments; pages REF N reads "
              "printed pages, --file N picks a PDF:")
        for n, (label, u) in enumerate(f["files"], 1):
            print(f"  [{n}] {label}: {u}" + ("  (the default)" if main and u == main[1] else ""))
    for t, u in hr["attachment_pages"]:
        print(f"attachment page: {t}: {u}")
    body = to_text(content_region(page))
    what = ("the attachment's text" if is_attachment_page(f)
            else "the letter, and the list of bodies it was sent to")
    print(f"text: the page itself ({len(body)} chars: {what}): text REF")
    if hr["responses"]:
        print("responses: responses REF lists the published responses; responses REF --name NAME "
              "reads one.")
    if hr.get("Status") == "På høring":
        print("NOTE: the hearing is still open (På høring): responses are usually published "
              "after the deadline.")
    if f["related"]:
        print("related:")
        for t, u in f["related"]:
            print(f"  - {t}: {u}")
    return 0


def cmd_responses(a):
    """A hearing's published responses: the list, or one response read by
    the respondent's name (never all of them)."""
    ref = a.ref.strip()
    if "uid=" in ref:   # a form response's own link
        hearing_url = ref.split("?")[0]
        if "://" not in hearing_url:
            hearing_url = ("https://" + hearing_url) if "regjeringen.no" in hearing_url else BASE + hearing_url
        uid = urllib.parse.parse_qs(urllib.parse.urlsplit(ref).query).get("uid", [""])[0]
        return read_response({"name": "", "group": "", "kind": "form", "size": "",
                              "url": f"{hearing_url}?uid={uid}", "no_comment": False}, hearing_url, a)
    page, url, _, _ = load(ref)
    f = front_facts(page, url)
    if f.get("hearing") is None:
        sys.stderr.write("responses is for a hearing (høring); this page is "
                         f"{f['type'] or 'not a hearing'}.\n")
        return 2
    print("\n".join(header_lines(f)))
    if not f["hearing"]["responses"]:
        print("No published responses are linked from this hearing's page.")
        return 2
    if a.page > MAX_SEARCH_PAGE:
        sys.stderr.write(f"STOPPED: page {a.page} is beyond the {MAX_SEARCH_PAGE} pages one listing "
                         "may read. Use --name to find a respondent.\n")
        raise SystemExit(4)
    total, items = response_list(url, a.name or "", a.page)
    if a.name:
        want = re.sub(r"\s*\(uten merknad(?:er)?\)\s*", "", a.name).strip().lower()
        exact = [r for r in items
                 if re.sub(r"\s*\(uten merknad(?:er)?\)\s*", "", r["name"]).strip().lower() == want]
        pick = exact if exact else items
        if len(pick) == 1:
            return read_response(pick[0], url, a)
        if not pick:
            print(f"No response from a respondent named \"{a.name}\" (the filter matches names, "
                  "not the responses' text). responses REF lists them all.")
            return 2
        print(f"{len(pick)} respondents match \"{a.name}\": give the full name.")
        for r in pick:
            print(f"- {r['name']}" + (f" | {r['group']}" if r["group"] else "") + f"\n    {r['url']}")
        print("Several have the same name? Then run responses with the link of the one you want.")
        return 3
    if not items:
        print("No responses published (yet).")
        return 0
    first = (a.page - 1) * RESPONSES_PER_PAGE + 1
    print(f"responses: {total} published" + (f"; {first}-{first + len(items) - 1} shown" if total > len(items) else ""))
    for r in items:
        kind = r["size"] or ("form response" if r["kind"] == "form" else r["kind"])
        print(f"- {r['name']}" + (f" | {r['group']}" if r["group"] else "") + f" | {kind}")
    if total > a.page * RESPONSES_PER_PAGE:
        print(f"More: --page {a.page + 1}.")
    print("Read one: responses REF --name \"<name as listed>\".")
    return 0


def pdf_text_pages(data):
    """[(PDF page number, text)]; empty texts for a scan."""
    r = pdf_reader(data)
    return [(i + 1, (p.extract_text() or "").translate(SPACES).strip()) for i, p in enumerate(r.pages)]


def file_text(label, url):
    """A response file as text: [s. N] markers where the letter's own page
    numbers are found (as for a Prop.), else [PDF p. N]; a note when it is
    not a PDF or has no text layer."""
    data, _ = fetch(url, binary=True)
    if not data.startswith(b"%PDF"):
        return f"[{label}: not a PDF; open it from the link: {url}]"
    pages = pdf_text_pages(data)
    if not any(t for _, t in pages):
        return f"[{label}: a scan without a text layer ({len(pages)} pages); OCR is not in this version: {url}]"
    offset, _ = printed_numbers([t for _, t in pages]) if len(pages) > 2 else (None, set())
    if offset is not None:
        return "\n\n".join(f"[s. {n - 1 + offset}]\n{t}" for n, t in pages)
    return "\n\n".join(f"[PDF p. {n}]\n{t}" for n, t in pages)


def read_response(r, hearing_url, a):
    head = []
    parts = []
    if r["kind"] == "form":
        body, _ = fetch(r["url"])
        fr = form_response(body)
        name = r["name"] or re.sub(r"^Høringssvar fra\s+", "", fr["title"])
        head += [f"# Høringssvar fra {name}", f"hearing: {hearing_url}", f"response: {r['url']}"]
        if fr["ingress"]:
            head.append(f"title: {fr['ingress']}")
        if fr["date"]:
            head.append(f"date: {fr['date']}")
        if fr["type"]:
            head.append(f"answer type (Svartype): {fr['type']}")
        if fr["text"].strip():
            parts.append(fr["text"])
        for label, u in fr["files"][:MAX_ATTACHMENTS]:
            head.append(f"attachment: {label}: {u}")
            parts.append(f"## {label}\n\n" + file_text(label, u))
        if len(fr["files"]) > MAX_ATTACHMENTS:
            head.append(f"NOTE: {len(fr['files']) - MAX_ATTACHMENTS} more attachments, not read: "
                        "open them from the response page.")
        if not parts:
            parts.append("(no text and no attachment: " + (fr["type"] or "an empty response") + ")")
    else:
        name = r["name"]
        head += [f"# Høringssvar fra {name}", f"hearing: {hearing_url}", f"response: {r['url']}"]
        parts.append(file_text(name, r["url"]))
    if r["group"]:
        head.insert(1, f"respondent group: {r['group']}")
    head.append("(the response's own text: PDF line breaks as printed; [s. N] is the page number "
                "printed in the letter, [PDF p. N] a PDF page where none was found)")
    return deliver("\n\n".join(parts), safe_name("Horingssvar_" + name), a.out, "\n".join(head))


def cmd_text(a):
    page, url, cite, ch_from_url = load(a.ref)
    f = front_facts(page, url)
    own = to_text(content_region(page)) if f.get("rundskriv") is not None else None
    head = header_lines(f, cite, own)
    ch = a.ch or ch_from_url
    if f["old_chapters"]:
        chs = f["old_chapters"]
        pick = range(1, len(chs) + 1) if a.all else ([ch] if ch else [])
        if not pick:
            print("\n".join(head))
            print(f"This document has {len(chs)} chapter pages: use --ch N or --all.")
            for i, (t, _) in enumerate(chs, 1):
                print(f"  [ch {i}] {t}")
            return 2
        parts = []
        for n in pick:
            if not 1 <= n <= len(chs):
                raise SystemExit(f"chapter {n} does not exist (1–{len(chs)})")
            body, _ = fetch(chs[n - 1][1])
            parts.append(to_text(content_region(body)))
        text = "\n\n".join(parts)
        name = safe_name((cite or f["h1"]) + ("" if a.all else f"_ch{ch}"))
        return deliver(text, name, a.out, "\n".join(head + [f"text: reading view, "
                       + ("all chapters" if a.all else f"chapter {ch}") + " (no printed pages; use pages for those)"]))
    if not f["longdoc"]:
        text = to_text(content_region(page))
        if not text.strip():
            print("\n".join(head))
            print("No text on the page itself: the document is in its file(s) "
                  "(doc REF lists them; pages REF N gives a page's text).")
            return 2
        return deliver(text, safe_name(cite or f["h1"]), a.out, "\n".join(head))
    # The reading view, one chapter per page.
    ch1, _ = fetch(url + "?ch=1")
    toc = toc_of(ch1)
    nch = max((c for c, _, _ in toc), default=1)
    anchor = None
    if a.section:
        want = a.section.strip().rstrip(".")
        hit = next(((c, an, t) for c, an, t in toc if re.match(rf"{re.escape(want)}\s", t)), None)
        if not hit:
            up = want
            while "." in up:
                up = up.rsplit(".", 1)[0]
                if any(re.match(rf"{re.escape(up)}\s", t) for _, _, t in toc):
                    print(f"Section {want} is not in the table of contents, which can leave out the lowest level: get --section {up} "
                          f"and look for the heading {want} in it.", file=sys.stderr)
                    raise SystemExit(2)
            raise SystemExit(f"section {want} is not in the table of contents (doc REF lists it)")
        ch, anchor = hit[0], hit[1]
    if a.all:
        pick = list(range(1, nch + 1))
    elif ch:
        pick = [ch]
    else:
        print("\n".join(head))
        print(f"The reading view has {nch} chapters: use --ch N, --section 3.1, or --all "
              "(doc REF shows the contents).")
        return 2
    parts = []
    for n in pick:
        if not 1 <= n <= nch:
            raise SystemExit(f"chapter {n} does not exist (1–{nch})")
        body = ch1 if n == 1 else fetch(f"{url}?ch={n}")[0]
        region = content_region(body)
        if anchor:
            frag = section_divs(region, anchor)
            t = to_text(frag)
            notes = footnotes_for(region, t)
            parts.append(t + ("\n\n" + notes if notes else ""))
        else:
            parts.append(to_text(region))
    text = "\n\n".join(p for p in parts if p.strip())
    what = (f"section {a.section}" if anchor else "all chapters" if a.all else f"chapter {ch}")
    link = f"{url}?ch={pick[0]}" + (f"#{anchor}" if anchor else "")
    name = safe_name((cite or f["h1"]) + ("" if a.all else f"_{'s' + a.section if anchor else 'ch' + str(ch)}"))
    return deliver(text, name, a.out, "\n".join(head + [
        f"text: reading view, {what}: {link}",
        "(the reading view has no printed page numbers: for a page pinpoint use pages REF N)"]))


# ---------------------------------------------------------------- PDFs

# pypdf, and cryptography for the AES-encrypted PDFs regjeringen.no serves
# (Prop. 171 L (2012–2013): /Encrypt V4; Cowork test 2026-12-01).
PDF_PACKAGES = ["pypdf", "cryptography"]


def _have_pdf_packages():
    try:
        import pypdf  # noqa: F401
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def _ensure_pypdf():
    # The run directory's pylib first, so a copy installed by an earlier
    # call in this conversation is found and pip does not run again.
    target = SCRIPTS.parent / "pylib"
    if str(target) not in sys.path:
        sys.path.insert(0, str(target))
    if _have_pdf_packages():
        return True
    target.mkdir(exist_ok=True)
    # One line, so a later call without it shows the install was reused
    # (Cowork retest R5, 2026-12-01).
    print(f"[pylib] installing {' and '.join(PDF_PACKAGES)} (pinned) into {target}; "
          "later calls in this run directory reuse them", file=sys.stderr)
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--no-cache-dir",
            "--break-system-packages", "--target", str(target)]
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    rc = subprocess.call(base + ["-c", str(CONSTRAINTS)] + PDF_PACKAGES, **quiet) \
        if CONSTRAINTS.exists() else 1
    if rc != 0:
        print(f"[pip] WARNING: the pinned {' and '.join(PDF_PACKAGES)} in {CONSTRAINTS.name} could "
              f"not be installed on Python {sys.version.split()[0]}; retrying without the pins",
              file=sys.stderr)
        subprocess.call(base + PDF_PACKAGES, **quiet)
    import importlib
    importlib.invalidate_caches()
    # A pypdf imported before cryptography was there keeps its fallback, and
    # cannot open regjeringen.no's encrypted PDFs.
    for name in [m for m in sys.modules if m.split(".")[0] in ("pypdf", "cryptography")]:
        del sys.modules[name]
    return _have_pdf_packages()


def pdf_reader(data):
    if not _ensure_pypdf():
        raise RuntimeError(f"pypdf/cryptography are not available: pip install --target "
                           f"{SCRIPTS.parent / 'pylib'} -c {CONSTRAINTS} {' '.join(PDF_PACKAGES)}")
    import logging
    import warnings
    # pypdf logs font warnings (and dumps font dictionaries) while
    # extracting text; they are noise in the answer.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    warnings.filterwarnings("ignore", module="pypdf")
    import pypdf
    return pypdf.PdfReader(io.BytesIO(data))


def printed_numbers(pages, years=()):
    """PDF page index -> printed page: the offset (printed - index) that
    most pages' first and last lines agree on. (offset, confirmed) or
    (None, set())."""
    years = {str(y) for y in years}
    votes, per_page = Counter(), []
    for i, t in enumerate(pages):
        lines = [ln for ln in t.splitlines() if ln.strip()]
        cands = set()
        for ln in lines[:3] + lines[-3:]:
            for run in re.findall(r"\d+", ln):
                if run not in years and len(run) <= 4 and int(run) > 0:
                    cands.add(int(run))
        per_page.append(cands)
        for c in cands:
            votes[c - i] += 1
    if not votes:
        return None, set()
    n = max(votes.values())
    offset = 1 if votes.get(1) == n else votes.most_common(1)[0][0]
    texted = sum(1 for t in pages if t.strip())
    if n < max(2, 0.3 * texted):
        return None, set()
    return offset, {i for i, c in enumerate(per_page) if (i + offset) in c}


def page_labels(pages, offset, confirmed):
    """[(printed number, sure?)] per PDF page. The majority offset holds
    unless a page's own header, in step with a neighbour's, says otherwise
    (a page without a number, or one left out, shifts the rest)."""
    def cands(i):
        lines = [ln for ln in pages[i].splitlines() if ln.strip()] if 0 <= i < len(pages) else []
        return {int(x) for ln in lines[:3] + lines[-3:] for x in re.findall(r"\d+", ln) if len(x) <= 4}

    own = [cands(i) for i in range(len(pages))]

    def in_step(i, c):
        """How many pages in a row, i among them, carry the number c implies."""
        k = 1
        for d in (-1, 1):
            j = i + d
            while 0 <= j < len(pages) and c + j - i in own[j]:
                k, j = k + 1, j + d
        return k

    out = []
    for i in range(len(pages)):
        n = i + offset
        if i in confirmed:
            out.append((n, True))
            continue
        near = [c for c in own[i] if 0 < abs(c - n) <= 5 and in_step(i, c) >= 5]
        if near:
            out.append((min(near, key=lambda c: abs(c - n)), True))
        else:
            out.append((out[-1][0] + 1 if out else n, False))
    return out


WEB_EDITION_NOTE = (
    "NOTE: this PDF is regjeringen.no's web edition, set anew with its own page numbers. They are "
    "NOT the printed page numbers: never cite them as \"s. N\". Cite the chapter or section (text "
    "--section), or take the printed page from the scanned volume: stortinget-historisk (Ot.prp., "
    "St.prp., St.meld. to 2005), nbno (NOU). If neither gives it, tell the user that the printed "
    "page is not known.")


def web_edition(pdf_url, texts, f):
    """True for a PDF set anew for the web (about 1995–2002), whose page
    numbers are not the printed volume's. The site keeps these under
    …/pdfa/ (<id>dddpdfa.pdf) and the printed layout under …/pdfs/. Where
    the path does not say, line length does: the printed series has two
    columns (median line about 48 characters), the web edition one (74–81).
    Not used on rundskriv and hearing papers: one column, own pages."""
    if f["type"] in (HEARING, "Rundskriv") or f.get("rundskriv") is not None or f.get("hearing") is not None:
        return False
    if re.search(r"/pdfa/|dddpdfa\.pdf", pdf_url, re.I):
        return True
    m = re.search(r"(?:19|20)\d\d", f["id"] or "")
    if not m or int(m[0]) > 2003:
        return False
    mid = texts[len(texts) // 4: max(1, 3 * len(texts) // 4)]
    lens = sorted(len(ln.strip()) for t in mid for ln in t.splitlines() if len(ln.strip()) > 25)
    return len(lens) >= 100 and lens[len(lens) // 2] > 62


def unreadable(text):
    """A page whose fonts have no character map: pypdf gives glyph names."""
    return len(re.findall(r"/G[0-9A-F]{2}", text)) > 20


def page_range(spec):
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*", str(spec))
    if not m:
        raise SystemExit(f"bad page spec: {spec!r} (use 33 or 33-35)")
    lo, hi = int(m[1]), int(m[2] or m[1])
    if hi < lo:
        raise SystemExit(f"bad page spec: {spec!r}")
    return lo, hi


def pick_pdf(f, which):
    pdfs = [x for x in f["files"] if x[1].lower().endswith(".pdf")]
    if not pdfs:
        print("\n".join(header_lines(f)))
        if f["type"] == "Rundskriv":
            print("This rundskriv has no PDF: its text is on the page itself (text REF); "
                  "cite it by its points, not by page.")
        elif f["type"] == HEARING:
            print("This hearing has no PDF on its page: the letter is on the page itself (text REF); "
                  "an older hearing's attachments are pages of their own (doc REF lists them).")
        else:
            print("This document has no PDF on regjeringen.no (documents from about 1996–2000 "
                  "often have only the reading view): cite by chapter/section, or take the printed "
                  "page from stortinget-historisk (the scanned volumes to 2005) or lovdata-pro.")
        raise SystemExit(2)
    if which:
        # The same numbering as doc's file list, which includes EPUB/Word.
        if not 1 <= which <= len(f["files"]):
            raise SystemExit(f"--file {which}: doc REF lists {len(f['files'])} files ([1]–[{len(f['files'])}])")
        pick = f["files"][which - 1]
        if not pick[1].lower().endswith(".pdf"):
            raise SystemExit(f"--file {which} is not a PDF ({pick[0]}); doc REF lists the files")
        return pick, pdfs
    return main_pdf(f["files"], f["id"]), pdfs


def years_of(f):
    return tuple(int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", f["title"] + " " + f["h1"]))


def cmd_pages(a):
    page, url, cite, _ = load(a.ref)
    f = front_facts(page, url)
    (label, pdf_url), pdfs = pick_pdf(f, a.file)
    lo, hi = page_range(a.range)
    data, _ = fetch(pdf_url, binary=True)
    r = pdf_reader(data)
    texts = [(p.extract_text() or "").translate(SPACES) for p in r.pages]
    head = header_lines(f, cite, "\n".join(texts[:2])) + [f"pdf: {label}: {pdf_url} ({len(texts)} PDF pages)"]
    if len(pdfs) > 1:
        head.append(f"(this document has {len(pdfs)} PDFs; --file N picks another: doc REF lists them)")
    if not any(t.strip() for t in texts):
        print("\n".join(head))
        print(f"This PDF has no text layer (a scan). OCR is not in this version: give the user "
              f"the page link, {pdf_url}#page={lo} (PDF page {lo}; the printed number may differ), "
              "and read nothing into it you have not seen.")
        return 2
    offset, confirmed = printed_numbers(texts, years_of(f))
    web = web_edition(pdf_url, texts, f)
    note = ""
    if web:
        note = WEB_EDITION_NOTE
    elif offset is None:
        note = ("NOTE: no printed page numbers found; [PDF p. N] are positions in the file, not "
                "printed pages: do not cite them as \"s. N\".")
    if offset is None:
        labels = [(i + 1, True) for i in range(len(texts))]
    else:
        labels = page_labels(texts, offset, confirmed)
    mark = "web-PDF p." if web else "PDF p." if offset is None else "s."
    out, first = [], None
    for i, (t, (n, sure)) in enumerate(zip(texts, labels)):
        if lo <= n <= hi:
            first = i if first is None else first
            if unreadable(t):
                t = ("(the text layer of this page cannot be read: its fonts have no character map. "
                     "Use text --section, or give the user the page link.)")
            out.append(f"[{mark} {n}]{'' if sure else ' (no number read on this page: counted from its neighbours)'}"
                       f"\n{t.strip()}")
    kind = {"s.": "printed pages", "PDF p.": "PDF pages"}.get(mark, "web-PDF pages")
    if not out:
        more = (f"; the document has {len(pdfs)} PDFs, and a later volume continues the numbering: "
                "try --file N (doc REF lists them)") if len(pdfs) > 1 else ""
        raise SystemExit(f"page {lo}-{hi} is not in this PDF ({kind} {labels[0][0]}-{labels[-1][0]}{more})")
    given = [n for n, _ in labels if lo <= n <= hi]
    head.append(f"{kind} {given[0]}-{given[-1]}: {pdf_url}#page={first + 1}")
    if given[-1] < hi and hi < 900:
        head.append(f"NOTE: this PDF ends with p. {labels[-1][0]}; pages {given[-1] + 1}-{hi} are not in it."
                    + (" The document has more PDFs: try --file N." if len(pdfs) > 1 else ""))
    if note:
        head.append(note)
    head.append("(PDF text: line breaks as printed, words hyphenated at line ends; no italics)")
    return deliver("\n\n".join(out), safe_name((cite or f["h1"]) + f"_{'webpdf' if web else 's'}{lo}-{hi}"), a.out, "\n".join(head))


def cmd_pdf(a):
    page, url, cite, _ = load(a.ref)
    f = front_facts(page, url)
    (label, pdf_url), _ = pick_pdf(f, a.file)
    data, _ = fetch(pdf_url, binary=True)
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"not a PDF: {pdf_url}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = safe_name(cite or f["h1"])
    if a.pages:
        lo, hi = page_range(a.pages)
        r = pdf_reader(data)
        texts = [(p.extract_text() or "").translate(SPACES) for p in r.pages]
        offset, confirmed = printed_numbers(texts, years_of(f)) if any(t.strip() for t in texts) else (None, set())
        web = web_edition(pdf_url, texts, f)
        labels = page_labels(texts, offset, confirmed) if offset is not None else [
            (i + 1, True) for i in range(len(texts))]
        idx = [i for i, (n, _) in enumerate(labels) if lo <= n <= hi]
        if not idx:
            raise SystemExit(f"page {lo}-{hi} is not in this PDF")
        import pypdf
        w = pypdf.PdfWriter()
        for i in idx:
            w.add_page(r.pages[i])
        path = out / f"{name}_{'webpdf' if web else 's'}{lo}-{hi}.pdf"
        with open(path, "wb") as fh:
            w.write(fh)
        kind = "web-PDF pages" if web else "printed pages" if offset is not None else "pages"
        print(f"saved: {path} ({kind} {lo}-{hi}, PDF pages {idx[0] + 1}-{idx[-1] + 1})")
        if web:
            print(WEB_EDITION_NOTE)
    else:
        path = out / f"{name}.pdf"
        path.write_bytes(data)
        print(f"saved: {path} ({len(data)} bytes)")
    print(f"source: {pdf_url}")
    return 0


# ---------------------------------------------------------------- Zotero

def header_titles(page):
    """The page header's title (<h2 class="subheader">) and subtitle (<h3>,
    its leading dash dropped): 'Et bedre personvern', 'forslag til lov …'.
    A budget label before an em dash is dropped: 'For budsjettåret 2025 —
    Skatter og avgifter 2025' (Prop. 1 LS, Gul bok, Svalbardbudsjettet) is
    'Skatter og avgifter 2025', the title on the front page and spine and
    Lovdata's (lovdata-zotero); 'For budsjettåret 2025 under …' is kept."""
    hd = re.search(r'<header class="article-header">(.*?)</header>', page, re.S)
    hd = hd[1] if hd else ""
    t = re.search(r'<h2 class="subheader">(.*?)</h2>', hd, re.S)
    s = re.search(r"<h3[^>]*>(.*?)</h3>", hd, re.S)
    sub = re.sub(r"^[-‐–—]\s*", "", strip_tags(s[1])) if s else ""
    title = re.sub(r"^For budsjettåret \d{4}\s*[—–]\s*", "", strip_tags(t[1])) if t else ""
    return title, sub


def cmd_zotero(a):
    """One Zotero `bill` item, entered as in the group library (docs/zotero-ready.md):
    .rdf + .zotero.json, and the main PDF beside them."""
    import norwegian_bill as nb
    import zotero_rdf
    page, url, _, _ = load(a.ref)
    f = front_facts(page, url)
    if f["type"] in ("Rundskriv", HEARING):
        sys.stderr.write("Zotero items are made for propositions, white papers and NOUs, not (yet) "
                         f"for {'rundskriv' if f['type'] == 'Rundskriv' else 'hearings'}.\n")
        return 2
    cite = f["h1"]
    fields = nb.bill_fields(cite)
    if not fields:
        sys.stderr.write(f"{cite!r} is not a series the Zotero item knows (Prop., Ot.prp., St.prp., "
                         "Meld. St., St.meld., Ot.meld., NOU).\n")
        return 2
    title, sub = header_titles(page)
    if not title:   # no header: the meta title without its citation
        title = re.sub(rf"^{re.escape(cite)}\s*-\s*", "", f["title"])
    nou = fields["code"] == "NOU"
    # The date the document carries: an NOU's "Avgitt til … 27 mai 1997" (the
    # library's date; regjeringen.no's own can be earlier), else the
    # "Tilråding fra … av 9. oktober 1998" line.
    line = next((x for x in f["info"] if x.startswith("Avgitt" if nou else "Tilråding")), "")
    date = nb.first_date(line)
    notes = []
    if not date:
        date = f["date"]
        notes.append(f"NOTE: no {'Avgitt' if nou else 'Tilråding'} date on the page; the date "
                     f"{date} is regjeringen.no's. Check it against the document's front page.")
    item = nb.bill_item(cite, f"{title} – {sub}" if sub else title, date,
                        url=f"{BASE}/id/{f['id']}" if f["id"] else url,
                        sponsor=None if nou else f["ministry"], short_title=title if sub else None)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = nb.file_base(cite)
    budget = (fields["code"], fields["billNumber"]) in (("Prop.", "1 S"), ("St.prp. nr.", "1"))
    if budget and meta_tag(page, "authorshortname"):
        base += "_" + meta_tag(page, "authorshortname")   # the budget: one per ministry
    pdf = main_pdf(f["files"], f["id"])
    pdf_name = pdf_url = None
    missing = "regjeringen.no has no PDF of this document (common for 1996-2000)"
    if pdf:
        pdf_url = pdf[1]
        data, _ = fetch(pdf_url, binary=True)
        if data.startswith(b"%PDF"):
            pdf_name = base + ".pdf"
            (out / pdf_name).write_bytes(data)
            print(f"[pdf] {out / pdf_name}  ({len(data) // 1024} KB, from {pdf_url})")
        else:
            missing = f"{pdf_url} did not return a PDF"
    print(f"# {nb.citation(fields) if not nou else cite} – {item['title']}")
    for k in ("code", "billNumber", "legislativeBody", "session", "date", "url", "shortTitle"):
        if item.get(k):
            print(f"{k}: {item[k]}")
    print(f"sponsor: {item['creators'][0]['name']}" if item.get("creators") else
          "sponsor: (none: an NOU's committee is not in regjeringen.no's metadata; the user can add it)")
    zotero_rdf.write_zotero_files(item, out, base, pdf_filename=pdf_name, missing_reason=missing,
                                  item_id=base.lower(), pdf_url=pdf_url)
    if f["preliminary"]:
        notes.append("NOTE: Foreløpig utgave (preliminary edition): the PDF is the preliminary one; "
                     "tell the user to replace it when the final edition is out.")
    if any(is_rettebrev(u) for _, u in f["files"]):
        notes.append("NOTE: a correction letter (rettebrev) is published with this document; it is "
                     "not attached. Tell the user.")
    for n in notes:
        print(n)
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    p = argparse.ArgumentParser(prog="regjeringen.py", description=__doc__.split("\n")[0])
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("doc", help="metadata, files, Storting link, contents")
    s.add_argument("ref")
    s.add_argument("--depth", type=int, default=2, help="contents depth (default 2)")
    s.set_defaults(func=cmd_doc)

    s = sub.add_parser("text", help="the reading view as text")
    s.add_argument("ref")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--ch", type=int, help="one chapter")
    g.add_argument("--section", help="one numbered section, e.g. 3.1")
    g.add_argument("--all", action="store_true", help="every chapter")
    s.add_argument("--out", help="also write the text to DIR/<name>.md")
    s.set_defaults(func=cmd_text)

    s = sub.add_parser("pages", help="printed pages from the PDF")
    s.add_argument("ref")
    s.add_argument("range", help="33 or 33-35")
    s.add_argument("--file", type=int, help="which PDF, if there are several")
    s.add_argument("--out", help="also write the text to DIR/<name>.md")
    s.set_defaults(func=cmd_pages)

    s = sub.add_parser("pdf", help="save the PDF")
    s.add_argument("ref")
    s.add_argument("--out", required=True, help="folder to save into")
    s.add_argument("--pages", help="printed page range only, e.g. 33-35")
    s.add_argument("--file", type=int, help="which PDF, if there are several")
    s.set_defaults(func=cmd_pdf)

    s = sub.add_parser("zotero", help="a Zotero item (.rdf, .zotero.json) and the PDF")
    s.add_argument("ref")
    s.add_argument("--out", required=True, help="folder to save into")
    s.set_defaults(func=cmd_zotero)

    s = sub.add_parser("responses", help="a hearing's published responses; --name reads one")
    s.add_argument("ref", help="the hearing (URL or case number), or a response's ?uid= link")
    s.add_argument("--name", help="the respondent's name, as listed: reads that one response")
    s.add_argument("--page", type=int, default=1, help="page of the list (100 a page)")
    s.add_argument("--out", help="also write the response's text to DIR/<name>.md")
    s.set_defaults(func=cmd_responses)

    s = sub.add_parser("search", help="the site's own search")
    s.add_argument("text")
    s.add_argument("--type", choices=sorted(LISTS), default="all")
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--newest", action="store_true", help="newest first (default: best match)")
    s.add_argument("--excerpts", action="store_true", help="show the site's excerpts")
    s.set_defaults(func=cmd_search)

    a = p.parse_args(argv)
    try:
        return a.func(a)
    except NotFound as e:
        sys.stderr.write(f"not found: {e}\n")
        return 2
    except RuntimeError as e:
        sys.stderr.write(f"ERROR: {e}\n")
        return 1


def run():
    """main() with the exit code printed last when it is not 0: device_bash
    shows no exit status, and a pipe hides it (Cowork test 2026-12-01)."""
    try:
        code = main()
    except SystemExit as e:
        code = e.code
    if isinstance(code, str):
        sys.stderr.write(code + "\n")
        code = 1
    code = code or 0
    sys.stdout.flush()
    if code:
        sys.stderr.write(f"EXIT {code}\n")
    return code


if __name__ == "__main__":
    sys.exit(run())
