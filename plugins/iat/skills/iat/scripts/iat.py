#!/usr/bin/env python3
"""iat.py - judgments of the UN Dispute Tribunal (UNDT) and the UN Appeals
Tribunal (UNAT), read live from the UN's CaseLaw Portal, and of the ILO
Administrative Tribunal, brought from the browser (iloat.py). Stdlib only, and
`pdftotext` (poppler). How the sites behave: docs/iat.md in the repo.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import columns  # noqa: E402
import iloat  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import source_text as st  # noqa: E402
from reader import plain  # noqa: E402

VERSION = "0.2.3"
SITE = "https://www.un.org"
PORTAL = SITE + "/internaljustice/oaj/en"
LISTS = SITE + "/en/internaljustice/{}/judgments_{}.shtml"
ORDERS = SITE + "/en/internaljustice/{}/orders.shtml"
CRAWL_DELAY = 10.0  # un.org's robots.txt
PAGE = 20           # hits on one of the portal's pages
TRIBUNALS = {"undt": "7", "unat": "7111"}
TYPES = {"judgment": "50429", "order": "52665"}
COULD_NOT = "COULD NOT CHECK: {} This does not mean that there is nothing. Try once more later, or give the user this link: {}"


# ---------------------------------------------------------------------------
# Requests, ten seconds apart, also from one run to the next


_ask = reader.request


def paced(url: str) -> bytes | None:
    stamp = reader.cache_dir() / "last_request"
    try:
        before = min(float(stamp.read_text()), time.time())
    except (OSError, ValueError):
        before = 0.0
    reader.GAP, reader._last = CRAWL_DELAY, max(reader._last, before)
    try:
        return _ask(url)
    finally:
        reader.write(stamp, f"{reader._last:.1f}")


reader.request = paced

# The judgments are printed in one column; a page of signatures looked like two.
columns._gutter = columns._columns_in_part = lambda lines, width: None

_numbered = pt._candidates


def own_lines(text: str, start: int, end: int | None) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """The numbered lines, without a clause inside an open quotation when a line outside one has the same
    number nearby (ILOAT 5222 quotes a clause 12 in its consideration 12)."""
    sure, bare = _numbered(text, start, end)
    inside = {x for x in sure if text.rfind("“", max(x[1] - 600, 0), x[1]) > text.rfind("”", max(x[1] - 600, 0), x[1])}
    return [x for x in sure if x not in inside or not any(y[0] == x[0] and abs(y[1] - x[1]) < 12_000 for y in sure if y not in inside)], bare


pt._candidates = own_lines
reader.TEXT = f".{columns.LAYOUT}i1.txt"  # raise the last number when this skill's own reading changes: the cache keeps texts by this name


# ---------------------------------------------------------------------------
# Numbers


def number(text: str) -> tuple[str, str] | None:
    """(the number as the tribunals write it, its address on the portal)."""
    corr = re.search(r"(?i)\bcorr(?:igendum)?\b\W*(\d*)|corr(\d+)\b", text)
    c = int((corr.group(1) or corr.group(2) or 1)) if corr else 0
    if m := re.search(r"(?i)\bUNDT\W*((?:19|20)\d\d)\W*(\d{3}|\d{1,2})(?!\d)", text):
        n = f"UNDT/{m.group(1)}/{int(m.group(2)):03}"
        return n + (f"/Corr.{c}" if c else ""), f"/judgment/undt{m.group(1)}{int(m.group(2)):03}" + (f"corr{c}" if c else "")
    if m := (re.search(r"(?i)\b(20\d\d)\W*UNAT\W*(\d{1,4})(?!\d)", text) or re.search(r"(?i)\bUNAT\W*(20\d\d)\W+(\d{1,4})(?!\d)", text)):
        n = f"{m.group(1)}-UNAT-{int(m.group(2)):03}"
        return n + (f"-Corr.{c}" if c else ""), f"/judgment/{n.lower()}" + (f"-corr{c}" if c else "")
    if m := re.search(r"(?i)\b(\d{1,3})\s*\(\s*(?:(NY|GVA|NBI)\s*/\s*)?(20\d\d)\s*\)", text):  # an order; UNAT's have no registry
        n, place = f"{int(m.group(1)):03}", m.group(2) or ""
        return f"{n} ({place.upper()}{'/' * bool(place)}{m.group(3)})", f"/order/{n}-{place.lower()}{m.group(3)}"
    return None


def same(a: str, b: str) -> bool:
    key = lambda x: re.sub(r"[\W_]+", "", x).casefold()  # noqa: E731
    return key(a) == key(b)


def base(n: str) -> str:
    """The number without what marks a corrected or second version: "UNDT/2010/069 Corr.2", "2010-UNAT-026bis"."""
    return re.sub(r"(?i)\W*(?:corr|bis\b).*$", "", n)


def elsewhere(text: str) -> str:
    """What to say of numbers that belong to other tribunals."""
    out = [f"AT/DEC/{n} is a judgment of the former UN Administrative Tribunal (1950-2009), which the portal lacks. Use the un-doc skill: "
           f"get \"AT/DEC/{n}\"." for n in re.findall(r"(?i)\bAT\s*/\s*DEC\s*/\s*(\d+)", text)]
    if re.search(r"(?i)\bILO(?:AT)?\b|\bTAOIT\b|\btriblex\b|\bLON\b", text):
        n = iloat.number(text)
        out.append(f"ILO Administrative Tribunal{f', Judgment {n}' if n else ''}: its case data and search are in the browser (SKILL.md, \"The ILO "
                   f"Administrative Tribunal\"): " + (f"await __tx.detail(\"{n}\")" if n else "await __tx.search(\"words\")") + ". Its text: get, para, page and grep, with \"ILOAT 4000\".")
    if not out and re.fullmatch(r"(?i)\W*(?:judge?ment\W*)?(?:no\W*)?\d{1,4}\W*", text):
        out.append("A number alone is not enough: UNDT's and UNAT's have a year (UNDT/2017/076, 2018-UNAT-843). Judgments with a number only are the ILO "
                   "Administrative Tribunal's (write \"ILOAT 4000\") or the former UN Administrative Tribunal's (AT/DEC/..., the un-doc skill).")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# A judgment's page


def words_of(markup: str) -> str:
    """A field's text, a line per paragraph, with its emphasis."""
    x = st.mark_superscripts(st.mark_emphasis(st.clean_controls(re.sub(r"\s+", " ", markup))))
    x = re.sub(r"(?i)</(?:p|div|li|h\d)>|<br\s*/?>", "\n", st.mark_lists(x))
    x = html.unescape(re.sub(r"<[^>]+>", "", x))
    return st.finish("\n".join(y for y in (re.sub(r"\s+", " ", z).strip() for z in x.split("\n")) if y))


