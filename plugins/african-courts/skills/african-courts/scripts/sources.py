"""Where the decisions are found: the African Court's own database, and the Case
Law Analyser of IHRDA (an NGO), which searches the full text and is the only open
source for the ECOWAS Court. How the sites behave: docs/african-courts.md in the
repo.
"""
from __future__ import annotations

import datetime
import gzip
import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
import zlib
from dataclasses import asdict, dataclass, field

import pdf_text as pt
import reader

COURT = "https://ajudata.african-court.org"
IHRDA = "https://caselaw.ihrda.org"
AFRICAN, ECOWAS, EACJ, COMESA = "African Court", "ECOWAS Court", "East African Court of Justice", "COMESA Court of Justice"
KINDS = {AFRICAN: "59fb1f73c01ffe324453baed", ECOWAS: "5a0424a43fd6452f890c3f69"}  # IHRDA's own ids
LANGUAGES = {"en": "English", "fr": "French", "pt": "Portuguese", "ar": "Arabic"}
MOST = 300   # hits in one answer; more than either court has with a sensible search
COULD_NOT = "COULD NOT CHECK: {} This does not mean that there is nothing. Try once more later, or give the user this link: {}"


# The respondents that the Court's list has had, for reading the names of files
_STATES = ["Algeria", "Benin", "Burkina Faso", "Cabo Verde", "Cameroon", "Cote d'Ivoire", "Gabon", "Gambia", "Ghana", "Guinea", "Guinea-Bissau", "Kenya", "Liberia", "Libya",
           "Malawi", "Mali", "Morocco", "Mozambique", "Niger", "Nigeria", "Rwanda", "Senegal", "Sierra Leone", "South Africa", "Sudan", "Tanzania", "Togo", "Tunisia"]


def _core(names: list[str]) -> set[str]:
    """The words that tell one State from another."""
    words = {w for x in names for w in re.findall(r"[a-z]+", pt.norm(x.replace("_", " ")))}
    return {"togo" if w == "togolese" else w for w in words if len(w) > 3} - {"republic", "united", "federal", "democratic", "people", "peoples", "african", "africa", "union", "south"}


@dataclass
class Doc:
    """One text: a decision, a separate opinion, an advisory opinion."""
    id: str
    court: str
    numbers: list[str]
    date: str
    kind: str
    name: str
    files: dict[str, str]                    # {language: address}
    states: list[str] = field(default_factory=list)
    of: str = ""                             # an opinion's or a correction's decision
    judges: str = ""
    more: dict = field(default_factory=dict)  # IHRDA's data on an ECOWAS decision
    label: str = ""                          # the name that the Court gave the file

    @property
    def doubt(self) -> str:
        """The file's name, when it names another State than the list does (014/2026: Mali in the list, Malawi in the file)."""
        mine, there = _core(self.states), _core([self.label])
        return self.label if self.label and mine and not mine & there and there & _core(_STATES) else ""

    @property
    def against(self) -> list[str]:
        """The States to search by: the list's, and in doubt the file name's too."""
        return self.states + ([x for x in _STATES if _core([x]) & _core([self.label])] if self.doubt else [])

    @property
    def main(self) -> bool:
        """A judgment or a ruling that can end a case; not an order, an opinion or a correction."""
        return not self.of and (self.court != AFRICAN or self.kind == "Advisory opinion" or bool(re.match(r"Judgment|Rulings \((?:Juris|Admiss)", self.kind)))

    @property
    def title(self) -> str:
        if self.id[0] == "a" and self.court == AFRICAN:  # its name has the number
            return self.name if len(self.name) < 230 else self.name[:230].rsplit(" ", 1)[0] + " ..."
        return f"{', '.join(self.numbers[:4])}{' ...' if len(self.numbers) > 4 else ''} {self.name}".strip()


def kept(name: str, make):
    """make()'s answer, kept for a day."""
    p = reader.cache_dir() / "lists" / f"{name}.json"
    if p.is_file() and time.time() - p.stat().st_mtime < reader.TTL:
        return json.loads(p.read_text(encoding="utf-8"))
    got = make()
    reader.write(p, json.dumps(got, ensure_ascii=False))
    return got


