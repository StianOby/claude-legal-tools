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

import columns
import pdf_text as pt

# Taylor's trial judgment has over 15,000 notes; columns.py looks for four digits.
columns._MARK = re.compile(r"\d{1,5}|\*{1,3}|\u2020|\u2021")
_STAMPED = re.compile(r"(?s)<line [^>]*>(?:(?!</line>).)*?legal-?tools\.org/doc/\w+/?(?:(?!</line>).)*?</line>")


def unstamped(data: str) -> str:
    """pdftotext's boxes without the link that the database prints at the foot of every page: columns.py takes it for a note."""
    return _STAMPED.sub("", data)


def both_languages(text: str) -> bool:
    """Whether lines hold English and French at once: two columns of a quotation, mixed line by line (Munyaneza, para. 162)."""
    en, fr = r"\b(?:the|of|and|which|with|shall|by|or)\b", r"\b(?:le|la|les|des|du|que|qui|dans|une?|par|ou)\b"
    return sum(bool(re.search(en, x) and re.search(fr, x)) for x in text.split("\n") if " | " not in x) >= 4  # icl-national sets " | " between columns


MIXED = "[TWO COLUMNS side by side, English and French, are mixed line by line here: read the page image before you quote]"

MARK = re.compile(r"(?m)^\[fn (\d+|continued)\][^\S\n]?")
_REFERENCE = re.compile(r"(?<=\S)\[fn (\d+)\]")
_STAMP = re.compile(r"^(?:\[fn continued\] )?(?:PURL: )?(?:https?://)?(?:www\.)?legal-?tools\.org/doc/\w+/?\W*$|^\[in the margin: ")  # set on the page by the database, or by icl-national
_FINISHED = re.compile(r"[.!?;:\])}\u201d\u2019\u00bb\"'\u2026][\W\d]{0,3}$|(?:https?://|www\.)\S+$")
LABEL = "[from here to the end of this page probably footnotes, not the paragraph:]"


def _ends_text(lines: list[str], i: int) -> bool:
    """Whether a number alone at the foot of a page is the end of its text ("Innst. O. nr. 72 side / 315.",
    "ICC-02/05-01/09- / 302."), not the page's number."""
    return i > 0 and bool(re.fullmatch(r"\d{1,4}\.?", lines[i].strip())
                          and re.search(r"[^\W_]$|[,\-\u2013]$|\b(?:side|s|p|pp|nr|no|art|para|paras|avsnitt)\.$", lines[i - 1].rstrip()))


def _frame(page: str, text: str, number: int | None = None) -> tuple[int, int, bool]:
    """(where the page's text begins and ends, whether a head or foot was left out). number: the one printed on the page, which can stand
    right under a note that goes on on the next ("See discussion above, at para / 141")."""
    def frame(x: str) -> bool:
        x = x.removeprefix("[fn continued] ")  # that mark can end up on the running foot
        return bool(_STAMP.search(x)) or not x.startswith("[fn ") and pt._furniture(x, text)  # Lubanga's notes look like a running foot
    lines, left = page.split("\n"), False
    lo, hi = 0, len(lines)
    while lo < min(6, hi) and (not lines[lo].strip() or frame(lines[lo])):
        left |= bool(lines[lo].strip())
        lo += 1
    while hi > max(lo, len(lines) - 6) and (lines[hi - 1].strip() == str(number) or not _ends_text(lines, hi - 1)) and (not lines[hi - 1].strip() or frame(lines[hi - 1])):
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


def _carried_over(page: str, top: int, end: int, own: set[int], after: str) -> int:
    """Where the page's last block begins, if it is the rest of the note before it and not of the text: the text above it breaks off
    in a sentence, which goes on on the next page (`after`), and not in the block (Tadic, note 167). Else `end`."""
    blocks, at = [], top
    for block in re.split(r"(?<=\n)\n+", page[top:end]):
        at = page.index(block, at) if block else at
        blocks.append((at, block))
        at += len(block)
    if len(blocks) < 2:
        return end
    (_, above), (start, last) = blocks[-2:]
    if any(start <= p < start + len(last) for p in own) or _FINISHED.search(above.rstrip()) or len(above) < 60 or not after[:1].islower():
        return end
    return start if _FINISHED.search(last.rstrip()) else end


def _unmarked(page: str, top: int, foot: int, own: set[int]) -> int:
    """Where footnotes without marks seem to begin: blocks at the end of the page whose first line opens with a number that is no paragraph's; or
    from a block that opens with a number which the text above has after a word ("at trial 2 ."), whatever follows it."""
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
    for start, block in starts[1:]:
        m = re.match(r"(\d{1,3}) \S", block)
        if m and start < found and not any(p >= start for p in own) and re.search(rf"[^\W\d_][\w)\"\u201d\u2019]* ?{m.group(1)} ?[.,;:](?=\s)|\d{{4}}\)? {m.group(1)} ?[.,;:](?=\s)", page[top:start]):
            return start
    return found


