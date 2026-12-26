#!/usr/bin/env python3
"""The Venice Commission's opinions and the Committee of Ministers' recommendations, read live.

Both are in the Council of Europe's general search (search.coe.int), with the
files at rm.coe.int. docs/coe-docs.md in the repository has the probe findings.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coe_reader as reader  # noqa: E402
import pdf_text as pt  # noqa: E402
from coe_html import html_to_text  # noqa: E402
from coe_reader import (  # noqa: E402
    ALIASES, FILES, GENERAL, STATES, Unreachable, _fresh, _write, blocks_of, bounds, cache_dir, common_options, day, first_day,
    language, looks_like_heading, note, open_file, pdf_text, quoted, rows_of, state_code, state_name, tell_scan, text_clause)
from pdf_text import norm  # noqa: E402

reader.NAME = "coe-docs"
USER_AGENT = reader.USER_AGENT = "coe-docs-skill/0.1.3 (+https://github.com/StianOby/claude-legal-tools)"
MOST = 3000        # rows read for one list
LONG = 13000       # words; the general search can stop reading a paper about here
VENICE, MINISTERS = "CORP00062", "CORP00010"
FIELDS = "Title,CoEReference,CoELanguageId,CoEObjectId,CoEValidationDate,CoEGeographyId,CoECorporateAuthorId,primaryFormat"
# Without a full order the site gives some rows twice and leaves others out (a third of 7,885 on 2026-12-26)
BY_DATE = "CoEValidationDate Descending,CoEObjectId Ascending"

# The Venice Commission works with States outside the Council of Europe too
STATES.update({"Bolivia": "BOL", "Brazil": "BRA", "Canada": "CAN", "Chile": "CHL", "Costa Rica": "CRI", "Egypt": "EGY", "Haiti": "HTI", "Jordan": "JOR",
               "Kosovo": "SRB-RS-KM", "Kyrgyzstan": "KGZ", "Lebanon": "LBN", "Libya": "LBY", "Mexico": "MEX", "Mongolia": "MNG", "Morocco": "MAR",
               "Palestine": "PSE", "Peru": "PER", "South Korea": "KOR", "Tajikistan": "TJK", "Uzbekistan": "UZB", "Venezuela": "VEN"})
ALIASES.update({"KYRGYZ REPUBLIC": "KGZ", "KIRGISISTAN": "KGZ", "XK": "SRB-RS-KM", "KOS": "SRB-RS-KM", "UNGARN": "HUN", "POLEN": "POL", "UKRAINA": "UKR",
                "KOREA": "KOR", "REPUBLIC OF KOREA": "KOR", "MOLDOVA": "MDA"})
# The word the titles use, where it is not the name above
IN_TITLES = {"RUS": ["Russia"], "TUR": ["Turkey", "Türkiye"], "KGZ": ["Kyrgyz", "Kyrgyzstan"], "MKD": ["Macedonia"], "SVK": ["Slovak", "Slovakia"],
             "CZE": ["Czech"], "SRB-RS-KM": ["Kosovo"], "KOR": ["Korea"], "BIH": ["Bosnia"], "NLD": ["Netherlands"], "GBR": ["United Kingdom"]}


# ---------------------------------------------------------------------------
# References

_CDL = re.compile(r"(?i)\bCDL(?P<k>(?:-[A-Z]+)*)\s*\(?(?P<y>(?:19|20)\d\d)\)?\s*[-/]?\s*0*(?P<n>\d+)(?P<rest>[A-Za-z0-9-]*)")
_REC = re.compile(r"(?i)(?P<exp>\bExp)?(?:\bCM\s*/\s*)?(?:(?<=(?i:Exp))|\b)(?:Rec(?:ommendation|ommandation)?s?\.?\s*(?:(?:No|n°|nr)\.?\s*)?(?:R(?:ec)?\.?\s*)?|R\s*)"
                  r"(?:CM\s*/\s*Rec\s*)?\(?(?P<y>(?:19|20)\d\d|[7-9]\d)\)?\s*[-/]?\s*0*(?P<n>\d{1,2})(?!\d)(?P<rest>(?:\s*-?\s*rev(?:ised)?\b)?)")
_RES = re.compile(r"(?i)\b(?:(?P<cm>CM)\s*/\s*)?Res(?:olution)?\s*(?:(?:No|n°|nr)\.?\s*)?(?P<k>[A-Z]{0,4}?)\s*\((?P<y>(?:19|20)\d\d|[4-9]\d)\)\s*0*(?P<n>\d{1,4})(?!\d)")


def _year(y: str) -> int:
    return int(y) if len(y) == 4 else 1900 + int(y)


def ref_key(s: str) -> tuple[str, int, int, str] | None:
    """(series, year, number, what follows) for the many ways a number is
    written: "Recommendation No. R (87) 3" and "Rec(87)3"; "CDL-AD(2016)007-e"
    and "CDL-AD (2016) 7". The language letter is dropped, "rev" and "add" kept."""
    s = " ".join(s.split())
    if m := _CDL.search(s):
        rest = re.sub(r"(?i)-?(?:e|f|eng|fre|ukr|ltu|bil)$", "", m["rest"]).lower().replace("-", "")
        return "CDL" + m["k"].upper(), int(m["y"]), int(m["n"]), rest
    if m := _RES.search(s):
        return "RES" + m["k"].upper(), _year(m["y"]), int(m["n"]), ""
    if m := _REC.search(s):
        return "EXP" if m["exp"] else "REC", _year(m["y"]), int(m["n"]), "rev" if m["rest"] else ""
    return None


def forms(k: tuple[str, int, int, str]) -> list[str]:
    """The number as the database writes it."""
    series, y, n, _ = k
    short = f"({y % 100:02d})" if y < 2000 else f"({y})"
    if series.startswith("CDL"):
        return [f"{series}({y}){n:03d}"]
    if series == "REC":
        return [f"CM/Rec({y}){n}"] if y >= 2007 else [f"Rec{short}{n}"]
    if series == "EXP":
        return [f"ExpRec{short}{n}"]
    return [f"CM/Res{series[3:]}({y}){n}", f"Res{series[3:]}{short}{n}"]


def cited(k: tuple[str, int, int, str]) -> list[str]:
    """The number as other texts write it: a recommendation of before 2001 was "No. R (87) 3"."""
    if k[0] == "REC" and k[1] < 2001:
        yy = f"{k[1] % 100:02d}" if k[1] < 2000 else str(k[1])
        return [f"Rec({yy}){k[2]}", f"R ({yy}) {k[2]}", f"R({yy}){k[2]}"]
    return forms(k)


# ---------------------------------------------------------------------------
# What a paper is, and whose

KINDS = ("opinion", "amicus", "report", "guidelines", "compilation", "recommendation", "memorandum", "resolution", "other")
STATUS_REF = "NOT THE COMMISSION'S: the text it was asked about, or other reference material"


def what_is(d: dict) -> tuple[str, str, str]:
    """(what it is, kind for --type, whose text), from the number and the title."""
    k, t = ref_key(d["ref"]) or ref_key(d["title"]) or ("", 0, 0, ""), norm(d["title"])
    series = k[0]
    if series.startswith("CDL"):
        if re.search(r"amicus curiae", t):
            kind, name = "amicus", "Amicus curiae brief"
        elif re.search(r"^compilation|compilation of|^updated compilation|compilation d", t):
            kind, name = "compilation", "Compilation of earlier opinions"
        elif re.search(r"\bopinion\b|\bavis\b", t) and not re.search(r"compilation|information on|dissenting", t):
            kind, name = "opinion", "Opinion"
        elif re.search(r"guideline|checklist|code of good|principles|lignes directrices|liste des criteres|code de bonne|declaration", t):
            kind, name = "guidelines", "Guidelines"
        elif re.search(r"\breport\b|\brapport\b|\bstudy\b|\betude\b", t):
            kind, name = "report", "Report"
        else:
            kind, name = "other", "Paper"
        if kind in ("opinion", "amicus") and re.search(r"\burgent\b|\burgence\b", t):
            name = "Urgent " + name[0].lower() + name[1:]
        if kind == "opinion" and re.search(r"joint|conjoint", t):
            name = name.replace("pinion", "pinion (joint)")
        if series == "CDL-AD":
            return name, kind, "THE VENICE COMMISSION (adopted text)"
        if series == "CDL-REF":
            return "Reference document", "other", STATUS_REF
        if series == "CDL-PI" and kind in ("opinion", "amicus") and "urgent" in name.lower():
            return name + ", as first issued", kind, "THE RAPPORTEURS, before the plenary: the Commission's endorsed version has a CDL-AD number, look for it"
        if series == "CDL-PI" and kind == "compilation":
            return name, kind, "THE VENICE COMMISSION'S SECRETARIAT: quote the opinions it cites, not the compilation"
        if series in ("CDL-INF", "CDL-STD") and k[1] <= 2002:
            return name, kind, "THE VENICE COMMISSION (its series before CDL-AD): read on the first page whether it was adopted"
        return name + " (working or information paper)", kind if series == "CDL-INF" else "other", "UNCERTAIN: not an adopted text. A draft, an individual member's comments, or information: read the first page"
    minister = d["corp"] == MINISTERS
    if minister and (series == "EXP" or re.search(r"explanatory (?:memorandum|report)|expose des motifs|rapport explicatif|commentary", t) and not re.match(r"(?i)cm/(?:del/|notes|rec|as|cong)|rec\(|notes", d["ref"])):
        final = series == "EXP" or "final" in d["ref"].lower()
        return ("Explanatory memorandum" + ("" if final else " (DRAFT)"), "memorandum",
                "THE COMMITTEE OF EXPERTS THAT DREW UP THE RECOMMENDATION: the Committee of Ministers took note of it" + ("" if final else ". Not the final version"))
    if re.match(r"(?i)(?:cm/)?rec\s?\(", d["ref"]) and series == "REC":
        if minister:
            return "Recommendation", "recommendation", "THE COMMITTEE OF MINISTERS"
        return "Publication of a recommendation", "other", "UNCERTAIN: a booklet or translation filed under the number. The Committee of Ministers' own text is another document"
    if minister and series.startswith("RES"):
        return "Resolution", "resolution", "THE COMMITTEE OF MINISTERS"
    if minister and re.match(r"(?i)cm/as|cm/cong", d["ref"]):
        return "Reply to a recommendation of the Assembly or the Congress", "other", "THE COMMITTEE OF MINISTERS (a draft, unless the number ends in \"final\")"
    if minister:
        return "Paper of the Committee of Ministers", "other", "UNCERTAIN: can be a draft or a proposal by others. Read the first page"
    return "Paper of another body", "other", "UNCERTAIN: read the first page"


def is_rec(d: dict) -> bool:
    return bool(d) and what_is(d)[1] in ("recommendation", "resolution")


def found_in(rows: list[dict]) -> list[dict]:
    out = {}
    for r in rows:
        r = {k: " ".join(str(v or "").split()) for k, v in r.items()}
        if not r.get("CoEObjectId"):
            continue
        langs = [x.strip().upper() for x in r.get("CoELanguageId", "").split(";") if x.strip()]
        corps = re.split(r"[;\s]+", r.get("CoECorporateAuthorId", "").upper())
        out[r["CoEObjectId"]] = {
            "id": r["CoEObjectId"], "ref": r.get("CoEReference", "").split(";")[0].strip(), "title": r.get("Title", ""), "langs": langs,
            "lang": "ENG" if "ENG" in langs else (langs or [""])[0], "corp": next((c for c in corps if c in (VENICE, MINISTERS)), corps[0]),
            "states": [x for x in re.split(r"[;\s]+", r.get("CoEGeographyId", "").upper()) if x], "when": day(r.get("CoEValidationDate", ""))}
    return list(out.values())


def ask_site(clauses: list[str], sort: str = BY_DATE, most: int = MOST) -> tuple[list[dict], int]:
    rows, total = rows_of(GENERAL, " AND ".join(["(contentsitename:COE_SEARCH_OTHERS)", *clauses]), FIELDS, sort, most)
    return found_in(rows), total


def url_of(d: dict) -> str:
    return f"{FILES}/{d['id']}"


def pages_url(d: dict) -> str:
    """The Venice Commission's own PDF. It lacks the newest."""
    k = ref_key(d.get("ref", ""))
    if not k or not k[0].startswith("CDL") or d["lang"] not in ("ENG", "FRE"):
        return ""
    ref = re.sub(r"(?i)-(?:e|f)$", "", d["ref"])
    return "https://www.venice.coe.int/webforms/documents/default.aspx?pdffile=" + urllib.parse.quote(f"{ref}-{d['lang'][0].lower()}", safe="()-")


