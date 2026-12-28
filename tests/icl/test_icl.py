"""Offline tests of the icl skill. The database's answers are invented, in the
form that legal-tools.org and cld.irmct.org gave on 2026-12-27."""
import io
import json
import re
import sys
import tempfile
import time
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "icl" / "skills" / "icl" / "scripts"))
import icl  # noqa: E402
import legal_tools as lt  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402


def hit(slug="aaaaa1", title="Judgement", num=None, **more):
    return {"slug": slug, "title": title, "externalId": num, "dateCreated": "2001-02-03T00:00:00.000Z", "caseNumber": "IT-01-1",
            "organisation": "International Criminal Tribunal for the former Yugoslavia (ICTY)", "judicialDocumentType": "judgement",
            "source": "Trial Chamber", "numberOfPages": 9, "languages": [{"name": "English"}], "caseName": "The Prosecutor v. A", **more}


def answer(hits=(), total=None, names=(), numbers=()):
    facet = lambda d: [{"key": k, "doc_count": n} for k, n in dict(d).items()]  # noqa: E731
    return json.dumps({"total": len(hits) if total is None else total, "results": [{"hit": h} for h in hits],
                       "facets": {"caseName_en": facet(names), "caseNumber": facet(numbers)}})


class Offline(unittest.TestCase):
    """Every request goes to self.site(url, filter, term)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.asked = []
        for p in (mock.patch.dict("os.environ", {"ICL_CACHE_DIR": self.dir.name}), mock.patch.object(reader, "request", self.request),
                  mock.patch.object(reader, "_last", 0.0), mock.patch.object(reader, "GAP", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def request(self, url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        f = json.loads(q["filter"][0]) if "filter" in q else {}
        self.asked.append((url, f, q.get("term", [""])[0]))
        got = self.site(url, f, q.get("term", [""])[0])
        return got.encode() if isinstance(got, str) else got

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(sys.stdout, "reconfigure", create=True):
            icl.main(list(argv))
        return out.getvalue()


class Search(Offline):
    def test_titles_only_are_highlighted(self):
        """Otherwise the site leaves the longest judgments out."""
        self.site = lambda *a: answer([hit()])
        self.run_cli("search", "--court", "icty", "two words")
        self.assertEqual(self.asked[0][1]["highlight"], {"fields": {"title": {}}})
        self.assertEqual(self.asked[0][2], '"two words"')

    def test_left_out_documents_are_told(self):
        self.site = lambda *a: answer([hit()], total=2)
        self.assertIn("WARNING", self.run_cli("search", "--court", "icty", "x-ray"))

    def test_more_than_shown(self):
        self.site = lambda u, f, t: answer([hit(f"aaaaa{i}") for i in range(f["limit"])], total=9)
        out = self.run_cli("search", "--court", "icty", "--limit", "3", "--page", "2")
        self.assertIn("4-6 of 9", out)
        self.assertNotIn("WARNING", out)

    def test_an_odd_answer_is_not_nothing(self):
        for odd in ("<html>Under Maintenance</html>", "{}", '{"error": {"statusCode": 500}}'):
            self.site = lambda *a: odd
            reader.cache_dir()
            with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
                self.run_cli("search", "--court", "icc", f"w{len(odd)}")

    def test_pages_lose_nothing(self):
        """The site gives another order each time: of the 44 Nuremberg volumes four came twice and four never."""
        import random
        rnd = random.Random(1)

        def site(u, f, t):
            every = [hit(f"v{i:05}") for i in range(44)]
            rnd.shuffle(every)
            return answer(every[f["from"]:f["from"] + f["limit"]], total=44)
        self.site = site
        out = "".join(self.run_cli("search", "--court", "nuremberg", "--title", "Volume", "--page", str(p)) for p in (1, 2, 3))
        self.assertEqual({f"v{i:05}" for i in range(44)}, set(re.findall(r"\[(v\d{5})\]", out)))
        self.assertEqual(len(self.asked), 1)

    def test_past_the_hundred(self):
        self.site = lambda u, f, t: answer([hit(f"v{i:05}") for i in range(f["from"], min(250, f["from"] + f["limit"]))], total=250)
        out = self.run_cli("search", "--court", "icc", "word", "--page", "6")
        self.assertIn("101-120 of 250", out)
        self.assertIn("is not steady", out)
        out = self.run_cli("search", "--court", "icc", "--sort", "oldest", "--limit", "60", "--page", "2")
        self.assertEqual(re.findall(r"\[(v\d{5})\]", out), [f"v{i:05}" for i in range(60, 120)])
        self.assertNotIn("is not steady", out)

    def test_parts_on_one_line(self):
        self.site = lambda *a: answer([hit(f"part{i:02}", f"Judgement Part {i}", f"SCSL-1#part-{i}") for i in range(10, 20)] + [hit("whole1")])
        out = self.run_cli("search", "--court", "scsl")
        self.assertIn("and 9 more parts of SCSL-1", out)
        self.assertNotIn("[part15]", out)
        self.assertIn("[whole1]", out)

    def test_questions_for_another_skill(self):
        self.site = lambda *a: answer([])
        self.assertIn("`icl-national`", self.run_cli("search", "--court", "nmt", "Peleus"))
        for words in (["States Parties"], ["parties", "to", "the", "Rome", "Statute"], ["ratification"]):
            self.assertIn("`untc`", self.run_cli("search", "--court", "icc", *words))
        self.assertIn("`icl-national`", self.run_cli("search", "--court", "nuremberg", "Belsen"))

    def test_the_same_title_twice(self):
        long = "Interlocutory Decision on the Applicable Law: Widgets"
        self.site = lambda *a: answer([hit("aaaaa1", long), hit("aaaaa2", long), hit("aaaaa3"), hit("aaaaa4")])
        self.assertIn("Same title: aaaaa1 and aaaaa2. Copies", self.run_cli("search", "--court", "stl"))

    def test_kosovo_cases_without_a_name(self):
        def site(u, f, t):
            if t.startswith("caseName"):
                return answer([], total=2, names={"P. v. Thaçi": 2}, numbers={"KSC-1": 2})
            return answer([hit("bbbbb1" if f["where"].get("caseName_en") == ["To be determined"] else "aaaaa1")])
        self.site = site
        out = self.run_cli("search", "--court", "ksc", "--case", "Thaçi")
        self.assertIn("[bbbbb1]", out.split("ALSO LOOK HERE")[1])
        self.assertNotIn("caseNumber", self.asked[-1][1]["where"])

    def test_every_court_and_its_types(self):
        self.site = lambda *a: answer([])
        for court, (_, field, names) in icl.COURTS.items():
            self.run_cli("search", "--court", court)
            where = self.asked[-1][1]["where"]
            self.assertEqual(where[field], names)
            self.assertEqual("judicialDocumentType" in where, court in icl.MODERN)

    def test_words(self):
        self.assertEqual(lt.words_query(['"command responsibility" Afghanistan']), '"command responsibility" Afghanistan')
        self.assertEqual(lt.words_query(['"command responsibility"']), '"command responsibility"')
        self.assertEqual(lt.words_query(["effective control", "AND", "+genocide", "a|b"]), '"effective control" genocide "a b"')
        self.site = lambda *a: answer([hit()])
        self.assertIn("ANY of the words", self.run_cli("search", "--court", "icc", "superior", "causation"))
        out = self.run_cli("search", "--court", "icc", '"command responsibility" Afghanistan')
        self.assertNotIn("ANY of", out)
        self.assertIn("SHORTER list", out)
        self.assertNotIn("SHORTER", self.run_cli("search", "--court", "icc", '"command responsibility"'))
        self.assertNotIn("ANY of the words", self.run_cli("search", "--court", "icc", "superior causation"))


class Cases(Offline):
    def test_queries_for_a_name(self):
        q = [x.split(":")[1] for x in lt.name_queries("Goran Đorđević")]
        self.assertEqual(q[0], "?or?evi?")
        self.assertIn("Nga?ssona", [x.split(":")[1] for x in lt.name_queries("Ngaissona")])
        self.assertEqual(lt.fold("Tha\N{CYRILLIC SMALL LETTER ES WITH DESCENDER}i"), "thaci")

    def case(self, names, numbers, total, name="Tadic"):
        self.site = lambda u, f, t: answer([], total=total, names=names, numbers=numbers) if t.startswith("caseName") else answer([hit()])
        out = self.run_cli("search", "--court", "icty", "--case", name)
        return out, self.asked[-1][1]["where"]

    def test_both_spellings_by_number(self):
        out, where = self.case({"P. v. Dusko Tadic": 2, "The Prosecutor v. Duško Tadić": 5}, {"IT-94-1": 5, "IT-94-1-A": 2}, 7)
        self.assertEqual(where["caseNumber"], ["IT-94-1", "IT-94-1-A"])
        self.assertNotIn("Several case numbers", out)
        out, _ = self.case({"P. v. Tadic": 3}, {"MICT-13-55-R90.2": 1, "MICT-13-55": 1, "MICT-13-055-A": 1}, 3)
        self.assertNotIn("Several case numbers", out)

    def test_namesakes_are_told(self):
        out, _ = self.case({"P. v. Dusko Tadic": 2, "P. v. Miroslav Tadic": 1}, {"IT-94-1": 2, "IT-95-9": 1}, 3)
        self.assertIn("Several case numbers", out)

    def test_other_names_are_left_out_and_named(self):
        out, where = self.case({"P. v. Tadic": 2, "P. v. Tabic": 4}, {"IT-94-1": 2, "IT-99-9": 4}, 6)
        self.assertEqual(where["caseName_en"], ["P. v. Tadic"])
        self.assertIn("P. v. Tabic", out)

    def test_a_full_list_of_names_loses_nothing(self):
        """The site lists ten names at most: "Tadic" lost 213 documents to it."""
        names = {"P. v. Tadic": 1} | {f"P. v. Tabic {i}": 1 for i in range(9)}
        out, where = self.case(names, {"IT-94-1": 30}, 30)
        self.assertEqual(where["caseNumber"], ["IT-94-1"])
        self.assertIn("does not list all the names", out)

    def test_a_name_the_database_lacks(self):
        self.site = lambda u, f, t: answer([], total=9, numbers={"IT-96-21": 1, "IT-96-21-A": 1})
        out = self.run_cli("search", "--court", "icty", "--case", "Čelebići")
        self.assertIn("Čelebići is case IT-96-21", out)
        self.assertEqual(self.asked[-1][1]["where"]["caseNumber"], ["IT-96-21", "IT-96-21-A"])

    def test_no_such_case(self):
        with self.assertRaisesRegex(SystemExit, "NO CASE NAME"):
            self.case({}, {}, 0, "Nobody")

    def test_numbers(self):
        self.site = lambda u, f, t: answer([], total=9, numbers={"IT-95-14": 1, "IT-95-14-A": 1, "IT-95-14/2": 1, "IT-95-141": 1, "IT-95-14&14/2": 1})
        self.run_cli("search", "--court", "icty", "--case", "IT-95-14")
        self.assertEqual(sorted(self.asked[-1][1]["where"]["caseNumber"]), ["IT-95-14", "IT-95-14-A"])
        self.site = lambda u, f, t: answer([], total=9, numbers={"002/02": 1, "2": 1, "002/19-09-2007-ECCC/TC": 1, "001/18-07-2007": 1, "PTC02(1)": 1})
        self.run_cli("search", "--court", "eccc", "--case", "002")
        self.assertEqual(sorted(self.asked[-1][1]["where"]["caseNumber"]), ["002/02", "002/19-09-2007-ECCC/TC", "2"])


class TwelveTrials(Offline):
    def test_by_name_and_number(self):
        for case, n in (("Krupp", 10), ("Einsatzgruppen", 9), ("Ohlendorf", 9), ("9", 9), ("Case No. 12", 12), ("Altst\u00f6tter", 3), ("Weizs\u00e4cker", 11),
                        ("Hostages", 7), ("the High Command case", 12), ("IG Farben", 6)):
            self.assertEqual([t[0] for t in icl.trials(case)], [n], case)
        self.assertEqual([t[0] for t in icl.trials("")], list(range(1, 13)))

    def test_search(self):
        self.site = lambda *a: answer([hit()])
        out = self.run_cli("search", "--court", "nmt", "--case", "Krupp")
        self.assertIn("[kde38j] Case 10, Krupp Case, Alfried Krupp, 31 July 1948 | TWC vol. IX, judgment with separate opinions pp. 1327-1484 | page kde38j 1327 --printed", out)
        self.assertNotIn("Flick", out)
        self.assertEqual(self.asked[-1][1]["where"]["caseNumber"], ["Case No. 10"])
        self.assertIn("Case 12", self.run_cli("search", "--court", "nmt"))
        with self.assertRaisesRegex(SystemExit, "NO TRIAL"):
            self.run_cli("search", "--court", "nmt", "--case", "Dachau")

    def test_the_table(self):
        for n, _, _, _, code, pages, spans in icl.TRIALS:
            printed = [tuple(map(int, x.split("-"))) for x in pages.replace(" supplemental judgment of 11 August 1948 pp.", "").split(",") for x in [x.strip()]]
            self.assertEqual([hi - lo for lo, hi in printed], [hi - lo for lo, hi in spans], n)

    def test_judgment_and_the_rest_apart(self):
        self.site = lambda *a: answer([hit("0e7313", title="Trials of War Criminals before the Nuernberg Military Tribunals, Volume IV")])
        text = "".join(f"On page {i} we speak of {'superior orders' if i in (20, 500, 700) else 'nothing'}.\n\n{i - 25}\f" for i in range(1, 800))
        with mock.patch.object(reader, "fetch", lambda *a: (Path(self.dir.name, "x.pdf"), text)), mock.patch.object(pt, "is_ocr", lambda *a: False):
            out = self.run_cli("grep", "0e7313", "superior orders")
        own, rest = out.split("ELSEWHERE IN THE VOLUME")
        self.assertIn("PDF page 500, printed page 475", own)
        self.assertNotIn("PDF page 20", own)
        self.assertIn("PDF page 700", rest)
        self.assertNotIn("PDF page 500", rest)
        self.assertEqual(icl._fixed, [])

    def test_rulings_and_marks_and_limit(self):
        self.site = lambda *a: answer([hit("kde38j", title="Trials of War Criminals before the Nuernberg Military Tribunals, Volume IX")])
        text = "".join(f"On page {i} he is concurring.\f" if i in (410, *range(600, 610)) else "Nothing.\f" for i in range(1, 1500))
        with mock.patch.object(reader, "fetch", lambda *a: (Path(self.dir.name, "x.pdf"), text)), mock.patch.object(pt, "is_ocr", lambda *a: False):
            out = self.run_cli("grep", "kde38j", '"he is concurring"')
            self.assertIn("PDF page 410", out.split("ALSO OF THE TRIBUNAL")[1].split("ELSEWHERE")[0])
            self.assertNotIn("PDF page 410", out.split("ELSEWHERE")[1])
            self.assertEqual(self.run_cli("grep", "kde38j", "he is concurring", "--limit", "40").split("ELSEWHERE")[1].count("PDF page 60"), 10)


WORDS = "amber birch cedar daisy elder flint grain hazel ivory jumbo kayak lemon maple north olive pearl quartz river stone tulip".split()  # so that pages differ
N = "ICC-01/02-03/04-5"


class Versions(Offline):
    def pick(self, *hits):
        self.site = lambda *a: answer(list(hits))
        out = io.StringIO()
        with redirect_stdout(out):
            got = icl.find_document(N, "en")
        return got["slug"], out.getvalue()

    def test_the_corrected_one(self):
        slug, out = self.pick(hit("aaaaa1", num=N, newVersionAvailable=True), hit("aaaaa2", num=N + "-Corr"), hit("aaaaa3", num=N + "-Anx1"),
                              hit("aaaaa4", num=N + "-tFRA", languages=[{"name": "French"}]), hit("aaaaa5", num=N + "6"))
        self.assertEqual(slug, "aaaaa2")
        self.assertIn("VERSION", out)

    def test_two_under_one_number_are_listed(self):
        with self.assertRaisesRegex(SystemExit, "SEVERAL DOCUMENTS"):
            self.pick(hit("aaaaa1", num=N), hit("aaaaa2", "Separate Opinion", num=N))

    def test_an_annex_is_never_the_judgment(self):
        with self.assertRaisesRegex(SystemExit, "NO CURRENT VERSION"):
            self.pick(hit("aaaaa3", num=N + "-Anx1"))

    def test_suffix(self):
        self.assertEqual(lt.suffix("ICC-1-Red", "icc-1"), "-Red")
        self.assertIsNone(lt.suffix("ICC-12", "ICC-1"))

    def test_internal_numbers_are_not_shown(self):
        self.assertEqual([lt.number({"externalId": x}) for x in ("Not applicable", "43358", "UNWCC2.csv:9", None, "E465")], ["", "", "", "", "E465"])


class Reading(Offline):
    def doc(self, text, code="aaaaa1", ocr=False, **more):
        self.site = lambda *a: answer([hit(code, **more)])
        pdf = Path(self.dir.name, "x.pdf")
        for p in (mock.patch.object(reader, "fetch", lambda *a: (pdf, text)), mock.patch.object(pt, "is_ocr", lambda *a: ocr)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, icl, "_pages", [])

    def test_replaced(self):
        self.doc("1. One.\n2. Two.\f", num=N, newVersionAvailable=True)
        self.assertIn(f'number "{N}"', self.run_cli("get", "aaaaa1"))

    def test_a_paragraph_with_its_own_notes(self):
        """Lubanga paras. 45-46: notes that look like a running foot, a note that goes on on the next page."""
        pages = []
        for p in range(1, 9):
            k = 3 * p
            pages.append(f"\n{k - 2}. The defence argues point {k - 2}.[fn {k - 2}]\n{k - 1}. It argues point {k - 1}.[fn {k - 1}]\n{k}. It ends on\n\n"
                         f"[fn {k - 2}] ICC-1-Red-tENG, para. {k}.\n2019 [a line with a year].\n[fn {k - 1}] ICC-1-Red-tENG, para. {k + 1}.\n\nNo. ICC-1 {p}/8 14 March 2012")
        self.doc("\f".join(pages) + "\f")
        out = self.run_cli("para", "aaaaa1", "7")
        self.assertIn("[fn 7] ICC-1-Red-tENG, para. 9. 2019 [a line with a year].", out)
        self.assertNotIn("[fn 8] ICC", out)
        self.assertNotIn("14 March", out.split("[para. 7")[1])
        self.assertIn("[fn 8] ICC-1-Red-tENG, para. 10.", self.run_cli("para", "aaaaa1", "8"))

    def notes_doc(self):
        """Like ICC-02/05-01/09-397: a note that goes on on the next page, and one that ends in a number of its own."""
        def page(n, start, goes_on="", last="A note."):
            return (f"{start}{n}. The Chamber finds point {n}.[fn {2 * n}] It adds more about the States,[fn {2 * n + 1}] and this\n\n{goes_on}"
                    f"[fn {2 * n}] A decision.\n[fn {2 * n + 1}] {last}\n\nNo: ICC-1 {n}/20\f")
        out = []
        for n in range(1, 13):
            start = "" if n == 1 else f"goes on with {WORDS[n - 1]}.\n\n"
            out.append(page(n, start, "or justice, 291 U.S. 361.\n" if n == 5 else "", "hardly distinguishable from morality" if n == 4 else "ICC-02/05-01/09-\n302." if n == 8 else "A note."))
        return "".join(out)

    def test_a_note_goes_on_on_the_next_page(self):
        self.doc(self.notes_doc())
        out = self.run_cli("para", "aaaaa1", "4")
        self.assertIn("[fn 9] hardly distinguishable from morality [next page:] or justice, 291 U.S. 361.", out)
        self.assertIn("about the States,[fn 9] and this\n[PDF page 5]\ngoes on with elder.", out)
        out = self.run_cli("para", "aaaaa1", "5")  # its page has the end of the note before, which is no part of it
        self.assertNotIn("or justice", out)

    def test_a_note_goes_on_on_a_page_without_notes(self):
        """Tadic, note 167: the next page has its end and no mark, only the mark on the running foot."""
        pages = []
        for n in range(1, 13):
            w = WORDS[n]
            foot = (f"[fn {n}] See the {w} meetings of June 1960, paras. 12-13.\n\nCase No.: 1 July 1999" if n != 6 else
                    "In many of these cases the need for instructions can be inferred.\n\n[fn continued] Case No.: 1 July 1999")
            text = f"{n}. The Chamber speaks of {w}" + (f".[fn {n}] It is so" if n != 6 else " and of States, where the State is attempting to")
            pages.append((f"go on with {WORDS[n - 1]}.\n\n" if n > 1 else "") + f"{text}\n\n{foot}")
        self.doc("\f".join(pages) + "\f")
        out = self.run_cli("para", "aaaaa1", "5")
        self.assertIn("paras. 12-13. [next page:] In many of these cases the need for instructions can be inferred.", out)
        self.assertNotIn("inferred", self.run_cli("para", "aaaaa1", "6"))
        self.assertNotIn("next page", self.run_cli("para", "aaaaa1", "4"))

    def test_the_databases_stamp_is_not_a_note(self):
        line = lambda s: f'<line xMin="1" yMin="2" xMax="3" yMax="4">\n<word xMin="1" yMin="2" xMax="3" yMax="4">{s}</word>\n</line>'  # noqa: E731
        data = line("text") + line("PURL: https://www.legal-tools.org/doc/8efc3a/") + line("more")
        self.assertEqual(icl.notes.unstamped(data), line("text") + line("more"))
        self.assertTrue(icl.columns._MARK.fullmatch("15506"))

    def test_the_pages_number_is_no_part_of_a_note(self):
        """Celebici, note 652: "at para [141, the page's number] 50, on this point"."""
        pages = []
        for n in range(1, 13):
            w = WORDS[n]
            pages.append(f"{'or the end of ' + WORDS[n - 1] + '.' if n > 1 else 'Start.'}\n\n{n}. The Chamber speaks of {w}.[fn {n}]\n\n" + ("50, on this point.\n" if n == 7 else "")
                         + f"[fn {n}] See the {w} discussion above, " + ("at para" if n == 6 else "end.") + f"\n{n + 140}\n")
        self.doc("\f".join(pages) + "\f")
        self.assertIn("at para [next page:] 50, on this point.", self.run_cli("para", "aaaaa1", "6"))

    def test_notes_without_marks_of_several_blocks(self):
        """Adam v. The Queen, paras. 10-11."""
        self.doc("".join(f"{2 * n - 1}. The witness {WORDS[n]} was called at trial 2 . He spoke.\n\n{2 * n}. Then {WORDS[n]} was examined on the voir dire.\n\n2 Basha {WORDS[n]} 337.\n\n"
                         f"(1) A party who called {WORDS[n]} may question.\n\f" for n in range(1, 13)).replace("337.\n\n(1)", "337.\n\n(1)"))
        out = self.run_cli("para", "aaaaa1", "8")
        self.assertLess(out.index("probably footnotes"), out.index("2 Basha"), out)
        out = self.run_cli("para", "aaaaa1", "7")
        self.assertIn("PDF page 4 has footnotes without marks", out)
        self.assertNotIn("Basha", out)

    def test_two_languages_on_a_line(self):
        rows = ["The Contracting Parties confirm Les Parties contractantes", "in time of war, is a crime under paix ou en temps de guerre, est",
                "international law which they un crime du droit des gens", "undertake to prevent and to qu'elles s'engagent dans la loi", "part, a national group by the un groupe national, par la loi"]
        self.assertTrue(icl.notes.both_languages("\n".join(rows)))
        self.assertFalse(icl.notes.both_languages("The law of the land and the sea.\n" * 9))
        self.assertFalse(icl.notes.both_languages("undertake to prevent and to | punir dans la loi\n" * 9))

    def test_two_texts_on_top_of_each_other(self):
        page = ("9. For these reasons the harbour master finds the pilot, pursuant\npursuant to\nArticle 4(2)\n4(2) of the rules,\nLIABLE,\nLIABLE, under rule 8\n"
                "for the loss of:\nof:\n(a)\n(a) the anchor under\nunder rule 9.\nDone at sea.")
        plain = "9. For these reasons the harbour master finds the pilot,\npursuant to Article 4(2) of the rules, liable\nfor the loss of the anchor.\n" * 4
        self.assertIn("PDF page 2:", icl.notes.twice(plain + "\f" + page + "\f"))
        self.assertEqual(icl.notes.twice(plain + "\f" + plain), "")
        self.assertEqual(icl.notes.twice("Misc.\n12-A 14\nMisc.\nMisc.\n" * 5), "")

    def test_a_note_keeps_its_last_number(self):
        self.doc(self.notes_doc())
        self.assertIn("[fn 17] ICC-02/05-01/09-302.", self.run_cli("para", "aaaaa1", "8"))

    def test_a_paragraph_keeps_its_last_number(self):
        """Repak, para. 83: "side / 315." at the foot of the page. Without _ends_text() this fails."""
        filler = "\n".join(f"The court found point {i} to be so." for i in range(9))
        self.doc("".join(f"{p}. The rule is old, see the report on {WORDS[p]}, side\n{300 + p}.\n\f{filler}\n\f" for p in range(1, 20)))
        self.assertIn("side\n305.", self.run_cli("para", "aaaaa1", "5"))

    def test_footnotes_without_marks_are_labelled(self):
        """Taylor, para. 6900: notes 15506-15507 in the middle of a sentence."""
        self.doc("".join(f"{n}. The Chamber finds the Accused not responsible pursuant to Article 6.1 of\n\n155{n:02}\n{WORDS[n].title()} Period: Conclusion.\n\nCase 1\f"
                         f"the Statute for the {WORDS[n]} crimes.\n\nCase 1\f" for n in range(1, 15)))
        out = self.run_cli("para", "aaaaa1", "5")
        self.assertLess(out.index("probably footnotes"), out.index("15505"), out)
        self.assertLess(out.index("15505"), out.index("the Statute for"))

    def test_a_missing_note_is_told(self):
        self.doc("".join(f"{n}. The Chamber finds point {n}.[fn {n}]\n\n" for n in range(1, 9)) + "\n[fn 1] A note.\f")
        self.assertIn("[fn 3] was not recognised", self.run_cli("para", "aaaaa1", "3"))

    def test_dates_on_the_first_page(self):
        self.doc("16 February 2011\nCorrected 1 March 2011\n1. One.\f")
        self.assertIn("CHECK THE DATE: the database says 2001-02-03", self.run_cli("get", "aaaaa1"))
        self.doc("3 February 2001\n1. One.\f")
        self.assertNotIn("Dates on", self.run_cli("get", "aaaaa1"))
        self.doc("ICC-01/02-Corr 17-05-2019 1/98\n3 February 2001\f")
        out = self.run_cli("get", "aaaaa1")
        self.assertIn("2019-05-17 (stamped or in figures); 2001-02-03.", out)
        self.assertNotIn("CHECK THE DATE", out)

    def test_dates_in_figures_and_dates_before(self):
        self.doc("17/11/2026 09:00 PUBLIC\nDate original: 17/11/2026 09:00:00\nDate corrected version: 4/12/2026 18:07:00\nDate public redacted version:\n15:10:00\n11/12/2026\f")
        self.assertIn("2026-11-17 (original); 2026-12-04 (corrected version); 2026-12-11 (public redacted version)", self.run_cli("get", "aaaaa1"))
        self.doc("On 8 August 1945 the Charter was signed.\f")  # Nuremberg: no error
        self.assertNotIn("CHECK THE DATE", self.run_cli("get", "aaaaa1"))

    def test_opinions_are_named(self):
        run = lambda: "".join(f"{n}. The point numbered {n} is made here.\n\n" for n in range(1, 21))  # noqa: E731
        self.doc(run() + "\fSEPARATE AND DISSENTING OPINION OF JUDGE A. EXAMPLE\n\n" + run() + "\f")
        self.assertIn("part 2: SEPARATE AND DISSENTING OPINION OF JUDGE A. EXAMPLE", self.run_cli("get", "aaaaa1"))

    def test_nuremberg_pages(self):
        self.doc("first page\fof the Tribunal\f", "f21343")
        out = self.run_cli("page", "f21343", "172", "--printed")
        self.assertIn("PDF page 2, printed page 172", out)
        self.assertIn("of the Tribunal", out)

    def test_photographs_shift_the_pages(self):
        """TWC vol. II: four pages without a number after p. 358."""
        self.doc("".join(f"words of page {i}\f" for i in range(1, 400)), "595f3c")
        for printed, pdf in ((171, 176), (357, 362), (359, 368), (360, 369)):
            self.assertIn(f"words of page {pdf}\n", self.run_cli("page", "595f3c", str(printed), "--printed") + "\n")
        self.assertNotIn("printed page", self.run_cli("page", "595f3c", "365").split("[PDF")[1])

    def test_printed_pages_of_the_proceedings(self):
        """Printed and PDF pages as seen in the page images (live test and check of 2026-12-28)."""
        text = "".join(f"words of page {i}.\f" for i in range(1, 785))
        for code, pairs in {"18bdcd": [(279, 286)], "96735f": [(287, 294), (291, 297), (761, 767), (765, 769)], "762f5a": [(60, 70), (81, 90)],
                            "3c08b1": [(75, 80), (76, 84), (77, 81), (80, 85)], "7bf83b": [(658, 664), (660, 665)], "35e520": [(312, 317), (314, 321)],
                            "388b07": [(301, 311), (302, 314)], "3a5479": [(18, 24), (19, 26)]}.items():
            self.doc(text, code)
            for printed, pdf in pairs:
                out = self.run_cli("page", code, str(printed), "--printed")
                self.assertIn(f"[PDF page {pdf}, printed page {printed}]\nwords of page {pdf}.", out)
        self.doc(text, "3c08b1")
        self.assertIn("words of page 84.", self.run_cli("page", "3c08b1", "75-77", "--printed"))
        self.doc(text, "7bf83b")
        self.assertIn("[printed page 659 is not in this scan: PDF page 664 is p. 658, PDF page 665 is p. 660]", self.run_cli("page", "7bf83b", "658-660", "--printed"))

    def test_the_judgment_file_after_the_double_scan(self):
        """pp. 300-301 stand twice: until 0.2.2 every page after them was given two too high."""
        self.doc("".join(f"words of page {i}.\f" for i in range(1, 200)), "f21343")
        for printed, pdf in ((301, 131), (302, 134), (325, 157), (367, 199)):
            self.assertIn(f"[PDF page {pdf}, printed page {printed}]", self.run_cli("page", "f21343", str(printed), "--printed"))
        self.assertIn("369 is not in this scan", self.run_cli("page", "f21343", "369", "--printed"))

    def test_whom_the_nuremberg_judgment_is_about(self):
        """The scan reads SAUCETEL for Sauckel, and Keitel's heading was not seen at all."""
        heads = {118: "Conclusion\nHe is guilty.\nKElTEL\n", 152: "SAUCETEL\n", 154: "Conclusion\nHe is guilty.\nJODL\n"}
        self.doc("".join(heads.get(i, "") + f"His defense on page {i} is superior orders.\f" for i in range(1, 200)), "f21343")
        out = self.run_cli("grep", "f21343", "superior orders", "--limit", "250")
        for name, pdf in (("Göring", 109), ("Keitel", 118), ("Sauckel", 152), ("Jodl", 154)):
            self.assertRegex(out, rf"- on {name}, PDF page {pdf} ")
        self.assertIn("- general part of the judgment, PDF page 1 ", out)

    def test_page_count(self):
        self.doc("One.\f" * 50, numberOfPages=2539)
        self.assertIn("the database says 2539 pages, but this PDF has 50", self.run_cli("get", "aaaaa1"))

    def test_a_page_missing_from_a_volume_with_numbers(self):
        """TWC IV, pp. 330-331."""
        self.doc("".join(f"words of page {n}\n\n{n}\f" for n in [*range(300, 330), *range(332, 360)]))
        out = self.run_cli("page", "aaaaa1", "329-332", "--printed")
        self.assertIn("[printed page 330 is not in this scan, or its number was not read: PDF page 30 is p. 329, PDF page 31 is p. 332]", out)
        self.assertIn("words of page 332", out)

    def test_wrong_letters_are_told(self):
        self.doc("1. ^elebi}i and Muci}'s case. " * 9 + "\f")
        self.assertIn("WRONG LETTERS", self.run_cli("get", "aaaaa1"))
        self.doc("".join(f"war{{49,{i}}}\n" for i in range(700, 760)) + "\f")  # Tokyo's page numbers
        self.assertNotIn("WRONG LETTERS", self.run_cli("get", "aaaaa1"))

    INDEX = ["CAPPELEN\n'Night and Fog' Decree, or. ev. ... XIII-559\n\nABEL, ADAM (engineer).\nMentioned, or. ev. ... I-5.\n\nGOERING, HERMANN WILHELM,\nREICH MARSHAL (Commander-\nin-Chief).\n"
             "Or. ev. of defendant and witnesses . . . IX-235-657.\n",
             "HOESS, RUDOLF FRANZ FERDI-\nNAND (Commandant).\nWitness on behalf of X.\nTestimony of witness. . . XI-396-422.\n\nLAHOUSEN, ERWIN, MAJOR GEN-\nERAL (Assistant to Chief).\nTestimony of wit-\n"
             "ness . II-440-478.\n\nLAMMERS, HANS.\nTestimony of witnesses, or. ev. ... I-2.\n",
             "MILCH, ERHARD, FIELD\nMARSHAL (German Air Force).\nTestimony of witness . IX-44.\n\nOSTER, O.\nMentioned ... I-9.\n\nPATZIG, P (admiral).\nMentioned ... I-1.\n\nPAWEUS, F (marshal).\nTestimony of witness ... VII-253.\n",
             "IGENZKEN, X (misread).\nMentioned ... I-3.\n\nQUISLING, VIDKUN (politician).\nor. ev. . . . XIII-559.\n\nSTREICHER, ADELE.\nEx. by counsel for Streicher .. XII-388-392.\n\nSTREICHER, JULIUS (editor).\nPlea: not guilty.\n",
             "UNRUH, YON (general).\nMentioned ... V-4.\n\nVAILLANT - COUTURIER, MARIE\nCLAUDE (prisoner).\nTestimony of witness ... VI-203.\n\nURBSZYS (minister).\nMentioned ... I-1.\n\nVEITH, J.\nMentioned ... I-1.\n"]

    def asked_of_index(self, name):
        self.doc("\f" * 296 + "\f".join(self.INDEX) + "\f", "96735f")
        return self.run_cli("grep", "96735f", name).split("Entries for")[1].split("Other places")[0]

    def test_did_they_testify(self):
        """0.2.4 said "no" for Lahousen, Hoess, Milch and Goering: their names run over two lines."""
        for name, says in (("Höss", "=> WITNESS"), ("lahousen", "=> WITNESS"), ("Milch", "=> WITNESS"), ("vaillant-couturier", "=> WITNESS"), ("Göring", "=> ONE OF THE ACCUSED"),
                           ("Quisling", "NOT a no"), ("Lammers", "NOT a no"), ("Patzig", "NOT a no"), ("Oster", "NOT a no")):
            out = self.asked_of_index(name)
            self.assertIn(says, out, name)
            self.assertEqual(out.count("=>"), 1, name)
        out = self.asked_of_index("Streicher")
        self.assertIn("PROBABLY A WITNESS", out.split("STREICHER, JULIUS")[0])
        self.assertIn("ONE OF THE ACCUSED", out.split("STREICHER, JULIUS")[1])

    def test_a_name_the_scan_misread(self):
        out = self.asked_of_index("Paulus")
        self.assertIn("DO NOT ANSWER NO", out)
        self.assertIn("about printed page 293", out)

    def test_a_running_head_is_no_entry(self):
        self.assertIn("none recognised", self.asked_of_index("Cappelen"))

    def test_a_volume_nobody_has_checked(self):
        self.doc("words\f", "ea3f33", title="Trial of the Major War Criminals before the International Criminal Tribunal Volume XLI")
        self.assertIn("NO PRINTED PAGE NUMBERS", self.run_cli("page", "ea3f33", "1"))
        with self.assertRaisesRegex(SystemExit, "cannot be used here"):
            self.run_cli("page", "ea3f33", "1", "--printed")

    def test_no_paragraphs_in_the_green_series(self):
        self.doc("1. Exhibit one.\n2. Exhibit two.\f", "kde38j", title="Trials of War Criminals before the Nuernberg Military Tribunals, Volume IX")
        with self.assertRaisesRegex(SystemExit, "NO PARAGRAPH NUMBERS"):
            self.run_cli("para", "kde38j", "2")
        self.assertIn("cite the page", self.run_cli("get", "kde38j"))

    def test_transcript_pages(self):
        text = "".join(f"{{48,{400 + i}}}\nwords of page {i} here{chr(12) if i % 3 == 0 else chr(10)}" for i in range(60)) + "\f"
        self.doc(text)
        out = self.run_cli("page", "aaaaa1", "48,410", "--printed")
        self.assertIn("words of page 10 here", out)
        self.assertNotIn("page 11", out)
        self.doc(text.replace("words of page 9 here", "words that go on").replace("words of page 8 here\n", "words of page 8 here\f"))
        out = self.run_cli("page", "aaaaa1", "48,408", "--printed")
        self.assertNotIn("\f", out)
        self.assertIn("transcript p. 48,412", self.run_cli("grep", "aaaaa1", "page 12 here"))
        self.assertIn("p. 47,000 is not marked", self.run_cli("page", "aaaaa1", "47,000", "--printed"))
        for spec in ("48410-48411", "48,410-48,411"):
            out = self.run_cli("page", "aaaaa1", spec, "--printed")
            self.assertIn("words of page 10 here", out)
            self.assertIn("words of page 11 here", out)

    def test_broken_words(self):
        good = "The Trial Chamber has found this proved beyond reasonable doubt. "
        self.assertFalse(icl.broken(good * 60))
        self.doc("2 189. T he T rial C ham b er f ound t error p roved. " * 40 + "\f")
        out = self.run_cli("grep", "aaaaa1", "Trial Chamber found terror", "--limit", "1")
        self.assertIn("BROKEN WORDS", out)
        self.assertIn("40 occurrences", out)
        self.doc("T he T rial C ham b er f ound t error. " * 60 + "\f" * 8 + "C app el en w as h eard.\f", "18bdcd")
        self.assertIn("PDF page 9, printed page 2: ", self.run_cli("grep", "18bdcd", "Cappelen"))

    def test_only_these_sites(self):
        self.site = lambda *a: answer([])
        with self.assertRaisesRegex(SystemExit, "need"):
            self.run_cli("get", "https://ucr.irmct.org/x.pdf")
        with self.assertRaisesRegex(SystemExit, "NOT FOUND"):
            self.run_cli("get", "zzzzz9")


