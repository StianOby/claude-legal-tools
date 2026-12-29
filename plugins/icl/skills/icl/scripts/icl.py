#!/usr/bin/env python3
"""icl.py - the international criminal courts and tribunals, read live: documents
from the ICC Legal Tools Database (legal-tools.org), and findings by topic from
the ICC's and the tribunals' case law databases. Stdlib only, and `pdftotext`
(poppler). For research lookups, never crawling: ten seconds between requests to
legal-tools.org, as its robots.txt asks, and at most 40 documents an hour, with
no option to go past either (docs/icl.md in the repo).

Cache: docs/<name>.pdf|.txt, pages/<hash>.html (a day), downloads.log, last-request
"""
from __future__ import annotations

import argparse
import bisect
import difflib
import html
import re
import sys
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import legal_tools as lt  # noqa: E402
import notes  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
from source_text import clean_controls, finish, mark_emphasis, mark_superscripts  # noqa: E402

VERSION = "0.2.10"
CLD = "https://cld.irmct.org/"
PDFS = (CLD + "assets/", "https://unictr.irmct.org/sites/")  # where the findings' links lead, besides the closed ucr.irmct.org

# court: (its name, the field, the values the database uses for it)
COURTS = {
    "icc": ("International Criminal Court", "organisation", ["International Criminal Court (ICC)"]),
    "icty": ("ICTY", "organisation", ["International Criminal Tribunal for the former Yugoslavia (ICTY)"]),
    "ictr": ("ICTR", "organisation", ["International Criminal Tribunal for Rwanda (ICTR)"]),
    "irmct": ("IRMCT (the Residual Mechanism)", "organisation", ["International Residual Mechanism for Criminal Tribunals (IRMCT)",
                                                                "Mechanism for International Criminal Tribunals (MICT)"]),
    "scsl": ("Special Court for Sierra Leone", "organisation", ["Special Court for Sierra Leone (SCSL)",
                                                              "Residual Special Court for Sierra Leone (RSCSL)"]),
    "stl": ("Special Tribunal for Lebanon", "organisation", ["Special Tribunal for Lebanon (STL)"]),
    "eccc": ("Extraordinary Chambers in the Courts of Cambodia", "organisation",
             ["Extraordinary Chambers in the Courts of Cambodia (ECCC)", "Extraordinary Chambers in the Courts of Cambodia"]),
    "ksc": ("Kosovo Specialist Chambers", "organisation", ["Kosovo Specialist Chambers (KSC)"]),
    "nuremberg": ("International Military Tribunal, Nuremberg", "organisation", ["International Military Tribunal (IMT)"]),
    "nmt": ("US Military Tribunals, Nuremberg (the twelve trials after the IMT)", "organisation",
            ["Nuernberg Military Tribunals", "US Military Government for Germany", "Military Government for Germany"]),
    "tokyo": ("International Military Tribunal for the Far East", "source", ["International Military Tribunal for the Far East (IMTFE)"]),
}
MODERN = [c for c in COURTS if c not in ("nuremberg", "nmt", "tokyo")]
SHORT = {v: k.upper() if k in MODERN or k == "nmt" else k.capitalize() for k, (_, _, vs) in COURTS.items() for v in vs}

# The judgments of the twelve trials in the official "Trials of War Criminals before the Nuernberg Military
# Tribunals" (TWC, the "Green Series"): number, names, date, volume, its code, the judgment's printed pages and
# its PDF pages, separate opinions included. Found in the volumes and checked against them, 2026-12-28 (docs/icl.md).
TRIALS = [
    (1, "Medical Case, Karl Brandt", "19-20 August 1947", "II", "595f3c", "171-300", [(176, 305)]),
    (2, "Milch Case, Erhard Milch", "16-17 April 1947", "II", "595f3c", "773-878", [(782, 887)]),
    (3, "Justice Case, Josef Altstoetter", "3-4 December 1947", "III", "a7608a", "954-1201", [(985, 1232)]),
    (4, "Pohl Case, WVHA, Oswald Pohl", "3 November 1947", "V", "5h31fl", "958-1163, supplemental judgment of 11 August 1948 pp. 1168-1253", [(968, 1173), (1178, 1263)]),
    (5, "Flick Case, Friedrich Flick", "22 December 1947", "VI", "ukgl0s", "1187-1223", [(1222, 1258)]),
    (6, "I.G. Farben Case, Carl Krauch", "30 July 1948", "VIII", "mt81kt", "1081-1325", [(1090, 1334)]),
    (7, "Hostage Case, Hostages, Wilhelm List", "19 February 1948", "XI", "5vfac7", "1230-1319", [(1240, 1329)]),
    (8, "RuSHA Case, Ulrich Greifelt", "10 March 1948", "V", "5h31fl", "88-169", [(94, 175)]),
    (9, "Einsatzgruppen Case, Otto Ohlendorf", "8-10 April 1948", "IV", "0e7313", "411-589", [(436, 614)]),
    (10, "Krupp Case, Alfried Krupp", "31 July 1948", "IX", "kde38j", "1327-1484", [(1338, 1495)]),
    (11, "Ministries Case, Ernst von Weizsaecker", "11-13 April 1949", "XIV", "sccj9d", "308-942", [(313, 947)]),
    (12, "High Command Case, Wilhelm von Leeb", "27 October 1948", "XI", "5vfac7", "462-697", [(468, 703)]),
]

# What a tribunal decided during the trial, printed away from its judgment: PDF pages, what, printed pages. Looked for
# by headings in the nine volumes; a ruling without one can be missing here.
RULINGS = {
    "595f3c": [((127, 127), "ruling on count one, conspiracy", "122")],
    "kde38j": [((403, 479), "order and opinion acquitting on the charges of crimes against peace, with the concurring opinions of Judges Anderson (401) and Wilkins (455)",
                "390-466")],
}

# Scans whose printed page numbers are not in their text: from this PDF page on, printed page = PDF page + the
# number (None: pages without one). a7608a and 595f3c were read off some page images. In f21343 and the 24 volumes of
# the "Blue Series" below, I to XXIV, the number was read by OCR on every page (91 %, 13,588 of 14,903, agreed) and every
# change looked at, 2026-12-28 (docs/icl.md). Not done: vols. XXV-XLII.
PAGES_FROM = {
    "f21343": [(1, 170), (132, 168)], "a7608a": [(1, -31)], "595f3c": [(1, -5), (364, None), (368, -9)],
    "388b07": [(1, -10), (312, -12)],                       # I: pp. 300-301 scanned twice
    "3c08b1": [(1, -5), (81, -4), (84, -8), (85, -5)],      # II: p. 76 stands after p. 79
    "35e520": [(1, -5), (319, -7)],                         # III: pp. 312-313 scanned twice
    "d6a4b2": [(1, -4)], "838308": [(1, -6)], "18bdcd": [(1, -7)], "6cefff": [(1, -6)], "735afb": [(1, -6)],  # IV-VIII
    "5dbf28": [(1, -5)], "een4et": [(1, -5)], "ce3e81": [(1, -6)], "8eba20": [(1, -6)], "db0ac9": [(1, -6)],  # IX-XIII
    "3a5479": [(1, -6), (25, None), (26, -7)],              # XIV: a loose editor's note
    "8fb700": [(1, -6)], "a412d9": [(1, -6)],               # XV, XVI
    "7bf83b": [(1, -6), (665, -5)],                         # XVII: p. 659 is missing
    "f91bd6": [(1, -6)], "419cf9": [(1, -7)], "82ec82": [(1, -6)], "55602f": [(1, -6)], "d1427b": [(1, -6)],  # XVIII-XXII
    "762f5a": [(1, -10), (81, None), (82, -9)],             # XXIII: a title page
    "96735f": [(1, -7), (296, None), (297, -6), (768, None), (769, -4)],  # XXIV: title pages
}
_pages: list = []
_fixed: list = []  # the page numbers of the whole volume, while only a part of it is searched
_read_pages = pt.printed_pages