def when_of(d: dict) -> str:
    """A recommendation's date in the database is its adoption. The Venice Commission's is when the paper was filed."""
    if what_is(d)[1] in ("recommendation", "resolution"):
        return f"adopted {d['when']}" if d["when"] else "no usable date"
    t = d["title"]
    m = re.search(r"(?i)\b(?:adopted|endorsed|approved|issued|taken note of|adopté\w*|entériné\w*|approuvé\w*)\b.*", t)
    own = re.search(r"\(([^()]*\b(?:19|20)\d\d)\)", m.group()) if m else None
    return (f"{own.group(1)}, by its title" if own else "date of adoption: see its first page") + (f"; in the database from {d['when']}" if d["when"] else "")


# ---------------------------------------------------------------------------
# Lists and searches


def one_each(docs: list[dict], lang: str) -> list[dict]:
    """Each number once, in the language asked for (else English), with its other languages."""
    groups: dict[tuple, list[dict]] = {}
    for d in docs:
        k = ref_key(d["ref"])
        groups.setdefault((k, what_is(d)[1] == "memorandum") if k else ("", d["id"]), []).append(d)
    out = []
    for same in groups.values():
        best = min(same, key=lambda d: ((lang or "ENG") not in d["langs"], "ENG" not in d["langs"], "FRE" not in d["langs"], d["corp"] not in (VENICE, MINISTERS)))
        out.append({**best, "all": sorted({x for d in same for x in d["langs"]})})
    return out


