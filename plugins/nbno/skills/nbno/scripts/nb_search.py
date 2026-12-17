#!/usr/bin/env python3
"""
nb_search.py — find an nb.no item from a bibliographic reference.

The other scripts all start from an item ID (digibok_…). When you have
only author/title/year — a footnote, a bibliography entry — this searches
the public catalogue and prints, per hit, everything needed to pick the
right *edition*: year, publisher, page count, the canonical ID, and the
access class that decides whether it can be read at all.

No credentials: api.nb.no/catalog/v1/items is open and the access class it
reports is the same one `nb_pages.py` checks before fetching pages.

Usage:

    python nb_search.py "Eckhoff Rettskildelære"
    python nb_search.py "Eckhoff Rettskildelære" --year 2001
    python nb_search.py "Rettskildelære" --author Eckhoff --max 20
    python nb_search.py "Lov og Rett" --type tidsskrift
    python nb_search.py "Ibsen" --year 1850-1899 --access everywhere
    python nb_search.py "Eckhoff Rettskildelære" --json

Every word in the query must match somewhere in the record (title,
creators, publisher, subjects…), so "Eckhoff Rettskildelære" is a good
query and a full citation with punctuation is not. Narrow with --year
rather than by adding words. --year takes a year or a range (1850-1899);
--access everywhere|norway|nb keeps only digitised items of that class
(free / Bokhylla / FEIDE loan), --digitised only digitised items.

Reading the output:
  - Hits are listed newest first, and the newest is marked — useful when
    the reference asks for the latest edition. The marker only covers the
    hits shown: with more hits in the catalogue than shown, narrow the
    search before trusting it.
  - Several hits with the same title and different years are different
    editions. Pick the one whose year matches the reference; never
    substitute another edition.
  - A title starting "Utdrag av …" is an excerpt (a compendium reprint of
    a few chapters), not the book.
  - access: EVERYWHERE = free anywhere; NORWAY = free from a Norwegian IP
    (Bokhylla); NB = legal deposit, readable only with a FEIDE loan.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request

API = "https://api.nb.no/catalog/v1/items"
# The plugin's version (plugin.json); tests/nbno checks that they agree.
VERSION = "3.0.3"
USER_AGENT = f"nbno-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"

_MEDIATYPE = {
    "bok": "bøker", "bøker": "bøker", "book": "bøker", "books": "bøker",
    "avis": "aviser", "aviser": "aviser", "newspaper": "aviser",
    "tidsskrift": "tidsskrift", "journal": "tidsskrift",
    # The catalogue's other mediatype values (probed 2026-11-27).
    "kart": "kart", "map": "kart",
    "foto": "bilder", "bilder": "bilder", "photo": "bilder",
    "plakat": "plakater", "poster": "plakater",
    "noter": "noter", "music": "noter",
    "manus": "privatarkivmateriale", "manuscript": "privatarkivmateriale",
    "programrapport": "programrapporter",
    "all": None, "alle": None,
}


def _get(url: str, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# --access -> the catalogue's contentClasses filter (probed 2026-11-27: with
# digital:Ja, public / bokhylla / restricted give only EVERYWHERE / NORWAY /
# NB items; without it, public also matches undigitised records).
_ACCESS = {"everywhere": "public", "norway": "bokhylla", "nb": "restricted"}


def year_filter(year: str) -> str:
    """"1867" -> "1867"; "1850-1899" -> "[1850 TO 1899]" (the catalogue's
    range syntax). Raises ValueError on anything else."""
    m = re.fullmatch(r"\s*(\d{4})\s*(?:[-–]\s*(\d{4})\s*)?", year)
    if not m:
        raise ValueError(year)
    a, b = m.groups()
    return f"[{a} TO {b}]" if b else a


def search(query: str, year: str | None = None, author: str | None = None,
           mediatype: str | None = "bøker", size: int = 10,
           access: str | None = None, digitised: bool = False) -> dict:
    q = query.strip()
    if author:
        q = f"{author.strip()} {q}".strip()
    params = [("q", q), ("size", str(size))]
    if mediatype:
        params.append(("filter", f"mediatype:{mediatype}"))
    if year:
        params.append(("filter", f"year:{year_filter(year)}"))
    if access:
        params.append(("filter", f"contentClasses:{_ACCESS[access]}"))
    if access or digitised:
        params.append(("filter", "digital:Ja"))
    url = API + "?" + urllib.parse.urlencode(params)
    return _get(url)


def _hit(item: dict) -> dict:
    md = item.get("metadata") or {}
    ai = item.get("accessInfo") or {}
    origin = md.get("originInfo") or {}
    urn = (md.get("identifiers") or {}).get("urn") or ""
    return {
        "id": urn.replace("URN:NBN:no-nb_", "") if urn else "",
        "urn": urn,
        "title": (md.get("title") or "").strip(),
        "creators": md.get("creators") or [],
        "year": origin.get("issued") or "",
        "publisher": origin.get("publisher") or "",
        "pages": md.get("pageCount") or "",
        "access": ai.get("accessAllowedFrom") or "?",
        "viewability": ai.get("viewability") or "?",
        "license": ai.get("license") or "?",
        "digital": bool(ai.get("isDigital")),
        "excerpt": (md.get("title") or "").lower().startswith("utdrag"),
    }


def _year_key(year: str) -> int:
    """Sortable year: the first four-digit run ("[1971]", "2001-2002"), or 0."""
    m = re.search(r"\d{4}", str(year))
    return int(m.group()) if m else 0


def _mark_newest(hits: list) -> None:
    """Set h["newest"] on hits already sorted newest-first.

    The flag points at the newest *edition* among several, so it is only
    meaningful when the hits span more than one year; with a single year
    (typical under --year) it would label every hit and tell nothing.
    """
    years = {_year_key(h["year"]) for h in hits}
    newest = _year_key(hits[0]["year"]) if hits else 0
    distinguishes = len(years) > 1
    for h in hits:
        h["newest"] = distinguishes and bool(newest) and _year_key(h["year"]) == newest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("query", help="Words that must all match (author, title).")
    ap.add_argument("--year", help="Publication year, or a range: 1850-1899.")
    ap.add_argument("--author", help="Added to the query; kept separate for readability.")
    ap.add_argument("--type", default="bok",
                    help="bok (default) | avis | tidsskrift | kart | foto | plakat | noter | manus | programrapport | all")
    ap.add_argument("--access", choices=sorted(_ACCESS),
                    help="Only digitised items readable this way: everywhere "
                         "(free), norway (Bokhylla), nb (FEIDE loan).")
    ap.add_argument("--digitised", action="store_true",
                    help="Only digitised items (any access class).")
    ap.add_argument("--max", type=int, default=10, help="Hits to print (default 10).")
    ap.add_argument("--json", action="store_true", help="Machine-readable output.")
    args = ap.parse_args(argv)

    if args.type not in _MEDIATYPE:
        ap.error(f"--type must be one of: {', '.join(sorted(_MEDIATYPE))}")
    if args.year:
        try:
            year_filter(args.year)
        except ValueError:
            ap.error("--year takes a year (1867) or a range (1850-1899)")
    try:
        data = search(args.query, year=args.year, author=args.author,
                      mediatype=_MEDIATYPE[args.type], size=max(1, args.max),
                      access=args.access, digitised=args.digitised)
    except Exception as exc:  # network, JSON
        print(f"ERROR: catalogue search failed: {exc}", file=sys.stderr)
        return 2

    total = (data.get("page") or {}).get("totalElements", 0)
    hits = [_hit(it) for it in (data.get("_embedded") or {}).get("items", [])]
    # Newest first (stable, so equal years keep the catalogue's order).
    hits.sort(key=lambda h: _year_key(h["year"]), reverse=True)
    _mark_newest(hits)

    if args.json:
        print(json.dumps({"total": total, "hits": hits}, ensure_ascii=False, indent=1))
        return 0

    print(f"{total} hit(s) in the catalogue; showing {len(hits)}"
          + (f" for year {args.year}" if args.year else "") + ".")
    if total > len(hits):
        print("Narrow with --year or --author if the one you want is not listed.")
    for h in hits:
        who = "; ".join(h["creators"]) or "(no creator)"
        flag = "  [EXCERPT — not the full book]" if h["excerpt"] else ""
        if h["newest"]:
            flag += "  [NEWEST of the hits shown]"
        print(f"\n{h['id'] or '(no digital copy)'}")
        print(f"  {h['title']}{flag}")
        print(f"  {who}")
        print(f"  {h['year'] or '?'} · {h['publisher'] or '?'} · "
              f"{h['pages'] or '?'} pages")
        if h["digital"]:
            print(f"  access: {h['access']}  viewability: {h['viewability']}  "
                  f"license: {h['license']}")
        else:
            # The catalogue gives undigitised records an access class too
            # (often EVERYWHERE), which reads as "free" but has nothing behind it.
            print("  access: none - not digitised, nothing to read")
    if hits:
        print("\naccess: EVERYWHERE = free; NORWAY = Norwegian IP (Bokhylla); "
              "LIBRARY = a Norwegian library's network; "
              "NB = FEIDE loan required. Free to read is not always out of copyright: "
              "see license (publicdomain, cc…, copyrighted). Pass the id to nb_pages.py (read pages) or "
              "zotero_book.py (Zotero item).")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
