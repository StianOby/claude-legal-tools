#!/usr/bin/env python3
"""Tests for quote_check.py and for how worklist.py uses it: quotations that
must pass, and errors that must be caught. The passages are invented, or
short extracts of public documents.

Run with `python tests/kildesjekk/test_quote_check.py`.
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "plugins" / "kildesjekk" / "skills" / "kildesjekk" / "scripts"))

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import PatternFill
except ImportError:
    sys.exit("these tests need openpyxl: pip install openpyxl")

import quote_check as qc  # noqa: E402
import worklist  # noqa: E402

NBSP, SOFT = chr(0xA0), chr(0xAD)
failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


def one(cell, source, copied=False):
    text = qc.Text(source, source=True, copied=copied)
    results = [qc.compare(q, text) for q in qc.quotations(cell)]
    return max(results, key=lambda r: qc.VERDICTS.index(r["verdict"]))


def verdict(cell, source, copied=False):
    return one(cell, source, copied)["verdict"]


def diffs(cell, source):
    return [(d["quotation"], d["source"]) for d in one(cell, source)["differences"]]


LOTUS = ("The Court considers that the first and foremost restriction imposed by international law upon a State is that "
         "it may not exercise its power in any form in the territory of another State. In this sense jurisdiction is "
         "certainly territorial; it cannot be exercised by a State outside its territory except by virtue of a "
         "permissive rule.")

print("must pass")
for name, cell, source in [
    ("a verbatim quotation", '"jurisdiction is certainly territorial"', LOTUS),
    ("line breaks and non-breaking spaces", "«jurisdiction is\n certainly" + NBSP + "territorial»", LOTUS),
    ("a soft hyphen", '"juris' + SOFT + 'diction is certainly territorial"', LOTUS),
    ("an ellipsis", '"it may not exercise its power […] in the territory of another State"', LOTUS),
    ("an ellipsis of three dots", '"it may not exercise its power ... in the territory"', LOTUS),
    ("an ellipsis of four dots", '"in the territory of another State. … jurisdiction is certainly territorial"', LOTUS),
    ("an ellipsis at each end", '"… jurisdiction is certainly territorial …"', LOTUS),
    ("a bracketed capital", '"[J]urisdiction is certainly territorial"', LOTUS),
    ("a bracketed clarification", '"it [the State] may not exercise its power"', LOTUS),
    ("a bracketed replacement", '"[jurisdiction] cannot be exercised by a State"', LOTUS),
    ("a final full stop the source lacks", '"jurisdiction is certainly territorial."', LOTUS),
    ("a final comma inside the mark", '"jurisdiction is certainly territorial,"', LOTUS),
    ("no quotation marks (a block quotation)", "jurisdiction is certainly territorial", LOTUS),
    ("two quotations", "«jurisdiction is certainly territorial» | «permissive rule»", LOTUS),
    ("two quotations in one part", "«jurisdiction is certainly territorial» og «permissive rule»", LOTUS),
    ("one word", "«territorial»", LOTUS),
    ("a word broken at a line end", '"jurisdiction is certainly territorial"', "In this sense juris-\ndiction is certainly terri-\n  torial; it"),
    ("a hyphen that the word has, at a line end", "«EØS-avtalen gjelder»", "Hoveddelen av EØS-\navtalen gjelder her"),
    ("a hanging hyphen at a line end", "«inn- og utland»", "både i inn-\nog utland, og"),
    ("a compound with \"and\", broken at its first hyphen", "\"a hit-and-run accident\"", "it was a hit-\nand-run accident that"),
    ("a line end lost in the quotation too", '"certainly territorial"', "is cer-\ntainly territorial;"),
    ("a ligature", '"the first office"', "in the " + chr(0xFB01) + "rst o" + chr(0xFB03) + "ce of"),
    ("curly against straight apostrophe", "\"the State's power\"", "that the State’s power is"),
    ("curly against straight marks inside", "«the \"effective control\" test»", "that the “effective control” test applied"),
    ("a footnote marker in the sentence", "«the State may not exercise power»", "that the State[fn 3] may not exercise [fn 12] power there"),
    ("a footnote number printed onto the word", '"obligations of the State under the Covenant"', "the obligations12 of the State under the Covenant are"),
    ("... also at the end", '"obligations of the State"', "the obligations of the State12 under"),
    ("a Side N line in the sentence", "«spenningene bør løses lokalt»", "at spenningene\nSide 153\nbør løses lokalt."),
    ("the source's own ellipsis", "«he said ... and left»", "Then he said ... and left at once"),
    ("the source's own brackets", '"the applicant [sic] was there"', "that the applicant [sic] was there at"),
    ("a paragraph's number is not in the way", '"The second ground"', "88. The second ground is\n89. The third"),
    ("a line end after a dash or a slash", "«(1998–99) og/eller»", "i (1998–\n99) og/\neller her"),
    ("a hyphen with a space before it at a line end", "«en motsvarende plikt»", "er en motsvaren -\nde plikt for"),
    ("a space inside a word that stands whole elsewhere", "«avgjørelser truffet i statsråd»", "at avgjørelser tru ffet i statsråd er unntatt, og truffet av"),
    ("an asterisk that is a footnote sign", "«the author's address»", "Name*\nthe author's address is"),
]:
    check(name, verdict(cell, source), "exact")

PDF = ("some text before the end that says\nthat the obligation to perform rests on the con-\ntracting parties as long as the\n"
       "    12 See the Lotus case, para. 45.\n    13 Ibid.\n                 14\n\f"
       "   A/CN.4/999                    Report of the Commission\n\ntreaty is in force and has not been de-\n                  15\n\f"
       "   A/CN.4/999                    Report of the Commission\n\nnounced by any of them.\n")
check("across a page break, past footnotes and a running head",
      verdict('"rests on the contracting parties as long as the treaty is in force"', PDF), "exact")
check("a word broken over the page break", verdict('"has not been denounced by any of them"', PDF), "exact")
r = one('"as long as the treaty is in force"', PDF)
check("the lines it skipped are shown", "Lotus" in " ".join(r["notes"]), True)
check("and the source's words are the sentence", r["source_text"], "as long as the treaty is in force")
check("[s. N] markers with a running head", verdict("«loven gjelder for alle som arbeider»",
      "[s. 33]\n2016-2017 Prop. 154 L 33\nEn lov\nloven gjelder for alle\n\n[s. 34]\n34 Prop. 154 L 2016-2017\nsom arbeider her\n"), "exact")
check("nbno's page lines", one("«loven gjelder for alle»", "=== printed p. 27 (canvas x_0027, page_0001.jpg) ===\nHer: loven gjelder\n"
      "=== printed p. 28 (canvas x_0028, page_0002.jpg) ===\nfor alle.")["pages"], ["p. 27"])
check("a copied passage whose line end became a space", verdict('"jurisdiction is"', "In this sense juris- diction is certain", True), "exact")
check("but a hanging hyphen stays", verdict("«inn- og utland»", "både i inn- og utland, og", True), "exact")

print("must be caught")
NOTE6 = "Lagmannsretten bemerker: Rammeavtalen er en særegen tariffavtale som regulerer forholdet mellom partene."
for name, cell, source, want in [
    ("a changed word", "«Rammeavtalen er en spesiell tariffavtale»", NOTE6, [("spesiell", "særegen")]),
    ("a dropped word", '"jurisdiction is territorial"', LOTUS, [("", "certainly")]),
    ("an added word", '"jurisdiction is most certainly territorial"', LOTUS, [("most", "")]),
    ("a lost comma", "«avtalen, og loven, gjelder»", "at avtalen og loven, gjelder her", [("avtalen,", "avtalen")]),
    ("a changed capital", '"Jurisdiction is certainly territorial"', LOTUS, [("Jurisdiction", "jurisdiction")]),
    ("a changed letter", '"jurisdiction is certainly territorial it cannot be excercised by"', LOTUS.replace("territorial;", "territorial"),
     [("excercised", "exercised")]),
    ("half a word", "«rimelig»", "Avtalen var åpenbart urimelig etter loven.", [("rimelig", "urimelig")]),
    ("a word cut at its end", "«har plikt»", "at de har pliktet å følge", [("plikt", "pliktet")]),
    ("a difference after an ellipsis", '"it may not exercise its power […] in the lands of another State"', LOTUS, [("lands", "territory")]),
    ("a dash for a hyphen", "«a wide–ranging power»", "it has a wide-ranging power here", [("wide–ranging", "wide-ranging")]),
    ("a changed number", "«within 30 days of notice»", "must be done within 20 days of notice", [("30", "20")]),
    ("a changed word before a hanging hyphen", "«en spesiell avtale om lønns- og arbeidsvilkår»", "er en særegen avtale om lønns-\nog arbeidsvilkår der",
     [("spesiell", "særegen")]),
    ("not: a dropped negation", '"it may exercise its power in any form"', LOTUS, [("", "not")]),
]:
    r = one(cell, source)
    check(name, (r["verdict"], diffs(cell, source)), ("differs", want))
check("an error in a sentence over a page break", verdict('"as long as the treaty is not in force and has"', PDF), "differs")
check("a quotation that is not there", verdict('"the principle of sovereign equality of all members"', LOTUS), "not found")
check("one word that is not there", verdict("«suverenitet»", LOTUS), "not found")
check("parts in the wrong order", verdict('"jurisdiction is certainly territorial ... it may not exercise its power"', LOTUS), "differs")
check("the wrong letter in brackets is not half a word", verdict('"[p]owerful"', "he was a flowerful man"), "differs")
check("other marks inside", verdict("«the «effective control» test»", "that the “effective control” test applied"), "marks")
check("the worst quotation decides", verdict("«certainly territorial» | «permissive norm»", LOTUS), "differs")
check("a sentence left out at a page break is not a running head",
      verdict('"the first line ends here the second page goes on"', "xx the first line ends here\nwithout any doubt at all\n\fthe second page goes on\n"), "differs")
check("a line skipped inside a page", verdict('"the first line the third line"', "the first line\n12 a second one\nthe third line"), "differs")

check("a space inside a word that is not elsewhere", verdict("«på iallfall to»", "det er på i all fall to steder"), "differs")
check("a long running head", verdict("«hevdet at loven gjelder alle voldslovbrudd»", "[s. 61]\nhevdet at loven gjelder alle voldslov -\n\n[s. 62]\n62\n"
      "Prop. 154 L\n2016–2017\nEndringer i straffeloven og straffeprosessloven mv. (skyldevne, samfunnsvern og sakkyndighet)\nbrudd som er"), "exact")
long = " ".join("ord%d" % i for i in range(40))
check("a repetition far from the longest common run", verdict("«a b c d e f " + long + "»", long + " x y"), "differs")

print("emphasis")
MARKED = "The Court held that it was *certainly* territorial and **not** universal.\n*The whole sentence is in italics here.*"
check("the same italics", verdict('"it was *certainly* territorial"', MARKED), "exact")
check("lost italics", verdict('"it was certainly territorial"', MARKED), "emphasis")
check("the source's are shown", one('"it was certainly territorial"', MARKED)["source_text"], "it was *certainly* territorial")
check("italics on another word", verdict('"it was certainly *territorial*"', MARKED), "emphasis")
check("bold", verdict('"**not** universal"', MARKED), "exact")
check("part of an italic sentence", verdict('"*sentence is in italics*"', MARKED), "exact")
r = one('"it was *certainly* territorial"', "it was certainly territorial")
check("a source without emphasis: wording only, and said so", (r["verdict"], "no emphasis" in " ".join(r["notes"])), ("exact", True))

print("where it stands")
r = one('"the words"', "Side 3\n(76) other\n(77) here are the words\nSide 4\nmore of the words")
check("both pages", r["pages"], ["p. 3", "p. 4"])
check("the paragraph before", r["paragraph"], "77")
check("a rule with a dotted number", one('"the words"', "59. A rule\n60.5 Another rule\n60.6.a Here are the words")["paragraph"], "60.6.a")
check("a sum is no rule", one('"the words"', "7. The case\n1.5 million and here are the words")["paragraph"], "7")
check("numbers that begin again", one('"the words"', "99. One\n100. Two\n1. The judiciary\nhere are the words")["paragraph"], "1, in a list, under a heading or in a separate opinion after 100")
NOTES = ("1998. The panel met in the harbour town and\nheard the first cross-\n\n[fn continued] of the hearing.\n[fn 7] Statement, p. 4.\n[fn 8] Statement,"
         " paras 5-6, and the many pages that follow it in the bundle.\n12\nCase No.: X-1\fexamination of the pilot.[fn 9] It then rose for the day and\n"
         "went on\n\n[fn 9] Log, p. 2.\n2002. A year in a note.\n13\nCase No.: X-1\fwith the engineer in the morning.\n")
n = one('"heard the first cross-examination of the pilot"', NOTES)
check("a broken word over a page with footnotes", n["verdict"], "exact")
n = one('"rose for the day and went on with the engineer"', NOTES)
check("footnotes at the foot of a page", (n["verdict"], n["paragraph"]), ("exact", "1998"))
check("a web page's notes hide no paragraph", one('"the words"', "8. One\n\n[fn 1] A note\n9. Two\nhere are the words")["paragraph"], "9")
check("other marks inside, over a page break", one("«and 'went on' with the engineer»", NOTES.replace("went on\n", "\"went on\"\n"))["verdict"], "marks")
check("words left out above them", one('"rose for the day with the engineer in the morning"', NOTES)["verdict"], "differs")
check("a note's own words", (lambda r: (r["verdict"], r["paragraph"]))(one('"the many pages that follow it"', NOTES)), ("exact", ""))
check("numbers at the foot of every page", one('"the words"', "\n".join("%d Case No.: X\n%d. Text\n%d. More" % (n, 2 * n - 1, 2 * n) for n in range(1, 40)) + "\nhere are the words")["paragraph"], "78")
GOES = "7. The pilot must keep a de facto watch on the bridge at every hour (viz. day and night); alternatively, the owner may appoint a mate. New one."
n = one('"The pilot must keep a de facto watch on the bridge at every hour"', GOES)
check("how the sentence goes on: not past a final bracket", one('"one two three four five six seven eight"', "one two three four five six seven eight (see Judgment 3912, under 15).\n\n5\n\n7. The next one says something else.")["notes"][-1],
      "the source's sentence goes on: «(see Judgment 3912, under 15).»")
check("how the sentence goes on, past a semicolon and an abbreviation", n["notes"][-1], "the source's sentence goes on: «(viz. day and night); alternatively, the owner may appoint a mate.»")
check("words that are often in italics", any("«de facto» is often in italics" in x for x in n["notes"]), True)
TWICE = "7.48 The rule draws a line between the towns where the same trade is done, or hides a toll. More.\n7.49 It draws a line between the towns where the same trade is done and so falls outside the rule. More."
check("how it goes on at each of several places", [x for x in one('"a line between the towns where the same trade is done"', TWICE)["notes"] if "goes on" in x], [
    "the source's sentence goes on at another place (last paragraph number before it: 7.48): «or hides a toll.»",
    "the source's sentence goes on at another place (last paragraph number before it: 7.49): «and so falls outside the rule.»"])
LEFT = "7. In cases where relevant scientific evidence is insufficient, a Member may act."
n = one('"where scientific evidence is insufficient"', LEFT)
check("a word left out after the first one", (qc.describe(n), n["source_text"]), ("differs: the source also has «relevant» (after «where»)", "where relevant scientific evidence is insufficient"))
n = one('"scientific evidence is, a Member"', LEFT)
check("and before the last ones", (n["differences"][0]["quotation"], n["source_text"][-8:]), ("is,", "a Member"))
check("nothing to say about a whole sentence", one('"alternatively, the owner may appoint a mate"', GOES)["notes"], [])
check("a date at the start of a line is no paragraph", one('"the words"', "22. juli-saken and here are the words")["paragraph"], "")
check("nor does it hide the paragraph", one('"the words"', "7. The case\n22. juli 2011 here are the words")["paragraph"], "7")
BARE = "\n".join("%d The Court notes this" % n for n in range(1, 53)) + "\n53 Therefore, it is so\n1. The following\n53 and 54,\n8 November here are the words\n54 Next"
check("numbers without a full stop (EFTA Court)", one('"the words"', BARE)["paragraph"], "53")
check("a few such numbers are chapters", one('"the words"', "1 Introduction\n2 Background\nhere are the words")["paragraph"], "")
check("that they occur twice", "the words occur 2 times" in r["notes"], True)
r = one('"it […] of a permissive rule"', "it is so. " + "x" * 2000 + " of a permissive rule")
check("a long omission is told", any("leaves out" in n for n in r["notes"]), True)
check("what an insertion replaced is told", any("stands for «certainly»" in n for n in one('"jurisdiction is [clearly] territorial"', LOTUS)["notes"]), True)
check("the source's words around an insertion", one('"[J]urisdiction is certainly"', LOTUS)["source_text"], "jurisdiction is certainly")
check("and around an ellipsis", one('"jurisdiction is […] a permissive rule"', LOTUS)["source_text"], "jurisdiction is […] a permissive rule")

print("receipts (the same cases as in tests/lovdata-pro/test_browser.js)")
data = json.loads((HERE / "receipts.json").read_text(encoding="utf-8"))
doc = qc.Text(data["document"], source=True)
for row in data["quotes"]:
    q = qc.quotations(row["quote"])[0]
    check("%.50s: script and helper agree" % row["quote"], qc.compare(q, doc)["verdict"] == "exact", bool(row["receipt"]))
    if row["receipt"]:
        got = qc.read_receipt(row["receipt"], q)
        check("... and the receipt is read", got and got["verdict"], "exact")
good = data["quotes"][0]
check("a receipt fits no other quotation", qc.read_receipt(good["receipt"], qc.quotations("«Rammeavtalen er en spesiell tariffavtale»")[0]), None)
check("nor another document", qc.read_receipt(good["receipt"].replace("oppdiktet-1", "oppdiktet-2"), qc.quotations(good["quote"])[0]), None)

print("in the worklist")
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    book = tmp / "Kildesjekk_New.xlsx"
    WRONG, RIGHT = "«Rammeavtalen er en spesiell tariffavtale»", "«Rammeavtalen er en særegen tariffavtale»"
    worklist.init(str(book), [
        {"key": "6", "reference": "LB-2014-76577", "quoted": WRONG},
        {"key": "7", "reference": "A", "quoted": RIGHT},
        {"key": "8", "reference": "B", "quoted": RIGHT + " | «regulerer forholdet»"},
        {"key": "9", "reference": "C", "quoted": RIGHT},
        {"key": "10", "reference": "D"},
        {"key": "11", "reference": "E", "quoted": good["quote"]},
        {"key": "12", "reference": "F", "quoted": RIGHT}], "New.docx")
    source = tmp / "source.txt"
    source.write_text("Side 4\n" + NOTE6 + "\n", encoding="utf-8")
    green = {"checked": "yes", "discrepancy": "no", "source": "Z"}
    red = {"checked": "yes", "discrepancy": "yes", "type": "Quotation not verbatim", "severity": "high", "description": "d", "source": "Z"}
    said = []

    def put(key, **more):
        said.clear()
        done, refused = worklist.update(str(book), [dict(more, key=key)], said.append)
        return refused[0] if refused else "saved"

    def row(key):
        sheet = load_workbook(book).worksheets[0]
        head = [c.value for c in sheet[1]]
        return next(dict(zip(head, (c.value or "" for c in r))) for r in sheet.iter_rows(min_row=2) if r[0].value == key)

    check("the new columns stand beside the quotation", [c.value for c in load_workbook(book).worksheets[0][1]][3:6],
          ["quoted text", "source's words", "quotation check"])
    check("no evidence: refused", "needs the source's words" in put("7", **green), True)
    message = put("6", text_file=str(source), **green)
    check("note 6 cannot be green, and the difference is shown", "spesiell" in message and "særegen" in message, True)
    check("the refused row is untouched", row("6")["checked"], "no")
    check("nor with a copied passage", "særegen" in put("6", found=NOTE6, **green), True)
    check("note 6 as a discrepancy", put("6", text_file=str(source), **red), "saved")
    check("with the source's words", row("6")["source's words"], "Rammeavtalen er en særegen tariffavtale")
    check("and the difference", "spesiell" in row("6")["quotation check"], True)
    check("a right quotation from a file", put("7", text_file=str(source), **green), "saved")
    check("says where", row("7")["quotation check"], "source file (source.txt, p. 4): exact")
    check("the quotation pasted back as the source", "only the quotation itself" in put("9", found=RIGHT, **green), True)
    check("a passage with words around it", put("9", found=NOTE6, **green), "saved")
    check("one of two quotations missing", "quotation 2" in put("8", found="at Rammeavtalen er en særegen tariffavtale som er god", **green), True)
    check("each from its own passage", put("8", found=["at Rammeavtalen er en særegen tariffavtale som er god", "den regulerer forholdet mellom partene"], **green), "saved")
    check("a receipt", put("11", receipt=good["receipt"], **green), "saved")
    check("names the document and the page", row("11")["quotation check"], "Lovdata Pro tab (LBSIV/avgjorelse/oppdiktet-1, p. 11): exact")
    check("a receipt for other words", "no receipt fits" in put("6", receipt=good["receipt"], **green), True)
    check("an explained difference", put("6", text_file=str(source), explained="OCR error (seen on the page)", **green), "saved")
    check("stays visible", "spesiell" in row("6")["quotation check"] and "explained: OCR error [seen" in row("6")["quotation check"], True)
    check("a quotation that is not there cannot be explained away", "not found" in put("7", found="noe helt annet står på denne siden her", explained="x", **green), True)
    check("an image, with the words read", put("12", by_eye="page image, nb.no", found=NOTE6, **green), "saved")
    check("is recorded as one", row("12")["quotation check"], "image (page image, nb.no): exact")
    check("an image read with a difference is refused", "særegen" in put("6", by_eye="page image", found=NOTE6, **green), True)
    check("by eye alone", put("12", by_eye="a formula", **green), "saved")
    check("a missing file", "cannot read" in put("7", text_file=str(tmp / "none.txt"), **green), True)
    (tmp / "a.pdf").write_bytes(b"%PDF-1.7 x")
    check("a PDF is not text", "not a text file" in put("7", text_file=str(tmp / "a.pdf"), **green), True)
    check("a row without a quotation needs nothing", put("10", **green), "saved")
    check("evidence there is mentioned, not an error", (put("10", found="x", **green), len(said)), ("saved", 1))
    put("12", **dict(red, type="Claim not supported"))
    check("another discrepancy without a comparison is saved and says so", row("12")["quotation check"], "not compared")
    put("7", text_file=str(source), **red)
    check("not verbatim, but it is: a note", any("finds no difference" in s for s in said), True)
    put("7", text_file=str(source), **green)
    report, _ = worklist.validate(str(book), final=True)
    check("well formed", report.violations, [])
    check("finish", worklist.main(["finish", str(book)]), 0)
    meta = {r[0]: r[1] for r in load_workbook(book)["Metadata"].iter_rows(values_only=True)}
    check("counts the ways", {k: v for k, v in meta.items() if k.startswith("Quotations")},
          {"Quotations": 7, "Quotations, in a source file": 2, "Quotations, in the Lovdata Pro tab": 1,
           "Quotations, with a copied passage": 3, "Quotations, not compared": 1, "Quotations, with a difference explained": 1})
    put("12", checked="source unavailable", description="d")
    check("a new result clears the old comparison", (row("12")["quotation check"], row("12")["source's words"]), ("", ""))
    check("and the statistics", any(str(r[0]).startswith("Quotations") for r in load_workbook(book)["Metadata"].iter_rows(values_only=True)), False)
    book2 = load_workbook(book)
    sheet = book2.worksheets[0]
    sheet.cell(row=3, column=6).value = None
    book2.save(book)
    check("an emptied check is a violation", [v["rule"] for v in worklist.validate(str(book))[0].violations], ["comparison"])
    check("the command line takes the same", worklist.main(["update", str(book), "7", "--checked", "yes", "--discrepancy", "no", "--source", "Z",
                                                            "--text-file", str(source)]), 0)

    print("a worklist from before 1.20.0")
    old = tmp / "Kildesjekk_Old.xlsx"
    b = Workbook()
    s = b.active
    s.append([worklist.COLUMNS[c][0] for c in worklist.COLUMNS])
    s.append(["1", "yes", "A", "«x y z»", "no", "", "", "", "Z"])
    s.append(["2", "no", "B", RIGHT, "", "", "", "", ""])
    for c in s[2]:
        c.fill = PatternFill(fill_type="solid", start_color="C6EFCE")
    m = b.create_sheet("Metadata")
    for r in [("Document name", "Old.docx"), ("Date of source check", "2026-12-01"), ("Total references identified", 2),
              ("Footnote references", 2), ("Main-text references", 0)]:
        m.append(r)
    b.save(old)
    check("still validates", worklist.validate(str(old))[0].violations, [])
    check("a row can be filled in", worklist.update(str(old), [dict(green, key="2", text_file=str(source))]), (["2"], []))
    report, rows = worklist.validate(str(old), final=True)
    check("the file stays well formed", report.violations, [])
    check("the old row says it was not recorded", rows[0]["values"]["comparison"], worklist.EARLIER)
    check("and it can be finished", worklist.main(["finish", str(old)]), 0)

print("a near match in several places")
TWICE = "\f7. It was of such gravity as to give the detention an arbitrary character (category III).\n" + "8. The Government did not reply to the letter.\n" * 30 + "\f13. It was of such gravity as to give the detention an arbitrary character."
got = one("«of such gravity as to give the detention an unlawful character»", TWICE)
check("it differs", got["verdict"], "differs")
check("both places are named", [p in " ".join(got["pages"] + got["notes"]) for p in ("PDF page 2", "PDF page 3")], [True, True])
got = one("«of such gravity as to give the detention an unlawful character»", TWICE[:TWICE.rindex("\f")])
check("one place, no note", got["notes"], [])

print()
if failures:
    print("%d failing check(s): %s" % (len(failures), ", ".join(failures)))
    sys.exit(1)
print("all checks passed")
