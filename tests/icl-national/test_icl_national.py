"""Offline tests of the icl-national skill. The database's answers are invented,
in the form that legal-tools.org gave on 2026-12-27."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugins" / "icl-national" / "skills" / "icl-national" / "scripts"))
import icl_national as nat  # noqa: E402
import legal_tools as lt  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402

VALUES = {"Germany": 9, "The Netherlands": 3, "Netherlands": 2, "Norway": 4, "Court of Bosnia and Herzegovina": 5, "International Criminal Court (ICC)": 90,
          "Military Government for Germany": 7, "Court of Atlantis": 1}


def hit(slug="aaaaa1", title="Judgment", **more):
    return {"slug": slug, "title": title, "externalId": None, "dateCreated": "2011-02-03T00:00:00.000Z", "caseNumber": None, "organisation": "Germany",
            "judicialDocumentType": "judgement", "source": "Court of Appeal", "numberOfPages": 9, "languages": [{"name": "German"}], "caseName": "P. v. A",
            "contentType": "judicial_document", "courtType": "ordinary_jurisdiction", **more}


def answer(hits=(), total=None, values=VALUES):
    return json.dumps({"total": len(hits) if total is None else total, "results": [{"hit": h} for h in hits],
                       "facets": {"organisation": [{"key": k, "doc_count": n} for k, n in values.items()]}})


class Offline(unittest.TestCase):
    """Every search but the one for the list of courts goes to self.site(filter, term)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.asked, self.site, self.values = [], lambda f, t: answer(), VALUES
        for p in (mock.patch.dict("os.environ", {"ICL_NATIONAL_CACHE_DIR": self.dir.name}), mock.patch.object(reader, "request", self.request),
                  mock.patch.object(reader, "_last", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def request(self, url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        f, term = json.loads(q["filter"][0]), q.get("term", [""])[0]
        if set(f.get("where", {})) == {"contentType"} and f["limit"] == 1:
            return answer(values=self.values).encode()
        self.asked.append((f, term))
        return self.site(f, term).encode()

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(sys.stdout, "reconfigure", create=True):
            nat.main(list(argv))
        return out.getvalue()


class Countries(Offline):
    def test_spellings_and_courts(self):
        for value, want in {"Netherlands": ["Netherlands"], "The Netherlands": ["Netherlands"], "The United States of America (USA)": ["United States"], "Belgique": ["Belgium"],
                            "Cantonal Court in Bihac": ["Bosnia and Herzegovina"], "Republika Srpska": ["Bosnia and Herzegovina"], "Bundesgericht": ["Switzerland"],
                            "International Crimes Tribunal-1": ["Bangladesh"], "Cour pénale spéciale (RCA) / Special Criminal Court (CAR)": ["Central African Republic"],
                            "Special Panels for Serious Crimes; United Nations Mission of Support in East Timor (UNMISET)": ["East Timor"],
                            "United Nations Mission in Kosovo (UNMIK)": ["Kosovo"], "Nigeria": ["Nigeria"], "Republic of Niger": ["Niger"], "Indonesia": ["Indonesia"],
                            "Supreme Court of Kenya": ["Kenya"], "Canada; the Netherlands": ["Canada", "Netherlands"]}.items():
            self.assertEqual(nat.countries_of(value), want, value)

    def test_international_courts_are_not_countries(self):
        for value in ("International Criminal Court (ICC)", "International Criminal Tribunal for Rwanda (ICTR)", "Extraordinary Chambers in the Courts of Cambodia (ECCC)",
                      "Kosovo Specialist Chambers (KSC)", "Special Tribunal for Lebanon (STL)", "Residual Special Court for Sierra Leone (RSCSL)", "Nuernberg Military Tribunals",
                      "US Military Government for Germany", "United Nations War Crimes Commission (UNWCC)", "European Court of Human Rights", "African Union (AU)", "Other", ""):
            self.assertEqual(nat.countries_of(value), [], value)

    def test_an_unknown_court_is_told(self):
        self.assertIsNone(nat.countries_of("Court of Atlantis"))
        self.assertIn("Court of Atlantis (1)", self.run_cli("search", "word"))

    def test_the_filter_takes_every_spelling(self):
        self.run_cli("search", "--country", "netherlands")
        self.assertEqual(sorted(self.asked[0][0]["where"]["organisation"]), ["Netherlands", "The Netherlands"])

    def test_all_countries_leave_the_international_courts_out(self):
        self.run_cli("search", "word")
        got = self.asked[0][0]["where"]["organisation"]
        self.assertIn("Germany", got)
        self.assertFalse({"International Criminal Court (ICC)", "Military Government for Germany"} & set(got))

    def test_nothing_from_a_country_is_not_no_cases(self):
        out = self.run_cli("search", "--country", "Chile")
        self.assertIn("NOTHING FROM Chile", out)
        self.assertIn("UNEVEN SELECTION", out)

    def test_names(self):
        self.assertEqual(nat.country("USA"), "United States")
        self.assertEqual(nat.country("bosnia"), "Bosnia and Herzegovina")
        self.assertEqual(nat.country("Niger"), "Niger")
        for odd in ("Atlantis", "Republic"):
            with self.assertRaises(Exception):
                nat.country(odd)

    def test_no_list_of_courts_is_not_nothing(self):
        self.values = {}
        with self.assertRaisesRegex(SystemExit, "COULD NOT CHECK"):
            self.run_cli("search", "--country", "Norway")


class Search(Offline):
    def test_warnings_stand_on_every_search(self):
        for i, argv in enumerate((("--country", "Germany"), ("word",), ("--case", "Nobody"))):
            out = self.run_cli("search", *argv)
            self.assertIn("not a register", out)
            self.assertIn("whether a judgment", out)
            self.assertEqual("UNEVEN SELECTION" in out, i == 0)  # the long note once an hour

    def test_no_default_for_type_or_language(self):
        self.run_cli("search", "--country", "Germany")
        self.assertFalse({"judicialDocumentType", "languages.name", "courtType"} & set(self.asked[0][0]["where"]))

    def test_no_country_entered(self):
        """The site cannot filter on an empty field, so they come from a second query."""
        self.site = lambda f, t: answer([hit("bbbbb2", organisation=""), hit("ccccc3")]) if "collection" in f["where"] else answer([hit()])
        out = self.run_cli("search", "word", "--country", "Germany")
        self.assertRegex(out, r"(?s)\[aaaaa1\].*With no country entered \(1\):\n\[bbbbb2\]")
        self.assertNotIn("ccccc3", out)
        self.assertNotIn("organisation", self.asked[1][0]["where"])

    def test_case_is_looked_for_in_every_field(self):
        def site(f, term):
            if f.get("match_phrase") == {"title": "7 St 1/99"}:
                return answer([hit("aaaaa1")])
            if f.get("match_phrase") == {"caseNumber": "7 St 1/99"}:
                return answer([hit("aaaaa1"), hit("bbbbb2")])
            if term == '"7 St 1/99"' and "organisation" in f["where"]:  # a comma after the number hides it from the title search
                return answer([hit("ccccc3", "Judgment, 7 St 1/99, Bonn"), hit("ddddd4", "On another case")])
            return answer()
        self.site = site
        out = self.run_cli("search", "--case", "7 St 1/99")
        self.assertIn("3 entries for the case", out)
        self.assertLess(out.index("ccccc3"), out.index("only mention"))
        self.assertGreater(out.index("ddddd4"), out.index("only mention"))

    def test_a_name_entered_in_the_other_field(self):
        self.site = lambda f, t: answer([hit("aaaaa1", caseName="Case against Tadin")]) if t.startswith("caseName:") else answer()
        self.assertIn("1 entry for the case", self.run_cli("search", "--case", "Tadin"))

    def test_a_court_in_either_field(self):
        """Some documents have only the chamber in `source`."""
        def site(f, term):
            field = next(iter(f.get("match_phrase", {})), "")
            return {"source": answer([hit("aaaaa1")]), "organisation": answer([hit("aaaaa1"), hit("bbbbb2", source="Trial Chamber", dateCreated="2020-01-01T00:00:00.000Z")])}.get(field, answer())
        self.site = site
        out = self.run_cli("search", "--court", "Special Court")
        self.assertIn("2 documents, court: Special Court", out)
        self.assertLess(out.index("[bbbbb2]"), out.index("[aaaaa1]"))
        self.assertIn("[aaaaa1]", self.run_cli("search", "--court", "Special Court", "--limit", "1", "--page", "2"))
        self.site = lambda f, t: answer([hit()], total=900)
        self.assertIn("INCOMPLETE", self.run_cli("search", "--court", "Another Court"))

    def test_similar_names_are_not_the_case(self):
        self.site = lambda f, t: answer([hit("aaaaa1", caseName="P. v. Tadić"), hit("bbbbb2", caseName="P. v. Tadin")]) if t.startswith("caseName_en:") else answer()
        out = self.run_cli("search", "--case", "Tadic")
        self.assertIn("[aaaaa1]", out)
        self.assertNotIn("bbbbb2", out)

    def test_a_hidden_name(self):
        out = self.run_cli("search", "--case", "Nobody")
        self.assertIn("NOT FOUND UNDER THIS NAME", out)
        self.assertIn("hide the names", out)

    def test_cut_lists_are_told(self):
        self.site = lambda f, t: answer([hit()], total=400)
        self.assertIn("INCOMPLETE", self.run_cli("search", "--case", "Nobody"))
        self.assertIn("1-1 of 400", self.run_cli("search", "--country", "Germany"))

    def test_the_twelve_trials_go_to_icl(self):
        usa = {"organisation": "United States of America", "dateCreated": "1948-04-08T00:00:00.000Z"}
        self.assertTrue(nat.one_of_the_twelve(hit(caseName="United States of America v. Alfried Krupp et al.", **usa)))
        self.assertTrue(nat.one_of_the_twelve(hit(title="Trials of War Criminals before the Nuernberg Military Tribunals, Volume II")))
        self.assertFalse(nat.one_of_the_twelve(hit(caseName="United States of America v. Martin Gottfried Weiss et al.", **usa)))
        self.assertFalse(nat.one_of_the_twelve(hit(title="Case of ThyssenKrupp", organisation="Italy", dateCreated="2014-04-24T00:00:00.000Z")))
        self.site = lambda f, t: answer([hit(caseName="United States v. Ohlendorf", **usa)])
        self.values = {**VALUES, "United States of America": 3}
        out = self.run_cli("search", "--country", "USA")
        self.assertIn("in the skill `icl`", out)
        self.assertNotIn("[aaaaa1]", out)

    def test_papers_before_international_courts(self):
        self.assertTrue(nat.of_another_court(hit(source="State filings before international courts")))
        self.assertTrue(nat.of_another_court(hit(caseNumber="ICC-01/13")))
        self.assertTrue(nat.of_another_court(hit(collection="Human Rights Law Decisions and Documents", courtType="international_ised_jurisdiction")))
        self.assertFalse(nat.of_another_court(hit(source="Chamber [ECHR]")))
        self.assertFalse(nat.of_another_court(hit()))

    def test_a_phrase_and_a_word_in_one_argument(self):
        self.run_cli("search", '"two words" third')
        self.assertEqual(self.asked[0][1], '"two words" third')

    def test_unrelated_hits_without_a_country(self):
        blank = lambda s, t, lang: hit(s, t, organisation="", source=None, languages=[{"name": lang}])  # noqa: E731
        self.site = lambda f, t: (answer([blank("bbbbb2", "United States v. B", "English"), blank("ccccc3", "Bonn, Germany, C", "English"), blank("ddddd4", "Urteil", "German")])
                                  if "collection" in f["where"] else answer([hit()]))
        out = self.run_cli("search", "word", "--country", "Germany")
        self.assertIn("[note] 1 other hits have no country entered", out)
        self.assertNotIn("[bbbbb2]", out)
        self.assertTrue("[ccccc3]" in out and "[ddddd4]" in out)

    def test_dates_that_do_not_agree(self):
        self.assertIn("2010-03-16 (CHECK: the title says 2008-07-08)", nat.line(hit(title="Uitspraak HR 08-07-2008", dateCreated="2010-03-16T00:00:00.000Z")))
        self.assertIn("perhaps only the year", nat.line(hit(dateCreated="2004-12-31T00:00:00.000Z")))
        self.assertNotIn("CHECK", nat.line(hit(title="Judgment, 3 February 2011")))
        self.assertNotIn("CHECK", nat.line(hit(title="Arrêt relatif à l'appel interjeté contre le jugement du 31 octobre 2010")))

    def test_norway_points_to_lovdata(self):
        self.assertIn("lovdata-pro", self.run_cli("search", "--country", "Norway"))
        self.assertNotIn("lovdata-pro", self.run_cli("search", "--country", "Germany"))

    def test_one_way_at_a_time(self):
        with self.assertRaisesRegex(SystemExit, "One at a time"):
            self.run_cli("search", "--case", "Nobody", "--court", "Bonn")


class Translations(unittest.TestCase):
    def test_by_the_courts_language(self):
        """The database marks French judgments as translations, and English ones from Sarajevo not."""
        en, fr = [{"name": "English"}], [{"name": "French"}]
        self.assertEqual(nat.translated(hit(organisation="France", languages=fr, isOriginalLanguage=False)), "")
        self.assertEqual(nat.translated(hit(organisation="Court of Bosnia and Herzegovina", languages=en, isOriginalLanguage=True)), "translation")
        self.assertEqual(nat.translated(hit(organisation="Canada", languages=en, isOriginalLanguage=False)), "entered as a translation")
        self.assertEqual(nat.translated(hit(organisation="Canada", languages=en, isOriginalLanguage=True)), "")
        self.assertEqual(nat.translated(hit(title="Judgment [Unofficial translation]")), "translation")
        self.assertEqual(nat.translated(hit(languages=[])), "")


def page(*lines):
    return "\n".join(lines) + "\n\f"


class Paragraphs(unittest.TestCase):
    def numbers(self, text):
        return [n for n, _ in pt.paragraphs(text)]

    def test_numbers_in_the_margin(self):
        starts = ["Der Senat", "1. Der Angeklagte", "a) Die Zeugen", "Überdies sind", "(2) Der Senat", "bb) Zum Antrag", "„Es war“, sagte", "[Der Zeuge]"]
        text = "".join(page(*(f"{8 * p + i + 1} {s} hat das im Einzelnen dargelegt, und dem ist zu folgen." for i, s in enumerate(starts))) for p in range(6))
        self.assertEqual(self.numbers(text), list(range(1, 49)))

    def test_a_pages_first_number_in_the_running_head(self):
        text = "".join(f"Judgment: XX-1   ({3 * p + 1})\n\nThe court found this to be so.\n({3 * p + 2}) The appeal was heard then.\n({3 * p + 3}) It was dismissed.\n\f" for p in range(12))
        self.assertEqual(self.numbers(text), list(range(1, 37)))
        text = "".join(f"- {p + 2} -   {3 * p + 1}\n\nThe court found this to be so.\n\n{3 * p + 2} The appeal was heard then.\n\n{3 * p + 3} It was dismissed.\n\f" for p in range(12))
        self.assertEqual(self.numbers(text), list(range(1, 37)))

    def test_page_numbers_are_not_paragraphs(self):
        for form in ("Unofficial translation   {}\n\nThe court found this.\nIt went on.\n\f", "{}\n\nThe court found this.\nIt went on.\n\f", "The court found this.\nIt went on.\n\n{}\n\f"):
            self.assertEqual(self.numbers("".join(form.format(p + 1) for p in range(40))), [], form)

    def test_page_numbers_above_the_databases_own_line(self):
        """They passed for paragraphs 1-87, and the text given as "para. 85" was that of page 86."""
        text = "".join(f"The court of day {p} found this.\nIt went on.\n\n{p}\n\nPURL: https://www.legal-tools.org/doc/aaaaa1/\n\f" for p in range(1, 60))
        self.assertEqual(self.numbers(text), [])
        text = "".join(f"{p + 4}\n\n{2 * p + 1} The court found this to be so.\n\n{2 * p + 2} It went on to the next matter.\n\f" for p in range(20))
        self.assertEqual(self.numbers(text), list(range(1, 41)))

    def test_numbers_of_a_quoted_text(self):
        own = "".join(page(f"2.{i}. The complaint is without merit for the reasons given.") for i in range(1, 7))
        quoted = "".join(page(*(f"{130 + 4 * p + i}. The court below found this to be so." for i in range(4))) for p in range(10))
        self.assertEqual(self.numbers(own + quoted), [])
        self.assertTrue(nat.quoted_numbers(own + quoted))
        self.assertEqual(self.numbers(quoted)[0], 130)  # a document that goes on from another keeps its numbers

    def test_missing_pages(self):
        leaf = lambda n: f"{n}   REPORTS OF 1988\n\nThe court found this to be so.\n\f"  # noqa: E731
        whole = "".join(leaf(n) for n in range(740, 752))
        self.assertEqual(nat.missing_pages(whole), [])
        gap = nat.missing_pages(whole + "\f" + "".join(leaf(n) for n in range(754, 758)))
        self.assertEqual(gap, ["printed page 751 is PDF page 12, and the next number read, 754, is on PDF page 14"])
        self.assertEqual(nat.missing_pages("".join(leaf(n) for n in (3, 91, 12, 40, 7, 66, 21, 5, 30, 8))), [])

    def test_a_number_alone_on_its_line(self):
        text = "".join(page(f"{3 * p + 1} Der Senat hat das geprüft.", f"{3 * p + 2}", "der Zeuge hat es bestätigt.", f"{3 * p + 3} Dem ist zu folgen.") for p in range(12))
        self.assertEqual(self.numbers(text), list(range(1, 37)))

    def test_long_sections_are_the_documents_own(self):
        text = "".join(page(f"{i}. The court found this to be so, and gave its reasons.") + page("It went on at length about the matter.") * 3 for i in range(1, 16))
        self.assertIn("LONG SECTIONS", nat.few(text))

    def test_a_list_is_told(self):
        text = page("The persons:", *(f"{i}. [person {i}];" for i in range(1, 19))) + page("The court found this to be so, and nothing more.") * 30
        self.assertIn("FEW NUMBERS", nat.few(text))
        self.assertFalse(nat.few("".join(page(*(f"{4 * p + i}. The court found this to be so." for i in range(1, 5))) for p in range(12))))


def bbox(*words):
    """A page as pdftotext -bbox-layout writes it, a line per word group: (x0, y0, x1, y1, text), ..."""
    lines = "".join("<line >" + "".join(f'<word xMin="{x0}" yMin="{y0}" xMax="{x1}" yMax="{y1}">{t}</word>' for x0, y0, x1, y1, t in ln) + "</line>" for ln in words)
    return f'<page width="600.0" height="800.0">{lines}</page>'


class Layout(unittest.TestCase):
    def test_votes_stay_with_their_judges(self):
        rows = []
        for i in range(1, 16):
            y = 80 + 30 * i
            rows += [[(66, y, 90, y + 10, f"({i})"), (106, y, 190, y + 10, f"Judge{i}:")], [(306, y, 340, y + 10, "Agreed."), (345, y, 500, y + 10, f"vote{i}")]]
        text = nat.columns.from_bbox(bbox(*rows), True)
        for i in range(1, 16):
            self.assertIn(f"({i}) Judge{i}: | Agreed. vote{i}\n", text.replace("\f", "\n"))

    def test_wide_spaces_in_a_narrow_column_are_no_cells(self):
        rows = []
        for i in range(24):
            y, a = 80 + 14 * i, 140 + 5 * i
            rows += [[(60, y, 110, y + 10, f"Label{i}")], [(300, y, 340, y + 10, "words")], [(300 + a, y, 340 + a, y + 10, f"apart{i}")]]
        text = nat.columns.from_bbox(bbox(*rows), True)
        self.assertIn("Label3 | words apart3", text)

    def test_the_running_foot_is_no_note(self):
        with mock.patch.object(nat, "_in_columns", lambda p: "Text.\n\n[fn continued] 298\n\f[fn continued] and the rest of it.\n\f"):
            self.assertEqual(nat.extract(Path("x.pdf")), "Text.\n\n298\n\f[fn continued] and the rest of it.\n\f")

    def test_real_columns_stay(self):
        rows = [[(x, 80 + 14 * i, x + 230, 90 + 14 * i, f"{side}{i}")] for i in range(1, 31) for x, side in ((50, "left"), (320, "right"))]
        text = nat.columns.from_bbox(bbox(*rows), True)
        self.assertLess(text.index("left30"), text.index("right1"))

    def test_a_stamp_up_the_margin(self):
        rows = [[(70, 100 + 14 * i, 300, 110 + 14 * i, f"line{i}"), (305, 100 + 14 * i, 330, 110 + 14 * i, "goes"), (335, 100 + 14 * i, 360, 110 + 14 * i, "on")] for i in range(20)]
        stamp = [(582, 239, 592, 262, "2014"), (582, 208, 592, 237, "QCCA"), (582, 188, 592, 205, "906")]
        text = nat.columns.from_bbox(bbox(*rows, stamp), True)
        self.assertIn("[in the margin: 2014 QCCA 906]", text)
        self.assertNotIn("[fn 906]", text)
        self.assertEqual(text.count("906"), 1)


class Reading(Offline):
    def doc(self, text, ocr=False, entry=None):
        self.site = lambda f, t: answer([entry or hit(**{"phaseOfCases": [{"title": "Trial"}]})])
        for p in (mock.patch.object(reader, "fetch", lambda *a: (Path("x.pdf"), text)), mock.patch.object(pt, "is_ocr", lambda *a: ocr)):
            p.start()
            self.addCleanup(p.stop)

    LONG = "The court heard the witness and found the account to be true in every respect that mattered. " * 12 + "\n\f"

    def test_what_to_know_first(self):
        self.doc(self.LONG * 3, entry=hit(source="Regional Court", languages=[{"name": "English"}], phaseOfCases=[{"title": "Trial"}]))
        out = self.run_cli("get", "aaaaa1")
        for words in ("TRANSLATION", "At first instance", "https://www.legal-tools.org/doc/aaaaa1/"):
            self.assertIn(words, out)
        self.assertNotIn("At first instance", self.run_cli("grep", "aaaaa1", "witness"))

    def test_an_appeal_court_entered_as_a_trial(self):
        trial = {"phaseOfCases": [{"title": "Trial"}]}
        self.doc(self.LONG * 3, entry=hit(source="Court of Appeal", **trial))
        out = self.run_cli("get", "aaaaa1")
        self.assertIn("An appeal or supreme court, by its name: before you give this", out)
        self.assertNotIn("first instance", out)
        self.assertEqual(nat.stage(hit(source="Supreme Court", organisation="Australia", **trial)), "trial")
        self.assertEqual(nat.stage(hit(source="District Court", **trial)), "trial")

    def test_what_the_document_says_of_its_translation(self):
        self.doc("Translation provided by the Supreme Court.\n" + self.LONG * 3, entry=hit(languages=[{"name": "English"}]))
        self.assertIn('"Translation provided by the Supreme Court."', self.run_cli("get", "aaaaa1"))

    def test_later_decisions_named_in_the_document(self):
        self.doc("ECLI:NL:XXX:2024:1\nFormele relaties Einduitspraak: ECLI:NL:XXX:2024:2\nCassatie: ECLI:NL:HR:2099:3\n" + self.LONG * 3)
        out = self.run_cli("get", "aaaaa1")
        self.assertRegex(out, r"READ THIS FIRST(.|\n)*Cassatie: ECLI:NL:HR:2099:3")
        self.doc("The ruling, with the order of the higher court of 2 May,\nis legally\nbinding as of 3 May.\n" + self.LONG * 3)
        self.assertIn("binding as of 3 May", self.run_cli("get", "aaaaa1").split("At first")[0].split("READ THIS FIRST")[1])
        self.doc(self.LONG * 3)
        self.assertNotIn("READ THIS FIRST", self.run_cli("get", "aaaaa1"))

    def test_only_parts_translated(self):
        self.doc("Unofficial Translation\nThis is a translation of parts\nof the judgment.\n\f" + self.LONG * 3, entry=hit(languages=[{"name": "English"}]))
        out = self.run_cli("get", "aaaaa1")
        self.assertIn('"Unofficial Translation"', out)
        self.assertIn("ONLY PARTS", out)

    def test_a_scrambled_text_is_not_searched(self):
        self.doc("i(*!*#!*$!$(?%1 (!# $%&* a !!(#*\n" * 200 + "\f")
        out = self.run_cli("get", "aaaaa1")
        self.assertIn("UNREADABLE TEXT", out)
        self.assertNotIn("umbered paragraphs", out)
        with self.assertRaisesRegex(SystemExit, "NOT SEARCHED"):
            self.run_cli("grep", "aaaaa1", "genocide")

    def test_headings_stand_above_their_paragraph(self):
        words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima".split()
        text = "".join(page(*(f"{4 * p + i}. The {words[p]} witness was heard on point {i}, and the court believed the account.\n" for i in (1, 2)), f"Count {words[p]}: murder\n",
                            *(f"{4 * p + i}. The {words[p]} count was argued on point {i}, and the court agreed.\n" for i in (3, 4))) for p in range(12))
        self.doc(text)
        out = self.run_cli("para", "aaaaa1", "11")
        self.assertRegex(out, r"\[heading above: Count charlie: murder\]\n\[para\. 11,")
        out = self.run_cli("para", "aaaaa1", "10-11")
        self.assertEqual(out.count("Count charlie"), 1)
        self.assertLess(out.index("[para. 10,"), out.index("Count charlie"))
        self.assertIn("[next heading: Count charlie: murder]", self.run_cli("para", "aaaaa1", "10"))

    def judgment(self, last=12):
        words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november".split()
        return "".join(page(*(f"{4 * p + i}. The {words[p]} witness was heard on point {i}, and the court believed the account.\n" for i in range(1, 5))) for p in range(last))

    def test_a_dissent_does_not_get_the_last_number(self):
        self.doc(self.judgment() + "PARTLY DISSENTING OPINION OF JUDGE B\n\nI would have acquitted the accused of the zebra charge.\n\f")
        out = self.run_cli("grep", "aaaaa1", "zebra")
        self.assertIn('AFTER THE NUMBERED PARAGRAPHS, under "PARTLY DISSENTING OPINION OF JUDGE B", PDF page 13', out)
        self.assertNotIn("para. 48", out)
        self.assertIn('"PARTLY DISSENTING OPINION OF JUDGE B" (PDF p. 13)', self.run_cli("get", "aaaaa1"))

    def test_the_operative_part(self):
        self.doc(self.judgment()[:-1] + "\nDISPOSITIF\n\nThe court finds the accused guilty of the zebra charge.\n\f")
        self.assertIn('under "DISPOSITIF", PDF page 12', self.run_cli("grep", "aaaaa1", "zebra"))
        self.assertRegex(self.run_cli("para", "aaaaa1", "48"), r"END HERE: cite what follows by its page\]\nDISPOSITIF")
        self.assertNotIn("END HERE", self.run_cli("para", "aaaaa1", "47"))

    def test_an_annexed_judgment_with_numbers_that_fit(self):
        own, annex = self.judgment(), page("ANNEX 1", "", "Extract from the judgment below", "", *(f"{60 + i}. The judge below found the zebra point {i} to be so.\n" for i in range(6)))
        self.assertEqual(pt.paragraphs(own + annex)[-1][0], 48)
        self.assertEqual(pt.paragraphs(own + annex.replace("ANNEX 1", "More of it").replace("Extract", "Something"))[-1][0], 65)  # only a gap in the numbers
        self.doc(own + annex)
        self.assertNotIn("para. 6", self.run_cli("grep", "aaaaa1", "zebra"))

    def test_notices_at_the_end(self):
        for said in ("Ce jugement a fait l'objet d'un pourvoi en cassation.", "Notifíquese, haciéndoles saber que no es firme.", "constate que la condamnation est définitive"):
            self.doc(self.LONG * 5 + "The clerk of the court signs this page here.\n" + said + "\n\f")
            self.assertIn(said, self.run_cli("get", "aaaaa1").split("READ THIS FIRST")[1])
        self.doc(self.LONG * 2 + "The defence spoke of a pourvoi en cassation.\n" + self.LONG * 5)
        self.assertNotIn("READ THIS FIRST", self.run_cli("get", "aaaaa1"))  # not in the middle

    def test_tables_send_the_reader_to_the_image(self):
        self.doc(self.LONG * 3 + "1 Smith | Jones | Brown | Green\n2 White | Black | Grey\n\f")
        self.assertIn("[TABLE of several columns", self.run_cli("page", "aaaaa1", "4"))
        self.assertNotIn("[TABLE", self.run_cli("page", "aaaaa1", "1"))

    def test_page_counts_and_law_reports(self):
        self.doc("".join(f"{90 + p}\n\n{self.LONG}" for p in range(1, 7)), entry=hit(numberOfPages=9))
        out = self.run_cli("get", "aaaaa1")
        self.assertIn("The database says 9 pages; the PDF has 6", out)
        self.assertIn("PAGES FROM A BOOK OR LAW REPORT: PDF page 1 is printed page 91", out)

    def test_reports_are_no_judgments(self):
        self.doc(self.LONG * 3, entry=hit(title="United States v. A - Review and Recommendations"))
        self.assertIn("not the judgment itself", self.run_cli("get", "aaaaa1"))

    def test_a_missing_file_is_remembered_and_a_server_error_not(self):
        self.doc("")
        calls = []
        with mock.patch.object(reader, "fetch", lambda *a: calls.append(a)):
            for _ in range(2):
                with self.assertRaisesRegex(SystemExit, "NO PDF"):
                    self.run_cli("get", "aaaaa1")
        self.assertEqual(len(calls), 1)

        def fails(*a):
            raise SystemExit("HTTP 504 for https://x")
        with mock.patch.object(reader, "fetch", fails), self.assertRaisesRegex(SystemExit, "may well be there"):
            self.site = lambda f, t: answer([hit("bbbbb2")])
            self.run_cli("get", "bbbbb2")

    def test_a_number_that_ends_the_sentence_at_the_foot(self):
        """It looks like the page's own number, which stands at the head here."""
        words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike".split()

        def leaf(p):
            body = [f"The {w} witness of day {p} was heard, and the court believed the {words[(p + k) % 13]} account." for k, w in enumerate(words[:9])]
            return f"{p}\n\n({p}) " + "\n".join(body) + f"\nOn this see the report to the parliament of that year, side\n{300 + p}.\n\f"
        text = "".join(leaf(p) for p in range(1, 20))
        self.doc(text)
        self.assertIn("side\n305.", self.run_cli("para", "aaaaa1", "5"))
        with mock.patch.object(nat.notes, "_ends_text", lambda *a: False):  # so the test does see the fault
            self.assertNotIn("305.", self.run_cli("para", "aaaaa1", "5"))
        self.assertFalse(nat.notes._ends_text(["It was dismissed.", "12"], 1))
        self.assertFalse(nat.notes._ends_text(["", "12"], 1))

    def test_one_partys_paper(self):
        self.doc(self.LONG * 3, entry=hit(judicialDocumentType="arrest_warrant_indictment"))
        self.assertIn("ONE PARTY'S PAPER", self.run_cli("get", "aaaaa1"))

    def test_a_scan_is_not_searched(self):
        self.doc("\f" * 9)
        self.assertIn("SCAN WITHOUT TEXT", self.run_cli("get", "aaaaa1"))
        with self.assertRaisesRegex(SystemExit, "NOT SEARCHED"):
            self.run_cli("grep", "aaaaa1", "witness")

    def test_pages_without_text(self):
        self.doc(self.LONG * 3 + "PURL: https://www.legal-tools.org/doc/aaaaa1/\n\f" + self.LONG)
        self.assertIn("PAGES WITHOUT TEXT: 1 of the 5, namely PDF page 4", self.run_cli("get", "aaaaa1"))

    def test_no_pdf(self):
        self.doc("")
        with mock.patch.object(reader, "fetch", lambda *a: None), self.assertRaisesRegex(SystemExit, "NO PDF"):
            self.run_cli("get", "aaaaa1")

    def test_broken_words(self):
        self.doc(self.LONG * 3 + "against the popu latio n of the town. The population fled.\n\f", ocr=True)
        out = self.run_cli("grep", "aaaaa1", "population")
        self.assertIn("SCANNED PAGES", out)
        self.assertIn("2 occurrences, looking past", out)

    def test_one_letter_words_are_no_broken_words(self):
        bosnian = "Vijeće je u svojoj odluci i u obrazloženju s pravom navelo k tome i to da je on bio u selu. " * 40
        self.assertFalse(nat.broken(bosnian))
        self.assertTrue(nat.broken("The T rial C hambe r fo und t hat th e w itness ha d l ied. " * 60))
        self.doc(bosnian + "\n\f")
        self.assertNotIn("BROKEN WORDS", self.run_cli("get", "aaaaa1"))

    def test_the_date_on_the_first_page(self):
        for text, warned in (("Judgment of 3 February 2011. ", False), ("Dom 3. februar 2011. ", False), ("Presuda, 03.02.2011. ", False), ("Arrêt du 4 mars 2010. ", True),
                             ("Urteil vom 13. Januar 2012. ", True), ("Decreto 7.10.1997. En Madrid, a tres de febrero de dos mil once. ", False), ("No date at all. ", False)):
            self.doc(text + self.LONG * 3)
            self.assertEqual("CHECK THE DATE" in self.run_cli("get", "aaaaa1"), warned, text)

    def test_only_codes(self):
        with self.assertRaisesRegex(SystemExit, "not a document here"):
            self.run_cli("get", "Eichmann v. Israel")

    def test_arabic_is_read_in_its_own_order(self):
        arabic = "".join(chr(0x627 + i % 20) for i in range(300))
        with mock.patch.object(nat, "_in_columns", lambda p: arabic), mock.patch.object(pt, "extract", lambda p: chr(0x202B) + "ok" + chr(0x202C)):
            self.assertEqual(nat.extract(Path("x.pdf")), "ok")
        with mock.patch.object(nat, "_in_columns", lambda p: "plain"):
            self.assertEqual(nat.extract(Path("x.pdf")), "plain")


class SharedPause(unittest.TestCase):
    def test_one_stamp_for_both_skills(self):
        """The site asks for ten seconds between requests, whichever skill makes them."""
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"XDG_CACHE_HOME": d}):
            for name in ("ICL_NATIONAL_CACHE_DIR", "ICL_CACHE_DIR"):
                os.environ.pop(name, None)
            places = set()
            for name in ("icl", "icl-national"):
                with mock.patch.object(reader, "NAME", name):
                    places.add(lt.stamp_file())
            self.assertEqual(len(places), 1)


class Release(unittest.TestCase):
    def test_version(self):
        manifest = json.loads((ROOT / "plugins" / "icl-national" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(nat.VERSION, manifest["version"])
        self.assertTrue(reader.USER_AGENT.startswith(f"icl-national-skill/{nat.VERSION} "))


if __name__ == "__main__":
    unittest.main()
