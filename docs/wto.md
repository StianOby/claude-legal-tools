# wto: how the skill is built

Issue #84. Probed and built 2026-12-28 (0.1.0). Not linked into kildesjekk, no
Zotero route.

## Sources

| Host | Used | Findings (28 December 2026, home connection, honest User-Agent) |
|---|---|---|
| www.wto.org | yes | No challenge. robots.txt allows all crawlers ("Claude, etc."), except some admin folders and the site search |
| docs.wto.org (Documents Online) | **no** | robots.txt: `User-agent: * / Disallow: /`. It answers without a challenge (its search page was opened once, before robots.txt was read); nothing more was tried |

**Open question for the maintainer:** should a single document that a user names be
fetched from docs.wto.org? In pca and regjeringen, a disallowed path was accepted for
lookups on a user's request (`docs/pca.md`, `docs/regjeringen.md`), but there the
rule covered some paths, here the whole host. Until decided, the script gives the
user the link and reads the download with `--file`.

**Not tested:** access from the Cowork cloud sandbox.

## What www.wto.org has

- **A missing page answers 302 to `/error/error_404.htm`, which has status 200.**
  `exists()` and `site()` tell that page from anything else; the rest is "could not
  check".
- **Case data** is in JavaScript arrays, which the case pages are drawn from:
  `/library/disputes/dispute_case_arrays_e.js` (parties, status, provisions, third
  parties), `ds_dates_array.js` (every step), `dispute_arrays_e.js` (codes for
  status, agreement, article), `/library/news/news_vars_e.js` (members' names).
  Pages are in Windows-1252. The site's own script calls the EU "European
  Communities" in disputes begun before 1 December 2009, and Türkiye "Turkey"
  before 1 June 2022; `country()` does the same.
- **Reports and citations:** `citations_e.pdf` is the Secretariat's list of all
  reports with short title and official citation, in three languages (10 March 2026:
  541 entries). `parse_citations` reads the English columns from `pdftotext -layout`
  cropped to 313 points. It has over 500 rows, and fewer than 400 recognised is an
  error. Traps: rows without a closing date, "Final Panel Report as issued to the
  parties" (Article 25 appeals), WT/L awards, "for a general citation" entries.
  Merging two rows gave DS362's report for DS611; `test_each_row_is_one_report`
  guards against it.
- **The reports' files** are in `/english/tratop_e/dispu_e/`, with no index. Names
  follow patterns: `512r_e`, `381abr_e`, `58abrw_e`, `435_441abr_e` (joined),
  `248_259_abr_e` (first and last), `135r_a_e` with `_b`, `_c` or `291r_1_e` to `_8_e`
  (in parts; for DS291 `_a_e` is Annex A, so numbers are tried first), `246_arb_e`,
  `611arb25_e`; from the first years `58abr`, `58r00`, `hormab`, `2-9`. `file_names()`
  tries them and `locate()` keeps what it finds.
- **`58r00.pdf` is a third of the report:** the findings are in `58r01`, the annexes in
  `58r02`. `locate()` reads the series as one.
- **A name can fit two documents** (`26arb.pdf`: two awards in EC – Hormones), so the
  script opens the file and passes it over when its head shows another symbol.
- **The Byrd Amendment awards** (`217arb_a_e` to `_f_e`, `234arb_a_e`, `_b_e`) look like
  parts but are one award for each complainant.
- **`2-9.pdf` holds two reports** (Gasoline: the Appellate Body's on pages 1-31, the
  panel's after it). `WITHIN` keeps them apart.
- **GATT 1947 reports:** 123 on `gt47ds_e.htm`, with date, document and whether adopted.
- **Agreements:** HTML under `/english/docs_e/legal_e/`.
- **Analytical Index** (`/english/res_e/publications_e/ai17_e/`): a PDF of case law for
  each article.

## Coverage

Every report and award on the list of 10 March 2026, looked up with `locate()` on
28-29 December 2026 (by the year of adoption, or of circulation):

| Years | On the list | On www.wto.org |
|---|---|---|
| 1996-2000 | 102 | 41 |
| 2001-2005 | 136 | 124 |
| 2006-2015 | 144 | 136 |
| 2016-2026 | 144 | 140 |
| attached to a notice of appeal (Article 25) | 3 | 3 |
| **All** | **529** | **444** |

Missing from 2001 on: DS217/14, DS384/24, DS437/16, DS108/RW and RW2, DS141/RW, DS155/10, DS160/ARB25/1, DS177/R,
DS245/RW, DS257/RW, DS277/RW, DS282/R, DS294/R, DS299/R, DS308/R, DS316/RW, DS344/RW,
DS391/R, DS577/ARB, DS591/RW, DS623/R, WT/L/616 and 625. Some can be there under a name
not found: the news page of a report (`/english/news_e/newsYY_e/..._e.htm`) links its
file, and so did 611-11_e and others come to light. The names were not guessed further.

All arbitral awards, and every file that fits more than one report, were opened, and the
symbol at the head compared. Panel and Appellate Body reports were not all opened; the
script makes the same comparison each time it reads one.

Paragraph numbers were checked in 20 reports from 1998 to 2023. The series are complete but
for one number (DS222, 7.229) and for DS529/R, whose PDF lacks the numbers in its text
(the script says so). Biotech
(DS291, 1,139 pages in eight files) runs to para. 7.3430.

## Decisions in the code

- **Why the agreements come from here and not from untc:** untc gives the text as
  registered in 1995. The WTO's pages have the amended texts (TRIPS 31*bis* from
  2017, the 2012 GPA, the TPRM of 2019) and later agreements (trade facilitation,
  fisheries subsidies), article by article. The site says that its texts lack the legal
  standing of the originals.
- **Articles are found by their headings**, not by the pages' anchors: DSU 24, GATT
  XXVIII *bis* and GATS XIV *bis* have none.
- **A paragraph's number or letter in a table cell of its own** is written as a list
  label ("(a) necessary to ..."), not as a table row with ` | `: the pages use tables to
  indent lists. Real tables keep ` | `.
- **Italics** set by the stylesheet (`web_ita`) are kept, as in hudoc.
- **Paragraph numbers:** `dotted()` takes the longest rising series of "7.53." numbers,
  with up to four digits after the point (Tobacco Plain Packaging has 7.1025), so that
  headings, the table of contents and quoted paragraphs fall out. Reports with plain
  numbers go through `pdf_text`.
- **Text** comes from `columns.py`, which marks footnotes by their print.
- **A word in the report's name that fits no report stops the search.** Passing over "RW2"
  gave the original Bananas report.
- **No full-text search across reports:** the site's search is off limits in robots.txt.
  The Analytical Index is the way to case law on an article.

## Ideas not built

Requests for consultations and other case documents (only in docs.wto.org), Add.1
annexes (some are on the site: `435_441abr_a_e.pdf`), French and Spanish, Zotero,
kildesjekk.