def _raw(url: str, lang: str = "en") -> bytes:
    """The answer, sent compressed: the lists are megabytes, and this makes them an eighth (docs/african-courts.md).
    lang: IHRDA has a record and an index for each language, and goes by this header alone."""
    opener = urllib.request.build_opener()
    opener.addheaders = [("Accept-Encoding", "gzip"), ("Accept-Language", lang)]
    urllib.request.install_opener(opener)
    try:
        data = reader.request(url) or b""
    finally:
        urllib.request.install_opener(urllib.request.build_opener())
    try:
        return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    except (OSError, EOFError, zlib.error):  # cut off on the way
        return b""


def ask(url: str, lang: str = "en") -> dict:
    try:
        got = json.loads(_raw(url, lang))
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise SystemExit(COULD_NOT.format("the database did not answer in the form expected.", url.split("/api")[0]))
    return got


def tidy(s) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


# ---------------------------------------------------------------------------
# The African Court


def _all(path: str, step: int) -> list[dict]:
    """Every row of a list that comes `step` at a time."""
    out: dict[int, dict] = {}
    total, start = 1, 0
    while start < total:
        got = ask(f"{COURT}/apidata/{path}?start={start}&length={step}")
        if not isinstance(got.get("data"), list) or not isinstance(got.get("total"), int):
            raise SystemExit(COULD_NOT.format("the Court's list was not in the form expected.", COURT))
        out |= {x["id"]: x for x in got["data"]}
        total, start = got["total"], start + step
    if len(out) < total:
        raise SystemExit(COULD_NOT.format(f"the Court's list came with {len(out)} of {total} entries.", COURT))
    return list(out.values())


def _files(x: dict, what: str) -> dict[str, str]:
    return {lang: f["path"] for lang in LANGUAGES if (f := x.get(f"{lang}_{what}_file")) and f.get("path")}


def _name(legal: dict) -> str:
    who = tidy((legal.get("applicant") or {}).get("en_designation"))
    against = ", ".join(_states(legal))
    return f"{who} v. {against}" if against else who


def _states(legal: dict) -> list[str]:
    return [tidy(d.get("en_title")) for d in legal.get("defendants") or []] or [x for x in [tidy(legal.get("en_respondent"))] if x]


def _read_decisions() -> list[dict]:
    out = []
    for d in _all("decisions", 150):
        legals = d.get("legals") or []
        numbers = [x["case_number"] for x in legals]
        one = dict(court=AFRICAN, numbers=numbers, states=sorted({s for x in legals for s in _states(x)}))
        name = (_name(legals[0]) if legals else "") + (f" and {len(legals) - 1} more" if len(legals) > 1 else "")
        date = str(d.get("decision_date") or "")[:10]
        out.append(asdict(Doc(id=str(d["id"]), date=date, kind=tidy((d.get("decision_type") or {}).get("en_designation")) or "Decision",
                              name=name, files=_files(d, "decision"), label=tidy((d.get("en_decision_file") or {}).get("file_name")), **one)))
        for o in d.get("opinions") or []:
            judges = ", ".join(tidy(j.get("name")) for j in o.get("judges") or [])
            kind = tidy((o.get("opinion_type") or {}).get("en_designation") or (o.get("opinion_type") or {}).get("en_title")) or "Opinion"
            out.append(asdict(Doc(id=f"o{o['id']}", date=str(o.get("opinion_date") or date)[:10], kind=kind, name=name, files=_files(o, "opinion"),
                                  of=str(d["id"]), judges=judges, **one)))
        for e in d.get("erratums") or []:
            out.append(asdict(Doc(id=f"e{e['id']}", date=str(e.get("erratum_date") or "")[:10], kind="Corrigendum", name=name,
                                  files=_files(e, "erratum"), of=str(d["id"]), **one)))
    return out


def _plain_rows(markup: str, table: str) -> list[str]:
    m = re.search(rf'(?s)<table id="{table}".*?</table>', markup)
    return re.findall(r"(?s)<tr>(.*?)</tr>", m.group(0))[1:] if m else []


