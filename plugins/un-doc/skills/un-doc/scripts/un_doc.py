#!/usr/bin/env python3
"""un_doc.py - UN documents, read live: by symbol or citation from
documents.un.org, and a search of the treaty bodies' decisions on individual complaints
(juris.ohchr.org). Stdlib only, and `pdftotext` (poppler). Some of the sites'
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

VERSION = "0.1.11"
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
    if not tries:
        raise SystemExit(f"No document symbol in {target!r}. Give a symbol (CCPR/C/GC/36), or a citation with committee and number "
                         "(\"CCPR General Comment 36\"), or number and year (\"SC resolution 1973 (2011)\"). A decision on a "
                         "complaint: find it with `views`, then `case N`.")
    for name, url in tries:
        if got := reader.fetch(f"{name}-{lang}", url):
            return name, url, *got
    old = "\n" + symbols.COMPILED if symbols.general_comment(target) else ""
    if re.match(r"A/(?:\d+/10$|CN\.4/)", tries[0][0]):
        old += "\nThis is a document of the International Law Commission: use the `ilc` skill, which reads the ILC's own site."
    if "/D/" in tries[0][0]:
        old += ("\nA decision on a complaint: its case page can have the file (`views --communication NUMBER --links` gives the link)."
                + symbols.annual_report(tries[0][0]))
    raise SystemExit(f"NOT FOUND: no PDF in {lang} for " + " or ".join(n for n, _ in tries) + ". The symbol may be wrong, or the document "
                     "not digitised. Do not fill the gap from memory. Search link for the user: "
                     "https://digitallibrary.un.org/search?p=" + urllib.parse.quote(target) + old)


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
        return text
    target = a.target.pop(0) if a.target else ""
    name, url, a.pdf, text = find_document(target, a.lang)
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
    return text


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if getattr(a, "span", None):
        print("Paragraphs recognised: " + (", ".join(str(n) for n, _ in reader.in_turn(text, *a.span)) or "none, read it with `page`"))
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
    key = json.dumps([juris.fold(words), {k: sorted(map(juris.fold, v)) if isinstance(v, list) else v
                                           for k, v in sorted(filters.items()) if v}])
    kept = reader.cache_dir() / "searches" / (hashlib.sha256(key.encode()).hexdigest()[:20] + ".json")
    try:
        old = json.loads(kept.read_text(encoding="utf-8"))
        if time.time() - old["at"] < reader.TTL and len(old["hits"]) >= min(old["total"], 10 * pages):
            return {**old, "cached": True}
    except (OSError, ValueError, KeyError):
        pass
    search_brake()
    got = juris.search(reader.USER_AGENT, words, filters, pages)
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
    g = sub.add_parser("get", help="fetch a document by symbol or citation")
    g.add_argument("target", nargs="*")
    reader.document_options(g, LANGUAGES)
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, LANGUAGES)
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
