#!/usr/bin/env python3
"""
nb_pages.py — fetch pages of an nb.no item and read them: the text in one
file, the page images beside it.

    python nb_pages.py --id <URN or id> --out <dir>
        --pages A-B                   printed pages, by nb.no's own page
                                      numbers ([--page-offset K]: canvas
                                      number = page + K; SKILL.md Step 3)
        | --title-page                the book's first four pages, with the title page
        | --start N --stop M          canvas range (1-based manifest
                                      positions, covers included)
        [--loan-confirmed]            legal-deposit (NB) items: the
                                      user's own loan (access.md)
        [--size half|full]            half (default) or the scan's own size
        [--ocr auto|nb|tesseract|none] where the text comes from

What it writes (<base> is AUTHOR_TITLE_(YEAR) and the range):

    <out>/<base>.txt        the text, page by page, each page under a line
                            "=== printed p. 27 (canvas …_0027, page_0001.jpg) ==="
    <out>/<base>/           the page images, page_0001.jpg …

The text is nb.no's own OCR (ALTO, see alto_text.py) when the item serves
it, as public-domain items do, and Tesseract's otherwise (-l nor; the model
is fetched from tessdata_fast when the sandbox lacks it). Maps, photos,
posters and manuscripts get images only.

Auth, in short: the requests carry no login. Public-domain items need
none, Bokhylla items a Norwegian IP. Legal-deposit (NB) items need the
user's own digital loan, taken in their browser and confirmed by them
(--loan-confirmed). nb.no's login cannot be carried over to a script: its
tokens are DPoP-bound to the browser (access.md). In December 2026
nb.no served legal-deposit pages to Norwegian IPs without a login; when it
stops, these requests stop with a 403 (troubleshooting.md).

A run that stops early keeps its images and texts: re-run the same command
with the same --out and only the rest is fetched and read.

Exit codes: 0 done; 3 some pages could not be fetched (named in the log and
in the text file); 5 the images are there but not the text (no Tesseract);
1 any other error.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import alto_text  # noqa: E402  (after sys.path mutation)
from geo_check import PROBE_SMALL, probe_tile  # noqa: E402  (the same probe)
from zotero_book import (PICTURE_TYPES, USER_AGENT, NormalizedBook,  # noqa: E402
                         _request, compute_basename, fetch_nb_metadata,
                         normalise_id, normalize_metadata, urn_form)


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------

class AccessHint:
    """Result of pre-flighting an item's access requirements via the catalog API.

    Set early in the pipeline so we can short-circuit a wasted no-auth attempt
    for FEIDE-licensed material instead of failing opaquely.
    """
    __slots__ = ("requires_auth", "geo_gated", "access_allowed_from",
                 "viewability", "login_text", "reason")

    def __init__(self, requires_auth: bool, geo_gated: bool,
                 access_allowed_from: str, viewability: str,
                 login_text: str, reason: str) -> None:
        self.requires_auth = requires_auth
        self.geo_gated = geo_gated
        self.access_allowed_from = access_allowed_from
        self.viewability = viewability
        self.login_text = login_text
        self.reason = reason

    def __repr__(self) -> str:
        return (f"AccessHint(requires_auth={self.requires_auth}, "
                f"geo_gated={self.geo_gated}, "
                f"access_allowed_from={self.access_allowed_from!r}, "
                f"viewability={self.viewability!r}, reason={self.reason!r})")


# accessAllowedFrom values, in increasing order of restriction:
#   EVERYWHERE — open, no credential, works from any IP
#   NORWAY     — Bokhylla: Norwegian IP, but no login
#   LIBRARY    — "Tilgang i norske bibliotek": a Norwegian library's network
#   NB         — legal deposit: Norwegian IP *and* the user's digital loan
_GEO_GATED_FROM = {"NORWAY", "LIBRARY", "NB"}
_LOAN_GATED_FROM = {"NB"}


def check_nb_access(api_blob: dict) -> AccessHint:
    """Inspect the catalog response for signals that auth is required.

    Keys on `accessAllowedFrom`, which is a property of the item and is the
    same whoever asks. The other access fields are properties of *this
    request* and shift under you:

      - `viewability` is NONE anonymously and ALL once the caller may read it;
      - `legalDepositLoginText` is the "log in to read this" prompt, so it is
        present anonymously and **absent** once the caller is logged in;
      - `legalDepositReservationStatus` only appears for a logged-in user.

    Verified 2026-09-06 by reading digibok_2014050705024 anonymously and as a
    logged-in FEIDE user from the same IP a minute apart. Keying on those
    fields alone made this function report requires_auth=False for a
    FEIDE-licensed item that still needs the user's loan — the exact case
    the pre-check exists to catch.
    """
    access = api_blob.get("accessInfo") or {}
    allowed_from = (access.get("accessAllowedFrom") or "").strip().upper()
    viewability = (access.get("viewability") or "").strip().upper()
    login_text = (access.get("legalDepositLoginText") or "").strip()

    geo_gated = allowed_from in _GEO_GATED_FROM
    requires_auth = False
    reason = ""
    if allowed_from in _LOAN_GATED_FROM:
        requires_auth = True
        reason = (f"accessInfo.accessAllowedFrom == {allowed_from} "
                  "(legal deposit: needs the user's own digital loan)")
    elif login_text:
        requires_auth = True
        reason = f"accessInfo.legalDepositLoginText present ({login_text[:80]!r})"
    elif viewability == "NONE" and allowed_from not in ("EVERYWHERE", "NORWAY", "LIBRARY"):
        # Keep the old signal as a backstop for item classes we haven't
        # characterised, but never let it fire on an item the API says is
        # readable from everywhere, nor on a Bokhylla item, where NONE means
        # a non-Norwegian IP, which no credential fixes (main() says so), nor
        # on a LIBRARY item, where it means another network than a library's.
        requires_auth = True
        reason = "accessInfo.viewability == NONE"

    return AccessHint(requires_auth, geo_gated, allowed_from or "?",
                      viewability or "?", login_text, reason)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def _fetch_manifest(canonical_id: str, hdr_api: Dict[str, str],
                    timeout: float = 30.0) -> dict:
    """Fetch the IIIF presentation manifest.

    nb.no exposes two endpoints with different coverage:
      - /catalog/v1/items/<id>/manifest             — works for most digibok
      - /catalog/v1/iiif/URN:NBN:no-nb_<id>/manifest — required for some
        pliktmonografi items where /items/ returns 404.

    We try the first and fall back to the second on 404, so callers don't
    need to know which form a given item uses.
    """
    candidates = [
        f"https://api.nb.no/catalog/v1/items/{canonical_id}/manifest",
        f"https://api.nb.no/catalog/v1/iiif/{urn_form(canonical_id)}/manifest",
    ]
    last_err: Optional[Exception] = None
    for url in candidates:
        try:
            req = _request(url, headers=hdr_api)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 404:
                continue
            raise
    raise SystemExit(
        "ERROR: manifest fetch failed for both /items/ and /iiif/ endpoints "
        f"({last_err!r})."
    )


# HTTP statuses worth retrying: rate limiting and transient server errors.
_RETRY_STATUS = {429, 500, 502, 503, 504}
_RETRY_DELAYS = (2.0, 5.0, 12.0)


def _read_url(url: str, headers: Dict[str, str], timeout: float) -> bytes:
    """GET `url` and return the body, retrying transient failures (timeouts,
    dropped connections, 429 and 5xx) with backoff. 403/404 and other
    client errors are raised at once — they mean "not allowed" or "not
    there", which a retry will not change."""
    for attempt in range(len(_RETRY_DELAYS) + 1):
        try:
            req = _request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in _RETRY_STATUS or attempt == len(_RETRY_DELAYS):
                raise
            delay = _RETRY_DELAYS[attempt]
            retry_after = e.headers.get("Retry-After") if e.headers else None
            if retry_after and retry_after.isdigit():
                delay = min(float(retry_after), 60.0)
        except (OSError, http.client.HTTPException):
            # URLError, timeouts, dropped connections, truncated bodies.
            if attempt == len(_RETRY_DELAYS):
                raise
            delay = _RETRY_DELAYS[attempt]
        time.sleep(delay)
    raise AssertionError("unreachable")


