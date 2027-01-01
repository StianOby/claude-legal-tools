#!/usr/bin/env python3
"""iusct.py - the Iran-United States Claims Tribunal, from its own site
(iusct.com), with citations of its Reports (Iran-U.S. C.T.R.) matched through
Cambridge's table of cases. Stdlib only, and `pdftotext` (poppler). How the
sites behave: docs/iusct.md in the repo.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import io
import os
import re
import sys
import time
from bisect import bisect_right
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import ctr  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import sources as src  # noqa: E402
from sources import Doc  # noqa: E402

VERSION = "0.1.5"
PAGE = 20  # documents shown at a time
LIMIT = 100  # documents downloaded in an hour; more needs the user's word (--bulk)

# One column throughout; a list of the parties' representatives could look like two.
columns._gutter = columns._columns_in_part = lambda lines, width: None
_by_place = columns.extract


def extract(pdf: Path) -> str:
    """Most files are scans, and in one that lies askew columns.py takes a line for
    two or three. For those pdftotext's own -layout, without the spaces it aligns with."""
    text = _by_place(pdf)
    return re.sub(r"(?<=\S)[^\S\n\f]{2,}(?=\S)", " ", pt.extract(pdf)) if pt.is_ocr(pdf, text) else text


columns.extract = extract

_LABEL = re.compile(r"(?m)(?:^|(?<=\f))[^\S\n]*(\d{1,2})\.(\d{1,4})\.?[^\S\n]+(?=[^\W\d_a-z]|[\u201c\"(\[])")
_unit_text = reader.unit_text


def units(text: str) -> list[tuple[str, int]]:
    """(label, position) of paragraphs numbered by chapter, 5.565, followed in turn. The
    reader's own is made for shorter texts, with two digits after the point; award 605 has 5.1000 and more."""
    if not pt.chapter_numbered(text):
        return []
    out, c, s = [], 0, 0
    for m in _LABEL.finditer(text):
        a, b = int(m[1]), int(m[2])
        if a == c and s < b <= s + 4 or c < a <= c + 2 and b <= 2:
            c, s = a, b
            out.append((f"{a}.{b}", m.start()))
    return out


reader.units = units
reader.unit_text = lambda *a: _unit_text(*a).replace("the Committee's", "the Tribunal's")
reader.TEXT = f".{columns.LAYOUT}i1.txt"  # raise the last number when this skill's own reading of PDFs changes

_LIST = re.compile(r"(?m)^[^\S\n]*[\"\u201c][^\S\n]*1[.)][^\S\n]")
_LIST_ENDS = re.compile(r"(?m)[\"\u201d][^\w\n]*\d{0,2}[^\S\n]*$")
_candidates = pt._candidates


def candidates_unquoted(text: str, start: int, end: int | None) -> tuple[list, list]:
    """The numbered lines, without those of a list that is quoted: "1. The expert shall ...",
    2., 3. as far as the closing quotation mark. Only when the number stands elsewhere too."""
    sure, bare = _candidates(text, start, end)
    quoted = [(m.end(), e.start()) for m in _LIST.finditer(text, start, len(text) if end is None else end) if (e := _LIST_ENDS.search(text, m.end(), m.end() + 8000))]
    if not quoted:
        return sure, bare
    outside = {n for n, at in sure if not any(a < at < b for a, b in quoted)}
    return [(n, at) for n, at in sure if n not in outside or not any(a < at < b for a, b in quoted)], bare


pt._candidates = candidates_unquoted

# ---------------------------------------------------------------------------
# Where a phrase stands

_ALONE = re.compile(r"(?<=[^\n\f]\n)[^\S\n]*\d{1,3}[^\S\n]*(?=\n[^\S\n]*[^\s])")
_normed = pt.normed


def normed(text: str, loose: bool = False) -> tuple[str, list[int]]:
    """In a scan a raised footnote mark often gets a line of its own, inside the sentence:
    "customary international / 13 / law." The loose reading passes over it."""
    return _normed(_ALONE.sub(lambda m: " " * len(m[0]), text) if loose else text, loose)


pt.normed = normed

_ENDS = re.compile(r"([\w.]*)[.?!][\"\u201d\u2019')\]]*(?:\[fn [^\]\n]{1,6}\]|\d{1,3})?\s+(?=[\"\u201c(\[]*[A-Z])")
_SHORT = re.compile(r"(?i)(?:.*\.)?(?:[a-z]|nos?|mrs?|ms|messrs|dr|art|arts|paras?|pp|inc|corp|co|ltd|st|cf|doc|exh?|vol|u\.?s|etc|dec|jan|feb|aug|sept?|oct|nov)")


def sentence(text: str, at: int) -> int:
    """Where the sentence round a hit begins: "She alleges that ..." must not be cut off."""
    lo = max(at - 700, 0)
    ends = [m.end() for m in _ENDS.finditer(text, lo, at + 1) if m.end() <= at and not _SHORT.fullmatch(m[1])]
    if ends:
        return ends[-1]
    return 0 if at < 300 else at - 300 + len(re.match(r"\S*\s*", text[at - 300:at])[0])


_NOTE = re.compile(r"(?m)(?:^|(?<=\f))\[fn ([^\]\n]{1,9})\] ")


def mark_of(text: str, at: int) -> tuple[str, int, int] | None:
    """(number, where its mark stands in the text, where the note begins on this page) of the footnote that a position lies in."""
    top = text.rfind("\f", 0, at) + 1
    for m in reversed(list(_NOTE.finditer(text, top, at + 1))):
        if m[1] == "continued":
            above = text.rfind("\f", 0, max(top - 1, 0)) + 1
            before = list(_NOTE.finditer(text, above, top))
            begun = mark_of(text, before[-1].end()) if before and before[-1][1] != "continued" else None
            return begun and (*begun[:2], m.start())
        mark = text.rfind(f"[fn {m[1]}]", 0, m.start())
        if mark >= top:
            return m[1], mark, m.start()
    return None


