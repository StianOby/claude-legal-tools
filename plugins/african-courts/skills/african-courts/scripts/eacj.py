"""The East African Court of Justice, from its own site: the filters of its Case
Search page, and the pages of the cases. The site has no other open list, and
most judgments are scans. How it behaves: docs/african-courts.md in the repo.
"""
from __future__ import annotations

import datetime
import hashlib
import html
import json
import re
import urllib.parse

import pdf_text as pt
import reader
import sources as src
from sources import EACJ, Doc, tidy

SITE = "https://www.eacj.org"
SEARCH = f"{SITE}/?page_id=4821"
STATES = {"Uganda": "uganda", "Kenya": "kenya", "Tanzania": "tanzania", "Rwanda": "rwanda", "Burundi": "burundi", "South Sudan": "south-sudan",
          "Democratic Republic of the Congo": "the-democratic-republic-of-congo-drc", "Somalia": "somalia", "East African Community": "east-african-community"}
_MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


def _plain(markup: str) -> str:
    return html.unescape(tidy(re.sub(r"<[^>]+>", " ", markup or "")))


def day(s: str) -> str:
    """"27th, November 2026" in the list, "November 27, 2026" on a case's page."""
    m = re.search(r"(\d{1,2})\w*,?\s+([A-Za-z]+),?\s+(\d{4})", s) or re.search(r"(?P<m>[A-Za-z]+)\s+(?P<d>\d{1,2}),?\s+(?P<y>\d{4})", s)
    if not m:
        return ""
    d, month, y = (m["d"], m["m"], m["y"]) if "m" in m.groupdict() else m.groups()
    try:
        return datetime.date(int(y), _MONTHS[month.lower()], int(d)).isoformat()
    except (KeyError, ValueError):
        return ""


def key(slug: str) -> str:
    """A short id made from the page's address, the same in every session."""
    return "ea" + hashlib.sha1(slug.encode()).hexdigest()[:8]


def _remember(rows: list[list[str]]) -> None:
    p = reader.cache_dir() / "eacj-ids.json"
    try:
        known = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    if new := {key(r[0]): r for r in rows if known.get(key(r[0])) != r}:
        reader.write(p, json.dumps(known | new, ensure_ascii=False))


def ask(**filters) -> list[list[str]]:
    """[[page's name, title, date]] of the cases that pass the site's own filters; all of them, 100 at a time."""
    query = "".join(f"&fwp_{k}={urllib.parse.quote_plus(v)}" for k, v in sorted(filters.items()) if v)

    def make() -> list[list[str]]:
        out: list[list[str]] = []
        page, total = 1, 1
        while len(out) < total:
            text = src._raw(f"{SEARCH}{query}&fwp_per_page=100&fwp_paged={page}").decode("utf-8", "replace")
            count = re.search(r'"total_rows":(\d+)', text)
            table = text[text.find("facetwp-template"):]
            rows = [[c, _plain(t), day(_plain(d))] for c, t, d in re.findall(r"(?s)<tr>\s*<td>\d+</td>.*?cases=([\w%-]+)\"[^>]*>(.*?)</a>.*?<td[^>]*>(.*?)</td>", table)]
            total = int(count[1]) if count else -1
            if total < 0 or total and not rows:
                raise SystemExit(src.COULD_NOT.format("the East African Court's search did not answer in the form expected.", SEARCH))
            out += rows
            page += 1
        return out
    got = src.kept("eacj-" + hashlib.sha1(query.encode()).hexdigest()[:14], make)
    _remember(got)
    return got


_NO = re.compile(r"(?i)\b(ref(?:erence)?s?\b\.?|applications?|appeals?|taxation(?: (?:causes?|references?|rulings?))?|claims?|case stated|advisory opinion|petition)\s*(?:request\s*)?"
                 r"(?:nos?\b\.?)?\s*(\d{1,3})(?:\s*(?:&|and|,)\s*\d{1,3})*\s*(?:of|/)\s*(20\d\d)")


