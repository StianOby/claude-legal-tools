#!/usr/bin/env python3
"""
new_editions.py - which books in a bibliography have a newer edition?

Reads one book per line, `surname | title | year`, from a file or stdin and
looks each up in the union catalogue of the Norwegian academic libraries (the
data behind Oria; foreign books too). The surname is that of one author or
editor. No login, standard library only.

    python new_editions.py books.txt
    python new_editions.py - <<'END'
    Craig | The Evolution of EU Law | 2011
    Skoghøy | Tvisteløsning | 2017
    END

Per book: NEWER (with the later editions), no newer edition found, NOT FOUND
(the catalogue has no such book by that name and title), or ERROR.
Exit code: 0, or 2 if any line was malformed or any lookup failed.

A record counts as the same work when the person matches and the main title
(before the colon) or the full title is the same, so an edition that changed
its title is missed, as is one that no longer names the person given.
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

API = "https://bibsys.alma.exlibrisgroup.com/view/sru/47BIBSYS_NETWORK"
# The plugin's version (plugin.json); tests/kildesjekk checks that they agree.
VERSION = "1.13.0"
USER_AGENT = f"kildesjekk-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"
PAGE, MAX_PAGES = 50, 4
MARC = "{http://www.loc.gov/MARC21/slim}"
SRW = "{http://www.loc.gov/zing/srw/}"

_ORDINALS = {w: n for n, words in enumerate((
    "first første erste", "second andre annen zweite", "third tredje dritte",
    "fourth fjerde vierte", "fifth femte fünfte", "sixth sjette sechste",
    "seventh sjuende syvende siebte", "eighth åttende achte",
    "ninth niende neunte", "tenth tiende zehnte", "eleventh ellevte",
    "twelfth tolvte", "thirteenth", "fourteenth", "fifteenth", "sixteenth",
    "seventeenth", "eighteenth", "nineteenth", "twentieth"), 1)
    for w in words.split()}


def norm(text: str) -> str:
    """Lower case, no accents or punctuation, no leading article; '&' and
    the words for 'and' dropped."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"['’]", "", text)
    words = [w for w in re.findall(r"\w+", text) if w not in ("and", "og", "und")]
    if len(words) > 1 and words[0] in ("the", "a", "an"):
        words = words[1:]
    return " ".join(words)


def titles(title: str, surname: str) -> set:
    """The forms a title is compared in: full, and main title only. "Brownlie's
    principles ..." also counts as "Principles ..." when Brownlie is cited."""
    forms = {norm(title), norm(title.split(":")[0])}
    own = norm(surname) + "s "
    forms |= {f[len(own):] for f in forms if f.startswith(own)}
    return forms - {""}


def edition_number(statement: str) -> int | None:
    m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", statement)
    if m:
        return int(m.group(1))
    return next((_ORDINALS[w] for w in re.findall(r"\w+", statement.casefold())
                 if w in _ORDINALS), None)


def parse_record(rec) -> dict | None:
    """One MARC record, or None when it is not a book with a year."""
    if (rec.findtext(MARC + "leader") or "")[7:8] != "m":
        return None
    f008 = next((c.text or "" for c in rec.findall(MARC + "controlfield")
                 if c.get("tag") == "008"), "")

    def field(tag, codes):
        for df in rec.findall(MARC + "datafield"):
            if df.get("tag") == tag:
                text = " ".join((s.text or "").strip() for s in df
                                if s.get("code") in codes)
                if text:
                    return text
        return ""

    year = (re.search(r"\d{4}", field("264", "c") or field("260", "c"))
            or re.match(r"\d{4}", f008[7:11]))
    if not year:
        return None
    main, sub = field("245", "a").strip(" /:."), field("245", "b").strip(" /:.")
    statement = field("250", "ab").strip(" /")
    return {
        "title": f"{main} : {sub}" if sub else main,
        "year": int(year.group()),
        "edition": statement,
        "number": edition_number(statement),
        "online": f008[23:24] in ("o", "s"),
        "publisher": (field("264", "b") or field("260", "b")).strip(" ,:"),
        "isbn": (field("020", "a").split() or [""])[0],
    }


def fetch(surname: str, title: str) -> list:
    """All the catalogue's books with this person and these title words."""
    query = 'alma.creator all "%s" and alma.title all "%s"' % (
        re.sub(r'["\\]', " ", surname).strip(),
        " ".join(w for w in re.findall(r"[\w'’-]+", title.split(":")[0])
                 if w.casefold() not in ("and", "og", "und")))
    out = []
    for page in range(MAX_PAGES):
        url = API + "?" + urllib.parse.urlencode({
            "version": "1.2", "operation": "searchRetrieve",
            "recordSchema": "marcxml", "maximumRecords": PAGE,
            "startRecord": page * PAGE + 1, "query": query})
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=40) as resp:
            root = ET.fromstring(resp.read())
        total = root.findtext(SRW + "numberOfRecords")
        if total is None:
            raise ValueError("unexpected answer from the catalogue")
        out += [r for r in map(parse_record, root.iter(MARC + "record")) if r]
        if (page + 1) * PAGE >= int(total):
            return out
    raise ValueError(f"{total} records match; give a fuller title")


