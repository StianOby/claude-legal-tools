#!/usr/bin/env python3
"""
hudoc.py — Pure-HTTP CLI for the European Court of Human Rights HUDOC database.

HUDOC has no official API documentation, but it exposes stable endpoints
(undocumented but used by every browser session against hudoc.echr.coe.int):

  GET /app/query/results       JSON metadata + Lucene-style search.
                               REQUIRES the X-Requested-With: XMLHttpRequest
                               header — the CDN serves a 404 without it.
  GET /app/conversion/docx/html/body?library=ECHR&id=<itemid>
                               The HTML HUDOC's reading view shows; the
                               text source. No auth needed.
  GET /app/conversion/pdf/?library=ECHR&id=<itemid>
                               The official PDF; text fallback for
                               PDF-only items. No auth needed.

Subcommands:
  search    Lucene-style query, returns JSON list of itemids + metadata.
  resolve   Map a "human" reference (case name, application number) to an
            itemid. Pick the best language version + originating body.
  metadata  Full metadata for a known itemid or resolved reference.
  fetch     Extract the plain text of a judgment (from HUDOC's HTML, or the
            PDF when there is no HTML), or download the official PDF.
  citations List every ECtHR case this judgment cites (parsed from the
            `scl` Strasbourg-case-law field).
  show      cat the cached extracted text of a previously fetched item.

Examples:
  hudoc.py search 'docname:"big brother watch"'
  hudoc.py search '(article="8") AND (conclusion:"Violation of Article 8") AND (doctypebranch:GRANDCHAMBER)' --sort 'kpdate Descending' -n 10
  hudoc.py resolve "Big Brother Watch v. UK"
  hudoc.py metadata 001-210077
  hudoc.py fetch 001-210077 --format text
  hudoc.py fetch "Big Brother Watch v. UK" --format pdf -o bbw.pdf
  hudoc.py citations 001-210077

Cache lives in `~/.cache/hudoc/items/<itemid>/` (or $HUDOC_CACHE_DIR) and is reused on every call,
so a workflow like search→fetch→citations only hits the network once per
artifact.
"""

from __future__ import annotations

import argparse
import gzip
import http.client
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import urllib.error
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from source_text import clean_controls, EM, EM_END, STRONG, STRONG_END, finish, superscript

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------

_default_cache = Path.home() / ".cache" / "hudoc"
CACHE_DIR = Path(os.environ.get("HUDOC_CACHE_DIR", _default_cache))
ITEMS_DIR = CACHE_DIR / "items"
SEARCH_DIR = CACHE_DIR / "searches"

BASE = "https://hudoc.echr.coe.int"
QUERY_URL = f"{BASE}/app/query/results"
PDF_URL = f"{BASE}/app/conversion/pdf/"
# The HTML that HUDOC's own reading view shows. HUDOC renders it from the
# DOCX with a full Word converter, so heading and list numbers, line breaks
# and non-breaking hyphens come out right — the text source of choice.
HTML_URL = f"{BASE}/app/conversion/docx/html/body"
WEB_URL = f"{BASE}/eng?i="  # human-friendly URL Claude should cite

# Cloudflare in front of HUDOC sometimes answers "Just a moment…" (HTTP 403)
# instead of data. Which requests it challenges changes from minute to minute:
# on 2026-09-28 the same agent string from the same machine passed four times
# in a row and was challenged eight times in a row a minute apart, for curl
# and urllib alike, and waiting 4 + 10 s and retrying did not help. No agent
# string passes reliably, so _http_get() only detects a challenge and says so.
# $HUDOC_USER_AGENT overrides the string.
USER_AGENT = os.environ.get("HUDOC_USER_AGENT") or (
    "hudoc-skill/1.6.3 (+https://github.com/StianOby/claude-legal-tools)"
)

# Default field set: everything the HUDOC UI itself exposes for a result row,
# plus the citation-relevant fields. Trimmed down via --select if needed.
DEFAULT_FIELDS = [
    "itemid",
    "docname",
    "appno",
    "respondent",
    "article",
    "kpdate",
    "judgementdate",
    "doctypebranch",
    "doctype",
    "documentcollectionid2",
    "importance",
    "languageisocode",
    "conclusion",
    "ecli",
    "violation",      # Articles found violated ("8;8-1;10")
    "nonviolation",   # Articles found not violated
    "scl",            # Strasbourg case-law cited
    "sclappnos",      # appnos of the cases in scl, Series A ones included
    "extractedappno", # all appnos referenced in the document
    "externalsources",  # other sources cited (Venice Commission, domestic reports …)
    "kpthesaurus",
    "originatingbody",
    "issue",
    "representedby",
    "rulesofcourt",
    "separateopinion",
    "publishedby",    # report reference: "A161", "Reports of Judgments and Decisions 2003-VIII"
    "isplaceholder",  # True: an empty stub for a language version that does not exist
]

# What a result must include to even be considered. ECHR is the public
# Court collection; CASELAW pulls in Commission docs as well.
SITE_FILTER = "(contentsitename=ECHR)"

# A few well-known doctypebranch / doctype codes — useful for filter docs.
DOCTYPEBRANCH = {
    "GRANDCHAMBER": "Grand Chamber judgment",
    "CHAMBER":      "Chamber judgment",
    "COMMITTEE":    "Committee judgment / decision",
    "ADMISSIBILITY":"Admissibility decision",
    "ADMISSIBILITYCOM": "Committee admissibility decision",
    "COMMUNICATEDCASES": "Communicated case",
    "OPINIONS":     "Advisory opinion (Protocol No. 16)",
    "PANELREFUSALS": "Refusal of an advisory-opinion request (Protocol No. 16)",
    "OTHERREQUESTS": "Other advisory-opinion document (Protocol No. 16)",
    "ARTICLE47":    "Advisory opinion (Article 47)",
    "MERITS":       "Committee of Ministers resolution on the merits (former Art. 32)",
    "EXECUTION":    "Committee of Ministers resolution on execution",
    "CLIN":         "Case-Law Information Note legal summary",
}

LANG_PREFERENCE_DEFAULT = ["ENG", "FRE"]  # English first, French fallback


# ---------------------------------------------------------------------------
# Atomic, validated file helpers
# ---------------------------------------------------------------------------

def _has_content(p: Path) -> bool:
    try:
        return p.stat().st_size > 0
    except OSError:
        return False


def _write_bytes(p: Path, data: bytes) -> None:
    """Write via a temp file + rename so an interrupted download never
    leaves a partial file that later counts as a cache hit."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _write_text(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------

class ChallengeError(RuntimeError):
    """HUDOC's Cloudflare answered with a "Just a moment…" page."""


def _decoded(resp) -> bytes:
    """Body of a response, un-gzipped if the server compressed it. The HTML
    rendition of a judgment is about four times smaller gzipped."""
    raw = resp.read()
    if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
        raw = gzip.decompress(raw)
    return raw


