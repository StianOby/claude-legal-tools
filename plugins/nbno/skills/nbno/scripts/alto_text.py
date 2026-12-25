#!/usr/bin/env python3
"""
alto_text.py — read nb.no's own OCR of a page.

nb.no OCRed its scans with ABBYY and serves the result as ALTO XML, one file
per page, at

    https://api.nb.no/catalog/v1/metadata/<URN>/altos            (index)
    https://api.nb.no/catalog/v1/metadata/<URN>/altos/<canvas>   (one page)

Public-domain items serve it to anyone. For Bokhylla and FEIDE-licensed items
the endpoint answers 401 even with a logged-in session and an active loan
(verified 2026-09-29), so those pages still need Tesseract.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Tuple

ALTO_BASE = "https://api.nb.no/catalog/v1/metadata"

# (hpos, vpos, width, height, text) in ALTO units
Word = Tuple[float, float, float, float, str]
# (line vpos, line height, words)
Line = Tuple[float, float, List[Word]]


class AltoPage:
    __slots__ = ("width", "height", "unit", "lines")

    def __init__(self, width: float, height: float, unit: str,
                 lines: List[Line]) -> None:
        self.width = width
        self.height = height
        self.unit = unit
        self.lines = lines

    @property
    def words(self) -> int:
        return sum(len(ws) for _, _, ws in self.lines)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_alto(data: bytes) -> Optional[AltoPage]:
    """Parse one ALTO file. Namespace-agnostic (nb.no serves ALTO 1.2 without
    a namespace; later versions carry one). Returns None when there is no
    Page element."""
    root = ET.fromstring(data)
    unit = "pixel"
    page_el = None
    for el in root.iter():
        name = _local(el.tag)
        if name == "MeasurementUnit" and el.text:
            unit = el.text.strip()
        elif name == "Page" and page_el is None:
            page_el = el
    if page_el is None:
        return None
    try:
        pw = float(page_el.get("WIDTH"))
        ph = float(page_el.get("HEIGHT"))
    except (TypeError, ValueError):
        return None

    lines: List[Line] = []
    for tl in page_el.iter():
        if _local(tl.tag) != "TextLine":
            continue
        words: List[Word] = []
        for el in tl:
            name = _local(el.tag)
            if name == "String":
                try:
                    words.append((float(el.get("HPOS")), float(el.get("VPOS")),
                                  float(el.get("WIDTH")), float(el.get("HEIGHT")),
                                  el.get("CONTENT") or ""))
                except (TypeError, ValueError):
                    continue
            elif name == "HYP" and words:
                # Keep the hyphen the page shows.
                x, y, w, h, t = words[-1]
                end = float(el.get("HPOS") or x + w) + float(el.get("WIDTH") or 0)
                words[-1] = (x, y, max(w, end - x), h, t + (el.get("CONTENT") or "-"))
        words = [w for w in words if w[4].strip()]
        if not words:
            continue
        try:
            lv, lh = float(tl.get("VPOS")), float(tl.get("HEIGHT"))
        except (TypeError, ValueError):
            lv = min(w[1] for w in words)
            lh = max(w[1] + w[3] for w in words) - lv
        lines.append((lv, lh, words))
    return AltoPage(pw, ph, unit, lines)


def alto_index(urn: str, read: Callable[[str], bytes]) -> Optional[set]:
    """Canvas names that have ALTO, or None when the item's ALTO is not
    available to us (401/403/404, or no index)."""
    import json
    import urllib.error
    try:
        blob = json.loads(read(f"{ALTO_BASE}/{urn}/altos").decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code >= 500:   # a fault at nb.no, not a refusal: the caller says so
            raise
        return None
    links = (blob.get("_links") or {}).get("alto") or []
    names = {l["href"].rsplit("/", 1)[-1] for l in links if l.get("href")}
    return names or None


def fetch_alto_pages(urn: str, canvases: List[str], read: Callable[[str], bytes],
                     workers: int = 8) -> Dict[str, AltoPage]:
    """Fetch and parse ALTO for each canvas name. Canvases whose ALTO fails
    to download or parse are left out; the caller reports them."""

    def one(canvas: str) -> Tuple[str, Optional[AltoPage]]:
        try:
            return canvas, parse_alto(read(f"{ALTO_BASE}/{urn}/altos/{canvas}"))
        except Exception:  # noqa: BLE001 — one bad page must not stop the rest
            return canvas, None

    out: Dict[str, AltoPage] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for canvas, page in pool.map(one, canvases):
            if page is not None:
                out[canvas] = page
    return out


def plain_text(page: AltoPage) -> str:
    """The page's words, one printed line per line, as nb.no read them."""
    return "\n".join(" ".join(w[4] for w in words) for _lv, _lh, words in page.lines)
