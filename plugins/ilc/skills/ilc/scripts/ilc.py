#!/usr/bin/env python3
"""ilc.py - the International Law Commission, read live from legal.un.org:
topics, final texts, articles with their commentaries, annual reports,
documents (A/CN.4/...) and Yearbooks. Stdlib only, and `pdftotext` (poppler).
How the site is built: docs/ilc.md in the repo.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
from reader import page, plain  # noqa: E402

VERSION = "0.1.12"
ILC = "https://legal.un.org/ilc/"
ODS = "https://documents.un.org/api/symbol/access?s={}&l={}&t=pdf"  # the ILC's page links to docs.un.org for its reports since 2022
LANGUAGES = ("en", "fr")


def report_path(text: str) -> str | None:
    """The file on legal.un.org for ILC reports, documents and Yearbooks."""
    # "A/CN.4/507 and Add.1", "a/56/10, p. 40"
    t = re.sub(r"\s+", "", re.sub(r"(?i)\s+and\s+(?:add|corr)\..*$|,\s*(?:pp?|paras?)\.?\s*\d.*$", "", text))
    t = re.sub(r"(?i)^a/cn\.4/", "A/CN.4/", re.sub(r"(?i)^a/(?=\d)", "A/", t))
    if m := re.fullmatch(r"(?i)A/CN\.4/SR\.?(\d+)", t):
        return f"documentation/english/summary_records/a_cn4_sr{m.group(1)}.pdf"
    if m := re.fullmatch(r"A/(\d{2,3})/10", t):
        return f"documentation/english/reports/a_{m.group(1)}_10.pdf"
    if m := re.fullmatch(r"A/CN\.4/(\d+)((?:/(?:Add|Corr|Rev)\.\d+)*)", t):
        return f"documentation/english/a_cn4_{m.group(1)}{m.group(2).lower().replace('/', '_').replace('.', '')}.pdf"
    m = re.search(r"\b(?:yearbook|ybilc|yilc)\b.*?((?:19|20)\d\d)", text, re.I) or re.search(r"((?:19|20)\d\d)\D*\b(?:yearbook|ybilc|yilc)\b", text, re.I)
    if m:
        rest = text[:m.start(1)] + " " + text[m.end(1):]
        vol = re.search(r"\bvol(?:ume|\.)?\s*(II|I|2|1)\b|(?<=[-, ])(II|I)(?=[/-]\d)", rest, re.I)
        part = re.search(r"\b(?:part|pt\.?)\s*(three|two|one|3|2|1|III|II|I)\b|\(\s*(3|2|1)\s*\)|\bII?[/-](3|2|1)\b", rest, re.I)
        number = {"one": 1, "1": 1, "i": 1, "two": 2, "2": 2, "ii": 2, "three": 3, "3": 3, "iii": 3}
        v = number[(vol.group(1) or vol.group(2)).casefold()] if vol else 1 if m.group(1) == "1949" else 2  # 1949 has one volume
        p = number[next(x for x in part.groups() if x).casefold()] if part else 0
        return f"publications/yearbooks/english/ilc_{m.group(1)}_v{v}" + (f"_p{p}" if p else "") + ".pdf"
    return None


def ilc_file(target: str) -> str | None:
    """The path under legal.un.org/ilc/ of a link to a PDF there."""
    m = re.search(r"(?:legal\.un\.org/(?:docs/\?path=\.\./)?ilc/|^)([\w/.-]+\.pdf)", target)
    return m.group(1) if m else None


def open_doc(a) -> str:
    """Fetch and introduce a document (or the user's own PDF); its text."""
    if a.file:
        a.pdf, a.text_file, text = reader.user_file(a.file)
        a.path = ""
        print(f"The user's file: {a.pdf}")
        return text
    target = a.target.pop(0) if a.target else ""
    path = ilc_file(target) or report_path(target) or final_text(target)
    if not path:
        raise SystemExit(f"No ILC document in {target!r}. Give a topic (\"9_6\", \"state responsibility\"), a link from `topic`, a report "
                         "(A/56/10), a document (A/CN.4/507) or a Yearbook (\"Yearbook 2001 vol II part 2\").")
    if a.lang == "fr":
        path = path.replace("/english/", "/french/")
    url, report = ILC + path, re.search(r"/reports/a_(\d+)_10\.pdf$", path)
    if report and int(report.group(1)) >= 77:
        url = ODS.format(f"A/{report.group(1)}/10", a.lang)
    got = reader.fetch(re.sub(r"\W+", "_", path[:-4])[-70:], url)
    if not got and url != ILC + path:
        raise SystemExit(f"NOT FOUND: {url}\nThe number may be wrong. Do not fill the gap from memory.")
    if not got:
        raise SystemExit(f"NOT FOUND on the ILC's site: {ILC}{path}\nThe number may be wrong, or the file named otherwise: `topic <topic> "
                         "--docs WORDS` gives the links. Do not fill the gap from memory.")
    a.pdf, text = got
    a.path = path
    a.text_file = reader.text_file(a.pdf)
    print(f"URL: {reader.link(url)}")
    if (y := re.search(r"Extract from the Yearbook of the International Law Commission\W*(\d{4}\W+vol\W+[IV]+(?:\s*\(\d\))?)", re.sub(r"\s+", " ", text[:3000]))):
        print(f"PAGE NUMBERS ARE THE YEARBOOK'S ({re.sub(' ,', ',', y.group(1))}): cite the Yearbook with them, never the document (\"A/56/10, p. 40\").")
    if reader.garbled(text):
        year = re.search(r"_(\d{4})(?:_\w+)?\.pdf$", path)
        report = f"A/{int(year.group(1)) - 1945}/10" if year else ""
        raise SystemExit("UNREADABLE TEXT: this PDF stores its letters in a scrambled code. Do not quote from it."
                         + (f" The annual report of that year, {report}, prints the same text: `article {report} N`, `grep {report} WORDS`."
                            if report and "/commentaries/" in path else " Read its pages as images (pdftoppm -r 110 -png)."))
    reader.warn_scan(a.pdf, text, _year(path) < 1998)
    return text


def _year(path: str) -> int:
    """Roughly when the text was printed: until about 1997 the PDFs are scans."""
    if m := re.search(r"/a_(\d+)_10\.pdf$", path):
        return int(m.group(1)) + 1945
    if m := re.search(r"/a_cn4_(\d+)", path):  # A/CN.4/490 is from 1998
        return 1997 if int(m.group(1)) < 480 else 1998
    m = re.search(r"_((?:19|20)\d\d)", path)
    return int(m.group(1)) if m else 9999


def final_text(target: str) -> str | None:
    """A topic's text with commentaries, else its final text."""
    hits = matching(target)
    if not hits:
        return None
    if len(hits) > 1:
        raise SystemExit("Several topics; use the number:\n" + "\n".join(f"  {k:<14} {name}" for k, name in hits))
    files = [u for u in dict(links(page(f"{ILC}texts/{hits[0][0]}.shtml") or "")) if u.startswith(ILC)]
    best = [u for u in files if "/commentaries/" in u] or [u for u in files if "/conventions/" not in u]
    if not best:
        raise SystemExit(f"{hits[0][1]}: no final text on the ILC's page yet. `topic {hits[0][0]} --docs WORDS` lists its documents.")
    if len(best) > 1:
        raise SystemExit("Several texts; give the link:\n" + "\n".join(f"  {u}" for u in best))
    print(f"{hits[0][1]} ({hits[0][0]})")
    return best[0].removeprefix(ILC)


def cmd_get(a) -> None:
    text = open_doc(a)
    print(f"PDF:  {a.pdf}\nText: {a.text_file}  ({text.count(chr(12))} pages, {len(text.split())} words)")
    if arts := articles(text):
        print(f"{len(arts)} articles (or conclusions, guidelines ...) with commentaries; read one by `article`.")
    if not arts or "/commentaries/" not in a.path:
        print(pt.numbering(text))


# "Article 4. Conduct of organs", "Article 16.[fn 71] Formulation ..." (in scans
# also "Article 36. 18S Amendment": a misread marker), "Conclusion 3" on a line of
# its own, "3.2.3 Reactions to ..." (guidelines). Never "article 32 consists".
_TOP = r"(?:^|(?<=\f))"  # a line's start, also at the top of a page
_MARKER = r"(?: ?(?:\*+|\[fn [^\]]*\]))"
_ARTICLE = re.compile(rf"(?m){_TOP}(?:(?:Draft |Projet d[e’'] ?)?(Articles?|ARTICLES?|Conclusion|Principle|Principe|Guideline|Directive|Rule) "
                      rf"(\d \d(?= ?\.)|\d{{1,3}}(?:\.\d+)*(?: ?(?:bis|ter|quater))?|I(?= ?\.)|premi[eè]re?){_MARKER}*"
                      rf"(?: *$| ?[.:—–-]+{_MARKER}* ?(?:(?:(?=\w*\d)\w{{1,4}}|[a-z]{{1,3}}) )?(?=[A-ZÀ-Ý“\"\[(]|$))"
                      r"|(\d(?:\.\d+)+)\.? (?=[A-Z\[]))")
_COMMENTARY = re.compile(rf"(?m){_TOP}[ ]*(?:Commentary|COMMENTARY|Commentaires?)[ ]*$")
_PARA = re.compile(rf"(?m){_TOP}\(?(\d{{1,3}})\) ")  # French: "1) "


def articles(text: str) -> list[tuple[str, str, int]]:
    """(kind, number, position) of the headings that have a commentary below
    them. An annual report can have several texts, and so an article 1 twice."""
    marks = [m.start() for m in _COMMENTARY.finditer(text)]
    if len(marks) < 3:
        return []
    heads = [((m.group(1) or "Guideline").capitalize().removesuffix("s"), "1" if (m.group(2) or "").startswith(("prem", "I")) else re.sub(r"(?<=\d) (?=\d)", "", m.group(2) or m.group(3)), m.start()) for m in _ARTICLE.finditer(text)]
    out, done = [], 0
    for c in marks:  # the heading nearest above each commentary
        above = [h for h in heads if done <= h[2] < c]
        done = c
        if not above:
            continue
        group = [above.pop()]
        # Two articles can share the commentary below the second (1966: 27 and 28).
        while above and _follows(above[-1], group[0]) and not _PARA.search(text, above[-1][2], group[0][2]):
            group.insert(0, above.pop())
        if len(group) > 3:  # a text printed without commentaries, right before
            group = group[-1:]
        out += group
    return [h for i, h in enumerate(out) if _in_turn(out, i)]


def _follows(a: tuple[str, str, int], b: tuple[str, str, int]) -> bool:
    return a[1].isdigit() and b[1].isdigit() and int(b[1]) == int(a[1]) + 1


def _in_turn(heads: list[tuple[str, str, int]], i: int) -> bool:
    """False for a heading out of sequence. Parts and chapters have commentaries
    too, and the line above can then be some article named in the text."""
    n = [int(h[1]) if h[1].isdigit() else 0 for h in heads]
    here, before = n[i], n[i - 1] if i else 0
    after = n[i + 1] if i + 1 < len(n) else 0
    if not here or here in (1, before + 1) or not (before or i == 0):
        return True
    if here < before:  # another text begins: its numbers must go on from here
        return here < after <= here + 3
    return here < after or (after <= 1 and here <= before + 5)


def title(text: str, head: tuple[str, str, int]) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\[fn [^\]]*\]", "", text[head[2]:head[2] + 300].split("\n\n")[0]))[:110]


