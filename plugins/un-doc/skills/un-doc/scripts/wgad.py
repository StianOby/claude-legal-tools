"""The opinions of the UN Working Group on Arbitrary Detention: a search of OHCHR's
database (wgad-opinions.ohchr.org), an ordinary web form.

The site keeps the last search in the session and answers a form it finds empty
with that one. So every search has a session of its own, and a result counts
only when the page repeats the filters that were sent (docs/un-doc.md in the repo).
"""
from __future__ import annotations

import html
import http.client
import http.cookiejar
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

BASE = "https://wgad-opinions.ohchr.org/"
FORM = "Search/Search"
PER_PAGE = 10
FIRST_OWN_SYMBOL = 2011  # from this year on an opinion's symbol follows from its number
CATEGORIES = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "uncategorised": "7", "not-arbitrary": "8", "no-decision": "9"}
ALIASES = {"uk": "United Kingdom", "great britain": "United Kingdom", "usa": "United States", "us": "United States",
           "north korea": "Democratic People's Republic of Korea", "south korea": "Republic of Korea", "turkey": "Türkiye",
           "russia": "Russian Federation", "palestine": "State of Palestine", "drc": "Democratic Republic of the Congo",
           "burma": "Myanmar", "swaziland": "Eswatini", "laos": "Lao People's Democratic Republic"}
MULTIPLE = ("Regions", "Countries", "OpinionCategories", "ArticlesSelected")


class Unknown(Exception):
    """A filter that the site does not have."""
    newest = ""  # the date of the database's newest opinion, when the State was not found


class SearchError(Exception):
    """No answer that can be relied on."""


class Blocked(SearchError):
    pass


