#!/usr/bin/env python3
"""Full-text search of EU case law, through the backend of InfoCuria.

    case_law_search.py '"abuse of rights" garlic' --type judgment --from 2010-01-01
    case_law_search.py '"2016/679" "article 6"' --pending

The backend is undocumented (docs/eurlex.md in the repository). Anything
unexpected is therefore an error (exit 1), never "no hits"; and since an
unknown filter field silently gives 0 hits, every zero is checked with
control searches. Exit codes: 0 answered (also with 0 hits), 1 failed, 2 usage.
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import sys
import urllib.error
import urllib.request

VERSION = "1.7.0"
USER_AGENT = f"eurlex-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"
URL = "https://infocuriaws.curia.europa.eu/elastic-connector/search"
LANGUAGES = ("BG CS DA DE EL EN ES ET FI FR GA HR HU IT LT LV MT NL PL PT RO "
             "SK SL SV").split()
TYPES = {
    # AVIS: Opinions of the Court. ARRET_EXT: judgments published in extracts;
    # some are there in full as well, others only so in the language searched
    "judgment": ["ARRET", "ARRET_NP", "ARRET_DR", "ARRET_EXT", "AVIS"],
    "opinion": ["CONCL", "PPO_AG"],  # PPO_AG: views of the Advocate General
    "order": ["ORD", "ORD_NP", "ORD_DR", "ORD_EXT"],
}
COURTS = ("C", "T", "F")
PENDING = {"field": "affairStateCode", "values": ["ENC"]}  # "Affaire pendante"
NATURES = {"RP": "preliminary reference", "PV": "appeal", "PVR": "appeal"}
DOCUMENTS = {  # what a case's documents are called in the output, by type code
    "DDP": "request for a preliminary ruling", "DDP_COMM": "OJ notice",
    "REQ_COMM": "OJ notice", "PV_COMM": "OJ notice", "CONCL": "AG opinion",
    "PPO_AG": "AG view", "ORD": "order", "ORD_NP": "order", "ORD_EXT": "order",
}
TIMEOUT = 60
WINDOW = 200  # characters of context on each side of the chosen match
MARK = chr(1)  # stands for the start of the chosen highlighted match
QUOTES = dict.fromkeys(map(ord, "“”„‟«»"), '"')  # InfoCuria ignores all but straight ones
QUOTES |= dict.fromkeys((0x2010, 0x2011), "-")  # "C-131/12" as judgments print it: 1 hit, not 66
MAX_HITS = 10_000  # InfoCuria answers HTTP 400 for hits beyond this


class SearchError(Exception):
    pass


def build_payload(query, language="EN", filters=None, page=1, size=20, sort="SCORE",
                  tab="jurisprudence"):
    return {
        "multiSearchTerms": [], "searchTerm": query, "ecli": "", "publishedId": "",
        "usualName": "", "logicDocId": "",
        "pagination": {"pageNumber": page - 1, "pageSize": size},
        "sortTermList": [{"sortDirection": "DESC", "sortTerm": sort}],
        "filtersValue": filters or [], "advancedFiltersValue": [],
        "language": language, "isSearchExact": True,
        "searchSources": ["document", "metadata"],
        "tabName": tab, "isAllTabsRequest": False,
    }


def build_filters(kind=None, court=None, date_from=None, date_to=None):
    out = []
    if kind:
        out.append({"field": "docTypeCode", "values": TYPES[kind]})
    if court:
        out.append({"field": "affairJurisdictionCode", "values": [court]})
    if date_from or date_to:
        out.append({"field": "docDate", "values": [
            date_from or "1953-01-01", date_to or datetime.date.today().isoformat()]})
    return out


def build_pending_filters(court=None, date_from=None, date_to=None):
    """Filters of the cases tab: other field names, and the date is the lodging."""
    out = [PENDING]
    if court:
        out.append({"field": "jurisdiction", "values": [court]})
    if date_from or date_to:
        out.append({"field": "introductionDate", "values": [
            date_from or "1953-01-01", date_to or datetime.date.today().isoformat()]})
    return out


def post(payload):
    req = urllib.request.Request(URL, json.dumps(payload).encode("utf-8"), {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        raise SearchError(f"InfoCuria answered HTTP {e.code}"
                          + (": it refused this query or page, so change it; the service is not down" if e.code == 400 else "")) from e
    except OSError as e:
        raise SearchError(f"could not reach InfoCuria: {e}") from e
    try:
        return json.loads(body)
    except ValueError as e:
        raise SearchError("InfoCuria's answer was not JSON") from e


def rank(hit):
    """The full text before extracts, and those before a summary notice."""
    return 2 if is_notice(hit) else 1 if hit["type"].endswith("_EXT") else 0


def parse(data, language="EN"):
    """(total, is_exact, hits) from an answer; SearchError if it looks wrong."""
    try:
        total, raw = data["totalHits"], data["searchHits"]
        if type(total) is not int or not isinstance(raw, list):
            raise TypeError
        hits = {}
        for h in raw:
            c = h["content"]
            hit = {
                "celex": c.get("celex") or "", "ecli": c.get("ecli") or "",
                "case": c["idPublished"], "type": c["docTypeCode"], "date": c["docDate"],
                "name": case_name(h, language), "snippet": snippet(h),
            }
            # A document in joined cases, or filed under two procedures, is
            # returned once for each: same ECLI, possibly another CELEX. A
            # summary notice (_DR) gives way to the decision itself.
            key = hit["ecli"] or hit["celex"] or c["id"]
            if key not in hits or rank(hit) < rank(hits[key]):
                hits[key] = hit
    except (KeyError, TypeError, AttributeError) as e:
        raise SearchError("InfoCuria's answer has changed form") from e
    return total, data.get("totalHitsRelation") == "EQUAL_TO", list(hits.values())


def parse_pending(data, language="EN"):
    """The same for the cases tab: one hit per case, with the passages found in
    the case's own documents."""
    try:
        total, raw = data["totalHits"], data["searchHits"]
        if type(total) is not int or not isinstance(raw, list):
            raise TypeError
        hits = {}
        for h in raw:
            c = h["content"]
            if c["affairStateCode"] != PENDING["values"][0]:
                raise SearchError("InfoCuria no longer filters on pending cases")
            hit = {
                "case": c["publishedAffId"], "name": pick_name(c.get("usualNameML"), language),
                "nature": NATURES.get(c.get("natureCode"), "direct action or other"),
                "lodged": c["introductionDate"], "notice": notice_celex(c["publishedAffId"]),
                "passages": [],
            }
            documents = ((h.get("innerHits") or {}).get("document") or {}).get("searchHits") or []
            for d in documents:
                text = snippet(d)
                if text:
                    code = d["content"]["docTypeCode"]
                    hit["passages"].append((DOCUMENTS.get(code, code), d["content"]["docDate"], text))
            hits.setdefault(hit["case"], hit)
    except (KeyError, TypeError, AttributeError) as e:
        raise SearchError("InfoCuria's answer has changed form") from e
    return total, data.get("totalHitsRelation") == "EQUAL_TO", list(hits.values())