def _numbered(body: str, start: int) -> list[tuple[int, int]]:
    """The commentary's own paragraphs (n, position): a quotation can have
    numbered paragraphs of its own, so only the next number in turn counts."""
    chain: list[tuple[int, int]] = []
    for m in _PARA.finditer(body, start):
        if int(m.group(1)) == (chain[-1][0] if chain else 0) + 1:
            chain.append((int(m.group(1)), m.start()))
    return chain


def _last_end(text: str, start: int, end: int) -> int:
    """Where the last paragraph of a commentary ends at the latest. When it is
    also the last of its text, another chapter follows without any mark."""
    p = start
    for _ in range(3):
        p = text.find("\f", p, end) + 1
        if not p:
            return end
    return p


def _end(text: str, own: int, following: int) -> tuple[int, bool]:
    """Where the commentary that begins at `own` ends: at the next article, or
    before a second "Commentary" line, which belongs to an article whose heading
    was not recognised (True)."""
    other = _COMMENTARY.search(text, own + 12, following)
    if not other:
        return following, False
    # That article's own text stands above the line: leave it out too, from what looks like its heading.
    like = list(re.finditer(rf"(?m){_TOP}(?:Draft )?(?:Article|ARTICLE|Conclusion|Principle|Guideline)\b.{{0,120}}$", text[own:other.start()]))
    return (own + like[-1].start() if like and other.start() - own - like[-1].start() < 6000 else other.start()), True


