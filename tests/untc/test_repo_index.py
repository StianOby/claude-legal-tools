#!/usr/bin/env python3
"""Offline tests for the MTDSG index taken from the repository
(data/untc/index.json on GitHub) instead of a copy shipped in the plugin:
fetched when there is none, refreshed when the local one is old and the
repository's newer, kept otherwise; a live build when GitHub is out of
reach. The GitHub request is stubbed.
Run: python tests/untc/test_repo_index.py
"""

import io
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
from contextlib import redirect_stderr
from pathlib import Path

os.environ["UNTC_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugins" / "untc" / "skills" / "untc" / "scripts"))
import untc  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def stamp(days_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days_ago * 86400))


def index(days_ago, n=1):
    return {"fetched_utc": stamp(days_ago), "source": "x", "chapters": [4],
            "treaties": [{"ref": f"IV-{i}", "title": f"T{i}"} for i in range(1, n + 1)]}


def local(payload):
    shutil.rmtree(untc.CACHE_DIR, ignore_errors=True)
    if payload is not None:
        untc.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        untc._write_json(untc.INDEX_PATH, payload)


asked = []


def remote(payload):
    def fetch():
        asked.append(1)
        return payload
    untc._fetch_repo_index = fetch


print("the plugin ships no index; the URL points at data/untc/ on main")
check("no bundled copy", (ROOT / "plugins" / "untc" / "skills" / "untc" / "cache" / "index.json").exists(), False)
check("the repository copy exists", (ROOT / "data" / "untc" / "index.json").exists(), True)
check("URL", untc.INDEX_URL.endswith("/main/data/untc/index.json"), True)

print("no local index: the repository's is fetched")
local(None)
remote(index(2, n=3))
check("loaded", len(untc.load_index()["treaties"]), 3)
check("written to the cache", untc.INDEX_PATH.exists(), True)

print("a fresh local index is used as it is, GitHub not asked")
local(index(1, n=2))
asked.clear()
remote(index(0, n=5))
check("local kept", len(untc.load_index()["treaties"]), 2)
check("not asked", asked, [])

print("an old local index is replaced by a newer repository copy")
local(index(10, n=2))
remote(index(1, n=4))
check("replaced", len(untc.load_index()["treaties"]), 4)

print("an old local index is kept when the repository's is not newer")
local(index(10, n=2))
remote(index(12, n=4))
check("kept", len(untc.load_index()["treaties"]), 2)

print("GitHub out of reach, a local index: it is used")
local(index(10, n=2))
remote(None)
check("kept", len(untc.load_index()["treaties"]), 2)

print("GitHub out of reach, no local index: built live from treaties.un.org")
local(None)
remote(None)
built = []
orig_build = untc.build_index
untc.build_index = lambda refresh=False: built.append(refresh) or index(0, n=7)
err = io.StringIO()
with redirect_stderr(err):
    got = untc.load_index()
check("built", (len(got["treaties"]), built), (7, [True]))
check("says why", "could not be fetched from GitHub" in err.getvalue(), True)

print("neither GitHub nor treaties.un.org: a clear error")


def down(refresh=False):
    raise urllib.error.URLError("down")


untc.build_index = down
try:
    with redirect_stderr(io.StringIO()):
        untc.load_index()
    check("raises", "no error", "SystemExit")
except SystemExit as e:
    check("names both sources", "neither GitHub nor treaties.un.org" in str(e), True)
untc.build_index = orig_build

print("a repository answer that is not an index is ignored")


class Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


orig_open = untc.urllib.request.urlopen
import importlib  # noqa: E402
real = importlib.reload(untc)._fetch_repo_index
for body, want in [(b"not json", None), (b'{"treaties": []}', None),
                   (json.dumps(index(0)).encode(), 1)]:
    untc.urllib.request.urlopen = lambda req, timeout=30, b=body: Resp(b)
    got = real()
    check(f"{body[:12]!r}", len(got["treaties"]) if got else None, want)
untc.urllib.request.urlopen = orig_open

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