def doc_ref(d: dict) -> str:
    return d["ref"] if ref_key(d["ref"]) and what_is(d)[1] != "other" else "rm:" + d["id"]


def line(d: dict) -> str:
    what, _, whose = what_is(d)
    k = ref_key(d["ref"])
    date = d["when"] or (str(k[1]) if k else "no date")
    tag = "" if whose in ("THE COMMITTEE OF MINISTERS", "THE VENICE COMMISSION (adopted text)") else f"\n    {whose}"
    others = [x for x in d.get("all", []) if x != d["lang"]]
    also = f"   ({d['lang']}; also {', '.join(others[:6])}{' ...' if len(others) > 6 else ''})" if others else f"   ({d['lang']})"
    return f"- {date} | {what} | {d['ref'] or 'no number'}\n    {d['title'][:260] or '(no title)'}\n    doc \"{doc_ref(d)}\"{also}{tag}"


SOURCES = {
    "venice": f'(CoECorporateAuthorId={VENICE} AND CoEReference:"CDL-AD")',
    "cm": f'(CoECorporateAuthorId={MINISTERS} AND (CoEReference:"CM/Rec" OR CoEReference:"Rec") AND NOT CoEReference:"CM/AS" AND NOT CoEReference:"CM/Cong")',
}


def clauses_for(source: str, a: argparse.Namespace) -> list[str]:
    out = [SOURCES[source]]
    if source == "venice" and (a.drafts or a.type == "compilation"):
        out = [f"(CoECorporateAuthorId={VENICE})"]
    if source == "cm" and a.type == "memorandum":
        out = [f'(CoECorporateAuthorId={MINISTERS} AND (CoEReference:"ExpRec" OR Title:"explanatory memorandum"))']
    if source == "cm" and a.type == "resolution":
        out = [f'(CoECorporateAuthorId={MINISTERS} AND (CoEReference:"Res" OR CoEReference:"CM/Res") AND NOT CoEReference:"ResDH" AND NOT CoEReference:"CM/ResDH")']
    if a.lang:
        out.append(f"CoELanguageId:{quoted(a.lang.lower())}")
    if a.state:
        c = state_code(a.state)
        names = IN_TITLES.get(c, [state_name(c)])
        out.append("(" + " OR ".join([f"CoEGeographyId:{quoted(c)}", *(f"Title:{quoted(n)}" for n in names)]) + ")")
    if a.title:
        out += [f"Title:{quoted(x)}" for x in a.title]
    lo, _ = bounds(a)
    if lo:
        out.append(f'CoEValidationDate>="{first_day(lo)}"')
    return out


def year_of(d: dict) -> str:
    """The year of the number: translations are filed years later."""
    k = ref_key(d["ref"])
    return str(k[1]) if k else d["when"][:4]


def sources(a: argparse.Namespace) -> list[str]:
    if a.source:
        return [a.source]
    if a.type in ("recommendation", "memorandum", "resolution"):
        return ["cm"]
    if a.type in ("opinion", "amicus", "report", "guidelines", "compilation") or a.state or a.drafts:
        return ["venice"]
    return ["venice", "cm"]


NAMES = {"venice": "VENICE COMMISSION", "cm": "COMMITTEE OF MINISTERS"}


def cmd_list(a: argparse.Namespace) -> None:
    if not (a.state or a.type or a.since or a.until or a.title or a.source):
        raise SystemExit("Give at least one of --from, --state, --type, --title, --since, --until.")
    show(a, [], BY_DATE)


def cmd_search(a: argparse.Namespace) -> None:
    show(a, text_clause(a.words), BY_DATE if a.newest else "")


def show(a: argparse.Namespace, words: list[str], sort: str) -> None:
    if a.state and a.source == "cm":
        raise SystemExit("Recommendations are addressed to all member States: leave out --state. A State's reservation is in the footnotes of the recommendation.")
    lo, hi = bounds(a)
    failed, shown = [], 0
    for s in sources(a):
        # Sorted by relevance, only one page can be read: the next would repeat some rows and skip others
        try:
            most = MOST if sort else reader.PAGE
            english = [] if a.lang or not words else ['CoELanguageId:"eng"']  # else a French text can come before its English one
            docs, total = ask_site(clauses_for(s, a) + english + words, sort, most)
            if english and not docs:
                docs, total = ask_site(clauses_for(s, a) + words, sort, most)
        except Unreachable as e:
            if str(e).startswith("BLOCKED"):
                raise
            failed.append(NAMES[s])
            print(f"\nCOULD NOT CHECK the {NAMES[s]}: {str(e).splitlines()[0]}")
            continue
        read = len(docs)
        docs = [d for d in one_each(docs, a.lang) if (not a.type or what_is(d)[1] == a.type)
                and (not lo or max(year_of(d), d["when"][:4]) >= lo[:4]) and (not hi or year_of(d) <= hi[:4])]
        if s == "cm" and not a.type:
            docs = [d for d in docs if what_is(d)[1] in ("recommendation", "memorandum")]
        if sort:
            docs.sort(key=lambda d: (year_of(d) if ref_key(d["ref"]) else d["when"][:4], d["when"] if d["when"][:4] == year_of(d) else "", (ref_key(d["ref"]) or ("", 0, 0))[2]), reverse=True)
        n = a.limit or (15 if words else 30)
        shown += len(docs)
        print(f"\n{NAMES[s]}: {len(docs)} document{'' if len(docs) == 1 else 's'}{'' if not docs else ', the best match first' if words and not sort else ', newest first'}")
        for d in docs[:n]:
            # Words and titles are found in one language or a few: the rest is not known from this answer
            print(line({**d, "all": []} if words or a.title or a.lang else d))
        if len(docs) > n:
            print(f"  ... {len(docs) - n} more: --limit {len(docs)}")
        if total > read:
            print(f"INCOMPLETE: the first {read} of {total} hits (all languages) were read. Narrow it: --lang eng, --since, --title, or a longer phrase"
                  + (", or --newest, which reads more." if words and not sort else "."))
    print()
    if failed:
        note(f"NOT CHECKED: {', '.join(failed)}. Say so to the user.")
    if words:
        note(f"the search reads short and medium papers to the end, but can stop after some {LONG:,} words of a long one (reports, checklists, compilations): "
             "`grep` in those before you say that they do not deal with something.")
    if words and not shown and not failed:
        note("only these words, in this form, were looked for: try other words, fewer of them, or --title. \"Not found\" is not \"does not exist\".")
    if "venice" in sources(a) and shown and not a.drafts and a.type != "compilation":
        note("only adopted texts (CDL-AD) are listed, from 2002 on. --drafts adds the other series: urgent opinions not yet endorsed (CDL-PI), and the "
             "Commission's texts before 2002 (CDL-INF).")


