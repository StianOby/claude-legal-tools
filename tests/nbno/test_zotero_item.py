#!/usr/bin/env python3
"""Offline tests for book_to_item() in scripts/zotero_book.py and the RDF the
plugin's copy of zotero_rdf.py makes from it (no network).
Run: python tests/nbno/test_zotero_item.py
"""

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "nbno" / "skills" / "nbno" / "scripts"))
import zotero_book as zb  # noqa: E402
import zotero_rdf  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


print("book_to_item")
# Eckhoff, Rettskildelære, 4. utg. (digibok_2009010704007), trimmed, plus a
# translator and an ISBN to exercise both.
book = zb.normalize_metadata({"metadata": {
    "title": "Rettskildelære",
    "titleInfos": [{"title": "Rettskildelære", "subTitle": "en innføring"}],
    "originInfo": {"issued": "1997", "edition": "4. utg.", "publisher": "Tano Aschehoug"},
    "geographic": {"placeString": "Oslo"},
    "languages": [{"code": "nob"}],
    "identifiers": {"isbn": "8251836193", "urn": "URN:NBN:no-nb_digibok_2009010704007"},
    "pageCount": 418,
    "people": [{"name": "Eckhoff, Torstein", "roles": [{"name": "cre"}]},
               {"name": "Helgesen, Jan E.", "roles": [{"name": "red"}]},
               {"name": "Oversetter", "roles": [{"name": "trl"}]}],
}})
item = zb.book_to_item(book)
check("item", item, {
    "itemType": "book",
    "title": "Rettskildelære: en innføring",
    "shortTitle": "Rettskildelære",
    "creators": [{"creatorType": "author", "firstName": "Torstein", "lastName": "Eckhoff"},
                 {"creatorType": "editor", "firstName": "Jan E.", "lastName": "Helgesen"},
                 {"creatorType": "translator", "name": "Oversetter"}],
    "edition": "4",
    "place": "Oslo",
    "publisher": "Tano Aschehoug",
    "date": "1997",
    "numPages": "418",
    "language": "nb-NO",
    "ISBN": "8251836193",
    "extra": "URN: URN:NBN:no-nb_digibok_2009010704007",
})
check("no url field", "url" in item, False)
check("newspaper issue keeps its full date",
      zb.book_to_item(zb.normalize_metadata({"metadata": {
          "title": "VG", "originInfo": {"issued": "18700817"}}}))["date"], "1870-08-17")

check("nynorsk is nn-NO, as in the group library",
      zb.normalize_metadata({"metadata": {"title": "x", "languages": [{"code": "nno"}]}}).language, "nn-NO")

check("no subtitle, no short title", "shortTitle" in zb.book_to_item(zb.normalize_metadata(
    {"metadata": {"title": "EØS-rett", "titleInfos": [{"title": "EØS-rett"}]}})), False)
# Part numbers from the nb.no survey of 2026-12-03 -> the volume field.
for part, want in [("B. 1", "1"), ("1", "1"), ("4 B", "4 B"), ("9a", "9a"), ("II", "II"), (None, None)]:
    got = zb.book_to_item(zb.normalize_metadata({"metadata": {
        "title": "Frihagens forvaltningsrett",
        "titleInfos": [{"title": "Frihagens forvaltningsrett", "partNumber": part}]}}))
    check(f"volume from part number {part!r}", got.get("volume"), want)
check("a thesis has no volume", "volume" in zb.book_to_item(zb.normalize_metadata({"metadata": {
    "title": "x", "titleInfos": [{"title": "x", "partNumber": "2"}],
    "notes": ["Avhandling (ph.d.) - Universitetet i Oslo, 2020"]}})), False)

# Titles from the nb.no survey of 2026-12-03 (main title, subtitle field).
for (main, sub), want in [
    (("Strafferett", "alminnelig del"), "Strafferett"),
    (("Øvingsoppgaver i strafferett : Veiledninger og løsningsforslag", ""), "Øvingsoppgaver i strafferett"),
    # nb.no's subtitle field wins over a split of the main title
    (("Festskrift : Misjonssambandets ungdomsforening, Oslo 75 år", "1909-1984"),
     "Festskrift : Misjonssambandets ungdomsforening, Oslo 75 år"),
    (("Krigens folkerett - eksempler", "en innføring"), "Krigens folkerett - eksempler"),
    (("Colombia: olje og menneskerettigheter", ""), "Colombia"),
    (("Krigens folkerett - eksempler fra historien", ""), "Krigens folkerett"),
    (("EØS/EU og kommunene som politisk og administrativt styringsnivå – hva kan vi lære av Danmark?", ""),
     "EØS/EU og kommunene som politisk og administrativt styringsnivå"),
    (("EF - EØS forsikring", ""), ""),
    (("H - Historie", ""), ""),
    (("Undervisningsopplegg om menneskerettigheter for 5. - 7. klasse", ""), ""),
    (("Skolenes landsforbund 1982-2007", "festskrift"), "Skolenes landsforbund 1982-2007"),
    (("EØS-avtalen i bevegelse", ""), ""),
    (("Skogn historie. 2:2", ""), ""),
]:
    check(f"short title {main[:40]!r}", zb.short_title(main, sub), want)
