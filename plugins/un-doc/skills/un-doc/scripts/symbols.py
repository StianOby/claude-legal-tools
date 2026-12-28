"""From an ordinary citation to UN document symbols. The result is a guess to
be tried: un_doc.py fetches it and checks the symbol printed on the document.
"""
from __future__ import annotations

import re

import wgad

ROMAN = re.compile(r"[IVXL]+")
_COMMITTEE = {
    "CCPR": r"ccpr|iccpr|human rights committee|hrc|mrk|menneskerett\w*komit\w*",
    "CESCR": r"cescr|icescr|(?:committee on )?economic,? social and cultural rights|øsk",
    "CEDAW": r"cedaw|discrimination against women|kvinne\w*komit\w*",
    "CERD": r"cerd|icerd|racial discrimination|rasediskriminering\w*",
    "CRC": r"crc|rights of the child|barnekomit\w*|barnekonvensjon\w*",
    "CRPD": r"crpd|persons with disabilities",
    "CMW": r"cmw|migrant workers",
    "CED": r"ced|enforced disappearances",
    "CAT": r"cat|committee against torture|torturkomit\w*",
}
_ROOT = {"CESCR": "E/C.12"}
# General comments from before the committees numbered them .../GC/N.
_OLD = {
    ("CCPR", 31): "CCPR/C/21/Rev.1/Add.13", ("CCPR", 30): "CCPR/C/21/Rev.1/Add.12", ("CCPR", 29): "CCPR/C/21/Rev.1/Add.11",
    ("CCPR", 28): "CCPR/C/21/Rev.1/Add.10", ("CCPR", 27): "CCPR/C/21/Rev.1/Add.9", ("CCPR", 26): "CCPR/C/21/Rev.1/Add.8/Rev.1",
    ("CCPR", 25): "CCPR/C/21/Rev.1/Add.7", ("CCPR", 24): "CCPR/C/21/Rev.1/Add.6", ("CCPR", 23): "CCPR/C/21/Rev.1/Add.5",
    ("CCPR", 22): "CCPR/C/21/Rev.1/Add.4",
    ("CESCR", 16): "E/C.12/2005/4", ("CESCR", 15): "E/C.12/2002/11", ("CESCR", 14): "E/C.12/2000/4", ("CESCR", 13): "E/C.12/1999/10",
    ("CESCR", 12): "E/C.12/1999/5", ("CESCR", 11): "E/C.12/1999/4", ("CESCR", 10): "E/C.12/1998/25", ("CESCR", 9): "E/C.12/1998/24",
    ("CRC", 6): "CRC/GC/2005/6", ("CRC", 5): "CRC/GC/2003/5", ("CRC", 4): "CRC/GC/2003/4", ("CRC", 3): "CRC/GC/2003/3",
    ("CRC", 2): "CRC/GC/2002/2", ("CRC", 1): "CRC/GC/2001/1",
}
COMPILED = "Older general comments are reprinted in HRI/GEN/1/Rev.9 (Vol. I) (CESCR, CCPR) and (Vol. II) (CERD, CEDAW, CRC, CAT)."
_SYMBOL = re.compile(r"(?!E?S-\d)[A-Z][A-Z0-9.-]*/\S.*")


def general_comment(text: str) -> tuple[str, int] | None:
    m = re.search(r"\b(?:general (?:comments?|recommendations?|observations?)|gcs?|grs?|generell kommentar)(?![a-z])[^\d]{0,12}(\d{1,3})\b", text, re.I)
    n = int(m.group(1)) if m else 0
    if not m and (r := re.search(r"\b(?:[Gg]eneral [Rr]ecommendation|GR)\s+(?:[Nn]o\.?\s*)?([IVX]+)\b", text)):  # CERD's older ones
        v = [{"I": 1, "V": 5, "X": 10}[c] for c in r.group(1)]
        n = sum(-x if x < max(v[i:]) else x for i, x in enumerate(v))
    if not n:
        return None
    for name, pattern in _COMMITTEE.items():
        if re.search(rf"\b(?:{pattern})\b", text, re.I):
            return name, n
    return None


def wgad_opinion(text: str) -> str:
    """"WGAD Opinion No. 54/2015" -> "54/2015"."""
    if not re.search(r"(?i)\bwgad\b|\barbitrary detention\b|\bvilkårlig (?:fengsling|frihetsberøvelse|internering)", text):
        return ""
    m = re.search(r"(?<![\w/])0*([1-9]\d{0,2})/((?:19|20)\d\d)(?![\w/])", text)
    return f"{m[1]}/{m[2]}" if m else ""


def tidy(symbol: str) -> str:
    """As the document system takes it: "S/RES/1973 (2011)" -> "S/RES/1973(2011)"."""
    s = re.sub(r"\s+", " ", symbol.strip().strip(".,;"))
    return re.sub(r"\s*\(\s*", "(", s).replace(" )", ")") if "/RES/" in s else s


