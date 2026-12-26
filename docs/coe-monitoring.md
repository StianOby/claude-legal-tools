# coe-monitoring: probe findings (issue #82)

Built 2026-12-26 (0.1.0). All probes ran from a home connection with the honest User-Agent; none of the
hosts below was challenged. **Not yet tested from the Cowork cloud sandbox.**

## The databases

Eight bodies have a database on the HUDOC platform (`hudoc.<body>.coe.int`): cpt, ecri, greco, greta, grevio,
fcnm, ecrml, esc. They share one index: any of the hosts answers for all, told apart by `contentsitename`.

- Search: `/app/query/results?query=&select=&sort=&start=&length=`. **No `rankingModelId`**: with the one
  hudoc and hudoc-exec send, every query gives 0 rows. `select` must not be empty (400).
- Distinct values with counts: `/app/query/refiners?query=&refiners=<field>`. Not capped (2,522 ECRI ids in one
  answer), so one request lists every document number in a database (`known_keys`).
- Code lists: `/app/odata/resources?endpoint=Taxonomy`, as in hudoc-exec.
- Text: `/app/conversion/docx/html/body?library=<BODY>&id=<document id>` gives the whole document;
  `/docx/section/html/body?...&sectionnumber=N` one section; `/pdf/?library=&id=` the PDF.

| Body | Rows | Documents | A row is | Newest (2026-12-26) |
|---|---|---|---|---|
| cpt | 16,982 | 559 | a section | **2024-07-18** |
| ecri | 2,522 | 2,522 | a document | 2026-10-30 |
| greco | 4,261 | 1,090 | a section | **2024-04-18** |
| greta | 8,063 | 428 | a section | 2026-02-06 |
| grevio | 5,681 | 183 | a section | 2026-12-02 |
| fcnm | 7,041 | 1,177 | a section | 2026-12-03 |
| ecrml | 3,502 | 701 | a section | 2026-12-09 |
| esc | 57,754 | 57,754 | a document (54,404 conclusions) | 2026-03-16 |

English and French count separately.

## The general search fills the gaps

`search.coe.int` has the same interface (`contentsitename:COE_SEARCH_OTHERS`). `CoECorporateAuthorId` gives the
body: CORP00065 CPT, 61 ECRI, 79 GRECO, 78 GRETA, 508 GREVIO, 365 FCNM, 129 ECRML, 133 Social Rights. Files:
`https://rm.coe.int/<CoEObjectId>` (PDF, or HTML for old ones). The newest papers have no `0900…` id
(`CoEIdentifier` ends in zeros), but the object id works.

Missing from HUDOC on 2026-12-26, for Norway alone: CPT/Inf (2025) 03 (the 2024 visit), GrecoRC5(2025)4,
GRETA(2026)12, GREVIO(2026)17; older ones too (GrecoRC4(2019)1, the first two GRECO rounds). So every list and
search asks both, and compares document numbers (`ref_key`).

- **It indexes only the start of long papers**: phrases were found up to some 13,000-15,000 words, 35-40 % into
  three reports of 36,000-39,000 words, and rarely after that. HUDOC indexes whole reports (five tested).
  Hence `NOT SEARCHED TO THE END` (`half_searched`).
- **The author field is not the author.** NGOs' shadow reports, ombudsmen's input and States' replies are filed under
  the body. `guess` calls a paper the body's own only if it has a number in the body's own series (`OWN`).
- Some papers lack a number, a State, or both: ECRI's seventh report on Norway has neither there. Then the date is
  compared.
- It is not complete either: CPT/Inf (2019) 1 is there as "CPT/Inf(2019)1", and an exact search for
  the spaced form finds nothing.

## Traps in the data

- **Dates that cannot be right**: 0001-01-01 (none), 1011-03-30, 2204-06-25, 3023-03-22. `day` drops them; without
  that, a sort by date puts them first. Half the FCNM documents have no publication date: the date of adoption
  or receipt is used.
- **Document numbers have many forms**: `Greco-Eval-IV-Rep-2013-10E-…`, `GrecoRC5-2022-2-…`,
  `GRETA(2022_07)_…`, `NOR-CbC-VII-2026-29-ENG` (= CRI(2026)29), `NOR-8th-CM-RecChL-2022-3`. `ref_key` makes one form.
  A report and the State's comments on it can share a number (ECRI, GRETA).
- **Some documents have no State** (6 GRECO reports, 2 GRETA). `reports --state` also looks for the State's name in the id.
- **ECRML**: the national authorities' comments are a section of the report itself.
- **ESC**: `escarticleviolated` and `escarticlenotviolated` can hold the same article. Conclusions have a result in
  `escdecisiontype` (C, NC, D). `escdatedec` is not reliable for conclusions (2023-01-27 for the whole 2023 cycle, published in
  January 2024): cite the cycle.
