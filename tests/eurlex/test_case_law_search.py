#!/usr/bin/env python3
"""Offline tests for eurlex's case_law_search.py (answers are made up)."""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "eurlex"
SCRIPT = PLUGIN / "skills" / "eurlex" / "scripts" / "case_law_search.py"
spec = importlib.util.spec_from_file_location("case_law_search", SCRIPT)
cls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cls)


def hit(celex="62099CJ0001", ecli="ECLI:EU:C:2099:1", text=None, **content):
    return {
        "content": {"id": celex + "-1", "celex": celex, "ecli": ecli, "idPublished": "C-1/99",
                    "docTypeCode": "ARRET", "docDate": "2099-01-02", **content},
        "highlightFields": {"contentML.en.exact": [
            text or "the <em class='highlight'>abuse of rights</em> claim"]},
        "innerHits": {"procedure": {"searchHits": [
            {"content": {"usualNameML": [{"fr": "Exemple"}, {"en": "Example"}]}}]}},
    }


def answer(*hits, total=None):
    return {"totalHits": len(hits) if total is None else total,
            "totalHitsRelation": "EQUAL_TO", "searchHits": list(hits)}


def run(argv, *answers):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cls, "post", side_effect=list(answers)) as post, \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cls.main(argv)
    return code, out.getvalue(), err.getvalue(), post


class Search(unittest.TestCase):
    def test_version_matches_plugin(self):
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text("utf-8"))
        self.assertEqual(cls.VERSION, manifest["version"])
        self.assertTrue(cls.USER_AGENT.startswith("eurlex-skill/"))

    def test_hit_is_printed(self):
        code, out, _, post = run(['"abuse of rights"'], answer(hit(), total=382))
        self.assertEqual(code, 0)
        self.assertIn("382 hits (texts in EN), page 1 of 20", out)
        self.assertIn("62099CJ0001 | C-1/99 Example | ARRET | 2099-01-02 | ECLI:EU:C:2099:1", out)
        self.assertIn("the abuse of rights claim", out)
        self.assertEqual(post.call_count, 1)

    def test_name_follows_language_then_french(self):
        self.assertEqual(cls.parse(answer(hit()), "FR")[2][0]["name"], "Exemple")
        self.assertEqual(cls.parse(answer(hit()), "SV")[2][0]["name"], "Exemple")

    def test_joined_cases_are_one_hit(self):
        data = answer(hit(), hit(celex="62099CJ0002"), hit(ecli="ECLI:EU:C:2099:9"))
        self.assertEqual(len(cls.parse(data)[2]), 2)

    def test_notice_gives_way_to_the_decision(self):
        for order in (('ARRET_DR', 'ARRET_NP'), ('ARRET_NP', 'ARRET_DR')):
            data = answer(*(hit(docTypeCode=t) for t in order))
            self.assertEqual([h['type'] for h in cls.parse(data)[2]], ['ARRET_NP'])
        out = run(['x'], answer(hit(docTypeCode='ARRET_DR')))[1]
        self.assertIn('summary notice', out)

    def test_missing_identifiers_survive(self):
        code, out, _, _ = run(["x"], answer(hit(celex="", ecli=None, id="a"),
                                            hit(celex="", ecli="", id="b")))
        self.assertEqual(code, 0)
        self.assertIn("(no CELEX)", out)
        self.assertIn("(no ECLI)", out)

    def test_snippet(self):
        long = "a" * 900 + " <em class='highlight'>match</em> &amp;\n " + "b" * 900
        s = cls.snippet(hit(text=long))
        self.assertIn("match & b", s)
        self.assertTrue(s.startswith("… ") and s.endswith(" …"))
        self.assertLess(len(s), 700)
        self.assertNotIn("<", s)
        self.assertEqual(cls.snippet({"highlightFields": None}), "")

    def test_snippet_prefers_the_whole_phrase(self):
        h = hit()
        h["highlightFields"] = {
            "descriptorML.en": ["<em>another long phrase here</em>"],
            "contentML.en": ["OECD Model <em>Tax</em> Convention.",
                             "a <em>tax</em> case on <em class='h'>abuse of rights</em> &amp; more"]}
        self.assertEqual(cls.snippet(h), "a tax case on abuse of rights & more")

    def test_quotation_marks_are_made_straight(self):
        for q in ("“abuse of rights” tax", "«abuse of rights» tax", "„abuse of rights“ tax"):
            post = run([q], answer(hit()))[3]
            self.assertEqual(post.call_args[0][0]["searchTerm"], '"abuse of rights" tax')

    def test_views_are_opinions(self):
        self.assertEqual(cls.build_filters("opinion")[0]["values"], ["CONCL", "PPO_AG"])

    def test_filters(self):
        _, _, _, post = run(["x", "--type", "judgment", "--court", "t", "--from", "2020-01-01",
                             "--to", "2021-12-31", "--page", "2", "--newest"], answer(hit()))
        p = post.call_args[0][0]
        self.assertEqual(p["filtersValue"], [
            {"field": "docTypeCode", "values": ["ARRET", "ARRET_NP", "ARRET_DR", "ARRET_EXT", "AVIS"]},
            {"field": "affairJurisdictionCode", "values": ["T"]},
            {"field": "docDate", "values": ["2020-01-01", "2021-12-31"]}])
        self.assertEqual(p["pagination"]["pageNumber"], 1)
        self.assertEqual(p["sortTermList"][0]["sortTerm"], "DOC_DATE")