def candidates(text: str) -> list[str]:
    """Symbols to try, in order; empty when the citation says too little."""
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"(?i),?\s+(?:at\s+)?(?:paras?\.?|paragraphs?|avsnitt|avsn\.?|premiss)\s*\d.*$", "", t)  # a pinpoint after the document
    t = re.sub(r"(?i)^UN[ -]?Doc(?:ument)?\.?\s*", "", t)
    if re.match(r"(?i)[as]/res/", t):
        t = t[:6].upper() + t[6:]
    if _SYMBOL.fullmatch(t):
        s = tidy(t)
        lettered = re.fullmatch(r"(A/RES/\d+) ?[A-Z](\(.*\))", s)  # 2200A(XXI) is filed as 2200(XXI)
        return [lettered.group(1) + lettered.group(2)] if lettered else [s]
    if m := re.search(r"\b(?:symbol|doc(?:ument)?\.?)\s+(" + _SYMBOL.pattern + ")", t):
        return [tidy(m.group(1))]
    if number := wgad_opinion(t):
        return [s] if (s := wgad.symbol(number)) else []
    if gc := general_comment(t):
        name, n = gc
        new = f"{_ROOT.get(name, name + '/C')}/GC/{n}"
        old = _OLD.get(gc)
        return [old, new] if old else [new, f"{new}/Rev.1"]
    # Other bodies' resolutions are not the General Assembly's, though their
    # numbers look alike: HRC 53/21 is not A/RES/53/21.
    if re.search(r"\b(?:human rights council|hrc|menneskerett\w*råd\w*)\b", t, re.I):
        m = re.search(r"\b(S-\d+/\d+|\d{1,2}/\d{1,3})\b", t)
        kind = "DEC" if re.search(r"(?i)\bdecision|\bbeslutning", t) else "RES"
        return [f"A/HRC/{kind}/{m.group(1)}"] if m else []
    if re.search(r"\b(?:ecosoc|economic and social council)\b", t, re.I):
        if m := re.search(rf"\b(\d{{1,4}})\s*(?:[A-Z]\s*)?\(\s*({ROMAN.pattern})\s*\)", t):
            return [f"E/RES/{m.group(1)}({m.group(2)})"]
        m = re.search(r"\b((?:19|20)\d\d/\d{1,3})\b", t)
        return [f"E/RES/{m.group(1)}"] if m else []
    if re.search(r"(?i)\b(?:trusteeship|commission on|committee on|unesco|who|ilo|imo|iaea)\b", t):
        return []
    security = re.search(r"\b(?:security council|s\.?c\.?|unscr?|sikkerhetsrådet\w*)\b", t, re.I)
    if security and (m := re.search(r"\b(\d{1,4})\s*\(\s*((?:19|20)\d\d)\s*\)", t) or re.search(r"\b(\d{1,4}) (?:of|av|fra) ((?:19|20)\d\d)", t)
                     or re.search(r"\b(\d{1,4})\s*\(\s*\d{1,2} \w+ ((?:19|20)\d\d)\s*\)", t)):
        return [f"S/RES/{m.group(1)}({m.group(2)})"]
    if security:
        return []
    if m := re.search(r"\b(ES-\d+/\d+|S-\d+/\d+|\d{2,3}/\d{1,3})\b", t):  # from the 31st session on
        return [f"A/RES/{m.group(1)}"]
    if m := re.search(rf"\b(\d{{1,4}})\s*(?:[A-Z]\s*)?\(\s*((?:S-)?{ROMAN.pattern})\s*\)", t):
        return [f"A/RES/{m.group(1)}({m.group(2)})"]
    return []


# A resolution's heading in the bound volumes: "1514 (XV). Declaration on",
# "31/9. Conclusion of", "Resolution 678 (1990)", "83 (1950). Resolution of". The
# contents list has the same line, and French or a damaged line can look alike.
_TOP = r"(?m)(?:^|(?<=\f))"
_NEXT = re.compile(_TOP + r"(?:\d{1,4} ?[A-Z]? ?\((?:S-)?[IVXLl1]+\)\. ?[A-Z]|\d{2,3}/\d{1,3}\. +[A-Z]|R[^\W\d]*s?olution \S{1,4} ?\(.{4,6}\) *$|"
                   r"\d{1,4} \(1 ?9\d\d\)\. ?R|(?:D[ée]cisions?|DECISIONS?) *$)")
_OPENING = {"en": r"General\W{0,3}As|Security\W{0,3}Cou", "fr": r"Assembl.{1,3} g|Conseil de s"}
_ANNEX = re.compile(_TOP + r"(?:ANNEXE?|Annexe?)(?: I)? *$")


def own_part(symbol: str, text: str, lang: str) -> tuple[int, int, int] | None:
    """(start, annex, end) of a resolution on pages with several; annex = end
    when it has none. None when its heading is not there: never guess."""
    m = re.fullmatch(r"[AS]/RES/(\d+)(?:\((.+)\)|/(\d+))", symbol)
    if not m or lang not in _OPENING:
        return None
    n, session, item = m.groups()
    head = (rf"{n}/{item}\. +[^\W\d]" if item else
            rf"(?:R[^\W\d]*s?olution {n} ?\({session}\) *$|{n} \({session}\)\. ?R)" if symbol[0] == "S" else
            rf"{n} ?[A-Z]? ?\({re.escape(session)}\)\. ?[^\W\d]")
    for h in re.finditer(_TOP + head, text):
        end = next((x.start() for x in _NEXT.finditer(text, h.end())), len(text))
        if re.search(_OPENING[lang], text[h.end():min(end, h.end() + 500)]):
            annex = _ANNEX.search(text, h.end(), end)
            return h.start(), annex.start() if annex else end, end
    return None


_REPORTS = {"CAT": 44, "CCPR": 40, "CEDAW": 38, "CERD": 18}


def annual_report(symbol: str) -> str:
    """Where an old decision is reprinted."""
    n = _REPORTS.get(symbol.split("/")[0])
    if not n:
        return ""
    return (f"\nUntil the 2000s the Committee reprinted its decisions in its annual report to the General Assembly, A/<session>/{n}, where the "
            f"session is the report's year minus 1945: a decision of November 1999 is in the report of 2000, A/55/{n}. Try `grep \"A/55/{n}\" "
            "<communication number>` for the right year.")


def printed(symbol: str, text: str) -> bool:
    """Whether the document carries the symbol (its first two pages)."""
    def bare(s):
        return re.sub(r"[\s*]+", "", s).casefold()
    return bare(symbol) in bare(" ".join(text.split("\f")[:2]))
