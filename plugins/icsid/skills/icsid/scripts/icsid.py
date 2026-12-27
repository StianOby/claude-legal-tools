#!/usr/bin/env python3
"""icsid.py - cases of the International Centre for Settlement of Investment
Disputes, read live from icsid.worldbank.org. Stdlib only; PDF text comes from
`pdftotext` (poppler) or else `pypdf`. How the site behaves: docs/icsid.md in
the repo.

Cache layout (under the resolved cache dir):

  pages/<hash>.html      the case list, case pages, topic tables (PAGE_TTL)
  docs/<name>.pdf|.txt   documents and their text (pages split by form feeds)
  downloads.log          times of the last hour's PDF downloads
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import subprocess
import shlex
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from pdf_text import norm  # noqa: E402
from source_text import SPACES  # noqa: E402

SITE = "https://icsid.worldbank.org"
LIST, KEYWORD = "/api/all/cases", "/api/cases?keyword="
CASE = "/cases/case-database/case-detail?CaseNo="
TABLES = "/cases/content/tables-of-decisions/"
FILES = "icsidfiles.worldbank.org"
PROBE = f"https://{FILES}/icsid/ICSIDBLOBS/OnlineAwards/C13/DC1270_En.pdf"  # 62 KB; the host's root gives 403
USER_AGENT = "icsid-skill/0.1.10 (+https://github.com/StianOby/claude-legal-tools)"
PAGE_TTL = 86400
GAP = 0.5
BULK_LIMIT, BULK_PAUSE = 60, 2.0  # more PDFs than this in an hour needs the user's word (--bulk)

TOPICS = {
    "manifest-lack-of-legal-merit": "Decisions on Manifest Lack of Legal Merit",
    "disqualification": "Decisions on Disqualification", "provisional-measures": "Decisions on Provisional Measures",
    "ndp": "Decisions on Non-Disputing Party Participation",
    "place-of-arbitration": "Decisions on Place of Arbitration (Additional Facility)", "annulment": "Decisions on Annulment",
}
# ICSID gives no type of document: it is read from the title.
DOC_TYPES = {"award": "Awards", "decision": "Decisions", "opinion": "Separate and dissenting opinions",
             "order": "Procedural orders", "pleading": "Pleadings, submissions and evidence", "transcript": "Hearings", "other": "Other"}
_TYPE = [
    ("award", r"decision\b.*\band (the )?(final )?award$"),
    ("award", r"(\w+ ){0,2}(of (the )?)?(award|laudo|sentence)\b"),
    ("opinion", r".*\b(dissent\w*|separate opinion|concurring|individual opinion|opinion (disidente|individual)|voto)\b"),
    ("order", r"(\w+ ){0,3}(to |of )?(the )?procedural order|(resolucion|ordonnance) (procesal|de procedure)|letter from the tribunal|annex \w+: |annex\b.*procedural order"),
    ("decision", r"(\w+ ){0,2}(decision|order|interim award|ruling|ordonnance|resolucion)\b|report of the (tribunal|commission)|(the )?(ad hoc )?(tribunal|committee)\W?s? decision\b"),
    ("transcript", r"(\w+ )?(hearing|transcript|audiencia)\b"),
    ("pleading", r".*\b(notice|request|memorial|reply|rejoinder|statement|submissions?|objections?|brief|response|observations|amicus|"
                 r"application|letter|comments|defen[cs]e|claimants?|respondents?|expert|witness|opinion)\b"),
]


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("ICSID_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "icsid"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "icsid"
    else:
        p = Path.home() / ".cache" / "icsid"
    p.mkdir(parents=True, exist_ok=True)
    # Python from the Microsoft Store redirects AppData: other programs
    # (pdftotext) find the files only under the real path.
    return Path(os.path.realpath(p))


def _write(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def _has_content(p: Path) -> bool:
    try:
        return p.stat().st_size > 0
    except OSError:
        return False


def note(msg: str) -> None:
    print(f"[note] {msg}")


_last = 0.0
REFRESH = False


def request(url: str, timeout: int = 60) -> bytes:
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in (1, 2):
        time.sleep(max(0.0, _last + GAP - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 405, 429):
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry or look for a way around it. Give the user "
                                 "this link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == 2:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == 2:
                raise SystemExit(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def page(path: str) -> str:
    """A page of the site, from the cache when younger than PAGE_TTL."""
    f = cache_dir() / "pages" / (hashlib.sha1(path.encode()).hexdigest()[:16] + ".html")
    if not REFRESH and _has_content(f) and time.time() - f.stat().st_mtime < PAGE_TTL:
        return f.read_text(encoding="utf-8", errors="replace")
    raw = request(SITE + path)
    _write(f, raw)
    return raw.decode("utf-8", "replace")


def inline(s: str) -> str:
    """One line of plain text. The site puts zero-width spaces in its tables."""
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|li)>", " ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES).replace(chr(0x200B), "")
    return re.sub(r"\s+", " ", s).strip()


def lines(s: str) -> str:
    """A field's value; the site puts several persons on lines of their own."""
    return "; ".join(x for part in re.split(r"(?i)<br\s*/?>|</(?:p|li)>", s) if (x := inline(part)))


