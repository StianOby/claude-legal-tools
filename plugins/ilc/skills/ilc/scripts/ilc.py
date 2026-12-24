#!/usr/bin/env python3
"""ilc.py - the International Law Commission, read live from legal.un.org:
topics, final texts, articles with their commentaries, annual reports,
documents (A/CN.4/...) and Yearbooks. Stdlib only, and `pdftotext` (poppler).
How the site is built: docs/ilc.md in the repo.
"""
from __future__ import annotations

import argparse
import bisect
import html
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
from reader import page, plain  # noqa: E402

VERSION = "0.1.2"
ILC = "https://legal.un.org/ilc/"
LANGUAGES = ("en", "fr")


def report_path(text: str) -> str | None:
    """The file on legal.un.org for ILC reports, documents and Yearbooks."""
    t = re.sub(r"\s+", "", text)
    if m := re.fullmatch(r"A/(\d{2,3})/10", t):
        return f"documentation/english/reports/a_{m.group(1)}_10.pdf"
    if m := re.fullmatch(r"A/CN\.4/(\d+)((?:/(?:Add|Corr|Rev)\.\d+)*)", t):
        return f"documentation/english/a_cn4_{m.group(1)}{m.group(2).lower().replace('/', '_').replace('.', '')}.pdf"
    m = re.search(r"\b(?:yearbook|ybilc|yilc)\b.*?((?:19|20)\d\d)", text, re.I) or re.search(r"((?:19|20)\d\d)\D*\b(?:yearbook|ybilc|yilc)\b", text, re.I)
    if m:
        rest = text[:m.start(1)] + " " + text[m.end(1):]
        vol = re.search(r"\bvol(?:ume|\.)?\s*(II|I|2|1)\b", rest, re.I)
        part = re.search(r"\b(?:part|pt\.?)\s*(two|one|2|1|II|I)\b|\(\s*(2|1)\s*\)", rest, re.I)
        two = {"two", "2", "ii"}
        v = 2 if not vol or vol.group(1).casefold() in two else 1
        p = (part.group(1) or part.group(2)).casefold() if part else ""
        return f"publications/yearbooks/english/ilc_{m.group(1)}_v{v}" + (f"_p{2 if p in two else 1}" if p and v == 2 else "") + ".pdf"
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
    got = reader.fetch(re.sub(r"\W+", "_", path[:-4])[-70:], ILC + path)
    if not got:
        raise SystemExit(f"NOT FOUND on the ILC's site: {ILC}{path}\nThe number may be wrong, or the file named otherwise: `topic <topic> "
                         "--docs WORDS` gives the links. Do not fill the gap from memory.")
    a.pdf, text = got
    a.path = path
    a.text_file = a.pdf.with_suffix(".txt")
    print(f"URL: {reader.link(ILC + path)}")
    if reader.garbled(text):
        year = re.search(r"_(\d{4})(?:_\w+)?\.pdf$", path)
        report = f"A/{int(year.group(1)) - 1945}/10" if year else ""
        raise SystemExit("UNREADABLE TEXT: this PDF stores its letters in a scrambled code. Do not quote from it."
                         + (f" The annual report of that year, {report}, prints the same text: `article {report} N`, `grep {report} WORDS`."
                            if report and "/commentaries/" in path else " Read its pages as images (pdftoppm -r 110 -png)."))
    year = re.search(r"_(19\d\d)", path)
    reader.warn_scan(a.pdf, text, bool(year and "yearbooks" in path and int(year.group(1)) < 1998))
    return text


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
                      rf"(\d \d(?= ?\.)|\d{{1,3}}(?:\.\d+)*(?: ?(?:bis|ter|quater))?|premi[eè]re?){_MARKER}*"
                      rf"(?: *$| ?[.:—–-]+{_MARKER}* ?(?:(?:(?=\w*\d)\w{{1,4}}|[a-z]) )?(?=[A-ZÀ-Ý“\"\[(]|$))"
                      r"|(\d(?:\.\d+)+)\.? (?=[A-Z\[]))")
_COMMENTARY = re.compile(rf"(?m){_TOP}[ ]*(?:Commentary|COMMENTARY|Commentaires?)[ ]*$")
_PARA = re.compile(rf"(?m){_TOP}\(?(\d{{1,3}})\) ")  # French: "1) "


def articles(text: str) -> list[tuple[str, str, int]]:
    """(kind, number, position) of the headings that have a commentary below
    them. An annual report can have several texts, and so an article 1 twice."""
    marks = [m.start() for m in _COMMENTARY.finditer(text)]
    if len(marks) < 3:
        return []
    heads = [((m.group(1) or "Guideline").capitalize().removesuffix("s"), "1" if (m.group(2) or "").startswith("prem") else re.sub(r"(?<=\d) (?=\d)", "", m.group(2) or m.group(3)), m.start()) for m in _ARTICLE.finditer(text)]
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


