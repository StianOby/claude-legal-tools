#!/usr/bin/env python3
"""hudoc_exec.py - the execution of judgments of the European Court of Human
Rights, read live from HUDOC-EXEC (hudoc.exec.coe.int). Stdlib only; PDF text
comes from `pdftotext` (poppler) or else `pypdf`. How the site behaves:
docs/hudoc-exec.md in the repo.

How to query the site was learned from echr-py by Niccolo Ridi (MIT,
https://github.com/niccoloridi/echr-py); no code is taken from it.

Cache layout (under the resolved cache dir):

  queries/<hash>.json          answers of the search (QUERY_TTL)
  codes.json                   the site's own code lists (CODES_TTL)
  docs/<id>.html|.pdf|.txt     documents and their text
"""
from __future__ import annotations

import argparse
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
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from coe_html import html_to_text  # noqa: E402
from pdf_text import norm  # noqa: E402

SITE = "https://hudoc.exec.coe.int"
USER_AGENT = "hudoc-exec-skill/0.1.5 (+https://github.com/StianOby/claude-legal-tools)"
RANKING = "44444444-b0a6-44c9-bb6b-5886b928f985"
# What the site itself searches: its own records, and the Committee's
# resolutions, which are kept in HUDOC
EVERYTHING = ("((contentsitename:EXEC) OR (contentsitename:ECHR AND (execdocumenttype:EXECUTION OR execdocumenttype:MERITS)))")
QUERY_TTL = 6 * 3600
CODES_TTL = 30 * 86400
GAP = 0.3             # seconds between requests
PAGE = 500            # rows asked for at a time
MAX_ROWS = 3000       # rows read for one question
MAX_THEME = 10000     # ... with --theme, which is sorted out here
MOST_CLOSED = 100     # closed cases in a group whose resolutions are looked up
LATE = 30             # days between a document and its database date worth telling
WORDS_PER_NUMBER = 400  # more than this between two numbers: not paragraphs
SHORT = 1500          # words; a case record or decision up to this is printed whole

FIELDS = ("execidentifier,execdocumentreference,execresolutionnumber,exectitle,execappno,execstate,execlanguage,"
          "execdocumenttypecollection,execpublisheddate,execcontentstoreid,execcontentstoretype,execcmmeetingnumber,"
          "execsupervision,execisclosed,exectype,execgroup,execmastergroupid,execprecedentcases,execshortdesc,"
          "execthemedomain,execclassindicator,execshortstatusexecution,execapstatus,execpaymentstatus,"
          "execfinaljudgmentdate,execjudgmentdate,execitemidfromechr,execviolationsfromechr,contentsitename")

# --type for `docs`: the site's collections
TYPES = {"plan": "acp", "report": "acr", "communication": "obs", "applicant": "apo", "government": "gvo", "ngo": "ngo",
         "nhri": "nhri", "igo": "igo", "unhcr": "nto", "decision": "CMDEC", "notes": "CMNOT", "memorandum": "HEXEC",
         "information": "CMINF", "resolution": "res"}
# Sent in by others, mostly in one language only. The rest is in English and French.
ONE_LANGUAGE = ("acp", "acr", "obs")
SUPERVISION = {"enhanced": "ENHA", "standard": "STAND", "new": "NEW"}
CASE_TYPES = {"leading": ("L",), "repetitive": ("R",), "friendly-settlement": ("FS", "FSU")}  # FSU: with undertakings

