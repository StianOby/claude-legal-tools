"""Offline tests of the un-doc skill: the Blazor client and the search's safeguards."""
import io
import os
import queue
import re
import struct
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "un-doc" / "skills" / "un-doc" / "scripts"))
import blazor  # noqa: E402
import columns  # noqa: E402
import juris  # noqa: E402
import reader  # noqa: E402
import symbols  # noqa: E402
import un_doc  # noqa: E402
import wgad  # noqa: E402


def batch(diffs, frames, gone=()):
    """A render batch as RenderBatchWriter makes it. diffs: [(component, [(edit, sibling, arg)])]"""
    strings, out = [], b""

    def s(x):
        if x is None:
            return -1
        strings.append(x)
        return len(strings) - 1
    at = []
    for cid, edits in diffs:
        at.append(len(out))
        out += struct.pack("<2i", cid, len(edits))
        for kind, sib, arg in edits:
            out += struct.pack("<4i", kind, sib, s(arg) if isinstance(arg, str) else arg, 0)
    p_diffs = len(out)
    out += struct.pack("<i", len(at)) + b"".join(struct.pack("<i", x) for x in at)
    p_refs = len(out)
    out += struct.pack("<i", len(frames))
    for f in frames:
        if f[0] == "el":
            out += struct.pack("<5i", 1, f[2], s(f[1]), 0, 0)
        elif f[0] == "text":
            out += struct.pack("<5i", 2, s(f[1]), 0, 0, 0)
        elif f[0] == "attr":
            out += struct.pack("<3iQ", 3, s(f[1]), s(f[2]), f[3])
        elif f[0] == "comp":
            out += struct.pack("<5i", 4, 1, f[1], 0, 0)
        elif f[0] == "region":
            out += struct.pack("<5i", 5, f[1], 0, 0, 0)
        elif f[0] == "markup":
            out += struct.pack("<5i", 8, s(f[1]), 0, 0, 0)
    p_gone = len(out)
    out += struct.pack("<i", len(gone)) + b"".join(struct.pack("<i", g) for g in gone)
    p_events = len(out)
    out += struct.pack("<i", 0)
    offsets = []
    for x in strings:
        d = x.encode()
        offsets.append(len(out))
        n, head = len(d), b""
        while True:
            low, n = n & 127, n >> 7
            head += bytes([low | (128 if n else 0)])
            if not n:
                break
        out += head + d
    p_strings = len(out)
    out += b"".join(struct.pack("<i", o) for o in offsets)
    return out + struct.pack("<5i", p_diffs, p_refs, p_gone, p_events, p_strings)


class MessagePack(unittest.TestCase):
    def test_round_trip(self):
        m = [1, {}, None, "Zażółć – 中文", [True, False, 0, 127, 128, 70000, -5, "x" * 300, list(range(20))]]
        self.assertEqual(list(blazor.from_frames(blazor.to_frame(m) + blazor.to_frame([6]))), [m, [6]])


class RenderTree(unittest.TestCase):
    def setUp(self):
        self.t = blazor.Tree()
        self.t.apply(batch([(0, [(1, 0, 0)])], [
            ("el", "div", 9), ("attr", "class", "box", 0),
            ("el", "input", 3), ("attr", "id", "q", 0), ("attr", "onchange", None, 1),
            ("region", 3), ("text", "one"), ("text", "two"), ("comp", 7)]))
        self.box = self.t.component(0).children[0]

    def test_first_render(self):
        self.assertEqual(self.box.attrs, {"class": "box"})
        self.assertEqual([c.kind for c in self.box.children], ["element", "text", "text", "component"])
        self.assertEqual(self.box.children[0].events, {"change": 1})

    def test_an_event_handler_is_replaced(self):
        # The site gives the field a new handler after the first render; an
        # event sent to the old one is ignored and the search runs without words.
        self.t.apply(batch([(0, [(6, 0, 0), (3, 0, 0), (7, 0, 0)])], [("attr", "onchange", None, 16)]))
        self.assertEqual(self.box.children[0].events, {"change": 16})

    def test_edits(self):
        self.t.apply(batch([(0, [(6, 0, 0), (5, 1, 0), (2, 2, 0), (4, 0, "id"), (7, 0, 0)]), (7, [(1, 0, 1)])],
                           [("text", "ONE"), ("markup", "<b>hi</b><svg><p>no</p></svg>")]))
        self.assertEqual(self.box.content(), "ONE hi")
        self.assertNotIn("id", self.box.children[0].attrs)

    def test_reordering(self):
        self.t.apply(batch([(0, [(6, 0, 0), (9, 1, 2), (9, 2, 1), (10, 0, 0), (7, 0, 0)])], []))
        self.assertEqual([c.text for c in self.box.children[1:3]], ["two", "one"])


def element(name, cls="", *children, **attrs):
    n = blazor.Node("element", name)
    n.attrs = {"class": cls, **attrs}
    for c in children:
        c = blazor.Node("text", text=c) if isinstance(c, str) else c
        c.parent = n
        n.children.append(c)
    return n


class FakePage(blazor.Page):
    def __init__(self, *nodes):  # noqa: super().__init__ would connect
        self.tree, self.roots, self.objects = blazor.Tree(), [0], {}
        root = self.tree.component(0)
        for n in nodes:
            n.parent = root
            root.children.append(n)

    def wait(self, ready, seconds, quiet=0.0, what=""):
        got = ready()
        if not got:
            raise blazor.BlazorError(f"no {what}")
        return got

    def fire(self, *a, **k):
        pass


def search_on(*nodes):
    s = juris.Search.__new__(juris.Search)
    s.page = FakePage(element("input", id="inputEnterText"), element("button", "btn-form-search"), *nodes)
    return s


def ROW():
    return element("tr", "k-table-row k-master-row", *[element("td", "", "x") for _ in juris.COLUMNS])


class SlowConnection(unittest.TestCase):
    """The first cloud test failed because a silence was taken for "ready"."""

    def page(self):
        p = blazor.Page.__new__(blazor.Page)
        p.tree, p.roots, p.objects, p.pending = blazor.Tree(), [0], {}, set()
        p.delay, p.interop, p.calls, p.answers = 0.0, 1, 0, lambda name, args: None
        p._in, p.sent = queue.Queue(), []
        p._send = lambda *m: p.sent.extend(m)
        return p

    def later(self, p, seconds, *message):
        threading.Timer(seconds, p._in.put, [blazor.to_frame([1, {}, None, *message])]).start()

    def test_a_step_waits_for_its_confirmation(self):
        p, t = self.page(), time.time()
        p.call(5, "MultiSelect_Click", [{}])
        self.later(p, 0.5, "JS.EndInvokeDotNet", ["1", True, None])
        p.wait(lambda: True, 5)
        self.assertGreater(time.time() - t, 0.4)

    def test_a_refused_step(self):
        p = self.page()
        p.call(5, "MultiSelect_Click", [{}])
        self.later(p, 0, "JS.EndInvokeDotNet", ["1", False, "no such method"])
        with self.assertRaisesRegex(blazor.BlazorError, "refused"):
            p.wait(lambda: True, 5)

    def test_a_filter_registered_late(self):
        s = juris.Search.__new__(juris.Search)
        s.page = p = self.page()
        field = element("input", **{"data-id": "abc"})
        self.later(p, 0.5, "JS.BeginInvokeJS", [3, "TelerikBlazor.initMultiSelect", '["abc", {"dotNetInstance": {"__dotNetObject": 9}}]'])
        self.assertEqual(s._object(field), 9)

    def test_never_ready_says_so(self):
        with self.assertRaisesRegex(blazor.BlazorError, "waited 0 s for the results.*slow"):
            self.page().wait(lambda: False, 0.2, what="the results")

    def test_a_missing_filter_is_another_error(self):
        with self.assertRaisesRegex(blazor.BlazorError, "has changed"):
            search_on()._fields()


