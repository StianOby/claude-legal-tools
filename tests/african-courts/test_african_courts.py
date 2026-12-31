"""Offline tests of the african-courts skill. The records have the form that the
two databases give (seen 2026-12-30), with invented names and texts."""
import gzip
import io
import json
import os
import re
import sys
import tempfile
import tokenize
import unittest
import urllib.parse
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

os.environ["AFRICAN_COURTS_CACHE_DIR"] = tempfile.mkdtemp()
SCRIPTS = Path(__file__).resolve().parents[2] / "plugins" / "african-courts" / "skills" / "african-courts" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import african_courts as ac  # noqa: E402
import comesa  # noqa: E402
import eacj  # noqa: E402
import reader  # noqa: E402
import sources as src  # noqa: E402


def legal(no, who, state):
    return {"case_number": no, "applicant": {"en_designation": who, "email": "a@example.invalid"}, "defendants": [{"en_title": state}]}


def decision(i, day, kind, legals, opinions=(), langs=("en", "fr")):
    return {"id": i, "decision_date": f"{day} 10:00:00", "decision_type": {"en_designation": kind}, "legals": legals, "opinions": list(opinions), "erratums": [],
            **{f"{x}_decision_file": {"path": f"https://ajudata.african-court.org/f/{i}{x}.pdf"} for x in langs}}


A, B = legal("007/2015", "Person Aaa and Others", "United Republic of Tanzania"), legal("014/2026", "Person Bbb", "Republic of Mali")
OPINION = {"id": 9, "opinion_date": "2019-11-28", "opinion_type": {"en_title": "Separate Opinion"}, "judges": [{"name": "Judge Zeta"}],
           "en_opinion_file": {"path": "https://ajudata.african-court.org/f/o9.pdf"}}
DECISIONS = [decision(1, "2019-11-28", "Judgments (Merits and reparations)", [A], [OPINION]), decision(2, "2016-03-18", "Rulings (Provisional measures)", [A]),
             decision(3, "2026-12-08", "Judgments (Merits)", [B]), decision(4, "2022-06-23", "Judgments (Merits)", [legal("001/2013", "Person Ccc", "Republic of Malawi")])]
CASES = [{"id": 1, "case_status": {"en_title": "Finalized"}, "status": {"en_designation_status": "Implemented"}, "reception_date": "2015-03-26", "thematics": [{"en_thematic": "Fair trial"}],
          "articles": [{"article": 7, "traity": {"en_short_code": "African Charter"}, "pivot": {"violation_status": "Found violation"}}], **A}]
ADVISORY = """<table id="advisory"><tr><th>#</th></tr><tr><td>1</td><td> Advisory Opinion No 001/2013, On something </td><td data-order="2013-03-14">x</td>
<td data-order="2017-05-26">x</td><td>Finalized</td><td><a href="https://ajudata.african-court.org/details-advisory/0012013">D</a></td></tr></table>"""
DETAILS = """<table id="advisory-details"><tr><th>#</th></tr><tr><td>1</td><td>Executive Summary <span class="b">14 Mar 2013</span></td><td><a href="#" class="disabled"> EN </a></td></tr>
<tr><td>2</td><td> Advisory opinion <span class="b">26 May 2017</span></td><td><a href="https://ajudata.african-court.org/f/a.pdf" class="b"> <i></i> EN </a> <a href="#"> FR </a></td></tr>
<tr><td></td><td>Separate Opinion by Justice Eta</td><td><a href="https://ajudata.african-court.org/f/b.pdf" class="b"> FR </a></td></tr></table>"""


def record(i, title, day, kind="Judgement", text=(), files=(("eng", "x.pdf"),), **more):
    import datetime
    seconds = int((datetime.date.fromisoformat(day) - datetime.date(1970, 1, 1)).total_seconds()) if day else None
    label = lambda xs: [{"label": x} for x in xs]  # noqa: E731
    return {"sharedId": i, "title": title, "documents": [{"language": a, "originalname": b, "filename": f"{i}-{b}", "totalPages": 3} for a, b in files],
            "snippets": {"fullText": [{"page": 4, "text": f"about <b>{x}</b> &amp; more"} for x in text]},
            "metadata": {"type_of_document": label([kind]), "year_decided": [{"value": seconds}], **{k: label(v) for k, v in more.items()}}}


