#!/usr/bin/env python3
"""Offline tests for kildesjekk's word_manuscript.py, on a small .docx built here.

Run with `python tests/kildesjekk/test_word_manuscript.py`.
"""

import json
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "kildesjekk" / "skills" / "kildesjekk" / "scripts"))

import word_manuscript as manuscript  # noqa: E402

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
failures = []


def check(name, got, want):
    ok = got == want
    print(("  ok    " if ok else "  FAIL  ") + name)
    if not ok:
        print("        got  %r\n        want %r" % (got, want))
        failures.append(name)


def t(text, props=""):
    return '<w:r><w:rPr>%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % (props, escape(text))


def p(*runs, style="", props="", marks=""):
    style = '<w:pStyle w:val="%s"/>' % style if style else ""
    start = '<w:bookmarkStart w:id="%s" w:name="%s"/>' % (marks, marks) if marks else ""
    end = '<w:bookmarkEnd w:id="%s"/>' % marks if marks else ""
    return "<w:p><w:pPr>%s%s</w:pPr>%s%s%s</w:p>" % (style, props, start, "".join(runs), end)


def fn(i):
    return '<w:r><w:footnoteReference w:id="%d"/></w:r>' % i


def field(instr, shown):
    """The instruction split over two runs, as Word often does."""
    half = len(instr) // 2
    char = '<w:r><w:fldChar w:fldCharType="%s"/></w:r>'
    return (char % "begin" + "".join("<w:r><w:instrText>%s</w:instrText></w:r>" % escape(x)
                                     for x in (instr[:half], instr[half:]))
            + char % "separate" + t(shown) + char % "end")


def level(i, fmt, text, style="", extra=""):
    link = '<w:pStyle w:val="%s"/>' % style if style else ""
    return ('<w:lvl w:ilvl="%d"><w:start w:val="1"/><w:numFmt w:val="%s"/>%s%s<w:lvlText w:val="%s"/></w:lvl>'
            % (i, fmt, link, extra, text))


STYLES = """<w:styles %s>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Overskrift1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>
 <w:pPr><w:numPr><w:numId w:val="1"/></w:numPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Overskrift2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>
 <w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr><w:outlineLvl w:val="1"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Sitat"><w:name w:val="Quote"/><w:rPr><w:i/></w:rPr></w:style>
<w:style w:type="character" w:styleId="Utheving"><w:name w:val="Emphasis"/><w:rPr><w:i/></w:rPr></w:style>
</w:styles>""" % NS

NUMBERING = "<w:numbering %s>" % NS + (
    '<w:abstractNum w:abstractNumId="0">' + level(0, "decimal", "%1.", "Overskrift1")
    + level(1, "decimal", "%1.%2.", "Overskrift2") + "</w:abstractNum>"
    '<w:abstractNum w:abstractNumId="1">' + level(0, "lowerLetter", "(%1)") + "</w:abstractNum>"
    '<w:abstractNum w:abstractNumId="2">' + level(0, "bullet", "o") + "</w:abstractNum>"
    '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
    '<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
    '<w:num w:numId="3"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/>'
    '</w:lvlOverride></w:num><w:num w:numId="4"><w:abstractNumId w:val="2"/></w:num></w:numbering>')


def item(num):
    return '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="%d"/></w:numPr>' % num


ZOTERO = " ADDIN ZOTERO_ITEM CSL_CITATION " + json.dumps({"citationItems": [
    {"uris": ["http://zotero.org/users/1/items/ABCD2345"], "locator": "32", "label": "page",
     "itemData": {"title": "Kilder", "author": [{"family": "Ås"}], "issued": {"date-parts": [["2019"]]}}},
    {"uris": ["http://zotero.org/groups/77/items/WXYZ2345"], "itemData": {"title": "Bok"}}]}) + " "

