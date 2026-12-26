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
check("beyond the last", pt.para_text(TEXT, 9, 9), "The last numbered paragraph recognised is 7; there is no para. 9 in the text.")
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

HEAD = "The Sea Arbitration\nAward of 1 May\n"
A = "".join(f"{HEAD}{n}. Text {n} ends here.\n{n}\n\f" for n in range(1, 5))
A += (f"{HEAD}IV. THE STATUS OF FEATURES\nIN THE SEA\n5. Text 5, which is a line long enough to be prose and runs on to the\n5\n\f"
      f"{HEAD}date\nof the rules of the Convention that apply here and end.\n6\n\f{HEAD}this page intentionally blank\n7\n\f"
      f"{HEAD}B. The Parties' Positions\n6. Text 6 on the date.\n8\n\f{HEAD}7. Text 7.\n9\n\f")
check("the paragraph's own pages only", pt.para_text(A, 3, 3), f"[para. 3, PDF page 3, printed page 3]\n3. Text 3 ends here.\n3")
check("no heading or blank page at the end", pt.para_text(A, 5, 5).split("\n")[0], "[para. 5, PDF page 5, printed page 5 to 6]")
check("the text over the page is kept", "Convention that apply here and end." in pt.para_text(A, 5, 5), True)
check("heading above, of two lines", pt.excerpts(A, "prose", heads=True)[1][0].startswith("[under: IV. THE STATUS OF FEATURES IN THE SEA] para. 5"), True)
check("nearest heading", pt.excerpts(A, "Text 7", heads=True)[1][0].startswith("[under: B. The Parties' Positions] para. 7"), True)
P = "".join(f"{n}. In Part One.\nPart I \u2013 Page {n}\n\f" for n in range(1, 5)) + "5. It begins\nPart II \u2013 Page 1\n\fand ends.\nPart II \u2013 Page 2\n\f6. More.\nPart II \u2013 Page 3\n\f"
check("a page's own label", pt.para_text(P, 5, 5).split("\n")[0], '[para. 5, PDF page 5, printed page "Part II \u2013 Page 1" to "Part II \u2013 Page 2"]')
check("page numbers are not paragraphs", pt.paragraphs("".join(f"{n} The page goes on.\n\f" for n in range(829, 872))), [])

print("a phrase over a page break")
FEET = "".join(f"The Sea Arbitration\nAward {n}\n\nFiller text about the sea, page {n}, which says very little.\n{40 + n}. The Tribunal turns to point {n}.\n\n"
               f"{n}\nMemorial, para. {n}.\nPage {n} of 9\n\f" for n in range(1, 5))
OVER = (FEET + "The Sea Arbitration\nAward 5\n\n45. The Tribunal has jurisdiction7 over the merits of the dispute\n\n7\nMemorial, para. 9.\n8\nReply, para. 3.\nPage 5 of 9\n\f"
        "The Sea Arbitration\nAward 6\n\nand invited the Parties to com-\n\n9 Rejoinder, para. 2.\nPage 6 of 9\n\f"
        "The Sea Arbitration\nAward 7\n\nment on it.9 And that is the end of the matter for now.\n46. Next.\nPage 7 of 9\n\f")
n, ex = pt.excerpts(OVER, "merits of the dispute and invited")
check("found, with both pages", (n, "para. 45, PDF page 5" in ex[0], "running on to PDF page 6" in ex[0], "dispute [PDF page 6] and" in ex[0]), (1, True, True, True))
check("a word divided by it", pt.excerpts(OVER, "the parties to comment on it")[0], 1)
check("not from a footnote into the text", pt.excerpts(OVER, "Reply, para. 3. and invited")[0], 0)
check("nor from the middle of the page", pt.excerpts(OVER, "The Tribunal has jurisdiction and invited")[0], 0)
check("an ordinary hit counts once", pt.excerpts(OVER, "invited the Parties")[0], 1)
check("within the range only", pt.excerpts(OVER, "merits of the dispute and invited", end=OVER.index("and invited"))[0], 0)
check("a word divided before an accented letter", [pt.excerpts("x r\u00e9-\n\u00e9publication og forvaltnings-\n\u00f8rken UNCLOS-\nBased", q)[0]
                                                    for q in ("r\u00e9\u00e9publication", "forvaltnings\u00f8rken", "UNCLOS-Based")], [1, 1, 1])

print("a list with the paragraphs' own numbers")
LONG = " The Parties agreed on this at some length, as the record shows in full detail.\n"
QUOTED = ("1. The Government of A and the Government of B concluded an agreement." + LONG + "2. It provides in Article 7 as follows:\n\nArticle 7\n"
          "1. The Tribunal shall render its award as soon as possible.\n2. The award shall state its reasons in full.\n" + "".join(f"{n}. The case goes on." + LONG for n in range(3, 9)))
