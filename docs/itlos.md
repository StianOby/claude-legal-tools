# itlos: maintainer notes

How itlos.org behaves (probed 2026-12-15) and what was decided for the skill.

## The site

- TYPO3, plain HTML, no challenge: the honest User-Agent gets 200 from a
  residential IP and from the Cowork cloud sandbox (pages and a PDF, one
  request each; `pdftotext` 24.02 is there).
- `robots.txt` allows the pages used; it disallows the general site search
  (`/en/main/ke-search/`) and `?id=` URLs, which the skill does not use.
- Case numbers are the stable key; page URLs are irregular, so the case list is
  read live. One entry holds two cases (Nos 3 & 4).
- Case pages: `h2` headings, then links to PDFs. Incidental proceedings can sit
  on a sub-page. Links in the overview text are not used: the one to the
  *Norstar* judgment is dead.
- The terms of use allow downloading for personal, non-commercial use, such as
  academic research. Nothing from the site is checked in.

## The document search

- A POST to `/en/main/advanced-search/` (French: `/fr/main/recherche-de-documents/`)
  with the form's action URL (it holds a `cHash`, so it is read from the page).
  The hidden `__trustedProperties` fields are not needed. `[page]` (from 0)
  works in the POST body. 10 hits per page, newest first, ~1.5 s each.
- It is an SQL `LIKE '%query%'` over stored text: one unbroken string, case-
  and accent-insensitive, `_` and `%` unescaped wildcards. Line breaks in the
  PDF do not matter (`due diligence` = `due_diligence` = 115), but two typed
  spaces do, and `'` ≠ `’` (110 against 303 for "Tribunal's", 537 with `_`).
- The query is sent as typed (CLAUDE.md, "Prefer searching as the source
  searches"); the CLI only suggests `_` for an apostrophe.
- Recall, checked against the text of all 18 judgments and 3 advisory opinions
  with 13 phrases: every decision with the phrase was found.
- Index on that day: 954 English and 946 French documents. 13 English ones have
  no text (5 orders, 3 pleadings, 5 hearing documents).
- It and the case pages differ: 27 documents linked on the case pages were not
  in the index. For Case No. 31 the index has the original advisory opinion, the
  page the corrected one; for an order in No. 28 the index has a scan, the page
  a PDF with text. So `get`/`para` always use the case page's file, and
  `--excerpts` marks a hit that is another file.

## Text

- `pdftotext -raw`. The published PDFs carry the *ITLOS Reports* page in the
  running head; newer ones are slip versions with their own numbering.
- Paragraph numbers: `paragraphs()` takes the longest rising run of numbers at
  line starts. Checked on the 21 decisions: complete from 2004 on (one number
  missing in No. 32, para. 535); in the scans 1 to 8 numbers per judgment are
  unreadable and reported (*SAIGA (No. 2)*: 5 of 183).

## The Digest

One bilingual PDF (2026 edition: 704 PDF pages, 8 MB), each printed page as a
French and then an English PDF page. Its link is read from the Digest page, so
a new edition is picked up. The script tells the languages apart by counting
common words, and reads the topics from the table of contents (pp. 2-5).

## Decisions (maintainer, 2026-12-15)

- Pleadings and verbatim records are in scope, but the search covers decisions
  and opinions unless `--all-docs` is given.
- Excerpts are opt-in, 10 documents by default.
- The Digest is a finding aid, never a source to quote.
- Declarations and agreements: texts only. A "could A sue B?" workflow, like
  the one in icj, is left for later.
- English by default, French with `--lang fr`.
- Deferred: a citation index (it needs the ~350 decisions and opinions
  downloaded and every citation form recognised). Left out: webcasts, Annex VII
  arbitrations. Zotero waits for the open question on international cases in
  `docs/zotero-ready.md`.
- kildesjekk uses the skill in its step 13.
