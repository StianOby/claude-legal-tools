#!/usr/bin/env python3
"""un_doc.py - UN documents, read live: by symbol or citation from
documents.un.org, a search of the treaty bodies' decisions on individual complaints
(juris.ohchr.org) and one of the opinions of the Working Group on Arbitrary Detention
(wgad-opinions.ohchr.org). Stdlib only, and `pdftotext` (poppler). Some of the sites'
robots.txt ask automated tools to stay away; the maintainer allows research
lookups, never crawling: hence GAP, MAX_DOCS and MAX_SEARCHES, with no option
to go past them (docs/un-doc.md in the repo).

Cache: docs/<name>.pdf|.txt, pages/<hash>.html and searches/<hash>.json (TTL),
searches.log and downloads.log (the last hour's)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import juris  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import symbols  # noqa: E402
import wgad  # noqa: E402

VERSION = "0.2.4"
MAX_SEARCHES = 20      # in an hour; no way past it
MAX_PAGES = 10         # of ten hits each, in one search
ODS = "https://documents.un.org/api/symbol/access"
LANGUAGES = ("en", "fr", "es", "ru", "ar", "zh")
TYPES = dict(zip(("merits", "inadmissible", "admissible", "discontinued", "follow-up", "settlement"), juris.TYPES))


def day(text: str, last: bool = False) -> str:
    """"2015" or "2015-03-05" as an ISO date (a year: its first or last day)."""
    if re.fullmatch(r"\d{4}", text):
        text += "-12-31" if last else "-01-01"
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text}: give a year or YYYY-MM-DD")


def search_brake() -> None:
    reader.brake("searches.log", MAX_SEARCHES, "searches")


def ods_url(symbol: str, lang: str) -> str:
    return f"{ODS}?s={symbol}&l={lang}&t=pdf"


def find_document(target: str, lang: str) -> tuple[str, str, Path, str]:
    """(name, link, PDF, text) for a symbol or a citation."""
    if re.fullmatch(r"S/RES/\d+", target.strip()):
        raise SystemExit(f"Give the year too: \"{target.strip()} (2011)\". The document system needs it.")
    tries = [(s, ods_url(s, lang)) for s in symbols.candidates(target)]
    if not tries and (number := symbols.wgad_opinion(target)):
        s = old_opinion(number)
        tries = [(s, ods_url(s, lang))]
    if not tries:
        raise SystemExit(f"No document symbol in {target!r}. Give a symbol (CCPR/C/GC/36), or a citation with committee and number "
                         "(\"CCPR General Comment 36\"), or number and year (\"SC resolution 1973 (2011)\"). A decision on a "
                         "complaint: find it with `views`, then `case N`.")
    for name, url in tries:
        if got := reader.fetch(f"{name}-{lang}", url):
            return name, url, *got
    if re.match(r"(?i)ACCC/[CSMR]/\d{4}/\d+", target.strip()):
        raise SystemExit(f"{target.strip()} is the number of a case before the Aarhus Convention Compliance Committee, not a document symbol. Its findings have a "
                         "symbol of their own (ECE/MP.PP/C.1/... or ECE/MP.PP/...), which this skill cannot look up. Ask the user for the symbol, or take it from "
                         "a source that cites the findings, and then `get` it. See that the document is about this case. Do not say that the case does not exist.")
    if number := symbols.wgad_opinion(target):
        raise SystemExit(f"NOT FOUND: no PDF in {lang} for {tries[0][0]}. Look the opinion up: `detention --number {number}`.")
    old = "\n" + symbols.COMPILED if symbols.general_comment(target) else ""
    if re.match(r"A/(?:\d+/10$|CN\.4/)", tries[0][0]):
        old += "\nThis is a document of the International Law Commission: use the `ilc` skill, which reads the ILC's own site."
    if "/D/" in tries[0][0]:
        old += ("\nA decision on a complaint: its case page can have the file (`views --communication NUMBER --links` gives the link)."
                + symbols.annual_report(tries[0][0]))
    raise SystemExit(f"NOT FOUND: no PDF in {lang} for " + " or ".join(n for n, _ in tries) + ". The symbol may be wrong, or the document "
                     "not digitised. Do not fill the gap from memory. Search link for the user: "
                     "https://digitallibrary.un.org/search?p=" + urllib.parse.quote(target) + old)


def old_opinion(number: str) -> str:
    """The symbol of an opinion from before 2011, mostly a collection's: from OHCHR's database."""
    r = find_opinions(number, {}, 1)
    got = {h["symbol"] for h in r["hits"] if h["number"] == number and h["symbol"]}
    if len(got) != 1:
        raise SystemExit(f"NO SYMBOL FOUND for opinion {number}, which is from before 2011 and mostly stands in a collection. "
                         f"See `detention --number {number}`.")
    return got.pop()


def one_opinion(a, name: str, number: str, text: str) -> str:
    """A collection of opinions, each numbered from paragraph 1. The one asked
    for goes to a.span, for `para`; a.where names the places for `grep`, which
    gets that opinion's text alone."""
    found = wgad.headings(text)
    if name.startswith("A/HRC/WGAD/") or not found and not number:
        return text
    if number and (span := wgad.place(text, number)):
        first, last = (text.count("\f", 0, p) + 1 for p in span)
        print(f"A COLLECTION of opinions, each numbered from paragraph 1. Opinion No. {number} alone: PDF pages {first}-{last}."
              + (" It is the last one: see that what you cite is still part of it." if found[-1][0] == number else ""))
        here = [n for n, _ in found].index(number)
        n, year = map(int, number.split("/"))
        if here + 1 < len(found) and (after := found[here + 1][0]) not in (f"{n + 1}/{year}", f"1/{year + 1}"):
            print(f"The next heading recognised is that of {after}: see that what you cite still belongs to Opinion No. {number}.")
        a.span = span
        alone = "\f" * (first - 1) + text[span[0]:span[1]] + "\f" * text.count("\f", span[1])  # the pages keep their numbers
        a.text_file = reader.cache_dir() / "opinions" / f"{a.pdf.stem}-opinion-{number.replace('/', '-')}.txt"
        reader.write(a.text_file, alone)
        if a.cmd == "grep":
            text = alone
            a.where = [(0, f"Opinion No. {number}")] + [(p, f"para. {x}") for x, p in reader.in_turn(text, 0, len(text))]
        return text
    if number:
        at = ", ".join(map(str, wgad.mentions(text, number)[:10]))
        print(f"OPINION NOT TOLD APART: no heading of Opinion No. {number} was recognised in this document. "
              + (f"Its number stands on PDF page(s) {at}: look there (`page`). Some cases were only filed, with a line in a list and no text of their own."
                 if at else "Its number does not occur either. OHCHR's database sometimes names the wrong document: the opinion can be in the "
                 "Working Group's report of the year before or after. When you have that symbol, add `--opinion " + number + "` to it.") + (f" Recognised: {', '.join(n for n, _ in found)}." if found else ""))
    else:
        print(f"A COLLECTION of {len(found)} opinions, each numbered from paragraph 1: {', '.join(n for n, _ in found)}. "
              f"For one of them alone, add its number: `--opinion {found[0][0].split()[-1]}`.")
    if a.cmd == "para":
        raise SystemExit("REFUSED: a paragraph number could be another opinion's. " + (
            "See with `grep` whether the opinion is here at all, and read it with `page`." if number else "Add the opinion's number: `--opinion N/YEAR`."))
    a.collection = bool(found)
    if found:
        a.where = [(0, "before the first opinion")]
        for n, start, end in wgad.spans(text):
            a.where += [(start, f"Opinion No. {n}")] + [(p, f"Opinion No. {n}, para. {x}") for x, p in reader.in_turn(text, start, end)]
        if text[end:].strip():
            a.where.append((end, "after the last opinion"))
    return text