class Record:
    """What the portal says of a judgment or an order."""

    def __init__(self, markup: str, url: str):
        self.url, start = url, markup.find("<article")
        body = markup[start:] if start >= 0 else ""
        if end := body.find("<footer"):  # the page's own; a judgment has none
            body = body[:end] if end > 0 else body
        self.blocks: dict[str, str] = {}
        for b in re.split(r'(?=<div\s+class="_none block block-layout-builder)', body)[1:]:
            if m := re.search(r"\bfield--name-([\w-]+)", b):
                self.blocks.setdefault(m.group(1).removeprefix("uw-oaj-").removeprefix("uw-").removeprefix("field-"), b)
        self.title = plain(m.group(1)) if (m := re.search(r"(?s)<h1[^>]*>(.*?)</h1>", body)) else ""
        self.files = list(dict.fromkeys(SITE + html.unescape(x).removeprefix(SITE) for x in
                                        re.findall(r'href="([^"]+\.pdf)"', self.blocks.get("media-document", ""), re.I)))
        if not self.title or "issuance" not in self.blocks:
            raise SystemExit(COULD_NOT.format("the page of the judgment was not in the form expected.", url))

    @property
    def name(self) -> str:
        """The party, without the number."""
        return self.title.partition(",")[2].strip()

    def items(self, field: str) -> list[str]:
        """The values of a field in the margin."""
        out = []
        for x in re.split(r'<div class="field__item">', self.blocks.get(field, ""))[1:]:
            if m := re.search(r'(?s)cshs-term-group__title"[^>]*>(.*?)</div>(.*)', x):  # applicable law: a group with its provisions
                terms = [plain(t) for t in re.findall(r'(?s)<li class="cshs-term-group__term"[^>]*>(.*?)</li>', m.group(2))]
                out.append(plain(m.group(1)) + (": " + "; ".join(terms) if terms else ""))
            else:
                out.append(plain(x.split("</div>")[0]))
        return [x for x in out if x]

    def text(self, field: str) -> str:
        """One of the summary's fields, without its heading."""
        b = self.blocks.get(field, "")
        m = re.search(r'(?s)<div class="field__item">(.*)', b)
        return words_of(m.group(1)) if m else ""


