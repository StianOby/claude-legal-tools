"""Offline tests of the wto skill. The fixtures are cut from the site's own
files and from poppler 24.02's text of its PDFs (28 December 2026)."""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "wto" / "skills" / "wto" / "scripts"))
import agreements as ag  # noqa: E402
import reader  # noqa: E402
import wto  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_bytes().decode("utf-8").replace("\r\n", "\n")


ENTRIES = wto.parse_citations(fixture("citations.txt"))
REPORT = fixture("ds512.txt")


def site(path):
    name = path.rsplit("/", 1)[1]
    return fixture(name) if (FIXTURES / name).is_file() else None


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        reader.configure("wto", wto.VERSION, wto.open_doc)
        for p in (mock.patch.dict("os.environ", {"WTO_CACHE_DIR": self.dir.name}), mock.patch.object(wto, "site", site),
                  mock.patch.object(wto, "citations", lambda: (ENTRIES, "10 March 2026")),
                  mock.patch.object(reader, "request", side_effect=AssertionError("network"))):
            p.start()
            self.addCleanup(p.stop)
        for f in (wto.records, wto.disputes, wto.dates, wto.countries, wto.statuses, wto.codes):
            f.cache_clear()

    def output(self, run, **options):
        out = io.StringIO()
        with redirect_stdout(out):
            run(SimpleNamespace(**options))
        return out.getvalue()


class Citations(Base):
    def by(self, symbol):
        return [e for e in ENTRIES if symbol in wto.symbols(e) and not wto.general(e)]

    def test_each_row_is_one_report(self):
        for e in ENTRIES:
            if wto.general(e):
                continue
            self.assertLessEqual(len(wto._TYPE.findall(e["cite"])), 1, e)

    def test_official_citation(self):
        self.assertEqual(self.by("WT/DS58/AB/RW")[0]["cite"],
                         "Appellate Body Report, United States – Import Prohibition of Certain Shrimp and Shrimp Products – Recourse to Article 21.5 of "
                         "the DSU by Malaysia, WT/DS58/AB/RW, adopted 21 November 2001, DSR 2001:XIII, p. 6481")

    def test_panel_report_attached_to_an_appeal_is_not_the_row_above(self):
        self.assertEqual([wto.symbols(e) for e in wto.matching("DS362 panel")], [["WT/DS362/R"]])
        final = wto.matching("DS611 panel")
        self.assertEqual([e["short"] for e in final], ["China – IPRs Enforcement (EU)"])
        self.assertNotIn("611arb_e.pdf", wto.file_names(final[0]))  # that is the award
        self.assertIn("611-11_e.pdf", wto.file_names(final[0]))

    def test_row_after_one_that_ends_without_a_date(self):  # "dispute terminated while appeal pending"
        self.assertEqual([e["short"] for e in self.by("WT/DS567/R")], ["Saudi Arabia – IPRs"])

    def test_award_without_a_dispute_number(self):
        e = self.by("WT/L/616")[0]
        self.assertEqual((wto.numbers(e), wto.file_names(e)), ([], []))

    def test_the_lists_closing_remarks_are_left_out(self):
        self.assertNotIn("direct any queries", " ".join(e["short"] + e["cite"] for e in ENTRIES))

    def test_a_report_that_modified_it_is_not_its_own_symbol(self):
        self.assertEqual([wto.symbols(e) for e in wto.matching("WT/DS58/R")], [["WT/DS58/R"]])

    def test_names_that_lead_to_reports(self):
        for target, symbol in (("DS58 AB 21.5", "WT/DS58/AB/RW"), ("DS58 panel", "WT/DS58/R"), ("US - Shrimp AB", "WT/DS58/AB/R"),
                               ("DS58/AB/R", "WT/DS58/AB/R"), ("Appellate Body report DS58", "WT/DS58/AB/R"),
                               ("US – Shrimp (Article 21.5 – Malaysia) panel", "WT/DS58/RW")):
            self.assertEqual([wto.symbols(e) for e in wto.matching(target)], [[symbol]], target)

    def test_a_word_that_does_not_fit_is_not_passed_over(self):
        self.assertEqual(wto.matching("DS58 AB RW2"), [])
        self.assertEqual([wto.symbols(e) for e in wto.matching("DS58 AB RW")], [["WT/DS58/AB/RW"]])
        self.assertEqual([wto.symbols(e) for e in wto.matching("DS58 Malaysia panel")], [["WT/DS58/RW"]])
        self.assertEqual(wto.matching("DS58 Ecuador"), [])

    def test_several_matches_are_listed(self):
        with self.assertRaises(SystemExit) as stop, redirect_stdout(io.StringIO()):
            wto.open_doc(SimpleNamespace(file=None, target=["US - Shrimp"]))
        self.assertIn("WT/DS58/AB/R", str(stop.exception))
        self.assertIn("WT/DS58/R", str(stop.exception))

    def test_joint_report_file(self):
        self.assertIn("435_441abr_e.pdf", wto.file_names(self.by("WT/DS435/AB/R")[0]))


