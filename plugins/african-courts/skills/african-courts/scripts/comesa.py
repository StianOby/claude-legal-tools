"""The COMESA Court of Justice: the one table that its site has of its decisions
(some 40), with a PDF for each. docs/african-courts.md in the repo.
"""
from __future__ import annotations

import hashlib
import html
import re

import sources as src
from eacj import numbers
from sources import COMESA, Doc, tidy

PAGE = "https://comesacourt.org/court-decisions/"


def _read() -> list[dict]:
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
    return out


def decisions() -> list[Doc]:
    return [Doc(id=x["id"], court=COMESA, numbers=[x["no"]] if x["no"] else [], date=x["date"], kind=x["kind"], name=x["name"], files={"en": x["url"]}) for x in src.kept("comesa", _read)]


def by_number(no: tuple[str, int, str]) -> list[Doc]:
    return [d for d in decisions() if d.numbers and no in numbers(d.numbers[0])]


def by_words(words: str) -> list[Doc]:
    """By the parties' names and the number: there is nothing else to search."""
    return [d for d in decisions() if src.same_words(words, f"{d.name} {' '.join(d.numbers)} {d.kind}")]