check("the award's own paragraph", "The Government of A" in pt.para_text(QUOTED, 1, 1), True)
PERSONS = "".join(f"{n}. The Tribunal recalls step {n}." + LONG for n in range(1, 5)) + "Present:\n1. Mr. John A\n2. Ms. Jane B\n3. Mr. Jack C\n4. Dr. Jill D\n" + "".join(f"{n}. The Tribunal goes on." + LONG for n in range(5, 9))
check("not a list of persons", "recalls step 3" in pt.para_text(PERSONS, 3, 3), True)
CONTENTS = "1. The Parties ...... 4\n2. The Claims ...... 9\n3. The Law ...... 12\n" + "".join(f"{n}. The Tribunal recalls step {n}." + LONG for n in range(1, 6))
check("a table of contents still loses, without a warning", ("recalls step 2" in pt.para_text(CONTENTS, 2, 2), "UNCERTAIN" in pt.para_text(CONTENTS, 2, 2)), (True, False))
TWICE = "".join(f"{n}. The first text says this about {n}." + LONG for n in (1, 2)) + "".join(f"{n}. The second text says this about {n}." + LONG for n in range(1, 9))
check("a warning when it cannot be told", "UNCERTAIN: a line numbered 2" in pt.para_text(TWICE, 2, 2), True)
DISSENT = "".join(f"{n}. The Tribunal holds {n}." + LONG + "\f" for n in range(1, 21)) + "".join(f"{n}. I regret to dissent on {n}." + LONG + "\f" for n in range(1, 41))
check("the award, though the dissent is longer", ("The Tribunal holds 7" in (x := pt.para_text(DISSENT, 7, 7)), "reads like an opinion" in x), (True, True))
check("numbers in a small part only", "ONLY ON PDF PAGES 3-4" in pt.numbering("Text\f" * 2 + "".join(f"{n}. Claim of person {n}.\n" for n in range(1, 20)) + "\f20. Last\n" + "Text\f" * 30), True)

print("several numbered parts")
own = "".join(f"{n}. The award says {n}.\n\f" for n in range(1, 41))
annex = "Dissent\n\f" + "".join(f"{n}. The dissent says {n}.\n\f" for n in range(1, 21))
two = own + "Done.\n\f" * 5 + annex
check("parts", [(r[0][0], r[-1][0]) for r in pt.parts(two)], [(1, 40), (1, 20)])
check("the award's, and the other is named", (o := pt.para_text(two, 7, 7)).endswith("7. The award says 7.") and "part 2: para. 1-20, PDF pages 47-66: --part 2" in o, True)
check("--part", pt.para_text(two, 7, 7, part=2).endswith("7. The dissent says 7."), True)
o = pt.para_text(two, 40, 40)
check("the last paragraph stops", ("The dissent" in o, "more pages (annexes, opinions) are left out" in o), (False, True))
check("grep says which part", [x.split(", PDF")[0] for x in pt.excerpts(two, "says 7")[1]], ["para. 7", "para. 7 of part 2"])
check("between the parts", pt.excerpts(two + "\f" * 5 + "Annex zebra\n\f", "zebra")[1][0].startswith("after the last numbered paragraph (20) of part 2"), True)
late = "The award's text, whose numbers are images.\n\f" * 50 + annex
o = pt.para_text(late, 1, 1)
check("only the annex has numbers: refused", ("ARE NOT IN THE TEXT" in o, "The dissent says" in o), (True, False))
check("unless asked for", "The dissent says 1." in pt.para_text(late, 1, 1, part=1), True)
check("get says so too", pt.numbering(late).startswith("THE DOCUMENT'S OWN"), True)
check("no numbers: how to go on", "OCR the left margin" in pt.para_text("Text.\n\f" * 9, 1, 1), True)
hs = [f"[under: {h}] x{k}" for h in ("Position A", "Position B", "Analysis") for k in range(5)]
check("spread over the headings", pt.spread(hs, 3), (["[under: Position A] x0", "[under: Position B] x0", "[under: Analysis] x0"],
                                                     ["5 under: Position A", "5 under: Position B", "5 under: Analysis"]))
H = "".join(f"{n}. Text {n}.\n\f" for n in range(1, 9)) + "A. Legitimate Expectations\n9. Text on it.\n\f"
check("a hit in a heading", pt.excerpts(H, "legitimate expectations", heads=True)[1][0].split("] ")[1].startswith("heading above para. 9"), True)

