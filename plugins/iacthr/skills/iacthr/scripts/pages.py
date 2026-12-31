"""The text of a document in the Inter-American Court's database. The site shows
its PDFs as HTML (pdf2htmlEX): every line is placed by coordinates, and the
styles hold the sizes. This writes it as pdftotext would, a form feed after each
page, with "[fn 12]" for a footnote's mark, in the text and before the note.
What the markup does and why it is read so: docs/iacthr.md in the repo.
"""
from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser
from typing import NamedTuple

from source_text import SPACES, clean_controls

LAYOUT = 3  # raise it when this file changes what it writes: the cache keeps texts by this number

_MARK = re.compile(r"\d{1,4}|\*{1,3}")
_UNIT = re.compile(r"\b(?:[kcmhd]?m)$")
_PAGE_NUMBER = re.compile(r"\W*\d{1,4}\W*")


class Run(NamedTuple):
    text: str
    size: float   # of its type, in pixels
    y: float      # its foot, counted from the foot of the page
    x: float      # where its piece of the line begins
    back: bool = False  # drawn after a leap back over the line, so to the left of what stands before it in the markup


class Line:
    def __init__(self, runs: list[Run]):
        self.runs = runs
        sizes: Counter[float] = Counter()
        for r in runs:
            sizes[round(r.size, 1)] += len(r.text.strip())
        self.size = max(sizes, key=lambda s: (sizes[s], s))
        self.x = runs[0].x
        self.y = min((r.y for r in runs if r.size >= 0.85 * self.size), default=runs[0].y)
        self.marked = False  # whether it opens with a footnote's mark
        self.text = self._text()

    def _text(self) -> str:
        out = ""
        for r in self.runs:
            t = r.text.strip()
            if _MARK.fullmatch(t) and r.size < 0.9 * self.size and r.y > self.y + 0.15 * self.size:
                if t in ("2", "3") and _UNIT.search(out.rstrip()):
                    out = out.rstrip() + "²³"[int(t) - 2]
                else:
                    self.marked = self.marked or not out.strip()
                    out = (out if out.strip() else "") + f"[fn {t}]"
                out += " " if r.text.endswith(" ") else ""
            else:
                out += r.text
        return re.sub(r" {2,}", " ", out).strip()


