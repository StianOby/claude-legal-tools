"""Which run of numbers a paragraph belongs to. An order numbers its preamble
(Visto), its reasoning (Considerando) and its operative part (Resuelve) each from
1, and the last can have two or three points. pdf_text.py knows an award with a
dissent after it, not this, and took one run for the other. The headings are
always printed, so they decide. What was measured: docs/iacthr.md in the repo.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple, Optional

import pdf_text as pt

Run = list[tuple[int, int]]  # [(number, place)], as in pdf_text.py

SEEN, REASONS, OPERATIVE = "the preamble (Visto)", "the reasoning (Considerando)", "the operative paragraphs (puntos resolutivos)"

_LINE = r"(?m)(?:^|(?<=\f))[^\S\n]*"
_REASONS = re.compile(_LINE + r"(?:CONSIDERANDO(?:[^\S\n]+QUE)?|(?:CONSIDERING|WHEREAS)(?:[^\S\n]+THAT)?)[^\S\n]*[:,]?[^\S\n]*$")
_SEEN = re.compile(_LINE + r"(?:VIST[OA]S?|HAVING SEEN)\b[^\n]{0,20}$")
# In an order the first of these ends the reasoning, so capitals are asked for: "la Corte" alone on a line is also plain text
_THEREFORE = re.compile(_LINE + r"POR (?:LO )?TANTO[^\S\n]*[:,]?[^\S\n]*$")
_ORDERS = re.compile(_LINE + r"(?:(?:LA CORTE|THE COURT)\b[^\n]{0,60}|(?:RESUELVE|DECIDE|DECLARA|DISPONE|ORDENA|RESOLVE|DECLARE|ORDER)S?\b[^\n]{0,20})$")
# In a judgment it is looked for only after the last paragraph, where the case can vary ("Declara,") and small capitals
# come out of a PDF as "T HE C OURT", "D ECLARES ,"
_DECIDES = re.compile(_LINE + r"(?i:por (?:lo )?tanto|therefore|(?:la corte|t ?he c ?ourt)\b[^\n]{0,60}|(?:resuelve|d ?ecide|declara|dispone|ordena|r ?esolve|d ?eclare|o ?rder)s?\b[^\n]{0,20})"
                      r"[^\S\n]*[:,]?[^\S\n]*$")
# What the operative part cannot go past: the closing formula, or an opinion's title at the head of a page
_CLOSED = re.compile(r"\b(?:Redactad[ao]|Drafted|D(?:one|ONE))\b,? (?:at|in|en)\b|"
                     r"\f(?:[^\S\n]*[-\d]*[^\S\n]*\n){0,3}(?:[^\n]*\n){0,3}?[^\S\n]*(?i:voto|opini[o\xf3]n|(?:\w+[ -]+){0,4}opinion)\b[^\n]{0,90}(?i:\b(?:jue[zc]|judge))")
_REACH = 3  # pages without a new number that an operative part can have


class Found(NamedTuple):
    runs: list[Run]
    main: int
    names: dict[int, str]  # {place of a run's first number: what the run is}
    opens: int             # the place of "RESUELVE" or the like, before the operative paragraphs; -1 without
    reasons: int = -1      # the place of "CONSIDERANDO QUE"; -1 without


_parts, _main, _whose, _para_text = pt.parts, pt._main, pt._whose, pt.para_text
_cut: dict[str, Found] = {}  # a text that ends where a part does, while para_text() reads it


def _in_turn(text: str, start: int, end: int) -> list[Run]:
    """The operative part's numbers from start on: 1, 2, 3 ... with none left out. A second list from 1 counts only
    under a heading of its own ("DECLARA: 1. ... RESUELVE: 1. ..."); else it is an opinion or a note."""
    out: list[Run] = []
    last = start
    for n, at in pt._candidates(text, start, end)[0]:
        if text.count("\f", last, at) > _REACH:
            break
        if out and n == out[-1][-1][0] + 1:
            out[-1].append((n, at))
        elif n == 1 and (not out or _DECIDES.search(text, last, at)):
            out.append([(n, at)])
        elif n == 1 and len(out[-1]) > 1:
            break
        else:
            continue
        last = at
    return out


def _own(text: str, start: int, end: int) -> list[Run]:
    run = pt.paragraphs(text, start, end)
    return [run] if run else _in_turn(text, start, end)[:1]


def found(text: str) -> Found:
    return _cut.get(text) or _found(text)


@lru_cache(maxsize=4)
def _found(text: str) -> Found:
    names: dict[int, str] = {}
    before: list[Run] = []
    reasons = _REASONS.search(text)
    seen = _SEEN.search(text, 0, reasons.start()) if reasons else None
    if reasons and (seen or text.count("\f", 0, reasons.start()) < 15):
        decides = _THEREFORE.search(text, reasons.end()) or _ORDERS.search(text, reasons.end())
        before = _own(text, 0, reasons.start())
        main = _own(text, reasons.end(), decides.start() if decides else len(text))
        if not main:  # reasoning without numbers: nothing here may pass for it
            return Found(_parts(text), _main(text, 0, _parts(text)), {}, -1)
        names |= {r[0][1]: SEEN for r in before} | {main[0][0][1]: REASONS}
        after, rest = main[0][-1][1], []
        runs = before + main
    else:
        runs = _parts(text)
        k = _main(text, 0, runs)
        if k < 0:
            return Found(runs, k, {}, -1)
        runs, rest = runs[:k + 1], runs[k + 1:]
        after = runs[-1][-1][1]
        decides = _DECIDES.search(text, after)
    k = len(runs) - 1
    ordered: list[Run] = []
    if decides:
        closed = _CLOSED.search(text, decides.end())
        ordered = _in_turn(text, decides.end(), closed.start() if closed else len(text))
    names |= {r[0][1]: OPERATIVE for r in ordered}
    if ordered:
        after = ordered[-1][-1][1]
    if names.get(runs[k][0][1]) == REASONS or not rest:
        rest = pt._other_parts(text, after + 1, len(text))
    return Found(runs + ordered + [r for r in rest if r[0][1] > after], k, names, decides.start() if decides and ordered else -1,
                 reasons.start() if names.get(runs[k][0][1]) == REASONS else -1)


def _whole(text: str, start: int, end: Optional[int]) -> bool:
    return not start and end in (None, len(text))


def parts(text: str, start: int = 0, end: Optional[int] = None) -> list[Run]:
    return found(text).runs if _whole(text, start, end) else _parts(text, start, end)


def main_of(text: str, start: int, runs: list[Run]) -> int:
    got = found(text)
    return got.main if not start and runs == got.runs else _main(text, start, runs)


def whose(text: str, at: int) -> str:
    name = found(text).names.get(at)
    return f", {name}" if name else _whose(text, at)


def para_text(text: str, lo: int, hi: int, start: int = 0, end: Optional[int] = None, printed: Optional[list[Optional[int]]] = None,
              part: int = 0, note: bool = True, tidy: bool = False) -> str:
    """pdf_text's, but the last paragraph before the reasoning or the operative part goes to where that opens, also on the
    next page, and the note after it names what follows: it stopped at the page's end and spoke of annexes."""
    got = found(text)
    k = part - 1 if part else got.main
    following = got.names.get(got.runs[k + 1][0][1]) if 0 <= k < len(got.runs) - 1 else None
    limit = {REASONS: got.reasons, OPERATIVE: got.opens}.get(following or "", -1)
    if not _whole(text, start, end) or not got.runs[k:] or limit <= got.runs[k][-1][1] or not lo <= got.runs[k][-1][0] <= hi:
        return _para_text(text, lo, hi, start, end, printed, part, note, tidy)
    heads = pt._thin(text, 0, None, got.runs[k]) + pt._list_parts(text, got.runs, k) if note else []
    short = re.sub(r"\f[\s\d-]*$", "\f", text[:limit])  # without a last page of which only the number is left
    _cut[short] = Found(got.runs[:k + 1], min(got.main, k), got.names, -1)
    try:
        out = _para_text(short, lo, hi, 0, None, printed or pt.printed_pages(text), k + 1, False, tidy)
    finally:
        del _cut[short]
    body, _, closing = out.rpartition("\n[the last numbered paragraph")
    left = re.search(r"; (\d+) more pages", closing)
    out = (f"{body}\n[the last numbered paragraph of this part" + (f"; {left[1]} more pages of it are left out: `page`" if left else "")
           + f". Next: {following}: --part {k + 2}]")
    return "\n".join(heads + ["", out] if heads else [out])


def install() -> None:
    """The shared reader asks pdf_text.py for the parts: let it have these."""
    pt.parts, pt._main, pt._whose, pt.para_text = parts, main_of, whose, para_text