class SearchSafeguards(unittest.TestCase):
    def test_the_tables_own_marker_is_not_loading(self):
        grid = element("div", "telerik-blazor k-grid", element("div", "k-loader-container x"))
        s = search_on(element("p", "", 'SEARCH DETAILS Keywords Contains "torture" Edit New 0 results found'), grid)
        self.assertEqual(s.run("torture", {}), 0)

    def test_zero_while_loading_is_not_a_result(self):
        s = search_on(element("p", "", "SEARCH DETAILS Keywords x Edit New 0 results found"), element("div", "k-loader-container x"))
        self.assertRaises(blazor.BlazorError, s.run, "x", {})

    def test_words_the_site_did_not_take(self):
        s = search_on(element("p", "", "SEARCH DETAILS All Document Edit New 0 results found"))
        with self.assertRaisesRegex(blazor.BlazorError, "something else"):
            s.run("torture", {})


    def test_both_dates_are_always_sent(self):
        s = search_on(element("p", "", "SEARCH DETAILS Date 01 January 1970 - 31 December 2001 Edit New 4 results found"), ROW())
        sent = []
        s.set_date = lambda field, day: sent.append((field, day.isoformat()))
        s.run("", {"until": "2001-12-31"})
        self.assertEqual(sent, [("From Date", "1970-01-01"), ("To Date", "2001-12-31")])

    def test_a_list_the_site_cut_short(self):
        for text, ok in (("Articles 3,3 (1) AND 1 more", True), ("Articles 3", False)):
            s = search_on(element("p", "", f"SEARCH DETAILS {text} Edit New 4 results found"), ROW())
            s.choose_article = lambda a: ["3", "3 (1)", "3 (2)"]
            if ok:
                self.assertEqual(s.run("", {"article": ["3"]}), 4)
            else:
                self.assertRaises(blazor.BlazorError, s.run, "", {"article": ["3"]})


class Lists(unittest.TestCase):
    def setUp(self):
        """A list that closes after each choice, as the site's does."""
        self.s = s = search_on(element("input", id="multiselectCountry", **{"aria-controls": "L"}),
                               element("ul", "", element("li", "k-list-item", "Decoy"), id="other"))
        root, self.opened = s.page.tree.component(0), 0
        s._registered = lambda node: 7

        def add(n):
            n.parent = root
            root.children.append(n)

        def call(obj, method, args):
            if method == "MultiSelect_Click":
                self.opened += 1
                add(element("ul", "", *[element("li", "k-list-item", x) for x in ("Norway", "Sweden")], id="L"))

        def fire(node, event, args=None):
            root.children[:] = [c for c in root.children if c.attrs.get("id") != "L"]
            add(element("div", "telerik-blazor k-chip", node.content()))
        s.page.call, s.page.fire = call, fire

    def test_two_choices_in_one_list(self):
        self.assertEqual(self.s.choose("state", ["norway", "Sweden"]), ["Norway", "Sweden"])
        self.assertEqual(self.opened, 2)

    def test_only_the_fields_own_list(self):
        with self.assertRaisesRegex(juris.Unknown, "Close: Norway"):
            self.s.choose("state", ["Norwya"])
        self.assertRaises(juris.Unknown, self.s.choose, "state", ["Decoy"])


class ArticleTree(unittest.TestCase):
    def item(self, label, level, *below):
        box = element("input")
        box.events = {"change": 1}
        return element("li", "k-treeview-item ", box, element("span", "k-treeview-leaf-text", label), *below, **{"aria-level": level})

    def setUp(self):
        tree = self.item("ICCPR", "1", self.item("7", "2"), self.item("9", "2", self.item("9 (1)", "3"), self.item("9 (3)", "3")),
                         self.item("19", "2"))
        self.field = element("input", placeholder="Articles")
        self.s = search_on(self.field, tree, self.item("OP-ICCPR", "1", self.item("5", "2")))
        self.ticked = []

        def fire(node, event, args=None):
            label = next(n for n in node.parent.walk() if n.attrs.get("class") == "k-treeview-leaf-text").content()
            self.field.attrs["value"] = label
        self.s.page.fire = fire

    def test_found(self):
        for wanted, got in (("7", "7"), ("9(3)", "9 (3)"), ("9 (3)", "9 (3)"), ("ICCPR 9", "9"), ("OP-ICCPR 5", "5")):
            self.field.attrs["value"] = ""
            self.assertEqual(self.s.choose_article(wanted), [got], wanted)

    def test_not_found(self):
        for wanted in ("99", "9(8)", "ICESCR 2"):
            self.assertRaises(juris.Unknown, self.s.choose_article, wanted)


