"""Searches juris.ohchr.org, OHCHR's database of the UN treaty bodies'
decisions on individual complaints, through its own advanced search form
(blazor.py). Why the skill may, and within what limits: docs/un-doc.md in the
repo. One search is one session: the site computes the whole result first
(2 s by its subject index, 20-30 s in full text) and then hands out pages of
ten at almost no cost, so all the pages wanted are read in that session.
"""
from __future__ import annotations

import difflib
import re
import time
from datetime import date

from blazor import BlazorError, Node, Page

BASE = "https://juris.ohchr.org/"
FORM = "AdvancedSearch"
COMMITTEES = ("CAT", "CCPR", "CED", "CEDAW", "CERD", "CESCR", "CMW", "CRC", "CRPD")
LISTS = {"committee": "multiselectCommittee", "state": "multiselectCountry", "issue": "multiselectIssues"}
TYPES = ("Decision on merits", "Inadmissibility decision", "Admissibility decision", "Discontinuance decision",
         "Follow-up report", "Friendly settlement")
COLUMNS = ("author", "committee", "state", "date", "issues", "articles", "communication", "type")
SEARCH_SECONDS = 90
FIRST_DAY = "1970-01-01"  # before any committee took up its work
FOUND = re.compile(r"(\d+) results found")


def answers(name: str, args: list):
    """What a desktop browser tells the page. A wrong type here makes the
    server drop the session or rebuild the page in a loop."""
    if name.endswith("initMediaQuery"):
        return "min-width: 769px" in args[1]["media"]
    if name.endswith("getLocationHost"):
        return "juris.ohchr.org"
    if name.endswith("supportsTouchEvents"):
        return False
    return None


def _class(n: Node) -> str:
    return n.attrs.get("class") or ""


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


class Unknown(Exception):
    """A filter value the form does not have; carries the close ones."""