IH_AFRICAN = [record("a1", "007/2015 – Aaa & Ors v. Tanzania", "2019-11-28", text=["penalty"]), record("a2", "7/15 Aaa v Tanzania", "2019-11-28", text=["penalty"]),
              record("a3", "007/2015 – Aaa & Ors v. Tanzania (Separate Opinion by Judge Zeta)", "2019-11-28", "Separate Opinion", text=["penalty"])]
IH_ECOWAS = [record("e1abcdefghij", "ECW/CCJ/JUD/06/08 Ddd v. Niger", "2008-10-27", text=["penalty"], country=["Niger"], african_charter_rights_violated=["ACHPR 5: Torture"]),
             record("e2abcdefghij", "ECW/CCJ:JUD/57/23 - Eee v. Nigeria", "2023-12-15", files=(("other", "ARRET-Eee-c.-Nigeria.pdf"),), country=["Nigeria"],
                    african_charter_rights_violated=[" ACHPR 15: Work"])]

EA = [["reference-no-1-of-2019-person-kappa-v-the-attorney-general-of-uganda", "REFERENCE NO. 1 OF 2019 PERSON KAPPA v. THE ATTORNEY GENERAL OF UGANDA", ""],
      ["kappa-v-ag-uganda", "PERSON KAPPA V. THE ATTORNEY GENERAL OF UGANDA", "27th, November 2024"], ["lambda-v-sg", "LAMBDA &#038; OTHERS v. THE SECRETARY GENERAL", "3rd, March 2020"]]
EA_PAGE = """<div class="entry-content"><table><tr><td>Case Number </td><td>{no}</td></tr><tr><td>Summary</td><td><p>About the rule of law.</p></td></tr>
<tr><td>Respondent</td><td>The Attorney General</td></tr><tr><td>Treaty Article</td><td><a href="x">Article 6</a></td></tr></table>
<h4>First Instance Judgment</h4><table><tr><td>Verdict</td><td>The reference succeeds.</td></tr><tr><td>PDF document</td><td><a href="https://www.eacj.org/a.pdf">x</a></td></tr>
<tr><td>Date delivered</td><td>November 27, 2024</td></tr></table>
<h4>Appeal Judgment</h4><table><tr><td>Verdict</td><td></td></tr><tr><td>PDF document</td><td></td></tr></table></div><!-- .entry-content -->""" + " " * 2000


COMESA_PAGE = """<table><tr class="row-1"><th>Case</th></tr><tr class="row-2"><td><a href="https://comesacourt.org/c.pdf">Judgment \u2013 Person Mu &amp; Co Vs the Republic of X</a></td>
<td>Ref. No. 1 of 2012</td><td>---</td><td>2012</td></tr>
<tr class="row-3"><td><a href="https://comesacourt.org/d.pdf">Ruling - Agiliss vs The Republic of Zedland</a></td><td>Reference No. 1 of 2019</td><td>-</td><td>2022</td></tr>
<tr class="row-4"><td><a href="https://comesacourt.org/e.pdf">Ruling - Agillis vs The Republic of Zedland</a></td><td>Appeal No. 1 of 2021</td><td>-</td><td>2021</td></tr>
<tr class="row-5"><td><a href="https://comesacourt.org/e-1.pdf">Ruling - Agillis vs The Republic of Zedland</a></td><td>Appeal No. 1 of 2021</td><td>-</td><td>2021</td></tr></table>"""


def ea_list(rows, page):
    cells = "".join(f'<tr> <td>{i}</td> <td width=80%> <a href="https://www.eacj.org/?cases={c}">{t} </a> </td> <td width=20%> {d} </td> </tr>' for i, (c, t, d) in enumerate(rows, 1))
    return f'<div class="facetwp-template" data-name="allcases"><table><tr><th></th></tr>{cells if page == 1 else ""}</table></div><script>{{"pager":{{"total_rows":{len(rows)}}}}}</script>'


