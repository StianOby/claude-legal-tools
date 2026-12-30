"""quote_check.py - compare the quotations of a worklist row with the source.

Used by worklist.py update; it has no command line of its own. It compares
wording and emphasis, and says where in the source the words stand. It never
decides severity, and never says whether the source supports the claim.

Verdicts, best first:

    exact       the words are there (see "Tolerated")
    marks       there, but with other quotation marks inside the quotation
    emphasis    there, but with other italics or bold
    differs     a near match was found; the differences are listed
    not found   no near match

Tolerated, because it is layout or typography and not wording: whitespace,
non-breaking spaces, soft hyphens, ligatures, straight against curly forms of
the same mark, a word broken at a line end, page markers, running heads and
footnotes between two pages, footnote markers, and a final full stop or comma
inside the closing quotation mark (noted). An ellipsis splits a quotation into
parts that must come in order; so does a bracketed insertion.

`receipt_code` must give the same answer as the code in lovdata-pro's
helper (`checkQuotes`): tests/kildesjekk/receipts.json is run through both.
"""

import bisect
import difflib
import re
import unicodedata
from collections import Counter
from pathlib import Path

BREAK = chr(0xE000)        # stands where a line ended in a hyphen; neither a letter nor a space
VERDICTS = ("exact", "marks", "emphasis", "differs", "not found")