def _printed_pages(text: str):
    if _fixed:
        return _fixed
    if not _pages:
        return _read_pages(text)
    out = []
    for n in range(1, text.count("\f") + 1):
        plus = [p for start, p in _pages if start <= n][-1]
        out.append(n + plus if plus is not None and n + plus > 0 else None)
    return out + [None]


pt.printed_pages = _printed_pages
# These courts number their paragraphs 1, 2, 3; reader.units() is for the treaty bodies' "9.11",
# and takes the articles that Akayesu quotes for such numbers.
reader.units = lambda text: []
# The repair of words that poppler split does harm here: a judgment of the Kosovo Specialist Chambers
# (41e5x6xp) has real spaces as narrow as the false ones, and got 13,664 words joined ("inthe").
columns._mended = lambda words: words
_from_bbox = columns.from_bbox
columns.from_bbox = lambda data, mend=False: _from_bbox(notes.unstamped(data), mend)
reader.TEXT = f".{columns.LAYOUT}i1.txt"  # raise the last number when this skill's own reading changes: the cache keeps texts by this name


pt._tidy = notes.own_notes


def day(text: str, last: bool = False) -> int:
    """A year or YYYY-MM-DD as the database counts: milliseconds since 1970."""
    if re.fullmatch(r"\d{4}", text):
        text += "-12-31" if last else "-01-01"
    try:
        d = date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text}: give a year or YYYY-MM-DD")
    return int(datetime(d.year, d.month, d.day, 23 if last else 0, tzinfo=timezone.utc).timestamp() * 1000)


# ---------------------------------------------------------------------------
# Showing hits


def court_of(hit: dict) -> str:
    return SHORT.get(hit.get("organisation") or "") if hit.get("source") not in SHORT else SHORT[hit["source"]]


def line(hit: dict, listed: bool = True) -> str:
    typ = {v: k for k, v in lt.TYPES.items()}.get(hit.get("judicialDocumentType") or "", "")
    case = " ".join(str(hit.get("caseName") or hit.get("caseName_en") or "").split())
    num = " ".join(str(hit.get("caseNumber") or "").split())
    bits = [lt.day(hit), court_of(hit) or hit.get("organisation") or "", case + (f" ({num})" if num else ""), " ".join(str(hit.get("title")).split()),
            lt.number(hit), ", ".join(x for x in (typ, hit.get("source") if hit.get("source") not in SHORT else "") if x),
            f"{hit['numberOfPages']} p." if hit.get("numberOfPages") else ""]
    lang = lt.languages(hit)
    bits.append("" if lang == ["English"] else "/".join(lang) or "language not recorded")
    if hit.get("newVersionAvailable"):
        bits.append("REPLACED by a newer version")
    if listed and hit.get("pdf_proccessed") is False:  # the site's spelling
        bits.append("text not searchable on the site")
    return f"[{hit['slug']}] " + " | ".join(b for b in bits if b.strip(" ,"))


def end_of(got: dict, start: int) -> int:
    return start + len(got["hits"])


def show(got: dict, start: int = 0) -> None:
    parts: dict[str, list[str]] = {}
    for h in got["hits"]:
        base = str(h.get("externalId") or "").split("#")[0]
        if base and re.search(r"(?i)\bpart \d+$", str(h.get("title")).strip()):
            parts.setdefault(base, []).append(h["slug"])
    told = set()
    for h in got["hits"]:
        base = next((b for b, x in parts.items() if h["slug"] in x and len(x) > 3), None)
        if base is None:
            print(line(h))
        elif base not in told:
            told.add(base)
            print(line(h) + f"\n    and {len(parts[base]) - 1} more parts of {base} on this page of the list. The whole document can have another number: look for it with --sort oldest before you read parts.")
    if got.get("unsteady") and end_of(got, start) > lt.CHUNK:
        print("[WARNING] Past the first hundred, the site's order by relevance is not steady: documents can come twice or be missing. Narrow the search, or use --sort newest.")
    if got["left_out"]:
        print(f"[WARNING] The site counted {got['left_out']} more on this page than it gave. INCOMPLETE LIST: do not say that something is missing.")
    end = start + len(got["hits"])
    if end < got["total"]:
        print(f"[note] {start + 1}-{end} of {got['total']}. Narrow the search, or go on with --page.")


# ---------------------------------------------------------------------------
# search


# Names in common use that the database lacks.
ALIASES = {"celebici": "IT-96-21", "omarska": "IT-98-30/1", "media case": "ICTR-99-52", "media": "ICTR-99-52", "butare": "ICTR-98-42",
           "afrc": "SCSL-04-16", "cdf": "SCSL-04-14", "ruf": "SCSL-04-15"}


def find_case(where: dict, case: str, court: str) -> dict:
    """The filter for a case given by name or number. Prints what it covers."""
    as_number, own = bool(re.search(r"\d", case)), {}
    if court == "eccc" and (m := re.fullmatch(r"(?i)(?:case )?0*([1-4])", case.strip())):
        # Case 002 is entered as "002/19-09-2007-ECCC/TC", "002/02", "2" ...
        got, field = lt.documents(where, limit=1), "caseNumber"
        found = {n: c for n, c in lt.counts(got["facets"], "caseNumber").items() if re.match(rf"0*{m.group(1)}(?!\d)", n)}
        print("[note] Most ECCC documents other than judgments have no case number entered: search for those by words or title.")
    elif as_number:
        got = lt.documents(where, {"caseNumber": case}, limit=1)
        found = {n: c for n, c in lt.counts(got["facets"], "caseNumber").items()
                 if (rest := lt.suffix(re.sub(r"\s", "", n), re.sub(r"\s", "", case))) is not None and not re.match(r"/\d|&", rest)}  # not IT-95-14/2
        field = "caseNumber"
    else:
        for query in lt.name_queries(case):
            got = lt.documents(where, term=query, limit=1)
            # The wildcards can catch other names too ("?e?elj": Šešelj and Veselji).
            words = [lt.fold(w) for w in re.findall(r"[^\W\d_]+", case)]
            names = lt.counts(got["facets"], "caseName_en")
            own = {n: c for n, c in names.items() if all(w in lt.fold(n) for w in words)}
            if own:
                break
        numbers, field, found = lt.counts(got["facets"], "caseNumber"), "caseNumber", {}
        if own and len(own) == len(names) or len(names) >= lt.MOST_NAMES:
            found = numbers  # the names are all the case's own, or too many for the site to list
            if len(names) >= lt.MOST_NAMES:
                print("[note] The site does not list all the names behind these numbers: some can be other cases. Check the names in the list.")
        if own and sum(found.values()) < got["total"]:
            if len(names) < lt.MOST_NAMES:
                found, field = own, "caseName_en"
                if others := [n for n in names if n not in own]:
                    print("[note] Similar names, left out: " + "; ".join(others[:5]))
            else:
                print(f"[WARNING] {got['total'] - sum(found.values())} documents have no case number entered and are left out.")
    if not found:
        raise SystemExit(f"NO CASE {'NUMBER' if as_number else 'NAME'} like {case!r} in this court's documents ({got['total']} near misses). Not every document has its case "
                         "entered: try the other of name and number, another accused, or `--title`. Do not fill the gap from memory.")
    keys = sorted(found, key=found.get, reverse=True)
    print(f"Case {case!r}, documents of all kinds: " + "; ".join(f"{k} ({found[k]})" for k in keys[:12])
          + (f"; and {len(keys) - 12} more" if len(keys) > 12 else ""))
    # "IT-94-1-A" and "ICTR-96-04" belong with "IT-94-1" and "ICTR-96-4".
    main = {re.sub(r"\b0+(?=\d)", "", m.group().rstrip("-/&")) for k in keys if (m := re.match(r"\D*\d[\d/&-]*", k))}
    if len(main) > 1 and field == "caseNumber" and court != "eccc":
        print("[note] Several case numbers, which can be different cases or persons of the same name. --case with a number takes one.")
    return {**where, field: keys}


