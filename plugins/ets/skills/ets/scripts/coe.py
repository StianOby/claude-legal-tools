#!/usr/bin/env python3
"""
coe.py - Council of Europe Treaty Office CLI.

Pure-HTTP fetcher for the European Treaty Series (ETS) and Council of
Europe Treaty Series (CETS) - the conventions listed at
https://www.coe.int/en/web/conventions/full-list.

Talks directly to the Treaty Office's React-portlet backend at
https://conventions-ws.coe.int/WS_LFRConventions/, the same JSON API
the official site uses. No Selenium, no JS evaluation - just GET/POST
with a static API token harvested from the public page.

Subcommands:
  index        Build/refresh the master index of all treaties.
  lookup       Fuzzy-search the cached index by name or CETS number.
  text         Download the treaty text for a given CETS number.
  report       Download the Explanatory Report.
  signatures   Download the chart of signatures and ratifications.
  declarations Download the declarations and reservations.
  fetch        Combo: resolve, then download all four (text + report
               + signatures + declarations).
  show         Print the cached extracted text of a previously
               downloaded document.

Examples:
  coe.py index --refresh
  coe.py lookup ECHR
  coe.py fetch 005          # ECHR
  coe.py fetch ECHR
  coe.py fetch "Istanbul Convention"
  coe.py signatures 210
  coe.py declarations 005
  coe.py show 005 --kind text

All cache files are written and read as UTF-8 regardless of platform
locale, and writes are atomic (temp file + rename), so an interrupted
run never leaves a truncated file that later looks like a cache hit.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from source_text import SPACES, finish, mark_emphasis, mark_lists, mark_superscripts

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------

_default_cache = Path.home() / ".cache" / "ets"
CACHE_DIR = Path(os.environ.get("ETS_CACHE_DIR", _default_cache))
TREATIES_DIR = CACHE_DIR / "treaties"
INDEX_PATH = CACHE_DIR / "index.json"
# The cached index is fetched live on first use (no snapshot ships with the
# skill) and refreshed when older than this (see current_index). One request.
INDEX_MAX_AGE_DAYS = 7

# If the Treaty Office ever moves the service, its treaty pages under
# coe.int/en/web/conventions/ show the new address as
# `window.conventions_api_url` (and the key as `conventions_api_key`).
API_BASE = "https://conventions-ws.coe.int/WS_LFRConventions/"
# Public token embedded in the Treaty Office page source. Required as
# the `token:` HTTP header on every request to the WCF service. Static.
API_TOKEN = "hfghhgp2q5vgwg1hbn532kw71zgtww7e"

USER_AGENT = (
    "ets-skill/1.2.17 (+https://github.com/StianOby/claude-legal-tools) "
    "Python-urllib treaty research tool"
)

# The conventions-ws.coe.int server still serves a small DH key. We
# need to drop OpenSSL to SECLEVEL=0 and allow unsafe legacy
# renegotiation to talk to it. The same context is deliberately used
# for rm.coe.int (the document host): it sits behind Cloudflare, which
# answers 403 to Python's default TLS client hello but accepts this
# one (verified Sept 2026). Certificate verification stays on.
SSL_CONTEXT = ssl.create_default_context()
SSL_CONTEXT.set_ciphers("DEFAULT@SECLEVEL=0")
SSL_CONTEXT.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)

# Treaty Office uses 3-letter ISO language codes internally. UI codes
# are the Liferay locale (en_GB, fr_FR, ...). The mapping here matches
# what window.langue holds in the live page.
LANG_CODE = {
    "en": "ENG",
    "fr": "FRE",
    "de": "GER",
    "it": "ITA",
    "ru": "RUS",
}
DEFAULT_LANG = "en"

# Common short names / acronyms that users will say. The lookup
# command checks aliases first to give a deterministic top hit before
# fuzzy-matching by title. Keys are lower-cased.
ALIASES = {
    # Flagship human rights / criminal law / cybercrime
    "echr":               "005",
    "european convention on human rights": "005",
    "european convention of human rights": "005",
    "convention on human rights": "005",
    "ecpt":               "126",
    "cpt":                "126",
    "anti-torture":       "126",
    "anti torture":       "126",
    "european convention against torture": "126",
    "cybercrime":         "185",
    "budapest convention": "185",
    "convention on cybercrime": "185",
    "istanbul":           "210",
    "istanbul convention": "210",
    "violence against women": "210",
    "lanzarote":          "201",
    "lanzarote convention": "201",
    "child sexual exploitation": "201",
    # Bioethics / medical
    "oviedo":             "164",
    "oviedo convention":  "164",
    "biomedicine":        "164",
    "bioethics":          "164",
    # Data protection
    "convention 108":     "108",
    "data protection":    "108",
    "data protection convention": "108",
    "108+":               "223",
    "convention 108+":    "223",
    # Environment / heritage
    "bern":               "104",
    "bern convention":    "104",
    "wildlife":           "104",
    "faro":               "199",
    "granada":            "121",
    "valletta":           "143",
    # Sports / corruption
    "anti-doping":        "135",
    "macolin":            "215",
    "match-fixing":       "215",
    "corruption":         "173",
    "criminal law convention on corruption": "173",
    "money laundering":   "141",
    "warsaw convention":  "198",
    "warsaw":             "198",
    "trafficking":        "197",
    "human trafficking":  "197",
    "anti-trafficking convention": "197",
    "prevention of terrorism": "196",
    # Minorities / access to documents
    "fcnm":               "157",
    "national minorities": "157",
    "framework convention on national minorities": "157",
    "framework convention for the protection of national minorities": "157",
    "tromsø":             "205",
    "tromso":             "205",
    "tromsø convention":  "205",
    "tromso convention":  "205",
    "access to official documents": "205",
    # Constitutional / institutional
    "statute":            "001",
    "council of europe statute": "001",
    "social charter":     "035",
    "european social charter": "035",
    "revised social charter": "163",
    # Selected protocols
    "nicosia":            "221",
    "florence":           "176",
    "vilnius":            "225",
    "ai":                 "225",
    # Norwegian
    "emk":                "005",
    "emrk":               "005",
    "cedh":               "005",
    "ecrml":              "148",
    "european charter for regional or minority languages": "148",
    "den europeiske sosialpakt": "035",
    "den europeiske menneskerettskonvensjon": "005",
    "den europeiske menneskerettskonvensjonen": "005",
    "minoritetsspråkpakten": "148",
}

# Protocols to the ECHR by their own number ("ECHR P1", "Protocol No. 16 to the ECHR").
ECHR_PROTOCOLS = {
    "1": "009", "2": "044", "3": "045", "4": "046", "5": "055", "6": "114", "7": "117",
    "8": "118", "9": "140", "10": "146", "11": "155", "12": "177", "13": "187",
    "14": "194", "14bis": "204", "15": "213", "16": "214",
}

# Aliases that are a convention, not the only reasonable reading: the note
# is printed whenever the alias is used, so the caller can switch.
ALIAS_NOTES = {
    "198": ("'Warsaw Convention' is taken as CETS 198 (money laundering and financing of "
            "terrorism), the treaty the Council of Europe itself calls that. CETS 196 "
            "(Prevention of Terrorism) and CETS 197 (Action against Trafficking in Human "
            "Beings) were opened in Warsaw the same day, 16 May 2005 — pass 196 or 197 if "
            "one of those is meant."),
}
_ALIAS_NOTE_KEYS = {"warsaw", "warsaw convention"}

# Subset of fields we promote to a flat per-treaty meta.json. Keeps the
# common factual answers (entry into force, place of signature, the
# four PDF URLs) fast to access without re-parsing the whole index.
META_FIELDS = [
    "Numero_traite",
    "Nom_commun_ENG",
    "Libelle_titre_ENG",
    "Libelle_titre_FRE",
    "Date_ste",
    "Date_vigueur_ste",
    "Date_closed_to_legal_act",
    "Code_lieu_ste",
    "Numero_enreg_onu",
    "Date_enreg_onu",
    "Numero_traite_parent",
    "Lien_pdf_traite_ENG",
    "Lien_pdf_traite_FRE",
    "Lien_pdf_traite_GER",
    "Lien_pdf_traite_ITA",
    "Lien_pdf_traite_RUS",
    "Lien_pdf_rapex_ENG",
    "Lien_pdf_rapex_FRE",
    "Lien_html_traite_ENG",
    "Lien_html_rapex_ENG",
    "Mention",
]


# ---------------------------------------------------------------------------
# UTF-8, atomic file helpers
# ---------------------------------------------------------------------------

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
    """A cache file counts as present only if it is non-empty."""
    try:
        return p.stat().st_size > 0
    except OSError:
        return False


def _load_json(p: Path):
    return json.loads(_read(p))


def _dump_json(p: Path, obj) -> None:
    _write(p, json.dumps(obj, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Low-level HTTP helpers
# ---------------------------------------------------------------------------

class ServiceUnavailable(Exception):
    """The Treaty Office data service answered, but not with its data: a
    redirect (2026-10-07: every conventions-ws.coe.int URL answered 301 to the
    coe.int portal, from every IP, while coe.int's own treaty pages, which call
    the same service, stayed on "Loading...") or a body that is not JSON. An
    outage on the Council of Europe's side, not a block of the caller's IP."""

    def __init__(self, url, detail):
        super().__init__(detail)
        self.url = url
        self.detail = detail


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ServiceUnavailable(req.full_url, f"HTTP {code} redirect to {newurl}")


_API_OPENER = urllib.request.build_opener(
    _NoRedirect, urllib.request.HTTPSHandler(context=SSL_CONTEXT))


def _api_json(r, url):
    raw = r.read()
    try:
        return json.loads(raw)
    except ValueError:
        ctype = r.headers.get("Content-Type") or "?"
        raise ServiceUnavailable(url, f"answered {ctype}, not JSON")


def _open(url, *, method="GET", body=None, accept="application/json"):
    """Open `url` against the conventions-ws backend with the right
    headers and (optional) JSON body. Redirects are not followed: the backend
    never redirects when it works, so a 3xx is reported as an outage
    (ServiceUnavailable) with the original URL."""
    headers = {
        "token": API_TOKEN,
        "Accept": accept,
        "User-Agent": USER_AGENT,
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
        body_bytes = json.dumps(body).encode("utf-8")
    else:
        body_bytes = None
    req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
    return _API_OPENER.open(req, timeout=60)


def api_get(endpoint, params=None, lang=DEFAULT_LANG):
    """GET https://...WS_LFRConventions/<endpoint>?... → parsed JSON."""
    p = dict(params or {})
    p["langue"] = LANG_CODE.get(lang, "ENG")
    qs = urllib.parse.urlencode(p, safe=",")
    url = API_BASE + endpoint.lstrip("/") + "?" + qs
    with _open(url) as r:
        return _api_json(r, url)


