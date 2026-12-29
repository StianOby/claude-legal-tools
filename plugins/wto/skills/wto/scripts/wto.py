#!/usr/bin/env python3
"""wto.py - WTO dispute settlement, read live from www.wto.org: the disputes
and their data, panel and Appellate Body reports, arbitral awards, GATT 1947
reports, the agreements and the Analytical Index. Stdlib only, and `pdftotext`
(poppler).

www.wto.org comes first. The WTO's document database, docs.wto.org, asks
automated clients to stay out (robots.txt). By the maintainer's decision this
script asks it for one thing only: a single report that the user has named and
www.wto.org lacks, at most ten an hour. How it all works: docs/wto.md in the repo.
"""
from __future__ import annotations

import argparse
import bisect
import html
import io
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from contextlib import redirect_stdout
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agreements as ag  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402

VERSION = "0.1.6"
WTO = "https://www.wto.org"
DISPU = WTO + "/english/tratop_e/dispu_e/"
AI = "/english/res_e/publications_e/ai17_e/"
DOL = "https://docs.wto.org/dol2fe/Pages/FE_Search/FE_S_S006.aspx?DataSource=Cat&query=@Symbol={}&Language=English&Context=ScriptedSearches&languageUIChanged=true"
DOL_FILE = "https://docs.wto.org/dol2fe/Pages/SS/directdoc2.aspx?filename={}&Open=True"
DOL_MOST = 10  # reports looked up in the document database in an hour
DAY = 86400


# ---------------------------------------------------------------------------
# The site's pages and data files


def site(path: str) -> str | None:
    """A page or data file as text, kept for a day. None when the site says it
    has no such page: it then answers 200 with an error page."""
    kept = reader.cache_dir() / "site" / re.sub(r"\W+", "_", path)
    if kept.is_file() and time.time() - kept.stat().st_mtime < DAY:
        return kept.read_text(encoding="utf-8")
    data = reader.request(WTO + path)
    if data is None or b"The page cannot be found" in data[:20000]:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", "replace")
    reader.write(kept, text)
    return text


def need(path: str, sign: str) -> str:
    text = site(path)
    if text is None or sign not in text:
        raise SystemExit(f"COULD NOT CHECK: {WTO}{path} did not have the data this skill expects; the site may have changed. "
                         "This says nothing about whether the dispute or report exists. Tell the user.")
    return text


_FIELD = re.compile(r'(\w+)\s*:\s*(?:"((?:[^"\\]|\\.)*)"|(\w+))')


def clean(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s.replace('\\"', '"')))
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=8)
def records(path: str, name: str) -> tuple[dict[str, str], ...]:
    """The entries of a JavaScript array on the site, with its index as _n."""
    text = need(path, name + "[")
    out = []
    for m in re.finditer(rf"(?ms)^{name}\[(\d+|{name}\.length)\]\s*=\s*\{{(.*?)^\s*\}};?", text):
        out.append({"_n": m.group(1)} | {f.group(1): clean(f.group(2) or f.group(3) or "") for f in _FIELD.finditer(m.group(2))})
    if not out:
        raise SystemExit(f"COULD NOT CHECK: no entries of {name} were recognised in {WTO}{path}; the site may have changed. Tell the user.")
    return tuple(out)


ARRAYS = "/library/disputes/dispute_arrays_e.js"


@lru_cache(maxsize=1)
def disputes() -> dict[int, dict[str, str]]:
    return {int(r["_n"]): r for r in records("/library/disputes/dispute_case_arrays_e.js", "ds_array")}


@lru_cache(maxsize=1)
def dates() -> dict[int, dict[str, str]]:
    return {int(r["_n"]): r for r in records("/library/disputes/ds_dates_array.js", "ds_dates_array")}


@lru_cache(maxsize=1)
def countries() -> dict[str, str]:
    return {r["code"]: r["name"] for r in records("/library/news/news_vars_e.js", "country") if r.get("code")}


@lru_cache(maxsize=1)
def statuses() -> dict[str, str]:
    return {r["status_code"]: r["status_name"] for r in records(ARRAYS, "ds_status")}


@lru_cache(maxsize=1)
def codes() -> tuple[dict[str, str], dict[str, str]]:
    """Agreement code -> short name, article code -> number."""
    return ({r["agreement_id"]: r["agreement_short_name"] for r in records(ARRAYS, "ds_agreement")},
            {r["article_id"]: r["article_name"] for r in records(ARRAYS, "ds_article")})


def country(code: str, start: str = "") -> str:
    """A member's name when the dispute began, as the site's own script has it."""
    if code == "EEC" and start and start < "2009/12/01":
        return "European Communities"
    if code == "TUR" and start and start < "2022/06/01":
        return "Turkey"
    return countries().get(code, code)


def split(field: str) -> list[str]:
    return [x for x in field.split("#") if x]


def cited(field: str) -> dict[str, list[str]]:
    """{agreement: its articles} from "A9_889#A9_911"."""
    names, arts = codes()
    out: dict[str, list[str]] = {}
    for x in split(field):
        a, _, n = x.partition("_")
        got = out.setdefault(names.get(a, a), [])
        if (art := arts.get(n, "")) and art != "General" and art not in got:
            got.append(art)
    return out


def date(s: str) -> str:
    """The site's 1996/10/08, 2001_11_21 and 15.05.1998 as 1996-10-08."""
    if m := re.match(r"(\d{4})[/_](\d\d)[/_](\d\d)", s):
        return "-".join(m.groups())
    if m := re.match(r"(\d\d)\.(\d\d)\.(\d{4})", s):
        return "-".join(reversed(m.groups()))
    return s


# ---------------------------------------------------------------------------
# The WTO's own list of reports with their citations


_TYPE = re.compile(r"(?:For a general citation|(?:(?:Final )?Panel Reports?|Appellate Body Reports?|Awards? of the Arbitrators?|Decisions? by the Arbitrators?|"
                   r"Reports? of the Arbitrators?)(?:,| as(?: issued)?|$))")
_SYMBOL = re.compile(r"WT/(?:DS(\d+)/(AB/RW2|AB/RW|AB/R|RW2|RW|RPT\d*|R|ARB\d*|\d+)(?:/([A-Z]{3}|\d+))?|L/\d+)")


def own(cite: str) -> str:
    """A citation without the reports it only refers to ("as modified by ...")."""
    cite = re.sub(r"^For a general citation.*?use: ?", "", cite)
    return re.split(r",? (?:as )?(?:modified|upheld|reversed)|; appeal withdrawn", cite)[0]


def parse_citations(text: str) -> list[dict]:
    """The English columns of the list (pdftotext -layout, cropped): number,
    short title, citation. A row can go on to the next page."""
    out: list[dict] = []
    for sheet in text.split("\f"):
        lines = sheet.split("\n")
        cols = Counter(m.start(1) for x in lines if (m := re.search(r"\s\s((?:Panel Report|Appellate Body|Award of|Decision by|Report of))", x)))
        if not cols:
            continue
        col, on = min(cols), False
        for x in lines:
            if "Short title" in x:
                on = True
                continue
            if "Please direct any queries" in x:  # the list ends
                return out
            if not on or "WTO DISPUTE CASES" in x or not x.strip():
                continue
            left, right = x[:col - 1], x[col - 1:].strip()
            m = re.match(r"\s{0,5}((?:L?\d[\d, /]*)?)(.*)", left)
            ds, short = m.group(1).strip(), m.group(2).strip()  # type: ignore[union-attr]
            ended = not out or re.search(r"(?:\d|reported|\)|\.)$", out[-1]["cite"])
            if _TYPE.match(right) and (ended or ds and short):
                out.append({"ds": ds, "short": short, "cite": right})
            elif out:
                for k, v in (("ds", ds), ("short", short), ("cite", right)):
                    out[-1][k] = (out[-1][k] + " " + v).strip()
    return out


