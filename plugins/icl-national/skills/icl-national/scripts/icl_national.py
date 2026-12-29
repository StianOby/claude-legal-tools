#!/usr/bin/env python3
"""icl_national.py - national and mixed national/international courts' cases on
international crimes, read live from the ICC Legal Tools Database
(legal-tools.org). Stdlib only, and `pdftotext` (poppler). For research lookups,
never crawling: ten seconds between requests, as the site's robots.txt asks, and
at most 40 documents an hour, with no option to go past either.
Measurements and decisions: docs/icl-national.md in the repo.

Cache: docs/<name>.pdf|.txt, pages/<hash>.html (a day), downloads.log
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import time
from collections import Counter
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import legal_tools as lt  # noqa: E402
import notes  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402

VERSION = "0.1.11"
KINDS = ["judicial_document", "judicial_summary"]
MOST = 100  # what the site is asked for at a time

# ---------------------------------------------------------------------------
# Countries. The database has no field for them, only `organisation`: a country in several spellings, or a court.
# The values are read live and sorted here, so that a new spelling or court is found, or told when it cannot be placed.

# Looked at first: courts whose names would else be taken for an international organisation or another country.
FIRST = [
    (r"UNMIK|Mitrovica|Kosovo(?!.*Specialist)", ["Kosovo"]),
    (r"Dili|East Timor|Timor-Leste", ["East Timor"]),
    (r"International Crimes Tribunal|Bangladesh", ["Bangladesh"]),
    (r"Extraordinary African Chambers|S[ée]n[ée]gal|Dakar", ["Senegal"]),
    (r"Iraq", ["Iraq"]),
    (r"Central African|\(RCA\)|^Chambre d'appel$", ["Central African Republic"]),
    (r"Berkeley War Crimes Studies", ["United Kingdom", "United States"]),  # the trials in Singapore, Manila and others
]
# For the skill `icl`: the twelve American trials at Nuremberg, and the international courts.
NMT_VALUES = r"Military Government for Germany|Nuernberg|US Military Tribunal"
NOT_NATIONAL = re.compile(NMT_VALUES + r"|International (?!Crimes Tribunal)|ECCC|Extraordinary Chambers|Specialist Chambers|Special Tribunal for Lebanon|Special Court (?:for|of) S[iI]erra|Residual|"
                          r"(?i:united nations?\b)|UNWCC|\(SCAP\)|European|europ[ée]enne|ECtHR|Council of Europe|Inter-American|Inter-Governmental|African Union|Union Africaine|"
                          r"African Court|American States|ECOWAS|Eurojust|Genocide Network|World Trade|Cour p[ée]nale Internationale|Human Rights Watch|Amnesty|"
                          r"Avocats Sans|Women|LIPADHOJ|Kuala Lumpur|Institute of Military Justice|^State\b|^Other$|^Judicial Body$|^Annex|^D\d+/")
ALIASES = {
    "Australia": "Australia", "Belgium": "Belgi|Brussels", "Benin": "B[ée]nin", "Bosnia and Herzegovina": "Bosni|Srpska|Brcko|^Cantonal Court|Banja Luka|Bijeljina",
    "Canada": "Canad|British Columbia", "Caribbean Court of Justice": "Carr?ibb?ean", "Chad": "Chad|Tchad", "Croatia": "Croatia|Zagreb|Osijek", "Czechia": "Czech",
    "Democratic Republic of the Congo": "Democratic Republic of the Congo", "El Salvador": "El Salvador|^Trial Chamber$", "France": "France|^Cour de Cassation$",
    "Germany": "German|Bundesgerichtshof", "Hungary": "Hungar|^Journal$", "India": r"\bIndia\b|Judicature at Madras", "Ivory Coast": "C[ôo]te d.Ivoire|Ivory",
    "Netherlands": "Netherlands|The Hague", "New Zealand": "New Zealand", "Philippines": "Phill?ippines", "Poland": "Poland|National Remembrance",
    "Serbia": "Serbia|Belgrade", "Slovakia": "Slovak", "South Africa": "South Africa", "Spain": "Spain|Madrid",
    "Switzerland": "Switz|p[ée]nal f[ée]d[ée]ral|^Bundesgericht$|^Military Tribunal$|^Trial$", "Turkey": "Turkey|T[üu]rkiye",
    "United Kingdom": "United Kingdom|England|Scotland|House of Lords|King's Bench|^Supreme Court of Judicature$",
    "United States": r"United States|\bUSA\b|^Ohio$|^Military Commission$",
}
PLAIN = """Afghanistan, Albania, Algeria, Angola, Argentina, Armenia, Austria, Azerbaijan, Bahamas, Bahrain, Barbados, Belarus, Belize, Bolivia, Botswana, Brazil,
Bulgaria, Burkina Faso, Burundi, Cambodia, Cameroon, Chile, China, Colombia, Comoros, Costa Rica, Cuba, Cyprus, Denmark, Dominican Republic, Ecuador, Egypt, Eritrea,
Estonia, Eswatini, Ethiopia, Fiji, Finland, Gabon, Gambia, Georgia, Ghana, Greece, Guatemala, Guinea, Guyana, Haiti, Honduras, Iceland, Indonesia, Iran, Ireland,
Israel, Italy, Jamaica, Japan, Jordan, Kazakhstan, Kenya, Korea, Kuwait, Kyrgyzstan, Laos, Latvia, Lebanon, Lesotho, Liberia, Libya, Liechtenstein, Lithuania,
Luxembourg, Macedonia, Madagascar, Malawi, Malaysia, Maldives, Mali, Malta, Marshall Islands, Mauritania, Mauritius, Mexico, Moldova, Monaco, Mongolia, Montenegro,
Morocco, Mozambique, Myanmar, Namibia, Nepal, Nicaragua, Niger, Nigeria, Norway, Oman, Pakistan, Palestine, Panama, Papua New Guinea, Paraguay, Peru, Portugal, Qatar,
Romania, Russia, Rwanda, Saint Vincent, Saudi Arabia, Sierra Leone, Singapore, Slovenia, Somalia, South Sudan, Sri Lanka, Sudan, Suriname, Sweden, Syria, Tajikistan,
Tanzania, Thailand, Togo, Trinidad and Tobago, Tunisia, Uganda, Ukraine, Uruguay, Uzbekistan, Vanuatu, Venezuela, Vietnam, Yemen, Yugoslavia, Zambia, Zimbabwe"""
COUNTRIES = ALIASES | {n: rf"\b{n}\b" for n in " ".join(PLAIN.split()).split(", ")}
ALL_COUNTRIES = sorted({*COUNTRIES, *(c for _, cs in FIRST for c in cs)})
OTHER_NAMES = {"usa": "United States", "us": "United States", "uk": "United Kingdom", "great britain": "United Kingdom", "england": "United Kingdom",
               "bih": "Bosnia and Herzegovina", "bosnia": "Bosnia and Herzegovina", "drc": "Democratic Republic of the Congo", "congo": "Democratic Republic of the Congo",
               "car": "Central African Republic", "timor-leste": "East Timor", "the netherlands": "Netherlands", "holland": "Netherlands", "czech republic": "Czechia"}
# Courts set up or staffed partly by the UN or other States, or national courts that such judges sat in.
MIXED = {"Kosovo", "East Timor", "Iraq", "Central African Republic", "Senegal", "Bosnia and Herzegovina", "Bangladesh", "Cambodia", "Sierra Leone"}
MIXED_VALUE = re.compile(r"Dili|High Tribunal|\(RCA\)|^Chambre d'appel$|African Chambers|Chambres Africaines|UNMIK")

LANGUAGES = {"en": "English", "fr": "French", "de": "German", "es": "Spanish", "nl": "Dutch", "no": "Norwegian", "sv": "Swedish", "da": "Danish", "fi": "Finnish",
             "is": "Icelandic", "it": "Italian", "pt": "Portuguese", "pl": "Polish", "hu": "Hungarian", "ro": "Romanian", "lv": "Latvian", "ru": "Russian",
             "ar": "Arabic", "he": "Hebrew", "zh": "Chinese (Traditional)", "ja": "Japanese", "id": "Indonesian", "rw": "Kinyarwanda", "bcs": "Bosnian/Croatian/Serbian"}
# The languages the courts write in. Where a country is missing, the database's own mark for a translation is all there is.
_BY_LANGUAGE = {
    "English": "Australia, Bangladesh, Canada, India, Ireland, Kenya, New Zealand, Nigeria, South Africa, Uganda, United Kingdom, United States",
    "French": "Belgium, Canada, France, Luxembourg, Senegal, Central African Republic, Democratic Republic of the Congo, Switzerland, Rwanda",
    "German": "Austria, Germany, Switzerland, Belgium, Luxembourg", "Dutch": "Netherlands, Belgium", "Italian": "Italy, Switzerland",
    "Spanish": "Argentina, Bolivia, Chile, Colombia, Cuba, Ecuador, El Salvador, Guatemala, Honduras, Mexico, Nicaragua, Panama, Paraguay, Peru, Spain, Uruguay, Venezuela",
    "Portuguese": "Brazil, Portugal", "Norwegian": "Norway", "Swedish": "Sweden, Finland", "Danish": "Denmark", "Finnish": "Finland", "Icelandic": "Iceland",
    "Bosnian/Croatian/Serbian": "Bosnia and Herzegovina, Croatia, Serbia, Montenegro", "Serbian": "Serbia", "Croatian": "Croatia", "Hebrew": "Israel", "Arabic": "Iraq, Israel",
    "Polish": "Poland", "Hungarian": "Hungary", "Romanian": "Romania", "Latvian": "Latvia", "Russian": "Russia", "Indonesian": "Indonesia", "Japanese": "Japan",
    "Chinese (Traditional)": "China", "Chinese": "China", "Chinese (Simplified)": "China", "Bengali": "Bangladesh", "Kinyarwanda": "Rwanda"}
COURT_LANGUAGES: dict[str, list[str]] = {}
for _language, _countries in _BY_LANGUAGE.items():
    for _c in _countries.split(", "):
        COURT_LANGUAGES.setdefault(_c, []).append(_language)


def countries_of(value: str) -> list[str] | None:
    """The countries behind a value of `organisation`; [] when it is an
    international court or no court; None when it cannot be placed."""
    for rx, names in FIRST:
        if re.search(rx, value):
            return names
    if NOT_NATIONAL.search(value) or not value.strip():
        return []
    return [n for n, rx in COUNTRIES.items() if re.search(rx, value)] or None


def live_values() -> tuple[dict[str, list[str]], list[str]]:
    """({country: its values in the database today}, the values that could not be placed)."""
    got = lt.documents({"contentType": KINDS}, limit=1)
    found: dict[str, list[str]] = {}
    unknown = []
    values = lt.counts(got["facets"], "organisation")
    if not values:
        raise SystemExit("COULD NOT CHECK: the database did not list its courts. This does not mean that there is nothing. Try once more later.")
    for v in values:
        names = countries_of(v)
        if names is None:
            unknown.append(f"{v} ({values[v]})")
        for n in names or []:
            found.setdefault(n, []).append(v)
    return found, unknown


def country(text: str) -> str:
    name = OTHER_NAMES.get(text.strip().casefold(), text.strip())
    got = [c for c in ALL_COUNTRIES if lt.fold(c) == lt.fold(name)] or [c for c in ALL_COUNTRIES if lt.fold(name) in lt.fold(c)]
    if len(got) != 1:
        raise argparse.ArgumentTypeError(f"{text}: " + (f"which of {', '.join(got)}?" if got else "no such country here; give its English name, or see `countries`"))
    return got[0]


# ---------------------------------------------------------------------------
# What does not belong here, though it is entered under a country

_AMERICAN = re.compile(r"United States|\bU\.? ?S\.?(?:A\.?)?\b|\bUSA\b")
_TWELVE = re.compile(r"Karl Brandt|Medical Case|Erhard Milch|Milch case|Altst(?:oe|ö)tter|Oswald Pohl|v\.? Pohl|Friedrich Flick|Carl Krauch|Farben|Wilhelm List|"
                     r"Hostages? Case|(?:Greif|Grief)elt|Ohlendorf|Einsatzgruppen|Krupp|Weizs(?:ae|ä)cker|Von Leeb|High Command", re.I)
_OTHER_COURT = re.compile(r"State filings before international|International Court of Justice|^ICJ\b|European (?:Court|Commission)|International Criminal|Amicus Curiae|People.s Tribunal")
_THEIR_NUMBER = re.compile(r"^\W*ICC-|ECCC|^\W*Application no|^(?:IT|ICTR|SCSL|MICT|STL|KSC)-\d")
_THEIR_COLLECTION = ("Human Rights Law Decisions and Documents", "International Criminal Court Documents", "Other Court Documents")


def one_of_the_twelve(hit: dict) -> bool:
    names = f"{hit.get('caseName') or ''} {hit.get('caseName_en') or ''} {hit.get('title') or ''}"
    source = str(hit.get("source") or "")
    if re.search(r"Trials of War Criminals before the Nuernberg", names) or source == "Nuremberg Tribunal" or re.search(NMT_VALUES, str(hit.get("organisation") or "")):
        return True
    when = lt.day(hit)[:4]
    return bool(_TWELVE.search(names) and (_AMERICAN.search(names) or re.match(r"Military Tribunal [IVX]+", source) or _AMERICAN.search(str(hit.get("organisation") or "")))
                and (when == "no d" or "1945" <= when <= "1952"))


def of_another_court(hit: dict) -> bool:
    return bool(_OTHER_COURT.search(str(hit.get("source") or "")) or _THEIR_NUMBER.search(str(hit.get("caseNumber") or ""))
                or hit.get("collection") in _THEIR_COLLECTION and hit.get("courtType") not in ("ordinary_jurisdiction", "military_jurisdiction"))


def sift(hits: list[dict]) -> tuple[list[dict], str]:
    """(the hits that belong here, a line about the others)."""
    twelve = [h for h in hits if one_of_the_twelve(h)]
    others = [h for h in hits if h not in twelve and of_another_court(h)]
    said = []
    if twelve:
        said.append(f"[note] {len(twelve)} left out: the twelve American trials at Nuremberg after 1946 are in the skill `icl` (search --court nmt).")
    if others:
        said.append(f"[note] {len(others)} left out: papers from international courts or private \"people's tribunals\". For the courts use `icl`, `icj` or `hudoc`.")
    return [h for h in hits if h not in twelve and h not in others], "\n".join(said)


# ---------------------------------------------------------------------------
# Reading the documents: this skill's own settings of the shared files

# Many national judgments print paragraph numbers in the margin, without a full stop. Beside what pdf_text.py takes, a
# number also opens a paragraph before "3. During", "d) Die", an opening bracket or a letter such as Ä; alone on its line
# (but not first or last on the page, where it is the page's own number); and where columns.py has put it at the end of the
# running head: "(4)", or a bare one after the page's own ("- 17 -   45"). Measured in docs/icl-national.md.
_ALONE = r"(?:(?<=[^\f]\n\d)|(?<=[^\f]\n\d\d)|(?<=[^\f]\n\d\d\d)|(?<=[^\f]\n\d\d\d\d))(?=[^\S\n]*\n+[^\s\f])"
_IN_HEAD = r"(?<=   )(?=\(\d{1,4}\)$)|(?<=\d -   )(?=\d{1,4}$)"
pt._PARA = re.compile(rf"(?:^|(?<=\f)|{_IN_HEAD})[^\S\n]*[\[(]?(\d{{1,4}})(?:[.)\]](?!\d)|"
                      rf"(?=[^\S\n]+(?:[A-ZÀ-ÖØ-Þ\"“„«»(\[]|\d{{1,2}}\.[^\S\n]|[a-z]{{1,2}}\)[^\S\n]))|{_ALONE}|(?<=\d -   \d\d)(?=$)|(?<=\d -   \d)(?=$)|(?<=\d -   \d\d\d)(?=$))", re.M)
reader.units = lambda text: []  # for the UN treaty bodies' "9.11"
columns._mended = lambda words: words  # joins words in Arabic, and gained nothing in 28 judgments (docs/icl-national.md)
_in_columns = columns.extract
_CONTROLS = dict.fromkeys([0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)])
_RTL = re.compile("[" + chr(0x590) + "-" + chr(0x6FF) + chr(0xFB1D) + "-" + chr(0xFDFF) + chr(0xFE70) + "-" + chr(0xFEFC) + "]")
PURL_LINE = re.compile(r"(?m)^.*legal-?tools\.org/doc/\w+.*$")


def extract(pdf: Path) -> str:
    """columns.py goes by the words' places, left to right, which turns Arabic
    and Hebrew round; pdftotext itself puts them in reading order."""
    text = re.sub(r"(?m)^\[fn continued\] (?=\W*\d{1,4}\W*$)", "", _in_columns(pdf))  # the page's own number
    if len(_RTL.findall(text)) > 0.3 * max(1, len(re.findall(r"[^\W\d_]", text))):
        return pt.extract(pdf).translate(_CONTROLS)
    return text


columns.extract = extract
reader.TEXT = f".{columns.LAYOUT}n6.txt"  # raise the last number when this skill's own reading changes: the cache keeps texts by this name
_gutter, _joined, _page, _from_bbox = columns._gutter, columns._joined, columns._page, columns.from_bbox


_in_rows = False  # whether the page at hand was found to be a table


def _true_columns(lines, width):
    """No columns where the left side has only labels: the votes in a judgment of
    the Supreme Court of Norway ("(150) Dommer Matningsdal: | Likeså.") would come out with every vote apart from its judge."""
    global _in_rows
    x = _gutter(lines, width)
    if x is None:
        return None
    left = [ln for ln in lines if ln.x1 <= x + 4]
    if left and median(ln.x1 - ln.x0 for ln in left) >= 0.75 * (x - min(ln.x0 for ln in left)):
        return x
    _in_rows = True
    return None


def _table_rows(lines):
    """The pieces on one printed line put together, also when one of them stands a hair higher and came first
    ("(159) Likeså. Dommer Webster:"). In a table the cells are set apart by " | "."""
    begins = [ln.x0 for ln in lines]  # a cell stands under others; the wide spaces of a narrow justified column do not
    out = []
    for ln in _joined(lines):
        last = out[-1] if out else None
        if _in_rows and last and abs(ln.middle - last.middle) < 0.35 * min(ln.size, last.size) and all(
                w.x0 >= o.x1 - 2 or w.x1 <= o.x0 + 2 for w in ln.words for o in last.words):
            out[-1] = columns.Line(last.words + ln.words)
        else:
            out.append(ln)
    rows = []
    for ln in out:
        words = list(ln.words[:1])
        for w in ln.words[1:]:
            gap = (w.x0 - words[-1].x1) / ln.size
            # Outside a table only a wide gap with words on both sides: not a list's number, or a page number in a table of contents
            if gap >= 2.5 and _in_rows and sum(abs(x - w.x0) < 3 for x in begins) >= 3 or gap >= 4 and not _in_rows and all(re.search(r"[^\W\d_]{2}", " ".join(o.text for o in side)) for side in (
                    [o for o in ln.words if o.x1 <= words[-1].x1], [o for o in ln.words if o.x0 >= w.x0])):
                words.append(columns.Word(words[-1].x1 + 0.1, ln.y0, words[-1].x1 + 0.2, ln.y1, "|"))
            words.append(w)
        rows.append(columns.Line(words) if len(words) > len(ln.words) else ln)
    return rows


def _one_page(*args):
    global _in_rows
    _in_rows = False
    return _page(*args)


def from_bbox(data: str, mend: bool = False) -> str:
    """Words printed up the margin ("2014 QCCA 906 (CanLII)") cut into the lines beside them, and "906" became a footnote.
    They come last on their page instead. Not for scans (mend is False), where the boxes are guesses."""
    data = notes.unstamped(data)
    if not mend:
        return _from_bbox(data, mend)
    stamps = []

    def upright(m):
        words = [(w, *map(float, w.groups()[:4])) for w in columns._WORD.finditer(m.group(3))]
        usual = median(y1 - y0 for _, _, y0, _, y1 in words) if words else 0
        turned = [w for w, x0, y0, x1, y1 in words if y1 - y0 > max(1.4 * (x1 - x0), 1.35 * usual) and len(w.group(5)) > 2]
        if not turned or len(turned) > 15 or len(turned) > 0.1 * len(words):
            stamps.append("")
            return m.group(0)
        stamps.append(" ".join(columns.unescape(w.group(5)) for w in sorted(turned, key=lambda w: (float(w.group(1)), -float(w.group(2))))))
        gone = {w.group(0) for w in turned}
        return re.sub(columns._WORD, lambda w: "" if w.group(0) in gone else w.group(0), m.group(0))
    pages = _from_bbox(re.sub(columns._PAGE, upright, data), mend).split("\f")
    return "\f".join(p + (f"\n\n[in the margin: {stamps[i]}]" if i < len(stamps) and stamps[i] else "") for i, p in enumerate(pages))


columns._gutter, columns._joined, columns._page, columns.from_bbox = _true_columns, _table_rows, _one_page, from_bbox


# Numbers that are not the document's paragraphs

@lru_cache(maxsize=4)
def page_numbers(text: str) -> frozenset[int]:
    """The places of the page numbers: first or last on their page, and in step with the pages on half of them. In two
    Argentine judgments they passed for paragraphs 1-87 and 1-196, and the text of a page was given as that of the one before."""
    found, at = [], 0
    for i, page in enumerate(text.split("\f")):
        lines, pos = [], at
        for x in page.split("\n"):
            if x.strip() and not PURL_LINE.match(x) and not x.startswith("[in the margin:"):
                lines.append((pos, x))
            pos += len(x) + 1
        for pos, x in dict.fromkeys(lines[:2] + lines[-2:]):
            if m := re.match(r"\W*(\d{1,4})\b(?![.)\]]\s*\S)", x):
                found.append((int(m.group(1)) - i, pos + m.start(1), i, bool(re.search(r"[^\W\d_]", x))))
        at += len(page) + 1
    if not found:
        return frozenset()
    step, n = Counter(x[0] for x in found).most_common(1)[0]
    # One on each page, a number alone on its line before any other: paragraph 7 can stand first on page 7.
    best: dict[int, tuple[bool, int]] = {}
    for x, place, i, words in found:
        if x == step and (i not in best or (words, 0) < (best[i][0], 0)):
            best[i] = (words, place)
    return frozenset(place for _, place in best.values()) if n >= max(5, 0.5 * text.count("\f")) else frozenset()


def _candidates(text: str, start: int, end) -> tuple[list, list]:
    pages = page_numbers(text)
    return tuple([c for c in some if not {c[1], c[1] + 1} & pages] for some in _all_candidates(text, start, end))


def quoted_numbers(text: str) -> bool:
    """Whether the numbers found are those of a text that the document quotes: they begin far above 1, and it has sections
    of its own ("2.1."). The Dutch Supreme Court's own 2.1-2.8 stood beside 130-177 of the judgment appealed against."""
    run, _ = _all_checked(text, 0, None)
    return bool(run) and run[0][0] > 20 and len(set(re.findall(r"(?m)^\s*(\d\.\d{1,2})\.?\s+[^\W\d_]", text))) >= 4