def reading(text: str, pos: int) -> str:
    """The sentence above a text in a report that says which reading it is from."""
    said = ""
    for m in re.finditer(rf"(?m){_TOP}\(?\d{{1,3}}[.)] [^\n]", text[:pos]):
        near = re.sub(r"\s+", " ", re.sub(r"\[fn [^\]]*\]", "", text[m.start():m.start() + 1500]))
        if re.match(r"\S+ (?:The|A) (?:consolidated )?texts? of (?:the )?(?:\w+ )*(?:articles?|conclusions?|principles?|guidelines?|rules?)\b"
                    r".{0,250}\b(?:adopted|reading)\b", near, re.I):
            said = near
    whole, said = said, re.split(r"(?<=[a-z:])[.:] ?(?=[A-Z\d(]|$)", said)[0]
    if said == whole and said:  # no end found: say that it goes on
        said += " [...]"
    return said if re.search("adopted|reading", said) else ""


def places(text: str) -> list[tuple[int, str]]:
    """(position, name) of every article and commentary paragraph, in order."""
    found, out = articles(text), []
    for i, h in enumerate(found):
        own = _COMMENTARY.search(text, h[2]).start()
        end, unknown = _end(text, own, next((x[2] for x in found[i + 1:] if x[2] > own), len(text)))
        shared = i + 1 < len(found) and found[i + 1][2] < own
        name = f"{h[0]} {h[1]}"
        out.append((h[2], f"{title(text, h)[:80]}"))
        if not shared:
            chain = _numbered(text[:end], own)
            out += [(p, f"{name}, commentary para. ({n})") for n, p in chain]
            if unknown:
                out.append((end, f"after the commentary to {name} (an article whose heading was not recognised)"))
            if chain and (stop := _last_end(text, chain[-1][1], end)) < end:
                out.append((stop, f"after the commentary to {name} (another part of the document)"))
    return sorted(out)


