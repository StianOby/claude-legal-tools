#!/usr/bin/env python3
"""Regression tests for locating a treaty inside a UNTS volume PDF.

No network: the fixtures are the page text pypdf actually extracts from the
volumes named below, trimmed to the lines the matching depends on.

Run with `python tests/untc/test_locate.py`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "untc" / "skills" / "untc" / "scripts"))

import untc  # noqa: E402
untc._fetch_repo_index = lambda: None   # offline: never ask GitHub for the index
untc.recent_notifications = lambda: []   # offline: no notifications page
untc.all_mtdsg_refs = lambda: []         # offline: no full list of refs

failures = []


def check(name, got, want):
    if got == want:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s: got %r, want %r" % (name, got, want))
        failures.append(name)


# --------------------------------------------------------------------------
# Volume 15 (1948): the contents page for section II carries "No. 102." close
# enough to the top of the page that a 200-character window matches it, 300
# pages before the Chicago Convention itself. Before this was fixed,
# `text --vol 15 --reg 102` returned PDF pages 8-11 - a contents snippet.
# --------------------------------------------------------------------------

V15 = [
    "UTNONATIONS UNIES\nTreaty Series\nVOLUME 15\n",
    "Treaties and international agreements registered\nVOLUME 15 1948 L Nos. 225-244\n"
    "TABLE OF CONTENTS\nI\nPage\nNo. 225. Union of Burma:\nDeclaration ............ 1\n",
    "Traites et accords internationaux enregistris\nTABLE DES MATIERES\n"
    "No 225. Union de Birmanie:\nDeclaration ............ 1\n",
    "IV United Nations - Treaty Series 1948\nPage\nNo. 230. Poland and Bulgaria:\n"
    "Agreement concerning cultural co-operation ............ 123\n"
    "No. 231. Poland and Hungary:\nAgreement ............ 145\n",
    # the page that used to be returned as the treaty text
    "VIII United Nations - Treaty Series 1948\nII\nTreaties and international agreements\n"
    "filed and recorded from 5 April 1948 to 21 June 1498\n"
    "No. 102. Afghanistan, Australia, Belgium, Bolivia, Brazil, etc.:\n"
    "Convention on International Civil Aviation. Signed at Chicago, on\n"
    "7 D ecem ber 1944 ........................................\n"
    "No. 103. Switzerland and International Labour Organisation:\n"
    "Procs-verbal ............ 397\n",
    "Treaties and international agreements\nfiled and recorded\n",
    "",
    # printed p. 295, no folio of its own (half-title)
    "No. 102\nAFGHANISTAN, AUSTRALIA, BELGIUM,\nBOLIVIA, BRAZIL, etc.\n"
    "Convention on International Civil Aviation. Signed at Chi-\ncago, on 7 December 1944\n",
    "296 United Nations -Treaty Series 1948\nNo. 102. CONVENTION1 ON INTERNATIONAL CIVIL AVI-\n"
    "ATION. SIGNED AT CHICAGO, ON 7 DECEMBER 1944\nPREAMBLE\n",
    "1948 Nations Unies - Recueil des Traitds 297\nArticle 1\nThe contracting States recognize\n",
    "298 United Nations -Treaty Series 1948\nArticle 2\nFor the purposes of this Convention\n",
    "",
    "No. 103\nSWITZERLAND\nand\nINTERNATIONAL LABOUR ORGANISATION\n",
]

print("volume 15 / No. 102 (Chicago Convention)")
check("the section II contents page is recognised as contents",
      untc._is_contents_page(V15[4]), True)
check("the half-title is not",
      untc._is_contents_page(V15[7]), False)
check("locate_in_volume skips the contents and finds the half-title",
      untc.locate_in_volume(V15, "102"), (7, 12))
check("printed folio read off a verso running head",
      untc.printed_page_of(V15[8]), 296)
check("printed folio read off a recto running head",
      untc.printed_page_of(V15[9]), 297)
check("a contents page has no folio",
      untc.printed_page_of(V15[4]), None)
check("printed p. 295 extrapolates back onto the half-title",
      untc.index_for_printed_page(V15, 295), 7)

# The contents parse loses the page column for No. 102 and reads the date at
# the end of another entry as a page, which used to send 15 UNTS 295 to the
# last entry with a page at or below it.
V15_TOC = [
    {"reg": "225", "title": "Union of Burma: Declaration", "page": 1, "annex": ""},
    {"reg": "230", "title": "Poland and Bulgaria", "page": 123, "annex": ""},
    {"reg": "243", "title": "United States of America and Finland", "page": 273, "annex": ""},
    {"reg": "102", "title": "Afghanistan, Australia ...: Convention on International Civil Aviation",
     "page": None, "annex": ""},
]
hit = untc._resolve_page(V15, V15_TOC, 295)
check("15 UNTS 295 resolves to No. 102, not to the contents' No. 243",
      hit and hit["reg"], "102")
check("the source of the answer is reported", hit and hit["via"], "running-head")
check("the disagreement with the contents is surfaced",
      bool(hit and hit.get("warning")), True)
check("the title comes from the contents entry",
      hit and hit["title"].startswith("Afghanistan"), True)

# --------------------------------------------------------------------------
# Volume 999 (1976): OCR reads the ICCPR's half-title "No. 14668" as
# "lo. 14668", so a literal "No." match finds nothing at all.
# --------------------------------------------------------------------------

V999 = [
    "170 United Nations - Treaty Series 1976\nNo. 14667. MULTILATERAL\nFinal article\n",
    "lo. 14668\nMULTILATERAL\nInternational Covenant on Civil and Political Rights.\n"
    "Adopted by the General Assembly of the United Nations on 16 December 1966\n",
    "172 United Nations - Treaty Series 1976\nNo. 14668. INTERNATIONAL COVENANT ON CIVIL\nAND POLITICAL RIGHTS\n",
]

print("volume 999 / No. 14668 (ICCPR), half-title mangled by OCR")
check("the mangled half-title still matches",
      untc._opens_with_reg(V999[1], "14668"), True)
check("locate_in_volume finds it", untc.locate_in_volume(V999, "14668"), (1, 3))
check("999 UNTS 171 resolves to No. 14668, not the preceding No. 14667",
      untc._resolve_page(V999, [], 171)["reg"], "14668")

# --------------------------------------------------------------------------
# Vol. 2173: heads "Volume 2173, A-27531", no folio in the text layer. The
# contents leave Annex A out, so they must not answer for its pages.
# --------------------------------------------------------------------------
print("volumes without folios")


def unfolioed(reg_at, n):
    """n pages; reg_at = {printed page: ("I"|"A", reg)}, offset 5."""
    out, cur = ["TABLE OF CONTENTS\nTABLE DES MATIERES", "", "", "", "", ""], None
    for p in range(1, n + 1):
        if p in reg_at:
            cur = reg_at[p]
            out.append("Volume 2173, %s-%s\nNo. %s. Multilateral" % (*cur, cur[1]))
        else:
            out.append("Volume 2173, %s-%s\ntext" % cur)
    return out


NOFOLIO = unfolioed({1: ("I", "38153"), 7: ("I", "38154"), 20: ("1", "38157"), 30: ("A", "27531")}, 40)
NOFOLIO_TOC = [{"reg": r, "page": p, "annex": "", "title": "T" + r} for r, p in
               (("38153", 1), ("38154", 7), ("38157", 2))]   # 38157: page misread
check("offset", untc.offset_from_contents(NOFOLIO, NOFOLIO_TOC), (5, 2, 3))
hit = untc._resolve_page(NOFOLIO, NOFOLIO_TOC, 35)
check("Annex A page", (hit["reg"], hit["annex"], hit["pdf_page"], hit["via"]), ("27531", "A", 41, "contents-offset"))
check("Part I page, I read as 1", untc._resolve_page(NOFOLIO, NOFOLIO_TOC, 25)["reg"], "38157")
check("one entry only: with a warning", "warning" in untc._resolve_page(NOFOLIO, NOFOLIO_TOC[:1], 35), True)
check("no usable contents: no answer", untc._resolve_page(NOFOLIO, [], 35), None)
check("page past the end: no answer", untc._resolve_page(NOFOLIO, NOFOLIO_TOC, 999), None)
check("page past the end, volume with folios", untc._resolve_page(V15, V15_TOC, 9999), None)

print("names that fit several treaties")


def pick(q, titles):
    hits = [(150 if t.lower().startswith(q.lower()) else 100, {"ref": str(i), "title": t}) for i, t in enumerate(titles)]
    top = untc.pick_title(untc._norm_query(q), sorted(hits, key=lambda h: -h[0]))[0]
    return top and top["title"]


check("Vienna Convention: ask", pick("Vienna Convention", ["Vienna Convention on Consular Relations",
      "Vienna Convention on the Law of Treaties"]), None)
check("two treaties with the same title: ask", pick("Convention on Road Traffic", ["Convention on Road Traffic"] * 2), None)
check("a convention and its protocol", pick("Convention on the Rights of the Child", [
      "Convention on the Rights of the Child", "Optional Protocol to the Convention on the Rights of the Child"]),
      "Convention on the Rights of the Child")

print("UNTS hits that are in the MTDSG index")
check("ref found by title", untc.mtdsg_refs_of(
    [{"objid": "x", "reg": "I-8791", "title": "Protocol relating to the Status of Refugees", "type": "Open Multilateral"},
     {"objid": "y", "reg": "I-1", "title": "Other", "type": "Bilateral"}],
    {"treaties": [{"ref": "V-5", "title": "Protocol relating to the Status of Refugees"}]}), {"x": "V-5"})
check("signature page 'In the name of'", untc._is_signature_page(
    "In the name of Afghanistan:\nAu nom de l'Afghanistan:\nIn the name of Albania:\nAu nom de l'Albanie:"), True)

# --------------------------------------------------------------------------
# A page number cannot exceed the last folio printed in the volume: an entry
# reading "Signed at Paris, on 6 March 1946" must not yield page 1946.
# --------------------------------------------------------------------------

print("contents page-column sanity")
check("the volume's last folio is found", untc.max_printed_page(V15), 298)

print()

# Audit of 25 December 2026. Vol. 2375: the number stands in every page's head,
# with the page number above it on odd pages.
V2375 = ["Volume 2375, A-24010\n234\n1\nNo. 24010. International Fund", "235\nVolume 2375, A-24631\n1\nNo. 24631. Multilateral\nCONVENTION ON THE PHYSICAL PROTECTION",
         "Volume 2375, A-24841\n236\n1\n[ ENGLISH TEXT ]", "237\nVolume 2375, A-24841\nOPTIONAL PROTOCOL TO THE CONVENTION", "Volume 2375, A-24841\n238\n",
         "239\nVolume 2375, A -2 5160\n1\nNo. 25160. Fund"]
check("page number above the head", [untc.printed_page_of(p) for p in V2375[:5]], [234, 235, 236, 237, 238])
check("the head's number, split by the OCR", untc.volume_head(V2375[5]), ("A", "25160"))
check("the page is the OPCAT's, not the heading's before it", untc._reg_at_index(V2375, 3), "24841")
check("found by its heads", untc.locate_in_volume(V2375, "24841"), (2, 5))
_note = "Volume 2375, A-24841\n%s\nRegistration with the Secretariat of the United Nations: ex officio\n%d"
_acts = [_note % ("No. 24841. Multilateral\nDECLARATION UNDER ARTICLE 22", 236), _note % ("OPTIONAL PROTOCOL", 237), "Volume 2375, A-24841\nArticle 1\n238"]
check("an action begins at its own registration note", [untc.action_start(_acts, 0, k) for k in (0, 1, 2)], [0, 1, 0])
check("aliases", [untc.ALIASES[k] for k in ("cisg", "ccw", "cwc", "bbnj", "moon treaty", "1967 protocol")],
      ["X-10", "XXVI-2", "XXVI-3", "XXI-10", "XXIV-2", "V-5"])
check("escaped twice", untc._twice("St. John&amp;#39;s"), "St. John's")


class Page:
    BITS = [("under article 41", 10.0), ("46", 6.5), ("\n", 10.0), ("FRANCE", 10.0), ("21,22", 6.5), ("\nIn 1998", 10.0), (" 2", 10.0)]

    def extract_text(self, visitor_text=None):
        for t, size in self.BITS:
            if visitor_text:
                visitor_text(t, None, [1, 0, 0, 1, 0, 0], None, size)
        return "".join(t for t, _ in self.BITS)


check("small numbers are notes", untc._page_with_notes(Page()), "under article 41[fn 46]\nFRANCE[fn 21][fn 22]\nIn 1998 2")

if failures:
    print("%d failing check(s): %s" % (len(failures), ", ".join(failures)))
    sys.exit(1)
print("all checks passed")
