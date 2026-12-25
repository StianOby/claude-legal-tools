#!/usr/bin/env python3
"""word_manuscript.py - read a Word manuscript (.docx) for a source check.

    python word_manuscript.py text   MANUSCRIPT.docx -o manuscript.md
    python word_manuscript.py quotes MANUSCRIPT.docx [-o quotes.txt]

`text` writes the manuscript as plain text: headings and lists with the
numbers Word draws, italics and bold as *...* and **...**, note markers as
[fn N] with the printed number ([fn 2.4]: note 4 of the second part, when the
numbers begin again in each part), and each note right below the paragraph that
carries its marker. Paragraphs set off from the text (block quotations) start
with "> ". Two kinds of hidden field are written out on lines of their own:

    zotero: KEY | creator, title (year) | pinpoint     a Zotero citation
    cross-reference: "2.3" -> 2.3. Heading             a Word cross-reference

`quotes` lists every passage in quotation marks, and every block quotation,
with its section and the note that follows it.

The script does not decide what is a reference and does not split notes into
references: that takes reading. Standard library only.
"""

import argparse
import copy
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import source_text as st

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
STRICT = b"http://purl.oclc.org/ooxml/wordprocessingml/main"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
SUPERSCRIPTS = str.maketrans("\u2070\xb9\xb2\xb3\u2074\u2075\u2076\u2077\u2078\u2079", "0123456789", "^")

# Content the reader does not see: deletions, the old place of moved text, and
# the fallback copy of a drawing.
HIDDEN = {W + "del", W + "moveFrom", MC + "Fallback"}
QUOTE_STYLE = re.compile(r"quot|sitat|citat", re.I)
NUMFMT = {"decimal": "1", "lowerLetter": "a", "upperLetter": "A", "lowerRoman": "i", "upperRoman": "I"}


class ManuscriptError(Exception):
    pass


def val(el, name="val", default=None):
    return default if el is None else el.get(W + name, default)


def is_on(el):
    """An on/off property: present means on, unless its value says otherwise."""
    return el is not None and val(el, default="true") not in ("0", "false", "off")