def _fetch_iiif_info(base_url: str, hdr_img: Dict[str, str],
                     timeout: float = 15.0) -> dict:
    """GET <base_url>/info.json — the IIIF Image API descriptor.

    Returns a dict with at least `width`, `height`, and `sizes` (a list of
    {width, height} entries that the resolver will actually serve without
    silently downsampling).
    """
    return json.loads(_read_url(f"{base_url}/info.json", hdr_img, timeout).decode("utf-8"))


# Page sizes. nb.no's resolver serves each scan at full size and at 1/2,
# 1/4, … of it (info.json `sizes`), and asking for any other width gets a
# silently smaller image. Half size (~1100 px wide, ~145 dpi on a book page)
# is the default: OCR on it matched full-size OCR 99.6 % on three law books,
# and it needs 4 tiles a page where full size needs 12 (measured 2026-10-23).
SIZES = {"half": 2, "full": 1}


class PageImageError(Exception):
    """nb.no answered a page or tile request with something that is not the
    image asked for: an empty body, a non-image, or the wrong pixel size."""


# Pillow refuses images above ~179 megapixels as possible decompression
# bombs. nb.no's maps are larger at full size (18217 x 13488 = 246 MP,
# 17071 x 24236 = 414 MP; 2026-11-27), and the pages come from nb.no at the
# size its manifest states, so the limit is raised well above any scan.
MAX_IMAGE_PIXELS = 2_000_000_000


# The worker threads all reach _ensure_pillow at once; without this lock
# each of them started its own pip install (8 at once on the local VM,
# 2026-11-27).
_PILLOW_LOCK = threading.Lock()


def _ensure_pillow():
    """Import PIL.Image, pip-installing Pillow into _pylib on first use (the
    local VM's Python has none, 2026-11-26).
    Raises Pillow's image-size limit to MAX_IMAGE_PIXELS. Thread-safe."""
    with _PILLOW_LOCK:
        return _ensure_pillow_locked()


def _ensure_pillow_locked():
    for attempt in range(2):
        try:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
            return Image
        except ImportError:
            if attempt == 0:
                _ensure_pylib_on_path()   # installed by an earlier call?
    _pip_install_to_pylib(["Pillow"])   # prints the one "[pip] installing" line
    import importlib
    importlib.invalidate_caches()   # _pylib's directory listing is cached
    try:
        from PIL import Image  # noqa: F811
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        return Image
    except ImportError as exc:
        raise SystemExit(
            "ERROR: Pillow is required and could not be installed. Install with: "
            f"pip install --target {_pylib_target()} --break-system-packages "
            f"-c {CONSTRAINTS} Pillow"
        ) from exc


def _read_image(url: str, headers: Dict[str, str], timeout: float) -> Tuple[bytes, Tuple[int, int]]:
    """GET an image and return (bytes, (w, h)). Raises PageImageError on an
    empty or unreadable body: nb.no has answered some region requests with
    HTTP 200 and no body at all (2026-11-26), which must fail the page with
    a clear message rather than as a PIL exception or a blank tile."""
    import io
    Image = _ensure_pillow()
    data = _read_url(url, headers, timeout)
    if not data:
        raise PageImageError(f"empty response (HTTP 200, no body) for {url}")
    try:
        with Image.open(io.BytesIO(data)) as im:
            size = im.size
    except Exception as exc:  # noqa: BLE001 - PIL raises several kinds
        raise PageImageError(f"not an image ({len(data)} bytes) for {url}") from exc
    return data, size


def _fetch_page_singleshot(
    base_url: str, scale: int, hdr_img: Dict[str, str],
    timeout: float = 30.0,
) -> Tuple[Optional[bytes], Optional[Tuple[int, int]]]:
    """One request for the whole page at 1/`scale` of full size
    (/full/pct:50/ for half, /full/full/ for full). Returns (bytes, (w,h)).

    The (w,h) tuple is the *actual* size of the returned image as measured by
    PIL — callers compare it with the canvas size to detect silent
    downsampling. Returns (None, None) when refused (403/404) or answered
    with an empty or unreadable body; the caller then uses tiles.

    Which items get a single image at half size has changed: on 2026-10-23
    anything but public domain got 403 above 1/4 size; on 2026-11-26 a loaned
    legal-deposit book (NB) was served every page at half size this way. So
    it is tried first for every item.
    """
    size = "full" if scale == 1 else f"pct:{100 // scale}"
    url = f"{base_url}/full/{size}/0/default.jpg"
    try:
        return _read_image(url, hdr_img, timeout)
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None, None
        raise
    except PageImageError:
        return None, None


