#!/usr/bin/env python3
"""
zotero_book.py — make a Zotero item for an nb.no item from its catalogue
record.

    python zotero_book.py --id URN:NBN:no-nb_digibok_2008051600041 --out <dir>

What it produces:

    <out>/AUTHOR_TITLE_(YEAR).rdf         — Zotero RDF: the item, with the
                                            nb.no page as a Web Link titled
                                            "eBok (nb.no)".
    <out>/AUTHOR_TITLE_(YEAR).pdf         — nb.no's own PDF, attached to the
                                            item, where nb.no offers a
                                            download (nb_file.py).
    <out>/AUTHOR_TITLE_(YEAR).zotero.json — the same item as Zotero JSON,
                                            for direct import with Zoteus.

The Zotero "URL" metadata field is intentionally left blank: the only link
to nb.no is the Web Link attachment. The item itself needs only the open
catalogue, so it can be made from anywhere, whatever the access class.

nb_pages.py imports the metadata and id helpers from here.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Make the sibling zotero_rdf module importable regardless of the
# directory we're invoked from.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import zotero_rdf   # noqa: E402  (after sys.path mutation)


# ---------------------------------------------------------------------------
# Normalized metadata
# ---------------------------------------------------------------------------

@dataclass
class Creator:
    """A person or organisation associated with the book.

    creator_type:  "author" (default), "editor", "translator", "contributor".
    """

    surname: str = ""
    given: str = ""
    organization: str = ""    # used when surname/given are empty
    creator_type: str = "author"

    @property
    def is_person(self) -> bool:
        return bool(self.surname or self.given)


@dataclass
class NormalizedBook:
    """The book metadata nb.no gives us, before it becomes a Zotero item."""

    title: str
    short_title: str = ""
    subtitle: str = ""
    creators: List[Creator] = field(default_factory=list)
    publisher: str = ""
    place: str = ""
    year: str = ""                  # ISO year as string ("1890")
    date: str = ""                  # full ISO date when known ("1870-08-17");
                                    # newspaper issues have one, books do not
    language: str = ""              # ISO 639 code, two- or three-letter
    isbn: str = ""
    num_pages: str = ""             # string to allow "[358]" etc.
    abstract: str = ""
    series: str = ""
    volume: str = ""                # the part number: "1" for "B. 1"
    edition: str = ""
    extra: str = ""                 # Zotero's Extra field
    issue_id: str = ""              # what tells this issue or volume from others
                                    # with its title and date ("46-720-2")
    thesis_type: str = ""           # set for a thesis: "PhD-avhandling" …
    university: str = ""


# The plugin's version (plugin.json); tests/nbno checks that they agree.
VERSION = "3.2.6"
USER_AGENT = f"nbno-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"


def _request(url: str, headers: Optional[Dict[str, str]] = None) -> urllib.request.Request:
    """A GET request with the skill's own User-Agent (never Python's
    default "Python-urllib/…", which some hosts refuse; see CLAUDE.md)."""
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})


# A subtitle inside nb.no's main title: after the first colon and a space
# ("Øvingsoppgaver i strafferett : Veiledninger …", "Colombia: olje …"), or
# after a spaced dash ("Krigens folkerett - eksempler fra historien"), but
# not one between numbers ("for 5. - 7. klasse") and only after two words or
# more ("EF - EØS forsikring", "H - Historie" are not main titles). Survey of
# ~2000 nb.no records, 2026-12-03.
_COLON_SUB = re.compile(r"\s*:\s")
_DASH_SUB = re.compile(r"(?<![\d.])\s[-–—]\s(?!\d)")


def short_title(main: str, subtitle: str = "") -> str:
    """The main title, for a title with a subtitle; else "". nb.no's own
    subtitle field wins: then the main title is the short title as it
    stands, and the split is only for titles without one (maintainer's
    decision 2026-12-03)."""
    main = main.strip()
    if subtitle:
        return main
    if m := _COLON_SUB.search(main):
        return main[:m.start()].strip()
    if (m := _DASH_SUB.search(main)) and len(main[:m.start()].split()) >= 2:
        return main[:m.start()].strip()
    return ""


# Fields and creator types Zotero's Thesis type takes (Zotero schema).
_THESIS_FIELDS = ("title", "shortTitle", "creators", "thesisType", "university",
                  "place", "date", "numPages", "language", "abstractNote", "extra")
_THESIS_CREATORS = ("author", "contributor")


def book_to_item(book: NormalizedBook) -> dict:
    """The Zotero item (Zotero's own JSON) for a book. A thesis is a Zotero
    Thesis, as in the group library; every other nb.no item type is a Book
    (Zotero has no "newspaper issue" type). The URL field stays empty by
    design — the nb.no link is a Web Link attachment."""
    creators = []
    for c in book.creators:
        if c.surname and c.given:
            creators.append({"creatorType": c.creator_type,
                             "firstName": c.given, "lastName": c.surname})
        elif c.is_person or c.organization:
            creators.append({"creatorType": c.creator_type,
                             "name": c.surname or c.given or c.organization})
    title = book.title.strip()
    if book.subtitle:
        title = f"{title}: {book.subtitle.strip()}"
    fields = {
        "title": title,
        # the main title when there is a subtitle, as in the group library
        # ("Delegering: Et kritisk bidrag …" -> "Delegering")
        "shortTitle": book.short_title or short_title(book.title, book.subtitle),
        "creators": creators,
        "series": book.series,
        "volume": book.volume,
        "edition": book.edition,
        "place": book.place,
        "publisher": book.publisher,
        "date": book.date or book.year,
        "numPages": book.num_pages,
        "language": book.language,
        "ISBN": book.isbn,
        "abstractNote": book.abstract,
        "extra": book.extra,
    }
    if book.thesis_type:
        # Thesis has no publisher, edition, series or ISBN field: the
        # university takes the publisher's place, the ISBN goes in Extra
        # (Zotero reads "ISBN: …" from there), and creators other than
        # authors become contributors.
        fields["thesisType"] = book.thesis_type
        fields["university"] = book.university or book.publisher
        fields["creators"] = [dict(c, creatorType=c["creatorType"] if c["creatorType"] in _THESIS_CREATORS
                                   else "contributor") for c in creators]
        if book.isbn:
            fields["extra"] = "\n".join(x for x in (f"ISBN: {book.isbn}", book.extra) if x)
        item = {"itemType": "thesis"}
        item.update({k: fields[k] for k in _THESIS_FIELDS if fields.get(k)})
        return item
    item = {"itemType": "book"}
    item.update({k: v for k, v in fields.items() if v})
    return item


# ---------------------------------------------------------------------------
# ID handling
# ---------------------------------------------------------------------------

_URN_PREFIXES = ("URN:NBN:no-nb_", "urn:nbn:no-nb_", "urn:nbn:no-nb:", "no-nb_")
# One page's URN: the item's id and the canvas name (_0033, _C1, _I1).
_PAGE_URN_RE = re.compile(
    r"^(digibok_\d{13}|digitidsskrift_\d{13}_\d{3})_(\d{4}|[CI]\d)$")
# Underscores are part of many real ids, not just a separator after the
# type: newspapers are digavis_aftenposten_morgen_1_20150107_156_7_2 and
# journals digitidsskrift_2021052683055_001.
# Item types with no printed text worth reading (posters are digifoto ids).
PICTURE_TYPES = ("digikart_", "digifoto_", "digimanus_")

_TYPE_RE = re.compile(
    r"^(digibok|digavis|digifoto|digitidsskrift|digikart|digimanus|"
    r"digiprogramrapport|digistorting|pliktmonografi|pliktperiodika|pliktavlevering)_[0-9A-Za-z_-]+$"
)


# nb.no's own record number: 32 hex digits, in www.nb.no/items/<hash> links.
_HASH_RE = re.compile(r"^(?:https?://(?:www\.)?nb\.no/(?:nbweb/)?items/)?([0-9a-f]{32})(?:[/?#].*)?$")


def resolve_hash(item_hash: str, timeout: float = 30.0) -> str:
    """The URN behind an nb.no/items/<hash> link, from the open catalogue."""
    req = _request(f"https://api.nb.no/catalog/v1/items/{item_hash}",
                   headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            blob = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        raise SystemExit(f"ERROR: nb.no's catalogue has no item {item_hash} (HTTP 404). "
                         "Check the link.")
    md = blob.get("metadata") or {}
    urn = (md.get("identifiers") or {}).get("urn") or ""
    if not urn:
        raise SystemExit(f"ERROR: {md.get('title') or item_hash!r} is not digitised at nb.no: "
                         "there are no pages to read.")
    print(f"[id] {item_hash} = {urn}: {md.get('title')}", file=sys.stderr)
    return urn


def normalise_id(raw: str) -> str:
    """The canonical id from an id, a URN, or an nb.no link with either a URN
    or the catalogue's hash (looked up)."""
    s = raw.strip()
    if re.match(r"(?:www\.|urn\.)?nb\.no/", s):
        s = "https://" + s
    page = re.search(r"[?&]page=(\d+)", s)
    if page:
        print(f"[id] the link points to page={page.group(1)}, which is not used here: "
              "choose pages with --pages or --start/--stop", file=sys.stderr)
    found = _HASH_RE.match(s)
    if found:
        s = resolve_hash(found.group(1))
    elif s.startswith("http") and "no-nb_" in s:
        s = re.split(r"[?#/]", s.split("no-nb_", 1)[1])[0]
    for p in _URN_PREFIXES:
        if s.startswith(p):
            s = s[len(p):]
            break
    if s.startswith("http"):
        raise SystemExit(
            "ERROR: no item in this link. Use a link to the item's own page, "
            "or click 'Referere/Sitere' on nb.no and paste the URN."
        )
    one = _PAGE_URN_RE.match(s)
    if one:
        s = one.group(1)
        print(f"[id] this names one page, canvas _{one.group(2)}, of {s}", file=sys.stderr)
    if not _TYPE_RE.match(s):
        raise SystemExit(
            f"ERROR: '{s}' is not a canonical nb.no media ID. Expected a type "
            "prefix followed by the item key, e.g. 'digibok_2008051600041', "
            "'digavis_aftenposten_morgen_1_20150107_156_7_2' or "
            "'digitidsskrift_2021052683055_001'."
        )
    return s


def urn_form(canonical_id: str) -> str:
    return f"URN:NBN:no-nb_{canonical_id}"


def items_page_url(canonical_id: str) -> str:
    """Public web URL for the items page (used as the Web Link target)."""
    return f"https://www.nb.no/items/{urn_form(canonical_id)}"


# ---------------------------------------------------------------------------
# nb.no metadata fetch
# ---------------------------------------------------------------------------

# nb.no's MARC "cre" / "aut" role codes that count as primary creators.
_AUTHOR_ROLES = {"aut", "cre"}
# "red" (redaktør) is nb.no's own code, often alone: Eckhoff, Rettskildelære
# 4. utg. (digibok_2009010704007) gives Helgesen only "red", the 5. utg.
# "red" + "edt".
_EDITOR_ROLES = {"edt", "red"}
_TRANSLATOR_ROLES = {"trl"}


# ISO 639-2/B → Zotero language tag. Zotero accepts plain ISO 639-2 codes,
# but a few popular ones translate to two-letter forms for prettier display.
_LANG_TO_ZOTERO = {
    # The group library's forms for bokmål and nynorsk.
    "nob": "nb-NO",
    "nno": "nn-NO",
    "nor": "no",
    "eng": "en",
    "dan": "da",
    "swe": "sv",
    "ger": "de",
    "fra": "fr",
    "spa": "es",
    "ita": "it",
    "rus": "ru",
    "lat": "la",
}


def fetch_nb_metadata(canonical_id: str, timeout: float = 30.0) -> dict:
    """Hit api.nb.no for the JSON metadata blob.

    The endpoint needs no auth, but `accessInfo` is IP-dependent: the same
    Bokhylla item reports viewability NONE from abroad and ALL from Norway.
    The user's loan shows only to nb.no's own viewer, never here.
    """
    url = f"https://api.nb.no/catalog/v1/items/{urn_form(canonical_id)}"
    headers = {"Accept": "application/json"}
    req = _request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        raise SystemExit(f"ERROR: nb.no's catalogue has no item {canonical_id} (HTTP 404). Check the id.")


def _squash(value: Optional[str]) -> str:
    """Trim and collapse internal whitespace (nb.no emits double spaces where
    a non-sorting article was marked up)."""
    return " ".join((value or "").split())


def _split_name(name: str) -> Tuple[str, str]:
    """nb.no usually gives "Surname, Given" — split on the first comma."""
    if "," in name:
        surname, given = name.split(",", 1)
        return surname.strip(), given.strip()
    return name.strip(), ""


def _edition(value: Optional[str]) -> str:
    """Zotero Edition from `originInfo.edition`: the leading number when
    there is one ("5. utg. [redigert av] Jan E. Helgesen" -> "5", "[2.
    utg.]" -> "2", "6. utgave" -> "6"), else the text verbatim ("Ny utg.",
    "Rev. utg.") so the user can see it in Zotero and decide whether to
    replace it with a number, delete it or keep it."""
    m = re.match(r"\s*\[?\s*(\d{1,3})(?!\d)", value or "")
    return str(int(m.group(1))) if m else _squash(value)


# A thesis is catalogued with a note that begins with its kind: "Avhandling
# (ph.d.) - Universitetet i Bergen, 2024", "Avhandling (dr.juris) -
# Universitetet i Oslo, 2007", "Masteroppgave i helsefag - Universitetet i
# Tromsø, 2009", "Hovedoppgave - Kongsberg ingeniørhøgskole, 1990"; records
# from about 2018 on also have the genre "theses". A trade edition says
# "Revidert utg. av forfatterens avhandling …" and stays a book (survey of
# ~120 nb.no records, 2026-12-03).
_THESIS_NOTE = re.compile(
    r"^(Avhandling|Doktoravhandling|Masteroppgave|Hovedoppgave|Magistergradsavhandling)\b"
    r"\s*(?:\(([^)]*)\))?([^–-]*?)\s*(?:[–-]\s*|(?=[A-ZÆØÅ]))(.*)$")


def thesis_from_notes(notes: List[str]) -> Tuple[str, str]:
    """(thesis type, university) from nb.no's notes; ("", "") for a book.
    The type follows the group library: "PhD-avhandling" for ph.d.,
    "Doktoravhandling (dr.juris)" for the older doctorates, otherwise the
    note's own words ("Masteroppgave i helsefag")."""
    for note in notes:
        m = _THESIS_NOTE.match(_squash(note))
        if not m:
            continue
        kind, degree, words, rest = m.groups()
        degree = _squash(degree)
        if re.fullmatch(r"(?i)ph\.?\s?d\.?", degree):
            ttype = "PhD-avhandling"
        elif degree:
            ttype = f"Doktoravhandling ({degree})"
        else:
            # "Hovedoppgave ved NTH, …": the institution follows "ved"
            ttype = _squash(re.sub(r"\s+(?:ved|fra|frå)\s*$", "", f"{kind} {words}"))
        # "Universitetet i Bergen, 2024", "Norges teknisk-naturvitenskapelige
        # universitet, Institutt for fysikk, Trondheim, 2019",
        # "Universitetet for miljø- og biovitenskap, Ås. 2012": the first part.
        university = re.split(r"\s*[,.]\s+|,", rest.strip(" ."), maxsplit=1)[0].strip()
        if re.fullmatch(r"\d{4}", university):
            university = ""
        return ttype, university
    return "", ""


# "395 s. fig.", "VIII, 150 s.", "XIII + 242 s.", "[16], 563 s.", "157 sider"
_EXTENT = re.compile(r"(?:(?:[ivxlc]+|\[\d+\])\s*[,+]\s*)?(\d+)\s*(?:s\.|s\b|sider\b|pages\b|p\.)", re.I)


def printed_pages(extent) -> str:
    """The last printed page number in the catalogue's extent, "" unless it
    gives a single one ("366, 84 s.", "S. 65-120", "61 bl.", "5 b." do not)."""
    m = _EXTENT.match(_squash(extent)) if isinstance(extent, str) else None
    return m.group(1) if m else ""


def normalize_metadata(api_blob: dict) -> NormalizedBook:
    """Translate the nb.no JSON response into our NormalizedBook."""
    md = api_blob.get("metadata", {}) or {}
    title_infos = md.get("titleInfos") or []
    # `titleInfos[0].title` is the *sort* form: MODS strips a leading
    # non-sorting article into it, so "En bryggesjauers bekjennelser"
    # (digibok_2014050705024) arrives as "bryggesjauers bekjennelser" while
    # `metadata.title` keeps the article. The two agree for the vast
    # majority of items, so prefer the full form whenever it merely adds a
    # prefix, and keep the titleInfos form otherwise (it is the one that
    # excludes the subtitle).
    ti_title = _squash(title_infos[0].get("title") if title_infos else "")
    full_title = _squash(md.get("title"))
    subtitle = _squash(title_infos[0].get("subTitle")) if title_infos else ""
    if ti_title and full_title and ti_title != full_title \
            and full_title.endswith(ti_title):
        title = full_title
    else:
        title = ti_title or full_title

    creators: List[Creator] = []
    for p in md.get("people") or []:
        roles = {r.get("name", "") for r in p.get("roles") or []}
        if roles & _EDITOR_ROLES:
            kind = "editor"
        elif roles & _TRANSLATOR_ROLES:
            kind = "translator"
        elif roles & _AUTHOR_ROLES or not roles:
            # nb.no often omits roles on co-authors; treat as author by default.
            kind = "author"
        else:
            kind = "contributor"
        surname, given = _split_name(p.get("name", ""))
        if surname or given:
            creators.append(Creator(
                surname=surname, given=given, creator_type=kind
            ))

    origin = md.get("originInfo") or {}
    year = (origin.get("issued") or "").strip()
    # Newspaper issues carry `issued` as YYYYMMDD ("18700817"); books carry
    # a plain year. Keep `year` a year (basename, sorting) and put the full
    # ISO date in `date` for Zotero's date field. `issuedUntouched` is not
    # used: for serials it is the run's *start* year, not this issue's.
    date = ""
    m8 = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", year)
    if m8:
        date = "-".join(m8.groups())
        year = m8.group(1)
    publisher = (origin.get("publisher") or "").strip()
    urn = _squash((md.get("identifiers") or {}).get("urn"))
    # A newspaper's "edition" is year-issue-part ("46-314-2"), not an edition.
    edition = "" if "_digavis_" in urn else _edition(origin.get("edition"))
    # The volume of a multi-volume work: nb.no's part number, from its first
    # digit on ("B. 1" -> "1", "4 B" and "9a" as they are). Users tidy the rest.
    part = _squash(str(title_infos[0].get("partNumber") or "")) if title_infos else ""
    digit = re.search(r"\d", part)
    volume = part[digit.start():] if digit else part
    # The volume's own title ("Norges nuværende Statsforfatning", vol. 2 3 of
    # Norges offentlige Ret), by which the work is cited.
    part_name = _squash(title_infos[0].get("partName")) if title_infos else ""
    if part_name and "_digibok_" in urn and part_name not in (title, subtitle):
        subtitle = f"{subtitle}. {part_name}" if subtitle else part_name
    place = _pick_place(md.get("geographic") or {})

    lang_code = ""
    for entry in md.get("languages") or []:
        code = (entry.get("code") or "").strip().lower()
        if code:
            lang_code = _LANG_TO_ZOTERO.get(code, code)
            break

    # nb.no reports modern books under `isbn13` and older ones under `isbn10`
    # or `isbn`; each may be a bare string rather than a list (iterating a string
    # would otherwise yield its first character).
    isbn = ""
    identifiers = md.get("identifiers") or {}
    for key in ("isbn13", "isbn10", "isbn"):
        raw_isbn = identifiers.get(key)
        if not raw_isbn:
            continue
        if isinstance(raw_isbn, str):
            isbn = raw_isbn.strip()
        else:
            for ident in raw_isbn:
                isbn = ident.strip() if isinstance(ident, str) else str(ident)
                break
        if isbn:
            break

    # `pageCount` counts the scans, covers included: only a fallback.
    num_pages = printed_pages((md.get("physicalDescription") or {}).get("extent"))
    pc = md.get("pageCount")
    if not num_pages and isinstance(pc, int) and pc > 0:
        num_pages = str(pc)

    thesis_type, university = thesis_from_notes(
        [n for n in md.get("notes") or [] if isinstance(n, str)])
    if not thesis_type and "theses" in (md.get("genres") or []):
        thesis_type = "Avhandling"
    extras = []
    urn = (md.get("identifiers") or {}).get("urn")
    if urn:
        extras.append(f"URN: {urn}")
    return NormalizedBook(
        title=title,
        subtitle=subtitle,
        creators=creators,
        publisher=publisher,
        place=place,
        year=year,
        date=date,
        edition=edition,
        volume=volume,
        language=lang_code,
        isbn=isbn,
        num_pages=num_pages,
        extra="\n".join(extras),
        issue_id=issue_id_of(urn),
        thesis_type=thesis_type,
        university=university,
    )


# ---------------------------------------------------------------------------
# Filename construction
# ---------------------------------------------------------------------------

_NO_PLACE = {"S.l.", "s.l.", "[S.l.]"}   # "sine loco" — no real value


def _pick_place(geo: dict) -> str:
    """One publication place from nb.no's `geographic` block.

    Books give `placeString: "Oslo"`. Newspapers give the whole hierarchy,
    `"Norge;Oslo;;Oslo;;;;"`, with `city` alongside. Prefer `city`, then
    the most specific (last) non-empty segment of `placeString`.
    """
    city = (geo.get("city") or "").strip()
    if city and city not in _NO_PLACE:
        return _unbracket(city)
    segments = [seg.strip() for seg in (geo.get("placeString") or "").split(";")]
    segments = [seg for seg in segments if seg and seg not in _NO_PLACE]
    return _unbracket(segments[-1]) if segments else ""


def _unbracket(place: str) -> str:
    """"[Bergen]" -> "Bergen": the cataloguer's brackets mark a place taken
    from outside the book; the group library writes the place plain. A
    doubtful place ("[Oslo?]") keeps its brackets."""
    m = re.fullmatch(r"\[([^\[\]?]+)\]", place)
    return m.group(1).strip() if m else place


_FS_SAFE = re.compile(r"[^A-Za-z0-9._\-()]+")
_TRANSLIT = str.maketrans({
    "æ": "ae", "Æ": "Ae", "ø": "oe", "Ø": "Oe", "å": "aa", "Å": "Aa",
    "ß": "ss", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th",
})


def _slug(s: str, maxlen: int = 60) -> str:
    """ASCII-fold + collapse to underscore-separated tokens.

    Letters with no decomposition (æ ø å) are transliterated first —
    NFKD alone turns "Jægertidende" into "Jgertidende".
    """
    s = s.translate(_TRANSLIT)
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii", "ignore").decode("ascii")
    s = _FS_SAFE.sub("_", s).strip("_")
    if len(s) > maxlen:
        s = s[:maxlen].rstrip("_")
    return s or "Untitled"


def issue_id_of(urn: Optional[str]) -> str:
    """"46-720-2" of digavis_aftenposten_null_null_19051218_46_720_2, the key
    of a journal volume or a volume of Stortingsforhandlinger (nb.no gives
    them all one title), else ""."""
    urn = urn or ""
    if m := re.search(r"digavis_.*_\d{8}_(\w+)$", urn):
        return m.group(1).replace("_", "-")
    if m := re.search(r"digitidsskrift_(\d+)_(\d+)$", urn):
        return f"{m.group(1)[-6:]}-{m.group(2)}"
    if m := re.search(r"digistorting_(.+)$", urn):
        return m.group(1).replace("_", "-")
    return ""


def compute_basename(book: NormalizedBook) -> str:
    """Compose AUTHOR_TITLE_(YEAR), filesystem-safe.

    Picks the first author's surname; falls back to the first creator of any
    kind. With no creator at all (newspaper issues, anonymous works) the
    author part is omitted rather than written as "Unknown".
    """
    surname = ""
    for c in book.creators:
        if c.creator_type == "author" and c.surname:
            surname = c.surname
            break
    if not surname:
        for c in book.creators:
            if c.is_person:
                surname = c.surname or c.given
                break
            if c.organization:
                surname = c.organization
                break
    title_for_name = book.title.split(":")[0]  # drop subtitle
    # A newspaper issue by its date: two issues of a year must not share a name.
    year = (book.date or book.year or "n.d.").strip()
    head = f"{_slug(surname, 30)}_" if surname else ""
    # Two issues of one day, or two volumes of one year, must not take each
    # other's file.
    tail = f"_{_slug(book.issue_id, 24)}" if book.issue_id else f"_b{_slug(book.volume, 12)}" if book.volume else ""
    return f"{head}{_slug(title_for_name, 60)}_({_slug(year, 10)}){tail}"


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Make a Zotero item for an nb.no item.")
    ap.add_argument("--id", required=True,
                    help="nb.no URN or canonical id (digibok_…).")
    ap.add_argument("--out", required=True, help="Folder for the files.")
    ap.add_argument("--no-pdf", action="store_true",
                    help="Leave out the PDF, also where nb.no offers a download.")
    ap.add_argument("--quality", choices=("normal", "high"), default="normal",
                    help="The PDF: 150-200 dpi, or the scan's own size (nb_file.py).")
    ap.add_argument("--library-network", action="store_true",
                    help="LIBRARY items: this runs on the user's computer, on a library's network.")
    args = ap.parse_args(argv)
    canonical = normalise_id(args.id)
    print(f"[meta] fetching nb.no metadata for {canonical}...")
    blob = fetch_nb_metadata(canonical)
    book = normalize_metadata(blob)
    base = compute_basename(book)
    author_list = ", ".join(f"{c.surname}, {c.given}".strip(", ") or c.organization
                            for c in book.creators)
    print(f"[meta] title:    {book.title}")
    print(f"[meta] authors:  {author_list or '(none)'}")
    print(f"[meta] year:     {book.date or book.year or '?'}    "
          f"publisher: {book.publisher or '?'}    place: {book.place or '?'}")
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_name = pdf_url = None
    reason = "left out (--no-pdf)"
    if not args.no_pdf:
        import nb_file   # it imports this module, so not at the top
        try:
            path, pdf_url = nb_file.download_for_item(
                canonical, blob, out_dir, base, quality=args.quality,
                page_count=nb_file.manifest_page_count(canonical)
                if "download" in ((blob.get("accessInfo") or {}).get("actions") or []) else 0,
                library_network=args.library_network)
            pdf_name = path.name
            if blob["accessInfo"].get("accessAllowedFrom") != "EVERYWHERE":
                pdf_url = None   # not a public address
        except nb_file.NotOffered as e:
            reason = str(e)
        except OSError as e:
            reason = f"the download from nb.no failed ({e}); run the command again to retry"
    zotero_rdf.write_zotero_files(
        book_to_item(book), out_dir, base,
        pdf_filename=pdf_name, pdf_url=pdf_url,
        link_url=items_page_url(canonical),
        link_title="eBok (nb.no)",
        missing_reason=f"{reason}; the item links to its page at nb.no instead",
        item_id=base.lower(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