# ---------------------------------------------------------------------------
# Cases


def case_list() -> list[dict]:
    try:
        rows = json.loads(page(LIST))["data"]["GetAllCasesResult"]
        out = [{"no": inline(r["caseno"]), "claimant": inline(r["claimant"] or ""), "respondent": inline(r["respondent"] or ""),
                "status": r["status"] or "", "registered": registered(r)} for r in rows]
    except (ValueError, KeyError, TypeError):
        raise SystemExit(f"The case list ({SITE}{LIST}) has another form than expected: has the site changed?")
    if not out:
        raise SystemExit("The site's case list is empty: something is wrong there. Do not conclude that a case does not exist.")
    return out


def registered(r: dict) -> str:
    """5/22/2003 12:00:00 AM -> 2003-05-22"""
    m = re.match(r"(\d+)/(\d+)/(\d{4})", ((r.get("caseproceedings") or [{}])[0].get("dateregistered") or ""))
    return f"{m.group(3)}-{int(m.group(1)):02}-{int(m.group(2)):02}" if m else ""


def title(c: dict) -> str:
    return f"{c['claimant']} v. {c['respondent']}"


NOT_FOUND = ("The list has every case registered at ICSID, also those without published documents. Is it a case at another "
             "institution (UNCITRAL cases are often at the PCA: the pca skill)?")
_NUMBER = re.compile(r"(?i)\s*(?:icsid\s*)?(?:case|caso|affaire)?\s*(?:ciadi|cirdi)?\s*(?:n\w?\W{0,2})?\s*"
                     r"(arb|conc|unct|adm|adhoc)\s*(\(\s*af\s*\))?\s*[/ -]\s*(\d\d)\s*[/ -]\s*0*(\d+)\s*")


def numbers(no: str) -> set[str]:
    """ARB/12/40 and 12/14 -> {arb/12/40, arb/12/14}"""
    kind = no.split("/")[0].lower()
    return {f"{kind}/{a}/{int(b)}" for a, b in re.findall(r"(?<!\d)(\d\d)/(\d+)", no)}


def resolve_case(query: str, cases: list[dict]) -> dict:
    """A case number in any form (ARB/03/9, "ICSID Case No. ARB(AF)/99/1") or
    words of the parties' names."""
    asked = re.sub(r"^(icsid )?case no\W*", "", norm(query))
    if exact := [c for c in cases if norm(c["no"]) == asked]:
        return exact[0]
    # "ICSID Case Nos. ARB/12/14 and 12/40", "ARB/2003/9", "ARB/AF/99/1", "Caso CIADI N.º ARB/02/8 (anulación)"
    dashed = re.sub("[" + "".join(map(chr, range(0x2010, 0x2016))) + "]", "-", query)
    loose = re.search(r"(?i)\b(arb|conc|unct|adm|adhoc)\W{0,2}(af\b)?\W{0,3}(?:19|20)?(\d\d?)\s*[/-]\s*0*(\d+)", dashed)
    if loose and not _NUMBER.fullmatch(query):
        query = f"{loose.group(1)}{'(AF)' if loose.group(2) else ''}/{int(loose.group(3)):02d}/{loose.group(4)}"
    if m := _NUMBER.fullmatch(query):
        want = f"{m.group(1).lower()}{'(af)' if m.group(2) else ''}/{m.group(3)}/{m.group(4)}"
        if hit := [c for c in cases if want in numbers(c["no"])]:
            # joined cases have a page each, listed under their own number first
            return next((c for c in hit if c["no"].lower().startswith(want)), hit[0])
        raise SystemExit(f"No case {want.upper()} on ICSID's list. {NOT_FOUND}")
    hit = named(query, cases)
    if len(hit) == 1:
        return hit[0]
    if not hit:
        raise SystemExit(f"No case has {query!r} in the parties' names. Try one party's name, or `cases <word>`. {NOT_FOUND}")
    shown = "\n".join(line(c) for c in hit[:40])
    raise SystemExit(f"{len(hit)} cases match; give the number:\n{shown}" + ("\n  ..." if len(hit) > 40 else ""))