for raw, want in [("[Bergen]", "Bergen"), ("Oslo", "Oslo"), ("[Oslo?]", "[Oslo?]")]:
    check(f"place {raw!r}", zb._pick_place({"placeString": raw}), want)

for ids, want in [({"isbn10": ["8251836026"]}, "8251836026"),
                  ({"isbn10": ["8251836026"], "isbn13": ["9788251836029"]}, "9788251836029")]:
    check(f"ISBN from {sorted(ids)}", zb.normalize_metadata({"metadata": {"identifiers": ids}}).isbn, want)

for extent, want in [("395 s. fig.", "395"), ("VIII, 150 s.", "150"), ("VIII,518 s.", "518"), ("XIII + 242 s.", "242"),
                     ("[16], 563 s. diagr., kart", "563"), ("157 sider. 18 cm", "157"), ("350 s., [1] bl., [16] pl.", "350"),
                     # no single page number: the scan count
                     ("366, 84 s.", "401"), ("430, [108] s. ill", "401"), ("S. 65-120, 41-80", "401"),
                     ("61 bl.", "401"), ("2 b. (VIII, 392; XII, 597 s. ; 4°", "401"), (None, "401")]:
    check(f"pages from {extent!r}", zb.normalize_metadata({"metadata": {
        "physicalDescription": {"extent": extent}, "pageCount": 401}}).num_pages, want)

print("theses")


def from_notes(notes, genres=None, **md):
    return zb.book_to_item(zb.normalize_metadata({"metadata": {
        "title": "Delegering", "titleInfos": [{"title": "Delegering", "subTitle": "et kritisk bidrag"}],
        "originInfo": {"issued": "2024", "publisher": "Universitetet i Bergen", "edition": "2. utg."},
        "geographic": {"placeString": "[Bergen]"}, "languages": [{"code": "nob"}],
        "identifiers": {"isbn13": ["9788230847459"], "urn": "URN:NBN:no-nb_pliktmonografi_000034549"},
        "people": [{"name": "Røsvoll, Tarjei Ellingsen", "roles": [{"name": "aut"}]},
                   {"name": "Veileder, Ola", "roles": [{"name": "red"}]}],
        "notes": notes, "genres": genres, **md}}))


# pliktmonografi_000034549, trimmed (the group library's "Delegering")
check("ph.d. thesis", from_notes(["Sammendrag på engelsk", "Avhandling (ph.d.) - Universitetet i Bergen, 2024"],
                                 ["theses", "tekst"]), {
    "itemType": "thesis",
    "title": "Delegering: et kritisk bidrag",
    "shortTitle": "Delegering",
    "creators": [{"creatorType": "author", "firstName": "Tarjei Ellingsen", "lastName": "Røsvoll"},
                 {"creatorType": "contributor", "firstName": "Ola", "lastName": "Veileder"}],
    "thesisType": "PhD-avhandling",
    "university": "Universitetet i Bergen",
    "place": "Bergen",
    "date": "2024",
    "language": "nb-NO",
    "extra": "ISBN: 9788230847459\nURN: URN:NBN:no-nb_pliktmonografi_000034549",
})
for note, want in [
    ("Avhandling (dr.juris) - Universitetet i Tromsø, 2008.", ("Doktoravhandling (dr.juris)", "Universitetet i Tromsø")),
    ("Avhandling (dr. philos.) - Universitetet i Oslo, 1999", ("Doktoravhandling (dr. philos.)", "Universitetet i Oslo")),
    ("Masteroppgave i helsefag - Universitetet i Tromsø, 2009", ("Masteroppgave i helsefag", "Universitetet i Tromsø")),
    ("Avhandling (ph.d.) - Norges teknisk-naturvitenskapelige universitet, Institutt for fysikk, Trondheim, 2019",
     ("PhD-avhandling", "Norges teknisk-naturvitenskapelige universitet")),
    ("Avhandling (ph.d.) - Universitetet for miljø- og biovitenskap, Ås. 2012",
     ("PhD-avhandling", "Universitetet for miljø- og biovitenskap")),
    ("Avhandling (dr.polit.) Norges teknisk-naturvitenskapelige universitet, Trondheim, 2008",
     ("Doktoravhandling (dr.polit.)", "Norges teknisk-naturvitenskapelige universitet")),
    ("Hovedoppgave ved NTH, Institutt for husbyggingsteknikk høsten 1988", ("Hovedoppgave", "NTH")),
    # trade editions of a thesis are books
    ("Revidert utg. av forfatterens avhandling (dr.juris) - Universitetet i Bergen, 2008", ("", "")),
    ("Opprinnelig levert som forfatterens avhandling (dr. philos.) - Universitetet i Oslo, 1993", ("", "")),
]:
    check(f"note {note[:45]!r}", zb.thesis_from_notes([note]), want)
