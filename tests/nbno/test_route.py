#!/usr/bin/env python3
"""Offline tests for the routing decision in scripts/geo_check.py (no
network): each access class, with the catalogue and the tile probe mocked,
gives the right `route` and exit status.
Run: python tests/nbno/test_route.py
"""

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "nbno" / "skills" / "nbno" / "scripts"))
import geo_check as gc  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


CLOUD_IP = "160.79.106.137"


import tempfile  # noqa: E402
TMP = Path(tempfile.mkdtemp())


def run(access, probe, json_out=True, extra=()):
    """geo_check.main with the catalogue answering `access` and the tile
    probe answering `probe`. Returns (exit, parsed JSON or text, probes)."""
    def get_json(url, timeout=30.0):
        if url == gc.ME_URL:
            return {"ip": CLOUD_IP}
        return {"accessInfo": dict(access)}

    probes = []
    gc._get_json = get_json
    gc.probe_tile = lambda canonical, timeout=20.0: probes.append(canonical) or probe
    argv = ["--id", "URN:NBN:no-nb_digibok_2021021607640"]
    argv += list(extra)
    if json_out:
        argv.append("--json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = gc.main(argv)
    out = buf.getvalue()
    return code, (json.loads(out) if json_out else out), probes


print("decide_route table")
# The route says where the pages can be fetched; the loan is checked apart.
for allowed, probe, want in [
    ("EVERYWHERE", None, "here"),
    ("NORWAY", 200, "here"),
    ("NORWAY", 403, "norwegian-ip"),
    ("NORWAY", None, "unknown"),
    ("NB", 200, "here"),
    ("NB", 403, "norwegian-ip+loan"),
    ("NB", gc.PROBE_SMALL, "norwegian-ip+loan"),
    ("NB", 500, "unknown"),
    ("NB", None, "unknown"),
    (None, None, "unknown"),
    ("SOMETHING_NEW", 200, "unknown"),
]:
    check(f"{allowed} / {probe}", gc.decide_route(allowed, probe), want)
# Cloud sandbox, 2026-11-27: viewability NONE but the tile probe said 200.
check("NORWAY, viewability NONE, probe 200 -> norwegian-ip",
      gc.decide_route("NORWAY", 200, viewability="NONE"), "norwegian-ip")
check("NORWAY, viewability ALL, probe 200 -> here",
      gc.decide_route("NORWAY", 200, viewability="ALL"), "here")
check("NORWAY, a too-small 200 counts as refused",
      gc.decide_route("NORWAY", gc.PROBE_SMALL, viewability="ALL"), "norwegian-ip")
check("NB, viewability NONE is normal anonymously (not geo)",
      gc.decide_route("NB", 200, viewability="NONE"), "here")

print("jpeg_size")
import struct  # noqa: E402
def fake_jpeg(w, h):
    # SOI, an APP0 segment, then SOF0 with height/width.
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"
check("reads width and height", gc.jpeg_size(fake_jpeg(1024, 768)), (1024, 768))
check("not a JPEG", gc.jpeg_size(b"<html>"), None)

print("probe_canvas_index: a mid-book numbered page")
check("middle numbered page", gc.probe_canvas_index(
    ["x_C1", "x_C2", "x_I1", "x_0001", "x_0002", "x_0003", "x_0004", "x_C3"]), 5)
check("no numbered page: middle non-C2", gc.probe_canvas_index(["a_C1", "a_C2", "a_C3"]), 2)
check("nothing to probe", gc.probe_canvas_index(["a_C2"]), None)
book = ["x_C1", "x_I1"] + [f"x_{n:04d}" for n in range(1, 101)] + ["x_C3", "x_C2"]
check("three pages deep in the book", gc.probe_canvas_indices(book), [42, 62, 82])
check("short book: no duplicates", gc.probe_canvas_indices(["x_C1", "x_0001", "x_C2"]), [1])
check("nothing to probe (indices)", gc.probe_canvas_indices(["a_C2"]), [])

print("probe_tile(): every probed page must be a real, full tile")
import urllib.error  # noqa: E402
MANIFEST = {"sequences": [{"canvases": [
    {"@id": f"https://x/canvas/URN_{n:04d}",
     "images": [{"resource": {"service": {"@id": f"https://img/URN_{n:04d}"}}}]}
    for n in range(1, 11)]}]}


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status = data, status

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def probe_with(tiles):
    """probe_tile with the resolver answering each probed page from `tiles`
    in turn: bytes for a 200, an int for an HTTP error."""
    answers = list(tiles)
    seen = []
    orig_get, orig_open = gc._get_json, gc.urllib.request.urlopen
    gc._get_json = lambda url, timeout=30.0: MANIFEST

    def urlopen(req, timeout=20.0):
        seen.append(req.get_header("Authorization"))
        a = answers.pop(0)
        if isinstance(a, int):
            raise urllib.error.HTTPError(req.full_url, a, "x", {}, None)
        return Resp(a)
    gc.urllib.request.urlopen = urlopen
    try:
        return gc.probe_tile("digibok_1"), seen
    finally:
        gc._get_json, gc.urllib.request.urlopen = orig_get, orig_open


page = fake_jpeg(1024, 1024) + b"x" * 60000
blank = fake_jpeg(1024, 1024) + b"x" * 2000
got, seen = probe_with([page, page, page])
check("three full pages -> 200", got, 200)
check("no Authorization header sent", seen, [None] * 3)
check("one refused -> 403", probe_with([page, 403, page])[0], 403)
check("one downsampled -> small", probe_with([page, fake_jpeg(512, 512) + b"x" * 60000, page])[0], gc.PROBE_SMALL)
check("only blank tiles -> small", probe_with([blank, blank, blank])[0], gc.PROBE_SMALL)
check("a blank page among real ones -> 200", probe_with([blank, page, page])[0], 200)

print("probe_tile: a slow manifest is tried once more (2026-12-09)")
calls = []


def slow_once(url, timeout=30.0):
    calls.append(timeout)
    if len(calls) == 1:
        raise urllib.error.URLError("timed out")
    return MANIFEST


orig_get, orig_open = gc._get_json, gc.urllib.request.urlopen
answers = [page, page, page]
gc._get_json = slow_once
gc.urllib.request.urlopen = lambda req, timeout=20.0: Resp(answers.pop(0))
try:
    check("served after the retry", gc.probe_tile("digibok_1"), 200)
    check("two manifest tries, with the long timeout", calls, [gc.MANIFEST_TIMEOUT] * 2)
    calls.clear()
    gc._get_json = lambda url, timeout=30.0: calls.append(1) or (_ for _ in ()).throw(urllib.error.URLError("down"))
    check("still failing -> None", gc.probe_tile("digibok_1"), None)
    check("each manifest URL tried at most twice", len(calls), 2)
finally:
    gc._get_json, gc.urllib.request.urlopen = orig_get, orig_open

print("main(): open item, as from the cloud sandbox")
code, out, probes = run({"accessAllowedFrom": "EVERYWHERE", "license": "publicdomain"}, None)
check("route here", out.get("route"), "here")
check("exit 0", code, 0)
check("no tile probe for an open item", probes, [])

print("main(): Bokhylla item from the cloud (403)")
code, out, probes = run({"accessAllowedFrom": "NORWAY", "license": "bokhylla"}, 403)
check("route norwegian-ip", out.get("route"), "norwegian-ip")
check("exit 3", code, 3)
check("probed once, canonical id", probes, ["digibok_2021021607640"])

print("main(): Bokhylla item from a Norwegian IP (200)")
code, out, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "ALL"}, 200)
check("route here", out.get("route"), "here")
check("exit 0", code, 0)

