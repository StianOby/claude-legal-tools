#!/usr/bin/env python3
"""
nb_file.py — get nb.no's own PDF of an item, where nb.no offers one.

    python nb_file.py --id URN:NBN:no-nb_digibok_2008091603027 --out <dir>
    python nb_file.py --id … --out <dir> --pages 45-60

This is the file behind the "Last ned" button on nb.no's item page: one
request, with nb.no's own OCR as the text layer. The item's page shows the
button, and accessInfo.actions has "download", on the same items; for any
other item nb.no answers 401, and this script stops before asking.

Written to <out>/AUTHOR_TITLE_(YEAR)[_pA-B].pdf (a newspaper issue: its date).

Exit codes: 0 done, 4 nb.no offers no download of this item, 1 any other error.

zotero_book.py uses download_for_item() for the PDF of a Zotero item.
"""
from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
from zotero_book import (PICTURE_TYPES, _request, compute_basename,  # noqa: E402
                         fetch_nb_metadata, items_page_url, normalise_id,
                         normalize_metadata, urn_form)

GENERATE = "https://api.nb.no/catalog/v1/generate"

# nb.no's `resolutionlevel` counts up from a thumbnail, each level twice the
# one before, until the scan's own size; a higher number then gives the same.
# So a level means nothing by itself: 3 is the full scan of one book and a
# 50 dpi page of a newspaper (11 items measured, 2026-12-17), and leaving
# it out means 4, which is 100 dpi for a newspaper. "normal" therefore takes
# the lowest level that gives a sample page MIN_DPI, in practice 150-200.
LEVELS = (3, 4, 5, 6)
TOP_LEVEL = 9
MIN_DPI = 150

NOT_OFFERED = 4


class NotOffered(Exception):
    """nb.no offers no download of this item (to this network)."""


def check_offered(blob: dict, library_network: bool = False) -> None:
    """Raise NotOffered unless nb.no offers this item's file."""
    info = blob.get("accessInfo") or {}
    if "download" not in (info.get("actions") or []):
        raise NotOffered("nb.no offers no download of this item")
    allowed = info.get("accessAllowedFrom")
    if allowed != "EVERYWHERE" and not library_network:
        # The answer depends on the network, and nb.no has served pages to
        # the cloud that it should not have (SKILL.md Routing).
        raise NotOffered(
            f"this is a {allowed} item: its file may be fetched only on the user's "
            "computer, on a library's network (local route, with --library-network)")


def generate_url(canonical_id: str, level: int, positions: str = "") -> str:
    """The PDF's address, as nb.no's own download dialog builds it.
    positions: "45-60", 1-based places in the item, covers included."""
    return (f"{GENERATE}?urn={urn_form(canonical_id)}&resolutionlevel={level}"
            + (f"&pg={positions}" if positions else "") + "&text=true")


def _open(url: str, timeout: float):
    try:
        return urllib.request.urlopen(_request(url), timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise NotOffered(f"nb.no refused the download (HTTP {e.code})")
        raise


def page_dpi(pdf: bytes) -> Optional[int]:
    """Resolution of a one-page PDF from nb.no: image width over page width."""
    widths = [int(w) for w in re.findall(rb"/Width\s+(\d+)", pdf)]
    box = re.search(rb"/MediaBox\s*\[\s*[\d.]+\s+[\d.]+\s+([\d.]+)", pdf)
    if not widths or not box or not float(box.group(1)):
        return None
    return round(max(widths) / float(box.group(1)) * 72)


def choose_level(canonical_id: str, position: int, quality: str = "normal") -> int:
    """The resolutionlevel to ask for; `position` is the page to measure on."""
    # A map's page box follows the image size, so its dpi says nothing; a
    # picture is wanted at the size it was scanned.
    if quality == "high" or canonical_id.startswith(PICTURE_TYPES):
        return TOP_LEVEL
    for level in LEVELS:
        with _open(generate_url(canonical_id, level, str(position)), 60) as resp:
            dpi = page_dpi(resp.read())
        if dpi is None:
            print("[file] could not measure the page's resolution; taking the scan's own")
            return TOP_LEVEL
        if dpi >= MIN_DPI:
            print(f"[file] resolution: {dpi} dpi")
            return level
    return TOP_LEVEL


def _complete(path: Path) -> bool:
    """A whole PDF: the header, and the end mark in the last bytes."""
    try:
        with open(path, "rb") as f:
            if f.read(5) != b"%PDF-":
                return False
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 1024))
            return b"%%EOF" in f.read()
    except OSError:
        return False


def count_pages(path: Path) -> int:
    """Pages in one of nb.no's PDFs: they keep the page objects uncompressed."""
    return len(re.findall(rb"/Type\s*/Page\b", path.read_bytes()))


def fetch(url: str, path: Path) -> None:
    """Download `url` to `path`; a cut-off download never gets that name."""
    part = path.with_name(path.name + ".part")
    path.parent.mkdir(parents=True, exist_ok=True)
    with _open(url, 120) as resp, open(part, "wb") as f:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    if not _complete(part):
        part.unlink()
        raise OSError("nb.no's answer is not a whole PDF; run the command again")
    part.replace(path)