def passages(text: str, phrase: str, heads: bool = False) -> list[tuple[str, int]]:
    """[(place and passage, the occurrences in it)]. As pdf_text's excerpts(), but each occurrence is
    shown, from the beginning of its sentence, and one in a footnote is placed by the footnote."""
    if not pt.norm(phrase):
        return []
    rx = re.compile(r"(?<!\w)" + "".join("(?:- ?| )?" if c == "-" else re.escape(c) for c in pt.norm(phrase)))
    chapters, printed = units(text), pt.printed_pages(text)
    runs = [] if chapters else pt.parts(text)
    main = pt._main(text, 0, runs) if runs else -1
    own = frozenset(p for r in runs for _, p in r)
    above = pt.headings(text, 0, len(text), [x for r in runs for x in r]) if heads and not chapters else []
    hits: dict[int, tuple[int, str]] = {}  # position: (end, the passage from there)
    for loose, pattern in ((False, rx), (True, pt.loose_pattern(phrase))):
        flat, at = pt.normed(text, loose)
        for m in pattern.finditer(flat):
            a, b = at[m.start()], at[m.end() - 1] + 1
            hits.setdefault(a, (b, text[a:at[min(m.end() + 200, len(at) - 1)]]))
    for a, b, cut in pt.across(text, rx, 2 * len(phrase) + 80, own=own | {p for _, p in chapters}):
        hits.setdefault(a, (b, cut[min(a, 160):]))
    starts = [p for _, p in chapters]

    def place_at(at: int, heading: bool = False) -> str:
        if not chapters:
            return pt._place(text, at, runs, main, printed, heading)
        k = bisect_right(starts, at) - 1
        return (f"para. {chapters[k][0]}, " if k >= 0 else f"before para. {chapters[0][0]}, ") + pt.locate(text, at, [], printed).split(", ", 1)[1]

    out: list[tuple[str, int]] = []
    last, shown_to = "", 0
    for a, (b, cut) in sorted(hits.items()):
        k = bisect_right([p for p, _ in above], a)
        where = place_at(a, bool(k and a < above[k - 1][0] + len(above[k - 1][1])))
        page = pt.locate(text, a, [], printed).split(", ", 1)[1]
        if note := mark_of(text, a):
            where = f"fn {note[0]}, to {place_at(note[1]).split(', PDF page')[0]}, {page}"
        elif not chapters and pt.in_note(text, a, own):
            where = f"IN A FOOTNOTE, {page}"
        if text.count("\f", a, b):
            where += pt._running_on(text, b, printed)
        if out and where == last and b <= shown_to:  # stands in the passage above
            out[-1] = out[-1][0], out[-1][1] + 1
            continue
        last, shown_to = where, a + len(cut)
        out.append(((f"[under: {above[k - 1][1]}] " if k else "") + f"{where}: ...{' '.join((text[max(sentence(text, a), note[2] if note else 0):a] + cut).split())}...", 1))
    return out


def excerpts(text: str, phrase: str, most: int = 3, heads: bool = False, **_) -> tuple[int, list[str]]:
    got = passages(text, phrase, heads)
    return sum(n for _, n in got), [x for x, _ in got[:most]]


pt.excerpts = excerpts  # for the reader's `grep`
reader.places = lambda text: []  # passages() knows the chapters' numbers itself


# ---------------------------------------------------------------------------
# Going easy on the site, also when two commands run at once


@contextlib.contextmanager
def alone():
    """One process at a time, for the moment that a shared file is read and written back."""
    lock, until = reader.cache_dir() / "lock", time.time() + 10
    lock.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except OSError:  # held, or on Windows just being deleted
            if time.time() > until:  # left by a process that was stopped
                break
            time.sleep(0.02)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


_request = reader.request


def request(url: str) -> bytes | None:
    """The reader's pause between requests, kept across processes: each takes the next free second."""
    slot = reader.cache_dir() / "next-request"
    with alone():
        try:
            free = float(slot.read_text())
        except (OSError, ValueError):
            free = 0.0
        now = time.time()
        mine = max(now, min(free, now + 60))
        reader.write(slot, str(mine + reader.GAP))
    time.sleep(max(0.0, mine - time.time()))
    return _request(url)


reader.request = request

_bulk = False
_brake = reader.brake


def brake(log_name: str, most: int, what: str) -> None:
    """The reader's limit is a full stop; this site asks for none, so here the user can lift it."""
    try:
        with alone():
            _brake(log_name, 10 ** 9 if _bulk else LIMIT, what)
    except SystemExit:
        raise SystemExit(f"STOPPED: {LIMIT} {what} in the last hour. What is already fetched still works. Ask the user before going on: say how many more "
                         "you would fetch and why. If they agree, rerun with --bulk.")


reader.brake = brake

SERIES = {"AWD": "Award", "ITL": "Interlocutory Award", "ITM": "Interim Award", "DEC": "Decision"}
CITED = re.compile(r"(?i)^\W*(\d{1,2})\s*Iran\W{0,3}U\.?\s?S\.?\s*(?:C\.?\s?T\.?\s?R\.?|Cl(?:aims)?\.?\s*Trib\w*\.?\s*Rep\w*\.?)\W*(?:at\s+|p\.?\s*)?(\d{1,3})\b")


# ---------------------------------------------------------------------------
# Finding a document


def show(d: Doc, x: dict | None = None) -> None:
    print(f"  {d.date or 'no date'}  {d.title}")
    about = [f"No. {d.number}" if d.number else "", src.parties(x) if x else ""]
    if x and d.role != "main" and x.get("description"):
        of = "corrects: " if d.role == "correction" and not re.search(r"(?i)correct|notif|amend", x["description"]) else ""
        about.append(of + x["description"].rstrip(". "))
    print("      " + "; ".join([a for a in about if a] + [f"id {d.slug}"]) + (f" (in the list {d.twins + 1} times, once for each case)" if d.twins else ""))
    if d.also:
        print(f"      THE SITE DISAGREES WITH ITSELF: No. {d.also} in the title, {d.number} as the number. Page 1 of the PDF decides.")
    if early := too_early(d):
        print(f"      {early}")