# ICSID writes "Argentine Republic", and both "Turkey" and "Türkiye"
STATES = {"argentina": "argentine", "turkey": "turkiye", "turkiye": "turkey", "vietnam": "viet nam", "slovakia": "slovak", "czechia": "czech",
          "kyrgyzstan": "kyrgyz", "laos": "lao", "uae": "united arab emirates", "greece": "hellenic", "switzerland": "swiss", "france": "french",
          "italy": "italian", "portugal": "portuguese", "lebanon": "lebanese", "gabon": "gabonese", "usa": "united states of america",
          "mexico": "mexican", "spain": "espana", "hungary": "hungarian", "ivory coast": "cote d'ivoire", "russia": "russian", "germany": "german",
          "netherlands": "dutch", "iran": "islamic republic of iran", "ukraine": "ukrainian", "uk": "united kingdom", "drc": "democratic republic of the congo", "tunisia": "tunisian", "poland": "polish"}
_FORMS = {"v", "vs", "c", "the", "and", "of", "case", "corp", "corporation", "co", "company", "inc", "ltd", "limited", "llc", "ag", "sa", "gmbh", "bv", "plc", "lp"}


def has_words(words: list[str], text: str) -> bool:
    """Whether every word, or a State's other name, begins a word of text."""
    return all(any(re.search(r"\b" + re.escape(x), text) for x in (w, STATES.get(w)) if x) for w in words)


def named(query: str, cases: list[dict]) -> list[dict]:
    q = re.sub(r"\bviet nam\b", "vietnam", re.sub(r"\b([a-z])\.(?=[a-z]\b)", r"\1", norm(query)))
    words = re.findall(r"\w+", q)
    words = [w for w in words if w not in _FORMS] or [w for w in words if len(w) > 1]
    return [c for c in cases if words and has_words(words, norm(title(c)))]


def line(c: dict) -> str:
    return f"  {c['no']:<13} {title(c)} | {c['status'].lower()}, registered {c['registered'] or '?'}"


def parse_case(s: str) -> dict:
    """{title, fields, proceedings, docs, elsewhere} of a case page."""
    i = s.find('id="proceeding"')
    j, k = s.find('id="materials"', i), s.find('id="procedural_details"', i)
    if i < 0 or not i < j < k:
        raise SystemExit("The case page has another form than expected: has the site changed?")
    heads = [inline(h) for h in re.findall(r"(?s)<h[12][^>]*>(.*?)</h[12]>", s[:i])]
    fields, procs, group = {}, [], ""
    row = r'(?s)<h3>(.*?)</h3>|<h4>(.*?)</h4>|<label>(.*?)</label>.*?<div class="[^"]*rightcol[^"]*">(.*?)</div>'
    for m in re.finditer(row, s[i:j]):
        if m.group(1) is not None:
            if inline(m.group(1)):
                procs.append({"name": inline(m.group(1)), "rows": []})
        elif m.group(2) is not None:
            group = inline(m.group(2))
        else:
            label, value = inline(m.group(3)).rstrip(":"), lines(m.group(4))
            if not procs:
                fields[label] = value
            else:
                procs[-1]["rows"].append((group, label, value))
    docs, listed, proc, own = [], [], "", False
    for m in re.finditer(r"(?s)<h3>(.*?)</h3>|<h4>(.*?)</h4>|<p>(.*?)</p>", s[j:k]):
        if m.group(1) is not None:
            proc = inline(m.group(1))
        elif m.group(2) is not None:
            own = "ICSID Website" in m.group(2)
        elif text := inline(m.group(3)):
            links = [(html.unescape(u), inline(t)) for u, t in re.findall(r'(?s)<a [^>]*?href="([^"]+)"[^>]*>(.*?)</a>', m.group(3))]
            name, date = split_date(inline(m.group(3).split("</span>")[0]) or text)
            files = [(t, u) for u, t in links if FILES in u or own]
            if own and files:
                docs.append({"n": len(docs) + 1, "proceeding": proc, "type": kind_of(name), "title": name, "date": date, "files": files})
            else:
                listed.append({"proceeding": proc, "title": name, "date": date, "links": [u for u, _ in links]})
    # the document list numbers only the proceedings that have documents: use
    # the case data's letters
    letters = {p["name"][4:]: p["name"] for p in procs}
    if len(letters) == len(procs):
        for d in docs + listed:
            d["proceeding"] = letters.get(d["proceeding"][4:], d["proceeding"])
    have = {(d["proceeding"], norm(d["title"])) for d in docs}
    elsewhere = [x for x in listed if x["links"] or (x["proceeding"], norm(x["title"])) not in have]
    history = []
    for m in re.finditer(r"(?s)<h3>(.*?)</h3>|<tr>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>", s[k:]):
        history.append((inline(m.group(1)), "") if m.group(1) is not None else (inline(m.group(2)), inline(m.group(3))))
    return {"title": heads[-1] if heads else "", "fields": fields, "proceedings": procs, "docs": docs, "elsewhere": elsewhere,
            "history": history}