def cmd_grep(a) -> None:
    """As in reader.py, but placed by article and commentary paragraph."""
    words = a.target if a.file else a.target[1:]
    a.target = a.target[:1]
    text, phrase = open_doc(a), pt.norm(" ".join(words))
    where = places(text)
    if not where or not phrase:
        reader.grep_in(text, words, a.limit)
        return
    reader.grep_placed(text, " ".join(words), a.limit, where)


def cmd_article(a) -> None:
    wanted = a.target.pop()
    text = open_doc(a)
    found = articles(text)
    same = [i for i, h in enumerate(found) if h[1].casefold() == wanted.casefold()]
    bare = [h for m in _ARTICLE.finditer(text) if (h := ((m.group(1) or "Guideline").capitalize(), m.group(2) or m.group(3), m.start()))[1] == wanted
            and h[2] not in {x[2] for x in found} and not re.search(r"\.{4}|(?:\. ){3}|\D \d{1,3}$", title(text, h))]
    also = [f"  PDF page {text.count(chr(12), 0, h[2]) + 1}: {title(text, h)}" for h in bare[:8]]
    if also:
        also.insert(0, f"Also headed {wanted}, with no commentary of its own there (read them with `page`):")
    if not same:
        numbers = {int(h[1]) for h in found if h[1].isdigit()}
        if wanted.isdigit() and {int(wanted) - 1, int(wanted) + 1} <= numbers:
            also.append(f"The articles before and after it are there, so its heading was probably misread: look at the pages after article {int(wanted) - 1}.")
        raise SystemExit("\n".join(also + [""]) + f"No article {wanted} with a commentary was recognised in this document." + (" It has " + ", ".join(h[1] for h in found[:80]) + "."
                         if found else " Use a text \"with commentaries\" (`topic`), or `para`/`grep`."))
    if len(same) > 1 and not a.nth:
        print(f"{len(same)} articles {wanted}, from different texts. Choose with --nth:")
        for k, i in enumerate(same, 1):
            print(f"  --nth {k}  PDF page {text[:found[i][2]].count(chr(12)) + 1}: {title(text, found[i])}")
            if "/reports/" in getattr(a, "path", "") and (said := reading(text, found[i][2])):
                print(f"           the report, above that text: {said}")
        print("\n".join(also))
        return
    if a.nth > len(same):
        raise SystemExit(f"There are {len(same)}.")
    at = same[max(a.nth, 1) - 1]
    start = found[at][2]
    own = _COMMENTARY.search(text, start).start()  # shared, if another article stands between
    end, unknown = _end(text, own, next((h[2] for h in found[at + 1:] if h[2] > own), len(text)))
    body, printed = text[start:end], pt.printed_pages(text)
    first = pt.page_name(text, start, printed)
    where = f"[{found[at][0]} {wanted}, from PDF page {text[:start].count(chr(12)) + 1}{f', printed page {first}' if first else ''}]"
    if "/commentaries/" in getattr(a, "path", "") and first == str(text.count("\f", 0, start) + 1):
        reader.note("the printed page numbers are this PDF's own, not the annual report's or the Yearbook's.")
    path = getattr(a, "path", "")
    if "/reports/" in path and (said := reading(text, start)):
        reader.note(f"first or second reading? The report says above this text: \"{said}\"")
    elif "/yearbooks/" in path:
        said = reading(text, start)
        reader.note("first or second reading? " + (f"The Yearbook says above this text: \"{said}\"" if said else
                    "A Yearbook also prints texts adopted provisionally or on first reading, and this script did not find which this is: "
                    "check the chapter's introduction, and do not give the text as final before that."))
    if unknown:
        reader.note("the heading of the next article was not recognised. It is left out here: see the pages that follow.")
    mark = _COMMENTARY.search(body)
    chain = _numbered(body, mark.start())
    run = chain[-1][0] if chain else 0
    if a.para:
        asked = pt.ranges(a.para)
        ends = [p for _, p in chain[1:]] + [_last_end(body, chain[-1][1], len(body)) if chain else 0]
        got = [(n, p, e) for (n, p), e in zip(chain, ends) if any(lo <= n <= hi for lo, hi in asked)]
        if not got:
            raise SystemExit(f"{where}\nThere is no paragraph {a.para} in the commentary: it has paragraphs (1) to ({run}).")
        if max(hi for _, hi in asked) > run:
            print(f"[the commentary ends with paragraph ({run})]")
        print(f"\n{title(text, found[at])}")
        for n, p, e in got:
            pg = pt.page_name(text, start + p, printed)
            print(f"\n[commentary, para. ({n}), PDF page {text[:start + p].count(chr(12)) + 1}{f', printed page {pg}' if pg else ''}]\n"
                  + _with_notes(text, start + p, start + e))
            if n == run and e < len(body):
                print("[the last paragraph of this commentary: what follows it on these pages can be another part of the document]")
        return
    print(f"\n{where}\n{_with_notes(text, start, start + mark.start())}\n\nThe commentary has paragraphs (1) to ({run}): --para 3, or --para 1-5.")
    if a.full:
        whole = body[mark.start():]
        print("\n" + whole.replace("\f", "\n\n[next page]\n\n").strip())
        # The commentary ends above the notes of its last page.
        rest = [n for k, n in _notes(text, start + mark.start(), end)[1] if not re.search(rf"(?m)^\[fn {re.escape(k)}\] ", whole)]
        if rest:
            print("\n[notes of the last page]\n\n" + "\n".join(rest))