TEXT = """AFRICAN COURT ON HUMAN AND PEOPLES' RIGHTS
THE MATTER OF PERSON AAA AND OTHERS V. UNITED REPUBLIC OF TANZANIA
APPLICATION No. 007/2015
JUDGMENT
A long enough first page with more than forty words so that the names on it can be compared with those that the list of the Court gives for the case and for
the parties in it, which is what the check does before anything else is shown.
\f1. The Application was filed in the year 2015 by the Applicants.
VII. MERITS
A. Alleged violation of the right to a fair trial
2. The Applicants submit that they had no counsel at all.
3. The Respondent State disputes this in every respect.
***
4. The Court notes that the Charter provides for counsel.
5. The Court therefore finds a violation of the Charter.
B. Alleged violation of the right to life
6. The Applicants allege that the sentence was mandatory.
***
7. The Court recalls its case-law on the mandatory sentence.
8. The Applicants also claim costs of the proceedings here.
9. The Court will deal with the costs below in this judgment.
10. The Court has examined all of the other prayers in this case.
\f11. The Court adds nothing on the other points raised here.
12. For these reasons, THE COURT, unanimously, i. Declares that it has jurisdiction.
Done at Arusha, this Twenty-Eighth Day of November, in English and French, the French text being authoritative.
\f"""