def own_notes(text: str, a: int, b: int, own) -> tuple[str, list[str], bool]:
    """(text[a:b] without its pages' heads, feet and footnotes, the footnotes that it refers to, whether anything was left out)."""
    begins, at = [], 0
    for page in text.split("\f"):
        begins.append((at, page))
        at += len(page) + 1
    first = text.count("\f", 0, a)
    printed = pt.printed_pages(text)

    def number(k: int) -> int | None:
        """The page's printed number, or what its neighbours make it."""
        for off in (0, -1, 1):
            if 0 <= k + off < len(printed) and isinstance(printed[k + off], int):
                return printed[k + off] - off
        return None
    read: dict[int, tuple[int, int, dict[str, str], str, str, bool]] = {}

    def after(k: int) -> str:
        if k + 1 >= len(begins):
            return ""
        page = begins[k + 1][1]
        return page[_frame(page, text, number(k + 1))[0]:].lstrip()

    def page_at(k: int) -> tuple[int, int, dict[str, str], str, str, bool]:
        """(top, foot, {number: note}, what goes on from the page before, the last note's number, whether a head or foot was left out)"""
        if k not in read:
            at, page = begins[k]
            top, end, left = _frame(page, text, number(k))
            before = begins[k - 1][1] if k else ""
            last = list(MARK.finditer(before))
            unfinished = False
            if last:
                lo, hi, _ = _frame(before, text, number(k - 1))
                unfinished = not _FINISHED.search(before[last[-1].end():max(hi, last[-1].end())].rstrip() or ".")
            foot = _foot(page, top, end, {p - at for p in own if at <= p < at + len(page)}, unfinished)
            marks = [m for m in MARK.finditer(page, foot, end)]
            notes = {m.group(1): " ".join(re.sub(r"(?<=\w)-\n(?=\w)", "-", page[m.start():(marks[i + 1].start() if i + 1 < len(marks) else end)]).split())
                     for i, m in enumerate(marks)}
            goes_on = " ".join(page[foot:marks[0].start()].split()) if marks else ""
            if last and not marks and (rest := _carried_over(page, top, end, {p - at for p in own if at <= p < at + len(page)}, after(k))) < end:
                foot, goes_on = rest, " ".join(page[rest:end].split())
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
        bare = False
        if foot >= len(page.rstrip()) - 200 or not found:
            loose = _unmarked(page, top, foot, {p - at for p in own if at <= p < at + len(page)})
            if lo < loose < hi:
                x = page[lo:loose].rstrip("\n") + f"\n{LABEL}\n" + page[loose:hi]
            bare = hi <= loose < foot
        body.append(x.rstrip("\n"))
        if bare:
            notes.append(f"PDF page {k + 1} has footnotes without marks: read them with `page`, and see whether one belongs to this paragraph")
        refers = list(dict.fromkeys(_REFERENCE.findall(x)))
        for n in refers:
            note = found.get(n)
            if note and n == last and k + 1 < len(begins) and (goes_on := page_at(k + 1)[3]):
                note += f" [next page:] {goes_on}"
            if note and not _FINISHED.search(note):
                note += " [this note may be cut here: check it with `page`]"
            notes.append(note or f"[fn {n}] was not recognised at the foot of PDF page {k + 1}: read it with `page`, there or on the next page")
        out |= left and (k > first or at + len(page) < b) or bool(set(found) - set(refers))
    return "\f".join(body), notes, out


def _overlaid(page: str) -> bool:
    """Two texts on top of each other: a signature page of the ICC can have both the
    typed text and a machine reading of the scan. The columns then come out with
    words twice ("pursuant / pursuant to", "GUILTY, / GUILTY, under"). Of 23,406
    pages in 31 documents, only such a one has more than 24 % of lines like that."""
    lines = [[w for w in line.split() if re.search(r"\w", w)] for line in re.split(r"\n\s*\[fn ", page)[0].split("\n")]
    lines = [line for line in lines if line]
    n = 0
    for a, b in zip(lines, lines[1:]):
        short, long = sorted((a, b), key=len)
        inside = len(short) < len(long) and short in (long[:len(short)], long[-len(short):])
        n += inside or a != b and a[-1] == b[0] and len(b[0]) > 3
    return n >= 6 and n / len(lines) >= 0.28


def twice(text: str) -> str:
    """The warning that names such pages, or nothing."""
    pages = [i + 1 for i, page in enumerate(text.split("\f")) if _overlaid(page)]
    if not pages:
        return ""
    return (f"TEXT TWICE on PDF page {', '.join(map(str, pages))}: two texts lie on top of each other there, so words come twice, and out of order. "
            "Read the page as an image before you quote. It is often the page with the verdict and the signatures.")
