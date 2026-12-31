#!/usr/bin/env python3
"""african_courts.py - the African Court on Human and Peoples' Rights, from its
own database; the ECOWAS Court of Justice, from IHRDA's Case Law Analyser, which
also searches the full text of both; and the East African Court of Justice, from
its own site, as is the COMESA Court of Justice. Stdlib only, and `pdftotext`
(poppler). How the sites behave: docs/african-courts.md in the repo.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import comesa  # noqa: E402
import eacj  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import sources as src  # noqa: E402
from sources import AFRICAN, COMESA, EACJ, ECOWAS, Doc  # noqa: E402

VERSION = "0.2.3"
PAGE = 15  # hits shown at a time

# The judgments are printed in one column; a page of signatures could look like two.
columns._gutter = columns._columns_in_part = lambda lines, width: None
reader.TEXT = f".{columns.LAYOUT}a1.txt"  # raise the last number when this skill's own reading of PDFs changes

TAGS = ("THE COURT'S TAGS ARE PROVISIONAL: it says itself that articles and subjects are under review and are not to be taken as definitive. Some are wrong, "
        "and many cases lack them. Confirm a finding in the operative part of the judgment.")
IHRDA_TAGS = "Articles, subjects and outcomes of ECOWAS decisions are IHRDA's own, not the Court's: confirm them in the judgment. Many decisions lack them."
# Counted 2026-12-30 by searching for "court", "cour" and "tribunal": docs/african-courts.md
ECOWAS_GAPS = ("ECOWAS: IHRDA's list is not the Court's own, and can lack decisions. A search sees only files with text: some 220 of 390 when counted in December 2026, "
               "nearly all up to 2020, few from 2021 and almost none after 2022. The rest are scans, found only by name, State, subject or article.")

EACJ_GAPS = ("EAST AFRICAN COURT: the words were looked for in the titles, the site's summaries and its keywords, NOT in its verdicts or in the judgments. Many cases have no summary "
             "or keyword, so leading cases can be missing; and a hit can be a party's name (the East African Law Society). Search other words for the same subject too; `search --court eacj --state X` without words lists all the cases on a State.")
EACJ_FROM_PAGE_1 = "Take the date, the names and what it is (judgment, ruling or order) from page 1 of the PDF: the site's own can be wrong."


# ---------------------------------------------------------------------------
# Finding a document


def tongues(d: Doc) -> str:
    return ", ".join(d.files) or "no file"


def show(d: Doc, say_court: bool = False) -> None:
    what = d.kind + (f" by {d.judges}" if d.judges else "")
    print(f"  {d.date or 'no date'}  {d.title}\n      {what}" + (f" ({d.court})" if say_court else "") + f"; id {d.id}; {tongues(d) if d.files or d.id[0] != 'a' and d.court != EACJ else '`case` lists its files'}")
    doubts(d)


def doubts(d: Doc) -> None:
    """What makes the parties in the list doubtful, for every command that names them."""
    if d.doubt:
        print(f"      THE PARTIES ARE DOUBTFUL: the Court's file is named \"{d.doubt}\". See page 1 (`page {d.id} 1`) before you name them, and take the dates from the text too.")
    elif (reader.cache_dir() / "doubtful" / d.id).is_file():
        print(f"      THE PARTIES ARE DOUBTFUL: the first pages of the file do not fit the list. See `page {d.id} 1` before you name them.")


def number(target: str) -> tuple | None:
    """("African Court", "007/2015"), ("ECOWAS Court", "JUD/05/08") or (EACJ, ("reference", 1, "2007")) from what the user calls it.
    An "Application No. 16 of 2020" is the African Court's, unless the user puts EACJ before it."""
    t = target.strip()
    if (c := re.match(r"(?i)\W*COMESA(?: Court(?: of Justice)?)?\b\W*(?=\w+ no)", t)) and (no := eacj.numbers(t[c.end():])):
        return COMESA, no[0]
    ours = re.sub(r"(?i)^\W*(?:EACJ|East African Court(?: of Justice)?)\b\W*", "", t)
    if (no := eacj.numbers(ours)) and re.fullmatch(r"[^\d]*\d+\s*(?:of|/)\s*\d{4}\W*", ours) and (ours != t or no[0][0] in ("reference", "appeal", "taxation", "claim")):
        return EACJ, no[0]
    if found := src.ecowas_no(t):
        return ECOWAS, found[0]
    if m := re.fullmatch(r"(?i)\W*(?:(?:app(?:lication|l)?s?|case|request|advisory opinion|requ[eê]te)\b\W*)*(?:n[o°º]s?\b)?\W*0*(\d{1,3})\s*(?:/|-|\bof\b)\s*(20\d\d)\W*", t):
        return AFRICAN, f"{int(m[1]):03}/{m[2]}"
    return None


def by_id(target: str) -> Doc | None:
    t = re.sub(r"(?i)^id\s+", "", target.strip())
    if re.fullmatch(r"[oe]?\d{1,5}", t):
        if d := next((d for d in src.african() if d.id == t), None):
            return d
        raise SystemExit(f"The Court's list has no document with the id {t}.")
    if m := re.fullmatch(r"(a\d{3}-?\d{4})(?:\.(\d+))?", t):
        parent = next((d for d in src.african() if d.id == m[1]), None)
        if not parent:
            raise SystemExit(f"The Court's list has no advisory proceeding with the id {m[1]}.")
        return parent if not m[2] else next((d for d in src.advisory_files(parent) if d.id == t), None)
    if re.fullmatch(r"co[0-9a-f]{8}", t):
        if d := next((d for d in comesa.decisions() if d.id == t), None):
            return d
        raise SystemExit(f"The COMESA Court's list has no decision with the id {t}.")
    if re.fullmatch(r"ea[0-9a-f]{8}(?:\.\d)?", t):
        if d := eacj.by_id(t):
            return d
        raise SystemExit(f"The East African Court's list has no case with the id {t}.")
    if re.fullmatch(r"[a-z0-9]{8,30}", t):  # IHRDA's, but it can also be a name
        return next((d for d in src.ecowas() if d.id == t), None)
    return None


