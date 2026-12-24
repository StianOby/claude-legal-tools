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
STEP_SECONDS = 40  # for one step in the form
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
        self._until(lambda: self.page.find("input", id="inputEnterText"), "the search form")
        self._until(lambda: all(map(self._registered, self._fields())), "the form's filters", quiet=0.3)

    def _until(self, ready, what: str, quiet: float = 0.0):
        return self.page.wait(ready, STEP_SECONDS, quiet=quiet, what=what)

    def _confirmed(self) -> None:
        """The server has carried out all that was asked."""
        self._until(lambda: True, "the server's confirmation", quiet=0.2)

    def _fields(self) -> list[Node]:
        found = [self.page.find("input", id=i) for i in LISTS.values()]
        found += [self.page.find("input", placeholder=p) for p in ("From Date", "To Date")]
        if None in found:
            raise BlazorError("the search form has changed: a filter is missing")
        return found

    def _registered(self, node: Node | None) -> int | None:
        """The server's object behind a field; it is told after the form is drawn."""
        while node is not None:
            for v in node.attrs.values():
                if v in self.page.objects:
                    return self.page.objects[v][1]
            node = node.parent
        return None

    def _object(self, node: Node | None) -> int:
        if node is None:
            raise BlazorError("the search form has changed: a filter is missing")
        return self._until(lambda: self._registered(node), "a filter to be ready")

    def _options(self, **field) -> list[Node]:
        """What the field's own list shows now; none when it is closed."""
        box = self.page.find("input", **field)
        own = box.attrs.get("aria-controls") if box else None
        lists = [n for n in self.page.nodes() if n.kind == "element" and n.name == "ul" and own and n.attrs.get("id") == own]
        return [n for u in lists for n in u.walk() if n.name == "li" and "k-list-item" in _class(n).split()]

    def _chips(self) -> list[str]:
        return [n.content() for n in self.page.nodes() if n.kind == "element" and "k-chip" in _class(n).split()]

    def choose(self, field: str, wanted: list[str]) -> list[str]:
        """Pick values in one of the form's lists; returns their exact names."""
        box, picked = {"id": LISTS[field]}, []
        for w in wanted:
            if not self._options(**box):  # it closes after each choice
                obj = self._object(self.page.find("input", **box))
                self.page.call(obj, "MultiSelect_Focus", [{}])
                self.page.call(obj, "MultiSelect_Click", [{}])
            nodes = {n.content(): n for n in self._until(lambda: self._options(**box), f"the form's list ({field})", quiet=0.2)}
            name = next((x for x in nodes if fold(x) == fold(w)), None)
            if name is None:
                near = [x for x in nodes if fold(w) in fold(x)]
                near = near or difflib.get_close_matches(w, list(nodes), 8, 0.6)
                near = near or [x for x in nodes if any(p in fold(x) for p in fold(w).split() if len(p) > 3)]
                raise Unknown(f'The database has no {field} "{w}".' + (" Close: " + "; ".join(near[:12]) if near else ""))
            if name in picked:
                continue
            self.page.fire(nodes[name], "click")
            self._until(lambda: name in self._chips(), f'"{name}" to be chosen', quiet=0.2)
            picked.append(name)
        return picked

    def set_date(self, which: str, day: date) -> None:
        """which: "From Date" or "To Date"."""
        obj = self._object(self.page.find("input", placeholder=which))
        shown = f"{day.day:02d} {day:%B} {day.year}"
        value = {"dateValue": f"{day.isoformat()} 00:00:00", "inputElementValue": shown, "isInCaretMode": False}
        self.page.call(obj, "DateInput_Focus", [{"inputElementValue": "dd MMMM yyyy"}])
        self.page.call(obj, "DateInput_UpdateDate", [value])
        self.page.call(obj, "DateInput_Blur", [value])
        self._confirmed()

    def choose_type(self, name: str) -> None:
        box = {"placeholder": "Select Decision"}
        self.page.fire(self.page.find("input", **box), "input", {"value": name})

        def option():
            return next((n for n in self._options(**box) if fold(n.content()) == fold(name)), None)
        self.page.fire(self._until(option, "the types of decision", quiet=0.2), "click")
        self._confirmed()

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
            self._until(lambda: self._items(item), "an article's paragraphs", quiet=0.2)
        return self._items(item)

    def choose_article(self, wanted: str) -> list[str]:
        """Tick an article, "7", "9(3)" or "OP-ICCPR 5", with all below it.
        The tree is there only when a committee is chosen; without a treaty in
        `wanted`, it is the first one, the committee's main convention."""
        if not self._items():
            self.page.fire(self.page.find("input", placeholder="Articles"), "click")
            self._until(self._items, "the list of articles", quiet=0.2)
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
        self._until(lambda: self._articles() != before, f"article {wanted} to be ticked", quiet=0.2)
        return [x for x in self._articles() if x not in before]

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
        if filters.get("communication"):
            self.page.fire(self.page.find("input", id="inputEnterCommNo"), "change", {"value": filters["communication"]})
            self._confirmed()
            expect.append(filters["communication"])
        if words:
            self.page.fire(self.page.find("input", id="inputEnterText"), "change", {"value": words})
            self._confirmed()
        go = self.page.find("button", has=lambda n: "btn-form-search" in _class(n))
        if go is None:
            raise BlazorError("the search form has changed: no search button")
        self.page.fire(go, "click")
        self.page.wait(self._done, SEARCH_SECONDS, quiet=0.3, what="the results")
        if not self._total():  # the page also says 0 before the search has begun
            self.page.wait(self._done, SEARCH_SECONDS, quiet=2.0, what="the results")
        said = fold(self.details())
        missing = [w for w in re.findall(r"\w+", fold(words)) if w not in said]
        unseen = [v for v in expect if fold(v) not in said]
        # Long lists are cut short: "Articles 3,3 (1) AND 1 more"
        if len(unseen) > sum(int(n) for n in re.findall(r"and (\d+) more", said)):
            missing += unseen
        if missing:
            raise BlazorError(f"the site searched for something else ({self.details()!r}; missing: {', '.join(missing)})")
        return self._total()

    def _total(self) -> int:
        m = FOUND.search(self.page.text())
        return int(m.group(1)) if m else 0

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
        """A number of hits, the hits themselves, and no loading marker."""
        return bool(FOUND.search(self.page.text())) and not self._loading() and (not self._total() or bool(self.rows()))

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
        self.page.wait(lambda: re.search(rf"\b{first} - \d+ of", self.page.text()) and not self._loading(), STEP_SECONDS,
                       quiet=0.3, what=f"page {n}")

    def close(self) -> None:
        self.page.close()


def search(user_agent: str, words: str, filters: dict, pages: int) -> dict:
    t, s = time.time(), Search(user_agent)
    try:
        total = s.run(words, filters)
        hits = s.rows()
        for n in range(2, min(pages, (total + 9) // 10) + 1):
            time.sleep(0.5)
            s.turn_to(n)
            hits += s.rows()
        if total and not hits:
            raise BlazorError(f"{total} hits, but none could be read: the results page has changed")
        return {"total": total, "details": s.details(), "hits": hits, "seconds": round(time.time() - t, 1),
                "requests": s.page.requests}
    finally:
        s.close()