class Views(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        env = mock.patch.dict(os.environ, {"UN_DOC_CACHE_DIR": self.dir.name})
        env.start()
        self.addCleanup(env.stop)
        self.hit = dict.fromkeys(juris.COLUMNS, "x") | {"url": "https://docstore.example/1"}

    def run_views(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(sys, "stdout", out), mock.patch.object(out, "reconfigure", create=True):
            un_doc.main(["views", *argv])
        return out.getvalue()

    def answer(self, total, hits):
        return {"total": total, "details": "d", "hits": [self.hit] * hits, "seconds": 1, "requests": 50}

    def test_a_repeated_search_is_not_sent_again(self):
        with mock.patch.object(juris, "search", return_value=self.answer(25, 25)) as m:
            self.run_views("torture")
            self.assertIn("[from the cache]", self.run_views("Torture", "--pages", "1"))
            self.assertEqual(m.call_count, 1)

    def test_more_pages_than_kept_search_again(self):
        with mock.patch.object(juris, "search", return_value=self.answer(90, 10)) as m:
            self.assertIn("The first 10 of 90", self.run_views("torture", "--pages", "1"))
            self.run_views("torture", "--pages", "2")
            self.assertEqual(m.call_count, 2)

    def test_several_states_are_not_all_respondents(self):
        self.hit |= {"author": "Israil", "state": "China,Kazakhstan"}
        with mock.patch.object(juris, "search", return_value=self.answer(1, 1)):
            out = self.run_views("torture")
        self.assertIn("Israil | states: China, Kazakhstan", out)
        self.assertNotIn("v. China", out)

    def test_dates_and_type(self):
        with mock.patch.object(juris, "search", return_value=self.answer(1, 1)) as m:
            self.run_views("--committee", "ccpr", "--article", "7", "--since", "2015", "--until", "2019", "--type", "merits")
        f = m.call_args.args[2]
        self.assertEqual((f["since"], f["until"], f["type"]), ("2015-01-01", "2019-12-31", "Decision on merits"))

    def test_article_needs_a_committee(self):
        with self.assertRaisesRegex(SystemExit, "exactly one --committee"):
            self.run_views("--article", "7")

    def test_hourly_limit(self):
        now = time.time()
        Path(self.dir.name, "searches.log").write_text("\n".join([str(now - 4000)] + [str(now - 60)] * un_doc.MAX_SEARCHES))
        with mock.patch.object(juris, "search") as m, self.assertRaisesRegex(SystemExit, "STOPPED"):
            self.run_views("torture")
        m.assert_not_called()

    def test_a_failure_is_not_no_hits(self):
        with mock.patch.object(juris, "search", side_effect=blazor.BlazorError("changed")), \
                self.assertRaisesRegex(SystemExit, "does not mean that there are no hits"):
            self.run_views("torture")


def words(x, y, text, size=11.5):
    """The words of a line; "^12" is raised, " | " a wide gap."""
    out = []
    for w in text.split():
        if w == "|":
            x += 12
            continue
        s, top, w = (0.75 * size, y - 1.2, w[1:]) if w.startswith("^") else (size, y, w)
        end = x + 4.5 * len(w)
        out.append(f'<word xMin="{x:.1f}" yMin="{top:.1f}" xMax="{end:.1f}" yMax="{top + s:.1f}">{w}</word>')
        x = end + 3
    return '<line xMin="0">' + "".join(out) + "</line>"


def bbox(*pages):
    return "".join(f'<page width="600.0" height="840.0">{"".join(p)}</page>' for p in pages)


LEFT, RIGHT = 47, 310


class Columns(unittest.TestCase):
    def body(self, x, name, n=6, y=100):
        return [words(x, y + 13 * i, f"{name}{i} aaaa bbbb cccc dddd eeee ffff") for i in range(n)]

    def test_left_then_right_with_head_and_notes(self):
        page = [words(280, 42, "Responsibility 69", 9.5), *self.body(RIGHT, "right"), *self.body(LEFT, "left"),
                words(LEFT, 178, "was upon Brown”. ^295 It went"), words(RIGHT, 178, "see article 295 of inter-"),
                words(LEFT + 8, 700, "^295 Robert Brown, p. 120.", 9.3)]
        out = columns.from_bbox(bbox(page))
        self.assertTrue(out.startswith("Responsibility 69\n\nleft0"))
        self.assertLess(out.index("left5"), out.index("right0"))
        self.assertIn("Brown”.[fn 295] It went", out)
        self.assertIn("see article 295 of inter-", out)  # a number in the text is not a marker
        self.assertTrue(out.endswith("\n\n[fn 295] Robert Brown, p. 120.\f"))

    def test_fonts_measured_lower_than_others(self):
        """A/73/10: an italic word and its number have a lower box than the rest."""
        def word(x, text, y, h):
            return f'<word xMin="{x}" yMin="{y}" xMax="{x + 5 * len(text)}" yMax="{y + h}">{text}</word>'
        low = '<line xMin="0">' + word(310, "in", 178, 11.8) + word(325, "[a]rticle", 178, 8.1) + word(375, "32", 178, 8.1) \
              + word(390, "of", 178, 11.8) + word(405, "it.", 178, 11.8) + word(425, "676", 178, 7.9) + "</line>"
        note = '<line xMin="0">' + word(318, "676", 700, 7.9) + word(340, "Maritime", 700, 8.1) + word(385, "Dispute", 700, 8.1) + "</line>"
        out = columns.from_bbox(bbox([*self.body(LEFT, "l"), *self.body(RIGHT, "r"), low, note]))
        self.assertIn("in [a]rticle 32 of it.[fn 676]", out)
        self.assertIn("\n[fn 676] Maritime Dispute", out)

    def test_a_marker_at_the_end_of_a_short_line(self):
        out = columns.from_bbox(bbox([*self.body(LEFT, "l"), *self.body(RIGHT, "r"), words(LEFT, 178, "sibility. ^64")]))
        self.assertIn("sibility.[fn 64]", out)

    def test_lines_the_scan_joined(self):
        joined = [words(LEFT, 100 + 13 * i, f"left{i} aaaa bbbb cccc dddd eeee ffff gggg hhhh i | right{i} aaaa bbbb cccc dddd") for i in range(8)]
        out = columns.from_bbox(bbox(joined))
        self.assertLess(out.index("left7"), out.index("right0"))

    def test_a_title_across_both_columns(self):
        page = [*self.body(LEFT, "l"), *self.body(RIGHT, "r"), words(150, 200, "A long title that runs across both of the columns here"),
                *self.body(LEFT, "m", y=230), *self.body(RIGHT, "s", y=230)]
        out = columns.from_bbox(bbox(page))
        at = [out.index(x) for x in ("l0", "r0", "A long title", "m0", "s0")]
        self.assertEqual(at, sorted(at))

    def test_one_column(self):
        page = [words(60, 100 + 13 * i, f"n{i} " + "word " * 18) for i in range(10)]
        out = columns.from_bbox(bbox(page))
        self.assertEqual([m for m in out.split() if m.startswith("n")], [f"n{i}" for i in range(10)])

    def test_quotation_is_not_a_note_but_a_continued_note_is(self):
        quote = [words(RIGHT, 640 + 11 * i, f"quoted{i} words in small type", 9.3) for i in range(3)]
        out = columns.from_bbox(bbox([*self.body(LEFT, "l"), words(LEFT + 8, 700, "^6 Done.", 9.3), *self.body(RIGHT, "r"), *quote,
                                      words(RIGHT + 8, 690, "^7 A note.", 9.3), words(RIGHT, 701, "Its end.", 9.3)]))
        self.assertLess(out.index("quoted2"), out.index("[fn 6] Done."))
        self.assertTrue(out.endswith("[fn 6] Done.\n[fn 7] A note.\nIts end.\f"))
        note = words(LEFT + 8, 700, "^7 A note that is left unfinished in", 9.3)
        page = [*self.body(LEFT, "l"), note, *self.body(RIGHT, "r"), words(RIGHT, 700, "the first column.", 9.3)]
        self.assertTrue(columns.from_bbox(bbox(page)).endswith("[fn 7] A note that is left unfinished in\nthe first column.\f"))


class OldPrints(unittest.TestCase):
    def body(self, x, name, n=6, y=100):
        return [words(x, y + 13 * i, f"{name}{i} aaaa bbbb cccc dddd eeee ffff gggg hhhh iiii") for i in range(n)]

    def test_two_columns_only_in_part(self):
        note = [words(LEFT, 420 + 13 * i, "one line of text over the whole width " * 3) for i in range(20)]
        out = columns.from_bbox(bbox([*self.body(LEFT, "l", 20), *self.body(RIGHT, "r", 20), *note]))
        self.assertLess(out.index("l19"), out.index("r0"))
        self.assertLess(out.index("r19"), out.index("one line"))

    def test_a_heading_between_two_blocks_of_columns(self):
        def block(y, left, right):
            return [w for x, name in ((LEFT, left), (RIGHT, right)) for w in (words(x, y + 11.5 * i, f"{name} {i} of the text goes here") for i in range(12))]

        page = [*block(100, "seven", "eight"), words(LEFT, 262, "RECOMMENDATIONS", 9.2), *block(290, "ten", "twelve")]
        out = columns.from_bbox(bbox(page))
        order = [out.index(x) for x in ("seven 11", "eight 11", "RECOMMENDATIONS", "ten 0", "twelve 0")]
        self.assertEqual(order, sorted(order))

    def test_two_columns_that_begin_with_a_number_at_the_top(self):
        def column(x, n):  # the number is a piece of its own, as in ACFC/OP/V(2022)8
            text = "the authorities are urged to act here"
            return [words(x, 48, f"{n}."), words(x + 28, 48, text), *(words(x, 48 + 11.5 * i, text + " again") for i in range(1, 30))]

        out = columns.from_bbox(bbox([*column(LEFT, 13), *column(RIGHT, 21)]))
        self.assertTrue(out.startswith("13. the authorities"), out[:90])
        self.assertIn("\n21. the authorities are urged to act here\nthe authorities", out)

    def test_the_first_line_is_not_a_running_head(self):
        page = [words(x, 60 + 10 * i, f"{name}{i} aaaa bbbb cccc dddd eeee ffff gggg hhhh i", 8) for x, name in ((LEFT, "l"), (RIGHT, "r")) for i in range(12)]
        out = columns.from_bbox(bbox(page))
        self.assertLess(out.index("l11"), out.index("r0"))

    PAGES = ("1. The one before.\n\n677 meeting\nResolution 678 (1990)\nof 29 November 1990\n\nThe Security Council,\n\n"
             "l. Demands this;\n\n\f2. Authorizes that;\n\nS. Decides more.\n\nDecision\n\nResolution 668 (1990)\n\nThe Security Council,\n\n"
             "1. Endorses;\n2. Welcomes;\n3. Also welcomes;\n4. Urges.\n\f")

    def test_only_the_resolutions_own_paragraphs(self):
        start, annex, end = symbols.own_part("S/RES/678(1990)", self.PAGES, "en")
        self.assertEqual([n for n, _ in reader.in_turn(self.PAGES, start, annex)], [1, 2])
        self.assertNotIn("welcomes", self.PAGES[start:end])
        self.assertIn("not recognised: para. 3", reader.span_text(self.PAGES, start, annex, 3, 3))

    def test_no_heading_no_paragraph(self):
        self.assertIsNone(symbols.own_part("S/RES/679(1990)", self.PAGES, "en"))

    def test_the_language_asked_for(self):
        text = "Resolution 242 (1967)\nThe Security Council,\n1. Affirms\nResolution 242 (1967)\nLe Conseil de securite,\n1. Affirme\n"
        self.assertIn("Affirms", text[slice(*symbols.own_part("S/RES/242(1967)", text, "en")[::2])])
        self.assertIn("Affirme\n", text[slice(*symbols.own_part("S/RES/242(1967)", text, "fr")[::2])])

    def test_the_annex_is_apart(self):
        text = "3314 (XXIX). Definition of\n\nThe General Assembly,\n1. Approves.\nANNEX\nArticle 1\n2. No.\n3315 (XXIX). Report of\n"
        start, annex, end = symbols.own_part("A/RES/3314(XXIX)", text, "en")
        self.assertEqual((text[annex:annex + 5], text[end:end + 4]), ("ANNEX", "3315"))


class Citations(unittest.TestCase):
    def test_more_forms(self):
        for given, first in (("FNs menneskerettskomité generell kommentar 36", "CCPR/C/GC/36"), ("CRPD GC6", "CRPD/C/GC/6"),
                             ("CERD GR XXXI", "CERD/C/GC/31"), ("GA Res 3201 (S-VI)", "A/RES/3201(S-VI)"), ("A/RES/2200A (XXI)", "A/RES/2200(XXI)")):
            self.assertEqual(symbols.candidates(given)[0], first, given)

    def test_symbols(self):
        for given, first in (("CCPR General Comment 36", "CCPR/C/GC/36"), ("Human Rights Committee, General Comment No. 31", "CCPR/C/21/Rev.1/Add.13"),
                             ("CESCR GC 14", "E/C.12/2000/4"), ("CEDAW General Recommendation No. 35", "CEDAW/C/GC/35"),
                             ("S/RES/1973 (2011)", "S/RES/1973(2011)"), ("Security Council resolution 1973 (2011)", "S/RES/1973(2011)"),
                             ("GA Res 56/83", "A/RES/56/83"), ("resolution 2625 (XXV)", "A/RES/2625(XXV)"), ("217 A (III)", "A/RES/217(III)"),
                             ("ES-11/1", "A/RES/ES-11/1"), ("CCPR/C/127/D/2728/2016", "CCPR/C/127/D/2728/2016")):
            self.assertEqual(symbols.candidates(given)[0], first, given)

    def test_too_little_is_not_guessed(self):
        for given in ("SC Res 1973", "general comment 5", "Teitiota"):
            self.assertEqual(symbols.candidates(given), [], given)

    def test_other_bodies_resolutions(self):
        for given, first in (("HRC resolution 53/21", "A/HRC/RES/53/21"), ("Human Rights Council decision 2/102", "A/HRC/DEC/2/102"),
                             ("ECOSOC resolution 1503 (XLVIII)", "E/RES/1503(XLVIII)"), ("UNSCR 1373 (2001)", "S/RES/1373(2001)"),
                             ("CCPR/C/GC/36, para. 7", "CCPR/C/GC/36"), ("UN Doc A/RES/56/83", "A/RES/56/83")):
            self.assertEqual(symbols.candidates(given)[0], first, given)
        self.assertEqual(symbols.candidates("UNESCO resolution 15 (2003)"), [])

    def test_the_symbol_on_the_document(self):
        self.assertTrue(symbols.printed("CCPR/C/GC/36", "United Nations CCPR /C/GC/36\f"))
        self.assertFalse(symbols.printed("CCPR/C/GC/36", "United Nations CCPR/C/GC/35\f"))

    def test_a_pdf_that_says_there_is_none(self):
        gone = "The document you are looking for does not exist in the Official Document System (ODS). Please\n"
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"UN_DOC_CACHE_DIR": d}), \
                mock.patch.object(reader, "request", return_value=b"%PDF-1.5"), mock.patch.object(reader.columns, "extract", return_value=gone), \
                self.assertRaisesRegex(SystemExit, "(?s)NOT FOUND.*case page"):
            un_doc.find_document("CAT/C/23/D/121/1998", "en")

    def decision(self):
        body = "".join(f"{x} The text of {x}.\n" for x in ("1.1", "1.2", "2.1", "2.2", "2.3", "3.", "4.1", "4.2", "4.3", "5.1"))
        return (body + "2. A numbered item in a quotation.\n5.2 The Committee observes\nthat it is so.\n6. The Committee is of the view\n"
                "that there is no violation.\n\fAnnex I\nIndividual opinion of a member (dissenting)\n1. I disagree.\n2. Strongly.\n7.1 See above.\f")

    def test_paragraphs_in_turn(self):
        self.assertEqual([x for x, _ in reader.units(self.decision())], ["1.1", "1.2", "2.1", "2.2", "2.3", "3", "4.1", "4.2", "4.3", "5.1", "5.2", "6"])

    def test_the_committee_and_not_the_dissent(self):
        text, found = self.decision(), reader.units(self.decision())
        last = reader.unit_text(text, found, "6")
        self.assertIn("The Committee is of the view\nthat there is no violation.", last)
        self.assertNotIn("disagree", last)
        self.assertNotIn("no violation", reader.unit_text(text, found, "5.2"))
        self.assertNotIn("4.1", reader.unit_text(text, found, "3"))
        self.assertIn("5.1 to 5.2", reader.unit_text(text, found, "5"))
        self.assertIn("No paragraph 9", reader.unit_text(text, found, "9"))

    def test_a_range_of_paragraphs(self):
        found = reader.units(self.decision())
        self.assertEqual(reader._labels(found, "2.3-4.2"), ["2.3", "3", "4.1", "4.2"])
        self.assertEqual(reader._labels(found, "5.1, 6"), ["5.1", "6"])
        self.assertRaises(SystemExit, reader._labels, found, "abc")

    def test_grep_names_the_dissent(self):
        out = io.StringIO()
        with redirect_stdout(out):
            reader.grep_in(self.decision(), ["I", "disagree"], 9)
            reader.grep_in(self.decision(), ["no", "violation"], 9)
        self.assertIn("NOT THE COMMITTEE'S TEXT, but Annex I Individual opinion of a member (dissenting)", out.getvalue())
        self.assertIn("  - para. 6, PDF page 1", out.getvalue())

    def test_other_documents_are_left_to_the_ordinary_numbering(self):
        self.assertEqual(reader.units("".join(f"{n}. Text of paragraph {n}.\n" for n in range(1, 60))), [])

    def test_the_annual_report_is_suggested(self):
        self.assertIn("A/55/44", symbols.annual_report("CAT/C/23/D/121/1998"))
        self.assertEqual(symbols.annual_report("CRC/C/88/D/104/2019"), "")

    def test_an_error_page_is_not_a_document(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"UN_DOC_CACHE_DIR": d}), \
                mock.patch.object(reader, "request", return_value=b"<!doctype html><title>Official Document System"), \
                self.assertRaisesRegex(SystemExit, "NOT FOUND"):
            un_doc.find_document("CCPR General Comment 99", "en")


