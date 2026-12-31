"""Offline tests of the iacthr skill. The markup is built the way the database's
pages are (pdf2htmlEX, seen 2026-12-29), with sizes and gaps from real ones and
invented text: the Court's texts name people and are not kept here."""
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

os.environ["IACTHR_CACHE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "iacthr" / "skills" / "iacthr" / "scripts"))
import iacthr  # noqa: E402
import pages  # noqa: E402
import pdf_text as pt  # noqa: E402
import reader  # noqa: E402
import runs  # noqa: E402

CSS = (".m0{transform:matrix(0.319444,0.000000,0.000000,0.319444,0,0);-ms-transform:matrix(0.319444,0,0,0.319444,0,0);}"
       "._0{width:5.020640px;}._1{margin-left:-5.059680px;}._3{width:19.692640px;}._9{margin-left:-1709.948480px;}.v1{vertical-align:13.920000px;}.v0{vertical-align:0.000000px;}"
       ".fs0{font-size:40.000000px;}.fs1{font-size:25.920000px;}.fs2{font-size:32.160000px;}.fs3{font-size:20.160000px;}"
       ".x0{left:90.000000px;}.x1{left:0.000012px;}.x2{left:130.000000px;}.x3{left:300.000000px;}.x4{left:310.000000px;}.y0{bottom:0.000000px;}"
       + "".join(f".ya{n:x}{{bottom:{n}.000000px;}}" for n in range(1000)))
NARROW, WIDE, BACK = '<span class="_ _0"> </span>', '<span class="_ _3"> </span>', '<span class="_ _1"></span>'


def t(text, y, x="x0", fs="fs0"):
    return f'<div class="t m0 {x} h2 ya{y:x} ff1 {fs} fc0 sc0 ls0 ws0">{text}</div>'


def sheet(*lines, n=1):
    return (f'<div id="pf{n}" class="pf w0 h0" data-page-no="{n}"><div class="pc pc{n} w0 h0"><img class="bi x0 y0 w1 h1" alt src="https://x.invalid/a"/>'
            + "".join(lines) + '</div><div class="pi" data-data="{&quot;ctm&quot;:[1.0]}"></div></div>')


def document(*sheets):
    return f"<div class='content'><div id=\"pdf-container\"><style type=\"text/css\">{CSS}</style>" + "".join(sheets) + "</div></div>"


class Pages(unittest.TestCase):
    def test_a_narrow_gap_is_no_space_and_a_wide_one_is(self):
        out = pages.text_of(document(sheet(t(f"no partic{NARROW}ipó en la{WIDE}deliberación del {NARROW}caso, art{BACK}ículo 1", 800))))
        self.assertEqual(out, "no participó en la deliberación del caso, artículo 1\n\f")

    def test_a_narrow_gap_in_a_footnote_is_judged_by_the_documents_type(self):
        # 5.02 is 0.25 of the small type, but 0.13 of the usual one
        out = pages.text_of(document(sheet(t("Texto en letra normal, bastante largo para contar.", 800), t(f"Pre{NARROW}liminares", 300, fs="fs3"))))
        self.assertIn("Preliminares", out)

    def test_footnote_marks_in_the_text_and_before_the_note(self):
        out = pages.text_of(document(sheet(
            t("1. La Corte reitera su jurisprudencia", 800), t("12", 805, "x3", "fs1"), t(" constante", 800, "x4"),
            t("sobre la materia, como se ha dicho antes.", 780),
            t("12", 204, "x0", "fs3"), t(" Cfr. Caso Ejemplo, párr. 3.", 200, "x0", "fs2"), t("Segunda línea de la nota.", 190, "x0", "fs2"))))
        self.assertIn("jurisprudencia[fn 12] constante\n", out)
        self.assertIn("antes.\n\n[fn 12] Cfr. Caso Ejemplo, párr. 3.\nSegunda línea de la nota.\n\f", out)

    def test_a_note_that_goes_on_and_an_indented_quotation(self):
        body = [t(f"{n}. Texto de la Corte en letra normal, línea {n}.", 800 - 20 * n) for n in range(1, 5)]
        first = sheet(*body, t("Afirma lo dicho", 700), t("1", 705, "x3", "fs1"), t("1", 204, "x0", "fs3"), t(" Cfr. una nota larga que", 200, "x0", "fs2"))
        second = sheet(t("5. Sigue el texto de la Corte en letra normal.", 800), t("una cita en letra pequeña", 700, "x3", "fs2"),
                       t("continúa en esta página.", 200, "x0", "fs2"), n=2)
        out = pages.text_of(document(first, second)).split("\f")[1]
        self.assertRegex(out, r"\n +una cita en letra pequeña\n\n\[fn continued\] continúa en esta página\.")

    def test_a_link_across_lines_and_spans_loses_nothing(self):
        # the database's own markup (id 883978181, footnote 36), with other words: "</a>" closes no line, "</span>" no link
        out = pages.text_of(document(sheet(
            t('<span class="ff8">Cfr. <a href="/vid/1">Caso Ejemplo Vs. Surinam. Fondo.</span> Sentencia de 11 de marzo de ', 800),
            t('2005</a>. <a href="/vid/1">Serie C No. 999</a>, párr. 38, y <span class="ff8">Caso Otro Vs. Chile</span></span>. Fin.', 780))))
        self.assertIn("Fondo. Sentencia de 11 de marzo de\n2005. Serie C No. 999, párr. 38, y Caso Otro Vs. Chile. Fin.", out)

    def test_a_number_that_a_leap_back_puts_in_the_margin(self):
        # OC-23/17 in the database, with other words: "59." stands last in the markup and is drawn first
        leap = '<span class="_ _9"></span><span class="ls17">59.</span>'
        for line in ((t(f"El derecho de ejemplo se ha entendido como {leap}", 800),),
                     (t("El derecho de ejemplo", 800), t("3", 805, "x3", "fs1"), t(f", se ha entendido como {leap}", 800, "x4"))):
            out = pages.text_of(document(sheet(*line, t("un derecho de todos.", 780))))
            self.assertRegex(out, r"^59\. El derecho de ejemplo(?: \[fn 3\],)? se ha entendido como\nun derecho")

    def test_an_exponent_is_no_footnote(self):
        out = pages.text_of(document(sheet(t("una superficie de 400 m", 800), t("2", 805, "x3", "fs1"), t("de tierra", 700))))
        self.assertIn("400 m²", out)

    def test_a_mark_of_a_note_printed_like_its_text(self):
        out = pages.text_of(document(sheet(t("El voto sostiene lo contrario de la mayoría", 800), t("4", 805, "x3", "fs1"), t("en este punto concreto del caso.", 780),
                                           t("4 Opinión de ejemplo, párr. 46.", 200, "x0", "fs2"))))
        self.assertIn("\n\n[fn 4] Opinión de ejemplo", out)

    def test_layout_not_text(self):
        out = pages.text_of(document(sheet(t("art.\xa021 y pro\xadpiedad", 800))))
        self.assertEqual(out, "art. 21 y pro\xadpiedad\n\f")

    def test_nothing_to_read(self):
        self.assertEqual(pages.text_of("<div class='content'><div class='html-children'></div></div>"), "")


TITLE = "Corte IDH. Caso Pueblo Ejemplo Vs. Surinam. Fondo, Reparaciones y Costas. Sentencia de 28 de noviembre de 2007. Serie C{} No. {}."
ORDER = "Corte IDH. Caso Pueblo Ejemplo Vs. Surinam. Supervisión de Cumplimiento de Sentencia. Resolución de la Corte Interamericana de Derechos Humanos de 4 de septiembre de 2013."


def hit(vid, title, date="2007/11/28"):
    return {"id": vid, "title": title, "type": "document", "document_date": date}


def paragraphs():
    """Numbered paragraphs under the usual headings, on two pages."""
    out, y = [], 940
    for n in range(1, 25):
        if n in (3, 15):
            out.append(t("A. Alegatos de las partes" if n == 3 else "B. Consideraciones de la Corte", y, "x2"))
            y -= 18
        out.append(t(f"{n}. El párrafo número {n} trata de la consulta previa en general.", y))
        y -= 18
    return document(sheet(*out), sheet(t("Redactada en español e inglés, el texto en inglés siendo el auténtico, en San José.", 900), n=2))


class Site(unittest.TestCase):
    """Answers in place of the site."""

    def setUp(self):
        self.asked = []
        self.hits = [hit(883000001, TITLE.format("", 172)), hit(883000002, ORDER, "2013/09/04")]
        self.content = paragraphs().encode()
        self.pdf = None
        patch = mock.patch.object(reader, "request", self.answer)
        patch.start()
        self.addCleanup(patch.stop)
        for f in (reader.cache_dir() / "docs").glob("id-*"):
            f.unlink()

    def answer(self, url):
        self.asked.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.netloc == "corteidh.or.cr":
            raise SystemExit(f"BLOCKED: HTTP 403 for {url}")
        if u.path == "/search.json":
            got = self.hits
            if number := re.fullmatch(r'"Serie ([AC]) No\. (\d+)"', q.get("title", "")):
                got = [h for h in got if re.search(rf"Serie {number[1]}\s+No\. {number[2]}\.", h["title"])]
            return json.dumps({"count": len(got), "results": got, "partial_results": False}).encode()
        vid = int(re.search(r"/vid/(\d+)", u.path)[1])
        if u.path.endswith("/content"):
            return self.content
        found = next((h for h in self.hits if h["id"] == vid), None)
        if not found:
            return None
        return json.dumps({"id": vid, "title": found["title"], "properties": [{"property": {"label": "Estado"}, "values": ["Surinam"]}], "expressions": [
            {"vid": 883000009, "label": ["Sentencia"], "tabConfig": {"type": "tab"}},
            {"vid": 883000010, "label": ["Voto del Juez Ejemplo\t "], "tabConfig": {"type": "separate_opinion"}}]}).encode()

    def run_it(self, *argv):
        out, end = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n"), ""
        try:
            with redirect_stdout(out):
                iacthr.main(list(argv))
        except SystemExit as e:
            end = str(e)
        out.flush()
        return out.buffer.getvalue().decode("utf-8") + end

    def test_case_by_number(self):
        out = self.run_it("case", "Series C No. 172")
        self.assertIn("Date: 2007-11-28", out)
        self.assertIn("id 883000010: Voto del Juez Ejemplo", out)
        self.assertIn("Orders on compliance:\n  2013-09-04", out)
        self.assertIn("seriec_172_ing.pdf", out)

    def test_an_irregular_title_is_found_by_its_number(self):
        self.hits = [hit(883000001, TITLE.format(" ", 332))]
        self.assertIn("id 883000010", self.run_it("case", "C 332"))

    def test_a_number_that_is_not_there_is_not_said_not_to_exist(self):
        out = self.run_it("get", "C 505")
        self.assertIn("NOT IN THE DATABASE", out)
        self.assertIn("can still exist", out)

    def test_a_name_with_several_judgments_gives_a_list(self):
        self.hits.append(hit(883000003, TITLE.format("", 185)))
        out = self.run_it("get", "Ejemplo")
        self.assertIn('"C 172"', out)
        self.assertIn('"C 185"', out)
        self.assertFalse([u for u in self.asked if "/content" in u])

    def test_para_says_whose_words(self):
        out = self.run_it("para", "C 172", "5")
        self.assertIn("para. 3-14 under 'A. Alegatos de las partes'", out)
        self.assertNotIn("Consideraciones de la Corte'", out)
        self.assertIn("5. El párrafo número 5", out)
        self.assertIn("LANGUAGE: \"Redactada en español e inglés, el texto en inglés siendo el auténtico", out)

    def test_grep_names_the_section(self):
        self.assertIn("para. 15, under 'B. Consideraciones de la Corte'", self.run_it("grep", "C 172", "número", "15"))

    def test_a_separate_opinion_is_announced(self):
        self.hits.append(hit(883000010, "Voto del Juez Ejemplo"))
        self.assertIn("A SEPARATE OPINION", self.run_it("get", "883000010"))

    def test_an_english_pdf_that_is_refused_is_not_said_to_be_missing(self):
        out = self.run_it("get", "C 172", "--lang", "en")
        self.assertIn("does NOT show that there is no English version", out)
        self.assertEqual(sum("corteidh.or.cr/docs" in u for u in self.asked), 1)

    def test_garbled_pages_are_named(self):
        self.content = document(sheet(t("Texto legible.", 800)), sheet(t(chr(0xE024) * 20, 800), n=2)).encode()
        self.assertIn("GARBLED on PDF page 2", self.run_it("get", "C 172"))

    def test_empty_text(self):
        self.content = b"<div class='content'></div>"
        self.assertIn("EMPTY", self.run_it("get", "C 172"))

    def test_search_sends_the_sites_filters(self):
        self.run_it("search", "tierras", "--phrase", "consulta previa", "--type", "judgment", "--state", "Brazil", "--since", "2020")
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.asked[-1]).query).items()}
        self.assertEqual((q["q"], q["estado"], q["date"]), ('tierras "consulta previa"', iacthr.STATES["Brasil"], "2020-01-01.."))
        self.assertEqual(q["categoriaCorte"], iacthr.TYPES["judgment"][0])

    def test_a_page_past_the_last_hit(self):
        with mock.patch.object(reader, "request", lambda url: json.dumps({"count": 21, "results": [], "partial_results": False}).encode()):
            self.assertIn("No hits on page 3: the last page is 2.", self.run_it("search", "tierras", "--page", "3"))

    def test_an_open_start_gets_a_date(self):
        # "..2010-12-31" is ignored by the database without a word (live test, 2026-12-30)
        out = self.run_it("search", "--type", "judgment", "--until", "2006")
        self.assertIn("date=1979-01-01..2006-12-31", self.asked[-1])
        self.assertIn("are dated outside the range by their own titles (2007-11-28", out)

    def test_the_judges_in_the_record_are_not_called_the_bench(self):
        real = self.answer

        def with_judge(url):
            return real(url).replace(b'"label": "Estado"', b'"label": "Juez"') if "/vid/" in url else real(url)
        with mock.patch.object(reader, "request", with_judge):
            self.assertIn("NOT THE BENCH", self.run_it("case", "C 172"))

    def test_search_stops_where_the_database_does(self):
        self.assertIn("no more than 500", self.run_it("search", "derechos", "--page", "26"))
        self.assertFalse(self.asked)

    def test_an_answer_in_another_form_is_not_no_hits(self):
        with mock.patch.object(reader, "request", lambda url: b"<html>login</html>"):
            self.assertIn("COULD NOT CHECK", self.run_it("search", "derechos"))