INDEX = """1 ARTICLE XXI ............................ 1
1.1 Article XXI(b) ........................ 3
1.1.1 Jurisdiction ....................... 3
1.1.1.1 General ........................... 3
1.1.1.2 "essential security interests" .. 8
1.1.1.3 "war or other emergency in
international relations" .................. 11
1 ARTICLE XXI

1.1 Article XXI(b)

1.1.1 Jurisdiction

1.1.1.1 General

22. The Panel found that it had jurisdiction.

1.1.1.2 "essential security interests"

23. The Panel stated that it is for the respondent.

1.1.1.3 "war or other emergency in

32. The Panel described "war" as follows.
\f"""


class Sections(Base):
    def at(self, text, phrase):
        return wto.section_at(text.index(phrase), wto.sections(text))

    def test_headings_come_from_the_table_of_contents(self):
        self.assertEqual(self.at(INDEX, "22. The"), "1.1.1.1 General")
        self.assertEqual(self.at(INDEX, "23. The"), '1.1.1.2 "essential security interests"')
        self.assertEqual(self.at(INDEX, "32. The"), '1.1.1.3 "war or other emergency in international relations"')

    def test_no_name_after_a_heading_that_may_have_been_missed(self):
        text = INDEX.replace('\n1.1.1.2 "essential security interests"\n\n23', "\n23")
        self.assertEqual(self.at(text, "23. The"), "")
        self.assertIn("war", self.at(text, "32. The"))

    def test_no_name_where_the_contents_skip_a_number(self):
        text = INDEX.replace('1.1.1.2 "essential security interests" .. 8\n', "")
        self.assertEqual(self.at(text, "23. The"), "")

    def test_outline_that_starts_again_under_each_letter(self):  # WT/DS207/R: "A.", "1.", "2.", "B.", "1."
        self.assertEqual(wto.sections("1. General ........ 3\n2. Analysis ........ 5\n1. General\n\n2. Analysis\n"), [])

    def test_place(self):
        self.assertEqual(wto.place("7.32", {"7": "FINDINGS"}, "7.5.1 Main arguments of the parties"),
                         "para. 7.32 (part 7, FINDINGS; under 7.5.1 Main arguments of the parties)")
        self.assertEqual(wto.place("4.1", {}, "3.4.4 Conclusion"), "para. 4.1")
        self.assertEqual(wto.place("7.1", {"7": "FINDINGS"}, "7 FINDINGS"), "para. 7.1 (part 7, FINDINGS)")

    def test_printed_pages_beside_and_below_symbols(self):
        heads = ("WT/DS8/AB/R\n\nWT/DS10/AB/R\nWT/DS11/AB/R\nPage {}", "WT/DS512/R   - {} -", "WT/DS400/R \u2022 WT/DS401/R   - {} -",
                 "WT/DS437/ARB/Add.1   BCI omitted, as indicated [[***]]   - {} -")
        for head in heads:
            text = "\f".join(f"{head.format(n)}\n\nSome text\nof the report.\n" for n in range(20, 26)) + "\f"
            self.assertEqual(wto.pt.printed_pages(text)[:6], list(range(20, 26)), head)

    def test_only_the_paragraphs_own_notes(self):
        foot = "\n\n[fn 105] Panel Report, para. 5.92.\nIts second line.\n[fn 106] Ibid.\n"
        text = "\f" * 49 + "143. They argued so.[fn 105]\n\n144. In our view[fn 106] it is." + foot + "\f"
        shown = reader.own_notes("[para. 144, PDF page 50]\n144. In our view[fn 106] it is." + foot, text)
        self.assertNotIn("5.92", shown)
        self.assertNotIn("second line", shown)
        self.assertIn("[fn 106] Ibid.", shown)
        self.assertIn("does not refer to: 105", shown)
        higher_up = reader.own_notes("[para. 143, PDF page 50]\n143. They argued so.[fn 105]\n", text)
        self.assertTrue(higher_up.endswith("\n\n[fn 105] Panel Report, para. 5.92.\nIts second line."), higher_up)
        self.assertEqual(reader.own_notes("143. They argued so.[fn 105]\n", text, 50), higher_up.split("\n", 1)[1])

    def test_notes_over_two_pages_and_endnotes(self):
        text = "1. One[fn 7] and\n\n[fn 7] A long note that\n\fmore.\n2. Two.[fn 8]\n\n[fn continued] ends here.\n[fn 8] Ibid.\n12\n\f3. Three.[fn 9]\n\f"
        shown = reader.own_notes("[para. 1, PDF page 1]\n1. One[fn 7] and\n\n[fn 7] A long note that\n[PDF page 2]\nmore.\n", text)
        self.assertIn("[fn 7] A long note that", shown)
        two = reader.own_notes("[para. 2, PDF page 2]\n2. Two.[fn 8]\n\n[fn continued] ends here.\n[fn 8] Ibid.\n12\n", text)
        self.assertNotIn("ends here", two)
        self.assertIn("the end of 7", two)
        self.assertIn("goes on on the next page", reader.own_notes("[para. 1, PDF page 1]\n1. One[fn 7]\n", text))
        first = "1. One.[fn 1]\n\n2. Two.\n\n* Adopted in May.\n[fn 1] Rule 3.\n\nGE.25-19693\n\f"
        self.assertIn("\n\n[fn 1] Rule 3.", reader.own_notes("[para. 1, PDF page 1]\n1. One.[fn 1]\n", first))
        self.assertIn("does not refer to: *, 1.", reader.own_notes("[para. 2, PDF page 1]\n" + first[first.index("2."):-1], first))
        ends = "1. One.[fn 1]\n\fNotes\n[fn 1] Rule 3.\n\f"
        self.assertIn("note 1 (a note with that number stands on PDF page 2)", reader.own_notes("[para. 1, PDF page 1]\n1. One.[fn 1]\n", ends))
        self.assertIn("not recognised at the foot of the page: note 9", reader.own_notes("[para. 3, PDF page 3]\n3. Three.[fn 9]\n", text))

    def test_a_mark_that_opens_a_line_is_not_a_note(self):
        text = "[para. 7.1, PDF page 3]\n7.1. They said so,\n[fn 9] and went on."
        self.assertTrue(reader.own_notes(text, "\f" * 5).startswith(text))