def fold(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[^\w()]+", " ", s.replace("’", "'").casefold()).strip()


def plain(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def symbol(number: str) -> str:
    """"54/2015" -> "A/HRC/WGAD/2015/54"; "" for the years of the collections."""
    n, year = (int(x) for x in number.split("/"))
    return f"A/HRC/WGAD/{year}/{n}" if year >= FIRST_OWN_SYMBOL else ""


# An opinion's heading in a collection. The contents list has the same lines, but in small letters and without the "Communication" below.
_HEADING = re.compile(r"(?mi)(?:^|(?<=\f))[ ]*(REVISED +)?(?:INTERIM +)?(?:OPINION|DECISION)(?: +N[O0º°]\.?|:) *(\d{1,3})/((?:19|20)\d\d)\b[^\n]*")


# OHCHR's database names the first, but the opinions stand in the second (docs/un-doc.md)
RIGHT_PLACE = {"E/CN.4/1995/31/Add.1": "E/CN.4/1994/27", "E/CN.4/1999/63/Add.1": "E/CN.4/1998/44"}


def headings(text: str) -> list[tuple[str, int]]:
    """(number, position) of the opinions in a collection, in order; [] for another document."""
    found = []
    for m in _HEADING.finditer(text):
        capitals = re.match(r"\s*(?:REVISED +|INTERIM +)?(?:OPINION|DECISION)", m[0])
        if (capitals or re.search(r"\n\s*Comm?unica", text[m.end():m.end() + 200])) and not re.search(r"\. ?\. ?\.", m[0]):
            found.append((f"{'revised ' if m[1] else ''}{int(m[2])}/{m[3]}", m.start()))
    found = [(n, p) for i, (n, p) in enumerate(found) if n not in {x for x, _ in found[i + 1:]}]  # the contents list comes first
    return found if len(found) > 1 else []


_ANNEX = re.compile(r"(?m)(?:^|(?<=\f))[ ]*(?:Annex|ANNEX) [IVX]+[ ]*$")


def spans(text: str) -> list[tuple[str, int, int]]:
    """(number, start, end) of the opinions in a collection. The last ends where the next annex of the report begins."""
    found, out = headings(text), []
    for i, (number, start) in enumerate(found):
        annex = _ANNEX.search(text, start) if i + 1 == len(found) else None
        end = found[i + 1][1] if i + 1 < len(found) else annex.start() if annex else len(text)
        top = text.rfind("\f", start, end)  # the next opinion begins at the top of a page: its running head is not this one's
        out.append((number, start, top if top > 0 and len(text[top:end].strip()) < 60 else end))
    return out


def place(text: str, number: str) -> tuple[int, int] | None:
    """Where one opinion of a collection begins and ends; None when it was not told apart."""
    return next(((start, end) for n, start, end in spans(text) if n == number), None)


def mentions(text: str, number: str) -> list[int]:
    """The PDF pages that name an opinion's number."""
    n, year = number.split("/")
    return sorted({text.count("\f", 0, m.start()) + 1 for m in re.finditer(rf"(?<![\d/]){n}/{year}\b", text)})


class Site:
    def __init__(self, user_agent: str, gap: float = 1.0):
        self.open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open
        self.agent, self.gap, self.last = user_agent, gap, 0.0

    def get(self, path: str, fields: list | None = None) -> str:
        time.sleep(max(0.0, self.last + self.gap - time.time()))
        data = urllib.parse.urlencode(fields).encode() if fields is not None else None
        try:
            with self.open(urllib.request.Request(BASE + path, data, {"User-Agent": self.agent}), timeout=90) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise (Blocked if e.code in (401, 403, 405, 429) else SearchError)(f"HTTP {e.code}")
        except (OSError, http.client.HTTPException) as e:
            raise SearchError(f"could not reach the site: {e}")
        finally:
            self.last = time.time()


def options(form: str, name: str) -> dict[str, str]:
    """{label: value} of a list of tick boxes."""
    found = re.findall(rf'name="{name}" value="(\d+)" />\s*<label[^>]*>([^<]*)', form)
    if not found:
        raise SearchError(f"the search form has changed: no list {name}")
    return {re.sub(r"^[\s│├└]+", "", html.unescape(label)).strip(): value for value, label in found}


def pick_state(states: dict[str, str], wanted: str) -> str:
    w = fold(ALIASES.get(fold(wanted), wanted))
    names = {fold(k): k for k in states}
    if w in names:
        return states[names[w]]
    hits = [k for f, k in names.items() if re.search(rf"\b{re.escape(w)}", f)]
    if len(hits) == 1:
        return states[hits[0]]
    if hits:
        raise Unknown(f"{wanted!r} fits several States: {'; '.join(hits)}. Give the whole name.")
    raise Unknown(f"the database's list of States lacks {wanted!r}: either it has no opinion on that State, or the name is another there. "
                  f"The list: {'; '.join(states)}")


def pick_articles(articles: dict[str, str], wanted: str) -> list[str]:
    """"ICCPR 9(3)": that article; "ICCPR 9": also the paragraphs below it."""
    m = re.fullmatch(r"\s*(UDHR|ICCPR)\s*(?:art(?:icle|\.)?\s*)?(\d+(?:\([a-z0-9]\))*)\s*", wanted, re.I)
    if not m:
        raise Unknown(f"article {wanted!r}: give the UDHR or the ICCPR and the article, e.g. \"ICCPR 9(3)\"")
    head = f"{m[1].upper()} Article {m[2].lower()}"
    got = [v for k, v in articles.items() if re.match(re.escape(head) + r"[:(]", k)]
    if not got:
        raise Unknown(f"the database has no {head}")
    return got


def defaults(form: str) -> dict[str, str]:
    got = {}
    for name in ("OpinionDateStart", "OpinionDateEnd"):
        m = re.search(rf'<input[^>]*name="{name}"[^>]*value="([^"]+)"', form)
        if not m:
            raise SearchError(f"the search form has changed: no field {name}")
        got[name] = m[1]
    return got


def bare(words: str) -> str:
    """The words without the AND that the site puts between them, outside a phrase."""
    parts = re.split(r'("[^"]*")', words)
    return re.sub(r"\s+", " ", "".join(p if p.startswith('"') else re.sub(r"(?<=\s)AND(?=\s)", " ", p) for p in parts)).strip()


def site_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day:02d} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[d.month - 1]} {d.year}"


def iso_day(text: str) -> str:
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text.strip()):  # the site writes either form
        return text.strip()
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    m = re.fullmatch(r"(\d{1,2}) (\w{3})\w* (\d{4})", text.strip())
    if not m or m[2] not in months:
        raise SearchError(f"unreadable date {text!r}")
    return datetime(int(m[3]), months.index(m[2]) + 1, int(m[1])).date().isoformat()


def check_repeated(page: str, sent: list[tuple[str, str]], standard: dict[str, str]) -> None:
    """The results page repeats the search in hidden fields; the dates only
    when they are not the form's own."""
    m = re.search(r'(?s)id="resultsModify">(.*?)</form>', page)
    if not m:
        raise SearchError("the site did not give a results page")
    got: dict[str, set] = {}
    for tag in re.findall(r"<input[^>]*>", m[1]):
        name, value = re.search(r'\bname="([^"]*)"', tag), re.search(r'\bvalue="([^"]*)"', tag)
        if name and value:
            got.setdefault(name[1], set()).add(html.unescape(value[1]))
    for name in ("Keyword", *MULTIPLE, *standard):
        want = {v for k, v in sent if k == name and v}
        if name in standard:
            want, got[name] = {iso_day(v) for v in want}, {iso_day(v) for v in got.get(name, {standard[name]})}
        if name == "Keyword":  # the site writes "house arrest" back as it was, or as "house AND arrest"
            want, got[name] = {bare(v) for v in want}, {bare(v) for v in got.get(name, set())}
        if got.get(name, set()) != want:
            raise SearchError(f"the site did not take the search as sent ({name}: {sorted(want)}, but it says {sorted(got.get(name, set()))})")