def _http_get(url: str, *, accept: str = "application/json", retries: int = 3) -> bytes:
    """GET with the magic XHR header. Returns raw bytes. Retries on 500 errors."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Encoding": "gzip",
            "Referer": f"{BASE}/eng",
            # Without this header the CDN serves a 404 page for /app/query/*
            # and a few other endpoints. With it, the JSON API just works.
            "X-Requested-With": "XMLHttpRequest",
        },
    )
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return _decoded(resp)
        except urllib.error.HTTPError as e:
            # Retry on 500+ server errors; give up on client errors (4xx)
            if e.code >= 500 and attempt <= retries:
                wait = 2 ** (attempt - 1)  # exponential backoff: 1s, 2s, 4s
                print(f"HTTP {e.code}, retrying in {wait}s ({attempt}/{retries})...", file=sys.stderr)
                time.sleep(wait)
                continue
            raw = _decoded(e)
            if e.code == 403 and (b"Just a moment" in raw
                                  or (e.headers.get("cf-mitigated") or "").lower() == "challenge"):
                raise ChallengeError(
                    "HUDOC answered with a Cloudflare challenge page (HTTP 403, "
                    "\"Just a moment…\"), not data. This is not a missing document: "
                    "try again in a few minutes, and tell the user if it persists."
                ) from None
            body = raw[:300].decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {e.code} from {url}: {body}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt <= retries:
                time.sleep(2 ** (attempt - 1))
                continue
            raise RuntimeError(f"Network error fetching {url}: {e}") from None


def _query(
    lucene_query: str,
    *,
    fields: Iterable[str] = DEFAULT_FIELDS,
    sort: str = "",
    start: int = 0,
    length: int = 20,
) -> dict:
    """Run a search against HUDOC. `lucene_query` is appended to SITE_FILTER."""
    full_query = f"{SITE_FILTER} AND ({lucene_query})" if lucene_query else SITE_FILTER
    params = [
        ("query", full_query),
        ("select", ",".join(fields)),
        ("sort", sort),
        ("start", str(start)),
        ("length", str(length)),
    ]
    url = QUERY_URL + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    raw = _http_get(url)
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        snippet = raw[:200].decode("utf-8", errors="replace")
        raise RuntimeError(f"HUDOC did not return JSON. First bytes: {snippet}")


def _flatten_columns(api_result: dict) -> list[dict]:
    """Pull the inner column dicts out of the HUDOC API response."""
    return [r["columns"] for r in api_result.get("results", [])]


# ---------------------------------------------------------------------------
# Resolve human references → itemid
# ---------------------------------------------------------------------------

# Itemids look like NNN-NNNNNN (e.g. 001-57619, 003-8420063-11915360).
ITEMID_RE = re.compile(r"^\d{3}-\d+(?:-\d+)?$")
# European Case Law Identifiers, e.g. ECLI:CE:ECHR:1989:0707JUD001403888
ECLI_RE = re.compile(r"^ECLI:CE:ECHR:\d{4}:\d{4}[A-Z]{3}\d{9,12}$", re.IGNORECASE)
# Advisory-opinion request numbers: A47-2008-001 (Article 47), P16-2018-001
# (Protocol No. 16).
ADVOP_RE = re.compile(r"^(?:A47|P16)-\d{4}-\d{3}$", re.IGNORECASE)
# Legal summaries of advisory opinions carry the opinion's own doctype
# (ADVPRO16OPENG …); only the title tells them apart.
_SUMMARY_TITLE_RE = re.compile(r"^\s*(?:legal summary|résumé juridique)", re.IGNORECASE)


# Application numbers are NUMBER/YY (e.g. 14038/88), alone or in a list:
# "no. 14038/88", "nos. 58170/13, 62322/14 and 24960/15", "Application
# no. 14038/88", "requête no 14038/88", "n° 14038/88".
_APPNO_PREFIX_RE = re.compile(
    r"^(?:(?:application|app\.|requête|req\.)\s*)?(?:nos?\.?|n[°º]s?\.?)?\s*", re.IGNORECASE)
_APPNO_ANY_RE = re.compile(r"(?<![\d/])\d{1,6}/\d{2}(?![\d/])")
_APPNO_LIST_RE = re.compile(r"^\d{1,6}/\d{2}(?:\s*(?:;|,|&|\band\b|\bet\b)\s*\d{1,6}/\d{2})*$", re.IGNORECASE)


# "https://hudoc.echr.coe.int/eng?i=001-57619", "…#{"itemid":["001-57619"]}".
_LINK_RE = re.compile(r"hudoc\.echr\.coe\.int/\S*?(\d{3}-\d+(?:-\d+)?)", re.IGNORECASE)


def looks_like_itemid(s: str) -> bool:
    return bool(ITEMID_RE.match(s.strip()))


def appnos_in(s: str) -> list[str]:
    """Application numbers when `s` is nothing but one or a list of them,
    optionally after "no." / "nos." / "Application no."; else []."""
    rest = _APPNO_PREFIX_RE.sub("", s.strip(), count=1).rstrip(" .")
    return _APPNO_ANY_RE.findall(rest) if _APPNO_LIST_RE.match(rest) else []


# Respondent states as HUDOC codes them (ISO 3166 alpha-3), keyed by the
# lower-cased English and French names used in case titles.
RESPONDENT_CODES = {
    "ALB": ["albania", "albanie"],
    "AND": ["andorra", "andorre"],
    "ARM": ["armenia", "arménie"],
    "AUT": ["austria", "autriche"],
    "AZE": ["azerbaijan", "azerbaïdjan"],
    "BEL": ["belgium", "belgique"],
    "BIH": ["bosnia and herzegovina", "bosnie-herzégovine"],
    "BGR": ["bulgaria", "bulgarie"],
    "HRV": ["croatia", "croatie"],
    "CYP": ["cyprus", "chypre"],
    "CZE": ["czech republic", "czechia", "république tchèque", "tchéquie"],
    "DNK": ["denmark", "danemark"],
    "EST": ["estonia", "estonie"],
    "FIN": ["finland", "finlande"],
    "FRA": ["france"],
    "GEO": ["georgia", "géorgie"],
    "DEU": ["germany", "allemagne"],
    "GRC": ["greece", "grèce"],
    "HUN": ["hungary", "hongrie"],
    "ISL": ["iceland", "islande"],
    "IRL": ["ireland", "irlande"],
    "ITA": ["italy", "italie"],
    "LVA": ["latvia", "lettonie"],
    "LIE": ["liechtenstein"],
    "LTU": ["lithuania", "lituanie"],
    "LUX": ["luxembourg"],
    "MLT": ["malta", "malte"],
    "MDA": ["moldova", "republic of moldova", "république de moldova", "moldavie"],
    "MCO": ["monaco"],
    "MNE": ["montenegro", "monténégro"],
    "NLD": ["netherlands", "pays-bas"],
    "MKD": ["north macedonia", "former yugoslav republic of macedonia", "macedonia",
            "macédoine du nord", "ex-république yougoslave de macédoine", "fyrom"],
    "NOR": ["norway", "norvège"],
    "POL": ["poland", "pologne"],
    "PRT": ["portugal"],
    "ROU": ["romania", "roumanie"],
    "RUS": ["russia", "russian federation", "russie", "fédération de russie"],
    "SMR": ["san marino", "saint-marin"],
    "SRB": ["serbia", "serbie"],
    "SVK": ["slovakia", "slovak republic", "slovaquie"],
    "SVN": ["slovenia", "slovénie"],
    "ESP": ["spain", "espagne"],
    "SWE": ["sweden", "suède"],
    "CHE": ["switzerland", "suisse"],
    "TUR": ["turkey", "türkiye", "turkiye", "turquie"],
    "UKR": ["ukraine"],
    "GBR": ["united kingdom", "uk", "u.k.", "royaume-uni", "great britain"],
}
_RESPONDENT_BY_NAME = {n: code for code, names in RESPONDENT_CODES.items() for n in names}
# "Kurt v. Turkey", "Soering v UK", "Kurt c. Turquie", "X vs. Norway".
_VERSUS_RE = re.compile(r"\s+(?:v\.?|c\.|vs\.?|mot)\s+", re.IGNORECASE)


def respondent_code(state: str) -> Optional[str]:
    """ISO-3 respondent code for the text after "v." in a case name, or None.

    Drops a trailing "[GC]", "(no. 2)", ", no. …" or date, and a leading
    "the" / "la" / "l'", so "the United Kingdom (no. 2) [GC]" is GBR.
    """
    s = re.split(r"[\[(,]", state, maxsplit=1)[0]
    s = re.sub(r"^(?:the|la|le|l')\s*", "", s.strip().lower())
    s = re.sub(r"\s+", " ", s).strip(" .")
    return _RESPONDENT_BY_NAME.get(s) or _RESPONDENT_BY_NAME.get(s.replace(".", ""))


# HUDOC's docname search matches inside words ("Kurt" finds Bozkurt and
# Özkurt too), so a common name can have hundreds of hits, and the case
# wanted need not be in the first page. A name search reads up to this many
# rows; resolve() then ranks whole-word name matches first.
NAME_SEARCH_MAX_ROWS = 300
_NAME_FILLER = {"and", "others", "other", "et", "autres", "the", "of"}


def reference_query(ref: str) -> tuple[str, int, Optional[str], list[str]]:
    """(clause, length, fallback, name) for a reference `resolve` does not
    look up by itemid. `fallback` is a looser clause to try when `clause`
    finds nothing (a name search without the respondent filter), else None.
    `name` holds the applicant-name tokens of a case-name search ([] for
    every other kind of reference)."""
    appnos = appnos_in(ref)
    if appnos:
        # HUDOC indexes every appno of a joined case; the first one is enough.
        return f'appno="{appnos[0]}"', 50, None, []
    if ADVOP_RE.match(ref):
        # An advisory-opinion request number; its rows are the opinion, its
        # legal summary and translations, ranked by _score_candidate.
        return f'advopidentifier="{ref.upper()}"', 50, None, []
    if looks_like_ecli(ref):
        # An ECLI identifies one judgment; rows differ only by language /
        # translation, so the usual scoring picks the preferred version.
        return f'ecli="{ref.upper()}"', 50, None, []
    if ":" in ref and not ref.startswith('"'):
        # Caller already wrote a Lucene clause (e.g. `docname:"foo"`).
        return ref, 50, None, []
    # A case citation with its application number ("Soering v. UK, no.
    # 14038/88, § 88"): the number is the precise key.
    found = _APPNO_ANY_RE.findall(ref)
    if found:
        return f'appno="{found[0]}"', 50, None, []
    # Free-text case name. Build a *non-phrasal* docname clause: HUDOC's
    # docnames are like "CASE OF FOO AND OTHERS v. THE UNITED KINGDOM", so
    # the literal user phrase "Foo v. UK" almost never matches as an exact
    # substring. Search for the tokens before " v. " (AND-of-tokens), and
    # narrow by the respondent state after it: "Kurt v. Turkey" must not
    # come back as Kurt v. Austria [GC], which the ranking would prefer.
    parts = _VERSUS_RE.split(ref, maxsplit=1)
    head = title_side(parts[0])
    # Drop punctuation that breaks the Lucene parser
    code = respondent_code(parts[1]) if len(parts) > 1 else None
    if len(parts) > 1 and re.search(r"(?<![\w'’])\w(?![\w'’])", head):
        # Initials ("E.H. v. Norway"): a one-letter word matches inside
        # every title, but a phrase is matched as written.
        # Both languages: some judgments are only in French (A.S. v. France).
        form = re.sub(r'["\\]', "", head).strip()
        clause = f'(docname:"{form} v." OR docname:"{form} c.")'
    else:
        tokens = [t for t in re.findall(r"[\w'-]+", head) if len(t) > 1]
        if not tokens:
            tokens = re.findall(r"[\w'-]+", ref)
        clause = " AND ".join(f'docname:{t}' for t in tokens) or f'docname:"{ref}"'
    # The applicant's name for ranking: every word before "v.", one-letter
    # ones included ("A v. Norway"), never "v" or the state, and not the
    # words that differ between the English and French title ("and Others"
    # / "et autres").
    name = [t for t in re.findall(r"[\w'-]+", head) if t.lower() not in _NAME_FILLER]
    if code:
        return f'{clause} AND respondent="{code}"', 50, clause, name
    return clause, 50, None, name


def _fold(s: str) -> str:
    s = s.lower().translate(str.maketrans("øđłı", "odli"))
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def exact_titles(ref: str) -> Optional[str]:
    """A clause for the exact title of a case named by initials: "A v.
    Norway" has hundreds of phrase hits ("ANNA v. NORWAY"), only some read."""
    parts = _VERSUS_RE.split(ref, maxsplit=1)
    head = title_side(parts[0]).strip().replace('"', "")
    code = respondent_code(parts[1]) if len(parts) > 1 else None
    if not code or not re.search(r"(?<![\w'’])\w(?![\w'’])", head):
        return None
    heads = dict.fromkeys([head, re.sub(r"(?<![\w.])(\w)(?![\w.'’])", r"\1.", head),
                           re.sub(r"(?<![\w.])(\w)\.(?!\w)", r"\1", head)])
    state = RESPONDENT_CODES[code][0]
    state = ("the " if code in ("GBR", "NLD", "CZE") else "") + state
    return " OR ".join(f'docname="{lead}{form} v. {state}"' for form in heads for lead in ("CASE OF ", ""))


def _name_words(s: str) -> list[str]:
    """Folded words of a name; "E. H." and "E.H." are one word, "e.h"."""
    s = re.sub(r"(?<![\w.])(\w\.)\s+(?=\w\.)", r"\1", _fold(s).replace("’", "'"))
    words = re.findall(r"\w(?:\.\w)+(?!\w)|[\w']+", s)
    return [w for w in words if w not in _NAME_FILLER]


def title_side(docname: str) -> str:
    """The applicant's side of a title: "CASE OF KURT v. TURKEY" -> "KURT"."""
    # "CASE OF" goes first: in "CASE OF V. v. THE UNITED KINGDOM" the
    # applicant's own initial looks like the "v." between the parties.
    return _VERSUS_RE.split(re.sub(r"^\s*(?:case of|affaire)\s+", "", docname, flags=re.IGNORECASE), maxsplit=1)[0]


def name_level(row: dict, name: list[str]) -> int:
    """How well a title fits the applicant's name: 0 the same name (without
    "and Others"), 1 the name among others, 2 its words in another order,
    3 not at all. Accents and capitals do not count."""
    want = _name_words(" ".join(name))
    if not want:
        return 0
    have = _name_words(title_side(row.get("docname") or ""))
    if have == want:
        return 0
    if any(have[i:i + len(want)] == want for i in range(len(have))):
        return 1
    return 2 if set(want) <= set(have) else 3


def name_matches(row: dict, name: list[str]) -> bool:
    """True if the applicant's side of the title has every word of the name,
    so "Kurt" matches CASE OF KURT v. TURKEY but not BELEK AND ÖZKURT, and
    "Cyprus v. Turkey" not GÜZELYURTLU v. CYPRUS AND TURKEY."""
    return name_level(row, name) < 3


_MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December|"
           "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre")
_ORDINAL_RE = re.compile(r"\(\s*(?:n(?:o|r|[°º])s?\.?\s*(\d+)|([IVX]+))\s*\)", re.IGNORECASE)
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}


def ordinal(s: str) -> Optional[int]:
    """2 for "(no. 2)" or "(II)" in a reference or a title."""
    m = _ORDINAL_RE.search(s)
    return (int(m.group(1)) if m.group(1) else _ROMAN.get(m.group(2).upper())) if m else None