def _with_notes(body: str, start: int, end: int) -> str:
    """A paragraph across pages: its text, then its own footnotes."""
    text, used = _notes(body, start, end)
    return text + ("\n\n" + "\n".join(n for _, n in used) if used else "")


def _notes(body: str, start: int, end: int) -> tuple[str, list[tuple[str, str]]]:
    """(the text from start to end without the pages' notes, [(number, note)] for the notes it refers to)"""
    page_at = body.rfind("\f", 0, start) + 1
    own, notes, last, more = [], {}, "", False
    pos = page_at
    for pg in body[page_at:].split("\f"):
        m = re.search(r"(?m)^\[fn [^\]]+\] ", pg)
        foot = m.start() if m else len(pg)
        a, b = max(start - pos, 0), min(end - pos, foot)
        chunk = pg[a:b] if b > a else ""
        if a == 0 and pos > start:  # the running head of a new page
            chunk = chunk.split("\n\n", 1)[-1]
        if chunk.strip():
            own.append(chunk.strip())
        for n in re.split(r"(?m)^(?=\[fn [^\]]+\] )", pg[foot:]):
            if n.startswith("[fn continued]"):  # the end of the last note on the page before
                if last:
                    notes[last] += "\n" + n.removeprefix("[fn continued]").strip()
            elif k := re.match(r"\[fn ([^\]]+)\]", n):
                last = k.group(1)
                notes[last] = n.strip()
        pos += len(pg) + 1
        if more:
            break
        more = pos >= end  # one page more: the last note can go on there
    text = "\n[next page]\n".join(own)
    marks = list(dict.fromkeys(re.findall(r"(?<=\S)\[fn ([^\]]+)\]", text)))
    used = [(k, re.sub(r"\n\d{1,4}\s*\n?(?:GE\.\d\d-\d+)?\s*$|\nGE\.\d\d-\d+\s*(?:\d{1,4}\s*)?$", "", notes[k]) if k in notes else
             f"[fn {k}] (the note was not found: see the page)") for k in marks]
    return text, used


