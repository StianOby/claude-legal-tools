"""The text of the WTO agreements, from the HTML pages under
www.wto.org/english/docs_e/legal_e/: as amended, article by article, with
their footnotes. Used by wto.py. Findings about the pages: docs/wto.md.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

import source_text as st

LEGAL = "/english/docs_e/legal_e/"
# (page, name, what users call it, what to say about the text)
AGREEMENTS = [
    ("marag_e.htm", "Marrakesh Agreement Establishing the WTO", "wto agreement|marrakesh agreement|marrakesh", ""),
    ("gatt47_e.htm", "GATT 1947 (its articles are part of GATT 1994)", "gatt|gatt 1947|general agreement on tariffs and trade", ""),
    ("gatt94_e.htm", "GATT 1994 (the introductory text)", "gatt 1994", "The articles (I to XXXVIII) are in the text of GATT 1947: `agreement gatt N`."),
    ("enabling1979_e.htm", "Enabling Clause (decision of 28 November 1979)", "enabling clause|enabling", ""),
    ("understanding_24_e.htm", "Understanding on Article XXIV of GATT 1994", "understanding on article xxiv|understanding xxiv", ""),
    ("understanding_bop_e.htm", "Understanding on Balance-of-Payments Provisions", "understanding on balance of payments|bop understanding", ""),
    ("ag_e.htm", "Agreement on Agriculture", "agriculture|aoa|agreement on agriculture", ""),
    ("sps_e.htm", "Agreement on Sanitary and Phytosanitary Measures", "sps|sanitary and phytosanitary", ""),
    ("tbt_e.htm", "Agreement on Technical Barriers to Trade", "tbt|technical barriers to trade", ""),
    ("trims_e.htm", "Agreement on Trade-Related Investment Measures", "trims", ""),
    ("adp_e.htm", "Anti-Dumping Agreement (implementing Article VI)", "ada|adp|anti-dumping|antidumping|anti-dumping agreement|ad agreement", ""),
    ("cv_e.htm", "Customs Valuation Agreement (implementing Article VII)", "customs valuation|cva", ""),
    ("psi_e.htm", "Agreement on Preshipment Inspection", "psi|preshipment inspection", ""),
    ("ro_e.htm", "Agreement on Rules of Origin", "rules of origin|roo", ""),
    ("lic_e.htm", "Agreement on Import Licensing Procedures", "import licensing|licensing", ""),
    ("scm_e.htm", "Agreement on Subsidies and Countervailing Measures", "scm|subsidies|subsidies and countervailing measures", ""),
    ("sg_e.htm", "Agreement on Safeguards", "safeguards|sg", ""),
    ("tfa_e.htm", "Agreement on Trade Facilitation (in force 22 February 2017)", "tfa|trade facilitation", ""),
    ("fish_e.htm", "Agreement on Fisheries Subsidies", "fisheries subsidies|fisheries|afs", ""),
    ("gats_e.htm", "General Agreement on Trade in Services", "gats|services|trade in services", ""),
    ("trips_e.htm", "TRIPS Agreement, as amended on 23 January 2017", "trips", ""),
    ("31bis_trips_annex_e.htm", "TRIPS Agreement: Annex and Appendix (to Article 31bis)", "trips annex", ""),
    ("27-trips_01_e.htm", "TRIPS Agreement, the original text of 1994", "trips 1994|trips original", ""),
    ("dsu_e.htm", "Dispute Settlement Understanding", "dsu|dispute settlement understanding", ""),
    ("tpr_e.htm", "Trade Policy Review Mechanism, as amended from 1 January 2019", "tprm|trade policy review", ""),
    ("tca_e.htm", "Agreement on Trade in Civil Aircraft", "civil aircraft|tca", "Plurilateral: binds only the members that have accepted it."),
    ("gpa_e.htm", "Agreement on Government Procurement, as amended on 6 April 2014", "gpa|government procurement|gpa 2012", "Plurilateral: binds only the members that have accepted it."),
    ("16-tex_e.htm", "Agreement on Textiles and Clothing (terminated 1 January 2005)", "textiles and clothing|atc", "No longer in force."),
]

_BLOCK = {"p", "div", "tr", "table", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "blockquote", "br"}
_VOID = {"br", "img", "hr", "input", "meta", "link"}
_I, _I_END, _B, _B_END = (st.emphasis("i", False), st.emphasis("i", True), st.emphasis("b", False), st.emphasis("b", True))
_LABEL = re.compile(r"\W*(?:\d{1,3}(?:\.\d{1,2})*|[a-z]{1,2}|[ivxlc]{1,7}|[A-Z])\W*$")


class _Page(HTMLParser):
    """The page as text: headings after '## ', footnote marks as [fn N], the
    italics the stylesheet sets (class web_ita), and tables a row per line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[tuple[str, str, bool]] = []  # tag, what closes its emphasis, whether it hides its text
        self.notes: dict[str, str] = {}
        self.note = ""  # the id of the footnote or pop-up note being read
        self.hidden = 0
        self.heading = 0
        self.rows: list[list[str]] = []
        self.sup = ""

    def _to(self, s: str) -> None:
        if self.hidden:
            return
        if self.note:
            self.notes[self.note] = self.notes.get(self.note, "") + s
        elif self.rows:
            if not self.rows[-1]:
                self.rows[-1].append("")
            self.rows[-1][-1] += s
        else:
            self.out.append(s)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        cls, ident = a.get("class", ""), a.get("id", "")
        if tag == "br":
            self._to("\n")
            return
        if tag in _VOID:
            return
        starts_note = (tag == "li" and ident.startswith("fnt-")) or (tag == "div" and "modal-body" in cls)
        if tag == "div" and "modal" in cls.split():
            self.stack.append((tag, "modal", False))
            self.note = ident  # the pop-up's title comes first; its body is what counts
            self.notes[ident] = ""
            return
        hide = tag in ("script", "style", "button", "noscript") or "modal-header" in cls
        closing = ""
        if not hide and not self.heading:
            italic = "web_ita" in cls or "web_boldital" in cls or "italic" in a.get("style", "") or tag in ("i", "em")
            bold = "web_boldital" in cls or tag in ("b", "strong")
            if tag in _BLOCK or tag == "td":  # an italic paragraph, cell or list: a title's print
                bold = False
                italic = italic and tag in ("p", "td")
            if italic and "icon" not in cls:
                closing += _I_END
            if bold:
                closing = closing + _B_END
        if tag == "sup" and not self.note:
            self.sup = "?"
        if tag == "a" and self.sup and (m := re.search(r"#(fnt-\w+)", a.get("href", "") + a.get("data-target", ""))):
            self.sup = m.group(1)
            if a.get("data-target"):
                self._to(f"[editorial note {m.group(1)[4:]}]")
        if tag == "a" and "fntext" in a.get("href", ""):  # "back to text"
            hide = True
        if starts_note and tag == "li":
            self.note = ident
            self.notes[ident] = ""
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            self._to("\n\n## ")
            self.heading += 1
        elif tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self.rows[-1].append("")
        elif tag in _BLOCK:
            self._to("\n\n" if tag in ("p", "table", "ul", "ol") else "\n")
        self.hidden += hide
        if "padlef" in cls:  # the stylesheet's gap after a paragraph's number
            self._to(" ")
        if closing:
            self._to(_I if closing.startswith(_I_END) else _B)
            if closing == _I_END + _B_END:
                self._to(_B)
                closing = _B_END + _I_END
        self.stack.append((tag, closing, hide))

    def handle_endtag(self, tag):
        if tag in _VOID or not any(t == tag for t, _, _ in self.stack):
            return
        while self.stack:
            t, closing, hide = self.stack.pop()
            if closing == "modal":
                self.note = ""
            elif closing:
                self._to(closing)
            self.hidden -= hide
            if t in ("h1", "h2", "h3", "h4", "h5"):
                self.heading -= 1
                self._to("\n\n")
            elif t == "sup":
                self.sup = ""
            elif t == "li" and self.note:
                self.note = ""
            elif t == "tr" and self.rows:
                self._row(self.rows.pop())
            elif t in _BLOCK:
                self._to("\n")
            if t == tag:
                break

    def _row(self, cells: list[str]) -> None:
        """A paragraph's number or letter in a cell of its own is a list's
        label, not a table's column: "(a) necessary to protect ..."."""
        cells = [re.sub(r"\s*\n\s*", " ", c).strip() for c in cells]
        cells = [c for c in cells if c]
        label = []
        while len(cells) > 1 and _LABEL.match(st.plain(cells[0])):
            label.append(cells.pop(0))
        if cells:
            self._to("\n" + " ".join(label + [" | ".join(cells)]) + "\n")

    def handle_data(self, data):
        data = re.sub(r"[ \t\r\n\xa0\u202f]+", " ", data)
        if self.sup and not self.note:
            if self.sup.startswith("fnt-") and (m := re.fullmatch(r"\s*\(?(\w+)\)?\s*", data)):
                self._to(f"[fn {m.group(1)}]")
                return
            if self.sup == "?" and data.strip():
                self._to(st.superscript(data))
                return
        self._to(data)