class Search:
    def __init__(self, user_agent: str):
        self.page = Page(BASE, FORM, user_agent, answers)
        self.page.wait(lambda: self.page.find("input", id="inputEnterText"), 30, quiet=0.7)

    def _settle(self, quiet=0.5, seconds=10):
        self.page.wait(lambda: True, seconds, quiet=quiet)

    def _object(self, node: Node | None) -> int:
        while node is not None:
            for v in node.attrs.values():
                if v in self.page.objects:
                    return self.page.objects[v][1]
            node = node.parent
        raise BlazorError("the search form has changed: a filter was not found")

    def _options(self) -> list[Node]:
        return self.page.find_all("li", has=lambda n: "k-list-item" in _class(n))

    def options(self, field: str) -> list[str]:
        obj = self._open(field)
        names = [n.content() for n in self._options()]
        self._close(obj)
        return names

    def _open(self, field: str) -> int:
        obj = self._object(self.page.find("input", id=LISTS[field]))
        self.page.call(obj, "MultiSelect_Focus", [{}])
        self.page.call(obj, "MultiSelect_Click", [{}])
        self.page.wait(self._options, 15, quiet=0.4)
        return obj

    def _close(self, obj: int) -> None:
        self.page.call(obj, "Popup_Close", [{}])
        self._settle()

    def choose(self, field: str, wanted: list[str]) -> list[str]:
        """Pick values in one of the form's lists; returns their exact names."""
        obj, picked = self._open(field), []
        for w in wanted:
            nodes = {n.content(): n for n in self._options()}
            name = next((x for x in nodes if fold(x) == fold(w)), None)
            if name is None:
                near = [x for x in nodes if fold(w) in fold(x)]
                near = near or difflib.get_close_matches(w, list(nodes), 8, 0.6)
                near = near or [x for x in nodes if any(p in fold(x) for p in fold(w).split() if len(p) > 3)]
                raise Unknown(f'The database has no {field} "{w}".' + (" Close: " + "; ".join(near[:12]) if near else ""))
            self.page.fire(nodes[name], "click")
            self._settle()
            picked.append(name)
        self._close(obj)
        return picked

    def set_date(self, which: str, day: date) -> None:
        """which: "From Date" or "To Date"."""
        obj = self._object(self.page.find("input", placeholder=which))
        shown = f"{day.day:02d} {day:%B} {day.year}"
        value = {"dateValue": f"{day.isoformat()} 00:00:00", "inputElementValue": shown, "isInCaretMode": False}
        self.page.call(obj, "DateInput_Focus", [{"inputElementValue": "dd MMMM yyyy"}])
        self.page.call(obj, "DateInput_UpdateDate", [value])
        self.page.call(obj, "DateInput_Blur", [value])
        self._settle()

    def choose_type(self, name: str) -> None:
        self.page.fire(self.page.find("input", placeholder="Select Decision"), "input", {"value": name})
        self.page.wait(lambda: any(fold(n.content()) == fold(name) for n in self._options()), 15, quiet=0.4)
        self.page.fire(next(n for n in self._options() if fold(n.content()) == fold(name)), "click")
        self._settle()

    def _items(self, within: Node | None = None) -> list[Node]:
        nodes = within.walk() if within else self.page.nodes()
        return [n for n in nodes if n is not within and n.kind == "element" and "k-treeview-item" in _class(n).split()]

    @staticmethod
    def _label(item: Node) -> str:
        """The item's own label, without spaces and those of its children."""
        leaf = next((n for n in item.walk() if "k-treeview-leaf-text" in _class(n).split()), None)
        return re.sub(r"\s+", "", leaf.content()).casefold() if leaf else ""

    def _expand(self, item: Node) -> list[Node]:
        if not self._items(item):
            toggle = next((n for n in item.walk() if "k-treeview-toggle" in _class(n).split() and "click" in n.events), None)
            if toggle is None:
                return []
            self.page.fire(toggle, "click")
            self.page.wait(lambda: self._items(item), 15, quiet=0.4)
        return self._items(item)

    def choose_article(self, wanted: str) -> list[str]:
        """Tick an article, "7", "9(3)" or "OP-ICCPR 5", with all below it.
        The tree is there only when a committee is chosen; without a treaty in
        `wanted`, it is the first one, the committee's main convention."""
        if not self._items():
            self.page.fire(self.page.find("input", placeholder="Articles"), "click")
            self.page.wait(self._items, 15, quiet=0.4)
        roots = [i for i in self._items() if i.attrs.get("aria-level", "1") == "1"]
        treaty, _, rest = wanted.strip().rpartition(" ") if re.match(r"[A-Za-z]", wanted.strip()) else ("", "", wanted)
        root = roots[0] if not treaty else next((r for r in roots if self._label(r) == fold(treaty).replace(" ", "")), None)
        if root is None:
            raise Unknown(f'No treaty "{treaty}" for this committee. It has: ' + "; ".join(self._label(r).upper() for r in roots))
        goal, level = re.sub(r"\s+", "", rest).casefold(), self._expand(root)
        while True:
            hit = next((i for i in level if self._label(i) == goal), None)
            if hit is not None:
                break
            above = [i for i in level if goal.startswith(self._label(i) + "(")]
            deeper = self._expand(above[-1]) if above else []
            if not deeper or len(deeper) == len(level):
                raise Unknown(f'No article "{rest}" in {self._label(root).upper()}. Near it: '
                              + "; ".join(self._label(i) for i in (deeper or level))[:300])
            level = deeper
        box = next(n for n in hit.walk() if n.name == "input" and "change" in n.events)
        before = self._articles()
        self.page.fire(box, "change", {"value": True})
        self._settle()
        added = [x for x in self._articles() if x not in before]
        if not added:
            raise BlazorError(f"article {wanted} could not be ticked")
        return added

    def _articles(self) -> list[str]:
        v = self.page.find("input", placeholder="Articles").attrs.get("value") or ""
        return [x.strip() for x in v.split(",") if x.strip()]

    def details(self) -> str:
        """The search as the site itself repeats it above the results."""
        m = re.search(r"SEARCH DETAILS (.*?) Edit New", self.page.text())
        return m.group(1) if m else ""

    def run(self, words: str, filters: dict) -> int:
        """Number of hits. Never trusts a search the site did not repeat back."""
        expect = [v for f in LISTS if filters.get(f) for v in self.choose(f, filters[f])]
        for a in filters.get("article") or []:
            expect += self.choose_article(a)
        if filters.get("since") or filters.get("until"):  # one end alone: the site leaves the date out
            ends = (("From Date", filters.get("since") or FIRST_DAY), ("To Date", filters.get("until") or date.today().isoformat()))
            for field, text in ends:
                day = date.fromisoformat(text)
                self.set_date(field, day)
                expect.append(f"{day.day:02d} {day:%B} {day.year}")
        if filters.get("type"):
            self.choose_type(filters["type"])
            expect.append(filters["type"])
        if words:
            self.page.fire(self.page.find("input", id="inputEnterText"), "change", {"value": words})
            self._settle(0.4)
        go = self.page.find("button", has=lambda n: "btn-form-search" in _class(n))
        if go is None:
            raise BlazorError("the search form has changed: no search button")
        self.page.fire(go, "click")
        self.page.wait(self._done, SEARCH_SECONDS, quiet=0.7)
        said = fold(self.details())
        missing = [w for w in re.findall(r"\w+", fold(words)) if w not in said]
        unseen = [v for v in expect if fold(v) not in said]
        # Long lists are cut short: "Articles 3,3 (1) AND 1 more"
        if len(unseen) > sum(int(n) for n in re.findall(r"and (\d+) more", said)):
            missing += unseen
        if missing:
            raise BlazorError(f"the site searched for something else ({self.details()!r}; missing: {', '.join(missing)})")
        return int(FOUND.search(self.page.text()).group(1))

    def _loading(self) -> bool:
        """The page's own "Loading..." marker. The results table always holds
        one too, hidden: that one says nothing."""
        for n in self.page.nodes():
            if n.kind == "element" and "k-loader-container" in _class(n).split():
                up = n.parent
                while up is not None and "k-grid" not in _class(up).split():
                    up = up.parent
                if up is None:
                    return True
        return False

    def _done(self) -> bool:
        return bool(FOUND.search(self.page.text())) and not self._loading()

    def rows(self) -> list[dict]:
        out = []
        for tr in self.page.find_all("tr", has=lambda n: "k-master-row" in _class(n)):
            cells = [n for n in tr.walk() if n.kind == "element" and n.name == "td"]
            row = dict(zip(COLUMNS, (c.content() for c in cells)))
            if row.get("communication") == "listcount":  # the site's placeholder
                row["communication"] = "(several communications)"
            row["url"] = next((n.attrs["href"] for c in cells for n in c.walk() if n.attrs.get("href")), "")
            ids = (re.fullmatch(r"download(\d+)", n.attrs.get("id") or "") for n in tr.walk())
            row["case"] = next((m.group(1) for m in ids if m), "")
            out.append(row)
        return out

    def turn_to(self, n: int) -> None:
        def button():
            return self.page.find("button", title=f"Page {n}")
        b = button()
        if b is None:  # the pager shows ten numbers at a time
            raise BlazorError(f"page {n} is not on offer")
        first = 10 * (n - 1) + 1
        self.page.fire(b, "click")
        self.page.wait(lambda: re.search(rf"\b{first} - \d+ of", self.page.text()) and not self._loading(), 30, quiet=0.3)

    def close(self) -> None:
        self.page.close()


def search(user_agent: str, words: str, filters: dict, pages: int) -> dict:
    t, s = time.time(), Search(user_agent)
    try:
        total = s.run(words, filters)
        took, hits = time.time() - t, s.rows()
        for n in range(2, min(pages, (total + 9) // 10) + 1):
            time.sleep(0.5)
            s.turn_to(n)
            hits += s.rows()
        if total and not hits:
            raise BlazorError(f"{total} hits, but none could be read: the results page has changed")
        return {"total": total, "details": s.details(), "hits": hits, "seconds": round(took, 1),
                "requests": s.page.requests}
    finally:
        s.close()