def download_for_item(canonical: str, blob: dict, out_dir: Path, base: str,
                      positions: Optional[Tuple[int, int]] = None,
                      page_count: int = 0, quality: str = "normal",
                      library_network: bool = False) -> Tuple[Path, str]:
    """Fetch the item's PDF to <out_dir>/<base>.pdf. Returns (path, its
    address). Raises NotOffered, or OSError if the download failed."""
    check_offered(blob, library_network)
    first, last = positions or (1, page_count or 1)
    level = choose_level(canonical, (first + last) // 2, quality)
    url = generate_url(canonical, level, f"{first}-{last}" if positions else "")
    path = Path(out_dir) / f"{base}.pdf"
    # Always fetched anew: the PDF does not say which item it is, so a file
    # of the same name cannot be told from another issue or volume.
    print(f"[file] fetching nb.no's own PDF ({last - first + 1 if positions or page_count else '?'} "
          "pages; about 10 pages a second) ...")
    fetch(url, path)
    want = last - first + 1 if positions else page_count
    got = count_pages(path)
    print(f"[file] {path}  ({path.stat().st_size / 2 ** 20:.1f} MiB, {got} pages)")
    if want and got != want:
        print(f"WARNING: nb.no's PDF has {got} pages, the item {want}: look at it before "
              "relying on it, and tell the user.")
    return path, url


def manifest_labels(canonical: str) -> List[str]:
    """nb.no's page number for each page of the item, in order."""
    from nb_pages import _fetch_manifest
    return [str(c.get("label", "")).strip()
            for c in _fetch_manifest(canonical, {})["sequences"][0]["canvases"]]


def manifest_page_count(canonical: str) -> int:
    return len(manifest_labels(canonical))


def unsettled(labels: List[str], first: int, last: int) -> str:
    """Why nb.no's page numbers do not settle the range first-last."""
    said = []
    for n in sorted({first, last}):
        at = [str(i) for i, label in enumerate(labels, start=1) if label == str(n)]
        said.append(f"p. {n} is at " + (f"position {' and '.join(at)}" if at else "no position"))
    return ("nb.no's page numbers do not settle the range: " + "; ".join(said)
            + ". Find the right positions (nb_pages.py --start N --stop N shows a page) and "
              "run again with --start/--stop")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Get nb.no's own PDF of an item, where nb.no offers one.")
    ap.add_argument("--id", required=True, help="nb.no URN or canonical id (digibok_…).")
    ap.add_argument("--out", required=True, help="Folder for the PDF.")
    ap.add_argument("--pages", default=None, metavar="A-B",
                    help="Printed pages, by nb.no's own page numbers (default: the whole item).")
    ap.add_argument("--page-offset", type=int, default=None,
                    help="With --pages: canvas number = printed page + K.")
    ap.add_argument("--start", type=int, default=None,
                    help="First page by position (1-based, covers included).")
    ap.add_argument("--stop", type=int, default=None, help="Last page by position (inclusive).")
    ap.add_argument("--quality", choices=("normal", "high"), default="normal",
                    help="normal: 150-200 dpi; high: the scan's own size, about four times "
                         "the file. Maps and pictures are always high.")
    ap.add_argument("--library-network", action="store_true",
                    help="LIBRARY items: this runs on the user's computer, on a library's network.")
    args = ap.parse_args(argv)
    args.title_page = False
    import nb_pages   # it imports zotero_book too; only this command needs it
    page_range = nb_pages.check_page_args(ap, args)

    canonical = normalise_id(args.id)
    print(f"[meta] fetching nb.no metadata for {canonical}...")
    blob = fetch_nb_metadata(canonical)
    try:
        check_offered(blob, args.library_network)
        labels = manifest_labels(canonical)
        count = len(labels)
        # nb_pages.py falls back on the scan numbers here and then reads the
        # page to check; a file is not looked at, so no guessing.
        if page_range and args.page_offset is None and \
                nb_pages.labels_are_scan_numbers(canonical, labels):
            raise SystemExit(
                "ERROR: nb.no only counts the scans of this item (1, 2, 3 …), so printed "
                f"p. {page_range[0]} cannot be found by number. Find it with nb_pages.py "
                "--start N --stop N, then run again with --start/--stop or --page-offset K "
                "(the offset can change within a volume).")
        if page_range and args.page_offset is None and not nb_pages.canvas_range_for_labels(
                labels, *page_range):
            raise SystemExit(f"ERROR: {unsettled(labels, *page_range)}.")
        suffix = nb_pages.select_range(canonical, args, page_range)
        positions = None
        if args.start or args.stop:
            positions = (args.start or 1, min(args.stop or count, count))
            if positions[0] > count:
                raise SystemExit(f"ERROR: the item has only {count} pages.")
        base = compute_basename(normalize_metadata(blob)) + suffix
        if args.quality == "high":
            base += "_high"
        download_for_item(canonical, blob, Path(args.out).expanduser().resolve(), base,
                          positions, count, args.quality, args.library_network)
    except NotOffered as e:
        print(f"NO DOWNLOAD: {e}. The item's page: {items_page_url(canonical)}", file=sys.stderr)
        return NOT_OFFERED
    except OSError as e:
        print(f"ERROR: the download failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