def numbers(text: str) -> list[tuple[str, int, str]]:
    """The case's own numbers, [("reference", 7, "2015")]; not those that it arises from."""
    own = re.split(r"(?i)\(?\s*arising (?:from|out)", text)[0]
    return [("taxation" if "taxation" in w.lower() else "reference" if w.lower().startswith("ref") else re.sub(r"s$", "", w.lower().split()[0]), int(n), y) for w, n, y in _NO.findall(own)]


def brief(row: list[str]) -> Doc:
    slug, title, date = row
    return Doc(id=key(slug), court=EACJ, numbers=[], date=date, kind="Decision" if date else "No date of delivery: pending, or not filled in", name=title, files={},
               more={"slug": slug, "address": f"{SITE}/?cases={slug}"})


def _fields(table: str) -> dict[str, str]:
    return {_plain(a): b for a, b in re.findall(r"(?s)<tr>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>", table)}


def documents(d: Doc) -> list[Doc]:
    """The case's page in full: a Doc for each of its judgments, at first instance and on appeal, or one without a file."""
    def make() -> dict:
        text = src._raw(d.more["address"]).decode("utf-8", "replace")
        body = text[text.find("entry-content"):].split("<!-- .entry-content -->")[0]
        if len(text) < 2000 or "entry-content" not in text:
            raise SystemExit(src.COULD_NOT.format("the case's page was not in the form expected.", d.more["address"]))
        if "Case Number" not in body:  # a pending case: free text, with the number in the title
            files = [html.unescape(x) for x in re.findall(r"href=[\"']([^\"']+\.pdf)", body, re.I)]
            return {"no": "", "summary": _plain(body.partition(">")[2]), "respondent": "", "complainant": "", "filed": "", "countries": "", "subjects": "", "articles": "",
                    "judgments": [["Document on the page of a pending case", files, "", "", ""]] if files else []}
        head, *parts = re.split(r"(?s)<h4>\s*((?:First Instance|Appeal) Judgment)\s*</h4>", body)
        f = _fields(head)
        out = {"no": _plain(f.get("Case Number", "")), "summary": _plain(f.get("Summary", "")), "respondent": _plain(f.get("Respondent", "")), "complainant": _plain(f.get("Complainant", "")),
               "filed": day(_plain(f.get("Date filed", ""))), "countries": _plain(f.get("Countries", "")), "subjects": _plain(f.get("Keyword", "")),
               "articles": "; ".join(_plain(x) for x in re.findall(r"(?s)<a[^>]*>(.*?)</a>", f.get("Treaty Article", ""))), "judgments": []}
        for what, table in zip(parts[::2], parts[1::2]):
            f = _fields(table)
            files = [html.unescape(x) for x in re.findall(r"href=[\"']([^\"']+\.pdf)", table, re.I)]
            verdict = _plain(f.get("Verdict", ""))
            if files or verdict:
                out["judgments"].append([what, files, day(_plain(f.get("Date delivered", ""))), verdict, _plain(f.get("Quorum", ""))])
        return out
    m = src.kept(f"eacj-{d.id}", make)
    out = []
    for i, (what, files, date, verdict, quorum) in enumerate(m["judgments"], 1):
        kind = {"First Instance Judgment": "Decision of the First Instance Division", "Appeal Judgment": "Decision of the Appellate Division"}.get(what, what)
        out.append(Doc(id=d.id if i == 1 else f"{d.id}.{i}", court=EACJ, numbers=[], date=date or d.date, kind=kind, name=d.name,
                       files={"en" if not k else f"en{k + 1}": x for k, x in enumerate(files)}, states=[m["respondent"]], more={**d.more, **m, "verdict": verdict, "quorum": quorum}))
    return out or [Doc(id=d.id, court=EACJ, numbers=[], date=d.date, kind="No judgment on the case's page", name=d.name, files={}, states=[m["respondent"]], more={**d.more, **m, "verdict": "", "quorum": ""})]


def by_id(x: str) -> Doc | None:
    """The case, or its judgment on appeal ("ea12345678.2")."""
    base, _, part = x.partition(".")
    try:
        row = json.loads((reader.cache_dir() / "eacj-ids.json").read_text(encoding="utf-8")).get(base)
    except (OSError, ValueError):
        row = None
    if not row:  # from another session: the whole list, ten requests
        row = next((r for r in ask() if key(r[0]) == base), None)
    if not row:
        return None
    return next((d for d in documents(brief(row)) if d.id == x), None) if part else brief(row)


