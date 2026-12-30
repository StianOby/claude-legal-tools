# iacthr: how the skill is built

Issue #86. Probed and built 2026-12-29 (0.1.0, PR #155); live test 2026-12-30, fixes in 0.1.1; retest the same day, fixes in 0.1.2. The African Court comes next, as a skill
of its own; findings for it are at the end. Not linked from kildesjekk; no Zotero route.

## Decisions (maintainer, 2026-12-29)

- CEJIL's SUMMA database is not good enough as the source (nothing after June 2024,
  gaps in Series C).
- The Court's PDFs may be fetched from `corteidh.or.cr` without `www`.
- The Inter-American Court first, then the African Court.

## Sources

Tested with the honest User-Agent from a home connection, and in the Cowork cloud sandbox
(live test 2026-12-30): both court sites answer there too.

| Site | State |
|---|---|
| jurisprudencia.corteidh.or.cr | Open: the Court's database, run by vLex. No robots.txt (404), no terms found on it |
| www.corteidh.or.cr | Bunny Shield challenge (403, JavaScript) for every address |
| corteidh.or.cr | The same CDN zone; robots.txt allows everything. PDFs that lie in the CDN's cache come without a challenge; list pages, missing files and probably PDFs not in the cache get the challenge |
| biblioteca. and themisia.corteidh.or.cr | Open. CC BY-NC-ND 3.0. A library catalogue and an AI-made digest; not used |
| summa.cejil.org | Open JSON (Uwazi), `Accept-Language` chooses the language. Not used |

- So a 403 from `corteidh.or.cr` means "could not check", and the script makes one request
  for a file and stops. Of 45 judgments sampled, 31 gave an English PDF.
- Nothing from these sites is kept in the repo; the test pages are made up.

## The database

The pages look empty without JavaScript, but the interface reads open addresses:

- `search.json?jurisdiction=EA&content_type=79&type=document&q=...`, with `title`, `estado`
  (ids in `STATES`), `categoriaCorte` and `tipoDeDocumento` (ids in `TYPES`, from the front
  page's own links), `date=2020-01-01..2020-12-31` (an open end works, but with an open start the whole filter is
  ignored without a word, so the script fills in 1979-01-01), `sort=score|date|date_asc`,
  `per_page`, `page`. Unknown parameters are ignored without a word.
- 500 hits at most: the page after that gives 404.
- Words are joined by AND; quotation marks, `OR` and `NOT` work. Accents do not count,
  singular and plural do. No excerpts, although the interface asks for `snippet`.
- `title:"Serie C No. 172"` finds a judgment by number (no false match with 17 or 1720).
- `vid/<id>.json?fat=1&include=properties_with_ids,expressions`: data and the documents that belong
  together. Without `fat=1` there are no `expressions`. `vid/<id>/content`: the text.
- **Dates:** `document_date` is sometimes missing or wrong (OC-30/25 of 3 December 2025 has
  2026-03-05), so the script takes the date from the title.
- Counts on 2026-12-29: 2,945 documents; 600 judgments, 33 advisory opinions (32 and the
  matter of Viviana Gallardo), 685 orders on provisional measures, 955 on compliance. Missing from
  Series C 1-610: 505 and 600-609.
- English is not there, only the Spanish text.

## The text (`pages.py`)

pdf2htmlEX: lines placed by coordinates, sizes in the styles. `pages.py` writes the form that
`columns.py` gives, so that the shared reader works on it.

- **False gaps:** a gap that only sets letters straight has a space in the markup ("partic ipó"). These gaps lie
  at 0.12-0.27 of the usual type size, those between words from 0.4; the limit is 0.3 of the
  document's usual size, not of the line's own (a footnote's smaller type made them look wide).
- **Footnotes** are told by size and height: 2,700 marks in 15 documents, all but one with their note.
- **Checked word by word** against the Court's PDFs (poppler): C 23, C 172 identical; C 55, C 90, C 400, C 610
  and OC-32 differ in 0-5 words.
- **Links across the markup (0.1.2):** the site puts its links in afterwards, across lines and spans ("<a>... de</div><div>2005</a>.
  Serie C"). Until 0.1.2 the parser took the stray `</a>` for the end of the line and lost the rest of it without a word: 176 words
  in C 531, in 8 of 17 documents sampled at least a line with such markup. This was first put down to the site. Links are now passed over, and C 172, C 400 and C 531 lack no word that the PDFs have.
- **The site's own losses:** in links a space can be missing (C 531: some 25 times, "casoLeite", "otrosVs"), and C 567 has some 30 words with a
  space inside. Not repaired, as it would be guessing: SKILL.md says to compare a quotation with the PDF.
- **Garbled fonts:** some separate opinions give letters as private Unicode signs (OC-32, Judge Pérez
  Goldberg). The script names the pages.
- Italics exist only as embedded fonts (`ff4`), whose files lie on a signed S3 address. Reading them
  would tell italics; not built.
- **English names** of PDFs: `seriec_172_ing.pdf`, two digits at least (`seriec_04_ing`);
  `seriea_23_ing.pdf`, but `_ing1` for OC-1 and OC-10, `_en` for OC-30 and OC-32. Not found under any of the
  three names: OC-3, 4, 6, 9, 11, 12, 13, 15, 21, 26, 28, 29.

## The numbers in an order (`runs.py`, 0.1.1)

An order counts from 1 three times: Visto, Considerando, Resuelve. `pdf_text.py` looks for the longest
run and wants 8 numbers for another part, so it gave paragraphs of the Visto as the order's own in at least
10 of 24 orders sampled (1995-2025), and lost short operative parts, also of some judgments.
`runs.py` divides by the printed headings instead, and takes the place of `pdf_text`'s `parts`, `_main` and
`_whose` in this skill only. After it, all 24 orders divide rightly, and so do the judgments and opinions sampled.

- Without `--part`, an order gives the Considerando.
- The operative part ends at the closing formula ("Redactada en ...") or at an opinion's title at the head of a page:
  an operative part without numbers (Genie Lacayo, 1997) was else given the dissent's.
- English PDFs print headings in small capitals, which come out as "T HE C OURT", "D ECLARES ,".
- A named section ("B.2. Consideraciones de la Corte") ends at the next heading in turn of its own level or above ("C. ..."). "Serie / C
  No. 52" over two lines is a citation, not a heading.

**"Juez" in the database's record** is often only those who wrote an opinion (C 63: two of six), so `case` says so.

## The African Court (probe of 2026-12-29, nothing built)

- `ajudata.african-court.org` (the old `/cpmt` pages close on 31 December 2026). Open JSON:
  `apidata/decisions?start=0&length=150` (150 at most; 497 decisions, by date, with files in each language)
  and `apidata/all?full_search=...` (377 cases; searches case data only, not the texts).
- Cases at `/details-case/0062012`, advisory opinions at `/details-advisory/0012013`.
- 34 PDFs sampled: all have text, older ones OCR. No full-text search anywhere: AfricanLII is challenged.
- Sub-regional courts: ECOWAS (9 of 9 judgments scans without text), EACJ (6 of 7 with text), CCJ (text). All
  sites open.
