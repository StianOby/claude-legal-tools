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

_NUM = r'="(-?[\d.]+)"'
_PAGE = re.compile(rf'<page width{_NUM} height{_NUM}>(.*?)</page>', re.S)
_LINE = re.compile(r"<line [^>]*>(.*?)</line>", re.S)
_WORD = re.compile(rf"<word xMin{_NUM} yMin{_NUM} xMax{_NUM} yMax{_NUM}>(.*?)</word>", re.S)
# Layout, not text: no-break spaces, and the control character some of the
# PDFs hold for a tab ("(ii)\x07is").
_SPACES = dict.fromkeys((0x07, 0xA0, 0x202F), " ")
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


def _lines(body: str) -> list[Line]:
    out = []
    for m in _LINE.finditer(body):
        words = [Word(*map(float, w.groups()[:4]), unescape(w.group(5)).translate(_SPACES).strip()) for w in _WORD.finditer(m.group(1))]
        words = [w for w in words if w.text.strip()]
        if words:
            out.append(Line(words))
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


def _page(body: str, width: float, height: float, unfinished: bool) -> tuple[str, bool]:
    """The page's text, and whether its last footnote goes on on the next."""
    lines = _lines(body)
    if not lines:
        return "", False
    head = [ln for ln in lines if ln.y1 < 0.085 * height]
    lines = [ln for ln in lines if ln.y1 >= 0.085 * height]
    x = _gutter(lines, width)
    big = [ln.size for ln in lines if len(ln.text) > 20] or [ln.size for ln in lines] or [0]
    body_size = sorted(big)[int(0.7 * (len(big) - 1))]
    if x is None:
        bands = [[_joined(lines)]]
    else:
        lines = [part for ln in lines for part in _parted(ln, x)]
        across = sorted((ln for ln in lines if ln.x0 < x - 4 and ln.x1 > x + 4), key=lambda ln: ln.y0)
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
    text, notes = [], []
    for band in bands:
        for column in band:
            t, n = _split_notes(column, body_size, _unfinished(notes) if notes else unfinished, wanted)
            text += [_set(t)] if t else []
            notes += n
    parts = ("   ".join(ln.text for ln in _joined(head)), "\n".join(text), "\n".join(_note(ln, wanted) for ln in notes))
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
    return from_bbox(r.stdout.decode("utf-8", errors="replace"))


def from_bbox(data: str) -> str:
    out, unfinished = [], False
    for m in _PAGE.finditer(data):
        text, unfinished = _page(m.group(3), float(m.group(1)), float(m.group(2)), unfinished)
        out.append(text + "\f")
    return "".join(out)
