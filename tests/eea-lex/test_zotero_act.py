#!/usr/bin/env python3
"""Offline tests for scripts/zotero_act.py (no network): the Zotero item for
the Norwegian text of an EU act in the EEA Supplement, against the
EØS-tillegget items in the group library "Norsk henvisningsstandard for
rettsvitenskapelige tekster – eksempler" (docs/zotero-ready.md).
Run: python tests/eea-lex/test_zotero_act.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["EEA_LEX_CACHE_DIR"] = tempfile.mkdtemp()
SKILL = Path(__file__).resolve().parents[2] / "plugins" / "eea-lex" / "skills" / "eea-lex"
sys.path.insert(0, str(SKILL / "scripts"))
import eea_lex as el  # noqa: E402
import zotero_act as za  # noqa: E402
import zotero_rdf  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


print("Supplement label")
check("pages", za.parse_label("Legal act in Norwegian: EEA Suppl. No 46, 19.7.2018, p. 6-93"),
      {"number": "46", "date": "2018-07-19", "pages": "6-93"})
check("one page", za.parse_label("Legal act in Norwegian: EEA Suppl. No 26, 24.4.2025, p. 437")["pages"], "437")
check("no Supplement reference", za.parse_label("Legal act in Norwegian"), None)

print("from the Norwegian title")
TITLES = {
    # title: (date, legislative body, short title), CELEX
    "Europaparlaments- og rådsforordning (EU) 2016/679 av 27. april 2016 om vern av fysiske personer":
        (("2016-04-27", "EP, CONSIL", "forordning 2016/679"), "32016R0679"),
    "Rådsforordning (EF) nr. 1/2003 av 16. desember 2002 om gjennomføring av konkurransereglene":
        (("2002-12-16", "CONSIL", "forordning 1/2003"), "32003R0001"),
    "Europaparlaments- og rådsdirektiv 2004/38/EF av 29. april 2004 om unionsborgeres":
        (("2004-04-29", "EP, CONSIL", "direktiv 2004/38"), "32004L0038"),
    "Europaparlaments- og rådsbeslutning nr. 1110/94/EF av 26. april 1994 om det fjerde rammeprogram":
        (("1994-04-26", "EP, CONSIL", "beslutning 1110/94"), "31994D1110"),
    "Kommisjonsvedtak 98/519/EF av 17. juni 1998 om ei felles teknisk forskrift om terminalar":
        (("1998-06-17", "COM", "vedtak 98/519"), "31998D0519"),
    # no number in the title: from the CELEX number
    "Rådsvedtak av 3. oktober 2002 om fastsettelse av malen for sammendrag":
        (("2002-10-03", "CONSIL", "vedtak 2002/813"), "32002D0813"),
    "Kommisjonens gjennomføringsforordning (EU) nr. 751/2012 av 16. august 2012 om retting av forordning (EU) nr. 1":
        (("2012-08-16", "COM", "forordning 751/2012"), "32012R0751"),
    "Delegert kommisjonsforordning (EU) 2023/707 av 19. desember 2022 om endring av forordning (EF)":
        (("2022-12-19", "COM", "forordning 2023/707"), "32023R0707"),
    "Kommisjonsrekommandasjon (EU) 2017/948 av 31. mai 2017 om bruk av verdier":
        (("2017-05-31", "COM", "rekommandasjon 2017/948"), "32017H0948"),
}
for title, ((date, body, short), celex) in TITLES.items():
    check(title[:50], (za.act_date(title), za.legislative_body(title), za.short_title(title, celex)),
          (date, body, short))

print("written standard")
check("bokmål", za.written_standard((FIX / "translation_32003R0001-NO_pages.txt").read_text(encoding="utf-8")), "nb-NO")
check("nynorsk", za.written_standard((FIX / "translation_32011R0492-NO_pages.txt").read_text(encoding="utf-8")), "nn-NO")

print("item as the group library's GDPR (EØS-tillegget 2018 nr. 46 s. 6-93)")
fs = el.parse_factsheet((FIX / "factsheet_32016r0679.html").read_text(encoding="utf-8"),
                        "https://www.efta.int/eea-lex/32016r0679")
entry = next(d for d in fs["documents"] if d["flag"] == "no")
link = el.translation_link(fs, "NO")
url = "https://www.efta.int/sites/default/files/documents/legal-texts/eea/other-legal-documents/" \
      "translated-acts/norwegian/n32016R0679.pdf"
item = za.build_item(fs, entry, link, url, "nb-NO")
check("item", {k: v for k, v in item.items() if k != "nameOfAct"}, {
    "itemType": "statute",
    "code": "EØS-tillegget til EU-tidende 2018",
    "codeNumber": "46",
    "dateEnacted": "2016-04-27",
    "pages": "6-93",
    "url": url,
    "shortTitle": "forordning 2016/679",
    "language": "nb-NO",
    "extra": "Legislative Body: EP, CONSIL\navailable-date: 2018-07-19\nCELEX: 32016R0679",
})
check("full title, as the factsheet gives it",
      item["nameOfAct"].startswith("Europaparlaments- og rådsforordning (EU) 2016/679 av 27. april 2016 om vern"), True)
check("basename", za.basename(item), "EOS-tillegget_2018_46_6_forordning_2016-679")
check("renders as a statute", "<bib:Legislation" in zotero_rdf.build_rdf(item), True)

print()
if failures:
    print(f"{failures} failure(s)")
    sys.exit(1)
print("all ok")