class Files(Base):
    def database(self, page, e=None):
        with mock.patch.object(reader, "request", return_value=page.encode()) as asked:
            got = wto.database(e or wto.matching("DS58 panel")[0])
        return got, asked

    def test_files_in_the_document_database(self):
        page = fixture("database-294.html")
        self.assertEqual(wto.hits_in(page, "WT/DS294/R"), [["Q:/WT/DS/294R-00.pdf", "Q:/WT/DS/294R-01.pdf"]])
        self.assertEqual(wto.hits_in(page, "WT/DS294/RW"), [])
        for symbol in ("WT/DS8/R", "WT/DS11/R"):  # one document, three symbols
            self.assertEqual(wto.hits_in(fixture("database-8.html"), symbol), [["Q:/WT/DS/8R.pdf"]])
        self.assertEqual(wto.file_of(wto.DOL_FILE.format("Q:/WT/DS/294R-00.pdf")), "294R-00.pdf")

    def test_database_answer_is_kept(self):
        page = fixture("database-294.html").replace("WT/DS294/R", "WT/DS58/R")
        self.assertEqual(self.database(page)[0], ["Q:/WT/DS/294R-00.pdf", "Q:/WT/DS/294R-01.pdf"])
        self.database("")[1].assert_not_called()

    def test_page_of_a_report_in_several_files(self):
        text = "".join(f"Words on sheet {n}.\f" for n in range(1, 6))
        with mock.patch.object(reader, "OPEN", lambda _: text), mock.patch.object(wto, "FILES", [(1, 3, "a.pdf"), (4, 5, "b.pdf")]):
            out = self.output(wto.cmd_page, target=["DS58 panel", "3-4"], printed=False)
        self.assertIn("[PDF page 3 is page 3 of a.pdf:", out)
        self.assertIn("[PDF page 4 is page 1 of b.pdf:", out)

    def test_other_documents_are_not_covered(self):
        for symbol in ("WT/MIN(01)/DEC/2", "G/SPS/N/NOR/1"):
            with self.assertRaises(SystemExit) as stop:
                wto.open_doc(SimpleNamespace(target=[symbol], file=None))
            self.assertIn("NOT COVERED", str(stop.exception))

    def test_not_found_only_after_the_databases_own_answer(self):
        self.assertEqual(self.database(fixture("database-none.html"))[0], [])
        with self.assertRaises(SystemExit) as stop:
            self.database("<html>Log in</html>")
        self.assertIn("COULD NOT CHECK", str(stop.exception))

    def test_several_documents_are_the_users_choice(self):
        page = fixture("database-294.html").replace("WT/DS294/R", "WT/DS58/R")
        with self.assertRaises(SystemExit) as stop:
            self.database(page + page)
        self.assertIn("2 documents", str(stop.exception))

    def test_database_has_a_limit_of_its_own(self):
        for _ in range(wto.DOL_MOST):
            self.database(fixture("database-none.html"))
        with self.assertRaises(SystemExit) as stop:
            self.database(fixture("database-none.html"))
        self.assertIn("STOPPED", str(stop.exception))

    def test_database_is_asked_only_when_the_site_lacks_the_report(self):
        got = (Path("x.pdf"), REPORT)
        for there, asked in ((True, False), (False, True)):
            with mock.patch.object(wto, "exists", return_value=there), mock.patch.object(wto, "locate", return_value=["58abr_e.pdf"] if there else []), \
                    mock.patch.object(wto, "database", return_value=["Q:/WT/DS/58ABR.pdf"]) as database, \
                    mock.patch.object(wto, "another", return_value=False), mock.patch.object(reader, "fetch", return_value=got) as fetch:
                out = self.output(lambda a: wto.open_doc(a), file=None, target=["DS58 AB"])
            self.assertEqual(database.called, asked)
            self.assertEqual("docs.wto.org" in out, asked)
            self.assertEqual("docs.wto.org" in fetch.call_args.args[1], asked)

    def test_report_that_neither_has(self):
        with mock.patch.object(wto, "exists", return_value=False), mock.patch.object(wto, "database", return_value=[]), \
                self.assertRaises(SystemExit) as stop, redirect_stdout(io.StringIO()):
            wto.open_doc(SimpleNamespace(file=None, target=["DS58 AB"]))
        self.assertIn("NOT FOUND", str(stop.exception))
        self.assertIn("docs.wto.org", str(stop.exception))

    def test_report_from_the_database_is_not_looked_for_again(self):
        page = fixture("database-294.html").replace("WT/DS294/R", "WT/DS58/R")
        with mock.patch.object(wto, "exists", return_value=False), mock.patch.object(reader, "request", return_value=page.encode()), \
                mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), REPORT)):
            self.output(wto.open_doc, file=None, target=["DS58 panel"])
            with mock.patch.object(wto, "exists", side_effect=AssertionError("asked again")):
                self.assertIn("docs.wto.org", self.output(wto.open_doc, file=None, target=["DS58 panel"]))

    def test_gatt_report_by_link_has_its_status(self):
        link = wto.WTO + "/english/tratop_e/dispu_e/gatt_e/91tuna.pdf"
        with mock.patch.object(wto, "gatt_reports", return_value=[("US | Tuna (Mexico) | DS21/R | Unadopted", link)]), \
                mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), REPORT)):
            self.assertIn("Unadopted", self.output(wto.open_doc, file=None, target=[link]))

    def test_links_to_the_document_database_are_not_opened(self):
        with self.assertRaises(SystemExit) as stop:
            wto.open_doc(SimpleNamespace(file=None, target=["https://docs.wto.org/dol2fe/Pages/x.pdf"]))
        self.assertIn("stay out", str(stop.exception))

    def test_parts_are_read_as_one(self):
        there = {"58r_a_e.pdf", "58r_b_e.pdf"}
        with mock.patch.object(wto, "exists", lambda url: url.rsplit("/", 1)[1] in there):
            self.assertEqual(wto.locate(wto.matching("DS58 panel")[0]), ["58r_a_e.pdf", "58r_b_e.pdf"])

    def test_numbered_parts_come_before_annexes(self):  # Biotech: 291r_1_e to 291r_9_e; 291r_a_e is Annex A
        there = {"58r_a_e.pdf", "58r_1_e.pdf", "58r_2_e.pdf"}
        with mock.patch.object(wto, "exists", lambda url: url.rsplit("/", 1)[1] in there):
            self.assertEqual(wto.locate(wto.matching("DS58 panel")[0]), ["58r_1_e.pdf", "58r_2_e.pdf"])

    def test_numbered_from_zero(self):  # 58r00.pdf has the arguments only; the findings are in 58r01.pdf
        there = {"58r00.pdf", "58r01.pdf", "58r02.pdf"}
        with mock.patch.object(wto, "exists", lambda url: url.rsplit("/", 1)[1] in there):
            self.assertEqual(wto.locate(wto.matching("DS58 panel")[0]), ["58r00.pdf", "58r01.pdf", "58r02.pdf"])

    def test_awards_that_look_like_parts(self):  # Byrd Amendment: 217arb_a_e to _f_e are six awards
        entry = {"ds": "217", "short": "US – Offset Act (Byrd Amendment) (EC) (Article 22.6 – US)", "cite": "Decision by the Arbitrator, United States, WT/DS217/ARB/EEC, 31 August 2004"}
        with mock.patch.object(wto, "exists", return_value=True):
            self.assertEqual(wto.locate(entry), ["217arb_a_e.pdf"])

    def test_a_file_that_is_another_document(self):
        with mock.patch.object(wto, "exists", lambda url: url.endswith("/58r.pdf")), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop, \
                mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), "WT/DS58/AB/R\n12 October 1998\nReport of the Appellate Body\n\f")), \
                mock.patch.object(wto, "database", return_value=[]) as database:
            wto.open_doc(SimpleNamespace(file=None, target=["DS58 panel"]))
        database.assert_called_once()
        self.assertIn("NOT FOUND", str(stop.exception))

    def test_annexes_alone_are_not_the_report(self):
        out = io.StringIO()
        with mock.patch.object(wto, "locate", lambda e, but=(): ["58r_a_e.pdf"]), redirect_stdout(out), \
                mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), "WT/DS58/R\nPage A-1\n\nANNEX A\n\nPROCEDURES\n\f")):
            wto.open_doc(SimpleNamespace(file=None, target=["DS58 panel"]))
        self.assertIn("CHECK THE DOCUMENT", out.getvalue())

    def test_a_file_with_two_reports(self):
        entry = {"ds": "2", "short": "US – Gasoline", "cite": "Appellate Body Report, United States – Gasoline, WT/DS2/AB/R, adopted 20 May 1996, DSR 1996:I, p. 3"}
        pages = "\f".join(f"WT/DS2/{'AB/R' if i <= 31 else 'R'} page {i}" for i in range(1, 83)) + "\f"
        out = io.StringIO()
        with mock.patch.object(wto, "matching", lambda t: [entry]), mock.patch.object(wto, "locate", lambda e, but=(): ["2-9.pdf"]), \
                mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), pages)), redirect_stdout(out):
            text = wto.open_doc(SimpleNamespace(file=None, target=["DS2 AB"]))
        self.assertIn("page 31", text)
        self.assertNotIn("page 32", text)
        self.assertEqual(text.count("\f"), 82)  # the PDF's page numbers still hold
        self.assertIn("more than one report", out.getvalue())