class SplitWords(unittest.TestCase):
    """Poppler splits words in PDFs made by Word: boxes as in S/RES/2663 (2022), paras. 3-4."""

    @staticmethod
    def page(*parts, size=12.0):
        """parts: (gap before it, as a share of the type size; the word)"""
        x, out = 100.0, []
        for gap, text in parts:
            x += gap * size
            out.append(f'<word xMin="{x:.3f}" yMin="300" xMax="{x + 5 * len(text):.3f}" yMax="{300 + size}">{text}</word>')
            x += 5 * len(text)
        return ('<page width="612" height="792">\n<line xMin="0" yMin="0" xMax="0" yMax="0">' + "\n".join(out) + "</line>\n</page>")

    SPLIT = ((0, "submit"), (.32, "to"), (.32, "the"), (.33, "Securi"), (.1, "t"), (.1, "y"), (.32, "Council"), (.34, "resolution"),
             (.32, "1540"), (.33, "(200"), (.1, "4"), (.1, ")"))

    def test_split_word_is_put_together(self):
        self.assertEqual(columns.from_bbox(self.page(*self.SPLIT), mend=True), "submit to the Security Council resolution 1540 (2004)\f")

    def test_not_in_a_scan(self):
        self.assertIn("Securi t y", columns.from_bbox(self.page(*self.SPLIT)))

    def test_tightly_set_line_keeps_its_spaces(self):
        # ILC commentaries of 2001: every space of the line is this narrow
        tight = ((0, "delegated"), (.12, "to"), (.13, "them"), (.12, "certain"), (.13, "powers"))
        self.assertEqual(columns.from_bbox(self.page(*tight), mend=True), "delegated to them certain powers\f")

    def test_label_keeps_its_space(self):
        self.assertEqual(columns.from_bbox(self.page((0, "xviii."), (.1, "Designation"), (.3, "of"), (.3, "States")), mend=True),
                         "xviii. Designation of States\f")

    def test_grep_finds_the_phrase(self):
        text = columns.from_bbox(self.page(*self.SPLIT), mend=True)
        for phrase in ("submit to the Security Council", "resolution 1540 (2004)"):
            with redirect_stdout(io.StringIO()) as out:
                reader.grep_in(text, phrase.split(), 5)
            self.assertIn("1 occurrence", out.getvalue())