def corrigendum(name: str, lang: str) -> str:
    """The symbol of a general comment's corrigendum, if there is one. The
    answer "none" is kept for a month, so that this costs one request."""
    symbol = f"{name}/Corr.1"
    none = reader.cache_dir() / "docs" / (re.sub(r"\W+", "_", f"{symbol}-{lang}") + ".none")
    if none.is_file() and time.time() - none.stat().st_mtime < 30 * reader.TTL:
        return ""
    try:
        if reader.fetch(f"{symbol}-{lang}", ods_url(symbol, lang)):
            return symbol
    except SystemExit:  # not reached, or the hour's documents used up: say nothing, keep nothing
        return ""
    reader.write(none, "")
    return ""


def one_of_several(a, name: str, text: str) -> None:
    """An old resolution's PDF is some pages of a volume, with others on them.
    Its own part goes to a.span, for `para`; a.where names the places for `grep`."""
    span = symbols.own_part(name, text, a.lang)
    pages = [0] + [m.end() for m in re.finditer("\f", text)][:-1]
    if not span:
        print("PAGES OF A VOLUME, with other resolutions on them, and the heading of this one was not recognised.")
        if a.cmd == "para":
            raise SystemExit("REFUSED: a paragraph number could be another resolution's. Read the pages (`page <document> 1-3`), and look at "
                             f"them as images: pdftoppm -r 110 -png {a.pdf}")
        a.where = [(p, "resolution not told apart") for p in pages]
        return
    start, annex, end = span
    a.span = (start, annex)
    first, last = (text.count("\f", 0, p) + 1 for p in (start, max(start, end - 1)))
    print(f"PAGES OF A VOLUME, with other resolutions on them. This one: PDF page{f's {first}-{last}' if last > first else f' {first}'}"
          + (f"; its annex from page {text.count(chr(12), 0, annex) + 1}, which `para` leaves out: use `page` or `grep`." if annex < end else "."))
    paras = reader.in_turn(text, start, annex)
    a.where = sorted([(0, "ANOTHER RESOLUTION on these pages")] * (start > 0) + [(start, "before the first numbered paragraph")]
                     + [(p, f"para. {n}") for n, p in paras] + [(p, "the annex") for p in [annex, *pages] if annex <= p < end]
                     + [(end, "ANOTHER RESOLUTION on these pages")] * (end < len(text)), key=lambda x: x[0])


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        return one_opinion(a, "", a.opinion, text) if a.opinion else text
    target = a.target.pop(0) if a.target else ""
    name, url, a.pdf, text = find_document(target, a.lang)
    number = a.opinion or symbols.wgad_opinion(target)
    if number and name in wgad.RIGHT_PLACE and not wgad.place(text, number):
        other = wgad.RIGHT_PLACE[name]
        if (got := reader.fetch(f"{other}-{a.lang}", ods_url(other, a.lang))) and (
                wgad.place(got[1], number) or wgad.mentions(got[1], number) and not wgad.mentions(text, number)):  # or only filed
            print(f"ANOTHER DOCUMENT: Opinion No. {number} is not in {name}, which OHCHR's database names, but in {other}. Cite that one.")
            name, url, (a.pdf, text) = other, ods_url(other, a.lang), got
    a.text_file = reader.text_file(a.pdf)
    print(f"{name} ({a.lang})\nURL: {reader.link(url)}\nFor the reader: https://docs.un.org/{a.lang}/{urllib.parse.quote(name, safe='/()')}")
    volume = "/RES/" in name and not symbols.printed(name, text) and not pt.is_scan(text)
    if volume:
        one_of_several(a, name, text)
    elif not symbols.printed(name, text):
        print("CHECK THE DOCUMENT: its first pages do not show this symbol (an old scan, or another document).")
    if (gc := symbols.general_comment(target)) and a.lang == "en":
        if not re.search(rf"(?:comment|recommendation)\D{{0,12}}{gc[1]}\b", " ".join(text.split("\f")[:2]), re.I):
            print(f"CHECK THE DOCUMENT: its first pages do not say that it is number {gc[1]}.")
        if corr := corrigendum(name, a.lang):
            print(f"CORRIGENDUM: {corr} corrects this text. Read it (get \"{corr}\") before you quote: the text below is the uncorrected one.")
    if a.lang == "ar":
        print("UNREADABLE TEXT: the text in these Arabic PDFs is damaged, and its words come out in reverse order. Do not quote from it: read the "
              "pages as images (pdftoppm -r 110 -png), or take another language.")
    reader.warn_scan(a.pdf, text, volume or bool(re.search(rf"\({symbols.ROMAN.pattern}\)$", name)))
    return one_opinion(a, name, number, text)