class Paragraphs(Base):
    def para(self, spec):
        with mock.patch.object(wto, "open_doc", lambda a: REPORT):
            return self.output(wto.cmd_para, target=["DS512 panel", spec], file=None, part=0, lang="en")

    def test_in_turn_and_without_contents(self):
        found, _ = wto.dotted(REPORT)
        labels = [x for x, _ in found]
        self.assertIn("7.53", labels)
        self.assertEqual(labels, sorted(labels, key=lambda x: [int(n) for n in x.split(".")]))
        self.assertTrue(all(p > REPORT.index("\f") for _, p in found))  # page 1 is the table of contents

    def test_four_digits(self):
        text = "".join(f"7.{n}. The Panel notes this, as number {n}.\n\n" for n in range(990, 1030))
        self.assertEqual([x for x, _ in wto.dotted(text)[0]][-1], "7.1029")

    def test_full_stops_in_some_parts_only(self):  # WT/DS46/R
        text = "".join(f"1.{n} The Panel notes this, as number {n}.\n\n" for n in range(1, 12)) + "".join(
            (f"2.{n} A heading\n\n" if n < 4 else "") + f"2.{n}. The Panel notes this, as number {n}.\n\n" for n in range(1, 15))
        found, others = wto.dotted(text)
        self.assertEqual(len(found), 25)
        self.assertEqual(others, {})
        self.assertTrue(all("heading" not in text[p:p + 20] for _, p in found))

    def test_a_treaty_article_is_not_a_part(self):
        text = "".join(f"{c}.{n}. The Panel notes this, as number {n}.\n\n" for c in (1, 2) for n in range(1, 15)) + "22.6 of the DSU and more text\n"
        self.assertEqual([x for x, _ in wto.dotted(text)[0]][-1], "2.14")

    def test_one_paragraph(self):
        out = self.para("7.54")
        self.assertIn("7.54. Article 1.1 of the DSU provides", out)
        self.assertNotIn("7.55. The Panel", out)

    def test_range(self):
        out = self.para("7.54-7.56")
        for n in ("7.54.", "7.55.", "7.56."):
            self.assertIn("\n" + n, out)
        self.assertEqual(self.para("7.54-56"), out)

    def test_missing(self):
        self.assertIn("No paragraph 7.999 was recognised", self.para("7.999"))

    def test_quoted_number_is_reported(self):
        text = "".join(f"7.{n}. The Panel notes this, as number {n}.\n\n" + ("7.3. A quotation from another report.\n\n" if n == 20 else "") for n in range(1, 40))
        found, others = wto.dotted(text)
        self.assertEqual(len(found), 39)
        self.assertIn("7.3", others)
        self.assertIn("too: probably a quotation", wto.show(text, found, others, "7.3", [None], {}))

    def test_grep_names_the_paragraph(self):
        with mock.patch.object(wto, "open_doc", lambda a: REPORT):
            out = self.output(wto.cmd_grep, target=["DS512 panel", "inherent", "jurisdiction"], file=None, limit=5, lang="en")
        self.assertIn("para. 7.53", out)