def number(n, fmt):
    if fmt == "none":
        return ""
    if fmt == "decimalZero":
        return "%02d" % n
    if fmt in ("lowerLetter", "upperLetter") and n > 0:   # Word: z, aa, bb
        return st.list_label((n - 1) % 26 + 1, NUMFMT[fmt]) * ((n - 1) // 26 + 1)
    return st.list_label(n, NUMFMT.get(fmt, "1"))


class Styles:
    def __init__(self, root):
        self.by_id, self.default = {}, None
        for s in [] if root is None else root.iter(W + "style"):
            self.by_id[val(s, "styleId")] = s
            if val(s, "type") == "paragraph" and val(s, "default") in ("1", "true"):
                self.default = val(s, "styleId")

    def chain(self, style_id):
        seen = set()
        while style_id in self.by_id and style_id not in seen:
            seen.add(style_id)
            style = self.by_id[style_id]
            yield style
            style_id = val(style.find(W + "basedOn"))

    def name(self, style_id):
        style = self.by_id.get(style_id)
        return "" if style is None else val(style.find(W + "name"), default="")

    def find(self, style_id, path):
        """The first match for a property, up the inheritance chain."""
        for style in self.chain(style_id):
            el = style.find(path)
            if el is not None:
                return el
        return None


class Numbering:
    """The numbers Word draws: one counter per abstract list and level."""

    def __init__(self, root, styles):
        self.levels, self.nums, self.counters, self.started = {}, {}, {}, set()
        if root is None:
            return
        links = {}
        for a in root.findall(W + "abstractNum"):
            aid = val(a, "abstractNumId")
            self.levels[aid] = {int(val(l, "ilvl")): l for l in a.findall(W + "lvl")}
            if a.find(W + "numStyleLink") is not None:
                links[aid] = val(a.find(W + "numStyleLink"))
        for n in root.findall(W + "num"):
            over = {int(val(o, "ilvl")): o for o in n.findall(W + "lvlOverride")}
            self.nums[val(n, "numId")] = (val(n.find(W + "abstractNumId")), over)
        for aid, style_id in links.items():     # a list defined by a list style
            target = self.nums.get(val(styles.find(style_id, W + "pPr/" + W + "numPr/" + W + "numId")))
            if target and not self.levels[aid]:
                self.levels[aid] = self.levels.get(target[0], {})

    def level_of_style(self, num_id, style_id):
        """The level a list ties to a paragraph style, if it ties one."""
        aid = self.nums.get(num_id, (None, None))[0]
        for i, lvl in self.levels.get(aid, {}).items():
            if val(lvl.find(W + "pStyle")) == style_id:
                return i
        return None

    def label(self, num_id, ilvl):
        """Advance the list and return the label drawn; "-" for a bullet."""
        if num_id not in self.nums:
            return ""
        aid, over = self.nums[num_id]
        levels = dict(self.levels.get(aid, {}))
        for i, o in over.items():
            if o.find(W + "lvl") is not None:
                levels[i] = o.find(W + "lvl")
        if ilvl not in levels:
            return ""

        def start(i):
            return int(val(levels[i].find(W + "start"), default="1")) if i in levels else 1

        count = self.counters.setdefault(aid, {})
        if num_id not in self.started:
            self.started.add(num_id)
            for i, o in over.items():
                if o.find(W + "startOverride") is not None:
                    count[i] = int(val(o.find(W + "startOverride"))) - 1
        count[ilvl] = count[ilvl] + 1 if ilvl in count else start(ilvl)
        for i in [i for i in count if i > ilvl]:
            restart = val(levels[i].find(W + "lvlRestart")) if i in levels else None
            if restart is None or (restart != "0" and ilvl < int(restart)):
                del count[i]
        for i in range(ilvl):
            count.setdefault(i, start(i))

        fmt = val(levels[ilvl].find(W + "numFmt"), default="decimal")
        if fmt == "bullet":
            return "-"
        legal = is_on(levels[ilvl].find(W + "isLgl"))

        def one(m):
            i = int(m.group(1)) - 1
            f = val(levels[i].find(W + "numFmt"), default="decimal") if i in levels else "decimal"
            return number(count.get(i, start(i)), "decimal" if legal and f != "none" else f)

        return re.sub(r"%([1-9])", one, val(levels[ilvl].find(W + "lvlText"), default="") or "")


class Block:
    """A paragraph or table row, with what hangs on it."""

    def __init__(self):
        self.text = ""
        self.label = ""          # the list or heading number
        self.heading = 0         # heading level, 0 for body text
        self.quote = False       # set off from the text
        self.notes = []          # labels of the notes whose markers it carries
        self.zotero = []
        self.xrefs = []          # (shown text, bookmark name, is it to a note, does it show a number)

    def line(self):
        lead = "#" * self.heading + " " if self.heading else "> " if self.quote else ""
        body = (self.label + " " if self.label else "") + self.text
        return lead + body.replace("\n", "\n> " if self.quote else "\n")


class Note:
    def __init__(self, blocks):
        self.blocks = blocks

    @property
    def text(self):
        return "\n".join(b.line() for b in self.blocks if b.text)


def zotero_items(instr):
    """The citations inside a Zotero field, as (key, description) pairs."""
    start = instr.find("{")
    try:
        data = json.JSONDecoder().raw_decode(instr[start:])[0] if start >= 0 else {}
    except ValueError:
        return ["(unreadable Zotero field)"]
    out = []
    for item in data.get("citationItems", []):
        uris = item.get("uris") or item.get("uri") or []
        uris = [uris] if isinstance(uris, str) else uris
        m = next((m for m in (re.search(r"/(?:groups/([0-9]+)/)?items/([A-Z0-9]{8})$", u) for u in uris) if m), None)
        key = "(no key)" if not m else m.group(2) + (" (group %s)" % m.group(1) if m.group(1) else "")
        d = item.get("itemData") or {}
        people = d.get("author") or d.get("editor") or []
        names = ", ".join(p.get("family") or p.get("literal") or "" for p in people[:3])
        date = ((d.get("issued") or {}).get("date-parts") or [[""]])[0]
        what = "%s%s%s" % (names + ", " if names else "", re.sub(r"<[^>]+>", "", d.get("title") or "?"),
                           " (%s)" % date[0] if date and date[0] else "")
        pin = "%s %s" % (item.get("label") or "page", item["locator"]) if item.get("locator") else ""
        out.append((key + " | " + what + (" | " + pin if pin else "")).translate(st.SPACES))
    return out


class Manuscript:
    def __init__(self, path):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())

                def part(name):
                    name = "word/%s.xml" % name
                    if name not in names:
                        return None
                    return ET.fromstring(z.read(name).replace(STRICT, W[1:-1].encode()))

                doc = part("document")
                styles, numbering, settings = part("styles"), part("numbering"), part("settings")
                notes = {"fn": part("footnotes"), "en": part("endnotes")}
                comments = part("comments")
        except (OSError, zipfile.BadZipFile, ET.ParseError) as e:
            raise ManuscriptError("cannot read %s as a .docx file: %s" % (path, e))
        if doc is None:
            raise ManuscriptError("%s has no word/document.xml; is it a .docx file?" % path)

        self.styles = Styles(styles)
        self.numbering = Numbering(numbering, self.styles)
        self.warnings = []
        self.bookmarks = {}        # name -> (number, text) of the paragraph
        self.note_marks = {}       # name -> printed number of the note
        self.open_bookmarks = {}   # id -> name
        self.notes = {}            # label ("fn 12") -> Note, in order of appearance
        self.raw_notes = {}
        self.note_rules = {}
        self.printed = {}          # label -> the number as printed
        self.parts = {}            # Word section -> its place among those with notes
        self.last_heading = ""
        self.pending = []          # bookmarks between two paragraphs
        self.sections = list(doc.iter(W + "sectPr"))
        self.section = 0
        self.count = {}
        for kind, tag in (("fn", "footnote"), ("en", "endnote")):
            root = notes[kind]
            self.raw_notes[kind] = {} if root is None else {
                val(n, "id"): n for n in root.findall(W + tag) if val(n, "type", "normal") == "normal"}
            rule = None if settings is None else settings.find(W + tag + "Pr")
            self.note_rules[kind] = (tag, rule)
            self.count[kind] = None

        self.blocks = self.story(doc.find(W + "body"))

        for tag, what in ((W + "altChunk", "text inserted from another file"), (W + "subDoc", "a subdocument")):
            if next(doc.iter(tag), None) is not None:
                self.warnings.append("the manuscript has %s, which is NOT included here: ask the user for a file "
                                     "where it is part of the text" % what)
        if next(doc.iter(MATH + "oMath"), None) is not None:
            self.warnings.append("the manuscript has equations: only their characters are given here")
        if any(val(b, "name", "").startswith("ZOTERO_BREF") for b in doc.iter(W + "bookmarkStart")):
            self.warnings.append("the Zotero citations are stored as bookmarks, so their keys cannot be read from the file")
        if any(next(r.iter(W + t), None) is not None for r in (doc, notes["fn"], notes["en"]) if r is not None
               for t in ("ins", "del", "moveTo", "moveFrom")):
            self.warnings.append("the manuscript has tracked changes; the text is read as if all were accepted")
        if comments is not None and comments.find(W + "comment") is not None:
            self.warnings.append("the manuscript has %d comment(s), not included here"
                                 % len(comments.findall(W + "comment")))
        for kind, tag in (("fn", "footnoteReference"), ("en", "endnoteReference")):
            used = {val(r, "id") for r in doc.iter(W + tag)}
            lost = len(set(self.raw_notes[kind]) - used)
            if lost:
                self.warnings.append("%d note(s) in the file have no marker in the text and are left out" % lost)

    # -- notes --------------------------------------------------------------

    def note_rule(self, kind, name):
        """A note-numbering property: the section's own, else the document's."""
        tag, rule = self.note_rules[kind]
        if self.section < len(self.sections):
            el = self.sections[self.section].find(W + tag + "Pr/" + W + name)
            if el is not None:
                return val(el)
        return None if rule is None else val(rule.find(W + name))

    def add_note(self, kind, ref, custom):
        node = self.raw_notes[kind].get(val(ref, "id"))
        if node is None:
            return ""
        if custom:
            shown = custom
        else:
            start = int(self.note_rule(kind, "numStart") or 1)
            restart = self.note_rule(kind, "numRestart")
            last = self.count[kind]
            if last is None or (restart == "eachSect" and last[0] != self.section):
                n = start
            else:
                n = last[1] + 1
            self.count[kind] = (self.section, n)
            fmt = self.note_rule(kind, "numFmt") or ("decimal" if kind == "fn" else "lowerRoman")
            shown = number(n, fmt)
            if restart == "eachSect" and len(self.sections) > 1:
                # The number alone does not say which note: "2.4" is note 4 of
                # the second part that has notes.
                if self.section not in self.parts:
                    self.parts[self.section] = len(self.parts) + 1
                    self.warn("the note numbers begin again in each part: [%s %d.%s] is note %s of part %d, which begins "
                              "in or after the heading \"%s\". The printed number is the last one"
                              % (kind, len(self.parts), shown, shown, len(self.parts), self.last_heading or "(none)"))
                printed, shown = shown, "%d.%s" % (self.parts[self.section], shown)
                self.printed["%s %s" % (kind, shown)] = printed
            if restart == "eachPage":
                self.warn("the notes restart on every page, which a .docx file does not record: "
                          "the numbers here run on. Take the printed ones from a PDF")
        label = "%s %s" % (kind, shown)
        if label in self.notes:
            k = 2
            while "%s (%d)" % (label, k) in self.notes:
                k += 1
            label = "%s (%d)" % (label, k)
            if not custom:
                self.warn('note numbers repeat; the second note 1 is "1 (2)" and so on')
            self.printed[label] = shown
        self.notes[label] = None                    # keep the order of appearance
        self.notes[label] = Note(self.story(node))
        return label

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    # -- text ---------------------------------------------------------------

    def story(self, container):
        """The blocks of a body, note, cell or text box."""
        blocks, fields, held = [], [], []
        for el in self.children(container):
            if el.tag == W + "p":
                # A paragraph mark deleted with tracked changes: what is left
                # of the paragraph belongs to the next one, and an empty rest
                # takes no number.
                ppr = el.find(W + "pPr")
                mark = None if ppr is None else ppr.find(W + "rPr")
                if mark is not None and (mark.find(W + "del") is not None or mark.find(W + "moveFrom") is not None):
                    if has_content(el):
                        held += [c for c in el if c.tag != W + "pPr"]
                    continue
                if held:
                    el = copy.copy(el)
                    el[:] = [c for c in el if c.tag == W + "pPr"] + held + [c for c in el if c.tag != W + "pPr"]
                    held = []
                blocks.extend(self.paragraph(el, fields))
            elif el.tag == W + "tbl":
                blocks.extend(self.table(el))
        if held:
            last = ET.Element(W + "p")
            last.extend(held)
            blocks.extend(self.paragraph(last, fields))
        return blocks

    def children(self, container):
        for el in container:
            if el.tag in HIDDEN:
                continue
            if el.tag == W + "bookmarkStart":
                self.open_bookmarks[val(el, "id")] = val(el, "name")
                self.pending.append(val(el, "name"))
            elif el.tag == W + "bookmarkEnd":
                self.open_bookmarks.pop(val(el, "id"), None)
            elif el.tag in (W + "p", W + "tbl", W + "tr", W + "tc"):
                yield el
            elif el.tag not in (W + "sectPr", W + "tblPr", W + "trPr", W + "tcPr"):
                yield from self.children(el)         # w:sdt, w:ins, w:customXml ...

    def table(self, tbl):
        for tr in self.children(tbl):
            row, cells = Block(), []
            for tc in self.children(tr):
                inner = self.story(tc)
                cells.append(" ".join(b.line().replace("\n", " ") for b in inner if b.text))
                for b in inner:
                    row.notes += b.notes
                    row.zotero += b.zotero
                    row.xrefs += b.xrefs
            row.text = " | ".join(cells)
            yield row

    def paragraph(self, p, fields):
        block = Block()
        ppr = p.find(W + "pPr")
        style_id = val(ppr.find(W + "pStyle")) if ppr is not None and ppr.find(W + "pStyle") is not None \
            else self.styles.default

        def prop(path):
            el = None if ppr is None else ppr.find(path)
            return el if el is not None else self.styles.find(style_id, W + "pPr/" + path)

        names = [self.styles.name(val(s, "styleId")) for s in self.styles.chain(style_id)]
        toc = bool(re.match(r"toc \d", names[0] if names else "", re.I))
        outline = prop(W + "outlineLvl")
        named = next((int(m.group(1)) for m in (re.match(r"heading (\d)", n, re.I) for n in names) if m), 0)
        block.heading = int(val(outline)) + 1 if outline is not None and int(val(outline)) < 9 else \
            named if outline is None else 0

        num = prop(W + "numPr/" + W + "numId")
        num_id = val(num)
        if num_id and num_id != "0" and not toc:
            ilvl = None if ppr is None else ppr.find(W + "numPr/" + W + "ilvl")
            level = int(val(ilvl)) if ilvl is not None else self.numbering.level_of_style(num_id, style_id)
            if level is None:
                level = int(val(prop(W + "numPr/" + W + "ilvl"), default="0"))
            block.label = self.numbering.label(num_id, level)
        ind = prop(W + "ind")
        left = int(float(val(ind, "left") or val(ind, "start") or 0)) if ind is not None else 0
        hanging = int(float(val(ind, "hanging") or 0)) if ind is not None else 0
        block.quote = not block.heading and (any(QUOTE_STYLE.search(n) for n in names)
                                             or (not block.label and left >= 400 and hanging == 0))

        out, boxes, marks = [], [], self.pending
        self.pending = []
        self.inline(p, block, fields, out, boxes, marks)
        text = "".join(out).translate(st.SPACES)
        text = st.plain(text) if block.heading else st.finish(text)
        block.text = re.sub(r"[ \t]+", " ", text).strip()
        if block.heading and block.text:
            self.last_heading = (block.label + " " + st.plain(block.text)).strip()
        for name in marks:
            self.bookmarks.setdefault(name, (block.label, st.fold(block.text)[:80]))
        if ppr is not None and ppr.find(W + "sectPr") is not None:
            self.section += 1
        if toc:
            self.warn("the table of contents is left out")
            return boxes
        return [block] + boxes

    def emphasis(self, rpr):
        """Italic, bold and superscript as the run's own formatting or its
        character style sets them. What the paragraph style sets for the whole
        paragraph is layout, and is not marked."""
        style_id = val(rpr.find(W + "rStyle")) if rpr is not None else None

        def prop(tag):
            el = None if rpr is None else rpr.find(W + tag)
            return el if el is not None else self.styles.find(style_id, W + "rPr/" + W + tag)

        return is_on(prop("i")), is_on(prop("b")), val(prop("vertAlign")) == "superscript", is_on(prop("vanish"))

    def inline(self, node, block, fields, out, boxes, marks):
        for el in node:
            tag = el.tag
            if tag in HIDDEN or tag in (W + "pPr", W + "rPr"):
                continue
            if tag == W + "r":
                self.run(el, block, fields, out, boxes)
            elif tag == W + "bookmarkStart":
                name = val(el, "name")
                self.open_bookmarks[val(el, "id")] = name
                marks.append(name)
            elif tag == W + "bookmarkEnd":
                self.open_bookmarks.pop(val(el, "id"), None)
            elif tag == W + "fldSimple":
                field = {"instr": val(el, "instr", ""), "result": True, "at": len(out)}
                self.inline(el, block, fields, out, boxes, marks)
                self.field_done(field, block, out)
            elif tag == MATH + "t":
                out.append(el.text or "")
            else:                                    # hyperlink, ins, smartTag, sdt ...
                self.inline(el, block, fields, out, boxes, marks)

    def field_done(self, field, block, out):
        instr = field["instr"].strip()
        if "ZOTERO_ITEM" in instr:
            block.zotero += zotero_items(instr)
            return
        m = re.match(r"(REF|NOTEREF|PAGEREF)\s+(\S+)", instr)
        if m and m.group(1) != "PAGEREF":
            shown = st.plain("".join(out[field["at"]:])).translate(st.SPACES).strip()
            numbered = m.group(1) == "NOTEREF" or bool(re.search(r"\\[rnw]\b", instr))
            block.xrefs.append((shown, m.group(2), m.group(1) == "NOTEREF", numbered))

    def run(self, r, block, fields, out, boxes):
        italic, bold, sup, hidden = self.emphasis(r.find(W + "rPr"))
        text = []

        def flush():
            s = "".join(text)
            text.clear()
            if not s:
                return
            if sup:
                s = st.superscript(s)
            if bold:
                s = st.STRONG + s + st.STRONG_END
            if italic:
                s = st.EM + s + st.EM_END
            out.append(s)

        skip_text = False
        for el in self.run_parts(r):
            tag = el.tag
            if tag == W + "fldChar":
                flush()
                kind = val(el, "fldCharType")
                if kind == "begin":
                    fields.append({"instr": "", "result": False, "at": len(out)})
                elif kind == "separate" and fields:
                    fields[-1].update(result=True, at=len(out))
                elif kind == "end" and fields:
                    field = fields.pop()
                    field["at"] = min(field["at"], len(out))
                    self.field_done(field, block, out)
                continue
            if tag == W + "instrText":
                if fields:
                    fields[-1]["instr"] += el.text or ""
                continue
            if hidden or any(not f["result"] for f in fields):
                continue
            if tag == W + "t" and not skip_text:
                text.append("".join(" " if c in "\t\r\n" else c for c in el.text or ""))
            elif tag in (W + "tab", W + "ptab"):
                text.append(" ")
            elif tag in (W + "br", W + "cr"):
                if val(el, "type") in (None, "textWrapping"):
                    text.append("\n")
            elif tag == W + "noBreakHyphen":
                text.append(chr(0x2011))
            elif tag == W + "softHyphen":
                text.append(chr(0xAD))
            elif tag == W + "sym":
                text.append(self.symbol(el))
            elif tag in (W + "footnoteReference", W + "endnoteReference"):
                flush()
                custom = ""
                if val(el, "customMarkFollows") in ("1", "true", "on"):
                    custom = "".join(t.text or "" for t in r.iter(W + "t")).strip() or "*"
                    skip_text = True
                label = self.add_note("fn" if tag == W + "footnoteReference" else "en", el, custom)
                if label:
                    block.notes.append(label)
                    out.append("[%s]" % label)
                    for name in self.open_bookmarks.values():
                        self.note_marks[name] = label
            elif tag == W + "txbxContent":
                flush()
                boxes.extend(self.story(el))
        flush()

    def run_parts(self, r):
        """A run's content; a text box as one part, wherever it is nested."""
        for el in r:
            if el.tag in HIDDEN or el.tag == W + "rPr":
                continue
            if el.tag == W + "txbxContent" or el.tag.startswith(W) and el.tag not in (
                    W + "drawing", W + "pict", W + "object"):
                yield el
            else:
                yield from self.run_parts(el)

    def symbol(self, el):
        code = int(val(el, "char", "0"), 16)
        if 0xF000 <= code <= 0xF0FF:
            self.warn("a symbol from the font %s is shown as [symbol]" % val(el, "font", "?"))
            return "[symbol]"
        return chr(code)

    # -- output -------------------------------------------------------------

    def annotations(self, block):
        lines = ["zotero: " + z for z in block.zotero]
        for shown, name, to_note, numbered in block.xrefs:
            label, text = (self.note_marks.get(name), "") if to_note else self.bookmarks.get(name, (None, ""))
            if label is None:
                lines.append('cross-reference: "%s" -> TARGET MISSING in the file' % shown)
                continue
            target = "note %s" % label.split(" ", 1)[1] if to_note else (label + " " + text).strip()
            bare = (self.printed.get(label, label) if to_note else label).strip(" .()")
            shows = shown.translate(SUPERSCRIPTS).strip(" .()")
            # A reference that shows the heading's words has no number to compare
            stale = numbered and bare and re.search(r"\d", shows) and shows != bare
            lines.append('cross-reference: "%s" -> %s%s' % (
                shown, target, "  (DIFFERS: the printed number does not match the target's)" if stale else ""))
        return lines

    def text(self):
        out = []
        for block in self.blocks:
            if not block.text and not block.notes:
                continue
            out.append(block.line())
            out += self.annotations(block)
            for label in block.notes:
                note = self.notes[label]
                out.append("[%s] %s" % (label, note.text or "(empty note)"))
                for b in note.blocks:
                    out += self.annotations(b)
            out.append("")
        return "\n".join(out)

    def walk(self):
        """Every block with the section it is in: (section, where, block)."""
        section = "(before the first heading)"
        for block in self.blocks:
            if block.heading:
                section = block.line().lstrip("# ")
            yield section, "text", block
            for label in block.notes:
                for b in self.notes[label].blocks:
                    yield section, label, b

    def quotes(self):
        found = []
        previous = None
        for section, where, block in self.walk():
            if block.quote and block.text:
                label = block.notes[0] if block.notes else None
                relation = "directly after" if label and block.text.rstrip().endswith("[%s]" % block.notes[-1]) \
                    else "inside" if label else "none in it; the note before it is %s" % (previous or "-")
                found.append((section, where, "block", (block.label + " " + block.text).strip(), label, relation))
            else:
                for start, end, closed in quoted_spans(block.text):
                    rest = block.text[end:]
                    m = re.search(r"\[((?:fn|en) [^\]]+)\]", rest)
                    relation = "not closed in this paragraph" if not closed else "none after it in the paragraph" \
                        if not m else "directly after" if len(rest[:m.start()].strip(" .,;:)*")) == 0 \
                        else "later in the paragraph"
                    found.append((section, where, "marks", block.text[start:end], m.group(1) if m else None, relation))
            if where == "text" and block.notes:
                previous = block.notes[-1]
        return found