# Headings after which nothing is the numbered text of the judgment any more: the operative part, an annex, a judge's own opinion.
_ENDING = re.compile(r"(?:(?<=\n\n)|(?<=\f)|(?<=\n \n))[^\S\n]*((?:(?:Chapitre|CHAPITRE|Chapter|CHAPTER|Cap[íi]tulo)?[^\S\n]*[IVXLC\d]{1,5}[^\S\n]*[.:)\-–][^\S\n]*)?"
                     r"(?:DISPOSITI[FV]O?\b|Dispositif\b|Dispositivo[^\S\n]*(?=\n)|P[Aa][Rr] [Cc][Ee][Ss] [Mm][Oo][Tt][Ii][Ff][Ss]\b|FALLO\b|FALLAMOS\b|Fallamos\b|(?i:annex(?:e|es)?|appendix|anexo|anhang|bilaga|vedlegg)(?=[^\S\n]*(?:[IVX\dA-Z]{1,4}\b|\n|[:.–-]))|"
                     r"(?i:(?:joint |partly |partially |partial )*(?:dissenting|separate|concurring|individual) opinions?\b|opinion (?:dissidente|individuelle|s[ée]par[ée]e)|"
                     r"voto (?:particular|salvado|disidente)|opini[óo]n disidente|abweichende meinung|izdvojeno mi[šs]ljenje|s[æä]rskild mening|skiljaktig mening|extract from the judgment))[^\n]{0,110})(?=\n|$)")