def places(text: str) -> list[tuple[int, str]]:
    """(position, name) of every article and commentary paragraph, in order."""
    found, out = articles(text), []
    for i, h in enumerate(found):
        own = _COMMENTARY.search(text, h[2]).start()
        end = next((x[2] for x in found[i + 1:] if x[2] > own), len(text))
        shared = i + 1 < len(found) and found[i + 1][2] < own
        name = f"{h[0]} {h[1]}"
        out.append((h[2], f"{title(text, h)[:80]}"))
        if not shared:
            chain = _numbered(text[:end], own)
            out += [(p, f"{name}, commentary para. ({n})") for n, p in chain]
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
    flat, at = pt.normed(text)
    printed, starts = pt.printed_pages(text), [p for p, _ in where]
    groups: dict[tuple[int, str], list[int]] = {}
    hits = [m.start() for m in re.finditer(rf"(?<!\w){re.escape(phrase)}", flat)]
    for h in hits:
        i = bisect.bisect_right(starts, at[h]) - 1
        groups.setdefault((i, where[i][1] if i >= 0 else "before the first article"), []).append(h)
    print(f"\n{pt.times(len(hits))} of {' '.join(words)!r}, in {len(groups)} places" + (f"; {a.limit} shown (--limit N):" if len(groups) > a.limit else ":"))
    for (_, name), hs in list(groups.items())[:a.limit]:
        pos = at[hs[0]]
        pg, pr = text[:pos].count("\f") + 1, pt.page_name(text, pos, printed)
        lo, hi = max(at[max(hs[0] - 90, 0)], text.rfind("\f", 0, pos) + 1), at[min(hs[0] + len(phrase) + 110, len(at) - 1)]
        print(f"  - {name}, PDF page {pg}{f' (printed {pr})' if pr else ''}{f', {len(hs)} times' if len(hs) > 1 else ''}: ..."
              + re.sub(r"\s+", " ", re.sub(r"(?<=\w)-\n(?=[a-z])", "", text[lo:hi])).strip() + "...")
    if hits:
        reader.note("a hit in a footnote is placed under the last paragraph on its page. Read the place before you cite it.")
    else:
        reader.note("only this form of the words was looked for: try another form, or one word of it.")


def cmd_article(a) -> None:
    wanted = a.target.pop()
    text = open_doc(a)
    found = articles(text)
    same = [i for i, h in enumerate(found) if h[1].casefold() == wanted.casefold()]
    if not same:
        raise SystemExit(f"No article {wanted} with a commentary in this document." + (" It has " + ", ".join(h[1] for h in found[:80]) + "."
                         if found else " Use a text \"with commentaries\" (`topic`), or `para`/`grep`."))
    if len(same) > 1 and not a.nth:
        print(f"{len(same)} articles {wanted}, from different texts. Choose with --nth:")
        for k, i in enumerate(same, 1):
            print(f"  --nth {k}  PDF page {text[:found[i][2]].count(chr(12)) + 1}: {title(text, found[i])}")
        return
    if a.nth > len(same):
        raise SystemExit(f"There are {len(same)}.")
    at = same[max(a.nth, 1) - 1]
    start = found[at][2]
    own = _COMMENTARY.search(text, start).start()  # shared, if another article stands between
    end = next((h[2] for h in found[at + 1:] if h[2] > own), len(text))
    body, printed = text[start:end], pt.printed_pages(text)
    first = pt.page_name(text, start, printed)
    where = f"[{found[at][0]} {wanted}, from PDF page {text[:start].count(chr(12)) + 1}{f', printed page {first}' if first else ''}]"
    mark = _COMMENTARY.search(body)
    chain = _numbered(body, mark.start())
    run = chain[-1][0] if chain else 0
    if a.para:
        lo, hi = pt.ranges(a.para)[0]
        ends = [p for _, p in chain[1:]] + [_last_end(body, chain[-1][1], len(body)) if chain else 0]
        got = [(n, p, e) for (n, p), e in zip(chain, ends) if lo <= n <= hi]
        if not got:
            raise SystemExit(f"{where}\nThe commentary has paragraphs (1) to ({run}).")
        for n, p, e in got:
            pg = pt.page_name(text, start + p, printed)
            print(f"\n[commentary, para. ({n}), PDF page {text[:start + p].count(chr(12)) + 1}{f', printed page {pg}' if pg else ''}]\n"
                  + _with_notes(body, p, e))
            if n == run and e < len(body):
                print("[the last paragraph of this commentary: what follows it on these pages can be another part of the document]")
        return
    print(f"\n{where}\n{_with_notes(body, 0, mark.start())}\n\nThe commentary has paragraphs (1) to ({run}): --para 3, or --para 1-5.")
    if a.full:
        print("\n" + body[mark.start():].replace("\f", "\n\n[next page]\n\n").strip())


def _with_notes(body: str, start: int, end: int) -> str:
    """A paragraph across pages: its text, then its own footnotes."""
    page_at = body.rfind("\f", 0, start) + 1
    own, notes = [], {}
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
            if k := re.match(r"\[fn ([^\]]+)\]", n):
                notes[k.group(1)] = n.strip()
        pos += len(pg) + 1
        if pos >= end:
            break
    text = "\n[next page]\n".join(own)
    used = [notes[k] for k in re.findall(r"(?<=\S)\[fn ([^\]]+)\]", text) if k in notes]
    return text + ("\n\n" + "\n".join(used) if used else "")


def topics() -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    for m in re.finditer(r'(?s)<a [^>]*href="(?:\.\./summaries/)?(\d+(?:_\w+)?)\.shtml"[^>]*>(.*?)</a>', page(ILC + "guide/gfra.shtml") or ""):
        seen.setdefault(m.group(1), plain(m.group(2)))
    if not seen:
        raise SystemExit(f"The ILC's list of topics could not be read. Give the user the link: {ILC}guide/gfra.shtml")
    return list(seen.items())


def matching(text: str) -> list[tuple[str, str]]:
    words, every = pt.norm(text), topics()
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
                for u, name in found[:6]:
                    print(f"    {name}: {u}")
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
    a = p.parse_args(argv)
    a.run(a)


reader.configure("ilc", VERSION, open_doc)

if __name__ == "__main__":
    main()
