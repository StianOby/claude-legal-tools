#!/usr/bin/env python3
"""Reports of the Council of Europe's monitoring bodies, read live.

Eight bodies have a database of their own on the HUDOC platform (CPT, ECRI,
GRECO, GRETA, GREVIO, FCNM, ECRML, and the European Committee of Social
Rights). Some of these databases run months or years behind, so every list and
search also asks the Council of Europe's general search (search.coe.int), and
says which documents were found only there. docs/coe-monitoring.md in the
repository has the probe findings.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from coe_html import html_to_text  # noqa: E402
from pdf_text import norm  # noqa: E402

USER_AGENT = "coe-monitoring-skill/0.1.0 (+https://github.com/StianOby/claude-legal-tools)"
GENERAL = "https://search.coe.int"
FILES = "https://rm.coe.int"
QUERY_TTL = 6 * 3600
CODES_TTL = 30 * 86400
GAP = 0.3           # seconds between requests
PAGE = 500          # rows asked for at a time
MAX_ROWS = 3000     # rows read for one question
MAX_GENERAL = 200   # rows read from the general search for one body
THIN = 150          # words; a Word conversion with fewer is checked against the PDF
SHORT = 1500        # words; a text up to this is printed whole
STALE = 270         # days without a new document worth telling

# What each body is. `f` maps our names to the database's fields (without its
# prefix); `corp` is the body's code as an author in the general search.
BODIES: dict[str, dict] = {
    "cpt": {"name": "CPT", "full": "European Committee for the Prevention of Torture", "corp": "CORP00065",
            "f": {"id": "documentid", "sid": "sectionid", "ref": "documentreference", "title": "shorttitle", "type": "documenttype", "lang": "language",
                  "state": "state", "date": "publicationdate", "own": "documentdate", "sec": "sectiontitle", "no": "sectionnumber"}},
    "ecri": {"name": "ECRI", "full": "European Commission against Racism and Intolerance", "corp": "CORP00061",
             "f": {"id": "identifier", "sid": "identifier", "title": "title", "type": "documenttype", "lang": "language", "state": "state",
                   "round": "cycle", "date": "publicationdate", "own": "adoptiondate"}},
    "greco": {"name": "GRECO", "full": "Group of States against Corruption", "corp": "CORP00079",
              "f": {"id": "documentid", "sid": "sectionid", "title": "documenttitle", "type": "documenttype", "lang": "language", "state": "state",
                    "round": "round", "date": "publicationdate", "own": "adoptiondate", "sec": "sectiontitle", "no": "sectionpage"}},
    "greta": {"name": "GRETA", "full": "Group of Experts on Action against Trafficking in Human Beings", "corp": "CORP00078",
              "f": {"id": "contentstoreid", "sid": "identifier", "title": "documenttitle", "type": "documenttype", "lang": "language", "state": "state",
                    "round": "round", "date": "publicationdate", "own": "adoptiondate", "sec": "title", "no": "sectionnumber"}},
    "grevio": {"name": "GREVIO", "full": "Group of Experts on Action against Violence against Women and Domestic Violence", "corp": "CORP00508",
               "f": {"id": "documentid", "sid": "sectionid", "ref": "documentreference", "title": "documenttitle", "type": "documenttype",
                     "lang": "language", "state": "state", "round": "round", "date": "publicationdate", "own": "adoptiondate", "sec": "sectiontitle",
                     "no": "sectionnumber"}},
    "fcnm": {"name": "FCNM", "full": "Framework Convention for the Protection of National Minorities (Advisory Committee)", "corp": "CORP00365",
             "f": {"id": "documentid", "sid": "sectionid", "ref": "documentreference", "title": "title", "type": "documenttype", "lang": "language",
                   "state": "state", "round": "cycle", "date": "publicationdate", "own": "adoptiondate", "got": "receptiondate", "sec": "sectiontitle",
                   "no": "sectionnumber"}},
    "ecrml": {"name": "ECRML", "full": "European Charter for Regional or Minority Languages (Committee of Experts)", "corp": "CORP00129",
              "f": {"id": "documentid", "sid": "sectionid", "ref": "documentreference", "title": "documenttitle", "type": "documenttype",
                    "lang": "language", "state": "state", "round": "cycle", "date": "publicationdate", "own": "adoptiondate", "sec": "sectiontitle",
                    "no": "sectionnumber"}},
    "esc": {"name": "ESC", "full": "European Committee of Social Rights (European Social Charter)", "corp": "CORP00133",
            "f": {"id": "dcidentifier", "sid": "dcidentifier", "ref": "complnum", "title": "title", "type": "rawdctype", "lang": "dclanguage",
                  "state": "stateparty", "round": "cycle", "date": "publicationdate", "own": "datedec", "store": "contentstoretype",
                  "article": "article", "violated": "articleviolated", "not_violated": "articlenotviolated", "result": "decisiontype"}},
}

STATE_VIEW, CM = "THE STATE'S VIEW", "THE COMMITTEE OF MINISTERS"
# (body, the site's code) -> (what it is, kind for --type, whose text; "" = the body's own)
TYPES: dict[tuple[str, str], tuple[str, str, str]] = {
    ("cpt", "vr"): ("Visit report", "report", ""), ("cpt", "gr"): ("Standards / general report", "standards", ""),
    ("cpt", "ps"): ("Public statement", "statement", ""),
    ("ecri", "CbC"): ("Country report", "report", ""), ("ecri", "COM"): ("Government observations", "comments", STATE_VIEW),
    ("ecri", "IFU"): ("Interim follow-up conclusions", "follow-up", ""), ("ecri", "REC"): ("General Policy Recommendation", "standards", ""),
    ("ecri", "PR"): ("Press release", "press", "a press release, not the report"),
    ("greco", "ER"): ("Evaluation report", "report", ""), ("greco", "CR"): ("Compliance report", "follow-up", ""),
    ("greco", "AD"): ("Addendum to a compliance report", "follow-up", ""), ("greco", "R34"): ("Ad hoc report (Rule 34)", "report", ""),
    ("greta", "REP"): ("Evaluation report", "report", ""), ("greta", "COM"): ("Government comments", "comments", STATE_VIEW),
    ("greta", "GEN"): ("General report", "standards", ""), ("greta", "DOM"): ("Summary of a domestic judgment", "case-law", "a summary, not the judgment"),
    ("grevio", "CR"): ("Evaluation report", "report", ""), ("grevio", "GC"): ("Government comments", "comments", STATE_VIEW),
    ("grevio", "GR"): ("General Recommendation", "standards", ""),
    ("fcnm", "OP"): ("Opinion", "report", "THE ADVISORY COMMITTEE"), ("fcnm", "COM"): ("Government comments", "comments", STATE_VIEW),
    ("fcnm", "Com"): ("Government comments", "comments", STATE_VIEW), ("fcnm", "CMR"): ("Resolution", "ministers", CM),
    ("fcnm", "TC"): ("Thematic commentary", "standards", "THE ADVISORY COMMITTEE"), ("fcnm", "STA"): ("Statement", "statement", "THE ADVISORY COMMITTEE"),
    ("fcnm", "AR"): ("Activity report", "activity", "THE ADVISORY COMMITTEE"),
    ("ecrml", "ER"): ("Evaluation report", "report", "THE COMMITTEE OF EXPERTS (a part headed \"Comments from the national authorities\" is the State's)"),
    ("ecrml", "ERIA"): ("Evaluation of recommendations for immediate action", "follow-up", "THE COMMITTEE OF EXPERTS"),
    ("ecrml", "RCM"): ("Recommendation", "ministers", CM), ("ecrml", "DCM"): ("Decision", "ministers", CM),
    ("ecrml", "SGR"): ("Secretary General's report", "activity", "THE SECRETARY GENERAL"), ("ecrml", "STA"): ("Statement", "statement", "THE COMMITTEE OF EXPERTS"),
    ("esc", "Conclusion"): ("Conclusion", "conclusion", ""), ("esc", "Ob"): ("Statement of interpretation", "standards", ""),
    ("esc", "Op"): ("Separate opinion on a conclusion", "opinion", "ITS AUTHOR, NOT THE COMMITTEE"),
    ("esc", "ADMIS"): ("Decision on admissibility", "decision", ""), ("esc", "FOND"): ("Decision on the merits", "decision", ""),
    ("esc", "IMMED"): ("Decision on immediate measures", "decision", ""), ("esc", "STROUT"): ("Decision to strike out", "decision", ""),
    ("esc", "ADMIS;FOND"): ("Decision on admissibility and the merits", "decision", ""),
    ("esc", "ADMIS;IMMED"): ("Decision on admissibility and immediate measures", "decision", ""),
    ("esc", "OPCC"): ("Separate opinion", "opinion", "ITS AUTHOR, NOT THE COMMITTEE"),
    ("esc", "CCASST"): ("Assessment of the follow-up", "follow-up", ""), ("esc", "CCRES"): ("Resolution on a complaint", "ministers", CM),
    ("esc", "CCREC"): ("Recommendation on a complaint", "ministers", CM), ("esc", "CORES"): ("Resolution on conclusions", "ministers", CM),
    ("esc", "COREC"): ("Recommendation on conclusions", "ministers", CM), ("esc", "CR"): ("All the conclusions on the State (PDF)", "country", ""),
}
KINDS = sorted({k for _, k, _ in TYPES.values()} - {"conclusion"})
RESULTS = {"C": "conformity", "NC": "NON-CONFORMITY", "D": "deferred"}
STATES = {
    "Albania": "ALB", "Andorra": "AND", "Armenia": "ARM", "Austria": "AUT", "Azerbaijan": "AZE", "Belarus": "BLR", "Belgium": "BEL",
    "Bosnia and Herzegovina": "BIH", "Bulgaria": "BGR", "Croatia": "HRV", "Cyprus": "CYP", "Czech Republic": "CZE", "Denmark": "DNK",
    "Estonia": "EST", "Finland": "FIN", "France": "FRA", "Georgia": "GEO", "Germany": "DEU", "Greece": "GRC", "Hungary": "HUN",
    "Iceland": "ISL", "Ireland": "IRL", "Italy": "ITA", "Israel": "ISR", "Kazakhstan": "KAZ", "Kosovo": "KOS", "Latvia": "LVA", "Liechtenstein": "LIE",
    "Lithuania": "LTU", "Luxembourg": "LUX", "Malta": "MLT", "Moldova": "MDA", "Monaco": "MCO", "Montenegro": "MNE",
    "Netherlands": "NLD", "North Macedonia": "MKD", "Norway": "NOR", "Poland": "POL", "Portugal": "PRT", "Romania": "ROU",
    "Russian Federation": "RUS", "San Marino": "SMR", "Serbia": "SRB", "Slovak Republic": "SVK", "Slovenia": "SVN", "Spain": "ESP",
    "Sweden": "SWE", "Switzerland": "CHE", "Türkiye": "TUR", "Tunisia": "TUN", "Ukraine": "UKR", "United Kingdom": "GBR", "United States": "USA",
}
ALIASES = {"NO": "NOR", "NORGE": "NOR", "IS": "ISL", "ISLAND": "ISL", "SE": "SWE", "SVERIGE": "SWE", "DK": "DNK", "DANMARK": "DNK", "FI": "FIN",
           "UK": "GBR", "GB": "GBR", "DE": "DEU", "TYSKLAND": "DEU", "FR": "FRA", "FRANKRIKE": "FRA", "IT": "ITA", "ES": "ESP", "PL": "POL", "NL": "NLD",
           "TURKEY": "TUR", "TURKIYE": "TUR", "RUSSIA": "RUS", "SLOVAKIA": "SVK", "CZECHIA": "CZE", "MACEDONIA": "MKD", "CH": "CHE", "LI": "LIE",
           "THE NETHERLANDS": "NLD", "REPUBLIC OF MOLDOVA": "MDA", "BOSNIA": "BIH", "USA": "USA", "IE": "IRL", "BE": "BEL", "AT": "AUT"}
LANGS = {"EN": "ENG", "FR": "FRE", "FRA": "FRE", "DE": "GER", "DEU": "GER", "NO": "NOR", "ENGLISH": "ENG", "FRENCH": "FRE", "NORWEGIAN": "NOR"}


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("COE_MONITORING_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "coe-monitoring"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "coe-monitoring"
    else:
        p = Path.home() / ".cache" / "coe-monitoring"
    p.mkdir(parents=True, exist_ok=True)
    # Python from the Microsoft Store redirects AppData: other programs
    # (pdftotext) find the files only under the real path.
    return Path(os.path.realpath(p))


def _write(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _fresh(p: Path, ttl: float | None = None) -> bool:
    try:
        st = p.stat()
    except OSError:
        return False
    return not REFRESH and st.st_size > 0 and (ttl is None or time.time() - st.st_mtime < ttl)


def note(msg: str) -> None:
    print(f"[note] {msg}")


class Unreachable(SystemExit):
    """A server that gave no usable answer: never to be read as "not found"."""


_last = 0.0
REFRESH = False
CHANGED = "The site did not answer in its usual form: it may have changed. Tell the user that the skill may need an update."


def request(url: str, timeout: int = 90, tries: int = 3) -> bytes:
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, tries + 1):
        time.sleep(max(0.0, _last + GAP * attempt ** 2 - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Unreachable(f"BLOCKED: HTTP {e.code} for {url}\nThis is the site's protection against automated requests, not a "
                                  "missing document. Try once more in a few minutes; do not look for a way around it. If it is still "
                                  "blocked, tell the user and give the link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == tries:
                raise Unreachable(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == tries:
                raise Unreachable(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def ask(url: str, ttl: float = QUERY_TTL):
    """The JSON at url, kept for a while."""
    f = cache_dir() / "queries" / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")
    fresh = _fresh(f, ttl)
    raw = f.read_bytes() if fresh else request(url)
    try:
        data = json.loads(raw)
    except ValueError:
        raise Unreachable(CHANGED)
    if not fresh:
        _write(f, raw)
    return data


def _params(**p: object) -> str:
    return urllib.parse.urlencode(p, quote_via=urllib.parse.quote)


def rows_of(site: str, query: str, select: str, sort: str = "", most: int = MAX_ROWS) -> tuple[list[dict], int]:
    """(rows, how many the site has)."""
    out: list[dict] = []
    while True:
        want = min(PAGE, most - len(out))
        data = ask(f"{site}/app/query/results?" + _params(query=query, select=select, sort=sort, start=len(out), length=want))
        try:
            total, got = int(data["resultcount"]), [r["columns"] for r in data["results"]]
        except (KeyError, TypeError, ValueError):
            raise Unreachable(CHANGED)
        if total < 0:
            raise Unreachable(f"The site could not read the query: {query}")
        out += got
        if not got or len(out) >= min(total, most):
            return out, total


def site(body: str) -> str:
    return f"https://hudoc.{body}.coe.int"


def field(body: str, name: str) -> str:
    return body + BODIES[body]["f"][name]


def quoted(s: str) -> str:
    return '"' + " ".join(s.replace('"', " ").split()) + '"'


def hudoc(body: str, clauses: list[str], sort: str = "", most: int = MAX_ROWS) -> tuple[list[dict], int]:
    """A body's rows, with our own field names."""
    names = BODIES[body]["f"]
    got, total = rows_of(site(body), " AND ".join([f"(contentsitename={body.upper()})", *clauses]),
                         ",".join(dict.fromkeys(body + x for x in names.values())), sort, most)
    return [{**{k: " ".join(str(r.get(body + v) or "").split()) for k, v in names.items()}, "body": body} for r in got], total


