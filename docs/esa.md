# esa: maintainer notes

Built as 0.1.0 and revised as 0.1.1 and 0.1.2 after two Desktop tests, and as 0.1.3 and 0.1.4 after two kildesjekk runs (all 2026-12-24). Issue
[#81](https://github.com/StianOby/claude-legal-tools/issues/81). The maintainer
approved the design below on 2026-12-24, before the build.

## Decisions

1. **Scope:** the public document database, the state aid register, the
   competition cases and the Implementation Status Database. Press releases
   were at first left out; `news` was added after the first Desktop test, since some
   formal steps are only announced there. State aid guidelines perhaps later.
2. **Implementation status is here, not in eea-lex**, since the data is ESA's.
   eea-lex has a pointer.
3. **The site's own filters, live, and no stored index.** An index would go stale,
   and its titles name complainants and letter writers.
4. **A case view** by case number.
5. **Correspondence is included but tagged**, so that a letter from a State or a
   complainant is never cited as ESA's view.
6. **No Zotero** in the first version.

kildesjekk uses the skill in its step 10 since 1.19.0 (`docs/kildesjekk.md`).

## The site (probed 2026-12-24, residential IP, honest User-Agent)

A React front on a JSON interface: `/cms/api/node?url=<path>&search=<query string>`,
where `search` is the page's own query string, encoded once more. 200 with no
challenge, about 0.3-1 s. robots.txt disallows only `/?source=pwa` and `/?fbclid=*`. Every page
also carries the same JSON as `window.SERVER_DATA`. Not tested from the Cowork
cloud when this was written; the first Desktop test (2026-12-24) showed that the
cloud sandbox gets the same answers, with nothing blocked.

| Listing | Records | Filters (names from the page's script) |
|---|---|---|
| public-documents | 6,943 | `name`, `caseName`, `caseNumber`, `number`, `type`, `country`, `year` |
| state-aid-register | 806 | `q` (title and number), `country`, `year` |
| competition-cases | 21 | none used |
| implementation-status-database | 9,980 | `q`, `eu_ref`, `celex_num`, `year`, `impl_status_nor`, `_icel`, `_liech` |

- **Filters match a substring**, whatever the case, and several are combined with
  AND. Two words are one phrase. `68/25/COL` also finds 168/25/COL and `9690` finds case
  96904, so the script checks numbers again itself.
- **An unknown filter name is ignored**, and the whole listing comes back.
  A page past the end gives the last page. If a filter is renamed, a
  search will therefore seem to find everything.
- `country` takes the code (`NO`), not the `NO|Norway` of the form's options.
- **The site search (`/search?q=`) does not read the PDFs:** none of 23 rare words
  taken from sampled PDFs found its document. The skill does not use it.

- **`/newsroom/updates`** (1,833 items) takes `q` (title and text, one phrase),
  `theme`, `language` and `year`. It has no case numbers to search for.
- **`year` leaves undated documents out**, and they come last without it. `find` reads the end of
  the listing to show them.
- `_` is not a wildcard in the filters.

## The data (whole listing read once, 2026-12-24)

- 969 documents have no date (they sort last), 1,027 no country, 2,045 the type "General".
- Types are typed by hand: "Correspondance out", "Corespondenec out", "Rely to LFN and RDO".
- The 6,943 files have 6,872 different document numbers, hence `1618475#2`.
- **Decision numbers in titles** are written 068/25/COL, 077 23 COL, 065-19-COL and
  14626COL. `decision` sends four forms and checks the hits. The rarer 072_2018_COL and
  7/2025/COL are asked for only if those find nothing. All four are always sent, though it takes
  3-4 seconds: a consolidated version or a corrigendum can be written in another form than the decision.
- **Author tags** come from the type, checked against 36 opened documents: right, except the
  GBER information sheets. 131 of them are filed as "Correspondence Out" but are the
  States' own reports, so a title that starts with GBER counts as incoming. "Reply" can be
  a State's answer or ESA's pleading before the Court, and "Written Observations"
  need not be ESA's: both are left as "author not given" unless the title or case name shows that
  ESA wrote it ("ESA v Norway", "ESA Written Observations"). "General" counts as ESA's when the title is a
  College Decision's own (26 documents).
- **Title and record can disagree**: 12 documents name another case or State in the title.
- State aid register: older decisions have their file as an attachment on the
  register page, newer ones as a related document. 2 of 15 sampled had neither.

## PDF text

`shared/pdf-text/pdf_text.py` with poppler 24.02 `-layout` found the paragraphs in all 8 sampled
state aid and competition decisions (numbered "(12)" or "3)"). Reasoned opinions and most letters have
no numbers, so they are cited by page. 4 of about 80 opened PDFs were scans without text.

`esa.py` adapts that module to ESA's documents at run time ("What pdf_text.py needs to know"):
- A paragraph "(85)" begins at its bracket. The shared code starts it at the digit, so the bracket ended the
  paragraph before and headings above it were missed. The same fix belongs in `shared/`, but icsid, ilc, pca,
  un-doc and unriaa use that file too and would need a test first.
- Section headings are "2.1.2 Selectivity"; "5)" and "(e)" are list items.
- Numbers with more than 250 words between them are not paragraphs. In 26 documents, real
  paragraphs had at most 186 words per number, and headings, questions and lists 266 or more
  (one list within a letter had 162, one letter with sub-numbered questions still passes).

- A run of fewer than 25 numbers that begins after 40 % of the words is a quoted list, questions, an enclosure
  or an operative part (`LATE`). In 99 sampled PDFs, 33 had runs: all 5 that began that late were
  of this kind, and the decisions' own numbering began within the first 18 %. Before 0.1.4 a list
  quoted in doc 1469846 made ESA's conclusion "para. 8".
- Headings also count without a full stop after the number ("6 Conclusion"), with a figure first ("2.1.3.7 25% ..."),
  or without a number, right above a numbered paragraph ("Was a bidding procedure followed?").

**Decisions only in the Official Journal** (215/06/COL, 721/07/COL): eurlex-mcp-server 2.5.4 refuses their
CELEX numbers (`E2006C1221(04)`), since its pattern wants a digit first
(reported as [issue #130](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/130)). If a later release takes them, change the message
in `resolve` and "When it does not work" in SKILL.md.