def candidates(target: str) -> list[Doc]:
    """Every document that the number or the name can mean, opinions left out."""
    if n := number(target):
        if n[0] == AFRICAN:
            return [d for d in src.african() if n[1] in d.numbers and not d.of and ("dvisory" in d.kind or "dvisory" not in target)]
        if n[0] == EACJ:
            return eacj.by_number(n[1])
        if n[0] == COMESA:
            return comesa.by_number(n[1])
        return [d for d in src.ecowas() if f"ECW/CCJ/{n[1]}" in d.numbers or n[1] in {y for x in d.more["app"] for y in src.ecowas_no(x)}]
    found = [d for d in src.african() + src.ecowas() if not d.of and (src.same_words(target, d.name + " " + " ".join(d.states)) or d.doubt and src.same_words(target, d.doubt))] + eacj.by_words(target)
    trade = comesa.by_words(target)
    if (trade or not found) and (near := comesa.spelt_otherwise(target)):
        print(f"SPELT OTHERWISE in the COMESA Court's list, and perhaps another party: {', '.join(f'id {d.id} ({d.name})' for d in near)}")
        trade += near
    return found + trade


def nothing(target: str) -> str:
    if n := number(target):
        if n[0] == AFRICAN:
            return f"The African Court's list has no decision in {n[1]}. For the East African Court of Justice put EACJ before the number. A case can be registered and still be without one: run `case \"{n[1]}\"`."
        if n[0] == COMESA:
            return f"The COMESA Court's list has no {n[1][0]} no. {n[1][1]} of {n[1][2]}. For the user: {comesa.PAGE}"
        if n[0] == EACJ:
            return (f"No {n[1][0]} no. {n[1][1]} of {n[1][2]} was found on the East African Court's site. This does not show that it does not exist: its list gives no number for "
                    f"most decided cases. Try the parties' names. For the user: {eacj.SEARCH}")
        return (f"IHRDA's list has no ECW/CCJ/{n[1]}. This does not show that it does not exist: the list is not the Court's own. Judgments (JUD), rulings (RUL) and "
                "applications (APP) have numbers of their own: try the parties' names. For the user: https://courtecowas.org (its robots.txt asks Claude not to fetch it).")
    return (f"No case name has all these words: {target!r}. Try one surname only (spellings differ), or `search` in the full text.")


def find(target: str) -> Doc:
    """The one document that target names; with several, a list and an end."""
    if d := by_id(target):
        return d
    all_of_them = candidates(target)
    if not all_of_them:
        raise SystemExit(nothing(target))
    own = [d for d in all_of_them if d.main and (d.court != EACJ or d.date)] or all_of_them
    if len(own) > 1 and len({(d.court, d.date, *d.numbers) for d in own}) == 1 and own[0].court == ECOWAS and own[0].numbers and own[0].date:
        own.sort(key=lambda d: len(d.files), reverse=True)
        print("IHRDA has this judgment more than once; this is the record with the most files. The other: " + ", ".join(f"id {d.id} ({tongues(d)})" for d in own[1:]))
        return own[0]
    if len(own) == 1:
        if left := len(all_of_them) - 1:
            print(f"[the case has {left} order{'s' * (left > 1)} too: `case` lists {'them' if left > 1 else 'it'}]")
        return own[0]
    print(f"{len(own)} decisions fit {target!r}. Choose by the id:")
    for d in own[:40]:
        show(d, True)
    if len(own) > 40:
        print(f"  [{len(own) - 40} more: give more words, or the number]")
    raise SystemExit(1)


# ---------------------------------------------------------------------------
# Reading a document


_DONE = re.compile(r"(?:Done|DONE|Given|Delivered|Fait|FAIT|D[ée]lib[ée]r[ée]|Rendu)\b[^\f]{0,300}?\b(?:English|French|anglais|fran[çc]ais)\b[^\f]{0,160}?(?:authoritative|authentic|faisant foi|fait foi|font foi)")


def authentic(text: str) -> str:
    """"Done at Arusha, ..., in English and French, the French text being authoritative"."""
    found = [re.sub(r"\s+", " ", m) for m in _DONE.findall(text)]
    return found[0] if found else ""


_STARS = re.compile(r"(?m)^[^\S\n]*(?:[*\u2217\uf02a][^\S\n]*){3}$")
_HEAD = re.compile(r"(?m)(?:^|(?<=\f))[^\S\n]*((?:[IVX]{1,6}|[A-Z]|[ivx]{1,5})[.)][^\S\n]+(?=[^\W\d_])[^\n]{3,140})$")


_SUBMITS = re.compile(r"\W*\d+\s*\.?\s*(?:The\s+(?:Applicants?|Respondents?)\b[^.;]{0,60}?\b(?:submits?|alleges?|contends?|argues?|avers?|asserts?|maintains?|claims?|requests?|prays?|disputes?|objects?)\b|"
                      r"(?:Les?|L['\u2019])\s*(?:Requ[ée]rants?|[ÉE]tat\s+d[ée]fendeur)\b[^.;]{0,60}?\b(?:soutien\w+|all[èe]gue\w*|affirme\w*|fait\s+valoir|font\s+valoir|conteste\w*|demande\w*|conclu\w*)\b)")


def sections(text: str) -> list[tuple[int, int, bool]]:
    """[(first, last paragraph, whether after the asterisks)]. In judgments from about 2018 on, a line "***" parts what
    the parties submit under a heading from what the Court says; only headings with such a line are given."""
    runs = pt.parts(text)
    k = pt._main(text, 0, runs) if runs else -1
    if k < 0:
        return []
    own = runs[k]
    stars = [m.start() for m in _STARS.finditer(text, own[0][1], own[-1][1])]
    heads = [m.start() for m in _HEAD.finditer(text, own[0][1], own[-1][1]) if not re.search(r"[;,.]$", m.group(1).strip())]
    out = []
    for i, s in enumerate(stars):
        # A stretch from one *** to the next without a heading holds both the Court's words and the next submissions
        a = max((h for h in heads if (stars[i - 1] if i else 0) < h < s), default=None)
        b = min((h for h in heads if h > s), default=own[-1][1] + 1)
        if i + 1 < len(stars) and b > stars[i + 1]:
            b = s
        before = [n for n, p in own if a is not None and a < p < s]
        after = []
        for n, p in own:
            if s < p < b:
                if _SUBMITS.match(text, p):  # a heading or a *** was not recognised
                    break
                after.append(n)
        out += [(ns[0], ns[-1], late) for ns, late in ((before, False), (after, True)) if ns]
    return out


