#!/usr/bin/env python3
"""Offline regression tests for the MTDSG status header and the Zotero item
built from it, on saved status texts (the first 6000 characters, all that
parse_status_text reads; fetched 2026-12-14):

  I-1, I-3    no ENTRY INTO FORCE line (I-3), not registered in the UNTS,
              notes citing other instruments' UNTS volumes (I-3's note 2:
              Japan's declaration, vol. 188, p. 137, once taken for the
              Statute's own citation)
  IV-4        ICCPR, the ordinary header
  XXIII-1     VCLT
  XXVI-9      TPNW, a volume with no page yet
  III-11,     NOT YET IN FORCE line: the one positive sign that a treaty is
  IV-2-a      not in force
  X-7-a       in force, its ENTRY INTO FORCE line quoting "is not yet in force"

Run: python tests/untc/test_status_header.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["UNTC_CACHE_DIR"] = tempfile.mkdtemp()
HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[1] / "plugins" / "untc" / "skills" / "untc"
sys.path.insert(0, str(SKILL / "scripts"))
import untc  # noqa: E402
import zotero_treaty as zt  # noqa: E402

untc._fetch_repo_index = lambda: None   # offline
TODAY = "2026-12-14"
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def status(ref):
    return untc.parse_status_text((HERE / "fixtures" / "status" / f"{ref}.txt").read_text(encoding="utf-8"))


def cite(m):
    return m.get("unts_volume"), m.get("unts_page"), m.get("registration_number"), m.get("unts_source")


print("status document URLs")
check("chapter XI in Volume I", "/Volume%20I/Chapter%20XI/" in untc.url_mtdsg_status(untc.MTDSGRef.parse("XI-B-18")),
      True)
check("chapter XII in Volume II (Volume I answers 302)",
      "/Volume%20II/Chapter%20XII/" in untc.url_mtdsg_status(untc.MTDSGRef.parse("XII-1")), True)

print("parse_status_text")
i3 = status("I-3")
check("I-3: no citation from the notes", cite(i3), (None, None, None, None))
check("I-3: no entry into force, no not-yet-in-force", (i3.get("entry_into_force"), i3.get("not_yet_in_force")),
      (None, None))
check("I-3: header date as printed", i3.get("date"), "24 October 1945")
i1 = status("I-1")
check("I-1: no citation", cite(i1), (None, None, None, None))
check("I-1: entry into force", i1["entry_into_force"][:15], "24 October 1945")
check("I-1: date of signature", i1["date"], "26 June 1945")
check("IV-4 (ICCPR): 999 UNTS 171, reg 14668", cite(status("IV-4")), (999, 171, "14668", "TEXT"))
check("XXIII-1 (VCLT): 1155 UNTS 331, reg 18232", cite(status("XXIII-1")), (1155, 331, "18232", "TEXT"))
check("XXVI-9 (TPNW): vol. 3370, no page", cite(status("XXVI-9")), (3370, None, "56487", "TEXT"))
for ref in ("III-11", "IV-2-a"):
    m = status(ref)
    check(f"{ref}: NOT YET IN FORCE read", (bool(m.get("not_yet_in_force")), m.get("entry_into_force")),
          (True, None))
    check(f"{ref}: not_in_force_shown", zt.not_in_force_shown(m), True)
check("III-11: signatories/parties", (status("III-11").get("signatories"), status("III-11").get("parties")),
      (20, 34))
for ref in ("I-1", "I-3", "IV-4", "XXIII-1", "XXVI-9", "X-7-a"):
    check(f"{ref}: not_in_force_shown is False", zt.not_in_force_shown(status(ref)), False)

# No TEXT label (or a blank one): the citation elsewhere in the header is
# still read, but marked "header"; never one from the notes.
split = ("5. SOME CONVENTION\nGeneva, 1 May 1990\n.\nENTRY INTO FORCE: 1 June 1991, in accordance "
         "with article 9.\nREGISTRATION: 1 June 1991, No. 28000.\n"
         "United Nations, Treaty Series, vol. 1600, p. 100.\nParticipant Signature\nNotes:\n"
         "1 See vol. 1, p. 2 and 3 March 1950, No. 99.\n")
m = untc.parse_status_text(split)
check("label column split: citation marked as from the header", cite(m), (1600, 100, "28000", "header"))
notes_only = ("5. SOME CONVENTION\nGeneva, 1 May 1990\n.\nTEXT: Doc. A/1\nParticipant Signature\n"
              "Notes:\n1 See United Nations, Treaty Series, vol. 1, p. 2; 3 March 1950, No. 99.\n")
check("citation and registration only in the notes: none", cite(untc.parse_status_text(notes_only)),
      (None, None, None, None))
no_table = "5. SOME CONVENTION\nGeneva, 1 May 1990\n.\nTEXT: Doc. A/1\nNotes:\n1 Treaty Series, vol. 7, p. 8.\n"
check("notes with no participant table: none", cite(untc.parse_status_text(no_table)), (None, None, None, None))


print("build_item from the status documents alone")


def item_from(meta, **kw):
    args = dict(title="T", conclusion=zt.iso(meta.get("date") or ""), eif_text=meta.get("entry_into_force"),
                registered=bool(meta.get("registration_number")), reg_full=meta.get("registration_number"),
                depositary=zt.SG, volume=meta.get("unts_volume"), page=meta.get("unts_page"),
                lnts_volume=None, url="u", today=TODAY, not_in_force=zt.not_in_force_shown(meta))
    args.update(kw)
    return zt.build_item(**args)


it, notes = item_from(i3)
check("I-3: no UNTS citation", [k for k in ("code", "codeNumber", "pages") if k in it], [])
check("I-3: no 'not in force'", "not in force" in it["extra"], False)
check("I-3: NOTE on entry into force", any("entry into force could not be determined" in n for n in notes), True)
it, notes = item_from(status("IV-4"), reg_full="I-14668")
check("IV-4: 999 UNTS 171", (it["code"], it["codeNumber"], it["pages"], it["dateEnacted"]),
      ("UNTS", "999", "171", "1976-03-23"))
check("IV-4: registration", "UN registration no.: I-14668" in it["extra"], True)
it, notes = item_from(status("XXVI-9"), reg_full="I-56487")
check("XXVI-9: volume, no page, a NOTE", (it["codeNumber"], "pages" in it, notes),
      ("3370", False, ["UNTS vol. 3370 has no page for this treaty yet"]))
it, notes = item_from({"entry_into_force": ". The Agreement was extended until 11 April 1998",
                       "registration_number": "1"})
check("registered, garbled EIF (XIX-36): 'add it by hand' NOTE, no status",
      ("status:" in it["extra"], any("could not be read" in n for n in notes)), (False, True))
it, notes = item_from(status("III-11"))
check("III-11: status not in force", "status: not in force (as of 2026-12-14)" in it["extra"], True)
check("III-11: no notes", notes, [])


print("item_for_ref (status, index and UNTS search mocked)")
INDEX = {"treaties": [
    {"ref": "I-1", "title": "Charter of the United Nations (deposited in the archives of the Government of "
     "the United States of America)", "place_date": "San Francisco, 26 June 1945"},
    {"ref": "I-3", "title": "Statute of the International Court of Justice (deposited in the archives of the "
     "Government of the United States of America)", "place_date": "San Francisco, 24 October 1945"},
    {"ref": "IV-4", "title": "International Covenant on Civil and Political Rights",
     "place_date": "New York, 16 December 1966"},
    {"ref": "V-99", "title": "Split Convention", "place_date": "Geneva, 1 May 1990"},
]}
untc.load_index = lambda: INDEX
TEXTS = {"V-99": split}
untc.fetch_status = lambda ref, **kw: dict(
    untc.parse_status_text(TEXTS.get(ref.slug) or (HERE / "fixtures" / "status" / f"{ref.slug}.txt")
                           .read_text(encoding="utf-8")),
    details_url=f"https://treaties.un.org/x?mtdsg_no={ref.slug}")
ROWS = {"International Covenant on Civil and Political Rights":
        [{"reg": "I-14668", "objid": "0" * 16, "title": "International Covenant on Civil and Political Rights"}],
        "Split Convention": [{"reg": "I-28000", "objid": "1" * 16, "title": "Split Convention"}]}
untc.unts_find = lambda title, limit=10: (None, None, ROWS.get(title, []))
DETAILS = {"1" * 16: {"unts_volume": 1600, "unts_page": 100}}
untc.unts_details = lambda objid, **kw: DETAILS.get(objid, {})

it, notes, src = zt.item_for_ref("I-3", today=TODAY)
check("I-3: no citation", [k for k in ("code", "codeNumber", "pages") if k in it], [])
check("I-3: concluded 26 June 1945, in force 24 October 1945",
      ("available-date: 1945-06-26" in it["extra"], it.get("dateEnacted")), (True, "1945-10-24"))
check("I-3: no 'not in force'", "not in force" in it["extra"], False)
check("I-3: depositary", "depositary: Government of the United States of America" in it["extra"], True)
check("I-3: falls back to the certified true copy", src["fallback_pdf"], zt.UN_CHARTER_PDF)
it, notes, src = zt.item_for_ref("I-1", today=TODAY)
check("I-1: dates", ("available-date: 1945-06-26" in it["extra"], it.get("dateEnacted")), (True, "1945-10-24"))
check("I-1: certified true copy", src["fallback_pdf"], zt.UN_CHARTER_PDF)
it, notes, _ = zt.item_for_ref("IV-4", today=TODAY)
check("IV-4: 999 UNTS 171, I-14668", (it["codeNumber"], it["pages"], "UN registration no.: I-14668" in it["extra"]),
      ("999", "171", True))
check("IV-4: no notes", notes, [])

it, notes, _ = zt.item_for_ref("V-99", today=TODAY)
check("header citation matching the UNTS record: kept, with a NOTE",
      (it.get("codeNumber"), it.get("pages"), any("matches the UNTS record I-28000" in n for n in notes)),
      ("1600", "100", True))
DETAILS["1" * 16] = {"unts_volume": 188, "unts_page": 137}
it, notes, _ = zt.item_for_ref("V-99", today=TODAY)
check("header citation contradicting the UNTS record: left out, with a NOTE",
      ("codeNumber" in it, any(n.startswith("left out UNTS vol. 1600, p. 100") for n in notes)), (False, True))
ROWS.pop("Split Convention")
it, notes, _ = zt.item_for_ref("V-99", today=TODAY)
check("header citation with no UNTS record found: left out", "codeNumber" in it, False)

# The header date stands in for the conclusion when nothing confirms it.
TEXTS["V-99"] = "5. SOME CONVENTION\nGeneva, 1 May 1990\n.\nTEXT: Doc. A/1\nParticipant Signature\n"
it, notes, _ = zt.item_for_ref("V-99", today=TODAY)
check("no EIF line, unconfirmed header date: NOTE", any("may not be the date of conclusion" in n for n in notes),
      True)


# Same title, another treaty: the 1962 AETR (XI-B-18, not in force) and the
# 1970 AETR (I-14533). Rows as UNTS Online gave them on 2026-12-14.
AETR = "European Agreement concerning the Work of Crews of Vehicles Engaged in International Road Transport (AETR)"
ROWS[AETR] = [{"reg": "I-14533", "objid": "2" * 16, "title": AETR, "concluded": "01/07/1970"},
              {"reg": "N/A", "objid": "3" * 16, "title": AETR, "concluded": "19/01/1962"}]
check("same title, other date: not matched", zt.unts_record(AETR, None, "1962-01-19")["reg"], "N/A")
check("same title, same date: matched", zt.unts_record(AETR, None, "1970-07-01")["reg"], "I-14533")
check("registration number decides when given", zt.unts_record(AETR, "14533", "1962-01-19")["reg"], "I-14533")


print("fetch_pdf for treaties not registered in the UNTS")
got = []
untc.download_pdf = lambda url, dest, **kw: (got.append(url), dest)[1]
it, notes, src = zt.item_for_ref("I-3", today=TODAY)
url, missing = zt.fetch_pdf(src, it, Path(tempfile.mkdtemp()) / "x.pdf")
check("I-3: the certified true copy, with its url", (url, missing, got), (zt.UN_CHARTER_PDF, None, [zt.UN_CHARTER_PDF]))
src["fallback_pdf"] = None
url, missing = zt.fetch_pdf(src, it, Path(tempfile.mkdtemp()) / "x.pdf")
check("no fallback: a neutral reason", (url, missing.startswith("no UNTS registration found; the text is not in "
                                                                 "the UNTS or could not be located")), (None, True))
check("no claim that registration follows entry into force", "once it is in force" in missing, False)

print("FAILED: %d" % failures if failures else "all passed")
sys.exit(1 if failures else 0)