class Disputes(Base):
    def case(self, *words):
        return self.output(wto.cmd_case, words=list(words), summary=False, limit=25)

    def test_case(self):
        out = self.case("DS58")
        for text in ("Complainant: India; Malaysia; Pakistan; Thailand", "Respondent: United States", "Panel report circulated: 1998-05-15",
                     "GATT 1994 I, XI, XIII, XX", "WT/DS58/AB/RW, adopted 21 November 2001"):
            self.assertIn(text, out)

    def test_members_names_by_date(self):
        self.assertIn("European Communities", self.case("DS400"))
        self.assertIn("European Union", self.case("DS512"))

    def test_unknown(self):
        with self.assertRaises(SystemExit) as stop:
            self.case("DS999")
        self.assertIn("NOT FOUND", str(stop.exception))

    def search(self, **options):
        none = dict(words=[], complainant=None, respondent=None, third=None, agreement=None, article=None, since=None, until=None, reports=False, limit=25)
        return self.output(wto.cmd_search, **(none | options))

    def test_search(self):
        self.assertIn("DS512", self.search(third="Norway"))
        self.assertNotIn("DS58 ", self.search(third="Norway"))
        self.assertIn("DS58 ", self.search(agreement="GATT", article="XX"))
        self.assertTrue(self.search(agreement="GATT", article="20").splitlines()[1].startswith("  DS"))

    def test_changed_site_is_not_an_empty_answer(self):
        with mock.patch.object(wto, "site", lambda path: "<html>maintenance</html>"), self.assertRaises(SystemExit) as stop:
            self.case("DS58")
        self.assertIn("COULD NOT CHECK", str(stop.exception))

    def test_steps_with_tags(self):
        self.assertEqual(wto.when("14.01.2002_RW#13.02.2006_RW2"), "2002-01-14 (RW), 2006-02-13 (RW2)")