# ---------------------------------------------------------------------------
# Dates, languages, States, references


def day(s: str) -> str:
    """2024-07-18, or "" for a date that cannot be right (0001-01-01, 1011-03-30, 3023-03-22)."""
    if m := re.match(r"(\d\d)/(\d\d)/(\d{4})", s or ""):  # the general search's form
        s = "-".join(m.group(3, 2, 1))
    s = (s or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d\d-\d\d", s) and "1960" < s <= datetime.date.today().isoformat() else ""


def state_code(s: str) -> str:
    k = " ".join(s.split())
    names = {norm(n): c for n, c in STATES.items()}
    if k.upper() in STATES.values():
        return k.upper()
    if c := ALIASES.get(k.upper()) or names.get(norm(k)):
        return c
    raise SystemExit(f"Unknown State {s!r}. Use the English name or the three-letter code: " + ", ".join(sorted(STATES)))


def state_name(code: str) -> str:
    names = {c: n for n, c in STATES.items()}
    return "; ".join(names.get(c, c) for c in code.split(";"))


def language(s: str) -> str:
    k = s.strip().upper()
    k = LANGS.get(k, k)
    if k and not re.fullmatch(r"[A-Z]{3}", k):
        raise argparse.ArgumentTypeError("a language code: eng, fre, nor, ger ...")
    return k


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}


def _year(y: str) -> str:
    return y if len(y) == 4 else ("19" if int(y) > 50 else "20") + y


def ref_key(s: str) -> str:
    """One form for the many ways a document number is written: CPT/Inf (2019) 1
    and CPT/Inf(2019)01; Greco-Eval-IV-Rep-2013-10E and GrecoEvalIVRep(2013)10;
    NOR-CbC-VII-2026-29-ENG and CRI(2026)29. "" when there is no number."""
    u = " ".join(s.upper().split())
    if m := re.search(r"GRECO\W*(EVAL|RC)\W*(\d|[IVX]+)\W*(?:REP)?\W*((?:19|20)\d\d)\W*0*(\d+)", u):
        r = m.group(2)
        return f"GRECO{m.group(1)}{ROMAN.get(r, r)}({m.group(3)}){m.group(4)}"
    if m := re.fullmatch(r"(?:[A-Z]{3}-)+(CBC|COM|IFU|PR|REC)-(?:[IVX]+-)?(\d{4})-0*(\d+)-[A-Z]{3}", u):
        return f"{'PR' if m.group(1) == 'PR' else 'CRI'}({m.group(2)}){m.group(3)}"
    if m := re.search(r"RECCHL-(\d{4})-0*(\d+)", u):
        return f"CMRECCHL({m.group(1)}){m.group(2)}"
    if m := re.match(r"REC-\w+-(\d{4})-0*(\d+)-[A-Z]{3}$", u):  # ECRI's General Policy Recommendations: REC-17-2023-30-ENG
        return f"CRI({m.group(1)}){m.group(2)}"
    if m := re.search(r"(?:(?<![A-Z])CC[-_\s]*|\bN[O°º]S?\.?;? ?|^)0*(\d{1,3})[-/_](19\d\d|20\d\d)(?!\d)", u):
        return f"CC({m.group(2)}){m.group(1)}"
    if m := re.search(r"([A-Z][A-Z/ .-]*?)[\s_]*\((\d{4}|\d\d)[)_]\s*0*(\d+)[A-Z]?(?!\d)(.*)", u):
        tail = re.search(r"\b(PART|ADD|REV|COR|SUM)|(?<= [A-Z]{3} )(REP)$", re.sub(r"[_\d]", " ", m.group(4)[:14]))
        return re.sub(r"[^A-Z]", "", m.group(1)) + f"({_year(m.group(2))}){m.group(3)}" + (tail.group(1) or tail.group(2) if tail else "")
    return ""