ORDER_TEXT = """RESOLUCIÓN DE LA CORTE
VISTO:
""" + "".join(f"{n}. El escrito presentado por el Estado en la fecha número {n} del año en curso.\n" for n in range(1, 12)) + """CONSIDERANDO QUE:
1. La Corte supervisa el cumplimiento de sus decisiones.
A. Primera medida
A.1. Argumentos de las partes
2. El Estado indicó que ha cumplido con la medida ordenada.
A.2. Consideraciones de la Corte
3. La Corte considera cumplida la medida, según el Caso Ejemplo, Serie
C No. 52, párr. 207, y la jurisprudencia allí citada.
4. La Corte toma nota de ello.
B. Otras medidas
5. Los representantes solicitaron más información.
6. La Corte la requiere.
POR TANTO:
LA CORTE INTERAMERICANA DE DERECHOS HUMANOS,
en ejercicio de sus atribuciones,
RESUELVE:
1. Declarar que el Estado ha cumplido.
2. Requerir al Estado que presente un informe.
\f"""


def judgment(closing):
    return "".join(f"{n}. La Corte examina el punto número {n} de este caso.\n" for n in range(1, 21)) + closing


class Runs(unittest.TestCase):
    def test_an_order_has_three_runs_and_the_reasoning_is_its_own(self):
        got = runs.found(ORDER_TEXT)
        self.assertEqual([[n for n, _ in r] for r in got.runs], [list(range(1, 12)), list(range(1, 7)), [1, 2]])
        self.assertEqual(got.main, 1)
        self.assertEqual([got.names[r[0][1]] for r in got.runs], [runs.SEEN, runs.REASONS, runs.OPERATIVE])
        shown = pt.para_text(ORDER_TEXT, 1, 1)
        self.assertIn("supervisa el cumplimiento", shown)
        self.assertNotIn("UNCERTAIN", shown)
        self.assertIn("Declarar que el Estado", pt.para_text(ORDER_TEXT, 1, 1, part=3))

    def test_the_last_paragraph_of_a_part_goes_on_to_the_next_page(self):
        text = ORDER_TEXT.replace("CONSIDERANDO QUE:", "Y la nota de 9 de agosto\n\f        3\nde 2017, allí citada.\nCONSIDERANDO QUE:").replace("POR TANTO:", "\f        4\nPOR TANTO:")
        shown = pt.para_text(text, 11, 11, part=1)
        self.assertIn("de 2017, allí citada.", shown)
        self.assertNotIn("supervisa el cumplimiento", shown)
        self.assertIn("Next: the reasoning (Considerando): --part 2]", shown)
        shown = pt.para_text(text, 5, 6)
        self.assertIn("6. La Corte la requiere.", shown)
        self.assertIn("Next: the operative paragraphs (puntos resolutivos): --part 3]", shown)
        self.assertNotIn("annexes, opinions", shown)
        self.assertNotIn("[PDF page 3]", shown)
        self.assertEqual(runs._cut, {})

    def test_a_section_ends_at_the_next_heading_not_at_a_citation(self):
        found, where = iacthr.sections(ORDER_TEXT)
        self.assertEqual([x[1:] for x in found], [(2, 2), (3, 4)])
        self.assertIn("the opening of the operative part, before its para. 1", [x for _, x in where])

    def test_a_short_operative_part_of_a_judgment(self):
        for head in ("Por tanto,\nLa Corte\nDeclara,\n", "THE COURT\nDECIDES,\n", "T HE C OURT\n\nD ECLARES ,\n"):
            got = runs.found(judgment(head + "por unanimidad:\n1. Que es competente.\n2. Que procede.\n\f"))
            self.assertEqual([len(r) for r in got.runs], [20, 2], head)
            self.assertEqual(got.names[got.runs[1][0][1]], runs.OPERATIVE)

    def test_a_dissent_is_not_the_operative_part(self):
        dissent = "".join(f"{n}. No comparto lo decidido por la mayoría en el punto {n}.\n" for n in range(1, 21))
        got = runs.found(judgment("POR TANTO,\nLA CORTE\nRESUELVE:\nDeclarar improcedente el recurso.\n\f        7\nVOTO DISIDENTE DEL JUEZ PERSONA A\n" + dissent + "\f"))
        self.assertEqual((len(got.runs), got.names), (2, {}))

    def test_the_language_when_it_comes_last(self):
        self.assertEqual(iacthr.authentic("Done, at San José, Costa Rica, on September 4, 2023, in the Spanish language.\n"),
                         "Done, at San José, Costa Rica, on September 4, 2023, in the Spanish language")
        self.assertEqual(iacthr.authentic("What was done at the hearing. The text is in English.\n"), "")