def whose(a, text: str) -> list[tuple[int, str]] | None:
    """Prints whose words the paragraphs asked for are, as far as the asterisks tell. For `grep`: the places by name."""
    found = sections(text)
    if not found:
        return None
    side = lambda late: "after the ***: the Court's reasoning" if late else "before the ***: the parties' submissions"  # noqa: E731
    if a.cmd == "get":
        print("WHOSE WORDS, by the lines \"***\": the Court's reasoning in para. " + ", ".join(f"{x}-{y}" if y > x else str(x) for x, y, late in found if late)
              + "; the parties' submissions in para. " + (", ".join(f"{x}-{y}" if y > x else str(x) for x, y, late in found if not late) or "none")
              + ". The rest is not divided so: read it before you say whose words they are.")
    elif a.cmd == "para" and not a.part:
        try:
            asked = pt.ranges(a.asked)
        except (SystemExit, ValueError):
            asked = []
        for x, y, late in found:
            if any(lo <= y and hi >= x for lo, hi in asked):
                print(f"WHOSE WORDS: para. {x}" + (f"-{y}" if y > x else "") + f" stand {side(late)}. Check in the paragraph itself.")
    runs = pt.parts(text)
    k = pt._main(text, 0, runs)
    where = [(p, f"para. {n}" + next((f", {side(late)}" for x, y, late in found if x <= n <= y), "")) for n, p in runs[k]]
    # a hit in a heading belongs to what follows it, not to the paragraph before
    for m in _HEAD.finditer(text, runs[k][0][1], runs[k][-1][1]):
        after = next(((n, p) for n, p in runs[k] if p > m.start()), None)
        if after and after[1] - m.end() < 400 and not re.search(r"[;,]$", m.group(1).strip()) and re.match(r"[IVXA-Z]", m.group(1)):
            where.append((m.start(1), f"in a heading above para. {after[0]}"))
    where += [(p, f"part {j + 1} (not the main numbering), para. {n}") for j, r in enumerate(runs) if j != k for n, p in r]
    return sorted(where)


def _numbers_in(text: str) -> set[str]:
    """The application numbers on the first pages; a machine reads the stroke as 1, l or I."""
    return {f"{int(n):03}/{y}" for n, y in re.findall(r"(?<!\d)(\d{3})\s*[/1lI|\\-]?\s*(20[012]\d)(?!\d)", text)}


_COMMON = set("""others other another more african africa africaine africains international internationale human rights droits homme peuples peoples union republic
republique united federal democratic islamic state states lawyers association organisation organization commission court national people""".split())


def check(d: Doc, text: str) -> None:
    """The databases can have the wrong file at a record, or the wrong names (014/2026: Mali for Malawi, seen 2026-12-30)."""
    first = "\f".join(text.split("\f")[:3])
    if len(re.findall(r"[a-zA-Z]{3,}", first)) < 40:  # a scan, or Arabic
        return
    if d.court == AFRICAN:
        flat, there = set(re.findall(r"\w+", pt.norm(first))), _numbers_in(first)
        known = lambda names: {w for x in names for w in re.findall(r"\w+", pt.norm(x)) if len(w) > 3 and w not in _COMMON}  # noqa: E731
        who, state = known([d.name.split(" v. ")[0]]), known(d.states)
        numbered = bool(there & set(d.numbers))
        # the State is on every first page; "Tanzanie" in French. An applicant's name can share a word with another's
        named = any(x.startswith(w[:5]) for w in state for x in flat) if state else bool(who & flat)
        if not numbered and (who and not who & flat or not named) or not named and (who or state):
            print(f"CHECK THE DOCUMENT: the Court's list calls it {d.title}, but the first pages of the file "
                  + ("do not name these parties" if numbered else "do not give this number" + (f" (they give {', '.join(sorted(there)[:3])})" if there else ""))
                  + ". The list or the file can be wrong: take the parties and the number from page 1.")
            reader.write(reader.cache_dir() / "doubtful" / d.id, "")  # for `case` and `search`
    elif d.numbers and (there := {f"ECW/CCJ/{n}" for n in src.ecowas_no(first)}) and not there & set(d.numbers) and not any(x.startswith("ECW/CCJ/APP") for x in there):
        print(f"CHECK THE DOCUMENT: IHRDA calls it {d.numbers[0]}, and its first pages say {', '.join(sorted(there)[:3])}. See page 1.")


