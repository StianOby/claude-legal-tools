"""From a citation of the Iran-U.S. Claims Tribunal Reports (5 Iran-U.S. C.T.R. 235)
to the Tribunal's document, and back. iusct.com does not have the Reports' volume
and page. Cambridge publishes the front matter of some volumes, and there the
table of cases gives a case's name for a volume and page; the volume's period
then tells which of the case's documents it is. docs/iusct.md has the figures.
"""
from __future__ import annotations

import re
import subprocess

import pdf_text as pt
import reader
import sources as src
from sources import COULD_NOT, Doc

CAMBRIDGE = "https://assets.cambridge.org/{}/{}/frontmatter/{}_frontmatter.pdf"
CONSOLIDATED = (34, "9780521833028")  # its table of all cases in volumes 1-34 is complete; later volumes' stop halfway
OWN = {35: "9780521863513", 36: "9780521867139", 37: "9780521867146", 39: "9781108830799"}  # these show their own cases


def front(isbn: str) -> tuple[str, str]:
    """(text, address) of a volume's front matter."""
    url = CAMBRIDGE.format(isbn[:8], isbn[8:], isbn)
    kept_as = reader.cache_dir() / "lists" / f"{isbn}.txt"
    if not kept_as.is_file():
        pdf = kept_as.with_suffix(".pdf")
        body = reader.request(url)
        if body is None or b"%PDF" not in body[:1024]:
            raise SystemExit(COULD_NOT.format("Cambridge did not give the front matter with the table of cases.", url))
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(body)
        try:
            r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True)
        except FileNotFoundError:
            raise SystemExit("pdftotext is missing (poppler-utils).")
        reader.write(kept_as, r.stdout.decode("utf-8", "replace"))
    return kept_as.read_text(encoding="utf-8"), url


_FURNITURE = re.compile(r"(?i)cambridge|frontmatter|more information|^97\d-|^\d{9}[\dX] -|edited by|consolidated table|^\W*alphabetical|^[xvil]+$|^\W*table of cases")
_REFS = re.compile(r"^(.*?),? (\d{1,2}, ?\d{1,3}(?: ?[,;] ?\d{1,3})*)\W*$")


def entries(text: str) -> list[tuple[str, list[tuple[int, int]]]]:
    """[(case, [(volume, page)])] of the consolidated table in alphabetical order."""
    out, cur, on = [], "", False
    for page in text.split("\f"):
        head = re.sub(r"\s+", " ", page[:700])
        if re.search(r"CONSOLIDATED TABLE OF CASES", head):
            on = "ALPHABETICAL" in head
        if not on:
            continue
        for raw in page.splitlines():
            s = raw.strip()
            if not s or _FURNITURE.search(s):
                continue
            if re.match(r"1 ?\D", s) and "olume" in s:  # the footnote: references are to volume and page
                break
            cur = f"{cur} {s}".strip()
            # "Case No. 86, 3, 77; 25, 327": 86 is the case, not a volume
            m = re.match(r"^(.*\bNos?\. \d+), (\d{1,2}, ?\d{1,3}(?: ?[,;] ?\d{1,3})*)\W*$", cur) or _REFS.match(cur)
            if m:
                if s.endswith((",", ";")):
                    continue
                refs = []
                for part in m[2].split(";"):
                    v, *pp = (int(x) for x in re.findall(r"\d+", part))
                    refs += [(v, p) for p in pp]
                out.append((m[1].strip(" ,"), refs))
                cur = ""
            elif re.search(r",? see (?:also )?\S.*\bv\. \S+", cur):
                cur = ""
    return out


def own_entries(text: str, volume: int) -> list[tuple[str, list[tuple[int, int]]]]:
    out = []
    for page in text.split("\f"):
        if re.search(rf"TABLE OF CASES\W+VOLUME {volume}\s+ALPHABETICAL", re.sub(r"\s+", " ", page)):
            for s in page.splitlines():
                if m := re.match(r"\s*(\S.*? v\. .*?), (\d[\d, ]*)\s*$", s):
                    out.append((m[1], [(volume, int(p)) for p in re.findall(r"\d+", m[2])]))
    return out