class Agreements(Base):
    def agreement(self, *words, find=None):
        with mock.patch.object(wto, "site", lambda path: fixture({"gatt47_e.htm": "gatt47.html", "sps_e.htm": "sps.html"}[path.rsplit("/", 1)[1]])):
            return self.output(wto.cmd_agreement, words=list(words), find=find, limit=25)

    def test_article_with_its_ad_article(self):
        out = self.agreement("GATT", "XX(h)")
        self.assertIn("*(a)* necessary to protect public morals;", out)
        self.assertIn("## Ad Article XX", out)
        self.assertNotIn("Next.", out)

    def test_footnotes(self):
        out = self.agreement("SPS", "5.6")
        self.assertIn("technical and economic feasibility.[fn 3]", out)
        self.assertIn("\n[fn 3] For purposes of paragraph 6 of Article 5", out)

    def test_find(self):
        self.assertIn("Article 5:", self.agreement("SPS", find="risk assessment"))

    def test_missing_article(self):
        with self.assertRaises(SystemExit) as stop:
            self.agreement("SPS", "99")
        self.assertIn("No Article 99", str(stop.exception))

    def test_numbers(self):
        for s, n in (("XX", "20"), ("XXVIIIbis", "28bis"), ("XX(b)", "20"), ("20.1", "20"), ("XXIV:4", "24"), ("31bis", "31bis"), ("IX", "9"), ("XIV bis", "14bis")):
            self.assertEqual(ag.number(s), n, s)


if __name__ == "__main__":
    unittest.main()
