# iat: how the skill is built

Issue #139. Probed and built 2026-12-29 (0.1.0: UNDT and UNAT; 0.2.0: ILOAT). The name is the
maintainer's. Not linked from kildesjekk; no Zotero route.

## Sources

Tested 2026-12-29 with the honest User-Agent, from a home connection and from the Cowork
cloud sandbox (probe run by the maintainer in Desktop): the UN and the World Bank answer
both, Triblex refuses both.

| Tribunal | Site | Findings |
|---|---|---|
| UNDT, UNAT | www.un.org/internaljustice/oaj/en (CaseLaw Portal) | No challenge. 4,425 records |
| the same | www.un.org/en/internaljustice/{undt,unat}/judgments_YYYY.shtml | Yearly lists, no challenge. Their PDFs lie in `/en/internaljustice/files/`, **which robots.txt closes**: never fetched; the user downloads, `--file` reads |
| former UN Administrative Tribunal | documents.un.org, by `AT/DEC/N` | un-doc fetches 1, 114, 1000, 1100; not 1200, 1300, 1350, 1400, 1494, 1495 |
| ILOAT | wwwex.ilo.org (Triblex) | Cloudflare challenge for scripts; opens in the built-in browser. See below |
| World Bank | tribunal.worldbank.org | No challenge; search page and PDFs work. Not built |
| Council of Europe | search.coe.int/tribunal, rm.coe.int | Both answer scripts, with full-text search over a JSON address (library `coetribunal`); www.coe.int is challenged. Not built |

- robots.txt of www.un.org: `Crawl-delay: 10`. `paced()` keeps to it from one run to the
  next with a time stamp in the cache. The portal's own paths are open.
