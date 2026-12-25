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
check("ambiguous_part gives the numbers", hudoc.paragraph(fx["text"], 1, 1, "judge")["parts"], fx["choices"])
check("no_such_part lists every part", [c["in"] for c in hudoc.paragraph(fx["text"], 1, 1, "delta")["parts"]],
      [None, "operative", "1", "2"])
check("an unnumbered opinion is said to be so",
      [hudoc.paragraph(fx["unnumbered"], 1, 1, "1").get("note"), hudoc.paragraph(fx["text"], 9, 1, "1").get("note")],
      [hudoc.UNNUMBERED, None])
check("a list in an unnumbered opinion is flagged",
      [hudoc.paragraph(fx["late"], 1, 1, "1").get("note"), hudoc.paragraph(fx["text"], 1, 1, "1").get("note")],
      [hudoc.LATE_NUMBERS, None])
check("no opinions, no operative part", hudoc.parts(["1. A decision."]), [{"part": "judgment", "from": 0, "to": 1}])

# The Court's own numbers among quoted ones; same fixture in test_browser.js.
nf = json.loads((HERE / "fixtures" / "numbering.json").read_text(encoding="utf-8"))
looks = []
text = hudoc.html_to_text(nf["html"], looks)
blocks = text.rstrip("\n").split("\n\n")
ps = hudoc.parts(blocks)
check("looks", looks, nf["looks"])
check("a table of contents is not an opinion", [p["part"] for p in ps], nf["parts"])
check("own numbers", [list(hudoc.numbering(blocks, p, looks)) for p in ps], nf["numbers"])
check("own numbers without the looks", list(hudoc.numbering(blocks, ps[0])), nf["numbers"][0])
for n, which, start in nf["starts"]:
    check("starts: " + start, hudoc.paragraph(text, n, 1, which, looks).get("text", "")[:len(start)], start)
for n, quoted in nf["absent"]:
    r = hudoc.paragraph(text, n, 1, None, looks)
    check("%d is not the Court's" % n, [r.get("error"), r.get("not_the_paragraph", [None])[0]], ["not_found", quoted])
check("a gap is reported", "no paragraph 8" in hudoc.paragraph(text, 7, 1, None, looks)["note"], True)

if failures:
    print("\n%d failure(s)" % len(failures))
    sys.exit(1)
print("\nall passed")