def record(target: str) -> Record:
    """The record of a judgment given by number or link. Exits with the reason when there is none."""
    if m := re.search(r"(?:un\.org/internaljustice/oaj/(?:en|fr))?(/(?:judgment|order)/[\w.-]+)/?$", target.strip()):
        found = ("", m.group(1))
    elif not (found := number(target)):
        if other := elsewhere(target):
            raise SystemExit(other)
        by_name(target)
    wanted, path = found
    alias = reader.cache_dir() / "pages" / (re.sub(r"\W+", "-", wanted) + ".alias")  # found the long way before: "number|address"
    if wanted and alias.is_file() and time.time() - alias.stat().st_mtime < reader.TTL:
        asked = wanted
        wanted, path = alias.read_text(encoding="utf-8").split("|")
        print(f"The portal has {asked} only as {wanted}.")
    asked, got = wanted, reader.page(PORTAL + path)
    if got is None and wanted and "Corr" not in wanted and "(" not in wanted:  # some judgments are there as corrected only
        corrected, address = number(wanted + " Corr.1")
        if got := reader.page(PORTAL + address):
            print(f"The portal has {wanted} only as {corrected}.")
            wanted, path = corrected, address
    if got is None and wanted:  # an address formed otherwise
        hits, _ = ask(f'"{wanted}"')
        hit = next((h for h in hits if same(h["number"], wanted)), None)
        if not hit and (hit := next((h for h in hits if same(base(h["number"]), wanted)), None)):
            print(f"The portal has {wanted} only as {hit['number']}.")
            wanted = hit["number"]
        if hit:
            got, path = reader.page(PORTAL + hit["path"]), hit["path"]
    if got is None:
        raise SystemExit(missing(wanted, PORTAL + path))
    r = Record(got, PORTAL + path)
    if wanted and not same(r.title.split(",")[0], wanted):
        raise SystemExit(COULD_NOT.format(f"the portal's page for {wanted} is headed {r.title!r}.", r.url))
    if wanted != asked:
        reader.write(alias, f"{wanted}|{path}")
    return r


def missing(wanted: str, url: str) -> str:
    """What to say of a judgment that the portal lacks."""
    if not wanted:
        return f"NOT FOUND: {url}"
    out = f"NOT ON THE PORTAL: {wanted}. "
    if "(" in wanted:
        which = "undt" if re.search(r"\([A-Z]", wanted) else "unat"
        return out + ("The portal has only a few orders, so this does not mean that it does not exist. The UN's list of orders is for the user to look in: "
                      + ORDERS.format(which))
    row, url = listed(wanted)
    if row is None:
        return out + f"The UN's list of that year could not be read either, so this does not mean that it does not exist. Give the user the link: {url}"
    if row:
        return (out + f"But it IS on the UN's list: {row.told()}\nThe PDFs of that list lie in a folder that the UN closes to automated programs, so do not "
                f"fetch one, by any route. Let the user open {url} and download it; then read it with --file.")
    return out + f"Nor is it on the UN's list of that year ({url}), so the number is probably wrong. Do not fill the gap from memory."


class Row(list):
    """A judgment's row in the UN's list: number, languages, name, then type, date and appeal (UNDT) or the dates (UNAT)."""

    links: list[tuple[str, str]] = []  # (language, address of the PDF)

    @property
    def appeal(self) -> str:
        return self[5] if self[0].startswith("UNDT") and len(self) > 5 else ""

    def told(self) -> str:
        labels = ("", "", "", "", "date", "appeal") if self[0].startswith("UNDT") else ("", "", "", "decision date" if len(self) > 4 else "date", "publication date")
        cells = [f"{label} {x}".strip() for label, x in zip(labels, self) if x]
        return ", ".join(cells) + (" (dates as day/month/year)" if len(self) > 3 else "")


def listed(wanted: str) -> tuple[Row | list | None, str]:
    """(the judgment's row in the UN's yearly list, [] when it has none, None when the list could not be read; the list's address)."""
    which, year = "unat" if "UNAT" in wanted else "undt", re.search(r"20\d\d", wanted)[0]
    url = LISTS.format(which, year)
    own = re.compile(rf"UNDT/{year}/\d+" if which == "undt" else rf"{year}-UNAT-\d+")
    raw = re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", reader.page(url) or "")  # by cell: some rows run together
    cells = [plain(c) for c in raw]
    starts = [i for i, c in enumerate(cells) if own.match(c)]
    if not starts:
        return None, url
    for i, j in zip(starts, starts[1:] + [len(cells)]):
        if same(base(cells[i]), base(wanted)):
            row = Row(cells[i:min(j, i + 7)])
            row.links = [(plain(t), urllib.parse.urljoin(SITE, html.unescape(h))) for h, t in re.findall(r'(?is)<a\b[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', "".join(raw[i:i + 2]))]
            return row, url
    return [], url


def odd(title: str, day: str) -> bool:
    """Whether the portal's date is of another year than the number."""
    year, own = re.search(r"\d{4}$", day), re.search(r"20\d\d", title.split(",")[0])
    return bool(year and own and year[0] != own[0])


def dated(h: dict) -> str:
    return f"{h['title']} ({h['date']}" + (": a date that does not fit the number" if odd(h["title"], h["date"]) else "") + ")"


def by_name(name: str) -> None:
    """Exits with the judgments whose title has the name: never picks one."""
    hits, total = ask(f'"{name}"')
    own = [h for h in hits if pt.norm(name) in pt.norm(h["title"])]
    print((f"Judgments with {name!r} in the title. Run the command again with the number:\n" + "\n".join(
        f"  {dated(h)}" for h in own) if own else f"{name!r} is not a judgment's number, and no judgment among the first hits has it in the title.")
        + (f"\nOnly the first {len(hits)} of {total} hits were looked through: `search --phrase {name!r}` gives the rest." if total > len(hits) else ""))
    raise SystemExit(0 if own else 1)


