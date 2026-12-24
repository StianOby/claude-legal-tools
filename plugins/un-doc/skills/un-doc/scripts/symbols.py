"""From an ordinary citation to UN document symbols. The result is a guess to
be tried: un_doc.py fetches it and checks the symbol printed on the document.
"""
from __future__ import annotations

import re

ROMAN = re.compile(r"[IVXL]+")
_COMMITTEE = {
    "CCPR": r"ccpr|iccpr|human rights committee|hrc|mrk|menneskerettskomiteen",
    "CESCR": r"cescr|icescr|(?:committee on )?economic,? social and cultural rights|øsk",
    "CEDAW": r"cedaw|discrimination against women|kvinnekomiteen",
    "CERD": r"cerd|icerd|racial discrimination|rasediskrimineringskomiteen",
    "CRC": r"crc|rights of the child|barnekomiteen|barnekonvensjonen",
    "CRPD": r"crpd|persons with disabilities",
    "CMW": r"cmw|migrant workers",
    "CED": r"ced|enforced disappearances",
    "CAT": r"cat|committee against torture|torturkomiteen",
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
    m = re.search(r"\b(?:general (?:comments?|recommendations?|observations?)|gcs?|grs?|generell kommentar)\b[^\d]{0,12}(\d{1,3})\b", text, re.I)
    if not m:
        return None
    for name, pattern in _COMMITTEE.items():
        if re.search(rf"\b(?:{pattern})\b", text, re.I):
            return name, int(m.group(1))
    return None


def tidy(symbol: str) -> str:
    """As the document system takes it: "S/RES/1973 (2011)" -> "S/RES/1973(2011)"."""
    s = re.sub(r"\s+", " ", symbol.strip().strip(".,;"))
    return re.sub(r"\s*\(\s*", "(", s).replace(" )", ")") if "/RES/" in s else s


def candidates(text: str) -> list[str]:
    """Symbols to try, in order; empty when the citation says too little."""
    t = re.sub(r"\s+", " ", text).strip()
    if _SYMBOL.fullmatch(t):
        return [tidy(t)]
    if m := re.search(r"\b(?:symbol|doc(?:ument)?\.?)\s+(" + _SYMBOL.pattern + ")", t):
        return [tidy(m.group(1))]
    if gc := general_comment(t):
        name, n = gc
        new = f"{_ROOT.get(name, name + '/C')}/GC/{n}"
        old = _OLD.get(gc)
        return [old, new] if old else [new, f"{new}/Rev.1"]
    security = re.search(r"\b(?:security council|s\.?c\.?|unsc|sikkerhetsrådet\w*)\b", t, re.I)
    if security and (m := re.search(r"\b(\d{1,4})\s*\(\s*((?:19|20)\d\d)\s*\)", t) or re.search(r"\b(\d{1,4}) (?:of|av|fra) ((?:19|20)\d\d)", t)):
        return [f"S/RES/{m.group(1)}({m.group(2)})"]
    if security:
        return []
    if m := re.search(r"\b(ES-\d+/\d+|S-\d+/\d+|\d{2,3}/\d{1,3})\b", t):  # from the 31st session on
        return [f"A/RES/{m.group(1)}"]
    if m := re.search(rf"\b(\d{{1,4}})\s*(?:[A-Z]\s*)?\(\s*({ROMAN.pattern})\s*\)", t):
        return [f"A/RES/{m.group(1)}({m.group(2)})"]
    return []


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