def notice_celex(case):
    """C-323/26 -> 62026CN0323, the OJ notice of the new case (it may not be out)."""
    m = re.match(r"([CT])-(\d{1,4})/(\d\d)\b", case)
    if not m:
        return ""
    year = int(m[3])
    return f"6{1900 + year if year > 52 else 2000 + year}{m[1]}N{int(m[2]):04d}"


def is_notice(hit):
    """A summary notice ("Judgment (Information)"), not the decision itself."""
    return hit["type"].endswith("_DR")


def case_name(hit, language):
    procedures = ((hit.get("innerHits") or {}).get("procedure") or {}).get("searchHits") or []
    return pick_name([entry for p in procedures
                      for entry in p["content"].get("usualNameML") or []], language)


def pick_name(entries, language):
    names = {}
    for entry in entries or []:
        for lang, name in entry.items():
            names.setdefault(lang, name)
    return names.get(language.lower()) or names.get("fr") or ""


def snippet(hit):
    """The text around the best highlighted match: document text before other
    fields, then the longest phrase, then the piece with most different matches."""
    best, rank = "", None
    for field, pieces in (hit.get("highlightFields") or {}).items():
        for piece in pieces:
            marks = list(re.finditer(r"<em\b[^>]*>(.*?)</em>", piece, re.S))
            if not marks:
                continue
            longest = max(marks, key=lambda m: len(m[1].split()))
            different = {" ".join(m[1].lower().split()) for m in marks}
            r = (field.startswith("contentML"), len(longest[1].split()), len(different))
            if rank is None or r > rank:
                rank, best = r, piece[:longest.start()] + MARK + piece[longest.start():]
    if not best:
        return ""
    text = re.sub(r"</?em\b[^>]*>", "", best)
    at = text.find(MARK)
    start, end = max(0, at - WINDOW), at + 2 * WINDOW
    cut = html.unescape(text[start:end].replace(MARK, ""))
    return ("… " if start else "") + " ".join(cut.split()) + (
        " …" if end < len(text) else "")


