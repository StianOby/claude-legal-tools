"""Text of a PDF decision, its numbered paragraphs and its printed pages.
Canonical copy in shared/pdf-text/; the plugins carry copies
(.github/scripts/check-shared.py). Needs source_text.py beside it.

It grew out of itlos.py, which finds paragraphs in its own way, tuned to the
OCR of the Tribunal's scanned volumes, and uses this file for the rest. Text is one string, each page ending in a form
feed, as pdftotext gives it. Why -layout: CLAUDE.md, "PDF text in Cowork".
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

from source_text import SPACES, fold

# ---------------------------------------------------------------------------
# Matching

_QUOTES = {**dict.fromkeys((0x2018, 0x2019, 0x201B, 0xB4, 0x60, 0x2BC), "'"),
           **dict.fromkeys((0x201C, 0x201D, 0x201E, 0xAB, 0xBB), '"'),
           # some PDFs' fonts give these for quotation marks and apostrophes
           0x2015: '"', 0x2016: '"', 0x2017: "'",
           **dict.fromkeys((0x2010, 0x2011, 0x2012, 0x2013, 0x2014), "-"), 0xAD: None}


def norm(s: str) -> str:
    """For matching only: case, accents, quote and dash forms, whitespace."""
    s = unicodedata.normalize("NFKD", fold(s).translate(_QUOTES))
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).casefold().strip()


# A footnote mark inside a sentence: "measure[fn 28] that", "elements,45 the"
_MARK_IN = r"[^\S\n]?\[fn [^\]\n]{1,6}\]|(?<=[a-z\u00df-\u00ff,.;:)\"\u201d\u2019])\d{1,3}(?=\s+[^\W\d_])"


# In the loose reading: a hyphen at a line end, which may or may not be the word's own
DIVIDED = chr(1)


def loose_pattern(phrase: str) -> re.Pattern[str]:
    """For a phrase in the loose reading of normed()."""
    p = norm(phrase)
    return re.compile(r"(?<!\w)" + "".join((rf"(?:[-{DIVIDED}] ?| )?" if c == "-" else re.escape(c)) + (
        f"{DIVIDED}?" if c.isalpha() and p[i + 1:i + 2].isalpha() else "") for i, c in enumerate(p)))


def normed(text: str, loose: bool = False) -> tuple[str, list[int]]:
    """norm(text) and, for each of its characters, the offset in text. A word
    divided at a line end is joined. loose: the other reading, for a second
    search with loose_pattern(): the hyphen at the line end is marked, and
    footnote marks are left out."""
    out, pos, space = [], [], True
    for m in re.finditer((_MARK_IN + "|" if loose else "") + r"(?<=\w)-\n\s*(?=[^\W\d_])|\S|\s", text):
        ch = m.group(0)
        if loose and (ch.lstrip().startswith("[fn ") or len(ch) < 4 and ch.isdigit() and (len(ch) > 1 or re.match(r"\s+[^\W\d_]", text[m.end():m.end() + 9]) and re.match(r"[^\W\d_A-Z]|[,.;:)]", text[max(m.start() - 1, 0):m.start()] or " "))):
            continue
        if loose and len(ch) > 1:
            out.append(DIVIDED)
            pos.append(m.start())
            space = False
            continue
        if len(ch) > 1:
            if not text[m.end()].islower():  # "UNCLOS-\nBased": the hyphen stays
                out += "- "
                pos += [m.start(), m.start() + 1]
                space = True
            continue
        if ch.isspace():
            if not space:
                out.append(" ")
                pos.append(m.start())
            space = True
            continue
        space = False
        for c in unicodedata.normalize("NFKD", ch.translate(_QUOTES)):
            for x in "" if unicodedata.combining(c) else c.casefold():
                out.append(x)
                pos.append(m.start())
    return "".join(out), pos


def excerpts(text: str, phrase: str, most: int = 3, start: int = 0, end: Optional[int] = None,
             printed: Optional[list[Optional[int]]] = None, heads: bool = False, notes: bool = False) -> tuple[int, list[str]]:
    """(occurrences, the first passages with their place), one per paragraph.
    A hyphen in the phrase matches a hyphen, a space or nothing. heads: add
    the nearest heading above each passage. notes: say when a passage is in a
    footnote, instead of giving it the number of the paragraph above."""
    end = len(text) if end is None else end
    t, pos = normed(text[start:end])
    pat = "".join("(?:- ?| )?" if c == "-" else re.escape(c) for c in norm(phrase))
    runs, out, last, n = parts(text, start, end), [], None, 0
    main = _main(text, start, runs)
    printed = printed or printed_pages(text)
    above = headings(text, start, end, [x for r in runs for x in r]) if heads else []
    rx = re.compile(r"(?<!\w)" + pat)
    hits = [(start + pos[m.start()], text[start + pos[max(m.start() - 160, 0)]:start + pos[min(m.end() + 160, len(pos) - 1)]], "")
            for m in rx.finditer(t)] if pat else []
    if pat:
        t2, pos2 = normed(text[start:end], loose=True)
        have = {h[0] for h in hits}
        hits += [(start + pos2[m.start()], text[start + pos2[max(m.start() - 160, 0)]:start + pos2[min(m.end() + 160, len(pos2) - 1)]], "")
                 for m in loose_pattern(phrase).finditer(t2) if start + pos2[m.start()] not in have]
        hits += [(a, cut, _running_on(text, b, printed))
                 for a, b, cut in across(text, rx, 2 * len(phrase) + 80, start, end, {p for r in runs for _, p in r})
                 if a not in {h[0] for h in hits}]
    for a, cut, on in sorted(hits):
        n += 1
        k = bisect_right([p for p, _ in above], a)
        in_heading = k and a < above[k - 1][0] + len(above[k - 1][1])
        where = _place(text, a, runs, main, printed, bool(in_heading))
        if notes and in_note(text, a, frozenset(p for r in runs for _, p in r)):
            where = "IN A FOOTNOTE, " + locate(text, a, [], printed).split(", ", 1)[1]
        unit = where.split(", PDF page")[0] if "para. " in where else where
        if unit != last and len(out) < most:
            out.append((f"[under: {above[k - 1][1]}] " if k else "") + f"{where}{on}: ...{' '.join(cut.split())}...")
        last = unit
    return n, out


# ---------------------------------------------------------------------------
# Phrases that run over a page break

# Between the two halves of the phrase stand footnotes, the page number and the
# next page's running head. They are recognised, not removed from the text:
# `page` and `para` show them.
_NOTE = re.compile(r"\[fn (\d{1,4})\]|\[fn ([*\u2020\u2021]+)\]|(\d{1,4})(?=[.)]?\s|$)|\((\d{1,3})\)|([*\u2020\u2021]{1,3})(?=\s*\w)")
_UNFINISHED = re.compile(r"[^\s.;:?!][\"'\u201d\u2019)\]]*$")


def _key(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip())


@lru_cache(maxsize=4)
def _edges(text: str) -> frozenset[str]:
    """Lines at the edge of three pages or more, whatever numbers they hold:
    "Page 12 of 96", "PCA 86759 12"."""
    n: Counter[str] = Counter()
    for p in text.split("\f"):
        lines = [x for x in p.split("\n") if x.strip()]
        n.update({_key(x) for x in lines[:4] + lines[-3:]})
    return frozenset(x for x, k in n.items() if k >= 3)


def _furniture(line: str, text: str) -> bool:
    return not line.strip() or _key(line) in _edges(text) or bool(re.fullmatch(r"\W*(?:\d{1,4}|[ivxl]{1,7})\W*", line))


def _notes(lines: list[tuple[int, str]], own: set[int]) -> tuple[int, bool]:
    """(index of the page's first footnote, or -1; whether that is certain):
    the longest run of rising numbers at the start of lines, all with a full
    stop or all without, from the first that has its marker in the text above."""
    cand = [(i, int(m.group(1) or m.group(3) or m.group(4) or 0), "()" if m.group(4) else
             x[m.end():m.end() + 1] in (".", ")"), m.group(0).strip("[fn ]()"))
            for i, (at, x) in enumerate(lines) if at not in own and re.search(r"\w", x) and (m := _NOTE.match(x))]
    best: list[tuple[int, str]] = []
    for k in range(len(cand) - 1, -1, -1):
        cur, run = cand[k], [(cand[k][0], cand[k][3])]
        for c in reversed(cand[:k]):
            if c[2] == cur[2] and (cur[1] - 2 <= c[1] < cur[1] or c[1] == cur[1] == 0):
                run.append((c[0], c[3]))
                cur = c
        if len(run) > len(best):
            best = run
    for i, mark in reversed(best):
        above = "\n".join(x for _, x in lines[:i])
        if lines[i][1].startswith("[fn") or re.search(rf"[^\s\d(\[]{re.escape(mark)}(?!\d)", above):
            return i, True
    return (best[-1][0], False) if best else (-1, False)


def _joints(text: str, start: int, end: int, own: set[int]) -> list[tuple[int, int]]:
    """[(where the text of one page ends, where it goes on)]. A page can have
    more than one: when it is not certain what is a footnote, each is tried."""
    out: list[tuple[int, int]] = []
    ends: list[int] = []  # of the page before
    printed, at = printed_pages(text), 0
    for pg, page in enumerate(text.split("\f")):
        lines, off = [], at
        for x in page.split("\n"):
            lines.append((off, x))
            off += len(x) + 1
        at = off
        if at <= start or lines[0][0] >= end:
            continue
        top, seen = 0, 0
        while top < len(lines) and seen < 5 and (_furniture(lines[top][1], text) or seen < 2 and printed[pg] and re.match(
                rf"{printed[pg]} \D|.*\D {printed[pg]}$", lines[top][1])):
            seen += bool(lines[top][1].strip())
            top += 1
        while len(lines) > top and _furniture(lines[-1][1], text):
            lines.pop()
        lines = lines[top:]
        if not any(x.strip() for _, x in lines):  # a blank page: the text goes on after it
            continue
        # or below the first blank line, when a head is misread or stands only on this page
        gap = next((i for i, (_, x) in enumerate(lines[:6]) if not x.strip()), 0)
        below = next((i for i in range(gap, len(lines)) if lines[i][1].strip()), 0) if all(len(x) < 60 for _, x in lines[:gap]) else 0
        out += [(a, lines[i][0]) for i in sorted({0, below}) for a in ends if start <= a and lines[i][0] < end]
        k, certain = _notes(lines, own)
        if k > 0 and not certain and lines[k - 1][1].strip():  # "1839 Treaty" at the start of a line
            k = -1
        cuts = [len(lines)] if k < 1 or not certain else []
        if k > 0:
            cuts.append(k)
            # the end of a note from the page before stands above the first number
            up = next((i for i in range(k - 1, max(k - 12, 0), -1) if not lines[i][1].strip()), 0)
            if up and up < k - 1 and _UNFINISHED.search("\n".join(x for _, x in lines[:up]).rstrip()):
                cuts.append(up)
        if sum(len(x) for _, x in lines) > 40:  # else perhaps a map
            ends = []
        for c in cuts:
            while c and not lines[c - 1][1].strip():
                c -= 1
            if c:
                ends.append(lines[c - 1][0] + len(lines[c - 1][1]))
    return out


@lru_cache(maxsize=8)
def _bodies(text: str, own: frozenset[int]) -> list[tuple[int, int, int]]:
    """(where the text begins, where it ends, where the footnotes end) on each
    page: without its running head and page number. A page whose footnotes are
    not certain has none here, and neither has one where a paragraph follows them."""
    def opens(line: tuple[int, str]) -> bool:
        return line[0] + len(line[1]) - len(line[1].lstrip()) in own

    out, at = [], 0
    for page in text.split("\f"):
        lines, off = [], at
        for x in page.split("\n"):
            lines.append((off, x))
            off += len(x) + 1
        at = off
        top, last = 0, len(lines)
        # a paragraph's line is never a running head, however alike the pages begin
        while top < min(6, last) and _furniture(lines[top][1], text) and not opens(lines[top]):
            top += 1
        while last > top and _furniture(lines[last - 1][1], text) and not opens(lines[last - 1]):
            last -= 1
        k, certain = _notes(lines[top:last], set(own))
        first = lines[top][0] if top < len(lines) else lines[0][0]
        end = lines[last - 1][0] + len(lines[last - 1][1]) if last > top else first
        cut = end
        if k > 0 and certain:
            at_note = lines[top + k]
            n = re.search(r"\d+|[*\u2020\u2021]+", at_note[1]).group()  # type: ignore[union-attr]
            # stricter than _notes(), since this text is left out: "Rec(2006)2" and "1.5" have no footnote mark
            mark = re.compile(rf"(?:[^\W\d_]|(?<!\d)[.,;:]|[\"'\u201d\u2019\u00bb\]]|(?<!\d)\)){re.escape(n)}(?![\d%])(?![.,]\d)")
            if at_note[1].lstrip().startswith("[fn") or mark.search(text[first:at_note[0]]):
                cut = at_note[0]
        out.append((first, end if any(cut <= p < end for p in own) else cut, end))
    return out


def in_note(text: str, pos: int, own: frozenset[int]) -> bool:
    """Whether pos is in a page's footnotes."""
    _, cut, end = _bodies(text, own)[text.count("\f", 0, pos)]
    return cut <= pos < end


def _tidy(text: str, a: int, b: int, own: frozenset[int]) -> tuple[str, list[str], bool]:
    """(text[a:b] without what the page prints around it, its own footnotes,
    whether anything was left out)."""
    body, notes, out = [], [], False
    first = text.count("\f", 0, a)
    for pg in range(first, text.count("\f", 0, b) + 1):
        lo, cut, end = _bodies(text, own)[pg]
        x = text[max(a, lo):min(b, cut)] if max(a, lo) < min(b, cut) else ""
        body.append(x)
        out |= cut < min(b, end) or pg > first
        for m in re.finditer(r"(?ms)^[^\S\n]*(?:\[fn (\d{1,4})\]|\(?(\d{1,4})[.)]?(?=\s)).*?(?=^[^\S\n]*(?:\[fn \d|\(?\d{1,4}[.)]?\s+\S)|\Z)", text[cut:end]):
            n = m.group(1) or m.group(2)
            if re.search(rf"[^\s\d(\[]\s?{n}(?!\d)|\[fn {n}\]", x):
                notes.append(" ".join(m.group(0).split()))
    return "\f".join(body), notes, out


def across(text: str, pattern: re.Pattern, reach: int, start: int = 0, end: Optional[int] = None,
           own: Iterable[int] = ()) -> list[tuple[int, int, str]]:
    """[(start, end, the passage)] of the pattern's matches, over normed() text,
    that run from one page to the next. reach: how many characters of the text
    the match can take up. own: where the numbered paragraphs begin, so that
    their numbers are not taken for footnotes."""
    end = len(text) if end is None else end
    out: dict[int, tuple[int, int, str]] = {}
    for a, b in _joints(text, start, end, set(own)):
        left = text[max(a - reach, start):a]
        flat, pos = normed(left + "\n" + text[b:min(b + reach, end)])
        for m in pattern.finditer(flat):
            s, e = pos[m.start()], pos[m.end() - 1]
            if s < len(left) < e:
                s, e = a - len(left) + s, b + e - len(left) - 1
                out.setdefault(s, (s, e, f"{text[max(s - 160, start):a]} [PDF page {text.count(chr(12), 0, b) + 1}] {text[b:min(e + 161, end)]}"))
    return sorted(out.values())


def _running_on(text: str, pos: int, printed: list[Optional[int]]) -> str:
    name = page_name(text, pos, printed)
    return f", running on to PDF page {text.count(chr(12), 0, pos) + 1}" + (f", printed page {name}" if name else "")


def spread(found: list[str], limit: int) -> tuple[list[str], list[str]]:
    """(passages to show, a line per heading with its number of passages).
    Awards give the parties' arguments first, so the first hits alone would
    favour them: take one from each heading in turn. The table is empty when
    everything is shown."""
    if len(found) <= limit:
        return found, []
    groups: dict[str, list[int]] = {}
    for i, x in enumerate(found):
        groups.setdefault((re.match(r"\[under: (.*?)\] ", x) or ["", "(no heading)"])[1], []).append(i)
    pick: list[int] = []
    depth = 0
    while len(pick) < limit:
        pick += [g[depth] for g in groups.values() if len(g) > depth]
        depth += 1
    return [found[i] for i in sorted(pick[:limit])], [f"{len(g)} under: {h}" for h, g in groups.items()] if len(groups) > 1 else []


# ---------------------------------------------------------------------------
# PDF -> text


def extract(pdf: Path) -> str:
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=False)
        if r.returncode and not r.stdout.strip():  # not a scan: pdftotext could not read the file
            why = r.stderr.decode("utf-8", "replace").strip() or f"exit code {r.returncode}"
            raise SystemExit(f"NO TEXT: pdftotext could not read {pdf} ({why}). This does not mean that the PDF is a scan.")
        text = r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").translate(SPACES)
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"(?m)(?:^|(?<=\f)) +| +$", "", re.sub(r" {2,}", " ", text)))
    try:
        from pypdf import PdfReader  # type: ignore
    except ModuleNotFoundError:
        raise SystemExit("No PDF text tool: install poppler (pdftotext), or `pip install pypdf`.")
    return "".join((p.extract_text() or "") + "\f" for p in PdfReader(str(pdf)).pages).translate(SPACES)


