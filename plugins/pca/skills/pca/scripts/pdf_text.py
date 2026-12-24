"""Text of a PDF decision, its numbered paragraphs and its printed pages.
Canonical copy in shared/pdf-text/; the plugins carry copies
(.github/scripts/check-shared.py). Needs source_text.py beside it.

It grew out of itlos.py, which keeps its own version, tuned to the OCR of the
Tribunal's scanned volumes. Text is one string, each page ending in a form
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
from typing import Optional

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


def normed(text: str) -> tuple[str, list[int]]:
    """norm(text) and, for each of its characters, the offset in text. A word
    divided at a line end is joined."""
    out, pos, space = [], [], True
    for m in re.finditer(r"(?<=\w)-\n\s*(?=[a-z])|\S|\s", text):
        ch = m.group(0)
        if len(ch) > 1:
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
             printed: Optional[list[Optional[int]]] = None, heads: bool = False) -> tuple[int, list[str]]:
    """(occurrences, the first passages with their place), one per paragraph.
    A hyphen in the phrase matches a hyphen, a space or nothing. heads: add
    the nearest heading above each passage."""
    end = len(text) if end is None else end
    t, pos = normed(text[start:end])
    pat = "".join("[- ]?" if c == "-" else re.escape(c) for c in norm(phrase))
    runs, out, last, n = parts(text, start, end), [], None, 0
    main = _main(text, start, runs)
    printed = printed or printed_pages(text)
    above = headings(text, start, end, [x for r in runs for x in r]) if heads else []
    for m in re.finditer(r"(?<!\w)" + pat, t) if pat else ():
        n += 1
        k = bisect_right([p for p, _ in above], start + pos[m.start()])
        in_heading = k and start + pos[m.start()] < above[k - 1][0] + len(above[k - 1][1])
        where = _place(text, start + pos[m.start()], runs, main, printed, bool(in_heading))
        unit = where.split(", PDF page")[0] if "para. " in where else where
        if unit != last and len(out) < most:
            cut = text[start + pos[max(m.start() - 160, 0)]:start + pos[min(m.end() + 160, len(pos) - 1)]]
            out.append((f"[under: {above[k - 1][1]}] " if k else "") + f"{where}: ...{' '.join(cut.split())}...")
        last = unit
    return n, out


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


_HEADING = re.compile(r"(?!pp?\.)(?:[IVXL]{1,6}\.|[A-Za-z]\.|\(?[A-Za-z]{1,4}\)|\d{1,2}(?:\.\d{1,2})*[.)])\s+\S")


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
    out: list[tuple[int, str]] = []
    before = -9
    for m in re.finditer(r"[^\n\f]+", text[start:end]):
        line, at = m.group(0).strip(), start + m.start() + len(m.group(0)) - len(m.group(0).lstrip())
        if not 5 <= len(line) <= 110 or at in own or ";" in line or re.search(r"[.,;:]\W*$", line) or re.search(r"\D\d+$", line) and not re.search(r"(?i)\bno\. ?\d+$", line):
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
# two runs of the same worth tie: the tie goes to the later, tighter one, and
# a list of parties numbered 1 to 5 in the front matter loses.
_PARA = re.compile(r"(?:^|(?<=\f))[^\S\n]*[\[(]?(\d{1,4})(?:[.)\]](?!\d)|(?=[^\S\n]+[A-Z\u201c\"]))", re.M)
# "55 The Tribunal", without a full stop, may as well be a footnote: such
# numbers count only in a document that has few of the other kind.
_SURE, _SKIP_COST = 20, 3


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
    """Which part is the document's own: the one with most numbers, but -1
    when many pages without any number come first. Then the document's own
    numbers are not in the text (they can be images), and those found belong
    to an annex: giving its para. 1 as the award's would be a grave error."""
    if not runs:
        return -1
    k = max(range(len(runs)), key=lambda i: len(runs[i]))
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
        out.append(f"Numbered paragraphs: 1-{runs[k][-1][0]}" + (f"; number not recognised: {', '.join(map(str, lost[:40]))}"
                                                               f"{' ...' if len(lost) > 40 else ''}" if lost else ""))
        if len(lost) > 9:
            out.append("Many numbers are missing: excerpts leave paragraphs out, and a scan can be misread. Check the page image.")
    return "\n".join(out + _list_parts(text, runs, k))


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
        f"  part {i}: para. {r[0][0]}-{r[-1][0]}, PDF pages {p[0]}-{p[1]}" + (" (the one used)" if i - 1 == main else f": --part {i}")
        for i, (r, p) in enumerate(zip(runs, page), 1)]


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


