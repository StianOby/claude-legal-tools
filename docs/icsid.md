# icsid: maintainer notes

Issue [#70](https://github.com/StianOby/claude-legal-tools/issues/70). Built as
0.1.0 (2026-12-22). The decisions below were made by the maintainer the same day,
before the build.

## What it is for

Cases at the International Centre for Settlement of Investment Disputes: find a
case by party, number or treaty, read its data and document list, read an award
or decision by paragraph, and cite it. `pca` covers investor-state cases only when
the PCA administers them.

## Probe findings (2026-12-22, residential IP, honest User-Agent)

The Cowork cloud sandbox gets the same answers from both hosts (live test,
2026-12-22). The root of icsidfiles.worldbank.org gives 403, the PDFs do not.

- **Access:** all pages and PDFs answered 200 with no challenge, about 130
  requests. robots.txt has no rule against the case database, `/api/` or the
  documents (it disallows `/search/`, the site's general search).
- **Terms of use:** viewing, downloading and copying is allowed for
  non-commercial use. Redistribution, translation and derivative works need
  written permission. Nothing is said about automated access. Personal data on the
  site may be processed only in line with data protection law. So nothing from the
  site is checked in, not even an index.
- **Case list:** `/api/all/cases` gives every case as JSON in one request (1.6 MB,
  1 s): 1,166 cases, 864 concluded and 302 pending, with number, parties and status.
  1,028 are ARB, 92 ARB(AF), 26 UNCT (UNCITRAL cases that ICSID administers), 15
  conciliations and 5 others.
- **Case page:** `/cases/case-database/case-detail?CaseNo=ARB/03/9` has the
  subject, sector, treaty, rules, tribunal with nationality and who appointed
  whom, counsel, outcome, a dated history, and the documents. Original,
  rectification and annulment proceedings are kept apart.
- **Documents** are PDFs on `icsidfiles.worldbank.org`, often in several
  languages, each marked original or translated.
- **Only some awards are there.** ICSID needs the parties' consent to publish. In a
  random sample of 60 cases:

  | | Cases | With documents on ICSID's site |
  |---|---|---|
  | Concluded | 43 | 23 |
  | Pending | 17 | 8 |
  | All | 60 | 31 |

  Only 10 of the 60 had an *award* there. Elsewhere the page names published
  decisions without a file, or links to italaw or Jus Mundi (4 cases). The sample
  is small: read these as rough shares.
- **What the documents are:** 289 files in those 31 cases, a document in two
  languages counted twice. By document, procedural orders are the largest group
  (89), then decisions (30). The rest are awards, separate
  opinions, and pleadings and annexes, the latter mostly from a few cases.
- **Search:** `/api/cases?keyword=` searches the case data, not the documents:
  "Energy Charter Treaty" gives 120 cases, "expropriation" and "necessity" none.
  It covers parties, treaty, arbitrators, counsel, nationality, sector and type of
  proceeding, and a case must have all the words ("Argentina Germany" gives the same
  4 cases as "BIT Germany - Argentina 1991"). So the skill uses it (`--data`) instead
  of the site's filters. There is no full-text search.
- **Tables of decisions** by topic, kept by the Secretariat, with links:
  manifest lack of legal merit, disqualification, provisional measures,
  non-disputing party participation, place of arbitration, annulment. The annulment
  table states the result (rejected, annulled in part or in full), which the case
  page often does not.
- **An unknown case number** gives 200 and a page without a title.
- **Text (14 PDFs, poppler 24.02, `pdf_text.py`):** all have a text layer. Of the 11
  with whole-number paragraphs, 9 were complete; one lacked 2 of 198, and one
  exhibit-heavy file with 104 pages without text lacked 41 of 88. One award is
  numbered by chapter (7.1), which `para` already handles. Two have no numbered
  paragraphs.

## Decisions (maintainer, 2026-12-22)

1. **Download limit:** 60 PDFs an hour, then a stop until the user agrees
   (`--bulk`), as in unriaa and itlos; the terms allow downloads. Claude declines
   to mirror the collection. Not chosen: pca's 40 with no way past it.
2. **Awards that ICSID does not have:** say that ICSID has not published the award,
   give the link that ICSID's page gives, if any, and read the PDF the user
   downloads (`--file`). italaw's terms restrict automated access and Jus Mundi
   reserves text and data mining, so the script never fetches from them. Not
   chosen: pointing to a connector for arbitration.org or Jus Mundi, since neither has
   been tried.
3. **No search of the text across cases.** The skill says so, finds cases by treaty,
   party and topic table, and has `grep` within one document. Not chosen: a local
   copy, several thousand PDFs for a collection that lacks most awards.
4. **All documents, awards and decisions first,** as in pca. Orders and pleadings
   must be asked for.
5. **Build now,** without waiting for a test of arbitration.org's own connector for
   AI assistants, which may cover more awards, with search.

## Fixed parts

Plugin and skill `icsid`, one stdlib-only script `scripts/icsid.py`, starting from
pca.py, with the shared `pdf_text.py` and `source_text.py`.

| Command | Does |
|---|---|
| `cases [words]` `[--data WORDS] [--pending] [--since Y] [--until Y]` | the live case list by party, or through the site's keyword search in the case data |
| `case <number or words>` `[--docs TYPE] [--full] [--history]` | case data, proceedings, and a numbered document list |
| `get <case>` `[--doc N] [--match W] [--lang L] [--file PDF]` | the text of a document, or of a PDF the user downloaded |
| `para <case> <55-58>` | numbered paragraphs with their page |
| `page <case> <40-42>` | pages of the PDF |
| `grep <case> <phrase>` | passages in one document, with the nearest heading |
| `table <topic>` | the Secretariat's table of decisions on a topic |

- **The case number is the key** (`ARB/03/9`, `ARB(AF)/99/1`, `UNCT/14/2`), in any
  form the user writes it.
- **Three things must never be mixed up:** an award, a decision by the tribunal
  before it (jurisdiction, liability), and a decision by the *ad hoc* committee in
  annulment. Every output names the proceeding.
- **An award may have been annulled or rectified.** `get` and `para` say when the
  case page shows a later proceeding, so that nobody cites an annulled award
  unawares.
- **"Excerpts of Award" is not the award:** ICSID publishes excerpts when the parties
  have not agreed to more. The script flags it.
- **"Not on ICSID's site" is not "not published".** Say so.
- **Quote the original language;** a translated file is marked as such.
- **ICSID is a registry:** the tribunal or the committee decides, never "ICSID held".
- **Personal data:** cases name claimants, witnesses and counsel. Everything is
  read live, nothing is bundled, and test fixtures are anonymised.
- **Citing:** *Continental Casualty Company v. Argentine Republic*, ICSID Case No.
  ARB/03/9, Decision on Annulment, 16 September 2011, para. N.
- **Not covered:** cases of other institutions, unpublished awards, videos.

## Links to the other skills

- **pca:** its pointer for ICSID cases goes to `icsid`.
- **kildesjekk:** not linked yet; a separate step, when the maintainer asks (a row in
  step 11, and `icsid` in its list of skills and dependencies).
- **Zotero:** waits for the open question on international cases in
  `docs/zotero-ready.md`.

## Measured in the build

- **Parser:** on 37 saved case pages, every document link was found. "Published
  Decisions" and "Available on the ICSID Website" are two lists that overlap; what is
  only in the first is shown as published elsewhere, with its link or the journal.
- **Types of document** are read from the title (`_TYPE`): about 100 different
  titles sorted, no wrong ones left.
- **Text:** 49 awards and decisions from 1990 to 2026 (84 cases). Paragraph numbers were
  complete in most. The exceptions:
  - *Excerpts* leave numbers out (150 of 426 are there in ARB/08/13). Because of
    them, `pdf_text.py` rejects a run with most numbers missing only when the numbers
    have no full stop.
  - *Churchill Mining* (ARB/12/40), award: the numbers are on the page but not in the
    PDF's text.
  - Old awards (ARB/87/3, ARB/95/2) are scans of a journal in two columns, and the lines
    of the columns are mixed. The script does not detect it; SKILL.md sends Claude to
    the page image.
  - Two short orders are scans without text.

## The first live test (0.1.0, 2026-12-22) and 0.1.1

- **Several numbered parts in one PDF.** `para ARB/10/7 1` gave para. 1 of an annexed
  decision as the award's: the award's own numbers are images, so the longest run of
  numbers was the annex's. About 20 of 100 documents have more than one part
  (dissent, annexed decision, second language). `pdf_text.py` now lists the parts
  and names the one used, takes `--part N`, and refuses to answer when more than 30
  pages and a fifth of the PDF come before the first number. This holds for pca and
  unriaa too.
- **`grep` spreads its passages over the headings,** since awards give the parties'
  arguments first and the first ten hits were all from there. Headings in sentence
  case count when they stand alone on a line.
- **Joined cases** (ARB/12/14 and 12/40) have a page each, listed under their own
  number first.
- **The letters of the proceedings** differ on ICSID's own page: the document list
  counts only proceedings with documents. The case data's letters are used.

**The re-test** (0.1.2): options may stand anywhere in a command (all three scripts);
a range of paragraphs gets a header for each, with its own pages; the last
paragraph stops at the cover of the next document; headings over two or three lines
are joined. Not taken up: marking the headings that look like the tribunal's own
analysis, a guess at just what the reader has to judge.

## Not done

- **Reading paragraph numbers that are images** (*Philip Morris v. Uruguay*,
  *Churchill Mining*). It could be done with `pdftoppm` and `tesseract` on the left
  margin, halving the range of pages. Decided 2026-12-22: wait and see how often it
  comes up. For now SKILL.md tells Claude how, and the script suggests another
  original language.
- Detecting two-column scans.
- Searching the text across cases (decision 3).
