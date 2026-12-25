"""Offline tests of the ilc skill: finding articles and their commentaries."""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "ilc" / "skills" / "ilc" / "scripts"))
import ilc  # noqa: E402
import reader  # noqa: E402


def art(n, head, paras=2, kind="Article"):
    body = "\n\n".join(f"({i}) Paragraph {i} of the commentary to {n}." for i in range(1, paras + 1))
    return f"{head}\n\nText of {kind.lower()} {n}.\n\nCommentary\n\n{body}\n\n"


TEXT = ("".join(art(n, f"Article {n}. Title {n}") for n in (1, 2, 3))
        + "article 46 of another treaty is a line that starts like a heading\n\nChapter II\n\nCommentary\n\n(1) On the chapter.\n\n"
        + art(4, "\fArticle 4\nConduct of organs", 4))


class Articles(unittest.TestCase):
    def numbers(self, text):
        return [h[1] for h in ilc.articles(text)]

    def test_in_order_without_strays(self):
        self.assertEqual(self.numbers(TEXT), ["1", "2", "3", "4"])

    def test_forms_of_headings(self):
        for head, n in (("Article 5.[fn 71] Formulation", "5"), ("Article 5. 18S Amendment", "5"), ("Article 2 7 . m General rule", "27"),
                        ("Conclusion 5", "5"), ("Principle 5 *", "5"), ("Article 5.\u2014Use of terms", "5"), ("3.2.3 Reactions to", "3.2.3")):
            before = [art(k, f"Article {k}. A") for k in (int(n) - 2, int(n) - 1)] if n.isdigit() else [art(k, f"Article {k}. A") for k in (1, 2)]
            self.assertEqual(self.numbers("".join(before) + art(n, head))[-1], n, head)

    def test_not_headings(self):
        for line in ("article 32 consists of conduct", "Article 32 consists of conduct", "article\n32 consists"):
            self.assertEqual(self.numbers(TEXT + line + "\n\n"), ["1", "2", "3", "4"], line)

    def test_two_articles_share_a_commentary(self):
        text = TEXT + "Article 5. First\n\nText five.\n\n" + art(6, "Article 6. Second")
        self.assertEqual(self.numbers(text), ["1", "2", "3", "4", "5", "6"])

    def test_a_text_printed_without_commentaries_first(self):
        bare = "".join(f"Article {n}. Title {n}\n\nText.\n\n" for n in (1, 2, 3, 4))
        self.assertEqual(self.numbers(bare + TEXT), ["1", "2", "3", "4"])

    def test_french(self):
        text = "".join(f"Article {n}\n\nTexte.\n\nCommentaire\n\n1) Premier.\n\n" for n in ("premier", "2", "3"))
        self.assertEqual(self.numbers(text), ["1", "2", "3"])


