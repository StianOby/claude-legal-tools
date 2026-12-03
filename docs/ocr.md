# OCR across the skills: assessment (2026-12-03)

regjeringen decision 5 (docs/regjeringen.md) asked for this before
regjeringen v2: should OCR become one tool shared between skills, and does
regjeringen need OCR at all? This note answers both, for the maintainer to
decide.

## What each skill does now

| Skill | Need | How | Where it runs |
|---|---|---|---|
| nbno | A whole book as a searchable PDF (Zotero, reading) | `ocr_chunked.py` (660 lines): ocrmypdf per page, resumable chunks under the ~180 s call limit, `nor` model fetched from tessdata_fast, ocrmypdf pip-installed into the run dir; ~4 s/page on 2 vCPUs | cloud `Bash` or local VM |
| stortinget-historisk | Check printed page numbers on scanned pages | tesseract (eng) on upscaled header/footer strips, digits only; Claude reads the pages themselves as images | cloud `Bash` |
| untc | Text of UNTS volumes | the UN's own OCR layer for older volumes; pages a party submitted as scans (vol. ~2400 on, text layer holds only the running head) are flagged with a `warning` and **read as images** by Claude | cloud |
| kildesjekk | Quotations from scans | nbno's OCR, with rules for OCR errors (an OCR-like mismatch is not "Quotation not verbatim"); for a scanned PDF in Zotero, Zoteus's `zotero_pdf_images` renders pages **as images** | follows nbno / Zoteus |
| efta-court | Case documents | text from `pypdf`/`pdftotext`; a scanned PDF → the case page and "text could not be read" | cloud |
| regjeringen | Pinpoints in scanned PDFs | none: prints the page link | local VM |
| icj, ets, eea-lex, hudoc | PDF text where there is no HTML | `pypdf`/`pdftotext` (icj through the browser pane); no scans met in their tests | cloud / browser |
| lovdata-api, lovdata-pro, norges-traktater, nem-vedtak, eu-agreements-treaties, eurlex, stortinget | HTML, API or MCP text | no PDFs to OCR (stortinget sends pre-1993 scans to stortinget-historisk) | — |

Every plugin was checked (a search of all SKILL.md, references, scripts
and docs for OCR, tesseract, scans and text layers, 2026-12-03). Only nbno
runs OCR. Where other skills meet a scan they either show Claude page
images (stortinget-historisk, untc, kildesjekk via Zoteus) or give the
link (efta-court, regjeringen). The PDFs of icj (PCIJ volumes included) and
ets were not sampled for scans: if a scanned one turns up, the image route
untc uses is the first answer, not OCR.

The needs differ: a whole book with a text layer (nbno), a few digits on
page edges (historisk), a few pages' text (regjeringen, untc). Only the
tessdata fetch (`fetch_tessdata`, ~40 lines in nbno) would be common.

## How much regjeringen needs it

Sampled 2026-12-03 (25 citations tried; for each PDF found, the text
layer checked on 5 pages):

- **NOUs 1994 on: text** (11 of 11 sampled, 1994–2003). The site has ~760
  NOUs; ~710 are from 1994 on.
- **NOUs before 1994: ~50 on the site** (1972–1993, 1–5 a year; 1994
  has 23). Of 5 sampled, 2 are scans (NOU 1991: 1, 212 pp; NOU 1993: 15,
  40 pp), 2 have text (NOU 1990: 20, NOU 1992: 4), 1 has no PDF (NOU
  1993: 4, web text only). Five other pre-1994 NOUs tried are not on the
  site. Estimate: **15–25 scanned NOUs**.
- **Propositions and white papers, 1996–2000: often no PDF at all** (Ot.prp.
  nr. 10 (1996–97), Ot.prp. nr. 3 (1998–99), St.prp. nr. 9 (1996–97)):
  web text only. OCR does not help there; the printed page comes from
  stortinget-historisk's scans (to 2005) or lovdata-pro, as the skill
  already says. From 2000–01 on: text PDFs.
- **Hearing responses: text.** 15 of 16 PDFs sampled from a 2009 and a
  2017 hearing have a text layer; one 28-page response is mixed.

So regjeringen's scans are a small, closed set: some NOUs from before 1994.

## Options

### A. A shared OCR tool in `shared/`: not recommended

Moving nbno's pipeline to `shared/` would copy ~660 lines into every plugin
that carries it (a plugin cannot reference files outside its folder), for
needs that do not match it: historisk reads digits from strips, regjeringen
needs a few pages, not a searchable PDF. The one common piece, the
tessdata fetch, is small enough to copy where it is needed. Revisit if a
third skill needs whole-document OCR.

### B. regjeringen and its scanned NOUs

1. **Nothing (as now).** `pages` on a scan says so and gives the
   `#page=` link; the user reads the page. Cost: none. Loss: no quotation
   or pinpoint check from ~20 old NOUs inside a conversation or kildesjekk.
2. **Page images for Claude to read**, as stortinget-historisk does:
   `pages REF 33 --images` renders the PDF pages (pdftoppm is on the local
   VM) to PNG in `<connected folder>/regjeringen/`, Claude stages them
   with `device_stage_files` and reads them. Cost: ~40 lines, a staging
   step, and files in the user's folder for every look (an exception to
   "write there only when asked"). Accurate, including diacritics and
   italics; slower per page; the printed number is read off the image.
3. **Local OCR of the requested pages**: `pages` on a scan renders the
   range (plus one page either side, to settle printed numbers) and runs
   tesseract with the `nor` model (fetched once into the run directory,
   as nbno does). Cost: ~80 lines and tests, ~4 s a page, a 2–4 MB model
   download per session. Output: plain text with `[s. N]` and an OCR
   caveat; kildesjekk's existing OCR rules apply. Nothing lands in the
   user's folder.

**Maintainer's decision (2026-12-03): B1, and no shared OCR tool (A).**

**Recommendation was: B1 now, B3 if old NOUs turn up in practice.** The set is
small and old, and the user can open the `#page=` link (lovdata-pro may
have the same NOUs; not checked). If the maintainer or a kildesjekk run hits one, B3 is the
better build: it stays in the local shell, writes nothing to the user's
folder, and gives text kildesjekk can compare.

## Not affected

- stortinget-historisk stays as it is: Claude reading the page images is
  more accurate on Fraktur than tesseract without a Fraktur model.
- nbno's pipeline stays in nbno.