def is_scan(text: str) -> bool:
    return len(text.strip()) < 100 * max(text.count("\f"), 1)


def textless_pages(pdf: Path, text: str) -> list[int]:
    """Pages that hold an image but next to no text: a scan inside an
    otherwise readable PDF, or a map. Blank pages are left out if pdfimages
    can tell."""
    bare = [i for i, p in enumerate(text.split("\f")[:-1], 1) if len("".join(p.split())) < 40]
    if bare and shutil.which("pdfimages"):
        r = subprocess.run(["pdfimages", "-list", str(pdf)], capture_output=True, check=False)
        size: dict[int, float] = {}
        for m in re.finditer(r"(?m)^\s*(\d+)\s+\d+\s.*\s([\d.]+)([BKM])\s+\S+\s*$", r.stdout.decode("ascii", "replace")):
            size[int(m.group(1))] = (size.get(int(m.group(1)), 0)
                                     + float(m.group(2)) * {"B": 1, "K": 1024, "M": 1024 ** 2}[m.group(3)])
        bare = [i for i in bare if size.get(i, 0) > 2000]  # a blank page's scan is smaller
    return bare


def is_ocr(pdf: Path, text: str) -> bool:
    """True when nearly every page is a picture of a page with text laid under
    it: the text was read by a machine, and can have wrong digits and names."""
    pages = max(text.count("\f"), 1)
    if is_scan(text) or not shutil.which("pdfimages"):
        return False
    r = subprocess.run(["pdfimages", "-list", str(pdf)], capture_output=True, check=False)
    full = {m.group(1) for m in re.finditer(r"(?m)^\s*(\d+)\s+\d+\s+\w+\s+(\d+)\s+(\d+)\s", r.stdout.decode("ascii", "replace"))
            if int(m.group(2)) >= 1000 and int(m.group(3)) >= 1400}
    return len(full) >= 0.8 * pages