def cmd_get(a) -> None:
    text = open_doc(a)
    span = getattr(a, "span", None)
    alone = span and a.text_file.parent.name == "opinions"
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  (" + (f"this opinion alone, {len(text[slice(*span)].split())} words; pages numbered as in the PDF)"
                                                     if alone else f"{text.count(chr(12))} pages, {len(text.split())} words)"))
    if span:
        print("Paragraphs recognised: " + (", ".join(str(n) for n, _ in reader.in_turn(text, *a.span)) or "none, read it with `page`"))
    elif getattr(a, "collection", False):
        pass  # the numbers start again in each opinion: the list above says what to ask for
    elif found := reader.units(text):
        print(f"Paragraphs {found[0][0]} to {found[-1][0]}: ask for one at a time, `para <document> {found[len(found) // 2][0]}`. The outcome is "
              f"in the last or the one before: {', '.join(x for x, _ in found[-2:])}.")
    else:
        print(pt.numbering(text))


def cmd_case(a) -> None:
    url = f"{juris.BASE}casedetails/{a.number}/en-US"
    got = reader.page(url)
    text = reader.plain(got or "")
    m = re.search(r"Русский (.*?) Language Doc ", text)
    if not m or "Communication number" not in m.group(1):
        raise SystemExit(f"No case with that number could be read. Give the user the link: {url}")
    fields = re.split(r" (?=(?:Communication number\(s\)|Author|Type of decision|Country|Submission date|Date of decision|Comment|"
                      r"Substantive issues|Substantive articles|Procedural issues|Procedural articles):?)|(?= Session No )", m.group(1))
    print("\n".join(f.strip() for f in fields) + f"\nCase page: {url}")
    if s := re.search(r"\b[A-Z]+/C(?:\.12)?/\S+", fields[0]):
        print(f"Read the decision: get \"{s.group(0)}\"")