def api_post(endpoint, body, lang=DEFAULT_LANG):
    """POST a JSON body. Used by api/traites/search."""
    body = dict(body)
    body.setdefault("langue", LANG_CODE.get(lang, "ENG"))
    url = API_BASE + endpoint.lstrip("/")
    with _open(url, method="POST", body=body) as r:
        return _api_json(r, url)


def download_document(url, stem: Path):
    """Download a treaty document into the cache.

    rm.coe.int serves most documents as PDF, but some (notably
    non-official translations) are HTML pages. The real type is
    detected from the Content-Type header and the file's magic bytes,
    and the file is saved as `<stem>.pdf` or `<stem>.html`. Returns
    (path, kind) where kind is 'pdf' or 'html'.

    The URL a document came from is kept next to it (`<stem>.url`). A
    cached file is reused only while the index still points to that URL;
    when the Treaty Office publishes a new PDF (a consolidated text after
    an amending protocol, a corrected report) the index gets a new URL and
    the document and its extracted text are fetched again.
    """
    # Not with_suffix(): the stem already ends in ".<lang>" and must be kept.
    pdf_p = stem.with_name(stem.name + ".pdf")
    html_p = stem.with_name(stem.name + ".html")
    url_p = stem.with_name(stem.name + ".url")
    cached_url = _read(url_p).strip() if _has_content(url_p) else None
    if cached_url == url:
        if _has_content(pdf_p):
            return pdf_p, "pdf"
        if _has_content(html_p):
            return html_p, "html"
    elif _has_content(pdf_p) or _has_content(html_p):
        why = "the index now points to a new document" if cached_url else "its source was not recorded"
        print(f"re-downloading {stem.name}: {why}", file=sys.stderr)
    for old in (pdf_p, html_p, stem.with_name(stem.name + ".txt")):
        old.unlink(missing_ok=True)
    print(f"downloading {url} -> {stem}.*", file=sys.stderr)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/pdf,text/html,*/*"}
    req = urllib.request.Request(url, headers=headers)
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, context=SSL_CONTEXT, timeout=120) as r:
                data = r.read()
                ctype = (r.headers.get("Content-Type") or "").lower()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (502, 503, 504) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == 2:
                raise e if isinstance(e, urllib.error.URLError) else urllib.error.URLError(e) from e
        time.sleep(2)
    if data.startswith(b"%PDF"):
        _write_bytes(pdf_p, data)
        _write(url_p, url)
        return pdf_p, "pdf"
    if "html" in ctype or data.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        _write_bytes(html_p, data)
        _write(url_p, url)
        return html_p, "html"
    raise SystemExit(
        f"{url} returned neither a PDF nor an HTML page (Content-Type: {ctype or '?'}); "
        "nothing cached."
    )


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

# How an HTML document's .txt is made, written to <stem>.format beside it; a
# .txt from an older converter is made again. 2 (ets 1.2.4): inline tags
# leave no space, *italic*/**bold**, list numbers, " | " between table cells. 3: superscripts.
HTML_TEXT_FORMAT = "3"