- **Terms.** UN: download and copy for "personal, non-commercial use", no redistribution
  or compiling; so nothing from the portal lies in the repo but short cuts of markup
  with names replaced (tests). ILO (<https://www.ilo.org/rights-and-permissions>):
  publications and databases from 3 May 2023 on are CC BY 4.0 unless marked otherwise.
  The maintainer (2026-12-29) takes Triblex, which is published continually, to be
  covered by that licence.

## The portal

- Addresses: `/judgment/undt2017076`, `/judgment/2018-unat-843`, `/order/117-ny2024`,
  `/order/566-2024`. Corrected versions vary: `undt2020139corr1`, `2024-unat-1502-corr1`,
  `undt2010069-corr2`, `undt2010072-corr-1`. When the plain address gives 404, the script
  tries `corr1`, then searches for the number.
- **The cache leaves the filters out of account.** Its key holds the search words and the
  page, not dates, tribunal, type or order. A filtered search can so give the unfiltered
  answer to an earlier one (15 minutes). The form on the page repeats what it was made
  for: `answers()` compares that with what was asked, and never shows another answer.
  `page=0` and `page=00` are the first page too, with places of their own in the cache.
- **Words side by side mean OR**, whatever the site's help file says: `immunity waiver` 590,
  `immunity OR waiver` 590, `immunity AND waiver` 47. The script sends the words as they
  are, as the site does, and says so.
- `sort_by` did nothing when there were search words, so there is no such option.
- The search reads the PDFs' full text (a phrase from the body of UNDT/2020/113 found it).
- One search with brackets, OR and NOT got a 403 while simple ones went through.
- **Dates can be wrong:** UNDT/2010/009 is dated 2009, 2013-UNAT-321 is dated 2010, and
  several of UNAT's from 2010 are dated 2011. The script warns when the year does not fit the
  number.
- **The search takes other forms of the words**, in a phrase too: "waiver of immunity" gives
  2025-UNAT-1612, which has only "waiver of immunities" (live test).
- **Paging loses hits:** UNDT/2015/103 and 2015-UNAT-578, dated 2015, were on none of the pages for 2015.
- **A corrected PDF can hide behind the plain number:** the file for UNDT/2017/076 calls itself
  Corr. 1 (live test). `versions()` compares the PDF's number with the portal's.
- "Outcome Extra Text" can tell that UNAT vacated the judgment (UNDT/2017/076), though
  "Related Judgments" does not name UNAT's.
- **Coverage against the yearly lists:** every UNDT judgment of 2009 (97), and every judgment of both tribunals of 2010, 2015 and 2020
  is there, some under another date or as corrected only. Other years are not compared one by one. A first
  count by the word "judgment" gave too few: some records do not match it.
- Orders: 49. The tribunals have given thousands.

## The yearly lists

They have the column "Appeal" with UNAT's judgment, the case name with the respondent, and for UNAT the
dates of decision and of publication (2024). `case` takes the appeal from there, and searches the portal for UNAT
judgments that mention the number only when none is entered. Rows can run together
(UNDT/2015/061 and 062), so the script reads cell by cell. Numbers can carry "Corr.2" or
"bis".

## The text

- One column. `columns.py` took the signatures for a second column and put the operative
  part of 2018-UNAT-843 in the wrong order, so iat switches its column search off, as
  icl-national changes it for its own needs. It still tells footnotes by their print.
- `sections()` finds the usual headings (Facts, Submissions, Considerations, Judgment ...) and
  the dissents, to show whose words a paragraph holds. Checked on ten judgments, 2010-2024. After
  "Considerations", a heading like "The Applicant's submissions" does not count.
- A dissent becomes a part of its own (`--part 2`) only from 15 paragraphs or 4 pages
  (`pdf_text.py`); the script gives a shorter one's page.
- Some judgments are translations. 2010-UNAT-003 says "Translated from French" on its first page and
  "Original: English" on its last: `language()` reports both.
- Without a heading "Considerations", the reasoning's own headings are listed (UNDT/2010/069).

## Live test of 0.1.0 (Cowork, 29 December 2026)

All twelve questions answered, both quotations checked against the page images, nothing refused. Its seven
suggestions were followed in 0.1.1. Left: stray spaces in some words ("the A ppellant's"), and
the running head in the middle of a paragraph that crosses pages.

## Triblex (0.2.0)

- **The route.** `scripts/browser/triblex.js` runs in a Triblex tab and fetches there. The search and the entries come back as
  JSON. The judgments are PDFs only: `__tx.pdf()` returns the file in base64 with size and SHA-256, and the harness saves so long a
  result as a file in the cloud workspace (`docs/cowork-environment.md`). `iat.py add` takes the PDF from it and checks it; then the
  ordinary commands read it. Short files are filled up to 135,000 characters, a length seen to be saved.
- Considered instead: a PDF reader in the helper. The five samples are simple enough (Word's PDFs, WinAnsi and ToUnicode), but it
  would be several hundred lines and a poorer text than poppler's.
- The saving is not documented by Anthropic. If it stops, the user's own download (`--file`) is the way.
- Checked on five PDFs: 4000 (English, French), 11, 5222, LON.37. The considerations were numbered right in the three modern ones, also in
  5222, which quotes a clause 12. Old judgments have headings in capitals and no numbers.
- **A number that does not exist answers 200:** `detail` with nothing, `fullText` with "Translation not yet available.". So `pdf()` asks
  `detail` before it says which it is.
- Several words mean all of them, also with `p_and_or=OR`, which concerns the fields only.
- ICGEB is listed twice (ids 6 and 78): the helper gives the choice.

- Same-origin `fetch()` from an open Triblex page returns lists and PDFs without a
  challenge. Whether a clean browser profile gets one is not tested.
- Entry: `triblexmain.detail?p_judgment_no=4000` (organisation, date, original language, judges,
  decision, summary, keywords, extracts by consideration). It lacks the session and the complainant.
- Full text: PDF only, `triblexmain.fullText?p_lang=en&p_judgment_no=4000&p_language_code=EN` (or `FR`). Which
  language is authoritative differs, and stands in each file.
- Search: `triblexmain.showList?p_lang=en&p_and_or=AND&p_advanced=Y&p_word=%22abuse%20of%20authority%22&p_page=2`
  reads the full judgments; quotation marks give a true phrase; 20 hits a page. Also
  `p_org_id`, `p_judgment_year`, `p_session_id` (`0`: the League of Nations tribunal), `p_keyword_id`.
- League judgments are decimals without a trailing zero: LON.03 is `.03`, LON.30 is `.3`.
- robots.txt has a `Crawl-delay: 10` and does not close Triblex.

## Live test of 0.2.0 (Cowork, 29 December 2026)

All 15 questions answered. **The transfer works:** ten PDFs of 28-628 KB, each result (135,000-838,000 characters) saved as a
file and accepted by `add`. The tool's message calls it an "Error" and tells Claude to read the whole file; SKILL.md says not to.
Followed in 0.2.1:

- **Keywords.** The search form's keyword menus are filled in by a script (`triblexmain.keywordListWriterJS`), so a fetched
  form has none. The fixture came from a page saved after the scripts had run, and hid it. The helper now reads the menus
  in the open page, and asks for the form only from another page (then without keywords).
- **Hits under a keyword** have an `<h2>` around the number, and the extracts with that keyword under it: `extracts` gives them.
- **League of Nations:** the lists and entries write ".3" for LON.30; the helper dropped the point.
- **Accents in the search words** give error 400, as UTF-8 and as Latin-1. The helper says what it means.
- The pages declare iso-8859-1 in the markup but are sent as UTF-8.
- `case` says when a PDF is a corrected version (or that `get` must find out), and gives the address of the UN's list.
- A `javascript_tool` call is cut off after 45 seconds, so one function in each.
- Hits come with the newest first, so "since 2018" is read page by page; `p_judgment_year` takes one year.

## Retest of 0.2.1 (Cowork, 29 December 2026)

All ten questions answered without a workaround: 73 organisations, 831 keywords, and the filters give the expected 174, 177 and 18. Followed in 0.2.2:

- **Triblex serves Judgment 5213 (ITU) as the English 5313 (EPO).** An error for the ILO to correct, so the skill does nothing
  special about it (maintainer, 2026-12-29); `get` compares the number, as before, and now names the one the document shows.
- `detail` links only the French text of LON.30 and LON.3, though the English exists: `languageNote` says so.
- `case` prints the addresses of the language versions from the UN's list, for the user only: they lie in the folder that robots.txt closes.
- "Judgment keywords" is an extract without text; the same organisation twice is searched twice; no advice to look for hidden numbers in old judgments.

## Fixes from the first kildesjekk with iat (0.2.3, 29-30 December 2026)

- **False "0 hits".** With no hits the search form loses its boxes for tribunal, type and registry, so `answers()` could not see the filter: a filtered
  search without hits said "could not check" for ever, and an unfiltered one could get the cached empty answer to a filtered one and say "0 hits" ("Mutiso": 8).
  The page's settings (`drupal-settings-json`, `path.currentQuery`) repeat the query in every case, and `answers()` now goes by them. An empty page without them is never believed.
- **A quoted clause with the consideration's own number** (ILOAT 5222, clause 12 in consideration 12): `own_lines()` drops a numbered line inside an open quotation when one outside
  has the same number nearby. In 26 cached texts it changed only that place.
- Four searches on the same words within 15 minutes can fill the cache's places (`page` left out, `0`, `00`, `000`); then "could not check" is right.