def check_zero(query, language, filters):
    """What 0 hits mean, for the user; SearchError if the backend no longer
    finds what it must."""
    if filters:
        total, _, _ = parse(post(build_payload(query, language, size=1)), language)
        if total:
            return (f"Without the filters there are {total} hits. If 0 is surprising, "
                    "rerun without them: a filter may have stopped working.")
    total, _, _ = parse(post(build_payload('"judgment"', "EN", size=1)), "EN")
    if not total:
        raise SearchError("a control search that must have hits gave none")
    return "A control search passed, so the search itself works."


def check_zero_pending(query, language, filters):
    if len(filters) > 1:
        total, _, _ = parse_pending(post(build_payload(
            query, language, [PENDING], size=1, tab="affair")), language)
        if total:
            return (f"Without --court and the dates there are {total} pending cases. If 0 "
                    "is surprising, rerun without them.")
    total, _, _ = parse_pending(post(build_payload("", "EN", [PENDING], size=1, tab="affair")))
    if not total:
        raise SearchError("a control search for pending cases, which must have hits, gave none")
    return "A control search passed, so the search itself works."


def iso_date(text):
    try:
        return datetime.date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("use YYYY-MM-DD")


def arguments(argv):
    p = argparse.ArgumentParser(description="Full-text search of EU case law (InfoCuria).")
    p.add_argument("query", help='words (all must occur), "exact phrase"')
    p.add_argument("--language", default="EN", type=str.upper, choices=LANGUAGES)
    p.add_argument("--type", choices=sorted(TYPES), dest="kind")
    p.add_argument("--pending", action="store_true",
                   help="search pending cases; --from, --to and --newest then go by lodging date")
    p.add_argument("--court", choices=COURTS, type=str.upper,
                   help="C Court of Justice, T General Court, F Civil Service Tribunal")
    p.add_argument("--from", dest="date_from", type=iso_date)
    p.add_argument("--to", dest="date_to", type=iso_date)
    p.add_argument("--newest", action="store_true", help="newest first, not by relevance")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=20, help="1-50")
    a = p.parse_args(argv)
    a.query = a.query.translate(QUOTES)
    if not a.query.strip():
        p.error("the query is empty")
    if a.query.count('"') % 2:
        p.error("a quotation mark is missing its pair")
    if a.date_from and a.date_to and a.date_from > a.date_to:
        p.error("--from is later than --to")
    if a.pending and a.kind:
        p.error("--type does not apply to --pending")
    if a.page < 1 or not 1 <= a.size <= 50:
        p.error("--page must be at least 1 and --size 1-50")
    if a.page * a.size > MAX_HITS:
        p.error(f"InfoCuria lists only the first {MAX_HITS} hits: narrow the search")
    return a


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    a = arguments(argv)
    if a.pending:
        filters = build_pending_filters(a.court, a.date_from, a.date_to)
        read, check, tab, newest = parse_pending, check_zero_pending, "affair", "INTRODUCTION_DATE"
    else:
        filters = build_filters(a.kind, a.court, a.date_from, a.date_to)
        read, check, tab, newest = parse, check_zero, "jurisprudence", "DOC_DATE"
    try:
        total, exact, hits = read(post(build_payload(
            a.query, a.language, filters, a.page, a.size,
            newest if a.newest else "SCORE", tab)), a.language)
        if not hits and (a.page - 1) * a.size < total:
            raise SearchError("InfoCuria reports hits but returned none")
        note = "" if total else check(a.query, a.language, filters)
    except SearchError as e:
        print(f"SEARCH FAILED: {e}. This is not a negative result.", file=sys.stderr)
        return 1
    what = "pending cases" if a.pending else f"hits (texts in {a.language})"
    print(f"{'' if exact else 'at least '}{total} {what}, "
          f"page {a.page} of {-(-total // a.size)}")
    if note:
        print(note)
    if a.pending:
        print_pending(hits)
        return 0
    for h in hits:
        print(f"\n{h['celex'] or '(no CELEX)'} | {h['case']} {h['name']} | {h['type']} | "
              f"{h['date']} | {h['ecli'] or '(no ECLI)'}")
        if is_notice(h):
            print("   [summary notice; the full text is usually only in French and the "
                  "language of the case: fetch with FRA]")
        if h["type"].endswith("_EXT"):
            print("   [published in extracts: only some paragraphs are reproduced in the Reports]")
        if h["snippet"]:
            print(f"   {h['snippet']}")
    return 0


def print_pending(hits):
    for h in hits:
        print(f"\n{h['case']} {h['name']} | {h['nature']} | lodged {h['lodged']}"
              + (f" | OJ notice, if published: {h['notice']}" if h["notice"] else ""))
        for document, date, text in h["passages"]:
            print(f"   [{document}, {date}] {text}")
        if not h["passages"]:
            print("   [no passage: the match is in the case's name or data]")


if __name__ == "__main__":
    sys.exit(main())
