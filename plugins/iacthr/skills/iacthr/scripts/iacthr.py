#!/usr/bin/env python3
"""iacthr.py - the Inter-American Court of Human Rights: judgments, advisory
opinions, provisional measures and compliance orders, read live from the
Court's case-law database (in Spanish), and its English PDFs. Stdlib only, and
`pdftotext` (poppler) for the PDFs. How the sites behave: docs/iacthr.md in the
repo.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import pages  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import runs  # noqa: E402

VERSION = "0.1.3"
SITE = "https://jurisprudencia.corteidh.or.cr"
FILES = "https://corteidh.or.cr/docs"  # the Court's own PDFs
PAGE = 20        # hits shown at a time
REACH = 500      # the database gives no hits past this
WEEK = 7 * 86400
FIRST = "1979-01-01"  # the Court's first year: the database ignores a range without a start
COULD_NOT = "COULD NOT CHECK: {} This does not mean that there is nothing. Try once more later, or give the user this link: {}"

# The site's own filters: (category, kind of document)
TYPES = {"judgment": ("r06r9jvba33obda", "r06r9jye99o4szy"), "advisory": ("r06r9jvh0djje9e", "r06r9jyx5a802uh"),
         "provisional": ("r06r9jvfcqcqub", "r06r9jyw9287u29"), "compliance": ("r06r9jvo81odjvu", "r06r9jz3o4olhlq")}
STATES = {"Argentina": "r06r5ybrt450400", "Barbados": "r06r5ybrt45d74x", "Bolivia": "r06r5ybrt45evm5", "Brasil": "r06r5ybrt45ges3",
          "Chile": "r06r5ybrt45hxex", "Colombia": "r06r5ybrt45jdhs", "Costa Rica": "r06r5ybrt45kshx",
          "República Dominicana": "r06r5ybrt462t6r", "Ecuador": "r06r5ybrt45o39u", "El Salvador": "r06r5ybrt45pjqr",
          "Guatemala": "r06r5ybrt45rpbl", "Haití": "r06r5ybrt45u6sq", "Honduras": "r06r5ybrt45v7tg", "México": "r06r5ybrt45xflp",
          "Nicaragua": "r06r5ybrt45yody", "Panamá": "r06r5ybrt45zr14", "Paraguay": "r06r5ybrt460rkq", "Perú": "r06r5ybrt461sil",
          "Surinam": "r06r5ybrt463txn", "Trinidad y Tobago": "r06r5ybrt464vrh", "Uruguay": "r06r5ybrt465zml", "Venezuela": "r06r5ybrt46726m"}
OTHER_NAMES = {"brazil": "Brasil", "suriname": "Surinam", "dominican republic": "República Dominicana", "trinidad and tobago": "Trinidad y Tobago",
               "trinidad": "Trinidad y Tobago"}
# Advisory opinions whose English PDF is not called seriea_NN_ing.pdf
ENGLISH_A = {1: "ing1", 10: "ing1", 30: "en", 32: "en"}

# Judgments are printed in one column; a page of signatures could look like two.
columns._gutter = columns._columns_in_part = lambda lines, width: None
runs.install()
reader.TEXT = f".{columns.LAYOUT}a1.txt"  # raise the last number when this skill's own reading of PDFs changes


# ---------------------------------------------------------------------------
# The database


def ask_json(url: str) -> dict | None:
    """The answer as JSON; None for a 404."""
    data = reader.request(url)
    if data is None:
        return None
    try:
        got = json.loads(data)
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise SystemExit(COULD_NOT.format("the database did not answer in the form expected.", SITE))
    return got


def query(**options) -> dict:
    return {k: v for k, v in {"jurisdiction": "EA", "content_type": 79, "type": "document", **options}.items() if v not in (None, "")}


def ask(size: int = PAGE, page: int = 1, **options) -> tuple[list[dict], int]:
    """(the hits on this page, how many there are in all)."""
    url = f"{SITE}/search.json?" + urllib.parse.urlencode(query(per_page=size, page=page, **options))
    got = ask_json(url)
    if got is None or not isinstance(got.get("results"), list) or not isinstance(got.get("count"), int):
        raise SystemExit(COULD_NOT.format("the search did not answer in the form expected.", SITE))
    if got.get("partial_results"):
        reader.note("the database says that these results are only a part: search again before you call the list complete.")
    return [r for r in got["results"] if r.get("title") and r.get("type") == "document"], got["count"]


def titled(phrase: str, size: int = 50, **options) -> tuple[list[dict], int]:
    return ask(size, title=phrase, sort="date", **options)


_MONTHS = {m: i for i, m in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
                                       "diciembre"), 1)} | {"setiembre": 9}


def date_in(title: str) -> str:
    """The date in the title, which is the decision's own; the database's can be another (OC-30/25)."""
    found = re.findall(r"(?i)\b(\d{1,2})[º°]?\s+de\s+([a-z]+)\s+(?:de|del)\s+(\d{4})", title)
    return next((f"{y}-{_MONTHS[m.lower()]:02}-{int(d):02}" for d, m, y in reversed(found) if m.lower() in _MONTHS), "")


def date_of(r: dict) -> str:
    own = date_in(r.get("title", ""))
    other = str(r.get("document_date") or r.get("doc_date") or "").replace("/", "-")
    return own or (f"{other} (the database's date)" if other else "no date")


def tidy(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def short(title: str) -> str:
    return re.sub(r"^Corte IDH\.\s*", "", tidy(title))


def series(title: str) -> tuple[str, int] | None:
    """("C", 172) from the end of a title."""
    m = re.search(r"Serie ([AC])\s*No\.?\s*(\d{1,3})\b\D*$", title)
    return (m.group(1), int(m.group(2))) if m else None


def kind(title: str) -> str:
    """What a document is, by its title."""
    if re.search(r"Serie C\s*No", title):
        return "Judgments"
    if re.search(r"Serie A\s*No", title):
        return "Advisory opinions"
    if re.search(r"(?i)supervisi[oó]n\s+(?:de\s+)?cumplimiento", title):
        return "Orders on compliance"
    if re.search(r"(?i)medidas? provisional", title):
        return "Orders on provisional measures"
    return "Other orders and documents"


def show(r: dict) -> None:
    n = series(r["title"])
    print(f"  {date_of(r)}  {short(r['title'])}\n      id {r['id']}" + (f', or "{n[0]} {n[1]}"' if n else ""))


# ---------------------------------------------------------------------------
# Finding a document


def named(target: str) -> tuple[str, int] | None:
    """("C", 172) from "C 172", "Series C No. 172", "OC-23/17", "A 23"."""
    t = target.strip()
    if m := re.fullmatch(r"(?i)(?:opini[oó]n consultiva |advisory opinion )?OC\W{0,2}(\d{1,2})(?:\W\d{2,4})?", t):
        return "A", int(m.group(1))
    if m := re.fullmatch(r"(?i)(?:series?\W+)?([AC])\W*(?:No?s?|n[º°])?\W*0*(\d{1,3})", t):
        return m.group(1).upper(), int(m.group(2))
    return None


def by_id(target: str) -> int | None:
    t = target.strip()
    m = re.fullmatch(r"(?:id\s*)?(\d{8,11})", t) or re.search(r"corteidh\.or\.cr/\S*?vid/(?:[^/\s?#]*-)?(\d{8,11})(?!\d)", t)
    return int(m.group(1)) if m else None


def record(vid: int) -> dict:
    got = ask_json(f"{SITE}/vid/{vid}.json?fat=1&include=properties_with_ids,expressions")
    if got is None:
        raise SystemExit(f"The database has no document with the id {vid}.")
    if not got.get("title"):
        raise SystemExit(COULD_NOT.format("the document's record was not in the form expected.", f"{SITE}/vid/{vid}"))
    return got


def missing(letter: str, n: int) -> str:
    links = "\n".join(f"  {x}: {pdf_url(letter, n, y)}" for x, y in (("Spanish", "es"), ("English", "en")))
    return (f"NOT IN THE DATABASE under Series {letter} No. {n}. It lacks a few judgments, and the newest come late, so it can still exist. "
            f"Try the Court's own PDF: get \"{letter} {n}\" --pdf (Spanish) or --lang en. For the user:\n{links}")


def find(target: str) -> dict:
    """The one document that target names; with several, a list and an end."""
    if vid := by_id(target):
        return record(vid)
    if n := named(target):
        hits, _ = titled(f'"Serie {n[0]} No. {n[1]}"')
        hits = [r for r in hits if series(r["title"]) == n]
        if not hits:
            raise SystemExit(missing(*n))
        if len(hits) > 1:
            print(f"MORE THAN ONE document has Series {n[0]} No. {n[1]}. Choose by the id:")
            for r in hits:
                show(r)
            raise SystemExit(1)
        return record(hits[0]["id"])
    hits, total = titled(target)
    own = [r for r in hits if kind(r["title"]) in ("Judgments", "Advisory opinions")] or hits
    if len(own) == 1 and total <= len(hits):
        return record(own[0]["id"])
    if not hits:
        raise SystemExit(no_title(target))
    print(f"{len(own)} documents have these words in the title" + (f" (of {total} in all: `case` lists them)" if total > len(own) else "") + ". Choose by the number or the id:")
    for r in own:
        show(r)
    raise SystemExit(1)


def no_title(target: str) -> str:
    return (f"No title has all these words: {target!r}. The titles are in Spanish, with the victims' names and \"Vs. Perú\", \"Vs. Brasil\", \"Vs. Surinam\". "
            "A case can be known by another name than its title (\"Street Children\" is Villagrán Morales). Try one surname only, or `search` in the full text.")


def pdf_url(letter: str, n: int, lang: str) -> str:
    if letter == "A":
        return f"{FILES}/opiniones/seriea_{n:02}_{ENGLISH_A.get(n, 'ing') if lang == 'en' else 'esp'}.pdf"
    return f"{FILES}/casos/articulos/seriec_{n:02}_{'ing' if lang == 'en' else 'esp'}.pdf"


# ---------------------------------------------------------------------------
# Reading a document


def content(vid: int) -> tuple[Path, str]:
    """(text file, text) of a document in the database, from the cache or the site."""
    kept = reader.cache_dir() / "docs" / f"id-{vid}.{pages.LAYOUT}.txt"
    if kept.is_file() and kept.stat().st_size and time.time() - kept.stat().st_mtime < WEEK:
        return kept, kept.read_bytes().decode("utf-8")
    data = reader.request(f"{SITE}/vid/{vid}/content")
    if data is None:
        raise SystemExit(f"The database has no text for the id {vid}. Give the user {SITE}/vid/{vid}")
    reader.brake("downloads.log", reader.MAX_DOCS, "documents downloaded")
    text = pages.text_of(data.decode("utf-8", "replace"))
    if not text.strip():
        raise SystemExit(f"EMPTY: the database's page for the id {vid} holds no text that this script can read. It may be a picture or a film. "
                         f"Give the user {SITE}/vid/{vid}")
    reader.write(kept, text)
    return kept, text


def garbled(text: str) -> list[int]:
    """Pages where letters come out as signs of the font's own, from the private area of Unicode."""
    return [i for i, x in enumerate(text.split("\f"), 1) if len(re.findall("[\ue000-\uf8ff]", x)) > 15]