def choose_file(d: Doc, lang: str) -> tuple[str, str]:
    """(language, address), and a word about it when it is not the language asked for."""
    if not d.files:
        raise SystemExit(f"{d.title}: the database has no file for it." + (" It is pending." if "pending" in d.kind else ""))
    if lang in d.files:
        if again := [f"{url}" for x, url in d.files.items() if x[:2] == lang and x != lang]:
            print("ANOTHER FILE in this language, perhaps a revised one: " + ", ".join(again))
        return lang, d.files[lang]
    got = next((x for x in ("en", "fr", "pt", "?") if x in d.files), next(iter(d.files)))
    print(f"NO {src.LANGUAGES[lang].upper()} FILE is known. " + (f"This is the {src.LANGUAGES[got[:2]]} one" if got[:2] in src.LANGUAGES else
          "The language of this one is not known: see page 1") + f" (there are: {tongues(d)}).")
    return got, d.files[got]


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        reader.warn_scan(a.pdf, text, False)
        a.where = whose(a, text)
        return text
    target = a.target.pop(0) if a.target else ""
    if not target:
        raise SystemExit("Give the document in quotation marks: \"007/2015\", \"ECW/CCJ/JUD/05/08\", or its id.")
    d = find(target)
    if d.id.startswith("a") and "." not in d.id and d.court == AFRICAN:
        parts = src.advisory_files(d)
        d = next((x for x in parts if not x.of), None) or d
    if d.court == EACJ and "." not in d.id:
        both = eacj.documents(d)
        d = next((x for x in both if x.files), both[0])
        if later := [x for x in both if x.files and x.id != d.id]:
            print("THE CASE HAS ANOTHER JUDGMENT: " + ", ".join(f"id {x.id} ({x.kind}, {x.date or 'no date'})" for x in later))
    print(f"{d.court}: {d.title}\n{d.kind}{f' by {d.judges}' if d.judges else ''}, {d.date or 'no date'}; id {d.id}")
    doubts(d)
    if d.court == EACJ:
        print(EACJ_FROM_PAGE_1)
    if d.of and "pinion" in d.kind:
        print("A JUDGE'S OWN OPINION, not the Court's words.")
    lang, url = choose_file(d, a.lang)
    got = reader.fetch(f"{ {ECOWAS: 'ecowas', EACJ: 'eacj', COMESA: 'comesa'}.get(d.court, 'african') }_{d.id}_{lang.strip('?') or 'x'}", url)
    if not got:
        raise SystemExit(src.COULD_NOT.format("the address of the file did not give a PDF.", url))
    a.pdf, text = got
    a.text_file = reader.text_file(a.pdf)
    print(f"{'From IHRDA, not the Court itself' if d.court == ECOWAS else 'The Court’s own PDF'}: {url}")
    if a.cmd != "get":
        print(f"Text: {a.text_file}")
    if d.court == ECOWAS:
        print("IHRDA'S COPY: the Court's own site is not open to Claude. For an exact quotation, ask the user to compare it with the Court's PDF.")
    if len(re.findall(r"[^\W\d_]{2,}", text)) < 15 * max(text.count("\f"), 1):
        print(f"SCAN WITHOUT TEXT, {text.count(chr(12))} pages: `para`, `page` and `grep` find nothing here. Read the pages as images: "
              f"pdftoppm -r 110 -png -f 1 -l 5 \"{a.pdf}\" page, and look at the PNG files. The operative part is on the last pages. "
              f"To find a place in a long one, let OCR read it first: pdftoppm -r 200 -gray -png \"{a.pdf}\" ocr; ls ocr-*.png | OMP_THREAD_LIMIT=1 xargs -P 4 -I X tesseract X X -l "
              f"{ {'en': 'eng', 'fr': 'fra', 'pt': 'por'}.get(lang[:2], 'eng') } (a text file for each page, four pages at a time). Quote from the image, not from the OCR.")
        a.scan = True
        if a.cmd != "get":
            raise SystemExit(1)
    elif pt.is_ocr(a.pdf, text):
        print("MACHINE-READ SCAN: letters and paragraph numbers can be wrong or missing. Check a quotation against the page "
              f"(pdftoppm -r 110 -png -f N -l N \"{a.pdf}\" page).")
    check(d, text)
    if said := authentic(text):
        print(f"LANGUAGE: \"{said}\"")
    elif d.court == AFRICAN and d.main and lang != "ar" and a.cmd in ("get", "para"):
        print("LANGUAGE: no clause was recognised. A stamp or a signature can cover it: look at the last page as an image before you say which text is authoritative.")
    if d.court == ECOWAS and (n := len(re.findall(r"(?m)^\s*\u00d7 ", text))) > 2:
        others = [x for x in src.ecowas() if x.id != d.id and set(x.numbers) & set(d.numbers)]
        print(f"TEXT INSERTED BY IHRDA in {n} places: after an article that the judgment cites comes a line that begins with \"\u00d7\" and the article's whole text, often to a "
              "line with \")\". It is NOT in the judgment. Leave it out of a quotation, and compare"
              + (" with the other record: " + ", ".join(f"id {x.id} ({tongues(x)})" for x in others) if others else " with the Court's PDF") + ".")
    a.where = whose(a, text)
    return text


# ---------------------------------------------------------------------------
# Commands


def short_of(r: dict) -> bool:
    return r["id"] in src.summaries()


def state_filter(want: str | None):
    if not want:
        return lambda states: True
    words = {"ivory coast": "ivoire", "cote d'ivoire": "ivoire", "the gambia": "gambia", "cape verde": "verde"}.get(pt.norm(want), pt.norm(want))
    # "Republic of Niger" is not "Federal Republic of Nigeria", nor "Guinea" "Guinea-Bissau"
    rx = re.compile(rf"(?<!\w){re.escape(words)}(?![\w-])(?! bissau)")
    return lambda states: any(rx.search(pt.norm(s)) for s in states)


def in_time(date: str, a) -> bool:
    return (not a.since or date >= a.since) and (not a.until or date[:len(a.until)] <= a.until) if date else not (a.since or a.until)


# With these in it IHRDA's search loses most hits ("mandatory death penalty" 35, with "of" 5; "peine de mort obligatoire" none): seen 2026-12-30
_COMMON_WORDS = set("""a an and are as at be been by for from had has have he her his if in into is it its no not of on or other she so such that the their them then there these they this to
 under upon was were which who will with within without against state le la les l un une des du de d et ou en au aux dans par pour sur avec sans que qui ne pas non son sa ses ce cette est
 sont contre o os as um uma do da dos das e ou em no na nos nas por para com sem que não nao se seu sua""".split())


def common(x: str) -> bool:
    return x.lower().strip("'\u2019.,;:") in _COMMON_WORDS


def boolean(words: list[str], phrases: list[str]) -> str:
    """IHRDA puts OR between words: "legal aid Rwanda" would give nearly every case. Unless the user says otherwise, all are required."""
    parts = [w for x in words for w in re.findall(r'"[^"]*"|\S+', x if " " not in x or '"' in x or re.search(r"\b(?:OR|AND|NOT)\b", x) else x)]
    if not re.search(r"\b(?:OR|AND|NOT)\b", " ".join(parts)):
        if kept_words := [w for w in parts if not common(w)]:
            parts = kept_words
        parts = [x for i, w in enumerate(parts) for x in (["AND", w] if i else [w])]
    joined = " ".join(parts)
    if phrases and re.search(r"\bOR\b", joined):
        joined = f"({joined})"
    return " AND ".join(([joined] if joined else []) + [f'"{x.strip(chr(34))}"' for x in phrases])


def excerpts(r: dict) -> None:
    for page, text in r["excerpts"][:2]:
        print(f"      IHRDA's copy, p. {page}: ...{text[:260]}...")
    if not r["excerpts"]:
        print("      only in IHRDA's own data or summary, not in the text")


def paged(a, items: list) -> list:
    if items and (a.page - 1) * PAGE >= len(items):
        print(f"  No hits on page {a.page}: the last page is {(len(items) + PAGE - 1) // PAGE}.")
    return items[(a.page - 1) * PAGE:a.page * PAGE]


def more(a, items: list) -> None:
    if len(items) > a.page * PAGE:
        print(f"  [{len(items) - a.page * PAGE} more: --page {a.page + 1}]")