BODY = "".join([
    p(t("Innledning"), fn(7), style="Overskrift1", marks="intro"),
    p(t("Retten sier «in "), t("good", "<w:i/>"), t(" faith», og "), t("mer", '<w:rStyle w:val="Utheving"/>'),
      t(" 10"), t("2", '<w:vertAlign w:val="superscript"/>'), t(".\xa0"),
      "<w:del>" + "<w:r><w:delText>slettet</w:delText></w:r>" + fn(9) + "</w:del>",
      "<w:ins>" + t("Nytt.") + "</w:ins>", fn(3)),
    p(t("Første del"), style="Overskrift2"),
    p(t("Sitatblokk uten anførselstegn"), style="Sitat"),
    p(t("ledd"), style="Sitat", props=item(2)),
    p(t("ledd to"), style="Sitat", props=item(2)),
    p(t("ny liste"), props=item(3)),
    p(t("kule"), props=item(4)),
    p(t("Andre del"), style="Overskrift2", marks="andre"),
    p(t("Se punkt "), field(" REF andre \\r \\h ", "1.2"), t(" og "), field(" REF intro \\r \\h ", "3"),
      t(" og "), field(" REF borte \\r \\h ", "9"), t(".")),
    "<w:tbl><w:tr><w:tc>" + p(t("celle")) + "</w:tc><w:tc>" + p(t("to"), fn(4)) + "</w:tc></w:tr></w:tbl>",
    p(t("Ny"), style="Overskrift1"),
    p(t("Et «ord» og «et sitat»."), fn(5)),
])


def note(i, *paras):
    return '<w:footnote w:id="%d">%s</w:footnote>' % (i, "".join(paras))


NOTES = "<w:footnotes %s>" % NS + '<w:footnote w:type="separator" w:id="0"><w:p/></w:footnote>' + "".join([
    note(3, p(t(" Se "), field(ZOTERO, "Ås (2019) s. 32; Bok"), t("."))),
    note(4, p(t("En.")), p(t("To."))),
    note(5, p(t("Se «Tittel»; WT/DS8; WT/DS10. DOI: x"))),
    note(7, p(t("Stjerne"))),
    note(9, p(t("slettet note"))),
]) + "</w:footnotes>"