def with_it(d: Doc) -> list[Doc]:
    """The other documents with the same award number: opinions, corrections."""
    return [o for o in src.docs() if o.slug != d.slug and d.no and o.no == d.no and (o.series == d.series or not o.series or not d.series)
            and (not o.cases or not d.cases or set(o.cases) & set(d.cases))]


def too_early(d: Doc) -> str:
    """A warning when a correction is dated before everything that it can correct."""
    if d.role != "correction" or not d.date:
        return ""
    dates = [o.date for o in with_it(d) if o.role != "correction" and o.date]
    if not dates or d.date >= min(dates):
        return ""
    return f"CHECK THE DATE: {d.date} is before the text that it corrects ({min(dates)}). One of the two dates is wrong: see the filing stamps on page 1 of the PDFs."


def _surnames(x: dict) -> list[str]:
    return [w[-1].lower() for part in x.get("arbitrators", "").split(",") if (w := re.findall(r"[^\W\d_]{3,}", part))]


def corrections(d: Doc, x: dict) -> list[tuple[Doc, dict, bool]]:
    """[(correction, its data, whether it corrects an opinion)]: for an opinion only its own
    author's. "Notification of Correction" can be either; then the panel or one author tells."""
    out = []
    for o in [o for o in with_it(d) if o.role == "correction"][:12]:
        y = src.data(o)
        about = f"{o.kind} {y.get('description', '')}"
        opinion = bool(re.search(r"(?i)opinion|dissent|declaration|statement", about)) or not re.search(r"(?i)award|decision", about) and len(_surnames(y)) == 1
        if d.role == "opinion" and not (opinion and any(difflib.SequenceMatcher(None, a, b).ratio() > 0.7 for a in _surnames(x) for b in _surnames(y))):
            continue
        out.append((o, y, opinion))
    return out


_AWARD = re.compile(r"(?i)^\W*(?:(?:final|partial|interlocutory|interim)?\s*(award|decision)\b\W*)?(?:no\b\W*)?(ITM/ITL|ITL|ITM|DEC)?[\s.-]*(\d{1,3})(?:\s*-\s*([AB]?\d.*?))?(?:\s*-\s*([123]|FT|SC))?\W*$")
_CASE = re.compile(r"(?i)^\W*(?:(cases?)\b\W*(?:nos?\b\W*)?)?([AB]?)[\s/-]?(\d{1,5})\W*$")


def numbered(target: str) -> list[Doc] | None:
    """The documents that a number can mean; None when target is not a number."""
    c = _CASE.match(target)
    if c and (c[1] or c[2]):
        return [d for d in src.docs() if c[2].upper() + str(int(c[3])) in d.cases]
    m = _AWARD.match(target)
    if not m:
        return None
    series = (m[2] or "").upper().split("/")[-1] or ("DEC" if (m[1] or "").lower() == "decision" else "ITL" if "nterlocutory" in target else "ITM" if "nterim" in target else "")
    cases = src.cases_in(m[4]) if m[4] else []
    fit = [d for d in src.docs() if int(m[3]) in (d.no, d.also) and (not cases or not d.cases or set(cases) & set(d.cases))]
    if series:
        return [d for d in fit if d.series in (series, "")]
    if (m[1] or "").lower() == "award":
        return [d for d in fit if d.series != "DEC"]
    if cases and (own := [d for d in fit if d.series in ("AWD", "")]) and any(d.role == "main" for d in own):
        return own  # "117-199-3" is an award; a decision is "DEC 117-..."
    return fit


def chamber_of(number: str) -> str:
    """The last part of an award number: 1, 2, 3, FT or SC; empty when it has none."""
    m = re.search(r"(?i)-\s*([123]|FT|SC)\.?\s*$", number or "")
    return m[1].upper() if m else ""


def other_chamber(target: str, found: list[Doc]) -> None:
    """Say so when the number asked for ends in another chamber than every document found."""
    m = _AWARD.match(target)
    theirs = {c for d in found if (c := chamber_of(d.number))}
    if m and m[5] and theirs and m[5].upper() not in theirs:
        print(f"ANOTHER CHAMBER: you asked for {target!r}, but the site's number is {found[0].number}. The number asked for may be wrong; page 1 of the PDF decides.")


def unread(target: str, found: list[Doc]) -> None:
    """Say so when words after an award number were passed over ("429-370-1 correction")."""
    m = _AWARD.match(target)
    words = [w for w in re.findall(r"[^\W\d_]{4,}", m[4] or "") if not re.fullmatch(r"(?i)cases?|[IVX]+", w)] if m else []
    if not words:
        return
    asked = " ".join(words)
    others = [o for d in found for o in with_it(d)]
    missing = [name for name, role, pattern in (("correction", "correction", r"(?i)correct"), ("opinion", "opinion", r"(?i)opinion|dissent|concur|separate|declaration|statement|comment"))
               if re.search(pattern, asked) and not any(o.role == role for o in others)]
    print(f"NOT READ: {asked!r}. This is the award or decision with the number. " + (
        f"The Tribunal's list has no {' and no '.join(missing)} with this number; that does not show that there is none." if missing
        else "An opinion or a correction has an id of its own: `get` and `case` give it."))