def coverage(a, docs: list[Doc]) -> None:
    """What a full-text search did not see of the African Court."""
    have = src.covered(docs)
    should = [d for d in docs if d.main and "pending" not in d.kind and a.state_ok(d.against) and in_time(d.date, a)]
    lost = [d for d in should if d.id not in have]
    if not lost:
        print(f"\nIHRDA has all of the African Court's {len(should)} judgments, rulings and advisory opinions within these limits.")
        return
    years = Counter(d.date[:4] for d in lost)
    print(f"\nNOT SEARCHED: {len(lost)} of the African Court's {len(should)} judgments, rulings and advisory opinions"
          + (" within these limits" if a.state or a.since or a.until else "") + " are not in IHRDA's database, or only as a press summary (most: "
          + ", ".join(f"{y}: {n}" for y, n in years.most_common(4)) + "). Tell the user. " + ("" if a.unsearched else "--unsearched lists them."))
    if a.unsearched:
        lost.sort(key=lambda d: d.date, reverse=True)
        if a.words or a.phrase:  # --page is the hits' here
            for d in lost:
                show(d)
        else:
            for d in paged(a, lost):
                show(d)
            more(a, lost)


def text_search(a) -> None:
    words = boolean(a.words, a.phrase or [])
    if a.court not in ("eacj", "comesa"):
        print(f"Full text in {src.LANGUAGES[a.lang]}, through IHRDA's Case Law Analyser: {words}")
        if left := [w for x in a.words for w in ([] if x.startswith('"') else x.split()) if common(w)]:
            if not re.search(r"\b(?:OR|AND|NOT)\b", " ".join(a.words)):
                print(f"  (common words left out, since IHRDA's search loses hits with them: {', '.join(dict.fromkeys(left))}. For the exact words use --phrase)")
        if " AND " in words and not a.phrase:
            print("  (the words can stand anywhere in a document, far apart: a hit need not be about the subject, so the number of hits is not the number of cases on it)")
    if a.court in (None, "african"):
        docs = src.african()
        hits, seen = [], {}
        for r in src.ihrda(AFRICAN, words, a.lang):
            mine = src.court_docs(r, docs)
            if a.state_ok([s for d in mine for s in d.against] or r["states"]) and in_time((mine[0].date if len(mine) == 1 else r["date"]) or r["date"], a):
                one = (mine[0].id if len(mine) == 1 else r["title"]) + (" opinion " + r["title"] if src.is_opinion(r) else "")
                if one in seen:  # IHRDA can have a decision twice
                    seen[one]["excerpts"] = seen[one]["excerpts"] or r["excerpts"]
                    continue
                seen[one] = r
                hits.append((r, mine))
        hits.sort(key=lambda x: not x[0]["excerpts"])  # what stands in the text before what only IHRDA's data say
        if a.sort == "date":
            hits.sort(key=lambda x: x[0]["date"], reverse=True)
        print(f"\nAFRICAN COURT: {len(hits)} documents" + (f", page {a.page}" if a.page > 1 else "") + (", most relevant first:" if a.sort != "date" else ", newest first:"))
        for r, mine in paged(a, hits):
            if src.is_opinion(r):
                print(f"  {r['date'] or 'no date'}  {r['title']}\n      A JUDGE'S OPINION, not the Court; the Court's file: "
                      + (", ".join(f"id {d.id} ({d.judges or d.kind})" for d in src.opinions(r, docs, mine)) or "not found in its list"))
            elif len(mine) == 1:
                show(mine[0])
            elif mine:
                print(f"  {r['date'] or 'no date'}  {r['title']}\n      IHRDA's date fits none of the Court's decisions in the case: " + ", ".join(f"id {d.id} ({d.kind}, {d.date})" for d in mine[:6]))
            else:
                print(f"  {r['date'] or 'no date'}  {r['title']}\n      not found in the Court's own list; IHRDA's page: {src.IHRDA}/entity/{r['id']}")
            if short_of(r):
                print("      IHRDA HAS ONLY THE PRESS SUMMARY of this one: the judgment itself was not searched")
            excerpts(r)
        more(a, hits)
        if a.lang == "en" or a.unsearched:
            coverage(a, docs)
        else:
            print("\nNOT SEARCHED: IHRDA lacks many of the Court's decisions, and has fewer in this language than in English. Tell the user. --unsearched lists those it lacks altogether.")
    if a.court in (None, "ecowas"):
        docs = {d.id: d for d in src.ecowas()}
        hits = [r for r in src.ihrda(ECOWAS, words, a.lang) if a.state_ok(r["states"]) and in_time(r["date"], a)]
        hits.sort(key=lambda r: not r["excerpts"])
        if a.sort == "date":
            hits.sort(key=lambda r: r["date"], reverse=True)
        print(f"\nECOWAS COURT: {len(hits)} documents" + (f", page {a.page}" if a.page > 1 else "") + (", most relevant first:" if a.sort != "date" else ", newest first:"))
        for r in paged(a, hits):
            if r["id"] in docs:
                show(docs[r["id"]])
            else:
                print(f"  {r['date']}  {r['title']}; id {r['id']}")
            excerpts(r)
        more(a, hits)
        print(f"\n{ECOWAS_GAPS} Tell the user.")
    if a.court in (None, "eacj"):
        eacj_search(a, " ".join(re.sub(r'"', "", x) for x in a.words + (a.phrase or []) if x not in ("AND",)))
    if a.court in (None, "comesa"):
        comesa_search(a, " ".join(x.replace('"', "") for x in a.words + (a.phrase or [])))
    if a.court in ("eacj", "comesa"):
        return
    print("\nIHRDA is only for finding: read and cite the decision itself (`grep`, `para`). A hit can be in a footnote or in what a party argued.")