PAIRS = {"\xab": "\xbb", "“": "”", "„": "“”"}
OPENS = re.compile(r"(?:^|[\s(\[\u2013\u2014/*])$")   # what stands before an opening mark


def closing(text, i):
    """Where a passage opened by one of the marks that also close others
    ends: 'x' in English single marks, ”x” and »x« (or »x»). -1: it is no
    opening mark, or never closed."""
    c = text[i]
    if not OPENS.search(text[max(i - 1, 0):i]) or text[i + 1:i + 2].strip() == "":
        return -1
    if c == "\u2018":      # the first ’ that is no apostrophe ("the State’s")
        m = re.compile("\u2019(?![^\\W\\d_])").search(text, i + 1)
        return m.end() if m else -1
    if c == "\u201d":
        return text.find(c, i + 1) + 1 or -1
    ends = [x for x in (text.find("\xab", i + 1), text.find("\xbb", i + 1)) if x > 0]
    return min(ends) + 1 if ends else -1


def quoted_spans(text):
    """The outermost passages in quotation marks: (start, end, closed)."""
    spans, i = [], 0
    while i < len(text):
        c = text[i]
        if c == '"':
            end = text.find('"', i + 1)
            spans.append((i, end + 1 if end > 0 else len(text), end > 0))
            i = end + 1 if end > 0 else len(text)
            continue
        if c in "\u2018\u201d\xbb":
            end = closing(text, i)
            if end > 0:
                spans.append((i, end, True))
                i = end
                continue
        if c in PAIRS:
            depth, j = 1, i + 1
            while j < len(text) and depth:
                if text[j] in PAIRS[c]:
                    depth -= 1
                elif text[j] == c:
                    depth += 1
                j += 1
            spans.append((i, j, depth == 0))
            i = j
            continue
        i += 1
    return spans