def trials(case: str) -> list[tuple]:
    """The rows of TRIALS for a number (9, "Case No. 9") or a name; all without one."""
    if m := re.search(r"\d+", case):
        return [t for t in TRIALS if t[0] == int(m.group())]
    case = lt.fold(case.casefold().replace("ö", "oe").replace("ä", "ae").replace(".", ""))
    words = [w for w in re.findall(r"\w+", case) if w not in ("case", "the", "v", "von", "trial")]
    return [t for t in TRIALS if all(w in t[1].casefold().replace(".", "") for w in words)]


def show_trials(rows: list[tuple]) -> None:
    print("Judgments in the official Trials of War Criminals before the Nuernberg Military Tribunals (TWC), which is how they are cited:")
    for n, name, when, volume, code, pages, _ in rows:
        print(f"[{code}] Case {n}, {name}, {when} | TWC vol. {volume}, judgment with separate opinions pp. {pages} | page {code} {pages.split('-')[0]} --printed")
        for (_, what, printed) in RULINGS.get(code, []) if n in (1, 10) else []:
            print(f"    also of the tribunal: {what}, pp. {printed}")


_ELSEWHERE = [
    (r"dachau|belsen|peleus|zyklon|mauthausen|yamashita|manila|british military|australian military|national court|universal jurisdiction",
     "Trials before national and occupation courts are not covered here, except the twelve American ones at Nuremberg (`--court nmt`): use the `icl-national` skill."),
    (r"ratif|states? part|parties to|part(?:y|ies) (?:of|in) the|accession|signator|reservation", "For who is party to the Rome Statute or another treaty, use the `untc` skill: this database is not a treaty register."),
]


def cmd_search(a) -> None:
    for pattern, where_to in _ELSEWHERE:
        if re.search(pattern, lt.fold(" ".join([*a.words, a.title or "", a.case or ""]))):
            print(f"[note] {where_to}")
    if a.court == "nmt":
        rows = trials(a.case or "")
        if rows:
            show_trials(rows)
        if a.case:
            if not rows:
                raise SystemExit(f"NO TRIAL like {a.case!r} among the twelve. `search --court nmt` lists them.")
            # The database has the number for some documents and nothing for others, so the filter is the number.
            a.case = f"Case No. {rows[0][0]}" if len(rows) == 1 else None
            print("\nIn the database, documents with this case number entered (many have none, and the High Command Case has none):")
    _, field, names = COURTS[a.court]
    where: dict = {field: names}
    if a.since is not None or a.until is not None:
        where["dateCreated"] = {"type": "range", "gte": a.since if a.since is not None else day("1900"),
                                "lte": a.until if a.until is not None else day("2100")}
    if a.case and a.court == "nmt":
        where["caseNumber"] = [a.case]
    elif a.case:
        if known := ALIASES.get(lt.fold(a.case).strip()):
            print(f"[note] {a.case} is case {known}.")
            a.case = known
        where = find_case(where, a.case, a.court)
    types = a.type or (["judgment", "decision"] if a.court in MODERN else [])
    if types and "any" not in types:
        where["judicialDocumentType"] = [lt.TYPES[t] for t in types]
    if a.lang != "any":
        where["languages.name"] = [lt.LANGUAGES[a.lang]]
    term, start = lt.words_query(a.words), (a.page - 1) * a.limit
    if a.words and not term:
        raise SystemExit("Nothing to search for in these words.")
    order = {"relevance": "", "newest": "desc", "oldest": "asc"}[a.sort or ("relevance" if term or a.title else "newest")]
    got = lt.documents(where, {"title": a.title} if a.title else None, term, start, a.limit, order)
    unnamed = None
    if a.court == "ksc" and a.case and a.page == 1:
        # The newest cases have this for a name, also those against people named in others (Thaçi).
        plain = {k: v for k, v in where.items() if k not in ("caseNumber", "caseName_en")} | {"caseName_en": ["To be determined"]}
        unnamed = lt.documents(plain, {"title": a.title} if a.title else None, term, 0, 20, "desc")
    print(f"{got['total']} documents, {COURTS[a.court][0]}" + (f", full text: {term}" if term else "") + (f", title: {a.title}" if a.title else "")
          + f" | types: {', '.join(types) if types and 'any' not in types else 'all'} | language: {a.lang}")
    show(got, start)
    copies: dict = {}
    for h in got["hits"]:
        copies.setdefault((lt.fold(" ".join(str(h.get("title")).split())), tuple(lt.languages(h))), []).append(h["slug"])
    if same := [" and ".join(x) for (t, _), x in copies.items() if len(x) > 1 and len(t) > 40]:
        print("[note] Same title: " + "; ".join(same[:5]) + ". Copies, versions or a refiling: `get` shows the dates on the first page.")
    if unnamed and unnamed["total"]:
        print(f"\nALSO LOOK HERE: {unnamed['total']} documents of this court with these limits have the case name \"To be determined\", and can be about the same "
              "person. The newest:")
        show(unnamed)
    if term:
        if how := lt.how_combined(term):
            print(f"[note] {how}")
        print("[note] Full text: documents whose text is not searchable on the site are never found this way, and some others are missed too, without that mark. An empty or thin result proves nothing: "
              "try `findings`, or the case's list without words.")
    if not got["hits"] and not got["total"]:
        print("NOTHING FOUND with these limits. Before you say so, try --type any, --lang any, or fewer words"
              + (", or --case 001 or 002 (001 is Kaing Guek Eav, alias Duch; 002 is Nuon Chea and Khieu Samphan): many judgments lack the case name."
                 if a.court == "eccc" else "."))


# ---------------------------------------------------------------------------
# One document


BLUE = re.compile(r"Trial of the Major War Criminals before the International")
GREEN = re.compile(r"Trials of War Criminals before the Nuernberg Military Tribunals")
CODE = re.compile(r"[0-9a-z]{6}(?:[0-9a-z]{2})?(?:-\d)?")