def date_in(s: str) -> Optional[str]:
    """"1978-01-18" for "18 January 1978" / "18 janvier 1978" / "18.1.1978"."""
    if m := re.search(r"(\d{1,2})(?:er)?\s+(" + _MONTHS + r")\s+(\d{4})", s, re.IGNORECASE):
        return f"{m.group(3)}-{_MONTHS.lower().split('|').index(m.group(2).lower()) % 12 + 1:02d}-{int(m.group(1)):02d}"
    if m := re.search(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](\d{4})(?!\d)", s):
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


_SIDE_JUDGMENT_RE = re.compile(
    r"\((?:article 50|just satisfaction|satisfaction [ée]quitable|revision|r[ée]vision|interpretation|"
    r"interpr[ée]tation|preliminary objections?|exceptions? pr[ée]liminaires?|rectification)", re.IGNORECASE)


_SIDE_OUTCOME_RE = re.compile(
    r"pecuniary damage|just satisfaction|satisfaction [ée]quitable|dommage |pr[ée]judice |"
    r"friendly settlement|r[èe]glement amiable", re.IGNORECASE)


def is_side_judgment(row: dict) -> bool:
    """A judgment on just satisfaction, revision or the like: the title says
    so, or it finds nothing on any article and its outcome is an award or a
    settlement (Georgia v. Russia (II), 2023, has the plain title)."""
    if _SIDE_JUDGMENT_RE.search(row.get("docname") or ""):
        return True
    outcome = row.get("conclusion") or ""
    found = row.get("violation") or row.get("nonviolation") or re.search(r"\bviolation", outcome, re.IGNORECASE)
    return not found and bool(_SIDE_OUTCOME_RE.search(outcome))


def _rows_for(clause: str, length: int, name: list[str]) -> list[dict]:
    """Rows for `clause`; for a name or an application number, further pages
    up to NAME_SEARCH_MAX_ROWS when HUDOC reports more hits than the first
    page (Georgia v. Russia (I) has over 50 rows, most of them translations).
    Sorted: unsorted pages overlap, and rows go missing between them."""
    more = bool(name) or clause.startswith("appno=")
    sort = "kpdate Descending" if more else ""
    api = _query(clause, length=length, sort=sort)
    rows = _flatten_columns(api)
    total = int(api.get("resultcount") or 0)
    while more and rows and len(rows) < min(total, NAME_SEARCH_MAX_ROWS):
        page = _flatten_columns(_query(clause, start=len(rows), length=100, sort=sort))
        if not page:
            break
        rows += page
    return rows


def looks_like_ecli(s: str) -> bool:
    return bool(ECLI_RE.match(s.strip()))


def _score_candidate(c: dict, lang_pref: list[str]) -> tuple:
    """
    Build a sort key that ranks the "best" version of a case across all the
    duplicate rows HUDOC returns (one per language, one per court instance,
    press release, legal summary, EXECUTION resolution etc.).

    Lower is better. Order of priorities:
      1. Real judgment first (HEJUD/HFJUD), press releases last
      2. Higher court instance (GC > Chamber > Committee > admissibility)
      3. Language preference (ENG before FRE before everything)
      4. Most recent date (Grand Chamber rehearing wins over original Chamber)
    """
    doctype = c.get("doctype") or ""
    branch = c.get("doctypebranch") or ""
    lang = c.get("languageisocode") or ""

    # 1) doc kind: real judgments / decisions win, summaries and press last
    if doctype in ("HEJUD", "HFJUD"):
        kind_score = 0
    elif doctype in ("HEDEC", "HFDEC"):
        kind_score = 1   # admissibility / strike-out decisions
    elif doctype.startswith("ADV") or doctype in ("HEADV", "HFADV"):
        # advisory opinions (ADVPRO16OPENG, ADVART47FRE …), their panel
        # refusals, and their legal summaries, which share the doctype
        kind_score = 3 if _SUMMARY_TITLE_RE.match(c.get("docname") or "") else 2
    elif doctype.startswith("CLIN"):
        kind_score = 3   # legal summaries (CLIN English, CLINF French)
    elif doctype.startswith("HERES") or doctype.startswith("HFRES"):
        kind_score = 4   # Committee of Ministers EXECUTION resolutions
    elif doctype == "PR":
        kind_score = 6   # press release — almost never what a researcher wants
    else:
        kind_score = 5

    # 2) instance: GC > Chamber > Committee > admissibility (only meaningful
    #    for HEJUD/HFJUD, but a useful tiebreak)
    branch_priority = {
        "GRANDCHAMBER": 0, "CHAMBER": 1, "COMMITTEE": 2,
        "ADMISSIBILITY": 3, "ADMISSIBILITYCOM": 4,
        "MERITS": 5,  # CM merits resolutions (former Art. 32)
    }
    branch_score = branch_priority.get(branch, 9)

    # 3) language: prefer first available in lang_pref
    try:
        lang_score = lang_pref.index(lang)
    except ValueError:
        lang_score = len(lang_pref)

    # 4) date: most recent first. kpdate is ISO-like ("2018-09-04T00:00:00").
    #    Negate alphabetically by inverting digits; missing date sorts last.
    raw_date = c.get("kpdate") or ""
    if raw_date:
        # Map each digit d → (9-d). e.g. "2018" → "7981", so newer < older.
        date_score = "".join(str(9 - int(ch)) if ch.isdigit() else ch for ch in raw_date)
    else:
        date_score = "9" * 19  # missing date sorts last

    return (kind_score, branch_score, lang_score, date_score)


def is_placeholder(row: dict) -> bool:
    """HUDOC lists most judgments in both languages; where one version does
    not exist (a French-only Committee judgment, an English-only one) the
    other is an empty stub, isplaceholder=True, with the metadata but no
    HTML and no PDF (~27,000 rows in 2026-11)."""
    return str(row.get("isplaceholder") or "").lower() == "true"


def resolve(
    reference: str,
    lang_pref: Optional[list[str]] = None,
    doctype_filter: Optional[str] = None,
) -> dict:
    """
    Turn a human-typed reference into a single best-match HUDOC row.

    Accepts:
      * raw itemid (skips network if cached)
      * application number ("14038/88")
      * ECLI ("ECLI:CE:ECHR:1989:0707JUD001403888")
      * advisory-opinion request number ("P16-2018-001", "A47-2008-001")
      * case name ("Big Brother Watch v. UK", "Soering")
      * docname:"..." or any Lucene clause — passed straight through

    doctype_filter: if set, restrict candidates to rows whose doctypebranch
    matches (case-insensitive). E.g. "ADMISSIBILITY" when the user explicitly
    wants the decision rather than a later Grand Chamber judgment.

    Returns the columns dict for the chosen item.
    """
    lang_pref = lang_pref or LANG_PREFERENCE_DEFAULT
    ref = reference.strip()
    if m := _LINK_RE.search(ref):
        ref = m.group(1)

    if looks_like_itemid(ref):
        # Direct itemid lookup
        api = _query(f'itemid="{ref}"', length=1)
        rows = _flatten_columns(api)
        if not rows:
            raise RuntimeError(f"No HUDOC item with itemid={ref}")
        row = rows[0]
        if is_placeholder(row) and row.get("appno"):
            # An empty stub: fall back to the version that has the text.
            real = [r for r in _rows_for(f'appno="{row["appno"].split(";")[0]}"', 50, [])
                    if not is_placeholder(r) and r.get("doctype", "")[2:] == row.get("doctype", "")[2:]]
            if real:
                real.sort(key=lambda c: _score_candidate(c, lang_pref))
                print(f"{ref} is an empty placeholder (HUDOC has no {row.get('languageisocode')} "
                      f"version of this document); using {real[0]['itemid']} "
                      f"({real[0].get('languageisocode')}) instead.", file=sys.stderr)
                return real[0]
        return row

    clause, length, fallback, name = reference_query(ref)
    rows = _rows_for(clause, length, name)
    if name and (exact := exact_titles(ref)):
        seen = {r.get("itemid") for r in rows}
        rows += [r for r in _rows_for(exact, length, []) if r.get("itemid") not in seen]
    if fallback and not any(name_matches(r, [title_side(ref)]) for r in rows):
        # The respondent filter found nothing (an unusual title, or a state
        # coded differently): fall back to the name alone.
        rows = _rows_for(fallback, length, name) or rows

    if not rows:
        raise RuntimeError(
            f"No HUDOC item matched reference {ref!r}. Try `hudoc.py search` "
            f"with a Lucene query or check the spelling."
        )
    if doctype_filter:
        want = doctype_filter.upper()
        # Committee and Grand Chamber decisions are decisions too.
        wants = {want} | ({"ADMISSIBILITYCOM", "DECGRANDCHAMBER"} if want == "ADMISSIBILITY" else set())
        filtered = [r for r in rows if (r.get("doctypebranch") or "").upper() in wants]
        if not filtered:
            available = sorted({r.get("doctypebranch") or "?" for r in rows})
            raise RuntimeError(
                f"No {want!r} row found for {ref!r}. "
                f"Available doctypebranch values: {', '.join(available)}. "
                f"Pass the itemid directly to skip resolve filtering."
            )
        rows = filtered
    # The name as written, not its tokens: "E.H." is one word, not two.
    return choose(ref, rows, [title_side(ref)] if name else [], lang_pref)


class AmbiguousReference(RuntimeError):
    """The reference fits several cases, or none of the titles found."""


def _brief(r: dict) -> dict:
    return {"itemid": r.get("itemid"), "date": (r.get("kpdate") or "")[:10], "docname": r.get("docname"),
            "appno": (r.get("appno") or "")[:40], "doctypebranch": r.get("doctypebranch") or r.get("doctype"),
            "conclusion": (r.get("conclusion") or "")[:100]}


def _listed(rows: list[dict]) -> str:
    rows = list({r.get("itemid"): r for r in rows}.values())
    return "\n".join("  {itemid}  {date}  {docname}  ({appno}) {doctypebranch}".format(**_brief(r)) for r in rows[:12])


def _appnos(r: dict) -> set:
    return {a for a in (r.get("appno") or "").split(";") if a}


