#!/usr/bin/env python3
"""Offline tests for kildesjekk's new_editions.py.

Run with `python tests/kildesjekk/test_new_editions.py`.
"""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "kildesjekk"
sys.path.insert(0, str(PLUGIN / "skills" / "kildesjekk" / "scripts"))

import new_editions as ne  # noqa: E402

failures = []


def check(name, got, want):
    ok = got == want
    print(("  ok    " if ok else "  FAIL  ") + name)
    if not ok:
        print("        got  %r\n        want %r" % (got, want))
        failures.append(name)


def rec(title, year, edition="", online=False):
    return {"title": title, "year": year, "edition": edition,
            "number": ne.edition_number(edition), "online": online,
            "publisher": "", "isbn": ""}


def years(records, surname, title, year):
    found = ne.newer(records, surname, title, year)
    return found if found is None else [r["year"] for r in found]


check("VERSION is the plugin's", ne.VERSION,
      json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"])

for statement, number in [("5. utg. [redigert av] Jan E. Helgesen", 5), ("Seventh edition", 7),
                          ("3. rev. utg.", 3), ("Sjette utgave", 6), ("Rev. ed.", None),
                          ("2010 reprint", None), ("", None)]:
    check("edition number of %r" % statement, ne.edition_number(statement), number)

graver = [rec("Alminnelig forvaltningsrett", 2015, "4. utg."),
          rec("Alminnelig forvaltningsrett", 2019, "5. utgave"),
          rec("Alminnelig forvaltningsrett", 2020, "4. utgave", online=True),
          rec("Alminnelig forvaltningsrett", 2023, "1. utgave", online=True),
          rec("Alminnelig forvaltningsrett", 2024, "6. utgave")]
check("later print edition, not the e-books' own numbering",
      years(graver, "Graver", "Alminnelig forvaltningsrett", 2019), [2024])
check("the newest edition cited", years(graver, "Graver", "Alminnelig forvaltningsrett", 2024), [])
check("only misnumbered e-books later",
      years(graver[:4], "Graver", "Alminnelig forvaltningsrett", 2019), [])

evans = [rec("International law", 2018, "Fifth edition"),
         rec("Blackstone's international law documents", 2021, "15th ed."),
         rec("International law", 2024, "Sixth edition", online=True)]
check("another book by the same editor is left out; e-book used if alone",
      years(evans, "Evans", "International Law", 2018), [2024])

brownlie = [rec("Principles of public international law", 2008, "7th ed."),
            rec("Brownlie's principles of public international law", 2019, "9th ed.")]
check("title that took up the author's name",
      years(brownlie, "Brownlie", "Principles of Public International Law", 2008), [2019])
check("colon or comma before the subtitle",
      years([rec("EU law : text, cases, and materials", 2024, "8th ed.")],
            "Craig", "EU Law, Text, Cases & Materials", 2020), [2024])
check("no such book", years(evans, "Evans", "Torts", 2001), None)
check("a later printing without edition statement is kept",
      years([rec("X", 2000), rec("X", 2005)], "Y", "X", 2000), [2005])

MARCXML = """<record xmlns="http://www.loc.gov/MARC21/slim"><leader>01234nam a2200</leader>
<controlfield tag="008">030101suuuu    xxk     o     000 0 eng d</controlfield>
<datafield tag="245"><subfield code="a">EU law :</subfield><subfield code="b">text /</subfield></datafield>
<datafield tag="250"><subfield code="a">3rd ed.</subfield></datafield>
<datafield tag="260"><subfield code="b">OUP,</subfield><subfield code="c">c2003</subfield></datafield>
</record>"""
check("a MARC record is read", ne.parse_record(ET.fromstring(MARCXML)),
      {"title": "EU law : text", "year": 2003, "edition": "3rd ed.", "number": 3,
       "online": True, "publisher": "OUP", "isbn": ""})
check("an article record is skipped",
      ne.parse_record(ET.fromstring(MARCXML.replace("nam a", "naa a"))), None)

failed, text = ne.check("Craig | EU Law")
check("a malformed line is an error, not a miss", (failed, text.split()[0]), (True, "ERROR"))

if failures:
    sys.exit("%d failing check(s): %s" % (len(failures), ", ".join(failures)))
print("all checks passed")