def _html_to_text(raw: str) -> str:
    """Text as the browser shows it (CLAUDE.md, "Source text")."""
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"[\r\n\t]+", " ", raw)  # a newline in the markup is a space
    raw = mark_superscripts(mark_lists(mark_emphasis(raw)))
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?i)</?(p|div|h\d|tr|table|ul|ol|dl|dt|dd|blockquote|section|article)\b[^>]*>",
                 "\n", raw)
    raw = re.sub(r"(?i)</t[dh]>", " | ", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = finish(_html.unescape(raw).translate(SPACES))
    lines = [re.sub(r"[ \t]+", " ", ln).strip().strip("|").strip() for ln in raw.splitlines()]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def extract_text(doc_path: Path, kind: str):
    """Extract plain text from a cached document. For PDFs prefer the
    system `pdftotext` (poppler), which produces nicer column-aware
    output than pypdf; fall back to pypdf. HTML pages are stripped
    directly. Returns the .txt path, or None if no extractor worked."""
    txt_path = doc_path.with_suffix(".txt")
    if kind == "html":
        fmt_path = doc_path.with_suffix(".format")
        if not (_has_content(txt_path) and _has_content(fmt_path)
                and _read(fmt_path).strip() == HTML_TEXT_FORMAT):
            _write(txt_path, _html_to_text(_read(doc_path)))
            _write(fmt_path, HTML_TEXT_FORMAT)
        return txt_path
    if _has_content(txt_path):
        return txt_path
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        tmp = txt_path.with_name(f"{txt_path.name}.{os.getpid()}.tmp")
        proc = subprocess.run(
            [pdftotext, "-layout", "-enc", "UTF-8", str(doc_path), str(tmp)],
            check=False, capture_output=True, text=True,
        )
        if proc.returncode == 0 and _has_content(tmp):
            os.replace(tmp, txt_path)
            return txt_path
        tmp.unlink(missing_ok=True)
        sys.stderr.write(f"WARN: pdftotext failed on {doc_path.name} "
                         f"({proc.stderr.strip() or 'exit ' + str(proc.returncode)}); trying pypdf\n")
    # Fallback: pypdf (slower, less accurate on multi-column layouts)
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.stderr.write(
            "WARN: neither pdftotext nor pypdf could extract text. "
            "Install poppler-utils or `pip install pypdf`.\n"
        )
        return None
    try:
        reader = PdfReader(str(doc_path))
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as e:  # corrupt / encrypted PDF
        sys.stderr.write(f"WARN: pypdf failed on {doc_path.name}: {e}\n")
        return None
    if not text.strip():
        sys.stderr.write(f"WARN: no extractable text in {doc_path.name} (scanned?)\n")
        return None
    _write(txt_path, text)
    return txt_path


# ---------------------------------------------------------------------------
# CETS number normalisation + ref resolution
# ---------------------------------------------------------------------------

def normalize_num(s):
    """Coerce '5', '005', 'CETS 5', 'ETS no. 5', 'ETS 12A' into the form
    the Treaty Office uses ('005', '012A')."""
    if s is None:
        return None
    m = re.match(r"^(?:(?:cets|ets|s\.?t\.?c?\.?e\.?|treaty|convention)\s*)?(?:n[o°]?[.°]?\s*)?#?\s*"
                 r"0*([0-9]{1,3})\s?([a-z]?)$", str(s).strip().lower())
    return f"{int(m.group(1)):03d}{m.group(2).upper()}" if m else None


def _haystack(t) -> str:
    """The searchable text for one index record — shared by `lookup`
    and by the resolver used by fetch/text/... so they agree."""
    return " ".join(filter(None, [
        (t.get("Nom_commun_ENG") or ""),
        (t.get("Libelle_titre_ENG") or ""),
        (t.get("Mention") or ""),
    ])).lower()


def _alias_key(query: str):
    """The ALIASES key `query` matches, or None. "Macolin Convention" and
    "the Macolin Convention" match "macolin"."""
    q = " ".join(query.strip().lower().split())
    qs = re.sub(r"\s+", " ", re.sub(r"[^\w\s+]", " ", q)).strip()
    for c in (q, qs):
        c = re.sub(r"\s+plus$", "+", c)
        bare = re.sub(r"^the ", "", c)
        # "istanbulkonvensjonen" -> "istanbul"
        short = re.sub(r"(\s+(convention|treaty)|-?konvensjonen)$", "", bare)
        for k in (c, bare, short):
            if k in ALIASES:
                return k
    return None


def _alias_for(query: str):
    key = _alias_key(query)
    if key in _ALIAS_NOTE_KEYS:
        print(f"note: {ALIAS_NOTES[ALIASES[key]]}", file=sys.stderr)
    return ALIASES.get(key) if key else None


def _echr_protocol(query):
    """'009' for "ECHR P1", "ECHR Protocol No. 1", "Protocol 1 to the ECHR"."""
    q = " ".join(re.sub(r"[.,]", " ", query.lower()).split())
    name = r"(?:the )?(?:echr|emk|european convention on human rights)"
    num = r"(?:additional )?p(?:rotocol|rotokoll)? ?(?:no |nr )?(\d+(?: ?bis)?)"
    m = re.fullmatch(f"{name} {num}|{num} (?:to|of|til) {name}", q)
    return ECHR_PROTOCOLS.get((m.group(1) or m.group(2)).replace(" ", "")) if m else None


_TITLE_TAIL = re.compile(r"\s*\((?:c?ets|stc?e)\b[^()]*\)(?:\s*\(\*\))?\s*$")
# Words that do not tell one treaty from another.
_GENERIC = set("a an and au aux by de des du d en et europe european européen européenne convention "
               "conventions council conseil for from in l la le les no nr of on or pour relating "
               "concerning sur the to treaty agreement framework with cets ets ste stce "
               "additional protocol protocole additionnel".split())


def _norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower().replace("’", "'"))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _tokens(s):
    """Words, without a plural s ("refugees" = "refugee")."""
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[\w+]+", _norm(s))}