def eacj_search(a, words: str = "") -> None:
    """The East African Court's own filters. words: on the cases' pages, as the site itself searches."""
    where = eacj.state(a.state) if a.state else None
    if a.state and not where:
        print(f"\nEAST AFRICAN COURT: not searched, since its site lists no {a.state}.")
        return
    if re.search(r"\b(?:OR|NOT)\b", words):
        print("\nEAST AFRICAN COURT: not searched, since its site knows no OR and NOT. Search the words one at a time with --court eacj.")
        return
    if words and a.lang != "en":
        print("\nEAST AFRICAN COURT: not searched, since its cases are in English.")
        return
    if re.search(r"\b\d{1,3}\s*(?:of|/)\s*20\d\d\b", words):
        print(f"\nEAST AFRICAN COURT: its search does not find numbers. Use `case \"EACJ Reference No. ...\"` (or Application, Appeal, Taxation).")
        return
    division = {"first": "first-instance-division", "appeal": "appellate-court"}.get(a.division or "", "")
    found, tags, cut = eacj.search(words, where or "", division, tags_only=bool(a.subject and not (a.words or a.phrase)))
    done = sorted((d for d in found if d.date and in_time(d.date, a)), key=lambda d: (d.id in tags, d.date), reverse=True)
    open_ones = [d for d in found if not d.date]
    print(f"\nEAST AFRICAN COURT, by its site's own search ({', '.join(x for x in (words and 'words: ' + words, a.state and 'tagged ' + a.state) if x) or 'all'}): "
          f"{len(done)} decisions, " + ("those with the site's keyword first, then " if tags else "") + "newest first:")
    for d in paged(a, done):
        show(d)
        if d.id in tags:
            print(f"      has the site's keyword \"{words}\"")
    more(a, done)
    if open_ones:
        print(f"  {len(open_ones)} more have no date of delivery: mostly pending, but some are decided." + ("" if a.pending else " --pending lists them."))
        for d in open_ones[:60] if a.pending else []:
            show(d)
        if a.pending and len(open_ones) > 60:
            print(f"  [{len(open_ones) - 60} more: narrow the search with words or --state]")
    if cut:
        print("  THE SITE CUT ITS SEARCH OFF: it keeps only its 200 best hits, and these words have more. Titles and keywords were searched in full, summaries were not. Use rarer words as well.")
    print(f"\n{'Only the site’s keywords were searched, and many cases have none: search the words too. ' if words and not (a.words or a.phrase) else EACJ_GAPS + ' Tell the user. ' if words else ''}{'The State is the site’s tag, and a case against the Community can have them all. ' if a.state else ''}Run `case <id>` for the site's "
          "summary and verdict.")


def comesa_search(a, words: str) -> None:
    fits = lambda docs: [d for d in docs if a.state_ok([d.name]) and in_time(d.date, a)]  # noqa: E731
    near = fits(comesa.spelt_otherwise(words)) if words else []
    found = fits(comesa.by_words(words) if words else comesa.decisions()) + near
    if not found and a.court != "comesa":
        return
    print(f"\nCOMESA COURT, by the parties' names in its list{f' ({a.state} on either side, or in a company’s name)' if a.state else ''}: {len(found)} decisions, newest first:")
    for d in paged(a, sorted(found, key=lambda d: d.date, reverse=True)):
        show(d)
        if d in near:
            print("      SPELT OTHERWISE in the list than you wrote it: see that it is the same party")
    more(a, found)
    if a.court == "comesa":
        print("\nOnly names and numbers can be searched, and dates are years. The list is short (some 40 decisions, mostly trade and staff cases): without words `search --court comesa` lists it all.")


FINDINGS = {"violation": "Found violation", "none": "Found no violation", "undecided": "Did not interpret and apply"}


def data_search(a) -> None:
    """By article, finding, subject, State, date and kind: no full text, so it covers the scans and what IHRDA lacks."""
    tagged = bool(a.article or a.finding or a.subject)
    about = ", ".join(x for x in (a.article and f"article {a.article} of the African Charter", a.finding and f"finding: {a.finding}", a.subject and f"subject: {a.subject}", a.state,
                                  a.since and f"from {a.since}", a.until and f"to {a.until}") if x)
    if a.court in (None, "african"):
        docs, notes = [d for d in src.african() if not d.of and a.state_ok(d.against) and in_time(d.date, a)], {}
        if a.type:
            docs = [d for d in docs if (d.main if a.type == "judgment" else "Provisional" in d.kind if a.type == "provisional" else "dvisory" in d.kind if a.type == "advisory" else True)]
        if tagged:
            for c in src.cases():
                arts = [x for x in c["articles"] if (not a.article or x[0] == "African Charter" and x[1] == a.article) and (not a.finding or x[3] == FINDINGS[a.finding])]
                if (arts or not (a.article or a.finding)) and (not a.subject or any(src.same_words(a.subject, s) for s in c["subjects"])):
                    notes[c["number"]] = ("; ".join(f"{t} art. {n}: {f or 'no finding given'}" for t, n, _, f in arts[:6]) if a.article or a.finding else ", ".join(c["subjects"]))
            docs = [d for d in docs if d.main and "dvisory" not in d.kind and set(d.numbers) & set(notes)]
        docs.sort(key=lambda d: d.date, reverse=True)
        print(f"AFRICAN COURT, by its own data ({about or 'all'}): {len(docs)} decisions, newest first:")
        for d in paged(a, docs):
            show(d)
            for n in d.numbers:
                if notes.get(n):
                    print(f"      tagged ({n}): {notes[n]}")
        more(a, docs)
        if tagged:
            within = [d for d in src.african() if d.main and "dvisory" not in d.kind and a.state_ok(d.against) and in_time(d.date, a)]
            by = {c["number"]: c for c in src.cases()}
            other = [d for d in within if d not in docs and a.article and any(x[0] == "African Charter" and x[1] == a.article for n in d.numbers for x in by.get(n, {}).get("articles", []))]
            bare = [d for d in within if not any(by.get(n, {}).get("subjects" if a.subject else "articles") for n in d.numbers)]
            print("\nJUDGMENTS CAN BE MISSING FROM THIS LIST: " + (f"{len(other)} more within these limits are tagged with article {a.article} but another finding (--finding none, --finding undecided), "
                  "and the tag can be wrong; " if a.finding and a.article else "") + f"{len(bare)} have no {'subject' if a.subject else 'article'} tagged at all. For a complete answer read the "
                  "operative part of these too, and tell the user what you did not check.")
            print(f"{TAGS} The tags are the case's, not the single decision's.")
    if a.court in (None, "ecowas") and a.type not in ("provisional", "advisory"):
        rx = re.compile(rf"ACHPR\s*{re.escape(a.article)}(?![\d])") if a.article else None
        key = {"violation": ("violated",), "none": ("not_violated",), "undecided": ()}.get(a.finding or "", ("violated", "not_violated", "alleged"))
        found = []
        for d in src.ecowas():
            tags = [(k, x) for k in key for x in d.more[k] if not rx or rx.search(x)]
            if (not (rx or a.finding) or tags) and (not a.subject or src.same_words(a.subject, " ".join(d.more["subjects"]))) and a.state_ok(d.against) and in_time(d.date, a):
                found.append((d, tags if rx or a.finding else []))
        found.sort(key=lambda x: x[0].date, reverse=True)
        print(f"\nECOWAS COURT, by IHRDA's data ({about or 'all'}): {len(found)} decisions, newest first:")
        for d, tags in paged(a, found):
            show(d)
            if tags:
                print("      tagged: " + "; ".join(dict.fromkeys(f"{k.replace('_', ' ')}: {x}" for k, x in tags[:6])))
        more(a, found)
        print(f"\n{IHRDA_TAGS} IHRDA's list is not the Court's own, and can lack decisions.")