def by_code(code: str) -> dict:
    got = lt.documents({"slug": [code]}, limit=2)
    if not got["hits"]:
        raise SystemExit(f"NOT FOUND: no document {code!r} in the database. Codes come from `search`, `number` and `findings`; never guess one.")
    return got["hits"][0]


def family(num: str) -> tuple[list[dict], dict]:
    """Every document whose number is num or goes on from it."""
    got = lt.documents(phrase={"externalId.search": num}, limit=100)
    return [h for h in got["hits"] if lt.suffix(lt.number(h), num) is not None], got


_VERSION = re.compile(r"(?i)-?(?:Corr?\d*|COR|Red\d*(?:COR)?|RED\d*(?:COR)?|/RED\d*|PRV)")


def versions(num: str, hits: list[dict], lang: str) -> list[dict]:
    """The documents that are num itself or a corrected or redacted version of
    it, not replaced; the most corrected ones only."""
    own = []
    for h in hits:
        rest = lt.suffix(lt.number(h), num) or ""
        if _VERSION.sub("", rest).strip("-/") == "" and not h.get("newVersionAvailable") and (
                not lt.languages(h) or lt.LANGUAGES[lang] in lt.languages(h)):
            own.append((bool(re.search(r"(?i)cor", rest)), h))
    best = max((c for c, _ in own), default=False)
    return [h for c, h in own if c == best]


def cmd_number(a) -> None:
    num = " ".join(a.number)
    hits, got = family(num)
    if not hits:
        raise SystemExit(f"NOT FOUND: no document numbered {num!r}. The number field is reliable for the ICC, the STL, the KSC and newer entries of the SCSL. "
                         "For the ICTY, the ICTR and the ECCC, use `search --court ... --case ...`.")
    print(f"{len(hits)} documents with this number:")
    for h in sorted(hits, key=lambda h: (lt.number(h), lt.languages(h))):
        print(line(h))
    print("[note] Separate opinions can be here as annexes, or only inside the judgment's PDF: `get` lists its parts.")
    if got["total"] > len(got["hits"]):
        print(f"[WARNING] INCOMPLETE LIST: only the first {len(got['hits'])} of {got['total']} matches were looked through. Give a longer number.")


def find_document(target: str, lang: str) -> dict:
    target = target.strip()
    if m := re.search(r"legal-tools\.org/(?:en/)?doc/([0-9a-z-]+)", target):
        return by_code(m.group(1))
    if CODE.fullmatch(target):
        return by_code(target)
    if not re.search(r"\d", target):
        raise SystemExit(f"{target!r} is not a document. Give a code from `search` (such as 0c5307), a document number, or a link.")
    hits, _ = family(target)
    if not hits:
        raise SystemExit(f"NOT FOUND: no document numbered {target!r}. Look for it with `search --court ... --case ...`. Do not fill the gap from memory.")
    own = versions(target, hits, lang)
    if len(own) != 1:
        raise SystemExit(f"{'SEVERAL DOCUMENTS' if own else 'NO CURRENT VERSION in this language'} for {target}: choose one, and read it by its code.\n"
                         + "\n".join(line(h) for h in own or hits))
    if lt.fold(lt.number(own[0])) != lt.fold(target):
        print(f"VERSION: you asked for {target}; this is {lt.number(own[0])}, the corrected or public version. Say so when you cite it.")
    return own[0]


def broken(text: str) -> bool:
    """Whether the machine reading split many words ("The Trial C hambe r")."""
    words = re.findall(r"[^\W\d_]+", text[:400_000])
    return len(words) > 300 and sum(len(w) == 1 and w not in "aAIoOyàÀ" for w in words) > 0.065 * len(words)


_MONTHS = "January February March April May June July August September October November December".split()
_DATE = re.compile(rf"\b(\d{{1,2}}) ({'|'.join(_MONTHS)}),? (\d{{4}})\b|(?<![\d/.-])(\d{{1,2}})[-/](\d{{1,2}})[-/](\d{{4}})(?![\d/-])", re.I)


def show_dates(hit: dict, text: str) -> None:
    """The dates on the first page, when they are not just the one in the
    database: that can be wrong (4c16e9: 2010 for 2011), and is the original's
    for a corrected or redacted version."""
    seen: dict[str, str] = {}
    page = text.split("\f")[0]
    for m in _DATE.finditer(page):
        d, mon, y = (int(m[1]), [x.lower() for x in _MONTHS].index(m[2].lower()) + 1, m[3]) if m[1] else (int(m[4]), int(m[5]), m[6])
        if not (1 <= mon <= 12 and 1 <= d <= 31):
            continue
        label = re.search(r"(?i)\bdate ([a-z][a-z ]{2,40}):\s*(?:[\d:]+\s+)?$", page[:m.start()])  # the Kosovo court's "Date corrected version:"
        key = f"{y}-{mon:02}-{d:02}"
        if label or key not in seen:
            seen[key] = f" ({' '.join(label[1].split())})" if label else " (stamped or in figures)" if m[4] else ""
    if not seen or list(seen) == [lt.day(hit)]:
        return
    # Earlier dates alone are no sign of an error: a judgment tells of what went before (Nuremberg: the Charter, the indictment).
    if lt.day(hit) not in seen and max(seen) < lt.day(hit):
        return
    print("Dates on the first page: " + "; ".join(k + v for k, v in list(seen.items())[:8])
          + ("." if lt.day(hit) in seen else f". CHECK THE DATE: the database says {lt.day(hit)}, which is not among them."))