def find_views(words: str, filters: dict, pages: int) -> dict:
    return find("", lambda: juris.search(reader.USER_AGENT, words, filters, pages), words, filters, pages)


def find(site: str, ask, words: str, filters: dict, pages: int) -> dict:
    """A search's answer, from the cache or from ask()."""
    key = json.dumps([juris.fold(words), {k: sorted(map(juris.fold, v)) if isinstance(v, list) else v
                                           for k, v in sorted(filters.items()) if v}] + [site] * bool(site))
    kept = reader.cache_dir() / "searches" / (hashlib.sha256(key.encode()).hexdigest()[:20] + ".json")
    try:
        old = json.loads(kept.read_text(encoding="utf-8"))
        if time.time() - old["at"] < reader.TTL and len(old["hits"]) >= min(old["total"], 10 * pages):
            return {**old, "cached": True}
    except (OSError, ValueError, KeyError):
        pass
    search_brake()
    got = ask()
    reader.write(kept, json.dumps({**got, "at": time.time()}, ensure_ascii=False))
    return {**got, "cached": False}


def cmd_views(a) -> None:
    words, filters = " ".join(a.words), {"committee": a.committee, "state": a.state, "issue": a.issue, "article": a.article,
                                        "since": a.since, "until": a.until, "type": TYPES.get(a.type), "communication": a.communication}
    if not words and not any(filters.values()):
        raise SystemExit("Give words, or at least one filter (--issue, --committee, --state, --article ...).")
    if a.article and len(a.committee) != 1:
        raise SystemExit("--article needs exactly one --committee: the articles are those of its convention.")
    if a.since and a.until and a.since > a.until:
        raise SystemExit("--since is later than --until.")
    pages = min(max(a.pages, 1), MAX_PAGES)
    try:
        r = find_views(words, filters, pages)
    except juris.Unknown as e:
        raise SystemExit(f"NO SUCH FILTER: {e}")
    except (juris.BlazorError, OSError) as e:
        raise SystemExit(f"SEARCH FAILED, which does not mean that there are no hits: {e}\nDo not retry more than once. "
                         f"Give the user the link to search themselves: {juris.BASE}{juris.FORM}")
    shown = r["hits"][:10 * pages]
    print(f"{r['total']} hits on juris.ohchr.org for: {r['details']}" + (" [from the cache]" if r["cached"] else
          f" [{r['seconds']} s, {r['requests']} requests]"))
    for i, h in enumerate(shown, 1):
        # The site lists every state involved (also the one of return), the respondent unmarked.
        several = "," in h["state"]
        who = f"{h['author']} | states: {h['state'].replace(',', ', ')}" if several else f"{h['author']} v. {h['state']}"
        print(f"[{i}] {who} | {h['committee']} {h['communication']} | {h['date']} | {h['type']}"
              + "".join(f" | {k}: {h[k]}" for k in ("issues", "articles")
                        if h[k] and not h[k].startswith("List of")))
        if a.links:
            print(f"    {juris.BASE}casedetails/{h['case']}/en-US" if h.get("case") else f"    {h['url'] or '(the site gives no case page)'}")
    if len(shown) < r["total"]:
        print(f"[note] The first {len(shown)} of {r['total']}. Narrow the search before reading on (--issue, --article, "
              f"--committee, --state, --since), or --pages N (at most {MAX_PAGES}).")
    if any("," in h["state"] for h in shown):
        print("[note] Several states: not all are respondents. The case page and the decision say who is.")
    if words:
        print("[note] Full text: every word occurs somewhere in the document, not necessarily together.")
    if a.issue or a.article:
        print("[note] Index: some decisions have no subjects or articles entered, so this list can miss relevant ones.")