class Names(unittest.TestCase):
    def test_numbers(self):
        for x, want in (("C 172", ("C", 172)), ("Series C No. 172", ("C", 172)), ("Serie C No. 04", ("C", 4)), ("OC-23/17", ("A", 23)), ("A 23", ("A", 23)),
                        ("Saramaka", None), ("Caso 12", None), ("883975203", None)):
            self.assertEqual(iacthr.named(x), want, x)

    def test_ids(self):
        self.assertEqual(iacthr.by_id("883975203"), 883975203)
        self.assertEqual(iacthr.by_id("https://jurisprudencia.corteidh.or.cr/es/vid/i-court-h-r-883974776"), 883974776)
        self.assertIsNone(iacthr.by_id("C 172"))

    def test_the_date_is_the_titles(self):
        self.assertEqual(iacthr.date_of({"title": "Opinión Consultiva OC-30/25 de 3 de diciembre de 2025. Serie A No. 30.", "document_date": "2026/03/05"}), "2025-12-03")
        self.assertIn("database's date", iacthr.date_of({"title": "Sin fecha", "document_date": "2026/03/05"}))

    def test_english_files(self):
        self.assertTrue(iacthr.pdf_url("C", 4, "en").endswith("/casos/articulos/seriec_04_ing.pdf"))
        self.assertTrue(iacthr.pdf_url("A", 32, "en").endswith("/opiniones/seriea_32_en.pdf"))
        self.assertTrue(iacthr.pdf_url("A", 32, "es").endswith("/opiniones/seriea_32_esp.pdf"))

    def test_kinds(self):
        self.assertEqual(iacthr.kind(ORDER), "Orders on compliance")
        self.assertEqual(iacthr.kind("Caso X Vs. Y. Supervisión Cumplimiento Sentencia. Resolución"), "Orders on compliance")
        self.assertEqual(iacthr.case_name("Corte IDH. Caso del Pueblo Ejemplo (Tierra) Vs. Surinam. Fondo."), "del Pueblo Ejemplo")


if __name__ == "__main__":
    unittest.main()