def separate(names: list[str], volume: int, page: int, main: list[Doc]) -> None:
    """Documents that the table seems to have under a longer name on another page of the volume:
    "Phelps Dodge Corp." on p. 121, "Phelps Dodge International Corp." on p. 157."""
    mine = {(k, pt.norm(w)) for n in names for k, w in ctr.searches(n)[:1]}
    for name, refs in ctr.reports():
        pages = [p for v, p in refs if v == volume]
        if not pages or page in pages or not (looks := ctr.searches(name)):
            continue
        where, who = looks[0][0], pt.norm(looks[0][1])
        if not any(k == where and who.startswith(w + " ") for k, w in mine):
            continue
        for d in main:
            if f" {who} " in f" {pt.norm(src.data(d).get(where, ''))} ":
                print(f"IN THE TABLE ON ANOTHER PAGE: {name}, p. {', '.join(map(str, pages))}. No. {d.number or d.title} is probably that one.")


def candidates(target: str) -> list[Doc]:
    got = numbered(target)
    if got is not None:
        return got
    sides = [src.fields(**{k: target})[0] for k in ("claimant", "respondent")]
    return list({d.slug: d for side in sides for d in side}.values())


def nothing(target: str) -> str:
    if numbered(target) is not None:
        return (f"The Tribunal's list has no document for {target!r}. This does not show that there is none: some award numbers are missing from it, and some documents have no "
                "number there. Try the case number (\"Case 370\", A15) or a party's name. Interlocutory awards (ITL), interim awards (ITM) and decisions (DEC) are numbered apart.")
    return (f"The site's data have no party with {target!r}. It must stand there exactly so: try one word of the name. Some pages have no parties: try `search {target}` too.")


def listed(found: list[Doc], limit: int = 40) -> None:
    for d in sorted(found, key=lambda d: d.date)[:limit]:
        show(d)
    if len(found) > limit:
        print(f"  [{len(found) - limit} more: narrow it, or use `search` with --page]")


def find(target: str) -> Doc:
    """The one document that target names; with several, a list and an end."""
    t = re.sub(r"(?i)^id\s+", "", target.strip())
    if m := re.search(r"iusct\.com/cases/([^/?#]+)", t):
        t = m[1]
    if d := src.by_slug(t.lower().strip("/")):
        return d
    if CITED.match(t):
        raise SystemExit(f"That is a citation of the Reports: run `ctr \"{t}\"`, then use the id or the award number.")
    if m := re.fullmatch(r"(?i)C?([AB]?\d+)[\s-]*doc[\s.-]*(\d+)(?:\.pdf)?", t):
        found = [d for d in src.fields(documentnumber=m[2], case_no=m[1])[0] if m[1].upper() in d.cases or not d.cases]
        if not found:
            raise SystemExit("No page in the Tribunal's list was found for that file. If `search` gave its address (https://iusct.com/wp-content/...), use the address: `get`, `para`, `page` and `grep` take it.")
    else:
        found = candidates(t)
    if not found:
        raise SystemExit(nothing(target))
    own = src.unique([d for d in found if d.role == "main"]) or found
    other_chamber(t, own)
    unread(t, own)
    if len(own) == 1:
        return own[0]
    if re.match(r"(?i)\W*award\b", t) and (m := _AWARD.match(t)) and not m[4]:
        if dec := [d for d in src.docs() if d.series == "DEC" and d.no == int(m[3]) and d.role == "main"]:
            print(f"There is also a decision with this number, counted apart: id {dec[0].slug}")
    print(f"{len(own)} documents fit {target!r}. Choose by the id:")
    listed(own)
    if len(found) > len(own):
        print(f"  [and {len(found) - len(own)} opinions and corrections: `case` lists them]")
    raise SystemExit(1)


# ---------------------------------------------------------------------------
# Reading a document


def places_of(d: Doc, x: dict) -> list[tuple[str, list[tuple[int, int]]]]:
    """The Reports' entries for the document's case, with their places."""
    names = pt.norm(x.get("claimant", "")), pt.norm(x.get("respondent", ""))
    out = []
    for name, refs in ctr.reports():
        if own := ctr.own_numbers(name):
            if set(own) & set(d.cases):
                out.append((name, refs))
        elif looks := ctr.searches(name):
            where, who = looks[0]
            if re.search(rf"(?<!\w){re.escape(pt.norm(who))}(?!\w)", names[where == "respondent"]):
                out.append((name, refs))
    return out


def place(d: Doc, x: dict) -> None:
    """A suggestion of where the document is printed in the Reports."""
    if not d.date or d.role == "correction":
        return
    if d.date > "2020-12-31":
        print("REPORTS: volume 40, the last one known here, ends with 2020.")
        return
    got: dict[tuple[int, int], str] = {}
    entries = places_of(d, x)
    for name, refs in entries:
        for v, p in refs:
            lo, hi = ctr.window(v)
            if lo <= d.date <= hi:
                got.setdefault((v, p), name)
    if not got:
        print("REPORTS: no place found in the tables of cases for this date. That does not mean that it is not printed there.")
        return
    # "Phelps Dodge Corp." also fits the documents of "Phelps Dodge International Corp.", which has an entry of its own
    looks = {name: (s[0][0], pt.norm(s[0][1])) for name in got.values() if not ctr.own_numbers(name) and (s := ctr.searches(name))}
    other = {at: name for at, name in got.items() if name in looks and any(
        v == at[0] and n in looks and looks[n][0] == looks[name][0] and looks[n][1].startswith(looks[name][1] + " ") for (v, _), n in got.items())}
    for at in other:
        del got[at]
    print("REPORTS, suggested from the case's name and the volume's period, not confirmed: " + "; ".join(f"{v} Iran-U.S. C.T.R. {p}" for v, p in sorted(got)[:6])
          + (". Several documents of the case can lie in this period (an award, opinions, a decision)." if len(got) > 1 else "."))
    for (v, p), name in sorted(other.items()):
        print(f"  Left out: {v} Iran-U.S. C.T.R. {p}, where the table has {name}, a shorter name and probably another case.")


