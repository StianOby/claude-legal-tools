#!/usr/bin/env python3
"""
geo_check.py — report the egress IP and nb.no session as nb.no sees them.

Why this exists: nb.no enforces geo-restriction at the IIIF *image resolver*,
not at the API. Manifests and catalog metadata are served worldwide with no
auth, so a run can look healthy right up until every page image returns 403.
This describes the egress IP of the shell it runs in (in a cloud Cowork session
that is Anthropic's cloud, never a Norwegian IP; in local Cowork it is the
user's own IP). The browser pane may egress from a different IP.

Deliberately talks only to nb.no. Do NOT swap in a third-party geo service
(ipinfo.io and friends) — that would leak the user's IP to an unrelated party
to learn something nb.no already tells us for free. This script does not map
the IP to a country; `https://api.nb.no/me/v1` reports the IP and the login
identity. For a geo-gated item (--id), it instead asks the image resolver for
one 1024 px tile of three pages deep in the book (40, 60 and 80 % through) —
the same request nb_pages.py makes — and nb.no's answer settles it: all
three served as full tiles means this shell can fetch the pages, anything
else that it cannot. For a NORWAY (Bokhylla) item a refusal means the IP is
not Norwegian. For an NB (legal-deposit) item it means the IP is not
Norwegian, or nb.no now serves the pages only to its own viewer (see
below). Not the first pages: nb.no serves those to anyone, as a preview
(2026-11-26).

The probe settles where the pages can be fetched, not whether the user may
have them. In December 2026 nb.no served NB items' pages to any IP it
accepted (Norwegian ones, and even Anthropic's cloud) without a login
(2026-12-08), most likely a fault in its new login; the skill still
requires the user's own loan (nb_pages.py enforces it). The requests
are anonymous: nb.no's Keycloak issues DPoP-bound tokens, which work only
with a proof signed by the browser's own key, so a token copied out of the
browser is treated as anonymous (Cowork test, 2026-12-08; auth.md).

Usage:
    python geo_check.py                       # the IP as nb.no sees it
    python geo_check.py --id digibok_2008051600041   # + accessInfo + tile probe

Exit status: 0 normally; 3 when the route is norwegian-ip or
norwegian-ip+loan (this shell cannot fetch the pages yet); 1 when nb.no
could not be reached.

With --id the last line is `route: <here | norwegian-ip | norwegian-ip+loan |
unknown>` (also "route" in --json): what the item needs from the shell that
ran the probe. SKILL.md maps it to where the pages are fetched.

Reading the output:
  - accessAllowedFrom EVERYWHERE           → no login needed
  - accessAllowedFrom NORWAY (bokhylla)    → Norwegian IP, no login
  - accessAllowedFrom LIBRARY              → a Norwegian library's network
  - accessAllowedFrom NB                   → Norwegian IP + a digital loan
                                             the user takes in a browser.
                                             Classify on this
                                             field, not on
                                             viewability/legalDepositLoginText
                                             — those invert once you log in
  - image probe: 403 on a NORWAY item     → the IP is not Norwegian; page
                                             images will 403 regardless of
                                             login. Stop there.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Optional

# The plugin's version (plugin.json); tests/nbno checks that they agree.
VERSION = "3.0.3"
USER_AGENT = f"nbno-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"

ME_URL = "https://api.nb.no/me/v1"
ITEM_URL = "https://api.nb.no/catalog/v1/items/URN:NBN:no-nb_{id}"
# Two manifest endpoints with different coverage; the first 404s for many
# items (see zotero_book._fetch_manifest).
MANIFEST_URLS = (
    "https://api.nb.no/catalog/v1/items/{id}/manifest",
    "https://api.nb.no/catalog/v1/iiif/URN:NBN:no-nb_{id}/manifest",
)

# accessAllowedFrom values that mean "the resolver will geo-check you".
GEO_GATED = ("NORWAY", "LIBRARY", "NB")

# What the item needs, as far as this shell can tell. SKILL.md ("Where each
# step runs") maps it to a place: `norwegian-ip*` from the cloud sandbox means
# the local route; from the user's own machine it means the user is abroad
# (NORWAY), or that nb.no no longer serves NB pages outside its viewer.
ROUTES = {
    "here": "this shell can fetch the pages now",
    "norwegian-ip": "Bokhylla item: needs a Norwegian IP (no login)",
    "norwegian-ip+loan": "legal-deposit item: fetched only on the user's "
                         "machine, from a Norwegian IP, on the user's own "
                         "digital loan",
    "library": "library item (\"Tilgang i norske bibliotek\"): readable only "
               "on a Norwegian library's network",
    "unknown": "could not tell; see the probe line above",
}


# probe_tile's answer when nb.no served HTTP 200 but not a real page: a
# smaller image than the 1024 px tile asked for (the resolver's way of
# refusing quietly, as it downsamples), or only near-empty tiles.
PROBE_SMALL = "small"
PROBE_SIZE = 1024
# Where in the book the probe looks (fractions of the numbered pages).
PROBE_AT = (0.4, 0.6, 0.8)
# A 1024 px tile of a printed page was 58-98 kB (2026-12-08); a blank or
# placeholder tile is a few kB. One of the probed tiles must reach this.
PROBE_MIN_BYTES = 15000
# Seconds to wait for a manifest (tried twice).
MANIFEST_TIMEOUT = 60.0


def decide_route(access_allowed_from: Optional[str], probe,
                 viewability: Optional[str] = None) -> str:
    if access_allowed_from == "EVERYWHERE":
        return "here"
    if access_allowed_from not in GEO_GATED:
        return "unknown"
    if access_allowed_from == "NORWAY" and (viewability or "").upper() == "NONE":
        # The catalogue says this IP may not read a Bokhylla item. On
        # 2026-11-27 the cloud sandbox got NONE here while its tile probe
        # came back 200; the user's Norwegian IP got ALL. Trust the catalogue.
        return "norwegian-ip"
    if probe == PROBE_SMALL:
        probe = 403
    if access_allowed_from == "LIBRARY":
        # The catalogue answers per network: ALL on one nb.no counts as a
        # library's (seen on a university network, 2026-12-17). Without ALL
        # a served tile is not trusted, as for NORWAY above.
        if (viewability or "").upper() != "ALL" or probe == 403:
            return "library"
        return "here" if probe == 200 else "unknown"
    if access_allowed_from == "NB":
        # The probed pages lie deep in the book, past the preview nb.no
        # serves anyone, so served pages mean this shell can fetch them. The
        # route is only about that; whether the user holds a loan is checked
        # separately (the browser helper's loanStatus(), zotero_book.py).
        if probe == 200:
            return "here"
        return "norwegian-ip+loan" if probe == 403 else "unknown"
    if probe == 200:
        return "here"
    if probe == 403:
        return "norwegian-ip"
    return "unknown"


def probe_canvas_index(names: list) -> Optional[int]:
    """Index of the canvas to probe: the middle numbered page, else the
    middle canvas that is not a _C2, else None."""
    picks = probe_canvas_indices(names, (0.5,))
    return picks[0] if picks else None


def probe_canvas_indices(names: list, at=PROBE_AT) -> list:
    """Indices of the canvases to probe: the numbered pages at the fractions
    `at` of the book (else the canvases that are not a _C2), without
    duplicates; [] when there is nothing to probe."""
    numbered = [i for i, n in enumerate(names) if n.rsplit("_", 1)[-1].isdigit()]
    if not numbered:
        numbered = [i for i, n in enumerate(names) if not n.endswith("_C2")]
    if not numbered:
        return []
    picks = [numbered[min(len(numbered) - 1, int(len(numbered) * f))] for f in at]
    return list(dict.fromkeys(picks))


def _get_json(url: str, timeout: float = 30.0) -> dict:
    # `Accept: */*`, not application/json: /me/v1 serves only
    # application/hal+json and answers 406 to a narrower Accept header.
    headers = {"Accept": "*/*", "User-Agent": USER_AGENT}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def jpeg_size(data: bytes) -> Optional[tuple]:
    """(width, height) from a JPEG's SOF header, or None. No Pillow needed."""
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return (int.from_bytes(data[i + 7:i + 9], "big"),
                    int.from_bytes(data[i + 5:i + 7], "big"))
        i += 2 + length
    return None