def human_ref(d: dict) -> str:
    """The number to cite."""
    if d["body"] == "esc":
        return f"Complaint No. {d['ref']}" if d.get("ref") else ""
    if d.get("ref"):
        return d["ref"]
    k = ref_key(d["id"])
    if k.startswith("PR("):  # our own form for press releases, not a number to cite
        return ""
    if m := re.fullmatch(r"GRECO(EVAL|RC)(\d+)(\(\d{4}\)\d+)", k):
        old = {"1": "I", "2": "II", "3": "III", "4": "IV"}.get(m.group(2), m.group(2)) if re.search(r"(?i)-(?:I|II|III|IV)-", d["id"]) else m.group(2)
        return (f"Greco Eval {old} Rep " if m.group(1) == "EVAL" else f"Greco RC-{old} ") + re.sub(r"\)", ") ", m.group(3)) if not old.isdigit() \
            else f"Greco{'Eval' if m.group(1) == 'EVAL' else 'RC'}{old}{'Rep' if m.group(1) == 'EVAL' else ''}{m.group(3)}"
    return k


# ---------------------------------------------------------------------------
# Documents: rows of one document put together, languages paired


def type_of(d: dict) -> tuple[str, str, str]:
    if d.get("general"):
        return guess(d)
    what, kind, whose = TYPES.get((d["body"], d["type"]), (f"Type not given ({d['type']})" if d["type"] else "Type not given", "other", "read its first page for the author"))
    return what, kind, whose or BODIES[d["body"]]["name"]


# The number series of the bodies' own papers, as ref_key writes them
OWN = {"cpt": r"CPTINF\(", "ecri": r"CRI\(", "greco": r"GRECO(?:EVAL|RC)", "greta": r"GRETA\(", "grevio": r"GREVIO(?:INF)?\(", "fcnm": r"ACFCOP",
       "ecrml": r"MINLANG\(|CMRECCHL\(", "esc": r"CC\("}


def is_own(d: dict) -> bool:
    """True when a paper from the general search has a number in the body's own series."""
    return bool(re.match(OWN[d["body"]], ref_key(d["ref"]) or ref_key(d["title"])))


def guess(d: dict) -> tuple[str, str, str]:
    """The general search has no useful types, and files what States and NGOs
    send in under the body as its author. So a text is called the body's own
    only when it has a number in the body's own series."""
    t, own, name = norm(d["title"]), is_own(d), BODIES[d["body"]]["name"]
    if d.get("multi") or not own and re.search(r"news ?letter|calendar|\bpress\b|agenda|list of decisions|\bprogramme\b|plenary|meeting report", t):
        return "Other paper", "other", "read its first page for the author"
    if re.search(r"questionnaire|\breply\b|state report|\bsr\b|rapport etatique|periodical report|national report|rap_rcha|report submitted by", t) or re.match("ACFCSR", ref_key(d["ref"])):
        return "The State's report or reply", "comments", STATE_VIEW
    if d["body"] == "esc" and own:  # "Response by X on the observations of the Government": the title does not settle who speaks
        if re.search(r"decision|merits|bien.fonde|admissib|recevab", t) and not re.search(r"case document|observations|response|reponse|submissions|memoire", t):
            return "Decision on a complaint, by its title", "decision", "UNCERTAIN: read its first page"
        return "Paper in a complaint", "submission", "UNCERTAIN: a party's or a third party's; read its first page"
    if re.match(r"standard|normes?\b|.{0,12}general (?:report|policy recommendation|recommendation)|.{0,12}rapport general|.{0,12}thematic commentary", t) and own:
        return "Standards / general report", "standards", name
    if re.search(r"shadow|\bngos?\b|civil society|alternative report|supplementary report|written contribution|submission", t):
        return "Submission by others (NGO, institution)", "submission", "THE SENDER'S VIEW, not the body's"
    if re.search(r"\bresponse\b|\breponse\b|comments|commentaires|observations (?:of|by|submitted)", t) and not re.search(r"preliminary observations", t):
        return "Government response or comments", "comments", STATE_VIEW
    if re.search(r"summary|resume|key observations|key findings", t):
        return "Summary", "summary", "a summary, not the report"
    if not own:
        return "Paper without a number of the body's own", "unnumbered", "UNCERTAIN: perhaps a State's or an NGO's; read its first page"
    if re.search(r"follow.?up|suivi|compliance|conformite|addendum", t):
        return "Follow-up / compliance report", "follow-up", name
    return "Report", "report", name


def documents(rows: list[dict]) -> list[dict]:
    """One entry per document: {.., "sections": rows, "others": {lang: entry}}."""
    one: dict[str, dict] = {}
    for r in rows:
        d = one.setdefault(r["id"], {**r, "sections": []})
        d["sections"].append(r)
        for k, v in r.items():
            if v and not d.get(k):
                d[k] = v
    for d in one.values():
        d["sections"].sort(key=lambda r: int(m.group()) if (m := re.search(r"\d+", r.get("no", ""))) else 0)
        d["sid"] = d["sections"][0]["sid"]
        d["lang"] = LANGS.get(d["lang"].upper(), d["lang"].upper())
        first, second = ("own", "date") if d["body"] == "esc" else ("date", "own")  # a decision is cited by its own date
        d["when"] = day(d[first]) or day(d[second]) or day(d.get("got", ""))
    return list(one.values())


def pair_key(d: dict) -> tuple:
    if d["body"] == "esc":  # 2023/def/NOR/7/1/EN, cc-198-2021-dmerits-en, CR_2016_NOR_ENG
        return "esc", re.sub(r"(?i)[-/_](?:en|fr|eng|fre)$", "", d["id"])
    k = ref_key(d.get("ref") or d["id"])
    return (d["body"], k, d["type"], d["state"]) if k else (d["body"], re.sub(r"(?i)[_-]?(?:en|fr|eng|fra|fre|[ef])(?=\.docx$|$)", "", d["id"]), d["type"], d["state"])


def paired(docs: list[dict], lang: str = "") -> list[dict]:
    """Each document once: in `lang`, else in English, else in the language it has."""
    groups: dict[tuple, list[dict]] = {}
    for d in docs:
        groups.setdefault(pair_key(d), []).append(d)
    out = []
    for g in groups.values():
        langs = [d["lang"] for d in g]
        if len(set(langs)) < len(langs):  # two documents under one number: keep both
            best = lang if lang in langs else "ENG" if "ENG" in langs else langs[0]
            out += [{**d, "langs": [d["lang"]]} for d in g if d["lang"] == best]
            continue
        by = {d["lang"]: d for d in g}
        pick = by.get(lang) if lang else None
        if lang and not pick:
            continue
        pick = pick or by.get("ENG") or by.get("FRE") or g[0]
        out.append({**pick, "langs": sorted(langs)})
    return out


def newest_first(docs: list[dict]) -> list[dict]:
    return sorted(docs, key=lambda d: d["when"] or "0", reverse=True)


def url_of(d: dict) -> str:
    if d.get("general"):
        return f"{FILES}/{d['id']}"
    return f"{site(d['body'])}/eng?i=" + urllib.parse.quote(d["sid"], safe="()/")


def dates(d: dict) -> str:
    own, out = day(d.get("own", "")), day(d.get("date", ""))
    if d.get("general") or not (own or out):
        return (f"in the database from {d['when']}" if d["when"] else "no usable date") + ": take the date from the document"
    return ", ".join(x for x in (f"adopted {own}" if own else "", f"published {out}" if out else "") if x)


def doc_ref(d: dict) -> str:
    return f"rm:{d['id']}" if d.get("general") else d["id"]