# ---------------------------------------------------------------------------
# One document


def by_id(i: str) -> dict:
    full = "0912594" + "8" + i[-8:] if re.fullmatch(r"(?i)1680[0-9a-f]{6}", i) else i
    old = f' OR CoEIdentifier:{quoted("090000" + i)}' if len(i) == 10 else ""
    found, _ = ask_site([f"(CoEObjectId={quoted(full)} OR CoEIdentifier:{quoted(i)}{old})"], most=5)
    return found[0] if len(found) == 1 else {"id": i, "ref": "", "title": "", "langs": [], "lang": "", "corp": "", "states": [], "when": ""}


def resolve(ref: str, lang: str = "") -> dict:
    s = urllib.parse.unquote(" ".join(ref.split())).strip("\"'")
    if m := re.search(r"rm\.coe\.int/(?:doc/)?([^?#\s/]+)", s):
        s = "rm:" + m.group(1)
    elif m := re.search(r"(?i)[?&](?:i|objectid)=(09[0-9a-f]{14})", s):
        s = m.group(1)
    if m := re.fullmatch(r"(?i)rm:([0-9a-z-]+)|(09[0-9a-f]{14})", s):
        return by_id(m.group(1) or m.group(2))
    if m := re.fullmatch(r"(?i)(?:venice commission )?opinion (?:no\.?|n°)? ?(\d{2,4}\s?/\s?(?:19|20)\d\d)", s):
        no = m.group(1).replace(" ", "")
        docs, _ = ask_site([SOURCES["venice"], quoted(no)], most=100)
        docs = one_each(docs, lang)
        if not docs:
            raise SystemExit(f"No adopted text with {no} in it. The search can miss it: try `search` with words from the title.")
        raise SystemExit(f"{no} is the Commission's file number, not the document's. These texts contain it; the opinion itself has it on its first page:\n"
                         + "\n".join(line(d) for d in docs[:8]))
    k = ref_key(s)
    if not k:
        raise SystemExit(f"{ref!r} is not a number this skill knows. Give CDL-AD(2016)007, CM/Rec(2010)5, Rec(87)3, a link, or what the lists print after "
                         "`doc`. To find a text by name: `list --title \"prison rules\"`.")
    if re.match(r"RES(?:DH|CM/?DH)", k[0]):
        raise SystemExit("Resolutions on the execution of the Court's judgments (ResDH) are in the `hudoc` skill.")
    docs, total = ask_site(["(" + " OR ".join(f"CoEReference:{quoted(f)}" for f in forms(k)) + ")"], most=500)
    # The site's search takes "Rec(2006)1" for a part of longer numbers too: compare here
    same = [d for d in docs if (x := ref_key(d["ref"])) and x[:3] == k[:3] and what_is(d)[1] != "memorandum" or k[0] == "EXP" and ref_key(d["ref"]) == k]
    own = [d for d in same if d["corp"] in (VENICE, MINISTERS)] or same
    versions = sorted({ref_key(d["ref"])[3] for d in own})
    if not own:
        if total > len(docs):
            raise Unreachable(f"COULD NOT CHECK: {total} papers resemble {ref!r}, too many to read.")
        raise SystemExit(f"No document {ref!r} in the general search. That does not mean that it does not exist: check the number, or `list --title`. "
                         "(For the Venice Commission a few numbers are missing; see SKILL.md.)")
    if k[3] in versions:
        pick = k[3]
    elif len(versions) == 1:
        pick = versions[0]
    else:
        raise SystemExit(f"{ref!r} has several versions. Give the one you mean:\n" + "\n".join(line(d) for d in one_each(own, lang)))
    of_it = [d for d in own if ref_key(d["ref"])[3] == pick]
    want = lang or "ENG"
    hits = [d for d in of_it if want in d["langs"]]
    if not hits and lang:
        raise SystemExit(f"No version of {of_it[0]['ref']} in {lang}. There is: {', '.join(sorted({x for d in of_it for x in d['langs']}))}.")
    hits = hits or [d for d in of_it if "FRE" in d["langs"]] or of_it
    # Twice in one language: the one with that language's own title, then the newest file
    hits.sort(key=lambda d: (d["corp"] not in (VENICE, MINISTERS), d["id"]))
    return {**hits[0], "all": sorted({x for d in of_it for x in d["langs"]}), "asked": k, "versions": [v for v in versions if v != pick], "twins": hits[1:]}


def fetch(d: dict) -> tuple[Path, str]:
    base = cache_dir() / reader.DOCS / re.sub(r"[^\w()-]+", "_", (d["ref"] or "paper") + "_" + d["id"])[:120]
    page, pdf, txt = (Path(f"{base}{x}") for x in (".html", ".pdf", ".txt"))
    if not (_fresh(page, 86400 * 7) or _fresh(pdf, 86400 * 7)):
        data = reader.request(url_of(d), timeout=180)
        txt.unlink(missing_ok=True)
        if b"%PDF" in data[:1024]:
            page.unlink(missing_ok=True)
            _write(pdf, data)
        elif re.search(rb"<(?:p|div|li|td)[\s>]", data) and b"<title>Just a moment" not in data[:20000]:
            pdf.unlink(missing_ok=True)
            _write(page, data)
        else:
            raise Unreachable(f"The site gave no text for this document. Give the user the link: {url_of(d)}")
    if page.is_file():
        text = html_to_text(page.read_text(encoding="utf-8", errors="replace"))
        _write(txt, text.encode("utf-8"))
        return page, text
    return pdf, pdf_text(pdf, txt)