def choose(ref: str, rows: list[dict], name: list[str], lang_pref: list[str]) -> dict:
    """The row a reference means. What the reference says decides first: the
    name, its "(no. 2)", its date. Then a text before an empty placeholder,
    judgment before decision, the main judgment before one on just
    satisfaction or revision, GC before Chamber, language, newest. Other
    documents of the same case come along as "other_documents"; different
    cases that fit equally well raise AmbiguousReference."""
    def key(c: dict) -> tuple:
        kind, branch, lang, date = _score_candidate(c, lang_pref)
        # A translation's title says so; its language is not the user's.
        return (name_level(c, name), is_placeholder(c), kind, is_side_judgment(c), branch, lang, date)

    rows = sorted(rows, key=key)
    notes = []
    if name:
        fits = [r for r in rows if name_matches(r, name)]
        if not fits:
            raise AmbiguousReference(
                f"No title fits the name in {ref!r}. The nearest rows (pass an itemid if one is right):\n{_listed(rows)}")
        rows = fits
    # "(I)" / "(no. 1)" is often left out of the first judgment's title.
    state = _VERSUS_RE.split(ref, maxsplit=1)[-1]
    number = ordinal(state) if name or _VERSUS_RE.search(ref) else None
    if number:
        fits = [r for r in rows if (ordinal(r.get("docname") or "") or 1) == number]
        if fits:
            rows = fits
        elif name:
            raise AmbiguousReference(f"No title has the number {number} that {ref!r} gives. Found:\n{_listed(rows)}")
    if not looks_like_ecli(ref) and (day := date_in(ref)):
        fits = [r for r in rows if (r.get("kpdate") or "")[:10] == day
                and (r.get("doctype") or "")[:5] in ("HEJUD", "HFJUD", "HEDEC", "HFDEC", "HEREP", "HFREP")]
        if fits:
            rows = fits
        else:
            notes.append(f"no judgment or decision of {day} was found for this reference: check the date")
    pick = rows[0]
    kind = _score_candidate(pick, lang_pref)[0]
    if name:
        rivals = {frozenset(_appnos(pick)): pick}
        for r in rows:
            if (name_level(r, name) == name_level(pick, name) and _score_candidate(r, lang_pref)[0] == kind
                    and _appnos(r) and not any(k & _appnos(r) for k in rivals)):
                rivals[frozenset(_appnos(r))] = r
        if len(rivals) > 1:
            raise AmbiguousReference(
                f"{ref!r} fits {len(rivals)} different cases. Add the application number or the date, or pass the "
                f"itemid:\n{_listed(list(rivals.values()))}")
    others: dict = {}
    for r in rows if not notes else sorted(rows, key=key):
        same = _appnos(r) & _appnos(pick)
        day = (r.get("kpdate") or "")[:10]
        if same and not is_placeholder(r) and _score_candidate(r, lang_pref)[0] <= 1 and day != (pick.get("kpdate") or "")[:10]:
            others.setdefault(day, _brief(r))
    out = dict(pick)
    if others:
        out["other_documents"] = [others[d] for d in sorted(others)]
        notes.append("the same case has the judgments or decisions in other_documents: check that this is the one meant")
    if notes:
        out["resolve_note"] = "; ".join(notes)
    return out


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def _item_dir(itemid: str) -> Path:
    d = ITEMS_DIR / itemid
    d.mkdir(parents=True, exist_ok=True)
    return d


EXTRA = ("other_documents", "resolve_note")  # added by choose(), not HUDOC's


def _extra(item: dict) -> dict:
    return {k: item[k] for k in EXTRA if k in item}


def _save_metadata(item: dict) -> Path:
    itemid = item["itemid"]
    item = {k: v for k, v in item.items() if k not in EXTRA}
    p = _item_dir(itemid) / "meta.json"
    _write_text(p, json.dumps(item, indent=2, ensure_ascii=False))
    return p


def _load_metadata(itemid: str) -> Optional[dict]:
    p = ITEMS_DIR / itemid / "meta.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


# ---------------------------------------------------------------------------
# Document download (PDF / HTML / extracted text)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Code lists (keywords, applicability, originating body) and search links
# ---------------------------------------------------------------------------

# HUDOC's own page reads its code lists from this endpoint (scripts loaded
# by https://hudoc.echr.coe.int/eng, probed 2026-11-30). The site list is
# the page's own for the English ECHR site; the labels are English.
TAXONOMY_URL = f"{BASE}/app/odata/resources"
TAXONOMY_SITES = "Site[_global,_globaleng,echr,echrmain,echreng]"
TAXONOMY_MAX_AGE = 30 * 86400  # the lists change rarely; refetched monthly
TAXONOMY_DIR = CACHE_DIR / "taxonomy"
# The API's importance codes are one off from the labels the site shows.
IMPORTANCE_LABELS = {"1": "Key case", "2": "level 1 (high)", "3": "level 2 (medium)", "4": "level 3 (low)"}


def taxonomy(name: str) -> dict:
    """{code: {"label", "parent"}} for one of HUDOC's code lists: "ECHR
    Keywords" (kpthesaurus), "Applicability", "OriginatingBody"."""
    p = TAXONOMY_DIR / (re.sub(r"\W+", "_", name) + ".json")
    try:
        if time.time() - p.stat().st_mtime < TAXONOMY_MAX_AGE:
            return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    url = TAXONOMY_URL + "?" + urllib.parse.urlencode([
        ("endpoint", "Taxonomy"), ("select", "TermParent,TermName,TermValue,ItemOrder"),
        ("filter", f"{TAXONOMY_SITES} and Title[{name}]"), ("order", "siteDesc")],
        quote_via=urllib.parse.quote)
    rows = json.loads(_http_get(url).decode("utf-8"))
    out = {str(r["TermValue"]): {"label": r["TermName"], "parent": str(r.get("TermParent") or "") or None}
           for r in rows}
    if out:
        _write_text(p, json.dumps(out, ensure_ascii=False))
    return out


def labels(item: dict) -> dict:
    """Readable labels for an item's coded fields. A code list that cannot
    be fetched (a Cloudflare challenge) is left out, never fatal."""
    out: dict = {}
    if item.get("importance"):
        out["importance"] = IMPORTANCE_LABELS.get(str(item["importance"]), item["importance"])
    for field, name in (("kpthesaurus", "ECHR Keywords"), ("applicability", "Applicability"),
                        ("originatingbody", "OriginatingBody")):
        codes = [c for c in str(item.get(field) or "").split(";") if c.strip()]
        if not codes:
            continue
        try:
            tax = taxonomy(name)
        except (RuntimeError, ValueError) as e:
            out[field] = f"(labels unavailable: {str(e)[:80]})"
            continue
        names = [tax.get(c.strip(), {}).get("label", c.strip()) for c in codes]
        out["keywords" if field == "kpthesaurus" else field] = names[0] if field == "originatingbody" else names
    return out


# HUDOC search page links: https://hudoc.echr.coe.int/eng#{...}, the hash
# holding the page's own search properties (window.properties in its
# script). Option name -> (property, takes a comma-separated list).
LINK_PROPERTIES = {
    "text": ("fulltext", False),
    "name": ("docname", False),
    "appno": ("appno", True),
    "respondent": ("respondent", True),
    "article": ("article", True),
    "violation": ("violation", True),
    "nonviolation": ("nonviolation", True),
    "keyword": ("kpthesaurus", True),
    "importance": ("importance", True),
    "lang": ("languageisocode", True),
    "collection": ("documentcollectionid2", True),
    "law": ("bodylaw", False),
    "facts": ("bodyfacts", False),
    "reasons": ("bodyreasons", False),
    "opinion": ("bodyseparateopinion", False),
}


LINK_PROPERTIES.update({
    "procedure": ("bodyprocedure", False),
    "complaints": ("bodycomplaints", False),
    "appendix": ("bodyappendix", False),
})

# Search in a section, as HUDOC's interface does it: its "Zoning"
# configuration (/app/odata/resources?endpoint=Configuration, 2026-11-30)
# turns the text typed in a section box into "<heading>" ONEAR(n=…) <text>,
# one rule per language, ORed. Option name -> [(heading clause, window)].
ZONES = {
    "law": [('"THE LAW"', 1000), ('"EN DROIT"', 1000)],
    "facts": [('"THE FACTS"', 1000), ('"EN FAIT"', 1000)],
    "procedure": [('"PROCEDURE"', 1000), ('"PROCÉDURE"', 1000)],
    "complaints": [('"COMPLAINTS"', 1000), ('"GRIEFS"', 1000)],
    "reasons": [('"FOR THESE REASONS"', 1000), ('"PAR CES MOTIFS"', 1000)],
    "opinion": [('("SEPARATE OPINION" OR "SEPARATE OPINIONS")', 5000), ('"OPINION SÉPARÉE"', 5000)],
    "appendix": [('"APPENDIX"', 1000), ('"ANNEXE"', 1000)],
}


def zone_clause(zone: str, text: str) -> str:
    """HUDOC's query for `text` typed in the `zone` section box."""
    return "(" + " OR ".join(f"{heading} ONEAR(n={n}) {text.strip()}" for heading, n in ZONES[zone]) + ")"


def search_link(opts: dict) -> str:
    """A link that opens HUDOC's search page with these filters, for the
    user to browse. The page reads the hash with decodeURI, so it is
    encoded as encodeURI would encode it."""
    props = {}
    for key, value in opts.items():
        prop, is_list = LINK_PROPERTIES[key]
        values = [v.strip() for v in value.split(",")] if is_list else [value.strip()]
        props[prop] = [v for v in values if v]
    raw = json.dumps(props, ensure_ascii=False, separators=(",", ":"))
    return f"{BASE}/eng#" + urllib.parse.quote(raw, safe=";,/?:@&=+$-_.!~*'()#")


def _download(url: str) -> bytes:
    return _http_get(url, accept="*/*")


def pdf_url(itemid: str) -> str:
    """Direct link to the official PDF. Opened in the user's own browser,
    which HUDOC's Cloudflare lets through, it saves the file as
    <itemid>.pdf — the way to hand over a PDF when the script is challenged."""
    return PDF_URL + "?" + urllib.parse.urlencode(
        {"library": "ECHR", "id": itemid, "filename": f"{itemid}.pdf"}
    )


def fetch_pdf(itemid: str) -> Path:
    """Download the official PDF. The conversion endpoint answers 204 with
    an empty body when no PDF exists and may serve an HTML error page with
    200, so the bytes are validated before they are cached."""
    p = _item_dir(itemid) / "judgment.pdf"
    if _has_content(p):
        return p
    data = _download(pdf_url(itemid))
    if not data.startswith(b"%PDF"):
        raise RuntimeError(
            f"HUDOC returned no PDF for {itemid} ({len(data)} bytes, "
            f"starts {data[:20]!r})"
        )
    _write_bytes(p, data)
    return p


class NoHtmlError(RuntimeError):
    """HUDOC answered, and has no HTML of this item."""


def fetch_html(itemid: str) -> Path:
    """Download the HTML rendition HUDOC's reading view shows. The endpoint
    answers 204 with an empty body when the item has none (PDF-only items),
    so anything that is not markup is refused before it is cached."""
    p = _item_dir(itemid) / "judgment.html"
    if _has_content(p):
        return p
    url = HTML_URL + "?" + urllib.parse.urlencode({"library": "ECHR", "id": itemid})
    data = _download(url)
    if not re.search(rb"<(?:p|div|li|td)[\s>]", data[:200000]):
        raise NoHtmlError(
            f"HUDOC returned no HTML for {itemid} ({len(data)} bytes, "
            f"starts {data[:20]!r})"
        )
    _write_bytes(p, data)
    return p


# --- HTML -> text (mirrored by htmlToText in scripts/browser/hudoc.js) -----
#
# The two must give the same text, character for character, so both walk the
# markup with the same token regex instead of a real HTML parser (re.A: JS
# regexes treat \d and \w as ASCII).

_HTML_TOKEN = re.compile(r"<!--[\s\S]*?-->|<(/?)([A-Za-z][\w:.-]*)([^>]*?)(/?)>|([^<]+)", re.A)
_HTML_BLOCK = {"p", "div", "li", "tr", "td", "th", "table", "hr", "ol", "ul",
               "h1", "h2", "h3", "h4", "h5", "h6"}