def check(d: Doc, x: dict, text: str) -> None:
    """Whether the file seems to be the document that the site says."""
    first = "\f".join(text.split("\f")[:4])
    flat = pt.norm(first)
    if len(re.findall(r"[a-z]{3,}", flat)) < 60 or not (d.no or x.get("claimant")):
        return
    who = {w for k in ("claimant", "respondent") for w in re.findall(r"\w{4,}", pt.norm(x.get(k, "")))} - {
        "iran", "islamic", "republic", "government", "united", "states", "america", "company", "corporation", "international", "ministry", "limited", "bank"}
    if d.no and re.search(rf"(?<!\d)(?:{d.no}|{d.also or d.no})(?!\d)", flat) or any(w[:6] in flat for w in who) or not who:
        return
    print("CHECK THE DOCUMENT: its first pages show neither the award number nor the parties that the site gives. The scan can be misread, or the file wrong: look at page 1.")


def opening(text: str) -> str:
    """What a file that belongs to no page of the site says of itself, on its first pages."""
    first = "\f".join(text.split("\f")[:4])
    no = re.search(r"(?i)\b(?:award|decision)\s+no\.?\s*((?:ITL|ITM|DEC)?[\s.]*\d{1,3}\s*-[^\n]{1,20}?-\s*(?:[123]|FT|SC))\b", first)
    own = re.search(r"(?m)^[^a-z\n]*?((?:[^\W\d_][^\W\d_'-]*[^\S\n]+){0,6}(?:OPINIONS?|Opinions?|DISSENT|Dissent|DECLARATION|STATEMENT)\b[^\n]*(?:\s*\n[^\n]*\b(?:JUDGE|Judge|MR|Mr)\b[^\n]*)?)", first)
    lines = [x for x in first.splitlines() if len(re.findall(r"[^\W\d_]{3,}", x)) > 2]
    return ((f"its first pages have No. {no[1]}; " if no else "")
            + (f"PROBABLY A MEMBER'S OWN TEXT, not the Tribunal's words: \"{' '.join(own[1].split())[:160]}\"; " if own else "")
            + f"it begins \"{' '.join(' / '.join(lines[:4]).split())[:200]}\"")


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        reader.warn_scan(a.pdf, text, False)
        return text
    target = a.target.pop(0) if a.target else ""
    if not target:
        raise SystemExit("Give the document in quotation marks: \"429-370-1\", \"ITL 41-48-3\", or its id.")
    if re.match(r"(?i)https?://(www\.)?iusct\.com/wp-content/uploads/\S+\.pdf$", target):
        d, x, url = src.doc_of(target), {}, target
        if d:
            x = src.data(d)
    else:
        d = find(target)
        x = src.data(d)
        url = x["pdf"]
    if d:
        print(f"{d.title}{f'; No. {d.number}' if d.number else ''}\n{src.parties(x) or 'The site gives no parties'}; id {d.slug}")
        if d.also:
            print(f"THE SITE DISAGREES WITH ITSELF: No. {d.also} in the title, {d.number} as the number. Cite the one on page 1.")
        if len(d.cases) > 1:
            print(f"Cases decided together: {', '.join(d.cases)}")
        if x.get("arbitrators"):
            print(f"{'By' if d.role == 'opinion' else 'Chamber ' + x.get('chamber', '?') + ':'} {x['arbitrators']}")
        if d.role == "opinion":
            print(f"A MEMBER'S OWN TEXT, not the Tribunal's words{': ' + x['description'].rstrip('. ') if x.get('description') else ''}.")
        elif "agreed terms" in d.kind.lower():
            print("AWARD ON AGREED TERMS: it records the parties' settlement. It is not the Tribunal's view of the law.")
        if d.role == "correction":
            print(f"A CORRECTION: {x.get('description') or d.kind}. Read it with the text that it corrects.")
        elif a.cmd == "get":
            for o, y, opinion in corrections(d, x):
                whose = f" TO AN OPINION ({y.get('arbitrators') or 'author not given'}), not to this text" if opinion and d.role == "main" else ""
                print(f"CORRECTION{whose}, {o.date}: {y.get('description') or o.title}; id {o.slug}")
                if early := too_early(o):
                    print(f"  {early}")
        elif any(o.role == "correction" for o in with_it(d)):
            print("Corrections exist, to this text or to one that belongs with it: `get` lists them.")
        others = [o for o in with_it(d) if o.role == "opinion"]
        if others and d.role == "main":
            print(f"With it: {'; '.join(f'{o.kind}, id {o.slug}' for o in others[:12])}{f' and {len(others) - 12} more (`case`)' if len(others) > 12 else ''}")
        if a.cmd == "get":
            place(d, x)
        if x["more"]:
            print(f"THE PAGE HAS MORE FILES, not read here: {x['more']}")
    if not url:
        raise SystemExit(f"The Tribunal's page has no PDF for it: {d.url}")
    got = reader.fetch(d.slug if d else "file", url)
    if not got:
        raise SystemExit(src.COULD_NOT.format("the address of the file did not give a PDF.", url))
    a.pdf, text = got
    a.text_file = reader.text_file(a.pdf)
    print(f"The Tribunal's PDF: {url}")
    if len(re.findall(r"[^\W\d_]{2,}", text)) < 15 * max(text.count("\f"), 1):
        print(f"SCAN WITHOUT TEXT, {text.count(chr(12))} pages: `para`, `page` and `grep` find nothing here. Read the pages as images: "
              f"pdftoppm -r 110 -png -f 1 -l 5 \"{a.pdf}\" page, and look at the PNG files.")
        a.scan = True
        if a.cmd != "get":
            raise SystemExit(1)
    elif pt.is_ocr(a.pdf, text):
        print("MACHINE-READ SCAN: letters, numbers and paragraph numbers can be wrong or missing. Check a quotation against the page "
              f"(pdftoppm -r 110 -png -f N -l N \"{a.pdf}\" page).")
    if d:
        check(d, x, text)
    else:
        print(f"NOT LINKED TO A DOCUMENT IN THE LIST: {opening(text)}. See page 1 before you say what it is.")
    return text


