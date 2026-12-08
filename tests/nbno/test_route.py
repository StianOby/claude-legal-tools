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


def token_file(token):
    f = TMP / "token.txt"
    f.write_text(token + "\n", encoding="utf-8")
    return str(f)


def run(access, probe, token=None, json_out=True, extra=()):
    """geo_check.main with the catalogue answering `access` (plus
    `with_token` fields when the request carries the token) and the tile
    probe answering `probe`. Returns (exit, parsed JSON or text, probes)."""
    def get_json(url, tok, timeout=30.0):
        if url == gc.ME_URL:
            return {"ip": CLOUD_IP, "loginProvider": "feide" if tok else None}
        a = dict(access)
        extra = a.pop("with_token", {})
        return {"accessInfo": {**a, **(extra if tok else {})}}

    probes = []
    gc._get_json = get_json
    gc.probe_tile = lambda canonical, tok, timeout=20.0: probes.append((canonical, tok)) or probe
    argv = ["--id", "URN:NBN:no-nb_digibok_2021021607640"]
    if token:
        argv += ["--token", token_file(token)]
    argv += list(extra)
    if json_out:
        argv.append("--json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = gc.main(argv)
    out = buf.getvalue()
    return code, (json.loads(out) if json_out else out), probes


print("decide_route table")
LOAN = "TAKENBYCURRENTUSER"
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
    gc._get_json = lambda url, tok, timeout=30.0: MANIFEST

    def urlopen(req, timeout=20.0):
        seen.append(req.get_header("Authorization"))
        a = answers.pop(0)
        if isinstance(a, int):
            raise urllib.error.HTTPError(req.full_url, a, "x", {}, None)
        return Resp(a)
    gc.urllib.request.urlopen = urlopen
    try:
        return gc.probe_tile("digibok_1", "tok"), seen
    finally:
        gc._get_json, gc.urllib.request.urlopen = orig_get, orig_open


page = fake_jpeg(1024, 1024) + b"x" * 60000
blank = fake_jpeg(1024, 1024) + b"x" * 2000
got, seen = probe_with([page, page, page])
check("three full pages -> 200", got, 200)
check("token sent as Bearer", seen, ["Bearer tok"] * 3)
check("one refused -> 403", probe_with([page, 403, page])[0], 403)
check("one downsampled -> small", probe_with([page, fake_jpeg(512, 512) + b"x" * 60000, page])[0], gc.PROBE_SMALL)
check("only blank tiles -> small", probe_with([blank, blank, blank])[0], gc.PROBE_SMALL)
check("a blank page among real ones -> 200", probe_with([blank, page, page])[0], 200)

print("main(): open item, as from the cloud sandbox")
code, out, probes = run({"accessAllowedFrom": "EVERYWHERE", "license": "publicdomain"}, None)
check("route here", out.get("route"), "here")
check("exit 0", code, 0)
check("no tile probe for an open item", probes, [])

print("main(): Bokhylla item from the cloud (403)")
code, out, probes = run({"accessAllowedFrom": "NORWAY", "license": "bokhylla"}, 403)
check("route norwegian-ip", out.get("route"), "norwegian-ip")
check("exit 3", code, 3)
check("probed once, canonical id, no token", probes, [("digibok_2021021607640", None)])

print("main(): Bokhylla item from a Norwegian IP (200)")
code, out, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "ALL"}, 200)
check("route here", out.get("route"), "here")
check("exit 0", code, 0)