def find_opinions(query: str, filters: dict, pages: int) -> dict:
    try:
        # quotation marks and accents matter to the site, but not to the cache's key: hence `query` in it as typed
        return find("wgad " + query, lambda: wgad.search(reader.USER_AGENT, query, filters, pages), query, filters, pages)
    except wgad.Unknown as e:
        raise SystemExit(f"NO SUCH FILTER: {e}" + (f"\n{coverage(e.newest)}" if e.newest else ""))
    except wgad.Blocked as e:
        raise SystemExit(f"BLOCKED: {e} from the database. Do not retry or look for a way around it. Give the user the link: {wgad.BASE}{wgad.FORM}")
    except wgad.SearchError as e:
        raise SystemExit(f"SEARCH FAILED, which does not mean that there are no opinions: {e}\nDo not retry more than once. "
                         f"Give the user the link to search themselves: {wgad.BASE}{wgad.FORM}")


def coverage(newest: str) -> str:
    return f"COVERAGE WARNING: the database's newest opinion is of {newest}; later ones are not in it. Tell the user."


def cmd_detention(a) -> None:
    words = " ".join(a.words)
    if a.number:
        if words or a.state or a.category or a.article or a.since or a.until:
            raise SystemExit("--number stands alone.")
        a.number = "/".join(str(int(x)) for x in a.number.split("/"))
    filters = {"state": a.state, "category": a.category, "article": a.article, "since": a.since, "until": a.until}
    if not (words or a.number or any(filters.values())):
        raise SystemExit("Give words, --number, or at least one filter (--state, --category, --article, --since ...).")
    if a.since and a.until and a.since > a.until:
        raise SystemExit("--since is later than --until.")
    pages, query = min(max(a.pages, 1), MAX_PAGES), a.number or words
    r = find_opinions(query, filters, pages)
    shown, total = r["hits"][:10 * pages], r["total"]
    if a.number:  # the site searches the summaries too
        if not (exact := [h for h in shown if h["number"] == a.number]) and total > len(shown):
            raise SystemExit(f"COULD NOT CHECK: {total} opinions have {a.number} in them, and it is not among the first {len(shown)}. Add --pages {MAX_PAGES}.")
        shown, total = exact, len(exact)
    print(f"{total} opinion{'s' * (total != 1)} in OHCHR's database (wgad-opinions.ohchr.org)" + (" [from the cache]" if r["cached"] else ""))
    for i, h in enumerate(shown, 1):
        where = h["symbol"] or (f"{s} (from the number: the database has no link)" if (s := wgad.symbol(h["number"])) else "no symbol given")
        print(f"[{i}] Opinion No. {h['number']} | {h['state']} | adopted {h['date']}{' (perhaps only the year is known: see the document)' if h['date'].endswith('-01-01') else ''} | {h['category'] or 'no category given'} | {where}\n    "
              + ("; ".join(h["people"]) or "no name given") + ("; and others, whom the opinion names" if h["more_people"] else ""))
        if a.summaries or a.number:
            print(f"    OHCHR's summary: {h['summary'] or 'none'}")
    if len(shown) < total:
        print(f"[note] The first {len(shown)} of {total}, newest first. Narrow the search, or --pages N (at most {MAX_PAGES}).")
    if any(h["symbol"] and not h["symbol"].startswith("A/HRC/WGAD/") for h in shown):
        print("[note] An older opinion stands in a collection with others, each numbered from paragraph 1. Read it by its number, not by the "
              "symbol: `get \"WGAD Opinion 36/1999\"`.")
    for wrong in sorted({h["symbol"] for h in shown} & wgad.RIGHT_PLACE.keys()):
        print(f"[note] The database names {wrong} for some opinions that stand in {wgad.RIGHT_PLACE[wrong]}. `get` by the opinion's number finds the right one: cite that.")
    if any(" / " in h["category"] for h in shown):
        print("[note] Several States: the database can give each of them the categories of the whole opinion, also a State against which nothing was "
              "found, and it can leave a State out. Take each State's result from the opinion's disposition.")
    if not (a.number and shown) and (not a.until or a.until > r["newest"]):
        print(coverage(r["newest"])
              + (f" Try `get \"{s}\"` as well." if a.number and not shown and (s := wgad.symbol(a.number)) else ""))
    if shown:
        print("[note] Names, categories and summaries are OHCHR's entries. Take what you cite from the opinion, and do not repeat a name that "
              "the opinion itself withholds.")


