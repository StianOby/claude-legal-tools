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
        for argv in (("--country", "Germany"), ("word",), ("--case", "Nobody")):
            out = self.run_cli("search", *argv)
            self.assertIn("UNEVEN SELECTION", out)
            self.assertIn("reversed", out)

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

    def test_similar_names_are_not_the_case(self):
        self.site = lambda f, t: answer([hit("aaaaa1", caseName="P. v. Tadić"), hit("bbbbb2", caseName="P. v. Tadin")]) if t.startswith("caseName_en:") else answer()
        out = self.run_cli("search", "--case", "Tadic")
        self.assertIn("[aaaaa1]", out)
        self.assertNotIn("bbbbb2", out)

    def test_a_hidden_name(self):
        out = self.run_cli("search", "--case", "Nobody")
        self.assertIn("NOT IN THE DATABASE UNDER THIS NAME", out)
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

    def test_a_number_alone_on_its_line(self):
        text = "".join(page(f"{3 * p + 1} Der Senat hat das geprüft.", f"{3 * p + 2}", "der Zeuge hat es bestätigt.", f"{3 * p + 3} Dem ist zu folgen.") for p in range(12))
        self.assertEqual(self.numbers(text), list(range(1, 37)))

    def test_a_list_is_told(self):
        text = page("The persons:", *(f"{i}. [person {i}];" for i in range(1, 19))) + page("The court found this to be so, and nothing more.") * 30
        self.assertTrue(nat.few(text))
        self.assertFalse(nat.few("".join(page(*(f"{4 * p + i}. The court found this to be so." for i in range(1, 5))) for p in range(12))))


class Reading(Offline):
    def doc(self, text, ocr=False, entry=None):
        self.site = lambda f, t: answer([entry or hit(**{"phaseOfCases": [{"title": "Trial"}]})])
        for p in (mock.patch.object(reader, "fetch", lambda *a: (Path("x.pdf"), text)), mock.patch.object(pt, "is_ocr", lambda *a: ocr)):
            p.start()
            self.addCleanup(p.stop)

    LONG = "The court heard the witness and found the account to be true in every respect that mattered. " * 12 + "\n\f"

    def test_what_to_know_first(self):
        self.doc(self.LONG * 3, entry=hit(organisation="Germany", languages=[{"name": "English"}], phaseOfCases=[{"title": "Trial"}]))
        out = self.run_cli("get", "aaaaa1")
        for words in ("TRANSLATION", "At first instance", "https://www.legal-tools.org/doc/aaaaa1/"):
            self.assertIn(words, out)
        self.assertNotIn("At first instance", self.run_cli("grep", "aaaaa1", "witness"))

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
        self.assertIn("PAGES WITHOUT TEXT: 4 of 5", self.run_cli("get", "aaaaa1"))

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
                             ("Urteil vom 13. Januar 2012. ", True), ("No date at all. ", False)):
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