_GENERIC = {t for w in _GENERIC for t in _tokens(w)}


def _names(t):
    """Title (without its "(ETS No. 005)") and common name, English and French."""
    return {_TITLE_TAIL.sub("", _norm(t.get(k))) for k in
            ("Libelle_titre_ENG", "Nom_commun_ENG", "Libelle_titre_FRE", "Nom_commun_FRE")} - {""}


def _is_below(t, others, idx):
    """Is one of `others` the parent (or the parent's parent) of protocol `t`?"""
    by_num = {x.get("Numero_traite"): x for x in idx}
    seen = set()
    while t is not None:
        p = parent_number(t, by_num)
        if p is None or p in seen:
            return False
        if p in others:
            return True
        seen.add(p)
        t = by_num.get(p)
    return False


def parent_number(t, numbers):
    """The parent treaty's number if it is in the index: the Treaty Office
    has "0" for CETS 221 and "54" for ETS 081."""
    p = normalize_num(t.get("Numero_traite_parent"))
    return p if p in numbers else None


def match_names(idx, query):
    """The treaties a name fits, and those left out as protocols to them.
    An exact title or common name wins. Otherwise every distinctive word
    must be in the names."""
    q = _TITLE_TAIL.sub("", _norm(query))
    exact = [t for t in idx if q in _names(t)]
    if exact:
        return exact, []
    words = _tokens(q) - _GENERIC
    if not words:
        return [], []
    hits = [t for t in idx if words <= _tokens(" ".join(_names(t)))]
    if all(re.fullmatch(r"\d+(bis)?", w) for w in words):
        # "Protocol No. 1" with no convention named: the ECHR's protocols count too
        echr = {ECHR_PROTOCOLS.get(w) for w in words}
        hits += [t for t in idx if t["Numero_traite"] in echr and t not in hits]
    if re.search(r"protoco", q):
        return [t for t in hits if "protocol" in _norm(t.get("Libelle_titre_ENG"))], []
    nums = {t["Numero_traite"] for t in hits}
    below = [t for t in hits if _is_below(t, nums, idx)]
    return [t for t in hits if t not in below], below


def _list(treaties, limit=15):
    lines = [f"  {t['Numero_traite']}  {t.get('Libelle_titre_ENG')}" for t in treaties[:limit]]
    if len(treaties) > limit:
        lines.append(f"  … and {len(treaties) - limit} more")
    return "\n".join(lines)


def lookup_ref(query):
    """Resolve a free-form query to a CETS number ('005').

    Order of resolution:
      1. Direct numeric (5 / 005 / "ETS 005" / "ETS 12A")
      2. ECHR protocols by number, then the ALIASES dict (ECHR, Istanbul, ...)
      3. Names in the cached index (match_names)

    Returns (ref, score, source). Raises SystemExit if nothing matches, and,
    with the candidates, if the name fits several treaties: never a guess.
    """
    if query is None:
        raise SystemExit("lookup_ref: empty query")
    n = normalize_num(query)
    if n:
        return (n, 100, "numeric")
    alias = _echr_protocol(query) or _alias_for(query)
    if alias:
        return (alias, 100, "alias")
    hits, below = match_names(current_index(), query)
    if not hits:
        new = refresh_after_miss()
        if new is not None:
            hits, below = match_names(new, query)
    if not hits:
        raise SystemExit(f"No treaty matches '{query}' (searched {_index_description()}). "
                         "Try `coe.py lookup ...`.")
    if len(hits) > 1:
        hits.sort(key=lambda t: t["Numero_traite"])
        raise SystemExit(f"'{query}' fits {len(hits)} treaties; run again with the number of the one meant:\n"
                         + _list(hits))
    if below:
        print(f"note: '{query}' taken as {hits[0]['Numero_traite']}; its protocols also match:\n"
              + _list(below), file=sys.stderr)
    return (hits[0]["Numero_traite"], 100, "name")


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

def _index_description() -> str:
    try:
        mtime = INDEX_PATH.stat().st_mtime
    except OSError:
        return "no index"
    return "the cached index from " + time.strftime("%Y-%m-%d", time.localtime(mtime))


def _coverage_warning(err) -> None:
    print(f"COVERAGE WARNING: could not refresh the treaty index ({err}); using "
          f"{_index_description()}. Treaties added since then are missing from name "
          "lookups — tell the user.", file=sys.stderr)


_INDEX_REFRESHED = False