OCR_TEXT = ("OCR TEXT: the pages are scans, and the text under them was read by a machine. Check every quotation, number and name against the "
            "page image (pdftoppm -r 110 -png) before you give it as exact.")


def printed_pages(text: str) -> list[Optional[int]]:
    """Each page's printed number, from its head or foot, kept only where
    neighbouring pages confirm it."""
    cand = []
    for p in text.split("\f"):
        lines = [x.strip() for x in p.strip().split("\n") if x.strip()]
        cand.append({int(m.group(1)) for x in lines[:3] + lines[-2:]
                     if (m := re.fullmatch(r"(?i)(?:page )?(\d{1,4}) ?(?:of|de|sur|/) ?\d+", x)
                         or re.fullmatch(r"PCA \d+ (\d{1,4})", x) or re.fullmatch(r"\W*(\d{1,4})\W*", x)
                         or re.search(r"\D (\d{1,4})$", x))}
                    | {int(m.group(1)) for x in lines[:2] if (m := re.match(r"(\d{1,4}) \D", x))})
    out: list[Optional[int]] = []
    for i, c in enumerate(cand):
        score = {n: sum(n + d in cand[i + d] for d in (-3, -2, -1, 1, 2, 3) if 0 <= i + d < len(cand)) for n in c}
        best = max(score, key=lambda n: (score[n], -n), default=None)
        out.append(best if best is not None and score[best] >= 2 else None)
    return out


def _core(line: str) -> str:
    """A line without the page number before or after it."""
    return re.sub(r"^\W*\d+(?:\s+|$)|(?:^|\s+)\d+\W*$", "", line.strip())


@lru_cache(maxsize=4)
def _running(text: str) -> frozenset[str]:
    """Running heads and feet: lines at the edge of three pages or more."""
    n: Counter[str] = Counter()
    for p in text.split("\f"):
        lines = [x for x in p.split("\n") if x.strip()]
        n.update({_core(x) for x in lines[:4] + lines[-2:]})
    return frozenset(x for x, k in n.items() if k >= 3) | {""}


def _titled(line: str) -> bool:
    """Capitalised as a title is: most words of four letters or more."""
    words = re.findall(r"[^\W\d_]{4,}", line)
    return bool(words) and 5 * sum(w[0].isupper() for w in words) >= 3 * len(words)


_OWN_LABEL = re.compile(r"(?i)part\s+[ivxl\d]+\W{1,5}page\s+\d+")