OPENED = 12  # pages opened to find one number


def _own(row: list[str]) -> list[tuple[str, int, str]]:
    """The number in a case's title, or in the address of its page."""
    return numbers(row[1]) or numbers(re.sub(r"-+", " ", row[0]))


def by_number(no: tuple[str, int, str]) -> list[Doc]:
    """The cases with this number of their own. The site's search by number does not work (it does not find Reference No. 1
    of 2007), and most decided cases are listed without one. A pending entry has it, and the parties, whose names lead on."""
    rows = ask()
    hits = [x for x in rows if no in _own(x)]
    if any(x[2] for x in hits):
        return [brief(x) for x in hits if x[2]]
    names = {w for x in hits for w in re.findall(r"[^\W\d_]{4,}", _NO.sub(" ", re.split(r"(?i)\bvs?\b\.?", x[1])[0])) if pt.norm(w) not in _COMMON}
    if names:
        maybe = [x for x in rows if x[2] and not _own(x) and any(re.search(rf"(?i)\b{re.escape(w)}\b", x[1]) for w in names)]
    else:  # decided cases without a number, from the years that such a number is likely to be decided in
        maybe = [x for x in rows if x[2] and not _own(x) and 0 <= int(x[2][:4]) - int(no[2]) <= 2]
        maybe.sort(key=lambda x: x[2])
    out = [brief(x) for x in maybe[:OPENED] if no in numbers(documents(brief(x))[0].more["no"])]
    if not out and len(maybe) > OPENED:
        reader.note(f"{len(maybe) - OPENED} more decided cases without a number in the site's list were not opened: the case can be among them.")
    return out or [brief(x) for x in hits]


_COMMON = set("attorney general republic uganda kenya tanzania rwanda burundi south sudan united east african community secretary others other another limited company state".split())


CUT = 100  # the site's text search keeps its 200 best, drafts included, and applies the other filters afterwards


def _slug(words: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", pt.norm(words)).strip("-")


def tagged(words: str) -> list[str]:
    """The page names of the cases that have these words as a keyword of the site's, such as "Rule of Law"; empty when it has no such keyword."""
    def make() -> list[str]:
        out: list[str] = []
        for page in range(1, 13):  # five on each
            text = src._raw(f"{SITE}/?keywords={_slug(words)}&paged={page}").decode("utf-8", "replace")
            new = [c for c in re.findall(r"(?s)<h2 class=\"entry-title\"><a href=\"[^\"]*[?&]cases=([\w%-]+)\"", text) if c not in out]
            out += new
            if not new or "paged=" not in text:
                break
        return out
    return src.kept(f"eacj-tag-{_slug(words)[:60]}", make) if _slug(words) else []


def search(words: str, where: str = "", division: str = "", tags_only: bool = False) -> tuple[list[Doc], set[str], bool]:
    """(cases, the ids of those that have the words as a keyword, whether the site cut its hits off)."""
    limits = {"countrydropdown": where, "courttype": division}
    if not words:
        return [brief(r) for r in ask(**limits)], set(), False
    tags = set(tagged(words))
    hits = [] if tags_only else ask(textsearch=words, **limits)
    cut = not tags_only and len(ask(textsearch=words) if where or division else hits) >= CUT
    rows = {r[0]: r for r in hits}
    if tags or cut:  # the filters without words are not cut off: so titles and keywords can be searched in full
        for r in ask(**limits):
            if r[0] in tags or cut and src.same_words(words, r[1]):
                rows[r[0]] = r
    return [brief(r) for r in rows.values()], {key(c) for c in tags}, cut


def by_words(words: str) -> list[Doc]:
    """The cases whose page has all the words: title, parties, number, summary."""
    return [brief(r) for r in ask(textsearch=words)]


def state(want: str) -> str | None:
    """The site's own name for a State; None when it lists none like it."""
    w = pt.norm(want)
    w = {"drc": "democratic republic of the congo", "congo": "democratic republic of the congo", "dr congo": "democratic republic of the congo", "eac": "east african community"}.get(w, w)
    return next((v for k, v in STATES.items() if pt.norm(k) == w), None)