def cmd_search(a) -> None:
    a.state_ok = state_filter(a.state)
    refused = [x for x, given, ok in (("--division", a.division, a.court == "eacj"), ("--pending", a.pending, a.court == "eacj"), ("--article", a.article, a.court not in ("eacj", "comesa")),
                                      ("--finding", a.finding, a.court not in ("eacj", "comesa")), ("--type", a.type, a.court not in ("eacj", "comesa")), ("--subject", a.subject, a.court != "comesa")) if given and not ok]
    if refused:
        raise SystemExit(f"{' and '.join(refused)} cannot be used {'with --court ' + a.court if a.court else 'without --court eacj'}. " + {
            "eacj": "Search the East African Court with words, --subject \"rule of law\", --state, --division or dates.",
            "comesa": "Search the COMESA Court with a party's name, --state or years."}.get(a.court, "--division and --pending are for the East African Court only."))
    for x in (a.since, a.until):
        if x and not re.fullmatch(r"\d{4}(-\d\d-\d\d)?", x):
            raise SystemExit(f"Give a date as 2018 or 2018-06-30, not {x!r}.")
    if a.article and not re.fullmatch(r"\d{1,2}", a.article):
        raise SystemExit("Give the article of the African Charter as a number only: --article 7. The tags do not divide it further with any certainty.")
    # only the list of the court asked about: the African Court's server takes seconds to make each page of its own
    if a.state and not any(a.state_ok(d.against) for court, docs in (("african", src.african), ("ecowas", src.ecowas)) if a.court in (None, court) for d in docs()) and not (a.court in (None, "eacj") and eacj.state(a.state)) \
            and not (a.court in (None, "comesa") and any(a.state_ok([d.name]) for d in comesa.decisions())):
        raise SystemExit(f"{'No court’s list has' if not a.court else 'That court’s list does not have'} a respondent {a.state!r}. Give the State's English name, such as Tanzania, Benin, \"Burkina Faso\", \"Ivory Coast\".")
    if a.words or a.phrase:
        if a.article or a.finding or a.subject or a.type:
            raise SystemExit("--article, --finding, --subject and --type search the databases' tags, words search the text: run them apart.")
        text_search(a)
    elif a.unsearched and not (a.article or a.finding or a.subject or a.type):
        if a.court not in (None, "african"):
            raise SystemExit("--unsearched is for the African Court only: there is no complete list of texts to compare with for the others.")
        coverage(a, src.african())
    elif a.court == "eacj":
        eacj_search(a, a.subject or "")
    elif a.court == "comesa":
        comesa_search(a, "")
    elif any((a.article, a.finding, a.subject, a.state, a.since, a.until, a.type)):
        data_search(a)
        if not (a.article or a.finding or a.type) and not a.court:
            eacj_search(a, a.subject or "")
            if a.subject:
                print("\nCOMESA COURT: not searched, since its list has no subjects.")
            else:
                comesa_search(a, "")
        elif not a.court:
            print("\nEAST AFRICAN COURT and COMESA COURT: not searched, since their sites have no such tags. Search the first with words and --court eacj, the second with a party's name or --state.")
    else:
        raise SystemExit("Give words to search for, or --article, --finding, --subject, --state, --since, --until, --type.")


def show_african_case(n: str, but_first: str = "") -> bool:
    docs = [d for d in src.african() if n in d.numbers]
    c = src.case_data(n)
    adv = [d for d in docs if "dvisory" in d.kind]
    if not c and not docs:
        return False
    own = [d for d in docs if d not in adv]
    if own and not c:  # it can lack a case that has decisions
        c = {"name": own[0].name, "received": "", "status": "", "carried_out": "", "articles": [], "subjects": []}
    if c:
        print(f"{AFRICAN}: {n} {c['name']}\nReceived: {c['received'] or 'not given'}; status: {c['status'] or 'not given'}; implementation, by the Court's data: {c['carried_out'] or 'not given'}")
        by: dict[str, list[str]] = {}
        for t, art, _, f in c["articles"]:
            by.setdefault(f or "no finding given", []).append(f"{t} art. {art}")
        if (mains := [d for d in docs if not d.of]) and all(d.doubt for d in mains):  # else it stands at the decision itself
            doubts(mains[0])
        for f, arts in by.items():
            print(f"{f}: {', '.join(dict.fromkeys(arts))}")
        if c["subjects"]:
            print(f"Subjects: {', '.join(c['subjects'])}")
        if c["articles"] or c["subjects"]:
            print(TAGS)
        print("\nDecisions, newest first (the list can lack a separate opinion: the last page of the decision names those appended):" if own else "\nNo decision yet.")
        for d in sorted((d for d in own if not d.of), key=lambda d: d.date, reverse=True):
            show(d)
            for o in (o for o in own if o.of == d.id):
                print(f"      with it: {o.kind}{f' by {o.judges}' if o.judges else ''}; id {o.id}; {tongues(o)}")
        who = pt.norm(c["name"].split(" v. ")[0])
        others = {(m, d.name) for d in src.african() if not d.of and d.kind != "Advisory opinion" and pt.norm(d.name.split(" v. ")[0]) == who for m in d.numbers if m != n}
        if who and others:
            print("\nOther cases by the same applicant (an application for review, interpretation or reparations can have a number of its own):")
            for m, name in sorted(others)[:20]:
                print(f"  {m} {name}")
    for d in adv:
        print(f"{chr(10) if c else ''}ADVISORY PROCEEDING {n}: {d.name}\n{d.kind}{f', {d.date}' if d.date else ''}")
        for x in src.advisory_files(d):
            print(f"  {x.date}  {x.kind}; id {x.id}; {tongues(x)}")
        print("  The list can lack a separate opinion: the last page of the opinion names those appended.")
    if c and adv:
        print("\nTWO MATTERS HAVE THIS NUMBER, a case and an advisory proceeding: say which one you mean when you cite.")
    return True


