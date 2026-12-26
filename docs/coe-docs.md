# coe-docs: probe findings (issue #82)

Built 2026-12-26 (0.1.0): the Venice Commission's texts and the Committee of Ministers' recommendations. All probes ran from a home
connection with the honest User-Agent, and PDF text was tested with poppler 24.02. Live-tested from the Cowork cloud sandbox the same day, without a block.

## Source

Everything comes from `search.coe.int` (`contentsitename:COE_SEARCH_OTHERS`; see `docs/coe-monitoring.md` for the interface) and
`https://rm.coe.int/<CoEObjectId>` (PDF, or HTML made from the Word file). Author codes: CORP00062 Venice Commission, CORP00010
Committee of Ministers.

- **Always sort.** Without `sort`, paging through 7,885 hits gave 5,419 different documents: some rows came twice, others never. That is
  how the English text of Rec(87)3 seemed to be missing at first. Sorted by date and object id, 7,882. By relevance only one page is read.
- **Coverage, English:** every recommendation from 1979 to CM/Rec(2026)16, 734 numbers with no gap. CDL-AD 2002-2026: 20 numbers missing
  (for example (2015)021, (2016)014, (2021)013, (2022)007), and the 14 tried on the Commission's own site give 404 there too.
- **Index depth:** 14 of 16 opinions of 11,000-18,000 words were found by phrases to the end, or nearly; the two versions of the 21,000-word
  checklist were not. More than for monitoring reports, but not to be relied on past some 13,000 words.
- `search.coe.int/cm` is the Committee of Ministers' own search page (`COE_SEARCH_CM`, 303,905 documents). The recommendations tried are in both.
- The Commission's own site: `www.venice.coe.int/webforms/documents/default.aspx?pdffile=CDL-AD(2016)007-e` leads to
  `docs-venice.coe.int/api/Document` (200). The newest are not there (404 for those of December 2026). The lists and `?pdf=` gave 502.
- **PACE** is not in the index, apart from the Committee's replies; `pace.coe.int` and `assembly.coe.int` are challenged (403).

## Traps

- Before 2007 the number is `Rec(87)3`, `Rec(2006)2`; from 2007 `CM/Rec(2010)5`. The text itself says "No. R (87) 3" until 2000. Resolutions: `Res(77)31`.
- A number can have several documents: booklets by other departments (CORP00136 and others), translations, `-rev`, `rev2-cor`, `-e`/`-f`.
- **"Replaced" stands in the title of only 8 of 734.** `later` reads the later recommendations that cite the number and have the word
  "replace", and quotes the sentence. Wordings seen: "which replaces Recommendation ...", "replaces the above-mentioned Recommendation", "has prompted
  the replacement of", "Replaces by the text of the present recommendation:" with a list. The oldest one that says so is the replacement; newer
  ones can be telling of it (Rec(97)5: replaced by CM/Rec(2019)2, retold in three later ones).
- Explanatory memoranda: `ExpRec(97)20` for old ones, `CM(2022)43-addfinal` with the recommendation's number in the title for new ones.
  Versions without `final` are drafts. That of the 2006 Prison Rules is called "Commentary".
- `CoEGeographyId` is empty for 476 of 2,253 CDL-AD papers, so `--state` also looks in the title. Kosovo is `SRB-RS-KM`.
- The date in the database is the adoption for recommendations, but the filing for Venice Commission papers, and years later for translations.
  `--since` therefore also counts the year of the number.
- rm.coe.int's HTML has endnotes (`_edn`) as well as footnotes, and a `<title>`; `coe_html.py` handles both since then.

## Numbers in a recommendation

A recommendation has numbered points and an appendix whose numbers can begin again under each heading, so there is no main series to find.
`points` lists every label with its part and heading, and `para` shows all that match. Checked on 48 recommendations of 1981-2026: two are scans, five have no
numbers, and the rest came out in order. Known imperfections: a footnote "1." in an old PDF can be listed as a point, and
one number was skipped in Rec(2001)17 (19). Venice Commission texts use the ordinary paragraph finder (of 45 random ones, three lacked one number each).

## Live test in Cowork (2026-12-26, 0.1.0)

Fixed in 0.1.1: rules with a letter (16A, 53A) counted as part of the rule before; checklist questions given the number of the paragraph above; footnotes lost or
added to the last paragraph; the 2006 memorandum offered for the 2020 rules without a warning. Not to be fixed: the Venice Commission has two
wordings of the 2025 Checklist, one at rm.coe.int (Word, seemingly the newer) and one on its own site (PDF). `get` says that they can differ.

## Decisions

- Scope as decided for the second skill (maintainer, 2026-12-26): the Venice Commission and the recommendations. Pre-1979 resolutions came along
  at no cost, since they have the same form; ResDH are left to hudoc.
- Live only, no snapshot. Test fixtures are invented.
- Not built: Zotero items; a link from kildesjekk (a separate step, on the maintainer's request).