# ---------------------------------------------------------------------------
# Search


def address(query: str, options: dict[str, str], page: int, zeros: int = 0) -> str:
    """The address that the portal's own form leads to, its parameters in order of name."""
    params = options | {"uw_search_string": query}
    if page != 1 or zeros:
        params["page"] = "0" * (zeros - (page == 1)) + str(page - 1)
    return PORTAL + "?" + urllib.parse.urlencode(sorted(params.items()))


def answers(markup: str, query: str, options: dict[str, str], page: int) -> bool:
    """Whether the page is the answer to this search. The site's cache leaves the
    filters out of account, so it can give the answer to another one. The page's settings
    repeat the query it was made for. Without them the form on the page shows it, but not
    when there are no hits: then the boxes for the tribunal and the like are gone."""
    made = made_for(markup)
    if made is not None:
        page_ = made.pop("page", "0")
        return (re.sub(r"\s+", " ", made.pop("uw_search_string", "")).strip() == query and page_.isdigit() and int(page_) == page - 1
                and {k: v for k, v in made.items() if v and not k.startswith("sort_")} == {k: v for k, v in options.items() if v})
    if not re.search(r"Showing\s+[\d,]+", markup):
        return False
    at = markup.find("views-exposed-form-oaj-search-page-block-1")
    form = markup[at:markup.find("</form>", at)] if at >= 0 else ""
    if not form:
        return False
    shown: dict[str, str] = {}
    for tag in re.findall(r"<input\b[^>]*>", form):
        if (name := st.attr(tag, "name")) and (st.attr(tag, "type") != "checkbox" or re.search(r"\schecked\b", tag)):
            shown[name] = html.unescape(st.attr(tag, "value"))
    first = re.search(r"Showing\s+([\d,]+)", markup)
    if first and int(first.group(1).replace(",", "")) != (page - 1) * PAGE + 1:
        return False
    filters = [k for k in shown if re.match(r"tribunal|issuancetype|registrylocation|uw_oaj_datejudgment", k)]
    return (re.sub(r"\s+", " ", shown.get("uw_search_string", "")).strip() == query
            and all(shown.get(k, "") == v for k, v in options.items()) and all(k in options or not shown[k] for k in filters))


def made_for(markup: str) -> dict[str, str] | None:
    """The query that the page answers, from its settings; None when they do not say."""
    m = re.search(r'(?s)<script[^>]*drupal-settings-json[^>]*>(.*?)</script>', markup)
    try:
        q = json.loads(m.group(1))["path"]["currentQuery"] if m else None
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(q, dict):
        return None
    out = {}
    for k, v in q.items():
        out |= {f"{k}[{x}]": str(y) for x, y in v.items()} if isinstance(v, dict) else {k: str(v)}
    return out


def ask(query: str, options: dict[str, str] | None = None, page: int = 1) -> tuple[list[dict], int]:
    """(hits, how many there are). Never an answer that belongs to another search."""
    options, query = options or {}, re.sub(r"\s+", " ", query).strip()
    for zeros in range(4):  # "page=0" and "page=00" are the first page too, but have an answer of their own in the cache
        url = address(query, options, page, zeros)
        try:
            markup = (reader.request(url) or b"").decode("utf-8", "replace")
        except SystemExit as e:
            if str(e).startswith("BLOCKED: HTTP 403") and re.search(r"[()]|\b(?:AND|OR|NOT)\b", query):
                raise SystemExit("REFUSED: the site's filter turns down some combinations of brackets, OR and NOT. This says nothing about the hits. Ask "
                                 "once more with a simpler search (words with --all, or one --phrase). If that is refused too, stop and tell the user.")
            raise
        if answers(markup, query, options, page):
            break
    else:
        raise SystemExit(COULD_NOT.format("the portal gave the answer to another search (its cache leaves the filters out of account).", url)
                         + "\nThe cache is renewed after 15 minutes.")
    count = re.search(r"Showing\s+[\d,]+\s*-\s*[\d,]+\s+of\s+([\d,]+)", markup)
    if not count:
        if re.search(r"(?i)no results that match your search", markup):
            return [], 0
        raise SystemExit(COULD_NOT.format("the portal did not answer as expected.", url))
    hits = []
    for x in re.split(r'(?=<div class="views-row">)', markup)[1:]:
        m = re.search(r'(?s)<h5[^>]*>\s*<a href="[^"]*?/oaj/en(/[^"]+)"[^>]*>(.*?)</a>', x)
        if not m:
            continue
        day, where = re.search(r"(?s)<time[^>]*>(.*?)</time>", x), []
        for e in re.findall(r'(?s)<p class="field--search-api-excerpt--item">(.*?)</p>', x):
            label = re.search(r'(?s)excerpt--label">(.*?)</span>(.*)', e)
            where.append((plain(label.group(1)), plain(re.sub(r"</?em\b[^>]*>", "", label.group(2)))) if label else ("", plain(e)))
        title = plain(m.group(2))
        hits.append({"path": m.group(1), "title": title, "number": title.split(",")[0], "date": plain(day.group(1)) if day else "", "excerpts": where})
    if not hits:
        raise SystemExit(COULD_NOT.format("the portal's list of hits could not be read.", url))
    return hits, int(count.group(1).replace(",", ""))