def doc_line(d: dict) -> str:
    what, _, whose = type_of(d)
    langs = [x for x in d.get("langs", []) if x != d["lang"]]
    head = f"- {d['when'] or 'no usable date'} | {BODIES[d['body']]['name']} | {what}" + (f" | {state_name(d['state'])}" if d["state"] else "")
    if d.get("round") and d["body"] != "esc":
        head += f" | round {d['round'].replace('B', 'baseline')}"
    if d["lang"] != "ENG":
        head += f" | in {d['lang']}"
    if langs:
        head += f" | also {', '.join(langs)}"
    if whose != BODIES[d["body"]]["name"]:
        head += f"  [{whose}]"
    lines = [head, f"    {(human_ref(d) + ': ') if human_ref(d) else ''}{d['title'][:200] or '(no title)'}", f"    doc \"{doc_ref(d)}\""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The general search: what the body's own database does not have (yet)

GENERAL_FIELDS = "Title,CoEReference,CoELanguageId,CoEObjectId,CoEValidationDate,CoEGeographyId,CoECorporateAuthorId,primaryFormat"


def general(clauses: list[str], most: int = MAX_GENERAL) -> tuple[list[dict], int]:
    rows, total = rows_of(GENERAL, " AND ".join(["(contentsitename:COE_SEARCH_OTHERS)", *clauses]), GENERAL_FIELDS, "CoEValidationDate Descending", most)
    corps = {b["corp"]: k for k, b in BODIES.items()}
    out = []
    for r in rows:
        r = {k: " ".join(str(v or "").split()) for k, v in r.items()}
        about = [x for x in re.split(r"[;\s]+", r.get("CoEGeographyId", "").upper()) if x in STATES.values()]
        langs = [x.strip().upper() for x in r.get("CoELanguageId", "").split(";") if x.strip()]
        author = next((x for x in re.split(r"[;\s]+", r.get("CoECorporateAuthorId", "").upper()) if x in corps), "")
        if not author or not r.get("CoEObjectId"):
            continue
        out.append({"general": True, "body": corps[author], "id": r["CoEObjectId"], "sid": r["CoEObjectId"], "ref": r.get("CoEReference", "").split(";")[0].strip(),
                    "title": r.get("Title", ""), "lang": "ENG" if "ENG" in langs else (langs or [""])[0], "type": "",
                    "state": about[0] if len(about) == 1 else "", "multi": len(about) > 3,  # a general report, a questionnaire to all Parties
                    "when": day(r.get("CoEValidationDate", "")), "sections": []})
        if out[-1]["body"] == "esc":  # the number of a complaint stands in the title only
            m = re.search(r"(?i)\bcc[-_\s]*(\d{1,3})[-_/](\d{4})", out[-1]["title"])
            out[-1]["ref"] = f"{int(m.group(1))}/{m.group(2)}" if m else ""
    return out, total


def known_keys(body: str) -> set[str]:
    """The numbers of all documents in the body's own database, in one request."""
    f = BODIES[body]["f"]
    data = ask(f"{site(body)}/app/query/refiners?" + _params(query=f"contentsitename={body.upper()}", refiners=body + f.get("ref", f["id"])))
    try:
        names = [str(e["refinementname"]) for e in data]
    except (KeyError, TypeError):
        raise Unreachable(CHANGED)
    if not names:
        raise Unreachable(CHANGED)
    return {k for n in names if (k := ref_key(n))}


def only_general(body: str, clauses: list[str], have: list[dict], replies: set[str] | None = None) -> tuple[list[dict], int, int]:
    """(documents that the body's database lacks, how many hits were read, how many there are)."""
    rows, total = general([f"CoECorporateAuthorId={BODIES[body]['corp']}", *clauses])
    # Without a number, a paper of the same day as one in the database is taken for that one, in this or another language
    keys, days = known_keys(body), {t for d in have for t in (d["when"], day(d["date"])) if t}
    seen: dict[tuple, dict] = {}
    for d in rows:
        k = ref_key(d["ref"]) or ref_key(d["title"])
        # A decision in a known complaint can be new, so there only the date tells
        reply = type_of(d)[1] == "comments"  # it can have the report's number
        if (k in keys and body != "esc" and not (replies is not None and reply and k not in replies)) or ((not k or body == "esc") and d["when"] in days):
            continue
        g = seen.setdefault((k or norm(d["title"]), type_of(d)[1]), {**d, "langs": []})
        g["langs"].append(d["lang"])
        if d["lang"] == "ENG" and g["lang"] != "ENG":
            seen[(k or norm(d["title"]), type_of(d)[1])] = {**d, "langs": g["langs"]}
    return [{**d, "langs": sorted(set(d["langs"]))} for d in seen.values()], len(rows), total


def newest(body: str) -> str:
    """The date of the newest document in the body's own database."""
    today = datetime.date.today().isoformat()
    rows, _ = hudoc(body, [f'{field(body, "date")}<="{today}"'], sort=f"{field(body, 'date')} Descending", most=1)
    return day(rows[0]["date"]) if rows else ""


def staleness(body: str) -> str:
    n = newest(body)
    old = n and (datetime.date.today() - datetime.date.fromisoformat(n)).days > STALE
    return f"HUDOC-{BODIES[body]['name']}'s newest document is of {n or 'an unknown date'}" + (": THE DATABASE IS BEHIND" if old else "")


# ---------------------------------------------------------------------------
# reports, search


def chosen(a: argparse.Namespace) -> list[str]:
    if not a.body or a.body == ["all"]:
        return list(BODIES)
    out = []
    for b in a.body:
        for x in b.lower().split(","):
            x = {"ecsr": "esc", "charter": "esc", "minorities": "fcnm", "languages": "ecrml", "torture": "cpt"}.get(x, x)
            if x not in BODIES:
                raise SystemExit(f"Unknown body {x!r}: {', '.join(BODIES)}.")
            out.append(x)
    return out


def common_clauses(body: str, a: argparse.Namespace) -> list[str] | None:
    """None when the body has no documents of the type asked for."""
    out = []
    if a.state:
        out.append(f"{field(body, 'state')}={state_code(a.state)}")
    if a.type:
        codes_ = [c for (b, c), (_, k, _) in TYPES.items() if b == body and k == a.type]
        if not codes_:
            return None
        out.append("(" + " OR ".join(f"{field(body, 'type')}={quoted(c) if ';' in c else c}" for c in codes_) + ")")
    if a.round:
        if "round" not in BODIES[body]["f"]:
            return None
        out.append(f"{field(body, 'round')}={quoted(a.round)}")
    return out


def bounds(a: argparse.Namespace) -> tuple[str, str]:
    for s in (a.since, a.until):
        if s and not re.fullmatch(r"\d{4}(-\d\d){0,2}", s):
            raise SystemExit("Give dates as 2025, 2025-06 or 2025-06-30.")
    return a.since, a.until + "-99" if a.until else ""


def first_day(s: str) -> str:
    return (s + "-01-01")[:10]


def within(d: dict, lo: str, hi: str) -> bool:
    return not (lo or hi) or bool(d["when"]) and d["when"] >= lo and (not hi or d["when"][:len(hi)] <= hi)


def general_clauses(a: argparse.Namespace) -> list[str]:
    if not a.state:
        return []
    code = state_code(a.state)
    return [f"(CoEGeographyId={code} OR Title:{quoted(state_name(code))})"]


def named(d: dict, a: argparse.Namespace) -> dict:
    return {**d, "state": d["state"] or state_code(a.state)} if a.state and not d.get("multi") else d


def gather(body: str, a: argparse.Namespace, words: list[str]) -> tuple[list[dict], list[dict], list[str]]:
    """(from the body's database, only in the general search, what to tell)."""
    lo, hi = bounds(a)
    tell: list[str] = []
    clauses = common_clauses(body, a)
    if clauses is None:
        return [], [], [f"{BODIES[body]['name']} has no documents of that type or round."]
    if body == "esc" and a.cmd == "reports":
        clauses.append("NOT escrawdctype=Conclusion")
    if lo and body != "fcnm":  # half of the FCNM documents lack a publication date
        clauses.append(f'({field(body, "date")}>="{first_day(lo)}" OR {field(body, "own")}>="{first_day(lo)}")')
    rows, total = hudoc(body, clauses + words, sort=f"{field(body, 'date')} Descending")
    if total > len(rows):
        tell.append(f"INCOMPLETE: only the newest {len(rows)} of {total} hits in HUDOC-{BODIES[body]['name']} were read. Narrow it with --state, --type or --since.")
    docs = [d for d in paired(documents(rows), a.lang) if within(d, lo, hi)]
    if a.state and not words:  # some documents have no State in the database
        code = state_code(a.state)
        extra, _ = hudoc(body, [f"{field(body, 'id')}:{quoted(state_name(code))}"], most=PAGE)
        lost = [d for d in documents(extra) if not d["state"]]
        if lost and not (a.type or a.round):
            docs += [{**d, "state": code} for d in paired(lost, a.lang) if within(d, lo, hi)]
    more: list[dict] = []
    if a.round:
        tell.append("The general search has no rounds, so newer documents were not looked for there: run it again without --round.")
    elif a.type and a.type not in ("report", "comments", "follow-up", "decision", "standards"):
        tell.append(f"The general search cannot be asked for {a.type!r}: newer ones may exist. Run it again without --type.")
    else:
        try:
            # With all of a State's documents at hand, its replies can be told from the reports they have the number of
            replies = {ref_key(d.get("ref") or d["id"]) for d in docs if type_of(d)[1] == "comments"} if a.state and not (words or lo or hi or a.type) else None
            since = [f'CoEValidationDate>="{first_day(lo)}"'] if lo else []
            more, read, n = only_general(body, general_clauses(a) + since + words, docs, replies)
            if n > read:
                tell.append(f"INCOMPLETE: only the newest {MAX_GENERAL} of {n} papers in the general search were looked at. Narrow it with --state.")
            more = [named(d, a) for d in more if within(d, lo, hi) and (not a.type or type_of(d)[1] == a.type)
                    and (not a.lang or a.lang in d["langs"])]
        except Unreachable as e:
            tell.append(f"COULD NOT CHECK the general search for newer {BODIES[body]['name']} documents ({str(e).splitlines()[0]}). Say so to the user.")
    return docs, more, tell


def cmd_reports(a: argparse.Namespace) -> None:
    if not a.state and not a.body:
        raise SystemExit("Give --state, --body, or both.")
    if a.state:
        state_code(a.state)
    failed = []
    for body in chosen(a):
        print(f"\n== {BODIES[body]['name']}: {BODIES[body]['full']}")
        try:
            docs, more, tell = gather(body, a, [])
            print(staleness(body) + ".")
        except Unreachable as e:
            print(f"COULD NOT CHECK: {e}")
            failed.append(BODIES[body]["name"])
            continue
        limit = a.limit or (15 if len(chosen(a)) == 1 else 6)
        docs = newest_first(docs)
        # The body's own papers, and all that is newer than the database: what the user must not miss. The rest is counted.
        last = docs[0]["when"] if docs else ""
        minor = ("other", "summary")
        new = newest_first([d for d in more if a.all or type_of(d)[1] not in minor and ((d["when"] or "9") > last or is_own(d) and body != "esc")])
        new.sort(key=lambda d: not is_own(d))
        old = [d for d in more if d["id"] not in {x["id"] for x in new}]
        if new:
            print(f"\nONLY IN THE GENERAL SEARCH ({len(new)}), not in HUDOC-{BODIES[body]['name']}:")
            for d in new[:limit]:
                print(doc_line(d))
            if len(new) > limit:
                print(f"  ... {len(new) - limit} more: --limit {len(new)}")
        print(f"\nIN HUDOC-{BODIES[body]['name']} ({len(docs)}):" if docs else f"\nNothing in HUDOC-{BODIES[body]['name']} for this.")
        for d in docs[:limit]:
            print(doc_line(d))
        if len(docs) > limit:
            print(f"  ... {len(docs) - limit} more, older: --limit {len(docs)}")
        if old:
            kinds: dict[str, int] = {}
            for d in old:
                kinds[type_of(d)[0]] = kinds.get(type_of(d)[0], 0) + 1
            print(f"  {len(old)} other papers only in the general search ({'; '.join(f'{n} {k}' for k, n in kinds.items())}): --all lists them")
        if body == "esc":
            print("  Conclusions on each article are left out here: use `conclusions`.")
        for t in tell:
            note(t)
    if failed:
        print()
        note(f"NOT CHECKED: {', '.join(failed)}. Say so to the user.")


def text_clause(words: list[str]) -> list[str]:
    out = []
    for w in words:
        w = " ".join(re.sub(r'["()]', " ", w).split())
        if w:
            out.append(w if re.fullmatch(r"\w+\*", w) else quoted(w))
    if not out:
        raise SystemExit("Give the words to look for.")
    return out


def half_searched(body: str, a: argparse.Namespace, found: list[dict]) -> list[dict]:
    """The body's own reports that are only in the general search, and were not
    found there. It indexes some 14,000 words of each paper, a third of a long
    report (measured 2026-12-26), so the words can stand further in."""
    if a.round or a.type and a.type not in ("report", "follow-up", "decision"):
        return []
    lo, hi = bounds(a)
    clauses = general_clauses(a) or ([f'CoEValidationDate>="{n}"'] if (n := newest(body)) else [])
    rows, _, _ = only_general(body, clauses, [])
    ids = {(ref_key(d["ref"]) or ref_key(d["title"])) for d in found}
    return newest_first([d for d in rows if is_own(d) and type_of(d)[1] in ("report", "follow-up", "decision") and not d.get("multi") and within(d, lo, hi)
                         and (not a.type or type_of(d)[1] == a.type) and (ref_key(d["ref"]) or ref_key(d["title"])) not in ids])


def cmd_search(a: argparse.Namespace) -> None:
    failed, hits = [], 0
    words = text_clause(a.words)
    if a.state:
        state_code(a.state)
    for body in chosen(a):
        print(f"\n== {BODIES[body]['name']}")
        try:
            docs, more, tell = gather(body, a, words)
            unread = half_searched(body, a, more) if not any(t.startswith("COULD NOT") for t in tell) else []
        except Unreachable as e:
            print(f"COULD NOT CHECK: {e}")
            failed.append(BODIES[body]["name"])
            continue
        limit = a.limit or (12 if len(chosen(a)) == 1 else 5)
        hits += len(docs) + len(more)
        docs, more = newest_first(docs), newest_first([d for d in more if type_of(d)[1] != "other" or a.all])
        print(f"{len(docs)} documents in the database" + (f", {len(more)} more only in the general search" if more else "") + ".")
        for d in docs[:limit]:
            print(doc_line(d))
            secs = [r["sec"] for r in d["sections"] if r.get("sec")]
            for s in secs[:4]:
                print(f"      in: {s[-150:].strip()}")
            if len(secs) > 4:
                print(f"      ... and {len(secs) - 4} more sections")
        if len(docs) > limit:
            print(f"  ... {len(docs) - limit} more, older: --limit {len(docs)}")
        if more:
            print("ONLY IN THE GENERAL SEARCH:")
            for d in more[:limit]:
                print(doc_line(d))
            if len(more) > limit:
                print(f"  ... {len(more) - limit} more: --limit {len(more)}")
        if unread:
            print(f"NOT SEARCHED TO THE END: {len(unread)} newer report{'s' if len(unread) > 1 else ''}, not in the database. The general search reads only the first third or so of a "
                  "long report. The words may be there:")
            for d in unread[:limit]:
                print(doc_line(d))
            if len(unread) > limit:
                print(f"  ... {len(unread) - limit} more: --limit {len(unread)}, or --state")
            print(f"  To read them: grep \"{','.join(doc_ref(d) for d in unread[:limit])}\" \"{a.words[0].rstrip('*')}\"" + (f", and the same for {', '.join(a.words[1:])}" if len(a.words) > 1 else ""))
        for t in tell:
            note(t)
    print()
    if failed:
        note(f"NOT CHECKED: {', '.join(failed)}. Say so to the user.")
    if not hits:
        note("only these forms of the words were looked for, and all of them must be in the same section: try fewer words, the plural, `word*`, or the French word.")
    else:
        note("`grep <doc> <phrase>` shows the passages.")


# ---------------------------------------------------------------------------
# The Social Charter


def articles() -> dict[str, str]:
    """{code: label} of the Charter's articles: {"07-01-000": "Art. 7-1"}."""
    data = ask(f"{site('esc')}/app/odata/resources?" + _params(endpoint="Taxonomy", select="Title,TermName,TermValue,ItemOrder",
                                                             filter="Site[_global,_globaleng,esc,escmain,esceng]", order="siteDesc"), CODES_TTL)
    try:
        return {str(r["TermValue"]): " ".join(str(r["TermName"]).split()) for r in data if r["Title"] == "ArticleCode"}
    except (KeyError, TypeError):
        raise Unreachable(CHANGED)


def article_names(s: str) -> str:
    known = articles()
    out = [known[c].split(" (")[0].replace("-", "§", 1) for x in re.split(r"[;,]", s) if (c := x.strip()) in known and not c.startswith("9")]
    return ", ".join(dict.fromkeys(out))


def article_codes(s: str) -> list[str]:
    m = re.fullmatch(r"(?i)(?:art(?:icle|ikkel)?\.?\s*)?(\d{1,2})(?:\s*(?:[-§.(/]|nr\.?)\s*(\d{1,2})\)?)?", s.strip())
    if not m:
        raise SystemExit("Give the article as 7, 7-1 or 7§1.")
    head = f"{int(m.group(1)):02d}-" + (f"{int(m.group(2)):02d}-" if m.group(2) else "")
    got = [c for c in articles() if c.startswith(head)]
    if not got:
        raise SystemExit(f"The database has no Article {s} of the Charter.")
    return got


def cmd_conclusions(a: argparse.Namespace) -> None:
    if not a.state and not a.article:
        raise SystemExit("Give --state, --article, or both.")
    clauses = ["escrawdctype=Conclusion", f"escdclanguage={a.lang or 'ENG'}"]
    if a.state:
        clauses.append(f"escstateparty={state_code(a.state)}")
    if a.article:
        clauses.append("(" + " OR ".join(f"escarticle={quoted(c)}" for c in article_codes(a.article)) + ")")
    if a.cycle:
        clauses.append(f"esccycle={quoted(a.cycle)}")
    if a.result:
        clauses.append(f"escdecisiontype={a.result.upper()}")
    rows, total = hudoc("esc", clauses, sort="escdatedec Descending")
    rows.sort(key=lambda r: [int(x) if x.isdigit() else 0 for x in re.split(r"\D+", r["id"].split("/def/")[-1])])
    rows.sort(key=lambda r: day(r["own"]) or "0", reverse=True)
    limit = a.limit or 60
    print(f"{total} conclusions." if total else "No conclusions for this in the database.")
    for r in rows[:limit]:
        print(f"- {day(r['own']) or 'no date'} | Conclusions {r['round']} | {state_name(r['state'])} | {article_names(r['article'])} | "
              f"{RESULTS.get(r['result'], 'no result recorded')} | {'1961 Charter' if '/035' in r['id'] or not re.match(r'(?:19|20)', r['round']) else 'revised Charter'}"
              f"\n    doc \"{r['id']}\"")
    if total > limit:
        print(f"  ... {total - limit} more: --limit {total}" + (f" (at most {MAX_ROWS} are read)" if total > MAX_ROWS else ""))
    note("the result is the database's label: read the conclusion (`get`) before you state it. " + staleness("esc") + ".")
    if a.state and not a.cycle and rows:
        note("a State reports on different articles in different years: the newest conclusion on an article can be many years old.")


def cmd_complaint(a: argparse.Namespace) -> None:
    s = " ".join(a.complaint)
    if m := re.search(r"(?<!\d)0*(\d{1,3})\s*/\s*(\d{4})", s):
        numbers = [f"{m.group(1)}/{m.group(2)}"]
    else:
        rows, _ = hudoc("esc", ["escdctype=DEC", *(f"esctitle:{quoted(w)}" for w in s.split())])
        numbers = sorted({r["ref"] for r in rows if r["ref"]}, key=lambda x: int(x.split("/")[0]))
        if not numbers:
            raise SystemExit(f"No complaint with {s!r} in the title of a decision. Try one distinctive word, or `reports --body esc --state ... --type decision`.")
        if len(numbers) > 1:
            print(f"{len(numbers)} complaints match. Ask for one by its number:")
            for n in numbers:
                print(f"  {n}  " + next(r["title"] for r in sorted(rows, key=lambda r: r["lang"]) if r["ref"] == n)[:170])
            return
    no = numbers[0]
    rows, _ = hudoc("esc", [f"esccomplnum:{quoted(no)}"])
    rows = [r for r in rows if no in re.split(r"[;,\s]+", r["ref"])]
    docs = sorted(paired(documents(rows), a.lang), key=lambda d: d["own"])
    print(f"Complaint No. {no}" + (f" ({state_name(docs[0]['state'])})" if docs else ": nothing in HUDOC-ESC."))
    for d in docs:
        print(doc_line(d))
        if d["type"].startswith(("FOND", "CCASST", "ADMIS;FOND")):
            for label, k in (("violation", "violated"), ("no violation", "not_violated")):
                if names := article_names(d[k]):
                    print(f"      the database's label: {label} of {names}")
    n, y = no.split("/")
    try:
        found, _ = general([f"CoECorporateAuthorId={BODIES['esc']['corp']}", f'(Title:"{n}-{y}" OR Title:"{n}/{y}" OR Title:"{n}_{y}")'])
        have = {day(d["own"]) for d in docs} | {day(d["date"]) for d in docs}
        new = [d for d in found if ref_key(d["ref"] or d["title"]) == ref_key(no) and d["when"] not in have]
        if new:
            print("\nOTHER PAPERS IN THE GENERAL SEARCH (the parties' submissions among them; a decision can be here before it is in HUDOC):")
            for d in newest_first(new)[:a.limit or 15]:
                print(doc_line(d))
            if len(new) > (a.limit or 15):
                print(f"  ... {len(new) - (a.limit or 15)} more: --limit {len(new)}")
    except Unreachable as e:
        note(f"COULD NOT CHECK the general search for newer decisions ({str(e).splitlines()[0]}). Say so to the user.")
    if docs and any(d["type"].startswith("FOND") for d in docs):
        note("an article can be under both labels, when some points were a violation and others not: read the decision's conclusion.")


# ---------------------------------------------------------------------------
# One document


def resolve(ref: str, lang: str = "") -> dict:
    s = " ".join(ref.split()).strip("\"'")
    if m := re.search(r"rm\.coe\.int/([^?#\s]+)", s):
        s = "rm:" + m.group(1)
    elif m := re.search(r"[?&]i=([^&#]+)", s):
        s = urllib.parse.unquote(m.group(1))
    if m := re.fullmatch(r"(?i)rm:([0-9a-z-]+)|(09[0-9a-f]{14})", s):
        i = m.group(1) or m.group(2)
        full = i if len(i) == 16 else "0912594" + "8" + i[-8:] if len(i) == 10 else i
        found, _ = general([f"(CoEObjectId={quoted(full)} OR CoEIdentifier:{quoted(i if len(i) == 16 else '090000' + i)})"], most=5)
        if len(found) == 1:
            return {**found[0], "langs": [found[0]["lang"]]}
        return {"general": True, "body": "", "id": i, "sid": i, "ref": "", "title": "(not found in the general search: the file may still open)", "lang": "", "type": "",
                "state": "", "when": "", "sections": [], "langs": []}
    fields = ",".join(dict.fromkeys(b + x for b, v in BODIES.items() for x in v["f"].values())) + ",contentsitename"

    def rows_where(clause: str, most: int = PAGE) -> list[dict]:
        got, _ = rows_of(site("esc"), clause, fields, most=most)  # any of the eight hosts answers for all
        out = []
        for r in got:
            b = str(r.get("contentsitename") or "").lower()
            if b in BODIES:
                out.append({**{k: " ".join(str(r.get(b + v) or "").split()) for k, v in BODIES[b]["f"].items()}, "body": b})
        return out

    def anywhere(names: tuple[str, ...], op: str, value: str) -> str:
        return "(" + " OR ".join(f"{f}{op}{quoted(value)}" for f in dict.fromkeys(field(b, n) for b in BODIES for n in names if n in BODIES[b]["f"])) + ")"

    docs = documents(rows_where(anywhere(("id", "sid"), "=", s)))
    if docs and docs[0]["id"] != s:  # a section's link: the whole document
        docs = documents(rows_where(anywhere(("id",), "=", docs[0]["id"])))
    if len(docs) == 1:
        d = docs[0]
        if lang and lang != d["lang"]:
            k = ref_key(d.get("ref") or d["id"])
            near = [x for x in documents(hudoc(d["body"], [f"{field(d['body'], 'state')}={d['state']}", f"{field(d['body'], 'type')}={quoted(d['type'])}"])[0])
                    if pair_key(x) == pair_key(d) and x["lang"] == lang] if d["state"] and (k or d["body"] == "esc") else []
            if len(near) != 1:
                raise SystemExit(f"No version in {lang} of {s} found in the database. `reports` shows the languages.")
            d = near[0]
        return {**d, "langs": [d["lang"]]}
    key = ref_key(s)
    if not key:
        raise SystemExit(f"No document {ref!r}. Give the reference that the lists print after `doc`, or a number: CPT/Inf (2019) 1, CRI(2026)29, "
                         "GrecoEval5Rep(2019)4, GRETA(2022)07, GREVIO/Inf(2022)30, ACFC/OP/V(2021)7.")
    if key.startswith("CC("):
        raise SystemExit(f"A complaint has several documents: `complaint {s}` lists them.")
    # A number: ask for its forms, then compare here
    y, n = re.search(r"\((\d{4})\)(\d+)", key).groups()
    forms = [s, f"({y}){n}", f"({y}) {n}", f"({y}){int(n):02d}", f"({y}) {int(n):02d}", f"{y}-{n}", f"{y}-{int(n):03d}", f"{y}_{int(n):02d}", f"({y[2:]}) {n}", f"({y}){int(n):03d}"]
    docs = [d for d in documents(rows_where("(" + " OR ".join(anywhere(("ref",), ":", f) for f in forms[:5] + forms[8:]) + ")")
                                 + rows_where("(" + " OR ".join(f"{f}:{quoted(x)}" for f in ("ecriidentifier", "grecodocumentid", "gretacontentstoreid") for x in forms[1:8]) + ")"))
            if ref_key(d.get("ref") or "") == key or ref_key(d["id"]) == key]
    docs = [d for d in paired(docs, lang)]
    if not docs:
        head = re.split(r"\(?" + (y if y in s else y[2:]) + r"\)?", s)[0]
        full = dict.fromkeys(f"{head}({t}){sp}{m}" for t in (y, y[2:]) for sp in ("", " ") for m in (n, f"{int(n):02d}", f"{int(n):03d}"))
        author = [f"CoECorporateAuthorId={BODIES[b]['corp']}" for b, r in OWN.items() if re.match(r, key)]
        found, total = general(author + ["(" + " OR ".join(f"CoEReference:{quoted(f)} OR Title:{quoted(f)}" for f in full) + ")"])
        found = [d for d in found if key in (ref_key(d["ref"]), ref_key(d["title"]))]
        docs = [d for d in found if d["lang"] == (lang or "ENG")] or found
        if not docs and total > MAX_GENERAL:
            raise SystemExit(f"COULD NOT CHECK: {total} papers in the general search resemble {ref!r}, too many to read. List the State's documents with `reports --state ...`.")
    main = [d for d in docs if type_of(d)[1] in ("report", "follow-up")]
    if len(main) == 1 and len(docs) > 1:  # the State's comments can share the report's number
        note("the same number is also used by: " + "; ".join(f"{type_of(d)[0]}, doc \"{doc_ref(d)}\"" for d in docs if d is not main[0]))
        docs = main
    if len(docs) == 1:
        return docs[0]
    if docs:
        raise SystemExit("Several documents have that number. Give the one you mean by its `doc`:\n" + "\n".join(doc_line(d) for d in docs))
    raise SystemExit(f"No document {ref!r} in the eight databases or among these bodies' papers in the general search. That does not mean that it does "
                     "not exist: check the number, or list the State's documents with `reports --state ...`.")


def pdf_url(d: dict) -> str:
    if d.get("general"):
        return f"{FILES}/{d['id']}"
    return f"{site(d['body'])}/app/conversion/pdf/?" + _params(library=d["body"].upper(), id=d["id"])


def fetch(d: dict) -> tuple[Path, str]:
    """(the file, its text). A PDF's text has its pages, divided by form feeds;
    a Word document's has none."""
    base = cache_dir() / "docs" / (d["body"] + "_" + re.sub(r"[^\w()-]+", "_", d["id"])[:100] + "_" + hashlib.sha1(d["id"].encode()).hexdigest()[:6])
    page, pdf, txt = (Path(f"{base}{x}") for x in (".html", ".pdf", ".txt"))
    if not (_fresh(page, 86400 * 7) or _fresh(pdf, 86400 * 7)):
        if d.get("general") or d.get("store") == "PDF":
            data = request(pdf_url(d), timeout=180)
        else:
            data = request(f"{site(d['body'])}/app/conversion/docx/html/body?" + _params(library=d["body"].upper(), id=d["id"]), timeout=180)
            if not re.search(rb"<(?:p|div|li|td)[\s>]", data):  # a few documents have a PDF only
                data = request(pdf_url(d), timeout=180)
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
        if len(text.split()) >= THIN or d.get("general"):
            _write(txt, text.encode("utf-8"))
            return page, text
        # The Word conversion drops text in frames, in short resolutions all of it: the PDF has it
        data = request(pdf_url(d), timeout=180)
        if b"%PDF" not in data[:1024]:
            raise Unreachable(f"The site gave no text for this document. Give the user the link: {url_of(d)}")
        _write(pdf, data)
        page.unlink()
        txt.unlink(missing_ok=True)
    return pdf, pdf_text(pdf, txt)


def pdf_text(pdf: Path, txt: Path) -> str:
    if not (txt.is_file() and txt.stat().st_size):
        _write(txt, pt.extract(pdf).encode("utf-8"))
    return txt.read_bytes().decode("utf-8", "replace")


def open_doc(a: argparse.Namespace, ref: str | None) -> tuple[dict, Path, str]:
    """Fetch and introduce a document (or the user's own PDF)."""
    d: dict = {}
    if a.file:
        path = Path(a.file)
        if not path.is_file():
            raise SystemExit(f"No such file: {path}")
        st = path.stat()
        key = hashlib.sha1(f"{path.resolve()}{st.st_size}{st.st_mtime}".encode()).hexdigest()[:10]
        text = pdf_text(path, cache_dir() / "docs" / f"file-{key}.txt")
        print(f"The user's file: {path}")
    else:
        if not ref:
            raise SystemExit("Give the document, or --file with a PDF.")
        d = resolve(ref, a.lang)
        if d["body"]:
            what, _, whose = type_of(d)
            print(f"{d['title'] or '(no title)'}\n{BODIES[d['body']]['name']} | {what} | {human_ref(d) or 'no number'} | {dates(d)} | {d['lang']}\n"
                  f"URL: {url_of(d)}\nWhose text: {whose}")
            if d.get("general"):
                note("from the general search: what it is and whose it is was read from the title. Check its first page.")
        else:
            print(f"{url_of(d)}\nWhose text: read its first page")
        path, text = fetch(d)
    if "\f" in text:
        if pt.is_scan(text):
            print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images (pdftoppm -r 110 -png), or give the user the link.")
        elif bare := pt.textless_pages(path, text):
            print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))}{' ...' if len(bare) > 30 else ''} (scanned). Their content is "
                  "missing below: look at them as images (pdftoppm -r 110 -png -f N -l N), and never say that the document lacks something before you have.")
    return d, path, text