def reports() -> list[tuple[str, list[tuple[int, int]]]]:
    """Every case with its places in the Reports, as far as Cambridge shows them."""
    def make():
        got = entries(front(CONSOLIDATED[1])[0])
        if len(got) < 600:  # some 770
            raise SystemExit(COULD_NOT.format(f"the table of cases gave {len(got)} entries in the form expected.", CAMBRIDGE.format("97805218", "33028", CONSOLIDATED[1])))
        for v, isbn in OWN.items():
            got += own_entries(front(isbn)[0], v)
        return got
    return [(n, [tuple(x) for x in r]) for n, r in src.kept("reports", make)]


# The first and last decision found in each volume, by citations with award numbers in the
# Tribunal's own decisions (2026-12-30), and from volume 29 on by the volumes' own words.
KNOWN = {1: ("1981-07-01", "1982-12-30"), 2: ("1983-01-10", "1983-06-06"), 3: ("1983-07-27", "1983-10-20"), 4: ("1983-11-18", "1983-12-27"),
         5: ("1984-01-31", "1984-04-16"), 6: ("1984-05-16", "1984-06-29"), 7: ("1984-06-29", "1984-08-27"), 8: ("1985-02-22", "1985-08-13"),
         9: ("1985-09-17", "1985-11-25"), 10: ("1986-02-17", "1986-04-11"), 11: ("1986-04-22", "1986-06-20"), 12: ("1986-08-08", "1986-10-13"),
         13: ("1986-10-11", "1986-12-19"), 14: ("1987-01-29", "1987-05-04"), 15: ("1987-07-07", "1987-07-14"), 16: ("1987-08-14", "1987-10-27"),
         17: ("1987-11-03", "1987-12-01"), 18: ("1988-02-29", "1988-04-20"), 19: ("1988-06-23", "1988-10-31"), 21: ("1989-03-30", "1989-06-29"),
         22: ("1989-07-28", "1989-07-28"), 23: ("1989-09-05", "1989-12-29"), 24: ("1990-01-22", "1990-05-16"), 25: ("1990-06-25", "1990-11-12"),
         26: ("1991-05-01", "1991-05-01"), 27: ("1991-07-01", "1991-10-29"), 28: ("1992-01-01", "1992-12-31"), 29: ("1993-01-01", "1993-12-31"),
         30: ("1994-01-01", "1994-12-31"), 31: ("1995-01-01", "1995-12-31"), 32: ("1996-01-01", "1996-12-31"), 33: ("1997-01-01", "1997-12-31"),
         34: ("1998-01-01", "1998-12-31"), 35: ("1999-01-01", "1999-12-31"), 36: ("2000-01-01", "2002-12-31"), 37: ("2003-01-01", "2003-12-31"),
         38: ("2004-01-01", "2009-12-31"), 39: ("2010-01-01", "2018-12-31"), 40: ("2019-01-01", "2020-12-31")}


def window(volume: int) -> tuple[str, str]:
    """The dates between which a volume's decisions lie: from the last one known in the
    volume before to the first one known in the volume after, and at least the
    volume's own (12 and 13 overlap by some days)."""
    before = [KNOWN[v][1] for v in KNOWN if v < volume]
    after = [KNOWN[v][0] for v in KNOWN if v > volume]
    own = KNOWN.get(volume, ("9", "0"))
    return min(max(before, default="1981-01-01"), own[0]), max(min(after, default="2020-12-31"), own[1])


_STATE = re.compile(r"(?i)^(?:the )?(?:(?:government of the )?islamic republic of )?(?:iran|united states)(?: of america)?(?: \(.*\))?$")
_FORM = re.compile(r"(?i),?\s*\b(?:inc|incorporated|corp|corporation|co|company|ltd|limited|llc|s\.?a|n\.?a|gmbh|a\.?g|b\.?v|plc|estate of|the management of|re)\b\.?")
_COMMON = set("""american international national iran iranian united states general first bank industries international's services engineering construction
overseas development systems associates products the and of for ministry organization corporation company tehran industrial oil""".split())


