"""Fetching and reading UN documents: cache, limits, and the commands `para`,
`page` and `grep`. Canonical copy in shared/un-documents/; un-doc and ilc carry
copies (.github/scripts/check-shared.py). Needs columns.py, pdf_text.py and
source_text.py beside it.

The skills are for research lookups, never for crawling: hence GAP and MAX_DOCS,
with no option to go past them (docs/un-doc.md in the repo).

Cache: docs/<name>.pdf|.txt, pages/<hash>.html (TTL), downloads.log
"""
from __future__ import annotations

import bisect
import hashlib
import html
import http.client
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import columns
import pdf_text as pt

MAX_DOCS = 40          # documents downloaded in an hour; no way past it
GAP = 1.0              # seconds between requests
TTL = 86400
MOST = 25_000          # characters of one answer from `para`
NAME, USER_AGENT, OPEN = "", "", None


def configure(name: str, version: str, open_doc) -> None:
    """open_doc(args) takes the document off args.target and gives its text."""
    global NAME, USER_AGENT, OPEN
    NAME, OPEN = name, open_doc
    USER_AGENT = f"{name}-skill/{version} (+https://github.com/StianOby/claude-legal-tools)"


def cache_dir() -> Path:
    if env := os.environ.get(NAME.upper().replace("-", "_") + "_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / NAME
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / NAME
    else:
        p = Path.home() / ".cache" / NAME
    p.mkdir(parents=True, exist_ok=True)
    return Path(os.path.realpath(p))


def note(msg: str) -> None:
    print(f"[note] {msg}")


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(text.encode("utf-8"))  # not write_text: Windows line ends would break the patterns
    os.replace(tmp, p)


def brake(log_name: str, most: int, what: str) -> None:
    log, now = cache_dir() / log_name, time.time()
    try:
        recent = [float(x) for x in log.read_text().split() if now - float(x) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= most:
        wait = int((recent[-most] + 3600 - now) / 60) + 1
        raise SystemExit(f"STOPPED: {most} {what} in the last hour, the limit for this skill (research lookups only). There "
                         f"is no way past it; what is already fetched still works. Next one in {wait} min. Tell the user.")
    write(log, "\n".join(f"{x:.0f}" for x in recent + [now]))


_last = 0.0


def request(url: str) -> bytes | None:
    """The answer's bytes; None when the site has nothing there (404)."""
    global _last
    req = urllib.request.Request(link(url), headers={"User-Agent": USER_AGENT})
    for attempt in (1, 2):
        time.sleep(max(0.0, _last + GAP - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=100) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (401, 403, 405, 429):
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry or look for a way around it. Give the user this "
                                 "link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == 2:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == 2:
                raise SystemExit(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def page(url: str) -> str | None:
    kept = cache_dir() / "pages" / (hashlib.sha256(url.encode()).hexdigest()[:20] + ".html")
    if kept.is_file() and time.time() - kept.stat().st_mtime < TTL:
        return kept.read_text(encoding="utf-8")
    data = request(url)
    if data is None:
        return None
    text = data.decode("utf-8", errors="replace")
    write(kept, text)
    return text


def plain(markup: str) -> str:
    markup = re.sub(r"(?s)<(script|style)\b.*?</\1>|<!--.*?-->", " ", markup)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


TEXT = f".{columns.LAYOUT}.txt"  # a new way of reading does not take an old one's text


def text_file(pdf: Path) -> Path:
    return pdf.with_suffix(TEXT)


def fetch(name: str, url: str) -> tuple[Path, str] | None:
    """(PDF, text), from the cache or the site; None when there is no such PDF."""
    stem = re.sub(r"[^\w.-]+", "_", name)[:90] + "-" + hashlib.sha1(url.encode()).hexdigest()[:6]
    pdf, txt = (cache_dir() / "docs" / (stem + x) for x in (".pdf", TEXT))
    if not (pdf.is_file() and pdf.stat().st_size):
        data = request(url)
        if data is None or b"%PDF" not in data[:1024]:  # the document system answers 200 with a page
            return None
        brake("downloads.log", MAX_DOCS, "documents downloaded")
        pdf.parent.mkdir(parents=True, exist_ok=True)
        tmp = pdf.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, pdf)
    text = text_of(pdf, txt)
    if len(text) < 1500 and _NO_SUCH.search(text):
        pdf.unlink()
        txt.unlink()
        return None
    return pdf, text


# The document system sometimes answers with a PDF that says this.
_NO_SUCH = re.compile(r"does not exist in the Official\s+Document\s+System")


def text_of(pdf: Path, txt: Path) -> str:
    if not (txt.is_file() and txt.stat().st_size):
        write(txt, columns.extract(pdf))
    return txt.read_bytes().decode("utf-8", "replace")


def user_file(path: str) -> tuple[Path, Path, str]:
    """(PDF, text file, text) of a PDF the user has."""
    pdf = Path(path)
    if not pdf.is_file():
        raise SystemExit(f"No such file: {pdf}")
    st = pdf.stat()
    key = hashlib.sha1(f"{pdf.resolve()}{st.st_size}{st.st_mtime}".encode()).hexdigest()[:10]
    txt = cache_dir() / "docs" / f"file-{key}{TEXT}"
    return pdf, txt, text_of(pdf, txt)


def garbled(text: str) -> bool:
    """Whether the PDF's fonts give other characters than they draw
    ("WKH" for "the"): then most words are run together or not words."""
    letters = len(re.findall(r"[^\W\d_]", text))
    control = len(re.findall(r"[\x01-\x06\x0e-\x1f]", text))
    return letters > 500 and control > 0.02 * letters


def warn_scan(pdf: Path, text: str, old: bool) -> None:
    if garbled(text):
        print("UNREADABLE TEXT: this PDF stores its letters in a scrambled code. Do not quote from the text; read its pages as images "
              "(pdftoppm -r 110 -png), or give the user the link.")
    elif pt.is_scan(text):
        print("SCAN WITHOUT TEXT: read its pages as images (pdftoppm -r 110 -png), or give the user the link.")
    elif old:
        print("OLD PRINT, probably a scan: the text is machine-read and can have errors. Check a quotation against the page "
              f"(pdftoppm -r 110 -png -f N -l N {pdf}).")


def link(url: str) -> str:
    return urllib.parse.quote(url, safe="/:?&=%()+,;")


# ---------------------------------------------------------------------------
# Commands


_TOP = r"(?:^|(?<=\f))"  # a line's start, also at the top of a page
_UNIT = re.compile(rf"(?m){_TOP}(\d{{1,2}})(?:\. ?(\d{{1,2}})\.?|\.) +(?=[A-Z\u00c0-\u00dd\u0400-\u042f\u201c\u00ab\"(\[])")
# The heading of an annex or an opinion: a short line, with a capital, so not a
# sentence that happens to break before "individual opinion".
_OPINION = re.compile(rf"(?m){_TOP}[ ]*(?:(?:Annex|ANNEX|Appendix|APPENDIX|Appendice|Anexo)\b[^\n]{{0,30}}$|"
                      r"(?:Individual|Joint|Dissenting|Concurring|Separate|Partly|INDIVIDUAL|JOINT)\b[^\n]{0,60}\b(?:opinion|OPINION)|"
                      r"Opinion (?:individuelle|dissidente|conjointe))")


def units(text: str) -> list[tuple[str, int]]:
    """(label, position) of the paragraphs of a decision that numbers by chapter,
    as the treaty bodies do: 2.9, 2.10, 3, 4.1 ... 9.14, 10. Followed in turn, so
    that lists, notes and annexed opinions with numbers of their own do not
    count. Empty for a document numbered otherwise."""
    out: list[tuple[str, int]] = []
    c = s = 0
    for m in _UNIT.finditer(text):
        if sum("." in x for x, _ in out) >= 8 and _OPINION.search(text, out[-1][1], m.start()):
            break
        a, b = int(m.group(1)), int(m.group(2) or 0)
        if (a == c and s < b <= s + 3) or (a == c + 1 and b <= 2) or (not out and a <= 2 and b <= 1):
            c, s = a, b
            out.append((f"{a}.{b}" if b else str(a), m.start()))
    return out if sum("." in x for x, _ in out) >= 8 else []


def unit_text(text: str, found: list[tuple[str, int]], label: str) -> str:
    at = next((i for i, (x, _) in enumerate(found) if x == label), None)
    if at is None:
        below = [x for x, _ in found if x.startswith(label + ".")]
        return (f"Paragraph {label} is divided: {below[0]} to {below[-1]}. Ask for them one at a time." if below else
                f"No paragraph {label} was recognised; they run from {found[0][0]} to {found[-1][0]}. If it is an annexed opinion's, use `page`.")
    a, last = found[at][1], at + 1 == len(found)
    b = len(text) if last else found[at + 1][1]
    if last:  # signatures and opinions follow without a number
        page_end = text.find("\f", text.find("\f", a) + 1)
        b = page_end if page_end > 0 else b
        if other := _OPINION.search(text, a, b):
            b = other.start()
    pg, printed = text.count("\f", 0, a) + 1, pt.printed_pages(text)
    name = pt.page_name(text, a, printed)
    return (f"[para. {label}, PDF page {pg}{f', printed page {name}' if name else ''}]\n{pt.show_pages(text[a:b], pg)}"
            + ("\n[the last paragraph of the decision itself; opinions annexed to it are not the Committee's]" if last else ""))


def _labels(found: list[tuple[str, int]], spec: str) -> list[str]:
    """"9.11", "9.11-9.14", "8,10": what to show, in the document's own order."""
    names, out = [x for x, _ in found], []
    for part in spec.replace(chr(0x2013), "-").replace(" ", "").split(","):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?", part)
        if not m:
            raise SystemExit(f"Give numbers as 9.11, 9.11-9.14 or 8,10, not {spec!r}.")
        lo, hi = m.group(1), m.group(2) or m.group(1)
        if lo != hi and lo in names and hi in names and names.index(lo) < names.index(hi):
            out += names[names.index(lo):names.index(hi) + 1]
        else:
            if lo != hi:
                note(f"{lo}-{hi}: not both numbers were recognised, so what stands between them is not shown.")
            out += [lo] if lo == hi else [lo, hi]
    return out


def places(text: str) -> list[tuple[int, str]]:
    """(position, name) of a decision's paragraphs and of the opinions annexed to
    it, so that a dissent never looks like the Committee's text."""
    found = units(text)
    if not found:
        return []
    out = [(p, f"para. {x}") for x, p in found]
    last = found[-1][1]
    for m in _OPINION.finditer(text, last):
        if out[-1][1].startswith("NOT") and m.start() - out[-1][0] < 250:
            continue  # "Annex I", then the opinion's own heading
        head = re.sub(r"\s+", " ", re.split(r"\n1\. |\.\n|\f", text[m.start():m.start() + 260].lstrip("\f"))[0]).strip()
        out.append((m.start(), f"NOT THE COMMITTEE'S TEXT, but {head[:150]}"))
    return out


_NUMBER = re.compile(rf"(?m){_TOP}([\dIlS]{{1,2}})[.,] +(?=[^\W\d_]|\([A-Z])")


def in_turn(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """(number, position) of a resolution's paragraphs, which can be only one or
    two: each must follow the one before, with at most two missed. A scan can
    have an S for a 5 and an I or l for a 1. "3. (Same text as paragraph 3 of
    Decision No. 43/1992)." is a paragraph too."""
    out: list[tuple[int, int]] = []
    for m in _NUMBER.finditer(text, start, end):
        n = int(m.group(1).translate(str.maketrans("IlS", "115")))
        if 0 < n - (out[-1][0] if out else 0) <= (3 if m.group(1).isdigit() else 1):
            out.append((n, m.start()))
    return out


def span_text(text: str, start: int, end: int, lo: int, hi: int) -> str:
    """Paragraphs lo-hi of the resolution in text[start:end]."""
    found = in_turn(text, start, end)
    if not found:
        return "No numbered paragraph was recognised in it. It can have none: read it with `page`."
    have, printed, out = dict(found), pt.printed_pages(text), []
    lost = [n for n in range(lo, hi + 1) if n not in have]
    if past := [n for n in lost if n > max(have)]:
        lost = lost[:-len(past)]
        out.append(f"[not recognised: para. {past[0]}{f'-{past[-1]}' if len(past) > 1 else ''}. The last one recognised is {max(have)}: in an old print "
                   "a number can be misread, so see how the text ends before you say that there are no more]")
    if lost:
        out.append(f"[not recognised: para. {', '.join(map(str, lost[:20]))}. Recognised: {', '.join(map(str, have))}. In an old print a number "
                   "can be misread, so look at the page before you say that there is no such paragraph]")
    for i, (n, p) in enumerate(found):
        after = found[i + 1] if i + 1 < len(found) else (n + 1, end)
        if n > hi or after[0] <= lo and n < lo:
            continue
        name = pt.page_name(text, p, printed)
        out.append(f"[para. {n}" + (f"-{after[0] - 1} (a number between was not recognised)" if after[0] > n + 1 else "")
                   + f", PDF page {text.count(chr(12), 0, p) + 1}{f', printed page {name}' if name else ''}]\n"
                   + pt.show_pages(text[p:after[1]], text.count("\f", 0, p) + 1))
    return "\n".join(out)


_NOTES = re.compile(r"\n[^\S\n]*\n(?=(?:\*{1,3} [^\n]+\n(?:[^\n]+\n)*?)?\[fn (?:continued|[^\]\n]{1,6})\] )")  # "* Adopted by ..." can come first
_NOTE_AT = re.compile(r"(?m)^(?:\[fn (continued|[^\]\n]{1,6})\]|(\*{1,3})) ")
_REFERS = re.compile(r"\[fn ([^\]\n]{1,6})\]")
_FOOT = re.compile(r"\n\s*(?:\d{1,4}|(?:\d{1,4}\s+)?GE\.\d\d-\d+(?:\s*\(E\))?(?:\s+\d{1,4})?)\s*$")


def notes_in(x: str) -> tuple[int, list[tuple[str, str]]]:
    """(where the footnotes at the foot of a page begin, [(number or "continued", the note)])."""
    m = _NOTES.search(x)
    if not m:
        return len(x), []
    at = [(n.start(), n.group(1) or n.group(2)) for n in _NOTE_AT.finditer(x, m.end())]
    return m.start(), [(n, x[a:b].rstrip()) for (a, n), b in zip(at, [p for p, _ in at[1:]] + [len(x)])]


def own_notes(shown: str, text: str, page: int = 0) -> str:
    """The paragraphs shown, with the footnotes that they refer to and no
    others: a page's notes stand at its foot, so those of a paragraph higher up
    would be missing, and those of its neighbours come with the last one.
    page: the PDF page that `shown` begins on, if it does not say so itself."""
    sheets, pieces = text.split("\f"), []
    for x in re.split(r"(?m)^(?=\[(?:PDF page|para\.|heading:|the last numbered))", shown):
        if m := re.match(r"\[(?:para\.[^\]\n]*?, )?PDF page (\d+)", x):
            page = int(m.group(1))
        pieces.append((page, x, *notes_in(x)))
    wanted = list(dict.fromkeys((k, n) for k, x, foot, _ in pieces for n in _REFERS.findall(x[:foot])))
    last = lambda k: next((n for n, _ in reversed(notes_in(sheets[k - 1])[1]) if n != "continued"), "") if 0 < k <= len(sheets) else ""  # noqa: E731
    out, left, seen = [], [], set()
    for k, x, foot, notes in pieces:
        kept = []
        for n, note in notes:
            key = (k - 1, last(k - 1)) if n == "continued" else (k, n)
            if key in wanted:
                kept.append(note)
                seen.add((k, n))
            elif re.search(r"[^\W\d_]", note.split(" ", 1)[1] if n[0] == "*" else note.split("]", 1)[1]):
                left.append(f"the end of {key[1]}" if n == "continued" else n)
        out.append(x[:foot] + ("\n\n" + "\n".join(kept) if kept else "") + ("\n" if notes and x.endswith("\n") else ""))
    added, lost = [], []
    for k, n in wanted:
        if (k, n) in seen or not 0 < k <= len(sheets):
            continue
        for label, note in notes_in(sheets[k - 1])[1]:
            if label == n:
                on = notes_in(sheets[k])[1][:1] if n == last(k) and k < len(sheets) else []
                on = [z for y, z in on if y == "continued" and re.search(r"[^\W\d_]", z[14:])]
                added.append(_FOOT.sub("", note) + ("\n[the note goes on on the next page: see it with `page`]" if on else ""))
                break
        else:  # not in a block of its own, or an endnote
            opens = re.compile(rf"(?m)^\[fn {re.escape(n)}\] (?=\S)")
            here = list(opens.finditer(sheets[k - 1]))
            if here and sheets[k - 1].count(f"[fn {n}]") > 1:
                rest = sheets[k - 1][here[-1].start():]
                after = _NOTE_AT.search(rest, 4)
                added.append(_FOOT.sub("", rest[:after.start() if after else len(rest)].rstrip()))
            else:
                far = [i for i, x in enumerate(sheets, 1) if i != k and opens.search(x)]
                lost.append(n + (f" (a note with that number stands on PDF page {far[-1]})" if far else ""))
    return ("".join(out).rstrip() + ("\n\n" + "\n".join(added) if added else "")
            + (f"\n[not recognised at the foot of the page: note {', '.join(lost)}. Look with `page`, also at the end of the document]" if lost else "")
            + (f"\n[left out: footnotes on the same page that the text above does not refer to: {', '.join(dict.fromkeys(left))}. `page` shows them]" if left else ""))


def cmd_para(a) -> None:
    spec = a.target.pop()
    text = OPEN(a)
    dotted, span = re.fullmatch(r"\d+(\.\d+)+", spec), getattr(a, "span", None)
    found = units(text) if not span else []
    if found and not a.part:
        for label in _labels(found, spec):
            print("\n" + own_notes(unit_text(text, found, label), text))
        return
    if dotted:
        print("\n" + own_notes(pt.dotted_text(text, spec), text))
        return
    if span:  # one resolution or opinion of several on the pages
        for lo, hi in pt.ranges(spec):
            print("\n" + own_notes(span_text(text, *span, lo, hi), text))
        return
    for i, (lo, hi) in enumerate(pt.ranges(spec)):
        out = pt.para_text(text, lo, hi, part=a.part, note=not i)
        whole = [m for m in re.finditer(r"(?m)^\[para\. (\d+)", out[:MOST]) if m.start()] if len(out) > MOST and hi > lo else []
        if whole:  # a long range: stop between two paragraphs
            out = out[:whole[-1].start()].rstrip() + f"\n[STOPPED before para. {whole[-1][1]}, enough for one answer: go on with {whole[-1][1]}-{hi}]"
        elif len(out) > MOST:
            out = out[:MOST].rsplit("\n", 1)[0] + "\n[CUT HERE: too long for a paragraph, so probably a text that it introduces. Go on with `page`.]"
        print("\n" + own_notes(out, text))


def between(printed: list) -> dict[int, int]:
    """{index: number} for pages without a printed number (a chapter's first
    page) whose nearest numbered neighbours on both sides agree on it."""
    out, known = {}, [i for i, p in enumerate(printed) if p]
    for i, j in zip(known, known[1:]):
        if 1 < j - i <= 4 and printed[j] - printed[i] == j - i:
            out |= {k: printed[i] + k - i for k in range(i + 1, j)}
    return out


def cmd_page(a) -> None:
    wanted = pt.ranges(a.target.pop())
    text = OPEN(a)
    pages, printed = text.split("\f"), pt.printed_pages(text)
    guessed = between(printed)
    for lo, hi in wanted:
        if a.printed:
            lo, hi = (next((i + 1 for i, p in enumerate(printed) if (p or guessed.get(i)) == x), 0) for x in (lo, hi))
            if not (lo and hi):
                raise SystemExit("No page with that printed number was recognised. Ask by the PDF's own page number, without --printed.")
        for n in range(lo, min(hi, lo + 19, len(pages) - 1) + 1):
            p = printed[n - 1]
            name = f", printed page {p}" if p else f", printed page {guessed[n - 1]}: no number was read on it, but the pages around it give this" if n - 1 in guessed else ""
            print(f"\n[PDF page {n}{name}]\n{pages[n - 1].strip()}")
        if hi > lo + 19 and len(pages) - 1 > lo + 19:
            print(f"\n[STOPPED at PDF page {lo + 19}, at most 20 at a time: go on with {lo + 20}-{min(hi, len(pages) - 1)}]")
        if lo > len(pages) - 1:
            print(f"\nThe PDF has {len(pages) - 1} pages.")


def cmd_grep(a) -> None:
    words = a.target if a.file else a.target[1:]
    a.target = a.target[:1]
    text = OPEN(a)
    grep_in(text, words, a.limit, getattr(a, "where", None))


def grep_in(text: str, words: list[str], limit: int, where: list[tuple[int, str]] | None = None) -> None:
    phrase = " ".join(words)
    if not pt.norm(phrase):
        raise SystemExit("Give the document (in quotation marks) and the phrase; with --file, the phrase only.")
    if chr(0x33FF) < phrase[:1] < chr(0xA000):
        grep_chinese(text, phrase, limit)
        return
    if where := where or places(text):
        grep_placed(text, phrase, limit, where)
        return
    n, found = pt.excerpts(text, phrase, 10 ** 6, heads=True)
    ex, _ = pt.spread(found, limit)
    print(f"\n{pt.times(n)} of {phrase!r}, in {len(found)} places" + (f"; {len(ex)} shown (--limit N shows more):" if len(found) > len(ex) else ":"))
    for x in ex:
        print(f"  - {x}")
    if not ex:
        note("only this form of the words was looked for: try another form, or one word of it.")


def grep_chinese(text: str, phrase: str, limit: int) -> None:
    """Chinese has no spaces between words, and a line can break inside one."""
    at = [i for i, c in enumerate(text) if not c.isspace()]
    flat, printed = "".join(text[i] for i in at), pt.printed_pages(text)
    hits = [m.start() for m in re.finditer(re.escape(re.sub(r"\s+", "", phrase)), flat)]
    print(f"\n{pt.times(len(hits))}" + (f"; the first {limit} (--limit N):" if len(hits) > limit else ":"))
    for h in hits[:limit]:
        pg, pr = text.count("\f", 0, at[h]) + 1, pt.page_name(text, at[h], printed)
        print(f"  - PDF page {pg}{f' (printed {pr})' if pr else ''}: ...{flat[max(h - 30, 0):h + 50]}...")


def grep_placed(text: str, words: str, limit: int, where: list[tuple[int, str]]) -> None:
    """The phrase's places, named by where = [(position, name)], in order."""
    phrase = pt.norm(words)
    flat, at = pt.normed(text)
    printed, starts = pt.printed_pages(text), [p for p, _ in where]
    groups: dict[tuple[int, str], list[tuple[int, str]]] = {}
    rx = re.compile(rf"(?<!\w){re.escape(phrase)}")
    hits = []  # (position, the passage)
    for m in rx.finditer(flat):
        pos = at[m.start()]
        lo, hi = max(at[max(m.start() - 90, 0)], text.rfind("\f", 0, pos) + 1), at[min(m.end() + 110, len(at) - 1)]
        hits.append((pos, text[lo:hi]))
    flat2, at2 = pt.normed(text, loose=True)  # past footnote marks and divided words
    for m in pt.loose_pattern(phrase).finditer(flat2):
        if (pos := at2[m.start()]) not in {p for p, _ in hits}:
            hits.append((pos, text[max(at2[max(m.start() - 90, 0)], text.rfind("\f", 0, pos) + 1):at2[min(m.end() + 110, len(at2) - 1)]]))
    once = {p for p, _ in hits}
    hits = sorted(hits + [(a, cut) for a, _, cut in pt.across(text, rx, 2 * len(phrase) + 80, own=starts) if a not in once])
    for h in hits:
        i = bisect.bisect_right(starts, h[0]) - 1
        groups.setdefault((i, where[i][1] if i >= 0 else f"before {where[0][1]}"), []).append(h)
    print(f"\n{pt.times(len(hits))} of {words!r}, in {len(groups)} place{'s' * (len(groups) != 1)}"
          + (f"; {limit} shown (--limit N):" if len(groups) > limit else ":"))
    for (_, name), hs in list(groups.items())[:limit]:
        pos, cut = hs[0]
        pg, pr = text[:pos].count("\f") + 1, pt.page_name(text, pos, printed)
        print(f"  - {name}, PDF page {pg}{f' (printed {pr})' if pr else ''}{f', {len(hs)} times' if len(hs) > 1 else ''}: ..."
              + re.sub(r"\s+", " ", re.sub(r"(?<=\w)-\n(?=[a-zß-öø-ÿ])", "-", cut)).strip() + "...")
    if hits:
        note("a hit in a footnote is placed under the last paragraph on its page. Read the place before you cite it.")
    else:
        note("only this form of the words was looked for: try another form, or one word of it.")


def add_commands(sub, languages: tuple[str, ...], grep=cmd_grep) -> None:
    """The reading commands; `get` is the skill's own."""
    for name, run, text in (("para", cmd_para, "numbered paragraphs: DOCUMENT 12 | 12-15 | 9.11 | 9.11-9.14"),
                            ("page", cmd_page, "pages: DOCUMENT 34-35"),
                            ("grep", grep, "find a phrase: DOCUMENT WORDS")):
        d = sub.add_parser(name, help=text)
        d.add_argument("target", nargs="+", help="the document in quotation marks, then what to read")
        document_options(d, languages)
        if name == "para":
            d.add_argument("--part", type=int, default=0, help="which part of the document, when the numbers start again")
        if name == "page":
            d.add_argument("--printed", action="store_true", help="the numbers are those printed on the pages")
        if name == "grep":
            d.add_argument("--limit", type=int, default=12)
        d.set_defaults(run=run)


def document_options(d, languages: tuple[str, ...]) -> None:
    d.add_argument("--lang", choices=languages, default="en")
    d.add_argument("--file", help="a PDF the user has, instead of the document")