def opinions(text: str) -> None:
    """Whose text the other numbered parts of the document are."""
    out = []
    for i, run in enumerate(pt.parts(text), 1):
        at = run[0][1]
        page = text.rfind("\f", 0, max(text.rfind("\f", 0, at), 0)) + 1  # from the top of the page before
        heads = re.findall(r"(?im)^[^\S\n]*((?:[A-Z]{1,5}\. ?)?(?:joint |partly |partially |concurring |separate |dissenting |individual |and )*(?:opinion|declaration)s? (?:of|by)\b[^\n]*(?:\n[^\n]*judge[^\n]*)?)",
                           text[max(page, at - 4000):at])
        if i > 1 and heads:
            out.append(f"  part {i}: {' '.join(heads[-1].split())[:160]}")
    if out:
        print("Headings above these parts:\n" + "\n".join(out))


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    global _pages
    hit, a.code = None, ""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
    else:
        target = a.target.pop(0) if a.target else ""
        if target.startswith(PDFS) and target.lower().endswith(".pdf"):
            name, url = "cld-" + target.rsplit("/", 1)[1][:-4], target
            print(f"From the tribunals' own site: {reader.link(url)}")
        elif re.match(r"https?://(?!(?:www\.)?legal-tools\.org/)", target):
            raise SystemExit("Only documents from legal-tools.org, cld.irmct.org and unictr.irmct.org are read here. The record site ucr.irmct.org "
                             "needs a login: look the document up with `search`, or give the user the link.")
        else:
            hit = find_document(target, a.lang)
            name, url = hit["slug"], lt.purl(hit["slug"]) + "pdf/"
            a.code = hit["slug"]
            print(line(hit, listed=False))
            print(f"Cite with its permanent link: {lt.purl(hit['slug'])}")
        try:
            got = lt.paced(reader.fetch, name, url) if hit else reader.fetch(name, url)
        except SystemExit as e:
            if not re.match(r"HTTP 5|Could not reach", str(e)):
                raise
            raise SystemExit(f"THE SITE DID NOT ANSWER ({e}). The document may well be there: try again in some minutes, or give the user the link.")
        if not got:
            raise SystemExit(f"COULD NOT READ: the site gave no PDF for this entry. Give the user the link: {url}")
        a.pdf, text = got
        a.text_file = reader.text_file(a.pdf)
    if hit and hit.get("newVersionAvailable"):
        print("REPLACED: the database has a newer version of this document. A correction can turn a sentence round (ICC-02/05-01/09-397, note 264). "
              f"Find it before you quote: number \"{re.sub(r'(?i)-(corr|red).*', '', lt.number(hit)) or '...'}\"")
    if hit and (re.search(r"(?i)\bpart \d+$", str(hit.get("title")).strip()) or "#" in str(hit.get("externalId"))):
        print("ONE PART of a longer document. The case's list can have it whole (more pages): look before you read part by part.")
    there = text.count("\f")
    if hit and str(hit.get("numberOfPages") or "").isdigit() and there and not 0.8 < int(hit["numberOfPages"]) / there < 1.25:
        print(f"PAGE COUNT: the database says {hit['numberOfPages']} pages, but this PDF has {there}.")
    _pages = PAGES_FROM.get(hit["slug"], []) if hit else []
    if _pages:
        print("The printed page numbers are not in the text. Those given here follow from the page images: `page ... --printed` finds them.")
    a.unnumbered = bool(_pages) or bool(hit and re.match(f"{GREEN.pattern}|{BLUE.pattern}", str(hit.get("title"))))
    if hit and not _pages and BLUE.match(str(hit.get("title"))):
        print("NO PRINTED PAGE NUMBERS: they are not in this volume's text, and nobody has checked them. The PDF's page number is another one: read "
              "the printed one off the page image before you cite.")
        if a.cmd == "page" and a.printed:
            raise SystemExit("--printed cannot be used here. Find the page with `grep`, or guess (the printed number is a few lower than the PDF's) and look.")
    if a.unnumbered and a.cmd == "para":
        raise SystemExit("NO PARAGRAPH NUMBERS in this document: numbers in it belong to lists and quoted papers. Use `grep` and `page`, and cite the printed page.")
    a.transcript = [(m.start(), m.group(1)) for m in re.finditer(r"\{(\d{2},\d{3})\}", text)]
    if len(a.transcript) > 50:
        print(f"Numbers in braces, {{{a.transcript[0][1]}}} to {{{a.transcript[-1][1]}}}, are the pages of the official transcript, which is how this judgment is cited.")
        a.where = [(p, f"transcript p. {n}") for p, n in a.transcript]
    a.broken = broken(text)
    reader.warn_scan(a.pdf, text, False)
    a.ocr = not pt.is_scan(text) and pt.is_ocr(a.pdf, text)
    if a.ocr:
        print("SCANNED PAGES: the text is machine-read and can have errors, and whole lines can be missing: a `grep` without hits proves "
              "nothing. Check a quotation against the page image "
              f"(pdftoppm -r 110 -png -f N -l N {a.pdf}).")
    if hit:
        show_dates(hit, text)
    if a.code == "" and not a.file and pt.is_scan(text):
        print("Another copy can have text: look for the case with `search --court ... --case ...`.")
    if not pt.is_scan(text) and len(re.findall(r"[a-z][}{|~]|\^[a-z]|[a-z]}'", re.sub(r"\{[\d,]+\}", "", text))) > 5 and not a.ocr:
        print("WRONG LETTERS: this PDF lacks the font for some letters, on the page image too: ^ stands for Č, ~ for č, } for ć, { for š, ` for ž, | for đ "
              "(\"^elebi}i\" is Čelebići). ? and g around a word can be square brackets (\"?woreg\" is \"[wore]\"). Correct them when you quote, and say so.")
    if len(re.findall("[\u2015\u2016]", text)) > 5:
        print("WRONG QUOTATION MARKS: \u2015 and \u2016 in this text are quotation marks on the page.")
    if warning := notes.twice(text):
        print(warning)
    if a.broken:
        print("BROKEN WORDS: the machine reading has put spaces inside words and numbers. `grep` looks past them; quote only from the page image.")
        text = re.sub(r"(?m)^(\d) (\d{3}\.)", r"\1\2", text)  # "2 189. The": so that `para` finds the number
    return text


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if len(a.transcript) > 50 or a.unnumbered:
        print("No numbered paragraphs: read it with `grep` and `page`, and cite the page.")
    else:
        print(pt.numbering(text))
        opinions(text)
        if not pt.parts(text) and text.count("\f") < 3:
            print("A short document: read it whole with `page`.")


def cmd_page(a) -> None:
    if not a.printed:
        reader.cmd_page(a)
        return
    spec = a.target.pop()
    text = open_doc(a)
    transcript = re.fullmatch(r"(\d{2}),?(\d{3})(?:\s*[-\u2013]\s*(\d{2}),?(\d{3}))?", spec) if a.transcript else None
    if transcript:  # Tokyo's {49,769}
        g = transcript.groups()
        lo, hi = int(g[0] + g[1]), int((g[2] or g[0]) + (g[3] or g[1]))
        marks = {int(n.replace(",", "")): i for i, (_, n) in enumerate(a.transcript)}
        for n in range(lo, min(hi, lo + 19) + 1):
            if n not in marks:
                print(f"\n[transcript p. {n:,} is not marked in this document]")
                continue
            i = marks[n]
            start, end = a.transcript[i][0], a.transcript[i + 1][0] if i + 1 < len(a.transcript) else len(text)
            first, last = (text.count("\f", 0, p) + 1 for p in (start, max(start, end - 1)))
            print(f"\n[transcript p. {n:,}, PDF page {first}{f' to {last}' if last > first else ''}]\n{pt.show_pages(text[start:end].strip(), first)}")
        return
    # One by one: a page can be misplaced, missing or scanned twice.
    printed, pages = pt.printed_pages(text), text.split("\f")
    guessed = {} if _pages else reader.between(printed)
    known: dict[int, int] = {}
    for i in [*sorted(guessed, reverse=True)]:
        known[guessed[i]] = i
    for i in range(len(printed) - 1, -1, -1):
        if printed[i]:
            known[printed[i]] = i
    if not known:
        raise SystemExit("No printed page numbers were recognised in this document. Ask by the PDF's own page number, without --printed, and read the number off the page image.")
    wanted = [n for lo, hi in pt.ranges(spec) for n in range(lo, hi + 1)]
    for n in wanted[:20]:
        if n in known:
            i = known[n]
            print(f"\n[PDF page {i + 1}, printed page {n}{': its number was not read, but the pages around it give this' if i in guessed else ''}]\n{pages[i].strip()}")
        else:
            around = [f"PDF page {known[m] + 1} is p. {m}" for m in (max((k for k in known if k < n), default=None), min((k for k in known if k > n), default=None)) if m is not None]
            print(f"\n[printed page {n} is not in this scan" + ("" if _pages else ", or its number was not read") + f": {', '.join(around)}]")
    if len(wanted) > 20:
        print(f"\n[STOPPED before printed page {wanted[20]}, at most 20 at a time]")


NAME_INDEX = "96735f"  # Trial of the Major War Criminals, vol. XXIV; the names stand on PDF pages 297-767


