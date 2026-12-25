#!/usr/bin/env python3
"""
norwegian_bill.py — Norwegian preparatory works and Storting documents as
Zotero `bill` items, entered as in the group library *Norsk
henvisningsstandard for rettsvitenskapelige tekster – eksempler* (group
4308632; docs/zotero-ready.md).

Shared by regjeringen, stortinget and stortinget-historisk. The canonical
copy is shared/zotero-rdf/norwegian_bill.py; plugins carry copies
(check-shared.py).

The citation decides `code`, `billNumber`, `legislativeBody` and `session`:

    Prop. 71 L (2024–2025)      code "Prop.",          billNumber "71 L",  Stortinget
    Ot.prp. nr. 3 (1998–99)     code "Ot.prp. nr.",    billNumber "3",     Odelstinget
    NOU 2022: 8                 code "NOU",            billNumber "8"      (no body, no session)
    Innst. 450 S (2023–2024)    code "Innst.",         billNumber "450 S", Stortinget
    Innst. O. nr. 60 (1973–74)  code "Innst. O. nr.",  billNumber "60",    Odelstinget
    Dokument 8:269 S (2024–2025) code "Dokument",      billNumber "8:269 S", Stortinget

The session is written in full with an en dash ("1998–1999"). The skill
supplies the title, the date the document carries, its sponsor (ministry or
committee; none for an NOU or a Dokument 8/12) and the source's permanent
URL. Language is always "no" (maintainer, 2026-12-02).
"""
from __future__ import annotations

import re
from typing import Optional

LANGUAGE = "no"

MONTHS = {
    "januar": 1, "februar": 2, "mars": 3, "april": 4, "mai": 5, "juni": 6,
    "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11,
    "desember": 12,
}
_MONTH = "|".join(MONTHS)
_DATE = re.compile(rf"(?<!\d)(\d{{1,2}})\.?\s+({_MONTH})\s+(\d{{4}})(?!\d)", re.I)

STORTINGET, ODELSTINGET = "Stortinget", "Odelstinget"

# (pattern on the citation, code, how billNumber is made, body). Matched from
# the start of the citation, in this order (Budsjett-innst. before Innst.).
# A number may end with a dot as the old volumes print it ("Ot. prp. nr. 23.").
_N = r"(\d+)\.?"
# The older series can have a letter: "Budsjett-innst. S. nr. 120 b (1957)",
# "Innst. S. nr. 17 A". Another document than nr. 120 or nr. 17.
_NL = r"(\d+(?:\s?[A-Za-z](?![^\W\d_]))?)\.?"
# "Prop. 1 S Tillegg 1 (2024-2025)" is a document of its own.
_TILLEGG = re.compile(r"\bTillegg(?:\s*(?:nr\.?)?\s*(\d+))?", re.I)
_SERIES = [
    (rf"Prop\.?\s*{_N}\s*(LS|L|S)\b", "Prop.", "{0} {1}", STORTINGET),
    (rf"Ot\.?\s*prp\.?\s*(?:nr\.?\s*)?{_NL}", "Ot.prp. nr.", "{0}", ODELSTINGET),
    (rf"St\.?\s*prp\.?\s*(?:nr\.?\s*)?{_NL}", "St.prp. nr.", "{0}", STORTINGET),
    (rf"Meld\.?\s*St\.?\s*(?:nr\.?\s*)?{_N}", "Meld. St.", "{0}", STORTINGET),
    (rf"St\.?\s*meld\.?\s*(?:nr\.?\s*)?{_NL}", "St.meld. nr.", "{0}", STORTINGET),
    (rf"Ot\.?\s*meld\.?\s*(?:nr\.?\s*)?{_N}", "Ot.meld. nr.", "{0}", ODELSTINGET),
    (r"Budsjett-?\s*innst\.?\s*S\.?\s*(?:nr\.?\s*)?(\d+(?:\s?[A-Za-z](?![^\W\d_]))?|[IVX]+)\.?", "Budsjett-innst. S. nr.", "{0}", STORTINGET),
    (rf"Innst\.?\s*O\.?\s*(?:nr\.?\s*)?{_NL}", "Innst. O. nr.", "{0}", ODELSTINGET),
    (rf"Innst\.?\s*S\.?\s*(?:nr\.?\s*)?{_NL}", "Innst. S. nr.", "{0}", STORTINGET),
    (rf"Innst\.?\s*{_N}\s*(LS|L|S)?\b", "Innst.", "{0} {1}", STORTINGET),
    (r"Dok(?:ument|\.)?\s*(?:nr\.?\s*)?(8|12)\s*:\s*(\d+)\s*(LS|L|S)?\b", "Dokument", "{0}:{1} {2}", STORTINGET),
]
_SESSION = re.compile(r"\(\s*(\d{4})\s*(?:[-–—]\s*(\d{2}|\d{4}))?\s*\)")


EN_DASH, EM_DASH = chr(0x2013), chr(0x2014)


def _dashes(s: str) -> str:
    """Whitespace collapsed, an em dash (the old volumes: '1961—62') as an en dash."""
    return re.sub(r"\s+", " ", s.replace(EM_DASH, EN_DASH)).strip()


def _group(g: Optional[str]) -> str:
    """'023' -> '23', 'l' -> 'L', None -> ''."""
    if not g:
        return ""
    if m := re.fullmatch(r"(\d+)\s?([A-Za-z])", g):
        return f"{int(m[1])} {m[2]}"
    return str(int(g)) if g.isdigit() else g.upper()