def spans(ns: list[int]) -> str:
    out: list[list[int]] = []
    for n in ns:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in out)


def parts_of(r: dict) -> list[tuple[int, str, str]]:
    """[(id, label, type)] of the documents that belong together: judgment, opinions, summary, corrections."""
    out = []
    for e in r.get("expressions") or []:
        label = tidy(" / ".join(e.get("label") or [])) or "(no name)"
        out.append((e.get("vid"), label, (e.get("tabConfig") or {}).get("type") or ""))
    return [x for x in out if x[0]]


def show_parts(r: dict, own: int | None = None) -> None:
    found = [x for x in parts_of(r) if x[0] != own]
    if not found:
        return
    print("With it in the database (read each by its id):")
    for vid, label, what in found:
        print(f"  id {vid}: {label}" + (" [a film or sound recording]" if what == "multimedia" else ""))


_HEADING = re.compile(r"(?m)(?:^|(?<=\f))[ ]*((?:(?:[A-Z]|[IVX]{1,5})[.\d]*\)?\.?[ ]*)?"
                      r"(?:(?:Resumen de (?:los )?)?(?:Argumentos|Alegatos|Alegaciones|Posici[oó]n)\b[^\n]{0,90}|Consideraciones de(?: la)? (?:la )?Corte\b[^\n]{0,60}|"
                      r"(?:Arguments|Pleadings|Allegations|Submissions) (?:of|by)\b[^\n]{0,90}|(?:The )?(?:Considerations|Findings) of the Court\b[^\n]{0,60}))$")
