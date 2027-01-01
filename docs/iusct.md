# iusct: how the skill is built

Issue #141. Probed and built 2026-12-30 (0.1.0), merged 2026-12-31. Live test in Cowork 2026-12-31, ten tasks; fixes in 0.1.1. Linked from kildesjekk since 1.26.0 (step 11h); no Zotero route.

## Decisions (maintainer, 2026-12-30)

- The skill is called `iusct`.
- **Limit (2026-12-31):** stop at 100 documents an hour, then `--bulk` with the user's word, as in unriaa. The shared reader's 40 without a way past came from pca and the
  UN skills; iusct.com asks for nothing of the kind, and a phrase can only be checked by downloading the hits. The one-second pause stays.
- The table of cases of the Reports is read live from Cambridge's open front matter, not bundled. The volumes are
  in copyright, and copying the whole table into this repo could also touch the database right.

## Sources

Tested with the honest User-Agent, from a home connection and from the Cowork cloud sandbox (2026-12-30): both sites are open there.

| Site | State |
|---|---|
| iusct.com | Open, no login. robots.txt closes only `/wp-admin/` and one plugin file; no terms of use found on the pages checked |
| assets.cambridge.org | Front matter of single volumes, open |
| cambridge.org/core | **Not used.** Volume 40's consolidated table of cases (volumes 1-40) is behind the paywall. A direct address of its PDF turns up in web searches; it is left alone |
| italaw.com, jusmundi.com | **Not used:** robots.txt disallows ClaudeBot; italaw answers 403 |

## iusct.com (WordPress)

- `/cases/` is one page (0.6 MB) with every document: award number, title, date. 1,407 on 2026-12-30; the sitemap
  `wp-sitemap-posts-cases-1.xml` has 7 more. Kept for a day.
- A document's page has the rest: parties, arbitrators, chamber, document number, PDF. About 15 pages have no such data.
- `main-search/?awardno=&case_no=&claimant=&respondent=&documentnumber=&arbitrators=&chamber=&do_search=Search` matches parts of
  words, 15 at a time (`/main-search/page/2/`). Its `free_text_search` does not search the PDFs.
- `/?s=` searches the PDFs, 10 at a time (`/page/2/?s=`). It gives files, not documents: the file's name has the case and
  document number, and `main-search` finds the page from those.
- **Quotation marks change the number of hits, but do not make a phrase:** of 35 hits for "effective control" that could be read,
  2 had it. Hence `--check`.
- Some PDFs lie in two folders under the same file name; a hit in either belongs to the same document (`doc_of()`). Others are on no page at all (C443-Doc-132).
- A "Notification of Correction" can correct an award or an opinion: the page's arbitrators tell, the panel or one author (`corrections()`).
- An award in joint cases is listed once for each case, with the same PDF. `unique()` keeps one.
- A number with the wrong chamber (324-10199-3 for -1) finds the award with the warning ANOTHER CHAMBER (0.1.3). Run on the numbers of all 855 awards and decisions in the list: no false warning.
- In some 30 documents the title has another award number than the number field ("Final Award No 57", 46-57-2). Both are found, with a warning.

## From the Reports to a document

- Volume 34's front matter has the whole alphabetical table for volumes 1-34 (some 770 entries). In the other volumes tried
  it stops halfway. Volumes 35, 36, 37 and 39 show their own cases. Volume 40 stops before that; volume 38 gave 403.
- The table has names, not award numbers. The volume decides: the Reports follow the dates closely. `KNOWN` in `ctr.py` has
  the first and last decision found for each volume, taken from "Award No. X, reprinted in N Iran-U.S. C.T.R. P" in the Tribunal's own
  decisions, and from volume 29 on from the volumes' editorial notes. A few awards are printed out of order.
- **Measured** on 171 such citations from 84 decisions. For the 154 where a case begins on the page in the table: 124 PROBABLE MATCH, all
  right; 24 a short list with the right one, 3 a short list without it, 3 not found. For the other 17 (pinpoints, and pages that the table lacks): POSSIBLE MATCH
  in 13, of which 11 right, and 4 short lists. One of the two wrong ones is a slip in the citation (11 for 17 C.T.R. 114). The same citations gave the
  volumes' periods, so new ones may do slightly worse.
- **Opinions filed after the volume's period** are listed too (0.1.1). In the live test, 22 C.T.R. 257 gave only the award (218 ff.), while the
  dissent, filed five months later, probably begins on that very page; and A18's dissent was missing from 5 C.T.R. 251.
- `separate()` (0.1.4): two companies with similar names can have awards of the same day (*Phelps Dodge*, 217 and 218). It only adds a line; the verdict stays NOT CERTAIN.
  `get` leaves out the page of the shorter name and says so (0.1.5): it had suggested both 121 and 157 for award 218.
- CHECK THE DATE (0.1.5): a correction dated before the text it corrects. The site dates the correction to award 218 (19 March 1986) 7 April 1985. Two of the 139 corrections get it; the other (A17, DEC 37) is dated 1905.
- MISSING FROM THE LIST: an opinion or a correction of the period belongs to an award that is not listed for that period.
- A party can be written in several ways within one case ("Associates Iran", "Associates, Iran"), and the site's search matches exactly. So `documents()`
  takes the whole of each case that it finds (0.1.2). Without this, award 116 was called missing at 5 C.T.R. 198. Rare: in a random sample of 90 places it changed
  one, by a dissent.
- Looking a citation up through the site's full-text search failed in ten of ten tests.

## The PDFs

- All 24 documents in a random sample had a text layer. Most are scans read by a machine.
- Scans use pdftotext's `-layout` with the aligning spaces removed. `columns.py` breaks lines apart in pages that lie askew
  (25 loose ends against 1 in one opinion). Files with real text use `columns.py`, which knows footnotes by their print.

- Award 605 (2,521 pages) numbers its paragraphs by chapter, up to 5.1000 and more; `units()` in `iusct.py` follows them, as the shared
  reader stops at two digits after the point. Award 604 runs from 1 to 2611.
- `candidates_unquoted()` leaves out a numbered list inside quotation marks that opens with `"1.`, when the numbers stand elsewhere too: in award 314 the expert's
  terms of reference were taken for paras. 2-4. It is a wrapper in this skill, not a change in the shared `pdf_text.py`.
- **Where a phrase stands** (`passages()`, 0.1.2) replaces the shared `excerpts()` in this skill: every occurrence is shown, not one for each paragraph; the passage starts
  with its sentence, because "She alleges that" was cut off; a hit in a footnote gets the footnote's number and the paragraph with its mark, where the text has `[fn N]`.
  In scans a raised footnote mark mostly has a line of its own inside the sentence; the loose reading passes over it (`normed()`).
- Two commands can run at once: the download log and the pause between requests are shared through a lock file (`alone()`, 0.1.2).
- All of this was tested with poppler 24.02. A false CHECK THE DOCUMENT came up in none of 154 documents.

## Not built

- The Farsi texts, and the site's other documents (rules, annual reports).
- An index of award numbers to volume and page made from the Tribunal's own citations: possible, 171 came from 84 decisions.