def split_date(s: str) -> tuple[str, str]:
    m = re.search(r"\s*\((\w+ \d{1,2}, \d{4})\)$", s)
    return (s[:m.start()], m.group(1)) if m else (s, "")


def kind_of(name: str) -> str:
    t = norm(name)
    return next((k for k, pat in _TYPE if re.match(pat, t)), "other")


def load_case(c: dict) -> dict:
    d = c | parse_case(page(CASE + urllib.parse.quote(c["no"], safe="/()")))
    if not d["title"]:
        raise SystemExit(f"ICSID's page for {c['no']} is empty: something is wrong there. Give the user the link: {case_url(c)}")
    return d


def case_url(c: dict) -> str:
    return SITE + CASE + urllib.parse.quote(c["no"], safe="/()")


def doc_line(d: dict) -> str:
    return f"  [{d['n']}] {d['title']}" + (f" | {d['date']}" if d["date"] else "") + " | " + ", ".join(t for t, _ in d["files"])


def day_of(s: str) -> str:
    """"September 13, 2016" -> "2016-09-13"; "" when there is no date."""
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? (\d{1,2}), (\d{4})", s, re.I)
    return f"{m[3]}-{'jan feb mar apr may jun jul aug sep oct nov dec'.split().index(m[1].lower()) + 1:02d}-{int(m[2]):02d}" if m else ""


def later(case: dict, d: dict) -> list[str]:
    """The proceedings registered after document d, with their outcome. By
    date: a resubmission award has an annulment after it too (Pey Casado),
    and ICSID files some awards under their rectification (Maffezini)."""
    out, own = [], day_of(d["date"])
    for p in case["proceedings"]:
        begun = next((x for _, k, v in p["rows"] if "egistered" in k and (x := day_of(v))), "")
        original = re.search(r"(?i)original proceeding", p["name"])
        if begun > own if begun and own else not original and re.search(r"(?i)original proceeding", d["proceeding"]):
            end = " ".join(v for _, k, v in p["rows"] if k.startswith("Outcome"))
            state = " ".join(v for _, k, v in p["rows"] if k.startswith("Status"))
            out.append(f"{p['name']}: {end or state or 'no outcome given'}")
    return out


# ---------------------------------------------------------------------------
# Documents


def download_brake(bulk: bool) -> None:
    log, now = cache_dir() / "downloads.log", time.time()
    try:
        recent = [float(t) for t in log.read_text().split() if now - float(t) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= BULK_LIMIT:
        if not bulk:
            raise SystemExit(f"STOPPED: {len(recent)} PDFs downloaded from ICSID in the last hour. Ask the user before going on: say "
                             "how many more you would fetch and why. If they agree, rerun with --bulk.")
        time.sleep(BULK_PAUSE)
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]).encode())


def fetch(url: str, bulk: bool = False) -> tuple[Path, str]:
    u = urllib.parse.urlsplit(url.strip())
    if u.hostname != FILES or not u.path.lower().endswith(".pdf"):
        raise SystemExit(f"Not a PDF on ICSID's own site. Give the user the link:\n{url}")
    url = urllib.parse.urlunsplit(("https", FILES, urllib.parse.quote(urllib.parse.unquote(u.path)), "", ""))
    stem = "_".join(re.sub(r"[^\w.-]+", "_", x) for x in urllib.parse.unquote(u.path)[:-4].split("/")[-2:])
    pdf, txt = cache_dir() / "docs" / (stem + ".pdf"), cache_dir() / "docs" / (stem + ".2.txt")  # 2: pages in two columns are read by column
    if REFRESH or not _has_content(pdf):
        download_brake(bulk)
        data = request(url, timeout=150)
        if b"%PDF" not in data[:1024]:
            raise SystemExit(f"MISSING: ICSID's link gives no PDF. Give the user the link:\n{url}")
        _write(pdf, data)
        txt.unlink(missing_ok=True)
    return pdf, text_of(pdf, txt)


def text_of(pdf: Path, txt: Path) -> str:
    if not _has_content(txt):
        _write(txt, by_columns(pdf, pt.extract(pdf), txt).encode("utf-8"))
    if txt.with_suffix(".raw").is_file():
        print("READ BY COLUMN: this is a scan in two columns, and the way it is read here can drop spaces between words. Check a quotation against "
              "the page image.")
    return txt.read_bytes().decode("utf-8", "replace")