def _tile_starts(full: int, step: int) -> List[int]:
    """Region origins along one axis of a canvas `full` px long, `step` px a
    region. The last region is moved back so it keeps the whole step and
    overlaps its neighbour: nb.no answers a narrower region at the right
    edge with an empty body, and one moved back with the full width works
    (2026-11-26). An axis no longer than one step is one region."""
    if full <= step:
        return [0]
    n = -(-full // step)
    return [i * step for i in range(n - 1)] + [full - step]


def _fetch_page_tiled(
    base_url: str, info: dict, hdr_img: Dict[str, str],
    scale: int = 1, tile_size: int = 1024, timeout: float = 30.0,
) -> Optional[bytes]:
    """Fetch a canvas at 1/`scale` of full size as regionByPx tiles and
    stitch with PIL. Returns None when a tile is refused (403/404).

    The resolver serves any region, scaled down, as long as the image it
    returns is at most 1024 px a side. So each tile is a region of
    1024*scale px, returned at 1024: 4 tiles a page at half size, 12 at
    full (2026-10-23).

    Every tile is checked before it is pasted: an empty body, or a tile
    whose pixel size is not the one asked for, fails the page with
    PageImageError. On 2026-11-26 nb.no returned a region at full size when
    asked for `,h` (height only), and pasting those quietly gave pages that
    showed only their top-left quarter.
    """
    import io
    Image = _ensure_pillow()
    full_w = int(info.get("width") or 0)
    full_h = int(info.get("height") or 0)
    if full_w <= 0 or full_h <= 0:
        return None
    out_w, out_h = -(-full_w // scale), -(-full_h // scale)
    tiles: List[Tuple[int, int, bytes]] = []
    step = tile_size * scale
    for y in _tile_starts(full_h, step):
        for x in _tile_starts(full_w, step):
            tw = min(step, full_w)
            th = min(step, full_h)
            want = (-(-tw // scale), -(-th // scale))
            size = "full" if scale == 1 else f"{want[0]},"
            url = f"{base_url}/{x},{y},{tw},{th}/{size}/0/default.jpg"
            try:
                data, got = _read_image(url, hdr_img, timeout)
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):
                    return None
                raise
            # 1 px of slack for the server's rounding of an odd length.
            if abs(got[0] - want[0]) > 1 or abs(got[1] - want[1]) > 1:
                raise PageImageError(
                    f"tile {x},{y},{tw},{th} came back {got[0]}x{got[1]}, "
                    f"expected {want[0]}x{want[1]}")
            # A tile reaching the far edge is pasted flush with the canvas
            # edge: x // scale rounds down, and with an odd length that left
            # the last row or column white.
            tiles.append((out_w - got[0] if x + tw >= full_w else x // scale,
                          out_h - got[1] if y + th >= full_h else y // scale, data))
    # Fetching is network-bound and runs on all --workers threads; the
    # stitched canvas and JPEG encode are CPU- and memory-bound, so only one
    # page per usable CPU is stitched at a time.
    with _STITCH_SLOTS:
        canvas = Image.new("RGB", (out_w, out_h), "white")
        for x, y, data in tiles:
            canvas.paste(Image.open(io.BytesIO(data)).convert("RGB"), (max(0, x), max(0, y)))
        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


# Pages fetched before deciding that every page will fail.
_EARLY_PAGES = 8
_NO_PAGES_HINT = (
    "Check, in this order: (1) is the egress IP Norwegian? "
    "accessAllowedFrom NORWAY/NB items 403 on every page regardless of "
    "login; (2) for a FEIDE-licensed item, has the user taken the digital "
    "loan in a browser; (3) has nb.no stopped serving legal-deposit pages "
    "outside its own viewer (troubleshooting.md)?")


def fetch_pages(canonical_id: str, folder: Path, size: str = "half",
                workers: int = 12, tiles: str = "auto",
                start: Optional[int] = None,
                stop: Optional[int] = None) -> List[Dict[str, Any]]:
    """Fetch page images into `folder` (page_0001.jpg …, numbered within the
    selection) and return one entry per page, in order: {"canvas", "label"
    (nb.no's printed page number), "path" (None when it could not be had),
    "why"}. The _C2 canvas (the spine) is left out.

    start/stop select a 1-based, inclusive range of manifest canvases (by
    position, covers included); stop is clamped to the number of canvases.

    No auth is sent. `api.nb.no` serves manifests and metadata to anyone;
    Bokhylla and (in December 2026) legal-deposit pages need a Norwegian IP.

    tiles is one of:
      - auto:   one request first, for every item; tiles on 403, an empty
                answer or a silent downsample. Once a few pages have been
                refused and none served, the rest go straight to tiles.
      - always: skip the one request; tile every page
      - never:  one request only

    When the first _EARLY_PAGES pages all fail, the run stops there with
    the access hint. Every request retries transient failures (timeouts,
    429, 5xx), and pages that still fail get a second, slower pass. Pages
    already in `folder` from an earlier run are not fetched again.
    """
    if start is not None and start < 1:
        raise ValueError(f"start must be >= 1 (got {start})")
    if stop is not None and stop < (start or 1):
        raise ValueError(f"stop must be >= start (got start={start}, stop={stop})")
    if size not in SIZES:
        raise ValueError(f"size must be one of {sorted(SIZES)} (got {size!r})")
    folder = Path(folder)
    scale = SIZES[size]
    from concurrent.futures import ThreadPoolExecutor

    referer = f"https://www.nb.no/items/{urn_form(canonical_id)}"
    hdr_api: Dict[str, str] = {}
    hdr_img = {"referer": referer}

    manifest = _fetch_manifest(canonical_id, hdr_api)
    canvases = manifest["sequences"][0]["canvases"]
    scan_numbers = labels_are_scan_numbers(
        canonical_id, [str(c.get("label", "")).strip() for c in canvases])
    if start is not None or stop is not None:
        total = len(canvases)
        lo = start or 1
        hi = min(stop, total) if stop is not None else total
        if lo > total:
            raise SystemExit(f"ERROR: --start {lo} is beyond the {total} canvases "
                             "in the manifest.")
        canvases = canvases[lo - 1:hi]
        print(f"[iiif] page range: canvases {lo}-{hi} of {total}")

    entries: List[Dict[str, Any]] = []
    for c in canvases:
        canvas_name = c["@id"].split("/")[-1]
        base = c["images"][0]["resource"]["service"]["@id"]
        entries.append({"canvas": canvas_name, "base_url": base,
                        "label": str(c.get("label", "")).strip(),
                        "width": int(c.get("width") or 0),
                        "height": int(c.get("height") or 0)})

    # The folder is named after the printed pages, not the canvases: a re-run
    # with another --page-offset would otherwise reuse the wrong canvases.
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / "canvases.txt"
    wanted = "\n".join(e["canvas"] for e in entries) + "\n"
    if marker.exists() and marker.read_text(encoding="utf-8") != wanted:
        for old in folder.glob("page_*"):
            old.unlink()
        print("[iiif] the cached pages were for other canvases; starting afresh")
    marker.write_text(wanted, encoding="utf-8")

    label = "half size" if scale == 2 else "full size"
    how = {"always": "as tiles", "never": "one request each",
           "auto": "one request each, tiles where refused"}[tiles]
    print(f"[iiif] manifest has {len(entries)} canvases; pages at {label}, {how}")

    def tiled(entry) -> Optional[bytes]:
        # The manifest holds each canvas's image descriptor, size included, and
        # nb.no's own viewer builds its tiles from that. info.json is asked for
        # only without it: since December 2026 it is an empty 200 for every
        # item, public domain too (2026-12-25).
        info = {"width": entry["width"], "height": entry["height"]}
        if not (info["width"] and info["height"]):
            try:
                info = _fetch_iiif_info(entry["base_url"], hdr_img)
            except urllib.error.HTTPError:
                return None
            except ValueError as exc:
                raise PageImageError(f"info.json without content for {entry['canvas']}") from exc
        return _fetch_page_tiled(entry["base_url"], info, hdr_img, scale=scale)

    # --tiles auto: after this many refused one-request pages, with none
    # served, the rest go straight to tiles (a Bokhylla item
    # would otherwise cost one refused request per page). Updated from
    # several threads without a lock; a lost update only delays the switch.
    single = {"served": 0, "refused": 0}
    REFUSALS_BEFORE_TILES = 3

    # Every page reports how it was fetched and the caller tallies the modes;
    # counting inside the workers would race (12 threads, non-atomic +=).
    def fetch_page(idx_entry: Tuple[int, Dict[str, Any]]) -> Tuple[int, Optional[str], str]:
        idx, entry = idx_entry
        if entry["canvas"].endswith("_C2"):
            return idx, None, "skipped_c2"
        path = folder / f"page_{idx:04d}.jpg"
        if path.exists():
            return idx, str(path), "cached"   # from an earlier run (resume)

        data: Optional[bytes] = None
        mode = "single"

        if tiles == "always" or (
                tiles == "auto" and not single["served"]
                and single["refused"] >= REFUSALS_BEFORE_TILES):
            data = tiled(entry)
            mode = "tiled"
        else:
            data, actual = _fetch_page_singleshot(entry["base_url"], scale, hdr_img)
            want_w = -(-entry["width"] // scale) if entry["width"] else 0
            want_h = -(-entry["height"] // scale) if entry["height"] else 0
            if data is not None and actual is not None:
                # Tolerate 1–4 px of rounding; anything smaller is a
                # silent downsample.
                if (want_w and actual[0] < want_w - 4) or (want_h and actual[1] < want_h - 4):
                    mode = "single_downsampled"
                    if tiles == "auto":
                        retry = tiled(entry)
                        if retry is not None:
                            data = retry
                            mode = "tiled_after_downsample"
                else:
                    single["served"] += 1
            elif tiles == "auto":
                # Refused or empty → try tiles.
                single["refused"] += 1
                data = tiled(entry)
                if data is not None:
                    mode = "tiled_after_403"

        if data is None:
            return idx, None, mode + "_failed"
        # Written under another name and renamed, so a run killed mid-write
        # never leaves a truncated page that the next run takes as done.
        part = path.with_name(path.name + ".part")
        part.write_bytes(data)
        os.replace(part, path)
        return idx, str(path), mode

    def fetch_page_safe(idx_entry):
        # One page's network error (after _read_url's retries) must not
        # abort the other pages.
        try:
            return fetch_page(idx_entry)
        except Exception as e:  # noqa: BLE001
            return idx_entry[0], None, f"error_failed ({type(e).__name__}: {e})"

    t0 = time.time()
    results: Dict[int, Optional[str]] = {}
    modes: Dict[int, str] = {}
    work = list(enumerate(entries, start=1))
    have = sum(1 for i, _ in work if (folder / f"page_{i:04d}.jpg").exists())
    if have:
        print(f"[iiif] resuming: {have} of {len(work)} pages already in {folder}")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # The first pages on their own: when every one of them fails, so
        # will the rest (no Norwegian IP, or nb.no refuses the item), and
        # fetching and retrying many failures used up a 170 s
        # call with nothing written (2026-11-26).
        for idx, path, mode in pool.map(fetch_page_safe, work[:_EARLY_PAGES]):
            results[idx] = path
            modes[idx] = mode
        tried = [m for m in modes.values() if m != "skipped_c2"]
        if len(work) > _EARLY_PAGES and tried and not any(results.values()):
            raise SystemExit(
                f"ERROR: the first {len(tried)} pages all failed, so the rest "
                "were not tried.\n       First failure: "
                f"{next(m for m in modes.values() if m != 'skipped_c2')[:200]}\n"
                f"       {_NO_PAGES_HINT}")
        for idx, path, mode in pool.map(fetch_page_safe, work[_EARLY_PAGES:]):
            results[idx] = path
            modes[idx] = mode

    # Second pass for failed pages, two at a time after a pause: a burst of
    # 429s or a flaky tile server usually lets them through on a retry.
    retry = [i for i, m in modes.items() if m.endswith("_failed") or "_failed " in m]
    if retry:
        print(f"[iiif] {len(retry)} page(s) failed; retrying them more slowly ...")
        time.sleep(5)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for idx, path, mode in pool.map(
                fetch_page_safe, [(i, entries[i - 1]) for i in retry]
            ):
                results[idx] = path
                modes[idx] = mode

    elapsed = time.time() - t0
    ok = sum(1 for v in results.values() if v)
    tile_count = sum(1 for m in modes.values() if m.startswith("tiled"))
    downsample_count = sum(1 for m in modes.values() if "downsample" in m)
    failed = sorted(i for i, m in modes.items() if "_failed" in m)
    # The _C2 canvas is the book's spine (digibok_2026030948010, 2026-12-08),
    # not a page: it is left out and not counted.
    spines = [entries[i - 1]["canvas"] for i, m in sorted(modes.items())
              if m == "skipped_c2"]
    if spines:
        print(f"[iiif] left out by design: {', '.join(spines)} (the spine, not a page)")
    print(f"[iiif] {ok}/{len(entries) - len(spines)} pages in {elapsed:.1f}s "
          + (f"({have} from the earlier run) " if have else "")
          + f"(tiled: {tile_count}, single-shot downsamples observed: "
          f"{downsample_count}"
          + (f", failed: {len(failed)}" if failed else "")
          + ")")

    if not any(results.values()):
        reason = next((failure_reason(m) for m in modes.values() if m != "skipped_c2"), "")
        raise SystemExit(f"ERROR: no pages fetched. First failure: {reason[:200]}\n"
                         f"       {_NO_PAGES_HINT}")
    for idx in failed:
        print(f"[iiif]   canvas {entries[idx - 1]['canvas']} not fetched: "
              f"{failure_reason(modes[idx])}")
    return [{"canvas": e["canvas"], "label": e["label"], "path": results[i],
             "scan_numbers": scan_numbers,
             "why": "" if results[i] else failure_reason(modes[i])}
            for i, e in enumerate(entries, start=1) if modes[i] != "skipped_c2"]


_FAILURE_REASONS = {
    "single_failed": "refused or empty as one request, and as tiles",
    "single_downsampled_failed": "served only downsampled, and refused as tiles",
    "tiled_failed": "refused or empty as tiles",
}


def failure_reason(mode: str) -> str:
    """Why a page failed, in words, from fetch_page's mode string."""
    if mode.startswith("error_failed"):
        return "network error " + mode[len("error_failed"):].strip(" ()")
    return _FAILURE_REASONS.get(mode, mode)


# ---------------------------------------------------------------------------
# OCR setup
# ---------------------------------------------------------------------------

def usable_cpus() -> int:
    """CPUs this process may actually use. os.cpu_count() reports the host's
    cores; a sandbox limited by CPU affinity or a cgroup quota gets fewer."""
    n = os.cpu_count() or 1
    try:
        n = min(n, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        pass
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            n = min(n, int(quota) // int(period))
    except (OSError, ValueError):
        pass
    return max(1, n)


# Pages being stitched from tiles at once (see _fetch_page_tiled).
_STITCH_SLOTS = threading.BoundedSemaphore(usable_cpus())


def default_ocr_jobs() -> int:
    """Pages read at a time: the usable CPUs less one, at most 6 (ocr_env
    holds each Tesseract to its share). On the Cowork local VM (4 CPUs) 3 jobs did ~48
    pages/min against ~15 with the old half-the-CPUs default (2026-12-08);
    the 2-vCPU cloud sandbox gets 1, as before (4 there thrashed to ~24
    s/page against ~4 s/page with 1)."""
    return max(1, min(6, usable_cpus() - 1))


def ocr_env(jobs: int) -> dict:
    """Environment for Tesseract: cap Tesseract's OpenMP threads so that
    jobs x threads stays within the usable CPUs."""
    env = os.environ.copy()
    env.setdefault("OMP_THREAD_LIMIT", str(max(1, usable_cpus() // jobs)))
    return env


# Language models come from tessdata_fast, the set Debian/Ubuntu package.
# Tesseract has no Nynorsk model: `nor` covers Norwegian.
# Tried in order. Not github.com/<repo>/raw/...: the cloud sandbox's proxy
# answers 403 for any github.com repo path not attached to the session
# (Cowork probe 2026-11-27); raw.githubusercontent.com and jsDelivr pass.
TESSDATA_URLS = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{code}.traineddata",
    "https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_fast@main/{code}.traineddata",
)


def fetch_tessdata(code: str) -> bytes:
    """The tessdata_fast model for `code`, from the first source that
    serves it. Raises the last error when none does."""
    last = None
    for url in TESSDATA_URLS:
        try:
            req = urllib.request.Request(url.format(code=code),
                                         headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except (OSError, http.client.HTTPException) as exc:
            last = exc
    raise last


def _tessdata_dir() -> Path:
    """Where fetched language models live: beside _pylib, so they survive
    across Cowork bash calls the same way the pip installs do."""
    return _pylib_target().parent / "_tessdata"


def _list_langs() -> Tuple[set, Optional[Path]]:
    """Installed tesseract languages, and the tessdata dir they come from
    (read from the 'List of available languages in "<dir>"' header)."""
    out = subprocess.run(["tesseract", "--list-langs"],
                         capture_output=True, text=True, timeout=10)
    langs, source = set(), None
    for ln in (out.stdout + out.stderr).splitlines():
        ln = ln.strip()
        if ln.startswith("List of available"):
            m = re.search(r'"([^"]+)"', ln)
            if m:
                source = Path(m.group(1))
        elif ln and " " not in ln:
            langs.add(ln)
    if source is None or source.resolve() == _tessdata_dir().resolve():
        # No dir printed, or it is our own fetch dir (TESSDATA_PREFIX from an
        # earlier run): find the system one so its files get copied along.
        source = _guess_tessdata_dir() or source
    return langs, source


# Tesseract 4.x prints "List of available languages (2):" without the
# directory (seen on the Cowork local VM, 4.1.1, 2026-09-30). Without it
# _fetch_tessdata() copied nothing and pointed TESSDATA_PREFIX at a dir with
# only the fetched model, so tesseract could not even load eng.
_TESSDATA_GLOBS = (
    "/usr/share/tesseract-ocr/*/tessdata",
    "/usr/share/tesseract-ocr/tessdata",
    "/usr/share/tessdata",
    "/usr/local/share/tessdata",
    "/usr/local/share/tesseract-ocr/*/tessdata",
    "/opt/homebrew/share/tessdata",
)


def _guess_tessdata_dir() -> Optional[Path]:
    """The system tessdata dir (the first standard location holding any
    model), for when tesseract did not say where it is."""
    import glob
    for pattern in _TESSDATA_GLOBS:
        for c in sorted(glob.glob(pattern), reverse=True):
            if any(Path(c).glob("*.traineddata")):
                return Path(c)
    return None


def _fetch_tessdata(codes: List[str], system_dir: Optional[Path]) -> List[str]:
    """Download missing language models into a private tessdata dir and
    point TESSDATA_PREFIX at it. Returns the codes now present there.

    Cowork sandboxes have shipped with only eng+osd and no root for apt-get,
    while raw.githubusercontent.com is reachable. Output formats need more
    than .traineddata files, so the system dir's models, configs/, tessconfigs/ and pdf.ttf
    are copied along — whichever of them exist; tessconfigs/ is missing on
    some installs.
    """
    target = _tessdata_dir()
    target.mkdir(parents=True, exist_ok=True)
    if (system_dir and system_dir.is_dir()
            and system_dir.resolve() != target.resolve()):
        for item in system_dir.iterdir():
            dst = target / item.name
            if dst.exists():
                continue
            try:
                if item.is_dir() and item.name in ("configs", "tessconfigs"):
                    shutil.copytree(item, dst, copy_function=shutil.copyfile)
                elif item.suffix == ".traineddata" or item.name == "pdf.ttf":
                    shutil.copyfile(item, dst)
            except OSError as exc:
                print(f"[ocr] could not copy {item} ({exc})")
    present = []
    for code in codes:
        dst = target / f"{code}.traineddata"
        if not dst.exists():
            try:
                data = fetch_tessdata(code)
            except (OSError, http.client.HTTPException) as exc:
                print(f"[ocr] could not fetch {code}.traineddata ({exc})")
                continue
            if len(data) < 100_000:   # an error page, not a model
                print(f"[ocr] no tessdata_fast model for {code!r}")
                continue
            dst.write_bytes(data)
        present.append(code)
    if present:
        os.environ["TESSDATA_PREFIX"] = str(target)
    return present


def tesseract_preflight(requested: str) -> str:
    """Make the requested language packs available, or degrade.

    A pack that is not installed is fetched from tessdata_fast into
    _tessdata/ (see _fetch_tessdata); a model fetched by an earlier run —
    is reused. Codes that still cannot be had are
    dropped with a warning. If *none* is available, falls back to `eng`
    (with a warning) when that is installed, and otherwise exits with the
    install hint rather than letting Tesseract fail on every page.
    """
    if shutil.which("tesseract") is None:
        return requested
    tdir = _tessdata_dir()
    if not os.environ.get("TESSDATA_PREFIX") and any(tdir.glob("*.traineddata")):
        os.environ["TESSDATA_PREFIX"] = str(tdir)
    try:
        available, system_dir = _list_langs()
    except (subprocess.TimeoutExpired, OSError):
        return requested
    requested_codes = [c for c in requested.split("+") if c]
    missing = [c for c in requested_codes if c not in available]
    if missing:
        got = _fetch_tessdata(missing, system_dir)
        if got:
            print(f"[ocr] fetched {'+'.join(got)} from tessdata_fast into "
                  f"{tdir} (TESSDATA_PREFIX set)")
            try:
                available, _ = _list_langs()
            except (subprocess.TimeoutExpired, OSError):
                available |= set(got)
    kept = [c for c in requested_codes if c in available]
    missing = [c for c in requested_codes if c not in available]
    if missing:
        print(f"[ocr] tesseract is missing language pack(s): "
              f"{'+'.join(missing)} "
              f"(installed: {', '.join(sorted(available)) or '(none)'})")
        if kept:
            print(f"[ocr] degrading to: {'+'.join(kept)}")
            return "+".join(kept)
        if "eng" in available:
            print("[ocr] WARNING: no requested language available; falling "
                  "back to eng. Expect worse recognition of Norwegian text "
                  "— install with: apt-get install tesseract-ocr-nor")
            return "eng"
        raise SystemExit(
            f"ERROR: none of the requested tesseract pack(s) ({requested}) "
            "is installed or could be fetched, and eng is not available "
            "either. Install with: apt-get install tesseract-ocr-nor, or "
            "pass --ocr-langs with an installed code."
        )
    return requested

def _pylib_target() -> Path:
    """Persistent pip --target directory.

    pip --user installs go to ~/.local/, which Cowork wipes between bash
    invocations. Installing with --target into a workspace-relative path
    (default: outputs/_pylib via NBNO_OUT_DIR) survives across calls.
    Callers must add this to PYTHONPATH and outputs/_pylib/bin to PATH.
    """
    out = os.environ.get("NBNO_PYLIB")
    if out:
        return Path(out).expanduser().resolve()
    out_dir = os.environ.get("NBNO_OUT_DIR")
    if out_dir:
        return (Path(out_dir).expanduser().resolve() / "_pylib")
    return Path.home() / ".local" / "share" / "nbno" / "_pylib"


def _ensure_pylib_on_path() -> Path:
    target = _pylib_target()
    target.mkdir(parents=True, exist_ok=True)
    sys_path_entry = str(target)
    if sys_path_entry not in sys.path:
        sys.path.insert(0, sys_path_entry)
    bin_dir = target / "bin"
    bin_dir.mkdir(exist_ok=True)
    current_path = os.environ.get("PATH", "")
    if str(bin_dir) not in current_path.split(os.pathsep):
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{current_path}"
    cur_pp = os.environ.get("PYTHONPATH", "")
    if sys_path_entry not in cur_pp.split(os.pathsep):
        os.environ["PYTHONPATH"] = (
            f"{sys_path_entry}{os.pathsep}{cur_pp}" if cur_pp else sys_path_entry
        )
    return target


# The pinned versions (requirements.txt beside this script, kept current by
# Dependabot): every install uses them as constraints.
CONSTRAINTS = Path(__file__).resolve().parent / "requirements.txt"


def pip_install_pinned(base_cmd: List[str], packages: List[str], log=print,
                       constraints: Path = CONSTRAINTS) -> int:
    """Run `base_cmd + packages` with the pinned versions as constraints.
    If pip cannot install a pinned version on this Python (a lock compiled
    for 3.10 meeting an older or much newer interpreter), retry with the
    newest versions rather than fail, and say so."""
    if not constraints.exists():
        return subprocess.call(base_cmd + packages)
    rc = subprocess.call(base_cmd + ["-c", str(constraints)] + packages)
    if rc != 0:
        log(f"[pip] WARNING: the pinned versions in {constraints.name} could not be installed "
            f"on Python {sys.version.split()[0]}; retrying {' '.join(packages)} without them")
        rc = subprocess.call(base_cmd + packages)
    return rc


def _pip_install_to_pylib(packages: List[str], constraints: Path = CONSTRAINTS) -> int:
    target = _ensure_pylib_on_path()
    cmd = [
        sys.executable, "-m", "pip", "install", "--quiet", "--no-cache-dir",
        "--break-system-packages",
        "--target", str(target),
        "--upgrade",
    ]
    print(f"[pip] installing {' '.join(packages)} -> {target}")
    return pip_install_pinned(cmd, packages, constraints=constraints)


# ---------------------------------------------------------------------------
# Which pages
# ---------------------------------------------------------------------------

def printed_numbers(image: str, timeout: float = 60.0) -> Optional[List[int]]:
    """Numbers Tesseract reads in the head and foot strips of a page image
    (the top and bottom 15 %, enlarged, read as a block and as sparse text),
    or None when there is no tesseract. Page numbers are small and sit in a
    corner or beside a running head; reading the whole page and taking its
    first and last lines missed them (Cowork test, 2026-12-08)."""
    exe = shutil.which("tesseract")
    if not exe:
        return None
    Image = _ensure_pillow()
    with Image.open(image) as im:
        grey = im.convert("L")
    w, h = grey.size
    band = max(1, int(h * 0.15))
    strips = [grey.crop((0, 0, w, band)), grey.crop((0, h - band, w, h))]
    found: List[int] = []
    with tempfile.TemporaryDirectory() as d:
        for k, strip in enumerate(strips):
            path = Path(d) / f"strip{k}.png"
            strip.resize((strip.width * 2, strip.height * 2)).save(path)
            for psm in ("6", "11"):
                try:
                    out = subprocess.run([exe, str(path), "stdout", "--psm", psm],
                                         capture_output=True, text=True,
                                         timeout=timeout).stdout
                except (OSError, subprocess.SubprocessError):
                    continue
                found += [int(x) for x in re.findall(r"[0-9]{1,4}", out)]
    return sorted(set(found))


MIN_PAGE_WORDS = 10


def has_text(image: str, timeout: float = 60.0) -> Optional[bool]:
    """Whether Tesseract reads real words on the page: at least MIN_PAGE_WORDS
    words of three letters or more, read with confidence. A marbled endpaper
    gives stray digits that pass for a low page number (Castberg 1948, asked
    for p. 1: kildesjekk run, 2026-12-16), but no words."""
    exe = shutil.which("tesseract")
    if not exe:
        return None
    try:
        tsv = subprocess.run([exe, str(image), "stdout", "--psm", "3", "tsv"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return confident_words(tsv) >= MIN_PAGE_WORDS


def confident_words(tsv: str) -> int:
    count = 0
    for line in tsv.splitlines()[1:]:
        cells = line.split("\t")
        try:
            sure = len(cells) >= 12 and float(cells[10]) >= 60
        except ValueError:
            continue
        if sure and re.search(r"[^\W\d_]{3}", cells[11]):
            count += 1
    return count


def check_printed_pages(first_image: str, last_image: str, first: int,
                        last: int, offset: int = 0) -> Dict[str, Any]:
    """Log whether the first and last fetched pages show printed pages
    `first` and `last`. Returns {"first": bool|None, "last": bool|None}
    (None: not readable here) plus "read" (the numbers seen)."""
    out: Dict[str, Any] = {"read": {}}
    blank: List[str] = []
    for key, image, want in (("first", first_image, first), ("last", last_image, last)):
        nums = printed_numbers(image)
        out["read"][key] = nums
        out[key] = None if nums is None else want in nums
        # A number found on a page without text is noise, not a page number.
        if out[key] and has_text(image) is False:
            out[key] = False
            blank.append(key)
    if out["first"] is None:
        print("[pages] no tesseract here, so the printed page numbers were not "
              f"checked: look at the first and last page (pp. {first} and {last}).")
    elif out["first"] and out["last"]:
        print(f"[pages] checked: the first page shows printed p. {first} and the "
              f"last p. {last}.")
    else:
        for key, want in (("first", first), ("last", last)):
            if out[key]:
                continue
            if key in blank:
                print(f"[pages] WARNING: the {key} page has almost no readable text, so "
                      f"it was not confirmed as printed p. {want}. It can be a cover, an "
                      "endpaper or a picture: look at the page before trusting the range.")
                continue
            nums = out["read"][key] or []
            near = [n for n in nums if 0 < abs(n - want) <= 50]
            hint = ""
            if len(near) == 1:
                hint = (f" If that page is printed p. {near[0]}, re-run with "
                        f"--page-offset {offset + want - near[0]}.")
            print(f"[pages] WARNING: printed p. {want} was not read on the {key} "
                  f"page (numbers read in its head and foot lines: {nums or 'none'}).{hint} "
                  "A chapter's first page often has no number: look at the page "
                  "before trusting or changing the range.")
    return out


def parse_page_range(text: str) -> Tuple[int, int]:
    """'27-76' (also with an en dash) or '27' → (27, 76) / (27, 27)."""
    parts = text.replace("\u2013", "-").split("-")
    try:
        nums = [int(x) for x in parts]
    except ValueError:
        raise ValueError(f"--pages wants A-B or A, got {text!r}") from None
    if len(nums) not in (1, 2) or min(nums) < 1 or nums[-1] < nums[0]:
        raise ValueError(f"--pages wants A-B with 1 <= A <= B, got {text!r}")
    return nums[0], nums[-1]


def canvas_range_for_pages(names: List[str], first: int, last: int,
                           offset: int = 0) -> Tuple[int, int]:
    """1-based manifest positions (start, stop) of the canvases named for
    printed pages first..last: the canvas whose numeric suffix is page +
    offset (_0027 for p. 27). Canvases between them (plates, inserts) are
    included. Raises ValueError when a name is not in the manifest."""
    pos = {}
    for i, name in enumerate(names, start=1):
        suffix = name.rsplit("_", 1)[-1]
        if suffix.isdigit():
            pos.setdefault(int(suffix), i)
    if not pos:
        raise ValueError("this item has no numbered canvases (_0001 …); use "
                         "--start/--stop")
    lo, hi = first + offset, last + offset
    missing = [n for n in (lo, hi) if n not in pos]
    if missing:
        raise ValueError(f"no canvas _{missing[0]:04d} for printed p. "
                         f"{missing[0] - offset} (numbered canvases run "
                         f"{min(pos)}-{max(pos)}); check --page-offset")
    return pos[lo], pos[hi]


def canvas_range_for_labels(labels: List[str], first: int,
                            last: int) -> Optional[Tuple[int, int]]:
    """1-based manifest positions of printed pages first..last by the canvas
    labels, where nb.no gives the printed page number ("-" for a cover, "IV"
    in the front matter, "1" …). None when they do not settle it: a page
    number that is missing or stands on several canvases."""
    at = [[i for i, label in enumerate(labels, start=1) if label == str(n)]
          for n in (first, last)]
    if any(len(a) != 1 for a in at) or at[0][0] > at[1][0]:
        return None
    return at[0][0], at[1][0]


def labels_are_scan_numbers(canonical_id: str, labels: List[str]) -> bool:
    """True when nb.no's labels only count the scans: 1, 2, 3 … from the first
    canvas, covers and title pages included. So it is for the journals (all
    seven looked at, 2026-12-25), and the printed page is then another number,
    by an offset that changes within the volume. A newspaper's pages do
    count from the first."""
    return (not canonical_id.startswith("digavis_")
            and labels == [str(i) for i in range(1, len(labels) + 1)])


def set_printed_numbers(pages: List[Dict[str, Any]], offset: Optional[int],
                        explicit: bool, confirmed: bool) -> None:
    """Set page["printed"] and page["sure"] where nb.no's label is not the
    printed number: it only counts the scans, or --page-offset overrides it.
    `offset` is None without --pages. An offset nobody gave (0) counts only
    when the printed numbers were read on the first and last page."""
    for p in pages:
        if not (p.get("scan_numbers") or explicit):
            continue
        number = p["canvas"].rsplit("_", 1)[-1]
        known = (offset is not None and (explicit or confirmed) and number.isdigit()
                 and p["label"] not in ("", "-") and int(number) - offset > 0)
        p["printed"] = str(int(number) - offset) if known else ""
        p["sure"] = confirmed


def title_page_range(manifest: dict) -> Optional[Tuple[int, int]]:
    """Manifest positions of the title page and its verso (edition, year,
    ISBN): the page nb.no marks "Tittelside" in the manifest's structures and
    the three after it. The mark is sometimes on the half-title, with the real
    title page two pages on (digibok_2009010704007). None when none is marked."""
    ids = [c["@id"] for c in manifest["sequences"][0]["canvases"]]
    for part in manifest.get("structures") or []:
        if str(part.get("label", "")).strip().lower() == "tittelside":
            pos = [ids.index(c) + 1 for c in part.get("canvases") or [] if c in ids]
            if pos:
                return min(pos), min(min(pos) + 3, len(ids))
    return None


def probe_page_image(canonical_id: str, timeout: float = 20.0) -> Optional[int]:
    """geo_check.probe_tile (a 1024 px tile of three pages deep in the book,
    the same requests fetch_pages makes next) as an HTTP status: 200 when
    nb.no serves them to this IP, 403 when it refuses (also
    quietly, with a smaller or blank image), None when no probe could be
    made. Only a real page tile tells a non-Norwegian IP apart: manifests
    and accessInfo are served worldwide, and thumbnails are never gated."""
    status = probe_tile(canonical_id, timeout)
    return 403 if status == PROBE_SMALL else status


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

def nb_page_texts(canonical_id: str, canvases: List[str], workers: int = 8) -> Dict[str, str]:
    """nb.no's own OCR of these canvases, {canvas: text}; {} when the item
    does not serve it to us."""
    urn = urn_form(canonical_id)

    def read(url: str) -> bytes:
        return _read_url(url, {}, 30.0)

    try:
        index = alto_text.alto_index(urn, read)
    except (OSError, http.client.HTTPException, ValueError) as e:
        print(f"[text] could not reach nb.no's OCR index ({e}). Where nb.no offers a "
              "download, the PDF from nb_file.py holds the same text")
        return {}
    if index is None:
        return {}
    altos = alto_text.fetch_alto_pages(urn, [c for c in canvases if c in index], read,
                                       workers=min(workers, 8))
    return {c: alto_text.plain_text(a) for c, a in altos.items() if a.lines}


def page_dpi(height_px: int) -> int:
    """The resolution of a page image, taking the page as A4 high (297 mm).
    nb.no's images carry none that can be trusted, and Tesseract guesses
    without one."""
    return max(70, round(height_px / (297.0 / 25.4)))


def ocr_image(image: str, languages: str, env: dict, timeout: float = 150.0) -> str:
    """Tesseract's text of one page image."""
    with _ensure_pillow().open(image) as im:
        dpi = page_dpi(im.height)
    proc = subprocess.run(["tesseract", str(image), "stdout", "-l", languages, "--dpi", str(dpi)],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-300:] or f"tesseract exited {proc.returncode}")
    return proc.stdout.replace("\f", "").strip()


def read_pages(canonical_id: str, pages: List[Dict[str, Any]], source: str = "auto",
               languages: str = "nor", jobs: Optional[int] = None) -> Dict[str, str]:
    """Set page["text"] on every fetched page: nb.no's own OCR where it has
    the page ("auto"/"nb"), else Tesseract. Each text is kept beside its
    image, so a re-run reads only the rest. Returns {canvas: why} for the
    pages that could not be read."""
    from concurrent.futures import ThreadPoolExecutor
    todo = [p for p in pages if p["path"]]

    def cache(page, kind: str) -> Path:
        return Path(page["path"]).with_suffix(f".{kind}.txt")

    def save(page, kind: str, text: str) -> None:
        path = cache(page, kind)
        part = path.with_name(path.name + ".part")
        part.write_text(text, encoding="utf-8", newline="\n")
        os.replace(part, path)
        page["text"] = text

    if source in ("auto", "nb"):
        texts = nb_page_texts(canonical_id, [p["canvas"] for p in todo])
        for p in todo:
            if p["canvas"] in texts:
                save(p, "nb", texts[p["canvas"]])
        print(f"[text] nb.no's own OCR: {len(texts)} of {len(todo)} pages")
        todo = [p for p in todo if "text" not in p]
    kind = languages.replace("+", "-")
    for p in todo:
        if cache(p, kind).exists():
            p["text"] = cache(p, kind).read_text(encoding="utf-8")
    todo = [p for p in todo if "text" not in p]
    if not todo:
        return {}
    if shutil.which("tesseract") is None:
        print("[text] no tesseract here: look at the page images instead")
        return {p["canvas"]: "no tesseract here" for p in todo}
    try:
        languages = tesseract_preflight(languages)
    except SystemExit as e:   # no usable language: the images still stand
        print(f"[text] {e}")
        return {p["canvas"]: "Tesseract has no usable language model" for p in todo}
    jobs = max(1, jobs) if jobs else default_ocr_jobs()
    env = ocr_env(jobs)
    print(f"[text] Tesseract ({languages}) on {len(todo)} page(s), {jobs} at a time ...")
    failed: Dict[str, str] = {}

    def one(page) -> None:
        try:
            save(page, kind, ocr_image(page["path"], languages, env))
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            failed[page["canvas"]] = str(e)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(one, todo))
    for canvas, why in failed.items():
        print(f"[text] canvas {canvas} could not be read: {why}")
    return failed


def page_heading(page: Dict[str, Any]) -> str:
    label = page["label"]
    if page.get("printed"):
        where = f"printed p. {page['printed']}"
        if not page.get("sure"):
            where += " by --page-offset, not confirmed on the page"
    elif label in ("", "-"):
        where = "no printed page number"
    elif page.get("scan_numbers"):
        where = f"scan {label}, printed page not known: look at the image"
    else:
        where = f"printed p. {label}"
    image = Path(page["path"]).name if page["path"] else "not fetched"
    return f"=== {where} (canvas {page['canvas']}, {image}) ==="


def write_text(pages: List[Dict[str, Any]], path: Path) -> None:
    """All pages' text in one file, each page under its heading."""
    parts = []
    for p in pages:
        if p["path"] is None:
            body = f"[PAGE NOT FETCHED: {p['why']}]"
        else:
            body = p.get("text")
            if body is None:
                body = "[no text: look at the image]"
        parts.append(f"{page_heading(p)}\n{body}\n")
    path.write_text("\n".join(parts), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def add_page_args(ap: argparse.ArgumentParser) -> None:
    """The flags that say which pages to fetch, and how."""
    ap.add_argument("--id", required=True,
                    help="nb.no URN or canonical id (digibok_…).")
    ap.add_argument("--out", required=True, help="Scratch folder to write to.")
    ap.add_argument("--loan-confirmed", action="store_true",
                    help="Legal-deposit (NB) items: the user holds the digital loan "
                         "(the user has said so).")
    ap.add_argument("--pages", default=None, metavar="A-B",
                    help="Printed pages, by nb.no's own page numbers.")
    ap.add_argument("--page-offset", type=int, default=None,
                    help="With --pages: canvas number = printed page + K, instead "
                         "of nb.no's page numbers.")
    ap.add_argument("--title-page", action="store_true",
                    help="The page nb.no marks as title page and the three after it.")
    ap.add_argument("--start", type=int, default=None,
                    help="First canvas (1-based manifest position, covers included).")
    ap.add_argument("--stop", type=int, default=None, help="Last canvas (inclusive).")
    ap.add_argument("--size", choices=sorted(SIZES), default="half",
                    help="Page size: half (default, ~145 dpi on a book page) or "
                         "the scan's own size.")
    ap.add_argument("--workers", type=int, default=12, help="Parallel requests (default 12).")
    ap.add_argument("--tiles", choices=("auto", "always", "never"), default="auto",
                    help="auto (default): one request per page, tiles where refused.")
    ap.add_argument("--force-auth", action="store_true",
                    help="Skip the accessInfo checks and the page probe (never the loan).")


def check_page_args(ap: argparse.ArgumentParser,
                    args: argparse.Namespace) -> Optional[Tuple[int, int]]:
    """Reject flags that do not go together; returns --pages as (A, B)."""
    if args.start is not None and args.start < 1:
        ap.error("--start must be 1 or more")
    if args.stop is not None and args.stop < (args.start or 1):
        ap.error("--stop must be at least --start")
    if args.pages and (args.start or args.stop):
        ap.error("--pages cannot be combined with --start/--stop")
    if args.title_page and (args.pages or args.start or args.stop):
        ap.error("--title-page cannot be combined with --pages or --start/--stop")
    if not args.pages:
        return None
    try:
        return parse_page_range(args.pages)
    except ValueError as e:
        ap.error(str(e))


def open_item(args: argparse.Namespace) -> Tuple[str, NormalizedBook]:
    """Fetch the item's metadata and check access: stop with a clear message
    before requests that would 403 on every page, or that the user has no
    loan for. Returns (canonical id, metadata)."""
    canonical = normalise_id(args.id)
    print(f"[meta] fetching nb.no metadata for {canonical}...")
    blob = fetch_nb_metadata(canonical)
    # Access pre-check: stop with a clear message before requests that
    # would 403 on every page, or that the user has no loan for.
    access = check_nb_access(blob)
    # viewability as nb.no answers this shell, which has no login: NONE for
    # a legal-deposit book even while the user's loan shows ALL in the
    # browser (Cowork test, 2026-12-09).
    print(f"[access] accessAllowedFrom={access.access_allowed_from}; "
          f"viewability={access.viewability} (as seen by this shell, no login); "
          f"requires_auth={access.requires_auth}")
    info = blob.get("accessInfo") or {}
    # `actions` is what nb.no offers this network; its item page shows the
    # download button on the same items (2026-12-17).
    print(f"[access] license={info.get('license') or '?'}; nb.no's own download: "
          + ("offered" if "download" in (info.get("actions") or []) else "not offered"))
    if access.login_text:
        print(f"[access] legalDepositLoginText: {access.login_text}")
    if access.geo_gated:
        print("[access] " + {
            "NORWAY": "Bokhylla: pages are served only to Norwegian IPs.",
            "LIBRARY": "library item: pages only on a Norwegian library's network.",
            "NB": "legal deposit: pages only to Norwegian IPs, on the user's own "
                  "digital loan.",
        }[access.access_allowed_from])
    if access.access_allowed_from == "LIBRARY" and access.viewability != "ALL":
        # Not skipped by --force-auth or --loan-confirmed: no loan exists for
        # these items, and the network is the whole condition.
        raise SystemExit(
            "ERROR: this item is open only on a Norwegian library's network "
            "(accessAllowedFrom LIBRARY,\n"
            f"       viewability {access.viewability}), and nb.no does not count "
            "this one as such. No login or loan helps.\n"
            "       From the cloud, try the local route (SKILL.md Routing); "
            "refused there too, it must be read in a library.")
    if (access.access_allowed_from == "NORWAY" and access.viewability == "NONE"
            and not args.force_auth):
        # The catalogue answers per IP: NONE for a Bokhylla item means this
        # IP is not Norwegian (cloud sandbox 2026-11-27; ALL from Norway).
        raise SystemExit(
            "ERROR: nb.no will not let this IP read this Bokhylla item "
            "(accessAllowedFrom NORWAY, viewability NONE): the IP is not "
            "Norwegian.\n"
            "       No login helps. Fetch it from a Norwegian IP: the local "
            "route (SKILL.md Routing).\n"
            "       Override with --force-auth if you believe accessInfo is wrong.")
    if (access.requires_auth and access.access_allowed_from not in ("NB", "NORWAY")
            and not args.force_auth):
        raise SystemExit(
            f"ERROR: this item needs a login ({access.reason}).\n"
            "       nb.no's login works only in its own viewer (access.md), so the "
            "skill cannot fetch it.\n"
            "       Override with --force-auth if you believe accessInfo is wrong.")
    if access.access_allowed_from == "NB":
        # The user's own loan is required, whatever nb.no serves: in December
        # 2026 it served these pages to any Norwegian IP without one (most
        # likely a fault), and the skill does not build on that. The loan
        # shows only in nb.no's viewer (SKILL.md Step 2), so the user's
        # confirmation is the gate. Not skipped by --force-auth.
        if args.loan_confirmed:
            print("[access] loan: the user holds one (--loan-confirmed)")
        else:
            raise SystemExit(
                "ERROR: this is a legal-deposit item: it may be read only on the "
                "user's own digital loan\n"
                "       (SKILL.md Step 2). Re-run with --loan-confirmed once the "
                "user has said they hold it.")
    if access.geo_gated and not args.force_auth:
        status = probe_page_image(canonical)
        if status == 200:
            print("[access] image probe: nb.no served pages deep in the book to "
                  "this IP")
        elif status == 403:
            if access.access_allowed_from == "NB":
                why = ("either this IP is not Norwegian, or nb.no now serves "
                       "legal-deposit pages only to its own viewer, which the "
                       "skill cannot fetch from (troubleshooting.md)")
            elif access.access_allowed_from == "LIBRARY":
                why = "this is not a Norwegian library's network"
            else:
                why = ("this IP is not Norwegian — Bokhylla items are served "
                       "only to Norwegian addresses, whoever is logged in")
            raise SystemExit(
                f"ERROR: nb.no refused a page tile (HTTP 403): {why}.\n"
                "       Every page would fail the same way, so nothing was "
                "fetched.\n"
                "       Override with --force-auth if you believe the probe "
                "is wrong."
            )
        else:
            print(f"[access] image probe inconclusive "
                  f"({status or 'no response'}); continuing")
    return canonical, normalize_metadata(blob)


def select_range(canonical: str, args: argparse.Namespace,
                 page_range: Optional[Tuple[int, int]]) -> str:
    """Turn --pages / --title-page into args.start and args.stop. Returns
    the file name suffix of the selection ("" for the whole item)."""
    if page_range:
        first, last = page_range
        canvases = _fetch_manifest(canonical, {})["sequences"][0]["canvases"]
        names = [c["@id"].split("/")[-1] for c in canvases]
        # nb.no's own page numbers first; an explicit offset overrides them.
        labels = [str(c.get("label", "")).strip() for c in canvases]
        counted = labels_are_scan_numbers(canonical, labels)
        by_label = None if args.page_offset is not None or counted else \
            canvas_range_for_labels(labels, first, last)
        if counted and args.page_offset is None:
            print("[pages] nb.no only counts the scans of this item, so these are scan "
                  "numbers until the pages have been checked")
        if not by_label and not counted and args.page_offset is None and any(labels.count(str(n)) > 1 for n in {first, last}):
            from nb_file import unsettled
            raise SystemExit(f"ERROR: {unsettled(labels, first, last)}.")
        offset = args.page_offset or 0
        if by_label:
            args.start, args.stop = by_label
            number = names[args.start - 1].rsplit("_", 1)[-1]
            offset = int(number) - first if number.isdigit() else 0
        else:
            try:
                args.start, args.stop = canvas_range_for_pages(names, first, last, offset)
            except ValueError as e:
                raise SystemExit(f"ERROR: {e}")
        args.page_offset = offset
        print(f"[pages] printed pp. {first}-{last} = canvases "
              f"{names[args.start - 1].rsplit('_', 1)[-1]}-"
              f"{names[args.stop - 1].rsplit('_', 1)[-1]} "
              f"(manifest positions {args.start}-{args.stop}, "
              + ("by nb.no's page numbers" if by_label else f"by canvas number, offset {offset:+d}")
              + ")")

    if args.title_page:
        found = title_page_range(_fetch_manifest(canonical, {}))
        if not found:
            raise SystemExit("ERROR: nb.no has not marked a title page in this item. Fetch the "
                             "front matter with --start 1 --stop 10 and look for it.")
        args.start, args.stop = found
        print(f"[pages] title page: the page nb.no marks and up to three after it = manifest positions {found[0]}-{found[1]}")
    if page_range:
        return f"_p{page_range[0]}-{page_range[1]}"
    if args.start or args.stop:
        return f"_c{args.start or 1}-{args.stop or 'end'}"
    return ""


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch pages of an nb.no item and read them.")
    add_page_args(ap)
    ap.add_argument("--ocr", choices=("auto", "nb", "tesseract", "none"), default="auto",
                    help="auto (default): nb.no's own OCR where the item serves it, else "
                         "Tesseract. none: images only.")
    ap.add_argument("--ocr-langs", default="nor", help="Tesseract languages (default nor).")
    ap.add_argument("--ocr-jobs", type=int, default=None,
                    help="Pages read at a time (default: the usable CPUs less one).")
    args = ap.parse_args(argv)
    # Line by line, so a refusal on stderr comes after the log lines that
    # led to it when both go to one pipe.
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except (ValueError, OSError):
            pass
    page_range = check_page_args(ap, args)
    # Created only once the access checks have passed: a refused item
    # leaves no empty folder behind (Cowork test, 2026-12-09).
    out_dir = Path(args.out).expanduser().resolve()
    # Pin pip --target installs to the workspace so they survive across bash
    # invocations in Cowork (~/.local/ is wiped, outputs/ is not).
    os.environ.setdefault("NBNO_OUT_DIR", str(out_dir))

    canonical, book = open_item(args)
    explicit = page_range is not None and args.page_offset is not None
    suffix = select_range(canonical, args, page_range)
    base = compute_basename(book) + suffix
    print(f"[meta] {base}: {book.title}")
    folder = out_dir / (base + ("_full" if args.size == "full" else ""))
    pages = fetch_pages(canonical, folder, size=args.size, workers=args.workers,
                        tiles=args.tiles, start=args.start, stop=args.stop)
    confirmed = False
    if page_range:
        have = [p["path"] for p in pages if p["path"]]
        seen = check_printed_pages(have[0], have[-1], page_range[0], page_range[1],
                                   args.page_offset)
        confirmed = bool(seen["first"] and seen["last"])
    set_printed_numbers(pages, args.page_offset if page_range else None, explicit, confirmed)

    unread: Dict[str, str] = {}
    picture = canonical.startswith(PICTURE_TYPES)
    if picture and args.ocr == "auto":
        print("[text] maps, photos, posters and manuscripts: images only "
              "(--ocr tesseract to read one anyway)")
    elif args.ocr != "none":
        unread = read_pages(canonical, pages, args.ocr, args.ocr_langs, args.ocr_jobs)
    print()
    print(f"Images: {folder}")
    if any("text" in p for p in pages):
        text_path = out_dir / f"{folder.name}.txt"
        write_text(pages, text_path)
        print(f"Text:   {text_path}")
    missing = [p for p in pages if not p["path"]]
    if missing:
        print(f"WARNING: {len(missing)} page(s) could not be fetched: "
              f"{', '.join(p['canvas'] for p in missing)}. Re-run the same command to try "
              "them again; until then, tell the user they are missing.")
        return 3
    if unread:
        print(f"WARNING: {len(unread)} page(s) have no text: read them from the images.")
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