def cmd_search(a) -> None:
    words = " ".join(a.words)
    if a.phrase:
        words = " AND ".join([f"({words})"] * bool(words) + [f'"{p}"' for p in a.phrase])
    elif a.all:
        words = " AND ".join(words.split())
    options = {f"tribunal[{TRIBUNALS[a.tribunal]}]": TRIBUNALS[a.tribunal]} if a.tribunal else {}
    options |= {f"issuancetype[{TYPES[a.type]}]": TYPES[a.type]} if a.type else {}
    if a.since or a.until:
        options |= {"uw_oaj_datejudgment[min]": day(a.since, "01-01"), "uw_oaj_datejudgment[max]": day(a.until, "12-31")}
    if not words and not options:
        raise SystemExit("Give words, --phrase or a filter (--tribunal, --type, --since, --until).")
    hits, total = ask(words, options, a.page)
    what = ", ".join([words or "everything"] + [x for x in (a.tribunal and a.tribunal.upper(), a.type, a.since and f"since {a.since}", a.until and f"until {a.until}") if x])
    print(f"{total} hits for {what}" + (f"; {(a.page - 1) * PAGE + 1}-{(a.page - 1) * PAGE + len(hits)} shown" if hits else ""))
    if loose(words):
        print("THE PORTAL READS THESE WORDS AS ANY OF THEM (OR). --all asks for all of them, --phrase \"...\" for a phrase.")
    if hits and '"' in words:
        print("NOT QUITE EXACT: the portal takes other forms of the words too (\"waiver of immunities\"). Confirm the phrase in each judgment with `grep`, which is exact.")
    elif hits and words:
        print("Other forms of the words can count too (promotion, promotions).")
    if total > PAGE:
        print("The order can shift between the pages, so a judgment can be missing from all of them. For a full list, narrow the search to 20 hits at a time.")
    if a.since or a.until:
        print("The portal has some wrong dates, and the filter goes by them.")
    for h in hits:
        print(f"\n{dated(h)}")
        for label, text in h["excerpts"]:
            print(f"  [{label}] {text[:600]}{' ...' if len(text) > 600 else ''}")
    if total > a.page * PAGE:
        print(f"\n[{total - a.page * PAGE} more: --page {a.page + 1}]")
    if not total:
        print("Try another form of the words. The portal has only a few orders.")
    print(f"\nFor the user: {reader.link(address(words, options, a.page))}")


def loose(words: str) -> bool:
    """Whether some words stand side by side without an operator."""
    x = re.sub(r'"[^"]*"', "Q", words)
    return bool(re.search(r"\b(?!(?:AND|OR|NOT|MUST|WITHIN)\b)[^\s()]+\)?\s+\(?(?!(?:AND|OR|NOT|MUST|WITHIN)\b)[^\s()]", re.sub(r"WITHIN:\d+", "WITHIN", x)))


def day(value: str | None, rest: str) -> str:
    """"2018" -> "2018-01-01" or "2018-12-31"."""
    if not value:
        return ""
    if re.fullmatch(r"\d{4}", value):
        return f"{value}-{rest}"
    try:
        time.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise SystemExit(f"Give a date as 2018 or 2018-06-30, not {value!r}.")
    return value


# ---------------------------------------------------------------------------
# Commands on one judgment


def head(r: Record) -> None:
    kind = ", ".join(r.items("issuance")) or "Judgment"
    print(f"{r.title}\n{', '.join(r.items('substantivebody'))} {kind.lower()}, dated {', '.join(r.items('datejudgment')) or '(no date)'} on the portal"
          f"\nPage: {r.url}")
    if odd(r.title, " ".join(r.items("datejudgment"))):
        print("THE PORTAL'S DATE DOES NOT FIT THE NUMBER: take the date from the judgment itself.")
    if later := r.text("exoutcome"):
        print(f"THE PORTAL ADDS, on the outcome or what became of it: {later}")


MARGIN = (("applicants", "Applicant/appellant"), ("entity", "Entity"), ("casenumbers", "Case no."), ("location", "Registry"), ("member", "Judge(s), as listed"),
          ("language", "Language"), ("outcome", "Outcome"), ("category", "Categories"), ("applicable-law", "Applicable law"),
          ("related-content", "Related judgments and orders"))
SUMMARY = (("decisioncontested", "Decision contested, or judgment appealed"), ("unatdt", "What the tribunal held"), ("legalprinciples", "Legal principles"))


