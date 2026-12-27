#!/usr/bin/env python3
"""pca.py - cases of the Permanent Court of Arbitration, read live from
pca-cpa.org and pcacases.com. Stdlib only; PDF text comes from `pdftotext`
(poppler) or else `pypdf`. How the sites behave, and why the skill may use
paths that robots.txt disallows: docs/pca.md in the repo. The condition is
that it is for research, never for crawling or mass lookup: hence GAP and
MAX_DOCS, and no option to go past them.

Cache layout (under the resolved cache dir):

  pages/<hash>.html      the case list and case pages (PAGE_TTL)
  docs/<name>.pdf|.txt   documents and their text (pages split by form feeds)
  downloads.log          times of the last hour's downloads
"""
from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import os
import re
import shlex
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
from pdf_text import norm  # noqa: E402
from source_text import SPACES, finish, mark_emphasis, mark_lists, mark_superscripts  # noqa: E402

SITE = "https://pca-cpa.org"
LIST = "/en/cases/"
SEARCH = "https://pcacases.com/web/api/cases/searchByCaseProfileAndDocumentContent"
USER_AGENT = "pca-skill/0.2.11 (+https://github.com/StianOby/claude-legal-tools)"
HOSTS = ("pca-cpa.org", "www.pca-cpa.org", "files.pca-cpa.org", "docs.pca-cpa.org", "pcacases.com", "www.pcacases.com")
PAGE_TTL = 86400
GAP = 1.0            # seconds between requests
MAX_DOCS = 40        # documents downloaded in an hour; no way past it
MAX_EXCERPTS = 10    # documents one search may open
# The search normally answers in about 5 s. When it is out of order it answers
# after 120 s with an empty list, whatever the query (2026-12-22), so it is
# given up before that, and an empty answer is tested with CONTROL.
SEARCH_TIMEOUT, SLOW = 60, 30
CONTROL = '"nine-dash line"'  # stands in the South China Sea award

# The site's document types -> the names used here, in the order shown.
DOC_TYPES = {
    "decision": "Award or other decision", "procedural": "Procedural Documents", "notice": "Notice of Arbitration",
    "written": "Written submission", "transcript": "Transcript/Minutes", "appointing": "Appointing Authority Actions",
    "press": "Press Release", "other": "Other", "image": "Image", "video": "Video", "audio": "Audio",
}
_TYPE_OF = {v: k for k, v in DOC_TYPES.items()}
# The case list's headings -> the names used here.
CASE_TYPES = {"inter-state": "Interstate", "investor-state": "Investor-state", "contract": "Contract-based", "other": "Other proceedings"}


# ---------------------------------------------------------------------------
# Cache, HTTP


