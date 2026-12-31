"""Where the Tribunal's documents are found: the list, the pages and the two
searches of iusct.com. How the site behaves: docs/iusct.md in the repo.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from dataclasses import dataclass, field

import reader

SITE = "https://iusct.com"
COULD_NOT = "COULD NOT CHECK: {} This does not mean that there is nothing. Try once more later, or give the user this link: {}"
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def tidy(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or "")).replace(chr(0x200C), "")).strip()


# ---------------------------------------------------------------------------
# The list


@dataclass
class Doc:
    slug: str
    number: str                 # the award number as the site has it
    title: str
    kind: str = ""
    role: str = "main"          # main | opinion | correction
    series: str = ""            # AWD | ITL | ITM | DEC, "" when not known
    no: int = 0
    cases: list[str] = field(default_factory=list)
    date: str = ""
    also: int = 0               # the number in the title, when it is another one
    twins: int = 0              # times the list has it again, once for each case joined

    @property
    def url(self) -> str:
        return f"{SITE}/cases/{self.slug}/"


def date_of(title: str) -> str:
    """2 July 2014, 15-Jun-1983, 12 Octobre 1988, 9 April 84."""
    found = re.findall(r"(\d{1,2})[\s-]+([A-Za-z]{3})[a-z]*\.?[\s-]*((?:19|20)\d\d|\d\d)(?!\d)", title)
    for d, m, y in reversed(found):
        if m.lower() in MONTHS and 1 <= int(d) <= 31:
            return f"{y if len(y) == 4 else '19' + y}-{MONTHS[m.lower()]:02}-{int(d):02}"
    return ""


def cases_in(s: str) -> list[str]:
    """["59", "B69", "A15"]: the case numbers in "247-B59/B69-1" without its ends."""
    s = re.sub(r"\([^)]*\)", " ", re.sub(r"(?i)claims? of less than.*", "", s))
    s = re.sub(r"(?i)(?<![a-z\d])([AB])/(?=\d)", r"\1", s)  # "85-B/1-FT"
    return list(dict.fromkeys(a.upper() + str(int(n)) for a, n in re.findall(r"(?i)(?<![a-z\d])([AB]?)[\s-]?(\d{1,5})(?!\d)", s)))


_NUMBER = re.compile(r"(?i)^\W*(ITM/ITL|ITL|ITM|DEC)?[\W_]*(\d{1,3})(?!\d)(?:[\s_.\u00b7\u2022-]+(.*?))?(?:[\s_\u00b7\u2022I-]+([123]|FT|SC))?$")


def parsed(slug: str, number: str, title: str) -> Doc:
    # What scanning made of the number: D.E.C, chamber l for 1, AI5 for A15
    clean = re.sub(r"(?i)D\W?E\W?C(?=[\W\d])", "DEC", re.sub(r"(?<=[ABab])I(?=\d)", "1", re.sub(r"(?<=-)l$", "1", re.sub(r"/8(?=61-FT)", "/B", number))))
    d = Doc(slug, re.sub(r"/8(?=61-FT)", "/B", number).strip(" -"), title, date=date_of(title))
    bare = re.sub(r"\s*\([^()]*\d{2,4}\s*\)\s*$", "", title)
    by_file = re.search(r"(?i)\bdoc\.?\s*\d+", bare)  # "B22 doc 122-T-Award ...": a document's number, not an award's
    d.kind = tidy(re.sub(r"(?i)^\W*(?:Cases?\s+)?(?:[AB]?-?\d+\s*(?:\([^)]*\))*(?:\s*,?\s*(?:and|&|/|,)\s*)?)+(?:[\s/]*(?:[AB]\s?\d+)?\s*\([^)]*\))*", "", bare))
    d.kind = re.sub(r"(?i)^doc\.?\s*\d+[\s-]*(?:(?:FT|T)\b)?[\s-]*", "", d.kind)
    d.kind = re.sub(r"(?i)\s*\b(?:No\.?)?\s*(?:ITM|ITL|DEC)?\s*\d+\s*$|-?(?:Full )?Chamber.*$", "", d.kind).strip(" -") or "Document"
    low = d.kind.lower()
    if re.match(r"(?:\w+ )?(?:correction|notification|amendment)", low):
        d.role = "correction"
    elif re.search(r"opinion|dissent|statement|declaration|comments|reason|reply|letter|note\b", low):
        d.role = "opinion"
    if m := _NUMBER.match(clean):
        d.no, d.series = int(m[2]), (m[1] or "").upper().split("/")[-1]
        d.cases = cases_in(m[3] or "")
    elif not by_file and (m := re.search(r"(?i)\bNo\.?\s*(?:ITM|ITL|DEC)?\s*(\d{1,3})\b", bare)):
        d.no = int(m[1])
    titled = re.search(r"(?i)\bNo\.?\s*(?:ITM|ITL|DEC)?\s*(\d{1,3})\b", bare)
    if d.no and titled and not by_file and int(titled[1]) != d.no:
        d.also = int(titled[1])
    if d.no and not d.series:
        d.series = "ITL" if "interlocutory" in low else "ITM" if low.startswith("interim") else "DEC" if low.startswith("decision") else "AWD" if d.role == "main" or m and d.cases else ""
    if front := re.match(r"(?i)\W*(?:Cases?\s+)?((?:[AB]\s?\d+\s*(?:\([^)]*\))*[\s,/&]*(?:and\s+)?)+|\d+(?=\s+doc))", bare):
        d.cases = list(dict.fromkeys(d.cases + cases_in(front[1])))
    return d


def kept(name: str, make):
    """make()'s answer, kept for a day."""
    p = reader.cache_dir() / "lists" / f"{name}.json"
    if p.is_file() and time.time() - p.stat().st_mtime < reader.TTL:
        return json.loads(p.read_text(encoding="utf-8"))
    got = make()
    reader.write(p, json.dumps(got, ensure_ascii=False))
    return got