# The Nuremberg judgment's parts on each defendant, by the printed page where they begin. Read off the headings, 2026-12-28.
DEFENDANTS = [(279, "GORING", "Göring"), (282, "HESS", "Hess"), (285, "VONRIBBENTROP", "Von Ribbentrop"), (288, "KEITEL", "Keitel"), (291, "KALTENBRUNNER", "Kaltenbrunner"),
              (293, "ROSENBERG", "Rosenberg"), (296, "FRANK", "Frank"), (298, "FRICK", "Frick"), (301, "STREICHER", "Streicher"), (304, "FUNK", "Funk"),
              (307, "SCHACHT", "Schacht"), (310, "DONITZ", "Dönitz"), (315, "RAEDER", "Raeder"), (317, "VONSCHIRACH", "Von Schirach"), (320, "SAUCKEL", "Sauckel"),
              (322, "JODL", "Jodl"), (325, "VONPAPEN", "Von Papen"), (327, "SEYSSINQUART", "Seyss-Inquart"), (330, "SPEER", "Speer"), (333, "VONNEURATH", "Von Neurath"),
              (336, "FRITZSCHE", "Fritzsche"), (338, "BORMANN", "Bormann"), (342, "DISSENTINGOPINION", "the Soviet member's dissent")]


def defendants(text: str) -> list[tuple[int, str]]:
    """[(position, whom the judgment is about from there)]. Two pages are scanned twice, so the names can go back once."""
    now, out, at = "general part of the judgment", [], 0
    for page, n in zip(text.split("\f"), pt.printed_pages(text)):
        if n and n >= DEFENDANTS[0][0]:
            now = next((f"on {x}" for p, _, x in reversed(DEFENDANTS) if p < n), now)
        out.append((at, now))  # one for every page, so that `grep` shows them all
        if n and (new := next(((h, x) for p, h, x in DEFENDANTS if p == n), None)):
            best, pos, off = 0.0, 0, 0
            for ln in page.split("\n"):
                like = difflib.SequenceMatcher(None, re.sub(r"\W", "", lt.fold(ln)).upper(), new[0]).ratio() if 3 <= len(ln.strip()) <= 30 else 0.0
                if like > best:
                    best, pos = like, off
                off += len(ln) + 1
            now = f"on {new[1]}"
            out.append((at + (pos if best > 0.6 else 0), now))
        at += len(page) + 1
    return out


_ENTRY = re.compile(r"[^\w\n]*((?:[A-Z][a-z]{0,2})?[^\Wa-z\d_][^a-z\n,(.\d]{2,}?)\s*(?:[,(]|\.(?!\s*\.))")


def _letters(name: str) -> str:
    """A name as the index sorts it: GOERING, HOESS. Umlauts are written out there."""
    name = name.casefold().replace("ö", "oe").replace("ä", "ae").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[\W\d_]", "", lt.fold(name)).upper()


def index_entries(text: str) -> list[tuple[int, str, str]]:
    """[(page index, the name as sorted, the whole entry)]. An entry opens a line with a name in capitals and a comma, bracket or full
    stop. A name can run on ("LAHOUSEN, ERWIN, MAJOR GEN- / ERAL (Assistant ..."), so the line after a name and one after a
    hyphen open none. The names are fitted to the alphabet all at once, the longest row that is in order: some are misread, and
    one of them must not throw off those that follow. A name outside the row still ends the entry before it, when it has
    the letter of its place, so that a misread witness (PAWEUS) is not taken for the person above."""
    lines = [(i, x) for i, page in enumerate(text.split("\f")[:767]) if i >= 296 for x in page.split("\n") if x.strip()]
    heads: list[tuple[int, str]] = []
    for k, (_, x) in enumerate(lines):
        m = _ENTRY.match(x)
        name = _letters(m.group(1)) if m else ""
        if len(name) < 3 or k and re.search(r"[-\u00ad]\s*$", lines[k - 1][1]) or heads and heads[-1][0] == k - 1:
            continue
        heads.append((k, name))
    # longest non-decreasing row (patience sorting)
    tops: list[str] = []
    last: list[int] = []
    back: list[int] = []
    for h, (_, name) in enumerate(heads):
        at = bisect.bisect_right(tops, name)
        tops[at:at + 1], last[at:at + 1] = [name], [h]
        back.append(last[at - 1] if at else -1)
    row, h = set(), last[-1] if last else -1
    while h >= 0:
        row.add(h)
        h = back[h]
    kept, letter = [], ""
    for h, (k, name) in enumerate(heads):
        if h in row:
            letter = name[0]
        if h in row or letter and abs(ord(name[0]) - ord(letter)) <= 1:  # columns are mixed where the letter changes
            kept.append((k, name))
    return [(lines[k][0], name, " ".join(" ".join(x for _, x in lines[k:kept[j + 1][0] if j + 1 < len(kept) else len(lines)]).split()))
            for j, (k, name) in enumerate(kept)]


ACCUSED = dict(x.split(":") for x in ("GOERING:HERMANN HESS:RUDOLF RIBBENTROP:JOACHIM KEITEL:WILHELM KALTENBRUNNER:ERNST ROSENBERG:ALFRED FRANK:HANS FRICK:WILHELM "
               "STREICHER:JULIUS FUNK:WALTER SCHACHT:HJALMAR DOENITZ:KARL RAEDER:ERICH SCHIRACH:BALDUR SAUCKEL:FRITZ JODL:ALFRED PAPEN:FRANZ SEYSSINQUART:ART "
               "SPEER:ALBERT NEURATH:CONSTANTIN FRITZSCHE:HANS BORMANN:MARTIN").split())


def verdict(entry: str) -> tuple[str, int]:
    """(what the entry says about testimony, where in it). Never "no": the scan loses lines, and the index has several wordings."""
    flat = [(c.lower(), i) for i, c in enumerate(entry) if c.isalnum()]
    letters = "".join(c for c, _ in flat)
    surname = _letters(re.split(r"[,(.]", entry, maxsplit=1)[0]).removeprefix("VON")
    accused = surname in ACCUSED and ACCUSED[surname] in _letters(entry[:60])
    if not accused and (m := re.search(r"testimonyofwitness(?!es)", letters)):
        return 'WITNESS: the entry has "Testimony of witness"', flat[m.start()][1]
    if accused:
        m = re.search(r"orevofdefendant|(?:cross)?exby(?:counsel|the)", letters)
        return ('ONE OF THE ACCUSED: the index does not call them witnesses. Their own evidence is under "Or. ev. of defendant and witnesses" and "Ex. by counsel for ...": '
                "read it on the page image, with the pages that follow", flat[m.start()][1] if m else 0)
    if m := re.search(r"(?:cross|re)?ex(?:amination)?by(?:the)?(?:counsel|us|sov|brit|fren|pros|trib|pres)", letters):
        return 'PROBABLY A WITNESS: the entry has "Ex. by ..." (lawyers\' entries can have it too)', flat[m.start()][1]
    if m := re.search(r"(?<!as)(?:pros|def)witness|(?<!as)witnessonbehalf", letters):
        return 'PROBABLY A WITNESS: the entry calls the person one', flat[m.start()][1]
    return ("NOT CLEAR: nothing about testimony was read in the entry. This is NOT a no: look at the page image. \"or. ev.\" with page numbers alone is what others said "
            "about the person", 0)