def introduce(d: dict) -> None:
    what, kind, whose = what_is(d)
    print(f"{d['title'] or '(not in the general search: the file may still open)'}\n{what} | {d['ref'] or 'no number'} | {when_of(d)} | {d['lang']}"
          f"\nURL: {url_of(d)}\nWhose text: {whose}")
    if d.get("asked") and d["asked"][3] != (got := (ref_key(d["ref"]) or d["asked"])[3]):
        note(f"this is the version {got!r}, the only one there." if got else "only the version without a suffix is there.")
    if d.get("versions"):
        k = d["asked"]
        base = forms(k)[0]
        print("OTHER VERSIONS OF THIS NUMBER: " + ", ".join(f"{base}{'-' if k[0] == 'REC' and v else ''}{v or ' (the first)'}" for v in d["versions"])
              + ". A revised or corrected version replaces the earlier one: use that, unless the user means the older text.")
    if kind == "recommendation" and d["lang"] not in ("ENG", "FRE"):
        note("a translation, usually unofficial: the English and French texts are the authentic ones.")


def open_doc(a: argparse.Namespace, ref: str | None) -> tuple[dict, Path, str]:
    if a.file:
        d, path, text = open_file(a)
    else:
        if not ref:
            raise SystemExit("Give the document, or --file with a PDF.")
        d = resolve(ref, a.lang)
        introduce(d)
        path, text = fetch(d)
    tell_scan(path, text)
    if (k := ref_key(d.get("ref", ""))) and (k[0].startswith("CDL") or is_rec(d)):
        def own(s: str) -> str:
            x = ref_key(s)
            return str(x[:3]) if x and x[0][:3] == k[0][:3] else ""

        if number := reader.other_number(text, own, str(k[:3])):
            print(f"THE FIRST PAGE HAS ANOTHER NUMBER: {number}, not {d['ref']}. See which is this document's own before you cite it.")
    return d, path, text


def pdf_url(d: dict) -> str:
    return pages_url(d)


reader.open_doc, reader.pdf_url = open_doc, pdf_url
reader.PDF_NOTE = "  (the Commission's own file: its wording and date can differ from this text)"


_REPLACES = r"(?:replac|supersed|repeal|revok|remplac)\w*"


def replaced_by(k: tuple[str, int, int, str], text: str) -> str:
    """The sentence in which a later recommendation says that it replaces number k, or ""."""
    flat = " ".join(re.sub(r"[*_]|\[fn [^\]]*\]", "", text).split())
    yy, y, n = f"{k[1] % 100:02d}", k[1], k[2]
    number = rf"(?:Rec|R)\s?\((?:{y}|{yy})\)\s?{n}(?!\d)"
    for m in re.finditer(rf"(?i){_REPLACES}(?P<between>[^.;]{{0,60}}(?:No\.)?[^.;]{{0,160}}?){number}"
                         rf"|{number}[^.;]{{0,120}}?\b(?:is|are|be|been|was) (?:hereby )?{_REPLACES}"
                         rf"|\breplaces[^.;:]{{0,80}}:.{{0,500}}?{number}", flat):  # "Replaces by the text of the present recommendation:", and a list
        return flat[max(0, m.start() - 60):m.end() + 40].strip()
    return ""


def later(d: dict) -> None:
    """Is this recommendation still current? The titles seldom tell (8 of 734),
    so the later ones that cite it and have the word "replace" are read."""
    k = ref_key(d["ref"])
    if not k or what_is(d)[1] != "recommendation":
        return
    names = cited(k)
    scope = [SOURCES["cm"], 'CoELanguageId:"eng"', f'CoEValidationDate>="{d["when"] or str(k[1]) + "-01-01"}"', "(" + " OR ".join(map(quoted, names)) + ")"]

    def recs(clauses: list[str]) -> list[dict]:
        return [x for x in ask_site(clauses, most=300)[0] if (r := ref_key(x["ref"])) and r[0] == "REC" and r != k and what_is(x)[1] == "recommendation"]

    said, unread = [], []
    try:
        cite = recs(scope)
        maybe = recs(scope + ['("replaces" OR "supersedes" OR "repeals")'])  # the site finds "replacing" and "replaced" too
    except Unreachable as e:
        if str(e).startswith("BLOCKED"):
            raise
        print("COULD NOT CHECK whether a later recommendation replaces this one. Tell the user.")
        return
    for x in maybe[:12]:
        try:
            if q := replaced_by(k, fetch(x)[1]):
                said.append((x, q))
        except Unreachable:
            unread.append(x["ref"])
    unread += [x["ref"] for x in maybe[12:]]
    in_title = re.search(r"(?i)\[[^\]]*(?:replaced|remplac)[^\]]*\]", d["title"])
    if in_title:
        print(f"REPLACED, by its title: {in_title.group()}")
    if said:  # the first is the one that replaced it: later ones can be telling of that
        said.sort(key=lambda z: z[0]["when"])
        x, q = said[0]
        print(f"REPLACED, IT SEEMS, by {x['ref']} ({x['when'][:4]}): '... {q} ...'"
              + (f"\n  Also said in: {', '.join(z['ref'] for z, _ in said[1:])}" if said[1:] else ""))
    if in_title or said:
        print("  Read that sentence (it can be a part only), tell the user, and cite the later one as the current standard.")
    else:
        print("No later recommendation found that says it replaces this one.")
    if unread:
        print(f"NOT READ for this: {', '.join(unread)}")
    if cite:
        print(f"Later recommendations that cite it ({len(cite)}): " + ", ".join(x["ref"] for x in cite[:12]) + (" ..." if len(cite) > 12 else ""))


def memorandum(d: dict) -> None:
    k = ref_key(d["ref"])
    if not k or what_is(d)[1] != "recommendation":
        return
    n = forms(k)[0]
    ways = [f"CoEReference:{quoted(forms(('EXP', *k[1:]))[0])}", f'((Title:"explanatory memorandum" OR Title:"commentary") AND (Title:{quoted(n)} OR {quoted(n)}))']
    try:
        docs, _ = ask_site([f"CoECorporateAuthorId={MINISTERS}", "(" + " OR ".join(ways) + ")"], most=200)
    except Unreachable as e:
        if str(e).startswith("BLOCKED"):
            raise
        print("COULD NOT CHECK for an explanatory memorandum.")
        return
    whole = re.compile(re.escape(norm(n)) + r"(?!\d)")
    mine = [x for x in docs if what_is(x)[1] == "memorandum" and ((ref_key(x["ref"]) or ("",))[:3] == ("EXP", *k[1:3]) or whole.search(norm(x["title"])))]
    mine = [x for x in mine if "final" in x["ref"].lower() or x["ref"].startswith("Exp")] or mine
    eng = [x for x in mine if "ENG" in x["langs"]] or mine
    if eng:
        print("Explanatory memorandum: " + "; ".join(f"doc \"rm:{x['id']}\" ({x['ref']}, {x['lang']}{'' if 'DRAFT' not in what_is(x)[0] else ', A DRAFT'}"
                                                      + (f"; OF {x['when'][:4]}, SO IT EXPLAINS AN EARLIER VERSION: see what was changed in {d['when'][:4]}" if x["when"] and d["when"][:4] > x["when"][:4] else "") + ")" for x in eng[:3]))
    else:
        print(f"Explanatory memorandum: none found under this number. `search \"{n}\" --type memorandum` looks wider.")


