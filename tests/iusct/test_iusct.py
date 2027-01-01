"""Offline tests of the iusct skill. The pages have the markup of iusct.com and
the table that of Cambridge's front matter through poppler 24.02 (seen
2026-12-30), with invented names."""
import io
import os
import re
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

os.environ["IUSCT_CACHE_DIR"] = tempfile.mkdtemp()
SCRIPTS = Path(__file__).resolve().parents[2] / "plugins" / "iusct" / "skills" / "iusct" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ctr  # noqa: E402
import iusct  # noqa: E402
import reader  # noqa: E402
import sources as src  # noqa: E402

UP = "https://iusct.com/wp-content/uploads/2020/09"
# slug: (award number, title, claimant, respondent, document number, file)
DOCS = {
    "final-award-no-117-19-march-1984": ("117-199-3", "Final Award No 117 (19 March 1984)", "Alfa Housing International, Inc.", "Beta Society", "101", "C199-Doc-101.pdf"),
    "dissenting-opinion-no-117-20-march-1984": ("117-199-3", "Dissenting Opinion No 117 (20 March 1984)", "Alfa Housing International, Inc.", "Beta Society", "102", "C199-Doc-102.pdf"),
    "correction-to-award-no-117-9-april-1984": ("117-199-3", "Correction to Award No 117 (9 April 1984)", "Alfa Housing International, Inc.", "Beta Society", "103", "C199-Doc-103.pdf"),
    "decision-no-117-20-october-1993": ("DEC 117-967-2", "Decision No 117 (20 October 1993)", "Person Gamma", "The Islamic Republic of Iran", "90", "C967-Doc-90.pdf"),
    "a3-partial-award-no-601-17-july-2009": ("601-A3/A8/861-FT", "A3 Partial Award No 601 (17 July 2009)", "The Islamic Republic of Iran", "The United States of America", "915", "B61-Doc-915.pdf"),
    "a8-partial-award-no-601-17-july-2009": ("601-A3/A8/861-FT", "A8 Partial Award No 601 (17 July 2009)", "The Islamic Republic of Iran", "The United States of America", "915", "B61-Doc-915.pdf"),
    "final-award-no-57-25-may-1983": ("46-57-2", "Final Award No 57 (25 May 1983)", "Delta Corp.", "Bank Markazi Iran", "71", "C57-Doc-71.pdf"),
    "award-on-agreed-terms-no-262-24-october-1986": ("262-18-1", "Award on Agreed Terms No 262 (24 October 1986)", "Epsilon, Inc.", "Iran", "80", "C18-Doc-80.pdf"),
    "declaration-no-260-27-october-1986": ("260-18-1", "Declaration No 260 (27 October 1986)", "Epsilon, Inc.", "Iran", "81", "C18-Doc-81.pdf"),
}
TABLE = """Cambridge University Press
978-0-521-83302-8 — Iran-U.S. Claims Tribunal Reports
Frontmatter
More Information

                CONSOLIDATED TABLE OF CASES 1
                                                   ALPHABETICAL

            Alfa Housing International, Inc. v. Beta Society, 5, 235
            Zeta Overseas Services, Inc. v. The Air Force of the Islamic Republic of Iran, 1, 483; 7,
              217; 8, 75; 11, 223
            Zeta, see Alfa v. Beta Society
            Delta Corp. v. Bank Markazi Iran, 2, 334
            Epsilon, Inc. v. Iran, 13, 3
            International (EKA), Inc. v. Iran, 3, 176, 192
            Iran–United States, Case A/18, 5, 251
            United States v. Iran, Case No. 86, 3, 77; 25, 327

            1 References are to Volume number and page.
            This is not a case v. anything, 9, 9

                                                     xiv
\f            CONSOLIDATED TABLE OF CASES1
              ARRANGED ACCORDING TO CATEGORY: DECISIONS
            Never Read v. Iran 25, 188
\f"""
OWN36 = "\f                  TABLE OF CASES - VOLUME 36\n                     ALPHABETICAL\n\n          Iran v. United States, A3 and A8, 84\n          United States v. Iran, A28, 5, 283\n\f"


def listing():
    return "".join(f"""<li>
        <a href="https://iusct.com/cases/{u}/">Award number:
            <b> {x[0]} </b> | {x[1]} </a>
        </li><hr>""" for u, x in DOCS.items())