# (what it is, whose text it is), the most precise collection first
KINDS = [
    ("CEC", "Case record", "the Secretariat's summary"),
    ("CMDEC", "Decision", "THE COMMITTEE OF MINISTERS"),
    ("res", "Resolution", "THE COMMITTEE OF MINISTERS"),
    ("CMNOT", "Notes on the Agenda", "the Secretariat, not the Committee"),
    ("HEXEC", "Memorandum", "the Secretariat, not the Committee"),
    ("CMINF", "Information document", "read its first page for the author"),
    ("acp", "Action plan", "THE STATE'S VIEW"),
    ("acr", "Action report", "THE STATE'S VIEW"),
    ("gvo", "Government communication", "THE GOVERNMENT'S VIEW"),
    ("apo", "Applicant's communication", "THE APPLICANT'S VIEW"),
    ("ngo", "NGO communication", "THE NGO'S VIEW"),
    ("nhri", "NHRI communication", "THE NHRI'S VIEW"),
    ("igo", "IGO communication", "THE ORGANISATION'S VIEW"),
    ("nto", "UNHCR communication", "UNHCR'S VIEW"),
    ("eo", "Communication from the Court", "THE COURT'S REGISTRY OR THE COURT: check the document"),
    ("obs", "Communication", "THE SENDER'S VIEW"),
]
STATES = {"NO": "NOR", "NORGE": "NOR", "IS": "ISL", "SE": "SWE", "SVERIGE": "SWE", "DK": "DNK", "DANMARK": "DNK", "FI": "FIN",
          "UK": "GBR", "GB": "GBR", "DE": "DEU", "FR": "FRA", "IT": "ITA", "ES": "ESP", "PL": "POL", "NL": "NLD", "TR": "TUR",
          "TURKEY": "TUR", "TURKIYE": "TUR", "RU": "RUS", "UA": "UKR", "CH": "CHE", "LI": "LIE", "RO": "ROU", "ROM": "ROU",
          "GR": "GRC", "BE": "BEL", "AT": "AUT", "HU": "HUN", "BG": "BGR", "MOLDOVA": "MDA", "CZECHIA": "CZE",
          "RUSSIAN FEDERATION": "RUS", "MACEDONIA": "MKD"}


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("HUDOC_EXEC_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "hudoc-exec"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "hudoc-exec"
    else:
        p = Path.home() / ".cache" / "hudoc-exec"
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


_last = 0.0
REFRESH = False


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
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nThis is the site's protection against automated requests, not a "
                                 "missing document. Try once more in a few minutes; do not look for a way around it. If it is still "
                                 "blocked, tell the user and give the link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == tries:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == tries:
                raise SystemExit(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


CHANGED = "The site did not answer in its usual form: it may have changed. Tell the user that the skill may need an update."


def query(clause: str, sort: str = "", most: int = MAX_ROWS) -> tuple[list[dict], int]:
    """(rows, how many the site has)."""
    out: list[dict] = []
    total = 0
    while True:
        want = min(PAGE, most - len(out))
        url = f"{SITE}/app/query/results?" + urllib.parse.urlencode(
            {"query": f"{EVERYTHING} AND {clause}", "select": FIELDS, "sort": sort, "start": len(out), "length": want,
             "rankingModelId": RANKING}, quote_via=urllib.parse.quote)
        f = cache_dir() / "queries" / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")
        raw = f.read_bytes() if _fresh(f, QUERY_TTL) else request(url)
        try:
            data = json.loads(raw)
            total, got = int(data["resultcount"]), [r["columns"] for r in data["results"]]
        except (ValueError, KeyError, TypeError):
            raise SystemExit(CHANGED)
        if total < 0:
            raise SystemExit(f"The site could not read the query: {clause}")
        if not _fresh(f, QUERY_TTL):
            _write(f, raw)
        out += got
        if not got or len(out) >= min(total, most):
            return out, total


_CODES: dict[str, dict[str, str]] = {}  # read once in a run, also with --refresh


def codes(name: str) -> dict[str, str]:
    """{code: label} of one of the site's own lists."""
    if not _CODES:
        _CODES.update(_all_codes())
    return _CODES.get(name, {})


def _all_codes() -> dict[str, dict[str, str]]:
    f = cache_dir() / "codes.json"
    if _fresh(f, CODES_TTL):
        lists = json.loads(f.read_text(encoding="utf-8"))
    else:
        raw = request(f"{SITE}/app/odata/resources?" + urllib.parse.urlencode(
            {"endpoint": "Taxonomy", "select": "Title,TermName,TermValue,ItemOrder",
             "filter": "Site[_global,_globaleng,exec,execmain,execeng]", "order": "siteDesc"}, quote_via=urllib.parse.quote))
        lists = {}
        try:
            for r in json.loads(raw):
                lists.setdefault(r["Title"], {})[str(r["TermValue"])] = " ".join(str(r["TermName"]).split())
        except (ValueError, KeyError, TypeError):
            raise SystemExit(CHANGED)
        _write(f, json.dumps(lists, ensure_ascii=False).encode("utf-8"))
    return lists


# ---------------------------------------------------------------------------
# Rows


def val(r: dict, k: str) -> str:
    return " ".join(str(r.get(k) or "").split())


def listed(r: dict, k: str) -> list[str]:
    return [x.strip() for x in val(r, k).split(";") if x.strip()]


def day(r: dict, k: str = "execpublisheddate") -> str:
    d = val(r, k)[:10]
    return d if re.fullmatch(r"\d{4}-\d\d-\d\d", d) and d > "0001-01-01" else "undated"


MONTHS = {m: i % 12 + 1 for i, m in enumerate(
    "january february march april may june july august september october november december "
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split())}
_MEETING = re.compile(r"(?i)\b\d{1,2}\s*[-–]\s*(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(\d{4})")


def own_date(r: dict) -> str:
    """The date the document itself bears, as far as the title tells, else "".
    The database's date is often some days off, and at times months."""
    title, k, db = val(r, "exectitle"), kind(r)[0], day(r)
    d = None
    if k in ("CMDEC", "CMNOT"):  # both bear the date of the meeting's last day
        if m := _MEETING.search(title):
            d = (int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    elif k not in ("CEC", "res", "HEXEC", "CMINF"):  # the first one: a reply also gives the date of what it answers
        if m := re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b", title):
            d = (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    try:
        own = date(*d).isoformat() if d else ""
    except ValueError:
        return ""
    # later than its publication: a slip in the title (a meeting may end after it)
    return "" if own > db != "undated" and k not in ("CMDEC", "CMNOT") else own


_WRITTEN = re.compile(r"(?i)\b(\d{1,2})(?:er)?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})")


def written_date(text: str) -> str:
    """The first date in a Word document's heading."""
    m = _WRITTEN.search(text[:900])
    return f"{m.group(3)}-{MONTHS[m.group(2).lower()]:02}-{int(m.group(1)):02}" if m else ""


def dated(r: dict) -> str:
    """The date to show, marked where it is only the database's."""
    own, db = own_date(r), day(r)
    if kind(r)[0] == "CEC":
        return f"{db} (database date; the text can be newer)"
    if not own:
        return db if kind(r)[0] == "res" or db == "undated" else f"{db} (database date)"
    late = db != "undated" and abs((date.fromisoformat(db) - date.fromisoformat(own)).days) > LATE
    return own + (f" (in the database: {db})" if late else "")


INTERIM = re.compile(r"(?i)\s*\((?:interim resolution|r[eé]solution int[eé]rimaire)\)\s*")


# The site files a government's reply under the sender it answers (NGO, NHRI …),
# alone or in one PDF with the communication. Only the title tells.
SENT_IN = ("apo", "ngo", "nhri", "igo", "nto", "obs", "gvo")
NOT_THE_STATE = r"(?!\s*(?:the\s+|an?\s+)?(?:applicant|ngo|ong|nhri|association|director|department|secretariat|court))"
REPLY = re.compile(r"(?i)\b(?:reply|replies|response)\s+(?:from|by|of)\b" + NOT_THE_STATE +
                   r"|\br[ée]ponse\s+(?:des\s+autorit[ée]s|du\s+gouvernement)"
                   r"|\bin\s+reply\s+to\b(?!\s+(?:the\s+)?(?:[\w-]+\s+)?(?:authorities|government))")
SENDER = re.compile(r"(?i)\bcommunications?\s+(?:from|by|of|d['’e]|des|du)(?!\s*(?:the\s+)?(?:[\w-]+\s+){0,2}(?:authorit|autorit|government|gouvernement))")
REPLY_TITLES = ("reply from", "reply by", "response from", "réponse des autorités", "réponse du gouvernement")


def with_reply(r: dict, k: tuple[str, str, str]) -> tuple[str, str, str]:
    """`k`, corrected where the title says that the government answers."""
    title = val(r, "exectitle")
    reply, sender = REPLY.search(title), SENDER.search(title)
    if k[0] not in SENT_IN or not reply:
        return k
    # "Communication from Turkey … in reply to the applicant's communication"
    if sender and sender.start() < reply.start() and not reply.group(0).lower().startswith("in"):
        what, whose = ("Communication", "THE SENDER'S VIEW") if k[0] == "gvo" else k[1:]
        return (k[0], what + " and the government's reply", whose + " AND THE GOVERNMENT'S REPLY, in one document: check whose page it is")
    return (k[0], "Government's reply", "THE GOVERNMENT'S VIEW (the communication it answers may be in the same document: check whose page it is)")


def kind(r: dict) -> tuple[str, str, str]:
    have = listed(r, "execdocumenttypecollection")
    k = next((k for k in KINDS if k[0] in have), ("", "Document", "author not given: read the document"))
    if k[0] == "res" and INTERIM.search(val(r, "execresolutionnumber")):
        return (k[0], "INTERIM resolution (does not close the case)", k[2])
    return with_reply(r, k)


def ref_of(r: dict) -> str:
    """The reference as the Council of Europe writes it, which also finds the document."""
    if kind(r)[0] in ("CEC", "HEXEC"):
        return val(r, "execidentifier")
    if kind(r)[0] == "res":
        return INTERIM.sub("", val(r, "execresolutionnumber")).strip("; ") or val(r, "execidentifier")
    return val(r, "execdocumentreference") or val(r, "execidentifier")


def url_of(r: dict) -> str:
    return f"{SITE}/eng?i=" + urllib.parse.quote(val(r, "execidentifier"), safe="()/-_")


def pair_key(r: dict) -> str:
    """The same for the English and the French version of a document."""
    k = kind(r)[0]
    if k == "CEC":
        # one judgment against two States has a record for each (Shamayev)
        return f"CEC {val(r, 'execappno')} {val(r, 'execstate')}"
    if k == "HEXEC":
        return re.sub(r"(?i)-(?!ADD).*", "", re.sub(r"(?i)(-ADD)\w*", r"\1", val(r, "execidentifier")))
    return f"{k} {ref_of(r)}" if ref_of(r) != val(r, "execidentifier") else re.sub(r"[EF]$", "", val(r, "execidentifier"))


def one_language(rows: list[dict], lang: str = "ENG") -> list[dict]:
    """Each document once, in the language wanted if it exists in it."""
    best: dict[str, dict] = {}
    for r in rows:
        k = pair_key(r)
        if k not in best:
            best[k] = r
        elif lang in listed(r, "execlanguage") and lang not in listed(best[k], "execlanguage"):
            best[k] = r
    return list(best.values())


def leads(r: dict) -> list[tuple[str, str]]:
    """The leading cases a repetitive case follows: (application number, name)."""
    try:
        return [(c["appno"], " ".join(c.get("casename", "").split())) for c in json.loads(r.get("execprecedentcases") or "{}").get("cases", [])
                if c.get("appno")]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


def quoted(s: str) -> str:
    return '"' + " ".join(s.replace("\\", " ").replace('"', " ").split()) + '"'


def is_(field: str, *values: str) -> str:
    # `=` compares whole values; `:` would also find 1/10 inside 47821/10
    return "(" + " OR ".join(f"{field}={quoted(v)}" for v in values) + ")"


def collection(*values: str) -> str:
    return is_("execdocumenttypecollection", *values)


APPNO = re.compile(r"\d{1,6}/\d{2}")


def state_code(s: str) -> str:
    if not s:
        return ""
    table = codes("Country Codes")
    s = re.sub(r"(?i)^the\s+", "", s.strip())
    k = norm(s).upper()
    if k in table:
        return k
    if k in STATES:
        return STATES[k]
    hit = [c for c, name in table.items() if norm(name) == norm(s)] or [c for c, name in table.items() if norm(s) in norm(name)]
    if len(hit) != 1:
        raise SystemExit(f"Which State is {s!r}? Give its name in English or its three-letter code (`codes states`).")
    return hit[0]


def themes(r: dict) -> set[str]:
    return set(listed(r, "execthemedomain"))


def by_theme(clause: str, codes_: list[str], sort: str, limit: int) -> tuple[list[dict], int]:
    """query() for a theme. The site keeps "39; 76" as one value, so `=` misses
    every record with more than one theme, and `:` finds 5 in 45: ask with `:`
    and compare here."""
    rows, total = query(clause + " AND (" + " OR ".join(f"execthemedomain:{quoted(c)}" for c in codes_) + ")", sort, MAX_THEME)
    if total > len(rows):
        note(f"INCOMPLETE: only {len(rows)} of {total} candidates were read. Add a filter, such as --state or --since.")
    rows = [r for r in rows if themes(r) & set(codes_)]
    return rows[:limit], len(rows)


def theme_codes(s: str) -> list[str]:
    hit = [c for c, name in codes("ThemeDomain").items() if norm(s) in norm(name)]
    if not hit:
        raise SystemExit(f"No theme contains {s!r}. `codes themes` lists them.")
    return hit


def period(field: str, since: str, until: str) -> list[str]:
    out = []
    for v, op, rest in ((since, ">=", "-01-01"), (until, "<=", "-12-31")):
        if v:
            if not re.fullmatch(r"\d{4}(-\d\d-\d\d)?", v):
                raise SystemExit("Give a date as 2025 or 2025-06-30.")
            out.append(f'({field}{op}"{v if len(v) > 4 else v + rest}T{"00:00:00" if op == ">=" else "23:59:59"}.0Z")')
    return out


# ---------------------------------------------------------------------------
# `case`


def parties(name: str) -> set[tuple[str, ...]]:
    """"K.O. AND V.M." -> {("k", "o"), ("v", "m")}"""
    return {t for p in re.split(r"(?i)\b(?:and|et|others?|autres?)\b|,", name) if (t := tuple(re.findall(r"[^\W_]+", norm(p))))}


def applicants(title: str) -> str:
    title = re.sub(r"(?i)^(?:case of|affaire)\s+", "", title)
    return re.split(r"\s+(?:[vc]\.|AGAINST|against|CONTRE|contre)\s+", title)[0]


def same_words(name: str, toks: list[str], title: str) -> bool:
    """The site finds a single letter inside any word: compare initials here."""
    have = parties(applicants(title))
    if all(len(t) == 1 for t in toks):
        return parties(name) <= have
    words = {w for p in have for w in p}
    return all(len(t) > 2 or norm(t) in words for t in toks)


def in_language(rows: list[dict], lang: str) -> list[dict]:
    """Case records in the language wanted, also when only the other one's title fitted."""
    rows = one_language(rows, lang)
    other = [a for r in rows if lang not in listed(r, "execlanguage") for a in listed(r, "execappno")[:1]]
    for i in range(0, len(other), 25):
        rows = one_language(rows + query(f"{collection('CEC')} AND {is_('execlanguage', lang)} AND {is_('execappno', *other[i:i + 25])}")[0], lang)
    return rows


def split_name(s: str) -> tuple[str, str]:
    m = re.fullmatch(r"(?i)(.*\S)\s+(?:v|c|vs|contre|against|mot)\.?\s+(.*)", s)
    return (m.group(1), m.group(2)) if m else (s, "")


def find_case(words: str, lang: str, what: str = "CEC") -> list[dict]:
    """The case records for an application number, a record's number, or a name."""
    s, keep = " ".join(words.split()), None
    if m := APPNO.search(s):
        clause = is_("execappno", m.group(0))
    elif re.fullmatch(r"004-\d+", s):
        clause = is_("execidentifier", s)
    elif re.fullmatch(r"00[12]-\d+", s):
        clause = is_("execitemidfromechr", s)
    else:
        name, state = split_name(s)
        toks = [t for t in re.findall(r"[^\W_]+", name) if t.lower() not in ("and", "et", "others", "autres", "other", "group", "groupe", "case", "of", "the")]
        if not toks:
            raise SystemExit("Give an application number (37283/13) or the case's name.")
        clause = "(" + " AND ".join(f"exectitle:{quoted(t)}" for t in toks) + ")"
        if state:
            hit = [c for c, n in codes("Country Codes").items() if norm(re.sub(r"(?i)^the\s+", "", state)) == norm(n)]
            if hit:
                clause += " AND " + is_("execstate", hit[0])

        def keep(r):
            return same_words(name, toks, val(r, "exectitle"))
    rows, _ = query(f"{collection(what)} AND {clause}")
    rows = [r for r in rows if keep(r)] if keep else rows
    return in_language(rows, lang) if what == "CEC" else one_language(rows, lang)


def status_line(r: dict) -> str:
    sup = val(r, "execsupervision")
    label = codes("Supervision").get(sup, sup)
    if val(r, "execisclosed") == "True":
        return "CLOSED"
    if sup == "NONE" or val(r, "execisclosed") == "None":
        return "DISCONTINUED"
    return f"PENDING, {label.lower()}" if label else "PENDING"


def case_lines(r: dict) -> str:
    types = ", ".join(codes("Type").get(x, x) for x in listed(r, "exectype"))
    out = (f"  {val(r, 'exectitle')} | {', '.join(listed(r, 'execappno'))} | {status_line(r)}" + (f" | {types}" if types else "")
           + f"\n    judgment final {day(r, 'execfinaljudgmentdate')} | record {val(r, 'execidentifier')}")
    if val(r, "execshortdesc"):
        out += f"\n    {val(r, 'execshortdesc')}"
    if ld := leads(r):
        out += "\n    follows the leading case " + "; ".join(f"{n} ({a})" for a, n in ld)
    return out


def doc_line(r: dict, own: list[str] | None = None) -> str:
    _, what, whose = kind(r)
    lang = "" if "ENG" in listed(r, "execlanguage") else " | in " + codes("Language Codes").get(val(r, "execlanguage"), val(r, "execlanguage") or "?")
    where = ""
    if own is not None and not set(own) & set(listed(r, "execappno")):
        where = f" | filed under {', '.join(listed(r, 'execappno')[:3])}"
    return (f"  {dated(r)} | {what} | {whose}{lang}{where}\n    {val(r, 'exectitle')}\n    doc {ref_of(r)}"
            + (f" | text with the hudoc skill: {val(r, 'execidentifier')}" if kind(r)[0] == "res" else ""))


def show_docs(rows: list[dict], limit: int, own: list[str] | None = None) -> None:
    for r in rows[:limit]:
        print(doc_line(r, own))


def members(r: dict) -> list[dict]:
    """The other cases in the group, whether r is its leading case or not."""
    either = [is_("execprecedentappnos", *(listed(r, "execappno") + [a for a, _ in leads(r)]))]
    if g := val(r, "execmastergroupid"):
        either.append(is_("execmastergroupid", g))
    rows, _ = query(f"{collection('CEC')} AND {is_('execlanguage', 'ENG')} AND ({' OR '.join(either)})")
    return [x for x in rows if val(x, "execappno") != val(r, "execappno")]


def meetings(r: dict) -> list[str]:
    """The Committee's meetings a case has been listed for, oldest first, with their first day."""
    table = codes("CMMeetingNumber")
    out = []
    for n in sorted({n for n in listed(r, "execcmmeetingnumber") if n.isdigit() and int(n)}, key=int):
        m = re.search(r"(\d\d)/(\d\d)/(\d{4})", table.get(n, ""))
        out.append(f"{n} ({m.group(3)}-{m.group(2)}-{m.group(1)})" if m else n)
    return out


def endings(cases_: list[dict], lang: str) -> dict[str, list[dict]]:
    """{application number: the final resolutions listed under it}"""
    out: dict[str, list[dict]] = {a: [] for r in cases_ for a in listed(r, "execappno")}
    nos = list(out)
    for i in range(0, len(nos), 25):
        for x in one_language(query(f"{collection('res')} AND {is_('execappno', *nos[i:i + 25])}")[0], lang):
            if not kind(x)[1].startswith("INTERIM"):
                for a in set(listed(x, "execappno")) & set(out):
                    if x not in out[a]:
                        out[a].append(x)
    return out


def show_closed(closed: list[dict], lang: str) -> None:
    """Which resolution closed which of the group's cases, and which have none."""
    if len(closed) > MOST_CLOSED:
        note(f"{len(closed)} cases in the group are closed: too many to look up their resolutions here. `case <number>` tells for one.")
        return
    by, without = {}, []
    ends = endings(closed, lang)
    for x in closed:
        found = {ref_of(e): e for a in listed(x, "execappno") for e in ends[a]}
        name = f"{val(x, 'exectitle')} ({val(x, 'execappno')})"
        for k, e in found.items():
            by.setdefault((day(e), k), []).append(name)
        if not found:
            without.append(name + (f", last listed for meeting {m[-1]}" if (m := meetings(x)) else ""))
    for (d, k), names in sorted(by.items()):
        print(f"  closed by {k} ({d}): {'; '.join(names[:8])}" + (f" and {len(names) - 8} more" if len(names) > 8 else ""))
    for x in without:
        print(f"  CLOSED, BUT NO CLOSING RESOLUTION LISTED: {x}. Tell the user.")


def file_of(appnos: list[str]) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(appnos), 25):
        rows, _ = query(f"{is_('execappno', *appnos[i:i + 25])} AND "
                        f"{collection('acp', 'acr', 'obs', 'CMDEC', 'CMNOT', 'HEXEC', 'CMINF', 'res')}")
        out += rows
    return out


def cmd_case(a: argparse.Namespace) -> None:
    lang = a.lang or "ENG"
    found = find_case(" ".join(a.case), lang)
    if not found:
        print("No case record found.")
        words = " ".join(a.case)
        res = [] if re.fullmatch(r"\s*00\d-\d+\s*", words) else find_case(words, lang, "res")
        if res:
            print("But the Committee has adopted:\n")
            show_docs(res, a.limit or 10)
            print()
            note("some old cases have a resolution but no case record. The resolution tells whether the case was closed.")
            return
        note("HUDOC-EXEC holds cases where the Court found a violation or a friendly settlement was made; a case without either is not "
             "there. If you searched by name, try one word of it, or the application number (the hudoc skill finds it).")
        return
    if len(found) > 1:
        name = norm(split_name(" ".join(" ".join(a.case).split()))[0])
        same = [r for r in found if norm(applicants(val(r, "exectitle"))) == name]
        if len(same) != 1:
            twice = len({val(r, "execappno") for r in found}) < len(found)
            print(f"{len(found)} cases fit. " + ("One judgment is against several States, and each has a record of its own, with its own status: "
                                                 "look at every one, by its record number (`case 004-...`):\n" if twice else
                                                 "Choose one by its application number:\n"))
            for r in found[:a.limit or 20]:
                print(case_lines(r))
            return
        found = same
    r = found[0]
    own, follows = listed(r, "execappno"), leads(r)
    group = members(r)
    print(f"{val(r, 'exectitle')} ({', '.join(own)})\nStatus: {status_line(r)}")
    for label, text in (
            ("Type", ", ".join(codes("Type").get(x, x) for x in listed(r, "exectype"))),
            ("Indicator", ", ".join(codes("Class Indicator").get(x, x) for x in listed(r, "execclassindicator"))),
            ("Theme", "; ".join(codes("ThemeDomain").get(x, x) for x in listed(r, "execthemedomain"))),
            ("Violations found (Articles)", val(r, "execviolationsfromechr").replace(";", ", ") or "not given in this record; see the judgment"),
            ("About", val(r, "execshortdesc"))):
        if text:
            print(f"{label}: {text}")
    print(f"Judgment: {day(r, 'execjudgmentdate')}, final {day(r, 'execfinaljudgmentdate')}")
    if not status_line(r).startswith("CLOSED"):
        for label, name, field in (("Stage", "ShortStatusExecution", "execshortstatusexecution"), ("Action plan or report", "APStatus", "execapstatus"),
                                   ("Just satisfaction", "PaymentStatus", "execpaymentstatus")):
            if val(r, field):
                print(f"{label}: {codes(name).get(val(r, field), val(r, field))}")
        if val(r, "execapstatus") == "2" and "awaited" in codes("ShortStatusExecution").get(val(r, "execshortstatusexecution"), ""):
            print("  (Stage and plan do not contradict each other: one has been received, and another, such as an updated one, is awaited.)")
    if status_line(r) == "CLOSED":
        ends = list({ref_of(x): x for xs in endings([r], lang).values() for x in xs}.values())
        if ends:
            print("Closed by: " + "; ".join(f"{ref_of(x)} ({day(x)}; text with the hudoc skill: {val(x, 'execidentifier')})" for x in ends))
        else:
            print(f"NO CLOSING RESOLUTION LISTED: HUDOC-EXEC marks the case as closed, but has no final resolution under {', '.join(own)}. Tell "
                  "the user. The resolution may not have been uploaded yet, or be filed otherwise: do not name another case's resolution as the one that closed it.")
    if m := meetings(r):
        print(f"Listed for the Committee's meetings (first day): {'... ' if len(m) > 6 else ''}{', '.join(m[-6:])}")
    print(f"Record: {val(r, 'execidentifier')} (`get {val(r, 'execidentifier')}` gives the Secretariat's account of the status)\nURL: {url_of(r)}")

    if follows:
        names = "; ".join(f"{n} ({x})" for x, n in follows)
        print(("\nLEADING AND REPETITIVE: HUDOC-EXEC classifies this case as both, and links it with " if "L" in listed(r, "exectype")
               else "\nREPETITIVE CASE: it follows ") + names
              + ". The group's plans, decisions and notes are filed under the leading case, and are included below.")
    if group:
        open_ = [x for x in group if not status_line(x).startswith(("CLOSED", "DISC"))]
        print(f"\nGroup: {len(group)} other case{'s' * (len(group) != 1)}, {len(open_)} pending")
        for x in open_[:15]:
            print(f"  pending: {val(x, 'exectitle')} ({val(x, 'execappno')}), {status_line(x)[9:]}")
        if len(open_) > 15:
            print(f"  ... and {len(open_) - 15} more")
        show_closed([x for x in group if status_line(x) == "CLOSED"], lang)
        if open_ and status_line(r) == "CLOSED":
            print("  THIS CASE IS CLOSED, BUT THE GROUP STILL HAS PENDING CASES: tell the user, and look at them too (`case <number>`).")

    appnos = own + [x for x, _ in follows]
    if a.group:
        appnos += [x for m in group for x in listed(m, "execappno")]
    appnos = list(dict.fromkeys(appnos))
    docs = sorted(one_language(file_of(appnos), lang), key=lambda x: (day(x) != "undated", own_date(x) or day(x), val(x, "execidentifier")))
    limit = a.limit or 60
    print(f"\nThe file: {len(docs)} document{'s' * (len(docs) != 1)}, oldest first"
          + (f"; the {limit} newest are shown (--limit)" if len(docs) > limit else "") + "\n")
    show_docs(docs[-limit:], limit, own)
    print()
    if group and not a.group:
        note("documents filed only under another case in the group are left out: --group adds them.")
    note(f"read on {time.strftime('%Y-%m-%d')}. Give that date with any statement about the status.")


# ---------------------------------------------------------------------------
# `cases` and `docs`


def text_clause(words: list[str], field: str = "") -> list[str]:
    """Each argument is a word or a phrase, and all must be there."""
    out = []
    for w in words:
        w = " ".join(w.replace("(", " ").split())  # the firewall refuses "Exec("; the search ignores brackets
        if not norm(w).strip('*"'):
            continue
        out.append(f"({field}{w})" if re.fullmatch(r"\w{3,}\*", w) else f"({field}{quoted(w)})")
    return out


def cmd_cases(a: argparse.Namespace) -> None:
    c = [collection("CEC"), is_("execlanguage", "ENG")] + text_clause(a.words)
    if a.state:
        c.append(is_("execstate", state_code(a.state)))
    if a.pending:
        c.append(is_("execisclosed", "False"))
    if a.closed:
        c.append(is_("execisclosed", "True"))
    if a.supervision:
        c.append(is_("execsupervision", SUPERVISION[a.supervision]))
    if a.type:
        c.append(is_("exectype", *CASE_TYPES[a.type]))
    if a.since or a.until:
        c += period("execfinaljudgmentdate", a.since or "1950", a.until)  # undated records have the year 1
        note("some old British, Swedish and Swiss cases have no date of final judgment in HUDOC-EXEC: they are left out here.")
    if len(c) == 2 and not a.theme:
        raise SystemExit("Give --state, words, or another filter.")
    limit = a.limit or 40
    if a.theme:
        rows, total = by_theme(" AND ".join(c), theme_codes(a.theme), "execfinaljudgmentdate Descending", limit)
    else:
        rows, total = query(" AND ".join(c), "execfinaljudgmentdate Descending", max(limit, 1))
    print(f"HUDOC-EXEC, case records: {total} case{'s' * (total != 1)}" + (f", the {len(rows)} newest judgments shown (--limit)" if total > len(rows) else "") + "\n")
    for r in rows:
        print(case_lines(r))
    print()
    if a.words:
        note("the words are looked for in the case record (its title, description and status), not in the documents: `docs` searches those.")
    if a.theme:
        note("themes are broad, and each case has only those the Secretariat chose. For a narrower subject, also search by words "
             "(`cases \"hate speech\"`), and read the records before you call a case one of that kind.")
    if any({"L", "R"} <= set(listed(r, "exectype")) for r in rows):
        note('"Leading, Repetitive": the record is classified as both, so --type leading and --type repetitive both find it.')
    if total:
        note(f"read on {time.strftime('%Y-%m-%d')}. One judgment is one case here, repetitive cases included; --type leading leaves out those that are only repetitive.")
    else:
        note(("no record has these words in this form: try another form of them." if a.words else
              "no case record fits all these filters. That can be the right answer.") + f" Read on {time.strftime('%Y-%m-%d')}.")


def cmd_docs(a: argparse.Namespace) -> None:
    c = text_clause(a.words, "exectitle:" if a.title else "")
    if a.appno:
        c.append(is_("execappno", *re.findall(APPNO, a.appno) or [a.appno]))
    if a.state:
        c.append(is_("execstate", state_code(a.state)))
    if a.meeting:
        c.append(is_("execcmmeetingnumber", a.meeting))
    c += period("execpublisheddate", a.since, a.until)
    if not c and not a.type and not a.theme:
        raise SystemExit("Give words, or a filter such as --state, --type or --meeting.")
    if a.type == "government":
        replies = " OR ".join(f"exectitle:{quoted(t)}" for t in REPLY_TITLES)
        c.append(f"({collection('gvo')} OR ({collection('obs')} AND ({replies})))")
    else:
        c.append(collection(TYPES[a.type]) if a.type else collection(*dict.fromkeys(("acp", "acr", "obs", "CMDEC", "CMNOT", "HEXEC", "CMINF", "res"))))
    if a.lang:
        c.append(is_("execlanguage", a.lang))
    else:
        # English, and what exists only in French among the documents sent in
        c.append(f"({is_('execlanguage', 'ENG')} OR ({collection(*ONE_LANGUAGE)} AND {is_('execlanguage', 'FRE')}))")
    limit = a.limit or 25
    if a.theme:
        rows, total = by_theme(" AND ".join(c), theme_codes(a.theme), "execpublisheddate Descending", limit)
    else:
        rows, total = query(" AND ".join(c), "execpublisheddate Descending", max(limit, 1))
    found = one_language(rows, a.lang or "ENG")
    print(f"HUDOC-EXEC, documents: {total} hit{'s' * (total != 1)}" + (f", the {len(rows)} newest shown (--limit)" if total > len(rows) else "")
          + (f"; {len(rows) - len(found)} of these are the French version of another hit, left out" if len(found) < len(rows) else "") + "\n")
    show_docs(found, limit)
    print()
    if total > 1 or a.since or a.until:
        note("sorted, and filtered by --since and --until, on the database's date; the date shown is the document's own where its title gives it.")
    if a.words and not a.title:
        note("the documents' text was searched, each argument as a word or phrase. Where the words stand: `grep <doc> <phrase>`.")
    if a.meeting and not a.type:
        note("a resolution is listed under every meeting that examined the case, not only the one that adopted it.")
    if not total:
        note("no hit does not show that there is no such document: try another word or its French form, or `case` for the whole file.")


# ---------------------------------------------------------------------------
# Documents


def resolve(ref: str, lang: str = "") -> dict:
    s = " ".join(ref.split())
    if m := re.search(r"[?&]i=([^&#]+)", s):
        s = urllib.parse.unquote(m.group(1))
    if re.fullmatch(r"\d{1,6}/\d{2}", s):
        found = find_case(s, lang or "ENG")
        if not found:
            raise SystemExit(f"No case record for {s}.")
        if len(found) > 1:
            raise SystemExit(f"{s} has {len(found)} records, one for each State. Give the record's number:\n"
                             + "\n".join(f"  {val(r, 'execidentifier')}  {val(r, 'exectitle')}" for r in found))
        return found[0]
    bare = re.sub(r"(?<=[\da-z])[EF]$", "", s)
    if m := re.match(r"(?i)H/?Exec\s?\((\d{4})\)\s?(\d+)(.*)", s):
        # The site's firewall refuses a query with "Exec(" in it, so the
        # memoranda (some 300) are listed and the number is found here.
        rows, _ = query(collection("HEXEC"))
        rows = [r for r in rows if re.match(rf"(?i)H/?EXEC\s?\({m.group(1)}\)\s?0*{int(m.group(2))}(?!\d)", val(r, "execidentifier"))
                and (not m.group(3).startswith("-") or val(r, "execidentifier") == s)
                and bool(re.match(r"(?i)\W*add", m.group(3))) == bool(re.search(r"(?i)-ADD", val(r, "execidentifier")))]
        if s.upper().endswith("-FRE"):
            lang = lang or "FRE"
    else:
        rows, _ = query("(" + " OR ".join([
            is_("execidentifier", *dict.fromkeys((s, s + "E", s + "F"))), is_("execdocumentreference", *dict.fromkeys((s, bare))),
            f"({collection('res')} AND (execresolutionnumber:{quoted(s)}))"]) + ")", most=40)
        # `:` finds the number inside "(Interim Resolution) CM/ResDH(2011)293;", but also inside a longer one
        rows = [r for r in rows if kind(r)[0] != "res" or s in (ref_of(r), val(r, "execidentifier"))]
    if not lang and s != bare:
        lang = "FRE" if s.endswith("F") else "ENG"
    rows = one_language(rows, lang or "ENG")
    if len(rows) == 1:
        return rows[0]
    if rows:
        raise SystemExit("Several documents have that reference:\n" + "\n".join(doc_line(r) + f"\n    id {val(r, 'execidentifier')}" for r in rows))
    near = [] if re.search(r"(?i)exec\s*\(", bare) else query(f"(execdocumentreference:{quoted(bare)})", most=10)[0]
    raise SystemExit(f"No document {ref!r}."
                     + (" Do you mean:\n" + "\n".join(doc_line(r) for r in one_language(near)) if near else
                        " Give the reference as `case` or `docs` prints it: DH-DD(2025)726rev, CM/Del/Dec(2025)1537/H46-24, 004-54045."))


def pdf_url(r: dict) -> str:
    return f"{SITE}/app/conversion/pdf/?" + urllib.parse.urlencode({"library": "EXEC", "id": r["execcontentstoreid"]}, quote_via=urllib.parse.quote)


def fetch(r: dict) -> tuple[Path, str]:
    """(the file, its text). A PDF's text has its pages, divided by form feeds;
    a Word document's has none. The HTML the site makes from a PDF is not used:
    it is full of data that is not text (docs/hudoc-exec.md)."""
    store = str(r.get("execcontentstoreid") or "")
    if not store:
        raise SystemExit(f"The site has no text for this record. Give the user the link: {url_of(r)}")
    base = cache_dir() / "docs" / re.sub(r"[^\w()-]+", "_", store)[:120]
    if val(r, "execcontentstoretype") == "DOCX":
        page, txt = base.with_name(base.name + ".html"), base.with_name(base.name + ".txt")
        if not _fresh(page, QUERY_TTL):  # case records are rewritten as the case moves on
            data = request(f"{SITE}/app/conversion/docx/html/body?" + urllib.parse.urlencode({"library": "EXEC", "id": store}, quote_via=urllib.parse.quote))
            if re.search(rb"<(?:p|div|li|td)[\s>]", data):
                _write(page, data)
                _write(txt, html_to_text(data.decode("utf-8", "replace")).encode("utf-8"))
            else:
                page.unlink(missing_ok=True)
        if page.is_file():
            if not txt.is_file():
                _write(txt, html_to_text(page.read_text(encoding="utf-8", errors="replace")).encode("utf-8"))
            return page, txt.read_text(encoding="utf-8")
    pdf = base.with_name(base.name + ".pdf")
    if not _fresh(pdf):
        data = request(pdf_url(r), timeout=180)
        if b"%PDF" not in data[:1024]:
            raise SystemExit(f"The site gave no text and no PDF for this document. Give the user the link: {url_of(r)}")
        _write(pdf, data)
        pdf.with_suffix(".txt").unlink(missing_ok=True)
    return pdf, pdf_text(pdf, pdf.with_suffix(".txt"))


def pdf_text(pdf: Path, txt: Path) -> str:
    if not (txt.is_file() and txt.stat().st_size):
        _write(txt, pt.extract(pdf).encode("utf-8"))
    return txt.read_bytes().decode("utf-8", "replace")


def open_doc(a: argparse.Namespace, ref: str | None) -> tuple[dict, Path, str]:
    """Fetch and introduce a document (or the user's own PDF)."""
    r: dict = {}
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
        r = resolve(ref, a.lang)
        code, what, whose = kind(r)
        print(f"{val(r, 'exectitle')}\n{what} | {dated(r)} | {ref_of(r)} | {codes('Language Codes').get(val(r, 'execlanguage'), val(r, 'execlanguage'))}\n"
              f"URL: {url_of(r)}\nWhose text: {whose}")
        if code == "res":
            raise SystemExit(f"The text of resolutions is in HUDOC, not here: use the hudoc skill with {val(r, 'execidentifier')}, or give "
                             f"the user https://hudoc.echr.coe.int/eng?i={val(r, 'execidentifier')}")
        path, text = fetch(r)
        if code in ("CMDEC", "CMNOT", "HEXEC", "CMINF") and not own_date(r) and "\f" not in text and (d := written_date(text)):
            print(f"Date in the document's heading: {d}")
    if "\f" in text:
        if pt.is_scan(text):
            print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images (pdftoppm -r 110 -png), or give the "
                  "user the link.")
        elif bare := pt.textless_pages(path, text):
            print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))}{' ...' if len(bare) > 30 else ''} (scanned). Their content is "
                  "missing below: look at them as images (pdftoppm -r 110 -png -f N -l N), and never say that the document lacks something "
                  "before you have.")
    return r, path, text