# ---------------------------------------------------------------------------
# Commands


def by_chapter(text: str) -> str:
    found = units(text)
    return f"Paragraphs numbered by chapter: {found[0][0]} to {found[-1][0]}, {len(found)} recognised. Ask for them as 5.12 or 5.12-5.15." if found else ""


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}" + ("" if getattr(a, "scan", False) else f"\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)\n{by_chapter(text) or pt.numbering(text)}"))


def cmd_case(a) -> None:
    target = " ".join(a.target)
    if d := src.by_slug(target.strip().lower()):
        found = [d]
    else:
        if CITED.match(target):
            raise SystemExit(f"That is a citation of the Reports: run `ctr \"{target}\"`.")
        found = candidates(target)
    if not found:
        raise SystemExit(nothing(target))
    if d or _AWARD.match(target) and not (_CASE.match(target) and (_CASE.match(target)[1] or _CASE.match(target)[2])):
        # an award number: the whole of its case or cases
        cases = {c for d in found for c in d.cases}
        found = [d for d in src.docs() if set(d.cases) & cases] or found
    found = sorted(src.unique(found), key=lambda d: (d.date or "9", d.role != "main"))
    cases = sorted({c for d in found for c in d.cases})
    print(f"{len(found)} documents, oldest first" + (f"; case {', '.join(cases)}" if len(cases) <= 6 else f"; {len(cases)} cases") + ":")
    # Whose opinion it is does not show in its title: opinions come first for the 30 pages opened
    opened = {d.slug for d in sorted(found[:60], key=lambda d: d.role != "opinion")[:30]}
    for d in found[:60]:
        show(d, src.data(d) if d.slug in opened else None)
    if len(found) > 30:
        print("  [parties and authors are shown for 30 documents only, opinions first: `get` shows them for one document]")
    if len(found) > 60:
        print(f"  [{len(found) - 60} more: give a case number or more of the name]")
    print(f"Each document's page, for a link: {src.SITE}/cases/<id>/")
    seen: dict[str, list[tuple[int, int]]] = {}
    for d in [d for d in found if d.slug in opened][:15]:
        seen |= dict(places_of(d, src.data(d)))
    for name, refs in list(seen.items())[:12]:
        print(f"REPORTS, table of cases: {name}: " + "; ".join(f"{v} Iran-U.S. C.T.R. {p}" for v, p in refs))


def cmd_ctr(a) -> None:
    target = " ".join(a.target)
    m = CITED.match(target) or re.fullmatch(r"\W*(\d{1,2})\s*[,:\s]\s*(\d{1,3})\W*", target)
    if not m:
        got = ctr.places(target)
        if not got:
            raise SystemExit(f"Give a citation (\"5 Iran-U.S. C.T.R. 235\") or a case's name. No case in the tables has all these words: {target!r}. "
                             "They cover volumes 1-37 and 39; for volumes 38 and 40, use `case` and `search`.")
        for name, refs in got[:40]:
            print(f"  {name}: " + "; ".join(f"{v} Iran-U.S. C.T.R. {p}" for v, p in refs))
        if len(got) > 40:
            print(f"  [{len(got) - 40} more: give more words]")
        return
    volume, page = int(m[1]), int(m[2])
    if not 1 <= volume <= 40:
        raise SystemExit("The Reports known here run from volume 1 to 40 (decisions to the end of 2020).")
    x = ctr.match(volume, page)
    lo, hi = x["period"]
    print(f"{volume} Iran-U.S. C.T.R. {page}: decisions of about {lo} to {hi}.")
    if volume in (38, 40):
        near = src.unique([d for d in src.docs() if d.role == "main" and lo < d.date <= hi])
        print(f"NOT MATCHED: Cambridge does not show the table of cases for volume {volume}. The Tribunal's awards and decisions of that period:")
        listed(near)
        return
    if not x["names"]:
        raise SystemExit("NOT MATCHED: the table of cases has nothing at or before this page. Check the citation.")
    names = "; ".join(x["names"][:6]) + (f"; and {len(x['names']) - 6} more" if len(x["names"]) > 6 else "")
    if x["first"] == page:
        print(f"In the table of cases on this very page: {names}")
    else:
        print(f"No case begins on p. {page} in the table. The one before it begins on p. {x['first']}: {names}" + (f"; the next on p. {x['after']}." if x["after"] else ".")
              + " So the page lies inside that text or an opinion printed after it, or the citation is wrong.")
    main = [d for d in x["docs"] if d.role == "main"]
    rest = [d for d in x["docs"] if d.role != "main"]
    if x["how"]:
        print(f"Looked for by {x['how']}.")
    if not x["docs"]:
        print("NOT MATCHED to a document: " + ("the case has documents, but none dated in the volume's period:" if x["all"] else "the case was not found on the Tribunal's site. Try `search` with a word of the name."))
        listed([d for d in x["all"] if d.role == "main"] or x["all"], 12)
        return
    # An opinion or a correction whose own award is not in the list: that award may be the one cited
    orphans = sorted({d.number for d in rest if d.no and d.number and not any(m.no in (d.no, d.also) or m.also == d.no for m in main)})
    if orphans:
        print(f"MISSING FROM THE LIST: opinions or corrections of this period belong to No. {', '.join(orphans)}, but the list has no such award or decision of this period. It may be the one cited.")
    if len(main) == 1 and len(x["names"]) < 5 and "UNCERTAIN" not in x["how"] and not orphans:
        print("\nPROBABLE MATCH:" if x["first"] == page else "\nPOSSIBLE MATCH, less certain because no case begins on this page:")
    else:
        print(f"\nNOT CERTAIN ({len(main)} awards and decisions fit). Within a volume the Reports mostly follow the dates:")
    listed(main, 15)
    if 1 < len(main) < 9:
        separate(x["names"], volume, page, main)
    if rest:
        print("Opinions and corrections of the same period, which can have pages of their own:")
        for i, d in enumerate(rest[:15]):
            show(d, src.data(d) if i < 8 else None)
        if len(rest) > 15:
            print(f"  [{len(rest) - 15} more: `case`]")
    # The Reports print an opinion with its award, also when it was filed months later
    shown = {d.slug for d in x["docs"]}
    later = sorted({o.slug: o for m in main[:5] for o in with_it(m) if o.slug not in shown}.values(), key=lambda o: o.date or "9")
    if later:
        print("Dated outside the volume's period, or without a date, but belonging to the above. The Reports can still print them there:")
        for i, d in enumerate(later[:12]):
            show(d, src.data(d) if i < 8 else None)
        if len(later) > 12:
            print(f"  [{len(later) - 12} more: `case`]")
    if x["first"] != page and any(d.role == "opinion" for d in rest + later):
        print("\nTHE PAGE CAN BELONG TO AN OPINION: these are printed after the award or decision, and nothing here shows where they begin. An opinion is not the Tribunal's view.")
    print("\nThis comes from the case's name and the volume's period, not from the Reports themselves. Read the document before you say that it is the one cited.")