check("trade edition stays a book",
      from_notes(["Bygger på forfatterens avhandling (dr.juris) - Universitetet i Oslo, 2007"])["itemType"], "book")
check("genre without a thesis note: thesis, publisher as university",
      {k: v for k, v in from_notes([], ["theses"]).items() if k in ("itemType", "thesisType", "university")},
      {"itemType": "thesis", "thesisType": "Avhandling", "university": "Universitetet i Bergen"})
check("thesis renders as bib:Thesis with the university as publisher",
      all(x in zotero_rdf.build_rdf(from_notes(["Avhandling (ph.d.) - Universitetet i Bergen, 2024"]))
          for x in ("<bib:Thesis", "<foaf:name>Universitetet i Bergen</foaf:name>", "<z:type>PhD-avhandling</z:type>")),
      True)

print("normalise_id: ids, URNs and nb.no links")
HASH = "c503239b7324e32461945cf3f5074e0d"
BOOK = "digibok_2008091603027"
looked_up = []
record = {"metadata": {"title": "Jyske lov", "identifiers": {"urn": f"URN:NBN:no-nb_{BOOK}"}}}


def fake_open(req, timeout=None):
    looked_up.append(req.full_url.rsplit("/", 1)[-1])
    return io.BytesIO(json.dumps(record).encode())


real_open, zb.urllib.request.urlopen = zb.urllib.request.urlopen, fake_open
for raw in (BOOK, f"URN:NBN:no-nb_{BOOK}", f"https://www.nb.no/items/URN:NBN:no-nb_{BOOK}?page=5",
            f"https://urn.nb.no/URN:NBN:no-nb_{BOOK}"):
    check(raw[:48], zb.normalise_id(raw), BOOK)
check("none of these is looked up", looked_up, [])
for raw in (HASH, f"https://www.nb.no/items/{HASH}", f"https://www.nb.no/items/{HASH}?page=11&searchText=lov"):
    check(f"hash: {raw[:60]}", zb.normalise_id(raw), BOOK)
check("the hash is looked up", looked_up, [HASH] * 3)
record["metadata"]["identifiers"] = {}
for what, raw, want in [("not digitised", HASH, "not digitised"),
                        ("a search page", "https://www.nb.no/search?q=lov", "no item in this link"),
                        ("nonsense", "digibok", "not a canonical")]:
    try:
        zb.normalise_id(raw)
        check(what, "accepted", "refused")
    except SystemExit as e:
        check(f"{what}: refused", want in str(e), True)
zb.urllib.request.urlopen = real_open

print("RDF and Zoteus payload from the plugin's zotero_rdf.py")
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "Eckhoff_Rettskildelaere_(1997).pdf").write_bytes(b"%PDF-1.4\n")
    out = io.StringIO()
    with redirect_stdout(out):
        zotero_rdf.write_zotero_files(item, tmp, "Eckhoff_Rettskildelaere_(1997)",
                                      pdf_filename="Eckhoff_Rettskildelaere_(1997).pdf",
                                      link_url=zb.items_page_url("digibok_2009010704007"),
                                      link_title="eBok (nb.no)")
    rdf = (tmp / "Eckhoff_Rettskildelaere_(1997).rdf").read_text(encoding="utf-8")
    check("ISBN literal, not a URL", "<dc:identifier>ISBN 8251836193</dc:identifier>" in rdf, True)
    check("translators under z:translators", "<z:translators>" in rdf, True)
    check("PDF attached", "<prism:fileName>Eckhoff_Rettskildelaere_(1997).pdf</prism:fileName>" in rdf, True)
    check("web link", "<dc:title>eBok (nb.no)</dc:title>" in rdf, True)
    check("no notice", "PDF NOT ATTACHED" in out.getvalue(), False)
    payload = json.loads((tmp / "Eckhoff_Rettskildelaere_(1997).zotero.json").read_text(encoding="utf-8"))
    check("payload web link url", payload["web_link"]["url"],
          "https://www.nb.no/items/URN:NBN:no-nb_digibok_2009010704007")

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
