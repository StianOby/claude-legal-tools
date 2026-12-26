"""Text from the HTML that the Council of Europe's HUDOC sites make from a
Word file (/app/conversion/docx/html/body).

Taken from hudoc.py, which keeps its own version because its browser helper
must give the same text. The difference is tables: here a row is a line, with
" | " between the cells. A row with only one filled cell is a frame around
ordinary text, and its paragraphs stay paragraphs.
"""

from __future__ import annotations

import re
from typing import Optional

from source_text import EM, EM_END, STRONG, STRONG_END, finish, superscript

_HTML_TOKEN = re.compile(r"<!--[\s\S]*?-->|<![^>]*>|<(/?)([A-Za-z][\w:.-]*)([^>]*?)(/?)>|([^<]+)", re.A)
_HTML_BLOCK = {"p", "div", "li", "tr", "td", "th", "table", "hr", "ol", "ul",
               "h1", "h2", "h3", "h4", "h5", "h6"}
_HTML_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'", "nbsp": chr(0xA0)}
# The text keeps the Court's characters, non-breaking hyphens and soft
# hyphens included. Whitespace collapses as in a browser, and non-breaking
# spaces become plain ones: see CLAUDE.md and docs/hudoc.md. Characters from
# Word's Symbol/Wingdings fonts, which arrive as private-use code points,
# become the glyph a reader sees; these are the ones judgments use for
# bullets and footnote marks.
_SYMBOL_CHARS = {0xF02A: "*", 0xF09F: "•", 0xF0A7: "▪", 0xF0B7: "•", 0xF0D8: "➢", 0xF0FC: "✓"}
_TEXT_FIXES = {0xA0: " ", 0x202F: " ", 0x09: " ", 0x0D: " ", **_SYMBOL_CHARS}

# Emphasis and superscript. HUDOC's Word converter sets them with classes
# from the page's <style> (".sA36B60A1 { font-family:Arial; font-style:italic }"),
# on spans and on whole paragraphs, and turns them off again inside
# ("font-style:normal"). Each element's style is its parent's, then the
# tag's own (<i>, <b>, <sup>), its classes in style-sheet order, and its
# style attribute. Text in italic/bold becomes *…*/**…** (source_text.finish);
# raised text that is not a footnote reference is written as superscript.
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
         "track", "wbr"}