SUB = "".join(f"{n}. Text {n}.\n\f" for n in range(1, 9)) + "9. The end.\n\n(iii) Legitimate expectations\n10. Text on it:\n\n(i) Item of a list\nand its second line.\n\f"
check("a heading in sentence case, not a list item", [h for _, h in pt.headings(SUB, 0, len(SUB), pt.paragraphs(SUB))], ["(iii) Legitimate expectations"])

R = pt.para_text(TEXT, 4, 6)
check("a header for each paragraph in a range", [x for x in R.split("\n") if x.startswith("[")],
      ["[para. 4, PDF page 4, printed page 2]", "[para. 5, PDF page 4, printed page 2]", "[para. 6, PDF page 5, printed page 3]"])
W = "".join(f"{n}. Text {n}.\n{n}\n\f" for n in range(1, 9)) + ("9. Text 9.\n9\n\f(iii) The obligation to respect the specific or general legitimate\n"
     "expectations of an investor\n10. Text 10.\n10\n\f") + "Signed\n11\n\fDECISION\nIn the proceeding between\nA and B\n\fMore.\n\f"
check("a heading of two lines on the next page", pt.para_text(W, 9, 9).split("\n")[0], "[para. 9, PDF page 9, printed page 9]")
check("and in grep", pt.excerpts(W, "expectations of an investor", heads=True)[1][0].split(", PDF")[0],
      "[under: (iii) The obligation to respect the specific or general legitimate expectations of an investor] heading above para. 10")
o = pt.para_text(W, 10, 10)
check("the last paragraph stops at the next document's cover", ("Signed" in o, "DECISION" in o, "2 more pages" in o), (True, False, True))
check("and gives no end page", "[para. 10, PDF page 10, printed page 10]" in o, True)

T = "".join(f"{n}. Text {n}.\n{n}\n\f" for n in range(1, 9)) + "9. Text 9.\n9\n\fArguments about Historic Rights\n\n10. Text 10.\n10\n\f"
check("a heading without a number", pt.excerpts(T, "historic rights", heads=True)[1][0].split(", PDF")[0], "[under: Arguments about Historic Rights] heading above para. 10")
check("shown in a range", "[heading: Arguments about Historic Rights]\n[para. 10," in pt.para_text(T, 9, 10), True)
check("the list of parts only once", "part 2" in pt.para_text(two, 7, 7, note=False), False)

BR = "".join(f"({n}) Text {n}.\n\f" for n in range(1, 10)) + "Costs\n\n(10) Text 10.\n\n[11] Text 11.\n(12) Text 12.\n\f"
check("a paragraph begins at its bracket", [BR[p] for n, p in pt.paragraphs(BR) if n > 9], ["(", "[", "("])
check("and the bracket does not end the one before", pt.para_text(BR, 10, 10).split("]\n", 1)[1], "(10) Text 10.")
check("a heading above a bracket", [h for _, h in pt.headings(BR, 0, len(BR), pt.paragraphs(BR))], ["Costs"])

print("numbered by chapter")
CH = "4.1 The Facts 3\n4.2 The Law 5\f" + "".join(f"{c}.{n} The text of it.\nmore\n" for c in range(1, 6) for n in range(1, 13)) + "\f"
check("recognised", pt.chapter_numbered(CH), "5.12")
check("not an ordinary award", pt.chapter_numbered(TEXT), "")
check("one paragraph", pt.dotted_text(CH, "4.2"), "[4.2, PDF page 2]\n4.2 The text of it.\nmore")
check("last of a chapter", pt.dotted_text(CH, "4.12"), "[4.12, PDF page 2]\n4.12 The text of it.\nmore")
check("unknown", pt.dotted_text(CH, "9.9").startswith("No line starts with 9.9"), True)

print("a PDF that pdftotext cannot read")
if pt.shutil.which("pdftotext"):
    try:
        got = pt.extract(Path("no-such-file.pdf"))
    except SystemExit as e:
        got = str(e)
    check("an error, not a scan", got.startswith("NO TEXT: pdftotext could not read no-such-file.pdf ("), True)


# audit of 25 December 2026
NOTES = "The State shall take every measure[fn 28] that is needed against life-\nthreatening risks and the ele-\nments,45 the sources.\f"
check("a search goes past footnote marks and divided words",
      [bool(pt.excerpts(NOTES, w)[1]) for w in ("measure that is needed", "life-threatening", "elements, the sources", "not in the text")], [True, True, True, False])