def rows(markup: str) -> list[list[str]]:
    return [[u, tidy(a), tidy(t)] for u, a, t in re.findall(
        r'<a href="https://iusct\.com/cases/([^"/]+)/?">\s*Award number:\s*<b>(.*?)</b>\s*\|(.*?)</a>', markup, re.S)]


def _read_list() -> list[list[str]]:
    got = rows((reader.request(f"{SITE}/cases/") or b"").decode("utf-8", "replace"))
    if len(got) < 1000:  # some 1,400 in December 2026
        raise SystemExit(COULD_NOT.format(f"the Tribunal's list came with {len(got)} documents in the form expected.", f"{SITE}/cases/"))
    have = {u for u, _, _ in got}
    # The sitemap has a few that the list leaves out
    more = re.findall(r"<loc>https://iusct\.com/cases/([^<]+?)/?</loc>", (reader.request(f"{SITE}/wp-sitemap-posts-cases-1.xml") or b"").decode("utf-8", "replace"))
    for u in more:
        if u not in have:
            m = re.fullmatch(r"(.*?)-(\d{1,2}-[a-z]+-\d{4})(?:-\d)?", u)
            got.append([u, "-", f"{m[1].replace('-', ' ')} ({m[2].replace('-', ' ')})" if m else u.replace("-", " ")])
    return got


_docs: list[Doc] = []


def docs() -> list[Doc]:
    if not _docs:
        _docs.extend(parsed(*r) for r in kept("documents", _read_list))
    return _docs


def unique(found: list[Doc]) -> list[Doc]:
    """An award in joint cases stands in the list once for each case, with the same PDF: keep one."""
    out: dict[tuple, Doc] = {}
    for d in found:
        same = re.sub(r"[^0-9A-Z]", "", d.number.upper())
        key = (same, d.date, d.kind.lower()) if d.role == "main" and d.no and d.cases and len(same) > 3 else (d.slug,)
        if key in out:
            out[key].twins += 1
        else:
            d.twins = 0
            out[key] = d
    return list(out.values())


def by_slug(slug: str) -> Doc | None:
    return next((d for d in docs() if d.slug == slug), None)


# ---------------------------------------------------------------------------
# A document's own page