def text_of(html: str) -> tuple[str, dict[str, str]]:
    """(the text, {note id: note}). Only the page's own column: the menus and
    the list of contents beside it repeat the headings."""
    at = re.search(r'<div[^>]*class="centerCol', html) or re.search(r'<div[^>]*class="mainDiv', html)
    end = re.search(r'<div[^>]*class="rightCol', html)
    p = _Page()
    p.feed(st.clean_controls(re.sub(r"(?s)<!--.*?-->", "", html[at.start() if at else 0:end.start() if end and (not at or end.start() > at.start()) else len(html)])))
    p.close()
    # pop-ups can stand outside the column
    for m in re.finditer(r'(?s)id="(fnt-\w+)" role="dialog">.*?<div class="modal-body">(.*?)</div>', html):
        p.notes.setdefault(m.group(1), "")
        if not p.notes[m.group(1)].strip():
            p.notes[m.group(1)] = re.sub(r"<[^>]+>", "", m.group(2))
    return _tidy("".join(p.out)), {k: _note(v) for k, v in p.notes.items()}


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", st.finish(text))
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"## \n*", "## ", text)
    text = re.sub(r"(?m)^##\s*$", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def _note(text: str) -> str:
    text = re.sub(r"\s+", " ", st.finish(text)).strip()
    return re.sub(r"^\W?\(?(\w{1,3})\)?\W? (?=\S)", "", text) if re.match(r"\W?\(?\d", text) else text


# ---------------------------------------------------------------------------
# Articles

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
_HEAD = re.compile(r"(?m)^## +(Ad )?Articles? +([IVXLC]+|\d+)((?: ?bis)?)\b[^\n]*$", re.I)
_OTHER = re.compile(r"(?m)^## +(?:Annex|Appendix|Part|Attachment|Notes:?|Preamble|Section|Final|Understanding)\b[^\n]*$", re.I)


def number(s: str) -> str:
    """"XX", "20", "XXVIIIbis", "XX(b)", "20.1", "XX:4" -> "20", "28bis"."""
    m = re.match(r"\s*(?:arts?\.?|articles?)?\s*(\d+|[ivxlc]+?(?=\W|bis|$))\s*(bis)?", s, re.I)
    if not m:
        return ""
    n = m.group(1).upper()
    if not n.isdigit():
        v = [_ROMAN[c] for c in n]
        n = str(sum(-x if i + 1 < len(v) and x < v[i + 1] else x for i, x in enumerate(v)))
    return n + (m.group(2) or "").lower()


def articles(text: str) -> list[tuple[bool, str, int, int]]:
    """(an Ad Article?, number, start, end) of every article, by its heading."""
    heads = [(m.start(), bool(m.group(1)), number(m.group(2) + m.group(3).strip())) for m in _HEAD.finditer(text)]
    stops = sorted([h[0] for h in heads] + [m.start() for m in _OTHER.finditer(text)] + [len(text)])
    return [(ad, n, at, next(s for s in stops if s > at)) for at, ad, n in heads]


def article(text: str, wanted: str) -> tuple[list[str], list[str]]:
    """(the texts of the article and its Ad Article, the numbers there are)."""
    found = articles(text)
    n = number(wanted)
    return [text[a:b].strip() for _, x, a, b in found if x == n], [x for ad, x, _, _ in found if not ad]


def notes_in(part: str, notes: dict[str, str]) -> list[str]:
    """The footnotes and editorial notes that a passage refers to."""
    printed = {}
    out = []
    for m in re.finditer(r"\[(fn|editorial note) (\w+)\]", part):
        if (key := m.group(0)) in printed:
            continue
        printed[key] = True
        body = notes.get(f"fnt-{m.group(2)}", "")
        out.append(f"{key} {body}" if body else f"{key} (its text was not found on the page)")
    return out


def find(words: str) -> list[tuple[str, str, str]]:
    """(page, name, remark) of the agreements the words can mean."""
    w = re.sub(r"\s+", " ", words.casefold().replace("agreement on ", "")).strip()
    exact = [x for x in AGREEMENTS if w in x[2].split("|") or w == x[0]]
    return [(p, n, r) for p, n, _, r in exact or [x for x in AGREEMENTS if w and (w in x[1].casefold() or any(w in y for y in x[2].split("|")))]]