def cmd_grep(a) -> None:
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            reader.cmd_grep(a)
    finally:  # also what came before a stop, such as a list to choose from
        print(out.getvalue(), end="")
    if not re.search(r"(?m)^0 occurrences", out.getvalue()):
        print(f"[note] {WHOSE}")
    elif re.search(r"(?m)^With it: ", out.getvalue()):
        print("[note] The opinions were not searched: the words can stand in one of them. Try `grep` with the ids after \"With it\".")


KINDS = {"award": lambda d: d.role == "main" and "award" in d.kind.lower() and "agreed" not in d.kind.lower(), "final": lambda d: d.kind.lower().startswith("final award"),
         "partial": lambda d: d.role == "main" and "partial" in d.kind.lower(), "interlocutory": lambda d: d.role == "main" and "interlocutory" in d.kind.lower(),
         "interim": lambda d: d.role == "main" and "interim" in d.kind.lower(), "agreed": lambda d: d.role == "main" and "agreed terms" in d.kind.lower(),
         "decision": lambda d: d.role == "main" and "decision" in d.kind.lower(), "opinion": lambda d: d.role == "opinion", "correction": lambda d: d.role == "correction"}


def in_time(d: Doc, a) -> bool:
    return (not a.since or d.date >= a.since) and (not a.until or d.date[:len(a.until)] <= a.until) if d.date else not (a.since or a.until)


def by_data(a) -> tuple[list[Doc], list[str]]:
    """(the documents that the options leave, the options in words)."""
    found, about = src.docs(), []
    for key, want in (("claimant", a.claimant), ("respondent", a.respondent), ("arbitrators", a.arbitrator), ("chamber", {"1": "One", "2": "Two", "3": "Three", "full": "Full"}.get(a.chamber or ""))):
        if want:
            got, total = src.fields(**{key: want})
            if total > 300:
                print(f"NOT ALL READ: the site has {total} documents with {key} {want!r}, and only the first 300 were read. Use a more exact word.")
            slugs = {d.slug for d in got}
            found = [d for d in found if d.slug in slugs]
            about.append(f"{key} {want}")
    if a.party:
        slugs = {d.slug for k in ("claimant", "respondent") for d in src.fields(**{k: a.party})[0]}
        found = [d for d in found if d.slug in slugs]
        about.append(f"party {a.party}")
    if a.type:
        found = [d for d in found if KINDS[a.type](d)]
        about.append(a.type)
    return found, about + [f"from {a.since}"] * bool(a.since) + [f"to {a.until}"] * bool(a.until)


def data_search(a) -> None:
    found, about = by_data(a)
    undated = sum(not d.date for d in found) if a.since or a.until else 0
    found = sorted(src.unique([d for d in found if in_time(d, a)]), key=lambda d: d.date, reverse=a.sort == "newest")
    print(f"By the Tribunal's own data ({', '.join(about)}): {len(found)} documents, {'newest' if a.sort == 'newest' else 'oldest'} first" + (f", page {a.page}" if a.page > 1 else "") + ":")
    for d in found[(a.page - 1) * PAGE:a.page * PAGE]:
        show(d)
    if len(found) > a.page * PAGE:
        print(f"  [{len(found) - a.page * PAGE} more: --page {a.page + 1}]")
    if undated:
        print(f"  [{undated} without a date in the list are left out]")
    if a.party or a.claimant or a.respondent or a.arbitrator or a.chamber:
        print("\nA few pages on the site have no such data and are not found this way: for all of a case, use `case` with its number.")


WHOSE = "WHOSE WORDS? A hit can be a party's argument, a quoted text or a member's opinion: read the passage before you call it the Tribunal's."


def fitting(a, q: str, total: int, files: list[str]) -> tuple[list[tuple[str, Doc | None]], list[str], int]:
    """(the hits that the options leave, the options, the last page of results read). The site's
    text search knows no such options, so its hits are gone through, a page of ten at a time."""
    fit, about = by_data(a)
    slugs = {d.slug for d in fit if in_time(d, a)}
    out, page, began = [], a.page, time.time()
    while True:
        for url in files:
            d = src.doc_of(url)
            if d is None or d.slug in slugs:
                out.append((url, d))
        if page * 10 >= total or sum(bool(d) for _, d in out) >= 10 or time.time() - began > 45:
            return out, about, page
        page += 1
        files = src.words(q, page)[1]