def tick(name, value, label):
    return f'<li><input type="checkbox"  id="{name}{value}" name="{name}" value="{value}" /><label for="{name}{value}">{label}</label></li>\n'


FORM = ('<input data-val="true" id="OpinionDateStart" name="OpinionDateStart" style="width: 180px;" type="text" value="01 Jan 1992" />'
        '<input data-val="true" id="OpinionDateEnd" name="OpinionDateEnd" type="text" value="06 Feb 2026" />'
        + "".join(tick("Regions", n, f"Region {n}") for n in range(1, 7))
        + tick("Countries", 168, "Sweden") + tick("Countries", 36, "China") + tick("Countries", 50, "Democratic People s Republic of Korea")
        + tick("Countries", 142, "Republic of Korea") + tick("Countries", 60, "Congo") + tick("Countries", 61, "Democratic Republic of the Congo")
        + "".join(tick("OpinionCategories", v, k) for k, v in wgad.CATEGORIES.items())
        + tick("ArticlesSelected", 208, "├ ICCPR Article 9:") + tick("ArticlesSelected", 209, "│├ ICCPR Article 9(1): right to due process")
        + tick("ArticlesSelected", 211, "│├ ICCPR Article 9(3): trial within reasonable time") + tick("ArticlesSelected", 173, "├ UDHR Article 9: x"))