# Text from Word documents: blocks divided by blank lines, no pages

_NUMBERED = re.compile(r"\W{0,4}(\d{1,3})\.[*\s]")


def blocks_of(text: str) -> list[str]:
    return [b for b in text.split("\n\n") if b.strip()]


def numbered(blocks: list[str]) -> dict[int, int]:
    """{paragraph number: index of its block}: the numbers 1, 2, 3 ... in order."""
    out: dict[int, int] = {}
    for i, b in enumerate(blocks):
        if (m := _NUMBERED.match(b)) and int(m.group(1)) == len(out) + 1:
            out[len(out) + 1] = i
    return out


def paras_of(r: dict, blocks: list[str]) -> dict[int, int]:
    """A Word document's own paragraph numbers. Case records and Notes on the
    Agenda have none: the numbers in them are of decisions they quote."""
    n = numbered(blocks)
    return n if kind(r)[0] == "CMDEC" or kind(r)[0] in ("HEXEC", "CMINF") and len(n) > 4 else {}


def is_heading(b: str) -> bool:
    b = b.strip()
    return len(b) < 160 and "\n" not in b and " | " not in b and not _NUMBERED.match(b) and bool(re.fullmatch(r"(\*{1,3})[^*].*[^*]\1:?(?: \[fn [^\]]+\])*", b))


