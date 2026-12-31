"""The COMESA Court of Justice: the one table that its site has of its decisions
(some 40), with a PDF for each. docs/african-courts.md in the repo.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import re

import pdf_text as pt
import sources as src
from eacj import numbers
from sources import COMESA, Doc, tidy

PAGE = "https://comesacourt.org/court-decisions/"


def _read() -> list[dict]:  # the table can have the same row twice
    text = src._raw(PAGE).decode("utf-8", "replace")
    out = []
    for row in re.findall(r"(?s)<tr class=\"row-\d+\">(.*?)</tr>", text):
        cells = [html.unescape(tidy(re.sub(r"<[^>]+>", " ", c))) for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
        link = re.search(r'href="([^"]+)"', row)
        if link and len(cells) > 3:
            what, _, name = re.sub(r"[\ufffd\u2013\u2014]", "-", cells[0]).partition(" - ")
            if not name:
                what, name = "Decision", cells[0]
            out.append({"id": "co" + hashlib.sha1(f"{cells[0]}|{cells[1]}|{cells[3]}".encode()).hexdigest()[:8], "kind": what.strip(" -"), "name": tidy(name).strip(" -"),
                        "no": cells[1].strip(" -"), "date": cells[3] if re.fullmatch(r"\d{4}", cells[3]) else "", "url": html.unescape(link.group(1))})
    if not out:
        raise SystemExit(src.COULD_NOT.format("the COMESA Court's table was not in the form expected.", PAGE))
    return list({x["id"]: x for x in out}.values())


def decisions() -> list[Doc]:
    return [Doc(id=x["id"], court=COMESA, numbers=[x["no"]] if x["no"] else [], date=x["date"], kind=x["kind"], name=x["name"], files={"en": x["url"]}) for x in src.kept("comesa", _read)]


def by_number(no: tuple[str, int, str]) -> list[Doc]:
    return [d for d in decisions() if d.numbers and no in numbers(d.numbers[0])]


def by_words(words: str) -> list[Doc]:
    """By the parties' names and the number: there is nothing else to search."""
    return [d for d in decisions() if src.same_words(words, f"{d.name} {' '.join(d.numbers)} {d.kind}")]


def spelt_otherwise(words: str) -> list[Doc]:
    """The list spells one party in several ways (Agiliss, Agillis): those that by_words misses by a letter or two."""
    parts = lambda x: re.findall(r"\w+", pt.norm(x))  # noqa: E731
    exact = {d.id for d in by_words(words)}
    fits = lambda w, name: w in name or len(w) > 4 and difflib.get_close_matches(w, name, 1, 0.85)  # noqa: E731
    return [d for d in decisions() if parts(words) and d.id not in exact and all(fits(w, parts(d.name)) for w in parts(words))]