def cmd_case(a) -> None:
    r = record(" ".join(a.target))
    head(r)
    for field, label in MARGIN:
        if values := r.items(field):
            print(f"{label}: {('; ' if field != 'applicable-law' else ' | ').join(values)}")
    for f in r.files:
        print(f"PDF: {reader.link(f)}")
    own = r.title.split(",")[0]
    if "(" not in own:
        plainly = base(own)
        row, url = listed(plainly)
        print(f"\nOn the UN's list: {row.told()}\n  The list: {url}" if row else f"\n{'Not on' if row == [] else 'Could not read'} the UN's list: {url}")
        if row and len(row.links) > 1:
            print("  Language versions, for the user to download (the UN closes this folder to automated programs, so never fetch them): "
                  + "; ".join(f"{t} {reader.link(h)}" for t, h in row.links))
        if row and row.appeal:
            print(f"APPEALED: {row.appeal}. Read that judgment before relying on this one.")
        elif own.startswith("UNDT"):
            hits, total = ask(f'"{plainly}"', {f"tribunal[{TRIBUNALS['unat']}]": TRIBUNALS["unat"]})
            hits.sort(key=lambda h: not named(r, h["title"]))
            print("No appeal is entered there. " + (f"UNAT judgments that mention {plainly} ({total}" + (f", {len(hits)} shown" if total > len(hits) else "") + "):" if hits else
                  "No UNAT judgment on the portal mentions it. An appeal can still be pending."))
            for h in hits:
                print(f"  {dated(h)}" + ("  <- the same name: perhaps the appeal, so look at it" if named(r, h["title"]) else ""))
    if not re.search(r"(?i)corr|\(", own) and (found := number(own)):
        slug = found[1] + ("corr1" if own.startswith("UNDT") else "-corr1")
        if reader.page(PORTAL + slug) is not None:
            print(f"\nCORRECTED: there is also {own}, Corr.1. Quote from the corrected text: {PORTAL + slug}")
    if r.files and "(" not in own and not re.search(r"(?i)corr", own):
        # the portal can have a corrected PDF under the plain number, without saying so
        seen = next((reader.cache_dir() / "docs").glob(re.sub(r"[^\w.-]+", "_", own) + "-??????" + reader.TEXT), None)  # as reader.fetch() names it
        if seen is None:
            print(f"\nNOT KNOWN YET whether the PDF is a corrected version, for the portal does not always say so: get \"{own}\" tells. Run it before you cite the judgment.")
        else:
            versions(seen.read_text(encoding="utf-8"), own)
    if any(r.text(f) for f, _ in SUMMARY):
        print("\nTHE OFFICE'S SUMMARY (Office of Administration of Justice; not an official record, and not the tribunal's words, so never quote it as the judgment):")
        for field, label in SUMMARY:
            if text := r.text(field):
                print(f"\n{label}:\n{text}")


def named(r: Record, title: str) -> bool:
    """Whether a judgment's title has the name of r's party (its last word: the portal gives first names only sometimes)."""
    name = pt.norm(r.name).split()
    return bool(name) and len(name[-1]) > 2 and name[-1] in re.findall(r"\w+(?:-\w+)*", pt.norm(title.partition(",")[2]))