def probe_tile(canonical: str, timeout: float = 20.0):
    """200 when nb.no served a 1024 px tile of every probed page (three
    pages deep in the book, PROBE_AT) and at least one tile had a page's
    worth of content; the HTTP status of the first refusal (403); PROBE_SMALL
    when a 200 carried a smaller image than the tile asked for, or every
    tile was near-empty (a placeholder, not a page); None when no probe
    could be made. Not smaller tiles: 256 px tiles are served to anyone,
    like thumbnails; 1024 px is what nb_pages.py fetches and what nb.no
    gates. Not the first pages: those are served to anyone, as a preview."""
    manifest = None
    for url in MANIFEST_URLS:
        # A manifest can be slow to come (15.7 s for a 384-page book, and
        # over the 20 s tile timeout the first time: Cowork test,
        # 2026-12-09), so it gets its own longer timeout and one retry.
        for attempt in (1, 2):
            try:
                manifest = _get_json(url.format(id=canonical), MANIFEST_TIMEOUT)
                break
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    return None
                break
            except (urllib.error.URLError, OSError, ValueError):
                if attempt == 2:
                    return None
        if manifest is not None:
            break
    try:
        canvases = manifest["sequences"][0]["canvases"]
        picks = probe_canvas_indices([c["@id"].split("/")[-1] for c in canvases])
        bases = [canvases[i]["images"][0]["resource"]["service"]["@id"] for i in picks]
    except (TypeError, KeyError, IndexError):
        return None
    if not bases:
        return None
    headers = {"referer": f"https://www.nb.no/items/URN:NBN:no-nb_{canonical}",
               "User-Agent": USER_AGENT}
    biggest = 0
    for base in bases:
        req = urllib.request.Request(f"{base}/0,0,1024,1024/full/0/default.jpg",
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                status = resp.status
        except urllib.error.HTTPError as exc:
            return exc.code
        except (urllib.error.URLError, OSError):
            return None
        if status != 200:
            return status
        size = jpeg_size(data)
        if size is None or max(size) < PROBE_SIZE - 4:
            return PROBE_SMALL
        biggest = max(biggest, len(data))
    return 200 if biggest >= PROBE_MIN_BYTES else PROBE_SMALL


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--id", default=None,
                    help="Optional canonical id or URN — also prints that "
                         "item's accessInfo as this IP/session sees it.")
    ap.add_argument("--cloud", action="store_true",
                    help="This shell is Anthropic's cloud sandbox (SKILL.md "
                         "Routing step 1). NORWAY and NB items are then never "
                         "'here', whatever nb.no serves: they are fetched only "
                         "on the user's machine.")
    ap.add_argument("--json", action="store_true",
                    help="Emit raw JSON instead of the human-readable summary.")
    args = ap.parse_args(argv)

    try:
        me = _get_json(ME_URL)
    except urllib.error.URLError as exc:
        print(f"ERROR: could not reach {ME_URL}: {exc}", file=sys.stderr)
        return 1

    out = {"me": me}

    if args.id:
        canonical = args.id.split("no-nb_")[-1].strip()
        try:
            blob = _get_json(ITEM_URL.format(id=canonical))
            out["id"] = canonical
            out["accessInfo"] = blob.get("accessInfo")
        except urllib.error.URLError as exc:
            if getattr(exc, "code", None) == 404:
                print(f"ERROR: {canonical} is not in nb.no's catalogue (HTTP 404). "
                      "Check the id; nb_search.py finds an item by author/title.",
                      file=sys.stderr)
            else:
                print(f"ERROR: could not fetch item {canonical}: {exc}",
                      file=sys.stderr)
            return 1
        allowed = (out["accessInfo"] or {}).get("accessAllowedFrom")
        if allowed in GEO_GATED:
            out["tileProbe"] = probe_tile(canonical)
        out["route"] = decide_route(
            allowed, out.get("tileProbe"),
            viewability=(out["accessInfo"] or {}).get("viewability"))
        if args.cloud and allowed in GEO_GATED and out["route"] == "here":
            # nb.no served NB pages even to Anthropic's cloud (Cowork test,
            # 2026-12-08), most likely the same fault as the open legal-
            # deposit pages. The skill does not fetch these items there.
            out["route"] = {"NORWAY": "norwegian-ip", "LIBRARY": "library",
                            "NB": "norwegian-ip+loan"}[allowed]
            out["servedToCloud"] = True

    refused = out.get("route") in ("norwegian-ip", "norwegian-ip+loan", "library")

    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 3 if refused else 0

    print(f"ip:            {me.get('ip')}")

    ai = out.get("accessInfo")
    if ai is not None:
        print()
        print(f"item:          {out['id']}")
        print(f"  accessAllowedFrom:  {ai.get('accessAllowedFrom')}")
        print(f"  viewability:        {ai.get('viewability')}")
        print(f"  isPublicDomain:     {ai.get('isPublicDomain')}")
        if ai.get("license"):
            print(f"  license:            {ai['license']}")
        print("  nb.no's own download: "
              + ("offered" if "download" in (ai.get("actions") or []) else "not offered"))
        if ai.get("legalDepositReservationStatus"):
            print("  legalDepositReservationStatus: "
                  f"{ai['legalDepositReservationStatus']}")
        if ai.get("legalDepositLoginText"):
            print(f"  legalDepositLoginText: {ai['legalDepositLoginText']}")
        if ai.get("accessAllowedFrom") in GEO_GATED:
            probe = out.get("tileProbe")
            print()
            if out.get("servedToCloud"):
                print("  image probe: nb.no served the pages to this cloud IP, but "
                      f"{ai.get('accessAllowedFrom')} items are")
                print("        fetched only on the user's machine (SKILL.md "
                      "Routing): use the local route.")
            elif out.get("route") == "library":
                print(f"  nb.no will not let {me.get('ip')} read this item: it is "
                      "open only on a Norwegian")
                print("        library's network. No login or loan changes that.")
            elif out.get("route") == "norwegian-ip" and probe in (200, PROBE_SMALL):
                print(f"  catalogue: viewability NONE — nb.no will not let "
                      f"{me.get('ip')} read this Bokhylla item:")
                print("        the IP is not Norwegian. (The tile probe is not "
                      "trusted against that.)")
            elif probe == PROBE_SMALL:
                print("  image probe: refused — nb.no answered with a smaller "
                      "image than the 1024 px tile")
                print("        asked for, or with blank tiles. Treat it as a "
                      "403: this IP and session will not get the pages.")
            elif probe == 200 and ai.get("accessAllowedFrom") == "NB":
                print("  image probe: OK — nb.no served pages deep in the book "
                      "to this IP without a login.")
                print("        The user's own digital loan is still required.")
            elif probe == 200:
                print("  image probe: OK — nb.no served pages deep in the book "
                      "to this IP and session.")
            elif probe == 403 and ai.get("accessAllowedFrom") == "NB":
                print("  image probe: 403 — nb.no refused pages deep in the "
                      "book: either this IP is not")
                print("        Norwegian, or nb.no now serves legal-deposit "
                      "pages only to its own viewer,")
                print("        which the skill cannot fetch from "
                      "(troubleshooting.md).")
            elif probe == 403:
                print(f"  image probe: 403 — nb.no will not serve this item's "
                      f"pages to {me.get('ip')}: the IP")
                print("        is not Norwegian. Every page image will 403 no "
                      "matter who is logged in.")
            else:
                print(f"  image probe: inconclusive ({probe or 'no response'})."
                      f" This item is served only from "
                      f"{ai['accessAllowedFrom']};")
                print(f"        confirm {me.get('ip')} is a Norwegian address "
                      "before going on. nb.no may just have been slow:")
                print("        run the probe once more before asking the user.")
    if "route" in out:
        print()
        print(f"route: {out['route']} — {ROUTES[out['route']]}")
    elif args.id is None:
        print()
        print("(pass --id <item> to also see that item's accessInfo)")

    return 3 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
