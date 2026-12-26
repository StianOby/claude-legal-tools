#!/usr/bin/env python3
"""Tests for worklist.py validate.

Builds worklists with openpyxl in a temp directory - one well-formed, one
carrying the faults seen in real runs - and checks what the validator says
about them.

Run with `python tests/kildesjekk/test_worklist.py`.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "kildesjekk" / "skills" / "kildesjekk" / "scripts"))

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import PatternFill
except ImportError:
    sys.exit("these tests need openpyxl: pip install openpyxl")

import worklist  # noqa: E402

HEADERS = ["footnote no./location in text", "checked", "reference",
           "quoted text", "discrepancy", "type of discrepancy", "severity",
           "description", "link/reference to the source you have consulted"]

GREEN, YELLOW, ORANGE, RED, GREY = "C6EFCE", "FFEB9C", "FCD5B4", "FFC7CE", "E5E5E5"

failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


def rules_hit(report):
    return sorted({v["rule"] for v in report.violations})


def write_book(path, rows, metadata):
    book = Workbook()
    sheet = book.active
    sheet.append(HEADERS)
    for values, colour in rows:
        sheet.append(values)
        if colour:
            for col in range(1, len(HEADERS) + 1):
                sheet.cell(row=sheet.max_row, column=col).fill = PatternFill(
                    fill_type="solid", start_color=colour)
    meta = book.create_sheet("Metadata")
    for key, value in metadata:
        meta.append([key, value])
    book.save(path)


CLEAN_ROWS = [
    (["1", "yes", "Eckhoff, Rettskildelære (2001) p. 23", "", "no", "", "",
      "", "Zotero ABCD1234"], GREEN),
    (["2a", "yes", "Case C-131/14 Google Spain, para 80",
      "«the data subject may request»", "yes", "Quotation not verbatim", "low",
      "The judgment reads «the data subject may, in the light of ...»",
      "CELEX:62014CJ0131"], YELLOW),
    (["2b", "source unavailable", "Müller, ZaöRV 2019 p. 44", "", "", "", "",
      "Not in Zotero; searched by author, title and a phrase from the quotation.",
      ""], GREY),
    (["text p. 22a", "yes", "Smith (1962) p. 149", "", "yes",
      "Wrong page/section/paragraph", "medium",
      "The passage is at p. 151, not p. 149.", "Zotero EFGH5678"], ORANGE),
    (["text p. 22b", "yes", "Jones (1978) p. 12", "", "yes", "Claim not supported",
      "high", "The source does not discuss the point at all.", "Zotero IJKL9012"], RED),
]

CLEAN_META = [
    ("Document name", "Artikkel.docx"),
    ("Date of source check", "2026-09-19"),
    ("Total references identified", 5),
    ("Footnote references", 3),
    ("Main-text references", 2),
]

with tempfile.TemporaryDirectory() as tmp:
    good = Path(tmp) / "Kildesjekk_Artikkel.xlsx"
    write_book(good, CLEAN_ROWS, CLEAN_META)

    print("a well-formed worklist")
    report, rows = worklist.validate(str(good))
    check("passes with no violations", report.violations, [])
    check("counts the rows", report.stats["rows"], 5)
    check("counts the statuses", report.stats["checked"],
          {"yes": 4, "no": 0, "source unavailable": 1})
    check("counts the discrepancies by severity", report.stats["by_severity"],
          {"high": 1, "medium": 1, "low": 1})

    print("a well-formed worklist with rows still to do")
    todo = Path(tmp) / "Kildesjekk_Todo.xlsx"
    write_book(todo, CLEAN_ROWS + [(["3", "no", "Hart (1961)", "", "", "", "", "", ""], None)],
               [("Document name", "Todo.docx"), ("Date of source check", "2026-09-19"),
                ("Total references identified", 6), ("Footnote references", 4),
                ("Main-text references", 2)])
    report, _ = worklist.validate(str(todo))
    check("an unchecked row is a note, not a violation", report.violations, [])
    check("and it is reported", any("checked = no" in n for n in report.notes), True)
    report, _ = worklist.validate(str(todo), final=True)
    check("--final turns it into a violation", rules_hit(report), ["unchecked"])

    # ----------------------------------------------------------------------
    # The faults from the September 2026 run: seven rows sharing one location
    # key, and "source unavailable" written into the discrepancy column.
    # ----------------------------------------------------------------------
    bad_rows = [
        (["1", "yes", "Eckhoff (2001) p. 23", "", "no", "", "", "", "Zotero ABCD"], GREEN),
        # discrepancy repeats the status instead of being left empty
        (["2", "source unavailable", "Müller, ZaöRV 2019", "", "source unavailable",
          "", "", "Not in Zotero.", ""], GREY),
        # ... and here it also picked up a severity and a colour to match
        (["3", "source unavailable", "Weber (2011)", "", "yes", "Claim not supported",
          "high", "Not in Zotero.", ""], RED),
        # duplicate keys: one results entry can only ever reach one of them
        (["text p.22 (§7, Recommended reading)", "yes", "First item", "", "no", "", "",
          "", "Zotero A1"], GREEN),
        (["text p.22 (§7, Recommended reading)", "yes", "Second item", "", "no", "", "",
          "", "Zotero A2"], GREEN),
        (["text p.22 (§7, Recommended reading)", "no", "Third item", "", "", "", "",
          "", ""], None),
        # a finding with no description, no severity and the wrong colour
        (["4", "yes", "Jones (1978) p. 12", "", "yes", "Claim not supported", "", "",
          "Zotero B1"], GREEN),
        # a quotation finding with nothing quoted
        (["5", "yes", "Smith (1962) p. 149", "", "yes", "Quotation not verbatim",
          "low", "Not verbatim.", "Zotero C1"], YELLOW),
        # a status value that is not one of the three
        (["6", "checked", "Hart (1961) p. 77", "", "no", "", "", "", "Zotero D1"], GREEN),
    ]
    bad = Path(tmp) / "Kildesjekk_Bad.xlsx"
    write_book(bad, bad_rows, [("Document name", "Bad.docx"),
                               ("Date of source check", "19.09.2026"),
                               ("Total references identified", 12),
                               ("Footnote references", 4),
                               ("Main-text references", 2)])

    print("a worklist with the faults seen in real runs")
    report, _ = worklist.validate(str(bad))

    def messages(rule):
        return [v["message"] for v in report.violations if v["rule"] == rule]

    check("the duplicated key is reported once, naming every row",
          [m for m in messages("key") if "3 rows" in m and "5, 6, 7" in m] != [], True)
    check("'source unavailable' in the discrepancy column is caught",
          any("discrepancy = 'source unavailable'" in m for m in messages("unavailable")), True)
    check("so is a severity on an unavailable row",
          len(messages("unavailable")) >= 3, True)
    check("a finding with no severity is caught",
          any("severity = ''" in m for m in messages("finding")), True)
    check("a finding with no description is caught",
          any("no description" in m for m in messages("finding")), True)
    check("an empty quoted text on a quotation finding is caught",
          len(messages("quotation")), 1)
    check("an unpermitted checked value is caught",
          any("checked = 'checked'" in m for m in messages("checked")), True)
    check("a row colour that contradicts the row is caught",
          any("expected" in m for m in messages("colour")), True)
    check("the Metadata row count mismatch is caught",
          any("the sheet has 9 rows" in m for m in messages("metadata")), True)
    check("the Metadata arithmetic is caught",
          any("is 6, not the 12" in m for m in messages("metadata")), True)
    check("a non-ISO date is caught",
          any("ISO format" in m for m in messages("metadata")), True)

    print("the CLI")
    check("exit 0 for a clean file", worklist.main(["validate", str(good)]), 0)
    check("exit 1 for a broken one", worklist.main(["validate", str(bad)]), 1)

    print("results written into the wrong columns (live run, December 2026)")
    shifted = Path(tmp) / "Kildesjekk_Shifted.xlsx"
    write_book(shifted, [
        (["1", "yes", "no", "", "", "", "", "Verbatim.", "Zotero A"], None),
        (["2", "yes", "Smith (1962)", "Quotation not verbatim", "no", "", "", "", "Zotero B"], GREEN),
        (["3", "no", "", "", "", "", "", "", ""], None),
    ], [("Document name", "Shifted.docx"), ("Date of source check", "2026-12-16"),
        ("Total references identified", 3), ("Footnote references", 3), ("Main-text references", 0)])
    report, _ = worklist.validate(str(shifted))
    check("a status word as reference, a label as quotation, and an empty reference are caught",
          [v["row"] for v in report.violations if v["rule"] == "reference"], [2, 3, 4])

    print("update")
    work = Path(tmp) / "Kildesjekk_Work.xlsx"
    WORK = [
        (["1", "no", "Hart (1961) p. 3", "", "", "", "", "", ""], None),
        (["2a", "no", "Golder, para 30", "«a single combined operation» | «as a whole»", "", "", "", "", ""], None),
        (["2b", "no", "Somalia v Kenya, para 64", "", "", "", "", "", ""], None),
        (["3", "no", "Ibid. | Hart (1961) p. 3", "", "", "", "", "", ""], None),
    ]

    def fresh():
        write_book(work, WORK, [("Document name", "Work.docx"), ("Date of source check", "2026-12-16"),
                                ("Total references identified", 4), ("Footnote references", 4),
                                ("Main-text references", 0)])

    def cells():
        sheet = worklist.load_workbook(work).worksheets[0]
        return {row[0].value: [c.value or "" for c in row] for row in sheet.iter_rows(min_row=2)}

    fresh()
    check("one check covers two identical rows", worklist.main(
        ["update", str(work), "1", "3", "--checked", "yes", "--discrepancy", "no", "--source", "Zotero A"]), 0)
    check("the result lands in the right columns", cells()["1"],
          ["1", "yes", "Hart (1961) p. 3", "", "no", "", "", "", "Zotero A"])
    check("the other row keeps its own reference", cells()["3"][2], "Ibid. | Hart (1961) p. 3")
    report, _ = worklist.validate(str(work))
    check("the rows are coloured and the file is well formed", report.violations, [])
    worklist.main(["update", str(work), "1", "--checked", "source unavailable", "--description", "Not in Zotero."])
    check("a new result replaces the whole old one", cells()["1"],
          ["1", "source unavailable", "Hart (1961) p. 3", "", "", "", "", "Not in Zotero.", ""])
    report, _ = worklist.validate(str(work))
    check("and recolours the row", report.violations, [])

    before = cells()
    for name, argv in [
        ("an unknown key", ["99", "--checked", "no"]),
        ("a finding without severity", ["1", "--checked", "yes", "--discrepancy", "yes", "--type", "Weak support",
                                        "--description", "x", "--source", "y"]),
        ("a check without a source", ["1", "--checked", "yes", "--discrepancy", "no"]),
        ("rows with different quotations", ["1", "2a", "--checked", "yes", "--discrepancy", "no", "--source", "y"]),
    ]:
        check("%s is refused" % name, worklist.main(["update", str(work)] + argv), 1)
    batch = Path(tmp) / "results.json"
    batch.write_text('[{"key": "2b", "checked": "yes", "discrepancy": "no", "source": "Z"},'
                     ' {"key": "3", "reference": "overwritten"}]', encoding="utf-8")
    check("refused updates changed nothing", cells(), before)
    check("a batch with one bad result reports it", worklist.main(["update", str(work), "--from", str(batch)]), 1)
    check("saves the good one", cells()["2b"][1], "yes")
    check("and leaves the bad one's row as it was", cells()["3"], before["3"])
    batch.write_text('[{"keys": ["1", "3"], "checked": "yes", "discrepancy": "yes", "source": "x"}]', encoding="utf-8")
    worklist.main(["update", str(work), "--from", str(batch)])
    check("a refused group is undone on every row", (cells()["1"], cells()["3"]), (before["1"], before["3"]))
    report, _ = worklist.validate(str(work))
    check("its colours too", report.violations, [])
    batch.write_text('[{"key": "2b", "checked": "yes", "discrepancy": "no", "source": "Müller", '
                     '"description": "=not a formula"}, {"keys": ["1", "3"], "checked": "no"}]', encoding="utf-8")
    check("a good batch is saved", worklist.main(["update", str(work), "--from", str(batch)]), 0)
    check("with its text as text", cells()["2b"][7:], ["=not a formula", "Müller"])
    write_book(bad, bad_rows, [("Document name", "Bad.docx")])
    check("a repeated key is refused", worklist.main(
        ["update", str(bad), "text p.22 (§7, Recommended reading)", "--checked", "no"]), 1)

    print("init, add, finish")
    new = Path(tmp) / "Kildesjekk_New.xlsx"
    rows = Path(tmp) / "rows.json"

    def run(command, data, *more):
        rows.write_text(json.dumps(data), encoding="utf-8")
        return worklist.main([command, str(new), "--from", str(rows), *more])

    check("repeated keys and empty references are refused", run("init", [
        {"key": "1", "reference": "A"}, {"key": "1", "reference": "B"}, {"key": "2", "reference": ""}],
        "--document", "New.docx"), 1)
    check("and no file is made", new.exists(), False)
    check("init", run("init", [{"key": "1", "reference": "=A", "quoted": "«q»"}, {"key": "2", "reference": "B"},
                               {"key": "text sec. 1a", "reference": "VCLT art. 31"}], "--document", "New.docx"), 0)
    report, _ = worklist.validate(str(new))
    check("gives a well-formed worklist", (report.violations, report.stats["checked"]["no"]), ([], 3))
    check("an existing worklist is never overwritten",
          run("init", [{"key": "1", "reference": "A"}], "--document", "New.docx"), 1)
    worklist.main(["update", str(new), "2", "--checked", "yes", "--discrepancy", "no", "--source", "Z"])
    check("add after a row", run("add", [{"key": "1b", "reference": "C"}], "--after", "1"), 0)
    sheet = worklist.load_workbook(new).worksheets[0]
    check("puts it there", [r[0].value for r in sheet.iter_rows(min_row=2)], ["1", "1b", "2", "text sec. 1a"])
    report, _ = worklist.validate(str(new))
    check("with colours and counts right", report.violations, [])
    check("an unfinished worklist cannot be finished", worklist.main(["finish", str(new)]), 1)
    worklist.main(["update", str(new), "1", "--checked", "source unavailable", "--description", "Not found."])
    worklist.main(["update", str(new), "1b", "text sec. 1a", "--checked", "yes", "--discrepancy", "yes", "--type",
                   "Weak support", "--severity", "low", "--description", "d", "--source", "Z"])
    check("a finished one is", worklist.main(["finish", str(new)]), 0)
    meta = {r[0]: r[1] for r in worklist.load_workbook(new)["Metadata"].iter_rows(values_only=True)}
    check("and has its statistics", (meta["Checked"], meta["Source unavailable"],
                                     meta["Discrepancies, type: Weak support"]), (3, 1, 2))
    long = "The provision exists and says what the text describes, more or less."
    write_book(work, [([k, "yes", "Art. " + k, "", "no", "", "", long, "Z"], GREEN) for k in "123"],
               [("Document name", "Work.docx"), ("Date of source check", "2026-12-16"),
                ("Total references identified", 3), ("Footnote references", 3), ("Main-text references", 0)])
    report, _ = worklist.validate(str(work))
    check("one description on different references is noted", any("judged on its own" in n for n in report.notes), True)

    print("move-quote")
    fresh()
    check("one of two quotations moves", worklist.main(
        ["move-quote", str(work), "2a", "2b", "--text", "«as a whole»"]), 0)
    check("from the one row to the other", (cells()["2a"][3], cells()["2b"][3]),
          ("«a single combined operation»", "«as a whole»"))
    check("a row without a quotation is refused", worklist.main(["move-quote", str(work), "1", "2b"]), 1)
    worklist.main(["move-quote", str(work), "2a", "2b"])
    check("a second one joins it", cells()["2b"][3], "«as a whole» | «a single combined operation»")

    print("audit of 25 December 2026")
    late = Path(tmp) / "Kildesjekk_Late.xlsx"
    worklist.init(str(late), [{"key": 1, "reference": "A", "quoted": "\xaben to\xbb"}, {"key": "text sec. \xc5 a", "reference": "B"},
                              {"key": "text sec. \xd8 a", "reference": "C"}], "Late.docx")
    ok = {"checked": "yes", "discrepancy": "no", "source": "Z"}
    bad = {"checked": "yes", "discrepancy": "yes", "severity": "high", "source": "Z", "description": "side 1\x0cside 2"}
    done, refused = worklist.update(str(late), [{"key": 1, **bad, "type": "Quotation not verbatim"}, {"key": "text sec. \xc5 a", **bad, "type": "Weak support"},
                                                {"key": "text sec. \xd8 a", "checked": "source unavailable", "description": "d", "source": "http://x"}])
    check("a numeric key and a form feed do not stop the batch", (done, len(refused)), (["1", "text sec. \xc5 a"], 1))
    worklist.update(str(late), [{"key": "text sec. \xd8 a", **ok}])
    keys = lambda: [str(r[0]) for r in load_workbook(late)["Metadata"].iter_rows(values_only=True)]
    worklist.main(["finish", str(late)])
    check("types are counted", "Discrepancies, type: Quotation not verbatim" in keys(), True)
    worklist.update(str(late), [{"key": "1", **ok, "by_eye": "a test"}])
    check("a change removes the old statistics", [k for k in keys() if k.startswith("Discrepancies")], [])
    worklist.main(["finish", str(late)])
    check("and they are written anew", [k for k in keys() if "type:" in k], ["Discrepancies, type: Weak support"])

    print("coverage")
    import word_manuscript

    class Note:
        text = "See B (2001)."

    class Fake:
        notes = {"fn 1": Note, "fn 12": Note}

        def __init__(self, path):
            pass

        def quotes(self):
            return [("Intro", "text", "marks", "\xaben to\xbb", "fn 1", ""), ("Intro", "text", "marks", "\xabtre\xbb", "fn 12", "")]

    real, word_manuscript.Manuscript = word_manuscript.Manuscript, Fake
    check("a note without a row and a quotation in none", worklist.coverage(str(late), "x.docx"),
          ([("fn 12", "See B (2001).")], [("sec. Intro", "fn 12", "\xabtre\xbb")]))
    word_manuscript.Manuscript = real
    md = Path(tmp) / "m.md"
    md.write_text("---\ntitle: \"T one\"\n---\n# Intro\n\nIt says «en to».[^b] And “four five”.[^a] More.^[An inline note.]\n\n[^a]: See A (2000),\n    with «six seven».\n[^b]: See B (2001).\n",
                  encoding="utf-8")
    m = worklist._Markdown(md)
    check("Markdown notes are numbered in order of appearance", {k: v.text for k, v in m.notes.items()},
          {"fn 1": "See B (2001).", "fn 2": "See A (2000), with «six seven».", "fn 3": "An inline note."})
    check("and quotations have their note", [(w, t, n) for _, w, _, t, n, _ in m.quotes()],
          [("text", "«en to»", "fn 1"), ("text", "“four five”", "fn 2"), ("fn 2", "«six seven»", "fn 2")])
    check("coverage reads it", worklist.coverage(str(late), str(md))[0], [("fn 2", "See A (2000), with «six seven»."), ("fn 3", "An inline note.")])

    print("a workbook that is not a worklist")
    other = Path(tmp) / "Notes.xlsx"
    book = Workbook()
    book.active.append(["a", "b"])
    book.save(other)
    report, _ = worklist.validate(str(other))
    check("missing columns are reported, not crashed on", rules_hit(report), ["columns"])

print()
if failures:
    print("%d failing check(s): %s" % (len(failures), ", ".join(failures)))
    sys.exit(1)
print("all checks passed")