# Text from Word documents: blocks divided by blank lines, no pages

_NUMBERED = re.compile(r"[\W_]{0,4}(\d{1,4})\.(?=[*\s]|$)")
_OWN_SERIES = 15  # a list inside a paragraph is shorter; from here on it is another series of numbers


def blocks_of(text: str) -> list[str]:
    return [b for b in text.split("\n\n") if b.strip()]


def _bare(b: str) -> str:
    return " ".join(re.sub(r"\*|\s*\[fn [^\]]+\]", "", b).split())


def looks_like_heading(b: str) -> bool:
    """Short, starts as a title does, no full stop. The site's headings have no
    markup that survives in all eight databases, so this goes by form."""
    s = _bare(b)
    if re.search(r"[^\W\d]\W? ?\d{1,3}$", s) and not re.search(r"(?i)\b(?:art\.?|articles?|chapter|part|appendix|annex|section|no\.?|recommendation|theme|protocol|and|&|et|og) ?\d+$", s):
        return False  # a line in the table of contents
    return (2 < len(s) < 160 and "\n" not in b.strip() and " | " not in b and not re.search(r"[.;:,][\"”’')\]]*$|\.{4,}", s) and not s.startswith(("[fn", "•", "- ", "–", "“", "\"", "("))
            and bool(re.match(r"[\W\d]*[^\W\d_]", s)) and (m := re.search(r"[^\W\d_]", s)) is not None and m.group().isupper())