class Site(unittest.TestCase):
    """Answers in place of the sites."""

    def setUp(self):
        self.asked, self.pdf = [], TEXT
        self.languages = []
        for x in (mock.patch.object(reader, "request", self.answer), mock.patch.object(reader, "fetch", self.fetch), mock.patch.object(ac.pt, "is_ocr", lambda *a: False)):
            x.start()
            self.addCleanup(x.stop)
        for f in (reader.cache_dir() / "lists").glob("*"):
            f.unlink()

    def fetch(self, name, url):
        self.asked.append(url)
        return reader.cache_dir() / f"{name}.pdf", self.pdf

    def answer(self, url):
        self.asked.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.netloc == "comesacourt.org":
            return COMESA_PAGE.encode()
        if u.netloc == "www.eacj.org":
            if "cases" in q:
                return EA_PAGE.replace("{no}", "REFERENCE NO. 1 OF 2019" if "kappa" in q["cases"] else "APPEAL NO. 4 OF 2018").encode()
            if "keywords" in q:
                rows = [EA[2]] if q["keywords"] == "rule-of-law" and q["paged"] == "1" else []
                return "".join(f'<h2 class="entry-title"><a href="https://www.eacj.org/?cases={r[0]}">{r[1]}</a></h2>' for r in rows).encode()
            words = q.get("fwp_textsearch", "").lower().split()
            return ea_list([r for r in EA if all(w in (r[1] + " rule of law").lower() for w in words)], int(q["fwp_paged"])).encode()
        if "details-advisory" in u.path:
            return DETAILS.encode()
        if "/advisory-" in u.path:
            return ADVISORY.encode() if "finalised" in u.path else ADVISORY.replace("0012013", "0012025").replace("2017-05-26", "").encode()
        if u.netloc == "ajudata.african-court.org":
            rows = DECISIONS if u.path.endswith("decisions") else [c for c in CASES if q.get("full_search", c["case_number"]) in c["case_number"]]
            return json.dumps({"data": rows, "total": len(rows)}).encode()
        self.languages.append(dict(urllib.request._opener.addheaders).get("Accept-Language"))
        rows = IH_AFRICAN if src.KINDS[src.AFRICAN] in q["types"] else IH_ECOWAS
        if "searchTerm" in q:
            rows = [r for r in rows if r["snippets"]["fullText"]]
        return json.dumps({"rows": rows[int(q["from"]):], "totalRows": len(rows)}).encode()

    def run_it(self, *argv):
        out, end = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n"), ""
        try:
            with redirect_stdout(out):
                ac.main(list(argv))
        except SystemExit as e:
            end = str(e)
        out.flush()
        return out.buffer.getvalue().decode("utf-8") + end

    def test_case_with_its_decisions_and_opinions(self):
        out = self.run_it("case", "007/2015")
        self.assertIn("Found violation: African Charter art. 7", out)
        self.assertIn("PROVISIONAL", out)
        self.assertIn("with it: Separate Opinion by Judge Zeta; id o9; en", out)
        self.assertIn("Rulings (Provisional measures); id 2", out)
        self.assertNotIn("example.invalid", out)

    def test_a_case_and_an_advisory_proceeding_with_the_same_number(self):
        out = self.run_it("get", "001/2013")
        self.assertIn("Choose by the id", out)
        self.assertIn("id 4", out)
        self.assertIn("id a0012013", out)
        self.assertIn("Advisory opinion, 2017-05-26; id a0012013.2", self.run_it("get", "a0012013"))

    def test_the_judgment_is_taken_before_the_orders(self):
        out = self.run_it("get", "007/2015")
        self.assertIn("id 1", out)
        self.assertIn("the case has 1 order too: `case` lists it", out)

    def test_an_incomplete_list_is_not_used(self):
        with mock.patch.object(reader, "request", lambda url: json.dumps({"data": DECISIONS, "total": 400}).encode()):
            self.assertIn("COULD NOT CHECK", self.run_it("case", "999/2015"))
        with mock.patch.object(reader, "request", lambda url: b"<html>maintenance</html>"):
            self.assertIn("COULD NOT CHECK", self.run_it("search", "penalty"))

    def test_text_search_leads_to_the_courts_own_file_and_says_what_it_missed(self):
        out = self.run_it("search", "penalty", "Aaa")
        self.assertIn("penalty AND Aaa", out)
        self.assertEqual(out.count("; id 1; en, fr"), 1)  # IHRDA has it twice
        self.assertIn("A JUDGE'S OPINION, not the Court; the Court's file: id o9 (Judge Zeta)", out)
        self.assertIn("IHRDA's copy, p. 4: ...about penalty & more...", out)
        self.assertIn("NOT SEARCHED: 3 of the African Court's 4", out)
        self.assertIn("almost none after 2022", out)
        self.assertIn("ECW/CCJ/JUD/06/08", out)

    def test_unsearched_lists_them(self):
        out = self.run_it("search", "penalty", "--unsearched", "--court", "african", "--state", "Mali")
        self.assertIn("NOT SEARCHED: 1 of the African Court's 1", out)
        self.assertIn("014/2026 Person Bbb v. Republic of Mali", out)

    def test_the_language_goes_in_the_header(self):
        self.run_it("search", "peine", "--lang", "fr", "--court", "ecowas")
        self.assertIn("fr", self.languages)

    def test_a_compressed_answer_and_one_cut_off(self):
        packed = lambda url: gzip.compress(self.answer(url))  # noqa: E731
        with mock.patch.object(reader, "request", packed):
            self.assertIn("Judgments (Merits and reparations); id 1", self.run_it("case", "007/2015"))
        for f in (reader.cache_dir() / "lists").glob("*"):
            f.unlink()
        with mock.patch.object(reader, "request", lambda url: packed(url)[:-30]):
            self.assertIn("COULD NOT CHECK", self.run_it("case", "007/2015"))

    def test_one_court_asked_about_one_server_asked(self):
        self.assertIn("Ddd v. Niger", self.run_it("search", "--state", "Niger", "--court", "ecowas"))
        self.assertFalse([u for u in self.asked if "ajudata" in u])
        self.asked.clear()
        self.assertIn("Person Aaa", self.run_it("search", "--state", "Tanzania", "--court", "african"))
        self.assertFalse([u for u in self.asked if "ihrda" in u])

    def test_the_files_name_shows_wrong_parties_without_a_download(self):
        with mock.patch.dict(DECISIONS[2]["en_decision_file"], {"file_name": "EN Ruling 014-2026 Person Lll v. Malawi.pdf"}):
            for argv in (["case", "014/2026"], ["case", "Lll"], ["search", "--state", "Malawi", "--since", "2026"]):
                out = self.run_it(*argv)
                self.assertIn("THE PARTIES ARE DOUBTFUL", out, argv)
                self.assertIn("id 3", out)
        self.assertFalse([u for u in self.asked if u.endswith(".pdf")])

    def test_a_press_summary_is_not_the_judgment(self):
        short = record("a4", "014/2026 Bbb v. Mali", "2026-12-08", text=["JUDGMENT SUMMARY"])
        short["snippets"]["fullText"][0]["page"] = 1
        with mock.patch.object(sys.modules[__name__], "IH_AFRICAN", IH_AFRICAN + [short]):
            out = self.run_it("search", "penalty", "--court", "african")
        self.assertIn("ONLY THE PRESS SUMMARY", out)
        self.assertIn("NOT SEARCHED: 3 of the African Court's 4", out)

    def test_other_findings_are_counted(self):
        out = self.run_it("search", "--article", "7", "--finding", "none", "--court", "african")
        self.assertIn("1 more within these limits are tagged with article 7 but another finding", out)
        self.assertIn("2 have no article tagged at all", out)

    def test_unsearched_alone(self):
        out = self.run_it("search", "--unsearched")
        self.assertIn("NOT SEARCHED: 3 of the African Court's 4", out)
        self.assertIn("id 3", out)

    def test_inserted_articles_and_a_covered_clause(self):
        self.pdf = TEXT + "\u00d7 Prohibition of torture 1. No one\n" * 3
        self.assertIn("TEXT INSERTED BY IHRDA in 3 places", self.run_it("get", "ECW/CCJ/JUD/06/08"))
        self.pdf = TEXT.replace("English and French, the French text being authoritative", "Englis e")
        self.assertIn("LANGUAGE: no clause was recognised", self.run_it("get", "007/2015"))

    def test_a_hit_in_a_heading(self):
        self.assertIn("in a heading above para. 6", self.run_it("grep", "007/2015", "right to life"))

    def test_search_by_article_and_finding(self):
        out = self.run_it("search", "--article", "7", "--finding", "violation")
        self.assertIn("tagged (007/2015): African Charter art. 7: Found violation", out)
        self.assertNotIn("Mali", out)
        out = self.run_it("search", "--article", "5", "--court", "ecowas")
        self.assertIn("JUD/06/08", out)
        self.assertNotIn("JUD/57/23", out)  # article 15

    def test_niger_is_not_nigeria(self):
        out = self.run_it("search", "--state", "Niger")
        self.assertIn("Ddd v. Niger", out)
        self.assertNotIn("Nigeria", out)

    def test_tags_and_words_are_not_mixed(self):
        self.assertIn("run them apart", self.run_it("search", "penalty", "--article", "7"))

    def test_whose_words_and_which_language(self):
        out = self.run_it("para", "007/2015", "3-4")
        self.assertIn("para. 2-3 stand before the ***: the parties' submissions", out)
        self.assertIn("para. 4-5 stand after the ***: the Court's reasoning", out)
        self.assertIn("the French text being authoritative\"", out)
        self.assertIn("para. 6, before the ***: the parties' submissions", self.run_it("grep", "007/2015", "sentence was mandatory"))

    def test_a_submission_after_the_asterisks_ends_the_courts_words(self):
        self.assertEqual(ac.sections(TEXT), [(2, 3, False), (4, 5, True), (6, 6, False), (7, 7, True)])

    def test_no_heading_between_two_lines_of_asterisks(self):
        text = TEXT.replace("B. Alleged violation of the right to life\n", "")
        self.assertEqual(ac.sections(text), [(2, 3, False), (7, 7, True)])

    def test_the_wrong_file_at_a_record(self):
        self.pdf = TEXT.replace("007/2015", "014/2026").replace("TANZANIA", "MALAWI")
        self.assertIn("CHECK THE DOCUMENT", self.run_it("get", "014/2026"))
        self.pdf = TEXT
        self.assertNotIn("CHECK THE DOCUMENT", self.run_it("get", "007/2015"))

    def test_a_scan(self):
        self.pdf = "\f" * 12
        out = self.run_it("para", "ECW/CCJ/JUD/57/23", "4")
        self.assertIn("SCAN WITHOUT TEXT, 12 pages", out)
        self.assertIn("NO ENGLISH FILE is known. This is the French one", out)
        self.assertIn("IHRDA'S COPY", out)

    def test_not_found(self):
        self.assertIn("does not show that it does not exist", self.run_it("get", "ECW/CCJ/JUD/99/21"))
        self.assertIn("without one", self.run_it("get", "099/2021"))