ROW = """<table><tr><th>Notion(s)</th></tr><tr><td class="cell cell-one"><ul class="extract-notions"><li class="notion-tag"><a href="n/1">Widgets</a> | </li>
 <li class="notion-tag"><a href="n/2">Control</a> </li></ul></td><td class="cell cell-two"><span class="extract-info"><a href="{}" target="_blank">Appeal Judgement - 01.02.2003</a></span></td>
 <td class="cell cell-tree"><a href="c" target="_blank"> A &amp; B <br/>(IT-01-1-A) </a></td></tr><tr><td colspan="2" class="nrb"><div class="highlight-area"><p class="Quotes">12. A <i>sine qua non</i>&nbsp;here.[1]</p>
 <span class="toggle-footnotes"><a href="#">show footnotes <span class="glyphicon"></span></a></span><p>[1] A note.</p></div> <a class='action btn' href='x'>Download</a></td></tr></table>"""


class Findings(Offline):
    def test_tribunals(self):
        self.site = lambda *a: "<p>Showing 21 results (20 per page)</p>" + ROW.format("assets/filings/a b.pdf") * 20
        out = self.run_cli("findings", "--court", "icty", "widgets", "control")
        self.assertIn("tribunal=1", self.asked[0][0])
        self.assertIn("A & B (IT-01-1-A) | Appeal Judgement - 01.02.2003", out)
        self.assertIn("12. A *sine qua non* here.[1]\n[1] A note.", out)
        self.assertIn("https://cld.irmct.org/assets/filings/a%20b.pdf", out)
        self.assertIn("1-20 of 21", out)
        self.assertEqual(len(self.asked), 2)  # all are fetched, to give the best first
        self.assertNotIn("WARNING", out)

    def test_quotation_marks_and_order(self):
        row = ROW.format("a.pdf")
        self.site = lambda *a: "<p>Showing 2 results (20 per page)</p>" + row.replace("Widgets", "Other").replace("sine qua non", "widgets of no control") + row.replace("> | <", ">  <")
        out = self.run_cli("findings", "--court", "icty", '"widgets control"')
        self.assertIn("keyword=widgets+control&", self.asked[0][0])
        self.assertLess(out.index("Topics: Widgets"), out.index("Topics: Other"))

    def test_unread_rows_are_told(self):
        self.site = lambda *a: "<p>Showing 2 results (20 per page)</p>" + ROW.format("a.pdf")
        self.assertIn("INCOMPLETE", self.run_cli("findings", "--court", "ictr", "widgets"))

    def test_an_unknown_page(self):
        self.site = lambda *a: "<h1>Under Maintenance</h1>"
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.run_cli("findings", "--court", "irmct", "widgets")

    def test_icc(self):
        self.site = lambda *a: answer([{"Document Number": N, "Title": "Decision", "Para(s)_": "0008; 0454", "Keyword": ["immunities ; -ID001"],
                                        "legalFinding": "<p>- It is <em>so</em>. (para. 8).</p>"}], total=3)
        out = self.run_cli("findings", "--court", "icc", "immunity", "--limit", "1")
        self.assertIn("para. 8; 454", out)
        self.assertIn("Keywords: immunities\n- It is *so*. (para. 8).", out)
        self.assertIn("1-1 of 3", out)


