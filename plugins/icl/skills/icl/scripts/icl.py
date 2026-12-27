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
import html
import re
import sys
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import legal_tools as lt  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
from source_text import clean_controls, finish, mark_emphasis, mark_superscripts  # noqa: E402

VERSION = "0.2.0"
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
# Tribunals" (TWC, the "Green Series"): number, names, year, volume, its code, the judgment's printed pages and
# its PDF pages, separate opinions included. Found in the volumes and checked against them, 2026-12-28 (docs/icl.md).
TRIALS = [
    (1, "Medical Case, Karl Brandt", 1947, "II", "595f3c", "171-300", [(176, 305)]),
    (2, "Milch Case, Erhard Milch", 1947, "II", "595f3c", "773-878", [(782, 887)]),
    (3, "Justice Case, Josef Altstoetter", 1947, "III", "a7608a", "954-1201", [(985, 1232)]),
    (4, "Pohl Case, WVHA, Oswald Pohl", 1947, "V", "5h31fl", "958-1163, supplemental judgment of 1948 1168-1253", [(968, 1173), (1178, 1263)]),
    (5, "Flick Case, Friedrich Flick", 1947, "VI", "ukgl0s", "1187-1223", [(1222, 1258)]),
    (6, "I.G. Farben Case, Carl Krauch", 1948, "VIII", "mt81kt", "1081-1325", [(1090, 1334)]),
    (7, "Hostage Case, Hostages, Wilhelm List", 1948, "XI", "5vfac7", "1230-1319", [(1240, 1329)]),
    (8, "RuSHA Case, Ulrich Greifelt", 1948, "V", "5h31fl", "88-169", [(94, 175)]),
    (9, "Einsatzgruppen Case, Otto Ohlendorf", 1948, "IV", "0e7313", "411-589", [(436, 614)]),
    (10, "Krupp Case, Alfried Krupp", 1948, "IX", "kde38j", "1327-1484", [(1338, 1495)]),
    (11, "Ministries Case, Ernst von Weizsaecker", 1949, "XIV", "sccj9d", "308-942", [(313, 947)]),
    (12, "High Command Case, Wilhelm von Leeb", 1948, "XI", "5vfac7", "462-697", [(468, 703)]),
]

# Scans whose printed page numbers are not in their text: from this PDF page on, printed page = PDF page + the
# number. Read off page images: f21343 at 1, 53, 120, 199; a7608a at eight places from 20 to 1260; 595f3c at
# some 30, among them 362 (357) and 368 (359), with four pages of photographs between.
PAGES_FROM = {"f21343": [(1, 170)], "a7608a": [(1, -31)], "595f3c": [(1, -5), (364, None), (368, -9)]}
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


def show(got: dict, start: int = 0) -> None:
    for h in got["hits"]:
        print(line(h))
    if got["left_out"]:
        print(f"[WARNING] The site counted {got['left_out']} more on this page than it gave. INCOMPLETE LIST: do not say that something is missing.")
    end = start + len(got["hits"])
    if end < got["total"]:
        print(f"[note] {start + 1}-{end} of {got['total']}. Narrow the search, or go on with --page.")


# ---------------------------------------------------------------------------
# search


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
    for n, name, year, volume, code, pages, _ in rows:
        print(f"[{code}] Case {n}, {name}, {year} | TWC vol. {volume}, judgment with separate opinions pp. {pages} | page {code} {pages.split('-')[0]} --printed")


def cmd_search(a) -> None:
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
    print(f"{got['total']} documents, {COURTS[a.court][0]}" + (f", full text: {term}" if term else "") + (f", title: {a.title}" if a.title else "")
          + f" | types: {', '.join(types) if types and 'any' not in types else 'all'} | language: {a.lang}")
    show(got, start)
    if term:
        if len(term.split('" ')) > 1 or (" " in term and not term.startswith('"')):
            print("[note] The site finds documents with ANY of the words, the best matches first. For words that must stand together, put them in "
                  "quotation marks; for documents with all of them, search for the rarest and use `grep` in the hits.")
        print("[note] Full text: documents whose text is not searchable on the site are never found this way. An empty or thin result proves nothing: "
              "try `findings`, or the case's list without words.")
    if not got["hits"] and not got["total"]:
        print("NOTHING FOUND with these limits. Before you say so, try --type any, --lang any, or fewer words"
              + (", or --case 001 or 002 (001 is Kaing Guek Eav, alias Duch; 002 is Nuon Chea and Khieu Samphan): many judgments lack the case name."
                 if a.court == "eccc" else "."))


