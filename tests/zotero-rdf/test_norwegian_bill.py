#!/usr/bin/env python3
"""Offline tests for shared/zotero-rdf/norwegian_bill.py.

Every `bill` in the group library fixture whose series the module knows is
rebuilt from its citation, title, date and sponsor; the result must equal the
library item apart from the URL (the library links Lovdata, the skills link
the source). The library is the canonical source (docs/zotero-ready.md).
Run: python tests/zotero-rdf/test_norwegian_bill.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "shared" / "zotero-rdf"))
import norwegian_bill as nb  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


print("library bills rebuilt from their citation")
library = json.loads((FIX / "library_items.json").read_text(encoding="utf-8"))
# Lovdata-only series, not made by any skill here.
OUT_OF_SCOPE = {"Statsrådsforedrag", "NUT"}
seen = set()
for it in library:
    if it["itemType"] != "bill" or it["code"] in OUT_OF_SCOPE:
        continue
    want = {k: v for k, v in it.items() if k not in ("url", "accessDate")}
    # An NOU's citation has its year, which the fields do not hold: take it
    # from the date (true for both library NOUs).
    cite = (f"NOU {it['date'][:4]}: {it['billNumber']}" if it["code"] == "NOU"
            else nb.citation(want))
    sponsor = (it.get("creators") or [{}])[0].get("name")
    got = nb.bill_item(cite, it["title"], it.get("date"), sponsor=sponsor,
                       short_title=it.get("shortTitle"))
    check(cite, got, want)
    seen.add(it["code"])
check("every in-scope series in the library is covered", sorted(seen),
      sorted({"Budsjett-innst. S. nr.", "Dokument", "Innst.", "Innst. O. nr.", "Innst. S. nr.", "Meld. St.",
              "NOU", "Ot.meld. nr.", "Ot.prp. nr.", "Prop.", "St.meld. nr.", "St.prp. nr."}))

print("citations as the sources write them")
cases = {
    "Prop. 71 L (2024–2025)": ("Prop.", "71 L", "Stortinget", "2024–2025"),
    "Prop. 100 LS (2024-2025)": ("Prop.", "100 LS", "Stortinget", "2024–2025"),
    "Prop. 1 S (2024–2025)": ("Prop.", "1 S", "Stortinget", "2024–2025"),
    "Ot.prp. nr. 3 (1998-99)": ("Ot.prp. nr.", "3", "Odelstinget", "1998–1999"),
    "Justis- og politidepartementet. Ot. prp. nr. 23. (1961—62)"[32:]: ("Ot.prp. nr.", "23", "Odelstinget", "1961–1962"),
    "St.prp. nr. 9 (1996-97)": ("St.prp. nr.", "9", "Stortinget", "1996–1997"),
    "Meld. St. 1 (2024–2025)": ("Meld. St.", "1", "Stortinget", "2024–2025"),
    "St.meld. nr. 42 (1999-2000)": ("St.meld. nr.", "42", "Stortinget", "1999–2000"),
    "Ot.meld. nr. 1 (2006-2007)": ("Ot.meld. nr.", "1", "Odelstinget", "2006–2007"),
    "Innst. 450 S (2023-2024)": ("Innst.", "450 S", "Stortinget", "2023–2024"),
    "Innst. 253 (2016-2017)": ("Innst.", "253", "Stortinget", "2016–2017"),
    "Innst. O. nr. 51 (1998-99)": ("Innst. O. nr.", "51", "Odelstinget", "1998–1999"),
    "Innst. O. nr. 60. (1973—74)": ("Innst. O. nr.", "60", "Odelstinget", "1973–1974"),
    "Innst. S. nr. 26 (1991-92)": ("Innst. S. nr.", "26", "Stortinget", "1991–1992"),
    "Innst. S. nr. 73 (1911)": ("Innst. S. nr.", "73", "Stortinget", "1911"),
    "Budsjett-innst. S. nr. 6 (2001-2002)": ("Budsjett-innst. S. nr.", "6", "Stortinget", "2001–2002"),
    "Budsjett-innst. S. I (1999-2000)": ("Budsjett-innst. S. nr.", "I", "Stortinget", "1999–2000"),
    "Dokument 8:269 S (2024-2025)": ("Dokument", "8:269 S", "Stortinget", "2024–2025"),
    "Dok. 8:5 S (2024–2025)": ("Dokument", "8:5 S", "Stortinget", "2024–2025"),
    "Dokument nr. 8:10 (1998-99)": ("Dokument", "8:10", "Stortinget", "1998–1999"),
    "Dokument 12:39 (2023-2024)": ("Dokument", "12:39", "Stortinget", "2023–2024"),
    "Dokument nr. 12:2 (1999-2000)": ("Dokument", "12:2", "Stortinget", "1999–2000"),
}
for cite, (code, num, body, sess) in cases.items():
    f = nb.bill_fields(cite) or {}
    check(cite, (f.get("code"), f.get("billNumber"), f.get("legislativeBody"), f.get("session")),
          (code, num, body, sess))
check("NOU 2023: 1", nb.bill_fields("NOU 2023: 1"), {"code": "NOU", "billNumber": "1"})
check("NOU 1997:19", nb.bill_fields("NOU 1997:19"), {"code": "NOU", "billNumber": "19"})
# A part keeps its letter (lovdata-zotero: nou-2001-32a -> "32 A"); a title
# after the number is not a part.
check("NOU part", nb.bill_fields("NOU 2001: 32 A"), {"code": "NOU", "billNumber": "32 A"})
check("NOU part, no space", nb.bill_fields("NOU 2001:32B"), {"code": "NOU", "billNumber": "32 B"})
check("NOU + title", nb.bill_fields("NOU 2022: 8 Ny minerallov"), {"code": "NOU", "billNumber": "8"})

# A final period goes, unless it ends an abbreviation (maintainer, 2026-12-02).
for raw, want in [
    ("Lov om endringer i straffeloven.", "Lov om endringer i straffeloven"),
    ("Endringer i matloven mv.", "Endringer i matloven mv."),
    ("Endringer i skatteloven m.m.", "Endringer i skatteloven m.m."),
    ("Om bl.a. tilsyn, jf. kap.", "Om bl.a. tilsyn, jf. kap."),
    ("Forslag fra Ola N.", "Forslag fra Ola N."),
    ("Lov om odelsretten (odelsloven).", "Lov om odelsretten (odelsloven)"),
    ("Uten punktum", "Uten punktum"),
]:
    check(f"strip_period {raw!r}", nb.strip_period(raw), want)
check("bill_item strips title and shortTitle",
      {k: nb.bill_item("NOU 2001: 1", "Hoved. – Under.", None, short_title="Hoved.").get(k)
       for k in ("title", "shortTitle")},
      {"title": "Hoved. – Under", "shortTitle": "Hoved"})
check("NOU + title I",nb.bill_fields("NOU 2022: 8 Innsyn"), {"code": "NOU", "billNumber": "8"})
for other in ("Lovvedtak 5 (2024-2025)", "Dokument 3 (2024-2025)", "G-05/2025", "Rt. 1999 s. 1"):
    check(f"not a bill series: {other}", nb.bill_fields(other), None)
try:
    nb.bill_item("Lovvedtak 5 (2024-2025)", "x", None)
    check("bill_item refuses an unknown series", False, True)
except ValueError:
    check("bill_item refuses an unknown series", True, True)

print("dates")
check("Tilråding line", nb.first_date("Tilråding fra Justis- og politidepartementet av 9. oktober 1998, godkjent"), "1998-10-09")
check("old form without dot", nb.first_date("Avgitt til Justis- og politidepartementet 27 mai 1997"), "1997-05-27")
check("no date", nb.first_date("Utredning fra et utvalg"), None)
committee = "text\n\nOslo, i næringskomiteen, den 3. juni 2025\n\n**Marianne Sivertsen Næss** | **Per Vidar Kjølmoen**"
check("committee line", nb.signed_date(committee), "2025-06-03")
check("old committee line", nb.signed_date("Oslo, i justiskomiteen,den 3. mars 1999."), "1999-03-03")
proposers = ("Referert i Stortingets møte 30. september 2024.\n\npresident\n\n30. september 2024\n\n"
             "**Peter Frølich** | **Audun Lysbakken**")
check("proposers' line", nb.signed_date(proposers), "2024-09-30")
check("a date inside a sentence is not a signature",
      nb.signed_date("vedtatt av Stortinget 21. mai 2024. Mer tekst."), None)

print("file names")
check("file_base", nb.file_base("Prop. 71 L (2024–2025)"), "Prop_71_L_2024-2025")
check("file_base NOU", nb.file_base("NOU 2022: 8"), "NOU_2022_8")

print("a letter and a supplement are part of the number")
for cite, want in (("Budsjett-innst. S. nr. 120 b (1957)", "120 b"), ("Innst. S. nr. 17 A (1965–66)", "17 A"), ("Prop. 1 S Tillegg 1 (2024–2025)", "1 S Tillegg 1"),
                   ("St.prp. nr. 1 Tillegg nr. 3 (1985–86)", "1 Tillegg 3"), ("Prop. 1 S (2024–2025) Tillegg 2", "1 S Tillegg 2"), ("Innst. S. nr. 17 (1965–66)", "17")):
    check(cite, nb.bill_fields(cite)["billNumber"], want)

print(f"\n{failures} failure(s)" if failures else "\nall ok")
sys.exit(1 if failures else 0)