def opinion_number(text: str) -> str:
    if not re.fullmatch(r"\d{1,3}/(?:19|20)\d\d", text):
        raise argparse.ArgumentTypeError(f"{text}: give number and year, as in 54/2015")
    return text.lstrip("0")


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="un_doc.py", description="UN documents")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("views", help="search the treaty bodies' decisions on individual complaints")
    v.add_argument("words", nargs="*", help="full text (slow: 20-30 s for common words)")
    v.add_argument("--issue", action="append", default=[], help="term of the site's subject index (fast), e.g. non-refoulement")
    v.add_argument("--committee", action="append", default=[], type=str.upper, choices=juris.COMMITTEES)
    v.add_argument("--state", action="append", default=[])
    v.add_argument("--article", action="append", default=[],
                   help='with one --committee: "7", "9(3)", "OP-ICCPR 5"; paragraphs below it are included')
    v.add_argument("--since", type=day, help="adopted on or after: a year or YYYY-MM-DD")
    v.add_argument("--until", type=lambda x: day(x, True), help="adopted on or before")
    v.add_argument("--type", choices=TYPES)
    v.add_argument("--communication", help="its number, e.g. 2728/2016")
    v.add_argument("--pages", type=int, default=3, help=f"pages of ten hits (default 3, at most {MAX_PAGES})")
    v.add_argument("--links", action="store_true", help="show the links to the case pages (UN symbol, articles, subjects, documents)")
    v.set_defaults(run=cmd_views)
    c = sub.add_parser("case", help="the case page of a decision found by `views`")
    c.add_argument("number", type=int)
    c.set_defaults(run=cmd_case)
    d = sub.add_parser("detention", help="search the opinions of the Working Group on Arbitrary Detention")
    d.add_argument("words", nargs="*", help="words of OHCHR's entry (names, summary), all of them; a phrase in double quotation marks")
    d.add_argument("--number", type=opinion_number, help="the opinion's number, e.g. 54/2015")
    d.add_argument("--state", action="append", default=[])
    d.add_argument("--category", action="append", default=[], choices=wgad.CATEGORIES)
    d.add_argument("--article", action="append", default=[], help='"ICCPR 9(3)", "UDHR 19"; paragraphs below it are included')
    d.add_argument("--since", type=day, help="adopted on or after: a year or YYYY-MM-DD")
    d.add_argument("--until", type=lambda x: day(x, True), help="adopted on or before")
    d.add_argument("--pages", type=int, default=3, help=f"pages of ten opinions (default 3, at most {MAX_PAGES})")
    d.add_argument("--summaries", action="store_true", help="show OHCHR's summary of each")
    d.set_defaults(run=cmd_detention)
    g = sub.add_parser("get", help="fetch a document by symbol or citation")
    g.add_argument("target", nargs="*")
    reader.document_options(g, LANGUAGES)
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, LANGUAGES)
    for name in ("get", "para", "page", "grep"):
        sub.choices[name].add_argument("--opinion", type=opinion_number,
                                       help="in a collection of the Working Group on Arbitrary Detention: this opinion alone, e.g. 31/1993")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    a.run(a)


reader.configure("un-doc", VERSION, open_doc)

if __name__ == "__main__":
    main()