# ---------------------------------------------------------------------------
# The points of a recommendation. It has a preamble, a few numbered points that
# recommend, and an appendix whose rules can be numbered 1, 1.1, I, a), begin
# again under each heading, or have no numbers. So a number can occur many times
# and every one is shown with its place, instead of picking one series.

_LABEL = re.compile(r"[\s*_]{0,8}(?:(?P<kind>Principle|Rule|Guideline|Article|Principe|Règle|Ligne directrice)\s+)?(?P<n>\d{1,3}(?:[A-Z](?=[.\s]))?(?:\.\d{1,3}){0,3}(?:(?<=\.\d)\.[a-z]|(?<=\.\d\d)\.[a-z])?)(?P<end>[*_]{0,4}[.)]|(?=[\s*]))[*_]{0,4}(?=\s|$|[^\W\d])")
_PART = re.compile(r"(?i)[\s*_#]*(?:(?P<app>(?:appendix|annex|annexe)\b(?!\s+(?:to|of) this)(?:[^.;]|\bNo\.){0,90})|(?P<exp>explanatory (?:memorandum|report)|commentary|exposé des motifs))[\s*_]*$")
_FURNITURE = re.compile(r"\s*(?:(?:\d+\s+)?(?:CM/)?Rec\(\d+\)\d+(?:-rev)?(?:\s+\d+)?|[-–\s]*\d{1,3}[-–\s]*|Website: www\.coe\.int/cm|(?:\d+\s+)?Recommendation No\. R \(\d+\) \d+(?:\s+\d+)?)\s*")


FOOT = "[footnotes on this page] "


def rec_lines(text: str) -> list[str]:
    """The text's lines, or a Word text's paragraphs, without page headers and numbers."""
    if "\f" not in text:
        return blocks_of(text)
    out, own = [], frozenset()
    for lo, cut, end in pt._bodies(text, own):
        if not re.match(r"\s*(?:\d{1,2}\s+[^\W\d_]|\d{1,2}\.?\s*\n|[*]|\[fn)", text[cut:end + 1]):
            cut = end  # "3. Restrictions ..." is a rule: these papers' footnotes have no full stop, or stand under their number
        lines = text[lo:cut].split("\n")
        full = [i for i, x in enumerate(lines) if x.strip()]
        edge = set(full[:2] + full[-3:])
        out += [x for i, x in enumerate(lines) if not (i in edge and _FURNITURE.fullmatch(x))]
        if note := " ".join(text[cut:end].split()):
            out += ["", FOOT + note, ""]
    return out


def heading_like(x: str) -> bool:
    s = x.strip().strip("*_ ")
    return looks_like_heading(x.strip()) and len(s) < 110 or bool(re.fullmatch(r"(?:Part|Section|Chapter|Partie|Chapitre) [IVX\d]+|[IVX]{1,5}\.? .{3,100}", s))


def points(lines: list[str]) -> list[dict]:
    """[{"at", "label", "part", "head"}], in the text's order."""
    out: list[dict] = []
    part, head, top, seen, started, blank = "the recommendation itself", "", 0, set(), False, True
    paged = not any("\n" in x or len(x) > 300 for x in lines[:200])
    for i, x in enumerate(lines):
        if not x.strip():
            blank = True
            continue
        s = x.strip()
        if s == "FOOTNOTES":
            break
        if s.startswith(FOOT.strip()) or (s == "1." or re.match(r"1\.? +When", s)) and re.search(r"(?i)when (?:this|the)(?: revised)? recommendation was adopted|when adopting this", " ".join(lines[i:i + 4])):
            continue  # a State's reservation, printed as a footnote
        if (m := _PART.match(s)) and len(s) < 130:
            name = " ".join(re.sub(r"[*_#]", "", s).split())
            if norm(name) != norm(part):  # else a header repeated on each page
                part, head, top, seen, started = name, "", 0, set(), True
            blank = False
            continue
        m = _LABEL.match(x)
        ok = False
        if m and not re.match(r"\s*(?:of|to) the\b", x[m.end():]) and (m["kind"] or m["end"] or "." in m["n"] or m["n"][-1].isupper() or len(s) <= len(m["n"]) + 2):
            # 60.6.a; and 16A, a rule put in after 16
            letter = re.sub(r"[^A-Z]", "", m["n"])
            nums = [int(v) if v.isdigit() else ord(v) - 96 for v in m["n"].replace(letter, "").split(".")]
            if m["kind"]:
                ok = nums[0] <= top + 3 or nums[0] == 1
            elif letter:
                ok = nums[0] in (top, top + 1)
            elif len(nums) == 1:
                # "15. of the Statute" at a line's start, or a year, does not continue any series. A heading's own list starts again from 1
                ok = nums[0] == 1 or top < nums[0] <= top + 4
            else:
                ok = nums[-1] in (0, 1) or any((*nums[:-1], nums[-1] - j) in seen for j in (1, 2, 3)) or (tuple(nums[:-1]) in seen and nums[-1] < 4)
                ok = ok and (nums[0] <= top + 4)
            if ok and paged and not blank and nums[0] != 1 and re.match(r"[\s*]*[\d.]+[.)]?\s+[a-zà-ÿ]", x) and len(nums) == 1 and part.lower().startswith("app"):
                ok = nums[0] == top + 1
        if ok:
            if nums == [1] and top > 1:
                seen = set()
            top = nums[0]
            seen.add(tuple(nums) if not letter else m["n"])
            out.append({"at": i, "label": m["n"], "part": part, "head": head, "name": (m["kind"] or "") and f"{m['kind']} {m['n']}"})
            alone = not paged or i + 1 == len(lines) or not lines[i + 1].strip()
            if m["kind"] or len(nums) == 1 and alone and heading_like(x) and len(s) < 100:
                head = " ".join(re.sub(r"[*_]", "", s).split())
        elif (blank or not paged) and heading_like(x) and (started or out):
            head = " ".join(re.sub(r"[*_]", "", s).split())
        blank = False
    return out