_PARTY = re.compile(r"(?i)argument|alega|posici|pleading|allegation|submission")
_NEW_CHAPTER = re.compile(r"(?m)(?:^|(?<=\f))[ ]*([IVX]{1,5}(?:[.\-]\d+)?)[.)]?(?:[ ]+[A-ZÁÉÍÓÚÑ][^\n]*)?$")


# "Serie / C No. 52", a citation over two lines, is no heading
_LETTERED = re.compile(r"(?m)(?:^|(?<=\f))[ ]*([A-Z])((?:\.\d+)*)[.)]*[ ]+(?!Nos?\b)[A-Z\xc1\xc9\xcd\xd3\xda\xd1\xbf\"\u201c][^\n]{3,110}$")


def _ends(text: str, first: int, last: int, marks: list[tuple[int, str]]) -> list[int]:
    """Where a heading of the same or a higher level ("C. ..." after "B.2. ...") ends a named section. It must be the
    next letter or number in turn, so that a line of text that opens with an initial does not pass for one."""
    out = []
    for at, name in marks:
        m = re.match(r"([A-Z])((?:\.\d+)*)[.)]*[ ]+", name)
        if not m:
            continue
        nexts = {(chr(ord(m.group(1)) + 1), "")}
        if m.group(2):
            head, _, n = m.group(2).rpartition(".")
            nexts.add((m.group(1), f"{head}.{int(n) + 1}"))
        out += [x.start(1) for x in _LETTERED.finditer(text, at + len(name), last) if x.groups() in nexts and not re.search(r"[.,;]$", x.group(0).strip())][:1]
    return out