def _read_advisory() -> list[dict]:
    """The lists of advisory proceedings are pages, not data; without the files, which stand on a page for each."""
    out = []
    for page in ("advisory-finalised", "advisory-pending"):
        rows = _plain_rows(_raw(f"{COURT}/{page}").decode("utf-8", "replace"), "advisory")
        if not rows:
            raise SystemExit(COULD_NOT.format("the Court's list of advisory opinions was not in the form expected.", f"{COURT}/{page}"))
        for r in rows:
            slug = re.search(r"details-advisory/([\w-]+)", r)
            cells = [html.unescape(tidy(re.sub(r"<[^>]+>", " ", c))) for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", r)]
            dates = re.findall(r'data-order="([\d-]*)"', r)
            if slug and (m := re.fullmatch(r"(\d{3})-?(\d{4})", slug.group(1))):
                out.append(asdict(Doc(id="a" + slug.group(1), court=AFRICAN, numbers=[f"{m[1]}/{m[2]}"], date=(dates + ["", ""])[1],
                                      kind="Advisory opinion" if (dates + ["", ""])[1] else "Request for an advisory opinion (pending)",
                                      name=cells[1] if len(cells) > 1 else "", files={})))
    return out


def advisory_files(doc: Doc) -> list[Doc]:
    """The documents of one advisory proceeding, from its page."""
    def make() -> list[dict]:
        rows = _plain_rows(_raw(f"{COURT}/details-advisory/{doc.id[1:]}").decode("utf-8", "replace"), "advisory-details")
        if not rows:
            raise SystemExit(COULD_NOT.format("the page of the advisory opinion was not in the form expected.", f"{COURT}/details-advisory/{doc.id[1:]}"))
        out = []
        for i, r in enumerate(rows, 1):
            cells = re.findall(r"(?s)<td[^>]*>(.*?)</td>", r)
            files = {x[1].lower(): x[0] for x in re.findall(r'(?s)<a href="(https?://[^"]+)".*?\s([A-Z]{2})\s*</a>', cells[-1])}
            date = re.search(r"(?s)<span[^>]*>(.*?)</span>", cells[1])
            what = html.unescape(tidy(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<span[^>]*>.*?</span>", " ", cells[1]))))
            if files:
                out.append(asdict(Doc(id=f"{doc.id}.{i}", court=AFRICAN, numbers=doc.numbers, date=_long_date(date.group(1)) if date else doc.date, kind=what,
                                      name=doc.name, files={k: v for k, v in files.items() if k in LANGUAGES}, of="" if what.lower() == "advisory opinion" else doc.id)))
        return out
    return [Doc(**x) for x in kept(f"advisory-{doc.id}", make)]


def _long_date(s: str) -> str:
    try:
        return datetime.datetime.strptime(tidy(s), "%d %b %Y").date().isoformat()
    except ValueError:
        return tidy(s)


def african() -> list[Doc]:
    return [Doc(**x) for x in kept("decisions-2", _read_decisions) + kept("advisory", _read_advisory)]


def _read_cases() -> list[dict]:
    return [_case(c) for c in _all("all", 50)]


def _case(c: dict) -> dict:
    """What the Court's database says of a case; not the applicant's address and the like, which it has fields for."""
    return {"number": c["case_number"], "name": _name(c), "states": _states(c), "received": str(c.get("reception_date") or "")[:10],
            "status": tidy((c.get("case_status") or {}).get("en_title")), "carried_out": tidy((c.get("status") or {}).get("en_designation_status")),
            "subjects": [tidy(t.get("en_thematic")) for t in c.get("thematics") or []],
            "articles": [[tidy((a.get("traity") or {}).get("en_short_code") or (a.get("traity") or {}).get("en_designation_traity")), tidy(str(a.get("article") or "")),
                          tidy(a.get("en_article_designation")), tidy((a.get("pivot") or {}).get("violation_status"))] for a in c.get("articles") or []]}


def cases() -> list[dict]:
    return kept("cases", _read_cases)


def case_data(number: str) -> dict | None:
    got = ask(f"{COURT}/apidata/all?full_search={number}")
    return next((_case(c) for c in got.get("data") or [] if c.get("case_number") == number), None)


# ---------------------------------------------------------------------------
# IHRDA


def _labels(meta: dict, key: str) -> list[str]:
    return [tidy(v.get("label")) for v in meta.get(key) or [] if tidy(v.get("label")) and tidy(v.get("label")) != "None Indicated"]


def day_of(meta: dict) -> str:
    v = next((v["value"] for v in meta.get("year_decided") or [] if v.get("value")), None)
    return (datetime.date(1970, 1, 1) + datetime.timedelta(seconds=v)).isoformat() if v else ""


def ihrda(court: str, words: str = "", lang: str = "en") -> list[dict]:
    """IHRDA's records of one court, all of them or those with the words, reduced to what is used."""
    def make() -> list[dict]:
        q = {"types": json.dumps([KINDS[court]]), "limit": MOST}
        if words:
            q |= {"searchTerm": words}
        rows, total = [], 1
        while len(rows) < total:
            got = ask(f"{IHRDA}/api/search?" + urllib.parse.urlencode(q | {"from": len(rows)}), lang)
            if not isinstance(got.get("rows"), list) or not isinstance(got.get("totalRows"), int):
                raise SystemExit(COULD_NOT.format("IHRDA's search did not answer in the form expected.", IHRDA))
            total = got["totalRows"]
            if not got["rows"]:
                break
            rows += got["rows"]
        if len(rows) < total:
            raise SystemExit(COULD_NOT.format(f"IHRDA's list came with {len(rows)} of {total} entries.", IHRDA))
        return [{"id": r["sharedId"], "title": tidy(r["title"]), "date": day_of(r["metadata"]), "kind": ", ".join(_labels(r["metadata"], "type_of_document")),
                 "states": _labels(r["metadata"], "country"), "outcome": _labels(r["metadata"], "outcome"), "subjects": _labels(r["metadata"], "keywords"),
                 "app": [tidy(v.get("value")) for v in r["metadata"].get("eccj_app_no_") or []],
                 "summary": tidy(" ".join(re.sub(r"<[^>]+>", " ", str(v.get("value") or "")) for v in r["metadata"].get("case_headnotes") or [])),
                 "alleged": _labels(r["metadata"], "african_charter_rights_alleged_to_be_violated"), "violated": _labels(r["metadata"], "african_charter_rights_violated"),
                 "not_violated": _labels(r["metadata"], "african_charter_rights_not_violated"),
                 "files": [[d.get("language") or "", tidy(d.get("originalname")), f"{IHRDA}/api/files/{d['filename']}", d.get("totalPages") or 0]
                           for d in r.get("documents") or [] if d.get("filename")],
                 "excerpts": [[s.get("page"), html.unescape(tidy(re.sub(r"</?b>", "", s.get("text") or "")))] for s in (r.get("snippets") or {}).get("fullText") or []]}
                for r in rows]
    key = hashlib.sha1(f"{court}|{words}|{lang}".encode()).hexdigest()[:14]
    return kept(f"ihrda-{key}", make)


_CODES = {"eng": "en", "fra": "fr", "por": "pt", "arb": "ar", "ara": "ar"}
_FRENCH = re.compile(r"(?i)\bfre?n?\b|arr[eê]t|\bc\.\s|r[eé]publique|\bc_l_|\betat\b")
_PORTUGUESE = re.compile(r"(?i)\bpt\b|\bpor\b|ac[oó]rd[aã]o|rep[uú]blica\b")


def language(code: str, name: str) -> str:
    """The language that IHRDA read in the file; of a scan it reads none ("other"), and then the file's name can tell."""
    if code in _CODES:
        return _CODES[code]
    flat = re.sub(r"[_\-]+", " ", name)
    if re.search(r"(?i)\beng?(?:lish)?\b", flat):
        return "en"
    return "fr" if _FRENCH.search(flat) else "pt" if _PORTUGUESE.search(flat) else "?"


ECOWAS_NO = re.compile(r"(?i)\b(APP|JU[DG]|R+U+[LD]|ADD|ORD)\w*[\s/:._-]*([O0-9]\d{0,2})[\s/:._-]+((?:20)?\d\d)\b")


def ecowas_no(text: str) -> list[str]:
    """["JUD/05/08"] from "ECW/CCJ/JUD/05/08", "ECW/CCJ:JUD/5/2008", "ECW/CCJ/JUG/O5/08"."""
    out = []
    for what, n, y in ECOWAS_NO.findall(text):
        what = what.upper()
        what = "JUD" if what.startswith("J") else "RUL" if what.startswith("R") else what
        out.append(f"{what}/{int(n.upper().replace('O', '0')):02}/{y[-2:]}")
    return out


def ecowas() -> list[Doc]:
    out = []
    for r in ihrda(ECOWAS):
        files: dict[str, str] = {}
        for code, name, url, _ in r["files"]:
            lang = language(code, name)
            files.setdefault(lang if lang not in files else f"{lang}{sum(k.startswith(lang) for k in files) + 1}", url)
        numbers = [f"ECW/CCJ/{n}" for n in dict.fromkeys(ecowas_no(r["title"]) or [y for x in r["app"] for y in ecowas_no(x)])]
        name = re.sub(r"^\W*ECW.*?\d+\s*/\s*\d\d(?:/REV)?\b\W*", "", r["title"], count=1)
        out.append(Doc(id=r["id"], court=ECOWAS, numbers=numbers, date=r["date"], kind=r["kind"] or "Decision", name=name, files=files, states=r["states"], more=r))
    return out


# ---------------------------------------------------------------------------
# From IHRDA's records to the African Court's decisions


def african_nos(text: str) -> list[str]:
    """["007/2015"] from "007/2015", "13/11", "007 12", "No.001 2013"."""
    m = re.findall(r"(?<!\d)(\d{1,3})\s*[/\- ]\s*((?:20)?[012]\d)(?!\d)", text.split(" v")[0][:60])
    return [f"{int(n):03}/{y if len(y) == 4 else '20' + y}" for n, y in m]


def _apart(a: str, b: str) -> int:
    try:
        return abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days)
    except ValueError:
        return 10 ** 6


def is_opinion(r: dict) -> bool:
    """Whether IHRDA's record is a judge's opinion, and not an advisory opinion."""
    return "pinion" in r["kind"] + r["title"] and not re.search(r"(?i)advisory", r["kind"]) and ("dvisory" not in r["title"] or bool(re.search(r"(?i)separate|dissent", r["kind"] + r["title"])))


def opinions(r: dict, docs: list[Doc], decisions: list[Doc]) -> list[Doc]:
    """The Court's files for an opinion that IHRDA has: the judge's whose name is in the title, else all in the decision."""
    of = {d.id for d in decisions}
    mine = [d for d in docs if d.of in of and "pinion" in d.kind]
    title = pt.norm(re.sub(r"[^\w\s]", " ", r["title"])).split()
    own = [d for d in mine if any(w in title for j in d.judges.split(",") for w in pt.norm(j).split() if len(w) > 3)]
    return own or mine


def court_docs(r: dict, docs: list[Doc]) -> list[Doc]:
    """The Court's own decisions that IHRDA's record can be: that of the same date, else the only one of its kind, else all in the case."""
    nos = set(african_nos(r["title"]))
    advisory = "advisory" in r["title"].lower()
    mine = [d for d in docs if not d.of and nos & set(d.numbers) and ("dvisory" in d.kind) == advisory]
    same = [d for d in mine if _apart(d.date, r["date"]) <= 5]
    if not same and not is_opinion(r) and re.search(r"(?i)judge?ment|ruling|decision", r["kind"]) and len(ends := [d for d in mine if d.main]) == 1:
        return ends
    return same or mine


def summaries() -> set[str]:
    """The records that hold only the Court's press summary: IHRDA has those of 2026 in the judgment's place, called judgments."""
    return {r["id"] for r in ihrda(AFRICAN, '"JUDGMENT SUMMARY"') if r["files"] and all(f[3] <= 12 for f in r["files"]) and any(e[0] in (1, 2) for e in r["excerpts"])}


def covered(docs: list[Doc]) -> set[str]:
    """The ids of the Court's judgments, rulings and advisory opinions whose text IHRDA has."""
    out: set[str] = set()
    short = summaries()
    for r in ihrda(AFRICAN):
        if is_opinion(r) or not r["files"] or r["id"] in short:
            continue
        found = [d for d in court_docs(r, docs) if d.main]
        if len(found) == 1 or any(_apart(d.date, r["date"]) <= 5 for d in found):
            out |= {d.id for d in found if len(found) == 1 or _apart(d.date, r["date"]) <= 5}
    return out


def same_words(words: str, text: str) -> bool:
    """Whether all the words stand in the text, whatever the accents, capitals and signs between them."""
    flat = lambda x: pt.norm(re.sub(r"[^\w\s]", " ", x))  # noqa: E731
    text = flat(text)
    return all(w in text for w in flat(words).split())