def page_name(text: str, pos: int, printed: list[Optional[int]]) -> str:
    """What the page at pos calls itself: "117", or a label as it stands
    ("Part VII - Page 3") where the numbers start again in each part."""
    lines = [x.strip() for x in text[text.rfind("\f", 0, pos) + 1:max(text.find("\f", pos), pos)].split("\n") if x.strip()]
    if label := next((x for x in lines[:3] + lines[-2:] if _OWN_LABEL.fullmatch(x)), None):
        return f'"{label}"'
    pg = text.count("\f", 0, pos)
    return str(printed[pg]) if pg < len(printed) and printed[pg] else ""


_HEADING = re.compile(r"(?!pp?\.)(?:[IVXL]{1,6}\.|[ivxl]{2,6}\.|[A-Za-z]\.|\(?[A-Za-z]{1,4}\)|\d{1,2}(?:\.\d{1,2})*[.)])\s+\S")


_CAPITAL = re.compile(r"\W*\w+\W+[^\W\d_a-z\u00DF-\u00F6\u00F8-\u00FF]")  # a label, then a capital letter


def _alone(text: str, a: int, own: set[int]) -> str:
    """The numbered line at a, with a second or third line, if it is a heading
    in sentence case ("(iii) Legitimate expectations"): it stands alone, with
    nothing right above it, and below it nothing or a numbered paragraph."""
    if not re.search(r"(?:^|\n\s*\n|\f\s*)$", text[max(a - 40, 0):a]):
        return ""
    lines: list[str] = []
    for m in re.finditer(r"([^\n\f]*)(\n|\f|$)", text[a:a + 400]):
        if a + m.start() in own or not m.group(1).strip():
            break
        lines.append(m.group(1).strip())
        if m.group(2) != "\n":
            break
    joined = " ".join(lines)
    ok = len(lines) <= 3 and _CAPITAL.match(joined) and not re.search(r"[.,;:]\W*$|\D\d+$", joined)
    return joined if ok else ""


def _above_paragraph(text: str, a: int, b: int, own: set[int]) -> bool:
    """A title without a number of its own, right above a numbered paragraph."""
    return (bool(re.search(r"(?:^|\n\s*\n|\f\s*)$", text[max(a - 40, 0):a]))
            and re.compile(r"\s*").match(text, b).end() in own)  # type: ignore[union-attr]


def headings(text: str, start: int, end: int, paras: list[tuple[int, int]]) -> list[tuple[int, str]]:
    """[(offset, heading)], guessed from the layout: a short line, capitalised
    as a title, with a letter or number of its own or all in capitals."""
    own, running = {p for _, p in paras}, _running(text)
    notes = _note_lines(text, _candidates(text, 0, None)[0])
    out: list[tuple[int, str]] = []
    before = -9
    for m in re.finditer(r"[^\n\f]+", text[start:end]):
        line, at = m.group(0).strip(), start + m.start() + len(m.group(0)) - len(m.group(0).lstrip())
        if not 5 <= len(line) <= 110 or at in own or at in notes or ";" in line or re.search(r"[.,;:]\W*$", line) or re.search(r"\D\d+$", line) and not re.search(r"(?i)\bno\. ?\d+$", line):
            continue
        capitals, numbered = line.upper() == line, _HEADING.match(line)
        if _core(line) in running:
            continue
        if before == at - 1 and capitals and not numbered and out[-1][1].upper() == out[-1][1]:  # its second line
            out[-1] = (out[-1][0], f"{out[-1][1]} {line}")
        elif numbered and (whole := _alone(text, at, own)):
            out.append((at, whole))
        elif _titled(line) and (capitals or numbered or _above_paragraph(text, at, start + m.end(), own)):
            out.append((at, line))
        else:
            continue
        before = start + m.end()
    return out


# ---------------------------------------------------------------------------
# Numbered paragraphs

# Paragraph numbers stand at the start of a line, but so do numbered lists,
# headings and footnotes. The paragraphs are the longest run of rising
# numbers, where every number skipped costs a little. Whole numbers, so that
# two runs of the same worth tie: _settled() then looks at the lines themselves,
# since the rival can be a table of contents or a quoted clause.
_PARA = re.compile(r"(?:^|(?<=\f))[^\S\n]*[\[(]?(\d{1,4})(?:[.)\]](?!\d)|(?=[^\S\n]+[A-Z\u201c\"]))", re.M)
# "55 The Tribunal", without a full stop, may as well be a footnote: such
# numbers count only in a document that has few of the other kind.
_SURE, _SKIP_COST = 20, 3
# What it costs at most to begin above 1: "Part II" of an award can go on from
# para. 133 (Rhine Chlorides), and must not lose to a list 1-5 after it.
_START_COST = 100


def paragraphs(text: str, start: int = 0, end: Optional[int] = None) -> list[tuple[int, int]]:
    """[(number, offset)] of the numbered paragraphs in text[start:end], in order.
    "(85)" begins at its bracket: else the bracket would end the paragraph
    before, and hide a heading that stands between the two."""
    return _checked(text, start, end)[0]


def bare_numbers(text: str, start: int = 0, end: Optional[int] = None) -> bool:
    """True when paragraphs() went by numbers without a full stop, which can
    be footnotes or a transcript's lines: tell the user to check."""
    return _checked(text, start, end)[1]


def _checked(text: str, start: int, end: Optional[int]) -> tuple[list[tuple[int, int]], bool]:
    out, bare = _chains(text, start, end)
    # Not its paragraphs: a stray list in a transcript or an unnumbered award,
    # or numbers without a full stop with most of them missing (page numbers,
    # footnotes; 48 % or less were there, in about 100 documents). With a full
    # stop they are real even so: published excerpts of an award leave out most.
    if 4 * len(out) < text.count("\f", start, len(text) if end is None else end) or bare and 2 * len(out) < out[-1][0]:
        return [], False
    return out, bare


def parts(text: str, start: int = 0, end: Optional[int] = None) -> list[list[tuple[int, int]]]:
    """Every run of numbered paragraphs, in order. A PDF often holds an award
    and then a dissent or an annexed decision, each numbered from 1."""
    end = len(text) if end is None else end
    main = paragraphs(text, start, end)
    return _other_parts(text, start, main[0][1]) + [main] + _other_parts(text, main[-1][1] + 1, end) if main else []


def _other_parts(text: str, start: int, end: int) -> list[list[tuple[int, int]]]:
    run, bare = _chains(text, start, end)
    if bare or len(run) < 8 or run[0][0] > 3:
        return []
    pages = text.count("\f", run[0][1], run[-1][1]) + 1
    here = [run] if (len(run) >= 15 or pages >= 4) and pages <= 4 * len(run) else []  # else a list in the text
    return _other_parts(text, start, run[0][1]) + here + _other_parts(text, run[-1][1] + 1, end)


def _main(text: str, start: int, runs: list[list[tuple[int, int]]]) -> int:
    """Which part is the document's own: the first with 15 numbers and a third
    of what the longest has, since a dissent can be longer than the award; -1
    when many pages without any number come first. Then the document's own
    numbers are not in the text (they can be images), and those found belong
    to an annex: giving its para. 1 as the award's would be a grave error."""
    if not runs:
        return -1
    most = max(map(len, runs))
    k = next(i for i, x in enumerate(runs) if len(x) == most or len(x) >= max(15, most / 3))
    before = text.count("\f", start, runs[0][0][1])
    return -1 if before > 30 and before > text.count("\f") / 5 else k