class EastAfrica(unittest.TestCase):
    setUp, fetch, answer, run_it = Site.setUp, Site.fetch, Site.answer, Site.run_it

    def test_a_number_leads_from_the_pending_entry_to_the_judgment(self):
        out = self.run_it("get", "EACJ Reference No. 1 of 2019")
        self.assertIn("Decision of the First Instance Division, 2024-11-27", out)
        self.assertIn("https://www.eacj.org/a.pdf", out)

    def test_a_number_that_is_not_in_the_list(self):
        self.assertIn("does not show that it does not exist", self.run_it("get", "EACJ Reference No. 9 of 2010"))

    def test_a_case_with_the_sites_summary_and_verdict(self):
        out = self.run_it("case", "Kappa")
        self.assertIn("Run `case` on one of them", out)
        out = self.run_it("case", eacj.key("kappa-v-ag-uganda"))
        self.assertIn("The site's summary: About the rule of law.", out)
        self.assertIn("The verdict, as the site gives it: The reference succeeds.", out)
        self.assertIn("Articles, by the site: Article 6", out)

    def test_search_says_that_the_judgments_were_not_searched(self):
        out = self.run_it("search", "rule", "of", "law", "--court", "eacj")
        self.assertIn("2 decisions, those with the site's keyword first", out)
        self.assertLess(out.index("LAMBDA & OTHERS"), out.index("KAPPA V."))  # older, but it has the keyword
        self.assertIn('has the site\'s keyword "rule of law"', out)
        self.assertNotIn("CUT ITS SEARCH OFF", out)
        self.assertIn("1 more have no date of delivery", out)
        self.assertIn("NOT in its verdicts or in the judgments", out)
        self.assertFalse([u for u in self.asked if "eacj" not in u])

    def test_a_search_that_the_site_cuts_off(self):
        many = [[f"kappa-{i}", f"PERSON KAPPA {i} v. X", "3rd, March 2020"] for i in range(100)]
        lost = [["the-kappa-that-the-site-left-out", "THE OTHER KAPPA v. X", "3rd, March 2021"]]
        full = self.answer

        def cut(url):
            rows = many if "textsearch" in url else many + lost
            return ea_list(rows, 1).encode() if "fwp_" in url else full(url)
        with mock.patch.object(reader, "request", cut):
            out = self.run_it("search", "Kappa", "--court", "eacj")
        self.assertIn("THE OTHER KAPPA", out)
        self.assertIn("CUT ITS SEARCH OFF", out)

    def test_a_number_in_a_search(self):
        self.assertIn("its search does not find numbers", self.run_it("search", "14", "of", "2022", "--court", "eacj"))

    def test_comesa(self):
        self.assertIn("Judgment; id co", self.run_it("search", "--court", "comesa"))
        for argv in (("get", "COMESA Reference No. 1 of 2012"), ("get", comesa.decisions()[0].id)):
            self.assertIn("COMESA Court of Justice: Ref. No. 1 of 2012 Person Mu & Co Vs the Republic of X", self.run_it(*argv))
        self.assertIn("The COMESA Court's list has no reference no. 9 of 2012", self.run_it("get", "COMESA Reference No. 9 of 2012"))

    def test_comesa_by_state(self):
        for argv in (("--state", "Zedland"), ("--state", "Zedland", "--court", "comesa"), ("Agiliss", "--court", "comesa", "--state", "Zedland")):
            out = self.run_it("search", *argv)
            self.assertIn("in a company’s name): 2 decisions", out, argv)
            self.assertNotIn("Person Mu", out)
        self.assertIn("list does not have a respondent 'Atlantis'", self.run_it("search", "--court", "comesa", "--state", "Atlantis"))

    def test_comesa_spelling(self):
        for name in ("Agiliss", "Agillis"):
            self.assertEqual(self.run_it("search", name, "--court", "comesa").count("SPELT OTHERWISE"), 1, name)
            out = self.run_it("case", name)
            self.assertIn("SPELT OTHERWISE", out)
            self.assertIn("Agiliss vs", out)
            self.assertIn("Agillis vs", out)
        self.assertEqual(comesa.spelt_otherwise("Zeeburg"), [])

    def test_the_refused_option_is_named(self):
        self.assertIn("--subject cannot be used with --court comesa", self.run_it("search", "--court", "comesa", "--subject", "x"))
        self.assertIn("--article cannot be used with --court eacj", self.run_it("search", "--court", "eacj", "--article", "7"))
        self.assertIn("--pending cannot be used without --court eacj", self.run_it("search", "x", "--pending"))

    def test_an_answer_in_another_form(self):
        with mock.patch.object(reader, "request", lambda url: b"<html>maintenance</html>"):
            self.assertIn("COULD NOT CHECK", self.run_it("search", "law", "--court", "eacj"))

    def test_names_of_numbers_and_dates(self):
        self.assertEqual(ac.number("EACJ Application No. 16 of 2020"), (src.EACJ, ("application", 16, "2020")))
        self.assertEqual(ac.number("Reference No. 1 of 2007"), (src.EACJ, ("reference", 1, "2007")))
        self.assertEqual(ac.number("Application No. 16 of 2020"), (src.AFRICAN, "016/2020"))
        self.assertEqual(eacj.numbers("APPLICATION NO. 9 OF 2007 (ARISING FROM REFERENCE NO.3 OF 2007)"), [("application", 9, "2007")])
        self.assertEqual(eacj.numbers("REF NO. 1 of 2007"), [("reference", 1, "2007")])
        self.assertEqual([eacj.day(x) for x in ("27th, November 2026", "March 23, 2016", "")], ["2026-11-27", "2016-03-23", ""])