def series(blocks: list[str]) -> list[list[tuple[int, int]]]:
    """Every run of numbered paragraphs, [(index, number)], the longest first.
    Reports number their paragraphs straight through, but numbered headings,
    lists inside a paragraph, recommendations in an appendix and a
    bibliography have numbers too."""
    stop = next((i for i, b in enumerate(blocks) if b.strip() == "FOOTNOTES"), len(blocks))
    left = [(i, int(m.group(1))) for i, b in enumerate(blocks[:stop]) if (m := _NUMBERED.match(b)) and int(m.group(1))]
    # "29. Employment Act 2005" can be a heading, or a paragraph that introduces a quotation: it counts for less.
    # A long text counts for more: paragraphs are longer than a list's items.
    worth = {i: 0.3 if looks_like_heading(blocks[i]) else 1 + min(len(blocks[i].split()), 100) / 200 for i, _ in left}
    out: list[list[tuple[int, int]]] = []
    while len(left) > 2 and len(out) < 8:
        at: dict[int, list[int]] = {}      # number -> positions in `left`
        begins: list[int] = []             # where the run of nearest predecessors began
        length: list[int] = []
        score: list[float] = []
        back: list[int] = []
        for k, (i, n) in enumerate(left):
            near = at.get(n - 1, [])
            begins.append(begins[near[-1]] if near else i)
            length.append(length[near[-1]] + 1 if near else 1)
            best, prev = (worth[i] if n <= 3 else -99.0), -1
            for step in range(1, 6):
                options = at.get(n - step, [])
                last = options[-1] if options else -1
                for o in reversed(options):
                    # `last` stands between and belongs to a series of its own: do not jump over it
                    if o != last and length[last] >= _OWN_SERIES and begins[last] > left[o][0]:
                        continue
                    # Another n stands between: the longer the way past it, the likelier that this one
                    # is of another series (a bibliography). Without one, tables may stand between.
                    passed = any(left[x][0] > left[o][0] for x in at.get(n, [])[-1:])
                    if (s := score[o] + worth[i] - 0.5 * (step - 1) - (max(0, i - left[o][0] - 10) / 10 if passed else 0)) > best:
                        best, prev = s, o
            score.append(best)
            back.append(prev)
            at.setdefault(n, []).append(k)
        k = max(range(len(left)), key=lambda x: score[x])
        if score[k] < 3:
            break
        run = []
        while k >= 0:
            run.append(left[k])
            k = back[k]
        run.reverse()
        used = set(run)
        left = [x for x in left if x not in used]
        out.append(run)
    return out