def newer(records: list, surname: str, title: str, year: int):
    """None when no record is the cited work, else its later editions."""
    wanted = titles(title, surname)
    same = [r for r in records if wanted & titles(r["title"], surname)]
    if not same:
        return None
    # E-books are often numbered on their own ("1. utgave" of a book in its
    # 6th), and a reprint repeats its number: a later record only counts if its
    # number is above those already out in the cited year.
    known = max((r["number"] or 1 for r in same if r["year"] <= year), default=0)
    later = [r for r in same if r["year"] > year
             and (r["number"] is None or r["number"] > known)]
    later = [r for r in later if not r["online"]] or later
    unique = {}
    for r in sorted(later, key=lambda r: r["year"], reverse=True):
        unique.setdefault((r["year"], r["number"]), r)
    return list(unique.values())


def parse_line(line: str):
    parts = [p.strip() for p in line.split("|")]
    if len(parts) != 3 or not all(parts) or not re.fullmatch(r"\d{4}", parts[2]):
        raise ValueError("expected: surname | title | year")
    return parts[0], parts[1], int(parts[2])


def check(line: str):
    """(failed, text to print) for one input line."""
    try:
        surname, title, year = parse_line(line)
        found = newer(fetch(surname, title), surname, title, year)
    except Exception as exc:  # malformed line, network, XML
        return True, f"ERROR      {line}\n    {exc}"
    if found is None:
        return False, f"NOT FOUND  {line}"
    if not found:
        return False, f"no newer   {line}"
    out = [f"NEWER      {line}"]
    for r in found:
        notes = [] if r["edition"] else ["no edition statement: may be a reprint"]
        if r["online"]:
            notes.append("e-book record only: may be a reissue")
        out.append(f"    {r['year']} · {r['edition'] or '-'} · {r['title']} · "
                   f"{r['publisher'] or '?'} · ISBN {r['isbn'] or '?'}"
                   + "".join(f"  [{n}]" for n in notes))
    return False, "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[2])
    ap.add_argument("file", help="one 'surname | title | year' per line; - for stdin")
    args = ap.parse_args(argv)
    if args.file == "-":
        text = sys.stdin.read()
    else:
        with open(args.file, encoding="utf-8-sig") as fh:
            text = fh.read()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        ap.error("no books given")
    failed = 0
    with ThreadPoolExecutor(4) as pool:
        for bad, out in pool.map(check, lines):
            failed += bad
            print(out, flush=True)
    print(f"\n{len(lines)} book(s) looked up, {failed} failed.")
    return 2 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