def show_ecowas(d: Doc) -> None:
    r = d.more
    print(f"{ECOWAS}: {d.title}\n{d.kind}, {d.date or 'no date'}; against {', '.join(d.states) or 'not given'}; application {', '.join(r['app']) or 'not given'}; id {d.id}")
    for k, name in (("outcome", "Outcome"), ("subjects", "Subjects"), ("alleged", "Alleged"), ("violated", "Violated"), ("not_violated", "Not violated")):
        if r[k]:
            print(f"{name}: {'; '.join(r[k])}")
    print(IHRDA_TAGS)
    if r["summary"]:
        print(f"IHRDA's summary (not the Court's words): {r['summary'][:1500]}{' ...' if len(r['summary']) > 1500 else ''}")
    for lang, url in d.files.items():
        print(f"File, {src.LANGUAGES.get(lang[:2], 'language not known')}: {url}")
    print(f"IHRDA's page: {src.IHRDA}/entity/{d.id}")


def show_eacj(d: Doc) -> None:
    both = eacj.documents(d)
    m = both[0].more
    print(f"{EACJ}: {d.name}\n{m['no'] or 'no number given'}; filed {m['filed'] or 'not given'}; respondent: {m['respondent'] or 'not given'}; id {d.id}")
    for k, name in (("articles", "Articles"), ("subjects", "Keywords")):
        if m[k]:
            print(f"{name}, by the site: {m[k]}")
    if m["summary"]:
        print(f"The site's summary: {m['summary'][:2500]}{' ...' if len(m['summary']) > 2500 else ''}")
    for x in both:
        print(f"\n{x.kind}, {x.date or 'no date'}; id {x.id}; {', '.join(x.files.values()) or 'no file'}")
        if x.more["verdict"]:
            print(f"The verdict, as the site gives it: {x.more['verdict'][:2500]}{' ...' if len(x.more['verdict']) > 2500 else ''}")
    print(f"Page: {m['address']}\n{EACJ_FROM_PAGE_1} The summary and the verdict are the site's, sometimes words from the judgment: check them in the judgment before you quote. "
          "An appeal has mostly a page of its own: search the parties' names.")


def cmd_case(a) -> None:
    target = " ".join(a.target)
    n = number(target)
    d = None if n else by_id(target)
    if n and n[0] == AFRICAN or d and d.court == AFRICAN and len(d.numbers) == 1:
        one = n[1] if n else d.numbers[0]
        if not show_african_case(one):
            raise SystemExit(f"The African Court's database has no case {one}. Is it the application's number (three digits and the year: 007/2015)?")
        return
    if d and d.court == AFRICAN:
        show(d)
        print("It decides several cases together. Run `case` on one of the numbers: " + ", ".join(d.numbers))
        return
    if d and d.court == EACJ:
        show_eacj(eacj.by_id(d.id.split(".")[0]) or d)
        return
    found = [d] if d else candidates(target)
    if not found:
        raise SystemExit(nothing(target))
    if len(found) == 1 and found[0].court == ECOWAS:
        show_ecowas(found[0])
        return
    if len(found) == 1 and found[0].court == EACJ:
        show_eacj(found[0])
        return
    if len(found) == 1 and found[0].court == COMESA:
        show(found[0], True)
        print(f"      {found[0].files['en']}\nThe COMESA Court's list has no more than this. Read it with `get {found[0].id}`.")
        return
    african = [x for x in found if x.court == AFRICAN]
    numbers = list(dict.fromkeys(m for x in african for m in x.numbers if src.same_words(target, x.name) or len(x.numbers) == 1))
    if len(numbers) == 1 and len(african) == len(found):
        show_african_case(numbers[0])
        return
    print(f"Documents for {target!r}:")
    for x in sorted(found, key=lambda x: (x.court, x.date), reverse=True)[:60]:
        show(x, True)
    if len(found) > 60:
        print(f"  [{len(found) - 60} more: give more words]")
    print("\nRun `case` on one of them, by its number or id, for its data and separate opinions.")


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}" + ("" if getattr(a, "scan", False) else f"\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)\n{pt.numbering(text)}"))


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="african_courts.py", description="The African Court on Human and Peoples' Rights, the ECOWAS Court, the East African Court of Justice and the COMESA Court")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("case", help='a case\'s data, decisions and separate opinions: "007/2015", "ECW/CCJ/JUD/05/08", Ajavon')
    c.add_argument("target", nargs="+")
    c.set_defaults(run=cmd_case)
    s = sub.add_parser("search", help="words: the full text (IHRDA); without words: the databases' data")
    s.add_argument("words", nargs="*", help='all are required; OR, NOT and "exact phrases" work')
    s.add_argument("--phrase", action="append", help="exact words; can be repeated (all of them are then required)")
    s.add_argument("--court", choices=("african", "ecowas", "eacj", "comesa"), help="one of the four only")
    s.add_argument("--lang", choices=("en", "fr", "pt"), default="en", help="the language of the texts searched")
    s.add_argument("--article", help="an article of the African Charter: 7")
    s.add_argument("--finding", choices=FINDINGS, help="what the court found, by the tags")
    s.add_argument("--subject", help='"fair trial", "death penalty", elections ...')
    s.add_argument("--type", choices=("judgment", "provisional", "advisory"), help="the African Court's kinds of decision")
    s.add_argument("--state", help="the respondent State, in English (COMESA Court: a State on either side)")
    s.add_argument("--since", help="2018 or 2018-06-30")
    s.add_argument("--until", help="2018 or 2018-06-30")
    s.add_argument("--sort", choices=("score", "date"), help="relevance or newest first, for words")
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--division", choices=("first", "appeal"), help="the East African Court's two divisions")
    s.add_argument("--pending", action="store_true", help="list the East African Court's cases without a date of delivery too")
    s.add_argument("--unsearched", action="store_true", help="list the African Court's decisions that a full-text search does not see")
    s.set_defaults(run=cmd_search)
    g = sub.add_parser("get", help='fetch a decision\'s text: "007/2015", "ECW/CCJ/JUD/05/08", an id')
    g.add_argument("target", nargs="*")
    reader.document_options(g, tuple(src.LANGUAGES))
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, tuple(src.LANGUAGES))
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    if a.cmd == "search" and a.page < 1:
        raise SystemExit("--page counts from 1.")
    a.asked = a.target[-1] if a.cmd == "para" else ""
    a.run(a)


reader.configure("african-courts", VERSION, open_doc)

if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
