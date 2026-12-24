#!/usr/bin/env python3
"""un_doc.py - UN documents, read live. So far: `views`, a search of the UN
treaty bodies' decisions on individual complaints (juris.ohchr.org). Stdlib
only. The site's robots.txt asks automated tools to stay away; the maintainer
allows research lookups, never crawling: hence MAX_SEARCHES, with no option to
go past it (docs/un-doc.md in the repo).

Cache: searches/<hash>.json (SEARCH_TTL), searches.log (the last hour's searches)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import juris  # noqa: E402

VERSION = "0.1.0"
USER_AGENT = f"un-doc-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"
MAX_SEARCHES = 20      # in an hour; no way past it
MAX_PAGES = 10         # of ten hits each, in one search
SEARCH_TTL = 86400
TYPES = dict(zip(("merits", "inadmissible", "admissible", "discontinued", "follow-up", "settlement"), juris.TYPES))


def day(text: str, last: bool = False) -> str:
    """"2015" or "2015-03-05" as an ISO date (a year: its first or last day)."""
    if re.fullmatch(r"\d{4}", text):
        text += "-12-31" if last else "-01-01"
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text}: give a year or YYYY-MM-DD")


def cache_dir() -> Path:
    if env := os.environ.get("UN_DOC_CACHE_DIR"):
        p = Path(env)
    elif env := os.environ.get("XDG_CACHE_HOME"):
        p = Path(env) / "un-doc"
    elif sys.platform == "win32" and (la := os.environ.get("LOCALAPPDATA")):
        p = Path(la) / "un-doc"
    else:
        p = Path.home() / ".cache" / "un-doc"
    p.mkdir(parents=True, exist_ok=True)
    return Path(os.path.realpath(p))


def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def search_brake() -> None:
    log, now = cache_dir() / "searches.log", time.time()
    try:
        recent = [float(t) for t in log.read_text().split() if now - float(t) < 3600]
    except (OSError, ValueError):
        recent = []
    if len(recent) >= MAX_SEARCHES:
        wait = int((recent[-MAX_SEARCHES] + 3600 - now) / 60) + 1
        raise SystemExit(f"STOPPED: {MAX_SEARCHES} searches in the last hour, the limit for this skill (research lookups "
                         f"only). There is no way past it; searches already made still work. Next one in {wait} min. Tell the user.")
    _write(log, "\n".join(f"{t:.0f}" for t in recent + [now]))


def find_views(words: str, filters: dict, pages: int) -> dict:
    key = json.dumps([juris.fold(words), {k: sorted(map(juris.fold, v)) if isinstance(v, list) else v
                                           for k, v in sorted(filters.items()) if v}])
    kept = cache_dir() / "searches" / (hashlib.sha256(key.encode()).hexdigest()[:20] + ".json")
    try:
        old = json.loads(kept.read_text(encoding="utf-8"))
        if time.time() - old["at"] < SEARCH_TTL and len(old["hits"]) >= min(old["total"], 10 * pages):
            return {**old, "cached": True}
    except (OSError, ValueError, KeyError):
        pass
    search_brake()
    got = juris.search(USER_AGENT, words, filters, pages)
    _write(kept, json.dumps({**got, "at": time.time()}, ensure_ascii=False))
    return {**got, "cached": False}


def cmd_views(a) -> None:
    words, filters = " ".join(a.words), {"committee": a.committee, "state": a.state, "issue": a.issue, "article": a.article,
                                        "since": a.since, "until": a.until, "type": TYPES.get(a.type)}
    if not words and not any(filters.values()):
        raise SystemExit("Give words, or at least one filter (--issue, --committee, --state, --article ...).")
    if a.article and len(a.committee) != 1:
        raise SystemExit("--article needs exactly one --committee: the articles are those of its convention.")
    if a.since and a.until and a.since > a.until:
        raise SystemExit("--since is later than --until.")
    pages = min(max(a.pages, 1), MAX_PAGES)
    try:
        r = find_views(words, filters, pages)
    except juris.Unknown as e:
        raise SystemExit(f"NO SUCH FILTER: {e}")
    except (juris.BlazorError, OSError) as e:
        raise SystemExit(f"SEARCH FAILED, which does not mean that there are no hits: {e}\nDo not retry more than once. "
                         f"Give the user the link to search themselves: {juris.BASE}{juris.FORM}")
    shown = r["hits"][:10 * pages]
    print(f"{r['total']} hits on juris.ohchr.org for: {r['details']}" + (" [from the cache]" if r["cached"] else
          f" [{r['seconds']} s, {r['requests']} requests]"))
    for i, h in enumerate(shown, 1):
        # The site lists every state involved (also the one of return), the respondent unmarked.
        several = "," in h["state"]
        who = f"{h['author']} | states: {h['state'].replace(',', ', ')}" if several else f"{h['author']} v. {h['state']}"
        print(f"[{i}] {who} | {h['committee']} {h['communication']} | {h['date']} | {h['type']}"
              + "".join(f" | {k}: {h[k]}" for k in ("issues", "articles")
                        if h[k] and not h[k].startswith("List of")))
        if a.links:
            print(f"    {juris.BASE}casedetails/{h['case']}/en-US" if h.get("case") else f"    {h['url']}")
    if len(shown) < r["total"]:
        print(f"[note] The first {len(shown)} of {r['total']}. Narrow the search before reading on (--issue, --article, "
              f"--committee, --state, --since), or --pages N (at most {MAX_PAGES}).")
    if any("," in h["state"] for h in shown):
        print("[note] Several states: not all are respondents. The case page and the decision say who is.")
    if words:
        print("[note] Full text: every word occurs somewhere in the document, not necessarily together.")
    if a.issue or a.article:
        print("[note] Index: some decisions have no subjects or articles entered, so this list can miss relevant ones.")


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="un_doc.py", description="UN documents")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("views", help="search the treaty bodies' decisions on individual complaints")
    v.add_argument("words", nargs="*", help="full text (slow: 20-30 s for common words)")
    v.add_argument("--issue", action="append", default=[], help="term of the site's subject index (fast), e.g. non-refoulement")
    v.add_argument("--committee", action="append", default=[], type=str.upper, choices=juris.COMMITTEES)
    v.add_argument("--state", action="append", default=[])
    v.add_argument("--article", action="append", default=[],
                   help='with one --committee: "7", "9(3)", "OP-ICCPR 5"; paragraphs below it are included')
    v.add_argument("--since", type=day, help="adopted on or after: a year or YYYY-MM-DD")
    v.add_argument("--until", type=lambda x: day(x, True), help="adopted on or before")
    v.add_argument("--type", choices=TYPES)
    v.add_argument("--pages", type=int, default=3, help=f"pages of ten hits (default 3, at most {MAX_PAGES})")
    v.add_argument("--links", action="store_true", help="show the links to the case pages (UN symbol, articles, subjects, documents)")
    v.set_defaults(run=cmd_views)
    a = p.parse_args(argv)
    a.run(a)


if __name__ == "__main__":
    main()