@lru_cache(maxsize=1)
def citations() -> tuple[list[dict], str]:
    """(entries, the list's date). Kept for a week."""
    kept = reader.cache_dir() / "site" / f"citations-{VERSION}.json"
    if kept.is_file() and time.time() - kept.stat().st_mtime < 7 * DAY:
        got = json.loads(kept.read_text(encoding="utf-8"))
        return got["entries"], got["date"]
    data = reader.request(DISPU + "citations_e.pdf")
    if data is None or b"%PDF" not in data[:1024]:
        raise SystemExit(f"COULD NOT CHECK: the WTO's list of reports ({DISPU}citations_e.pdf) did not come. This says nothing about the report. "
                         "Try again; `case` works without it.")
    pdf = kept.with_name("citations.pdf")
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(data)
    r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", "-x", "0", "-y", "0", "-W", "313", "-H", "2000", str(pdf), "-"],
                       capture_output=True, check=False)
    whole = subprocess.run(["pdftotext", "-l", "1", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=False)
    found = [e for e in parse_citations(r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")) if e["cite"]]
    if len(found) < 400:
        raise SystemExit(f"COULD NOT CHECK: only {len(found)} reports were recognised in the WTO's list, which has over 500; its layout may have "
                         "changed. Tell the user.")
    m = re.search(r"\b\d{1,2} [A-Z][A-Za-z]+ 20\d\d\b", whole.stdout.decode("utf-8", "replace"))
    reader.write(kept, json.dumps({"entries": found, "date": m.group(0).title() if m else "no date found"}))
    return found, m.group(0).title() if m else "no date found"


def kind(e: dict) -> str:
    """panel, ab, arb; with -rw for compliance proceedings under Article 21.5."""
    c = own(e["cite"])
    k = "ab" if c.startswith("Appellate") else "arb" if re.match(r"Award|Decision|Report of", c) else "panel"
    return k + ("-rw" if re.search(r"/RW2?\b", c) else "")


def symbols(e: dict) -> list[str]:
    return [m.group(0) for m in _SYMBOL.finditer(own(e["cite"]))]


def numbers(e: dict) -> list[int]:
    got = {int(m.group(1)) for m in _SYMBOL.finditer(own(e["cite"])) if m.group(1)}
    return sorted(got or {int(x) for x in re.findall(r"\b\d+", e["ds"])})  # not "L616", the award WT/L/616


def general(e: dict) -> bool:
    """An entry for citing several reports together, not a report."""
    return e["cite"].startswith("For a general") or not e["short"]


def reports_of(n: int) -> list[dict]:
    return [e for e in citations()[0] if n in numbers(e) and not general(e)]


def row(e: dict) -> str:
    return f"{', '.join(symbols(e)) or '(no symbol)'}  {e['short']}"


# ---------------------------------------------------------------------------
# From a report to its file on www.wto.org

# Files whose names follow no pattern; each was opened and its first page read
# (2026-12-28 and 29).
ODD = {"WT/DS26/AB/R": "hormab.pdf", "WT/DS48/AB/R": "hormab.pdf", "WT/DS2/AB/R": "2-9.pdf", "WT/DS2/R": "2-9.pdf",
       "WT/DS264/RW": "264rw-0_e.pdf", "WT/DS285/RW": "285rw-a_e.pdf", "WT/DS312/R": "312r-a_e.pdf", "WT/DS267/ARB/1": "267arb_part1_e.pdf",
       "WT/DS267/ARB/2": "267arb_part2_e.pdf", "WT/DS454/AB/R": "460_454abr_e.pdf", "WT/DS460/AB/R": "460_454abr_e.pdf",
       "WT/DS461/13": "461_14_e.pdf", "WT/DS583/ARB25": "583-13_e.pdf"}
# The Byrd Amendment: a to f are awards of their own, one for each complainant.
ODD |= {f"WT/DS217/ARB/{x}": f"217arb_{n}_e.pdf" for n, x in zip("abcdef", ("EEC", "CHL", "JPN", "BRA", "KOR", "IND"))}
ODD |= {"WT/DS234/ARB/CAN": "234arb_a_e.pdf", "WT/DS234/ARB/MEX": "234arb_b_e.pdf"}
# A file with more than one report in it: the pages of each. Without this a
# paragraph of the panel's would be given as the Appellate Body's.
WITHIN = {("2-9.pdf", "WT/DS2/AB/R"): (1, 31), ("2-9.pdf", "WT/DS2/R"): (32, 999)}
_SUFFIX = {"AB/R": "abr", "AB/RW": "abrw", "AB/RW2": "abrw2", "R": "r", "RW": "rw", "RW2": "rw2"}


def stems(e: dict) -> list[str]:
    """How the site can have named the file: by the DS number, or by all the
    numbers of a report issued for several disputes."""
    sets = [numbers(e)]
    for other in citations()[0]:  # "for a general citation" and joint entries
        if other is not e and kind(other) == kind(e) and set(numbers(e)) < set(numbers(other)):
            sets.append(numbers(other))
    out = []
    for s in sets:
        out += ["_".join(map(str, s)), f"{s[0]}_{s[-1]}", "-".join(map(str, s))] if len(s) > 1 else [str(s[0])]
    return list(dict.fromkeys(out + [str(numbers(e)[0])]))


def file_names(e: dict) -> list[str]:
    syms = [m for m in _SYMBOL.finditer(own(e["cite"])) if m.group(1)]
    if not syms:
        return []
    out = [ODD[m.group(0)] for m in syms if m.group(0) in ODD]
    # Two reports in one document can be of different kinds (Bananas: AB/RW2/ECU
    # and AB/RW/USA in 27abrw_e.pdf), so the names are tried for each.
    for kind_, party in dict.fromkeys((m.group(2), (m.group(3) or "").lower()) for m in syms):
        suffix = _SUFFIX.get(kind_, "arb" if kind(e) == "arb" else "r")
        for s in stems(e):
            if party.isalpha():
                out += [f"{s}{suffix}_{party}_e.pdf", f"{s}{suffix}{party}_e.pdf"]
            out += [f"{s}{suffix}_e.pdf", f"{s}_{suffix}_e.pdf", f"{s}{suffix}_1_e.pdf", f"{s}{suffix}_a_e.pdf", f"{s}{suffix}.pdf"]
            if suffix == "r":
                out += [f"{s}r00.pdf"]
            if kind_ not in _SUFFIX:  # an award, or a panel report attached to a notice of appeal under Article 25
                out += [f"{s}_{kind_.lower()}_e.pdf", f"{s}{kind_.lower()}_e.pdf", f"{s}-{kind_.lower()}.pdf",
                        f"{s}-{kind_.lower()}_e.pdf", f"{s}_{kind_.lower()}_arb_e.pdf", f"{s}arb_{kind_.lower()}_e.pdf"]
    return list(dict.fromkeys(out))


def exists(url: str) -> bool:
    """Whether the site has this PDF. It sends a missing file to its error page."""
    for attempt in (1, 2):
        time.sleep(max(0.0, reader._last + reader.GAP - time.time()))
        req = urllib.request.Request(url, headers={"User-Agent": reader.USER_AGENT}, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if "pdf" in r.headers.get("Content-Type", ""):
                    return True
                if "error_404" in r.geturl():
                    return False
                raise SystemExit(f"COULD NOT CHECK: {url} answered with something that is neither a PDF nor the site's \"not found\" page. "
                                 "This says nothing about the report.")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            if e.code in (401, 403, 429) or attempt == 2:
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry or look for a way around it; tell the user. This says nothing about the report.")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 2:
                raise SystemExit(f"COULD NOT CHECK: {url}: {e}")
        finally:
            reader._last = time.time()
    return False


def locate(e: dict, but: tuple[str, ...] = ()) -> list[str]:
    """The names of the report's file, or files when it is in parts (a, b, c).
    but: files that were opened and are another document."""
    index = reader.cache_dir() / "site" / f"files-{VERSION}.json"
    known = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    key = " ".join(symbols(e))
    if key in known and known[key][0] not in but:
        return known[key]
    for name in file_names(e):
        if name not in but and exists(DISPU + name):
            found = [name]
            if name in ODD.values():
                pass
            elif m := re.search(r"_(a|1)_e\.pdf$", name):
                for x in "bcdefgh" if m.group(1) == "a" else map(str, range(2, 20)):
                    if not exists(DISPU + (part := name[:m.start()] + f"_{x}_e.pdf")):
                        break
                    found.append(part)
            elif name.endswith("r00.pdf"):  # 58r00 has the arguments only, 58r01 the findings, 58r02 the annexes
                for k in range(1, 20):
                    if not exists(DISPU + (part := f"{name[:-6]}{k:02d}.pdf")):
                        break
                    found.append(part)
            now = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}  # another call can have added to it meanwhile
            reader.write(index, json.dumps(now | {key: found}))
            return found
    return []


# ---------------------------------------------------------------------------
# Finding the document the user means


def wanted_kind(target: str) -> tuple[str, str]:
    """(kind, what is left of the words)."""
    out, rest = "", target
    for k, rx in (("rw", r"\b(?:article |art\.? ?)?21\.5\b|\bcompliance(?: report| panel)?\b|\bRW(?!\d)"),
                  ("arb", r"\b(?:article |art\.? ?)?(?:21\.3(?:\(c\))?|22\.6|25)(?!\w)|\barbitrat(?:ion|ors?)(?: award| decision)?\b|\baward\b"),
                  ("ab", r"\bappellate body(?: reports?)?\b|\bAB(?: reports?)?\b"), ("panel", r"\bpanel(?: reports?)?\b")):
        flags = 0 if k == "ab" and "appellate" not in rest.casefold() else re.I
        if re.search(rx, rest, flags):
            out += f" {k}"
            rest = re.sub(rx, " ", rest, flags=flags)
    return out.strip(), re.sub(r"\s+", " ", rest).strip(" ,;")


def matching(target: str) -> list[dict]:
    """The reports a symbol, "DS58 AB" or a short title can mean."""
    entries = [e for e in citations()[0] if not general(e)]
    t = re.sub(r"(?i)^DS ?(?=\d+/)", "WT/DS", re.sub(r"\s+", " ", target.strip()))
    if re.match(r"(?i)WT/(?:DS\d+/(?!$)|L/)", t):
        sym = re.sub(r"[ ,;].*$", "", t.upper())
        sym = re.sub(r"/(?:ADD|CORR|SUPPL|REV)\.\d+", "", sym).rstrip("*/")
        return [e for e in entries if sym in symbols(e)]
    k, rest = wanted_kind(t)
    if m := re.search(r"(?i)\b(?:WT/)?DS ?(\d{1,3})\b", rest):
        hits = [e for e in entries if int(m.group(1)) in numbers(e)]
        # Every other word must fit too ("DS27 AB RW2", "DS58 Malaysia"): one
        # that is passed over would lead to another report without a word.
        for x in re.findall(r"[^\W_]+", pt.norm(rest[:m.start()] + " " + rest[m.end():])):
            if x not in ("report", "reports", "the", "in", "of", "case", "wt"):
                hits = [e for e in hits if re.search(rf"(?<!\w){re.escape(x)}(?!\w)", pt.norm(e["short"] + " " + own(e["cite"])))]
    elif rest:
        w = pt.norm(rest)
        titled = [(pt.norm(e["short"]), pt.norm(e["cite"]), e) for e in entries]
        # "US – Shrimp" is a title of its own, and also begins "US – Shrimp (Viet Nam)"
        hits = ([e for s, _, e in titled if s == w] or [e for s, _, e in titled if re.sub(r" \((?:article|art\.) .*$", "", s) == w]
                or [e for s, _, e in titled if all(re.search(rf"(?<!\w){re.escape(x)}", s) for x in re.findall(r"[\w.]+", w))]
                or [e for _, c, e in titled if w in c])
    else:
        hits = []
    if "rw" in k:
        hits = [e for e in hits if kind(e).endswith("-rw")]
    if "arb" in k:
        hits = [e for e in hits if kind(e) == "arb"]
    elif "ab" in k or "panel" in k:
        base = "ab" if "ab" in k.split() else "panel"
        hits = [e for e in hits if kind(e).startswith(base)]
        if "rw" not in k and not re.search(r"(?i)\bRW", t) and not all(kind(e).endswith("-rw") for e in hits):
            hits = [e for e in hits if not kind(e).endswith("-rw")]
    return hits


_HIT = re.compile(r'<div class="hitContainer">')
_HIT_SYMBOL = re.compile(r'(?s)class="FECatalogueSymbolPreviewCss".*?>([^<>]*)</a>')
_HIT_FILES = re.compile(r'(?s)<div class="hitEnFileLink">.*?</div>')


def hits_in(page: str, symbol: str) -> list[list[str]]:
    """The English files of each document with exactly this symbol, from the
    database's list of results. A document in parts has several files."""
    out = []
    for block in _HIT.split(page)[1:]:
        m = _HIT_SYMBOL.search(block)
        if not m:
            raise SystemExit("COULD NOT CHECK: the WTO's document database answered in a form this skill does not know. This says nothing about the report.")
        if symbol in re.split(r"\s*;\s*", html.unescape(m.group(1)).strip()):
            links = _HIT_FILES.search(block)
            out.append(list(dict.fromkeys(re.findall(r"(?i)\bQ:/[^;&\"]+?\.pdf", html.unescape(links.group(0)) if links else ""))))
    return out


def from_before(e: dict) -> list[str]:
    """The files the document database gave for this report earlier."""
    index = reader.cache_dir() / "site" / f"database-{VERSION}.json"
    return json.loads(index.read_text(encoding="utf-8")).get(" ".join(symbols(e)), []) if index.is_file() else []


def database(e: dict) -> list[str]:
    """The report's files in the WTO's document database (docs.wto.org), or []."""
    if known := from_before(e):
        return known
    index, key = reader.cache_dir() / "site" / f"database-{VERSION}.json", " ".join(symbols(e))
    if not key:
        return []
    reader.brake("database.log", DOL_MOST, "reports looked up in the WTO's document database")
    for symbol in symbols(e)[:2]:
        data = reader.request(DOL.format(symbol))
        page = (data or b"").decode("utf-8", "replace")
        if not _HIT.search(page):
            if "MainPlaceHolder_pnlErrorQuery" in page:  # its "nothing found"
                continue
            raise SystemExit("COULD NOT CHECK: the WTO's document database did not answer with a list of results. This says nothing about the report. "
                             f"Give the user the link, and read the PDF they download with --file:\n  {reader.link(DOL.format(symbol))}")
        found = [x for x in hits_in(page, symbol) if x]
        if len(found) > 1:
            raise SystemExit(f"{len(found)} documents in the WTO's document database have the symbol {symbol}. Let the user choose, and read the PDF they "
                             f"download with --file:\n  {reader.link(DOL.format(symbol))}")
        if found:
            now = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
            reader.write(index, json.dumps(now | {key: found[0]}))
            return found[0]
    return []


def not_there(e: dict) -> str:
    return (f"NOT FOUND: {row(e)}\nIts citation: {e['cite']}\nThe report exists, but neither www.wto.org nor the WTO's document database gave an English "
            "file for it. Do not fill the gap from memory. Give the user the link, and read the PDF they download with --file:\n  "
            + "\n  ".join(reader.link(DOL.format(x)) for x in symbols(e)[:4]))


def file_of(url: str) -> str:
    """294R-00.pdf, from an address on either site."""
    return re.sub(r"&Open=True$", "", url).rsplit("/", 1)[1]


def shows(e: dict, text: str) -> bool:
    """Whether the first pages show the report's own symbol."""
    return any(re.search(rf"{re.escape(s)}(?![A-Z\d/])", text.lstrip("\f")[:6000]) for s in symbols(e))


def another(e: dict, name: str, text: str) -> bool:
    """Whether the file is some other document, by the symbol at its head."""
    if any(ODD.get(s) == name for s in symbols(e)) or shows(e, text):
        return False
    first = _SYMBOL.search(text[:500])
    return bool(first) and first.group(0) not in symbols(e)


_TITLED = re.compile(r"(?i)reports?ofthe(?:panel|appellate|arbitrator)|(?:decision|award)s?(?:by|of)thearbitrator|arbitrationunder")  # in text without spaces: "D ECISION"


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        return text
    target = a.target.pop(0) if a.target else ""
    if "docs.wto.org" in target or "docsonline" in target:
        raise SystemExit("This skill does not open links to docs.wto.org, which asks automated clients to stay out. For a panel or Appellate Body report or "
                         "an award, give its symbol (\"WT/DS58/AB/R\"). For any other document, ask the user to download the PDF, and read it with --file.")
    if m := re.search(r"(?:www\.wto\.org)?(/?english/[\w/.-]+\.pdf)", target):
        e, urls = None, [WTO + "/" + m.group(1).lstrip("/")]
        if "/gatt_e/" in urls[0]:
            print(next((name for name, url in gatt_reports() if url == urls[0]), "Not on the site's list of GATT 1947 reports, so its status is not known."))
    else:
        hits = matching(target)
        if not hits:
            raise SystemExit(_nothing(target))
        if len(hits) > 1:
            raise SystemExit(f"{len(hits)} reports match {target!r}. Give the symbol:\n" + "\n".join(f"  {row(x)}" for x in hits[:40])
                             + (f"\n  [{len(hits) - 40} more: add a word]" if len(hits) > 40 else ""))
        e = hits[0]
        print(f"{e['short']}\n{e['cite']}")
        wrong: tuple[str, ...] = ()
        names: list[str] = []
        # A report found in the database is not looked for on www.wto.org again: a miss there takes some 20 requests
        while not from_before(e) and (names := locate(e, wrong)):  # 26arb.pdf fits the names of two awards in EC - Hormones: open it and see
            got = reader.fetch(names[0][:-4], DISPU + names[0])
            if not got or not another(e, names[0], got[1]):
                break
            wrong += (names[0],)
        urls = [DISPU + x for x in names] or [DOL_FILE.format(x) for x in database(e)]
        if not urls:
            raise SystemExit(not_there(e))
        if not names:
            reader.note("www.wto.org lacks this report. It is read from the WTO's document database, docs.wto.org.")
    texts, pdfs = [], []
    for url in urls:
        got = reader.fetch(file_of(url)[:-4], url)
        if not got and url.startswith("https://docs.wto.org"):
            raise SystemExit(f"COULD NOT FETCH: the WTO's document database lists this file, but did not give a PDF: {url}\nGive the user the link, and read "
                             "the PDF they download with --file. Do not fill the gap from memory.")
        if not got:
            raise SystemExit(f"NOT FOUND: {url}\nDo not fill the gap from memory.")
        pdf, text = got
        texts.append(text)
        pdfs.append(pdf)
        print(f"URL: {url}")
        if len(urls) == 1:
            a.pdf, a.text_file = pdf, reader.text_file(pdf)
        reader.warn_scan(pdf, text, "/gatt_e/" in url)
    if len(urls) > 1:
        text = "".join(t if t.endswith("\f") else t + "\f" for t in texts)
        a.pdf = reader.cache_dir() / "docs"
        a.text_file = a.pdf / (re.sub(r"\W+", "_", file_of(urls[0])[:-4]) + "-all.txt")
        reader.write(a.text_file, text)
        at, spans = 1, []
        FILES.clear()
        for u, t, p in zip(urls, texts, pdfs):
            n = max(t.count("\f"), 1)
            spans.append(f"{at}-{at + n - 1} = {file_of(u)}")
            FILES.append((at, at + n - 1, p))
            at += n
        reader.note(f"the report is in {len(urls)} files, read here as one; PDF pages: " + "; ".join(spans))
    if e and (span := next((WITHIN[k] for s in symbols(e) for u in urls if (k := (file_of(u), s)) in WITHIN), None)):
        sheets = text.split("\f")
        text = "\f".join(x if span[0] <= i <= span[1] else "" for i, x in enumerate(sheets, 1))
        reader.note(f"this file holds more than one report. Only the pages of {symbols(e)[0]} are read here: PDF pages {span[0]}-{min(span[1], len(sheets) - 1)}.")
    if e:
        head = re.sub(r"\s+", "", text.lstrip("\f")[:6000])
        if not _TITLED.search(head):
            print("CHECK THE DOCUMENT: its first pages do not call it a report, award or decision. It can be the annexes only: do not quote it as the "
                  "report before you have seen what it is.")
        if not shows(e, text):
            print(f"CHECK THE DOCUMENT: its first pages do not show the symbol {symbols(e)[0]}. See that it is the right report before you quote it.")
        if e["cite"].startswith("Final Panel Report"):
            reader.note(f"this is the panel's report as attached to a party's notice of appeal under Article 25 of the DSU ({symbols(e)[0]}). The file opens "
                        "with that party's notice, which is not the panel's text. The WTO cites the report as issued to the parties, not as circulated or adopted.")
        if re.search(r"Corr\.\d", own(e["cite"])):
            reader.note("the citation names a corrigendum (Corr.), which this file may not take in. Tell the user if the passage matters.")
    return text


def _nothing(target: str) -> str:
    listed = citations()[1]
    if m := re.search(r"(?i)DS ?(\d{1,3})\b", target):
        n = int(m.group(1))
        if n not in disputes():
            return f"NOT FOUND: there is no dispute DS{n} on the WTO's list (DS1 to DS{max(disputes())})."
        have = reports_of(n)
        return (f"No such report for DS{n} in the WTO's list of reports ({listed}). " + (
            "It has:\n" + "\n".join(f"  {row(e)}" for e in have) if have else "It has none for this dispute: most disputes never got a report. ")
            + f"\nA report issued after {listed} is not on the list yet: `case DS{n}` shows whether one has been circulated.")
    if re.match(r"(?i)\s*(?:WT|G|IP|S|TN|JOB)/", target):
        return (f"NOT COVERED: {target!r} is not on the WTO's list of reports ({listed}), and other documents (ministerial declarations, papers of councils and "
                "committees) are not in this skill. Ask the user to download it from https://docs.wto.org, and read the PDF with --file.")
    return (f"No report matches {target!r} in the WTO's list of reports ({listed}). Give a symbol (\"WT/DS58/AB/R\"), a number and kind (\"DS58 AB\", "
            "\"DS58 panel\", \"DS58 AB 21.5\") or the short title (\"US – Shrimp\"). `search WORDS` looks through all disputes.")


# ---------------------------------------------------------------------------
# Paragraph numbers: "7.53." in panel reports and in the Appellate Body's from
# about 2010, plain numbers before that. "7.1025" is a normal number here.

_DOTTED = re.compile(r"(?m)(?:^|(?<=\f))[ ]*(\d{1,2})\.(\d{1,4})(\.?)[ \t]+(?=[^\s.])")


def dotted(text: str) -> tuple[list[tuple[str, int]], dict[str, list[int]]]:
    """([(label, position)] in turn, {label: other lines that open with it}).
    The longest rising series: section headings and quoted paragraphs of other
    reports fall outside it."""
    cand = [(int(m.group(1)), int(m.group(2)), bool(m.group(3)), m.start(1)) for m in _DOTTED.finditer(text)
            if not re.search(r"\.{4}|(?:\. ){4}", text[m.end():(text.find("\n", m.end()) + 1 or len(text))])]
    # Headings ("7.3 Whether ...") have no full stop where the paragraphs have
    # one. Told part by part: WT/DS46/R has "4.201 The" and "7.12. The".
    with_, all_ = Counter(c[0] for c in cand if c[2]), Counter(c[0] for c in cand)
    cand = [c for c in cand if c[2] or 3 * with_[c[0]] < all_[c[0]] - with_[c[0]]]
    best: list[int] = []  # indexes that end the best series of each length
    before: list[int] = [-1] * len(cand)
    keys: list[tuple[int, int]] = []
    for i, (a, b, _, _) in enumerate(cand):
        k = bisect.bisect_left(keys, (a, b))
        before[i] = best[k - 1] if k else -1
        if k == len(keys):
            keys.append((a, b))
            best.append(i)
        else:
            keys[k], best[k] = (a, b), i
    chain, i = [], best[-1] if best else -1
    while i >= 0:
        chain.append(i)
        i = before[i]
    chain.reverse()
    size = Counter(cand[i][0] for i in chain)
    parts = sorted(size)
    # "22.6 of the DSU" at the start of a line is not part 22 of the report
    stray = {c for i, c in enumerate(parts) if size[c] < 3 and (c - parts[i - 1] > 1 if i else c > 1 and parts[1:] and parts[1] - c > 1)}
    chain = [i for i in chain if cand[i][0] not in stray]
    if len(chain) < 20:
        return [], {}
    used = {cand[i][3] for i in chain}
    others: dict[str, list[int]] = {}
    for a, b, _, p in cand:
        if p not in used:
            others.setdefault(f"{a}.{b}", []).append(p)
    return [(f"{cand[i][0]}.{cand[i][1]}", cand[i][3]) for i in chain], others


_CHAPTER = re.compile(r"(?m)(?:^|(?<=\f))[ ]*(\d{1,2}|[IVX]{1,5})\.?[ ]+([A-Z][A-Z ,'’()&/-]{5,90})$")


_ONLY_SYMBOLS = re.compile(r"(?:(?:WT/[A-Za-z\d/.]+|BCI[^\[\]\n]*\[\[\*+\]\])[ ,;" + chr(0x2022) + r"]*)+")


def _bare_heads(text: str) -> str:
    """The text without the symbols at the top of each page. "Page 21" stands
    below three of them in WT/DS8/AB/R, "- 42 -" beside one in WT/DS512/R."""
    out = []
    for page in text.split("\f"):
        lines = page.lstrip().split("\n")
        out.append("\n".join([_ONLY_SYMBOLS.sub("", x, count=1) if _ONLY_SYMBOLS.match(x.strip()) else x for x in lines[:12]] + lines[12:]))
    return "\f".join(out)


_printed = pt.printed_pages
pt.printed_pages = lambda text: _printed(_bare_heads(text))  # for the shared commands too


_ENTRY = re.compile(r"[ ]*(\d{1,2}(?:\.\d{1,3})*)\.?[ ]+(\S.*)")
_DOTS = re.compile(r"[ ]*(?:\.{4,}|(?:\. ){4,})[. ]*\d{1,4}(?!\d)|[ ]*\.{2,3}[ ]*\d{1,4}\s*$")


def contents(text: str) -> tuple[dict[str, str], int]:
    """({"7.5.1": "Main arguments of the parties"}, where it ends): the table of
    contents. A long title runs over several lines."""
    out: dict[str, str] = {}
    number, title, lines, at, end = "", "", 0, 0, 0
    for line in text.splitlines(keepends=True):
        at += len(line)
        if m := _ENTRY.match(line.lstrip("\f")):
            number, title, lines = m.group(1), m.group(2), 1
        elif number:
            title, lines = f"{title.rstrip()} {line.strip()}", lines + 1
        if number and (d := _DOTS.search(title)):
            if number not in out:
                out[number], end = title[:d.start()].strip(), at
            number = ""
        elif lines > 5:
            number = ""
    return out, end


def _next(a: str, b: str) -> bool:
    """Whether heading b can follow a directly: 7.5 then 7.5.1 or 7.6 or 8."""
    x, y = ([int(n) for n in z.split(".")] for z in (a, b))
    return y == x + [1] or len(y) <= len(x) and y == x[:len(y) - 1] + [x[len(y) - 1] + 1]


def sections(text: str) -> list[tuple[int, str]]:
    """[(position, "7.5.1 Main arguments of the parties")]: the headings in the
    text that the table of contents has too. The name is empty where the next
    heading on the list was not found, or the list skips a number: what follows
    can belong to that one.
    Nothing for the outlines of older reports ("A.", "1.", "2.", "B.", "1."),
    where a number alone does not say which heading it is."""
    toc, end = contents(text)
    if 2 * sum("." in n for n in toc) < len(toc):
        return []
    order, names = {n: i for i, n in enumerate(toc)}, list(toc)
    plain = lambda x: re.sub(r"[\W_]+", "", re.sub(r"\[fn [^\]]+\]", "", pt.norm(x)))  # noqa: E731
    found: list[tuple[int, int, str]] = []
    for m in re.finditer(r"(?m)(?:^|(?<=\f))[ ]*(\d{1,2}(?:\.\d{1,3})*)\.?[ ]+(\S.*)$", text[end:] if toc else ""):
        n = m.group(1)
        if n in order and (not found or order[n] > found[-1][1]):
            a, b = plain(toc[n]), plain(m.group(2))
            if b and (a.startswith(b) or b.startswith(a)):
                found.append((end + m.start(1), order[n], n))
    after = [i for _, i, _ in found[1:]] + [len(order)]
    return [(p, f"{n} {toc[n]}" if nxt == i + 1 and (nxt == len(names) or _next(n, names[nxt])) else "") for (p, i, n), nxt in zip(found, after)]


def section_at(pos: int, secs: list[tuple[int, str]]) -> str:
    k = bisect.bisect_right([p for p, _ in secs], pos)
    name = secs[k - 1][1] if k else ""
    return name if len(name) <= 140 else name[:140].rsplit(" ", 1)[0] + " ..."


def chapters(text: str) -> dict[str, str]:
    """{"7": "FINDINGS"}: which part of the report a paragraph is in."""
    out: dict[str, str] = {}
    for m in _CHAPTER.finditer(text):
        n = ag.number(m.group(1))
        out.setdefault(n, m.group(2).strip())
    return out


def place(label: str, heads: dict[str, str], section: str = "") -> str:
    head = heads.get(label.split(".")[0], "")
    number = section.split(" ")[0]  # "7 FINDINGS" is the part itself; 4.1 is not under 3.4.4, so the heading of part 4 was missed
    own = section if "." in number and ("." not in label or number.split(".")[0] == label.split(".")[0]) else ""
    return f"para. {label}" + (f" ({'; '.join(filter(None, [head and f'part {label.split(chr(46))[0]}, {head}', own and f'under {own}']))})" if head or own else "")


def places(text: str, paras: list[tuple[int, str]], heads: dict[str, str]) -> list[tuple[int, str]]:
    """The paragraphs and the headings, in order, named for `grep`."""
    secs = sections(text)
    return sorted([(p, place(x, heads, section_at(p, secs))) for p, x in paras] + [(p, f"at the heading {name}") for p, name in secs if name])


_NOTE_AT = re.compile(r"(?m)^\[fn ([^\]\n]{1,6})\] ")


def own_notes(shown: str) -> str:
    """Leave out the notes at the foot of a page whose marks are not in the
    paragraphs shown, and say which."""
    out, left = [], []
    pieces = re.split(r"(?m)^(?=\[(?:PDF page|para\.|heading:|the last numbered))", shown)
    blocks = [(x, m.start() + 2 if (m := re.search(r"\n\n(?=\[fn [^\]\n]{1,6}\] )", x)) else len(x)) for x in pieces]
    marked = set(re.findall(r"\[fn ([^\]\n]{1,6})\]", "".join(x[:k] for x, k in blocks)))
    for x, k in blocks:
        starts = [(m.start(), m.group(1)) for m in _NOTE_AT.finditer(x, k)] if k < len(x) else []
        out.append(x[:k])
        for (a, n), b in zip(starts, [q for q, _ in starts[1:]] + [len(x)]):
            if n in marked:
                out.append(x[a:b])
            else:
                left.append(n)
                if x[a:b].endswith("\n") and b == len(x):
                    out.append("\n")
    return "".join(out).rstrip() + (f"\n[left out: footnotes on the same page that the text above does not refer to: {', '.join(left)}. `page` shows them]"
                                    if left else "")


def shared_para(a) -> None:
    """The shared `para`, for plain numbers, with only the paragraphs' own notes."""
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            reader.cmd_para(a)
    finally:
        print(own_notes(out.getvalue()))


def show(text: str, found: list[tuple[str, int]], others: dict[str, list[int]], label: str, printed: list, heads: dict[str, str], secs: list[tuple[int, str]] = []) -> str:  # noqa: B006
    at = next((i for i, (x, _) in enumerate(found) if x == label), None)
    if at is None:
        c = label.split(".")[0]
        have = [x for x, _ in found if x.split(".")[0] == c]
        where = f"; a line opens with it on PDF page {', '.join(str(text.count(chr(12), 0, p) + 1) for p in others[label][:4])}, but out of turn: look there" if label in others else ""
        return (f"No paragraph {label} was recognised" + where + ". " + (f"Part {c} has {have[0]} to {have[-1]}." if have else
                f"The numbers run from {found[0][0]} to {found[-1][0]}."))
    a = found[at][1]
    b = found[at + 1][1] if at + 1 < len(found) else min(len(text), a + 6000)
    cut = ""
    if at + 1 < len(found):
        x, y = ([int(k) for k in z.split(".")] for z in (label, found[at + 1][0]))
        if x[0] == y[0] and y[1] > x[1] + 1:
            cut = f"\n[{x[0]}.{x[1] + 1}{f' to {y[0]}.{y[1] - 1}' if y[1] > x[1] + 2 else ''} not recognised as a paragraph of its own: it can stand in the text above]"
    pg, name = text.count("\f", 0, a) + 1, pt.page_name(text, a, printed)
    body = own_notes(pt.show_pages(text[a:b], pg))
    if len(body) > reader.MOST:
        body = body[:reader.MOST].rsplit("\n", 1)[0] + "\n[CUT HERE: too long for a paragraph. Go on with `page`.]"
    twice = ""
    if label in others:
        twice = f"\n[{label} opens a line on PDF page {', '.join(str(text.count(chr(12), 0, p) + 1) for p in others[label][:4])} too: probably a quotation or a heading]"
    return f"[{place(label, heads, section_at(a, secs))}, PDF page {pg}{f', printed page {name}' if name else ''}]\n{body.rstrip()}{cut}{twice}"


def cmd_para(a) -> None:
    spec = a.target.pop().replace(chr(0x2013), "-")
    text = open_doc(a)
    found, others = dotted(text)
    if not found or a.part:
        a.target, a.file = ([spec] if a.file else ["", spec]), a.file
        reader.OPEN = lambda _: text  # already fetched
        shared_para(a)
        return
    if re.fullmatch(r"[\d,\s-]+", spec):  # plain numbers in the first part, as in WT/DS58/R: 1-398, then 5.1
        text = text[:found[0][1]]
        reader.note(f"plain numbers are looked for before {found[0][0]}, where the numbers by part of the report begin.")
        a.target, reader.OPEN = ([spec] if a.file else ["", spec]), lambda _: text
        shared_para(a)
        return
    printed, heads, secs, names = pt.printed_pages(text), chapters(text), sections(text), [x for x, _ in found]
    for piece in spec.replace(" ", "").split(","):
        m = re.fullmatch(r"(\d+\.\d+)(?:-(\d+(?:\.\d+)?))?", piece)
        if not m:
            raise SystemExit(f"This report numbers its paragraphs as {found[0][0]} ... {found[-1][0]}: give 7.53, 7.53-7.60 or 7.1,7.5, not {spec!r}.")
        lo, hi = m.group(1), m.group(2) or m.group(1)
        if "." not in hi:
            hi = f"{lo.split('.')[0]}.{hi}"
        if lo == hi:
            chosen = [lo]
        else:
            k = [tuple(int(z) for z in x.split(".")) for x in (lo, hi)]
            chosen = [x for x in names if k[0] <= tuple(int(z) for z in x.split(".")) <= k[1]]
            for end in (lo, hi):
                if end not in names:
                    reader.note(f"{end} was not recognised, so the passage can be incomplete at that end.")
        for x in chosen[:40]:
            print("\n" + show(text, found, others, x, printed, heads, secs))
        if len(chosen) > 40:
            print(f"\n[STOPPED at {chosen[39]}, at most 40 at a time: go on with {chosen[40]}-{hi}]")


def cmd_grep(a) -> None:
    words = a.target if a.file else a.target[1:]
    a.target = a.target[:1]
    text = open_doc(a)
    found, _ = dotted(text)
    paras = [(p, x) for x, p in found]
    if not paras and sections(text):  # the Analytical Index: plain numbers under numbered headings
        paras = [(p, str(n)) for n, p in pt.paragraphs(text)]
    reader.grep_in(text, words, a.limit, places(text, paras, chapters(text) if found else {}) if paras else None)


FILES: list[tuple[int, int, object]] = []  # a report in several files: the first and last page of each, and where it is


def cmd_page(a) -> None:
    """The shared `page`, and for a report in several files where each page is, to look at it as an image."""
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            reader.cmd_page(a)
    finally:
        shown = out.getvalue()
        print(shown, end="")
        for n in map(int, re.findall(r"(?m)^\[PDF page (\d+)", shown)):
            for lo, hi, path in FILES:
                if lo <= n <= hi:
                    print(f"\n[PDF page {n} is page {n - lo + 1} of {path}: use these to see it as an image]")


def cmd_get(a) -> None:
    text = open_doc(a)
    for lo, hi, path in FILES:
        print(f"PDF:  {path}  (pages {lo}-{hi}: its page 1 is {lo})")
    print(("" if FILES else f"PDF:  {a.pdf}\n") + f"Text: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    found, _ = dotted(text)
    if not found:
        print(pt.numbering(text))
        return
    heads, parts = chapters(text), {}
    for x, _ in found:
        parts.setdefault(x.split(".")[0], []).append(x)
    if not found[0][0].startswith("1.") and pt.has_own_numbers(text[:found[0][1]]):
        print(f"Before {found[0][0]}, plain numbers: " + pt.numbering(text[:found[0][1]]))
    print("Paragraphs, by part of the report:")
    for c, xs in parts.items():
        print(f"  {xs[0]} to {xs[-1]}  {heads.get(c, '')}" + (f"  ({len(xs)} recognised)" if len(xs) < int(xs[-1].split('.')[1]) else ""))


# ---------------------------------------------------------------------------
# Disputes

_STEPS = [("panel_req", "Panel requested"), ("panel_est", "Panel established"), ("panel_comp", "Panel composed"), ("panel_lapse", "Panel lapsed"),
          ("panel_circ", "Panel report circulated"), ("app_not", "Appealed"), ("ab_circ", "Appellate Body report circulated"),
          ("rpt_adopt", "Report(s) adopted"), ("a21_3c_circ", "Article 21.3(c) award circulated"), ("a21_5_pan_req", "Article 21.5 panel requested"),
          ("a21_5_pan_est", "Article 21.5 panel established"), ("a21_5_panel_lapse", "Article 21.5 panel lapsed"),
          ("a21_5_panel_circ", "Article 21.5 panel report circulated"), ("a21_5_app_not", "Article 21.5 report appealed"),
          ("a21_5_ab_circ", "Article 21.5 Appellate Body report circulated"), ("a21_5_rpt_adopt", "Article 21.5 report(s) adopted"),
          ("a22_6_circ", "Article 22.6 decision circulated"), ("dsb_athrztn", "Retaliation authorized"), ("a25_ag", "Article 25 arbitration agreed"),
          ("a25_rec", "Recourse to Article 25"), ("a25_rec_app", "Article 25 appeal"), ("a25_circ", "Article 25 award circulated"),
          ("mas", "Mutually agreed solution notified")]


def when(value: str) -> str:
    """"14.01.2002_RW#13.02.2006_RW2" -> "2002-01-14 (RW), 2006-02-13 (RW2)"."""
    out = []
    for x in split(value):
        d, _, tag = x.partition("_")
        out.append(date(d) + (f" ({date(tag) if re.match(r'[0-9.]+$', tag) else tag})" if tag else ""))
    return ", ".join(out)


def status(d: dict[str, str]) -> str:
    code, _, day = d.get("status", "").partition("#")
    return f"{statuses().get(code, code)}" + (f" ({date(day)})" if day else "")


def line(n: int, d: dict[str, str]) -> str:
    who = " and ".join(country(x, d["start_date"]) for x in split(d["origin"])) + " v " + " and ".join(country(x, d["start_date"]) for x in split(d["destination"]))
    return f"DS{n}  {date(d['start_date'])}  {who}: {d['title']}" + (f"  [{d['short_title']}]" if d.get("short_title") else "")


def summary(page: str) -> str:
    """The Secretariat's summary on the case page, as text."""
    a, b = page.find('id="summary"'), page.find('class="rightCol"')
    if a < 0:
        return ""
    text, _ = ag.text_of('<div class="centerCol"><h2 ' + page[a:b if b > a else len(page)])
    return re.sub(r"(?s)^.*?(?=\n## (?!Summary))", "", text, count=1).strip()


def cmd_case(a) -> None:
    words = " ".join(a.words)
    m = re.fullmatch(r"(?i)\s*(?:WT/)?(?:DS)? ?(\d{1,3})(?:/.*)?\s*", words)
    if m:
        chosen = [int(m.group(1))]
        if chosen[0] not in disputes():
            raise SystemExit(f"NOT FOUND: there is no dispute DS{chosen[0]} on the WTO's list (DS1 to DS{max(disputes())}).")
    else:
        w = pt.norm(words)
        chosen = [n for n, d in disputes().items() if pt.norm(d.get("short_title", "")) == w] or found_by(words)
        if not chosen:
            raise SystemExit(f"No dispute's title matches {words!r}. Try one word of it, or `search`.")
        if len(chosen) > 1:
            print(f"{len(chosen)} disputes match {words!r}. Give the number:")
            listing(chosen, a.limit)
            return
    n = chosen[0]
    d, t = disputes()[n], dates().get(n, {})
    names = lambda field: "; ".join(country(x, d["start_date"]) for x in split(field)) or "-"  # noqa: E731
    print(f"DS{n}: {names(d['destination'])} - {d['title']}" + (f"\nShort title: {d['short_title']}" if d.get("short_title") else ""))
    print(f"Complainant: {names(d['origin'])}\nRespondent: {names(d['destination'])}\nThird parties: {names(d.get('third_party', ''))}")
    print(f"Current status: {status(d)}\n  (as the WTO's site has it; the site last updated this dispute {date(d.get('update_date', ''))})")
    print(f"Consultations requested: {date(d['start_date'])}")
    for k, label in _STEPS:
        if v := t.get(k, "").strip():
            print(f"{label}: {when(v)}")
    for k, label in (("agreement", "Cited in the request for consultations"), ("pan_agree", "Cited in the panel request")):
        if got := cited(d.get(k, "")):
            print(f"{label}: " + "; ".join(f"{x} {', '.join(v)}".strip() for x, v in got.items()))
    print(f"Page: {DISPU}cases_e/ds{n}_e.htm")
    if d.get("one_page_sum") == "Y":
        print(f"One-page summary (Secretariat): {DISPU}cases_e/1pagesum_e/ds{n}sum_e.pdf")
    have = reports_of(n)
    print(f"\nReports and awards (the WTO's own citations, list of {citations()[1]}):" if have else
          f"\nReports and awards: none on the WTO's list of {citations()[1]}.")
    for e in have:
        print(f"  - {e['short']}: {e['cite']}")
    for e in citations()[0]:
        if general(e) and n in numbers(e):
            print("  - to cite the joined reports together: " + re.sub(r"^For a general citation.*?use: ?", "", e["cite"]))
    listed = " ".join(s for e in have for s in symbols(e))
    for k, sign, label in (("panel_circ", "/R", "panel report"), ("ab_circ", "/AB/R", "Appellate Body report"), ("a25_circ", "/ARB", "Article 25 award")):
        if t.get(k, "").strip() and sign not in listed:
            reader.note(f"a {label} was circulated {when(t[k])}, but is not on the list: the list is older, or has it under another dispute.")
    if a.summary:
        page = site(f"/english/tratop_e/dispu_e/cases_e/ds{n}_e.htm")
        body = summary(page) if page else ""
        print("\nSummary by the WTO Secretariat (not an authoritative source; do not quote it as the panel's or the Appellate Body's words):\n\n"
              + (body or "It could not be read from the page: open the link above."))


def found_by(words: str) -> list[int]:
    ws = [w for w in re.findall(r"\w+", pt.norm(words)) if w not in ("v", "and", "the", "of")]
    out = []
    for n, d in disputes().items():
        hay = pt.norm(" ".join([d["title"], d.get("short_title", ""), *(country(x, d["start_date"]) for x in split(d["origin"]) + split(d["destination"]))]))
        if ws and all(re.search(rf"(?<!\w){re.escape(w)}", hay) for w in ws):
            out.append(n)
    return out


def listing(found: list[int], limit: int) -> None:
    for n in found[:limit]:
        print("  " + line(n, disputes()[n]))
    if len(found) > limit:
        print(f"  [{len(found) - limit} more: --limit {len(found)} shows all]")


def members(name: str) -> set[str]:
    w = pt.norm(name)
    if w in ("eu", "ec", "eec", "european union", "european communities"):
        return {"EEC"}
    if w in ("us", "usa", "united states"):
        return {"USA"}
    if w in ("uk", "united kingdom"):
        return {"GBR"}
    hits = {c for c, x in countries().items() if w == pt.norm(x) or w == c.casefold()} or {c for c, x in countries().items() if w in pt.norm(x)}
    if len(hits) != 1:
        raise SystemExit(f"{name!r}: " + ("several members: " + ", ".join(sorted(countries()[c] for c in hits)) if hits else "no member with that name on the WTO's list")
                         + ".")
    return hits


def cmd_search(a) -> None:
    pool = set(found_by(" ".join(a.words))) if a.words else set(disputes())
    said = [f"words {' '.join(a.words)!r} in the title, short title or parties"] if a.words else []
    for flag, field, label in ((a.complainant, "origin", "complainant"), (a.respondent, "destination", "respondent"), (a.third, "third_party", "third party")):
        if flag:
            who = members(flag)
            pool = {n for n in pool if who & set(split(disputes()[n].get(field, "")))}
            said.append(f"{label} {', '.join(countries()[c] for c in who)}")
    if a.article and not a.agreement:
        raise SystemExit("--article needs --agreement, for example --agreement TRIPS --article 27.")
    if a.agreement:
        names, w = codes()[0], pt.norm(a.agreement)
        full = {r["agreement_id"]: pt.norm(r["agreement_name"]) for r in records(ARRAYS, "ds_agreement")}
        # "GATT" is the 1994 agreement here; the site files its articles under it
        w = "gatt 1994" if w == "gatt" else w
        ids = [k for k, v in names.items() if w == pt.norm(v)] or [k for k, v in names.items() if re.search(rf"(?<!\w){re.escape(w)}", pt.norm(v) + " | " + full[k])]
        if len(ids) != 1:
            raise SystemExit(f"{a.agreement!r}: " + ("several agreements: " if ids else "no such agreement. There are: ") + "; ".join(names[k] for k in ids or names) + ".")
        want, label = ids[0], names[ids[0]]
        arts = codes()[1]

        def cites(n: int) -> bool:
            for x in split(disputes()[n].get("agreement", "")) + split(disputes()[n].get("pan_agree", "")):
                k, _, num = x.partition("_")
                if k == want and (not a.article or _under(arts.get(num, ""), a.article)):
                    return True
            return False
        pool = {n for n in pool if cites(n)}
        said.append(f"citing {label}{' Article ' + a.article if a.article else ''} in the request for consultations or for a panel")
    for bound, keep in ((a.since, lambda y, b: y >= b), (a.until, lambda y, b: y <= b)):
        if bound:
            pool = {n for n in pool if keep(int(date(disputes()[n]["start_date"])[:4]), bound)}
    if a.since or a.until:
        said.append(f"consultations requested {a.since or 1995}-{a.until or 'now'}")
    if a.reports:
        with_ = {n for e in citations()[0] if not general(e) for n in numbers(e)}
        pool &= with_
        said.append(f"with a report or award on the WTO's list of {citations()[1]}")
    if not said:
        raise SystemExit("Give words, or --complainant, --respondent, --third, --agreement (--article), --since, --until, --reports.")
    print(f"{len(pool)} of {len(disputes())} disputes: {'; '.join(said)}")
    listing(sorted(pool, reverse=True), a.limit)
    if a.agreement:
        reader.note("this is what the complainant invoked, not what a panel ruled on, and not defences (GATT Articles XX and XXI). For rulings on an article: `caselaw`.")
    if not pool:
        reader.note("the search is in the WTO's own case data, not in the texts of the reports: try fewer words.")


def _under(have: str, wanted: str) -> bool:
    """Whether "XX(b)" or "20.1" stands under the article asked for."""
    n = lambda s: re.sub(r"[\s.:()]+", ".", re.sub(r"^[IVXLC\d]+(?:bis)?", lambda m: ag.number(m.group(0)), s.strip())).strip(".").casefold()  # noqa: E731
    h, w = n(have), n(wanted)
    return h == w or h.startswith(w + ".")


# ---------------------------------------------------------------------------
# GATT 1947 reports, the agreements, the Analytical Index


def gatt_reports() -> list[tuple[str, str]]:
    """(country, title, date, document and status; address) of each."""
    text = need("/english/tratop_e/dispu_e/gt47ds_e.htm", "gatt_e/")
    out = []
    for r in re.findall(r"(?is)<tr\b.*?</tr>", text):
        if m := re.search(r'href="(/english/tratop_e/dispu_e/gatt_e/[^"]+\.pdf)"', r):
            cells = [clean(c) for c in re.findall(r"(?is)<td\b.*?</td>", r)]
            out.append((" | ".join(c for c in cells if c), WTO + m.group(1)))
    if not out:
        raise SystemExit("COULD NOT CHECK: the list of GATT reports was not recognised on the page. Tell the user.")
    return out


def cmd_gatt(a) -> None:
    out = gatt_reports()
    ws = re.findall(r"\w+", pt.norm(" ".join(a.words)))
    hits = [x for x in out if all(re.search(rf"(?<!\w){re.escape(w)}", pt.norm(x[0])) for w in ws)]
    print(f"{len(hits)} of the {len(out)} GATT 1947 reports on {DISPU}gt47ds_e.htm" + (" match" if ws else ""))
    for name, url in hits[:a.limit]:
        print(f"  - {name}\n    {url}")
    if len(hits) > a.limit:
        print(f"  [{len(hits) - a.limit} more: --limit {len(hits)} shows all]")
    if hits:
        reader.note("read one with `get`, `para`, `page` or `grep` and its link. Unadopted reports have no legal status in the GATT or WTO system: see "
                    "whether the list or the report says that it was adopted.")


def cmd_agreement(a) -> None:
    words, art = " ".join(a.words), ""
    if m := re.fullmatch(r"(?i)(.*?)[ ,]+(?:articles?|arts?\.?)?\s*((?:\d+|[IVXLC]+)(?: ?bis)?(?:[.:(][\w.:()]*)?)", words):
        if ag.find(m.group(1)) and not any(words.casefold() in x[2].split("|") for x in ag.AGREEMENTS):
            words, art = m.group(1), m.group(2)
    hits = ag.find(words) if words else []
    if not hits:
        print(("No agreement matches " + repr(words) + ". " if words else "") + "The WTO agreements on www.wto.org (use any of the names):")
        for p, name, short, remark in ag.AGREEMENTS:
            print(f"  {short.split('|')[0]:<28} {name}" + (f". {remark}" if remark else ""))
        print(f"All legal texts: {WTO}{ag.LEGAL}legal_e.htm (schedules of commitments are not covered here)")
        return
    if len(hits) > 1:
        raise SystemExit("Several agreements; use one of these names:\n" + "\n".join(f"  {next(x[2] for x in ag.AGREEMENTS if x[0] == p).split('|')[0]:<28} {n}" for p, n, _ in hits))
    page, name, remark = hits[0]
    raw = site(ag.LEGAL + page)
    if raw is None:
        raise SystemExit(f"COULD NOT CHECK: {WTO}{ag.LEGAL}{page} is gone; the site may have changed. Tell the user.")
    text, notes = ag.text_of(raw)
    print(f"{name}\nURL: {WTO}{ag.LEGAL}{page}" + (f"\n{remark}" if remark else ""))
    if a.find:
        file = reader.cache_dir() / "site" / (page[:-4] + ".txt")
        reader.write(file, text)
        where = sorted([(at, ("Ad " if ad else "") + f"Article {n}") for ad, n, at, _ in ag.articles(text)]
                       + [(m.start(), m.group(0).strip("# \n")) for m in ag._OTHER.finditer(text)])
        # the page is one long text, so there are no page numbers to give
        phrase = pt.norm(a.find)
        flat, pos = pt.normed(text)
        spots = [pos[m.start()] for m in re.finditer(rf"(?<!\w){re.escape(phrase)}", flat)]
        print(f"\n{pt.times(len(spots))} of {a.find!r}" + (f"; the first {a.limit}:" if len(spots) > a.limit else ":"))
        for p in spots[:a.limit]:
            under = next((n for at, n in reversed(where) if at <= p), "before the first article")
            print(f"  - {under}: ..." + re.sub(r"\s+", " ", text[max(p - 90, 0):p + 130]).strip() + "...")
        if not spots:
            reader.note("only this form of the words was looked for: try another form, or one word of it.")
        return
    if not art:
        nums = [n for ad, n, _, _ in ag.articles(text) if not ad]
        file = reader.cache_dir() / "site" / (page[:-4] + ".txt")
        reader.write(file, text + "\n\n" + "\n".join(f"[fn {k[4:]}] {v}" for k, v in notes.items()))
        print(f"Text: {file}  ({len(text.split())} words)" + (f"\nArticles {nums[0]} to {nums[-1]}: `agreement {next(x[2] for x in ag.AGREEMENTS if x[0] == page).split('|')[0]} N`" if nums else ""))
        if len(text) < 9000:
            print("\n" + text)
        return
    parts, have = ag.article(text, art)
    if not parts:
        raise SystemExit(f"No Article {art} was recognised. This text has: {', '.join(have) or 'no numbered articles; read the text file'}.")
    if len(parts) > (2 if page == "gatt47_e.htm" else 1):
        reader.note(f"{len(parts)} passages are headed with this number (an annex can have articles of its own).")
    for part in parts:
        print("\n" + part)
        if fn := ag.notes_in(part, notes):
            print("\n" + "\n".join(fn))
    if page == "gatt47_e.htm":
        reader.note("an asterisk in the text refers to the Ad Article (Annex I), an integral part of the Agreement (Article XXXIV)"
                    + ("; it is given above." if any("## Ad " in p for p in parts) else "; this article has none."))


def cmd_caselaw(a) -> None:
    """The WTO Analytical Index: the Secretariat's guide to the case law, by article."""
    front = need(AI + "ai17_e.htm", "gatt1994_e.htm")
    books = {u: clean(x) for u, x in re.findall(rf'href="{re.escape(AI)}([\w]+_e\.htm)"[^>]*>(.*?)</a>', front, re.S)}
    words = " ".join(a.words)
    m = re.fullmatch(r"(?i)(.*?)[ ,]+(?:articles?|arts?\.?)?\s*((?:\d+|[IVXLC]+)(?: ?bis)?)(?:[.:(].*)?", words)
    name, art = (m.group(1), ag.number(m.group(2))) if m else (words, "")
    w = pt.norm(name)
    alias = {"gatt": "gatt1994_e.htm", "gatt 1994": "gatt1994_e.htm", "scm": "subsidies_e.htm", "ada": "anti_dumping_e.htm", "adp": "anti_dumping_e.htm",
             "anti-dumping": "anti_dumping_e.htm", "gpa": "gpa_e.htm", "sg": "safeguards_e.htm", "wto agreement": "wto_agree_e.htm"}
    hits = [alias[w]] if alias.get(w) in books else [w + "_e.htm"] if w + "_e.htm" in books else [u for u, x in books.items() if w and (w == u[:-6] or w in pt.norm(x))]
    if len(hits) != 1:
        print(f"{'Several match' if hits else 'The Analytical Index covers'}:")
        for u in hits or books:
            print(f"  {u[:-6]:<16} {books[u]}")
        return
    page = need(AI + hits[0], ".pdf")
    files = list(dict.fromkeys(re.findall(r'href="([\w/.-]+\.pdf)"', page)))
    print(f"WTO Analytical Index: {books[hits[0]]}\n{WTO}{AI}{hits[0]}")
    pick = [f for f in files if re.search(rf"_art{art}_(?:\w+_)?jur", f)] if art else files
    if art and not pick:
        pick = [f for f in files if re.search(rf"_art{art}(?!\d)", f)]
    if not pick:
        raise SystemExit(f"No file for Article {art} there. Files: " + ", ".join(f.rsplit("/", 1)[-1] for f in files[:60]))
    for f in pick[:a.limit]:
        print("  " + (WTO + f if f.startswith("/") else WTO + AI + f))
    if len(pick) > a.limit:
        print(f"  [{len(pick) - a.limit} more: --limit {len(pick)} shows all]")
    reader.note("prepared by the Secretariat: a finding aid, not an authority. Search it with `grep` and the link, then read and cite the report itself. "
                "The file says on its pages how far it is updated.")


def main() -> None:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    reader.configure("wto", VERSION, open_doc)
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("case", help="a dispute's data, dates and reports: DS58 | US Shrimp")
    c.add_argument("words", nargs="+")
    c.add_argument("--summary", action="store_true", help="add the Secretariat's summary of the dispute")
    c.add_argument("--limit", type=int, default=25)
    c.set_defaults(run=cmd_case)
    s = sub.add_parser("search", help="disputes by words, parties, agreement, year")
    s.add_argument("words", nargs="*")
    s.add_argument("--complainant")
    s.add_argument("--respondent")
    s.add_argument("--third", help="third party")
    s.add_argument("--agreement", help="GATT, TRIPS, SPS, DSU ...")
    s.add_argument("--article", help="with --agreement: XX, 2.4")
    s.add_argument("--since", type=int, help="year of the request for consultations")
    s.add_argument("--until", type=int)
    s.add_argument("--reports", action="store_true", help="only disputes with a report or award")
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(run=cmd_search)
    g = sub.add_parser("get", help="fetch a report: \"DS58 AB\" | WT/DS58/AB/R | \"US - Shrimp panel\" | a www.wto.org PDF link")
    g.add_argument("target", nargs="*")
    reader.document_options(g, ("en",))
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, ("en",), grep=cmd_grep)
    sub.choices["para"].set_defaults(run=cmd_para)
    sub.choices["page"].set_defaults(run=cmd_page)
    x = sub.add_parser("gatt", help="GATT 1947 reports: words of the title, a year")
    x.add_argument("words", nargs="*")
    x.add_argument("--limit", type=int, default=25)
    x.set_defaults(run=cmd_gatt)
    t = sub.add_parser("agreement", help="the text of an agreement or article: GATT XX | SPS 5.7 | DSU")
    t.add_argument("words", nargs="*")
    t.add_argument("--find", metavar="PHRASE", help="where the agreement has a phrase")
    t.add_argument("--limit", type=int, default=25)
    t.set_defaults(run=cmd_agreement)
    k = sub.add_parser("caselaw", help="the Analytical Index on an article: GATT XX | SPS 5")
    k.add_argument("words", nargs="*")
    k.add_argument("--limit", type=int, default=40)
    k.set_defaults(run=cmd_caselaw)
    a = p.parse_args()
    if a.command in ("get", "para", "page", "grep") and not a.target and not a.file:
        p.error("name the report")
    if a.command == "get" and a.target:
        a.target = [" ".join(a.target)]
    if a.command in ("para", "page") and len(a.target) > 2:  # DS441 AB 6.40, without quotation marks
        a.target = [" ".join(a.target[:-1]), a.target[-1]]
    a.run(a)


if __name__ == "__main__":
    main()
