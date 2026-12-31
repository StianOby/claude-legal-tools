# african-courts

Lets Claude find, read and check the case law of four African courts:

- **the African Court on Human and Peoples' Rights** (AfCHPR), live from the Court's own
  [database](https://ajudata.african-court.org): judgments, rulings, advisory opinions,
  orders on provisional measures, separate opinions, in English, French and often
  Portuguese and Arabic,
- **the ECOWAS Community Court of Justice**, from the
  [Case Law Analyser](https://caselaw.ihrda.org) of the Institute for Human Rights and
  Development in Africa (IHRDA),
- **the East African Court of Justice** (EACJ), from its
  [own site](https://www.eacj.org),
- **the COMESA Court of Justice**, from its [own list](https://comesacourt.org/court-decisions/)
  of some 40 decisions: found by party or number only.

It searches the full text of the first two through IHRDA, and the EACJ's case pages, searches by article of the African
Charter, finding, subject and State, shows a case's data and decisions in one list, and
gives paragraphs with their footnotes. In newer judgments of the African Court it also
tells the parties' submissions from the Court's reasoning.

Quick test:

```bash
python3 scripts/african_courts.py case "006/2012"
python3 scripts/african_courts.py search --phrase "mandatory death penalty"
```

## Good to know

- IHRDA lacks many decisions of the African Court, above all from 2020 to 2022. After each
  search Claude tells you how many were not searched, and can list them.
- ECOWAS decisions after 2022 are mostly scans without text. Claude finds them by name, State,
  subject or article, and reads the pages as images.
- The ECOWAS Court's own site asks Claude not to fetch from it, so for an exact quotation
  compare IHRDA's copy with the Court's.
- The EACJ's judgments cannot be searched, only the titles, parties and summaries on its site. Most
  of its judgments since about 2015 are scans.
- Older judgments of the African Court are machine-read scans with some misread letters
  and paragraph numbers.
- The Court calls its own tags for articles and subjects provisional.
- The African Commission is not covered. Nor is Zotero export.
- The skill fetches at most 40 documents an hour.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`~/.cache/african-courts/`.