def current_index(lang=DEFAULT_LANG):
    """The treaty index, fetched live when there is none yet and refreshed
    when older than INDEX_MAX_AGE_DAYS. A failed refresh keeps the old index
    and prints a coverage warning."""
    global _INDEX_REFRESHED
    idx = load_index_or_die(lang=lang)
    age_days = (time.time() - INDEX_PATH.stat().st_mtime) / 86400
    if age_days > INDEX_MAX_AGE_DAYS and not _INDEX_REFRESHED:
        print(f"{_index_description()} is out of date — refreshing from the live API …", file=sys.stderr)
        try:
            idx = refresh_index(lang=lang)
            _INDEX_REFRESHED = True
        except (urllib.error.URLError, OSError, ValueError, ServiceUnavailable) as e:
            _coverage_warning(e)
    return idx


def refresh_after_miss(lang=DEFAULT_LANG):
    """A lookup found nothing: refresh once (unless already done in this run)
    and return the new index, or None if nothing changed."""
    global _INDEX_REFRESHED
    if _INDEX_REFRESHED:
        return None
    print("no match in the cached index — refreshing from the live API …", file=sys.stderr)
    try:
        idx = refresh_index(lang=lang)
        _INDEX_REFRESHED = True
        return idx
    except (urllib.error.URLError, OSError, ValueError, ServiceUnavailable) as e:
        _coverage_warning(e)
        return None


