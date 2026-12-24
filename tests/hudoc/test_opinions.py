#!/usr/bin/env python3
"""Whose paragraph is it: the judgment's, the operative part's or a separate
opinion's. fixtures/opinions.json is shared with test_browser.js, so the CLI
and the in-page helper split a judgment alike.

No network. Run with `python tests/hudoc/test_opinions.py`.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "plugins" / "hudoc" / "skills" / "hudoc" / "scripts"))

import hudoc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


fx = json.loads((HERE / "fixtures" / "opinions.json").read_text(encoding="utf-8"))
for block, want in fx["headings"]:
    check(block, hudoc.opinion_heading(block), want)
check("parts", [p["part"] for p in hudoc.parts(fx["text"].rstrip("\n").split("\n\n"))], fx["parts"])
for n, which, part, want in fx["cases"]:
    r = hudoc.paragraph(fx["text"], n, 1, which)
    check("%s in %s" % (n, which), [r.get("part"), r.get("text", r.get("error"))], [part, want])
check("also_in", hudoc.paragraph(fx["text"], 2)["also_in"], fx["parts"][1:])
check("no opinions, no operative part", hudoc.parts(["1. A decision."]), [{"part": "judgment", "from": 0, "to": 1}])

if failures:
    print("\n%d failure(s)" % len(failures))
    sys.exit(1)
print("\nall passed")
