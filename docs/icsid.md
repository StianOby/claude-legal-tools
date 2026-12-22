# icsid: spec (draft)

Issue [#70](https://github.com/StianOby/claude-legal-tools/issues/70). Not built. The
points under "To decide" are the maintainer's.

## What it is for

Cases at the International Centre for Settlement of Investment Disputes: find a
case by party, number or treaty, read its data and document list, read an award
or decision by paragraph, and cite it. `pca` covers investor-state cases only when
the PCA administers them.

## Probe findings (2026-12-22, residential IP, honest User-Agent)

The Cowork cloud sandbox has not been tested.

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
  There is no full-text search. The site's list also has filters for treaty,
  sector, arbitrator, nationality, outcome and more; how they are sent remains
  to be checked.
- **Tables of decisions** by topic, kept by the Secretariat, with links:
  manifest lack of legal merit, disqualification, provisional measures,
  non-disputing party participation, place of arbitration, annulment.
- **Text (14 PDFs, poppler 24.02, `pdf_text.py`):** all have a text layer. Of the 11
  with whole-number paragraphs, 9 were complete; one lacked 2 of 198, and one
  exhibit-heavy file with 104 pages without text lacked 41 of 88. One award is
  numbered by chapter (7.1), which `para` already handles. Two have no numbered
  paragraphs.

## To decide

1. **Download limit.** The terms allow downloads, unlike the PCA's robots.txt.
   - **A (recommended): as unriaa and itlos.** 60 PDFs an hour, then a stop until
     the user agrees (`--bulk`). Claude declines to mirror the collection.
   - B: as pca. 40 an hour, with no way past it. Safer, but stricter than the
     terms ask for.
2. **Awards that ICSID does not have.** They are often on italaw, whose terms
   restrict automated access, or Jus Mundi, which reserves text and data mining.
   - **A (recommended):** say that ICSID has not published it, give the link that
     ICSID's page gives, if any, and read the PDF the user downloads (`--file`).
   - B: A, plus a prompt to use a connector for arbitration.org or Jus Mundi when the
     user has one. Useful, but neither connector has been tried.
3. **Searching the text of awards.** The site cannot do it.
   - **A (recommended):** none across cases. The skill says so, finds cases by treaty,
     party and topic table, and has `grep` within one document.
   - B: a local copy in a connected folder. Several thousand PDFs, for a collection
     that lacks most awards.
4. **Which documents.**
   - **A (recommended): all, awards and decisions first,** as in pca. Orders and
     pleadings must be asked for.
   - B: awards, decisions and opinions only. Simpler, but leaves out most of what
     ICSID publishes.
5. **When to build.** arbitration.org's own connector for AI assistants may cover
   the same awards, and more, with search.
   - **A (recommended): try that connector first.** If it is good, a small guide
     skill may be worth more than this one, which would still be the official
     source for case data and for checking a quotation.
   - B: build now.

## Fixed parts

Plugin and skill `icsid`, one stdlib-only script `scripts/icsid.py`, starting from
pca.py, with the shared `pdf_text.py` and `source_text.py`.

| Command | Does |
|---|---|
| `cases [words]` `[--pending] [--treaty T]` | the live case list, by party or number, or by treaty through the site's keyword search |
| `case <number or words>` `[--docs TYPE] [--full]` | case data, proceedings, and a numbered document list |
| `get <case>` `[--doc N] [--file PDF]` | the text of a document, or of a PDF the user downloaded |
| `para <case> <55-58>` | numbered paragraphs with their page |
| `page <case> <40-42>` | pages of the PDF |
| `grep <case> <phrase>` | passages in one document, with the nearest heading |
| `table <topic>` | the Secretariat's table of decisions on a topic |

- **The case number is the key** (`ARB/03/9`, `ARB(AF)/99/1`, `UNCT/14/1`), in any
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
- **kildesjekk:** a row in step 11, and `icsid` in its list of skills.
- **Zotero:** waits for the open question on international cases in
  `docs/zotero-ready.md`.

## Check before building

- The two hosts from the Cowork cloud sandbox.
- How the list's filters are sent, above all the one for treaties.
- `paragraphs()` on 25 awards, old ones included (the oldest cases may be scans).
- Whether every document type can be told from its title: the page gives no type.