def own_page(u):
    no, title, a, b, doc, file = DOCS[u]
    rows = {"Case number": no.split("-")[1], "Award number": no, "Document number": doc, "Description": title, "Claimant": a, "Respondent": b, "Chamber": "Three", "Arbitrators": "Judge Eta"}
    return ("<div class=\"infobox\">" + "".join(f"<b>{k}:</b> {v}   <hr>" for k, v in rows.items()) + "</div><!-- End of info box -->"
            f'<a class="iusct-pdf-btn" href="{UP}/{file}" download>Download</a><a href="{UP}/{file}" target="_blank">Open</a>')


def results(slugs):
    if not slugs:
        return "<p>Sorry! No result found.</p>"
    return "<h4>Results:</h4>" + "".join(f'<a href="https://iusct.com/cases/{u}/">{DOCS[u][1]}</a>' for u in slugs) + f"<p>{len(slugs)} results</p>"


ASKED = []


def request(url):
    ASKED.append(url)
    u = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(u.query))
    if u.path == "/cases/":
        return (listing() * 1).encode()
    if u.path.startswith("/wp-sitemap"):
        return b"<loc>https://iusct.com/cases/a15-doc-291-t-award-1-february-1984/</loc>"
    if u.path.startswith("/cases/"):
        slug = u.path.split("/")[2]
        return own_page(slug).encode() if slug in DOCS else b"<html>nothing known</html>"
    if u.path.startswith("/main-search"):
        want = {k: v.lower() for k, v in q.items() if v and k != "do_search"}
        at = {"claimant": 2, "respondent": 3, "documentnumber": 4}
        return results([s for s, x in DOCS.items() if all(v in (x[at[k]] if k in at else x[0]).lower() for k, v in want.items())]).encode()
    if q.get("s"):
        if q["s"] == "nowhere":
            return b"<div class='search-container'></div>"
        return (f"<div class='search-container'></div><h2>1 Results</h2><div class='category-list-block'><span class='category-title'><a href=\"{UP}/C199-Doc-101.pdf\">"
                "<sup>[PDF]</sup> C199 Doc 101</a></span></div>").encode()
    raise AssertionError(url)


TEXT = "IRAN-UNITED STATES CLAIMS TRIBUNAL\nAWARD NO. 117-199-3\nALFA HOUSING INTERNATIONAL, INC., Claimant,\n" + "and words of the first page here " * 20 + "".join(
    f"\n{n}. The Tribunal finds in paragraph {n} that the effective control of the company was taken.\n" for n in range(1, 13)) + "\f"


