# ilc: maintainer notes

Built 2026-12-24 beside `un-doc` (`docs/un-doc.md`), whose access rules apply: research
lookups, 1 s between requests, 40 documents an hour, no UN documents or indexes in
the repo. legal.un.org has no robots.txt, and answers without a challenge.

kildesjekk uses the skill in its step 11 since 1.18.0 (`docs/kildesjekk.md`).

## The site

- `guide/gfra.shtml` lists the topics; each has a number (`9_6`) and three pages:
  `texts/9_6.shtml` (final texts), `guide/9_6.shtml` (the Analytical Guide: every
  document, one table row each) and `summaries/9_6.shtml`.
- Files: `texts/instruments/english/commentaries/9_6_2001.pdf`,
  `documentation/english/reports/a_56_10.pdf`, `documentation/english/a_cn4_507.pdf`,
  `publications/yearbooks/english/ilc_2001_v2_p2.pdf`; French under `/french/`.
- **Scrambled PDFs:** 1_13_2018 and 9_8_2006 store their letters 29 places off ("WKH"
  for "the"), with spaces as letters. The script refuses them and names the annual
  report (year minus 1945).

## Articles and commentaries

An article is the heading nearest above a line "Commentary" ("Commentaire").
Checked 2026-12-24: State responsibility 59 of 59 (English and French), jus cogens
23, crimes against humanity 15, environment and armed conflict 27, international
organizations 67, subsequent practice 13, law of treaties 1966 72 of 75 (missing: 1,
18, 73), A/61/10 and A/73/10 with several texts each. Pitfalls:

- Match the case: "article 32 consists of" at a line start is not a heading.
- A line can start right after a form feed.
- Chapters have commentaries too: a heading out of sequence is dropped.
- Two articles can share one commentary (1966: 27 and 28).
- Scans: "Article 2 7 . m General rule", "Article 36. 18S Amendment".

## Two columns (columns.py, 2026-12-24)

The ILC's commentaries and Yearbooks are printed in two columns.
`pdftotext -layout` mixes them line by line; its default order keeps them
apart but drops the hyphens at line ends and puts footnotes between
paragraphs. `columns.py` reads the position of every line and word
(`-bbox-layout`) and writes each page as running head, left column, right
column, footnotes. Measured with poppler 24.02:

| Document | Pages | Time | Broken words that join correctly | Footnotes |
|---|---|---|---|---|
| State responsibility, commentaries (2001) | 114 | 1-3 s | 94 % | all 811 notes (32-842) have their marker, none false |
| Yearbook 2001 II(2) | 214 | 2-4 s | 96 % | 1149 of 1151 |
| Yearbook 1966 II (scan) | 376 | 3-7 s | 95 % | 531 of 763: the OCR misreads the small figures |

Every word of the three PDFs (some 724,000) is in the output, and the commentaries'
numbered paragraphs follow in order.

- **Footnote markers are told by their print, never by their number:** smaller
  than the line and higher. Matching the numbers of the page's notes made
  "article 11" into "article[fn 11]" on a page with a note 11.
- **Fonts of different height** (A/73/10): the box of one font is 11.8 high, of another
  8.1, on the same line. A number like its neighbour in height and place is therefore
  not a marker ("[a]rticle 32"), and a note's number counts when the page's text has a
  marker for it. Before this, some 400 notes lacked their label (kildesjekk test,
  2026-12-24).
- **A control character (U+0007)** stands for a tab in some of the PDFs
  ("(ii)", "is"), also behind two note numbers; it becomes a space.
- **The gap is looked for between words, not lines:** in the scan, poppler joins
  a left and a right line on about 40 pages.
- **Small type at the foot of a column** is also used for quotations. It counts as
  notes only when it begins with a marker, stands right above one that does, or
  goes on from a note left unfinished in the column or page before.
- Scans: the text layer has errors ("1.C.J.", wrong note numbers), so
  quotations must be checked against the page.
- **Lines that a scan joined** (0.1.5): a box of the left line can overlap the first
  word on the right (1966, printed p. 208), and the page was cut in two there, so that
  article 18 stood under article 17. `_unjoined` parts such a line by the two columns' edges.
- **Pages in two columns only in part** (resolution 1514 (XV)): `_columns_in_part`.
  **Pages without a running head** (resolution 827 (1993)): `_head`. No page changed in A/51/10, A/56/10,
  A/61/10, A/73/10 and the 2001 commentaries; 75 of 75 articles in 1966.
- Raise `LAYOUT` when the text changes: the cached text files carry it in their names.
- **Reports from 2022 on** are fetched from documents.un.org, where the ILC's page links.