def cache_dir() -> Path:
    if env := os.environ.get("PCA_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "pca"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "pca"
    else:
        p = Path.home() / ".cache" / "pca"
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


def absolute(url: str) -> str:
    """Percent-encode the path (some file names hold spaces or accents)."""
    u = urllib.parse.urlsplit(urllib.parse.urljoin(SITE, url))
    return urllib.parse.urlunsplit((u.scheme, u.netloc, urllib.parse.quote(u.path, safe="/%()&,;=+@!'~"), u.query, ""))


_last = 0.0
REFRESH = False


def request(url: str, timeout: int = 60, tries: int = 2) -> bytes:
    global _last
    url = absolute(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, tries + 1):
        time.sleep(max(0.0, _last + GAP - time.time()))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 405, 429):
                raise SystemExit(f"BLOCKED: HTTP {e.code} for {url}\nDo not retry or look for a way around it. Give the user "
                                 "this link; if they download the PDF, read it with --file.")
            if e.code < 500 or attempt == tries:
                raise SystemExit(f"HTTP {e.code} for {url}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if attempt == tries:
                raise SystemExit(f"Could not reach {url}: {e}")
        finally:
            _last = time.time()
    raise AssertionError


def page(path: str) -> str:
    """A page of pca-cpa.org, from the cache when younger than PAGE_TTL."""
    f = cache_dir() / "pages" / (hashlib.sha1(path.encode()).hexdigest()[:16] + ".html")
    if not REFRESH and _has_content(f) and time.time() - f.stat().st_mtime < PAGE_TTL:
        return f.read_text(encoding="utf-8", errors="replace")
    raw = request(path)
    _write(f, raw)
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# Markup -> text


def html_to_text(s: str) -> str:
    s = re.sub(r"(?s)<!--.*?-->|<(script|style)\b.*?</\1>", "", s)
    s = mark_superscripts(mark_emphasis(mark_lists(re.sub(r"\s+", " ", s))))
    s = re.sub(r"(?i)</t[dh]>\s*(?=<t[dh]\b)", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>|</?(p|div|h[1-6]|ul|ol|li|table|tr|hr)\b[^>]*>", "\n", s)
    s = finish(html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES))
    return re.sub(r"\n{2,}", "\n", re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", s))).strip()


def inline(s: str) -> str:
    """A title: one line, no emphasis markers."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s)).translate(SPACES)).strip()


# ---------------------------------------------------------------------------
# Cases


def parse_list(s: str) -> list[dict]:
    out, state, group = [], "pending", ""
    for m in re.finditer(r'(?s)<h[56] id="([^"]+)">(.*?)</h[56]>|<li><a href="(?:[^"]*/)?(\d+)/?">\s*\[([^\]]*)\]\s*(.*?)</a>', s):
        if m.group(1):
            state, group = ("concluded" if m.group(1).startswith(("past", "concluded")) else "pending"), inline(m.group(2))
        else:
            out.append({"id": m.group(3), "no": inline(m.group(4)), "title": inline(m.group(5)), "group": group, "state": state})
    return out


def case_list() -> list[dict]:
    out = parse_list(page(LIST))
    if not out:
        raise SystemExit(f"No cases found on {SITE}{LIST}: has the page changed?")
    return out


NOT_LISTED = ("The PCA lists only the cases whose parties have agreed to it, so this does not mean that there is no such case. "
              "Say so to the user.")
_NUMBER = re.compile(r"(?i)\s*(?:(?:pca|cpa)\s*)?(?:case|caso|affaire|aff\.)?\s*(?:cpa\s*)?(?:n[o\N{DEGREE SIGN}\N{MASCULINE ORDINAL INDICATOR}]\.?)?\s*"
                     r"((?:19|20)\d\d\s*[-/\u2010-\u2015]\s*\d{1,3}|aa\s*\d{3})(?:\s*/\s*aa\s*\d+)?\s*")


def resolve_case(query: str, cases: list[dict]) -> dict:
    """A case number in any form (2013-19, "PCA Case No. 2013-19", AA227) or
    words of the title."""
    if m := _NUMBER.fullmatch(query):
        want = re.sub(r"\s", "", norm(m.group(1))).replace("/", "-")
        for c in cases:
            have = re.findall(r"\d{4}-\d+|aa\d+", c["no"].lower())
            if want in have or re.sub(r"-0?(\d)$", r"-0\1", want) in have:
                return c
        raise SystemExit(f"No Case No. {m.group(1)} on the PCA's list. {NOT_LISTED}")
    words = [w for w in re.findall(r"\w+", norm(query)) if w not in ("v", "c", "the", "case", "arbitration", "and")]
    hit = [c for c in cases if words and all(re.search(r"\b" + re.escape(w), norm(c["title"])) for w in words)]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        raise SystemExit(f"No case title matches {query!r}. Try one party's name, or `cases <word>`. {NOT_LISTED}")
    raise SystemExit("More than one case matches; give the number:\n" + "\n".join(f"  {c['no']}  {c['title']}" for c in hit))


def parse_case(s: str) -> dict:
    """{title, description, fields, docs} of a case page."""
    title = re.search(r"(?s)<h1[^>]*>(.*?)</h1>(.*?)<h4>\s*Case information", s)
    if not title:
        raise SystemExit("The case page has another form than expected: has the site changed?")
    table, _, rest = s[title.end():].partition("<h4>Documents</h4>")
    fields = {inline(k): html_to_text(v) for k, v in
              re.findall(r"(?s)<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td?\s*(?:>|</tr>)", table)}
    docs, kind, seen = [], "", set()
    for m in re.finditer(r'(?s)<h6[^>]*>(.*?)</h6>|<div class="download-label">(.*?)</div>\s*<div class="download-links">(.*?)</div>', rest):
        if m.group(1) is not None:
            kind = inline(m.group(1))
            continue
        link = re.search(r'href="([^"]+)"', m.group(3))
        parts = [x.strip() for x in inline(m.group(3)).split("|")] + [""] * 4
        if not link or link.group(1) in seen:
            continue
        seen.add(link.group(1))
        docs.append({"n": len(docs) + 1, "type": _TYPE_OF.get(kind, "other"), "title": inline(m.group(2)),
                     "date": parts[1], "language": parts[2], "size": "" if "missing" in parts[3] else parts[3],
                     "url": html.unescape(link.group(1))})
    return {"title": inline(title.group(1)), "description": html_to_text(title.group(2)), "fields": fields, "docs": docs}


def load_case(c: dict) -> dict:
    return c | parse_case(page(f"{LIST}{c['id']}/"))


def doc_line(d: dict) -> str:
    return f"  [{d['n']}] {d['title']} | " + " | ".join(x for x in (d["date"], d["language"], d["size"]) if x)


# ---------------------------------------------------------------------------
# Documents


def download_brake() -> None:
    log, now = cache_dir() / "downloads.log", time.time()
    try:
        recent = [float(t) for t in log.read_text().split() if now - float(t) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= MAX_DOCS:
        wait = int((recent[-MAX_DOCS] + 3600 - now) / 60) + 1
        raise SystemExit(f"STOPPED: {MAX_DOCS} documents downloaded in the last hour, the limit for this skill (research "
                         f"lookups only). There is no way past it; documents already fetched still work. Next one in {wait} "
                         "min. Tell the user, and work with the documents the question needs most.")
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]).encode())


def fetch(url: str) -> tuple[Path, str]:
    u = urllib.parse.urlsplit(absolute(url))
    if u.hostname not in HOSTS:
        raise SystemExit(f"This document is on another site: {absolute(url)}\nGive the user the link.")
    path = urllib.parse.unquote(u.path)
    if m := re.search(r"\.(mp4|mp3|wav|m4a|zip|jpe?g|png|pptx?|docx?|xlsx?)$", path, re.I):
        raise SystemExit(f"A {m.group(1).lower()} file, which this script does not read. Give the user the link:\n{absolute(url)}")
    name = re.sub(r"[^\w.-]+", "_", Path(path).stem)[:80] + "-" + hashlib.sha1((u.netloc + path).encode()).hexdigest()[:6]
    pdf, txt = cache_dir() / "docs" / (name + ".pdf"), cache_dir() / "docs" / (name + ".txt")
    if REFRESH or not _has_content(pdf):
        download_brake()
        data = request(url, timeout=150)
        if b"%PDF" not in data[:1024]:
            raise SystemExit(f"Not a PDF. Give the user the link:\n{absolute(url)}")
        _write(pdf, data)
        txt.unlink(missing_ok=True)
    return pdf, text_of(pdf, txt)


def text_of(pdf: Path, txt: Path) -> str:
    if not _has_content(txt):
        _write(txt, pt.extract(pdf).encode("utf-8"))
    return txt.read_bytes().decode("utf-8", "replace")


_NOT_THE_AWARD = re.compile(r"\b(opinion|declaration of|dissent\w*|separate|concurring|opinion disidente|voto|letter|e-mail|carta|annex|"
                            r"appendix|appendices|map|press|translation|extracts?|summary|communication|stipulation)\b")


_AN_AWARD = re.compile(r"(final |partial |interim |first |second )*(award|laudo( \w+)?|sentence)\b.{0,40}?\b(incl\w*|encl\w*|with|and|y|et|avec|con)\b")


def not_the_award(title: str) -> bool:
    """By its title an opinion, a letter ... "Final Award Incl. Dissenting
    Opinions" is the award."""
    t = norm(title)
    return bool(_NOT_THE_AWARD.search(t)) and not _AN_AWARD.match(t)


def front_date(text: str, listed: str) -> str:
    """The dates on the first pages, when the PCA's list gives another one:
    11 of the 13 awards it dates 28 April 2004 in case 2001-02 are of other days."""
    month = "|".join("january february march april may june july august september october november december janvier février mars avril mai juin "
                     "juillet août septembre octobre novembre décembre enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())
    found = {}
    for m in re.finditer(rf"(?i)\b(\d{{1,2}})(?:st|nd|rd|th|er)?\s+(?:de\s+)?({month})\s+(?:de\s+)?(\d{{4}})\b|\b({month})\s+(\d{{1,2}}),?\s+(\d{{4}})\b",
                         "\f".join(text.split("\f")[:3])):
        day, mon, yr = (m[1], m[2], m[3]) if m[1] else (m[5], m[4], m[6])
        found.setdefault((int(day), yr), f"{int(day)} {mon} {yr}")
    own = re.match(r"(\d{1,2}) \w+ (\d{4})", listed or "")
    if not found or not own or (int(own[1]), own[2]) in found:
        return ""
    return "; ".join(list(found.values())[:4])


def example(a: argparse.Namespace, no: str, n: int) -> str:
    """The command to run next, ready to copy."""
    rest = getattr(a, "target", [])[1:]
    return "\nFor example: " + shlex.join([a.cmd, no, *rest, "--doc", str(n)])


def pick(case: dict, a: argparse.Namespace) -> dict:
    docs = case["docs"]
    if a.doc:
        if not 1 <= a.doc <= len(docs):
            raise SystemExit(f"Case {case['no']} has {len(docs)} documents." if docs else NO_DOCS.format(case["no"]))
        return docs[a.doc - 1]
    if not docs:
        raise SystemExit(NO_DOCS.format(case["no"]))
    words = norm(a.match or "").split()
    sel = [d for d in docs if d["type"] == (a.type or "decision")
           and all(w in norm(f"{d['title']} {d['date']} {d['language']}") for w in words)]
    if not (a.type or a.match):
        out = [d for d in sel if not_the_award(d["title"])]
        if out and len(out) < len(sel):
            sel = [d for d in sel if d not in out]
            print("Left out by title (ask with --doc N): " + "; ".join(f"[{d['n']}] {d['title']}" for d in out[:12]) + (" ..." if len(out) > 12 else ""))
    if len(sel) == 1:
        return sel[0]
    kinds = Counter(d["type"] for d in docs)
    shown = sel[:60]
    print("\n".join(map(doc_line, shown)) or "No match. The case has: " + ", ".join(f"{k} ({n})" for k, n in kinds.items()))
    more = f" ({len(sel) - len(shown)} more: narrow with --match)" if len(sel) > len(shown) else ""
    raise SystemExit(f"\n{len(sel) or 'No'} documents match{more}; choose one with --doc N, or by --type and --match."
                     + (example(a, case["no"], sel[0]["n"]) if sel else ""))


NO_DOCS = ("The PCA has published no documents in Case No. {}. Tell the user; do not fill the gap from memory. An award may be "
           "public elsewhere.")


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
        pdf, text = fetch(d["url"])
        print(f"PCA Case No. {case['no']}  {case['title']}\n{DOC_TYPES[d['type']]}: {d['title']} ({d['date']}, {d['language']})\n"
              f"URL: {absolute(d['url'])}")
        if d["type"] != "decision":
            print("NOT A DECISION: a document of the case; a party's submission states that party's view.")
        elif said := front_date(text, d["date"]):
            print(f"CHECK THE DATE: the PCA's list says {d['date']}, but the document's first pages have {said}. Cite the date on the document.")
        if d["type"] == "decision" and not_the_award(d["title"]):
            print("Listed among the decisions, but by its title an opinion, a letter, an annex or the like, not the award itself.")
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
# Search


def day(iso: str) -> str:
    return (iso or "")[:10]


SEARCH_FAILED = """SEARCH FAILED: the PCA's document search is not working now ({}).
This is NOT "no hits": say nothing about how many documents have the phrase. Tell the user that the search is down. Do not
repeat it now; one more try later is enough. Meanwhile, `cases` and `case` find candidates and `grep` searches one document at
a time; call the result a sample, not a search of the PCA's documents."""


def ask_search(params: dict) -> list[dict]:
    try:
        hits = json.loads(request(SEARCH + "?" + urllib.parse.urlencode(params), SEARCH_TIMEOUT, tries=1))
    except ValueError:
        raise SystemExit("The search did not return its usual JSON: has the site changed?")
    except SystemExit as e:
        if str(e).startswith("BLOCKED"):
            raise
        raise SystemExit(SEARCH_FAILED.format(str(e).split(" for https")[0].split("?")[0]))
    if not isinstance(hits, list):
        raise SystemExit("The search did not return its usual JSON: has the site changed?")
    return hits


def cmd_search(a: argparse.Namespace) -> None:
    query = " ".join(" ".join(a.query).split())
    if not norm(query):
        raise SystemExit("Give a word or phrase.")
    quoted = '"' in query
    sent = query if quoted or a.any_word else f'"{query}"'
    params = {"text": sent, "resultOrder": "date"}
    case = resolve_case(a.case, case_list()) if a.case else None
    if case:
        params["casenumber"] = case["no"]
    print(f"Asking the PCA's document search (normally a few seconds, given up after {SEARCH_TIMEOUT}) ...", flush=True)
    began = time.time()
    hits = ask_search(params)
    if not hits:
        if (took := time.time() - began) > SLOW:
            raise SystemExit(SEARCH_FAILED.format(f"an empty answer after {took:.0f} s"))
        if not ask_search({"text": CONTROL, "resultOrder": "date"}):
            raise SystemExit(SEARCH_FAILED.format(f"it does not find {CONTROL} either, which is in a published award"))
    seen, docs = set(), []
    for h in hits:
        url = h.get("attachment_download_link")
        if not url or url in seen or (case and h.get("case_number") != case["no"]):
            continue
        seen.add(url)
        docs.append({"no": h.get("case_number", ""), "case": inline(h.get("case_name") or ""), "title": inline(h.get("attachment_title") or ""),
                     "date": day(h.get("attachment_date", "")), "language": h.get("attachment_language") or "",
                     "type": _TYPE_OF.get(h.get("attachment_type_document"), "other"), "url": url})
    docs = [d for d in docs if (not a.since or d["date"][:4] >= str(a.since)) and (not a.until or d["date"][:4] <= str(a.until))]
    docs.sort(key=lambda d: d["date"], reverse=True)
    kinds = Counter(d["type"] for d in docs)
    want = a.type or (list(DOC_TYPES) if a.all_docs else ["decision"])
    sel = [d for d in docs if d["type"] in want]
    print(f"Sent to the PCA's document search: {sent}" + (f", Case No. {case['no']}" if case else ""))
    print(f"{len(docs)} documents: " + (", ".join(f"{k} {kinds[k]}" for k in DOC_TYPES if kinds[k]) or "none"))
    if a.any_word and " " in query and not quoted:
        note("--any: a document counts when it has ANY of the words.")
    if "'" in query or chr(0x2019) in query:
        other = query.replace("'", chr(0x2019)) if "'" in query else query.replace(chr(0x2019), "'")
        note(f"the search tells ' and {chr(0x2019)} apart. Search \"{other}\" too: most PDFs have {chr(0x2019)}.")
    if not docs:
        note("the search matches the exact words: no other word forms, and accents count. Try the plural, another form, a shorter "
             "phrase, or the language of the case (French, Spanish).")
    elif not sel:
        note(f"none of type {', '.join(want)}. Use --type or --all-docs for the rest; pleadings state a party's view.")
    shown = sel[:a.limit]
    print(f"\nShowing {len(shown)} of {len(sel)} ({', '.join(a.type) if a.type else 'all types' if a.all_docs else 'awards and other decisions'}), newest first:")
    phrase = None if a.any_word else (re.search(r'"([^"]+)"', query) or [None, query])[1]
    for i, d in enumerate(shown):
        print(f"\n{d['no']} | {d['date']} | {d['type']} | {d['language']} | {d['title']}\n  {d['case']}\n  {d['url']}")
        if phrase and i < min(a.excerpts, MAX_EXCERPTS):
            try:
                n, ex = pt.excerpts(fetch(d["url"])[1], phrase, a.occurrences or 10 ** 6, heads=True)
            except SystemExit as e:
                print(f"  - {e}")
                if str(e).startswith(("STOPPED", "BLOCKED")):
                    a.excerpts = 0
                continue
            for x in ex:
                print(f"  - {x}")
            if not n:
                print("  - not found in the extracted text (a footnote number inside the phrase, or a scan): try one word of it")
            elif n > len(ex):
                print(f"  ({pt.times(n)} in all" + ("; --occurrences 0 shows every paragraph)" if a.occurrences else ")"))
        elif a.excerpts and i == min(a.excerpts, MAX_EXCERPTS):
            print(f"  --- no excerpts from here on (--excerpts N opens more, at most {MAX_EXCERPTS}) ---")
    if case:
        found = {absolute(u) for u in seen}  # before --since and --until
        silent = [d for d in load_case(case)["docs"] if d["type"] == "decision" and absolute(d["url"]) not in found]
        if silent:
            print("\nDecisions in this case WITHOUT a hit. The PCA's index lacks some documents, so check the ones that matter with "
                  f"`grep {case['no']} --doc N <phrase>`:\n" + "\n".join(map(doc_line, silent)))
    if len(sel) > len(shown):
        print(f"\n{len(sel) - len(shown)} more: raise --limit, or narrow with --since, --case or a longer phrase.")


# ---------------------------------------------------------------------------
# Commands


def cmd_cases(a: argparse.Namespace) -> None:
    words = norm(" ".join(a.words)).split()
    cases = [c for c in case_list() if (not a.pending or c["state"] == "pending")
             and (not a.type or CASE_TYPES[a.type].lower() in c["group"].lower())
             and all(w in norm(f"{c['no']} {c['title']}") for w in words)]
    last = None
    for c in cases:
        if (head := f"{c['group']}, {c['state']}") != last:
            print(f"\n{head}")
            last = head
        print(f"  {c['no']:<9} {c['title']}")
    print(f"\n{len(cases)} cases. " + ("" if cases else f"The titles name the parties, not the treaty or the subject. {NOT_LISTED}"))


SHORT = ("Name(s) of Claimant(s)", "Name(s) of Respondent(s)", "Names of Parties", "Case status", "Type of case",
         "Subject matter or economic sector", "Procedural rules", "Treaty or contract", "Language of Proceeding",
         "Seat of Arbitration", "Arbitrator(s)", "Date of commencement", "Date of issue", "Additional notes")


def cmd_case(a: argparse.Namespace) -> None:
    c = load_case(resolve_case(a.case, case_list()))
    if a.json:
        print(json.dumps(c, ensure_ascii=False, indent=1))
        return
    print(f"PCA Case No. {c['no']}  {c['title']}\nCase page: {SITE}{LIST}{c['id']}/")
    kinds = Counter(d["type"] for d in c["docs"])
    if a.docs:
        for k in DOC_TYPES if a.docs == "all" else [a.docs]:
            if kinds[k]:
                print(f"\n{DOC_TYPES[k]} ({k}):\n" + "\n".join(doc_line(d) for d in c["docs"] if d["type"] == k))
        if not c["docs"] or a.docs != "all" and not kinds[a.docs]:
            print(f"\nNo documents of type {a.docs}.")
        return
    if c["description"]:
        print(f"\nThe PCA's description:\n{c['description']}")
    print()
    for k, v in c["fields"].items():
        if v and v != "-" and k != "Case number" and (a.full or k.startswith(SHORT)):
            print(f"{k}: " + v.replace("\n", "; "))
    if not a.full and any(k.startswith("Representatives") and v and v != "-" for k, v in c["fields"].items()):
        print("(Agents and counsel: --full)")
    if not c["docs"]:
        print("\n" + NO_DOCS.format(c["no"]))
        return
    print("\nAwards and other decisions:\n" + ("\n".join(doc_line(d) for d in c["docs"] if d["type"] == "decision") or "  none published"))
    rest = ", ".join(f"{k} ({kinds[k]})" for k in DOC_TYPES if k != "decision" and kinds[k])
    if rest:
        print(f"\nAlso: {rest}. List them with --docs <type> or --docs all.")


BARE = ("CHECK THE NUMBERS: they have no full stop here, so they may be footnotes or line numbers instead of paragraphs. Look at the "
        "page before citing one.")


def cmd_get(a: argparse.Namespace) -> None:
    pdf, text = open_doc(a, a.case)
    out = cache_dir() / "docs" / (pdf.stem + ".txt")
    if a.file:
        _write(out, text.encode("utf-8"))
    print(f"PDF:  {pdf}\nText: {out}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if last := pt.chapter_numbered(text):
        print(f"Paragraphs numbered by chapter, up to {last}: ask for them as `para <case> 4.12`, one at a time.")
    else:
        print(pt.numbering(text))
        if pt.bare_numbers(text):
            print(BARE)


def split_target(a: argparse.Namespace) -> tuple[str | None, str]:
    """`para CASE 55` or, with --file, `para 55`."""
    if len(a.target) == 1 and a.file:
        return None, a.target[0]
    if len(a.target) == 2:
        return a.target[0], a.target[1]
    raise SystemExit("Give the case and the numbers (put a title of several words in quotation marks); with --file, the numbers only.")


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
    words = a.target if a.file else a.target[1:]
    if not norm(" ".join(words)):
        raise SystemExit("Give the case and the phrase (put a title of several words in quotation marks); with --file, the phrase only.")
    phrase = " ".join(words)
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
        note("only this form of the words was looked for: try another form, or one word of it.")


def cmd_status(a: argparse.Namespace) -> None:
    docs = list((cache_dir() / "docs").glob("*.pdf"))
    try:
        times = [float(t) for t in (cache_dir() / "downloads.log").read_text().split()]
    except (OSError, ValueError):
        times = []
    recent = sum(time.time() - t < 3600 for t in times)
    print(f"{USER_AGENT}\nCache: {cache_dir()}\n{len(docs)} documents, {sum(p.stat().st_size for p in docs) / 1e6:.0f} MB; pages are "
          f"kept {PAGE_TTL // 3600} hours (--refresh fetches again)\nDownloads in the last hour: {recent} of {MAX_DOCS} "
          f"({datetime.now():%H:%M})")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--refresh", action="store_true", help="ignore the cache")
    doc = argparse.ArgumentParser(add_help=False)
    doc.add_argument("--doc", type=int, help="the [N] in `case`")
    doc.add_argument("--type", choices=list(DOC_TYPES))
    doc.add_argument("--match", help='words of the title, date or language ("jurisdiction", "2015")')
    doc.add_argument("--file", help="a PDF the user downloaded, instead of a case")
    ap = argparse.ArgumentParser(prog="pca.py", description="Cases of the Permanent Court of Arbitration")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *parents):
        p = sub.add_parser(name, parents=[common, *parents], help=help_)
        p.set_defaults(fn=fn)
        return p

    p = add("cases", cmd_cases, "the list of cases")
    p.add_argument("words", nargs="*", help="words of the title")
    p.add_argument("--pending", action="store_true")
    p.add_argument("--type", choices=list(CASE_TYPES))
    p = add("case", cmd_case, "one case: its data and documents")
    p.add_argument("case")
    p.add_argument("--docs", choices=[*DOC_TYPES, "all"], help="list the documents of a type")
    p.add_argument("--full", action="store_true", help="every field, agents and counsel included")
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
    p = add("search", cmd_search, "the PCA's full-text document search")
    p.add_argument("query", nargs="+")
    p.add_argument("--any", dest="any_word", action="store_true", help="any of the words, not the phrase")
    p.add_argument("--case")
    p.add_argument("--type", action="append", choices=list(DOC_TYPES))
    p.add_argument("--all-docs", action="store_true", help="every type of document")
    p.add_argument("--since", type=int, metavar="YEAR")
    p.add_argument("--until", type=int, metavar="YEAR")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--excerpts", type=int, nargs="?", const=5, default=0, metavar="N",
                   help=f"passages from the first N documents (default 5, at most {MAX_EXCERPTS})")
    p.add_argument("--occurrences", type=int, default=3, metavar="N", help="paragraphs shown per document (0 = all)")
    add("status", cmd_status, "cache and download count")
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