def refresh_index(lang=DEFAULT_LANG):
    """Fetch the full treaty list from the API and write index.json."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    body = {
        "CodePays": None,
        "NumsSte": [],
        "AnneeOuverture": None,
        "AnneeVigueur": None,
        "CodeLieuSTE": None,
        "CodeMatieres": [],
        "TitleKeywords": [],
    }
    print("fetching api/traites/search …", file=sys.stderr)
    data = api_post("api/traites/search", body, lang=lang)
    print(f"received {len(data)} treaties", file=sys.stderr)
    _dump_json(INDEX_PATH, data)
    print(f"wrote {INDEX_PATH}", file=sys.stderr)
    return data


def cmd_index(args):
    """Build/refresh the master treaty index."""
    if _has_content(INDEX_PATH) and not args.refresh:
        idx = _load_json(INDEX_PATH)
        print(f"index already cached: {len(idx)} treaties at {INDEX_PATH}")
        print("(use --refresh to rebuild from the live API)")
        return
    refresh_index(lang=args.lang)


def load_index_or_die(lang=DEFAULT_LANG):
    """The cached index; fetched live first if there is none (every new
    cloud session starts without one). No snapshot ships with the skill."""
    global _INDEX_REFRESHED
    if not _has_content(INDEX_PATH):
        try:
            idx = refresh_index(lang=lang)
            _INDEX_REFRESHED = True
            return idx
        except ServiceUnavailable:
            raise
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise SystemExit(f"Could not fetch the treaty index from the Treaty Office ({e}).")
    return _load_json(INDEX_PATH)


def find_treaty_in_index(idx, ref):
    for t in idx:
        if t.get("Numero_traite") == ref:
            return t
    return None


def resolve_treaty(ref_query, lang=DEFAULT_LANG):
    """Resolve a query to (ref, record). The cached index is refreshed from
    the live API when it is older than INDEX_MAX_AGE_DAYS (its document
    URLs decide whether a cached PDF is still current), and when the number
    is not in it — new CETS numbers appear a few times a year. A failed
    age refresh keeps the old index."""
    idx = current_index(lang=lang)
    ref, _, _ = lookup_ref(ref_query)
    t = find_treaty_in_index(idx, ref)
    if t is None:
        idx = refresh_after_miss(lang=lang) or idx
        t = find_treaty_in_index(idx, ref)
    if t is None:
        raise SystemExit(f"ref {ref} not in index (live index has {len(idx)} treaties, "
                         f"highest number {max(x.get('Numero_traite') or '000' for x in idx)})")
    return ref, t


# ---------------------------------------------------------------------------
# Per-treaty meta + payloads
# ---------------------------------------------------------------------------

def treaty_dir(ref):
    d = TREATIES_DIR / ref
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_meta(ref, treaty):
    """Promote a slim subset of fields to meta.json for fast lookup."""
    meta = {k: treaty.get(k) for k in META_FIELDS}
    meta["source_url"] = (
        f"https://www.coe.int/en/web/conventions/full-list"
        f"?module=treaty-detail&treatynum={ref}"
    )
    p = treaty_dir(ref) / "meta.json"
    _dump_json(p, meta)
    return p


def cmd_lookup(args):
    """Fuzzy / alias-based search of the cached index."""
    idx = current_index()
    hits = _lookup_hits(idx, args)
    if not hits:
        new = refresh_after_miss()
        if new is not None:
            hits = _lookup_hits(new, args)
    if not hits:
        print(f"no match for '{args.query}' (searched {_index_description()})")
        return
    for score, ref, title in hits[: args.limit]:
        print(f"  {ref}  {title}")
    if len(hits) > args.limit:
        print(f"{args.limit} of {len(hits)} shown, best match first: --limit {len(hits)} for all, or add a word")


def _lookup_hits(idx, args):
    q = args.query.strip().lower()
    n = normalize_num(args.query)
    alias = _echr_protocol(args.query) or _alias_for(args.query)
    named = {t["Numero_traite"] for t in match_names(idx, args.query)[0]}
    words = [w for w in q.split() if not _tokens(w) <= _GENERIC]
    scored = {}  # ref -> (score, label)

    def label(t):
        common = t.get("Nom_commun_ENG") or ""
        title = t.get("Libelle_titre_ENG") or ""
        return f"{common} — {title}" if common and common != title else title

    for t in idx:
        ref = t.get("Numero_traite")
        haystack = _haystack(t)
        score = 0
        if n and ref == n:
            score = 1000
        if alias and ref == alias:
            score = max(score, 1000)
        if ref in named:
            score = max(score, 500)
        if q in haystack:
            score += 100
        for w in words:
            if w in haystack:
                score += 5
        if score:
            scored[ref] = (score, bool(t.get("Numero_traite_parent")), label(t))
    # best first; among equals a treaty before its protocols, then the shortest title
    return [(s, ref, lbl) for ref, (s, _, lbl) in sorted(scored.items(), key=lambda x: (-x[1][0], x[1][1], len(x[1][2])))]


def closed(t):
    """{"closed": …} for a protocol that nobody can join any more, such as
    ECHR Protocols 9 and 11; {} for the rest."""
    day = (t.get("Date_closed_to_legal_act") or "")[:10]
    parent = t.get("Numero_traite_parent")
    return {"closed": f"closed to signature and ratification since {day}: an amending protocol that has taken effect, or one that was "
                      "replaced" + (f". For the law in force read the treaty it belongs to ({parent})" if parent else "")
                      + ". Tell the user."} if day else {}


def _state_key(name):
    want = _fold_name(name)
    return {"turkey": "turkiye", "czechia": "czech republic", "uk": "united kingdom", "macedonia": "north macedonia"}.get(want, want)


def known_state(ref, name, lang):
    """What the treaty's own signature list says of the State ("Norway has
    neither signed nor ratified it."), or None when it does not have the name
    or cannot be read."""
    want = _state_key(name)
    try:
        sigs = api_get("api/signatures", {"NumSte": ref}, lang=lang)
    except (Exception, SystemExit):
        return None
    rows = {row.get("LibPaysOrga") or "": row for bucket in sigs or [] if isinstance(bucket, list) for row in bucket}
    name = next((n for n in rows if _fold_name(n) == want), None) or next((n for n in rows if want in _fold_name(n)), None)
    if not name:
        return None
    says = {"parties": "is a party to it", "consented": "has ratified it, but it is not in force for it yet",
            "signed_only": "has signed it, but not ratified", "former": "is no longer a party to it",
            "no_action": "has neither signed nor ratified it"}
    return name, says[_row_status(rows[name], _dt.date.today().isoformat())]


def print_state(txt_path, name, known=None):
    """One state's part of a signatures or declarations file. known(name)
    tells, when there is nothing, whether the name itself is right, and where
    that State stands."""
    want = _state_key(name)
    out, on = [], False
    for line in _read(Path(txt_path)).split("\n"):
        head = re.match(r"=== (.+) ===$", line)
        row = re.match(r"  (\S.*?)\s{2,}", line)
        note = re.match(r"      note \((.+?)\): ", line)
        if head and head.group(1) not in ("Member states", "Non-member states", "Organisations"):
            on = want in _fold_name(head.group(1))
        elif head:
            on = False
        elif row and not line.startswith("  [") and not line.startswith("      "):
            on = want in _fold_name(row.group(1))
        elif note:
            on = want in _fold_name(note.group(1))
        if on:
            out.append(line)
    if not out and known and (listed := known(name)):
        print(f"\n{listed[0]} has no declarations or reservations to this treaty in the Council of Europe's list. It {listed[1]}.")
        return
    print("\n" + ("\n".join(out).rstrip() or f"Nothing for {name!r}: check the name as the Council of Europe writes it (English) in {txt_path}"))


def _fold_name(s):
    s = unicodedata.normalize("NFKD", s.casefold().strip())
    return "".join(c for c in s if not unicodedata.combining(c))


def _pick_url(t, field: str, lang: str):
    """Return (url, lang_used) for a document field ('traite' or
    'rapex'), falling back to English — and saying so — when the
    requested language is not published."""
    code = LANG_CODE.get(lang, "ENG")
    url = t.get(f"Lien_pdf_{field}_{code}")
    if url:
        return url, lang
    url = t.get(f"Lien_pdf_{field}_ENG")
    if url and lang != "en":
        print(f"note: no {lang} version of the {'treaty text' if field == 'traite' else 'Explanatory Report'} "
              f"for {t.get('Numero_traite')}; using the English one (saved as *.en.*)", file=sys.stderr)
        return url, "en"
    return url, lang


def cmd_text(args):
    """Download the treaty text for one ref + extract."""
    ref, t = resolve_treaty(args.ref, lang=args.lang)
    write_meta(ref, t)
    url, lang_used = _pick_url(t, "traite", args.lang)
    if not url:
        raise SystemExit(f"treaty {ref}: no document URL in index ({t.get('Libelle_titre_ENG')})")
    stem = treaty_dir(ref) / f"text.{lang_used}"
    doc, kind = download_document(url, stem)
    txt = extract_text(doc, kind)
    print(json.dumps({
        "ref": ref,
        "title": t.get("Libelle_titre_ENG"),
        **closed(t),
        "lang": lang_used,
        "format": kind,
        "document": str(doc),
        "txt": str(txt) if txt else None,
        "source_url": url,
    }, indent=2, ensure_ascii=False))


def cmd_report(args):
    """Download the Explanatory Report for one ref + extract."""
    ref, t = resolve_treaty(args.ref, lang=args.lang)
    write_meta(ref, t)
    url, lang_used = _pick_url(t, "rapex", args.lang)
    if not url:
        print(f"treaty {ref}: no Explanatory Report published "
              f"({t.get('Libelle_titre_ENG')})", file=sys.stderr)
        return
    stem = treaty_dir(ref) / f"report.{lang_used}"
    doc, kind = download_document(url, stem)
    txt = extract_text(doc, kind)
    print(json.dumps({
        "ref": ref,
        "kind": "explanatory_report",
        "lang": lang_used,
        "format": kind,
        "document": str(doc),
        "txt": str(txt) if txt else None,
        "source_url": url,
    }, indent=2, ensure_ascii=False))


# The API's AbrevConsent. The Treaty Office's own legend could not be read when
# this was written (coe.int blocks scripts); the reading fits the data: "a" and
# "su" rows have no signature date, "s" rows have the same date twice.
CONSENT_LABELS = {"a": "acc", "su": "succ", "s": "def.sig"}


def _day(row, key):
    return (row.get(key) or "")[:10]


def _row_note(row):
    """The Treaty Office's footnote to a row; it sends "Null" for none."""
    n = " ".join(_strip_html(row.get("LibelleRenvoiActe")).split())
    return "" if n.lower() == "null" else n


def _row_status(row, today):
    """parties | former | consented | signed_only | no_action, as of `today`."""
    eif, end = _day(row, "DateEntreeVigueur"), _day(row, "DateEffetDenonciation")
    if end and end <= today:
        return "former"
    if _day(row, "DateConsentement"):
        return "parties" if eif and eif <= today else "consented"
    return "signed_only" if _day(row, "DateSignature") else "no_action"


