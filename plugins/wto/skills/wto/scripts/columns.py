"""Text of a PDF printed in two columns, such as the ILC's commentaries and
Yearbooks: `pdftotext -layout` mixes the columns line by line, and its
default order loses the hyphens at line ends and puts footnotes between
paragraphs. This reads the position of every line (`-bbox-layout`) and writes
each page as: running head, left column, right column, footnotes. A page in one
column comes out in its natural order. Measurements: docs/un-doc.md in the repo.
"""
from __future__ import annotations

import re
import subprocess
from html import unescape
from pathlib import Path
from statistics import median, median_high
from typing import NamedTuple

import pdf_text as pt

_NUM = r'="(-?[\d.]+)"'
_PAGE = re.compile(rf'<page width{_NUM} height{_NUM}>(.*?)</page>', re.S)
_LINE = re.compile(r"<line [^>]*>(.*?)</line>", re.S)
_WORD = re.compile(rf"<word xMin{_NUM} yMin{_NUM} xMax{_NUM} yMax{_NUM}>(.*?)</word>", re.S)
# Layout, not text: no-break spaces, and the control character some of the
# PDFs hold for a tab ("(ii)\x07is").
_SPACES = dict.fromkeys((0x07, 0xA0, 0x202F), " ")
# Raise it whenever this file changes what it writes: the text files in the
# cache carry it in their names, so that an update is not hidden by an old one.
LAYOUT = 4
_MARK = re.compile(r"\d{1,4}|\*{1,3}|†|‡")