class _Reader(HTMLParser):
    """Collects each page's runs of text, in the order of the markup, which is the order of reading."""

    def __init__(self, css: str, markup: str):
        super().__init__(convert_charrefs=True)
        table = lambda rule: {k: float(v) for k, v in re.findall(rule, css)}  # noqa: E731
        self.fs = table(r"\.(fs[0-9a-f]+)\{font-size:(-?[\d.]+)px")
        self.ys = table(r"\.(y[0-9a-f]+)\{bottom:(-?[\d.]+)px")
        self.xs = table(r"\.(x[0-9a-f]+)\{left:(-?[\d.]+)px")
        self.ms = table(r"\.(m[0-9a-f]+)\{transform:matrix\((?:-?[\d.]+,){3}(-?[\d.]+)")
        self.vs = table(r"\.(v[0-9a-f]+)\{vertical-align:(-?[\d.]+)px")
        self.gaps = table(r"\.(_[0-9a-f]+)\{width:(-?[\d.]+)px")  # one with a negative margin draws text closer
        self.leaps = table(r"\.(_[0-9a-f]+)\{margin-left:-([\d.]+)px")
        # The narrow gaps only set the letters straight ("partic ipó"), though the markup has a space in them. They
        # lie at 0.12-0.2 of the usual type size, those that part words from 0.4 on.
        usual = Counter(re.findall(r'<div class="t [^"]*\b(fs[0-9a-f]+)', markup)).most_common(1)
        self.word_gap = 0.3 * self.fs.get(usual[0][0], 0.0) if usual else 0.0
        self.pages: list[list[list[Run]]] = []
        self.stack: list[tuple] = []           # (tag, what to restore when it closes)
        self.at = (0.0, 0.0)                   # the box that the piece lies in
        self.piece: list[Run] | None = None    # the piece of a line being read
        self.x = self.y = self.size = self.scale = self.lift = 0.0
        self.silent = 0
        self.back = False

    def _pick(self, table: dict, classes: list[str], other: float) -> float:
        return next((table[c] for c in classes if c in table), other)

    def handle_starttag(self, tag, attrs):
        # The site puts its links in afterwards, across the lines and spans: "<span>Caso A. <a>Fondo.</span> Sentencia" and, in the
        # next line, "2005</a>. Serie C". A link changes nothing in the layout, so it is passed over.
        if tag in ("img", "br", "input", "meta", "link", "a"):
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        self.stack.append((tag, self.at, self.size, self.lift, self.silent, self.piece))
        if tag == "style":
            self.silent += 1
        elif "pf" in classes:
            self.pages.append([])
            self.at = (0.0, 0.0)
        elif "pi" in classes:
            self.silent += 1
        elif "c" in classes:
            self.at = (self.at[0] + self._pick(self.xs, classes, 0.0), self.at[1] + self._pick(self.ys, classes, 0.0))
        elif "t" in classes:
            self.scale = self._pick(self.ms, classes, 1.0)
            self.size, self.lift = self._pick(self.fs, classes, 0.0), 0.0
            self.x, self.y = self.at[0] + self._pick(self.xs, classes, 0.0), self.at[1] + self._pick(self.ys, classes, 0.0)
            self.piece, self.back = [], False
            if self.pages:
                self.pages[-1].append(self.piece)
        elif "_" in classes:
            if self.piece is not None and self._pick(self.gaps, classes, 0.0) > self.word_gap:
                self._add(" ")
            self.back = self.back or self._pick(self.leaps, classes, 0.0) > 5 * self.size > 0
            self.silent += 1
        elif tag == "span":
            self.size = self._pick(self.fs, classes, self.size)
            self.lift += self._pick(self.vs, classes, 0.0)

    def handle_endtag(self, tag):
        # As a browser does: an end tag without a start is nothing, and a span's does not close the line around it
        open_tags = [x[0] for x in self.stack]
        if tag not in open_tags or tag == "span" and "div" in open_tags[len(open_tags) - open_tags[::-1].index("span"):]:
            return
        while self.stack:
            t, self.at, self.size, self.lift, self.silent, self.piece = self.stack.pop()
            if t == tag:
                break

    def _add(self, text: str) -> None:
        self.piece.append(Run(text, self.size * self.scale, self.y + self.lift * self.scale, self.x, self.back))

    def handle_data(self, data):
        if self.piece is not None and not self.silent and data:
            self._add(clean_controls(re.sub(r"[\r\n\t]", " ", data).translate(SPACES)))


def _number_first(row: list[Run]) -> list[Run]:
    """In some documents (OC-23/17) a paragraph's number comes last in its line, and a leap back puts it in the margin."""
    number = [r._replace(x=row[0].x) for r in row if r.back]
    if len(number) == len(row) or not re.fullmatch(r"\s*\d{1,3}\s*\.\s*", "".join(r.text for r in number)):
        return row
    return number + [number[-1]._replace(text=" ")] + [r for r in row if not r.back]


def _lines(pieces: list[list[Run]]) -> list[Line]:
    """The page's lines: a footnote mark and what follows it are pieces of their own at nearly the same height."""
    rows: list[list[Run]] = []
    for piece in pieces:
        if not "".join(r.text for r in piece).strip():
            if rows and piece and abs(piece[0].y - rows[-1][-1].y) < 0.5 * piece[0].size and piece[0].x > rows[-1][-1].x:
                rows[-1].append(piece[0]._replace(text=" "))
            continue
        if rows:
            before = rows[-1]
            size = max(r.size for r in before + piece)
            # by the full-sized letters on both sides, as a mark stands higher
            y0 = min(r.y for r in before)
            alone = _MARK.fullmatch("".join(r.text for r in before).strip()) and before[0].size < 0.9 * size and y0 > piece[0].y + 0.15 * size
            if abs(min(r.y for r in piece) - y0) < 0.6 * size and (piece[0].x > before[-1].x + 0.5 or alone):
                width = 0.45 * sum(len(r.text) * r.size for r in before if r.x == before[-1].x)
                last, first = before[-1], piece[0]
                if not last.text.endswith(" ") and not first.text.startswith(" ") and first.x - last.x > width + 0.8 * size:
                    before.append(last._replace(text=" "))  # two cells of a table, or a number and its paragraph
                before += piece
                continue
        rows.append(list(piece))
    return [x for x in map(Line, map(_number_first, rows)) if x.text]