def _signature_counts(sigs, today=None):
    today = today or _dt.date.today().isoformat()
    counts = dict.fromkeys(("parties", "consented", "signed_only", "former", "no_action"), 0)
    for bucket in sigs if isinstance(sigs, list) else []:
        for row in bucket if isinstance(bucket, list) else []:
            counts[_row_status(row, today)] += 1
    return counts


def _format_signatures(sigs, today=None):
    """Reduce the deeply-nested signatures payload to a grep-friendly
    plain-text table. The API returns three buckets (member states,
    non-member states, organisations) inside an outer list."""
    today = today or _dt.date.today().isoformat()
    lines = []
    if not isinstance(sigs, list):
        return ""
    tags = {"former": "[no longer a party]", "consented": "[not in force for it yet]",
            "no_action": "(no action)"}
    bucket_names = ["Member states", "Non-member states", "Organisations"]
    for i, bucket in enumerate(sigs):
        name = bucket_names[i] if i < len(bucket_names) else f"Group {i}"
        if not isinstance(bucket, list) or not bucket:
            continue
        lines.append(f"\n=== {name} ===")
        for row in bucket:
            country = row.get("LibPaysOrga") or row.get("CodePays") or "?"
            how, sig_how = row.get("AbrevConsent") or "", row.get("AbrevSig") or ""
            consent = CONSENT_LABELS.get(how, f"rat({how})" if how else "rat")
            sig = "sig" if sig_how in ("", "s", "a") else f"sig({sig_how})"
            note = [f"{label}={_day(row, key)}" for label, key in (
                (sig, "DateSignature"), (consent, "DateConsentement"), ("eif", "DateEntreeVigueur"),
                ("end-notified", "DateDenonciation"), ("end", "DateEffetDenonciation"),
                ("suspended", "DateSuspension")) if _day(row, key)]
            status = _row_status(row, today)
            if status in tags:
                note.append(tags[status])
            flags = [f for f, key in (("R", "Reserves"), ("D", "Declarations"), ("O", "Objections"),
                                      ("T", "Territoires"), ("C", "Communications"), ("A", "Autorites"))
                     if row.get(key)]
            tag = f"[{''.join(flags)}]" if flags else "   "
            lines.append(f"  {country:<40} {tag} " + " ".join(note))
            if _row_note(row):
                lines.append(f"      note ({country}): {_row_note(row)}")
    return "\n".join(lines).lstrip() + "\n"


def cmd_signatures(args):
    """Download the chart of signatures and ratifications for one ref."""
    ref, t = resolve_treaty(args.ref, lang=args.lang)
    write_meta(ref, t)
    print(f"fetching signatures for {ref} …", file=sys.stderr)
    sigs = api_get("api/signatures", {"NumSte": ref}, lang=args.lang)
    p_json = treaty_dir(ref) / f"signatures.{args.lang}.json"
    _dump_json(p_json, sigs)
    p_txt = treaty_dir(ref) / f"signatures.{args.lang}.txt"
    _write(p_txt, _format_signatures(sigs))
    print(json.dumps({
        "ref": ref,
        "title": t.get("Libelle_titre_ENG"),
        **closed(t),
        "counts_today": _signature_counts(sigs),
        "json": str(p_json),
        "txt": str(p_txt),
        "source_url": (
            f"https://www.coe.int/en/web/conventions/full-list"
            f"?module=signatures-by-treaty&treatynum={ref}"
        ),
    }, indent=2, ensure_ascii=False))
    if getattr(args, "state", None):
        print_state(p_txt, args.state)


def _strip_html(s):
    """A declaration's HTML as text, by the same rules as the documents."""
    if not isinstance(s, str):
        return ""
    return _html_to_text(s).strip()


def _article_key(art: str):
    """Sort articles numerically ('2' before '10'), keeping non-numeric
    labels such as 'Ex-25' after the numbered ones."""
    m = re.match(r"^\s*(\d+)", art or "")
    return (0, int(m.group(1)), art) if m else (1, 0, art or "")


def _merge_declarations(decls):
    """One entry per declaration: the API repeats it, whole, for every
    article it concerns. `numero_Article` becomes "44, 59, 78"."""
    merged = {}
    for i, d in enumerate(decls or []):
        merged.setdefault(d.get("numero_Declaration") or f"row {i}", []).append(d)
    out = []
    for rows in merged.values():
        arts = sorted({(r.get("numero_Article") or "").strip() for r in rows} - {"", "0"}, key=_article_key)
        out.append({**rows[0], "numero_Article": ", ".join(arts)})
    return out


def _format_declarations(decls):
    """Group declarations by state, then by article, in a grep-friendly
    plain-text layout."""
    if not isinstance(decls, list):
        return ""
    by_state = {}
    for d in _merge_declarations(decls):
        cp = d.get("code_Pays") or {}
        state = cp.get("Value") if isinstance(cp, dict) else None
        org = (d.get("code_Organisation") or {}).get("Libelle")
        if isinstance(org, str) and org.strip().lower() in ("", "null"):
            org = None  # the API sends the literal string "Null" for "no organisation"
        key = state or org or "(no state)"
        by_state.setdefault(key, []).append(d)
    out = []
    for state in sorted(by_state):
        out.append(f"\n=== {state} ===")
        items = by_state[state]

        def sortkey(it):
            return (_article_key(it.get("numero_Article") or ""), it.get("date_Effet") or "")
        for d in sorted(items, key=sortkey):
            nature = d.get("nature_Dec") or ""
            article = d.get("numero_Article") or ""
            eff = (d.get("date_Effet") or "")[:10]
            until = (d.get("date_Effet_Retrait") or "")[:10]
            where = f"art. {article}" if article else "(no article given)"
            head = f"  [{nature}] {where}  effect={eff}"
            if until:
                head += f"  until={until}"
            txt = _strip_html(d.get("texte_Decl") or "")
            # The Treaty Office keeps the first date when a text is reworded.
            if re.search(r"\b(?:and|as) (?:modified|amended) by\b", txt.split("\n")[0]):
                head += "  [reworded later: effect= is the original's date, see the text]"
            out.append(head)
            for line in txt.split("\n"):
                if line.strip():
                    out.append(f"      {line.strip()}")
            out.append("")
    return "\n".join(out).lstrip() + "\n"