class Offline(unittest.TestCase):
    def setUp(self):
        for f in (reader.cache_dir()).rglob("*"):
            if f.is_file():
                f.unlink()
        src._docs.clear()
        ASKED.clear()
        front = lambda isbn: ((TABLE if isbn == ctr.CONSOLIDATED[1] else OWN36 if isbn == ctr.OWN[36] else ""), "x")  # noqa: E731
        pdf = reader.cache_dir() / "x.pdf"
        real = src._read_list
        rows = src.rows
        for p in (mock.patch.object(reader, "request", request), mock.patch.object(ctr, "front", front), mock.patch.object(iusct.pt, "is_ocr", lambda p, t: False),
                  mock.patch.object(reader, "fetch", lambda name, url: (pdf, TEXT)),
                  # the lists here are short: fill them to the length that the scripts demand
                  mock.patch.object(src, "rows", lambda m: rows(m) + [[f"filler-{i}", "-", f"Filler {i}"] for i in range(1000)] if real else []),
                  mock.patch.object(ctr, "entries", lambda t, e=ctr.entries: e(t) + ([(f"Filler{i} v. Iran", [(20, 999)]) for i in range(600)] if t is TABLE else []))):
            p.start()
            self.addCleanup(p.stop)

    def run_(self, *argv):
        out = io.StringIO()
        real, sys.stdout = sys.stdout, out
        out.reconfigure = lambda **k: None
        try:
            iusct.main(list(argv))
        except SystemExit as e:
            out.write(f"\n{e}")
        finally:
            sys.stdout = real
        return out.getvalue()

    # --- the list

    def test_numbers_as_the_site_writes_them(self):
        for number, title, want in (
                ("429-370-1", "Final Award No 429 (28 July 1989)", ("AWD", 429, ["370"], "main", "1989-07-28")),
                ("ITL32-24-1", "Interlocutory Award No ITL32 (19 December 1983)", ("ITL", 32, ["24"], "main", "1983-12-19")),
                ("ITM/ITL 52-382-3", "Interim and Interlocutory Award No 52 (21 June 1985)", ("ITL", 52, ["382"], "main", "1985-06-21")),
                ("DEC.32-A18-FT", "A18 Decision No 32 (6 April 84)", ("DEC", 32, ["A18"], "main", "1984-04-06")),
                ("D·E·C·9-12-1", "Decision No 9 (1 May 1983)", ("DEC", 9, ["12"], "main", "1983-05-01")),
                ("135-33··1", "Final Award No 135 (22 June 1984)", ("AWD", 135, ["33"], "main", "1984-06-22")),
                ("247-B-59/B-69-l", "B59 Award (15-Aug-1986)", ("AWD", 247, ["B59", "B69"], "main", "1986-08-15")),
                ("DEC 135-A3/AI4/861-FT", "A3 Decision No 135 (1 July 2011)", ("DEC", 135, ["A3", "A14", "B61"], "main", "2011-07-01")),
                ("604", "A15 (II:A)/ A26 (IV)/ B43 Separate Opinion No 604 (10 March 2020)", ("", 604, ["A15", "A26", "B43"], "opinion", "2020-03-10")),
                ("-", "B22 doc 122-T-Award on Agreed Terms-Chamber One (1 July 1988)", ("", 0, ["B22"], "main", "1988-07-01")),
                ("217-99-2", "Correction to Dissenting Opinion No 217 (5 November1986)", ("AWD", 217, ["99"], "correction", "1986-11-05"))):
            d = src.parsed("x", number, title)
            self.assertEqual((d.series, d.no, d.cases, d.role, d.date), want, number)

    def test_a_short_list_is_not_an_answer(self):
        with mock.patch.object(src, "rows", lambda m: [["a", "1-2-3", "Award No 1"]]):
            self.assertIn("COULD NOT CHECK", self.run_("get", "117-199-3"))

    def test_the_sitemap_adds_what_the_list_lacks(self):
        d = src.by_slug("a15-doc-291-t-award-1-february-1984")
        self.assertEqual((d.no, d.cases, d.date), (0, ["A15"], "1984-02-01"))

    # --- finding

    def test_a_full_number_is_the_award_and_not_the_decision(self):
        out = self.run_("get", "117-199-3")
        self.assertIn("id final-award-no-117-19-march-1984", out)
        self.assertIn("CORRECTION, 1984-04-09", out)
        self.assertIn("Dissenting Opinion, id dissenting-opinion-no-117", out)
        self.assertIn("5 Iran-U.S. C.T.R. 235", out)
        self.assertIn("id decision-no-117", self.run_("get", "DEC 117-967-2"))

    def test_a_bare_number_gives_a_list(self):
        out = self.run_("get", "117")
        self.assertIn("2 documents fit", out)
        self.assertIn("id decision-no-117-20-october-1993", out)
        self.assertNotIn("documents fit", self.run_("get", "Award No. 117"))
        self.assertIn("id decision-no-117", self.run_("get", "Decision No. 117"))

    def test_joint_cases_are_one_award(self):
        out = self.run_("get", "601")
        self.assertIn("Cases decided together: A3, A8, B61", out)
        self.assertIn("in the list 2 times", self.run_("search", "--since", "2009"))

    def test_title_against_number(self):
        for target in ("Award No. 57", "46-57-2"):
            self.assertIn("THE SITE DISAGREES WITH ITSELF", self.run_("get", target))

    def test_not_found_is_not_there_is_none(self):
        self.assertIn("does not show that there is none", self.run_("get", "999-1-1"))
        self.assertIn("no party with 'Nobody'", self.run_("case", "Nobody"))

    def test_case(self):
        out = self.run_("case", "Case 199")
        self.assertIn("3 documents", out)
        self.assertNotIn("decision-no-117", out)
        self.assertIn("Alfa Housing International, Inc. v. Beta Society: 5 Iran-U.S. C.T.R. 235", out)

    def test_whose_correction(self):
        """The site calls some a "Notification of Correction" only: its data tell that it is an opinion's."""
        award, dissent, note = (src.by_slug(s) for s in ("final-award-no-117-19-march-1984", "dissenting-opinion-no-117-20-march-1984", "correction-to-award-no-117-9-april-1984"))
        data = {award.slug: {"arbitrators": "Ann Eta, Bo Theta, Cy Iota"}, dissent.slug: {"arbitrators": "Cy Iota"}, note.slug: {}}
        note.kind = "Notification of Correction"
        with mock.patch.object(src, "data", lambda d: data[d.slug]):
            for who, by_award, by_dissent in (("Cy Iota", [True], [True]), ("Cy lota", [True], [True]), ("Bo Theta", [True], []), ("Ann Eta, Bo Theta, Cy Iota", [False], [])):
                data[note.slug] = {"arbitrators": who}
                self.assertEqual([o for *_, o in iusct.corrections(award, data[award.slug])], by_award, who)
                self.assertEqual([o for *_, o in iusct.corrections(dissent, data[dissent.slug])], by_dissent, who)

    def test_a_case_number_with_a_slash(self):
        self.assertEqual(src.cases_in("85-B/1-FT")[1:], ["B1"])
        self.assertEqual(src.cases_in("A3/A8/B61"), ["A3", "A8", "B61"])
        self.assertEqual(src.by_slug("a3-partial-award-no-601-17-july-2009").number, "601-A3/A8/B61-FT")

    def test_an_award_number_that_is_also_a_decisions(self):
        with mock.patch.object(src, "docs", lambda: [src.parsed("x1", "43-1-1", "Final Award No 43 (1 May 1983)"), src.parsed("x2", "ITL 43-2-1", "Interlocutory Award No 43 (1 May 1984)"),
                                                     src.parsed("x3", "DEC 43-3-1", "Decision No 43 (1 May 1986)")]):
            out = self.run_("get", "Award No. 43")
        self.assertIn("2 documents fit", out)
        self.assertIn("also a decision with this number, counted apart: id x3", out)

    # --- the Reports

    def test_the_table(self):
        got = dict(ctr.reports())
        self.assertEqual(got["Zeta Overseas Services, Inc. v. The Air Force of the Islamic Republic of Iran"], [(1, 483), (7, 217), (8, 75), (11, 223)])
        self.assertEqual(got["International (EKA), Inc. v. Iran"], [(3, 176), (3, 192)])
        self.assertEqual(got["United States v. Iran, Case No. 86"], [(3, 77), (25, 327)])
        self.assertEqual(got["Iran–United States, Case A/18"], [(5, 251)])
        self.assertEqual(got["United States v. Iran, A28"], [(36, 5), (36, 283)])
        self.assertFalse([n for n in got if "Never" in n or "anything" in n or "see" in n])

    def test_names_turned_round(self):
        self.assertEqual(ctr.searches("International (EKA), Inc. v. Iran")[0], ("claimant", "EKA International"))
        self.assertEqual(ctr.searches("Person, Some Name v. Iran"), [("claimant", "Person")])
        self.assertEqual(ctr.searches("United States v. Iran, Claims of less than US $250,000"), [])
        self.assertEqual(ctr.own_numbers("Iran v. United States, Cases B-59 and B-69"), ["B59", "B69"])
        self.assertEqual(ctr.own_numbers("Iran v. United States, A15 (II:A), A26 (IV) and B43"), ["A15", "A26", "B43"])

    def test_citation_to_award(self):
        out = self.run_("ctr", "5 Iran-U.S. C.T.R. 235")
        self.assertIn("PROBABLE MATCH", out)
        self.assertIn("No. 117-199-3; id final-award", out)
        for form in ("5 Iran-US CTR 235", "5 IRAN-U.S. C.T.R. at 235", "5 Iran–U.S. Cl. Trib. Rep. 235", "5, 235"):
            self.assertIn("PROBABLE MATCH", self.run_("ctr", form), form)

    def test_a_page_inside_a_decision(self):
        out = self.run_("ctr", "5 Iran-U.S. C.T.R. 240")
        self.assertIn("begins on p. 235", out)
        self.assertIn("the next on p. 251", out)
        self.assertIn("POSSIBLE MATCH", out)
        self.assertNotIn("PROBABLE MATCH", out)

    def test_a_page_can_lie_in_an_opinion_filed_later(self):
        docs = src.docs()
        dissent = src.by_slug("dissenting-opinion-no-117-20-march-1984")
        dissent.date = "1984-09-10"
        with mock.patch.object(src, "docs", lambda: docs):
            out = self.run_("ctr", "5 Iran-U.S. C.T.R. 240")
            self.assertRegex(out, r"(?s)Dated outside the volume's period.*id dissenting-opinion-no-117")
            self.assertIn("THE PAGE CAN BELONG TO AN OPINION", out)
            out = self.run_("ctr", "5 Iran-U.S. C.T.R. 235")
            self.assertIn("id dissenting-opinion-no-117", out)
            self.assertNotIn("THE PAGE CAN BELONG", out)

    def test_an_award_that_the_site_lacks(self):
        out = self.run_("ctr", "13 Iran-U.S. C.T.R. 3")
        self.assertIn("MISSING FROM THE LIST", out)
        self.assertIn("No. 260-18-1", out)
        self.assertNotIn("PROBABLE MATCH", out)

    def test_a_party_that_the_site_writes_in_two_ways(self):
        """The award's claimant has another comma than its opinion's, so the search by name misses it."""
        odd = dict(DOCS)
        slug = "final-award-no-117-19-march-1984"
        odd[slug] = (*DOCS[slug][:2], "Alfa, Housing International", *DOCS[slug][3:])
        with mock.patch.dict(DOCS, odd):
            out = self.run_("ctr", "5 Iran-U.S. C.T.R. 235")
        self.assertIn("PROBABLE MATCH", out)
        self.assertIn("id final-award-no-117", out)
        self.assertNotIn("MISSING FROM THE LIST", out)

    def test_nothing_ends_with_a_bare_colon(self):
        with mock.patch.object(ctr, "documents", lambda name: ([src.by_slug("dissenting-opinion-no-117-20-march-1984")], "x")):
            self.assertRegex(self.run_("ctr", "2 Iran-U.S. C.T.R. 334"), r"(?s)none dated in the volume's period:\n.*id dissenting-opinion-no-117")

    def test_volume_without_a_table(self):
        out = self.run_("ctr", "38 Iran-U.S. C.T.R. 77")
        self.assertIn("NOT MATCHED", out)
        self.assertIn("601-A3", out)

    def test_volumes_follow_each_other(self):
        for v in range(1, 41):
            lo, hi = ctr.window(v)
            self.assertLess(lo, hi, v)

    # --- search and reading

    def test_text_search_finds_the_document(self):
        out = self.run_("search", "effective", "control", "--check", "1")
        self.assertIn("id final-award-no-117-19-march-1984", out)
        self.assertRegex(out, r"CHECKED: 12 occurrences")
        self.assertIn("0 documents", self.run_("search", "nowhere"))
        self.assertIn("DOES NOT SEARCH FOR EXACT PHRASES", self.run_("search", "effective control"))

    def test_phrase(self):
        out = self.run_("search", "control", "taken", "--phrase", "effective control")
        self.assertIn("12 occurrences of 'effective control'", out)
        self.assertIn("WHOSE WORDS?", out)
        self.assertIn("WHOSE WORDS?", self.run_("grep", "117-199-3", "effective control"))
        self.assertNotIn("WHOSE WORDS?", self.run_("grep", "117-199-3", "no such words"))
        self.assertIn("2 documents fit", self.run_("grep", "117", "effective control"))
        fetched = []
        with mock.patch.object(reader, "fetch", lambda *a: fetched.append(a)):
            self.assertIn("NOTHING DOWNLOADED", self.run_("search", "one two three four five six seven", "--check", "3"))
        self.assertFalse(fetched)

    # --- where a phrase stands

    def read(self, text, *argv):
        with mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), TEXT.split("\n1. ")[0] + text + "\f")):
            return self.run_(*argv)

    def test_a_footnote_mark_on_a_line_of_its_own(self):
        text = "".join(f"\n{n}. The Tribunal holds own{n} in this matter.\n" for n in range(1, 6)) + "\n6. Limits are found in customary international\n13\nlaw. However, this ends.\n"
        out = self.read(text, "grep", "117-199-3", "customary international law")
        self.assertIn("1 occurrence of", out)
        self.assertIn("para. 6", out)

    def test_every_occurrence_from_the_start_of_its_sentence(self):
        text = ("".join(f"\n{n}. The Tribunal holds own{n} in this matter.\n" for n in range(1, 6)) + "\n6. She alleges, as the Claimant in Award No. 5 did, that this instruction of the Respondent "
                "to leave the country at once and without any delay was wrongful, since it was contrary to customary law. " + "Other words follow here. " * 20 + "The policy could violate customary law.\n")
        out = self.read(text, "grep", "117-199-3", "customary law")
        self.assertIn("2 occurrences of 'customary law', in 2 places", out)
        self.assertIn("...She alleges, as the Claimant", out)
        self.assertIn("...The policy could violate", out)

    def test_a_hit_in_a_footnote(self):
        text = "".join(f"\n{n}. The Tribunal holds own{n} in this matter.{'[fn 7]' if n == 4 else ''}\n" for n in range(1, 7)) + "\n[fn 7] See the Alfa award, 218 at 243.\n"
        out = self.read(text, "grep", "117-199-3", "218 at 243")
        self.assertIn("fn 7, to para. 4, PDF page 1", out)
        self.assertIn("...[fn 7] See the Alfa award", out)

    def test_check_says_what_it_leaves_out(self):
        self.assertIn('[9 more, not shown: grep final-award-no-117-19-march-1984 "effective control"]', self.run_("search", "effective", "control", "--check", "1"))

    def test_a_file_that_the_site_links_to_nothing(self):
        with mock.patch.object(src, "doc_of", lambda url: None):
            out = self.read("\nSEPARATE OPINION OF\n\nJUDGE ANN ETA\n\n1. I disagree with the Tribunal.\n", "para", f"{UP}/C443-Doc-7.pdf", "1")
            self.assertIn("PROBABLY A MEMBER'S OWN TEXT, not the Tribunal's words: \"SEPARATE OPINION OF JUDGE ANN ETA\"", out)
            self.assertNotIn("OWN TEXT", self.run_("para", f"{UP}/C443-Doc-7.pdf", "1"))

    def test_two_commands_at_once(self):
        """Nothing of the log is lost, and the pause holds between processes."""
        import subprocess
        import time
        (reader.cache_dir() / "lists").mkdir(parents=True, exist_ok=True)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import iusct, reader, time; iusct._request = lambda u: print(time.time())\n"
                "reader.request('x')\nfor _ in range(15): reader.brake('downloads.log', 1, 'x')")
        runs = [subprocess.Popen([sys.executable, "-c", code, str(SCRIPTS)], stdout=subprocess.PIPE, text=True) for _ in range(3)]
        at = sorted(float(r.communicate()[0]) for r in runs)
        self.assertEqual(len((reader.cache_dir() / "downloads.log").read_text().split()), 45)
        self.assertGreater(min(b - a for a, b in zip(at, at[1:])), 0.8)
        lock = reader.cache_dir() / "lock"  # left by a stopped process: waited for, then passed
        lock.touch()
        with mock.patch.object(iusct.time, "time", iter(range(0, 10 ** 6, 6)).__next__), iusct.alone():
            pass
        self.assertFalse(lock.exists())

    def test_the_user_can_lift_the_limit(self):
        import time
        log = reader.cache_dir() / "downloads.log"
        with mock.patch.object(reader, "fetch", lambda name, url: reader.brake("downloads.log", reader.MAX_DOCS, "documents downloaded") or (Path("x.pdf"), TEXT)):
            for n, stops in ((99, False), (100, True)):
                log.write_text("\n".join([str(int(time.time()))] * n))
                self.assertEqual("rerun with --bulk" in self.run_("get", "117-199-3"), stops, n)
            self.assertNotIn("STOPPED", self.run_("get", "117-199-3", "--bulk"))
            self.assertIn("STOPPED", self.run_("para", "117-199-3", "7"))  # only the run it was given to
            self.assertIn("in paragraph 7 that", self.run_("para", "117-199-3", "7", "--bulk"))

    def test_the_limit_leaves_the_other_hits_standing(self):
        files = [f"{UP}/C199-Doc-101.pdf", f"{UP.replace('2020', '1984')}/C199-Doc-101.pdf", f"{UP}/C967-Doc-90.pdf", f"{UP}/C443-Doc-7.pdf"]

        def stop(*a):
            raise SystemExit("STOPPED: 40 documents")
        with mock.patch.object(src, "words", lambda q, page=1: (4, files)), mock.patch.object(reader, "fetch", stop):
            out = self.run_("search", "effective control", "--check", "4")
        self.assertIn("another copy of the file of final-award-no-117", out)
        self.assertIn("id decision-no-117", out)
        self.assertIn("by the file's name case 443, document 7", out)
        self.assertEqual(out.count("NOT CHECKED"), 3)
        self.assertTrue(out.rstrip().endswith("STOPPED: 40 documents"))

    def test_an_unknown_answer_is_not_no_hits(self):
        with mock.patch.object(reader, "request", lambda u: b"<html>Log in</html>" if "?s=" in u or "main-search" in u else request(u)):
            self.assertIn("COULD NOT CHECK", self.run_("search", "word"))
            self.assertIn("COULD NOT CHECK", self.run_("search", "--party", "Alfa"))

    def test_data_search(self):
        out = self.run_("search", "--party", "Alfa", "--type", "opinion")
        self.assertIn("1 documents", out)

    def test_words_and_data_together(self):
        """The site's hits are gone through, page by page; what was not reached is said."""
        award, dissent, unknown = f"{UP}/C199-Doc-101.pdf", f"{UP}/C199-Doc-102.pdf", f"{UP}/C443-Doc-7.pdf"
        pages = {1: [award, dissent], 2: [unknown], 3: [dissent]}
        with mock.patch.object(src, "words", lambda q, page=1: (25, pages[page])):
            out = self.run_("search", "word", "--type", "opinion")
            self.assertIn("Of hits 1-25, 2 fit (opinion); 1 more belong to no document in the list", out)
            self.assertIn("id dissenting-opinion-no-117", out)
            self.assertNotIn("id final-award-no-117", out)
            with mock.patch.object(iusct.time, "time", iter(range(0, 10 ** 6, 50)).__next__):
                self.assertIn("[15 more not gone through: --page 2]", self.run_("search", "word", "--party", "Alfa"))

    def test_reading(self):
        out = self.run_("para", "117-199-3", "7")
        self.assertIn("in paragraph 7 that", out)
        self.assertNotIn("in paragraph 8 that", out)
        self.assertIn("A MEMBER'S OWN TEXT", self.run_("get", "dissenting-opinion-no-117-20-march-1984"))
        self.assertIn("records the parties' settlement", self.run_("get", "262-18-1"))

    def test_paragraphs_numbered_by_chapter(self):
        text = "\f".join("".join(f"\n{c}.{n}. The Tribunal finds point{n} of chapter{c}.\n\n1. A list item.\n" for n in range(1, 131)) for c in (4, 5, 6)) + "\f"
        text = "IRAN-UNITED STATES CLAIMS TRIBUNAL AWARD NO. 117 Alfa\n1.1. Opening words.\n2.1. More.\n3.1. Yet more.\n" + text
        with mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), text)):
            self.assertIn("1.1 to 6.130", self.run_("get", "117-199-3"))
            out = self.run_("para", "117-199-3", "5.125-5.126")
            self.assertIn("point125 of chapter5", out)
            self.assertIn("point126 of chapter5", out)
            self.assertNotIn("point127 of chapter5", out)
            self.assertIn("para. 5.125", self.run_("grep", "117-199-3", "point125", "of", "chapter5"))

    def test_a_quoted_list_is_not_the_awards_own(self):
        own = lambda a, b: "".join(f"\n{n}. The Tribunal holds own{n} in this matter.\n" for n in range(a, b))  # noqa: E731
        quoted = '\nas follows:\n\n"1. The expert shall look.\n\n2. The expert shall listed2.\n\n3. The expert shall listed3.\n\n4. The expert shall end." 6\n'
        text = TEXT.split("\n1. ")[0] + own(1, 5) + quoted + own(5, 21) + "\f"
        with mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), text)):
            out = self.run_("para", "117-199-3", "2-3")
        self.assertIn("own2", out)
        self.assertNotIn("listed2", out)
        self.assertNotIn("UNCERTAIN", out)

    def test_the_wrong_file(self):
        with mock.patch.object(reader, "fetch", lambda n, u: (Path("x.pdf"), "Quite another matter altogether, about something else. " * 40 + "\f")):
            self.assertIn("CHECK THE DOCUMENT", self.run_("get", "117-199-3"))
        self.assertNotIn("CHECK THE DOCUMENT", self.run_("get", "117-199-3"))

    def test_another_chamber(self):
        out = self.run_("get", "117-199-2")
        self.assertIn("ANOTHER CHAMBER", out)
        self.assertIn("117-199-3", out)
        for right in ("117-199-3", "Award No. 117-199-3", "117", "117-199", "601-A3-FT", "DEC 117-967-2"):
            self.assertNotIn("ANOTHER CHAMBER", self.run_("get", right), right)

    def test_words_after_the_number(self):
        self.assertIn("NOT READ: 'correction'", self.run_("get", "117-199-3 correction"))
        self.assertNotIn("NOT READ", self.run_("get", "601-A3/A8-FT"))
        self.assertIn("`get` and `case` give it", self.run_("get", "117-199-3 correction"))
        self.assertIn("has no correction with this number", self.run_("get", "46-57-2 correction"))
        self.assertIn("has no opinion with this number", self.run_("get", "46-57-2 dissent"))

    def test_a_correction_dated_before_its_award(self):
        docs = src.docs()
        note = src.by_slug("correction-to-award-no-117-9-april-1984")
        self.assertEqual(iusct.too_early(note), "")
        note.date = "1983-04-09"
        with mock.patch.object(src, "docs", lambda: docs):
            for argv in (("get", "117-199-3"), ("case", "Case 199"), ("ctr", "5 Iran-U.S. C.T.R. 235")):
                self.assertIn("CHECK THE DATE: 1983-04-09", self.run_(*argv), argv)

    def test_a_shorter_name_is_another_case(self):
        refs = [("Alfa Corp. v. Iran", [(10, 121)]), ("Alfa International Corp. v. Iran", [(10, 157)])]
        d = mock.Mock(date="1986-03-19", role="main", cases=["135"])
        for claimant, first, left_out in (("Alfa International Corp.", "C.T.R. 157.", True), ("Alfa Corp.", "C.T.R. 121.", False)):
            with mock.patch.object(ctr, "reports", lambda: refs), mock.patch.object(ctr, "window", lambda v: ("1986-01-01", "1986-04-22")), mock.patch("builtins.print") as p:
                iusct.place(d, {"claimant": claimant, "respondent": "Iran"})
            said = [c.args[0] for c in p.call_args_list]
            self.assertTrue(said[0].endswith(first), said)
            self.assertEqual(any("Left out: 10 Iran-U.S. C.T.R. 121" in s for s in said), left_out)

    def test_grep_without_hits_points_to_the_opinions(self):
        self.assertIn("The opinions were not searched", self.run_("grep", "117-199-3", "nosuchword"))

    def test_a_longer_name_on_another_page(self):
        refs = [("Alfa Corp. v. Iran", [(10, 121)]), ("Alfa International Corp. v. Iran", [(10, 157)])]
        docs = [mock.Mock(number="218-135-2"), mock.Mock(number="217-99-2")]
        data = {"218-135-2": {"claimant": "Alfa International Corp."}, "217-99-2": {"claimant": "Alfa Corp."}}
        with mock.patch.object(iusct.ctr, "reports", lambda: refs), mock.patch.object(src, "data", lambda d: data[d.number]), mock.patch("builtins.print") as p:
            iusct.separate(["Alfa Corp. v. Iran"], 10, 121, docs)
        said = [c.args[0] for c in p.call_args_list]
        self.assertEqual(len(said), 1)
        self.assertIn("218-135-2", said[0])

    def test_version(self):
        import json
        manifest = json.loads((SCRIPTS.parents[2] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], iusct.VERSION)


if __name__ == "__main__":
    unittest.main()