_NAMES = {**dict.fromkeys(("arsiwa", "articles on state responsibility", "draft articles on state responsibility", "statsansvarsartiklene",
                           "statsansvar"), "9_6"), **dict.fromkeys(("dario", "ario"), "9_11")}


def topics() -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    for m in re.finditer(r'(?s)<a [^>]*href="(?:\.\./summaries/)?(\d+(?:_\w+)?)\.shtml"[^>]*>(.*?)</a>', page(ILC + "guide/gfra.shtml") or ""):
        seen.setdefault(m.group(1), plain(m.group(2)))
    if not seen:
        raise SystemExit(f"The ILC's list of topics could not be read. Give the user the link: {ILC}guide/gfra.shtml")
    return list(seen.items())


def matching(text: str) -> list[tuple[str, str]]:
    words, every = _NAMES.get(pt.norm(text), pt.norm(text)), topics()
    same = [x for x in every if words in (x[0], pt.norm(x[1]))]
    return same or [x for x in every if words and all(w in pt.norm(x[1]) for w in words.split())]


def links(markup: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r'(?s)<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', markup):
        url = html.unescape(m.group(1))
        if (p := ilc_file(url)) and "/statute/" not in p:  # in every page's menu
            out.append((ILC + p, plain(m.group(2))))
        elif d := re.search(r"docs\.un\.org/(?:en/)?(.+)", url):
            out.append((urllib.parse.unquote(d.group(1)), plain(m.group(2))))
    return out