def sections(text: str) -> tuple[list[tuple[str, int, int]], list[tuple[int, str]]]:
    """([(heading, first, last paragraph)] for the parties' arguments and the Court's considerations, [(position, name)] of every paragraph)."""
    numbered = pt.parts(text)
    k = pt._main(text, 0, numbered) if numbered else -1
    if k < 0:
        return [], []
    own, first, last = numbered[k], numbered[k][0][1], numbered[k][-1][1]
    marks = [(m.start(1), "") for m in _NEW_CHAPTER.finditer(text, first, last)]
    marks += [(m.start(1), re.sub(r"\s*\[fn [^\]]*\]|\s+", " ", m.group(1)).strip()) for m in _HEADING.finditer(text, first, last)
              if not re.search(r"[.,;:]$|\.{3}", m.group(1).strip())]
    marks += [(p, "") for p in _ends(text, first, last, marks)]
    marks.sort()
    found: list[tuple[str, int, int]] = []
    where: list[tuple[int, str]] = []
    for n, p in own:
        name = next((x for q, x in reversed(marks) if q < p), "")
        if name:
            if found and found[-1][0] == name and found[-1][2] == n - 1:
                found[-1] = (name, found[-1][1], n)
            else:
                found.append((name, n, n))
        where.append((p, f"para. {n}" + (f", under {name!r}" if name else "")))
    for j, run in enumerate(numbered):
        if j != k:
            what = runs.found(text).names.get(run[0][1], "not the main numbering")
            where += [(p, f"part {j + 1}, {what}, para. {n}") for n, p in run]
    if (opens := runs.found(text).opens) >= 0:
        where.append((opens, "the opening of the operative part, before its para. 1"))
    return found, sorted(where)


_DRAFTED = re.compile(r"\b(?:Redactad[ao]|Drafted|Written|D(?:one|ONE)),? (?:at|in|en)\b(?=[^.]{0,200}?(?:espa\xf1ol|ingl\xe9s|portugu\xe9s|franc\xe9s|Spanish|English|Portuguese|French))"
                      r"[^.]{10,260}")


def authentic(text: str) -> str:
    """What the decision says of its languages: "Drafted in English and Spanish, the English text being authentic, ..."."""
    found = _DRAFTED.findall(text)
    return re.sub(r"\s+", " ", found[0]).strip() if found else ""