def rows(page: str) -> list[dict]:
    out = []
    for part in re.split(r'<tr data-id="\d+"></tr>', page)[1:]:
        cells = re.findall(r"(?s)<td\b[^>]*>(.*?)</td>", part)
        blocks = re.findall(r"(?s)<div\b[^>]*>(.*?)</div>", cells[0]) if cells else []
        if len(cells) < 3 or len(blocks) < 3:
            raise SearchError("a result could not be read: the results page has changed")
        number = plain(blocks[2])
        if not re.fullmatch(r"\d+/\d{4}", number):
            raise SearchError(f"a result could not be read: {number!r} is not an opinion's number")
        link = re.search(r"[?&]DS=([^&'\"]+)", html.unescape(blocks[2]))
        people = [plain(x) for x in re.findall(r"(?s)<li\b[^>]*>(.*?)</li>", "".join(blocks[3:]))]
        more = any(p == "View all people" for p in people)
        category = re.split(r'<a onclick="ShowArticles', cells[1])[0]
        category = re.sub(r"</b>", ": ", re.sub(r"</li>(?=\s*<li)", "; ", re.sub(r"</ul>(?=\s*<b>)", " / ", category)))
        out.append({"number": number, "date": iso_day(plain(blocks[0])), "state": plain(blocks[1]),
                    "people": [p for p in people if p and p != "View all people"], "more_people": more,
                    "category": re.sub(r"\s+([;:])", r"\1", plain(category)), "summary": plain(cells[2]),
                    "symbol": urllib.parse.unquote(link[1]) if link else ""})
    return out


def _total(page: str) -> int:
    m = re.search(r"([\d,]+)\s+opinions?\s+found", page)
    if not m:
        raise SearchError("the results page does not say how many opinions were found")
    return int(m[1].replace(",", ""))


def search(user_agent: str, words: str, filters: dict, pages: int, gap: float = 1.0) -> dict:
    site = Site(user_agent, gap)
    form = site.get(FORM)
    standard = defaults(form)
    fields = [("command", "Search"), ("Keyword", words)]
    if filters.get("state"):
        states = options(form, "Countries")
        try:
            fields += [("Countries", v) for v in dict.fromkeys(pick_state(states, s) for s in filters["state"])]
        except Unknown as e:
            e.newest = iso_day(standard["OpinionDateEnd"])
            raise
    if filters.get("category"):
        known = set(options(form, "OpinionCategories").values())
        if lacking := [c for c in filters["category"] if CATEGORIES[c] not in known]:
            raise SearchError(f"the search form has changed: no category {lacking[0]}")
        fields += [("OpinionCategories", CATEGORIES[c]) for c in dict.fromkeys(filters["category"])]
    if filters.get("article"):
        articles = options(form, "ArticlesSelected")
        fields += [("ArticlesSelected", v) for v in dict.fromkeys(x for a in filters["article"] for x in pick_articles(articles, a))]
    if len(fields) == 2 and not words:  # dates alone find nothing: take every region
        fields += [("Regions", v) for v in options(form, "Regions").values()]
    fields += [("OpinionDateStart", site_day(filters["since"]) if filters.get("since") else standard["OpinionDateStart"]),
               ("OpinionDateEnd", site_day(filters.get("until") or date.today().isoformat()))]
    page = site.get("search/results", fields)
    check_repeated(page, fields, standard)
    total, hits = _total(page), rows(page)
    for n in range(2, min(pages, -(-total // PER_PAGE)) + 1):
        page = site.get(f"search/results/{n}")
        if _total(page) != total or not re.search(rf"page {n} of", page):
            raise SearchError(f"page {n} of the results did not come")
        check_repeated(page, fields, standard)
        hits += rows(page)
    if len(hits) != min(total, PER_PAGE * pages):
        raise SearchError(f"{total} opinions, but {len(hits)} could be read on {pages} page(s): the results page has changed")
    return {"total": total, "hits": hits, "newest": iso_day(standard["OpinionDateEnd"])}