_LAYOUT = {0xA0: " ", 0x202F: " ", 0x2009: " ", 0x200B: None, 0xFEFF: None, 0x2010: "-", 0x2011: "-",
           0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl"}
SOFT_HYPHEN = chr(0xAD)
# The same mark, straight or curly. One character for one, so positions hold.
_SAME = {ord(c): "'" for c in "‘’‚‛"}
_SAME.update({ord(c): '"' for c in "“”„‟"})
_ANY = {ord(c): '"' for c in "‘’‚‛“”„‟'«»‹›"}

_DOTS = r"(?:\.\s?\.\s?\.|…)"
GAP = re.compile(r"\[\s*%s\s*\]|\(\s*%s\s*\)|%s|\[[^\]]*\]" % (_DOTS, _DOTS, _DOTS))
NOTE_MARK = re.compile(r"\[(?:fn|en) [^\]\s]{1,8}\]")
# A block of footnotes at the foot of a PDF page: an empty line, then "[fn 12] ..." or "[fn continued] ..."
NOTES = re.compile(r"(?<=\n)([ \t]*\n[ \t]*)(?=\[fn (?:continued|[^\]\s]{1,8})\] )")
NOTE_START = chr(0xE001)   # set before such a block while the lines are read
# Words that courts set in italics, in texts whose italics are lost
ITALIC = re.compile(r"(?i)\b(?:de (?:facto|jure)|opinio juris|vis-[àa]-vis|inter (?:alia|se)|prima facie|mens rea|actus reus|dolus \w+|jus (?:cogens|in bello|ad bellum)"
                    r"|erga omnes|lex (?:specialis|lata|ferenda)|ratione \w+|ex (?:post facto|officio|tunc|nunc)|mutatis mutandis|obiter dict(?:um|a)|ratio decidendi|proprio motu"
                    r"|stare decisis|in (?:dubio pro reo|absentia|casu)|res judicata|travaux pr[ée]paratoires|a contrario|ab initio|pacta sunt servanda|ibid|supra|infra)\b")
OUTER = {("«", "»"), ("»", "«"), ('"', '"'), ("'", "'")}
_ONE = r"(?:«[^«»]*»|“[^“”]*”|„[^„“”]*[“”]|\"[^\"]*\")"
SEVERAL = re.compile(r"\s*%s(?:[\s,;/]*(?:og|and|et|und)?[\s,;/]*%s)+\s*" % (_ONE, _ONE))
HANGING = re.compile(r"(?:og|eller|samt|and|or|und|oder|et|ou|och)(?=\s)")   # "lønns- og": the hyphen stays
FINAL = re.compile(r"[.,](['\"»]*)$")

# Lines that a skill writes between two pages, and the page they name.
MARKERS = (
    (re.compile(r"Side (\d+)"), "p. %s"),
    (re.compile(r"\[s\. ([^\]]+)\]"), "p. %s"),
    (re.compile(r"\[((?:web-)?PDF p\. [^\]]+)\]"), "%s"),
    (re.compile(r"=== (?:printed )?(.+?)(?: \(canvas .*)? ==="), "%s"),
)
PARAGRAPH = re.compile(r"(?:\((\d{1,4})\)|\[(\d{1,4})\]|(\d{1,4})\.) (?=.)")
# "60.6.a Solitary confinement", "18.1. The ...": a rule, a treaty's or a decision's. Not "1.5 million"
DOTTED = re.compile(r"(\d{1,3}[A-Z]?(?:\.\d{1,3}){1,3}(?:\.[a-z])?)\.? (?=[^\W\d_a-z]|[«“\"'‘(\[])")
BARE = re.compile(r"(\d{1,4}) (?=[^\W\d_]|[«“\"'‘(\[])")   # "53 Therefore": the EFTA Court has no full stop
A_RUN = 25   # so many bare numbers in order are paragraphs, not chapters


class Text:
    """A text with its emphasis set aside: `plain`, and in `flags` 1 for
    italic, 2 for bold. `lines` is where each line starts; `marks` the page
    names; `breaks` where a new page begins."""

    def __init__(self, text, *, source=False, copied=False):
        text = unicodedata.normalize("NFC", (text or "").replace("\r\n", "\n").replace("\r", "\n"))
        if source and "\f" in text:   # a web page's notes can stand anywhere
            text = NOTES.sub(lambda m: m.group(1) + NOTE_START, text)
        text = NOTE_MARK.sub("", re.sub("[" + SOFT_HYPHEN + "¬](?=[ \t]*\n)", "-", text)).replace(SOFT_HYPHEN, "")
        if copied:   # "juris- diction": the line end went lost in the copying
            text = re.sub(r"(?<=\w)- (?=[^\W\d_])(?=\S)", lambda m: "-\n" if text[m.end()].islower() and not HANGING.match(text, m.end()) else "- ", text)
        text = text.translate(_LAYOUT)
        self._out, self._flags, self._size = [], bytearray(), 0
        self.lines, self.marks, self.breaks = [], [], []
        self.notes = []   # (start, end) of the footnotes at the foot of each page
        self.pdf = source and "\f" in text
        for n, page in enumerate(text.split("\f")):
            if self.pdf:
                self.marks.append((self._size, "PDF page %d" % (n + 1)))
                self.breaks.append(self._size)
            at = None
            for line in page.split("\n"):
                if NOTE_START in line:
                    line = line.replace(NOTE_START, "")
                    at = len(self.lines) if at is None else at
                self._line(line, source)
            if at is not None and at < len(self.lines):
                self.notes.append((self.lines[at], self._size))
        self.plain, self.flags = "".join(self._out), self._flags
        self.same = self.plain.translate(_SAME)
        self.any = self.plain.translate(_ANY)
        self.emphasised = any(self.flags)
        self._words = self._bare = None

    def _line(self, line, source):
        line = " ".join(line.split())
        if not line:
            return
        if source:
            for pattern, name in MARKERS:
                m = pattern.fullmatch(line)
                if m:
                    self.marks.append((self._size, name % m.group(1)))
                    self.breaks.append(self._size)
                    return
            line = re.sub(r"^(?:#{1,6}|>) ", "", line)
        plain, flags = _emphasis(line)
        if not plain:
            return
        if self._out:
            last = self._out[-1]
            if last.endswith("-") and len(last) > 1 and last[-2].isalnum() and plain[0].isalnum() and not HANGING.match(plain):
                self._out[-1] = last[:-1] + BREAK
            elif last.endswith(" -") and len(last) > 2 and last[-3].isalpha() and plain[0].islower():
                self._out[-1] = last[:-2] + BREAK      # "motsvaren -" + "de", or a dash
                del self._flags[-1:]
                self._size -= 1
            elif not (len(last) > 1 and last[-1] in "–/" and last[-2].isalnum() and plain[0].isalnum()):
                self._out.append(" ")
                self._flags.append(0)
                self._size += 1
        self.lines.append(self._size)
        self._out.append(plain)
        self._flags += flags
        self._size += len(plain)

    def in_notes(self, at):
        """The footnotes that this place stands in, or None."""
        i = bisect.bisect_right(self.notes, (at, float("inf"))) - 1
        return self.notes[i] if i >= 0 and at < self.notes[i][1] else None

    @property
    def size(self):
        return sum(self.words().values())

    def words(self):
        if self._words is None:
            self._words = Counter(re.findall(r"\w+", self.plain.replace(BREAK, "")))
        return self._words

    def has(self, word, times=1):
        return self.words()[word] >= times

    def page(self, at):
        i = bisect.bisect_right([p for p, _ in self.marks], at) - 1
        return self.marks[i][1] if i >= 0 else ""

    def paragraph(self, at):
        """The nearest number that opens a line before `at`: a hint only. When
        the numbers begin again in between ("100." and then the heading "1. The
        judiciary"), both: which of them counts, the reader must see."""
        near = ""
        i = bisect.bisect_right(self.lines, at) - 1
        bare, left = self.bare(), 80
        if self.in_notes(at):   # the number of a note's own line would say nothing
            return ""
        for k in range(i, -1, -1):
            if self.in_notes(self.lines[k]):
                continue
            left -= 1
            if left < 0:
                break
            if bare:   # then "1. The following ..." is a provision quoted in a paragraph
                if self.lines[k] in bare:
                    return bare[self.lines[k]]
                continue
            m = DOTTED.match(self.plain, self.lines[k])
            if m and not near:
                return m.group(1)
            m = PARAGRAPH.match(self.plain, self.lines[k])
            if m and not (m.group(3) and self.plain[m.end()].islower()):   # "22. juli" is a date
                n = next(g for g in m.groups() if g)
                if not near:
                    near = n
                    if int(n) > 20:
                        return n
                elif int(n) > int(near) + 1 and int(n) > 20:
                    return "%s, in a list, under a heading or in a separate opinion after %s" % (near, n)
        return near

    def bare(self):
        """Where paragraphs numbered without a full stop begin: 1, 2, 3 ... in
        order, each before a capital or a mark. Empty if there is no long run."""
        if self._bare is None:
            found, stops = {}, 0
            for start in self.lines:
                m = PARAGRAPH.match(self.plain, start)
                stops += bool(m and int(next(g for g in m.groups() if g)) == stops + 1 and not self.in_notes(start))
                m = BARE.match(self.plain, start)
                if m and int(m.group(1)) == len(found) + 1 and not self.plain[m.end()].islower() and not self.in_notes(start):
                    found[start] = m.group(1)
            # A longer run with full stops: then the bare ones are "12 Case No.: ...", the foot of every page
            self._bare = found if len(found) >= max(A_RUN, stops) else {}
        return self._bare


def _emphasis(line):
    """A line without its asterisks, and a flag per character. Asterisks that
    do not pair up on the line are footnote signs or the like: no emphasis."""
    if "*" not in line:
        return line, bytes(len(line))
    out, flags, state, i = [], bytearray(), 0, 0
    while i < len(line):
        if line[i] == "*":
            n = len(line) - i - len(line[i:].lstrip("*"))
            state ^= {1: 1, 2: 2}.get(n, 3)
            i += n
            continue
        out.append(line[i])
        flags.append(state)
        i += 1
    plain = "".join(out)
    if state:
        flags = bytearray(len(plain))
    lead = len(plain) - len(plain.lstrip())
    plain = plain.strip()
    return plain, flags[lead:lead + len(plain)]


def render(plain, flags):
    """Text and flags back to *italic* and **bold**."""
    out, i = [], 0
    while i < len(plain):
        j = i
        while j < len(plain) and flags[j] == flags[i]:
            j += 1
        run, mark = plain[i:j], "*" * flags[i]
        core = run.strip()
        if mark and core:
            at = run.index(core)
            run = run[:at] + mark + core + mark + run[at + len(core):]
        out.append(run)
        i = j
    return "".join(out)


# --------------------------------------------------------------------------
# the quotations of a cell


def _cut(plain, flags, a, b):
    while a < b and plain[a] == " ":
        a += 1
    while b > a and plain[b - 1] == " ":
        b -= 1
    return plain[a:b], flags[a:b]


def _balanced(inner):
    """«a» og «b» opens and closes with a pair, but not with the same one."""
    depth = 0
    for c in inner:
        depth += (c == "«") - (c == "»")
        if depth < 0:
            return False
    return True


def quotations(cell):
    """The quotations of a "quoted text" cell as (text, flags), without their
    outer quotation marks. Several are separated by " | "."""
    out = []
    for raw in (cell or "").split(" | "):
        t = Text(raw)
        plain, flags = t.plain, t.flags
        if not plain:
            continue
        if SEVERAL.fullmatch(plain):
            out += [_cut(plain, flags, m.start() + 1, m.end() - 1) for m in re.finditer(_ONE, plain)]
            continue
        same = t.same
        if len(same) > 2 and (same[0], same[-1]) in OUTER and (same[0] != "«" or _balanced(same[1:-1])):
            plain, flags = _cut(plain, flags, 1, len(plain) - 1)
        out.append((plain, flags))
    return out


def segments(plain, flags):
    """The parts between ellipses and insertions, each with the gap before it."""
    out, pos, before = [], 0, None
    for m in list(GAP.finditer(plain)) + [None]:
        end = m.start() if m else len(plain)
        a = pos
        if before == "…":     # "….": the full stop of a four-dot ellipsis
            while a < end and plain[a] in ". ":
                a += 1
        text, fl = _cut(plain, flags, a, end)
        gap = None
        if m:
            inner = m.group()[1:-1].strip() if m.group()[0] in "[(" else "…"
            gap = "…" if re.fullmatch(_DOTS, inner) else inner
        if any(c.isalnum() for c in text):
            out.append({"text": text, "flags": fl, "before": before,
                        "glued_left": before not in (None, "…") and plain[pos:pos + 1] != " ",
                        "glued_right": gap not in (None, "…") and plain[end - 1:end] != " "})
            before = gap
        elif gap == "…" or before is None:
            before = gap
        pos = m.end() if m else end
    return out


# --------------------------------------------------------------------------
# finding a part of a quotation in the source


def _pattern(text, between=BREAK + "?"):
    """The text as a pattern in which a word may be broken at a line end."""
    out, i = [], 0
    while i < len(text):
        if text.startswith((" - ", " – "), i):
            out.append("(?:%s|%s)" % (re.escape(text[i:i + 3]), BREAK))
            i += 3
            continue
        if text.startswith("- ", i):
            out.append("(?:- |%s)" % BREAK)
            i += 2
            continue
        c = text[i]
        out.append("[-%s]" % BREAK if c == "-" else "[-%s]?" % BREAK if c == BREAK else re.escape(c))
        i += 1
    return re.compile(between.join(out))


def _whole_words(plain, a, b, seg):
    def inside(i):
        return 0 <= i < len(plain) and (plain[i].isalnum() or plain[i] == BREAK)

    if not seg["glued_left"]:
        if plain[a].isalnum() and inside(a - 1):
            return False
    elif len(seg["before"] or "") == 1 and inside(a - 1) and plain[a - 1].casefold() != seg["before"].casefold():
        return False
    return bool(seg["glued_right"]) or not (plain[b - 1].isalnum() and inside(b))


def occurrences(source, text, seg, how):
    """Every place the text stands in the source, as a list of pieces."""
    plain = getattr(source, how)
    text = text.translate(_SAME if how == "same" else _ANY)
    found = []
    if BREAK in plain or BREAK in text:
        spans = (m.span() for m in _pattern(text).finditer(plain))
    else:
        spans, at = [], plain.find(text)
        while at != -1 and len(spans) < 20000:
            spans.append((at, at + len(text)))
            at = plain.find(text, at + 1)
    for a, b in spans:
        if _whole_words(plain, a, b, seg):
            found.append([(a, b)])
    return found


def spaced(source, text, seg):
    """As occurrences, but a word of the source may have a space inside it, as
    some PDFs' text has ("tru ffet"). It must be the text's fault: the whole
    word stands elsewhere in the source, or a piece of it is no word there."""
    text, found = text.translate(_SAME), []
    if len(text) < 6:
        return found
    for m in _pattern(text, "[ %s]?" % BREAK).finditer(source.same):
        a, b = m.span()
        if not _whole_words(source.same, a, b, seg):
            continue
        ok, at = True, a
        for word in text.split():
            piece = _pattern(word, "[ %s]?" % BREAK).match(source.same, at)
            if not piece:
                ok = False
                break
            at = piece.end()
            while source.same[at:at + 1] == " ":
                at += 1
            core = word.strip(".,;:!?()[]\"'«»")
            if " " in piece.group().strip():
                parts = [x for x in re.findall(r"\w+", piece.group().replace(BREAK, "")) if x.isalpha()]
                ok = ok and (source.has(core) or source.size > 3000 and not all(source.has(x, 2) for x in parts))
        if ok:
            found.append([(a, b)])
    return found


def _skippable(text, limit):
    """Can these lines, at the edge of a page, be a running head, a page
    number or footnotes?"""
    text = text.strip()
    if not text:
        return True
    if text[0].isdigit() or text[0] in "[(*":
        return len(text) <= 4000
    return len(text) <= limit and not text[0].islower()


def across_pages(source, text, seg, how="same"):
    """The text split over a page break, with whole lines (a running head, a
    page number, footnotes) between its two pieces."""
    plain, text = getattr(source, how), text.translate(_SAME if how == "same" else _ANY)
    starts = {}
    for m in re.finditer(r"\w+", text):
        for k in range(m.start(), m.end()):
            starts.setdefault(text[k:m.end()], []).append(k)
    found = []
    for page in source.breaks:
        first = bisect.bisect_left(source.lines, page)
        for at in source.lines[first:first + 7]:
            if at - page > 300 or not _skippable(plain[page:at], 300):
                break
            word = re.compile(r"\W?(\w+)").match(plain, at)
            if not word:
                continue
            for k in starts.get(word.group(1), []):
                if k == 0:
                    continue
                k -= word.start(1) - at if text[k - 1:k] == plain[at] else 0
                head, tail = text[:k].rstrip(), text[k:]
                if not head:
                    continue
                broken = k and text[k - 1].isalnum() and text[k].isalnum() or head.endswith("-")
                b = _pattern(tail).match(plain, at)
                if not b:
                    continue
                foot = source.in_notes(page - 2)   # all of a page's footnotes, however long
                floor = max(0, (foot[0] if foot else page - 4000) - len(head) - 200)
                for a in _pattern(head[:-1] if head.endswith("-") else head).finditer(plain, floor, page):
                    end = a.end()
                    cut = re.compile("%s| ?-" % BREAK).match(plain, end)
                    if broken and not cut:
                        continue
                    rest = (cut.end() if broken else end) + 1
                    if broken and plain[rest - 2] == BREAK:   # there is no space after it
                        rest -= 1
                    if rest < page - 1 and rest not in source.lines:
                        continue
                    if (foot and foot[0] == rest or _skippable(plain[rest:page], 60)) and _whole_words(plain, a.start(), end, dict(seg, glued_right=True)) \
                            and _whole_words(plain, at, b.end(), dict(seg, glued_left=True, before=None)):
                        found.append([(a.start(), end), (at, b.end())])
    return found


def _words(plain, a, b, wanted=()):
    """(word, start, end) in plain[a:b]; a broken word as the quotation has it."""
    out = []
    for m in re.compile(r"\S+").finditer(plain, a, b):
        w = m.group()
        if BREAK in w:
            w = w.replace(BREAK, "-") if w.replace(BREAK, "-") in wanted else w.replace(BREAK, "")
        out.append((w, m.start(), m.end()))
    return out


def nearest(source, text):
    """The stretch of the source most like the text, the differences, and where else the source is just as like it."""
    plain, text = source.same, text.translate(_SAME).replace(BREAK, "")
    mine = [(m.group(), m.start()) for m in re.finditer(r"\S+", text)]
    words = [w for w, _ in mine]
    votes = Counter()
    for size in (3, 2, 1):
        picks = range(0, len(mine) - size + 1, max(1, len(mine) // 60))
        for i in picks:
            piece = " ".join(words[i:i + size])
            if size == 1 and len(piece) < 4:
                continue
            at, n = plain.find(piece), 0
            while at != -1 and n < 200:
                votes[(at - mine[i][1]) // 80] += size
                at, n = plain.find(piece, at + 1), n + 1
        if votes:
            break
    if not votes and len(words) <= 3:
        for w in set(difflib.get_close_matches(max(words, key=len), set(re.findall(r"[^\s%s]+" % BREAK, plain)), 3, 0.6)):
            votes[(plain.find(w) - text.find(max(words, key=len))) // 80] += 1
    best, places = None, []
    for bucket, _ in votes.most_common(5):
        slack = 120 + len(text) // 4
        a, b = max(0, bucket * 80 - slack), min(len(plain), bucket * 80 + 80 + len(text) + slack)
        while a > 0 and plain[a - 1] != " ":
            a -= 1
        while b < len(plain) and plain[b] != " ":
            b += 1
        theirs = _words(plain, a, b, words)
        got = _align(theirs, words)
        if got:
            places.append((sum(max(len(d["quotation"].split()), len(d["source"].split())) for d in got[3]), got[1]))
        if got and (best is None or got[0] > best[0]):
            best = got
    if not best:
        return None
    least = next(n for n, at in places if at == best[1])   # words that differ there
    return best + (sorted({at for n, at in places if n <= least and at != best[1]}),)


def _trimmed(run, words):
    """A run of source words whose first and last word lose the punctuation
    that the quotation leaves outside: "territorial;" for "territorial"."""
    run = list(run)
    w, a, b = run[-1]
    if w != words[-1] and w.startswith(words[-1]) and not any(c.isalnum() for c in w[len(words[-1]):]):
        run[-1] = (words[-1], a, b - (len(w) - len(words[-1])))
    w, a, b = run[0]
    if w != words[0] and w.endswith(words[0]) and not any(c.isalnum() for c in w[:-len(words[0])]):
        run[0] = (words[0], a + len(w) - len(words[0]), b)
    return run


def _differences(run, words):
    ops = difflib.SequenceMatcher(None, [w for w, _, _ in run], words, autojunk=False).get_opcodes()
    return [{"quotation": " ".join(words[j1:j2]), "source": " ".join(w for w, _, _ in run[i1:i2]),
             "after": " ".join(w for w, _, _ in run[max(0, i1 - 4):i1])}
            for t, i1, i2, j1, j2 in ops if t != "equal"]


def _align(theirs, words):
    """(likeness, start, end, differences) for the best run of source words."""
    if not theirs:
        return None
    if len(words) <= 3:
        want, runs = " ".join(words), []
        for n in {max(1, len(words) - 1), len(words), len(words) + 1}:
            for i in range(len(theirs) - n + 1):
                run = _trimmed(theirs[i:i + n], words)
                ratio = difflib.SequenceMatcher(None, " ".join(w for w, _, _ in run), want, autojunk=False).ratio()
                runs.append((ratio, -abs(n - len(words)), -i, run))
        ratio, _, _, run = max(runs, key=lambda r: r[:3]) if runs else (0, 0, 0, [])
        if ratio < 0.7:
            return None
    else:
        ops = difflib.SequenceMatcher(None, [w for w, _, _ in theirs], words, autojunk=False).get_opcodes()
        same = [op for op in ops if op[0] == "equal"]
        ratio = sum(op[2] - op[1] for op in same) / len(words)
        if ratio < 0.5:
            return None
        # The run starts and ends about where the quotation does: try the
        # places near there, and keep the one with the fewest differences.
        core = max(same, key=lambda op: op[2] - op[1])
        first, last = core[1] - core[3], core[2] + len(words) - core[4]
        starts = range(max(0, min(core[1], first - 12)), min(core[1], max(0, first + 12)) + 1)
        ends = range(min(len(theirs), max(core[2], last - 12)), min(len(theirs), max(core[2], last + 12)) + 1)

        def cost(run, part):
            return sum(max(len(d["quotation"].split()), len(d["source"].split())) for d in _differences(run, part))

        def missed(run, part):   # "where relevant scientific" for "where scientific": a word left out, not another word
            return sum(len(d["quotation"].split()) for d in _differences(run, part))

        def rank(run, part):
            return cost(run, part), missed(run, part)

        end = min(ends, key=lambda j: (rank(_trimmed(theirs[core[1]:j], words[core[3]:]), words[core[3]:]), abs(j - last)))
        start = min(starts, key=lambda i: (rank(_trimmed(theirs[i:core[2]], words[:core[4]]), words[:core[4]]), abs(i - first)))
        run = _trimmed(theirs[start:end], words)
    return ratio, run[0][1], run[-1][2], _differences(run, words)


def _note_number(diff):
    """A PDF prints the footnote number onto the word: "State12"."""
    q = diff["quotation"]
    m = re.fullmatch(re.escape(q) + r"\d{1,3}", diff["source"]) if q else None
    return bool(m) and not q[-1].isdigit() and (len(q) > 2 or not q[-1].isalnum())


def _chains(places):
    """The ways to place the parts in order, tightest first."""
    if len(places) == 1:
        return [[p] for p in places[0]]
    starts = [[p[0][0] for p in ps] for ps in places]
    out = []
    for first in places[0]:
        chain, end = [first], first[-1][1]
        for ps, at in zip(places[1:], starts[1:]):
            i = bisect.bisect_left(at, end)
            if i == len(ps):
                break
            chain.append(ps[i])
            end = ps[i][-1][1]
        else:
            out.append(chain)
    return sorted(out, key=lambda c: c[-1][-1][1] - c[0][0][0])


def compare(quotation, source):
    """Compare one (text, flags) with a source Text."""
    q_plain, q_flags = quotation
    result = {"verdict": "exact", "differences": [], "notes": [], "source_text": "", "pages": [],
              "paragraph": "", "outside": 0}
    segs = segments(q_plain, q_flags)
    if not segs:
        result["verdict"] = "not found"
        return result
    places, wrong, marks = [], {}, False
    for n, seg in enumerate(segs):
        texts = [seg["text"]]
        if n == len(segs) - 1 and seg["glued_right"] is False and FINAL.search(seg["text"].translate(_SAME)):
            m = FINAL.search(seg["text"].translate(_SAME))
            texts.append(seg["text"][:m.start()] + seg["text"][m.start() + 1:])
        got = []
        for how in ("same", "pages", "spaced", "any", "any pages"):
            for k, text in enumerate(texts):
                if how == "spaced":
                    got = spaced(source, text, seg)
                elif how.endswith("pages"):
                    got = across_pages(source, text, seg, "same" if how == "pages" else "any")
                else:
                    got = occurrences(source, text, seg, how)
                if got:
                    if how == "spaced":
                        result["notes"].append("stray spaces inside words of the source's text ignored")
                    marks = marks or how.startswith("any")
                    if k:
                        result["notes"].append("the source has no %s there" % ("comma" if FINAL.search(
                            texts[0].translate(_SAME)).group()[0] == "," else "full stop"))
                        seg["flags"] = seg["flags"][:m.start()] + seg["flags"][m.start() + 1:]
                        seg["text"] = text
                    break
            if got:
                break
        if not got:
            near = min((x for x in (nearest(source, t) for t in texts) if x), key=lambda x: len(x[3]), default=None)
            if near and any(_note_number(d) for d in near[3]):
                near = near[:3] + ([d for d in near[3] if not _note_number(d)],) + near[4:]
                result["notes"].append("footnote number in the source's text left out")
            if near and near[3]:
                wrong[n] = near[3]
                if near[4]:
                    result["notes"].append("just as close at: %s. See which is the place cited" % ", ".join(
                        "%s (last paragraph number before it: %s)" % (source.page(x) or "another place", source.paragraph(x) or "none") for x in near[4]))
            elif not near:
                wrong[n] = [{"quotation": seg["text"], "source": "", "after": ""}]
            got = [[near[1:3]]] if near else []
        places.append(got)

    if not any(places):
        result["verdict"] = "not found"
        return result
    placed = [p for p in places if p]
    chains = _chains(placed)
    if source.emphasised and not wrong:   # of several places, those with the same emphasis
        chains = [c for c in chains if _same_emphasis(source, segs, c)] or chains
    if wrong or not chains:
        result["verdict"] = "differs"
        for n in sorted(wrong):
            result["differences"] += wrong[n]
        if not chains:
            result["notes"].append("the parts stand in the source, but not in this order")
        chain = chains[0] if chains else [p[0] for p in placed]
    else:
        chain = chains[0]
        if marks:
            result["verdict"] = "marks"
    result["source_text"] = _shown(source, chain, segs if len(placed) == len(segs) else None, q_plain)
    ends = sorted(piece for place in chain for piece in place)
    result["outside"] = len(re.findall(r"\w+", source.plain[:ends[0][0]] + " " + source.plain[ends[-1][1]:]))
    for c in (chains or [chain])[:6]:
        page = source.page(c[0][0][0])
        if page and page not in result["pages"]:
            result["pages"].append(page)
    result["paragraph"] = source.paragraph(chain[0][0][0])
    if len(segs) == 1 and len(chains) > 1:
        result["notes"].append("the words occur %d times" % len(chains))
    if chains and len(segs) > 1:
        for seg, a, b in zip(segs[1:] if len(placed) == len(segs) else [], chain, chain[1:]):
            gap = source.plain[a[-1][1]:b[0][0]].strip()
            if seg["before"] == "…" and len(gap) > 1500:
                result["notes"].append("the ellipsis leaves out %d characters" % len(gap))
            elif seg["before"] != "…" and len(gap) > 1:
                result["notes"].append("[%s] stands for «%.150s»%s" % (
                    seg["before"], gap, " and more: is an ellipsis missing?" if len(gap) > 150 else ""))
    for place in chain:
        if len(place) == 2:
            gap = source.plain[place[0][1]:place[1][0]].strip(" " + BREAK)
            result["notes"].append("crosses a page break; lines skipped there: «%.200s»" % gap if gap else "crosses a page break")

    if result["verdict"] in ("exact", "marks") and not wrong:
        if source.emphasised:
            if not _same_emphasis(source, segs, chain):
                result["verdict"] = "emphasis"
        elif any(q_flags):
            result["notes"].append("the source's text shows no emphasis, so the quotation's could not be compared")
        elif m := ITALIC.search(q_plain):
            result["notes"].append("the source's text shows no emphasis, and «%s» is often in italics: see the page image" % m.group())
        several = len(chains) > 1   # then the reader must see which place each continuation belongs to
        for c in chains[:4]:
            if rest := _goes_on(source, c[-1][-1][1], segs[-1]):
                at = " at %s (last paragraph number before it: %s)" % (source.page(c[0][0][0]) or "another place", source.paragraph(c[0][0][0]) or "none")
                result["notes"].append("the source's sentence goes on%s: «%s»" % (at if several else "", rest))
    return result


def _goes_on(source, end, seg):
    """The rest of the sentence that a longer quotation stops in, at most 250 characters."""
    if len(seg["text"].split()) < 8 or re.search(r"[.!?:;]\W*$", seg["text"]) or seg["glued_right"]:
        return ""
    foot = next((n for n in source.notes if end <= n[0] < end + 600), None)   # not into the footnotes
    rest = source.plain[end:foot[0] if foot else end + 600].replace(BREAK, "")
    if re.match(r"[^\w ]*[.!?:;][^\w ]*(?: |$)", rest):
        return ""
    stop = re.search(r"(?:[^\W\d_]{3,}\W?|\w\))[.!?][^\w ]*(?= [^a-zæøå]|$)", rest)
    rest = rest[:stop.end()] if stop else rest
    if len(re.findall(r"\w+", rest)) < 3:
        return ""
    return rest.strip(" ,") if len(rest) <= 250 else rest[:250].rsplit(" ", 1)[0].strip(" ,") + " …"


def _same_emphasis(source, segs, chain):
    for seg, place in zip(segs, chain):
        theirs = [source.flags[i] for a, b in place for i in range(a, b) if source.plain[i].isalpha()]
        mine = [f for c, f in zip(seg["text"], seg["flags"]) if c.isalpha()]
        if theirs != mine:
            return False
    return True


def _shown(source, chain, segs, quotation):
    """The source's own words for the parts, with […] for what was left out."""
    def piece(a, b):
        text, flags = [], []
        for i in range(a, b):
            c = source.plain[i]
            if c == BREAK:
                left, right = re.search(r"\w*$", source.plain[a:i]).group(), re.match(r"\w*", source.plain[i + 1:b]).group()
                if left + "-" + right not in quotation:
                    continue
                c = "-"
            text.append(c)
            flags.append(source.flags[i])
        return render("".join(text), flags)

    out = ""
    for n, place in enumerate(chain):
        if n:
            gap = source.plain[chain[n - 1][-1][1]:place[0][0]]
            if gap.strip() and (segs is None or segs[n]["before"] == "…" or len(gap) > 120):
                gap = " […] "
            out += gap.replace(BREAK, "")
        out += piece(*place[0])
        if len(place) == 2:
            out += ("" if re.compile("%s| ?-" % BREAK).match(source.plain, place[0][1]) else " ") + piece(*place[1])
    if chain and segs and segs[0]["glued_left"] and chain[0][0][0] and source.plain[chain[0][0][0] - 1].isalnum():
        out = source.plain[chain[0][0][0] - 1] + out
    return out


# --------------------------------------------------------------------------
# receipts from lovdata-pro's checkQuotes


def receipt_code(path, pages, note, quotation):
    """FNV-1a over UTF-16 units, as the helper computes it."""
    kept = [(c, f) for c, f in zip(quotation[0].translate(_SAME), quotation[1]) if c != BREAK]
    text, flags = "".join(c for c, _ in kept), "".join(str(f) for _, f in kept)
    data = "|".join(("LP1", path, pages, note, text, flags)).encode("utf-16-le")
    h = 0x811C9DC5
    for i in range(0, len(data), 2):
        h = ((h ^ (data[i] | data[i + 1] << 8)) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % h


def read_receipt(receipt, quotation):
    """The result a receipt stands for, or None when it is for other words."""
    parts = str(receipt).strip().split("|")
    if len(parts) != 5 or parts[0] != "LP1" or receipt_code(*parts[1:4], quotation) != parts[4]:
        return None
    return {"verdict": "exact", "differences": [], "source_text": render(*quotation), "paragraph": "", "outside": 0,
            "notes": ["the source has no such final punctuation"] if parts[3] == "final" else [],
            "pages": ["p. " + p for p in parts[2].split(",") if p], "path": parts[1]}


# --------------------------------------------------------------------------
# a row


class EvidenceError(Exception):
    pass


_files = {}


def read_file(path):
    p = Path(path).expanduser()
    try:
        stamp = (str(p), p.stat().st_mtime_ns, p.stat().st_size)
        if stamp not in _files:
            raw = p.read_bytes()
            if raw[:5] == b"%PDF-" or b"\0" in raw[:2000]:
                raise EvidenceError("%s is not a text file; give the text the skill saved, or make one with pdftotext -layout" % p.name)
            text = raw.decode("utf-8-sig", errors="replace")
            if not text.strip():
                raise EvidenceError("%s is empty" % p.name)
            _files[stamp] = Text(text, source=True)
        return _files[stamp]
    except OSError as e:
        raise EvidenceError("cannot read the text file %s: %s" % (path, e.strerror or e))


def compare_cell(cell, files=(), found=(), receipts=()):
    """One result per quotation of the cell. A receipt or a file is better
    evidence than a copied passage, which counts only when they lack the words."""
    texts = [(Path(f).name, read_file(f)) for f in files]
    copied = Text("\n[…]\n".join(found), source=True, copied=True) if any(f.strip() for f in found) else None
    out = []
    for quotation in quotations(cell):
        best = None
        for receipt in receipts:
            got = read_receipt(receipt, quotation)
            if got:
                best = dict(got, method="Lovdata Pro tab", name=got["path"])
                break
        for name, text in texts if best is None else ():
            got = dict(compare(quotation, text), method="source file", name=name)
            if best is None or VERDICTS.index(got["verdict"]) < VERDICTS.index(best["verdict"]):
                best = got
        if copied and (best is None or best["verdict"] == "not found"):
            best = dict(compare(quotation, copied), method="copied passage", name="")
        out.append(dict(best or {"method": None}, quotation=render(*quotation)))
    return out


def describe(result, limit=4):
    """The verdict in words, with the differences."""
    def one(d):
        after = " (after «%s»)" % d["after"] if d["after"] else ""
        if not d["source"]:
            return "«%.200s» is not in the source%s" % (d["quotation"], after)
        if not d["quotation"]:
            return "the source also has «%.200s»%s" % (d["source"], after)
        return "quotation «%.200s», source «%.200s»%s" % (d["quotation"], d["source"], after)

    verdict = {"marks": "other quotation marks inside the quotation", "emphasis": "other emphasis"}.get(
        result["verdict"], result["verdict"])
    diffs = [one(d) for d in result["differences"][:limit]]
    if len(result["differences"]) > limit:
        diffs.append("%d more" % (len(result["differences"]) - limit))
    if result["verdict"] in ("marks", "emphasis"):
        diffs.append("source: %.300s" % result["source_text"])
    return verdict + (": " + "; ".join(diffs) if diffs else "")