def opinion(number, link="", states="Sweden", extra=""):
    a = f"<a href='https://daccess-ods.un.org/access.nsf/Get?Open&DS={link}&Lang=E' target='Com_1'>{number}</a>" if link else number
    return (f'<tr data-id="1"></tr>\n<tr>\n<td>\n<div>\n 04 Dec 2015\n</div>\n<div style="font-weight:700">\n{states}\n</div>\n<div>\n{a}  </div>\n'
            f'<div>\n<ul>\n<li style="word-wrap:break-word">Person A</li>\n{extra}</ul>\n</div>\n</td>\n<td>\n<b>Sweden</b>\n<ul>\n<li>Category I (Arbitrary)'
            '</li>\n<li>Category III (Arbitrary)</li>\n</ul>\n<b> China</b>\n<ul>\n<li>Not Arbitrary</li>\n</ul>\n'
            '<a onclick="ShowArticles(1);" href="javascript:void(0)">View articles</a>\n</td>\n<td style="max-width:300px;">\nA summary &amp; more.\n</td>\n</tr>')


def results(sent, total, *found, page=1, of=1):
    repeated = "".join(f'<input name="{k}" type="hidden" value="{v.replace(chr(34), "&quot;")}" />' for k, v in sent)
    count = f"{total} opinions found\n page {page} of {of}" if total else "0\n   opinions found"
    return f'<div id="resultsModify"><form action="/Search/Search" method="post">{repeated}</form></div>{count}' + "".join(found)


class Detention(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        env = mock.patch.dict(os.environ, {"UN_DOC_CACHE_DIR": self.dir.name})
        env.start()
        self.addCleanup(env.stop)

    def search(self, answer, words="", filters=None, pages=1):
        """wgad.search with answer(path, fields) for the site."""
        self.sent = []

        def get(_, path, fields=None):
            if path == wgad.FORM:
                return FORM
            self.sent.append((path, fields))
            return answer(path, fields)
        with mock.patch.object(wgad.Site, "get", get):
            return wgad.search("ua", words, filters or {}, pages, gap=0)

    @staticmethod
    def kept(fields):  # what the site repeats
        return [(k, v) for k, v in fields if k != "command" and v and v != "01 Jan 1992"]

    def test_a_row(self):
        got = self.search(lambda p, f: results(self.kept(f), 1, opinion("54/2015", "A/HRC/WGAD/2015/54")), "asylum", {"state": ["sweden"]})
        h = got["hits"][0]
        self.assertEqual((h["number"], h["date"], h["symbol"], h["people"], h["summary"]),
                         ("54/2015", "2015-12-04", "A/HRC/WGAD/2015/54", ["Person A"], "A summary & more."))
        self.assertEqual(h["category"], "Sweden: Category I (Arbitrary); Category III (Arbitrary) / China: Not Arbitrary")
        self.assertEqual(got["newest"], "2026-02-06")
        self.assertIn(("Countries", "168"), self.sent[0][1])

    def test_a_replayed_search_is_refused(self):
        old = [("Keyword", "someone else"), ("OpinionDateEnd", "28 Dec 2026")]
        with self.assertRaisesRegex(wgad.SearchError, "did not take the search"):
            self.search(lambda p, f: results(old, 1, opinion("1/2015")), "asylum")

    def test_a_filter_the_site_left_out(self):
        with self.assertRaisesRegex(wgad.SearchError, "Countries"):
            self.search(lambda p, f: results([x for x in self.kept(f) if x[0] != "Countries"], 1, opinion("1/2015")), "x", {"state": ["China"]})

    def test_a_phrase_is_repeated_escaped(self):
        self.assertEqual(self.search(lambda p, f: results(self.kept(f), 0), '"house arrest"')["total"], 0)

    def test_dates_alone_take_every_region(self):
        self.search(lambda p, f: results(self.kept(f), 0), "", {"since": "2013-01-01", "until": "2013-12-31"})
        fields = self.sent[0][1]
        self.assertEqual(len([1 for k, _ in fields if k == "Regions"]), 6)
        self.assertIn(("OpinionDateStart", "01 Jan 2013"), fields)

    def test_the_forms_own_end_date_is_not_repeated(self):
        self.search(lambda p, f: results([("Keyword", "x")], 0), "x", {"until": "2026-02-06"})

    def test_dates_repeated_in_the_other_form(self):
        self.search(lambda p, f: results([("Keyword", "x"), ("OpinionDateStart", "2020-01-01"), ("OpinionDateEnd", "2020-12-31")], 0), "x",
                    {"since": "2020-01-01", "until": "2020-12-31"})
        with self.assertRaisesRegex(wgad.SearchError, "OpinionDateStart"):
            self.search(lambda p, f: results([("Keyword", "x"), ("OpinionDateEnd", "2020-12-31")], 0), "x",
                        {"since": "2020-01-01", "until": "2020-12-31"})

    def test_pages(self):
        def answer(path, fields):
            n = int(path.rsplit("/", 1)[1]) if path[-1].isdigit() else 1
            return results(self.kept(self.sent[0][1]), 12, *[opinion(f"{i}/2015") for i in range(1, 11 if n == 1 else 3)], page=n, of=2)
        self.assertEqual(len(self.search(answer, "x", pages=3)["hits"]), 12)
        self.assertEqual(len(self.sent), 2)

    def test_rows_that_cannot_be_read(self):
        with self.assertRaisesRegex(wgad.SearchError, "could be read"):
            self.search(lambda p, f: results(self.kept(f), 3, opinion("1/2015")), "x")
        with self.assertRaisesRegex(wgad.SearchError, "results page"):
            self.search(lambda p, f: "<h1>Error</h1>", "x")

    def test_states(self):
        s = wgad.options(FORM, "Countries")
        self.assertEqual(wgad.pick_state(s, "Sweden"), "168")
        self.assertEqual(wgad.pick_state(s, "North Korea"), "50")
        self.assertEqual(wgad.pick_state(s, "South Korea"), "142")
        self.assertEqual(wgad.pick_state(s, "Congo"), "60")
        with self.assertRaisesRegex(wgad.Unknown, "several"):
            wgad.pick_state(s, "Democratic")
        with self.assertRaisesRegex(wgad.Unknown, "lacks"):
            wgad.pick_state(s, "Norway")

    def test_articles(self):
        a = wgad.options(FORM, "ArticlesSelected")
        self.assertEqual(wgad.pick_articles(a, "ICCPR 9"), ["208", "209", "211"])
        self.assertEqual(wgad.pick_articles(a, "iccpr article 9(3)"), ["211"])
        for wrong in ("9(3)", "ICCPR 99"):
            with self.assertRaises(wgad.Unknown):
                wgad.pick_articles(a, wrong)

    def test_citations(self):
        for text in ("WGAD Opinion No. 54/2015", "Working Group on Arbitrary Detention, Opinion No. 54/2015, para. 85", "WGAD 054/2015"):
            self.assertEqual(symbols.candidates(text), ["A/HRC/WGAD/2015/54"], text)
        self.assertEqual(symbols.candidates("WGAD Opinion 36/1999"), [])
        self.assertEqual(symbols.candidates("A/HRC/WGAD/2015/54"), ["A/HRC/WGAD/2015/54"])
        with mock.patch.object(wgad, "search", return_value=self.answer({"number": "36/1999", "symbol": "E/CN.4/2001/14/Add.1"})), \
                mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), "text")):
            self.assertEqual(un_doc.find_document("WGAD Opinion 36/1999", "en")[0], "E/CN.4/2001/14/Add.1")
        with mock.patch.object(wgad, "search", return_value=self.answer()), self.assertRaisesRegex(SystemExit, "NO SYMBOL FOUND"):
            un_doc.find_document("WGAD Opinion 37/1999", "en")

    def run_it(self, answer, *argv):
        out = io.StringIO()
        how = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
        with redirect_stdout(out), mock.patch.object(out, "reconfigure", create=True), mock.patch.object(wgad, "search", **how) as self.asked:
            un_doc.main(["detention", *argv])
        return out.getvalue()

    HIT = {"number": "54/2015", "date": "2015-12-04", "state": "Sweden", "people": ["Person A"], "more_people": False, "category": "Not Arbitrary",
           "summary": "A summary.", "symbol": "A/HRC/WGAD/2015/54"}

    def answer(self, *hits, total=None):
        return {"total": len(hits) if total is None else total, "hits": [self.HIT | h for h in hits], "newest": "2026-02-06"}

    def test_only_the_number_asked_for(self):
        out = self.run_it(self.answer({}, {"number": "154/2015"}), "--number", "54/2015")
        self.assertIn("1 opinion in", out)
        self.assertNotIn("154/2015", out)

    def test_a_number_not_there_points_to_the_document_system(self):
        out = self.run_it(self.answer(), "--number", "5/2026")
        self.assertIn("COVERAGE WARNING", out)
        self.assertIn('get "A/HRC/WGAD/2026/5"', out)
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.run_it(self.answer({"number": "15/2016"}, total=40), "--number", "5/2016")

    def test_symbols_and_limits(self):
        out = self.run_it(self.answer({"number": "71/2025", "symbol": ""}, {"number": "36/1999", "symbol": "E/CN.4/2001/14/Add.1"}, total=40), "x")
        self.assertIn("A/HRC/WGAD/2025/71 (from the number", out)
        self.assertIn("The first 2 of 40", out)
        self.assertIn("in a collection", out)
        self.assertNotIn("in a collection", self.run_it(self.answer({"number": "31/2010", "symbol": "A/HRC/WGAD/2010/31"}), "y"))

    def test_no_warning_for_an_earlier_period(self):
        self.assertNotIn("COVERAGE", self.run_it(self.answer({}), "--until", "2015"))

    def test_kept_apart_from_views_and_by_the_words_as_typed(self):
        self.run_it(self.answer({}), "house", "arrest")
        self.assertIn("[from the cache]", self.run_it(self.answer({}), "house", "arrest"))
        self.asked.assert_not_called()
        self.run_it(self.answer({}), '"house arrest"')
        self.asked.assert_called_once()

    def test_the_sites_own_and(self):
        for said in ("house AND arrest", "house arrest"):
            self.search(lambda p, f: results([("Keyword", said), ("OpinionDateEnd", "28 Dec 2020")], 0), "house arrest", {"until": "2020-12-28"})
        with self.assertRaisesRegex(wgad.SearchError, "Keyword"):
            self.search(lambda p, f: results([("Keyword", "house"), ("OpinionDateEnd", "28 Dec 2020")], 0), "house arrest", {"until": "2020-12-28"})
        self.assertNotEqual(wgad.bare('"house AND arrest"'), wgad.bare('"house arrest"'))

    def test_no_such_state_has_the_warning(self):
        with self.assertRaises(wgad.Unknown) as e:
            self.search(None, "", {"state": ["Norway"]})
        with self.assertRaisesRegex(SystemExit, "(?s)NO SUCH FILTER.*COVERAGE WARNING.*2026-02-06"):
            self.run_it(e.exception, "--state", "Norway")

    def test_several_states(self):
        self.assertIn("Take each State's result", self.run_it(self.answer({"category": "Djibouti: Category I (Arbitrary) / Sweden: Category I (Arbitrary)"}), "x"))

    def test_a_failure_is_not_no_opinions(self):
        with self.assertRaisesRegex(SystemExit, "does not mean that there are no opinions"):
            self.run_it(wgad.SearchError("changed"), "x")
        with self.assertRaisesRegex(SystemExit, "BLOCKED"):
            self.run_it(wgad.Blocked("HTTP 403"), "x")