_HTML_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'", "nbsp": chr(0xA0)}
# The text keeps the Court's characters, non-breaking hyphens and soft
# hyphens included. Whitespace collapses as in a browser, and non-breaking
# spaces become plain ones: a documented exception to the repo's rule, since
# most of them only imitate Word's tabs (docs/hudoc.md). Characters from
# Word's Symbol/Wingdings fonts, which arrive as private-use code points,
# become the glyph a reader sees; these are the ones judgments use for
# bullets and footnote marks.
_SYMBOL_CHARS = {0xF02A: "*", 0xF09F: "•", 0xF0A7: "▪", 0xF0B7: "•", 0xF0D8: "➢", 0xF0FC: "✓"}
_TEXT_FIXES = {0xA0: " ", 0x202F: " ", 0x09: " ", 0x0D: " ", **_SYMBOL_CHARS}

# Emphasis and superscript. HUDOC's Word converter sets them with classes
# from the page's <style> (".sA36B60A1 { font-family:Arial; font-style:italic }"),
# on spans and on whole paragraphs, and turns them off again inside
# ("font-style:normal"). Each element's style is its parent's, then the
# tag's own (<i>, <b>, <sup>), its classes in style-sheet order, and its
# style attribute. Text in italic/bold becomes *…*/**…** (source_text.finish);
# raised text that is not a footnote reference is written as superscript.
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
         "track", "wbr"}
_SUP, _SUP_END = chr(6), chr(7)
# Version of html_to_text's output, kept in judgment.format beside a text
# made from HTML; a different (or missing) one is rebuilt by fetch_text.
TEXT_FORMAT = "3"  # 3: a table row on one line
_CSS_RULE = re.compile(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", re.A)


def _css_props(decl: str) -> dict:
    """{"i", "b", "sup"}: the ones these CSS declarations set, True or False."""
    out = {}
    m = re.search(r"font-style\s*:\s*([A-Za-z]+)", decl, re.A)
    if m:
        out["i"] = m.group(1).lower() in ("italic", "oblique")
    m = re.search(r"font-weight\s*:\s*([A-Za-z0-9]+)", decl, re.A)
    if m:
        w = m.group(1).lower()
        out["b"] = w in ("bold", "bolder") or (w.isdigit() and int(w) >= 600)
    m = re.search(r"vertical-align\s*:\s*([A-Za-z-]+)", decl, re.A)
    if m:
        out["sup"] = m.group(1).lower() == "super"
    return out


def _css_classes(html: str) -> dict:
    """class name -> (position in the style sheet, props) for the page's <style>."""
    css = "".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", html, re.I | re.A))
    out: dict = {}
    for n, m in enumerate(_CSS_RULE.finditer(css)):
        props = _css_props(m.group(2))
        if props:
            out[m.group(1)] = (n, {**out.get(m.group(1), (0, {}))[1], **props})
    return out


def _element_style(tag: str, attrs: str, parent: tuple, classes: dict) -> tuple:
    style = {"i": parent[0], "b": parent[1], "sup": parent[2]}
    if tag in ("i", "em"):
        style["i"] = True
    elif tag in ("b", "strong"):
        style["b"] = True
    elif tag == "sup":
        style["sup"] = True
    for _, props in sorted((classes[c] for c in (_attr(attrs, "class") or "").split(" ") if c in classes),
                           key=lambda rule: rule[0]):
        style.update(props)
    style.update(_css_props(_attr(attrs, "style") or ""))
    return style["i"], style["b"], style["sup"]


def _styled(text: str, style: tuple) -> str:
    i, b, sup = style
    if sup:
        return _SUP + text + _SUP_END
    return (EM if i else "") + (STRONG if b else "") + text + (STRONG_END if b else "") + (EM_END if i else "")


def _resolve(s: str) -> str:
    """Superscripts written out, then emphasis markers (source_text.finish)."""
    s = s.replace(_SUP_END + _SUP, "")
    s = re.sub(_SUP + "([^" + _SUP_END + "]*)" + _SUP_END, lambda m: superscript(m.group(1)), s)
    return finish(s)


def _html_unescape(s: str) -> str:
    def one(m: re.Match) -> str:
        e = m.group(1)
        if e[0] == "#":
            return chr(int(e[2:], 16) if e[1] in "xX" else int(e[1:]))
        return _HTML_NAMED.get(e.lower(), m.group(0))
    return re.sub(r"&(#[xX][0-9a-fA-F]+|#\d+|[A-Za-z]+);", one, s, flags=re.A)


def _attr(attrs: str, name: str) -> Optional[str]:
    m = re.search(r"\b" + name + r'="([^"]*)"', attrs, re.A)
    return m.group(1) if m else None


def _list_label(n: int, kind: str) -> str:
    if kind in ("I", "i"):
        out = ""
        for value, numeral in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                               (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
            while n >= value:
                out += numeral
                n -= value
        return out if kind == "I" else out.lower()
    if kind in ("A", "a"):
        out = ""
        while n > 0:
            n, r = divmod(n - 1, 26)
            out = chr(ord(kind) + r) + out
        return out
    return str(n)


OWN, PLAIN, SET_OFF = "own", "plain", "set off"


def _look(attrs: str, css: dict) -> str:
    """How a <p> is set, which tells the Court's paragraphs from the numbered
    texts it quotes: OWN (first line indented), SET_OFF (indented block, small
    type or hanging indent: a quotation, list, heading or table of contents)
    or PLAIN (neither). See "The Court's own numbering" in docs/hudoc.md."""
    decl = ";".join([css.get(c, "") for c in (_attr(attrs, "class") or "").split(" ")] + [_attr(attrs, "style") or ""])

    def pt(prop: str, default: float) -> float:
        found = re.findall(prop + r"\s*:\s*(-?[0-9.]+)pt", decl, re.A)
        return float(found[-1]) if found else default

    if pt("margin-left", 0) > 0 or pt("text-indent", 0) < 0 or pt("font-size", 12) < 11.5:
        return SET_OFF
    return OWN if pt("text-indent", 0) > 0 else PLAIN


def _clean_block(s: str) -> str:
    lines = (re.sub(r" {2,}", " ", line).strip(" ") for line in _resolve(s.translate(_TEXT_FIXES)).split("\n"))
    return "\n".join(line for line in lines if line)


def html_to_text(html: str, looks: Optional[list] = None) -> str:
    """
    Plain text from HUDOC's HTML rendition: one block per paragraph, blocks
    separated by a blank line, a line break inside a paragraph kept as a
    single newline. Numbers that the HTML leaves to the browser (headings in
    <ol start="2" type="I">) are written out. Nothing else is changed: the
    characters are the Court's, non-breaking hyphens included; only
    non-breaking spaces become plain ones (see _TEXT_FIXES).

    Footnotes are appended as a list under a "FOOTNOTES" heading, and each
    footnote reference in the body is marked [fn N], so citations that the
    Court puts in footnotes remain greppable. N is the label printed in the
    judgment ("12", or "*" for a Registry note), exactly as printed; where a
    label occurs twice, the markers and the notes pair up in order.

    `looks`, if given, is filled with the _look() of every block before
    "FOOTNOTES".
    """
    html = clean_controls(html)
    blocks: list[str] = []
    notes: dict[str, list[str]] = {}
    parts: list[str] = []
    lists: list[list] = []      # [kind, next number] per open <ol>/<ul>
    divs = 0                    # <div> depth
    note: Optional[str] = None  # id of the footnote <div> we are in
    note_depth = 0
    skip = 0                    # inside <style>/<script>
    ref: Optional[str] = None   # id of the footnote link we are in
    ref_text: list[str] = []    # its printed label
    printed: dict[str, str] = {}  # footnote id -> its printed label
    classes = _css_classes(html)
    css: dict[str, str] = {}
    for rule in _CSS_RULE.finditer("".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", html, re.I | re.A))):
        css[rule.group(1)] = css.get(rule.group(1), "") + ";" + rule.group(2)
    look = PLAIN                # of the <p> we are in
    stack: list[tuple] = [("", False, False, False)]  # open elements: (tag, italic, bold, sup)

    rows: list[list] = []       # open <tr>s: [where each cell begins and ends, the open cell]

    def target() -> list[str]:
        return notes.setdefault(note, []) if note else blocks

    def end_row(cells: list[tuple[int, int]]) -> None:
        """One line per table row, cells divided by " | ", empty ones kept. Not
        for a table that only lays the page out: long cells stay as they are."""
        got = target()
        texts = [" ".join(got[a:b]).replace("\n", " ") for a, b in cells]
        if (len(cells) < 2 or not any(texts) or any(b - a > 6 or len(t) > 1500 or " | " in t for (a, b), t in zip(cells, texts))):
            return
        number = len(texts) == 2 and re.fullmatch(r"\d+\.", texts[0])
        start = cells[0][0]
        got[start:] = [(" " if number else " | ").join(t for t in texts if t or not number).rstrip()]
        if looks is not None and not note:
            looks[start:] = [PLAIN if number else SET_OFF]

    def flush() -> None:
        text = _clean_block("".join(parts))
        parts.clear()
        if text:
            (notes.setdefault(note, []) if note else blocks).append(text)
            if looks is not None and not note:
                looks.append(look)

    for m in _HTML_TOKEN.finditer(html):
        closing, tag, attrs, text = m.group(1), m.group(2), m.group(3), m.group(5)
        if text is not None:
            if skip:
                continue
            # A newline in the markup is plain whitespace; only <br> breaks a line.
            text = _html_unescape(re.sub(r"[\r\n]+", " ", text))
            if ref:
                ref_text.append(text)
            else:
                parts.append(_styled(text, stack[-1][1:]))
            continue
        if tag is None:
            continue  # comment
        tag = tag.lower()
        if tag in ("style", "script"):
            skip += -1 if closing else 1
            continue
        if closing:
            for k in range(len(stack) - 1, 0, -1):
                if stack[k][0] == tag:
                    del stack[k:]
                    break
        elif tag not in _VOID and not m.group(4):
            stack.append((tag, *_element_style(tag, attrs, stack[-1][1:], classes)))
        if tag == "a":
            if closing:
                if ref:
                    label = re.sub(r"^\[+|\]+$", "", _clean_block("".join(ref_text))).strip(" ")
                    if label and ref not in printed:
                        printed[ref] = label
                ref = None
                continue
            href = _attr(attrs, "href") or ""
            m_ref = re.fullmatch(r"#_ftn(?:ref)?(\d+)", href, re.A)
            if m_ref:
                ref, ref_text = m_ref.group(1), []
                if not href.startswith("#_ftnref"):
                    # Placeholder for the body marker; the label is only
                    # final once every footnote has been seen.
                    parts.append(f" {chr(0)}{ref}{chr(1)}")
            continue
        if tag == "br":
            parts.append("\n")
            continue
        if tag not in _HTML_BLOCK:
            continue
        flush()
        if tag == "p":
            look = PLAIN if closing else _look(attrs, css)
        if tag == "tr":
            if not closing:
                rows.append([[], None])
            elif rows:
                end_row(rows.pop()[0])
        elif tag in ("td", "th") and rows:
            if not closing:
                rows[-1][1] = len(target())
            elif rows[-1][1] is not None:
                rows[-1][0].append((rows[-1][1], len(target())))
                rows[-1][1] = None
        if tag == "div":
            if closing:
                divs -= 1
                if note and divs < note_depth:
                    note = None
            else:
                divs += 1
                m_note = re.fullmatch(r"_ftn(\d+)", _attr(attrs, "id") or "", re.A)
                if m_note:
                    note, note_depth = m_note.group(1), divs
        elif tag in ("ol", "ul"):
            if closing:
                if lists:
                    lists.pop()
            else:
                start = _attr(attrs, "start")
                kind = "•" if tag == "ul" else (_attr(attrs, "type") or "1")
                lists.append([kind, int(start) if start and re.fullmatch(r"[0-9]+", start) else 1])
        elif tag == "li" and not closing and lists:
            kind, n = lists[-1]
            parts.append("• " if kind == "•" else _list_label(n, kind) + ". ")
            lists[-1][1] = n + 1
    flush()

    # The printed label; Word's footnote id only if none was printed.
    def label(fid: str) -> str:
        return printed.get(fid) or fid

    out = list(blocks)
    if notes:
        out.append("FOOTNOTES")
        out.extend(f"[fn {label(fid)}] {' '.join(texts)}" for fid, texts in notes.items())
    text = "\n\n".join(out) + "\n"
    return re.sub(chr(0) + "([0-9]+)" + chr(1), lambda m: f"[fn {label(m.group(1))}]", text)


def pdf_to_text(pdf_path: Path) -> str:
    """
    Extract plain text from a PDF. Used only when HUDOC has no HTML
    rendition. Tries pypdf (pip install pypdf), then the poppler `pdftotext`
    binary. Page structure is kept but paragraph numbering is less reliable
    than in the HTML extraction.
    """
    try:
        from pypdf import PdfReader  # type: ignore
    except ModuleNotFoundError:
        PdfReader = None  # type: ignore
    if PdfReader is not None:
        try:
            reader = PdfReader(str(pdf_path))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
            if text.strip():
                return text + "\n"
        except Exception as e:  # corrupt / encrypted
            print(f"pypdf failed on {pdf_path.name}: {e}", file=sys.stderr)
    if shutil.which("pdftotext"):
        out = pdf_path.with_name(pdf_path.stem + ".pdftotext.txt")
        proc = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf_path), str(out)],
                              check=False, capture_output=True, text=True)
        if proc.returncode == 0 and _has_content(out):
            text = out.read_text(encoding="utf-8", errors="replace")
            out.unlink()
            return text
    raise RuntimeError(
        f"Cannot extract text from {pdf_path.name}: install pypdf "
        "(`pip install pypdf`) or poppler-utils (`pdftotext`). The PDF itself is cached."
    )