def witness(text: str, words: list[str]) -> None:
    """The entries of a name in the index of names. Other hits are mentions."""
    name, printed, entries = _letters("".join(words[:1])), pt.printed_pages(text), index_entries(text)
    names = {name, _letters(lt.fold("".join(words[:1])))}
    found = [e for e in entries if e[1] in names] or [e for e in entries if len(name) > 4 and e[1].startswith(name)]
    print(f"\nEntries for {' '.join(words[:1])} in the index of names (they are in capitals; the references are volume and page):")
    for i, _, entry in found[:6]:
        says, at = verdict(entry)
        show = entry[:300] + (" ..." if len(entry) > 300 else "") + (f" [...] {entry[at:at + 400]} ..." if at > 300 else "")
        print(f"  - printed page {printed[i]}: {show}\n    => {says}")
    # Where the name belongs: the place with the fewest names on the wrong side, since some are misread.
    after = sum(n <= name for _, n, _ in entries)
    least, near, before = after, None, 0
    for i, n, _ in entries:
        after -= n <= name
        before += n > name
        if before + after < least:
            least, near = before + after, i
    if not found:
        print("  none recognised. DO NOT ANSWER NO: the scan misreads names (Paulus stands as PAWEUS). The names are in alphabetical order: look at the page where it should stand"
              + (f", about printed page {printed[near]}: page {NAME_INDEX} {printed[near]}-{printed[near] + 1} --printed" if near is not None and printed[near] else "") + ".")
    print("Before you answer yes or no, look at the image of that page (pdftoppm, PDF page = printed page + 6).\nOther places with the word:")


def grep_volume(a, text: str, words: list[str], spans: list) -> None:
    """The phrase in the judgments first, then in the rest of the volume: most of
    it is indictments, evidence and pleadings, which are not the tribunal's words."""
    global _fixed
    _fixed = pt.printed_pages(text)
    blank = lambda s: re.sub(r"[^\f\n]", " ", s)  # noqa: E731
    pages, rest = text.split("\f"), set()
    try:
        for n in sorted({n for n, _ in spans}):
            own = {i for m, (lo, hi) in spans if m == n for i in range(lo - 1, hi)}
            rest |= own
            print(f"\n== IN THE JUDGMENT, Case {n} (separate opinions included: see whose words they are)")
            reader.grep_in("\f".join(p if i in own else blank(p) for i, p in enumerate(pages)), words, a.limit)
        for (lo, hi), what, _ in RULINGS.get(a.code, []):
            own = set(range(lo - 1, hi))
            rest |= own
            print(f"\n== ALSO OF THE TRIBUNAL, outside the judgment: {what}")
            reader.grep_in("\f".join(p if i in own else blank(p) for i, p in enumerate(pages)), words, a.limit)
        print("\n== ELSEWHERE IN THE VOLUME, not the judgment: indictments, evidence, the parties' statements and other papers. An order of the tribunal can stand "
              "here too: look at the heading before you say whose words it is.")
        reader.grep_in("\f".join(blank(p) if i in rest else p for i, p in enumerate(pages)), words, a.limit if a.limit != 12 else 5)
    finally:
        _fixed = []


def cmd_para(a) -> None:
    spec = a.target.pop()
    text = open_doc(a)
    if re.fullmatch(r"\d+(\.\d+)+", spec):
        print("\n" + pt.dotted_text(text, spec))
        return
    for i, (lo, hi) in enumerate(pt.ranges(spec)):
        out = pt.para_text(text, lo, hi, part=a.part, note=not i, tidy=True).replace(f"there is no para. {lo} in the text", f"para. {lo} was not recognised: read the last pages")
        if notes.both_languages(out):
            print("\n" + notes.MIXED)
        if len(out) > reader.MOST:
            out = out[:reader.MOST].rsplit("\n", 1)[0] + "\n[CUT HERE: ask for fewer paragraphs at a time, or go on with `page`.]"
        print("\n" + out)


def cmd_grep(a) -> None:
    words = a.target if a.file else a.target[1:]
    words = re.sub(r'["\u201c\u201d\u201e\u00ab\u00bb]', " ", " ".join(words)).split()  # a phrase needs no marks here, and is not found with them
    if not words:
        raise SystemExit("Give the document and the words to look for.")
    a.target = a.target[:1]
    text = open_doc(a)
    if a.code == NAME_INDEX:
        witness(text, words)
    if spans := [(n, s) for n, _, _, _, code, _, ss in TRIALS if code == a.code for s in ss]:
        grep_volume(a, text, words, spans)
        return
    if a.code in ("f21343", "388b07"):
        a.where = defendants(text)
    if not a.broken and getattr(a, "where", None):
        reader.grep_in(text, words, a.limit, a.where)
        return
    if not a.broken:
        n, found = pt.excerpts(text, " ".join(words), 10 ** 6, heads=True, notes=True)
        shown, _ = pt.spread(found, a.limit)
        print(f"\n{pt.times(n)} of {' '.join(words)!r}, in {len(found)} places" + (f"; {len(shown)} shown (--limit N shows more):" if len(found) > len(shown) else ":"))
        for x in shown:
            print("  - " + (x.replace("[under: ", "[last heading that could be read: ", 1) if a.ocr else x))
        if not shown:
            reader.note("only this form of the words was looked for: try another form, or one word of it.")
        return
    phrase = re.sub(r"\W", "", lt.fold(" ".join(words)))
    if len(phrase) < 4:
        raise SystemExit("Give a longer phrase: this text has broken words, so it is searched without its spaces.")
    at = [i for i, c in enumerate(text) if c.isalnum()]
    flat = "".join(lt.fold(text[i])[:1] or " " for i in at)
    hits = [m.start() for m in re.finditer(re.escape(phrase), flat)]
    print(f"\n{pt.times(len(hits))}, looking past the broken words" + (f"; the first {a.limit} (--limit N):" if len(hits) > a.limit else ":"))
    printed = pt.printed_pages(text)
    for h in hits[:a.limit]:
        cut = re.sub(r"\s+", " ", text[at[max(h - 80, 0)]:at[min(h + len(phrase) + 80, len(at) - 1)]])
        n = text.count("\f", 0, at[h])
        print(f"  - PDF page {n + 1}{f', printed page {printed[n]}' if printed[n] else ''}: ...{cut}...")


# ---------------------------------------------------------------------------
# findings: the two case law databases