def cmd_topic(a) -> None:
    hits = matching(" ".join(a.words)) if a.words else topics()
    if len(hits) != 1:
        for k, name in hits:
            print(f"  {k:<14} {name}")
        print(f"\n{len(hits)} topics. " + ("Choose one: `topic 9_6`." if hits else "`topic` alone lists them all."))
        return
    key, name = hits[0]
    print(f"{name} ({key})\nTexts: {ILC}texts/{key}.shtml\nAnalytical Guide: {ILC}guide/{key}.shtml")
    if not a.docs:
        texts = links(page(f"{ILC}texts/{key}.shtml") or "")
        print("\nFinal texts:" if texts else "\nNo final texts on the ILC's page.")
        for url, name in texts:
            print(f"  {name}\n    {url}")
    guide = page(f"{ILC}guide/{key}.shtml") or ""
    heads = [(m.start(), plain(m.group(2))) for m in re.finditer(r"(?s)<h([2-5])[^>]*>(.*?)</h\1>", guide)]
    if not a.docs:
        print("\nIts documents (reports, comments by governments, summary records) are in the Analytical Guide: --docs WORDS lists "
              "those whose title or number has the words, e.g. --docs \"special rapporteur\".")
        return
    want, shown = pt.norm(a.docs).split(), 0
    print(f"\nIn the Analytical Guide, with {a.docs!r}:")
    for m in re.finditer(r"(?s)<tr\b[^>]*>(.*?)</tr>", guide):
        found = list(dict.fromkeys(links(m.group(1))))
        head = next((h for p, h in reversed(heads) if p < m.start()), "")
        line = plain(m.group(1))
        if found and all(w in pt.norm(f"{head} {line}") for w in want):
            shown += 1
            if shown <= a.limit:
                about = plain(m.group(1).split("</td>")[0])
                print(f"\n  [{head}] {about if len(about) < 420 else about[:200] + ' ... ' + about[-200:]}")
                found.sort(key=lambda x: "summary_records" in x[0])  # the documents first
                for u, name in found[:20]:
                    print(f"    {name}: {u}")
                if len(found) > 20:
                    print(f"    + {len(found) - 20} more in this row: see the Guide")
    print(f"\n{shown} entries" + (f", {a.limit} shown (--limit N)" if shown > a.limit else ""))


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="ilc.py", description="The International Law Commission")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("topic", help="topics, a topic's final texts, and its documents")
    t.add_argument("words", nargs="*", help="words of the topic, or its number (9_6)")
    t.add_argument("--docs", help="list the topic's documents with these words")
    t.add_argument("--limit", type=int, default=25)
    t.set_defaults(run=cmd_topic)
    g = sub.add_parser("get", help="fetch a document: topic, report, document, Yearbook or link")
    g.add_argument("target", nargs="*")
    reader.document_options(g, LANGUAGES)
    g.set_defaults(run=cmd_get)
    r = sub.add_parser("article", help="an article (conclusion, guideline ...) with its commentary: DOCUMENT 4")
    r.add_argument("target", nargs="+")
    reader.document_options(r, LANGUAGES)
    r.add_argument("--para", help="paragraphs of the commentary: 3 or 1-5")
    r.add_argument("--nth", type=int, default=0, help="which one, when the document has several with that number")
    r.add_argument("--full", action="store_true", help="the whole commentary")
    r.set_defaults(run=cmd_article)
    reader.add_commands(sub, LANGUAGES, grep=cmd_grep)
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in sub.choices:  # options may stand anywhere, also between the words
        a = sub.choices[argv[0]].parse_intermixed_args(argv[1:])
        a.cmd = argv[0]
    else:
        a = p.parse_args(argv)
    a.run(a)


reader.configure("ilc", VERSION, open_doc)

if __name__ == "__main__":
    main()