def endings(text: str, after: int, before: int | None = None) -> list[tuple[int, str]]:
    """The places and words of such headings between two places."""
    return [(m.start(1), " ".join(m.group(1).split())) for m in _ENDING.finditer(text, after, len(text) if before is None else before)]


def _checked(text: str, start: int, end) -> tuple[list, bool]:
    """The paragraphs, without those of a text that is quoted, or annexed with numbers that fit: the High Court's judgment in
    Nteziryayo ends at 499, and its annex 3 has paras. 519-545 of the judgment below."""
    if quoted_numbers(text):
        return [], False
    run, bare = _all_checked(text, start, end)
    for i in range(len(run) - 1, 0, -1):
        if run[i][0] - run[i - 1][0] > 4 and i >= 2 / 3 * len(run) and endings(text, run[i - 1][1], run[i][1]):
            return run[:i], bare
    return run, bare


def _place(text: str, pos: int, runs, main: int, printed, heading: bool) -> str:
    """As pt._place(), but what follows such a heading is not "para. 79": the words of a dissenting judge got the last number."""
    k = max((i for i, run in enumerate(runs) if run[0][1] <= pos), default=-1)
    if k >= 0 and pos > runs[k][-1][1]:
        until = runs[k + 1][0][1] if k + 1 < len(runs) else None
        if own := [h for at, h in endings(text, runs[k][-1][1], until) if at <= pos]:
            return f"AFTER THE NUMBERED PARAGRAPHS, under \"{own[-1][:100]}\", {pt.locate(text, pos, [], printed).split(', ', 1)[1]}"
    return _any_place(text, pos, runs, main, printed, heading)