def text_of(markup: str) -> str:
    """An extract's HTML as text, with its emphasis (CLAUDE.md, "Source text")."""
    s = mark_superscripts(mark_emphasis(clean_controls(re.sub(r"\s+", " ", markup))))
    s = re.sub(r"(?i)<br ?/?>|</(?:p|li|div|tr)>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r'(?s)<span class="toggle-footnotes">.*?</a>\s*</span>', "", s))).replace("\u00a0", " ").replace("\u202f", " ")
    s = "\n".join(x.strip() for x in finish(s).split("\n"))
    return re.sub(r"\n{2,}", "\n", s).strip()


def cut(text: str, words: list[str], full: bool, most: int = 1200) -> str:
    if full or len(text) <= most:
        return text
    at = next((i for w in words if (i := lt.fold(text).find(lt.fold(w))) >= 0), 0)
    a = max(0, min(at - most // 3, len(text) - most))
    return ("[...] " if a else "") + text[a:a + most].strip() + f" [... cut, {len(text)} characters in all: --full]"


def icc_findings(a) -> None:
    term, start = lt.words_query(a.words), (a.page - 1) * a.limit
    got = lt.ask("clddocs", {"from": start, "limit": a.limit, "where": {"deleted": False}}, term)
    print(f"{got['total']} findings in the ICC Case Law Database for: {term}")
    for h in got["hits"]:
        print(f"\n{h.get('Document Number')} | {' '.join(str(h.get('Title') or '').split())}"
              f" | para. {re.sub(r'\b0+(?=\d)', '', str(h.get('Para(s)_') or 'not given'))}")
        print("Keywords: " + "; ".join(sorted({k.strip() for x in h.get("Keyword") or [] for k in str(x).split(";") if re.search(r"\w", k) and not re.match(r"\s*-ID", k)})))
        print(cut(text_of(str(h.get("legalFinding") or "")) or str(h.get("legalFindingText") or ""), a.words, a.full))
    ends(got["total"], start, len(got["hits"]), got["left_out"])
    if len(a.words) > 1:
        print("[note] Findings with ANY of the words, the best first. Put a phrase in quotation marks.")


_ROW = re.compile(r'(?s)<ul class="extract-notions">(.*?)</ul>.*?<span class="extract-info">(.*?)</span>.*?<td class="cell cell-tree">(.*?)</td>'
                  r'.*?<div class="highlight-area">(.*?)</div>\s*(?:<a class=.action|</td>)')


def tribunal_findings(a) -> None:
    code = {"icty": "1", "ictr": "2", "irmct": "3"}[a.court]
    start = (a.page - 1) * 20
    words = " ".join(re.sub(r'["\u201c\u201d\u00ab\u00bb]', " ", " ".join(a.words)).split())  # quotation marks give it nearly nothing
    query = {"keyword": words, "tribunal": code}

    def ask(start: int) -> tuple[int, list]:
        page = reader.page(f"{CLD}advanced-search/?{urllib.parse.urlencode(query | ({'p': str(start)} if start else {}))}") or ""
        m = re.search(r"Showing (\d+) result", page)
        if m:
            return int(m.group(1)), _ROW.findall(page[m.end():])
        if re.search(r"(?i)no results|0 results|nothing found", page):
            return 0, []
        raise SystemExit(f"COULD NOT CHECK: cld.irmct.org did not answer as expected, which does not mean that there is nothing. Give the user {CLD}")
    total, rows = ask(0)
    if not total:
        print(f"No findings for {words!r} in the case law database of the {COURTS[a.court][0]}. It covers the Appeals Chamber only.")
        return
    whole = total <= 100  # then all are fetched, to give the best first; else the site's own pages
    if whole:
        for more in range(20, total, 20):
            rows += ask(more)[1]
    elif start:
        rows = ask(start)[1]
    lacking = max(0, (total if whole else min(20, total - start)) - len(rows))
    together = lt.fold(words)

    def rank(row) -> int:  # the words as a topic, then together in the text, then apart
        return 0 if together in lt.fold(" ".join(text_of(row[0]).split())) else 1 if together in " ".join(lt.fold(text_of(row[3])).split()) else 2
    rows.sort(key=rank)
    close = sum(rank(r) < 2 for r in rows)
    if whole:
        rows, close = rows[start:start + 20], max(0, close - start)
    print(f"{total} extracts from decisions of the Appeals Chamber, {COURTS[a.court][0]}, with all the words, in any order: {words}"
          + ("\nThose with the words together came on the pages before; these can be about something else." if whole and start and not close and " " in words else
             f"\nFirst the {close} {'' if whole else 'on this page '}with the words together, as a topic or in the text; the rest can be about something else." if " " in words else ""))
    for notions, filing, case, extract in rows:
        link = re.search(r'href="([^"]+)"', filing)
        print(f"\n{text_of(case).replace(chr(10), ' ')} | {text_of(filing)}\nTopics: {' '.join(text_of(notions).split())}")
        print(cut(text_of(extract), a.words, a.full))
        if link:
            print(f"PDF: {reader.link(urllib.parse.urljoin(CLD, html.unescape(link.group(1)).strip()))}")
    ends(total, start, len(rows), lacking)


def ends(total: int, start: int, shown: int, missing: int) -> None:
    if missing:
        print(f"\n[WARNING] INCOMPLETE: {missing} entries on this page could not be read.")
    if start + shown + missing < total:
        print(f"\n[note] {start + 1}-{start + shown + missing} of {total}: go on with --page N.")


def cmd_findings(a) -> None:
    (icc_findings if a.court == "icc" else tribunal_findings)(a)
    if a.court != "icc":
        print(f"[note] A PDF link that leads to ucr.irmct.org or to a scan without text cannot be read: find the same decision with `search --court {a.court} --case <number>`. "
              "The leading case is often only cited in these extracts: look at their footnotes, and at the next pages.")
    print("[note] Extracts chosen and shortened by the database's editors. Read the paragraph in the document itself before you quote it.")


# ---------------------------------------------------------------------------


def positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("give 1 or more")
    return n


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="icl.py", description="International criminal courts and tribunals")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="documents of one court, by words, case, title, date")
    s.add_argument("words", nargs="*", help='full text; "a phrase" in quotation marks')
    s.add_argument("--court", required=True, choices=COURTS)
    s.add_argument("--case", help="an accused's name, or the case number (IT-94-1)")
    s.add_argument("--title", help="words that stand together in the title")
    s.add_argument("--type", action="append", choices=[*lt.TYPES, "any"], help="default: judgments and decisions; all for nuremberg, nmt and tokyo")
    s.add_argument("--since", type=day, help="a year or YYYY-MM-DD")
    s.add_argument("--until", type=lambda x: day(x, True))
    s.add_argument("--lang", choices=[*lt.LANGUAGES, "any"], default="en")
    s.add_argument("--sort", choices=("relevance", "newest", "oldest"))
    s.add_argument("--limit", type=positive, default=20)
    s.add_argument("--page", type=positive, default=1)
    s.set_defaults(run=cmd_search)
    n = sub.add_parser("number", help="every version, annex and translation under one document number")
    n.add_argument("number", nargs="+")
    n.set_defaults(run=cmd_number)
    f = sub.add_parser("findings", help="what the courts have held on a topic, with paragraphs")
    f.add_argument("words", nargs="+")
    f.add_argument("--court", required=True, choices=("icc", "icty", "ictr", "irmct"))
    f.add_argument("--full", action="store_true", help="whole extracts")
    f.add_argument("--limit", type=positive, default=10, help="for icc; the tribunals' database gives 20")
    f.add_argument("--page", type=positive, default=1)
    f.set_defaults(run=cmd_findings)
    languages = tuple(lt.LANGUAGES)
    g = sub.add_parser("get", help="fetch a document by code, number or link")
    g.add_argument("target", nargs="*")
    reader.document_options(g, languages)
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, languages, cmd_grep)
    sub.choices["page"].set_defaults(run=cmd_page)
    sub.choices["para"].set_defaults(run=cmd_para)
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    if a.cmd == "search" and a.limit > 100:
        raise SystemExit("At most 100 at a time: go on with --page.")
    a.run(a)


reader.configure("icl", VERSION, open_doc)

if __name__ == "__main__":
    main()