def fetch_text(itemid: str) -> Path:
    """
    Get the text of a judgment: from the HTML rendition HUDOC's reading view
    shows, or from the official PDF when HUDOC has no HTML (PDF-only items).
    """
    d = _item_dir(itemid)
    txt_path = d / "judgment.txt"
    old_docx = d / "judgment.docx"
    if old_docx.exists():
        # Left by a version before 1.3.0, whose text came from a home-made
        # DOCX extraction that lost heading numbers and non-breaking
        # hyphens. Rebuild that text from the HTML.
        old_docx.unlink()
        txt_path.unlink(missing_ok=True)
    format_path = d / "judgment.format"
    html_cached = d / "judgment.html"
    if _has_content(txt_path) and _has_content(html_cached) and (
            not format_path.exists() or format_path.read_text(encoding="utf-8").strip() != TEXT_FORMAT):
        # Converted by an older html_to_text (1.3.0: no emphasis): rebuild
        # from the cached HTML, without fetching it again.
        txt_path.unlink()
    if _has_content(txt_path):
        return txt_path

    # A Cloudflare challenge says nothing about whether the HTML exists, so
    # it is never a reason to settle for the PDF's weaker text.
    try:
        html_path = fetch_html(itemid)
        text = html_to_text(html_path.read_text(encoding="utf-8", errors="replace"))
        if not text.strip():
            raise NoHtmlError(f"HUDOC's page for {itemid} holds only images")
        _write_text(txt_path, text)
        _write_text(format_path, TEXT_FORMAT)
        return txt_path
    except ChallengeError:
        raise
    except (RuntimeError, ValueError) as e:
        print(f"HTML extraction failed: {e}; trying PDF fallback...", file=sys.stderr)
        if not isinstance(e, NoHtmlError):
            # A passing error: use the PDF's weaker text now, but ask for the
            # HTML again next time.
            txt_path = d / "judgment-from-pdf.txt"

    try:
        pdf_path = fetch_pdf(itemid)
        text = pdf_to_text(pdf_path)
        if not re.search(r"\w", text):
            raise RuntimeError(f"HUDOC has only page images of this document, no text. Give the user the PDF: {pdf_url(itemid)}")
        _write_text(txt_path, text)
        return txt_path
    except ChallengeError:
        raise
    except RuntimeError as e:
        raise RuntimeError(f"Both HTML and PDF extraction failed for {itemid}: {e}") from None


# ---------------------------------------------------------------------------
# Citation parsing
# ---------------------------------------------------------------------------

# An scl entry looks like:
#   "Cristescu v. Romania, no. 13589/07, § 50, 10 January 2012"
#   "Big Brother Watch and Others v. the United Kingdom [GC], nos. 58170/13,
#    62322/14 and 24960/15, § 332, 25 May 2021"
#   "Aksüngür et autres c. Serbie, nos 69080/13 et 4 autres, § 117, 24 juin 2025"
#   "Klass and Others v. Germany, 6 September 1978, Series A no. 28"
# A French judgment cites in French ("no", "nos", "et", French months). Old
# Series A judgments are cited without an application number; the separate
# `sclappnos` field usually has it.
# We split on ';' (HUDOC's chosen separator), then pull out appno + date.
_CITE_SPLIT = re.compile(r";\s*")
_APPNO = r"\d{1,6}/\d{2}"
_APPNO_MARK = r"(?:\bnos?\b\.?|\bn[°º]s?\.?)"
_APPNO_IN_CITE = re.compile(
    _APPNO_MARK + r"\s*(" + _APPNO + r"(?:\s*(?:,|\band\b|\bet\b|&)\s*" + _APPNO + r")*)",
    re.IGNORECASE)
_DATE_IN_CITE = re.compile(r"(\d{1,2}(?:er)?\s+(?:" + _MONTHS + r")\s+\d{4})", re.IGNORECASE)
# The case name ends at the first ", no." / ", nos" or ", <date>".
_NAME_END = re.compile(r",\s*(?:" + _APPNO_MARK + r"\s*\d|\d{1,2}(?:er)?\s+(?:" + _MONTHS + r")\s+\d{4})",
                       re.IGNORECASE)


def parse_scl(scl: str) -> list[dict]:
    """Turn the raw `scl` string into a list of {raw, name, appnos, date}."""
    out: list[dict] = []
    for raw in _CITE_SPLIT.split(scl or ""):
        raw = raw.strip()
        if not raw:
            continue
        m = _APPNO_IN_CITE.search(raw)
        # Also "(dec.), 964/07", "no50015/99", "no: 76639/11" and lists the
        # pattern stops in: every number in the entry.
        listed = re.findall(r"(?<![\d/])" + _APPNO + r"(?![\d/])", raw)
        appnos = re.findall(_APPNO, m.group(1)) if m else []
        appnos = listed if len(listed) > len(appnos) else appnos
        name = re.split(r"\s+judgment of \d|\s+arr[êe]t du \d", _NAME_END.split(raw, maxsplit=1)[0], flags=re.IGNORECASE)[0]
        d = _DATE_IN_CITE.search(raw)
        out.append({"raw": raw, "name": name.strip(), "appnos": appnos, "date": d.group(1) if d else None})
    return out


def other_appnos(cites: list[dict], sclappnos: str) -> list[str]:
    """Application numbers in HUDOC's `sclappnos` that no parsed entry
    carries: mostly old Series A judgments cited by name and date only."""
    shown = {a for c in cites for a in c["appnos"]}
    return [a for a in dict.fromkeys(x.strip() for x in (sclappnos or "").split(";")) if a and a not in shown]


# ---------------------------------------------------------------------------
# Parts of a judgment: reasoning, operative part, separate opinions
# ---------------------------------------------------------------------------

# Separate opinions (and the operative part) number their paragraphs from 1
# again, so "10." alone does not say who is speaking. The heading rules are
# mirrored in scripts/browser/hudoc.js; docs/hudoc.md says what they were
# checked against. Idea from echr-py (github.com/niccoloridi/echr-py, MIT).
_OPERATIVE = re.compile(r"(?:•\s*)?(?:FOR THESE REASONS|PAR CES MOTIFS)", re.IGNORECASE)
_OPINION_EN = re.compile(
    r"(?:(?:supplementary|additional|joint|common|individual|partly|partially|concurring|dissenting|separate|and)[\s,/-]+)*"
    r"(?:opinion|declaration|statement)\s.*\b(?:judges?|lord|lady|sir|mr|mrs|ms|president)\b", re.IGNORECASE)
_OPINION_FR = re.compile(
    r"(?:opinion|d[ée]claration)[,\s].*(?:\bjuges?\b|\bMM?\.|\bM(?:\^me\^|me)\b)", re.IGNORECASE)
_JOINED = re.compile(r"\bjoined\b|\brall|\bapprouv", re.IGNORECASE)


def opinion_heading(block: str) -> Optional[str]:
    """The heading on one line if this block is a separate opinion's
    heading, else None. The list of opinions in the judgment itself ("(a)
    dissenting opinion of …;") does not count, nor does a sentence."""
    s = re.sub(r"\s+", " ", re.sub(r"\[fn [^\]]*\]", "", block.replace("*", ""))).strip()
    s = re.sub(r"^• ?", "", s)
    if len(s) > 500 or re.search(r"[.;:,]$", s):
        return None
    return s if _OPINION_EN.match(s) or _OPINION_FR.match(s) else None


def parts(blocks: list[str]) -> list[dict]:
    """[{part, from, to}]: "judgment", "operative part", then one part per
    separate opinion under its heading. Block indexes, `to` exclusive."""
    end = next((i for i, b in enumerate(blocks) if b.strip() == "FOOTNOTES"), len(blocks))
    plain = [b.replace("*", "").strip() for b in blocks[:end]]
    first = next((i for i, b in enumerate(plain) if _OPERATIVE.match(b)), None)
    heads = [(i, h) for i in range(first or 0, end) if (h := opinion_heading(blocks[i]))]
    # A table of contents lists the opinions too: a heading that comes back
    # after an operative part (or in a text without one) is only its entry.
    last = {h: i for i, h in heads}
    heads = [(i, h) for i, h in heads
             if last[h] == i or not (first is None or any(_OPERATIVE.match(b) for b in plain[i:last[h]]))]
    stop = heads[0][0] if heads else end
    ops = [i for i in range(stop) if _OPERATIVE.match(plain[i])]
    out = [{"part": "judgment", "from": 0, "to": ops[-1] if ops else stop}]
    if ops:
        out.append({"part": "operative part", "from": ops[-1], "to": stop})
    for k, (i, h) in enumerate(heads):
        out.append({"part": h, "from": i, "to": heads[k + 1][0] if k + 1 < len(heads) else end})
    return out