_all_candidates, _all_checked, _any_place = pt._candidates, pt._checked, pt._place
pt._candidates, pt._checked, pt._place = _candidates, _checked, _place


def missing_pages(text: str) -> list[str]:
    """A jump in the printed page numbers: pages that are not in the scan, or are blank there (Barbie, `41b0a0`: 758, a blank
    sheet, 761). Strict, since any number at the top of a page can look like its own: most of the pages must have one, in
    step before the jump and in step after it."""
    seen: list[tuple[int, set[int]]] = []
    pages = text.split("\f")[:-1]
    for i, page in enumerate(pages):
        lines = [x.strip() for x in page.split("\n") if x.strip() and not PURL_LINE.match(x)]
        ends = [m.group(1) or m.group(2) for x in lines[:1] + lines[1:][-1:] for m in re.finditer(r"^\W{0,3}(\d{1,4})(?![\d./-]\d|\d)|(?<![\d./-])(\d{1,4})\W{0,3}$", x)]
        if ends:
            seen.append((i, {int(n) - i for n in ends}))
    count = Counter(x for _, steps in seen for x in steps)
    chain = [(i, x) for i, steps in seen for x in [max(steps, key=lambda x: count[x])] if count[x] >= 2]
    if len(chain) < max(6, 0.6 * len(pages)):
        return []
    jumps = [(chain[k], chain[k + 1]) for k in range(len(chain) - 1) if chain[k][1] != chain[k + 1][1]]
    if not 0 < len(jumps) <= 3 or any(not 0 < y - x <= 20 for (_, x), (_, y) in jumps):
        return []
    return [f"printed page {i + x} is PDF page {i + 1}, and the next number read, {j + y}, is on PDF page {j + 1}" for (i, x), (j, y) in jumps]


def unreadable(text: str) -> bool:
    """Whether the PDF's letters come out as other characters: "i(*!*#!*$!$(?%1". In the one found, 12 % of the characters were
    letters; in 34 others 91 % or more."""
    marks = len(re.sub(r"\s", "", text))
    return _garbled(text) or marks > 2000 and len(re.findall(r"[^\W\d_]", text)) < 0.6 * marks


_garbled, reader.garbled = reader.garbled, unreadable

pt._tidy = notes.own_notes


def broken(text: str) -> bool:
    """Whether the machine reading split many words ("The Trial C hambe r").
    Only for scans; words of one letter (Bosnian u, i, s, k; Spanish y, e) are no sign of it."""
    words = re.findall(r"[^\W\d_]+", text[:400_000].casefold())
    return len(words) > 300 and sum(len(w) == 1 and w not in "aioyuåàèéeskzvwí" for w in words) > 0.05 * len(words)


_MONTHS = [set(x.split()) for x in ("january jan januar janvier januari enero janeiro gennaio", "february februar février fevrier februari febrero fevereiro febbraio",
                                    "march märz mars maart marzo março", "april avril abril aprile", "may mai mei maj mayo maio maggio",
                                    "june juni juin junio junho giugno", "july juli juillet julio julho luglio", "august août aout augustus augusti agosto",
                                    "september septembre septiembre setembro settembre", "october oktober octobre octubre outubro ottobre",
                                    "november novembre noviembre novembro", "december dezember décembre decembre desember diciembre dezembro dicembre")]
_NAMES = "|".join(sorted({x for m in _MONTHS for x in m}, key=len, reverse=True))
_DATE = re.compile(rf"(?i)(?<![\d.])(\d{{1,2}})(?:st|nd|rd|th|er|\.)? (?:de |of )?({_NAMES})\b\.?,?(?: de)? (\d{{4}})\b|\b({_NAMES}) (\d{{1,2}}),? (\d{{4}})\b"
                   r"|(?<![\d./-])(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?!\d)|(?<![\d./-])(\d{4})-(\d{2})-(\d{2})(?!\d)")


def dates(text: str) -> list[str]:
    seen = []
    for m in _DATE.finditer(text):
        if m[1] or m[4]:
            d, name, y = (m[1], m[2], m[3]) if m[1] else (m[5], m[4], m[6])
            month = next(i for i, names in enumerate(_MONTHS, 1) if name.lower() in names)
        elif m[7]:
            d, month, y = m[7], int(m[8]), m[9]
        else:
            d, month, y = m[12], int(m[11]), m[10]
        if month <= 12 and 1 <= int(d) <= 31:
            seen.append(f"{y}-{month:02}-{int(d):02}")
    return seen


def show_dates(hit: dict, text: str) -> None:
    """The dates on the first page with text, when the database's own is not
    among them: some there are wrong, or only a year ("2004-12-31")."""
    pages = [p for p in text.split("\f") if len(p.split()) > 20]
    seen = dates(pages[0]) if pages else []
    in_words = re.search(rf"(?i)\b(?:{_NAMES}) (?:de |del )?(?:a[ñn]o )?(?:dos mil|mil novecientos|deux mille?|mil neuf|mille neuf|dois mil|duemila)", pages[0]) if pages else None
    if seen and not in_words and lt.day(hit) not in seen + dates("\n".join(pages[-2:])):
        print(f"CHECK THE DATE: the database says {lt.day(hit)}, but the first page has {', '.join(dict.fromkeys(seen[:6]))}. Some of these can be the dates of other things.")


# ---------------------------------------------------------------------------
# Showing hits


def day(text: str, last: bool = False) -> int:
    """A year or YYYY-MM-DD as the database counts: milliseconds since 1970."""
    if re.fullmatch(r"\d{4}", text):
        text += "-12-31" if last else "-01-01"
    try:
        d = date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text}: give a year or YYYY-MM-DD")
    return int(datetime(d.year, d.month, d.day, 23 if last else 0, tzinfo=timezone.utc).timestamp() * 1000)