def paragraphs(blocks: list[str]) -> tuple[dict[int, int], list[list[tuple[int, int]]]]:
    """({number: block} of the document's own paragraphs, other series after or before them)."""
    runs = [r for r in series(blocks) if len(r) >= 5 and sum(not looks_like_heading(blocks[i]) for i, _ in r) * 2 > len(r)]
    if not runs:
        return {}, []

    def size(r: list[tuple[int, int]]) -> int:
        return sum(len(b.split()) for b in blocks[r[0][0]:r[-1][0] + 1])

    # By the words of the numbered blocks themselves: a few scattered numbers can span the whole text
    main = max(runs, key=lambda r: sum(len(blocks[i].split()) for i, _ in r))
    if size(main) * 4 < sum(len(b.split()) for b in blocks if not b.startswith("[fn ")) and len(main) < 12:
        return {}, sorted(runs)
    lo, hi = main[0][0], main[-1][0]
    return {n: i for i, n in main}, [r for r in runs if r is not main and (r[0][0] > hi or r[-1][0] < lo)]


_MAJOR = re.compile(r"(?:PART|CHAPTER|APPENDIX|ANNEX|Part|Chapter|Appendix|Annex|APPENDICE|ANNEXE)\b|(?=[IVX])[IVX]{1,5}\s?[.–-]\s?|Comments from the national authorities")
_MIDDLE = re.compile(r"[A-Z]\s?[.–-]\s?\S")


def place_of(blocks: list[str], i: int, paras: dict[int, int]) -> str:
    """The headings above a block: the part, the section, and the nearest one.
    The part can tell whose view it is ("SUBMISSIONS OF THE PARTIES")."""
    inside = set(paras.values())
    near = middle = major = ""
    for k in range(i - 1 if _NUMBERED.match(blocks[i]) else i, -1, -1):
        if k in inside or not looks_like_heading(blocks[k]):
            continue
        s = _bare(blocks[k])
        letters = re.sub(r"[\W\d_]", "", s)
        near = near or s
        if _MAJOR.match(s) or len(letters) > 5 and letters.isupper():
            major = s
            break
        if not middle and _MIDDLE.match(s):
            middle = s
    head = " > ".join(dict.fromkeys(x for x in (major, middle, near) if x))
    if any(b.strip() == "FOOTNOTES" for b in blocks[:i + 1]):
        head = "FOOTNOTES: see where the note's number stands in the text"
    n = max((n for n, k in paras.items() if k <= i), default=0)
    last = max(paras, default=0)
    where = "" if not n else f"para. {n}" if n < last or i == paras[n] else f"after the last numbered paragraph ({last})"
    return ", ".join(x for x in (f"[under: {head}]" if head else "", where) if x)


UNNUMBERED = "No numbered paragraphs: cite by heading{}, never as \"para.\""


def describe_numbers(blocks: list[str], paras: dict[int, int], others: list[list[tuple[int, int]]]) -> str:
    if not paras and others:
        return ("NO SINGLE SERIES OF PARAGRAPH NUMBERS. Numbered passages, which can be quoted provisions or a part's own paragraphs (cite with the heading): "
                + "; ".join(f"{r[0][1]}-{r[-1][1]} {place_of(blocks, r[0][0], {})} \"{_bare(blocks[r[0][0]])[:60]}\"" for r in others))
    if not paras:
        return UNNUMBERED.format("") + "."
    first, last = min(paras), max(paras)
    gone = [str(n) for n in range(first, last) if n not in paras]
    s = f"Numbered paragraphs: {first}-{last}"
    if gone:
        s += f"\n  not found as paragraphs of their own: {', '.join(gone[:20])} (look at the text around them)"
    for r in others:
        s += (f"\n  ANOTHER SERIES, {r[0][1]}-{r[-1][1]}, {'after' if r[0][0] > paras[last] else 'before'} these: {place_of(blocks, r[0][0], {}) or 'no heading'} "
              f"\"{_bare(blocks[r[0][0]])[:80]}\". Do not cite those numbers as the document's paragraphs.")
    return s


def cmd_get(a: argparse.Namespace) -> None:
    if len(a.doc) < 2:
        return get_one(a, a.doc[0] if a.doc else None)
    failed = []
    for ref in a.doc:
        print(f"\n=== {ref}")
        try:
            get_one(a, ref)
        except SystemExit as e:
            if str(e).startswith("BLOCKED"):
                raise
            print(e)
            failed.append(ref)
    if failed:
        print()
        note(f"NOT READ: {', '.join(failed)}. Say so to the user.")


