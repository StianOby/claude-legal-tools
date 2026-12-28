"""A paragraph with its own footnotes, for texts made by columns.py. Replaces
pt._tidy() in icl and icl-national (docs/icl.md, "Live test").

columns.py marks a footnote "[fn 12]" in the text and at the foot of the page. The
marks pair up in nearly every modern document of legal-tools.org, where _tidy()
must guess. Nothing may go missing in silence: a note that runs on to the next
page is followed there, one that seems to be cut says so, and what cannot be
told from the paragraph (scans without marks) is shown under a label.
"""
from __future__ import annotations

import re

import pdf_text as pt

MARK = re.compile(r"(?m)^\[fn (\d+|continued)\][^\S\n]?")
_REFERENCE = re.compile(r"(?<=\S)\[fn (\d+)\]")
_STAMP = re.compile(r"^(?:\[fn continued\] )?(?:PURL: )?(?:https?://)?(?:www\.)?legal-?tools\.org/doc/\w+/?\W*$|^\[in the margin: ")  # set on the page by the database, or by icl-national
_FINISHED = re.compile(r"[.!?;:\])}\u201d\u2019\u00bb\"'\u2026][\W\d]{0,3}$")
LABEL = "[from here to the end of this page probably footnotes, not the paragraph:]"


def _ends_text(lines: list[str], i: int) -> bool:
    """Whether a number alone at the foot of a page is the end of its text ("Innst. O. nr. 72 side / 315.",
    "ICC-02/05-01/09- / 302."), not the page's number."""
    return i > 0 and bool(re.fullmatch(r"\d{1,4}\.?", lines[i].strip())
                          and re.search(r"[^\W_]$|[,\-\u2013]$|\b(?:side|s|p|pp|nr|no|art|para|paras|avsnitt)\.$", lines[i - 1].rstrip()))


def _frame(page: str, text: str) -> tuple[int, int, bool]:
    """(where the page's text begins and ends, whether a head or foot was left out)."""
    def frame(x: str) -> bool:
        return bool(_STAMP.search(x)) or not x.startswith("[fn ") and pt._furniture(x, text)  # Lubanga's notes look like a running foot
    lines, left = page.split("\n"), False
    lo, hi = 0, len(lines)
    while lo < min(6, hi) and (not lines[lo].strip() or frame(lines[lo])):
        left |= bool(lines[lo].strip())
        lo += 1
    while hi > max(lo, len(lines) - 6) and not _ends_text(lines, hi - 1) and (not lines[hi - 1].strip() or frame(lines[hi - 1])):
        left |= bool(lines[hi - 1].strip())
        hi -= 1
    return sum(len(x) + 1 for x in lines[:lo]), max(sum(len(x) + 1 for x in lines[:hi]) - 1, 0), left


def _foot(page: str, top: int, end: int, own: set[int], unfinished: bool) -> int:
    """Where the footnotes begin. They are a block of their own, but its first lines can go on from a note
    of the page before (`unfinished`), and have no mark."""
    at = top
    for block in re.split(r"(?<=\n)\n+", page[top:end]):
        start = page.index(block, at) if block else at
        mark = MARK.search(page, start, start + len(block))
        if mark and mark.start() == start:
            return start
        # after a full stop too, when the mark is one that the page's text has
        if mark and not any(start <= p < mark.start() for p in own) and (unfinished or f"[fn {mark.group(1)}]" in page[top:start]):
            return start
        at = start + len(block)
    return end


def _unmarked(page: str, top: int, foot: int, own: set[int]) -> int:
    """Where footnotes without marks seem to begin: blocks at the end of the page whose first line opens with a number that is no paragraph's."""
    starts, at = [], top
    for block in re.split(r"(?<=\n)\n+", page[top:foot]):
        at = page.index(block, at) if block else at
        starts.append((at, block))
        at += len(block)
    found = foot
    for start, block in reversed(starts[1:]):
        if any(start <= p < start + len(block) for p in own) or not re.match(r"\d{1,5}(?:[^\S\n]+\S|\n)(?!\W*$)", block):
            break
        found = start
    return found


def own_notes(text: str, a: int, b: int, own) -> tuple[str, list[str], bool]:
    """(text[a:b] without its pages' heads, feet and footnotes, the footnotes that it refers to, whether anything was left out)."""
    begins, at = [], 0
    for page in text.split("\f"):
        begins.append((at, page))
        at += len(page) + 1
    first = text.count("\f", 0, a)
    read: dict[int, tuple[int, int, dict[str, str], str, str, bool]] = {}

    def page_at(k: int) -> tuple[int, int, dict[str, str], str, str, bool]:
        """(top, foot, {number: note}, what goes on from the page before, the last note's number, whether a head or foot was left out)"""
        if k not in read:
            at, page = begins[k]
            top, end, left = _frame(page, text)
            before = begins[k - 1][1] if k else ""
            last = list(MARK.finditer(before))
            unfinished = False
            if last:
                lo, hi, _ = _frame(before, text)
                unfinished = not _FINISHED.search(before[last[-1].end():max(hi, last[-1].end())].rstrip() or ".")
            foot = _foot(page, top, end, {p - at for p in own if at <= p < at + len(page)}, unfinished)
            marks = [m for m in MARK.finditer(page, foot, end)]
            notes = {m.group(1): " ".join(page[m.start():(marks[i + 1].start() if i + 1 < len(marks) else end)].split()) for i, m in enumerate(marks)}
            goes_on = " ".join(page[foot:marks[0].start()].split()) if marks else ""
            if "continued" in notes:
                goes_on = notes.pop("continued").removeprefix("[fn continued]").strip()
            read[k] = top, foot, notes, goes_on, marks[-1].group(1) if marks else "", left
        return read[k]

    body, notes, out = [], [], False
    for k in range(first, len(begins)):
        at, page = begins[k]
        if at >= b:
            break
        top, foot, found, _, last, left = page_at(k)
        if at <= a < at + top:  # the paragraph's own line is no running head
            top = a - at
        lo, hi = max(a - at, top), min(b - at, foot)
        x = page[lo:hi] if lo < hi else ""
        if foot >= len(page.rstrip()) - 200 or not found:
            loose = _unmarked(page, top, foot, {p - at for p in own if at <= p < at + len(page)})
            if lo < loose < hi:
                x = page[lo:loose].rstrip("\n") + f"\n{LABEL}\n" + page[loose:hi]
        body.append(x.rstrip("\n"))
        refers = list(dict.fromkeys(_REFERENCE.findall(x)))
        for n in refers:
            note = found.get(n)
            if note and n == last and k + 1 < len(begins) and (goes_on := page_at(k + 1)[3]):
                note += f" [next page:] {goes_on}"
            if note and not _FINISHED.search(note):
                note += " [this note may be cut here: check it with `page`]"
            notes.append(note or f"[fn {n}] was not recognised at the foot of PDF page {k + 1}: read it with `page`")
        out |= left and (k > first or at + len(page) < b) or bool(set(found) - set(refers))
    return "\f".join(body), notes, out
