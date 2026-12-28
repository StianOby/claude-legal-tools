"""The ICC Legal Tools Database (legal-tools.org), through the interface its own
page uses: one JSON search, and one PDF per document. Measurements and traps:
docs/icl.md in the repo. Needs reader.py beside it. Canonical copy in
shared/legal-tools/; icl and icl-national carry copies (.github/scripts/check-shared.py).

The site's robots.txt asks for ten seconds between requests; paced() keeps to
that across runs of the script, and across the skills, as well.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import urllib.parse
from pathlib import Path

import reader

API = "https://legal-tools.org/api"
GAP = 10.0
LANGUAGES = {"en": "English", "fr": "French", "es": "Spanish", "ar": "Arabic", "ru": "Russian", "km": "Khmer", "sq": "Albanian",
             "sr": "Serbian", "bcs": "Bosnian/Croatian/Serbian", "rw": "Kinyarwanda"}
TYPES = {"judgment": "judgement", "decision": "decision", "order": "direction_and_order", "indictment": "arrest_warrant_indictment",
         "submission": "submission", "transcript": "transcripts", "other": "other_court_documents"}


def stamp_file() -> Path:
    """Where the time of the last request is kept: one place for all the skills
    that ask this site, beside their caches. A cache folder of the user's own
    choice keeps its own."""
    own = reader.cache_dir()
    if os.environ.get(reader.NAME.upper().replace("-", "_") + "_CACHE_DIR"):
        return own / "last-request"
    return own.parent / "legal-tools-last-request"


def paced(ask, *args):
    """ask(*args), with the site's ten seconds since the last request, also when
    that was made by an earlier run or another skill."""
    stamp = stamp_file()
    try:
        before = min(float(stamp.read_text()), time.time())
    except (OSError, ValueError):
        before = 0.0
    reader.GAP = GAP
    reader._last = max(reader._last, before)
    was = reader._last
    try:
        return ask(*args)
    finally:
        if reader._last != was:
            reader.write(stamp, f"{reader._last:.1f}")


def ask(what: str, query: dict, term: str = "") -> dict:
    """The answer to a search of "ltddocs" (documents) or "clddocs" (the ICC's
    case law database). Exits when the answer is not what it should be: that is
    never "not found"."""
    params = {"filter": json.dumps(query, ensure_ascii=False)} | ({"term": term} if term else {})
    url = f"{API}/{what}/search?{urllib.parse.urlencode(params)}"
    body = paced(reader.page, url)
    try:
        got = json.loads(body or "")
        total, results = int(got["total"]), [r["hit"] for r in got["results"]]
    except (ValueError, KeyError, TypeError):
        raise SystemExit("COULD NOT CHECK: legal-tools.org did not answer as expected. This does not mean that there is nothing. Try once more "
                         "later, or give the user https://www.legal-tools.org/ to search themselves.")
    due = max(0, min(query.get("limit", 10), total - query.get("from", 0)))
    return {"total": total, "hits": results, "facets": got.get("facets") or {}, "left_out": max(0, due - len(results))}


CHUNK = 100  # documents asked for at a time


def documents(where: dict | None = None, phrase: dict | None = None, term: str = "", start: int = 0, limit: int = 20,
              order: str = "", phase: bool = False) -> dict:
    """phase: with each document's stage (trial, appeal), in "phaseOfCases".

    A page of a list is cut out of an answer with a hundred documents, which is kept for a day. The site gives the same
    document another rank from one request to the next, so that pages asked for one by one repeated some of
    44 volumes and lost others, with a last sort key too. "unsteady": the list goes past the hundred in that order."""
    if limit <= 2:  # a count, or one document
        return _ask(where, phrase, term, start, limit, order, phase)
    first = start // CHUNK * CHUNK
    got = _ask(where, phrase, term, first, CHUNK, order, phase)
    hits = got["hits"]
    if start + limit > first + CHUNK and got["total"] > first + CHUNK:
        more = _ask(where, phrase, term, first + CHUNK, CHUNK, order, phase)
        hits, got["left_out"] = hits + more["hits"], got["left_out"] + more["left_out"]
    got["hits"] = list({h["slug"]: h for h in hits[start - first:start - first + limit]}.values())
    got["unsteady"] = not order and got["total"] > CHUNK
    return got


def _ask(where: dict | None, phrase: dict | None, term: str, start: int, limit: int, order: str, phase: bool) -> dict:
    query = {
        "from": start, "limit": limit,
        # Highlights in the title only: in the full text the server gives up on documents of over a million
        # characters, and leaves the longest judgments out without a word (Lubanga, Akayesu).
        "highlight": {"fields": {"title": {}}},
        "include": [{"relation": "languages", "scope": {"fields": ["id", "name"]}}],
    }
    if phase:
        query["include"].append({"relation": "phaseOfCases", "scope": {"fields": ["id", "title"]}})
    if where:
        query["where"] = where
    if phrase:
        query["match_phrase"] = phrase
    # A last sort key, for hits of equal rank or date.
    query["sort"] = {"dateCreated" if order else "_score": {"order": order or "desc"}, "slug.keyword": {"order": "asc"}}
    return ask("ltddocs", query, term)


def counts(facets: dict, name: str) -> dict[str, int]:
    return {b["key"]: b["doc_count"] for b in facets.get(name) or [] if b.get("key")}


def fold(text: str) -> str:
    # The last one is a Cyrillic letter that the database has in "Thaçi".
    text = text.replace("đ", "d").replace("Đ", "D").replace("ł", "l").replace("\N{CYRILLIC SMALL LETTER ES WITH DESCENDER}", "c")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


MOST_NAMES = 10  # the site's own list of case names stops there


def name_queries(name: str) -> list[str]:
    """Searches for a case name, the narrowest first. The site takes "Tadic" (217
    documents) and "Tadić" (1,630) for two names, so letters that can carry an
    accent become "?", any one letter: first c, s and z, then d too (Đorđević).
    More of them in one word give nothing, so for an accent on a vowel
    (Ngaïssona, Goudé) they are tried one at a time. One word only: the site
    cannot combine wildcards."""
    words = re.findall(r"[^\W\d_]+", name)
    if not words:
        return []
    longest = max(words, key=len)
    out = ["".join("?" if c.lower() in letters or ord(c) > 127 else c for c in longest) for letters in ("csz", "cszd")]
    out += [longest[:i] + "?" + longest[i + 1:] for i, c in enumerate(longest) if c.lower() in "eiaou"][-5:][::-1]
    return [f"caseName_en:{q}" for q in dict.fromkeys(out) if len(re.sub(r"[?*]", "", q)) > 1]


def words_query(words: list[str]) -> str:
    """The words as the site's search box takes them, a group given in quotation
    marks as a phrase. Its box has no AND: +, | and such letters change the
    result in ways that are not documented, so they are taken out."""
    # '"command responsibility" Afghanistan' as one argument is a phrase and a word.
    words = [x for w in words for x in (re.findall(r'(?<=")[^"]+(?=")|[^\s"]+(?=[^"]*(?:"[^"]*"[^"]*)*$)', w) if '"' in w else [w])]
    out = []
    for w in words:
        w = re.sub(r'["+|()\[\]{}~^\\:*?!]|&&', " ", w)
        w = " ".join(w.split())
        if w and w not in ("AND", "OR", "NOT"):
            out.append(f'"{w}"' if " " in w else w)
    return " ".join(out)


def how_combined(term: str) -> str:
    """How the site puts the parts of a search together. Counted 2026-12-28: "command responsibility" 216, Afghanistan 8, both 6;
    sovereignty 92, sovereignty Afghanistan 97."""
    if '"' in term and re.sub(r'"[^"]*"', "", term, count=1).strip():
        return ("With a phrase in quotation marks and more words, the site gives a SHORTER list than for the phrase alone, it seems only documents with all the "
                "parts. To see everything on the phrase, search for it alone.")
    if " " in term and '"' not in term:
        return ("The site finds documents with ANY of the words, the best matches first. For words that must stand together, put them in quotation marks; for all of "
                "several words, search for the rarest and use `grep` in the hits.")
    return ""


def languages(hit: dict) -> list[str]:
    return [x["name"] for x in hit.get("languages") or [] if x.get("name")]


def purl(slug: str) -> str:
    return f"https://www.legal-tools.org/doc/{slug}/"


def day(hit: dict) -> str:
    d = str(hit.get("dateCreated") or "")[:10]
    return "no date" if not d or d == "1970-01-01" else d


def number(hit: dict) -> str:
    """The document's number, or "" for the database's own notes in that field."""
    n = " ".join(str(hit.get("externalId") or "").split())
    return "" if re.fullmatch(r"(?i)not (?:applicable|available)|\d+|.*\.csv:\d+|", n) else n


def suffix(num: str, base: str) -> str | None:
    """What follows base in num ("-Corr", "" ), None when num is another number."""
    if fold(num)[:len(base)] != fold(base):
        return None
    rest = num[len(base):]
    return None if re.match(r"[\dA-Za-z]", rest) else rest