def searches(name: str) -> list[tuple[str, str]]:
    """[(field, words)] to find a case of the Reports' table on the site, the surest first."""
    a, _, b = re.sub(r",? Cases? (?:Nos?\. )?[AB]?[-/]?\d.*|\(Case.*|, Claims of less.*", "", name).partition(" v. ")
    sides = [("claimant", a), ("respondent", b)]
    if _STATE.match(a.strip()):
        sides.reverse()
    out = []
    for where, who in sides:
        who = who.strip(" ,")
        if not who or _STATE.match(who):
            continue
        # "International (CMI), Inc.", "Pereira (William L.) Associates": the brackets hold what comes first in the name
        who = re.sub(r"^([\w&'-]+) \(((?:[A-Z]\.? ?&? ?)+|[A-Z][\w.]*(?: [A-Z][\w.]*){0,2})\)(?=,| [A-Z&])", r"\2 \1", who)
        plain = re.sub(r"\s*\([^)]*\)", "", who)
        if "," in plain and not _FORM.search(plain):  # "Golshani, Abrahim Rahman"
            out.append((where, plain.split(",")[0].strip()))
            continue
        core = re.sub(r"\s+", " ", _FORM.sub("", plain)).strip(" ,.&")
        out.append((where, core))
        long = [w for w in re.findall(r"[^\W\d_][\w'.&-]{2,}", core) if w.lower().strip(".") not in _COMMON]
        if len(core.split()) > 1:
            out += [(where, " ".join(core.split()[:2]))] + [(where, w) for w in sorted(long, key=len, reverse=True)[:2]]
    return list(dict.fromkeys((w, x) for w, x in out if len(x) > 2))


def own_numbers(name: str) -> list[str]:
    """["B59", "B69"] from "Iran v. United States, Cases B-59 and B-69"."""
    m = re.search(r"(?:\bCases? (?:Nos?\. )?|United States, (?=[AB]\d)|Iran, (?=[AB]\d))(.*)", name)
    return [x.upper() for x in re.findall(r"[AB]?\d+", re.sub(r"\([^)]*\)", " ", re.sub(r"(?<=[AB])[-/](?=\d)", "", m[1])))] if m else []


def documents(name: str) -> tuple[list[Doc], str]:
    """(the case's documents, how they were found)."""
    if own := own_numbers(name):
        if got := [d for d in src.docs() if set(own) & set(d.cases)]:
            return got, f"case number {', '.join(own)}"
    for where, who in searches(name):
        got, total = src.fields(**{where: who})
        if got and total <= 45:
            # The site writes a party in several ways, "Associates Iran" and "Associates, Iran": take the whole of each case
            cases, have = {d.cases[0] for d in got if len(d.cases) == 1}, {d.slug for d in got}
            return got + [d for d in src.docs() if d.slug not in have and d.cases and set(d.cases) <= cases], f'{where} "{who}"'
    for where, who in searches(name)[:1]:  # a claimant in a joint decision, or a page without data
        counts: dict[str, int] = {}
        for url in src.words(who)[1]:
            if parts := src.file_parts(url):
                counts[parts[0]] = counts.get(parts[0], 0) + 1
        near = [c for c in counts if c.isdigit()]
        return [d for d in src.docs() if set(near) & set(d.cases)], f'cases whose texts have the words "{who}": UNCERTAIN'
    return [], ""


def at(volume: int, page: int) -> tuple[list[str], int, int]:
    """(names, the page where they begin, the page where the next one begins)."""
    starts: dict[int, list[str]] = {}
    for name, refs in reports():
        for v, p in refs:
            if v == volume:
                starts.setdefault(p, []).append(name)
    first = max((p for p in starts if p <= page), default=0)
    return starts.get(first, []), first, min((p for p in starts if p > page), default=0)


def match(volume: int, page: int) -> dict:
    names, first, after = at(volume, page)
    lo, hi = window(volume)
    out = {"names": names, "first": first, "after": after, "period": (lo, hi), "docs": [], "all": [], "how": ""}
    for name in names[:4]:
        got, how = documents(name)
        out["how"] = out["how"] or how
        out["all"] += [d for d in got if d not in out["all"]]
    out["all"] = src.unique(out["all"])
    out["docs"] = sorted((d for d in out["all"] if d.date and lo <= d.date <= hi), key=lambda d: d.date)
    return out


def places(name_words: str) -> list[tuple[str, list[tuple[int, int]]]]:
    """The table's entries whose names have all these words."""
    want = set(re.findall(r"\w+", pt.norm(name_words)))
    return [(n, r) for n, r in reports() if want and want <= set(re.findall(r"\w+", pt.norm(n)))]