def own_text(lines: list[str], pts: list[dict], i: int) -> str:
    """From one label to the next that is not below it, a heading, or a new part."""
    p, end = pts[i], len(lines)
    for q in pts[i + 1:]:
        if q["part"] != p["part"] or not q["label"].startswith(p["label"] + "."):
            end = q["at"]
            break
    body = []
    for j in range(p["at"], end):
        x = lines[j]
        if j > p["at"] and x.strip() and (x.strip() == "FOOTNOTES" or _PART.match(x.strip()) and len(x.strip()) < 130):
            break
        body.append(x)
    while len(body) > 1 and (not body[-1].strip() or heading_like(body[-1]) and not re.search(r"[.;:,]\W*$", body[-1])):
        body.pop()
    return ("\n" if any("\n" not in x and len(x) < 130 for x in body[:1]) and len(body) > 1 and not any(len(x) > 200 for x in body) else "\n\n").join(body).strip()


def place(p: dict) -> str:
    return p["part"] + (f" > {p['head']}" if p["head"] and p["head"] != p["name"] else "")


def numbering(pts: list[dict]) -> str:
    if not pts:
        return "NO NUMBERED POINTS: cite by heading or principle, and quote with `grep` or from the .txt."
    parts: dict[str, list[dict]] = {}
    for p in pts:
        parts.setdefault(p["part"], []).append(p)
    out = ["Numbered points, part by part (`para` takes these numbers):"]
    for name, ps in parts.items():
        tops = [p["label"] for p in ps if "." not in p["label"]] or [p["label"] for p in ps]
        again = len(tops) - len(set(tops))
        out.append(f"  {name}: {tops[0]}-{tops[-1] if not again else max(tops, key=lambda t: float('.'.join(t.split('.')[:2])))}"
                   + (f", {len(ps) - len([p for p in ps if '.' not in p['label']])} below them (1.1 ...)" if any("." in p["label"] for p in ps) and any("." not in p["label"] for p in ps) else "")
                   + (". THE NUMBERS BEGIN AGAIN under new headings: cite with the heading" if again else ""))
    if len(parts) > 1:
        out.append("  The same number can be in several parts: say which (\"para. 2 of the recommendation\", \"Appendix, para. 2\").")
    return "\n".join(out)


def cmd_get(a: argparse.Namespace) -> None:
    refs, failed = a.doc or [None], []
    for ref in refs:
        if len(refs) > 1:
            print(f"\n=== {ref}")
        try:
            get_one(a, ref)
        except SystemExit as e:
            if len(refs) == 1 or str(e).startswith("BLOCKED"):
                raise
            print(e)
            failed.append(ref)
    if failed:
        print()
        note(f"NOT READ: {', '.join(failed)}. Say so to the user.")


def get_one(a: argparse.Namespace, ref: str | None) -> None:
    if a.file or not ref:
        return reader.get_one(a, ref)
    d = resolve(ref, a.lang)
    if not is_rec(d):
        return reader.get_one(a, ref)
    d, path, text = open_doc(a, ref)
    later(d)
    memorandum(d)
    words = len(text.split())
    print(f"File: {path}\nText: {path.with_suffix('.txt')}  ({words} words)")
    if "\f" in text and pt.is_scan(text):
        return
    print(numbering(points(rec_lines(text))))
    if words <= reader.SHORT:
        print("\n" + text.replace("\f", "\n").strip())
    else:
        print("NOT PRINTED, because it is long: use `outline`, `para` or `grep`, or read the .txt.")


def cmd_outline(a: argparse.Namespace) -> None:
    if a.file or not a.doc or not is_rec(resolve(a.doc, a.lang)):
        return reader.cmd_outline(a)
    _, _, text = open_doc(a, a.doc)
    lines = rec_lines(text)
    pts = points(lines)
    print("\n" + numbering(pts) + "\n")
    rows: list[tuple[int, str]] = []
    first = {p["at"]: p for p in pts}
    begun = False
    for i, x in enumerate(lines):
        s = " ".join(re.sub(r"[*_]", "", x).split())
        if s == "FOOTNOTES":
            break
        begun = begun or bool(_PART.match(x.strip())) or bool(re.search(r"(?i)recommends? (?:that|to|the)|recommande", s))
        if not s or not begun:
            continue
        if _PART.match(x.strip()) and len(s) < 130:
            rows.append((i, s.upper() if len(s) < 60 else s))
        elif i in first and "." not in first[i]["label"]:
            rows.append((i, "    " + s[:110] + (" ..." if len(s) > 110 else "")))
        elif i not in first and heading_like(x):
            rows.append((i, "  " + s))
    n = a.limit or 150
    for _, x in rows[:n]:
        print(x)
    if len(rows) > n:
        print(f"  ... {len(rows) - n} more lines: --limit {len(rows)}")
    print("[Headings are recognised by their form: one can be missing.]")


def cmd_para(a: argparse.Namespace) -> None:
    ref, spec = reader.split_target(a)
    d = {} if a.file else resolve(ref, a.lang)
    if not is_rec(d):
        if re.search(r"\d\.\d", spec) and not a.file:
            raise SystemExit("Points such as 18.1 are found in recommendations only. For this document give paragraph numbers, or use `grep`.")
        return reader.cmd_para(a)
    _, _, text = open_doc(a, ref)
    lines = rec_lines(text)
    pts = points(lines)
    if not pts:
        raise SystemExit("NO NUMBERED POINTS in this text. `outline` shows the headings, `grep` finds a passage.")
    wanted: list[str] = []
    for x in re.split(r"[,;]\s*", spec.strip()):
        if re.fullmatch(r"\d{1,3}[a-z](?:\..*)?", x.strip()) and any(p["label"] == (up := re.sub("[a-z]", lambda m: m.group().upper(), x.strip(), count=1)) or p["label"].startswith(up + ".") for p in pts):
            x = up  # rule 53a is 53A
        x = re.sub(r"(?i)^(?:para(?:graph)?s?|points?|rules?|principles?|articles?)\.?\s*", "", x.strip()).rstrip(".")
        if m := re.fullmatch(r"(\d{1,3})\s*[-–]\s*(\d{1,3})", x):
            lo, hi = int(m.group(1)), int(m.group(2))
            if hi < lo or hi - lo > 40:
                raise SystemExit("At most 40 points at a time.")
            wanted += [str(n) for n in range(lo, hi + 1)]
        elif re.fullmatch(r"\d{1,3}[A-Z]?(?:\.\d{1,3})*(?:\.?[a-z])?", x):
            wanted.append(x if not re.search(r"\d[a-z]$", x) else x[:-1] + "." + x[-1])
        else:
            raise SystemExit(f"{x!r}: give numbers, as 5, 3-6 or 18.1. For a heading or a lettered principle use `grep`.")
    for w in wanted:
        letter = re.search(r"\.([a-z])$", w) if not any(p["label"] == w for p in pts) else None  # else a list inside the point
        num = w[:letter.start()] if letter else w
        hits = [i for i, p in enumerate(pts) if p["label"] == num]
        if not hits:  # "18" when the text has only 18.1, 18.2
            hits = [i for i, p in enumerate(pts) if p["label"].startswith(num + ".") and p["label"].count(".") == num.count(".") + 1]
            if not hits:
                print(f"\n[{w}] NOT FOUND as a numbered point. It can be there without being recognised: `grep`, or read the .txt.")
                continue
        elif len(hits) > 1:
            print(f"\n[{w}] OCCURS {len(hits)} TIMES in this text: tell from the place which one is meant, and give the place when you cite it.")
        for i in hits[:25]:
            print(f"\n[{pts[i]['label']}] {place(pts[i])}\n{own_text(lines, pts, i)}")
        if letter:
            note(f"letter ({letter.group(1)}) is in the text above.")
        if len(hits) > 25:
            print(f"[{len(hits) - 25} more: read the .txt]")
    reserved(text, wanted)
    if marks := dict.fromkeys(re.findall(r"\[fn ([^\]]+)\]", "\n".join(own_text(lines, pts, i) for i, p in enumerate(pts) if p["label"] in wanted))):
        print("\nFootnotes:")
        for m in marks:
            for x in lines:
                if x.startswith(f"[fn {m}] "):
                    print("  " + x)