def _notes_from(lines: list[Line], body: float, note: float, margin: float, open_note: bool) -> int:
    """The index of the page's first line of footnotes; len(lines) for none.
    Quotations are in small type too, but indented."""
    end = len(lines)
    while end and _PAGE_NUMBER.fullmatch(lines[end - 1].text):
        end -= 1
    small = end
    while small and (lines[small - 1].size <= 0.93 * body or _PAGE_NUMBER.fullmatch(lines[small - 1].text)):
        small -= 1
    first = next((i for i in range(small, end) if lines[i].marked), end)
    like = lambda x: abs(x.size - note) < 0.04 * note and x.x < margin + 1.5 * body  # noqa: E731
    if first < end or open_note:
        i = first
        while i > small and like(lines[i - 1]) and open_note:
            i -= 1
        return i if i < end else len(lines)
    return len(lines)


def text_of(markup: str) -> str:
    """The document's text, each page ending in a form feed; "" when it has none."""
    r = _Reader(" ".join(re.findall(r"(?s)<style[^>]*>(.*?)</style>", markup)), markup)
    r.feed(markup)
    r.close()
    pages = [_lines(p) for p in r.pages]
    everything = [x for p in pages for x in p]
    if not everything:
        return ""
    sizes: Counter[float] = Counter()
    for x in everything:
        sizes[x.size] += len(x.text)
    body = sizes.most_common(1)[0][0]
    noted = Counter(x.size for x in everything if x.marked and x.size < 0.93 * body)
    if not noted and len(sizes) > 1 and (larger := [s for s in sizes if s > 1.07 * body and sizes[s] > 0.2 * sizes[body]]):
        body = max(larger, key=lambda s: sizes[s])
    # more note than text, as in some opinions: the text is the larger type, which the notes' marks stand in
    held = Counter(x.size for x in everything if not x.marked and "[fn " in x.text)
    if held and (big := held.most_common(1)[0][0]) > 1.07 * body:
        body = big
        noted = Counter(x.size for x in everything if x.marked and x.size < 0.93 * body)
    note = noted.most_common(1)[0][0] if noted else 0.0
    margins = Counter(round(x.x) for x in everything if abs(x.size - body) < 0.05 * body)
    usual = max(margins.values())
    margin = min(x for x, n in margins.items() if n >= 0.1 * usual)
    out, open_note = [], False
    for lines in pages:
        referred = {n for x in lines if not x.marked for n in re.findall(r"\[fn (\d+)\]", x.text)}
        given = {x.text[4:x.text.index("]")] for x in lines if x.marked}
        for x in lines:  # a note whose number is printed like its text: "4 Opinión Consultiva ..."
            m = re.match(r"(\d{1,4})\.? (?=\S)", x.text)
            if m and x.size <= 0.93 * body and not x.marked and m.group(1) in referred - given:
                x.marked, x.text = True, f"[fn {m.group(1)}] {x.text[m.end():]}"
                given.add(m.group(1))
        cut = _notes_from(lines, body, note, margin, open_note)
        page = []
        for x in lines[:cut]:
            indent = min(max(round((x.x - margin) / (0.5 * body)), 0), 40)
            page.append(" " * indent + x.text)
        if notes := lines[cut:]:
            page.append("")
            for i, x in enumerate(notes):
                page.append(re.sub(r"^(\[fn [^\]]*\]) ?", r"\1 ", x.text) if x.marked else ("" if i else "[fn continued] ") + x.text)
            open_note = True
        elif lines:
            open_note = False
        out.append("\n".join(page) + "\n\f")
    return "".join(out)