class Command(unittest.TestCase):
    def run_article(self, text, *target, **options):
        a = SimpleNamespace(**{"target": ["doc", *target], "para": None, "full": False, "nth": 0, **options})
        out = io.StringIO()
        with mock.patch.object(ilc, "open_doc", lambda a: text), redirect_stdout(out):
            ilc.cmd_article(a)
        return out.getvalue()

    def test_paragraph_with_its_footnotes_only(self):
        text = TEXT.replace("(3) Paragraph 3 of the commentary to 4.", "(3) Long rec-\nognized.[fn 102]") + "[fn 101] Not this.\n[fn 102] Moore,\nvol. III.\n[fn 103] Nor this.\f"
        out = self.run_article(text, "4", para="3")
        self.assertIn("(3) Long rec-\nognized.[fn 102]\n\n[fn 102] Moore,\nvol. III.", out)
        self.assertNotIn("Not this", out)
        self.assertNotIn("Nor this", out)

    def test_shared_commentary_is_reached_from_the_first(self):
        text = TEXT + "Article 5. First\n\nText five.\n\n" + art(6, "Article 6. Second")
        self.assertIn("commentary to 6", self.run_article(text, "5", para="1"))

    def test_an_unrecognised_article_is_not_the_one_before(self):
        text = TEXT.replace("Article 3", "Art1cle 3")
        out = self.run_article(text, "2", full=True)
        self.assertNotIn("commentary to 3", out)
        self.assertIn("not recognised", out)

    def test_an_article_without_commentary_is_named(self):
        bare = "Article 19. International crimes\n\nText.\n\nArticle 20. Next one\n\nText.\n\nArticle 21. Third one\n\nText.\n\n\f"
        with self.assertRaisesRegex(SystemExit, "(?s)Also headed 19.*International crimes"):
            self.run_article(bare + TEXT, "19")

    def test_several_texts_in_a_report(self):
        out = self.run_article(TEXT + TEXT, "2")
        self.assertIn("--nth 2", out)
        self.assertNotIn("Text of article", out)

    def test_the_last_paragraph_does_not_take_the_next_chapter(self):
        text = TEXT + "\f" + "".join(f"Chapter VI, page {i}.\f" for i in range(6))
        out = self.run_article(text, "4", para="4")
        self.assertNotIn("page 5", out)
        self.assertIn("another part of the document", out)
        self.assertTrue(ilc.places(text)[-1][1].startswith("after the commentary"))

    def test_a_numbered_quotation_is_not_a_paragraph(self):
        text = TEXT.replace("(4) Paragraph 4", "(3) quoted item\n\n(4) Paragraph 4")
        self.assertIn("quoted item", self.run_article(text, "4", para="3"))


class Grep(unittest.TestCase):
    def test_placed_by_article_and_paragraph(self):
        text = TEXT.replace("(3) Paragraph 3 of the commentary to 4.", "(3) A rule of inter-\nnational law, accepted as law.")
        a, out = SimpleNamespace(target=["doc", "international", "law"], file=None, limit=9), io.StringIO()
        with mock.patch.object(ilc, "open_doc", lambda a: text), redirect_stdout(out):
            ilc.cmd_grep(a)
        self.assertIn("Article 4, commentary para. (3), PDF page 2", out.getvalue())
        self.assertIn("a rule of inter-national law, accepted", out.getvalue().casefold())