- **Cloudflare adds a `challenge-platform` script to ordinary pages.** Only the title "Just a moment" is a challenge.
- `www.coe.int` pages are challenged (403); the skill does not use them.

## Paragraph numbers

Reports number their paragraphs straight through, but the text also has numbered headings, lists inside
paragraphs, recommendations in an appendix, quoted statutes, and bibliographies. In ECRI's Norwegian report the
bibliography is numbered 1-107 and the report 1-104, so "the longest series" gave the wrong text for para. 104.
`series` therefore links each number to the next, with a cost for passing another number of the same value and more
weight to long texts, and `paragraphs` takes the series whose own blocks hold most words (not the one that spans most text: a few
scattered numbers can span everything). Checked on 128 random documents (2026-12-26): 119 complete; eight, mostly FCNM
opinions, lack a few numbers that the text does not have as paragraphs of their own, which `get` reports; one, an admissibility decision, has
several short series (`NO SINGLE SERIES`).

## Live test in Cowork (2026-12-26, version 0.1.0)

All seven test questions were answered from the cloud sandbox; about 230 documents came through without a challenge. Faults found, fixed in 0.1.1:

- **Footnotes given as paragraphs in PDFs** (GREVIO(2026)17: 16 of the first 39). The notes open like paragraphs ("24. See ...") and have a complete series of
  their own, so a run that jumps between the two is as long as the right one. `_note_lines` in `shared/pdf-text/pdf_text.py` knows notes by their
  place (last on the page, in sequence) and their mark in the text above, and `_chosen` leaves them out only if the numbers are found elsewhere. That
  guard matters: ECRI's 2024 report on Liechtenstein has notes *without* a full stop, and there the first version removed real paragraphs. Compared on some
  300 PDFs from ten skills' sources: seven changed, all for the better (in one French GRETA report all 160 "paragraphs" had been footnotes).
- HTTP 401 from rm.coe.int is a file closed to the public (GRETA(2026)16 on Belgium), not a block: `NOT PUBLIC`.
- Items of a list got the number of the paragraph above; addresses and bibliography lines were taken for headings.
- HUDOC-CPT has no government responses. The general search has some, but none of Norway's; www.coe.int has them and is challenged.
- `escdatedec` of the 2023 conclusions is a year too early, so no date of adoption is shown for conclusions.
- Word forms: the databases match nearly as written (ECRI: "sterilisation" 105, "sterilised" 15, `sterilis*` 126).

Second round, same day (0.1.1 and coe-docs 0.1.0), fixed in 0.1.2:

- **Two-column PDFs** came out mixed line by line: the Advisory Committee's fifth-cycle opinions, and some older CPT, GRETA and GRECO reports. `read_pdf` uses
  `shared/un-documents/columns.py` for them, when at least 15 % of the pages have a gap down the middle *and* that finds more paragraphs. Not for all PDFs: in ordinary
  reports it loses a few numbers.
- **The search files some papers under a wrong number** (5 of 113 compared: Serbia is CPT/Inf (2026) 13, not 11). `other_number` compares with the first page.
- `para` leaves out running heads and other paragraphs' footnotes, and `grep` says when a passage is in a footnote (`tidy`, `notes` in pdf_text.py; only the two CoE skills use them).
  30 of 522 cuts were read: all footnotes.
- rm.coe.int's notes are `<div id="ftn5">`, without the underscore.

Third round, same day (fixed in 0.1.3): the first line of a page in two columns was taken for a running head (`_head` in columns.py); the ACFC number stands on the page after
the cover; `CPT/Inf (2026) 13` gave its Serbian summary ("- Deo").

Fourth round (fixed in 0.1.4): a page with two blocks of columns, divided by a heading over the left one only, was read straight down, so that paras 10 and 11 of ACFC/OP/V(2022)8
stood in para. 7 without a warning (`_between` in columns.py). A page with five headings that end in a number ("Article 34") was taken for a table of contents, and
a paragraph whose first line ended in a number was lost (CDL-AD(2009)024, para. 26). For a copy of a document that HUDOC has, `get` points to HUDOC's.

## Decisions

- Two skills rather than one (maintainer, 2026-12-26): this one, and later one for the Venice Commission and the Committee of
  Ministers' recommendations. All eight bodies from the start. MONEYVAL, the Commissioner for Human Rights and the
  Lanzarote Committee wait: they are only in the general search.
- Live only, no snapshot. Nothing is checked in: reports describe detained persons and victims. Test fixtures are invented.
- Not built: Zotero items; a link from kildesjekk (a separate step, on the maintainer's request).

The second skill is `coe-docs` (`docs/coe-docs.md`). The code that both use is in `shared/coe-html/coe_reader.py`.