def text_search(a, narrowed: bool = False) -> None:
    q = " ".join(a.words)
    if a.check and not a.phrase and len(q.split()) > 6:
        raise SystemExit("NOTHING DOWNLOADED: --check looks for the words as one phrase, exactly as they stand, and these are many. Give the phrase itself with --phrase \"...\".")
    total, files = src.words(q, a.page)
    print(f"Full text on iusct.com: {q}\n{total} documents" + (f", page {a.page} of {(total + 9) // 10}" if total else "") + ":")
    if not total:
        print("None on this page of the results." if a.page > 1 else "Try fewer words or another form of them.")
        return
    phrase = (a.phrase or q).replace('"', " ").strip()
    last = a.page
    if narrowed:
        hits, about, last = fitting(a, q, total, files)
        known = sum(bool(d) for _, d in hits)
        print(f"Of hits {a.page * 10 - 9}-{min(last * 10, total)}, {known} fit ({', '.join(about)})"
              + (f"; {len(hits) - known} more belong to no document in the list, so that is not known for them" if len(hits) > known else "") + ":")
    else:
        hits = [(url, src.doc_of(url)) for url in files]
    held = checked = tried = 0
    stopped, seen = "", set()
    for url, d in hits:
        if not url.lower().endswith(".pdf"):
            print(f"  a page of the site, not a decision: {url}")
            continue
        if d and d.slug in seen:
            print(f"  another copy of the file of {d.slug}, above")
            continue
        if d:
            seen.add(d.slug)
            show(d, src.data(d))
        else:
            part = src.file_parts(url)
            print("  not linked to a document in the list" + (f"; by the file's name case {part[0]}, document {part[1]}" if part else "") + f": {url}")
        if tried < a.check:
            tried += 1
            if stopped:
                print("      NOT CHECKED")
                continue
            try:
                got = reader.fetch(d.slug if d else "file", url)
            except SystemExit as e:  # the limit: the other hits are still worth seeing
                if not str(e).startswith("STOPPED"):
                    raise
                stopped = str(e)
                print("      NOT CHECKED")
                continue
            if not got:
                print("      NOT CHECKED: the address did not give a PDF")
                continue
            checked += 1
            if not d:
                print(f"      {opening(got[1])}")
            found = passages(got[1], phrase)
            n = sum(k for _, k in found)
            held += bool(n)
            print(f"      CHECKED: {pt.times(n)} of {phrase!r}" + "".join(f"\n        - {x}" for x, _ in found[:3]))
            if more := sum(k for _, k in found[3:]):
                print(f"        [{more} more, not shown: grep {d.slug if d else url} \"{phrase}\"]")
    if total > last * 10:
        print(f"  [{total - last * 10} more{' not gone through' if narrowed else ''}: --page {last + 1}]")
    if a.check:
        print(f"\n{held} of the {checked} checked have {phrase!r}." + (f" {WHOSE}" if held else ""))
    if stopped:
        raise SystemExit(stopped)
    if " " in phrase and tried < len(hits):
        print("\nTHE SITE DOES NOT SEARCH FOR EXACT PHRASES: quotation marks do not help, and most hits only have the words somewhere. --check 5 looks for the phrase itself in the first "
              "five (it downloads them); `grep` does it in one.")


def cmd_search(a) -> None:
    for x in (a.since, a.until):
        if x and not re.fullmatch(r"\d{4}(-\d\d-\d\d)?", x):
            raise SystemExit(f"Give a date as 1986 or 1986-06-30, not {x!r}.")
    narrowed = any((a.party, a.claimant, a.respondent, a.arbitrator, a.chamber, a.type, a.since, a.until))
    if a.phrase:
        a.words, a.check = a.words or [a.phrase], a.check or 5
    if a.words:
        text_search(a, narrowed)
    elif narrowed:
        data_search(a)
    else:
        raise SystemExit("Give words to search for, or --party, --claimant, --respondent, --arbitrator, --chamber, --type, --since, --until.")


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="iusct.py", description="The Iran-United States Claims Tribunal")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("case", help='every document of a case: "Case 370", A15, 429-370-1, Starrett')
    c.add_argument("target", nargs="+")
    c.set_defaults(run=cmd_case)
    r = sub.add_parser("ctr", help='a citation of the Reports: "5 Iran-U.S. C.T.R. 235"; or a name, for its places there')
    r.add_argument("target", nargs="+")
    r.set_defaults(run=cmd_ctr)
    s = sub.add_parser("search", help="words: the full text; without words: the site's data")
    s.add_argument("words", nargs="*")
    s.add_argument("--check", type=int, default=0, metavar="N", help="download the first N hits and look for the words as a phrase")
    s.add_argument("--phrase", help="the exact words to look for in the hits, when they are not the whole search (5 are checked without --check)")
    s.add_argument("--party", help="claimant or respondent")
    s.add_argument("--claimant")
    s.add_argument("--respondent")
    s.add_argument("--arbitrator", help="on the panel, or the author of an opinion")
    s.add_argument("--chamber", choices=("1", "2", "3", "full"))
    s.add_argument("--type", choices=KINDS)
    s.add_argument("--since", help="1986 or 1986-06-30")
    s.add_argument("--until", help="1986 or 1986-06-30")
    s.add_argument("--sort", choices=("oldest", "newest"), default="oldest")
    s.add_argument("--page", type=int, default=1)
    s.set_defaults(run=cmd_search)
    g = sub.add_parser("get", help='fetch a document\'s text: "429-370-1", "ITL 41-48-3", an id')
    g.add_argument("target", nargs="*")
    reader.document_options(g, ("en",))
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, ("en",), cmd_grep)
    for name in ("search", "get", "para", "page", "grep"):
        sub.choices[name].add_argument("--bulk", action="store_true", help=f"go past {LIMIT} downloads an hour; ask the user first")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    if a.cmd == "search" and (a.page < 1 or a.check < 0):
        raise SystemExit("--page counts from 1, --check from 0.")
    global _bulk
    _bulk = getattr(a, "bulk", False)
    a.run(a)


reader.configure("iusct", VERSION, open_doc)

if __name__ == "__main__":
    try:
        try:
            main()
        finally:  # what was found comes before the message that ends it
            sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