def tidy(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if re.fullmatch(r"(?i)not (?:applicable|available)|n/a.*|none|null|to be (?:completed|added)", text) else text


_APPEAL_COURT = re.compile(r"(?i)court of (?:criminal )?appeals?|appeals?(?:late)? (?:court|chamber|panel|division)|cour d.appel|chambre d.appel|cassa[tz]ion|supreme court|"
                           r"federal court of justice|bundesgerichtshof|hoge raad|gerechtshof|lagmannsrett|h[øo]yesterett|corte suprema|tribunal supremo|house of lords")


def stage(hit: dict) -> str:
    """Trial or appeal, as entered; "" where the court's name says otherwise. In Australia
    and New York a Supreme Court hears trials."""
    names = [p.get("title") for p in hit.get("phaseOfCases") or [] if p.get("title") in ("Trial", "Appeal", "Pre-Trial", "Review", "Interlocutory appeal")]
    if names == ["Trial"] and appeal_court(hit):
        return ""
    return "/".join(names).lower()


def appeal_court(hit: dict) -> bool:
    m = _APPEAL_COURT.search(f"{hit.get('organisation')} | {hit.get('source')}")
    return bool(m) and not (m.group().lower() == "supreme court" and {"Australia", "United States", "Canada"} & set(countries_of(str(hit.get("organisation") or "")) or []))


def translated(hit: dict) -> str:
    """"translation", "entered as a translation" where that is uncertain, or "". The database's own mark alone will not do: it has the French judgments in
    Barbie and Touvier as translations, and English ones from Sarajevo not."""
    if re.search(r"(?i)unofficial|translation", str(hit.get("title"))):
        return "translation"
    marked = hit.get("isOriginalLanguage") is False
    own = {x for c in countries_of(str(hit.get("organisation") or "")) or [] for x in COURT_LANGUAGES.get(c, [])}
    here = set(lt.languages(hit))
    if own and here and not here & own:
        return "translation"
    return "entered as a translation" if marked and (len(own) != 1 or not here) else ""


def line(hit: dict, listed: bool = True) -> str:
    typ = {v: k for k, v in lt.TYPES.items()}.get(hit.get("judicialDocumentType") or "", "")
    org, court, case, num, title = (tidy(hit.get(k)) for k in ("organisation", "source", "caseName", "caseNumber", "title"))
    case = case or tidy(hit.get("caseName_en"))
    where = org or "no country entered"
    if MIXED_VALUE.search(org) or MIXED_VALUE.search(court) or hit.get("courtType") == "international_ised_jurisdiction" and set(countries_of(org) or []) & MIXED:
        where += " (internationalised court)"
    number = tidy(lt.number(hit))
    # Not the date of the decision appealed against: "Arrêt relatif à l'appel contre le jugement du 31 octobre 2022"
    when, named = lt.day(hit), dates(re.split(r"(?i)\b(?:contre|against|interjet|appel[ée]?e? d|appeal (?:from|of)|recurso|relati(?:f|ve) (?:à|to))", title)[0])
    if named and when not in named:
        when += f" (CHECK: the title says {named[0]})"
    elif when.endswith("-12-31"):
        when += " (perhaps only the year)"
    bits = [when, where, court if court != org and not re.match(r"Other\b", court) else "", ((case if case != title else "") + (f" ({num})" if num else "")).strip(), title,
            number if number not in (num, title) else "", ", ".join(x for x in (typ, stage(hit)) if x), f"{hit['numberOfPages']} p." if hit.get("numberOfPages") else ""]
    bits.append(("/".join(lt.languages(hit)) or "language not recorded") + (f", {t}" if (t := translated(hit)) else ""))
    if listed and hit.get("pdf_proccessed") is False:  # the site's spelling
        bits.append("text not searchable on the site")
    return f"[{hit['slug']}] " + " | ".join(b for b in bits if b.strip(" ,"))


def in_order(hits: list[dict], sort: str) -> list[dict]:
    if sort == "relevance":
        return hits
    return sorted(hits, key=lambda h: (lt.day(h) != "no date", lt.day(h)) if sort == "newest" else (lt.day(h) == "no date", lt.day(h)), reverse=sort == "newest")


# ---------------------------------------------------------------------------
# search


def blank(hit: dict) -> bool:
    return not str(hit.get("organisation") or "").strip()


def without_country(where: dict, phrase: dict | None, term: str) -> tuple[list[dict], bool]:
    """(hits that have no country entered, whether there can be more). Some 700
    documents, Demjanjuk and Calley among them: the site cannot filter on an
    empty field, so they are picked out of the collection for national courts."""
    where = {k: v for k, v in where.items() if k != "organisation"} | {"collection": ["National Criminal Jurisdictions"]}
    got = lt.documents(where, phrase, term, 0, MOST, "", True)
    return [h for h in got["hits"] if blank(h)], got["total"] > len(got["hits"])


def may_be_from(hit: dict, name: str) -> bool:
    """Whether an entry without a country names this one or its courts, or is in a language of its own."""
    own = set(COURT_LANGUAGES.get(name, [])) - {"English", "French", "Spanish"}
    words = " ".join(str(hit.get(k) or "") for k in ("title", "source", "caseName", "caseName_en"))
    return bool(re.search(COUNTRIES.get(name, re.escape(name)), words) or own & set(lt.languages(hit)))


def quoted(text: str) -> str:
    return '"' + " ".join(re.sub(r'["+|()\[\]{}~^\\*?!]', " ", text).split()) + '"'


def find_case(where: dict, case: str) -> tuple[list[dict], list[dict], list[str]]:
    """(entries of the case, entries that only mention it, warnings). A case can
    stand in the title, the case name, the case number or the document number:
    192 of 616 judgments have no case name, 272 no number."""
    got, said = {}, []
    ways: list[tuple[dict | None, str]] = [({"title": case}, "")]
    if re.search(r"\d", case):
        ways += [({"caseNumber": case}, ""), ({"externalId.search": case}, "")]
    for phrase, term in ways:
        r = lt.documents(where, phrase, term, 0, MOST, "desc", True)
        got |= {h["slug"]: h for h in r["hits"]}
        if r["total"] > len(r["hits"]):
            said.append(f"[WARNING] INCOMPLETE: {r['total']} entries have this in their {next(iter(phrase or {'': 0}))}, and only {len(r['hits'])} were read. Add --country, --since or --until.")
    if not re.search(r"\d", case):
        # Past accents: "Tadic", "Tadić". A name stands in caseName_en, in caseName or in both.
        tries = [q for pair in ((q, q.replace("caseName_en:", "caseName:")) for q in lt.name_queries(case)[:2]) for q in pair]
        for i, query in enumerate(tries):
            if i == 2 and got:
                break  # the wider spelling only when the first gave nothing
            r = lt.documents(where, None, query, 0, MOST, "desc", True)
            words = [lt.fold(w) for w in re.findall(r"[^\W\d_]+", case)]
            own = {h["slug"]: h for h in r["hits"] if all(w in lt.fold(f"{h.get('caseName')} {h.get('caseName_en')}") for w in words)}
            got |= own
            if own:
                if r["total"] > len(r["hits"]):
                    said.append(f"[WARNING] INCOMPLETE: only {len(r['hits'])} of {r['total']} similar case names were looked through. Add --country, --since or --until.")
    # What only mentions the case takes ten seconds more, and matters when little was found; a number can hide there (see below).
    mention = []
    if len(got) < 3 or re.search(r"\d", case):
        r = lt.documents(where, None, quoted(case), 0, 20, "", True)
        mention = [h for h in r["hits"] if h["slug"] not in got]
    none, more = without_country(where, None, quoted(case))
    for h in none:
        own = lt.fold(case) in lt.fold(f"{h.get('title')} {h.get('caseName')} {h.get('caseName_en')} {h.get('caseNumber')}")
        if own:
            got[h["slug"]] = h
        elif h["slug"] not in got:
            mention.append(h)
    if more:
        said.append("[WARNING] INCOMPLETE for entries without a country: only the best 100 matches were looked through.")
    # A number written in the entry's own title without its first part ("1 StE 9/19,") is found by the general search only.
    for h in list(mention):
        if lt.fold(case) in lt.fold(f"{h.get('title')} {h.get('caseName')} {h.get('caseName_en')} {h.get('caseNumber')}"):
            got[h["slug"]] = h
            mention.remove(h)
    return list(got.values()), mention, said


SELECTION = ("[note] AN UNEVEN SELECTION, not a register: say \"not in this database\", never \"no such case\". Check that an entry is about international crimes, and "
             "whether a judgment was reversed: the database seldom says so.")


def selection() -> None:
    """The whole note once an hour, and a short one in between: after ten times nobody reads it."""
    said = reader.cache_dir() / "selection-said"
    if said.is_file() and time.time() - said.stat().st_mtime < 3600:
        print("[note] A selection, not a register: not here does not mean no such case. Check the subject, and whether a judgment stands.")
        return
    reader.write(said, "")
    print(SELECTION)


def print_hits(hits: list[dict]) -> None:
    for h in hits:
        print(line(h))


def cmd_search(a) -> None:
    if sum(map(bool, (a.case, a.title, a.court))) > 1 or a.case and a.words:
        raise SystemExit("One at a time: --case, --title or --court. Words go with --title or --court, not with --case. For one document's text use `grep`.")
    if a.case and len(re.findall(r"\w", a.case)) < 3:
        raise SystemExit("Give more of the name or number.")
    found, unknown = live_values()
    if a.country and a.country not in found:
        print(f"NOTHING FROM {a.country} in the database today. That says nothing about whether there are cases there.\n{SELECTION}")
        return
    values = found[a.country] if a.country else sorted({v for vs in found.values() for v in vs})
    where: dict = {"contentType": KINDS, "organisation": values}
    if a.since is not None or a.until is not None:
        where["dateCreated"] = {"type": "range", "gte": a.since if a.since is not None else day("1800"), "lte": a.until if a.until is not None else day("2100")}
    types = [t for t in a.type or [] if t != "any"]
    if types:
        where["judicialDocumentType"] = [lt.TYPES[t] for t in types]
    if a.lang != "any":
        where["languages.name"] = [LANGUAGES[a.lang]]
    scope = f"{a.country or 'all countries'} | types: {', '.join(types) or 'all'} | language: {a.lang}"
    if a.case:
        by_case(a, where, scope)
    else:
        by_words(a, where, scope)
    if types:
        print("[note] Many real judgments have no type entered (Eichmann, Barbie): without --type you see them too.")
    if unknown and not a.country:
        print("[WARNING] Values that could not be placed in a country and were not searched: " + "; ".join(unknown[:15]) + (" ..." if len(unknown) > 15 else ""))
    selection()
    if a.country == "Norway":
        print("[note] For Norwegian judgments the source is Lovdata: use the skill `lovdata-pro` for the authentic text and later decisions. This database is of use for its "
              "English translations.")


def by_case(a, where: dict, scope: str) -> None:
    own, mention, said = find_case(where, a.case)
    kept, left = sift(own + mention)
    own, mention = in_order([h for h in own if h in kept], a.sort or "newest"), [h for h in mention if h in kept]
    start = (a.page - 1) * a.limit
    print(f"{len(own)} entr{'y' if len(own) == 1 else 'ies'} for the case {a.case!r} | {scope}")
    print_hits(own[start:start + a.limit])
    if start + a.limit < len(own):
        print(f"[note] {start + 1}-{start + a.limit} of {len(own)}: go on with --page.")
    if mention and a.page == 1:
        most = 4 if own else 8
        print(f"\nThese only mention {a.case!r}, or have it in fields that are not shown (the best {min(most, len(mention))}):")
        print_hits(mention[:most])
    for x in dict.fromkeys(s for s in (left, *said) if s):
        print(x)
    if not own:
        print("NOT FOUND UNDER THIS NAME OR NUMBER, which does not mean that the case is not in the database. German, Dutch and Norwegian judgments hide the names (Raslan stands as \"1 StE 9/19\", Repak as \"P. v. A\"), and "
              "accents count (Habré, not Habre). Try the case number, another spelling, or --country with --court and --since.")
    if not a.country:
        print("[note] National courts only: for the ICC, the ICTY, the ICTR and the like use the skill `icl`.")


def by_court(where: dict, court: str, term: str, start: int, limit: int, sort: str, order: str) -> dict:
    """A court's name stands in `source` for some documents, and in `organisation` for others, whose `source` has only the
    chamber: 70 of the 78 from the Special Criminal Court in the Central African Republic."""
    found, cut = {}, 0
    for field in ("source", "organisation"):
        for first in (0, MOST, 2 * MOST):
            r = lt.documents(where, {field: court}, term, first, MOST, order, True)
            found |= {h["slug"]: h for h in r["hits"]}
            if first + MOST >= r["total"]:
                break
        else:
            cut = len(found)
    hits = in_order(list(found.values()), sort)
    return {"total": len(hits), "hits": hits[start:start + limit], "left_out": 0, "cut": cut}


def by_words(a, where: dict, scope: str) -> None:
    # '"command responsibility" Afghanistan' given as one argument is a phrase and a word
    a.words = [x for w in a.words for x in ([p.strip('"') for p in re.findall(r'"[^"]+"|[^\s"]+', w)] if '"' in w else [w])]
    term, start = lt.words_query(a.words), (a.page - 1) * a.limit
    if a.words and not term:
        raise SystemExit("Nothing to search for in these words.")
    phrase = {"title": a.title} if a.title else {"source": a.court} if a.court else None
    sort = a.sort or ("relevance" if term else "newest")
    order = {"relevance": "", "newest": "desc", "oldest": "asc"}[sort]
    got = by_court(where, a.court, term, start, a.limit, sort, order) if a.court else lt.documents(where, phrase, term, start, a.limit, order, True)
    print(f"{got['total']} documents" + (f", words: {term}" if term else "") + (f", title: {a.title}" if a.title else "") + (f", court: {a.court}" if a.court else "") + f" | {scope}")
    hits, left = sift(got["hits"])
    print_hits(hits)
    if got.get("cut"):
        print(f"[WARNING] INCOMPLETE: only the first {got['cut']} of a longer list were read. Add --country, --since or --until.")
    end = start + len(got["hits"])
    if a.court and not a.country and len(where_from := {c for h in hits for c in countries_of(str(h.get("organisation") or "")) or []}) == 1:
        print(f"[note] Courts are entered unevenly, some documents with the chamber only: --country \"{where_from.pop()}\" shows them all.")
    if got["left_out"]:
        print(f"[WARNING] The site counted {got['left_out']} more on this page than it gave. INCOMPLETE LIST: do not say that something is missing.")
    if end < got["total"]:
        print(f"[note] {start + 1}-{end} of {got['total']}. Narrow the search, or go on with --page.")
    if left:
        print(left)
    if (term or phrase) and a.page == 1:
        none, more = without_country(where, phrase, term)
        none, _ = sift(none)
        if a.country and none:
            every, none = len(none), [h for h in none if may_be_from(h, a.country)]
            if every > len(none):
                print(f"[note] {every - len(none)}{' or more' if more else ''} other hits have no country entered, and nothing in the entry points to {a.country}: search without --country to see them.")
        if none:
            print(f"\nWith no country entered ({len(none)}{' or more' if more else ''}" + (f", the first {a.limit}" if len(none) > a.limit else "") + "):")
            print_hits(none[:a.limit])
    elif not term and not phrase:
        print("[note] Some 700 documents have no country entered (Demjanjuk, Calley, much of Spain) and are not in this list: look for them with --case, --title or words.")
    if term:
        if how := lt.how_combined(term):
            print(f"[note] {how}")
        print("[note] The site cannot search the text of most judgments here, so important ones can be missing, an appeal above all. Look also with --country alone (every page), "
              "--court and --case, and with words in the courts' own language.")
    if not hits:
        print("NOTHING FOUND with these limits. Before you say so, try without --type and --lang, fewer words, or --country alone.")


def cmd_countries(a) -> None:
    found, unknown = live_values()
    got = lt.documents({"contentType": KINDS}, limit=1)
    n = lt.counts(got["facets"], "organisation")
    rows = sorted(((sum(n[v] for v in vs), c, vs) for c, vs in found.items()), reverse=True)
    print("Judicial documents of every kind by country, as entered today (some are papers before international courts, which `search` leaves out):")
    for total, c, vs in rows:
        print(f"{c}: {total}" + (f"  [{'; '.join(v.strip() for v in vs[:6])}{'; ...' if len(vs) > 6 else ''}]" if vs != [c] else ""))
    if unknown:
        print("Not placed: " + "; ".join(unknown))
    print(SELECTION)


# ---------------------------------------------------------------------------
# One document

CODE = re.compile(r"[0-9a-z]{6}(?:[0-9a-z]{2})?(?:-\d)?")


def find_document(target: str) -> dict:
    m = re.search(r"legal-tools\.org/(?:en/)?doc/([0-9a-z-]+)", target.strip())
    code = m.group(1) if m else target.strip()
    if not CODE.fullmatch(code):
        raise SystemExit(f"{target!r} is not a document here. Give a code from `search` (such as 1f99ef) or a link to legal-tools.org; look a case up with `search --case`.")
    got = lt.documents({"slug": [code]}, limit=2, phase=True)
    if not got["hits"]:
        raise SystemExit(f"NOT FOUND: no document {code!r} in the database. Codes come from `search`; never guess one.")
    return got["hits"][0]


_LATER = re.compile(r"(?i)\bcassatie\b.{0,20}ECLI|formele relaties|\bhoger beroep\b.{0,5}: ?ECLI|einduitspraak.{0,5}ECLI|legally binding|final and binding|(?:has )?become final|rechtskr[äa]ftig|"
                    r"pravosna[žz]n|kracht van gewijsde|cosa juzgada|passée? en force")


_AT_THE_END = re.compile(_LATER.pattern + r"|pourvoi en cassation|\best d[ée]finiti(?:ve|f)\b|\bes firme\b|recurso de (?:casaci[óo]n|apelaci[óo]n)|notice of appeal|right (?:to|of) appeal|"
                         r"appeal (?:may|can|against this)|\bRevision (?:ist )?(?:zul[äa]ssig|zugelassen)|[öo]verklaga|valit(?:taa|us)|mo[žz]e se izjaviti [žz]alba|dozvoljena [žz]alba|hoger beroep instellen")


def later(text: str, own: str) -> list[str]:
    """What the first two pages say of later decisions, or of whether the judgment is binding: Dutch copies name the Supreme
    Court's judgment there (one quashed an acquittal that the database ends with), and a German one the day it became binding."""
    out = []
    pages = text.split("\f")
    last = [i for i, p in enumerate(pages) if len(p.split()) > 8 and i > 1][-2:]
    for k in [0, 1, *last]:
        page = pages[k] if k < len(pages) else ""
        looked_for = _LATER if k < 2 else _AT_THE_END
        lines = [" ".join(x.split()) for x in page.split("\n") if x.strip()]
        for i, x in enumerate(lines):
            if not looked_for.search(" ".join(lines[i:i + 2]) if re.search(r"(?i)legally$|final and$", x) else x):
                continue
            around = lines[max(i - 2, 0):i + 2] if k > 1 or re.search(r"(?i)binding|final|kr[äa]ftig|legally$", " ".join(lines[i:i + 2])) else [x]
            said = f"PDF p. {k + 1}: " + " ".join(around)[:400]
            if k > 1 and sum(o.startswith(f"PDF p. {k + 1}:") for o in out) >= 2:
                break  # a whole page of instructions on how to appeal
            if not any(x in o for o in out) and not (own and own in x and x.count("ECLI") == 1):
                out.append(said)
    return out[:8]


def about(hit: dict, whole: bool, text: str = "") -> None:
    """What the reader must know before using this document; the whole of it for `get`."""
    if one_of_the_twelve(hit) or countries_of(str(hit.get("organisation") or "")) == [] and not blank(hit) or of_another_court(hit):
        print("NOT A NATIONAL CASE, or one of the twelve American trials at Nuremberg: the skill `icl` covers those (`hudoc` and `icj` their own courts).")
    if t := translated(hit):
        said = next((" ".join(x.split()) for p in text.split("\f")[:3] for x in p.split("\n")
                     if re.search(r"(?i)^\W*(?:un|in)?(?:official|revised|certified|free|provided|english|french|this|please note).*(?:translation|translated)|^\W*translat(?:ion|ed)\b"
                                  r"|translation\W*$|oversettelse|^\W*traduction|übersetzung", x) and 8 < len(x) < 200), "")
        if said:
            print(f"The document itself has this on its first pages: \"{said}\"")
        if re.search(r"(?i)\b(?:of|only|covers) (?:selected )?(?:parts|excerpts|extracts)\b|\bnot (?:been )?translated", " ".join(text.split("\f")[0].split())):
            print("ONLY PARTS are translated, it says there: read the first page before you say that something is not in the judgment.")
        print(f"{'TRANSLATION' if t == 'translation' else 'TRANSLATION, according to the database, which is not always right on this'}: often unofficial. Say so when you quote it, and name the original if the case has one here (search --case).")
    if "United Nations War Crimes Commission" in str(hit.get("source")) or re.search(
            r"(?i)\bsummary\b|\bsynopsis\b|\(report\)|\breview (?:of|and)\b", f"{hit.get('title')} {hit.get('caseName')} {hit.get('caseName_en')}"):
        print("A REPORT, SUMMARY OR REVIEW, by its title or source, not the judgment itself, whatever its type says.")
    if whole and (s := tidy(hit.get("abstract"))) and len(s) > 40:
        print(f"The database's own summary, not the court's words: {s[:500]}{'...' if len(s) > 500 else ''}")
    if hit.get("judicialDocumentType") in ("submission", "arrest_warrant_indictment"):
        print("ONE PARTY'S PAPER, not a decision: say so, above all about a person who was acquitted or never tried.")
    elif whole:
        if found := later(text, str(hit.get("externalId") or "")):
            print("READ THIS FIRST: the document's own first or last pages point to other decisions in the case, to an appeal, or say whether it stands:")
            for x in found:
                print(f"  \"{x}\"")
        print(("An appeal or supreme court, by its name" if appeal_court(hit) and not stage(hit) else "On appeal" if "appeal" in stage(hit) else "At first instance" if "trial" in stage(hit) else "Stage not entered")
              + ": before you give this as the law or the outcome, look for a later judgment in the case, here (search --case) and elsewhere.")


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    a.told_pages = 0
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
    else:
        hit = find_document(a.target.pop(0) if a.target else "")
        print(line(hit, listed=False))
        print(f"Cite with its permanent link: {lt.purl(hit['slug'])}")
        url, gone = lt.purl(hit["slug"]) + "pdf/", reader.cache_dir() / "docs" / f"{hit['slug']}.none"
        got = None
        if not (gone.is_file() and time.time() - gone.stat().st_mtime < reader.TTL):
            try:
                got = lt.paced(reader.fetch, hit["slug"], url)
            except SystemExit as e:
                if not re.match(r"HTTP 5|Could not reach", str(e)):
                    raise
                raise SystemExit(f"COULD NOT READ: the site failed ({str(e)[:60]}). The document may well be there. Try once more later, or give the user {lt.purl(hit['slug'])}")
            if not got:
                reader.write(gone, "")
        if not got:
            raise SystemExit(f"NO PDF for this entry, though the database lists it: some have none. Look for another copy (search --case), or give the user {lt.purl(hit['slug'])}")
        a.pdf, text = got
        a.text_file, a.told_pages = reader.text_file(a.pdf), hit.get("numberOfPages") or 0
        about(hit, a.cmd == "get", text)
        if a.cmd == "get":
            show_dates(hit, text)
    a.scan = pt.is_scan(text)
    a.ocr = not a.scan and pt.is_ocr(a.pdf, text)
    a.broken = a.ocr and broken(text)
    a.unreadable = not a.scan and unreadable(text)
    reader.warn_scan(a.pdf, text, False)
    if a.unreadable and a.cmd in ("para", "grep"):
        raise SystemExit("NOT SEARCHED: nothing can be found in this text, whatever the document says. Read its pages as images, or look for another copy (search --case).")
    if not a.scan and not a.unreadable:
        if warning := notes.twice(text):
            print(warning)
        if a.ocr:
            print(f"SCANNED PAGES: the text is machine-read and can have errors, and whole lines can be missing: a `grep` without hits proves nothing. "
                  f"Check a quotation against the page image (pdftoppm -r 110 -png -f N -l N {a.pdf}).")
        if a.broken:
            print("BROKEN WORDS: the machine reading has put spaces inside words. `grep` looks past them; quote only from the page image.")
        empty = [i + 1 for i, p in enumerate(text.split("\f")[:-1]) if len(re.findall(r"\w", PURL_LINE.sub("", p))) < 15]
        if empty:
            print(f"PAGES WITHOUT TEXT: {len(empty)} of the {text.count(chr(12))}, namely PDF page {', '.join(map(str, empty[:20]))}{' ...' if len(empty) > 20 else ''}. "
                  "Blank, or a picture: `grep` cannot see them.")
        for gap in missing_pages(text) if a.cmd != "para" else []:
            print(f"PAGES MISSING: {gap}. What stood between is not in this copy: say so, and do not conclude that the document lacks something.")
        if len(_RTL.findall(text)) > 1000:
            print("ARABIC OR HEBREW: the PDF's text can use look-alike letters and place marks oddly. Check a quotation against the page image.")
    return text


def few(text: str) -> str:
    """A warning when the numbers found are few for the document's length: a list, or long sections."""
    runs, pages = pt.parts(text), text.count("\f")
    if not runs or pages < 4 or max(map(len, runs)) >= min(40, 1.5 * pages):
        return ""
    run = max(runs, key=len)
    if len(runs) == 1 and len(pt.missing(run)) <= 0.2 * len(run) and text.count("\f", run[0][1], run[-1][1]) >= 0.6 * pages:
        return "LONG SECTIONS: the numbers are few but run through the whole document, so they are probably its own. Cite the number together with the page."
    return "FEW NUMBERS for a document of this length: they are probably a list, or its chapters. Look before you cite them as paragraphs; else cite the page."


def cmd_get(a) -> None:
    text = open_doc(a)
    pages = text.count("\f")
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  ({pages} pages, {len(text.split())} words)")
    if (told := a.told_pages) and told != pages:
        print(f"(The database says {told} pages; the PDF has {pages}. Its count is often another: look at the last page to see that the document ends there.)")
    if a.scan:
        print("There is nothing to search in this text: no `para` and no `grep`.")
        return
    if a.unreadable:
        print("No `para` and no `grep` for this document: the letters are not in its text.")
        return
    print(pt.numbering(text))
    if (runs := pt.parts(text)) and (rest := endings(text, runs[max(pt._main(text, 0, runs), 0)][-1][1])):
        print("AFTER THE NUMBERED PARAGRAPHS, to be cited by page: " + "; ".join(f"\"{h[:80]}\" (PDF p. {text.count(chr(12), 0, at) + 1})" for at, h in rest[:8]) + (" ..." if len(rest) > 8 else ""))
    first = next(((i, n) for i, n in enumerate(pt.printed_pages(text)[:6]) if n), None)
    if first and first[1] - first[0] > 6:
        print(f"PAGES FROM A BOOK OR LAW REPORT: PDF page {first[0] + 1} is printed page {first[1]}. The first and last page can belong to another case: see where this one begins and ends.")
    if quoted_numbers(text):
        print("The numbered paragraphs in it belong to another text that it quotes. Cite its own sections (2.1, 2.2) and the page.")
    if warning := few(text):
        print(warning)
    if not pt.parts(text):
        print("Read it with `grep` and `page`, and cite the page" + (" (a short document: read it whole)." if text.count("\f") < 4 else "."))


def headings_before(text: str, start: int, end: int) -> list[str]:
    """The headings that stand right above a paragraph, at the end of what lies between it and the one before: short
    lines of their own, without a full stop ("Third count: crimes against humanity by murder")."""
    out = []
    for block in reversed(re.split(r"\n\s*\n|\f", text[start:end])[1:]):
        flat = " ".join(block.split())
        if not flat or PURL_LINE.match(flat) or flat.startswith("[in the margin:") or pt._furniture(flat, text):
            continue
        if len(flat) > 160 or re.search(r"[.;:,!?)\]\"”»]$", flat) or flat.startswith("[fn") or not re.match(r"[\W\d]*[A-ZÀ-ÖØ-ÞŠŽČĆĐ]", flat) or len(re.findall(r"[^\W\d_]", flat)) < 4:
            break
        out.insert(0, block.strip("\n"))
    return out[-4:]


def under_headings(text: str, out: str, part: int) -> str:
    """The headings of each paragraph shown, above it: in the text they are the end of the paragraph before."""
    runs = pt.parts(text)
    if not runs or part > len(runs):
        return out
    run = runs[part - 1 if part else max(pt._main(text, 0, runs), 0)]
    shown = {int(n) for n in re.findall(r"(?m)^\[para\. (\d+),", out)}
    for (n, a), (m, b) in zip([(0, run[0][1])] + run, run):
        if not {n, m} & shown:
            continue
        for h in headings_before(text, a, b):
            flat = " ".join(h.split())
            out = re.sub(rf"\[heading: {re.escape(flat)}\]\n?", "", out)
            if n in shown:  # not at the end of the paragraph before
                at = out.find(f"[para. {n},")
                upto = out.find(f"[para. {m},") if m in shown else len(out)
                cut = out.rfind(h, at, upto)
                if cut > 0:
                    out = out[:cut].rstrip("\n") + "\n" + (f"[next heading: {flat}]" if m not in shown else "") + "\n" + out[cut + len(h):].lstrip("\n")
            if m in shown:
                at = out.find(f"[para. {m},")
                out = out[:at] + f"[heading above: {flat}]\n" + out[at:]
    return out


TABLE = ("[TABLE of several columns: a name that runs over two lines, or stands alone in its row, can come beside the wrong column, and an empty cell leaves no trace. "
         "See on the page image what belongs together]")


def tabular(out: str) -> bool:
    return sum(x.count(" | ") >= 2 for x in out.split("\n")) >= 2


def cmd_page(a) -> None:
    out = io.StringIO()
    with redirect_stdout(out):
        reader.cmd_page(a)
    print(out.getvalue(), end="")
    if tabular(out.getvalue()):
        print("\n" + TABLE)


def marked_end(text: str, out: str, part: int) -> str:
    """Where the last numbered paragraph ends inside what is shown of it."""
    runs = pt.parts(text)
    if not runs or part > len(runs):
        return out
    run = runs[part - 1 if part else max(pt._main(text, 0, runs), 0)]
    at = out.find(f"[para. {run[-1][0]},")
    for place, _ in endings(text, run[-1][1])[:1] if at >= 0 else []:
        line = text[place:].split("\n", 1)[0]
        if (here := out.find("\n" + line, at)) > 0:
            return out[:here] + "\n[THE NUMBERED PARAGRAPHS END HERE: cite what follows by its page]" + out[here:]
    return out


def cmd_para(a) -> None:
    """As reader.cmd_para, with the footnotes that a paragraph refers to."""
    spec = a.target.pop()
    text = open_doc(a)
    for i, (lo, hi) in enumerate(pt.ranges(spec)):
        out = under_headings(text, pt.para_text(text, lo, hi, part=a.part, note=not i, tidy=True), a.part)
        out = marked_end(text, out, a.part)
        if notes.both_languages(out):
            print("\n" + notes.MIXED)
        elif sum(" | " in x for x in out.split("\n")) >= 4:
            print("\n[COLUMNS: \" | \" stands between two columns, or the cells of a table. A line without it belongs to one of the two, and it does not show which: "
                  "read the page image before you quote]")
        if len(out) > reader.MOST:
            out = out[:reader.MOST].rsplit("\n", 1)[0] + "\n[CUT HERE: ask for fewer paragraphs at a time, or go on with `page`.]"
        print("\n" + out)
    if warning := few(text):
        print(f"\n[{warning}]")


def grep_broken(text: str, words: list[str], limit: int) -> None:
    phrase = re.sub(r"\W", "", lt.fold(" ".join(words)))
    if len(phrase) < 4:
        raise SystemExit("Give a longer phrase: this text has broken words, so it is searched without its spaces.")
    printed = pt.printed_pages(text)
    at = [i for i, c in enumerate(text) if c.isalnum()]
    flat = "".join(lt.fold(text[i])[:1] or " " for i in at)
    hits = [m.start() for m in re.finditer(re.escape(phrase), flat)]
    print(f"\n{pt.times(len(hits))}, looking past the broken words" + (f"; the first {limit} (--limit N):" if len(hits) > limit else ":"))
    for h in hits[:limit]:
        cut = re.sub(r"\s+", " ", text[at[max(h - 80, 0)]:at[min(h + len(phrase) + 80, len(at) - 1)]])
        n = text.count("\f", 0, at[h])
        print(f"  - PDF page {n + 1}{f', printed page {printed[n]}' if printed[n] else ''}: ...{cut}...")


def cmd_grep(a) -> None:
    words = a.target if a.file else a.target[1:]
    a.target = a.target[:1]
    text = open_doc(a)
    if a.scan:
        raise SystemExit("NOT SEARCHED: this scan has no text. Read its pages as images.")
    if a.broken:
        grep_broken(text, words, a.limit)
        return
    if text.count(chr(0x6CC)) > text.count(chr(0x64A)):  # the font's Persian forms of the Arabic yeh, heh and kaf
        words = [w.translate({0x64A: 0x6CC, 0x647: 0x6BE, 0x643: 0x6A9} if text.count(chr(0x6A9)) > text.count(chr(0x643)) else {0x64A: 0x6CC, 0x647: 0x6BE}) for w in words]
    if few(text).startswith("FEW") or not pt.parts(text):
        # Neither list numbers nor headings help to find a passage here, and a heading from far above misleads.
        with_all = pt.excerpts, pt.parts
        pt.excerpts, pt.parts = (lambda *x, **k: with_all[0](*x, **{**k, "heads": False})), lambda *x, **k: []
        try:
            reader.grep_in(text, words, a.limit)
        finally:
            pt.excerpts, pt.parts = with_all
    else:
        reader.grep_in(text, words, a.limit)
    if a.ocr and len(re.sub(r"\W", "", " ".join(words))) > 5:  # shorter ones turn up across the ends of other words
        print("\nMachine-read text, so the same without regard to spaces (\"popu latio n\"):", end="")
        grep_broken(text, words, a.limit)


# ---------------------------------------------------------------------------


def positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("give 1 or more")
    return n


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="icl_national.py", description="National courts' cases on international crimes")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="documents by country, case, court, title, date and words")
    s.add_argument("words", nargs="*", help='words in the text or the entry; "a phrase" in quotation marks')
    s.add_argument("--country", type=country, help="English name")
    s.add_argument("--case", help="a name or number, wherever it is entered")
    s.add_argument("--court", help="words that stand together in the court's name (Koblenz)")
    s.add_argument("--title", help="words that stand together in the title")
    s.add_argument("--type", action="append", choices=[*lt.TYPES, "any"], help="default: all, since many judgments have none entered")
    s.add_argument("--since", type=day, help="a year or YYYY-MM-DD")
    s.add_argument("--until", type=lambda x: day(x, True))
    s.add_argument("--lang", choices=[*LANGUAGES, "any"], default="any")
    s.add_argument("--sort", choices=("relevance", "newest", "oldest"))
    s.add_argument("--limit", type=positive, default=20)
    s.add_argument("--page", type=positive, default=1)
    s.set_defaults(run=cmd_search)
    sub.add_parser("countries", help="which countries the database has, and how much").set_defaults(run=cmd_countries)
    g = sub.add_parser("get", help="fetch a document by its code or link")
    g.add_argument("target", nargs="*")
    reader.document_options(g, ())
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, (), cmd_grep)
    sub.choices["para"].set_defaults(run=cmd_para)
    sub.choices["page"].set_defaults(run=cmd_page)
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    if a.cmd == "search" and a.limit > MOST:
        raise SystemExit("At most 100 at a time: go on with --page.")
    a.run(a)


# One document is one file in one language here: no --lang for the reading commands.
reader.document_options = lambda d, languages: d.add_argument("--file", help="a PDF the user has, instead of the document")
reader.configure("icl-national", VERSION, open_doc)

if __name__ == "__main__":
    main()