def _chains(text: str, start: int, end: Optional[int]) -> tuple[list[tuple[int, int]], bool]:
    sure, bare = [], []
    for m in _PARA.finditer(text, start, len(text) if end is None else end):
        n = int(m.group(1))
        if 0 < n < 4000:
            at = m.start(1) - (text[m.start():m.start(1)][-1:] in ("(", "["))
            (sure if text[m.end(1):m.end(1) + 1] in (".", ")", "]") else bare).append((n, at))
    a = _best_run(sure)
    if len(a) < 40 and len(b := _best_run(bare)) > 3 * max(len(a), 5):
        # not a transcript's line numbers (1-25 on every page) ...
        if len(bare) <= 3 * len(b):
            # ... nor footnotes, whose number is also a mark higher up the page
            marked = sum(bool(re.search(rf"[^\s\d]\s?{n}(?!\d)", text[text.rfind("\f", 0, pos) + 1:pos])) for n, pos in b)
            if marked < 0.3 * len(b):
                return b, True
    return a, False


def _best_run(cand: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not cand:
        return []
    # best[j]: the worth of the best run that ends in j. A Fenwick tree holds,
    # for the numbers below n, the best run so far with its skips prepaid.
    size = max(n for n, _ in cand) + 1
    tree: list[tuple[int, int]] = [(0, -1)] * (size + 1)
    best, prev = [], []
    for j, (n, _) in enumerate(cand):
        top, i = (0, -1), n - 1
        while i > 0:
            top = max(top, tree[i])
            i -= i & -i
        best.append(top[0] + _SURE - _SKIP_COST * (n - 1))
        prev.append(top[1])
        # the value of a run ending in n, seen from a later number k: best + skip * n
        val, i = (best[j] + _SKIP_COST * n, j), n
        while i <= size:
            tree[i] = max(tree[i], val)
            i += i & -i
    j, out = max(range(len(cand)), key=lambda x: best[x]), []
    while j >= 0:
        out.append(cand[j])
        j = prev[j]
    return out[::-1] if len(out) >= 3 else []


def missing(paras: list[tuple[int, int]]) -> list[int]:
    return sorted(set(range(1, paras[-1][0])) - {n for n, _ in paras}) if paras else []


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
              printed: Optional[list[Optional[int]]] = None, part: int = 0, note: bool = True) -> str:
    """Paragraphs lo-hi of text[start:end] with their place, or why they
    cannot be given. printed: the pages' numbers, if the caller knows better
    than printed_pages(). part: which numbered part, if not the main one.
    note: list the parts, if there are several (once per command is enough)."""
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
    heads = _list_parts(text, runs, k) if note else []
    if lo > ps[-1][0]:
        return "\n".join([f"The last numbered paragraph is {ps[-1][0]}; there is no para. {lo}."] + heads)
    printed = printed or printed_pages(text)
    out = heads + [""] if heads else []
    found = dict(ps)
    lost = [n for n in range(lo, min(hi, ps[-1][0]) + 1) if n not in found]
    if lost:
        out.append(f"[number not recognised: {', '.join(map(str, lost))}. The text stands at the end of the paragraph before; "
                   "check the PDF]")
    # an unrecognised number's text runs on from the paragraph before it
    at = max((i for i, (n, _) in enumerate(ps) if n <= lo), default=-1)
    if at < 0:
        out.append(f"[the first number recognised is {ps[0][0]}]")
    shown = [i for i, (n, _) in enumerate(ps) if i == at or lo <= n <= hi]
    titles = headings(text, ps[shown[0]][1], ps[shown[-1]][1], ps) if len(shown) > 1 else []
    for i in shown:
        a = ps[i][1]
        if i + 1 < len(ps):
            stop = _own_end(text, a, ps[i + 1][1])
            out.append(f"[{locate(text, a, ps, printed)}{_until(text, a, stop, printed)}]\n"
                       + show_pages(text[a:stop], text.count("\f", 0, a) + 1) + ("\n" if i != shown[-1] else ""))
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
        out.append(f"[{locate(text, a, ps, printed)}]\n" + show_pages(text[a:stop], text.count("\f", 0, a) + 1))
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
    a = hits[-1].end() - len(hits[-1].group(0).lstrip())
    depth = label.count(".")
    nxt = re.compile(rf"(?:^|(?<=\f))[^\S\n]*(\d+(?:\.\d+){{{depth}}})\.?(?=[^\S\n])", re.M)
    want = [int(x) for x in label.split(".")]
    b = next((m.start(1) for m in nxt.finditer(text, hits[-1].end())
              if (k := [int(x) for x in m.group(1).split(".")]) == want[:-1] + [want[-1] + 1]
              or k == [want[0] + 1] + [1] * depth), min(len(text), a + 6000))
    b = _own_end(text, a, b)
    pg, printed = text.count("\f", 0, a), printed_pages(text)
    name = page_name(text, a, printed)
    return (f"[{label}, PDF page {pg + 1}{f', printed page {name}' if name else ''}{_until(text, a, b, printed)}]\n"
            + show_pages(text[a:b], pg + 1))