def docx(path, body=BODY, notes=NOTES, settings=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", "<w:document %s><w:body>%s</w:body></w:document>" % (NS, body))
        z.writestr("word/footnotes.xml", notes)
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/numbering.xml", NUMBERING)
        z.writestr("word/settings.xml", "<w:settings %s>%s</w:settings>" % (NS, settings))


EXPECTED = """# 1. Innledning[fn 1]
[fn 1] Stjerne

Retten sier «in *good* faith», og *mer* 10\xb2. Nytt.[fn 2]
[fn 2] Se Ås (2019) s. 32; Bok.
zotero: ABCD2345 | Ås, Kilder (2019) | page 32
zotero: WXYZ2345 (group 77) | Bok

## 1.1. Første del

> Sitatblokk uten anførselstegn

> (a) ledd

> (b) ledd to

(a) ny liste

- kule

## 1.2. Andre del

Se punkt 1.2 og 3 og 9.
cross-reference: "1.2" -> 1.2. Andre del
cross-reference: "3" -> 1. Innledning[fn 1]  (DIFFERS: the printed number does not match the target's)
cross-reference: "9" -> TARGET MISSING in the file

celle | to[fn 3]
[fn 3] En.
To.

# 2. Ny

Et «ord» og «et sitat».[fn 4]
[fn 4] Se «Tittel»; WT/DS8; WT/DS10. DOI: x
"""

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "Artikkel.docx"
    docx(path)
    ms = manuscript.Manuscript(path)
    print("text")
    for got, want in zip(ms.text().split("\n"), EXPECTED.split("\n")):
        if got != want:
            check("line", got, want)
    check("the whole text", ms.text(), EXPECTED)
    check("tracked changes are reported; a deleted note is simply gone",
          ["tracked" in " ".join(ms.warnings), "no marker" in " ".join(ms.warnings)], [True, False])

    print("quotes")
    got = [(where, kind, text, label, rel) for _, where, kind, text, label, rel in ms.quotes()]
    check("every passage, with the note that follows", got, [
        ("text", "marks", "«in *good* faith»", "fn 2", "later in the paragraph"),
        ("text", "block", "Sitatblokk uten anførselstegn", None, "none in it; the note before it is fn 2"),
        ("text", "block", "(a) ledd", None, "none in it; the note before it is fn 2"),
        ("text", "block", "(b) ledd to", None, "none in it; the note before it is fn 2"),
        ("text", "marks", "«ord»", "fn 4", "later in the paragraph"),
        ("text", "marks", "«et sitat»", "fn 4", "directly after"),
        ("fn 4", "marks", "«Tittel»", None, "none after it in the paragraph"),
    ])
    check("nested and unclosed quotation marks", manuscript.quoted_spans('«a «b» c» "d" «e'),
          [(0, 9, True), (10, 13, True), (14, 16, False)])

    print("notes that restart in each section")
    sect = "<w:sectPr/>"
    two = p(t("En"), fn(3), props=sect) + p(t("To"), fn(4)) + sect
    docx(path, two, settings='<w:footnotePr><w:numRestart w:val="eachSect"/></w:footnotePr>')
    ms = manuscript.Manuscript(path)
    check("the repeated number is told apart", list(ms.notes), ["fn 1.1", "fn 2.1"])
    check("and reported", any("begin again" in w for w in ms.warnings), True)
    ref = p(t("Se note "), field(" NOTEREF n2 \\h ", "1"), t(" og "), field(" NOTEREF n2 \\f \\h ", "\u2077"))
    docx(path, p(t("En"), fn(3), props=sect) + p(t("Kapittel"), style="Overskrift1") + p(t("To"), fn(4), marks="n2") + ref + sect,
         settings='<w:footnotePr><w:numRestart w:val="eachSect"/></w:footnotePr>')
    ms = manuscript.Manuscript(path)
    check("a right reference to a restarted number, and a stale raised one", ms.annotations(ms.blocks[3]),
          ['cross-reference: "1" -> note 2.1', 'cross-reference: "\u2077" -> note 2.1  (DIFFERS: the printed number does not match the target\'s)'])
    check("the part is named by its heading", any("Kapittel" in w for w in ms.warnings), True)

    print("audit of 25 December 2026")
    q = lambda s: [s[a:b] for a, b, c in manuscript.quoted_spans(s) if c]
    check("single, Swedish and reversed marks",
          [q("the \u2018good faith\u2019 rule"), q("\u2018the State\u2019s duty\u2019 is"), q("\u201dgod tro\u201d er"), q("\xbbgod tro\xab er"),
           q("\u201ca \u2018b\u2019 c\u201d"), q("\u2018a \u201cb\u201d c\u2019"), q("the State\u2019s duty and the States\u2019 duty")],
          [["\u2018good faith\u2019"], ["\u2018the State\u2019s duty\u2019"], ["\u201dgod tro\u201d"], ["\xbbgod tro\xab"],
           ["\u201ca \u2018b\u2019 c\u201d"], ["\u2018a \u201cb\u201d c\u2019"], []])
    gone = "<w:rPr><w:del/></w:rPr>"
    dele = "<w:del><w:r><w:delText>Slettet</w:delText></w:r></w:del>"
    docx(path, p(t("Innledning"), style="Overskrift1") + p(dele, style="Overskrift1", props=gone)
         + p(t("Dr\xf8ftelse Artikkel 31"), style="Overskrift1", marks="dr")
         + p(t("Se kapittel "), field(" REF dr \\r \\h ", "2"), t(" om "), field(" REF dr \\h ", "Dr\xf8ftelse Artikkel 31"))
         + p(t("Et \xabsitat over "), props=gone) + p(t("skillet\xbb her."))
         + '<w:bookmarkStart w:id="77" w:name="mellom"/>' + p(t("Slutt"), style="Overskrift1") + '<w:bookmarkEnd w:id="77"/>'
         + p(t("Se "), field(" REF mellom \\r \\h ", "3")))
    ms = manuscript.Manuscript(path)
    check("a deleted heading takes no number", [b.line() for b in ms.blocks if b.heading],
          ["# 1. Innledning", "# 2. Dr\xf8ftelse Artikkel 31", "# 3. Slutt"])
    check("cross-references: number, heading text, bookmark between paragraphs",
          [a for b in ms.blocks for a in ms.annotations(b) if "DIFFERS" in a or "MISSING" in a], [])
    check("a quotation across a deleted paragraph mark", [x[3] for x in ms.quotes()], ["\xabsitat over skillet\xbb"])
    docx(path, two, settings='<w:footnotePr><w:numRestart w:val="eachSect"/></w:footnotePr>')

    print("the CLI")
    out = Path(tmp) / "out.md"
    check("text -o", manuscript.main(["text", str(path), "-o", str(out)]), 0)
    check("writes the file", out.read_text(encoding="utf-8").startswith("En[fn 1.1]"), True)
    check("quotes", manuscript.main(["quotes", str(path)]), 0)
    out.write_text("not a docx", encoding="utf-8")
    check("a file that is not a .docx", manuscript.main(["text", str(out)]), 2)

print()
if failures:
    print("%d failing check(s): %s" % (len(failures), ", ".join(failures)))
    sys.exit(1)
print("all checks passed")