def get_one(a: argparse.Namespace, ref: str | None) -> None:
    d, path, text = open_doc(a, ref)
    out = path.with_suffix(".txt") if not a.file else cache_dir() / "docs" / (path.stem + ".txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    pages = f"{text.count(chr(12))} pages, " if "\f" in text else ""
    print(f"File: {path}\nText: {out}  ({pages}{len(text.split())} words)")
    if "\f" in text:
        if not pt.is_scan(text):
            print(pt.numbering(text) if len(pt.paragraphs(text)) >= 5 else UNNUMBERED.format(" and page (`page`)") + ".")
        return
    if d:
        print(f"PDF:  {pdf_url(d)}")
    blocks = blocks_of(text)
    paras, others = paragraphs(blocks)
    print(describe_numbers(blocks, paras, others))
    if len(text.split()) <= SHORT:
        print("\n" + text.strip())
    else:
        print("NOT PRINTED, because it is long: use `outline`, `para` or `grep`, or read the .txt.")


def cmd_outline(a: argparse.Namespace) -> None:
    d, _, text = open_doc(a, a.doc)
    print()
    if "\f" in text:
        paras = pt.paragraphs(text)
        heads = pt.headings(text, 0, len(text), paras)
        for at, h in heads[:a.limit or 120]:
            print(f"  PDF page {text.count(chr(12), 0, at) + 1}: {h}")
        left = len(heads) - (a.limit or 120)
    else:
        blocks = blocks_of(text)
        paras, _ = paragraphs(blocks)
        inside, start = set(paras.values()), min(paras.values(), default=0)
        stop = next((i for i, b in enumerate(blocks) if b.strip() == "FOOTNOTES"), len(blocks))
        lines = []
        for i, b in enumerate(blocks[:stop]):
            if i in inside or not looks_like_heading(b) or i < start - 3:  # before that: the cover and the contents
                continue
            n = min((n for n, k in paras.items() if k > i), default=0)
            lines.append((f"  from para. {n}: " if n else "  ") + _bare(b))
        for x in lines[:a.limit or 120]:
            print(x)
        left = len(lines) - (a.limit or 120)
        print("[The headings are recognised by their form: one can be missing.]")
    if left > 0:
        print(f"  ... {left} more headings: --limit {left + (a.limit or 120)}")


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para DOC 5` or, with --file, `para 5`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the document (in quotes) and the numbers; with --file, the numbers only.")


def cmd_para(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    _, _, text = open_doc(a, ref)
    if "\f" in text:
        if len(pt.paragraphs(text)) < 5:
            raise SystemExit(UNNUMBERED.format(" and page (`page`)") + ".")
        for i, (lo, hi) in enumerate(wanted):
            print("\n" + pt.para_text(text, lo, hi, part=a.part, note=not i))
        return
    blocks = blocks_of(text)
    paras, others = paragraphs(blocks)
    if not paras:
        raise SystemExit(UNNUMBERED.format("") + ". `grep` finds a passage.")
    order, last = sorted(paras), max(paras)
    for lo, hi in wanted:
        if hi > last:
            print(f"\nThe last numbered paragraph is {last}" + (f"; there is no para. {lo}." if lo > last else "."))
        for n in range(max(lo, 1), min(hi, last) + 1):
            if n not in paras:
                before = max((x for x in order if x < n), default=0)
                print(f"\n[para. {n}] NOT FOUND as a paragraph of its own: its text may stand at the end of para. {before}. Read around it in the .txt.")
                continue
            after = next((x for x in order if x > n), 0)
            end = paras[after] if after else next((i for i in range(paras[n] + 1, len(blocks)) if looks_like_heading(blocks[i]) or blocks[i].strip() == "FOOTNOTES"), len(blocks))
            body = blocks[paras[n]:end]
            while len(body) > 1 and looks_like_heading(body[-1]) and after:
                body.pop()  # the headings of what comes next
            head = place_of(blocks, paras[n], {})
            print(f"\n[para. {n}]" + (f" {head}" if head else "") + "\n" + "\n\n".join(body[:40]))
            if len(body) > 40:
                print(f"[{len(body) - 40} more blocks follow: read them in the .txt]")
            for r in others:
                if at := next((i for i, m in r if m == n), None):
                    note(f"another series of numbers has a {n} too, {place_of(blocks, at, {}) or 'without a heading'}: \"{_bare(blocks[at])[:90]}\"")
    if notes := dict.fromkeys(m for lo, hi in wanted for n in range(lo, hi + 1) if n in paras for m in re.findall(r"\[fn ([^\]]+)\]", "\n".join(
            blocks[paras[n]:next((paras[x] for x in order if x > n), paras[n] + 1)]))):
        print("\nFootnotes:")
        for m in notes:
            for b in blocks[paras[last]:]:
                if b.startswith(f"[fn {m}] "):
                    print("  " + b)


def cmd_page(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    d, _, text = open_doc(a, ref)
    if "\f" not in text:
        raise SystemExit("This document is read as a Word file, without pages: use `para` or `grep`. For its page numbers, download the site's PDF and "
                         f"use --file: {pdf_url(d)}")
    pages, printed = text.split("\f"), pt.printed_pages(text)
    for lo, hi in wanted:
        for n in range(max(lo, 1), min(hi, lo + 19) + 1):
            if n > len(pages) - 1:
                print(f"\nThe PDF has {len(pages) - 1} pages.")
                break
            p = pt.page_name(text, sum(len(x) + 1 for x in pages[:n - 1]), printed)
            print(f"\n[PDF page {n}{f', printed page {p}' if p else ''}]\n{pages[n - 1].strip()}")
        if hi > lo + 19 and len(pages) - 1 > lo + 19:
            print(f"\n[STOPPED at PDF page {lo + 19}, at most 20 at a time: go on with {lo + 20}-{min(hi, len(pages) - 1)}]")


def cmd_grep(a: argparse.Namespace) -> None:
    phrase = " ".join(a.target if a.file else a.target[1:])
    if not norm(phrase):
        raise SystemExit("Give the document (in quotes) and the phrase; with --file, the phrase only.")
    refs = [None] if a.file else [x.strip() for x in a.target[0].split(",") if x.strip()]
    limit, hits, failed = a.limit or (10 if len(refs) == 1 else 4), 0, []
    for ref in refs:
        if len(refs) > 1:
            print(f"\n=== {ref}")
        try:
            hits += grep_one(a, ref, phrase, limit)
        except SystemExit as e:
            if len(refs) == 1 or str(e).startswith("BLOCKED"):
                raise
            print(e)
            failed.append(str(ref))
    print()
    if failed:
        note(f"NOT SEARCHED: {', '.join(failed)}. Say so to the user.")
    if not hits:
        note("only this form of the words was looked for: try another form, or one word of it.")


def grep_one(a: argparse.Namespace, ref: str | None, phrase: str, limit: int) -> int:
    _, _, text = open_doc(a, ref)
    if "\f" in text:
        if pt.is_scan(text):
            raise SystemExit("A scan without text cannot be searched.")
        n, found = pt.excerpts(text, phrase, 10 ** 6, heads=True)
    else:
        blocks, pat = blocks_of(text), re.compile(r"(?<!\w)" + re.escape(norm(phrase)))
        paras, _ = paragraphs(blocks)
        n, found = 0, []
        for i, b in enumerate(blocks):
            if k := len(pat.findall(norm(re.sub(r"\*", "", b)))):
                n += k
                found.append(f"{place_of(blocks, i, paras)}\n    {b}".strip())
    print(f"\n{pt.times(n)} of {phrase!r} in this document"
          + (f"; the first {limit} of {len(found)} passages (--limit {len(found)} shows all):" if len(found) > limit else ":" if found else "."))
    for x in found[:limit]:
        print(f"  - {x}")
    return n


def cmd_bodies(a: argparse.Namespace) -> None:
    for b, v in BODIES.items():
        try:
            s = staleness(b)
        except Unreachable as e:
            s = f"COULD NOT CHECK: {str(e).splitlines()[0]}"
        print(f"{b:7} {v['full']}\n        {s}\n        --type: " + ", ".join(sorted({k for (x, _), (_, k, _) in TYPES.items() if x == b})))


def cmd_cache(a: argparse.Namespace) -> None:
    docs = [p for p in (cache_dir() / "docs").glob("*") if p.suffix in (".pdf", ".html")]
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; answers of "
          f"the sites are kept {QUERY_TTL // 3600} hours (--refresh asks again)")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ask the sites again instead of using the cache")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], parents=[common])
    ap.add_argument("--version", action="version", version=USER_AGENT.split(" ")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_, parents=[common])
        p.set_defaults(fn=fn)
        return p

    for name, fn, help_ in (("reports", cmd_reports, "a State's or a body's documents, newest first"), ("search", cmd_search, "full-text search")):
        p = add(name, fn, help_)
        if name == "search":
            p.add_argument("words", nargs="+", help="words or quoted phrases; all must be there")
        p.add_argument("--body", action="append", help=", ".join(BODIES) + "; several with commas; default all")
        p.add_argument("--state", default="")
        p.add_argument("--type", choices=KINDS)
        p.add_argument("--round", default="", help="evaluation round or monitoring cycle (5; B for GREVIO's baseline)")
        p.add_argument("--since", default="", help="2024 or 2024-06-30")
        p.add_argument("--until", default="")
        p.add_argument("--lang", type=language, default="")
        p.add_argument("--limit", type=int, default=0)
        p.add_argument("--all", action="store_true", help="also minor papers found only in the general search")

    p = add("complaint", cmd_complaint, "a collective complaint under the European Social Charter: all its documents")
    p.add_argument("complaint", nargs="+", help="number (198/2021) or words from the title")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)

    p = add("conclusions", cmd_conclusions, "conclusions on States' reports under the European Social Charter")
    p.add_argument("--state", default="")
    p.add_argument("--article", default="", help="7, 7-1 or 7§1")
    p.add_argument("--cycle", default="", help="2023, XXII-4")
    p.add_argument("--result", choices=["c", "nc", "d"], help="conformity, non-conformity, deferred")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)

    p = add("get", cmd_get, "download a document and its text")
    p.add_argument("doc", nargs="*")
    p.add_argument("--file")
    p.add_argument("--lang", type=language, default="")
    p = add("outline", cmd_outline, "a document's headings with paragraph numbers")
    p.add_argument("doc", nargs="?")
    p.add_argument("--file")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)
    for name, fn, help_ in (("para", cmd_para, "numbered paragraphs"), ("page", cmd_page, "pages of a PDF"), ("grep", cmd_grep, "passages with a phrase")):
        p = add(name, fn, help_)
        p.add_argument("target", nargs="+")
        p.add_argument("--file")
        p.add_argument("--lang", type=language, default="")
        if name == "para":
            p.add_argument("--part", type=int, default=0)
        if name == "grep":
            p.add_argument("--limit", type=int, default=0)
    add("bodies", cmd_bodies, "the eight bodies, their document types, and how current their databases are")
    add("cache", cmd_cache, "where the downloaded files are")
    ap.commands = sub.choices
    return ap


def main(argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap, argv = build_parser(), sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ap.commands:  # options may stand anywhere, also between the words
        a = ap.commands[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = ap.parse_args(argv)
    REFRESH = a.refresh
    a.fn(a)
    return 0


if __name__ == "__main__":
    try:
        code = main()
        sys.stdout.flush()
    except BrokenPipeError:  # `| head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = 0
    sys.exit(code)
