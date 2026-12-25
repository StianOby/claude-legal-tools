"""
Permanent Court of International Justice (1922-1946).

The Court hosts the PCIJ collection at three pages:
  /pcij-series-a    Judgments 1923-1930   (codes A01..A24)
  /pcij-series-b    Advisory opinions 1923-1930  (codes B01..B18)
  /pcij-series-ab   Judgments, Orders, Advisory opinions from 1931  (codes A/B 40..)

Each page renders its cases as an h3 (the case code, e.g. "A10") followed
by an h4 with the case name ('A10 "Lotus"') and one h6 per document
(judgment, dissenting opinions, annexes) containing the PDF link.

Series C, D, E, F are out of scope for this skill — Series C is pleadings
and oral arguments (handled by the future hearing-documents skill); D, E, F
are organisational documents and indexes.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from _common import BASE, abs_url, fetch_cached
from _html import main_content, parse

SERIES_URLS = {
    "a": f"{BASE}/pcij-series-a",
    "b": f"{BASE}/pcij-series-b",
    "ab": f"{BASE}/pcij-series-ab",
}

# Recognise codes like A01, A24, B04, "A/B 53", "A/B53", "AB 53".
_CODE_RE = re.compile(r"^(A/B|AB|A|B)\s*[-/]?\s*(\d{1,3})", re.IGNORECASE)


def _normalise_code(s: str) -> Optional[str]:
    """Return a canonical code like 'A10', 'B04', 'A/B53' from any reasonable input."""
    s = s.strip()
    m = _CODE_RE.match(s.replace(" ", ""))
    if not m:
        m = _CODE_RE.match(s)
        if not m:
            return None
    series = m.group(1).upper()
    num = int(m.group(2))
    if series in ("A", "B"):
        return f"{series}{num:02d}"
    return f"A/B{num}"


def _parse_series_page(html: str) -> list[dict]:
    main = main_content(parse(html))
    cases: list[dict] = []
    current: Optional[dict] = None
    # Walk H3 (case code), H4 (case name) and H6 (PDF links) in order.
    for el in main.iter():
        if el.tag == "h3":
            txt = el.get_text()
            code = _normalise_code(txt)
            if code is None:
                continue
            current = {"code": code, "raw_code": txt, "title": None, "documents": []}
            cases.append(current)
        elif el.tag == "h4" and current is not None:
            txt = el.get_text()
            # Strip leading code if echoed
            stripped = re.sub(r"^(?:A/B|AB|A|B)\s*\d{1,3}\s*", "", txt, count=1).strip()
            if stripped:
                current["title"] = stripped
        elif el.tag == "h6" and current is not None:
            a = el.find("a")
            if a is None or not a.get("href"):
                continue
            href = a["href"]
            if not href.lower().endswith(".pdf"):
                continue
            current["documents"].append(
                {
                    "label": a.get_text(),
                    "url": abs_url(href),
                }
            )
    return cases


def list_cases(series: Optional[str] = None, *, force_refresh: bool = False) -> dict:
    """List PCIJ cases. series in {'a', 'b', 'ab', None for all}."""
    out: dict[str, dict] = {}
    if series in (None, "all"):
        wanted = list(SERIES_URLS.keys())
    elif series.lower() in SERIES_URLS:
        wanted = [series.lower()]
    else:
        return {"error": f"unknown series: {series!r}; use a | b | ab"}
    for s in wanted:
        html, entry, _ = fetch_cached(SERIES_URLS[s], force_refresh=force_refresh)
        out[s] = {
            "url": SERIES_URLS[s],
            "fetched_at": entry.fetched_at,
            "cases": _parse_series_page(html),
        }
    return out


def show(code: str, *, force_refresh: bool = False) -> dict:
    """Return a single PCIJ case by its code (A10, B04, A/B53)."""
    # "Series A No. 10", "P.C.I.J., Series A/B, No. 53"
    norm = _normalise_code(re.sub(r"(?i)^p\.?\s*c\.?\s*i\.?\s*j\.?\W*|\bseries\b|\bnos?\b\.?|,", " ", code))
    if norm is None:
        return _by_name(code, force_refresh)
    if norm.startswith("A/B"):
        series = "ab"
    elif norm.startswith("A"):
        series = "a"
    else:
        series = "b"
    payload = list_cases(series, force_refresh=force_refresh)
    if "error" in payload:
        return payload
    cases = payload[series]["cases"]
    for c in cases:
        if c["code"] == norm:
            return {
                "series": series,
                "case": c,
                "source_url": payload[series]["url"],
                "fetched_at": payload[series]["fetched_at"],
            }
    return {"error": f"PCIJ code {norm} not found in series {series.upper()}, which has {cases[0]['code']} to {cases[-1]['code']}"
            if cases else f"PCIJ code {norm} not found in series {series.upper()}"}


def _by_name(name: str, force_refresh: bool) -> dict:
    """The case whose title has every word of the name ("Lotus")."""
    words = re.findall(r"\w+", _plain(name))
    if not words:
        return {"error": f"unrecognised PCIJ code: {name!r}"}
    found = []
    for series, data in list_cases(None, force_refresh=force_refresh).items():
        if isinstance(data, dict):
            found += [(series, data, c) for c in data["cases"] if all(re.search(rf"\b{re.escape(w)}", _plain(c.get("title") or "")) for w in words)]
    if len(found) == 1:
        series, data, c = found[0]
        return {"series": series, "case": c, "source_url": data["url"], "fetched_at": data["fetched_at"]}
    if found:
        return {"error": f"{name!r} fits several cases: give the code", "matches": [c for _, _, c in found]}
    return {"error": f"{name!r} is neither a PCIJ code (A10, B04, A/B53) nor words of a title: see `pcij list`"}


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