def show_sections(a, text: str) -> list[tuple[int, str]] | None:
    """`get` lists the sections, `para` names those of the paragraphs asked for. Also says which language is authentic."""
    if said := authentic(text):
        print(f"LANGUAGE: \"{said}\"")
    elif a.cmd == "get" and runs.OPERATIVE in (kinds := runs.found(text).names.values()) and runs.REASONS not in kinds:
        print("LANGUAGE: the script finds no statement of the languages in this text. Do not say which text is authentic from this alone; the other version "
              "(--pdf, --lang en) may state it.")
    found, where = sections(text)
    if a.cmd == "para" and not a.part:
        try:
            asked = pt.ranges(a.asked)
        except (SystemExit, ValueError):
            asked = []
        found = [x for x in found if any(lo <= x[2] and hi >= x[1] for lo, hi in asked)]
    elif a.cmd != "get":
        found = []
    if found:
        print("WHOSE WORDS: " + "; ".join(f"para. {x[1]}" + (f"-{x[2]}" if x[2] > x[1] else "") + f" under {x[0]!r}" for x in found))
        if any(_PARTY.search(x) for x, _, _ in found):
            print("  Under arguments (argumentos, alegatos) stands what the parties and the Commission said, not what the Court held.")
        print("  Under the Court's considerations some paragraphs still report what the State, the representatives or the Commission said (\"El Estado indic\xf3 ...\"). "
              "Only the usual headings are recognised: a paragraph outside these ranges can be anyone's words, so read it before you quote it.")
    return where or None


def open_pdf(a, letter: str, n: int) -> str:
    url = pdf_url(letter, n, a.lang)
    print(f"The Court's own PDF, {'English' if a.lang == 'en' else 'Spanish'}: {url}")
    try:
        got = reader.fetch(f"series{letter}_{n:03}_{a.lang}", url)
    except SystemExit as e:
        if not str(e).startswith("BLOCKED"):
            raise
        got = None
    if not got:
        raise SystemExit("COULD NOT CHECK: the Court's site did not give this file to the script. The site answers so both when a file does not exist and when it "
                         + ("wants a browser, so this does NOT show that there is no English version. " if a.lang == "en" else "wants a browser. ")
                         + "Do not try again or look for a way around it. Give the user the link above; if they download the PDF, read it with --file."
                         + (" Otherwise use the Spanish text, and say that a translation is your own." if a.lang == "en" else ""))
    a.pdf, text = got
    a.text_file = reader.text_file(a.pdf)
    if a.cmd != "get":
        print(f"Text: {a.text_file}")
    reader.warn_scan(a.pdf, text, False)
    head = pt.norm("".join(text.split("\f")[:2]))
    if text.strip() and "inter-american court" not in head and "corte interamericana" not in head:
        print("CHECK THE DOCUMENT: its first pages do not name the Court.")
    return text


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        reader.warn_scan(a.pdf, text, False)
        a.where = show_sections(a, text)
        return text
    target = a.target.pop(0) if a.target else ""
    if not target:
        raise SystemExit("Give the document in quotation marks: \"C 172\", \"OC-23/17\", or its id.")
    a.pdf = None
    if a.pdf_wanted or a.lang == "en":
        n = named(target)
        if not n:
            r = find(target)
            n = series(r["title"])
            if not n:
                raise SystemExit(f"{short(r['title'])}\nOnly judgments (Series C) and advisory opinions (Series A) have a PDF with a name that is known. "
                                 f"For the rest, give the user {SITE}/vid/{r['id']} or let them find it on https://www.corteidh.or.cr and read it with --file.")
        print(f"Series {n[0]} No. {n[1]}")
        text = open_pdf(a, *n)
        a.where = show_sections(a, text)
        return text
    r = find(target)
    print(f"{tidy(r['title'])}\nPage: {SITE}/vid/{r['id']}")
    labels = {vid: (label, what) for vid, label, what in parts_of(r)}
    if (mine := labels.get(r["id"])) and mine[1] == "separate_opinion":
        others = [vid for vid, _, what in parts_of(r) if what != "separate_opinion"]
        print("A SEPARATE OPINION: the judge's own words, not the Court's."
              + (f" It goes with id {others[0]}: run `case {others[0]}` for the decision's name." if others else ""))
    elif mine and re.match(r"(?i)resumen", mine[0]):
        print("THE COURT'S OFFICIAL SUMMARY, not the decision: do not quote it as such.")
    a.text_file, text = content(r["id"])
    if a.cmd != "get":
        print(f"Text: {a.text_file}")
    if bad := garbled(text):
        n = series(r["title"])
        print(f"GARBLED on PDF page {spans(bad)}: the letters there come out as other signs, and a search does not see them. "
              + ("Try --pdf, or look at the page in the Court's PDF." if n else f"Give the user {SITE}/vid/{r['id']} for those pages."))
    a.where = show_sections(a, text)
    return text