def case(number="C-1/99", state="ENC", documents=(), **content):
    return {
        "content": {"publishedAffId": number, "affairStateCode": state, "natureCode": "RP",
                    "introductionDate": "2099-01-02",
                    "usualNameML": [{"fr": "Exemple"}, {"en": "Example"}], **content},
        "highlightFields": {},
        "innerHits": {"document": {"searchHits": [
            {"content": {"docTypeCode": code, "docDate": "2099-02-03"},
             "highlightFields": {"contentML.en.exact": [text]}} for code, text in documents]}},
    }


class Pending(unittest.TestCase):
    def test_case_is_printed_with_its_passages(self):
        code, out, _, post = run(["x", "--pending"], answer(case("C-323/26", documents=[
            ("DDP", "does <em class='highlight'>Article 6</em> preclude"),
            ("NEW_CODE", "an <em class='highlight'>x</em>")])))
        self.assertEqual(code, 0)
        self.assertIn("1 pending cases", out)
        self.assertIn("C-323/26 Example | preliminary reference | lodged 2099-01-02 | "
                      "OJ notice, if published: 62026CN0323", out)
        self.assertIn("[request for a preliminary ruling, 2099-02-03] does Article 6 preclude", out)
        self.assertIn("[NEW_CODE, 2099-02-03] an x", out)
        self.assertEqual(post.call_args[0][0]["tabName"], "affair")

    def test_match_on_name_only(self):
        self.assertIn("the match is in the case's name", run(["x", "--pending"], answer(case()))[1])

    def test_filters(self):
        _, _, _, post = run(["x", "--pending", "--court", "C", "--from", "2026-01-01",
                             "--to", "2026-06-30", "--newest"], answer(case()))
        p = post.call_args[0][0]
        self.assertEqual(p["filtersValue"], [
            {"field": "affairStateCode", "values": ["ENC"]},
            {"field": "jurisdiction", "values": ["C"]},
            {"field": "introductionDate", "values": ["2026-01-01", "2026-06-30"]}])
        self.assertEqual(p["sortTermList"][0]["sortTerm"], "INTRODUCTION_DATE")

    def test_a_closed_case_is_an_error(self):
        code, out, err, _ = run(["x", "--pending"], answer(case(state="CLOTPUB")))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("not a negative result", err)

    def test_zero(self):
        code, out, _, post = run(["x", "--pending"], answer(), answer(case()))
        self.assertEqual(code, 0)
        self.assertIn("control search passed", out)
        self.assertEqual(post.call_args[0][0]["tabName"], "affair")
        self.assertEqual(run(["x", "--pending"], answer(), answer())[0], 1)
        out = run(["x", "--pending", "--court", "C"], answer(), answer(case(), total=7))[1]
        self.assertIn("there are 7 pending cases", out)

    def test_changed_form_is_an_error(self):
        self.assertEqual(run(["x", "--pending"], {"totalHits": 1, "searchHits": [
            {"content": {"publishedAffId": "C-1/99"}}]})[0], 1)

    def test_notice_celex(self):
        for number, celex in (("C-323/26", "62026CN0323"), ("C-1049/26 P", "62026CN1049"),
                              ("T-9/98", "61998TN0009"), ("Avis 1/24", "")):
            self.assertEqual(cls.notice_celex(number), celex)

    def test_type_is_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cls.arguments(["x", "--pending", "--type", "order"])


class ZeroAndFailure(unittest.TestCase):
    def test_zero_with_passing_control(self):
        code, out, _, _ = run(["x"], answer(), answer(hit()))
        self.assertEqual(code, 0)
        self.assertIn("0 hits", out)
        self.assertIn("control search passed", out)

    def test_zero_with_failing_control_is_an_error(self):
        code, out, err, _ = run(["x"], answer(), answer())
        self.assertEqual((code, out), (1, ""))
        self.assertIn("not a negative result", err)

    def test_zero_only_with_filter_is_flagged(self):
        code, out, _, _ = run(["x", "--court", "C"], answer(), answer(hit(), total=7))
        self.assertEqual(code, 0)
        self.assertIn("Without the filters there are 7 hits", out)

    def test_hits_reported_but_not_returned(self):
        self.assertEqual(run(["x"], answer(total=5))[0], 1)

    def test_page_past_the_end_is_fine(self):
        self.assertEqual(run(["x", "--page", "3"], answer(total=5))[0], 0)

    def test_changed_form_is_an_error(self):
        for bad in ({}, [], {"totalHits": "5", "searchHits": []},
                    {"totalHits": 1, "searchHits": [{"document": {}}]}):
            self.assertEqual(run(["x"], bad)[0], 1, bad)

    def test_refusal_is_an_error(self):
        self.assertEqual(run(["x"], cls.SearchError("InfoCuria answered HTTP 403"))[0], 1)

    def test_usage_errors(self):
        for argv in ([" "], ["x", "--size", "51"], ["x", "--page", "0"],
                     ["x", "--language", "NO"], ["x", "--from", "2020"],
                     ['"abuse of rights'], ["“abuse of rights"],
                     ["x", "--from", "2020-01-02", "--to", "2020-01-01"],
                     ["x", "--page", "201", "--size", "50"]):
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                cls.arguments(argv)
            self.assertEqual(e.exception.code, 2)


class Extracts(unittest.TestCase):
    def test_extracts_and_hyphens(self):
        self.assertIn("ARRET_EXT", cls.TYPES["judgment"])
        self.assertEqual(cls.arguments(['"C' + chr(0x2011) + '131/12"']).query, '"C-131/12"')
        self.assertLess(cls.rank({"type": "ARRET"}), cls.rank({"type": "ARRET_EXT"}))
        self.assertLess(cls.rank({"type": "ARRET_EXT"}), cls.rank({"type": "ARRET_DR"}))


if __name__ == "__main__":
    unittest.main()