def cmd_declarations(args):
    """Download all declarations and reservations for one ref.

    The API requires `codeNature`. Passing 0 returns every kind
    (declaration, reservation, derogation, denunciation, withdrawal,
    territorial application, ...)."""
    ref, t = resolve_treaty(args.ref, lang=args.lang)
    write_meta(ref, t)
    print(f"fetching declarations for {ref} …", file=sys.stderr)
    decls = api_get(
        "api/conventions/getDeclarations",
        {"numSte": ref, "codeNature": 0},
        lang=args.lang,
    )
    p_json = treaty_dir(ref) / f"declarations.{args.lang}.json"
    _dump_json(p_json, decls)
    p_txt = treaty_dir(ref) / f"declarations.{args.lang}.txt"
    _write(p_txt, _format_declarations(decls))
    # Tally by nature for the summary line
    natures = {}
    distinct = _merge_declarations(decls)
    for d in distinct:
        natures[d.get("nature_Dec") or "?"] = natures.get(d.get("nature_Dec") or "?", 0) + 1
    print(json.dumps({
        "ref": ref,
        "title": t.get("Libelle_titre_ENG"),
        **closed(t),
        "count": len(distinct),
        "by_nature": natures,
        "json": str(p_json),
        "txt": str(p_txt),
        "source_url": (
            f"https://www.coe.int/en/web/conventions/full-list"
            f"?module=declarations-by-treaty&numSte={ref}"
        ),
    }, indent=2, ensure_ascii=False))
    if getattr(args, "state", None):
        print_state(p_txt, args.state, known=lambda name: known_state(ref, name, args.lang))


def cmd_fetch(args):
    """Combo: resolve a name/number, then pull all four artefacts."""
    ref, score, source = lookup_ref(args.ref)
    print(f"resolved '{args.ref}' -> {ref} (via {source}, score {score})", file=sys.stderr)
    sub = argparse.Namespace(ref=ref, lang=args.lang, state=None)
    # The documents and the data come from two hosts: one that refuses must
    # not cost the other.
    missing = []
    for name, step in (("text", cmd_text), ("report", cmd_report), ("signatures", cmd_signatures), ("declarations", cmd_declarations)):
        try:
            step(sub)
        except (SystemExit, urllib.error.URLError, OSError) as e:
            missing.append(name)
            print(f"MISSING: {name}: {e}", file=sys.stderr)
    if missing:
        print(f"NOT FETCHED: {', '.join(missing)}. Say so to the user.")
        return 1


def cmd_show(args):
    """Cat a previously cached extracted-text file."""
    ref, _, _ = lookup_ref(args.ref)
    suffix = {
        "text":         f"text.{args.lang}.txt",
        "report":       f"report.{args.lang}.txt",
        "signatures":   f"signatures.{args.lang}.txt",
        "declarations": f"declarations.{args.lang}.txt",
        "meta":         "meta.json",
    }.get(args.kind)
    if suffix is None:
        raise SystemExit(f"unknown kind: {args.kind}")
    p = treaty_dir(ref) / suffix
    english = treaty_dir(ref) / suffix.replace(f".{args.lang}.", ".en.")
    if not _has_content(p) and _has_content(english):
        print(f"[not cached in {args.lang}: this is the English]", file=sys.stderr)
        p = english
    if not _has_content(p):
        raise SystemExit(f"not cached: {p}\n(run `coe.py fetch {ref}` first)")
    sys.stdout.write(_read(p))


# ---------------------------------------------------------------------------
# argparse plumbing
# ---------------------------------------------------------------------------

def main():
    # Treaty titles and declaration texts contain characters outside
    # cp1252; never let the console encoding turn a successful fetch
    # into a crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        prog="coe.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("index", help="build/refresh the master treaty index")
    p.add_argument("--refresh", action="store_true",
                   help="re-download even if cached")
    p.add_argument("--lang", default=DEFAULT_LANG, choices=list(LANG_CODE))
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("lookup", help="fuzzy-search the cached index")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_lookup)

    for name, func, helptext in [
        ("text",         cmd_text,         "download treaty text (PDF, or HTML for some translations)"),
        ("report",       cmd_report,       "download Explanatory Report"),
        ("signatures",   cmd_signatures,   "download chart of signatures and ratifications"),
        ("declarations", cmd_declarations, "download declarations and reservations"),
    ]:
        p = sub.add_parser(name, help=helptext)
        p.add_argument("ref", help="CETS number or name (e.g. 005, ECHR, 'Istanbul Convention')")
        p.add_argument("--lang", default=DEFAULT_LANG, choices=list(LANG_CODE))
        if name in ("signatures", "declarations"):
            p.add_argument("--state", help="print this state's part of the file too (its English name: Norway)")
        p.set_defaults(func=func)

    p = sub.add_parser("fetch", help="resolve and download all four artefacts")
    p.add_argument("ref")
    p.add_argument("--lang", default=DEFAULT_LANG, choices=list(LANG_CODE))
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("show", help="cat a cached extracted-text file")
    p.add_argument("ref")
    p.add_argument("--kind", default="text",
                   choices=["text", "report", "signatures", "declarations", "meta"])
    p.add_argument("--lang", default=DEFAULT_LANG, choices=list(LANG_CODE))
    p.set_defaults(func=cmd_show)

    args = ap.parse_args()
    try:
        return args.func(args)
    except ServiceUnavailable as e:
        print(f"TREATY OFFICE DATA SERVICE UNAVAILABLE: {e.url} {e.detail}.", file=sys.stderr)
        print("This is an outage on the Council of Europe's side (coe.int's own treaty "
              "pages stay on 'Loading...' too), not a block of this IP. Try again later; "
              "cached treaties still work.", file=sys.stderr)
        return 7
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code} from {e.url}: {e.reason}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise SystemExit(f"Network error: {e}")


if __name__ == "__main__":
    sys.exit(main())