# ---------------------------------------------------------------------------
# Commands


def cmd_search(a) -> None:
    state = None
    if a.state:
        want = OTHER_NAMES.get(pt.norm(a.state), a.state)
        state = next((x for x in STATES if pt.norm(x) == pt.norm(want)), None)
        if not state:
            raise SystemExit(f"The database does not list {a.state!r} as a respondent State. It has: {', '.join(STATES)}.")
    category, sort = TYPES.get(a.type, (None, None)), a.sort or ("score" if a.words or a.phrase else "date")
    words = " ".join(a.words + [f'"{x.strip(chr(34))}"' for x in a.phrase or []])
    options = dict(q=words, title=a.title, categoriaCorte=category[0], tipoDeDocumento=category[1], estado=STATES.get(state), sort=sort)
    if a.since or a.until:
        options["date"] = f"{day(a.since, '01-01') or FIRST}..{day(a.until, '12-31')}"
    if not any(options[k] for k in ("q", "title", "categoriaCorte", "estado")) and "date" not in options:
        raise SystemExit("Give words to search for, or --title, --type, --state, --since, --until.")
    if a.page * PAGE > REACH:
        raise SystemExit(f"The database shows no more than {REACH} hits (page {REACH // PAGE}). Divide the search with --since and --until, or --state.")
    hits, total = ask(page=a.page, **options)
    about = ", ".join(x for x in (words and f"words: {words}", a.title and f"title: {a.title}", a.type and f"type: {a.type}", state,
                                  options.get("date") and f"dates: {options['date']}") if x)
    print(f"{total} documents ({about}), " + ("most relevant first" if sort == "score" else "newest first" if sort == "date" else "oldest first")
          + (f"; page {a.page}" if a.page > 1 else "") + ":")
    for r in hits:
        show(r)
    since, _, until = (options.get("date") or "..").partition("..")
    if out := [own for r in hits if (own := date_in(r["title"])) and not (since <= own <= (until or "9999"))]:
        reader.note(f"{len(out)} of these are dated outside the range by their own titles ({', '.join(out[:5])}): leave them out. "
                    "The database goes by a date of its own.")
    if total > a.page * PAGE:
        print(f"\n[{total - a.page * PAGE} more: --page {a.page + 1}" + (f". Only the first {REACH} can be shown: divide the search by dates to see all" if total > REACH else "") + "]")
    if total and not hits:
        print(f"No hits on page {a.page}: the last page is {(total + PAGE - 1) // PAGE}.")
    if not total:
        print("Nothing with these words. The texts are in Spanish: search in Spanish, and try other forms of the words (singular and plural differ).")
    elif words:
        print("\nThe database shows no excerpts: use `grep` on a document to see where the words stand. A hit can be in a footnote or in what a party argued.")


def day(value: str | None, rest: str) -> str:
    """"2018" -> "2018-01-01" or "2018-12-31"."""
    if not value:
        return ""
    if re.fullmatch(r"\d{4}", value):
        return f"{value}-{rest}"
    try:
        time.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise SystemExit(f"Give a date as 2018 or 2018-06-30, not {value!r}.")
    return value


def case_name(title: str) -> str:
    """The victims' part of a title, for finding a case's other documents."""
    m = re.match(r"(?:Casos?|Asuntos?)\s+(.+?)\s+(?:Vs?\.|respecto\b|contra\b)", short(title), re.I)
    return re.sub(r"\s*\(.*?\)|[\"“”]", "", m.group(1)).strip() if m else ""