print("main(): Bokhylla item from the cloud, viewability NONE, probe 200 (2026-11-27)")
code, text, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "NONE"}, 200, json_out=False)
check("route norwegian-ip", text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip")
check("exit 3", code, 3)
check("says why", "viewability NONE" in text, True)

print("main(): legal-deposit item, pages refused (403)")
code, text, _ = run({"accessAllowedFrom": "NB"}, 403, json_out=False)
check("route norwegian-ip+loan", text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip+loan")
check("exit 3", code, 3)
check("names the lock-down", "only to its own viewer" in text, True)

print("main(): legal-deposit item served without a login (Dec. 2026): here")
code, text, _ = run({"accessAllowedFrom": "NB"}, 200, json_out=False)
check("route here", text.strip().splitlines()[-1].split(" — ")[0], "route: here")
check("exit 0", code, 0)
check("no loan line", "loan:" in text, False)
check("says the loan is still required", "loan is still required" in text, True)

print("main(): --cloud never says here for a geo-gated item (2026-12-08)")
code, text, _ = run({"accessAllowedFrom": "NB"}, 200, json_out=False, extra=["--cloud"])
check("NB served to the cloud -> norwegian-ip+loan",
      text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip+loan")
check("exit 3", code, 3)
check("says why", "only on the user's machine" in text, True)
check("route line agrees with the probe line", "does not serve" in text, False)
code, out, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "ALL"}, 200, extra=["--cloud"])
check("NORWAY served to the cloud -> norwegian-ip", out.get("route"), "norwegian-ip")
code, out, _ = run({"accessAllowedFrom": "EVERYWHERE"}, None, extra=["--cloud"])
check("EVERYWHERE in the cloud stays here", out.get("route"), "here")

print("main(): library item (2026-12-17)")
LIB = {"accessAllowedFrom": "LIBRARY", "license": "copyrighted"}
for what, view, probe, extra, want in [
    ("a library's network", "ALL", 200, [], "here"),
    ("another network", "NONE", 403, [], "library"),
    ("another network, tile served all the same", "NONE", 200, [], "library"),
    ("pages refused", "ALL", 403, [], "library"),
    ("nb.no slow", "ALL", None, [], "unknown"),
    ("the cloud, whatever is served", "ALL", 200, ["--cloud"], "library"),
]:
    code, out, _ = run({**LIB, "viewability": view}, probe, extra=extra)
    check(what, (out.get("route"), code), (want, 3 if want == "library" else 0))
code, text, _ = run({**LIB, "viewability": "NONE"}, 403, json_out=False)
check("says why", "library's network" in text, True)

print("main(): nb.no's own download")
for actions, want in [(["download", "text"], "own download: offered"), ([], "own download: not offered"),
                      (None, "own download: not offered")]:
    code, text, _ = run({"accessAllowedFrom": "EVERYWHERE", "actions": actions}, None, json_out=False)
    check(f"actions {actions}", want in text, True)

print("main(): text output ends with the route line")
code, text, _ = run({"accessAllowedFrom": "NORWAY"}, 403, json_out=False)
check("last line", text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip")

print("no token route any more (DPoP, 2026-12-08)")
try:
    with redirect_stdout(io.StringIO()), __import__("contextlib").redirect_stderr(io.StringIO()):
        gc.main(["--token", "x"])
    check("no --token", "accepted", "usage error")
except SystemExit as e:
    check("no --token", e.code, 2)
check("no token helpers", [hasattr(gc, n) for n in ("token_from_file", "read_token_arg", "auth_headers")],
      [False, False, False])

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