print("main(): Bokhylla item from the cloud, viewability NONE, probe 200 (2026-11-27)")
code, text, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "NONE"}, 200, json_out=False)
check("route norwegian-ip", text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip")
check("exit 3", code, 3)
check("says why", "viewability NONE" in text, True)

print("main(): legal-deposit item from the cloud with a token (403)")
code, out, _ = run({"accessAllowedFrom": "NB"}, 403, token="tok")
check("route norwegian-ip+loan", out.get("route"), "norwegian-ip+loan")
check("exit 3", code, 3)

print("main(): legal-deposit item, Norwegian IP, token, loan active (200)")
code, out, probes = run({"accessAllowedFrom": "NB",
                         "with_token": {"legalDepositReservationStatus": LOAN}},
                        200, token="tok")
check("route here", out.get("route"), "here")
check("loan active", out.get("loan"), "active")
check("probe carried the token", probes[0][1], "tok")
check("exit 0", code, 0)

print("main(): legal-deposit item, token but no loan")
code, out, _ = run({"accessAllowedFrom": "NB"}, 200, token="tok")
check("loan none", out.get("loan"), "none")

print("main(): legal-deposit item served without a login (Dec. 2026): here, loan unverified")
code, text, _ = run({"accessAllowedFrom": "NB"}, 200, json_out=False)
check("route here", text.strip().splitlines()[-1].split(" — ")[0], "route: here")
check("exit 0", code, 0)
check("loan unverified", "loan: unverified" in text, True)
check("says the loan is still required", "loan is still required" in text, True)

print("main(): --cloud never says here for a geo-gated item (2026-12-08)")
code, text, _ = run({"accessAllowedFrom": "NB"}, 200, json_out=False, extra=["--cloud"])
check("NB served to the cloud -> norwegian-ip+loan",
      text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip+loan")
check("exit 3", code, 3)
check("says why", "only on the user's machine" in text, True)
code, out, _ = run({"accessAllowedFrom": "NORWAY", "viewability": "ALL"}, 200, extra=["--cloud"])
check("NORWAY served to the cloud -> norwegian-ip", out.get("route"), "norwegian-ip")
code, out, _ = run({"accessAllowedFrom": "EVERYWHERE"}, None, extra=["--cloud"])
check("EVERYWHERE in the cloud stays here", out.get("route"), "here")

print("main(): text output ends with the route line")
code, text, _ = run({"accessAllowedFrom": "NORWAY"}, 403, json_out=False)
check("last line", text.strip().splitlines()[-1].split(" — ")[0], "route: norwegian-ip")

print("token files (auth.md)")
import base64  # noqa: E402
import time  # noqa: E402


def jwt(exp):
    enc = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")  # noqa: E731
    return enc({"alg": "RS256"}) + "." + enc({"exp": exp}) + ".sig"


with tempfile.TemporaryDirectory() as d:
    tf = Path(d) / "token.txt"
    tf.write_text("abc123\n", encoding="utf-8")
    check("plain token", gc.token_from_file(str(tf)), "abc123")
    tf.write_bytes(b"\xef\xbb\xbf  Bearer abc123 \r\n")
    check("BOM, Bearer prefix, CRLF", gc.token_from_file(str(tf)), "abc123")
    tf.write_text("\n\n", encoding="utf-8")
    check("empty file", gc.token_from_file(str(tf)), None)
    check("missing file", gc.token_from_file(str(Path(d) / "nope.txt")), None)
    check("expiry from a JWT", gc.token_expiry(jwt(1800000000)), 1800000000.0)
    check("not a JWT: no expiry", gc.token_expiry("abc123"), None)
    tf.write_text(jwt(int(time.time()) - 10), encoding="utf-8")
    try:
        gc.read_token_arg(str(tf))
        check("expired token exits 4", "no exit", 4)
    except SystemExit as e:
        check("expired token exits 4", e.code, 4)
    tf.write_text(jwt(int(time.time()) + 120), encoding="utf-8")
    msgs = []
    gc.read_token_arg(str(tf), log=msgs.append)
    check("warns when it expires soon", any("expires in" in m for m in msgs), True)
    code, _, _ = run({"accessAllowedFrom": "NB"}, 200, token=jwt(int(time.time()) - 10),
                     json_out=False)
    check("main: expired token exits 4", code, 4)

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