# The parts of Notes and case records: they tell whose view a passage gives
_PART = re.compile(r"(?i)(?:case description|description d.*affaire.*|status of execution|[ée]tat d.ex[ée]cution|analys[ei]s? (?:by|of|du) (?:the )?secr[ée]tariat"
                   r"|footnotes)\s*:?")


def part_of(blocks: list[str], i: int) -> str:
    return next((b for k in range(i, -1, -1) if _PART.fullmatch(b := " ".join(re.sub(r"\*|\s*\[fn [^\]]+\]", "", blocks[k]).split()))), "")


def place_of(blocks: list[str], i: int, paras: dict[int, int]) -> str:
    n = max((n for n, k in paras.items() if k <= i), default=0)
    head = next((blocks[k].replace("*", "") for k in range(i, -1, -1) if is_heading(blocks[k])), "")
    part = part_of(blocks, i)
    if part.lower().startswith("footnotes"):
        head = "FOOTNOTES: see where the note's number stands in the text"
    elif part and part.rstrip(" :") != head.rstrip(" :"):
        head = f"{part.rstrip(' :')} > {head}"
    return ", ".join(x for x in (f"[under: {head}]" if head else "", f"para. {n}" if n else "") if x)


def dense(text: str) -> list[tuple[int, int]]:
    """A PDF's numbered paragraphs, unless the numbers are of sections, or of a
    list that fills only a small part of the document."""
    ps = pt.paragraphs(text)
    if len(ps) < 5 or ps[0][0] > 2:
        return []
    words = len(text[ps[0][1]:ps[-1][1]].split())
    if words / (len(ps) - 1) > WORDS_PER_NUMBER or len(ps) < 12 and words < len(text.split()) / 4:
        return []
    return ps