def listing(name: str, but: int = 0) -> int:
    hits, total = titled(name)
    groups: dict[str, list[dict]] = {}
    for r in hits:
        if r["id"] != but:
            groups.setdefault(kind(r["title"]), []).append(r)
    for k in ("Judgments", "Advisory opinions", "Orders on compliance", "Orders on provisional measures", "Other orders and documents"):
        if k in groups:
            print(f"\n{k}:")
            for r in groups[k]:
                show(r)
    if total > len(hits):
        print(f"\n[{total - len(hits)} more: search --title \"{name}\" --page 2 ...]")
    return total


def english(letter: str, n: int) -> str:
    here = any((reader.cache_dir() / "docs").glob(f"series{letter}_{n:03}_en-*.pdf"))
    return f'(it exists: the script has fetched it; get "{letter} {n}" --lang en)' if here else f'(not certain to exist: get "{letter} {n}" --lang en)'


def cmd_case(a) -> None:
    target = " ".join(a.target)
    if not (by_id(target) or named(target)):
        print(f"Documents with {target!r} in the title:")
        if not listing(target):
            raise SystemExit(no_title(target))
        print("\nRun `case` on one of them, by number or id, for its judges, separate opinions and summary.")
        return
    r = find(target)
    n = series(r["title"])
    print(f"{tidy(r['title'])}\nDate: {date_of(r)}\nPage: {SITE}/vid/{r['id']}")
    for p in r.get("properties") or []:
        label = (p.get("property") or {}).get("label", "")
        values = [tidy(v if isinstance(v, str) else str(v.get("value", ""))) for v in p.get("values") or []]
        if label == "Juez" and any(values):
            print(f"Judges named in the database's record: {'; '.join(values)}\n  NOT THE BENCH: often only those who wrote an opinion. The bench is on the decision's first page: `page`.")
        elif any(values) and label not in ("Categoría",):
            print(f"{label}: {'; '.join(values)}")
    if n:
        print(f"The Court's PDFs: Spanish {pdf_url(*n, 'es')}\n                  English {pdf_url(*n, 'en')} {english(*n)}")
    show_parts(r)
    if name := case_name(r["title"]):
        print(f"\nOTHER DOCUMENTS with {name!r} in the title:")
        if listing(name, r["id"]) <= 1:
            print("  none. The spelling can differ from one document to another: try `case` with one surname.")


def cmd_get(a) -> None:
    text = open_doc(a)
    print((f"PDF:  {a.pdf}\n" if a.pdf else "") + f"Text: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)\n{pt.numbering(text)}")


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="iacthr.py", description="The Inter-American Court of Human Rights")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("case", help='a decision\'s data, separate opinions and the case\'s other documents: "C 172", "OC-23/17", Saramaka')
    c.add_argument("target", nargs="+")
    c.set_defaults(run=cmd_case)
    s = sub.add_parser("search", help="search the full text, in Spanish")
    s.add_argument("words", nargs="*", help='all the words, or "an exact phrase"; OR and NOT work')
    s.add_argument("--phrase", action="append", help="exact words; can be repeated (all of them are then required)")
    s.add_argument("--title", help="words in the title: the victims' names")
    s.add_argument("--type", choices=TYPES)
    s.add_argument("--state", help="the respondent State")
    s.add_argument("--since", help="2018 or 2018-06-30")
    s.add_argument("--until", help="2018 or 2018-06-30")
    s.add_argument("--sort", choices=("score", "date", "date_asc"), help="relevance, newest first, oldest first")
    s.add_argument("--page", type=int, default=1)
    s.set_defaults(run=cmd_search)
    g = sub.add_parser("get", help='fetch a document\'s text: "C 172", "OC-23/17", an id')
    g.add_argument("target", nargs="*")
    reader.document_options(g, ("es", "en"))
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, ("es", "en"))
    for name in ("get", "para", "page", "grep"):
        sub.choices[name].set_defaults(lang="es")
        sub.choices[name].add_argument("--pdf", dest="pdf_wanted", action="store_true", help="the Court's own PDF, not the database's text")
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


reader.configure("iacthr", VERSION, open_doc)

if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