def pick_part(ps: list[dict], which: Optional[str]) -> list[dict]:
    """The parts `which` names: none = the judgment, "operative", an
    opinion's number (1 = the first), or a judge's name. An opinion the
    judge wrote comes before one the judge only joined."""
    if not which:
        return ps[:1]
    ops = [p for p in ps if p["part"] == "operative part"]
    opinions = ps[1 + len(ops):]
    if _fold(which).startswith("operative"):
        return ops
    if which.isdigit():
        return opinions[int(which) - 1:int(which)] if int(which) else []
    wrote = [p for p in opinions if _fold(which) in _fold(_JOINED.split(p["part"])[0])]
    return wrote or [p for p in opinions if _fold(which) in _fold(p["part"])]


def _choices(ps: list[dict], picked: list[dict]) -> list[dict]:
    """What to pass as --in for each part ("in": None is the judgment)."""
    first = next((i for i, p in enumerate(ps) if p["part"] not in ("judgment", "operative part")), len(ps))
    names = {"judgment": None, "operative part": "operative"}
    return [{"in": names.get(p["part"], str(i - first + 1)), "part": p["part"]}
            for i, p in enumerate(ps) if p in picked]


UNNUMBERED = ("this part has no numbered paragraphs, so it cannot be cited by paragraph: read it in the text "
              "and cite the section heading")
LATE_NUMBERS = ("the numbers in this opinion start only after several unnumbered paragraphs, so they may be "
                "a list, a quotation or section numbers, not paragraph numbers: read the text before citing a §")


# "118.", "178*.*", "*12.*"; and, only where the numbering would otherwise
# have a gap, "156 The Government" and "12.The" (misprints in HUDOC's text).
_NUMBER = re.compile(r"(\**)(\d{1,4})\s*\**\.\**\s")
_LOOSE_NUMBER = re.compile(r"(\d{1,4})(?:\.|\s+)(?=[^\W\d_]|[“\"«])")
MAX_GAP = 10


def _numbered(blocks: list[str], p: dict) -> list[tuple[int, int]]:
    """(block, number) for every block of the part that starts with "n."."""
    return [(i, int(m.group(2))) for i in range(p["from"], p["to"]) if (m := _NUMBER.match(blocks[i]))]


def numbering(blocks: list[str], p: dict, looks: Optional[list] = None) -> dict:
    """{paragraph number: block} for the part's own paragraphs. A judgment
    quotes numbered texts (treaties, other courts, its own older judgments)
    and may start with a table of contents, so "118." can start several
    blocks. The own numbers are the heaviest series that rises through the
    part; `looks` (from html_to_text) says which blocks are set as the
    Court's own paragraphs. docs/hudoc.md: checked against 91 documents."""
    if p["part"] == "operative part":
        # 1, 2, 3 … up to "Done in English …"; an annex may follow. Its items
        # hang, as quotations do, so the look is no help.
        out, stop = {}, re.compile(r"\W*(?:Done in|Fait en)\b")
        for i in range(p["from"], p["to"]):
            if stop.match(blocks[i]):
                break
            if (m := _NUMBER.match(blocks[i])) and int(m.group(2)) == len(out) + 1:
                out[len(out) + 1] = i
        return out
    use = looks if looks and OWN in looks else None
    cands = []
    for i in range(p["from"], p["to"]):
        look = use[i] if use and i < len(use) else OWN
        if look == SET_OFF:
            continue
        if m := _NUMBER.match(blocks[i]):
            italic = m.group(1) and not use   # "*1. The parties' submissions*"
            cands.append((i, int(m.group(2)), 10 if look == OWN and not italic else 4))
        elif look == OWN and (m := _LOOSE_NUMBER.match(blocks[i])):
            cands.append((i, int(m.group(1)), 3))
    best: list[int] = []
    back: list[Optional[int]] = []
    at: dict[int, int] = {}      # number -> candidate that ends the heaviest series there
    for k, (_, n, weight) in enumerate(cands):
        prev, score = None, 0
        for gap in range(1, MAX_GAP + 1):
            j = at.get(n - gap)
            if j is not None and best[j] - (0 if gap == 1 else 4 + gap) > score:
                prev, score = j, best[j] - (0 if gap == 1 else 4 + gap)
        best.append(score + weight)
        back.append(prev)
        if n not in at or best[k] >= best[at[n]]:
            at[n] = k
    series: list[int] = []
    k = max(range(len(best)), key=lambda j: best[j]) if best else None
    while k is not None:
        series.insert(0, k)
        k = back[k]
    # A number without its dot counts only between two others.
    while series and cands[series[0]][2] == 3:
        series.pop(0)
    while series and cands[series[-1]][2] == 3:
        series.pop()
    return {cands[k][1]: cands[k][0] for k in series}


def numbering_note(blocks: list[str], p: dict, own: Optional[dict] = None) -> Optional[str]:
    """A warning when a part has no paragraph numbers, or an opinion has
    numbers that hardly are its own (docs/hudoc.md)."""
    if own is None:
        own = numbering(blocks, p)
    if not own:
        return UNNUMBERED
    late = sum(len(b) > 200 for b in blocks[p["from"] + 1:min(own.values())]) > 1
    return LATE_NUMBERS if late and p["part"] not in ("judgment", "operative part") else None


_SECTION_HEADING = re.compile(
    r"(?:[IVXLC]+\.|[A-Z]\.|\d+\.\s*[A-Z][A-Z ,'’-]{8,}$)\s|[A-Z][A-Z .,'’()-]{10,}$")


def paragraph(text: str, n: int, count: int = 1, which: Optional[str] = None, looks: Optional[list] = None) -> dict:
    """Paragraph n (to n+count-1) of one part of the judgment, and the
    other parts that have a paragraph with the same number."""
    blocks = text.rstrip("\n").split("\n\n")
    ps = parts(blocks)
    picked = pick_part(ps, which)
    if len(picked) != 1:
        return {"error": "ambiguous_part" if picked else "no_such_part", "asked": which,
                "parts": _choices(ps, picked or ps)}
    p = picked[0]
    own = numbering(blocks, p, looks)
    also = [q["part"] for q in ps if q is not p and n in numbering(blocks, q, looks)]
    notes = [note] if (note := numbering_note(blocks, p, own)) else []
    others = [i for i, m in _numbered(blocks, p) if m == n and i != own.get(n)]
    if n not in own:
        out = {"error": "not_found", "paragraph": n, "part": p["part"], "also_in": also}
        if own:
            out["paragraphs"] = f"{min(own)}-{max(own)}"
        if others:
            # Never a guess: a quoted text, a list or a heading has this number.
            out["not_the_paragraph"] = [blocks[i][:200] for i in others]
            notes.append(f'blocks that start with "{n}." are shown in not_the_paragraph: outside this part\'s own '
                         "numbering, so a quotation, a list or a heading; do not cite them as this paragraph")
        if notes:
            out["note"] = "; ".join(notes)
        return out
    after = [m for m in own if m >= n + count]
    to = own[min(after)] if after else p["to"]
    chunk = blocks[own[n]:to]
    while len(chunk) > 1 and _SECTION_HEADING.match(chunk[-1].replace("*", "")):
        chunk.pop()
    out = {"paragraph": n, "count": count, "part": p["part"], "text": "\n\n".join(chunk), "also_in": also}
    missing = [m for m in range(n + 1, min(after) if after else n + count) if m not in own]
    if missing:
        notes.append(f"no paragraph {', '.join(map(str, missing))} was found in HUDOC's text, so its words may stand "
                     "in this one: check the PDF")
    # Set like a paragraph too: the text alone cannot exclude them.
    twins = [i for i in others if not looks or looks[i] == looks[own[n]] != SET_OFF]
    if twins:
        out["same_number"] = [blocks[i][:200] for i in twins]
        notes.append(f'"{n}." also starts the block(s) in same_number; the one returned fits the numbering of this '
                     "part best, but check it against the PDF")
    if notes:
        out["note"] = "; ".join(notes)
    return out


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------

COUNT_PAGE = 500          # rows per request when counting
COUNT_MAX_ROWS = 10000    # HUDOC gives no rows beyond this; the result says so


def tally_judgments(rows: list[dict]) -> dict:
    """Rows, empty language stubs, and distinct documents (appno + date):
    one judgment's English and French rows count once; a Chamber and a
    later Grand Chamber judgment in the same case count twice."""
    real = [r for r in rows if not is_placeholder(r)]
    distinct = {((r.get("appno") or "").strip(), (r.get("kpdate") or "")[:10]) for r in real}
    return {"rows": len(rows), "stubs": len(rows) - len(real), "judgments": len(distinct)}


def count_judgments(clause: str) -> dict:
    """Read every row the clause matches (up to COUNT_MAX_ROWS) and tally
    them with tally_judgments: the counting method SKILL.md describes."""
    fields = ["itemid", "appno", "kpdate", "isplaceholder"]
    # Sorted by a field that never ties: HUDOC's own ranking changes from one
    # request to the next, so unsorted pages overlap and lose rows.
    sort = "itemid Ascending"
    first = _query(clause, fields=fields, length=COUNT_PAGE, sort=sort)
    total = int(first.get("resultcount") or 0)
    rows = _flatten_columns(first)
    while rows and len(rows) < min(total, COUNT_MAX_ROWS):
        page = _flatten_columns(_query(clause, fields=fields, start=len(rows), length=COUNT_PAGE, sort=sort))
        if not page:
            break
        rows += page
    unique = len({r.get("itemid") for r in rows})
    out = {"resultcount": total, **tally_judgments(rows)}
    if len(rows) < total:
        out["warning"] = f"only the first {len(rows)} of {total} rows were read; narrow the query"
    elif unique < len(rows):
        out["warning"] = f"HUDOC repeated {len(rows) - unique} rows between its pages, so some may be missing: run it again"
    out["counted"] = "distinct appno + date among rows that are not empty language stubs"
    return out


WHOLE_DATABASE = ("HUDOC answers with its whole database when it cannot read a clause, such as docname:(two words): "
                  'write docname:"two words"')


def cmd_search(args: argparse.Namespace) -> int:
    """Run a Lucene-style search and print JSON to stdout."""
    parts = [f"({args.query})"] if args.query.strip() else []
    parts += [zone_clause(z, getattr(args, z)) for z in ZONES if getattr(args, z, None)]
    if not parts:
        raise SystemExit("search: give a query or a section option such as --law")
    if args.count_judgments:
        print(json.dumps(count_judgments(" AND ".join(parts)), indent=2, ensure_ascii=False))
        return 0
    api = _query(
        " AND ".join(parts),
        sort=args.sort,
        start=args.start,
        length=args.length,
        fields=args.select.split(",") if args.select else DEFAULT_FIELDS,
    )
    rows = _flatten_columns(api)
    total = int(api.get("resultcount") or 0)
    warning = {"warning": WHOLE_DATABASE} if total > 200000 else {}
    print(json.dumps(
        {"resultcount": total, **warning, "results": rows},
        indent=2, ensure_ascii=False
    ))
    return 0


def cmd_resolve(args: argparse.Namespace) -> int:
    item = resolve(args.reference, lang_pref=args.lang_pref.split(","),
                   doctype_filter=args.doctype)
    print(json.dumps(item, indent=2, ensure_ascii=False))
    _save_metadata(item)
    return 0