class Collection(unittest.TestCase):
    """Opinions printed together, each numbered from paragraph 1."""
    SYMBOL = "E/CN.4/2001/14/Add.1"

    def one(self, heading, result, paras=3):
        return (f"{heading}\n\nCommunication addressed to the Government on 1 May 1999\n\n"
                + "".join(f"{i}. A paragraph of its own.\n\n" for i in range(1, paras))
                + f"{paras}. In the light of the foregoing, the detention was {result}.\n\nAdopted on 2 December 1999\n")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"UN_DOC_CACHE_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        head = f"{self.SYMBOL}   page %d\n\n"
        self.text = (f"{self.SYMBOL}\nCONTENTS\nOpinion No. 35/1999 (Turkey) .......... 2\nOpinion No. 36/1999 (Turkey)\n\f"
                     + head % 2 + self.one("OPINION No. 35/1999 (TURKEY)", "arbitrary", 14) + "\f"
                     + head % 3 + self.one("OPINION No. 36/1999 (TURKEY)", "not arbitrary") + "\n" + self.one("Decision: 1/2000 (Kuwait)", "arbitrary", 5)
                     + "\f" + head % 4 + self.one("DECISION N" + chr(0xBA) + " 4/2000 (PERU)", "arbitrary") + "\f")

    def run_it(self, *argv, number="36/1999"):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(out, "reconfigure", create=True), mock.patch.object(un_doc, "old_opinion", return_value=self.SYMBOL), \
                mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), self.text)), mock.patch.object(reader, "warn_scan"):
            un_doc.main([argv[0], *[x.replace("N/Y", number) for x in argv[1:]]])
        return out.getvalue()

    def test_headings(self):
        self.assertEqual([n for n, _ in wgad.headings(self.text)], ["35/1999", "36/1999", "1/2000", "4/2000"])
        self.assertEqual(wgad.headings("Opinion No. 54/2015 concerning Person A\n1. The Working Group\nOpinion No. 30/2017, para. 58."), [])

    def test_the_paragraph_ends_with_its_opinion(self):
        out = self.run_it("para", "WGAD Opinion N/Y", "3")
        self.assertIn("the detention was not arbitrary", out)
        self.assertIn("PDF page 3", out)
        self.assertNotIn("was arbitrary", out)
        self.assertNotIn("1/2000", out)
        out = self.run_it("para", "WGAD Opinion N/Y", "14", number="35/1999")
        self.assertIn("the detention was arbitrary", out)
        self.assertNotIn("36/1999", out)

    def test_grep(self):
        out = self.run_it("grep", "WGAD Opinion N/Y", "the", "detention", "was")
        self.assertIn("1 occurrence", out)
        self.assertIn("para. 3, PDF page 3", out)
        out = self.run_it("grep", self.SYMBOL, "was", "not", "arbitrary")
        self.assertIn("Opinion No. 36/1999, para. 3", out)

    def test_the_symbol_alone_gives_no_paragraph(self):
        with self.assertRaisesRegex(SystemExit, "REFUSED"):
            self.run_it("para", self.SYMBOL, "3")

    def test_the_wrong_document(self):
        with self.assertRaisesRegex(SystemExit, "REFUSED"):
            self.run_it("para", "WGAD Opinion N/Y", "3", number="31/1993")
        self.assertIn("NOT TOLD APART", self.run_it("get", "WGAD Opinion N/Y", number="31/1993"))

    def test_the_opinions_number_beside_the_symbol(self):
        out = self.run_it("para", self.SYMBOL, "3", "--opinion", "36/1999")
        self.assertIn("the detention was not arbitrary", out)
        self.assertNotIn("was arbitrary", out)

    def test_the_database_names_the_wrong_document(self):
        wrong, right = "E/CN.4/1995/31/Add.1", "E/CN.4/1994/27"
        texts = {wrong: self.text.replace("/1999 ", "/1994 "), right: self.text}
        for argv in (["WGAD Decision 36/1999", "3"], [wrong, "3", "--opinion", "36/1999"]):
            out = io.StringIO()
            with redirect_stdout(out), mock.patch.object(out, "reconfigure", create=True), mock.patch.object(un_doc, "old_opinion", return_value=wrong), \
                    mock.patch.object(reader, "fetch", side_effect=lambda key, url: (Path("x.pdf"), texts[key[:-3]])), mock.patch.object(reader, "warn_scan"):
                un_doc.main(["para", *argv])
            self.assertIn(f"but in {right}", out.getvalue())
            self.assertIn(f"docs.un.org/en/{right}", out.getvalue())
            self.assertNotIn(f"docs.un.org/en/{wrong}", out.getvalue())
            self.assertIn("the detention was not arbitrary", out.getvalue())

    def test_a_case_that_was_only_filed(self):
        self.text += "Annex III\n\nDecision No. 6/1993 (Tunisia): Person A.\n\f"
        out = self.run_it("get", "WGAD Opinion N/Y", number="6/1993")
        self.assertIn("stands on PDF page(s) 5", out)
        self.assertNotIn("does not occur", out)

    def test_a_filed_case_in_the_other_document(self):
        wrong, right = "E/CN.4/1995/31/Add.1", "E/CN.4/1994/27"
        texts = {wrong: self.text, right: self.text + "Annex III\n\nDecision No. 6/1993 (Tunisia): Person A.\n\f"}
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(out, "reconfigure", create=True), mock.patch.object(un_doc, "old_opinion", return_value=wrong), \
                mock.patch.object(reader, "fetch", side_effect=lambda key, url: (Path("x.pdf"), texts[key[:-3]])), mock.patch.object(reader, "warn_scan"):
            un_doc.main(["get", "WGAD Opinion 6/1993"])
        self.assertIn(f"but in {right}", out.getvalue())
        self.assertIn("stands on PDF page(s) 5", out.getvalue())

    def test_the_text_file_holds_the_opinion_alone(self):
        out = self.run_it("get", "WGAD Opinion N/Y")
        self.assertIn("this opinion alone", out)
        alone = Path(re.search(r"(?m)^Text: (.+?)  \(", out)[1]).read_text(encoding="utf-8")
        self.assertIn("the detention was not arbitrary", alone)
        self.assertNotIn("was arbitrary", alone)
        self.assertEqual(alone[:alone.index("OPINION")].count("\f"), 2)  # page 3 of the PDF
        self.assertEqual(alone.count("\f"), self.text.count("\f"))

    def test_the_last_opinion_ends_before_the_next_annex(self):
        self.text += self.SYMBOL + "   page 5\n\nAnnex III\n\nLIST OF CASES\n\nThe detention was in a list.\n\f"
        self.assertNotIn("in a list", self.run_it("para", "WGAD Opinion N/Y", "3", number="4/2000"))
        self.assertIn("after the last opinion, PDF page 5", self.run_it("grep", self.SYMBOL, "was in a list"))

    def test_past_the_last_paragraph(self):
        out = self.run_it("para", "WGAD Opinion N/Y", "3-9")
        self.assertIn("not recognised: para. 4-9. The last one recognised is 3", out)

    def test_get_does_not_count_across_opinions(self):
        for out in (self.run_it("get", self.SYMBOL), self.run_it("get", "WGAD Opinion N/Y", number="31/1993")):
            self.assertNotIn("Numbered paragraphs", out)
            self.assertNotIn("--part", out)

    def test_same_text_as_another_paragraph(self):
        self.text = self.text.replace("1. A paragraph of its own.", "1. (Same text as paragraph 1 of Opinion No. 35/1999.)")
        out = self.run_it("para", "WGAD Opinion N/Y", "1")
        self.assertIn("[para. 1,", out)
        self.assertNotIn("not recognised", out)

    def test_a_number_missing_after_it(self):
        self.assertIn("next heading recognised is that of 4/2000", self.run_it("get", "WGAD Opinion N/Y", number="1/2000"))
        self.assertNotIn("next heading", self.run_it("get", "WGAD Opinion N/Y"))

    def test_a_long_range_stops_between_paragraphs(self):
        text = "".join(f"{i}. {'A sentence of the opinion. ' * 60}\n\n" for i in range(1, 31)) + "\f"
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(out, "reconfigure", create=True), mock.patch.object(reader, "warn_scan"), \
                mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), "A/HRC/WGAD/2026/5\n" + text)):
            un_doc.main(["para", "A/HRC/WGAD/2026/5", "1-30"])
        m = re.search(r"\[STOPPED before para\. (\d+), enough for one answer: go on with (\d+)-30\]", out.getvalue())
        self.assertEqual(m[1], m[2])
        self.assertIn(f"[para. {int(m[1]) - 1}", out.getvalue())
        self.assertNotIn(f"[para. {m[1]},", out.getvalue())


class AarhusNumber(unittest.TestCase):
    def test_a_case_number_is_not_called_missing(self):
        with mock.patch.object(reader, "fetch", side_effect=AssertionError("no request is needed")), self.assertRaises(SystemExit) as stop:
            un_doc.find_document("ACCC/C/2008/32", "en")
        self.assertIn("not a document symbol", str(stop.exception))
        self.assertNotIn("NOT FOUND", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