UNNUMBERED = "No numbered paragraphs: cite by heading{}, never as \"para.\""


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
    r, path, text = open_doc(a, ref)
    out = cache_dir() / "docs" / (path.stem + ".txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    pages = f"{text.count(chr(12))} pages, " if "\f" in text else ""
    print(f"File: {path}\nText: {out}  ({pages}{len(text.split())} words)")
    if "\f" in text:
        if not pt.is_scan(text):
            print(pt.numbering(text) if dense(text) else UNNUMBERED.format(" and page (`page`)") + ".")
        return
    print(f"PDF:  {pdf_url(r)}")
    n = paras_of(r, blocks_of(text))
    print(f"Numbered paragraphs: 1-{len(n)}" if n else UNNUMBERED.format("") + ".")
    if kind(r)[0] in ("CEC", "CMDEC") and len(text.split()) <= SHORT:
        print("\n" + text.strip())
    else:
        print("NOT PRINTED, because it is long: read the .txt, or use `grep`.")


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para DOC 5` or, with --file, `para 5`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the document and the numbers; with --file, the numbers only.")


def cmd_para(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    r, _, text = open_doc(a, ref)
    if "\f" in text:
        if not dense(text):
            raise SystemExit(UNNUMBERED.format(" and page (`page`)") + ".")
        for i, (lo, hi) in enumerate(wanted):
            print("\n" + pt.para_text(text, lo, hi, part=a.part, note=not i))
        return
    blocks = blocks_of(text)
    paras = paras_of(r, blocks)
    if not paras:
        raise SystemExit(UNNUMBERED.format("") + ". `grep` finds a passage.")
    for lo, hi in wanted:
        if lo > len(paras):
            print(f"\nThe last numbered paragraph is {len(paras)}; there is no para. {lo}.")
        for n in range(max(lo, 1), min(hi, len(paras)) + 1):
            end = paras.get(n + 1, len(blocks))
            body = blocks[paras[n]:end]
            while len(body) > 1 and is_heading(body[-1]) and n < len(paras):
                body.pop()  # the heading of what comes next
            if n == len(paras):  # up to the footnotes or the next heading
                stop = next((i for i, b in enumerate(body) if i and (is_heading(b) or _PART.fullmatch(b.replace("*", "").strip()))), len(body))
                body, more = body[:stop][:12], len(body[:stop]) - 12
                if more > 0:
                    body.append(f"[{more} more blocks follow: read them in the .txt]")
            head = place_of(blocks, paras[n], {})
            print(f"\n[para. {n}]" + (f" {head}" if head else "") + "\n" + "\n\n".join(body))


def cmd_page(a: argparse.Namespace) -> None:
    ref, spec = split_target(a)
    wanted = pt.ranges(spec)
    r, _, text = open_doc(a, ref)
    if "\f" not in text:
        raise SystemExit("This document is a Word file without pages of its own: use `para` or `grep`, or read the .txt that `get` gives. "
                         f"The site's PDF of it: {pdf_url(r)}")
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


CONTENTS = re.compile(r"(?m)^.*\.{6,} *\d+ *$")  # a line in a table of contents: dots to a page number


def cmd_grep(a: argparse.Namespace) -> None:
    phrase = " ".join(a.target if a.file else a.target[1:])
    if not norm(phrase):
        raise SystemExit("Give the document and the phrase; with --file, the phrase only.")
    refs = [None] if a.file else [x for x in a.target[0].split(",") if x]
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


def choose(found: list[str], parts_: list[str], limit: int) -> tuple[list[str], str]:
    """(passages to show, what is left out). The Secretariat's analysis comes
    last in the Notes, so the limit must not hide it."""
    keep = {i for i, p in enumerate(parts_) if i < limit or p.lower().startswith("analys")}
    left: dict[str, int] = {}
    for i, p in enumerate(parts_):
        if i not in keep:
            k = p.rstrip(" :") or "no part"
            left[k] = left.get(k, 0) + 1
    return [found[i] for i in sorted(keep)], "; ".join(f"{n} under {k}" for k, n in left.items())


def grep_one(a: argparse.Namespace, ref: str | None, phrase: str, limit: int) -> int:
    r, _, text = open_doc(a, ref)
    parts_: list[str] = []
    if "\f" in text:
        if pt.is_scan(text):
            raise SystemExit("A scan without text cannot be searched.")
        everywhere, _ = pt.excerpts(text, phrase, 0)
        n, found = pt.excerpts(CONTENTS.sub("", text), phrase, 10 ** 6, heads=True)
        if n < everywhere:
            print(f"\n[note] {everywhere - n} more in the table of contents, not counted below.")
        if not dense(text):  # numbers of sections or lists: do not offer them as paragraphs
            found = [re.sub(r"\b(?:para\. \d+[^,\]:]*|no paragraph number in the text|before the first numbered paragraph|"
                            r"after the last numbered paragraph[^,]*), (?=PDF page)", "", x, count=1) for x in found]
    else:
        blocks, pat = blocks_of(text), re.compile(r"(?<!\w)" + re.escape(norm(phrase)))
        paras = paras_of(r, blocks)
        n, found = 0, []
        for i, b in enumerate(blocks):
            if k := len(pat.findall(norm(b))):
                n += k
                found.append(f"{place_of(blocks, i, paras)}\n    {b}".strip())
                parts_.append(part_of(blocks, i))
    shown, left = choose(found, parts_, limit) if any(parts_) else (found[:limit], "")
    print(f"\n{pt.times(n)} of {phrase!r} in this document"
          + (f"; {len(shown)} of {len(found)} passages shown (--limit N shows more{'; left out: ' + left if left else ''}):" if len(found) > len(shown) else ":" if found else "."))
    for x in shown:
        print(f"  - {x}")
    return n


CODE_LISTS = {"themes": "ThemeDomain", "states": "Country Codes", "violations": "ViolationCodes", "meetings": "CMMeetingNumber"}


def cmd_codes(a: argparse.Namespace) -> None:
    for c, name in codes(CODE_LISTS[a.list]).items():
        if norm(a.word or "") in norm(f"{c} {name}"):
            print(name if a.list in ("themes", "meetings") else f"{c}  {name}")


def cmd_cache(a: argparse.Namespace) -> None:
    docs = [p for p in (cache_dir() / "docs").glob("*") if p.suffix in (".pdf", ".html")]
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; answers of "
          f"the site are kept {QUERY_TTL // 3600} hours (--refresh asks again)")


# ---------------------------------------------------------------------------


def language(s: str) -> str:
    k = {"": "", "en": "ENG", "eng": "ENG", "english": "ENG", "fr": "FRE", "fre": "FRE", "fra": "FRE", "french": "FRE"}.get(s.lower())
    if k is None:
        raise argparse.ArgumentTypeError("eng or fre")
    return k


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ask the site again instead of using the cache")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], parents=[common])
    ap.add_argument("--version", action="version", version=USER_AGENT.split(" ")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_, parents=[common])
        p.set_defaults(fn=fn)
        return p

    p = add("case", cmd_case, "a case's status, its group and its whole file")
    p.add_argument("case", nargs="+", help="application number, name, or record number")
    p.add_argument("--group", action="store_true", help="also what is filed only under other cases in the group")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)

    p = add("cases", cmd_cases, "case records by State, status, theme or words")
    p.add_argument("words", nargs="*")
    p.add_argument("--state", default="")
    w = p.add_mutually_exclusive_group()
    w.add_argument("--pending", action="store_true")
    w.add_argument("--closed", action="store_true")
    p.add_argument("--supervision", choices=SUPERVISION)
    p.add_argument("--type", choices=CASE_TYPES)
    p.add_argument("--theme", default="")
    p.add_argument("--since", default="", help="judgment final from (2025 or 2025-06-30)")
    p.add_argument("--until", default="")
    p.add_argument("--limit", type=int, default=0)

    p = add("docs", cmd_docs, "full-text search in plans, reports, communications, decisions, notes")
    p.add_argument("words", nargs="*")
    p.add_argument("--title", action="store_true", help="search the titles only")
    p.add_argument("--type", choices=TYPES)
    p.add_argument("--state", default="")
    p.add_argument("--appno", default="")
    p.add_argument("--meeting", default="", help="number of the Committee's meeting (1537)")
    p.add_argument("--theme", default="")
    p.add_argument("--since", default="")
    p.add_argument("--until", default="")
    p.add_argument("--lang", type=language, default="")
    p.add_argument("--limit", type=int, default=0)

    p = add("get", cmd_get, "download a document and its text")
    p.add_argument("doc", nargs="*")
    p.add_argument("--file")
    p.add_argument("--lang", type=language, default="")
    for name, fn, help_ in (("para", cmd_para, "numbered paragraphs"), ("page", cmd_page, "pages of a PDF"), ("grep", cmd_grep, "passages with a phrase")):
        p = add(name, fn, help_)
        p.add_argument("target", nargs="+")
        p.add_argument("--file")
        p.add_argument("--lang", type=language, default="")
        if name == "para":
            p.add_argument("--part", type=int, default=0)
        if name == "grep":
            p.add_argument("--limit", type=int, default=0)

    p = add("codes", cmd_codes, "the site's themes, States, violation codes, meetings with dates")
    p.add_argument("list", choices=CODE_LISTS)
    p.add_argument("word", nargs="?")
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
