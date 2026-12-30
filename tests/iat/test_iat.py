"""Offline tests of the iat skill (the browser helper: test_browser.js). The fixtures are cuts of the portal's and the
lists' real markup (2026-12-29), with names, numbers and excerpts replaced."""
import base64
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ["IAT_CACHE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "iat" / "skills" / "iat" / "scripts"))
import columns  # noqa: E402
import iat  # noqa: E402
import iloat  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


SEARCH, NONE = fixture("search.html"), fixture("none.html")


def site(pages):
    """Stands in for the network: {the address's end: its page}; the rest is 404."""
    return mock.patch.object(reader, "page", lambda url: next((v for k, v in pages.items() if url.endswith(k)), None))


def printed(run, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        try:
            run(*args)
        except SystemExit as e:
            print(e)
    return out.getvalue()


class Numbers(unittest.TestCase):
    def test_forms(self):
        for text, want in (("UNDT/2017/076", ("UNDT/2017/076", "/judgment/undt2017076")),
                           ("Judgment No. UNDT-2017-76, para. 12", ("UNDT/2017/076", "/judgment/undt2017076")),
                           ("2018-UNAT-843", ("2018-UNAT-843", "/judgment/2018-unat-843")),
                           ("UNAT 2010-84", ("2010-UNAT-084", "/judgment/2010-unat-084")),
                           ("2026-UNAT-1698", ("2026-UNAT-1698", "/judgment/2026-unat-1698")),
                           ("2024-UNAT-1502-Corr.1", ("2024-UNAT-1502-Corr.1", "/judgment/2024-unat-1502-corr1")),
                           ("UNDT/2020/139/Corr.1", ("UNDT/2020/139/Corr.1", "/judgment/undt2020139corr1")),
                           ("Order No. 117 (NY/2024)", ("117 (NY/2024)", "/order/117-ny2024")),
                           ("Order No. 66 (NY/2024)", ("066 (NY/2024)", "/order/066-ny2024")),
                           ("Order No. 566 (2024)", ("566 (2024)", "/order/566-2024"))):
            self.assertEqual(iat.number(text), want, text)
        for text in ("Sanwidi", "AT/DEC/1000", "ILOAT Judgment 4000", "UNAT"):
            self.assertIsNone(iat.number(text), text)

    def test_other_tribunals(self):
        self.assertIn("un-doc", iat.elsewhere("AT/DEC/1000"))
        self.assertIn("__tx.detail", iat.elsewhere("ILOAT Judgment 4000"))
        self.assertEqual(iat.elsewhere("Sanwidi"), "")
        both = iat.elsewhere("ILOAT 4000 and AT/DEC/1000")
        self.assertTrue("un-doc" in both and "__tx" in both)
        self.assertIn("have a year", iat.elsewhere("Judgment 4000"))


class Page(unittest.TestCase):
    def record(self):
        return iat.Record(fixture("undt2017901.html"), "u")

    def test_fields(self):
        r = self.record()
        self.assertEqual((r.title, r.name), ("UNDT/2017/901, Person-A", "Person-A"))
        self.assertEqual(r.items("datejudgment"), ["13 Sep 2017"])
        self.assertEqual(r.items("issuance"), ["Judgment"])
        self.assertEqual(r.items("substantivebody"), ["UNDT"])
        self.assertIn("Administrative Instructions: ST/AI/2000/12", r.items("applicable-law"))
        self.assertIn("2010-UNAT-058", r.items("related-content"))
        self.assertTrue(r.files[0].startswith("https://www.un.org/internaljustice/oaj/sites/default/files/") and len(r.files) == 1)

    def test_summary_keeps_emphasis_and_lists(self):
        r = self.record()
        self.assertEqual(r.text("unatdt"), "The Tribunal held *this*.\nAnd that.")
        self.assertEqual(r.text("legalprinciples"), "- One principle.\n- Another.")
        self.assertIn("vacated by UNAT Judgment", r.text("exoutcome"))

    def test_another_form_is_not_an_answer(self):
        for markup in ("", "<html><h1>Log in</h1></html>", "<article><h1>Maintenance</h1></article>"):
            with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
                iat.Record(markup, "u")

    def test_a_page_with_another_number(self):
        with site({"/judgment/undt2017077": fixture("undt2017901.html")}), self.assertRaisesRegex(SystemExit, "is headed"):
            iat.record("UNDT/2017/077")

    def test_corrected_only(self):
        page = fixture("undt2017901.html").replace("UNDT/2017/901, ", "UNDT/2017/901/corr.1, ")
        with site({"/judgment/undt2017901corr1": page}):
            self.assertIn("only as UNDT/2017/901/Corr.1", printed(iat.record, "UNDT/2017/901"))
        asked = []
        with mock.patch.object(reader, "page", lambda url: asked.append(url) or page):  # and goes straight there the next time
            self.assertIn("only as UNDT/2017/901/Corr.1", printed(iat.record, "UNDT/2017/901"))
        self.assertEqual([x.rsplit("/", 1)[1] for x in asked], ["undt2017901corr1"])

    def test_case_names_a_correction_that_the_portal_hides(self):
        own, url = "UNDT/2017/901", self.record().files[0]
        docs = reader.cache_dir() / "docs"
        with site({"/judgment/undt2017901": fixture("undt2017901.html")}), mock.patch.object(iat, "ask", lambda *a, **k: ([], 0)):
            run = lambda: printed(iat.cmd_case, SimpleNamespace(target=[own]))  # noqa: E731
            for f in docs.glob("UNDT_2017_901-*"):
                f.unlink()
            self.assertIn("NOT KNOWN YET whether the PDF is a corrected version", run())
            with mock.patch.object(reader, "request", lambda u: b"%PDF"), mock.patch.object(reader.columns, "extract", lambda p: "Judgment No.: UNDT/2017/901/Corr.1\n" * 90):
                reader.fetch(own, iat.urllib.parse.unquote(url))
            self.assertIn("CORRECTED VERSION: the PDF calls itself UNDT/2017/901/Corr.1", run())


class Lists(unittest.TestCase):
    PAGES = {"undt/judgments_2015.shtml": fixture("undt_2015.html"), "unat/judgments_2024.shtml": fixture("unat_2024.html")}

    def test_appeal(self):
        with site(self.PAGES):
            self.assertEqual(iat.listed("UNDT/2015/001")[0].appeal, "")
            self.assertEqual(iat.listed("UNDT/2015/061")[0].appeal, "2016-UNAT-648")
            self.assertEqual(iat.listed("UNDT/2015/062")[0].appeal, "2016-UNAT-649")  # its row runs together with 061's
            self.assertEqual(iat.listed("2024-UNAT-1409")[0].links, [("EN", "https://www.un.org/en/internaljustice/files/unat/judgments/2024-UNAT-1409.pdf")])
            self.assertIn("decision date 22/03/2024, publication date 09/04/2024", iat.listed("2024-UNAT-1409")[0].told())

    def test_corrected_and_second_versions(self):
        page = fixture("undt_2015.html").replace("UNDT/2015/001<", "UNDT/2015/001 Corr.2<")
        with site({"undt/judgments_2015.shtml": page}):
            self.assertEqual(iat.listed("UNDT/2015/001")[0][0], "UNDT/2015/001 Corr.2")
        self.assertEqual([iat.base(x) for x in ("2010-UNAT-026bis", "2010-UNAT-050/Corr.1", "2024-UNAT-1427-Corr1", "UNDT/2010/069")],
                         ["2010-UNAT-026", "2010-UNAT-050", "2024-UNAT-1427", "UNDT/2010/069"])

    def test_missing_from_the_portal(self):
        with site(self.PAGES), mock.patch.object(iat, "ask", lambda *a: ([], 0)):
            self.assertIn("IS on the UN's list", printed(iat.record, "UNDT/2015/001"))
            self.assertIn("probably wrong", printed(iat.record, "UNDT/2015/900"))
            self.assertIn("could not be read", printed(iat.record, "UNDT/2016/001"))
            self.assertIn("only a few orders", printed(iat.record, "Order No. 5 (NY/2012)"))


def made(**query):
    """The page's settings, as the portal writes them: they repeat the query that the page answers."""
    return ('<script type="application/json" data-drupal-selector="drupal-settings-json">'
            + json.dumps({"path": {"currentPath": "node/22199", "currentQuery": query}, "pluralDelimiter": "x"}) + "</script>")


class Search(unittest.TestCase):
    def ask(self, *answers, query="immunity", options=None, page=1):
        """The hits, given the site's answers in turn; the addresses asked for."""
        asked, left = [], list(answers)

        def request(url):
            asked.append(url)
            return left.pop(0).encode() if len(left) > 1 else left[0].encode()
        with mock.patch.object(reader, "request", request):
            return iat.ask(query, options, page), asked

    DATES = {"uw_oaj_datejudgment[min]": "2018-01-01", "uw_oaj_datejudgment[max]": "2018-12-31"}

    def filtered(self):
        x = SEARCH
        for end, value in (("min", "2018-01-01"), ("max", "2018-12-31")):
            x, n = re.subn(rf'(name="uw_oaj_datejudgment\[{end}\]" value=")"', rf'\g<1>{value}"', x)
            self.assertEqual(n, 1)
        return x

    def test_hits(self):
        (hits, total), asked = self.ask(SEARCH)
        self.assertEqual((total, len(hits), len(asked)), (209, 2, 1))
        self.assertEqual((hits[0]["number"], hits[0]["title"], hits[0]["date"], hits[0]["path"]),
                         ("UNDT/2017/901", "UNDT/2017/901, Person-A", "13 Sep 2017", "/judgment/undt2017901"))
        self.assertEqual(hits[0]["excerpts"], [("Full Judgment (PDF)", "… on his immunity from suit …")])

    def test_the_cache_gives_the_answer_without_the_filter(self):
        (_, total), asked = self.ask(SEARCH, self.filtered(), options=self.DATES)
        self.assertEqual((total, len(asked)), (209, 2))
        self.assertIn("page=0", asked[1])

    def test_no_hits_with_a_filter(self):
        unat, query = {"tribunal[7111]": "7111"}, "zebra"
        filtered = NONE + made(tribunal={"7111": "7111"}, uw_search_string=query)
        self.assertEqual(self.ask(filtered, query=query, options=unat)[0], ([], 0))
        since = NONE + made(uw_oaj_datejudgment={"min": "2018-01-01", "max": ""}, uw_search_string=query)
        self.assertEqual(self.ask(since, query=query, options={"uw_oaj_datejudgment[min]": "2018-01-01", "uw_oaj_datejudgment[max]": ""})[0], ([], 0))
        # the cache gives the filtered, empty answer to a search without the filter: never "0 hits"
        for answer, options in ((filtered, {}), (NONE, {}), (NONE, unat), (NONE + made(uw_search_string=query), unat)):
            with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
                self.ask(answer, query=query, options=options)
        asked = self.ask(filtered, NONE + made(page="0", uw_search_string=query), query=query)[1]
        self.assertEqual(len(asked), 2)

    def test_never_an_unfiltered_answer_to_a_filtered_search(self):
        for answer, options in ((SEARCH, self.DATES), (SEARCH, {"tribunal[7111]": "7111"}), (self.filtered(), {})):
            with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
                self.ask(answer, options=options)
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.ask(SEARCH, query="comity")
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.ask(SEARCH, page=2)

    def test_a_ticked_box(self):
        box = re.search(r'<input[^>]*name="tribunal\[7111\]"[^>]*>', SEARCH).group(0)
        page = SEARCH.replace(box, box.replace(' class=', ' checked="checked" class='))
        (_, total), _ = self.ask(page, options={"tribunal[7111]": "7111"})
        self.assertEqual(total, 209)

    def test_nothing_found(self):
        query = re.search(r'name="uw_search_string" value="([^"]*)"', NONE).group(1).replace("&quot;", '"')
        self.assertEqual(self.ask(NONE + made(uw_search_string=query), query=query)[0], ([], 0))
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.ask(NONE.replace("no results that match", "a fault in"), query=query)

    def test_any_of_the_words(self):
        for q in ("immunity waiver", "immunity AND waiver comity", '"waiver of immunity" comity', "(a OR b) c"):
            self.assertTrue(iat.loose(q), q)
        for q in ("immunity", "immunity AND waiver", '"waiver of immunity"', "waiver WITHIN:5 immunity", "(a OR b) AND NOT c", 'x AND "a b"', ""):
            self.assertFalse(iat.loose(q), q)

    def test_refused_query(self):
        def refuse(url):
            raise SystemExit("BLOCKED: HTTP 403 for x")
        with mock.patch.object(reader, "request", refuse):
            with self.assertRaisesRegex(SystemExit, "simpler search"):
                iat.ask("(a OR b) NOT c")
            with self.assertRaisesRegex(SystemExit, "BLOCKED"):
                iat.ask("immunity")

    def test_days(self):
        self.assertEqual([iat.day("2018", "01-01"), iat.day("2018-06-30", "12-31"), iat.day(None, "01-01")], ["2018-01-01", "2018-06-30", ""])
        with self.assertRaises(SystemExit):
            iat.day("30.6.2018", "01-01")


def paras(first, last, about):
    return "".join(f"{n}. This is paragraph {n} on {about}, long enough to be one.\n\n" for n in range(first, last + 1))


JUDGMENT = ("UNITED NATIONS APPEALS TRIBUNAL\n\nJudgment No. 2018-UNAT-901\n\nJ UDGMENT\n\f"
            + "Judge A, Presiding.\n\n1. The Tribunal has before it an appeal, and says so here.\n\nFacts and Procedure\n\n" + paras(2, 5, "facts")
            + "Submissions\n\nThe Secretary-General\u2019s Appeal\n\n" + paras(6, 9, "arguments") + "\f"
            + "Considerations\n\n" + paras(10, 12, "law") + "The Applicant\u2019s submissions\n\n" + paras(13, 15, "law")
            + "Judgment\n\n16. The appeal is dismissed, and the judgment is affirmed.\n\n(Signed)\nJudge A, Presiding\n\f"
            + "Judge B\u2019s dissenting opinion\n\n" + paras(1, 16, "dissent") + "\f")


class Sections(unittest.TestCase):
    def test_sections(self):
        found, where = iat.sections(JUDGMENT)
        self.assertEqual(found, [("", 1, 1), ("Facts and Procedure", 2, 5), ("Submissions", 6, 9), ("Considerations", 10, 15), ("Judgment", 16, 16)])
        names = [x for _, x in where]
        self.assertIn("para. 7, under 'Submissions'", names)
        self.assertIn("NOT THE JUDGMENT, but Judge B\u2019s dissenting opinion, para. 3", names)

    def test_grep_names_the_dissent(self):
        out = printed(reader.grep_in, JUDGMENT, ["paragraph 3 on"], 9, iat.sections(JUDGMENT)[1])
        self.assertIn("under 'Facts and Procedure'", out)
        self.assertIn("NOT THE JUDGMENT", out)

    def test_a_heading_with_a_footnote(self):
        found, _ = iat.sections(JUDGMENT.replace("Facts and Procedure\n", "Facts and Procedure[fn 3]\n"))
        self.assertEqual(found[1], ("Facts and Procedure", 2, 5))

    def test_reasoning_under_headings_of_its_own(self):
        text = (paras(1, 4, "a") + "Facts\n\n" + paras(5, 9, "b") + "The correctness of the note\n\n" + paras(10, 14, "c") + "Conclusion\n\n" + paras(15, 17, "d"))
        self.assertEqual(iat.sections(text)[0], [("", 1, 4), ("Facts", 5, 9), ("The correctness of the note", 10, 14), ("Conclusion", 15, 17)])
        self.assertIn("NO HEADING FOR THE TRIBUNAL'S OWN", printed(iat.show_sections, text))

    def test_no_headings(self):
        found, _ = iat.sections(paras(1, 9, "nothing"))
        self.assertEqual(found, [])

    def test_signatures_are_not_columns(self):
        def word(x, y, w):
            return f'<line xMin="{x}" yMin="{y}" xMax="{x + 40}" yMax="{y + 12}"><word xMin="{x}" yMin="{y}" xMax="{x + 40}" yMax="{y + 12}">{w}</word></line>'
        rows = "".join(word(80, y, f"left{y}") + word(420, y, f"right{y}") for y in range(200, 400, 20))
        text = columns.from_bbox(f'<page width="612" height="792">{rows}</page>')
        self.assertIn("left200 right200", text)


class Document(unittest.TestCase):
    def test_number_on_the_first_pages(self):
        self.assertTrue(iat.heads("Judgment No.: UNDT/2020/139\f", "UNDT/2020/139/corr.1"))
        self.assertFalse(iat.heads("Judgment No.: UNDT/2020/138\f", "UNDT/2020/139"))

    def test_corrected_version(self):
        said = lambda text, own: printed(iat.versions, text, own)  # noqa: E731
        self.assertIn("CORRECTED VERSION: the PDF calls itself UNDT/2017/901/Corr.1", said("Judgment No.: UNDT/2017/901/Corr. 1\n\f", "UNDT/2017/901"))
        self.assertIn("Corr.2", said("UNDT/2017/901/Corr.2\f", "UNDT/2017/901/corr.1"))
        self.assertIn("the PDF's first pages do not", said("UNDT/2017/901\f", "UNDT/2017/901 Corr. 1"))
        for text, own in (("UNDT/2017/901\f", "UNDT/2017/901"), ("UNDT/2017/901/Corr.1\f", "UNDT/2017/901/corr.1"),
                          ("UNDT/2017/901 cites UNDT/2015/001/Corr.1\f", "UNDT/2017/901")):
            self.assertEqual(said(text, own), "", (text, own))

    def test_language(self):
        said = lambda text: printed(iat.language, text)  # noqa: E731
        self.assertIn("CONTRADICTS ITSELF", said("Translated from French\n\fOriginal: English\n\f"))
        self.assertIn("THE ORIGINAL IS IN FRENCH", said("Original and Authoritative Version: French\n\f"))
        self.assertEqual(said("Original and Authoritative Version: English\n\fOriginal: English\f"), "")

    def test_dates_that_do_not_fit(self):
        self.assertTrue(iat.odd("2013-UNAT-901, Person", "27 Oct 2010"))
        self.assertFalse(iat.odd("UNDT/2013/901, Person", "27 Oct 2013"))

    def test_closed_folder(self):
        a = mock.Mock(file=None, lang="en", target=["https://www.un.org/en/internaljustice/files/undt/judgments/undt-2015-001.pdf"])
        self.assertIn("closes that folder", printed(iat.open_doc, a))

    def test_the_pause_lasts_from_one_run_to_the_next(self):
        slept = []
        with mock.patch.object(iat, "_ask", lambda url: slept.append((reader.GAP, reader._last))):
            stamp = reader.cache_dir() / "last_request"
            reader.write(stamp, "1000.0")
            reader._last = 0.0
            iat.paced("u")
        self.assertEqual(slept, [(10.0, 1000.0)])


ILOAT = ("Organisation internationale du Travail International Labour Organization\nTribunal administratif Administrative Tribunal\n\nX.\nv.\nWIPO\n\n"
         "126th Session Judgment No. 4901\n\nThe complainant challenges a decision.\n\f"
         + "He argues abuse of authority.\n\nCONSIDERATIONS\n\n" + paras(1, 9, "the case") + "DECISION\n\nFor the above reasons,\nThe complaint is dismissed.\n\f")


class Iloat(unittest.TestCase):
    def test_numbers(self):
        for text, want in (("ILOAT 4000", "4000"), ("ILOAT Judgment No. 4000, consideration 7", "4000"), ("TAOIT, jugement no 11", "11"), ("LON.37", "LON.37"),
                           ("LON 3", "LON.03"), ("Judgment 4000 (ILOAT)", "4000")):
            self.assertEqual(iloat.number(text), want, text)
        for text in ("Judgment 4000", "UNDT/2017/076", "2018-UNAT-843", "AT/DEC/1000", "Londono", "pilot 12"):
            self.assertIsNone(iloat.number(text), text)
        self.assertTrue(iloat.link("LON.30", "en").endswith("p_judgment_no=.3&p_language_code=EN"))

    def saved(self, data, n="4901", digest=None, wrap=lambda s: json.dumps([{"type": "text", "text": s}])):
        f = Path(tempfile.mkdtemp()) / "result.txt"
        digest = digest or hashlib.sha256(data).hexdigest()
        f.write_text(wrap(f"TRIBLEX-PDF;{n};EN;{len(data)};{digest};{base64.b64encode(data).decode()};END;....."), encoding="utf-8")
        return str(f)

    def test_add(self):
        data = b"%PDF-1.5" + bytes(range(256)) * 9
        for wrap in (str, json.dumps, lambda s: json.dumps(s).replace("/", chr(92) + "/")):
            iloat.files("4901", "en").unlink(missing_ok=True)
            self.assertIn("Kept: ILOAT Judgment 4901, English", printed(iloat.add, self.saved(data, wrap=wrap)))
            self.assertEqual(iloat.files("4901", "en").read_bytes(), data)

    def test_add_refuses_what_is_not_whole(self):
        data = b"%PDF-1.5" + b"x" * 999
        self.assertIn("damaged on the way", printed(iloat.add, self.saved(data, n="4902", digest="0" * 64)))
        self.assertIn("cut off", printed(iloat.add, self.saved(data, n="4902", wrap=lambda s: s[:400])))
        self.assertIn("No whole PDF", printed(iloat.add, self.saved(data, wrap=lambda s: "nothing")))
        self.assertFalse(iloat.files("4902", "en").exists())

    def test_not_fetched_yet(self):
        out = printed(iloat.open_doc, "4903", "fr")
        self.assertIn('await __tx.pdf("4903", "FR")', out)
        self.assertIn("--file", out)
        self.assertIn("Whether it exists is not known here", out)

    def test_whose_words(self):
        out = io.StringIO()
        with redirect_stdout(out):
            where = iloat.places(ILOAT)
        self.assertIn("Considerations 1-9 from page 2. The decision: page 2", out.getvalue())
        self.assertIn("BEFORE THE CONSIDERATIONS", printed(reader.grep_in, ILOAT, ["abuse of authority"], 9, where))
        self.assertIn("consideration 3", printed(reader.grep_in, ILOAT, ["paragraph 3 on"], 9, where))
        self.assertIn("the decision", printed(reader.grep_in, ILOAT, ["is dismissed"], 9, where))
        self.assertTrue(iloat.is_iloat(ILOAT))
        self.assertFalse(iloat.is_iloat(JUDGMENT))

    def test_an_old_judgment(self):
        text = "In re X\n\nJudgment No. 11\n\nTHE ADMINISTRATIVE TRIBUNAL,\n\nON THE QUESTION OF RECEIVABILITY\n\nConsidering this.\n\nON THE QUESTION OF COMPETENCE:\n\nConsidering that.\n\f"
        with redirect_stdout(io.StringIO()) as out:
            where = iloat.places(text)
        self.assertEqual([x for _, x in where], ["under 'ON THE QUESTION OF RECEIVABILITY'", "under 'ON THE QUESTION OF COMPETENCE'"])
        self.assertIn("not told apart", out.getvalue())
        self.assertTrue(iloat.is_iloat(text))
        pdf = Path(tempfile.mkdtemp()) / "x.pdf"
        for own in (text, text.replace("ON THE QUESTION OF", "Sur").replace("COMPETENCE:", "la competence")):  # its French headings are not known
            with mock.patch.object(reader, "user_file", lambda p: (pdf, pdf, own)):
                got = printed(iat.cmd_get, SimpleNamespace(file=str(pdf), target=[], lang="en"))
            self.assertIn("cite by page", got)
            self.assertNotIn("OCR", got)

    def test_a_league_judgment_has_its_own_number(self):
        iloat.files("LON.03", "en").parent.mkdir(parents=True, exist_ok=True)
        iloat.files("LON.03", "en").write_bytes(b"%PDF")
        with mock.patch.object(reader, "text_of", lambda *a: "In re MAURETTE\n\nJudgment No. 3\n"):
            out = printed(iloat.open_doc, "LON.03", "en")
        self.assertIn("Judgment No. 3 (LON.03 on Triblex)", out)
        self.assertNotIn("WRONG DOCUMENT", out)

    def test_another_judgment_under_the_number(self):
        out = iloat.other(ILOAT, "5001")
        self.assertIn('but "Judgment No. 4901"', out)
        self.assertEqual(iloat.other(ILOAT, "4901"), "")
        self.assertEqual(iloat.other("", "4901"), "")  # a scan
        data = b"%PDF-1.5" + b"x" * 99
        with mock.patch.object(reader, "text_of", lambda *a: ILOAT):
            iloat.files("5001", "en").parent.mkdir(parents=True, exist_ok=True)
            iloat.files("5001", "en").write_bytes(data)
            got = printed(iloat.open_doc, "5001", "en")
        self.assertIn("WRONG DOCUMENT?", got)
        self.assertNotIn("authoritative", got)

    def test_a_clause_quoted_with_the_same_number(self):
        lq, rq = chr(0x201c), chr(0x201d)
        clause = f"In this respect, the reliance on Clause 7 is misconceived. Clause 7 read as follows:\n{lq}Unsatisfactory work\n7. In the event that the work is unsatisfactory it may be interrupted.{rq}\nThe Tribunal is satisfied.\n\n"
        text = ILOAT.replace("8. ", clause + "8. ", 1)
        at = dict(iat.pt.parts(text)[0])[7]
        self.assertTrue(text[at:].startswith("7. ") and "In the event" not in text[at:at + 30])

    def test_translation(self):
        self.assertIn("only the French text", printed(iloat.language, "Registry's translation, the French\n   text alone being authoritative."))
        self.assertIn("only the English text", printed(iloat.language, "Traduction du greffe,\nseul le texte anglais fait foi.\n"))
        self.assertIn("Not marked as a translation", printed(iloat.language, ILOAT))


if __name__ == "__main__":
    unittest.main()