class Names(unittest.TestCase):
    def test_numbers(self):
        for x in ("007/2015", "Application No. 007/2015", "App. No. 7/2015", "007-2015", "Application No. 007 of 2015"):
            self.assertEqual(ac.number(x), (src.AFRICAN, "007/2015"), x)
        for x in ("ECW/CCJ/JUD/06/08", "ECW/CCJ:JUD/6/2008", "ECW/CCJ/JUG/O6/08", "JUD/06/08"):
            self.assertEqual(ac.number(x), (src.ECOWAS, "JUD/06/08"), x)
        self.assertIsNone(ac.number("Ajavon"))

    def test_ihrdas_way_of_writing_them(self):
        for x, want in (("13/11 Fff v Burkina Faso", ["013/2011"]), ("007 12 Ggg v. Tunisia", ["007/2012"]), ("09/11-11/11 Hhh v Tanzania", ["009/2011", "011/2011"]),
                        ("Request for Advisory Opinion No.001 2013 Iii", ["001/2013"])):
            self.assertEqual(src.african_nos(x), want)

    def test_a_scans_language_from_its_name(self):
        self.assertEqual([src.language("other", x) for x in ("JUD-57-23-ENG.pdf", "ARRÊT-Eee-c.-Togo.pdf", "x.pdf")], ["en", "fr", "?"])
        self.assertEqual(src.language("por", "x"), "pt")

    def test_common_words_are_left_out_but_not_of_phrases(self):
        self.assertEqual(ac.boolean(["right", "to", "life"], ["rule of law"]), 'right AND life AND "rule of law"')
        self.assertEqual(ac.boolean(["peine", "de", "mort"], []), "peine AND mort")
        self.assertEqual(ac.boolean(["not", "of"], []), "not AND of")

    def test_words_are_all_required_unless_the_user_says_otherwise(self):
        self.assertEqual(ac.boolean(["legal", "aid"], ["fair trial"]), 'legal AND aid AND "fair trial"')
        self.assertEqual(ac.boolean(["counsel", "OR", "lawyer"], ["fair trial"]), '(counsel OR lawyer) AND "fair trial"')

    def test_python_3_10_can_read_the_scripts(self):
        # before 3.12 an f-string could not hold its own quotation mark, or a backslash, in its braces
        if not hasattr(tokenize, "FSTRING_START"):
            self.skipTest("needs 3.12")
        for name in ("african_courts.py", "comesa.py", "eacj.py", "sources.py"):
            inside = []
            with open(SCRIPTS / name, "rb") as f:
                for t in tokenize.tokenize(f.readline):
                    if t.type == tokenize.FSTRING_START:
                        self.assertFalse(inside and t.string.lstrip("rfRF") == inside[-1], (name, t.start))
                        inside.append(t.string.lstrip("rfRF"))
                    elif t.type == tokenize.FSTRING_END:
                        inside.pop()
                    elif inside and t.type == tokenize.STRING:
                        self.assertNotEqual(re.sub("^[a-zA-Z]*", "", t.string)[0], inside[-1], (name, t.start))
                        self.assertNotIn("\\", t.string, (name, t.start))


if __name__ == "__main__":
    unittest.main()