def by_columns(pdf: Path, text: str, txt: Path) -> str:
    """The text, or a better one of a page in two columns: -layout mixes their
    lines, and then paragraph numbers go missing. -raw reads column by column but
    drops spaces in some PDFs, so it is used only when it finds many more."""
    ps = pt.paragraphs(text)
    if not ps or 3 * len(pt.missing(ps)) <= ps[-1][0] or not shutil.which("pdftotext"):
        return text
    r = subprocess.run(["pdftotext", "-raw", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=False)
    raw = r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").translate(SPACES)
    if len(pt.paragraphs(raw)) <= 1.3 * len(ps):
        return text
    _write(txt.with_suffix(".raw"), b"1")
    return raw


def elsewhere(case: dict) -> str:
    rows = [f"  {x['title']}" + (f" | {x['date']}" if x["date"] else "") + "".join(f"\n      {u}" for u in x["links"])
            for x in case["elsewhere"]]
    return "Listed by ICSID as published, but not on its site (a link, or where it was printed):\n" + "\n".join(rows) if rows else ""


def no_docs(case: dict) -> str:
    return (f"ICSID has no documents on its site in {case['no']}. It publishes only with the parties' consent, so the award may exist "
            "and be public elsewhere (italaw). Tell the user; do not fill the gap from memory. If they download the PDF, read it "
            "with --file." + ("\n" + e if (e := elsewhere(case)) else ""))


def example(a: argparse.Namespace, no: str, n: int) -> str:
    """The command to run next, ready to copy."""
    rest = getattr(a, "target", [])[1:]
    return "\nFor example: " + shlex.join([a.cmd, no, *rest, "--doc", str(n)])


def pick(case: dict, a: argparse.Namespace) -> dict:
    docs = case["docs"]
    if not docs:
        raise SystemExit(no_docs(case))
    if a.doc:
        if not 1 <= a.doc <= len(docs):
            raise SystemExit(f"{case['no']} has {len(docs)} documents.")
        return docs[a.doc - 1]
    words = norm(a.match or "").split()
    sel = [d for d in docs if (not a.type or d["type"] == a.type)
           and all(w in norm(f"{d['title']} {d['date']} {d['proceeding']}") for w in words)]
    if a.match and len(exact := [d for d in sel if norm(d["title"]) == norm(a.match)]) == 1:
        sel = exact
    elif not a.type and (awards := [d for d in sel if d["type"] == "award"]):
        sel = awards
    elif not a.type and not a.match:
        print(f"NO AWARD on ICSID's site in {case['no']}. It may be public elsewhere (italaw)."
              + ("\n" + e if (e := elsewhere(case)) else ""))
        sel = [d for d in sel if d["type"] in ("decision", "opinion")]
        print("\nDecisions there are:\n" + ("\n".join(map(doc_line, sel)) or "  none"))
        raise SystemExit("\nChoose one with --doc N; `case --docs all` lists every document.")
    if len(sel) == 1:
        return sel[0]
    kinds = Counter(d["type"] for d in docs)
    print("\n".join(map(doc_line, sel[:60])) or "No match. The case has: " + ", ".join(f"{k} ({kinds[k]})" for k in DOC_TYPES if kinds[k]))
    raise SystemExit(f"\n{len(sel) or 'No'} documents match; choose one with --doc N, or by --type and --match."
                     + (example(a, case["no"], sel[0]["n"]) if sel else ""))


def other_language(a: argparse.Namespace, text: str) -> None:
    """An original in another language can have the numbers that this one lacks."""
    if (others := getattr(a, "others", [])) and not pt.has_own_numbers(text) and not pt.chapter_numbered(text):
        note(f"Try the other language too, whose text may have the numbers: --lang {others[0].split()[0].lower()}. The paragraph then "
             "shows roughly where to look in this one.")


def pick_file(d: dict, lang: str | None) -> tuple[str, str]:
    files = d["files"]
    if lang:
        full = {"en": "english", "es": "spanish", "sp": "spanish", "fr": "french"}.get(lang.lower(), lang.lower())
        if hit := [f for f in files if f[0].lower().startswith(full)]:
            return hit[0]
        raise SystemExit(f"Not in {lang}. It is there in: " + ", ".join(t for t, _ in files))
    originals = [f for f in files if "original" in f[0].lower()] or files
    return next((f for f in originals if f[0].startswith("English")), originals[0])


def open_doc(a: argparse.Namespace, query: str | None) -> tuple[Path, str]:
    """Choose, fetch and introduce a document (or the user's own PDF)."""
    if a.file:
        pdf = Path(a.file)
        if not pdf.is_file():
            raise SystemExit(f"No such file: {pdf}")
        st = pdf.stat()
        key = hashlib.sha1(f"{pdf.resolve()}{st.st_size}{st.st_mtime}".encode()).hexdigest()[:10]
        text = text_of(pdf, cache_dir() / "docs" / f"file-{key}.txt")
        print(f"The user's file: {pdf}")
    else:
        if not query:
            raise SystemExit("Give the case, or --file with a PDF.")
        case = load_case(resolve_case(query, case_list()))
        d = pick(case, a)
        language, url = pick_file(d, a.lang)
        pdf, text = fetch(url, a.bulk)
        print(f"{case['title']}\n{d['proceeding']}: {d['title']}" + (f", {d['date']}" if d["date"] else "") + f"\n{language}\nURL: {url}")
        a.others = others = [t for t, _ in d["files"] if t != language]
        if others:
            print(f"Also in: {', '.join(others)} (--lang)")
        if "translat" in language.lower() or re.search(r"translat|traducc|traduct", norm(d["title"])):
            print("A TRANSLATION, not the original.")
        if re.search(r"\b(excerpts?|extracts?|extractos?|extraits)\b", norm(d["title"])):
            print("EXCERPTS ONLY: ICSID publishes these when the parties have not agreed to more. Not the full award.")
        if d["type"] == "pleading":
            print("NOT A DECISION: a party's, third party's, witness's or expert's document. It states their view.")
        elif d["type"] == "opinion":
            print("AN INDIVIDUAL OPINION, not the tribunal's.")
        if after := later(case, d):
            print("LATER PROCEEDINGS: check whether what you cite still stands:\n" + "\n".join(f"  {x}" for x in after))
            if any("nnulment" in x and re.search(r"(?i)decision|annul(?:led|s)|reject", x.split(":", 1)[-1]) for x in after):
                print("  (`table annulment <party>` gives the result: rejected, annulled in part or in full)")
    if pt.is_ocr(pdf, text):
        print(pt.OCR_TEXT)
    if pt.is_scan(text):
        print("SCAN WITHOUT TEXT: this PDF has no usable text layer. Read its pages as images (pdftoppm -r 110 -png), or give the "
              "user the link.")
    elif bare := pt.textless_pages(pdf, text):
        more = f" and {len(bare) - 30} more" if len(bare) > 30 else ""
        print(f"PAGES WITHOUT TEXT: PDF page {', '.join(map(str, bare[:30]))}{more} (scanned pages or maps). Their content is "
              "missing below: look at them as images (pdftoppm -r 110 -png -f N -l N).")
    return pdf, text


# ---------------------------------------------------------------------------
# Commands


def cmd_cases(a: argparse.Namespace) -> None:
    cases, words = case_list(), " ".join(a.words)
    hits = named(words, cases) if norm(words) else cases
    if a.data:
        try:
            found = json.loads(page(KEYWORD + urllib.parse.quote(a.data[:125])))
            nos = {inline(x["caseno"]) for x in found}
        except (ValueError, KeyError, TypeError):
            raise SystemExit("The keyword search did not return its usual JSON: has the site changed?")
        hits = [c for c in hits if c["no"] in nos]
        print(f"ICSID's keyword search in the case data (not in the documents) for: {a.data}")
    hits = [c for c in hits if (not a.pending or c["status"] == "Pending") and (not a.since or c["registered"][:4] >= str(a.since))
            and (not a.until or c["registered"][:4] <= str(a.until))]
    hits.sort(key=lambda c: c["registered"], reverse=True)
    for c in hits[:a.limit]:
        print(line(c))
    if any(c["status"] == "Pending" for c in hits):
        note("\"pending\" is ICSID's status for the case as a whole: the award may be rendered, with an annulment pending. See `case`.")
    print(f"\n{len(hits)} cases" + (f", the {a.limit} newest shown: raise --limit" if len(hits) > a.limit else "") + ".")
    if not hits:
        note("Words of the command are looked for in the parties' names; for a treaty, an arbitrator, a nationality or a sector use "
             f"--data. {NOT_FOUND}")


KEEP = ("Claimant", "Respondent", "Date Registered", "Date of Constitution", "President", "Sole", "Arbitrator", "Member", "Conciliator",
        "Seat", "Status", "Outcome", "Applicant")


def cmd_case(a: argparse.Namespace) -> None:
    c = load_case(resolve_case(a.case, case_list()))
    if a.json:
        print(json.dumps(c, ensure_ascii=False, indent=1))
        return
    print(f"{c['title']}\nCase page: {case_url(c)}")
    kinds = Counter(d["type"] for d in c["docs"])
    if a.docs:
        for k in DOC_TYPES if a.docs == "all" else [a.docs]:
            if kinds[k]:
                print(f"\n{DOC_TYPES[k]} ({k}):\n" + "\n".join(doc_line(d) for d in c["docs"] if d["type"] == k))
        if not c["docs"]:
            print("\n" + no_docs(c))
        elif a.docs != "all" and not kinds[a.docs]:
            print(f"\nNo documents of type {a.docs} on ICSID's site.")
        return
    if a.history:
        for when, what in c["history"]:
            print(f"  {when} | {what}" if what else f"\n{when}")
        return
    print()
    for k, v in c["fields"].items():
        print(f"{k}: {v}")
    for p in c["proceedings"]:
        print(f"\n{p['name']}")
        group = ""
        for g, k, v in p["rows"]:
            # the site puts language, status and outcome under this heading too
            party = g.startswith("Party Representatives") and k.startswith(("Claimant", "Respondent", "Applicant"))
            if not v or not a.full and (party or g.startswith("Initial") or not k.startswith(KEEP)):
                continue
            if g != group and (a.full or g.startswith("Composition")):
                print(f"  {g}")
            group = g
            print(f"  {k}: {v}")
    print("(Counsel, languages and replaced arbitrators: --full. Dated history: --history)" if not a.full else "")
    if not c["docs"]:
        print("\n" + no_docs(c))
        return
    main = [k for k in ("award", "decision", "opinion") if kinds[k]]
    for k in main:
        print(f"\n{DOC_TYPES[k]} on ICSID's site:\n" + "\n".join(f"{doc_line(d)} | {d['proceeding']}" for d in c["docs"] if d["type"] == k))
    if not kinds["award"]:
        print("\nNO AWARD on ICSID's site. " + ("The case is pending." if c["status"] == "Pending" else "It may be public elsewhere (italaw)."))
    if e := elsewhere(c):
        print("\n" + e)
    if rest := ", ".join(f"{k} ({kinds[k]})" for k in DOC_TYPES if k not in main and kinds[k]):
        print(f"\nAlso: {rest}. List them with --docs <type> or --docs all.")


BARE = ("CHECK THE NUMBERS: they have no full stop here, so they may be footnotes or line numbers instead of paragraphs. Look at the "
        "page before citing one.")


def cmd_get(a: argparse.Namespace) -> None:
    pdf, text = open_doc(a, a.case)
    out = cache_dir() / "docs" / (pdf.stem + ".2.txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    print(f"PDF:  {pdf}\nText: {out}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if last := pt.chapter_numbered(text):
        print(f"Paragraphs numbered by chapter, up to {last}: ask for them as `para <case> 4.12`, one at a time.")
    else:
        print(pt.numbering(text))
        other_language(a, text)
        if pt.bare_numbers(text):
            print(BARE)


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para CASE 55` or, with --file, `para 55`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the case and the numbers (put a name of several words in quotation marks); with --file, the numbers only.")


def cmd_para(a: argparse.Namespace) -> None:
    query, spec = split_target(a)
    dotted = re.fullmatch(r"\d+(\.\d+)+", spec)
    wanted = [] if dotted else pt.ranges(spec)
    _, text = open_doc(a, query)
    if dotted:
        print("\n" + pt.dotted_text(text, spec))
    if wanted and (last := pt.chapter_numbered(text)):
        raise SystemExit(f"This document numbers its paragraphs by chapter, up to {last}: ask for them as 4.12, one at a time.")
    if wanted and pt.bare_numbers(text):
        print(BARE)
    for i, (lo, hi) in enumerate(wanted):
        print("\n" + pt.para_text(text, lo, hi, part=a.part, note=not i))
    if wanted and not a.part:
        other_language(a, text)


def cmd_page(a: argparse.Namespace) -> None:
    query, spec = split_target(a)
    wanted = pt.ranges(spec)
    _, text = open_doc(a, query)
    pages, printed = text.split("\f"), pt.printed_pages(text)
    for lo, hi in wanted:
        for n in range(lo, min(hi, lo + 19) + 1):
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
        raise SystemExit("Give the case and the phrase (put a name of several words in quotation marks); with --file, the phrase only.")
    _, text = open_doc(a, None if a.file else a.target[0])
    n, found = pt.excerpts(text, phrase, 10 ** 6, heads=True)
    ex, groups = pt.spread(found, a.limit)
    print(f"\n{pt.times(n)} of {phrase!r} in this document, in {len(found)} paragraph{'s' * (len(found) != 1)} or page{'s' * (len(found) != 1)}"
          + (f"; {len(ex)} shown, spread over the headings (--limit N shows more):" if len(found) > len(ex) else ":"))
    for g in groups[:40]:
        print(f"    {g}")
    for x in ex:
        print(f"  - {x}")
    if ex:
        note("[under: ...] is the nearest heading above, guessed from the layout. Read upwards before you say whose view it is.")
    else:
        note("only this form of the words was looked for: try another form, one word of it, or the document's language.")


def cmd_table(a: argparse.Namespace) -> None:
    s = page(TABLES + a.topic)
    rows = [re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", r) for t in re.findall(r"(?is)<table.*?</table>", s)
            for r in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", t)]
    if not rows:
        raise SystemExit("The table has another form than expected: has the site changed?")
    words, out = norm(" ".join(a.words)).split(), []
    for cells in rows:
        text = " | ".join(x for c in cells if (x := inline(c)))
        if text and all(w in norm(text) or STATES.get(w, w) in norm(text) for w in words) and not norm(text).startswith("case name"):
            out.append(text + (" [PDF linked]" if any(FILES in c for c in cells) else ""))
    print(f"{TOPICS[a.topic]}, the Secretariat's table: {SITE}{TABLES}{a.topic}\nColumns: {' | '.join(filter(None, map(inline, rows[0])))}")
    for x in out[:a.limit]:
        print(f"- {x}")
    print(f"{len(out)} rows" + (f", {a.limit} shown: raise --limit or add a word" if len(out) > a.limit else "")
          + ". A summary by the Secretariat: read the decision before relying on it. A dash or _ for the result: the table gives none. "
          "[PDF linked]: ICSID's table links the PDF; other decisions may be on the site too, so look at `case`.")


def cmd_status(a: argparse.Namespace) -> None:
    docs = list((cache_dir() / "docs").glob("*.pdf"))
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; "
          f"pages are kept {PAGE_TTL // 3600} hours (--refresh fetches again)")
    for host, url in ((SITE[8:], SITE + "/robots.txt"), (FILES, PROBE)):
        try:
            request(url, timeout=20)
            print(f"{host}: answers")
        except SystemExit as e:
            print(f"{host}: {e}")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ignore the cache")
    doc = argparse.ArgumentParser(add_help=False)
    doc.add_argument("--doc", type=int, help="the [N] in `case`")
    doc.add_argument("--type", choices=list(DOC_TYPES))
    doc.add_argument("--match", help='words of the title, date or proceeding ("jurisdiction", "annulment")')
    doc.add_argument("--lang", help="en, es or fr; the original, English first, if left out")
    doc.add_argument("--file", help="a PDF the user downloaded, instead of a case")
    doc.add_argument("--bulk", action="store_true", help="go past the hourly download limit; ask the user first")
    ap = argparse.ArgumentParser(prog="icsid.py", description="ICSID cases")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *parents):
        p = sub.add_parser(name, parents=[common, *parents], help=help_)
        p.set_defaults(fn=fn)
        return p

    p = add("cases", cmd_cases, "the list of cases")
    p.add_argument("words", nargs="*", help="words of the parties' names")
    p.add_argument("--data", metavar="WORDS", help="ICSID's keyword search in the case data: treaty, arbitrator, nationality, sector")
    p.add_argument("--pending", action="store_true")
    p.add_argument("--since", type=int, metavar="YEAR", help="registered in this year or later")
    p.add_argument("--until", type=int, metavar="YEAR")
    p.add_argument("--limit", type=int, default=40)
    p = add("case", cmd_case, "one case: its data and documents")
    p.add_argument("case")
    p.add_argument("--docs", choices=[*DOC_TYPES, "all"], help="list the documents of a type")
    p.add_argument("--full", action="store_true", help="every field, counsel included")
    p.add_argument("--history", action="store_true", help="the dated steps of the procedure")
    p.add_argument("--json", action="store_true")
    p = add("get", cmd_get, "download a document and its text", doc)
    p.add_argument("case", nargs="?")
    p = add("para", cmd_para, "print numbered paragraphs", doc)
    p.add_argument("target", nargs="+", metavar="CASE 55-58")
    p.add_argument("--part", type=int, default=0, help="another numbered part of the same PDF, as `get` lists them")
    p = add("page", cmd_page, "print pages of the PDF", doc)
    p.add_argument("target", nargs="+", metavar="CASE 40-42")
    p = add("grep", cmd_grep, "passages with a phrase in one document", doc)
    p.add_argument("target", nargs="+", metavar="CASE phrase")
    p.add_argument("--limit", type=int, default=10)
    p = add("table", cmd_table, "the Secretariat's table of decisions on a topic")
    p.add_argument("topic", choices=list(TOPICS))
    p.add_argument("words", nargs="*", help="only rows with these words")
    p.add_argument("--limit", type=int, default=40)
    add("status", cmd_status, "version, cache, and whether ICSID's hosts answer")
    ap.commands = sub.choices
    return ap


def main(argv: list[str] | None = None) -> int:
    global REFRESH
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap, argv = build_parser(), sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ap.commands:  # options may stand anywhere, also between the case and the number
        a = ap.commands[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = ap.parse_args(argv)
    REFRESH = a.refresh
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