def long_session(text: str) -> Optional[str]:
    """'(1998-99)', '(1961—62)', '(2024–2025)' -> '1998–1999' etc.; '(1911)'
    -> '1911'. None when the citation has no session."""
    m = _SESSION.search(text)
    if not m:
        return None
    y = int(m[1])
    if not m[2]:
        return str(y)
    y2 = int(m[2]) if len(m[2]) == 4 else int(str(y)[:2] + m[2])
    if y2 < y:          # 1999-00
        y2 += 100
    return f"{y}–{y2}"


def bill_fields(cite: str) -> Optional[dict]:
    """The citation's code, billNumber, legislativeBody and session, or None
    when the series is not one this module knows."""
    s = _dashes(cite)
    # An NOU issued in parts keeps its letter: "NOU 2001: 32 A" -> "32 A", as
    # lovdata-zotero maps Lovdata's nou-2001-32a. A capital standing alone, so
    # "NOU 2022: 8 Ny minerallov" is not read as part N.
    m = re.match(r"NOU\s*(\d{4})\s*:\s*(\d+)(?:\s*([A-Z])(?![^\W\d_]))?", s)
    if m:
        return {"code": "NOU", "billNumber": str(int(m[2])) + (f" {m[3]}" if m[3] else "")}
    for pat, code, fmt, body in _SERIES:
        m = re.match(pat, s, re.I)
        if not m:
            continue
        out = {"code": code, "billNumber": fmt.format(*map(_group, m.groups())).strip(),
               "legislativeBody": body}
        if t := _TILLEGG.search(s):
            out["billNumber"] += " Tillegg" + (f" {int(t[1])}" if t[1] else "")
        sess = long_session(s[m.end():])
        if sess:
            out["session"] = sess
        return out
    return None


def citation(fields: dict) -> str:
    """The short citation the fields stand for, e.g. 'Prop. 71 L (2024–2025)'.
    Not for an NOU, whose year the fields do not hold."""
    c = f"{fields['code']} {fields['billNumber']}"
    return c + (f" ({fields['session']})" if fields.get("session") else "")


def iso_date(day: str, month: str, year: str) -> str:
    return f"{int(year):04d}-{MONTHS[month.lower()]:02d}-{int(day):02d}"


def first_date(text: str) -> Optional[str]:
    """The first '9. oktober 1998' / '27 mai 1997' in text, as YYYY-MM-DD."""
    m = _DATE.search(text or "")
    return iso_date(m[1], m[2], m[3]) if m else None


def signed_date(text: str) -> Optional[str]:
    """The date a Storting document is signed with, near its end: the
    committee's 'Oslo, i næringskomiteen, den 3. juni 2025' or the
    proposers' line '10. april 2025' on its own. The last such line wins."""
    found = None
    for line in (text or "").splitlines():
        t = line.strip().strip("*").strip()
        m = (re.fullmatch(rf"Oslo,?.*?(?:den\s*)?{_DATE.pattern}\.?", t, re.I)
             or re.fullmatch(rf"{_DATE.pattern}\.?", t, re.I))
        if m:
            found = iso_date(*m.groups()[-3:])
    return found


# Abbreviations a title may end with; their period stays ("… mv.").
_ABBREV = {"mv", "mm", "osv", "ol", "etc", "jf", "jfr", "nr", "pkt", "mfl", "kap",
           "art", "ca", "dvs", "evt", "flg", "ff", "bl", "fl", "st", "prp", "meld",
           "innst", "dok", "sml", "bd", "vol", "no"}


def strip_period(title: str) -> str:
    """A final full stop dropped, as lovdata-zotero does with Lovdata's titles
    (maintainer, 2026-12-02), unless it ends an abbreviation: a word in
    _ABBREV, a word with a dot inside ("m.m.", "bl.a.", "f.eks."), or a
    single letter (an initial)."""
    t = title.rstrip()
    if not t.endswith(".") or t.endswith(".."):
        return t
    word = re.split(r"[\s(\[]", t[:-1])[-1]
    if "." in word or len(word) == 1 or word.lower() in _ABBREV:
        return t
    return t[:-1].rstrip()


def bill_item(cite: str, title: str, date: Optional[str], url: Optional[str] = None,
              sponsor: Optional[str] = None, short_title: Optional[str] = None) -> dict:
    """The Zotero item. Raises ValueError for a citation bill_fields does not
    know."""
    f = bill_fields(cite)
    if not f:
        raise ValueError(f"not a series this item maker knows: {cite!r}")
    item: dict = {"itemType": "bill", "title": strip_period(re.sub(r"\s+", " ", title).strip())}
    if sponsor:
        item["creators"] = [{"creatorType": "sponsor", "name": sponsor.strip()}]
    item.update(f)
    if date:
        item["date"] = date
    if url:
        item["url"] = url
    short = strip_period(short_title.strip()) if short_title else ""
    if short and short != item["title"]:
        item["shortTitle"] = short
    item["language"] = LANGUAGE
    return item


def file_base(cite: str) -> str:
    """A filename stem for the citation: 'Prop_71_L_2024-2025'."""
    s = _dashes(cite).replace("–", "-")
    return re.sub(r"[^\w-]+", "_", s).strip("_")[:80] or "item"