PART2 = "".join(f"{n}. The Tribunal finds in this paragraph that the claim is well founded.\n\n" for n in range(133, 150)) + "\f"
check("a part that goes on from another document", [n for n, _ in pt.paragraphs(PART2)], list(range(133, 150)))
check("and says so", "133-149" in pt.numbering(PART2) and "goes on from another document" in pt.numbering(PART2), True)
DOTTED = "4.11 The author claims a violation.\n\n4.12 The State party objects.\n\n4.13 It adds a point.\n\n" + "Filler text here.\n" * 700 + "as held in paragraph\n9.4 above, the claim fails.\n\f"
check("a dotted number with its neighbours", "The State party objects" in pt.dotted_text(DOTTED, "4.12"), True)
check("a reference at a line start is no paragraph", "probably a reference" in pt.dotted_text(DOTTED, "9.4"), True)

TOC = "CONTENTS\n" + "\n".join(f"({n}) The Complaint of kind {w}   {90 + 5 * n}" for n, w in enumerate("abcdef", 1)) + "\n\f"
check("a table of contents is no paragraph", pt.paragraphs(TOC + "".join(f"{n}. The Committee finds that the text is long enough.\n\n" for n in range(1, 21)) + "\f")[0][1] > len(TOC) - 2, True)

# Footnotes that open as paragraphs do, with a series of their own beside the paragraphs' (GREVIO(2026)17; invented text)


def report(notes_dotted: bool, paras_per_page: int = 3, notes_per_page: int = 3, pages: int = 12) -> str:
    def word(x: int) -> str:  # lines that are the same on each page would be running heads
        return "".join(chr(97 + int(d)) * 3 for d in str(x))

    out, n, k = "", 0, 0
    for _ in range(pages):
        body, foot = "", ""
        for i in range(paras_per_page):
            n += 1
            mark = ""
            if i < notes_per_page:
                k += 1
                mark = str(k)
                foot += f"{k}{'.' if notes_dotted else ''} See the report on the matter, page {k + 3}, and the plan of {word(k)}.\n"
            body += f"{n}. The authorities have taken measures of kind {n}, laid down in several policy documents.{mark} More is needed,\nand {word(n)} asks for it.\n\n"
        out += body + "\n" + foot + "\f"
    return out


for name, text in (("as many notes as paragraphs", report(True)), ("fewer notes", report(True, 4, 2)), ("notes without a full stop", report(False))):
    got = pt.paragraphs(text)
    check(f"footnotes beside the paragraphs: {name}", (len(got), all("The authorities" in text[at:at + 40] for _, at in got)), (text.count("The authorities"), True))
HEADED = "".join(f"            REPORT ON THINGS\n\n{pg.strip()}\n\n                 {i}\n\f" for i, pg in enumerate(report(False).split("\f")[:-1], 1))
got = pt.para_text(HEADED, 6, 7, tidy=True)
check("tidy: a paragraph has its own footnote only, and no running head", ("6 See the report" in got, "4 See the report" in got, "8 See the report" in got, "REPORT ON THINGS" in got,
      "left out" in got), (True, False, False, False, True))
check("  without tidy all is shown", "4 See the report" in pt.para_text(HEADED, 6, 7), True)
check("a passage in a footnote is not in a paragraph", "IN A FOOTNOTE" in pt.excerpts(HEADED, "page 9", 1, notes=True)[1][0], True)
RULES = "".join(f"{n}. States shall follow Rec(2006)2 and act on point 1.{n}.\n\n" for n in range(1, 8)) + "\f"
check("numbered rules are no footnotes", [cut == end for _, cut, end in pt._bodies(RULES, frozenset())][0], True)
check("a small roman number opens a heading", [h for _, h in pt.headings("Text above.\n\nii. Children and young people\n\n47. The vulnerability of children is high.\n\f", 0, 200, [(47, 43)])], ["ii. Children and young people"])
HEADS = "".join(f"Article {30 + n}\n{n}. It is welcome that a confirmation is necessary within {'34' if n == 4 else 'some'}\nhours and not only within three days.\n\n" for n in range(1, 8)) + "\f"
check("headings and lines that end in numbers do not make a page a table of contents", [n for n, _ in pt.paragraphs(HEADS)], list(range(1, 8)))
GONE = "".join(f"{n}. The Committee finds that the text of this one is long enough.\n\n" for n in range(1, 21) if n != 9) + "\f"
check("a missing paragraph is not said to stand where it does not", "may stand at the end" in pt.para_text(GONE, 9, 9), True)
check("a footnote is no heading", [h for _, h in pt.headings(report(True), 0, 10 ** 6, [])], [])

print("FAILED" if failures else "all ok")
sys.exit(1 if failures else 0)