class Pace(unittest.TestCase):
    def test_the_pause_outlives_the_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"ICL_CACHE_DIR": d}), mock.patch.object(reader, "GAP", 1.0):
            Path(d, "last-request").write_text(str(time.time() - 4))
            with mock.patch.object(reader, "_last", 0.0):
                seen = lt.paced(lambda: (reader.GAP, time.time() - reader._last))
            self.assertEqual(seen[0], 10.0)
            self.assertAlmostEqual(seen[1], 4, delta=1)


class NarrowSpaces(unittest.TestCase):
    def test_words_are_not_joined(self):
        """A Kosovo judgment has narrow and wide spaces in one line."""
        x, words = 100.0, []
        for gap, w in ((0, "found"), (.3, "that"), (.3, "in"), (.1, "the"), (.3, "case"), (.3, "of"), (.3, "Mr")):
            x += 12 * gap
            words.append(f'<word xMin="{x:.2f}" yMin="300" xMax="{x + 5 * len(w):.2f}" yMax="312">{w}</word>')
            x += 5 * len(w)
        data = '<page width="612" height="792">\n<line xMin="0" yMin="0" xMax="0" yMax="0">' + "\n".join(words) + "</line>\n</page>"
        self.assertIn("in the case", icl.columns.from_bbox(data, mend=True))


class SharedReader(unittest.TestCase):
    """Two faults of shared/pdf-text that these judgments showed."""

    def test_past_paragraph_4000(self):
        text = "".join(f"{n}. The Chamber finds that point {n} is proved.\n\n" + ("\f" if n % 5 == 0 else "") for n in range(3900, 4101)) + "\f"
        self.assertIn("point 4100", pt.para_text(text, 4100, 4100))

    def test_contents_do_not_make_an_opinion(self):
        text = "XI. Separate Opinion of Judge X.......................... 150\n\n\f1. The first paragraph.\n"
        self.assertEqual(pt._whose(text, text.index("1. The first")), "")
        text = "SEPARATE OPINION OF JUDGE X\n\n1. The first paragraph.\n"
        self.assertIn("opinion", pt._whose(text, text.index("1. The first")))


if __name__ == "__main__":
    unittest.main()