def has_content(p):
    """Whether a paragraph shows anything once the tracked deletions are gone."""
    def shown(node):
        for el in node:
            if el.tag in HIDDEN or el.tag == W + "pPr":
                continue
            if el.tag in (W + "t", W + "sym", W + "fldChar", W + "footnoteReference", W + "endnoteReference",
                          W + "drawing", MATH + "t") or shown(el):
                return True
        return False
    return shown(p)


def summary(ms):
    zotero = sum(len(b.zotero) for _, _, b in ms.walk())
    xrefs = sum(len(b.xrefs) for _, _, b in ms.walk())
    quotes = ms.quotes()
    lines = ["%d headings, %d notes, %d Zotero citations, %d Word cross-references"
             % (sum(1 for b in ms.blocks if b.heading), len(ms.notes), zotero, xrefs),
             "%d quoted passages in the text (%d of them block quotations), %d in the notes: list them with `quotes`"
             % (sum(q[1] == "text" for q in quotes), sum(q[2] == "block" for q in quotes),
                sum(q[1] != "text" for q in quotes))]
    return lines + ["NOTE: " + w for w in ms.warnings]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("text", help="the manuscript as text, each note below its paragraph")
    t.add_argument("path")
    t.add_argument("-o", "--out", help="write the text here and print only a summary")
    q = sub.add_parser("quotes", help="every quoted passage, with its section and the note that follows")
    q.add_argument("path")
    q.add_argument("-o", "--out", help="write the list here and print only a summary")
    args = parser.parse_args(argv)
    try:
        ms = Manuscript(args.path)
    except ManuscriptError as e:
        print(e, file=sys.stderr)
        return 2
    if args.command == "quotes":
        lines = []
        for section, where, _, text, label, relation in ms.quotes():
            place = "sec. %s" % section if where == "text" else where
            note = ("%s, %s" % (label, relation) if label else relation) if where == "text" else "in the note itself"
            lines.append("%s | %s | %s" % (place, note, text.replace("\n", " / ")))
        if args.out:
            Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("wrote %s: %d passages" % (args.out, len(lines)))
        else:
            print("\n".join(lines))
        for w in ms.warnings:
            print("NOTE: " + w)
        return 0
    if args.out:
        Path(args.out).write_text(ms.text(), encoding="utf-8")
        print("wrote %s" % args.out)
        print("\n".join(summary(ms)))
    else:
        print(ms.text())
        print("\n".join(summary(ms)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:              # "| head"
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)