NO_NUMBERS = ("No numbered paragraphs in the PDF's text. The page itself may show numbers that the text lacks (they can be images): "
              "look at it as an image (pdftoppm -r 110 -png) before you cite by page only. To find a paragraph there: OCR the left "
              "margin of a page in the middle (pdftoppm, tesseract), see whether its numbers are too high or too low, and halve again.")


def numbering(text: str, start: int = 0, end: Optional[int] = None) -> str:
    """What `get` says about the paragraph numbers."""
    runs = parts(text, start, end)
    if not runs:
        return NO_NUMBERS
    k = _main(text, start, runs)
    out = []
    if k < 0:
        out.append(_OWN_MISSING.format(text.count("\f", start, runs[0][0][1])))
    else:
        lost = missing(runs[k])
        begin = first_number(runs[k])
        out.append(f"Numbered paragraphs: {begin}-{runs[k][-1][0]}" + (" (the numbering goes on from another document)" if begin > 1 else "") + (f"; number not recognised: {', '.join(map(str, lost[:40]))}"
                                                               f"{' ...' if len(lost) > 40 else ''}" if lost else ""))
        if len(lost) > 9:
            out.append("Many numbers are missing: excerpts leave paragraphs out, and a scan can be misread. Check the page image.")
    return "\n".join(out + _thin(text, start, end, runs[max(k, 0)]) + _list_parts(text, runs, k))


_OWN_MISSING = ("THE DOCUMENT'S OWN PARAGRAPH NUMBERS ARE NOT IN THE TEXT: its first {} pages have none, though the page may show them "
                "(they can be images). The numbers found belong to something later in the PDF, such as an annexed decision or an "
                "opinion.")


def has_own_numbers(text: str) -> bool:
    return _main(text, 0, parts(text)) >= 0


def times(n: int) -> str:
    return f"{n} occurrence" + "s" * (n != 1)


def _list_parts(text: str, runs: list[list[tuple[int, int]]], main: int) -> list[str]:
    if len(runs) < 2 and main >= 0:
        return []
    page = [[text.count("\f", 0, r[i][1]) + 1 for i in (0, -1)] for r in runs]
    return ["SEVERAL NUMBERED PARTS (an opinion, an annexed decision, another language, or a list): see what each is before citing it."
            if len(runs) > 1 else "The numbered part:"] + [
        f"  part {i}: para. {r[0][0]}-{r[-1][0]}, PDF pages {p[0]}-{p[1]}" + (" (the one used)" if i - 1 == main else f": --part {i}") + _whose(text, r[0][1])
        for i, (r, p) in enumerate(zip(runs, page), 1)]


_OPINION = re.compile(r"(?i)\b(?:dissenting|separate|concurring|individual) opinion|opini[o\u00F3]n (?:disidente|separada|individual)|"
                      r"opinion (?:dissidente|individuelle)|\bje (?:regrette|ne (?:peux|puis|partage)|me vois)|\bI (?:regret|dissent|am unable|cannot agree|disagree)\b")


def _whose(text: str, at: int) -> str:
    near = _ENTRY.sub("", text[max(at - 300, 0):at + 300])  # a table of contents names the opinions too
    return ", which reads like an opinion, not the decision" if _OPINION.search(near) else ""


def _thin(text: str, start: int, end: Optional[int], run: list[tuple[int, int]]) -> list[str]:
    """A warning when all the numbers stand in a small part of the document."""
    whole = text.count("\f", start, end) if end is not None else text.count("\f", start)
    a, b = (text.count("\f", 0, x) + 1 for x in (run[0][1], run[-1][1]))
    return [f"THE NUMBERS STAND ONLY ON PDF PAGES {a}-{b} of {whole} pages: perhaps a list, not the document's own paragraphs. Look before "
            "you cite them."] if whole >= 20 and 5 * (b - a + 1) < whole else []


def _place(text: str, pos: int, runs: list[list[tuple[int, int]]], main: int, printed: list[Optional[int]], heading: bool) -> str:
    """Where a passage stands, in whichever part it is."""
    k = bisect_right([r[0][1] for r in runs], pos) - 1
    page = locate(text, pos, [], printed).split(", ", 1)[1]
    if k < 0:
        nxt = "before the first numbered paragraph" if runs and main >= 0 else "no paragraph number in the text"
        return f"{nxt}, {page}"
    of = "" if k == main else f" of part {k + 1}"
    run = runs[k]
    if pos > run[-1][1] and text.count("\f", run[-1][1], pos) > _LAST_PAGES:
        return f"after the last numbered paragraph ({run[-1][0]}){of}, {page}"
    after = next((n for n, p in run if p > pos), None) if heading else None
    if after:
        return f"heading above para. {after}{of}, {page}"
    return locate(text, pos, run, printed).replace(", PDF page", f"{of}, PDF page", 1)


# A line of a table of contents: "(3) The Third Complaint   102"
_ENTRY = re.compile(r"(?m)^[^\S\n]*\S[^\n]{2,110}?(?:\.{2,}|[^\S\n]{2,}|(?:\. ){2,}|[^\d\s.,;:] )[^\S\n]*\d{1,3}[^\S\n]*$")


def _is_contents(page: str) -> bool:
    """Five or more lines that end in page numbers, and those rise."""
    ends = [int(re.search(r"\d+", m.group(0)[-6:].replace("\n", " ").split()[-1]).group(0)) for m in _ENTRY.finditer(page)]  # type: ignore[union-attr]
    return len(ends) >= 5 and ends[-1] - ends[0] >= 5 and sum(a <= b for a, b in zip(ends, ends[1:])) >= 0.8 * (len(ends) - 1)


