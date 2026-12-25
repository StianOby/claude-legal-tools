#!/usr/bin/env python3
"""Regression tests for document lookup, search and section retrieval in
lovdata.py.

No network: a tiny data directory is written to a temp folder, with markup
trimmed from the public gjeldende-lover package (Grunnloven in bokmål and
nynorsk, arbeidsmiljøloven, menneskerettsloven's EMK annex) and a
delegation decision that mentions Grunnloven in its title.

Run with `python tests/lovdata-api/test_lookup.py`.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "lovdata-api" / "skills" / "lovdata-api" / "scripts"))

import lovdata  # noqa: E402

failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


def doc(title, short, dokid, body):
    return (
        f'<html><head><title>{title}</title></head><body><header><dl>'
        f'<dd class="dokid">{dokid}</dd><dd class="titleShort">{short}</dd>'
        f'<dd class="lastChangeInForce">2024-05-21</dd></dl></header>'
        f'<main>{body}</main></body></html>'
    )


def para(name, text):
    return (f'<article class="legalArticle" data-name="{name}"><h3>{name.replace("§", "§ ")}.</h3>'
            f'<article class="legalP">{text}</article></article>')


FILES = {
    "nl/nl-18140517-000.xml": doc(
        "Kongeriket Norges Grunnlov", "Grunnloven (bokmål) – Grl.", "NL/lov/1814-05-17",
        para("§100", "Ytringsfrihet bør finne sted.")),
    "nl/nl-18140517-000-nn.xml": doc(
        "Kongeriket Noregs grunnlov", "Grunnlova (nynorsk) – Grl.", "NL/lov/1814-05-17",
        para("§100", "Ytringsfridom skal det vere.")),
    "nl/nl-20050617-062.xml": doc(
        "Lov om arbeidsmiljø, arbeidstid og stillingsvern mv. (arbeidsmiljøloven)",
        "Arbeidsmiljøloven – aml", "NL/lov/2005-06-17-62",
        '<section class="section" data-name="kap4">'
        + para("§4-6", "Arbeidsgiver skal utarbeide oppfølgingsplan. Oppfølgingsplan skal …")
        + "</section>"
        + para("§14-3", "Deltidsansatte har fortrinnsrett til utvidet stilling fremfor at "
                        "arbeidsgiver foretar ny ansettelse. Deltid …")),
    "nl/nl-19990521-030.xml": doc(
        "Lov om styrking av menneskerettighetenes stilling i norsk rett (menneskerettsloven)",
        "Menneskerettsloven – mrl", "NL/lov/1999-05-21-30",
        '<section class="section" data-name="emkn"><h2>EMK</h2>'
        '<article class="legalArticle" data-name="emkn/a8"><h3>Art 8. Retten til respekt '
        'for privatliv og familieliv</h3><article class="legalP">Enhver har rett til respekt '
        'for sitt privatliv.</article></article>'
        '<article class="legalArticle" data-name="emkn/a9"><h3>Art 9.</h3>'
        '<article class="legalP">Tankefrihet.</article></article></section>'
        '<section class="section" data-name="emkn/p1"><h2>Protokoll 1</h2>'
        '<article class="legalArticle" data-name="emkn/p1/a1"><h3>Art 1. Vern om eiendom'
        '</h3></article></section>'),
    "sf/sf-20210917-2772.xml": doc(
        "Delegering av regjeringens myndighet etter Grunnloven § 53 bokstav b",
        "Deleg. av regjeringens myndighet etter Grunnloven § 53 bokstav b",
        "DEL/forskrift/2021-09-17-2772", para("§1", "Myndigheten delegeres.")),
    "sf/sf-19961206-1127.xml": doc(
        "Forskrift om systematisk helse-, miljø- og sikkerhetsarbeid i virksomheter",
        "Internkontrollforskriften", "SF/forskrift/1996-12-06-1127", para("§5", "Tekst.")),
}

tmp = Path(tempfile.mkdtemp(prefix="lovdata-test-"))
for rel, text in FILES.items():
    (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp / rel).write_text(text, encoding="utf-8")
lovdata.DATA_DIR = tmp  # index_path() and find_text() read files from here
index = lovdata.build_index(tmp)


def dokid_of(ref, **kw):
    path, _, _ = lovdata.resolve_ref(index, ref, **kw)
    return index[path]["dokid"] if path else None


# --------------------------------------------------------------------------
print("Grunnloven: bokmål by default, nynorsk only on request")
path, _, _ = lovdata.resolve_ref(index, "NL/lov/1814-05-17")
check("DokID gives bokmål", path, "nl/nl-18140517-000.xml")
path, _, _ = lovdata.resolve_ref(index, "NL/lov/1814-05-17", nynorsk=True)
check("--nn gives nynorsk", path, "nl/nl-18140517-000-nn.xml")
path, _, _ = lovdata.resolve_ref(index, "Grunnloven", nynorsk=True)
check("short title + --nn gives nynorsk", path, "nl/nl-18140517-000-nn.xml")
check("§ 100 in bokmål",
      lovdata.get_law_text(lovdata.index_path("nl/nl-18140517-000.xml"), "100").splitlines()[-1],
      "Ytringsfrihet bør finne sted.")

# --------------------------------------------------------------------------
print("Reference forms accepted by get")
check("LOV-", dokid_of("LOV-2005-06-17-62"), "NL/lov/2005-06-17-62")
check("FOR-", dokid_of("FOR-1996-12-06-1127"), "SF/forskrift/1996-12-06-1127")
check("lov/ without base", dokid_of("lov/2005-06-17-62"), "NL/lov/2005-06-17-62")
check("DEL/ DokID", dokid_of("DEL/forskrift/2021-09-17-2772"), "DEL/forskrift/2021-09-17-2772")
check("abbreviation", dokid_of("aml"), "NL/lov/2005-06-17-62")
check("abbreviation with dot", dokid_of("Grl."), "NL/lov/1814-05-17")
path, para_, _ = lovdata.resolve_ref(
    index, "https://lovdata.no/dokument/NL/lov/2005-06-17-62/%C2%A74-6")
check("URL with encoded §", (index[path]["dokid"], para_), ("NL/lov/2005-06-17-62", "4-6"))
path, para_, _ = lovdata.resolve_ref(index, "https://lovdata.no/lov/2005-06-17-62/§4-6")
check("short URL with §", (index[path]["dokid"], para_), ("NL/lov/2005-06-17-62", "4-6"))
path, _, problem = lovdata.resolve_ref(index, "LOV-2099-01-01-1")
check("unknown LOV- is reported", (path, bool(problem)), (None, True))

# --------------------------------------------------------------------------
print("Search ranking")
check("Grunnloven ranks the constitution first",
      lovdata.search_index(index, "Grunnloven")[0]["dokid"], "NL/lov/1814-05-17")
check("multi-word query matches word by word",
      [r["dokid"] for r in lovdata.search_index(index, "arbeidsmiljø lov")],
      ["NL/lov/2005-06-17-62"])
check("forms include the bare name", lovdata._short_forms("Grunnloven (bokmål) – Grl."),
      ["grunnloven (bokmål)", "grunnloven", "grl"])

# --------------------------------------------------------------------------
print("Annex sections and single articles")
mrl = lovdata.index_path("nl/nl-19990521-030.xml")
check("emkn/a8 is one article", lovdata.get_law_text(mrl, "emkn/a8"),
      "Art 8. Retten til respekt for privatliv og familieliv\n"
      "Enhver har rett til respekt for sitt privatliv.")
check("'emkn art 8' is the same", lovdata.get_law_text(mrl, "emkn art 8"),
      lovdata.get_law_text(mrl, "emkn/a8"))
check("protocol article", lovdata.get_law_text(mrl, "emkn protokoll 1 art. 1"),
      "Art 1. Vern om eiendom")
check("emkn excludes the protocols", "Protokoll 1" in lovdata.get_law_text(mrl, "emkn"), False)
missing = lovdata.get_law_text(mrl, "emkn/a99")
check("unknown article lists protocol sections",
      ("emkn/p1" in missing, "emkn/a8 eller emkn/p1/a1" in missing), (True, True))
check("section alias leaves plain names alone", lovdata._section_name("delII"), "delII")
check("paragraph lookup unaffected",
      lovdata.get_law_text(lovdata.index_path("nl/nl-20050617-062.xml"), "§4-6").splitlines()[0],
      "§ 4-6.")

# --------------------------------------------------------------------------
print("Full-text find")
hits = lovdata.find_text(index, "deltid")
check("finds the provision", [(h["dokid"], h["provision"]) for h in hits],
      [("NL/lov/2005-06-17-62", "§14-3")])
check("laws only by default", lovdata.find_text(index, "delegeres"), [])
check("--sf includes regulations",
      [h["provision"] for h in lovdata.find_text(index, "delegeres", include_sf=True)], ["§1"])
check("all words must match", lovdata.find_text(index, "oppfølgingsplan tankefrihet"), [])
check("nynorsk skipped by default", lovdata.find_text(index, "ytringsfridom"), [])
check("restricted to one document",
      [h["provision"] for h in lovdata.find_text(index, "art", only="nl/nl-19990521-030.xml")],
      ["emkn/a8", "emkn/a9", "emkn/p1/a1"])

print("find: | means OR")
provs = lambda q, **kw: sorted(h["provision"] for h in lovdata.find_text(index, q, **kw))
check("either word", provs("deltid|oppfølgingsplan"), ["§14-3", "§4-6"])
check("spaces around | are ignored", provs("deltid | oppfølgingsplan"), ["§14-3", "§4-6"])
check("OR term combined with AND", provs("deltid|oppfølgingsplan fortrinnsrett"), ["§14-3"])
check("OR with no match in either", provs("morarente|forsinkelsesrente"), [])
check("phrase alternatives", provs("utvidet stilling|tankefrihet", phrase=True),
      ["emkn/a9", "§14-3"])
check("no OR query is ranked as exact",
      any(h["exact"] for h in lovdata.find_text(index, "deltid|oppfølgingsplan")), False)
check("stray | is ignored", provs("|deltid|"), ["§14-3"])

print("find: second argument that is not a document")
hint = lovdata.find_scope_hint(index, "renter", "tvangsgrunnlag")
check("suggests one query with both words", 'find "renter tvangsgrunnlag"' in hint, True)
check("no document list when nothing matches", "DokID" in hint, False)
hint = lovdata.find_scope_hint(index, "deltid", "arbeidsmiljø")
check("lists documents the word matches", "NL/lov/2005-06-17-62" in hint, True)

print("Footnotes, pinpoints, links in phrases, annexes")
_page = doc("Lov om test", "Testloven", "NL/lov/2020-01-01-1",
    '<section class="section" data-name="kap1"><h2>Kapittel 1</h2>'
    '<article class="legalArticle" data-name="§1"><h3>§ 1.<sup class="footnotereference"><a href="#f">1</a></sup></h3>'
    '<article class="legalP">Første ledd, jf. <a href="lov/x">lov § 4-1</a>, gjelder.</article>'
    '<article class="footnote" data-name="1"><span class="footnoteLabel">1</span> Trer i kraft når Kongen bestemmer.</article>'
    '<article class="legalP">Annet ledd etter noten.</article></article>'
    '<article class="legalArticle" data-name="§2B"><article class="legalP">I annen lov:</article>'
    '<article class="futureLegalArticle" data-name="§9">Ny sats gjelder.</article></article></section>'
    '<section class="section" data-name="vedlegg"><h2>Vedlegg</h2><article class="defaultP">Fentanyl</article>'
    '<article class="legalArticle" data-name="§1">Vedleggets paragraf.</article></section>')
with tempfile.TemporaryDirectory() as _d:
    _f = Path(_d) / "t.xml"
    _f.write_text(_page, encoding="utf-8")
    _t = lovdata.get_law_text(_f, "§ 1")
    check("footnote and the text after it are kept",
          ("Trer i kraft når Kongen" in _t, "Annet ledd etter noten" in _t, "I annen lov" in _t), (True, True, False))
    check("repeated name is announced", _t.startswith("MERK: §1 finnes 2 steder"), True)
    check("pinpoint and letter case", "I annen lov" in lovdata.get_law_text(_f, "§ 2 b annet ledd bokstav c"), True)
    check("not found", isinstance(lovdata.get_law_text(_f, "§ 7"), lovdata.ProvisionNotFound), True)
check("split_pinpoint", [lovdata.split_pinpoint(x) for x in ("§ 14-9 (2)", "§ 14-12 B", "14-9", "emkn art 8")],
      [("§ 14-9", "(2)"), ("§ 14-12 B", ""), ("14-9", ""), ("emkn art 8", "")])
check("provisions", [n for n, c in lovdata._provisions(_page) if lovdata._plain(c)],
      ["§1", "§2B: ny/endret §9 i en annen lov", "§2B", "vedlegg/annet etter §2B", "§1"])
check("a link inside a phrase", "jf. lov § 4-1, gjelder" in lovdata._plain(_page), True)
_idx = {"x": {"dokid": "NL/lov/2020-01-01-1", "title": "Lov om test", "titleShort": "Testloven"}}
check("references", [lovdata.resolve_ref(_idx, x)[:2] for x in (
    "lov 1. januar 2020 nr. 1", "lov 1. jan. 2020 nr. 1 § 2", "testloven § 2", "LOV-2020-01-01-1-§2",
    "https://lovdata.no/dokument/NL/lov/2020-01-01-1/KAPITTEL_4", "https://lovdata.no/dokument/NL/lov/2020-01-01-1/emkn/a8")],
    [("x", None), ("x", "§ 2"), ("x", "§ 2"), ("x", "§2"), ("x", "kap4"), ("x", "emkn/a8")])

_amend = ('<html><body><header></header><main><article class="legalArticle" data-name="§1"><article class="legalP">Egen paragraf.</article></article>'
          '<article class="legalArticle" data-name="§17"><article class="document-change" data-document="lov/1991-07-04-47">'
          '<article class="futureLegalArticle" data-name="§26">Mekling.</article><article class="futureLegalArticle" data-name="§1">Fremmed.</article>'
          '</article></article></main></body></html>')
with tempfile.TemporaryDirectory() as _d:
    _f = Path(_d) / "t.xml"
    _f.write_text(_amend, encoding="utf-8")
    _t = lovdata.get_law_text(_f, "§ 26")
    check("another law's paragraph says so", ("IKKE §26 i denne loven" in _t, "NL/lov/1991-07-04-47" in _t), (True, True))
    check("the law's own paragraph wins", ("Egen paragraf" in lovdata.get_law_text(_f, "§ 1"), "IKKE" in lovdata.get_law_text(_f, "§ 1")), (True, False))
    check("nearest paragraphs on a miss", "§17" in lovdata.get_law_text(_f, "§ 17-3"), True)
check("bullets and drawn numbers", lovdata._html_to_text('<ul><li><p>ved sikt;</p></li></ul><ol type="a"><li><p>x</p></li><li data-name="q."><p>y</p></li></ol>'),
      "- ved sikt;\na. x\nq. y")
check("table rows keep empty cells", lovdata._html_to_text("<table><tr><td></td><td>A<br/>a</td><td>B</td></tr><tr><td>x</td><td>1</td><td>2</td></tr></table>"),
      " | A a | B\nx | 1 | 2".strip(" "))
check("search text: exponent, soft hyphen", lovdata._plain("20 m<sup>2</sup> radio\xadkommunikasjon"), "20 m² radiokommunikasjon")
check("a document without paragraphs is searched", [n for n, _ in lovdata._provisions("<header></header><p>Styrbord</p>")], ["hele dokumentet (uten paragrafer)"])
check("not in force", [lovdata.not_in_force(x) for x in ("Kongen bestemmer", "2006-01-01", "2999-01-01", "")], [True, False, True, False])
check("pending amendments", lovdata.pending_changes("**Endres** ved lov 18 des 2026 nr. 90 (i kraft 1 jan 2027)."), ["Endres ved lov 18 des 2026 nr. 90 (i kraft 1 jan 2027)"])
check("VERSION is the plugin's", lovdata.VERSION, __import__("json").loads(
    (Path(__file__).resolve().parents[2] / "plugins/lovdata-api/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"])

if failures:
    print("\n%d failure(s)" % len(failures))
    sys.exit(1)
print("\nall passed")