def open_doc(a) -> str:
    """Fetch and introduce a judgment (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        print(f"The user's file: {a.pdf}")
        reader.warn_scan(a.pdf, text, False)
        if iloat.is_iloat(text):
            iloat.language(text)
            iloat.unnumbered(text)
            a.where = iloat.places(text) or None
            return text
        a.where = show_sections(text) or None
        return text
    target = a.target.pop(0) if a.target else ""
    if not target:
        raise SystemExit("Give the judgment's number in quotation marks, e.g. \"UNDT/2017/076\", \"2018-UNAT-843\" or \"ILOAT 4000\".")
    if n := iloat.number(target):
        a.pdf, text = iloat.open_doc(n, a.lang)
        a.text_file = reader.text_file(a.pdf)
        iloat.unnumbered(text)
        a.where = iloat.places(text) or None
        return text
    if a.lang != "en":
        raise SystemExit("--lang is for the ILO Administrative Tribunal. The UN portal has one text of each judgment; `case` tells of other language versions.")
    if re.search(r"/en/internaljustice/files/", target):
        raise SystemExit("The UN closes that folder to automated programs. Give the judgment's number instead, or let the user download the PDF and read it with --file.")
    if re.search(r"un\.org/internaljustice/oaj/sites/default/files/[^?#]+\.pdf$", target, re.I):
        url, own = urllib.parse.unquote(target), ""
        print("A file on the portal, given by its link: see in the text itself which judgment it is.")
    else:
        r = record(target)
        head(r)
        own = r.title.split(",")[0]
        if not r.files:
            raise SystemExit("The portal has no PDF for it. Its summary is not the judgment: do not quote it as such. Give the user the link to the page.")
        url = urllib.parse.unquote(r.files[0])
        if len(r.files) > 1:
            print("MORE THAN ONE FILE; the first is read. The others, by their links:\n" + "\n".join(f"  {reader.link(f)}" for f in r.files[1:]))
    got = reader.fetch(own or url.rsplit("/", 1)[1][:-4], url)
    if not got:
        raise SystemExit(COULD_NOT.format("the portal's link to the PDF did not give a PDF.", reader.link(url)))
    a.pdf, text = got
    a.text_file = reader.text_file(a.pdf)
    print(f"URL: {reader.link(url)}")
    reader.warn_scan(a.pdf, text, False)
    if own and text.strip() and not heads(text, own):
        print(f"CHECK THE DOCUMENT: its first pages do not show {own}, so it can be another judgment, or a scan.")
    versions(text, own)
    language(text)
    a.where = show_sections(text) or None
    return text


_MAIN = re.compile(
    r"(?m)(?:^|(?<=\f))[ ]*(Synopsis|Introduction|Hearing|Remed(?:y|ies)|Relief|Order|Judgment|Discussion|Dispositif|Faits|Examen|Jugement|"
    r"(?:The |Relevant )?(?:[Ff]acts?|[Ii]ssues?)(?: and [Pp]roced\w+(?: [Hh]istory)?)?|(?:The )?[Pp]roced(?:ure|ural)(?: [Hh]istory| [Bb]ackground| [Mm]atters)?|"
    r"(?:Factual )?[Bb]ackground|(?:The )?(?:[Pp]arties|Applicants?|Respondent|Appellants?)[\u2019']s? (?:[Ss]ubmissions?|[Cc]ontentions?|[Aa]rguments?|[Cc]ases?)|"
    r"Submissions(?: of the [Pp]arties)?|Arguments des parties|Moyens des parties|Considerations?|Consid[\xe9e]rations?|Conclusions?)[ ]*:?(?:\[fn \w+\])*[ ]*$")
_TITLE = re.compile(r"(?m)(?<=\n\n)[ ]*([A-Z][^\n\f]{4,90}[^\s.,;:])[ ]*(?=\n[ ]*\n)")
_DECIDED = re.compile(r"(?i)conclusion|judgment|jugement|order|dispositif|relief|remed")
_PARTY = re.compile(r"(?i)submission|contention|argument|moyens|[\u2019']s? case")
_OPINION = re.compile(r"(?m)(?:^|(?<=\f))[ ]*((?:Joint |Partial(?:ly)? )*(?:Dissent|Concurr|Separate)[^\n]{0,80}|Judges? [^\n]{3,70}(?:[Dd]issent|[Cc]oncurr|[Ss]eparate)[^\n]{0,40})$")


def sections(text: str) -> tuple[list[tuple[str, int, int]], list[tuple[int, str]]]:
    """([(heading, first, last paragraph)], [(position, "para. 63, under ...")] for `grep`). An opinion's paragraphs are told apart from the judgment's."""
    runs = pt.parts(text)
    k = pt._main(text, 0, runs) if runs else -1
    if k < 0:
        return [], []
    own, last = runs[k], runs[k][-1][1]
    marks, ruled = [], False
    for m in _MAIN.finditer(text, 0, last):
        if _PARTY.search(m.group(1)) and ruled:
            continue  # a heading inside the tribunal's own reasoning
        ruled = ruled or bool(re.match(r"(?i)consid|discussion|examen", m.group(1)))
        marks.append((m.start(), m.group(1).strip()))
    if marks and not ruled:  # the tribunal's reasoning has headings of its own: they must not pass for "Facts" or "Submissions"
        after = max((at for at, x in marks if not _DECIDED.match(x)), default=0)
        until = next((at for at, x in marks if at > after), last)
        marks = sorted(marks + [(m.start(), m.group(1).strip()) for m in _TITLE.finditer(text, after, until)
                                if not re.search(r"(?i)judgment no\.|case no\.|\btribunal$", m.group(1)) and m.start(1) not in {p for _, p in own} and m.start() > after + 2])
    found: list[tuple[str, int, int]] = []
    where: list[tuple[int, str]] = []
    for n, p in own:
        name = next((x for q, x in reversed(marks) if q < p), "")
        if found and found[-1][0] == name:
            found[-1] = (name, found[-1][1], n)
        else:
            found.append((name, n, n))
        where.append((p, f"para. {n}" + (f", under {name!r}" if name else "")))
    other = [(m.start(), re.sub(r"\s+", " ", m.group(1)).strip(" :")) for m in _OPINION.finditer(text, last)]
    for i, (at, name) in enumerate(other):
        end = other[i + 1][0] if i + 1 < len(other) else len(text)
        where.append((at, f"NOT THE JUDGMENT, but {name}"))
        where += [(p, f"NOT THE JUDGMENT, but {name}, para. {n}") for j, run in enumerate(runs) if j != k for n, p in run if at < p < end]
    return (found if any(x for x, _, _ in found) else []), sorted(where)


def show_sections(text: str) -> list[tuple[int, str]]:
    found, where = sections(text)
    if found:
        print("Sections: " + "; ".join(f"{x or '(no heading)'} {a}" + (f"-{b}" if b > a else "") for x, a, b in found))
        if not any(re.match(r"(?i)consid|discussion|examen", x) for x, _, _ in found):
            print("  NO HEADING FOR THE TRIBUNAL'S OWN REASONING WAS RECOGNISED: it can stand under any of these, also under \"Facts\".")
        if any(_PARTY.search(x) for x, _, _ in found):
            print("  Under submissions stands what the parties argued, not what the tribunal held. Only the usual headings are recognised, so check in the text itself.")
    for at, x in where:
        if x.startswith("NOT") and not re.search(r", para\. \d+$", x):
            print(f"  After the judgment: {x.removeprefix('NOT THE JUDGMENT, but ')}, from PDF page {text.count(chr(12), 0, at) + 1}. Its paragraphs are numbered from 1 "
                  + ("again: --part." if any(y.startswith(x + ", para.") for _, y in where) else "again, so read it with `page`."))
    return where


def versions(text: str, own: str) -> None:
    """Whether the PDF is a corrected version, by its own number: the portal does not always say so."""
    if not own or "(" in own:
        return
    number_ = r"\W*".join(re.findall(r"[A-Za-z]+|\d+", base(own)))
    m = re.search(rf"{number_}\W*corr\w*\W*(\d+)", "".join(text.split("\f")[:3]), re.I)
    said = re.search(r"(?i)corr\D*(\d+)", own)
    if m and not (said and said.group(1) == m.group(1)):
        print(f"CORRECTED VERSION: the PDF calls itself {base(own)}/Corr.{m.group(1)}, though the portal does not say so. Cite it as such.")
    elif said and not m and heads(text, own):
        print(f"The portal calls it Corr.{said.group(1)}, but the PDF's first pages do not: see whether the text says that it is corrected.")


def language(text: str) -> None:
    """What the judgment says of its original language, when that is not simply English."""
    pages, said = text.split("\f"), {}
    for i, x in enumerate(pages, 1):
        for m in re.finditer(r"(?m)^\s*(?:Translated from|Original(?: and Authoritative Version)?\s*:)\s*(\w+)", x):
            said.setdefault(m.group(1).capitalize(), (re.sub(r"\s+", " ", m.group(0)).strip(), i))
    if len(said) > 1:
        print("THE JUDGMENT CONTRADICTS ITSELF ON ITS ORIGINAL LANGUAGE: " + ", ".join(f"{x!r} (PDF page {i})" for x, i in said.values()) + ". Tell the user both.")
    elif said and "English" not in said:
        print(f"THE ORIGINAL IS IN {next(iter(said)).upper()}, says the judgment. If this is the translation, say so when you quote it.")
    if said and set(said) != {"English"}:
        print("The UN's yearly list can have the other language version, for the user to download: `case` shows the languages and the list.")


def heads(text: str, own: str) -> bool:
    """Whether the number stands on the first pages."""
    key = lambda x: re.sub(r"[\W_]+", "", x).casefold()  # noqa: E731
    return key(base(own)) in key("".join(text.split("\f")[:3]))


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    print(pt.numbering(text))


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="iat.py", description="The UN Dispute Tribunal, the UN Appeals Tribunal and the ILO Administrative Tribunal")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("case", help="a judgment's data, appeal, correction and summary: UNDT/2017/076")
    c.add_argument("target", nargs="+")
    c.set_defaults(run=cmd_case)
    s = sub.add_parser("search", help="search the judgments' full text and summaries")
    s.add_argument("words", nargs="*", help="words, with AND, OR, NOT, WITHIN:5 and \"exact phrases\" (words alone: any of them)")
    s.add_argument("--phrase", action="append", help="words side by side in this order, other forms of them included; can be repeated (all of them are then required)")
    s.add_argument("--all", action="store_true", help="all the words, not any of them")
    s.add_argument("--tribunal", choices=TRIBUNALS)
    s.add_argument("--type", choices=TYPES)
    s.add_argument("--since", help="2018 or 2018-06-30")
    s.add_argument("--until", help="2018 or 2018-06-30")
    s.add_argument("--page", type=int, default=1)
    s.set_defaults(run=cmd_search)
    g = sub.add_parser("get", help="fetch a judgment's text: UNDT/2017/076, 2018-UNAT-843, ILOAT 4000")
    g.add_argument("target", nargs="*")
    reader.document_options(g, ("en", "fr"))
    g.set_defaults(run=cmd_get)
    reader.add_commands(sub, ("en", "fr"))
    d = sub.add_parser("add", help="take an ILOAT judgment's PDF from the saved result of __tx.pdf()")
    d.add_argument("file")
    d.set_defaults(run=lambda a: iloat.add(a.file))
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    if a.cmd == "search" and a.page < 1:
        raise SystemExit("--page counts from 1.")
    a.run(a)


reader.configure("iat", VERSION, open_doc)

if __name__ == "__main__":
    main()