def _candidates(text: str, start: int, end: Optional[int]) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Lines that open with a number: with a full stop or bracket after it, and without."""
    sure, bare = [], []
    end = len(text) if end is None else end
    contents = [(m.start(), m.end()) for m in re.finditer(r"[^\f]+", text[:min(end, start + 60000)]) if _is_contents(m.group(0))]
    # "26. ... is necessary within 24", with "hours" on the next line, is a paragraph even on a page with many
    # headings that end in a number ("Article 34")
    goes_on = re.compile(r"[^\n]*[^\W\d_]{2} \d{1,3}[^\S\n]*\n[^\S\n]*[a-z]")
    for m in _PARA.finditer(text, start, end):
        n = int(m.group(1))
        if 0 < n < 10_000 and not (any(a <= m.start(1) < b for a, b in contents) and _ENTRY.match(text, text.rfind("\n", 0, m.start(1)) + 1)
                                 and not goes_on.match(text, m.start(1))):
            at = m.start(1) - (text[m.start():m.start(1)][-1:] in ("(", "["))
            (sure if text[m.end(1):m.end(1) + 1] in (".", ")", "]") else bare).append((n, at))
    return sure, bare


def _rivals(text: str, start: int, end: Optional[int], runs: list[list[tuple[int, int]]], k: int, wanted: set[int]) -> list[str]:
    """A line for each wanted number of part k that may stand in another place."""
    a = runs[k - 1][-1][1] + 1 if k else start
    b = runs[k + 1][0][1] if k + 1 < len(runs) else end
    own = set(runs[k])
    out = [(n, f"[UNCERTAIN: a line numbered {n} stands on PDF page {text.count(chr(12), 0, o) + 1} too: \"{' '.join(text[o:o + 70].split())} ...\". "
            "One of the two is probably a quoted clause or a list: see which is the document's own]")
           for n, at, o in _chosen(text, _candidates(text, a, b)[0], a)[1] if n in wanted and (n, at) in own]
    return [x for _, x in out[:4]] + ([f"[UNCERTAIN in the same way: {', '.join(str(n) for n, _ in out[4:])}. Ask for one at a time to see the other line]"] if out[4:] else [])


@lru_cache(maxsize=4)
def _pages(text: str) -> list[int]:
    return [0] + [m.end() for m in re.finditer("\f", text)]


def _note_lines(text: str, cand: list[tuple[int, int]]) -> set[int]:
    """The places of footnotes that open as a paragraph does ("24. See ..."):
    the last numbers on their page, in sequence, each a mark in the text above
    them ("documents.24"), and together a series through the document."""
    starts, by_page = _pages(text), {}
    for n, at in cand:
        by_page.setdefault(bisect_right(starts, at) - 1, []).append((n, at))
    notes: list[tuple[int, int]] = []
    for pg, here in sorted(by_page.items()):
        tail: list[tuple[int, int]] = []
        for n, at in reversed(here):
            if tail and n != tail[-1][0] - 1:
                if n < tail[-1][0]:
                    break
                continue  # a number inside a note's text
            if re.search(rf"[^\W\d_][.,;:)\]\"'\u201d\u2019\u00bb]*{n}(?![\d%])(?![.,]\d)", text[starts[pg]:at]):
                tail.append((n, at))
            elif tail:
                break
        notes += tail[::-1]
    steps = sum(0 < b[0] - a[0] <= 3 for a, b in zip(notes, notes[1:]))
    return {at for _, at in notes} if len(notes) >= 8 and steps >= 0.8 * (len(notes) - 1) else set()


def _chosen(text: str, sure: list[tuple[int, int]], start: int) -> tuple[list[tuple[int, int]], list[tuple[int, int, int]]]:
    """_settled(), without the footnotes. They run beside the paragraphs with
    numbers of their own, and a run that changes from one to the other is as
    long as the right one (GREVIO(2026)17: 16 of the first 39 were notes)."""
    out = _settled(text, sure, start)
    if mixed := sum(at in notes for _, at in out[0]) if (notes := _note_lines(text, sure)) else 0:
        without = _settled(text, [x for x in sure if x[1] not in notes], start)
        # With notes in the run, the paragraphs of the same numbers stand elsewhere. If they do not, the "notes" are
        # the paragraphs (a report whose footnotes have no full stop: ECRI on Liechtenstein, 2024). One or two can be
        # lost: a paragraph that is not found is better than a footnote in its place.
        if len(out[0]) - len(without[0]) <= max(2, mixed / 4):
            return without
    return out


def _chains(text: str, start: int, end: Optional[int]) -> tuple[list[tuple[int, int]], bool]:
    sure, bare = _candidates(text, start, end)
    a = _chosen(text, sure, start)[0]
    if len(a) < 40 and len(b := _best_run(bare, start_cost=10 ** 9)) > 3 * max(len(a), 5):
        # not a transcript's line numbers (1-25 on every page) ...
        if len(bare) <= 3 * len(b):
            # ... nor footnotes, whose number is also a mark higher up the page
            marked = sum(bool(re.search(rf"[^\s\d]\s?{n}(?!\d)", text[text.rfind("\f", 0, pos) + 1:pos])) for n, pos in b)
            if marked < 0.3 * len(b):
                return b, True
    return a, False


def _faults(text: str, cand: list[tuple[int, int]], i: int, usual: str) -> tuple[int, bool]:
    """How little the numbered line looks like one of the document's own
    paragraphs, and whether it is a line of a table of contents or a heading."""
    n, at = cand[i]
    m = _PARA.match(text, at)
    stop = min([cand[i + 1][1] if i + 1 < len(cand) else len(text), at + 1500, *(x for x in (text.find("\n\n", at), text.find("\f", at)) if x > 0)])
    item = re.sub(r"\s+", " ", text[m.end() if m else at:stop]).strip(" .)]")
    if re.search(r"\.{4}|(?:\. ){4}|\u2026{2}", text[at:stop]) or re.search(
            r"(?m)[^\d.,;:(]\s\d{1,3}(?:-\d{1,3})?$", text[at:stop].strip() if len(item) < 200 else text[at:stop].strip().split("\n")[0]):
        return 4, True
    before = [x.strip() for x in text[max(at - 700, 0):at].split("\n") if x.strip() and not _furniture(x, text)][-1:]
    above = before[0] if before else ""
    out = 0
    if _style(text, at) != usual:
        out += 3
    if re.search(r":[\"'\u201d\u2019]?$", above) and not re.search(r"(?i)following (?:award|decision|order)\W*:$|(?:sentence|d\u00e9cision) suivante\W*:$", above) or re.match(r"(?i)[\"\u201c\u00ab]?\W*(?:article|art[i\u00ed]culo|section|rule|clause|question)s?\b.{0,40}$", above):
        out += 2
    if re.match(r"[^\W\d_A-Z\u00c0-\u00de]", item):
        out += 1
    if item.endswith(";"):
        out += 1
    line = text[at:stop].strip().split("\n")
    short = len(line) > 1 and len(line[0]) < 38 and not re.search(r"[.,;:]$", line[0]) and line[1][:1].isupper() or len(item) < 70 and not re.search(r"[.;:?!][\"'\u201d\u2019)\]]*\d*$", text[at:stop].strip())
    out += 2 * short + (text.count("\u201c", max(at - 1500, 0), at) > text.count("\u201d", max(at - 1500, 0), at))
    return out if out > 1 else 0, short  # one small sign says nothing


def _style(text: str, at: int) -> str:
    m = _PARA.match(text, at)
    return "" if not m else text[at:m.start(1)].strip() + text[m.end(1):m.end(1) + 1].strip()


def _settled(text: str, cand: list[tuple[int, int]], start: int = 0) -> tuple[list[tuple[int, int]], list[tuple[int, int, int]]]:
    """(the best run, [(number, its place, a rival's place)] where the choice is
    not certain). A clause quoted between paragraphs 2 and 3 can be numbered 1
    and 2, and then its lines are worth as much as the award's own."""
    late = _best_run(cand)
    if len(late) < 3:
        return late, []
    first = dict(_best_run(cand, True))
    usual = Counter(_style(text, at) for _, at in late).most_common(1)[0][0]
    out, doubts = list(late), []
    i = 0
    while i < len(late):
        if first.get(late[i][0]) in (None, late[i][1]):
            i += 1
            continue
        j = i
        while j + 1 < len(late) and first.get(late[j + 1][0]) not in (None, late[j + 1][1]):
            j += 1
        lo, hi = late[i - 1][1] if i else start - 1, late[j + 1][1] if j + 1 < len(late) else len(text)
        here = [k for k, (_, at) in enumerate(cand) if lo < at < hi]
        fault: dict[int, int] = {}
        listed: dict[int, bool] = {}
        for k in here:
            fault[k], listed[k] = _faults(text, cand, k, usual)
            # the later lines of a list share the fault of its first
            if k - 1 in fault and cand[k - 1][0] == cand[k][0] - 1:
                fault[k] = max(fault[k], fault[k - 1] - (cand[k][1] - cand[k - 1][1] > 1500))
        # The way through the numbers with the fewest faults; the later wins a tie.
        # Leaving `late` costs a fault too: else an award and the dissent after it,
        # which parts() keeps apart, would be mixed.
        late_at = {x[1] for x in late[i:j + 1]}
        ways: dict[int, tuple[int, list[int]]] = {-1: (0, [])}
        for n, _ in late[i:j + 1]:
            step = {}
            for k in here:
                if cand[k][0] == n:
                    fits = [w for e, w in ways.items() if e < k]
                    if fits:
                        least = min(fits, key=lambda w: (w[0], [-x for x in w[1]]))
                        step[k] = (least[0] + fault[k] + (cand[k][1] not in late_at), least[1] + [k])
            ways = step
        if ways:
            total, way = min(ways.values(), key=lambda w: (w[0], [-x for x in w[1]]))
            as_is = [k for k in here if cand[k][1] in late_at]
            if total == sum(fault[k] for k in as_is):
                way = as_is
            for x, k in enumerate(way):
                out[i + x] = cand[k]
                rival = min((h for h in here if cand[h][0] == cand[k][0] and h != k and not listed[h]), key=lambda h: fault[h], default=None)
                if rival is not None and fault[rival] <= fault[k] + 1:
                    doubts.append((*cand[k], cand[rival][1]))
        i = j + 1
    return out, doubts


def _best_run(cand: list[tuple[int, int]], first: bool = False, start_cost: int = _START_COST) -> list[tuple[int, int]]:
    """The longest run; of two that are worth the same the later, or the first."""
    if not cand:
        return []
    sign = -1 if first else 1
    # best[j]: the worth of the best run that ends in j. A Fenwick tree holds,
    # for the numbers below n, the best run so far with its skips prepaid.
    size = max(n for n, _ in cand) + 1
    tree: list[tuple[int, int]] = [(-10 ** 9, 0)] * (size + 1)
    best, prev = [], []
    for j, (n, _) in enumerate(cand):
        top, i = (-10 ** 9, 0), n - 1
        while i > 0:
            top = max(top, tree[i])
            i -= i & -i
        on, new = top[0] + _SURE - _SKIP_COST * (n - 1), _SURE - min(_SKIP_COST * (n - 1), start_cost)
        best.append(max(on, new))
        prev.append(sign * top[1] if on > new else -1)
        # the value of a run ending in n, seen from a later number k: best + skip * n
        val, i = (best[j] + _SKIP_COST * n, sign * j), n
        while i <= size:
            tree[i] = max(tree[i], val)
            i += i & -i
    j, out = max(range(len(cand)), key=lambda x: best[x]), []
    while j >= 0:
        out.append(cand[j])
        j = prev[j]
    return out[::-1] if len(out) >= 3 else []


def missing(paras: list[tuple[int, int]]) -> list[int]:
    return sorted(set(range(first_number(paras), paras[-1][0])) - {n for n, _ in paras}) if paras else []


def first_number(paras: list[tuple[int, int]]) -> int:
    """1, or the number a document that goes on from another begins with."""
    return paras[0][0] if paras and paras[0][0] > 30 else 1


def locate(text: str, pos: int, paras: list[tuple[int, int]], printed: list[Optional[int]]) -> str:
    pg = text.count("\f", 0, pos)
    k = bisect_right([p for _, p in paras], pos)
    if not k:
        where = "before the first numbered paragraph" if paras else "no numbered paragraphs"
    elif k < len(paras) and paras[k][0] > paras[k - 1][0] + 1:
        where = f"para. {paras[k - 1][0]}-{paras[k][0] - 1} (number unclear, check the PDF)"
    else:
        where = f"para. {paras[k - 1][0]}"
    where += f", PDF page {pg + 1}"
    return where + (f", printed page {name}" if (name := page_name(text, pos, printed)) else "")


def _own_end(text: str, a: int, b: int) -> int:
    """b, moved back over pages at the end of text[a:b] that hold nothing of
    the passage: a running head, the next heading, a blank page."""
    while (i := text.rfind("\f", a, b)) >= 0:
        lines = [x.strip() for x in text[i + 1:b].split("\n") if _core(x) not in _running(text)]
        ends = any(re.search(r"[.;:?!]\W*\d{0,4}$", x) for x in lines)
        if 0 < len(lines) <= 4 and not ends and _HEADING.match(lines[0]) and _CAPITAL.match(lines[0]):
            b = i  # a heading, perhaps over several lines
            continue
        if len(lines) > 6 or any(re.search(r"[.;:?!][\"'\u201d\u2019)\]]*\s?\d{0,4}$|[)\]\u201d\"] ?\d{1,4}$", x) or len(x) > 50 and not _titled(x)
                                 for x in lines):
            break
        b = i
    return b


def _until(text: str, a: int, b: int, printed: list[Optional[int]]) -> str:
    """" to 118" when the passage ends on another page than it begins."""
    last = a + len(text[a:b].rstrip()) - 1
    if "\f" not in text[a:last]:
        return ""
    if page_name(text, a, printed) and (name := page_name(text, last, printed)):
        return f" to {name}"
    return f" (ends on PDF page {text.count(chr(12), 0, last) + 1})"


def show_pages(chunk: str, first: int) -> str:
    """Mark page breaks inside a passage."""
    parts = chunk.rstrip("\f\n ").split("\f")
    return "".join(p if i == 0 else f"\n[PDF page {first + i}]\n{p}" for i, p in enumerate(parts)).strip()


def ranges(spec: str) -> list[tuple[int, int]]:
    out = []
    for part in spec.replace(chr(0x2013), "-").replace(" ", "").split(","):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m or int(m.group(2) or m.group(1)) < int(m.group(1)):
            raise SystemExit(f"Give numbers as 55, 55-58 or 55,60, not {spec!r}.")
        out.append((int(m.group(1)), int(m.group(2) or m.group(1))))
    return out


# the first page of another document in the same PDF
_COVER = re.compile(r"(?im)^\W*(in the (proceeding|matter|arbitration)|en el (procedimiento|caso)|dans la proc|before the|"
                    r"international cent(re|er) for settlement|centro internacional de arreglo|centre international pour le|"
                    r"permanent court of arbitration|annex(e|es)?\b|anexos?\b|appendix\b|"
                    r"([a-z]+ ){0,2}(dissenting|separate|concurring|individual) opinion|opini[o\u00F3]n (disidente|separada|individual))")
_LAST_PAGES = 3  # so far the last numbered paragraph may run; annexes and opinions come after it


def para_text(text: str, lo: int, hi: int, start: int = 0, end: Optional[int] = None,
              printed: Optional[list[Optional[int]]] = None, part: int = 0, note: bool = True, tidy: bool = False) -> str:
    """Paragraphs lo-hi of text[start:end] with their place, or why they
    cannot be given. printed: the pages' numbers, if the caller knows better
    than printed_pages(). part: which numbered part, if not the main one.
    note: list the parts, if there are several (once per command is enough).
    tidy: without running heads, page numbers and other paragraphs' footnotes."""
    runs = parts(text, start, end)
    if not runs:
        return NO_NUMBERS
    if part > len(runs):
        return f"There are {len(runs)} numbered parts."
    k = part - 1 if part else _main(text, start, runs)
    if k < 0:
        return "\n".join([_OWN_MISSING.format(text.count("\f", start, runs[0][0][1])),
                          "No paragraph is given here, since it would be the wrong document's. Find the page by OCR or `grep`, and look at "
                          "it as an image (pdftoppm -r 110 -png)."] + _list_parts(text, runs, k))
    ps = runs[k]
    heads = _thin(text, start, end, runs[max(k, 0)]) + _list_parts(text, runs, k) if note else []
    if lo > ps[-1][0]:
        at = [m.start() for m in re.finditer(rf"(?m)(?:^|(?<=\f))[^\S\n]*[\[(]?{lo}[.)\]]\s", text[start:end])]
        return "\n".join([f"The last numbered paragraph recognised is {ps[-1][0]}" + (
            f", but a line begins with {lo}. on PDF page {', '.join(str(text.count(chr(12), 0, start + x) + 1) for x in at[:4])}: look there (`page`)." if at else
            f"; there is no para. {lo} in the text.")] + heads)
    printed, own = printed or printed_pages(text), frozenset(p for r in runs for _, p in r)

    def shown_text(a: int, b: int) -> str:
        if not tidy:
            return show_pages(text[a:b], text.count("\f", 0, a) + 1)
        body, notes, cut = _tidy(text, a, b, own)
        return (show_pages(body, text.count("\f", 0, a) + 1).rstrip() + ("\nFootnotes:\n  " + "\n  ".join(notes) if notes else "")
                + ("\n[running heads and the page's other footnotes are left out: `page`]" if cut else "") + "\n")

    out = heads + [""] if heads else []
    found = dict(ps)
    lost = [n for n in range(lo, min(hi, ps[-1][0]) + 1) if n not in found]
    if lost:
        for n in lost:
            at = [m.start() for m in re.finditer(rf"(?m)(?:^|(?<=\f))[^\S\n]*[\[(]?{n}[.)\]]\s+[A-Z\u201c\"]", text[start:end])]
            where = ", ".join(str(text.count("\f", 0, start + x) + 1) for x in at[:4])
            out.append(f"[number {n} not recognised as a paragraph. " + (f"A line begins with {n}. on PDF page {where}: look there (`page`)]" if at else
                                                                        "Its text may stand at the end of the paragraph before: check the PDF]"))
    # an unrecognised number's text runs on from the paragraph before it
    at = max((i for i, (n, _) in enumerate(ps) if n <= lo), default=-1)
    if at < 0:
        out.append(f"[the first number recognised is {ps[0][0]}]")
    shown = [i for i, (n, _) in enumerate(ps) if i == at or lo <= n <= hi]
    out += _rivals(text, start, end, runs, k, {ps[i][0] for i in shown})
    titles = headings(text, ps[shown[0]][1], ps[shown[-1]][1], ps) if len(shown) > 1 else []
    for i in shown:
        a = ps[i][1]
        if i + 1 < len(ps):
            stop = _own_end(text, a, ps[i + 1][1])
            out.append(f"[{locate(text, a, ps, printed)}{_until(text, a, stop, printed)}]\n"
                       + shown_text(a, stop) + ("\n" if i != shown[-1] else ""))
            if i != shown[-1]:  # a heading on a page that was cut off above
                out += [f"[heading: {h}]" for p, h in titles if stop <= p < ps[i + 1][1]]
            continue
        # the last paragraph: what follows it, but not the annexes and opinions
        whole = len(text) if end is None else end
        breaks = [a + m.start() for m in re.finditer("\f", text[a:whole])]
        covers = [p for p in breaks if _COVER.search("\n".join([x for x in text[p + 1:].split("\f", 1)[0].split("\n") if x.strip()][:8]))]
        stop = min([whole] + breaks[_LAST_PAGES:_LAST_PAGES + 1] + covers[:1]
                   + [p for r in runs[k + 1:] if (p := text.rfind("\f", 0, r[0][1])) > a])
        left = len(re.findall(r"\f(?=\s*\S)", text[stop:whole]))
        out.append(f"[{locate(text, a, ps, printed)}]\n" + shown_text(a, stop))
        out.append("[the last numbered paragraph: what follows it is shown, signatures included"
                   + (f"; {left} more pages (annexes, opinions) are left out: `page`]" if left else "]"))
    return "\n".join(out)


def chapter_numbered(text: str) -> str:
    """The last label ("10.33") if the paragraphs are numbered by chapter,
    as some tribunals do, else ""."""
    labels = re.findall(r"(?:^|(?<=\f))[^\S\n]*(\d{1,2}\.\d{1,3})\.?(?=[^\S\n]+[A-Z\u201c\"(])", text, re.M)
    return labels[-1] if len(set(labels)) > max(30, 2 * len(paragraphs(text))) else ""


def dotted_text(text: str, label: str) -> str:
    """A paragraph numbered "4.12", as some tribunals do. The last place where
    the number opens a line, since the table of contents comes first; it runs
    to the next number of its kind."""
    hits = list(re.finditer(rf"(?:^|(?<=\f))[^\S\n]*{re.escape(label)}\.?(?=[^\S\n])", text, re.M))
    if not hits:
        return f"No line starts with {label}: check the numbering in the text."
    depth = label.count(".")
    # "... as held in paragraph / 4.12 above" can begin a line too: take the
    # last place that has the number before or after it nearby
    near = [label.rsplit(".", 1)[0] + "." + str(int(label.rsplit(".", 1)[1]) + d) for d in (-1, 1)]
    good = [h for h in hits if any(re.search(rf"(?:^|(?<=[\n\f]))[^\S\n]*{re.escape(x)}\.?(?=[^\S\n])",
                                             text[max(h.start() - 9000, 0):h.start()] if x == near[0] else text[h.end():h.end() + 9000]) for x in near)]
    if not good:
        pgs = ", ".join(str(text.count("\f", 0, h.start()) + 1) for h in hits[-4:])
        return (f"No paragraph {label} was recognised: a line begins with {label} on PDF page {pgs}, but neither {near[0]} nor {near[1]} stands "
                "near it, so it is probably a reference in the text or a note. Look at the page.")
    hits = good
    a = hits[-1].end() - len(hits[-1].group(0).lstrip())
    nxt = re.compile(rf"(?:^|(?<=\f))[^\S\n]*(\d+(?:\.\d+){{{depth}}})\.?(?=[^\S\n])", re.M)
    want = [int(x) for x in label.split(".")]
    b = next((m.start(1) for m in nxt.finditer(text, hits[-1].end())
              if (k := [int(x) for x in m.group(1).split(".")]) == want[:-1] + [want[-1] + 1]
              or k == [want[0] + 1] + [1] * depth), min(len(text), a + 6000))
    cut = b == a + 6000
    b = _own_end(text, a, b)
    pg, printed = text.count("\f", 0, a), printed_pages(text)
    name = page_name(text, a, printed)
    return (f"[{label}, PDF page {pg + 1}{f', printed page {name}' if name else ''}{_until(text, a, b, printed)}]\n"
            + show_pages(text[a:b], pg + 1) + ("\n[the next number was not recognised: cut after 6,000 characters]" if cut else ""))