def data(d: Doc) -> dict[str, str]:
    """The site's data on a document, with its PDF under "pdf"."""
    markup = reader.page(d.url)
    if markup is None:
        raise SystemExit(COULD_NOT.format("the list has the document, but its page was not found.", d.url))
    box = re.search(r'class="infobox">(.*?)<!-- End of info', markup, re.S)
    out = {tidy(k).lower(): tidy(v) for k, v in re.findall(r"<b>([^<]*?):</b>(.*?)<hr>", box[1] if box else "", re.S)}
    files = list(dict.fromkeys(re.findall(r'href="(https?://iusct\.com/wp-content/uploads/[^"]+?\.pdf)"', markup, re.I)))
    out["pdf"], out["more"] = (files or [""])[0], " ".join(files[1:])
    if not box and not files:
        raise SystemExit(COULD_NOT.format("the document's page was not in the form expected.", d.url))
    return out


def parties(x: dict[str, str]) -> str:
    a, b = x.get("claimant", ""), x.get("respondent", "")
    return f"{a} v. {b}" if a and b else a or b


# ---------------------------------------------------------------------------
# The site's two searches


def fields(**want: str) -> tuple[list[Doc], int]:
    """(documents, how many there are) by the site's own data: claimant, respondent,
    arbitrators, chamber, case_no, documentnumber. It matches parts of words."""
    q = {k: "" for k in ("awardno", "case_no", "claimant", "respondent")} | want | {"do_search": "Search"}
    found: dict[str, Doc] = {}
    total, page = 1, 1
    while (page - 1) * 15 < total and page <= 20:
        url = f"{SITE}/main-search/{f'page/{page}/' if page > 1 else ''}?{urllib.parse.urlencode(q)}"
        text = reader.page(url)
        n = re.search(r"([\d,]+)\s+results?\s*<", text or "")
        if not n:
            if text and "No result found" in text:
                return [], 0
            raise SystemExit(COULD_NOT.format("the site's search did not answer in the form expected.", f"{SITE}/main-search/"))
        total = int(n[1].replace(",", ""))
        part = text[text.find("Results:"):n.start()]
        for u in re.findall(r'href="https://iusct\.com/cases/([^"/]+)/?"', part):
            if d := by_slug(u):
                found[u] = d
        page += 1
    return list(found.values()), total


def words(q: str, page: int = 1) -> tuple[int, list[str]]:
    """(hits, addresses of the PDFs on this page of ten)."""
    url = f"{SITE}/{f'page/{page}/' if page > 1 else ''}?{urllib.parse.urlencode({'s': q})}"
    text = reader.page(url)
    if text is None:
        return 0, []
    n = re.search(r"<h2>\s*([\d,]+)\s+Results?", text)
    if not n:
        if "class='search-container'" in text and "category-list-block" not in text:
            return 0, []
        raise SystemExit(COULD_NOT.format("the full-text search did not answer in the form expected.", url))
    found = re.findall(r"class='category-title'><a href=\"([^\"]+)", text)
    return int(n[1].replace(",", "")), list(dict.fromkeys(found))


_FILE = re.compile(r"(?i)/([ABC])[-\s]?(\d+)[^/]*?doc[-_.\s]*(\d+)[^/]*\.pdf$")


def file_parts(url: str) -> tuple[str, str] | None:
    """("24", "305") from .../C24-Doc-305.pdf: the case and the document number."""
    m = _FILE.search(url)
    return (("" if m[1].upper() == "C" else m[1].upper()) + m[2], m[3]) if m else None


def doc_of(url: str) -> Doc | None:
    """The document that a PDF belongs to, None when it is not found. The site keeps some
    files twice, in two folders: the copy belongs to the same document."""
    p = reader.cache_dir() / "lists" / "files.json"
    known = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    if url in known:
        return by_slug(known[url])
    parts = file_parts(url)
    if not parts:
        return None
    case, no = parts
    found = fields(documentnumber=no, **({"case_no": case} if case.isdigit() else {}))[0]
    if not case.isdigit():  # "B123" is case B1, claims 2 and 3
        found.sort(key=lambda d: not any(case.startswith(c) for c in d.cases))
    for d in found[:6]:
        if data(d)["pdf"].rsplit("/", 1)[-1].lower() == url.rsplit("/", 1)[-1].lower():
            known[url] = d.slug
            reader.write(p, json.dumps(known))
            return d
    return None