def cmd_metadata(args: argparse.Namespace) -> int:
    item = None
    if looks_like_itemid(args.reference):
        cached = _load_metadata(args.reference)
        # A meta.json from before 1.6.0 lacks publishedby (1.5.0: isplaceholder …).
        if cached and not args.refresh and "publishedby" in cached:
            item = cached
        else:
            item = resolve(args.reference, doctype_filter=args.doctype)
    else:
        item = resolve(args.reference, lang_pref=args.lang_pref.split(","),
                       doctype_filter=args.doctype)
    _save_metadata(item)
    print(json.dumps({**item, "labels": labels(item)}, indent=2, ensure_ascii=False))
    return 0


def cmd_keywords(args: argparse.Namespace) -> int:
    """HUDOC's keyword list (the Keywords filter), searched by label."""
    terms = [t.lower() for t in args.term]
    tax = taxonomy("ECHR Keywords")
    hits = [{"code": code, "label": v["label"],
             "parent": tax.get(v["parent"], {}).get("label") if v["parent"] else None}
            for code, v in tax.items() if all(t in v["label"].lower() for t in terms)]
    print(json.dumps({"count": len(hits), "use_as": 'kpthesaurus="<code>"', "keywords": hits},
                     indent=2, ensure_ascii=False))
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    opts = {k: getattr(args, k) for k in LINK_PROPERTIES if getattr(args, k, None)}
    if not opts:
        raise SystemExit("link: give at least one option, e.g. --text '\"bulk interception\"'")
    print(search_link(opts))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    item = resolve(args.reference, lang_pref=args.lang_pref.split(","),
                   doctype_filter=args.doctype)
    itemid = item["itemid"]
    _save_metadata(item)
    if args.refresh:
        for old in ("judgment.html", "judgment.txt", "judgment.pdf"):
            (ITEMS_DIR / itemid / old).unlink(missing_ok=True)
    if is_placeholder(item):
        raise RuntimeError(
            f"{itemid} is an empty placeholder: HUDOC has no {item.get('languageisocode')} text "
            f"of {item.get('docname')!r}, and no other version was found. Try "
            f"`search 'appno:\"{(item.get('appno') or '').split(';')[0]}\"'`.")

    fmt = args.format
    if fmt == "pdf":
        try:
            p = fetch_pdf(itemid)
        except ChallengeError as e:
            raise ChallengeError(
                f"{e} The user can download the PDF in their own browser: {pdf_url(itemid)}"
            ) from None
    elif fmt == "text":
        p = fetch_text(itemid)
    else:
        raise SystemExit(f"unknown format {fmt}")

    if args.output:
        out = Path(args.output)
        _write_bytes(out, p.read_bytes())
        target = out
    else:
        target = p

    if args.print and fmt == "text":
        print(target.read_text(encoding="utf-8"))
    else:
        print(json.dumps({
            "itemid": itemid,
            "docname": item.get("docname"),
            "appno": item.get("appno"),
            "kpdate": item.get("kpdate"),
            "doctypebranch": item.get("doctypebranch"),
            "languageisocode": item.get("languageisocode"),
            "format": fmt,
            "path": str(target),
            "source_url": WEB_URL + itemid,
            "pdf_url": pdf_url(itemid),
            **_extra(item),
        }, indent=2, ensure_ascii=False))
    return 0


def cmd_citations(args: argparse.Namespace) -> int:
    item = resolve(args.reference, lang_pref=args.lang_pref.split(","),
                   doctype_filter=args.doctype)
    _save_metadata(item)
    cites = parse_scl(item.get("scl") or "")
    print(json.dumps({
        "itemid": item["itemid"],
        "docname": item.get("docname"),
        **_extra(item),
        "cited_count": len(cites),
        "cited": cites,
        "other_appnos": other_appnos(cites, item.get("sclappnos") or ""),
    }, indent=2, ensure_ascii=False))
    return 0


def text_looks(itemid: str, text: str) -> Optional[list]:
    """The look of each block of the cached text, from the HTML it was made
    from; None for a text that came from the PDF."""
    p = ITEMS_DIR / itemid / "judgment.html"
    if not _has_content(p):
        return None
    looks: list = []
    return looks if html_to_text(p.read_text(encoding="utf-8", errors="replace"), looks) == text else None


def _item_text(args: argparse.Namespace) -> tuple[dict, str]:
    """Metadata and text for a reference; an itemid already fetched is read
    from the cache without asking HUDOC."""
    ref = args.reference.strip()
    if m := _LINK_RE.search(ref):
        ref = m.group(1)
    item = _load_metadata(ref) if looks_like_itemid(ref) else None
    if not item or not _has_content(ITEMS_DIR / ref / "judgment.txt"):
        item = resolve(ref, lang_pref=args.lang_pref.split(","), doctype_filter=args.doctype)
        _save_metadata(item)
    return item, fetch_text(item["itemid"]).read_text(encoding="utf-8")


def cmd_opinions(args: argparse.Namespace) -> int:
    """The separate opinions, with the lines they fill in judgment.txt."""
    item, text = _item_text(args)
    blocks = text.rstrip("\n").split("\n\n")
    line, lines = 1, []
    for b in blocks:
        lines.append(line)
        line += b.count("\n") + 2
    ps = parts(blocks)
    looks = text_looks(item["itemid"], text)
    rows = []
    for p in (q for q in ps if q["part"] not in ("judgment", "operative part")):
        own = numbering(blocks, p, looks)
        rows.append({"n": len(rows) + 1, "opinion": p["part"], "first_line": lines[p["from"]],
                     "last_line": (lines[p["to"]] if p["to"] < len(blocks) else line) - 2,
                     "last_paragraph": max(own) if own else None})
        if note := numbering_note(blocks, p, own):
            rows[-1]["note"] = note
    out = {"itemid": item["itemid"], "docname": item.get("docname"), **_extra(item),
           "path": str(ITEMS_DIR / item["itemid"] / "judgment.txt"), "opinions": rows}
    if not rows and str(item.get("separateopinion")).upper() == "TRUE":
        out["warning"] = "HUDOC records a separate opinion, but no heading was recognised; read the end of the text"
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def cmd_paragraph(args: argparse.Namespace) -> int:
    item, text = _item_text(args)
    out = paragraph(text, args.number, args.count, args.part,
                    text_looks(item["itemid"], text))
    print(json.dumps({"itemid": item["itemid"], "docname": item.get("docname"),
                      "date": (item.get("kpdate") or "")[:10], **out, **_extra(item),
                      "source_url": WEB_URL + item["itemid"]}, indent=2, ensure_ascii=False))
    return 1 if "error" in out else 0


def cmd_show(args: argparse.Namespace) -> int:
    if not looks_like_itemid(args.itemid):
        raise SystemExit("show requires an itemid like 001-57619")
    p = ITEMS_DIR / args.itemid / "judgment.txt"
    if not _has_content(p):
        raise SystemExit(f"no cached text for {args.itemid}; run `fetch --format text` first")
    print(p.read_text(encoding="utf-8"))
    return 0


# ---------------------------------------------------------------------------
# CLI wiring
# ---------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(
        prog="hudoc",
        description="Lookup and download ECtHR case law from HUDOC.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    # global lang pref / doctype filter
    lang_arg = ("--lang-pref",)
    lang_kw = dict(default="ENG,FRE",
                   help="Comma-sep ISO codes; first one available wins. Default: ENG,FRE")
    doctype_arg = ("--doctype",)
    doctype_kw = dict(default=None, metavar="BRANCH",
                      help="Filter resolve to this doctypebranch, e.g. ADMISSIBILITY, "
                           "GRANDCHAMBER, CHAMBER. Useful when an appno has both a "
                           "decision and a later judgment.")

    sp = sub.add_parser("search", help="Lucene-style search; returns JSON.")
    sp.add_argument("query", nargs="?", default="",
                    help='e.g. \'docname:"big brother"\' or \'(article="8") AND (respondent="NOR")\'')
    sp.add_argument("--sort", default="kpdate Descending",
                    help='HUDOC sort string. Default: "kpdate Descending"')
    sp.add_argument("-n", "--length", type=int, default=10)
    sp.add_argument("--start", type=int, default=0)
    sp.add_argument("--select", default="",
                    help="Comma-sep field list. Empty = full default set.")
    sp.add_argument("--count-judgments", action="store_true",
                    help="read all matching rows and count distinct judgments (appno + date), stubs left out")
    for zone in ZONES:
        sp.add_argument("--" + zone, metavar="TEXT",
                        help=f"words or a quoted phrase in the {zone} section, as HUDOC's section search finds them")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("resolve", help="Map a name/appno/itemid to a single best HUDOC row.")
    sp.add_argument("reference")
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.set_defaults(func=cmd_resolve)

    sp = sub.add_parser("metadata", help="Full metadata for a case (cached after first call).")
    sp.add_argument("reference")
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.add_argument("--refresh", action="store_true",
                    help="Bypass cache and re-fetch from HUDOC.")
    sp.set_defaults(func=cmd_metadata)

    sp = sub.add_parser("fetch", help="Get the judgment as text or as the official PDF.")
    sp.add_argument("reference")
    sp.add_argument("--format", choices=("pdf", "text"), default="text")
    sp.add_argument("-o", "--output",
                    help="Also copy the result to this path (e.g. outputs/judgment.pdf).")
    sp.add_argument("--print", action="store_true",
                    help="With --format text, print the full text to stdout.")
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.add_argument("--refresh", action="store_true",
                    help="download again (a judgment can be rectified after it was cached)")
    sp.set_defaults(func=cmd_fetch)

    sp = sub.add_parser("citations", help="List ECtHR cases cited (parsed from scl).")
    sp.add_argument("reference")
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.set_defaults(func=cmd_citations)

    sp = sub.add_parser("keywords", help="Find HUDOC keyword codes (for kpthesaurus:) by label.")
    sp.add_argument("term", nargs="*", help='words that must all occur in the label, e.g. "private life"')
    sp.set_defaults(func=cmd_keywords)

    sp = sub.add_parser("link", help="A link to HUDOC's search page with these filters, for the user.")
    for key, (prop, is_list) in LINK_PROPERTIES.items():
        sp.add_argument("--" + key, help=prop + (" (comma-separated)" if is_list else ""))
    sp.set_defaults(func=cmd_link)

    sp = sub.add_parser("opinions", help="List the separate opinions, with their place in the text.")
    sp.add_argument("reference")
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.set_defaults(func=cmd_opinions)

    sp = sub.add_parser("paragraph", help="One paragraph by number: the judgment's own, or an opinion's with --in.")
    sp.add_argument("reference")
    sp.add_argument("number", type=int)
    sp.add_argument("--count", type=int, default=1, help="how many consecutive paragraphs")
    sp.add_argument("--in", dest="part", metavar="PART",
                    help='a judge\'s name, an opinion\'s number from `opinions`, or "operative"')
    sp.add_argument(*lang_arg, **lang_kw)
    sp.add_argument(*doctype_arg, **doctype_kw)
    sp.set_defaults(func=cmd_paragraph)

    sp = sub.add_parser("show", help="Print previously fetched plain text from cache.")
    sp.add_argument("itemid")
    sp.set_defaults(func=cmd_show)

    # Judgment text and metadata contain characters outside cp1252; never let
    # the console encoding turn a successful fetch into a crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = p.parse_args(argv)
    try:
        return args.func(args)
    except RuntimeError as e:
        print(f"hudoc: error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