_SUP, _SUP_END = chr(6), chr(7)
_CSS_RULE = re.compile(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", re.A)


def _css_props(decl: str) -> dict:
    """{"i", "b", "sup"}: the ones these CSS declarations set, True or False."""
    out = {}
    m = re.search(r"font-style\s*:\s*([A-Za-z]+)", decl, re.A)
    if m:
        out["i"] = m.group(1).lower() in ("italic", "oblique")
    m = re.search(r"font-weight\s*:\s*([A-Za-z0-9]+)", decl, re.A)
    if m:
        w = m.group(1).lower()
        out["b"] = w in ("bold", "bolder") or (w.isdigit() and int(w) >= 600)
    m = re.search(r"vertical-align\s*:\s*([A-Za-z-]+)", decl, re.A)
    if m:
        out["sup"] = m.group(1).lower() == "super"
    return out


def _css_classes(html: str) -> dict:
    """class name -> (position in the style sheet, props) for the page's <style>."""
    css = "".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", html, re.I | re.A))
    out: dict = {}
    for n, m in enumerate(_CSS_RULE.finditer(css)):
        props = _css_props(m.group(2))
        if props:
            out[m.group(1)] = (n, {**out.get(m.group(1), (0, {}))[1], **props})
    return out


def _element_style(tag: str, attrs: str, parent: tuple, classes: dict) -> tuple:
    style = {"i": parent[0], "b": parent[1], "sup": parent[2]}
    if tag in ("i", "em"):
        style["i"] = True
    elif tag in ("b", "strong"):
        style["b"] = True
    elif tag == "sup":
        style["sup"] = True
    for _, props in sorted((classes[c] for c in (_attr(attrs, "class") or "").split(" ") if c in classes),
                           key=lambda rule: rule[0]):
        style.update(props)
    style.update(_css_props(_attr(attrs, "style") or ""))
    return style["i"], style["b"], style["sup"]


def _styled(text: str, style: tuple) -> str:
    i, b, sup = style
    if sup:
        return _SUP + text + _SUP_END
    return (EM if i else "") + (STRONG if b else "") + text + (STRONG_END if b else "") + (EM_END if i else "")


def _resolve(s: str) -> str:
    """Superscripts written out, then emphasis markers (source_text.finish)."""
    s = s.replace(_SUP_END + _SUP, "")
    s = re.sub(_SUP + "([^" + _SUP_END + "]*)" + _SUP_END, lambda m: superscript(m.group(1)), s)
    return finish(s)


def _html_unescape(s: str) -> str:
    def one(m: re.Match) -> str:
        e = m.group(1)
        if e[0] == "#":
            return chr(int(e[2:], 16) if e[1] in "xX" else int(e[1:]))
        return _HTML_NAMED.get(e.lower(), m.group(0))
    return re.sub(r"&(#[xX][0-9a-fA-F]+|#\d+|[A-Za-z]+);", one, s, flags=re.A)


def _attr(attrs: str, name: str) -> Optional[str]:
    m = re.search(r"\b" + name + r'="([^"]*)"', attrs, re.A)
    return m.group(1) if m else None


def _list_label(n: int, kind: str) -> str:
    if kind in ("I", "i"):
        out = ""
        for value, numeral in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                               (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
            while n >= value:
                out += numeral
                n -= value
        return out if kind == "I" else out.lower()
    if kind in ("A", "a"):
        out = ""
        while n > 0:
            n, r = divmod(n - 1, 26)
            out = chr(ord(kind) + r) + out
        return out
    return str(n)


def _clean_block(s: str) -> str:
    lines = (re.sub(r" {2,}", " ", line).strip(" ") for line in _resolve(s.translate(_TEXT_FIXES)).split("\n"))
    return "\n".join(line for line in lines if line)


def html_to_text(html: str) -> str:
    """
    Plain text from the site's HTML rendition: one block per paragraph, blocks
    separated by a blank line, a line break inside a paragraph kept as a
    single newline. Numbers that the HTML leaves to the browser (headings in
    <ol start="2" type="I">) are written out. Nothing else is changed: the
    characters are the Court's, non-breaking hyphens included; only
    non-breaking spaces become plain ones (see _TEXT_FIXES).

    Footnotes are appended as a list under a "FOOTNOTES" heading, and each
    footnote reference in the body is marked [fn N], so citations that the
    Court puts in footnotes remain greppable. N is the label printed in the
    judgment ("12", or "*" for a Registry note), exactly as printed; where a
    label occurs twice, the markers and the notes pair up in order.
    """
    blocks: list[str] = []
    notes: dict[str, list[str]] = {}
    parts: list[str] = []
    lists: list[list] = []      # [kind, next number] per open <ol>/<ul>
    tables: list[dict] = []     # open tables: {"out": blocks and rows, "row": cells of the open row}
    divs = 0                    # <div> depth
    note: Optional[str] = None  # id of the footnote <div> we are in
    note_depth = 0
    skip = 0                    # inside <style>/<script>
    ref: Optional[str] = None   # id of the footnote link we are in
    ref_text: list[str] = []    # its printed label
    printed: dict[str, str] = {}  # footnote id -> its printed label
    classes = _css_classes(html)
    stack: list[tuple] = [("", False, False, False)]  # open elements: (tag, italic, bold, sup)

    def flush() -> None:
        text = _clean_block("".join(parts))
        parts.clear()
        if not text:
            return
        if note:
            notes.setdefault(note, []).append(text)
        elif tables and tables[-1]["row"]:
            tables[-1]["row"][-1].append(text)
        else:
            place(text)

    def place(text: str, row: bool = False) -> None:
        """Put a block, or a table's row, where the innermost open cell or the text is."""
        if tables:
            tables[-1]["out"].append((row, text))
        else:
            blocks.append(text)

    def end_row() -> None:
        cells, tables[-1]["row"] = tables[-1]["row"], []
        if sum(map(bool, cells)) > 1:
            place(" | ".join(" ".join(" ".join(c).split()) for c in cells), row=True)
        else:  # a frame around ordinary text, not a table's row
            for c in cells:
                for x in c:
                    place(x)

    def end_table() -> None:
        if tables[-1]["row"]:
            end_row()
        done, was_row = [], False
        for row, x in tables.pop()["out"]:
            if row and was_row:
                done[-1] += "\n" + x
            else:
                done.append(x)
            was_row = row
        for x in done:
            if tables and tables[-1]["row"]:
                tables[-1]["row"][-1].append(x)
            else:
                place(x)

    for m in _HTML_TOKEN.finditer(html):
        closing, tag, attrs, text = m.group(1), m.group(2), m.group(3), m.group(5)
        if text is not None:
            if skip:
                continue
            # A newline in the markup is plain whitespace; only <br> breaks a line.
            text = _html_unescape(re.sub(r"[\r\n]+", " ", text))
            if ref:
                ref_text.append(text)
            else:
                parts.append(_styled(text, stack[-1][1:]))
            continue
        if tag is None:
            continue  # comment
        tag = tag.lower()
        if tag in ("style", "script", "title"):  # what the page does not show
            skip += -1 if closing else 1
            continue
        if closing:
            for k in range(len(stack) - 1, 0, -1):
                if stack[k][0] == tag:
                    del stack[k:]
                    break
        elif tag not in _VOID and not m.group(4):
            stack.append((tag, *_element_style(tag, attrs, stack[-1][1:], classes)))
        if tag == "a":
            if closing:
                if ref:
                    label = re.sub(r"^\[+|\]+$", "", _clean_block("".join(ref_text))).strip(" ")
                    if label and ref not in printed:
                        printed[ref] = label
                ref = None
                continue
            href = _attr(attrs, "href") or ""
            m_ref = re.fullmatch(r"#_((?:ftn|edn)(?:ref)?)(\d+)", href, re.A)
            if m_ref:
                ref, ref_text = m_ref.group(1)[:3] + m_ref.group(2), []  # rm.coe.int has endnotes too
                if not m_ref.group(1).endswith("ref"):
                    # Placeholder for the body marker; the label is only
                    # final once every footnote has been seen.
                    parts.append(f" {chr(0)}{ref}{chr(1)}")
            continue
        if tag == "br":
            parts.append("\n")
            continue
        if tag not in _HTML_BLOCK:
            continue
        flush()
        if tag == "table":
            if not closing:
                tables.append({"out": [], "row": []})
            elif tables:
                end_table()
        elif tag == "tr" and tables:
            if tables[-1]["row"]:
                end_row()
        elif tag in ("td", "th") and tables:
            if not closing:
                tables[-1]["row"].append([])
        elif tag == "div":
            if closing:
                divs -= 1
                if note and divs < note_depth:
                    note = None
            else:
                divs += 1
                m_note = re.fullmatch(r"_?(ftn|edn)(\d+)", _attr(attrs, "id") or "", re.A)
                if m_note:
                    note, note_depth = m_note.group(1) + m_note.group(2), divs
        elif tag in ("ol", "ul"):
            if closing:
                if lists:
                    lists.pop()
            else:
                start = _attr(attrs, "start")
                kind = "•" if tag == "ul" else (_attr(attrs, "type") or "1")
                lists.append([kind, int(start) if start and re.fullmatch(r"[0-9]+", start) else 1])
        elif tag == "li" and not closing and lists:
            kind, n = lists[-1]
            parts.append("• " if kind == "•" else _list_label(n, kind) + ". ")
            lists[-1][1] = n + 1
    flush()
    while tables:
        end_table()

    # The printed label; Word's footnote id only if none was printed.
    def label(fid: str) -> str:
        return printed.get(fid) or fid[3:]

    out = list(blocks)
    if notes:
        out.append("FOOTNOTES")
        out.extend(f"[fn {label(fid)}] {' '.join(texts)}" for fid, texts in notes.items())
    text = "\n\n".join(out) + "\n"
    return re.sub(chr(0) + "([a-z]+[0-9]+)" + chr(1), lambda m: f"[fn {label(m.group(1))}]", text)