def reserved(text: str, wanted: list[str]) -> None:
    """Tell of States' reservations, which stand in a footnote on the first page."""
    flat = " ".join(text.split())
    at = [m.start() for m in re.finditer(r"(?i)reserv\w+ (?:the|his|her|their|its) (?:right|position)|the right of (?:his|her|their|its) government to comply", flat)]
    if not at:
        return
    near = " ".join(flat[max(0, i - 200):i + 500] for i in at)
    plain = re.sub(r"(?i)(\brules? \w+), paragraphs? \w+", r"\1", near)  # "Rule 43, paragraph 2" is 43.2, not 2
    named = [w for w in wanted if re.search(rf"(?i)\b(?:rules?|paragraphs?|principles?|points?|articles?|and|,) ?{re.escape(w)}(?![\d\w])", plain) or "." in w and re.search(
        rf"(?i)\brules? {re.escape(w.split('.')[0])}, paragraphs? {re.escape(w.split('.')[1])}\b", near)]
    print()
    note((f"A STATE HAS RESERVED ITS POSITION on {', '.join(named)}, it seems" if named else "one or more States have reserved their position on parts of this recommendation")
         + ": `grep <doc> reserve` shows the footnote. Mention it if the State's position matters.")


def cmd_grep(a: argparse.Namespace) -> None:
    refs = [] if a.file else [x.strip() for x in a.target[0].split(",") if x.strip()]
    if len(refs) != 1 or not is_rec(resolve(refs[0], a.lang)):
        return reader.cmd_grep(a)
    phrase = " ".join(a.target[1:])
    if not norm(phrase):
        raise SystemExit("Give the document (in quotes) and the phrase.")
    _, _, text = open_doc(a, refs[0])
    if "\f" in text and pt.is_scan(text):
        raise SystemExit("A scan without text cannot be searched.")
    lines = rec_lines(text)
    pts, pat = points(lines), re.compile(r"(?<!\w)" + re.escape(norm(phrase)))
    # Join a PDF's lines into its paragraphs, so that a phrase over a line end is found
    chunks: list[tuple[int, str]] = []
    starts = {p["at"] for p in pts}
    for i, x in enumerate(lines):
        if not x.strip():
            chunks.append((i, ""))
        elif "\f" not in text or not chunks or not chunks[-1][1] or i in starts:
            chunks.append((i, x))
        else:
            chunks[-1] = (chunks[-1][0], chunks[-1][1] + "\n" + x)
    hits = []
    for i, x in chunks:
        flat = re.sub(r"(\w)-\n\s*(\w)", r"\1\2", x)
        if x and (pat.search(norm(re.sub(r"\*", "", x))) or pat.search(norm(re.sub(r"\*", "", flat)))):
            before = [p for p in pts if p["at"] <= i]
            where = f"[{before[-1]['label']}] {place(before[-1])}" if before else "[before the numbered points: the title or the preamble]"
            hits.append(f"{where}\n    {x.strip()}")
    n = a.limit or 10
    print(f"\n{len(hits)} passage{'' if len(hits) == 1 else 's'} with {phrase!r}" + (f"; the first {n} (--limit {len(hits)} shows all):" if len(hits) > n else ":" if hits else "."))
    for x in hits[:n]:
        print("  - " + x)
    if hits:
        note("the number is the nearest one above the passage: check that the passage belongs to it (`para`).")
    else:
        note("only this form of the words was looked for: try another form, or one word of it.")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = common_options()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], parents=[common])
    ap.add_argument("--version", action="version", version=USER_AGENT.split(" ")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_, parents=[common])
        p.set_defaults(fn=fn)
        return p

    for name, fn, help_ in (("list", cmd_list, "documents by State, type, title or year, newest first"), ("search", cmd_search, "full-text search")):
        p = add(name, fn, help_)
        if name == "search":
            p.add_argument("words", nargs="+", help="words or quoted phrases; all must be there")
            p.add_argument("--newest", action="store_true", help="newest first instead of the best match")
        else:
            p.set_defaults(newest=True)
        p.add_argument("--from", dest="source", choices=sorted(SOURCES), default="", help="venice or cm; default both")
        p.add_argument("--state", default="", help="the State a Venice Commission text is about")
        p.add_argument("--type", choices=KINDS[:-1])
        p.add_argument("--title", action="append", help="words of the title, as a phrase; can be repeated")
        p.add_argument("--since", default="", help="year: 2020")
        p.add_argument("--until", default="")
        p.add_argument("--lang", type=language, default="")
        p.add_argument("--drafts", action="store_true", help="also the Venice Commission's other series, not only adopted texts")
        p.add_argument("--limit", type=int, default=0)
    reader.add_reading(add, get=cmd_get, outline=cmd_outline, para=cmd_para, grep=cmd_grep)
    ap.commands = sub.choices
    return ap


def main(argv: list[str] | None = None) -> int:
    return reader.main(build_parser(), argv)


if __name__ == "__main__":
    reader.run(main)