class Word(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


class Line:
    """One printed line of a column."""

    def __init__(self, words: list[Word]):
        self.words = sorted(words)
        self.size = median_high(w.y1 - w.y0 for w in words)  # the measure of its type
        full = [w for w in words if w.y1 - w.y0 >= 0.85 * self.size]
        self.x0, self.x1 = min(w.x0 for w in words), max(w.x1 for w in words)
        self.y0, self.y1 = min(w.y0 for w in full), max(w.y1 for w in full)

    @property
    def middle(self) -> float:
        return (self.y0 + self.y1) / 2

    def raised(self, w: Word) -> bool:
        """A footnote marker is smaller than its line and stands higher. The
        number in "article 11" is neither, even when the page has a note 11."""
        if not _MARK.fullmatch(w.text) or w.y1 - w.y0 >= 0.85 * self.size or w.y1 >= self.y1 - 0.12 * self.size:
            return False
        # Some fonts are measured lower than others: a number like its neighbour
        # in height and place is in the same font, not raised ("[a]rticle 32").
        i = self.words.index(w)
        before = self.words[i - 1] if i else None
        if before and re.search(r"(?:Add|Rev|Corr)\.$", before.text):  # a symbol in the heading
            return False
        return not any(re.search(r"[^\W\d_]", o.text) and abs((o.y1 - o.y0) - (w.y1 - w.y0)) < 0.12 and abs(o.y0 - w.y0) < 0.12
                       for o in self.words[max(i - 1, 0):i + 2] if o is not w)

    @property
    def opens_note(self) -> bool:
        return len(self.words) > 1 and self.raised(self.words[0])

    @property
    def text(self) -> str:
        out = ""
        for i, w in enumerate(self.words):
            if self.raised(w):
                out += f"[fn {w.text}]"
            else:
                out += (" " if i else "") + w.text
        return out


def _mended(words: list[Word]) -> list[Word]:
    """The line's words, with those put together that poppler split. It takes a
    gap of 0.1 of the type size for a space, and letter spacing in PDFs made by
    Word reaches that ("Securi t y Council"). Measured: such gaps are 0.09-0.13,
    spaces 0.16 or more. A tightly set line has narrower spaces, so the gap
    must also be under half of the line's own usual space."""
    words = sorted(words)
    gaps = sorted(b.x0 - a.x1 for a, b in zip(words, words[1:]))
    out = words[:1]
    for w in words[1:]:
        a = out[-1]
        size = min(a.y1 - a.y0, w.y1 - w.y0)
        if re.search(r"[\w(-]$", a.text) and abs(a.y0 - w.y0) < 0.5 and abs(a.y1 - w.y1) < 0.5 \
                and -0.05 * size < w.x0 - a.x1 < min(0.14 * size, 0.5 * gaps[3 * len(gaps) // 4]):
            out[-1] = Word(a.x0, a.y0, w.x1, a.y1, a.text + w.text)
        else:
            out.append(w)
    return out


def _lines(body: str, mend: bool = False) -> list[Line]:
    out = []
    for m in _LINE.finditer(body):
        words = [Word(*map(float, w.groups()[:4]), unescape(w.group(5)).translate(_SPACES).strip()) for w in _WORD.finditer(m.group(1))]
        words = [w for w in words if w.text.strip()]
        if words:
            out.append(Line(_mended(words) if mend else words))
    return out


def _joined(lines: list[Line]) -> list[Line]:
    """Pieces that stand on one printed line, put together. A footnote marker
    can be a piece of its own, a little above its line."""
    loose = [ln for ln in lines if len(ln.words) == 1 and _MARK.fullmatch(ln.words[0].text)]
    out: list[Line] = []
    for ln in sorted((x for x in lines if x not in loose), key=lambda x: (x.middle, x.x0)):
        last = out[-1] if out else None
        if last and abs(ln.middle - last.middle) < 0.35 * min(ln.size, last.size) and (ln.x0 >= last.x1 - 2 or ln.x1 <= last.x0 + 2):
            out[-1] = Line(last.words + ln.words)
        else:
            out.append(ln)
    for ln in loose:
        def overlap(o, ln=ln):
            return min(o.y1, ln.y1) - max(o.y0, ln.y0)
        host = max((o for o in out if o.size >= ln.size), key=overlap, default=None)
        if host and overlap(host) > 0.35 * ln.size:
            out[out.index(host)] = Line(host.words + ln.words)
        else:
            out.append(ln)
    return sorted(out, key=lambda x: x.middle)


def _gutter(lines: list[Line], width: float) -> float | None:
    """The middle of the empty strip between two columns, or None. Judged by
    words: in a scan, poppler can join a left and a right line into one."""
    free = []
    for step in range(int(0.4 * width), int(0.6 * width) + 1):
        crossed = sum(1 for ln in lines if any(w.x0 < step < w.x1 for w in ln.words))
        beside = [sum(1 for ln in lines if ln.x0 < step), sum(1 for ln in lines if ln.x1 > step)]
        free.append((step, crossed <= 0.15 * len(lines) and min(beside) >= 4, crossed))
    ok = [(s, c) for s, good, c in free if good]
    if not ok:
        return None
    least = min(c for _, c in ok)
    runs, run = [], []
    for s, c in ok:
        if c <= least + 1:
            if run and s != run[-1] + 1:
                runs.append(run)
                run = []
            run.append(s)
    strip = max([*runs, run], key=len)
    return (strip[0] + strip[-1]) / 2 if len(strip) >= 4 else None


def _parted(ln: Line, x: float) -> list[Line]:
    """The line's two halves, when the columns' gap runs through it. A gap no
    wider than a space between words belongs to a title across both columns."""
    left, right = [w for w in ln.words if (w.x0 + w.x1) / 2 < x], [w for w in ln.words if (w.x0 + w.x1) / 2 >= x]
    if left and right and min(w.x0 for w in right) - max(w.x1 for w in left) >= 0.7 * ln.size:
        return [Line(left), Line(right)]
    return [ln]


def _first_right(ln: Line, x: float) -> float | None:
    """Where a line that has words on both sides of the gap goes on after it."""
    left = [w for w in ln.words if (w.x0 + w.x1) / 2 < x]
    right = [w for w in ln.words if (w.x0 + w.x1) / 2 >= x]
    at = min((w.x0 for w in right), default=0)
    return at if left and right and max(w.x1 for w in left) <= at + 5 else None


def _unjoined(lines: list[Line], x: float, size: float) -> list[Line]:
    """The lines that a scan joined over the gap although its boxes leave none
    there (1966 Yearbook, p. 208: "Convention" runs into the "as" beside it).
    One in the middle of two-column text, of its size, that starts at the left
    column's edge and goes on at the right column's edge, is two lines."""
    left = sorted(ln.x0 for ln in lines if ln.x1 <= x + 4)
    right = sorted(ln.x0 for ln in lines if ln.x0 >= x - 4)
    if len(left) < 8 or len(right) < 8:
        return lines
    edge = [max(xs, key=lambda e: sum(abs(o - e) < 2 for o in xs)) for xs in (left, right)]
    out = []
    for ln in lines:
        at = _first_right(ln, x) if ln.x0 < x - 4 and ln.x1 > x + 4 else None
        if at is not None and abs(at - edge[1]) < 3 and abs(ln.x0 - edge[0]) < 3 and abs(ln.size - size) < 0.15 * size \
                and all(any(0 < way * (o.y0 - ln.y0) < 1.6 * size and (o.x1 <= x + 4 or o.x0 >= x - 4) for o in lines) for way in (1, -1)):
            one, two = (Line([w for w in ln.words if ((w.x0 + w.x1) / 2 < x) is side]) for side in (True, False))
            one.x1, two.x0 = min(one.x1, x), max(two.x0, x)  # the overlap is the scan's, not the print's
            out += [one, two]
        else:
            out.append(ln)
    return out


def _columns_in_part(lines: list[Line], width: float) -> tuple[float, float, float] | None:
    """(gap, top, bottom) of the tallest part of a page that is in two columns,
    for a page that is so only in part: a contents list above, a note below
    (resolution 1514 (XV), p. 67). Strict, since a table can look like it: both
    sides must hold many lines about as wide as a column."""
    def sides(some: list[Line], x: float) -> tuple[int, int, int]:
        """Lines as wide as a column on the left and on the right, and those across."""
        pieces = [p for ln in some for p in _parted(ln, x)]
        wide = [p for p in pieces if p.x1 - p.x0 > 0.28 * width]
        return (sum(p.x1 <= x + 4 for p in wide), sum(p.x0 >= x - 4 for p in wide), sum(p.x0 < x - 4 and p.x1 > x + 4 for p in pieces))
    if not any(min(sides(lines, k / 100 * width)[:2]) >= 8 for k in range(44, 57, 2)):
        return None  # an ordinary page: do not look further
    ys = sorted(ln.y0 for ln in lines)
    cuts = [ys[k * (len(ys) - 1) // 12] for k in range(13)]
    best = None
    for i in range(13):
        for j in range(i + 3, 13):
            top, bottom = cuts[i], cuts[j]
            if best and bottom - top <= best[2] - best[1]:
                continue
            part = [ln for ln in lines if top <= ln.y0 <= bottom]
            x = _gutter(part, width) if len(part) >= 16 else None
            if x is None:
                continue
            left, right, across = sides(part, x)
            if min(left, right) >= 8 and across <= 0.1 * len(part):
                best = (x, top, bottom)
    return best


def _step(lines: list[Line]) -> float:
    steps = [b.y0 - a.y0 for a, b in zip(lines, lines[1:]) if 0 < b.y0 - a.y0 < 3 * a.size]
    return median(steps) if steps else 0


def _set(lines: list[Line]) -> str:
    """Lines as text, with a blank line where the print leaves a gap."""
    out, prev, usual = [], None, _step(lines)
    for ln in lines:
        if prev and ln.y0 - prev.y0 > 1.25 * usual:
            out.append("")
        out.append(ln.text)
        prev = ln
    return "\n".join(out)


def _opens(ln: Line, wanted: set[str]) -> bool:
    """A footnote's first line: its number is raised, or is one that the page's
    text has a raised marker for (see the fonts in Line.raised)."""
    return ln.opens_note or (len(ln.words) > 1 and ln.words[0].text in wanted)


def _split_notes(column: list[Line], body: float, unfinished: bool, wanted: set[str]) -> tuple[list[Line], list[Line]]:
    """(text, footnotes): the small type at the foot of a column. A quotation
    is in small type too, so notes must begin with a marker, stand right above
    one that does, or go on from an `unfinished` note before."""
    cut = len(column)
    while cut and column[cut - 1].size < 0.92 * body:
        cut -= 1
    small = column[cut:]
    first = next((i for i, ln in enumerate(small) if _opens(ln, wanted)), None)
    if first is None:
        first = len(small)
        if not unfinished:
            return column, []
    usual = _step(small)
    while first and (first == len(small) or small[first].y0 - small[first - 1].y0 <= 1.25 * usual):
        first -= 1
    return column[:cut + first], small[first:]


def _unfinished(notes: list[Line]) -> bool:
    return bool(notes) and not re.search(r"[.!?)\]”\"][”\"')\]]*$", notes[-1].text)


def _between(lines: list[Line], x: float) -> list[Line]:
    """Headings that part a page into two blocks of columns, one below the
    other, though they stand over the left column only: alone in a strip that
    is empty across the page (ACFC/OP/V(2022)8, p. 5, "RECOMMENDATIONS")."""
    out = []
    for ln in lines:
        others = [o for o in lines if o is not ln]
        above, below = [o for o in others if o.middle < ln.middle], [o for o in others if o.middle > ln.middle]
        if len(ln.text) > 60 or ln.x0 > x or not all(sum(o.x1 <= x + 4 for o in part) >= 3 and sum(o.x0 >= x - 4 for o in part) >= 3 for part in (above, below)):
            continue
        up, down = ln.y0 - max(o.y1 for o in above), min(o.y0 for o in below) - ln.y1
        if up >= ln.size and down >= 0.9 * ln.size:
            out.append(ln)
    return out


def _head(lines: list[Line], bottom: float) -> list[Line]:
    """The running head: what stands above `bottom`. Not the text's first
    line, where a page has no head (resolution 827 (1993)): the text goes on
    below it at the ordinary distance."""
    head = [ln for ln in lines if ln.y1 < bottom]
    for ln in sorted(head, key=lambda o: -o.y0):
        if any(o not in head and 0.5 * ln.size < o.y0 - ln.y0 < 1.6 * ln.size and abs(o.size - ln.size) < 0.2 * ln.size
               and abs(o.x0 - ln.x0) < 30 and ln.x1 - ln.x0 > 20 * ln.size for o in lines):
            head.remove(ln)
    # Two columns that begin at the top of the page: a line is narrower, and its number ("13.") a piece of its own.
    # It is text when the next two lines of its column follow at the usual distance.
    usual = _step(sorted(lines, key=lambda o: (o.x0 > sum(p.x0 for p in lines) / len(lines), o.y0))) if head else 0
    for ln in [o for o in head if o.x1 - o.x0 > 12 * o.size]:
        below = [sum(abs(o.y0 - ln.y0 - k * usual) < 0.12 * usual and abs(o.size - ln.size) < 0.1 * ln.size and ln.x0 - 40 < o.x0 < ln.x0 + 15
                     and o.x1 - o.x0 > 12 * o.size for o in lines) for k in (1, 2)]
        if all(below) and sum(abs(o.y0 - ln.y0) < 1 for o in lines) > 1:
            head = [o for o in head if abs(o.y0 - ln.y0) >= 1]  # the whole row
    return head


def _page(body: str, width: float, height: float, unfinished: bool, mend: bool = False) -> tuple[str, bool]:
    """The page's text, and whether its last footnote goes on on the next."""
    lines = _lines(body, mend)
    if not lines:
        return "", False
    head = _head(lines, 0.085 * height)
    lines = [ln for ln in lines if ln not in head]
    x, outside = _gutter(lines, width), []
    if x is None and len(lines) >= 16 and (part := _columns_in_part(lines, width)):
        x = part[0]
        inside = [ln for ln in lines if part[1] <= ln.y0 <= part[2]]
        outside = _joined([ln for ln in lines if ln not in inside])
        lines = inside + outside
    big = [ln.size for ln in lines if len(ln.text) > 20] or [ln.size for ln in lines] or [0]
    body_size = sorted(big)[int(0.7 * (len(big) - 1))]
    if x is None:
        bands = [[_joined(lines)]]
    else:
        inside = _unjoined([part for ln in lines if ln not in outside for part in _parted(ln, x)], x, body_size)
        outside = outside + [ln for ln in _between(inside, x) if ln not in outside]
        lines = inside + [ln for ln in outside if ln not in inside]
        inside = [ln for ln in inside if ln not in outside]
        across = sorted([ln for ln in inside if ln.x0 < x - 4 and ln.x1 > x + 4] + outside, key=lambda ln: ln.y0)
        rest = [ln for ln in lines if ln not in across]
        bands, top = [], float("-inf")
        for ln in [*across, None]:  # a line across both columns closes what stands above it
            end = ln.y0 if ln else float("inf")
            here = [r for r in rest if top <= r.middle < end]
            bands.append([_joined([r for r in here if r.x1 <= x + 4]), _joined([r for r in here if r.x1 > x + 4])])
            if ln:
                bands.append([[ln]])
                top = ln.y0
    wanted = {w.text for ln in lines for w in ln.words[1:] if w.text.isdigit() and ln.raised(w)}
    text, notes, goes_on = [], [], False
    for band in bands:
        for column in band:
            t, n = _split_notes(column, body_size, _unfinished(notes) if notes else unfinished, wanted)
            text += [_set(t)] if t else []
            if n and not notes and not (n[0].opens_note or _opens(n[0], wanted)):
                goes_on = True
            notes += n
    parts = ("   ".join(ln.text for ln in _joined(head)), "\n".join(text), ("[fn continued] " if goes_on else "") + "\n".join(_note(ln, wanted) for ln in notes))
    return "\n\n".join(p for p in parts if p), _unfinished(notes)


def _note(ln: Line, wanted: set[str]) -> str:
    if not ln.opens_note and _opens(ln, wanted):
        return f"[fn {ln.words[0].text}] " + Line(ln.words[1:]).text
    return re.sub(r"^(\[fn [^\]]*\]) ?", r"\1 ", ln.text)


def extract(pdf: Path) -> str:
    """The pages' text, each ending in a form feed."""
    r = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True)
    if r.returncode:
        raise SystemExit(f"pdftotext failed on {pdf.name}: {r.stderr.decode(errors='replace')[:300]}")
    data = r.stdout.decode("utf-8", errors="replace")
    # Not in a scan: there the boxes are guesses, and "of the" can stand as close as a split word
    rough = "".join(re.sub(r"<[^>]+>", "", m.group(3)) + "\f" for m in _PAGE.finditer(data))
    return from_bbox(data, mend=not pt.is_ocr(pdf, rough))


def share_in_columns(data: str) -> float:
    """The share of the full pages that have an empty strip down the middle, as
    two columns have, and some tables."""
    pages = [(lines, float(m.group(1))) for m in _PAGE.finditer(data) if len(lines := _joined(_lines(m.group(3)))) >= 20]
    return sum(_gutter(lines, width) is not None for lines, width in pages) / len(pages) if pages else 0.0


def from_bbox(data: str, mend: bool = False) -> str:
    """mend: put together the words that poppler split (not for a scan)."""
    out, unfinished = [], False
    for m in _PAGE.finditer(data):
        text, unfinished = _page(m.group(3), float(m.group(1)), float(m.group(2)), unfinished, mend)
        out.append(text + "\f")
    return "".join(out)