class Documents(unittest.TestCase):
    def test_more_paths(self):
        for given, path in (("YILC 2001 vol II(2)", "publications/yearbooks/english/ilc_2001_v2_p2.pdf"), ("YILC 1949", "publications/yearbooks/english/ilc_1949_v1.pdf"),
                            ("A/CN.4/SR.2672", "documentation/english/summary_records/a_cn4_sr2672.pdf"), ("a/56/10, p. 40", "documentation/english/reports/a_56_10.pdf")):
            self.assertEqual(ilc.report_path(given), path, given)

    def test_notes_that_go_on_over_the_page(self):
        text = "A State acts in necessity.[fn 402] It may not rely on it.\n[fn 402] See the first part\n\f[fn continued] and the second part.\n\f"
        out = ilc._with_notes(text, 0, text.index("[fn 402] See"))
        self.assertIn("first part", out)

    def test_full_has_the_notes_of_the_last_page(self):
        text = ("Article 1. One\n\nText.\n\nCommentary\n\n(1) First.[fn 1]\n\n[fn 1] Note one.\n\fState responsibility 81\n\n(2) Second.[fn 2]\n\n"
                "Article 2. Two\n\nText.\n\nCommentary\n\n(1) Other.[fn 3]\n\n[fn 2] Note two.\n[fn 3] Note three.\n\f"
                + art(3, "Article 3. Three"))
        a = SimpleNamespace(target=["doc", "1"], file=None, para=None, full=True, nth=0)
        out = io.StringIO()
        with mock.patch.object(ilc, "open_doc", lambda a: text), redirect_stdout(out):
            ilc.cmd_article(a)
        got = out.getvalue()
        self.assertEqual([got.count(x) for x in ("Note one.", "Note two.", "Note three.")], [1, 1, 0], got)

    def test_a_yearbook_text_can_be_provisional(self):
        a = SimpleNamespace(target=["doc", "2"], file=None, para="1", full=False, nth=0, path="publications/yearbooks/english/ilc_1980_v2_p2.pdf")
        out = io.StringIO()
        with mock.patch.object(ilc, "open_doc", lambda a: TEXT), mock.patch.object(reader, "note", print), redirect_stdout(out):
            ilc.cmd_article(a)
        self.assertIn("first or second reading?", out.getvalue())
        self.assertIn("Article 2. Title 2", out.getvalue())

    def test_the_reading_note_is_the_whole_sentence(self):
        said = ("34. The texts of all the articles of Part 1 of the draft, concerning the origin of international responsibility, adopted by the "
                "Commission on first reading at its twenty-fifth to thirty-first sessions and at the present session, and the texts of articles 33 to 35 "
                "and the commentaries thereto, adopted by the Commission at the present session, are reproduced below")
        self.assertEqual(ilc.reading(f"\n\n{said}.\n\nTEXTS\n\n", 9999), said)

    def test_a_page_without_a_number_between_two(self):
        self.assertEqual(reader.between([None, 19, None, 21, 22, None, 30, None]), {2: 20})

    def test_paths(self):
        for given, path in (("A/56/10", "documentation/english/reports/a_56_10.pdf"), ("A/CN.4/507", "documentation/english/a_cn4_507.pdf"),
                            ("A/CN.4/507/Add.1", "documentation/english/a_cn4_507_add1.pdf"),
                            ("Yearbook of the International Law Commission, 2001, vol. II (Part Two)", "publications/yearbooks/english/ilc_2001_v2_p2.pdf"),
                            ("YILC 1966 vol II", "publications/yearbooks/english/ilc_1966_v2.pdf"), ("State responsibility", None)):
            self.assertEqual(ilc.report_path(given), path, given)
        self.assertEqual(ilc.ilc_file("//legal.un.org/docs/?path=../ilc/documentation/english/a_cn4_96.pdf&lang=EFS"), "documentation/english/a_cn4_96.pdf")

    def test_scrambled_letters_are_never_shown(self):
        good = "The presence of only one constituent element does not suffice for the identification of a rule. " * 20
        bad = "".join(c if c == "\n" else chr(ord(c) - 29) for c in good)
        self.assertTrue(reader.garbled(bad))
        self.assertFalse(reader.garbled(good))
        a = SimpleNamespace(file=None, target=["https://legal.un.org/ilc/texts/instruments/english/commentaries/1_13_2018.pdf"], lang="en")
        with mock.patch.object(reader, "fetch", return_value=(Path("x.pdf"), bad)), redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(SystemExit, "UNREADABLE.*A/73/10"):
            ilc.open_doc(a)

    def test_which_texts_are_old_prints(self):
        for path, old in (("texts/instruments/english/commentaries/1_1_1966.pdf", True), ("texts/instruments/english/commentaries/9_6_2001.pdf", False),
                          ("documentation/english/reports/a_36_10.pdf", True), ("documentation/english/reports/a_56_10.pdf", False),
                          ("documentation/english/a_cn4_165.pdf", True), ("documentation/english/a_cn4_507.pdf", False),
                          ("publications/yearbooks/english/ilc_1964_v2.pdf", True)):
            self.assertEqual(ilc._year(path) < 1998, old, path)

    def test_download_limit(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"ILC_CACHE_DIR": d}):
            for _ in range(reader.MAX_DOCS):
                reader.brake("downloads.log", reader.MAX_DOCS, "documents downloaded")
            with self.assertRaisesRegex(SystemExit, "STOPPED"):
                reader.brake("downloads.log", reader.MAX_DOCS, "documents downloaded")


if __name__ == "__main__":
    unittest.main()
