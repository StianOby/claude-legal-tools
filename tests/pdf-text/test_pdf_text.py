#!/usr/bin/env python3
"""Offline tests for shared/pdf-text/pdf_text.py. Run: python tests/pdf-text/test_pdf_text.py"""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared" / "pdf-text"), str(ROOT / "shared" / "source-text")]
import pdf_text as pt  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


# An award: parties and a table of contents numbered from 1, then paragraphs,
# with a numbered list, a footnote and page numbers in the way.
TEXT = ("1. Dr. A\n2. Mr. B\n3. Ms. C\nCounsel\nPCA 1234 i\f"
        "I. INTRODUCTION 1\n1. The Parties' Arguments 2\n2. The Tribunal's Decision 3\nPCA 1234 ii\f"
        "1. The Parties are A and B.\n2. The dispute concerns the sea. 4\n3. A submits:\n1. first\n2. second\n4\nMemorial, para. 9.\nPCA 1234 1\f"
        "4. The historic\nrights of B are not in issue.\n5. The low-\ntide elevation is B\u2019s.\n2014. A year at the start of a line.\nPCA 1234 2\f"
        "6. The Tribunal decides.\n7. Costs lie where they fall.\nDone at The Hague\nPCA 1234 3\f")
ps = pt.paragraphs(TEXT)
print("paragraphs")
check("the numbers", [n for n, _ in ps], [1, 2, 3, 4, 5, 6, 7])
check("not the front matter's", TEXT[ps[0][1]:ps[0][1] + 14], "1. The Parties")
check("no paragraphs", pt.paragraphs("Text only.\n1. One\n2. Two\f"), [])
check("within a range", [n for n, _ in pt.paragraphs(TEXT, ps[3][1])], [4, 5, 6, 7])
check("missing", pt.missing([(1, 0), (2, 5), (5, 9)]), [3, 4])
check("long award", len(pt.paragraphs("".join(f"{n}. Text\n" for n in range(1, 1889)))), 1888)
BARE = "".join(f"{n} The text\n" for n in range(1, 30))
check("bare numbers", (len(pt.paragraphs(BARE)), pt.bare_numbers(BARE)), (29, True))
PAGES = "".join(f"The text{n} goes on.{n + 1} And on.\n{n} The note\n{n + 1} Next note\n\f" for n in range(1, 60, 2))
check("footnotes alone are not paragraphs", pt.paragraphs(PAGES), [])
LINES = "".join("".join(f"{n} MR A: Yes\n" for n in range(1, 26)) + "\f" for _ in range(9))
check("nor a transcript's lines", pt.paragraphs(LINES), [])
check("nor a stray list", pt.paragraphs("1. One\n2. Two\n3. Three\n4. Four\n" + "Text.\n\f" * 30), [])
NOTES = "".join(f"{n}. The text\n{n + 40} The note\n" for n in range(1, 60))
check("footnotes do not run on from the last paragraph", (pt.paragraphs(NOTES)[-1][0], pt.bare_numbers(NOTES)), (59, False))

# against the plain O(n^2) search
random.seed(1)
for k in range(200):
    nums = [random.randint(1, 12) for _ in range(random.randint(3, 14))]
    text = "".join(f"{n}. x\n" for n in nums)
    best = {}
    for j, n in enumerate(nums):
        best[j] = max([pt._SURE - 3 * (n - 1)] + [best[i] + pt._SURE - 3 * (n - nums[i] - 1) for i in range(j) if nums[i] < n])
    chain = [n for n, _ in pt.paragraphs(text)]
    if chain:
        worth = pt._SURE * len(chain) - 3 * (chain[-1] - len(chain))
        if worth != max(best.values()) or chain != sorted(set(chain)):
            check(f"random case {k}: {nums}", worth, max(best.values()))
print("  ok   random cases against the plain search")

print("pages, passages")
check("printed pages", pt.printed_pages(TEXT)[2:5], [1, 2, 3])
check("page N of M", pt.printed_pages("".join(f"x\n{n} de 9\f" for n in range(1, 6)))[:5], [1, 2, 3, 4, 5])
check("para_text", pt.para_text(TEXT, 4, 4), "[para. 4, PDF page 4, printed page 2]\n4. The historic\nrights of B are not in issue.")
check("last paragraph", pt.para_text(TEXT, 7, 7).endswith("signatures included]"), True)
check("beyond the last", pt.para_text(TEXT, 9, 9), "The last numbered paragraph is 7; there is no para. 9.")
n, ex = pt.excerpts(TEXT, "historic rights")
check("over a line break", (n, ex[0].startswith("para. 4, PDF page 4, printed page 2: ...")), (1, True))
check("divided word", pt.excerpts(TEXT, "low-tide elevation")[0], 1)
check("apostrophe forms", pt.excerpts(TEXT, "B's")[0], 1)
check("whole word start", pt.excerpts(TEXT, "oric rights")[0], 0)
check("ranges", pt.ranges("55, 57\u201358"), [(55, 55), (57, 58)])
for bad in ("x", "58-55"):
    try:
        pt.ranges(bad)
        check(f"bad range {bad}", "accepted", "refused")
    except SystemExit:
        check(f"bad range {bad}", True, True)

print("numbered by chapter")
CH = "4.1 The Facts 3\n4.2 The Law 5\f" + "".join(f"{c}.{n} The text of it.\nmore\n" for c in range(1, 6) for n in range(1, 13)) + "\f"
check("recognised", pt.chapter_numbered(CH), "5.12")
check("not an ordinary award", pt.chapter_numbered(TEXT), "")
check("one paragraph", pt.dotted_text(CH, "4.2"), "[4.2, PDF page 2]\n4.2 The text of it.\nmore")
check("last of a chapter", pt.dotted_text(CH, "4.12"), "[4.12, PDF page 2]\n4.12 The text of it.\nmore")
check("unknown", pt.dotted_text(CH, "9.9").startswith("No line starts with 9.9"), True)

print("FAILED" if failures else "all ok")
sys.exit(1 if failures else 0)