# ---------------------------------------------------------------------------
# One document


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
        got = lt.paced(reader.fetch, name, url) if hit else reader.fetch(name, url)
        if not got:
            raise SystemExit(f"COULD NOT READ: the site gave no PDF for this entry. Give the user the link: {url}")
        a.pdf, text = got
        a.text_file = reader.text_file(a.pdf)
    if hit and hit.get("newVersionAvailable"):
        print("REPLACED: the database has a newer version of this document. A correction can turn a sentence round (ICC-02/05-01/09-397, note 264). "
              f"Find it before you quote: number \"{re.sub(r'(?i)-(corr|red).*', '', lt.number(hit)) or '...'}\"")
    if hit and (re.search(r"(?i)\bpart \d+$", str(hit.get("title")).strip()) or "#" in str(hit.get("externalId"))):
        print("ONE PART of a longer document. The case's list can have it whole (more pages): look before you read part by part.")
    _pages = PAGES_FROM.get(hit["slug"], []) if hit else []
    if _pages:
        print("The printed page numbers are not in the text. Those given here follow from the page images: `page ... --printed` finds them.")
    a.unnumbered = bool(_pages) or bool(hit and GREEN.match(str(hit.get("title"))))
    if a.unnumbered and a.cmd == "para":
        raise SystemExit("NO PARAGRAPH NUMBERS in this document: numbers in it belong to lists and quoted papers. Use `grep` and `page`, and cite the printed page.")
    a.transcript = [(m.start(), m.group(1)) for m in re.finditer(r"\{(\d{2},\d{3})\}", text)]
    if len(a.transcript) > 50:
        print(f"Numbers in braces, {{{a.transcript[0][1]}}} to {{{a.transcript[-1][1]}}}, are the pages of the official transcript, which is how this judgment is cited.")
        a.where = [(p, f"transcript p. {n}") for p, n in a.transcript]
    a.broken = broken(text)
    reader.warn_scan(a.pdf, text, False)
    if not pt.is_scan(text) and pt.is_ocr(a.pdf, text):
        print("SCANNED PAGES: the text is machine-read and can have errors. Check a quotation against the page image "
              f"(pdftoppm -r 110 -png -f N -l N {a.pdf}).")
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
        if not pt.parts(text) and text.count("\f") < 3:
            print("A short document: read it whole with `page`.")


def cmd_page(a) -> None:
    if a.printed and re.fullmatch(r"\d{2},?\d{3}", a.target[-1]):  # a transcript page: Tokyo's {49,769}
        n = a.target.pop().replace(",", "")
        text = open_doc(a)
        marks = [p for p, _ in a.transcript]
        at = next((i for i, (_, x) in enumerate(a.transcript) if x.replace(",", "") == n), None)
        if at is None:
            raise SystemExit(f"No transcript page {n} is marked in this document.")
        start = marks[at]
        end = marks[at + 1] if at + 1 < len(marks) else len(text)
        print(f"\n[transcript p. {a.transcript[at][1]}, PDF page {text.count(chr(12), 0, start) + 1}]\n{text[start:end].strip()}")
        return
    reader.cmd_page(a)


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
        print("\n== ELSEWHERE IN THE VOLUME: indictments, evidence, the parties' statements and other papers, NOT the judgment")
        reader.grep_in("\f".join(blank(p) if i in rest else p for i, p in enumerate(pages)), words, min(a.limit, 5))
    finally:
        _fixed = []


def cmd_grep(a) -> None:
    words = a.target if a.file else a.target[1:]
    a.target = a.target[:1]
    text = open_doc(a)
    if spans := [(n, s) for n, _, _, _, code, _, ss in TRIALS if code == a.code for s in ss]:
        grep_volume(a, text, words, spans)
        return
    if not a.broken:
        reader.grep_in(text, words, a.limit, getattr(a, "where", None))
        return
    phrase = re.sub(r"\W", "", lt.fold(" ".join(words)))
    if len(phrase) < 4:
        raise SystemExit("Give a longer phrase: this text has broken words, so it is searched without its spaces.")
    at = [i for i, c in enumerate(text) if c.isalnum()]
    flat = "".join(lt.fold(text[i])[:1] or " " for i in at)
    hits = [m.start() for m in re.finditer(re.escape(phrase), flat)]
    print(f"\n{pt.times(len(hits))}, looking past the broken words" + (f"; the first {a.limit} (--limit N):" if len(hits) > a.limit else ":"))
    for h in hits[:a.limit]:
        cut = re.sub(r"\s+", " ", text[at[max(h - 80, 0)]:at[min(h + len(phrase) + 80, len(at) - 1)]])
        print(f"  - PDF page {text.count(chr(12), 0, at[h]) + 1}: ...{cut}...")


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
    words = " ".join(a.words)
    query = {"keyword": words, "tribunal": code} | ({"p": str(start)} if start else {})
    page = reader.page(f"{CLD}advanced-search/?{urllib.parse.urlencode(query)}") or ""
    m = re.search(r"Showing (\d+) result", page)
    if not m:
        if re.search(r"(?i)no results|0 results|nothing found", page):
            print(f"No findings for {words!r} in the case law database of the {COURTS[a.court][0]}. It covers the Appeals Chamber only.")
            return
        raise SystemExit(f"COULD NOT CHECK: cld.irmct.org did not answer as expected, which does not mean that there is nothing. Give the user {CLD}")
    total, rows = int(m.group(1)), _ROW.findall(page[m.end():])
    print(f"{total} extracts from decisions of the Appeals Chamber, {COURTS[a.court][0]}, with all the words, in any order: {words}")
    for notions, filing, case, extract in rows:
        link = re.search(r'href="([^"]+)"', filing)
        print(f"\n{text_of(case).replace(chr(10), ' ')} | {text_of(filing)}\nTopics: {' '.join(text_of(notions).split())}")
        print(cut(text_of(extract), a.words, a.full))
        if link:
            print(f"PDF: {reader.link(urllib.parse.urljoin(CLD, html.unescape(link.group(1)).strip()))}")
    ends(total, start, len(rows), max(0, min(20, total - start) - len(rows)))


def ends(total: int, start: int, shown: int, missing: int) -> None:
    if missing:
        print(f"\n[WARNING] INCOMPLETE: {missing} entries on this page could not be read.")
    if start + shown + missing < total:
        print(f"\n[note] {start + 1}-{start + shown + missing} of {total}: go on with --page N.")


def cmd_findings(a) -> None:
    (icc_findings if a.court == "icc" else tribunal_findings)(a)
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
