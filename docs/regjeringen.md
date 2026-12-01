# regjeringen — plan

Phase 3 of the Stortinget plan (`docs/stortinget.md`, "regjeringen.no"):
a separate skill for the government documents that exist only on
www.regjeringen.no: Prop., Meld. St., NOU and the older Ot.prp., St.prp.
and St.meld. Status 2026-12-01: **probed, decisions made, pre-build
checks passed, not built.**
Routing against lovdata-pro waits for a Cowork comparison (decision 8).

All findings come from probes from a residential IP on 2026-12-01 with an
honest UA (`regjeringen-skill/0.1.0 (+https://github.com/StianOby/claude-legal-tools)`),
unless marked otherwise. From the cloud sandbox every request gets a
Cloudflare 403 challenge whatever the UA (2026-11-30, `docs/stortinget.md`).

## What the site gives us

### The `/id/` resolver

`https://www.regjeringen.no/id/<unik_id>` redirects to the document page.
The id is `<TYPE><session years><number, 4 digits><suffix>`:

| Sample | Result |
|---|---|
| `PRP201220130171000DDDEPIS` (Prop. 171 L (2012–2013)) | 200 → `/no/dokumenter/prop-171-l-20122013/id728365/` |
| `PRP202420250100000DDDEPIS` (Prop. 100 LS (2024–2025)) | 200 |
| `STM202420250001000DDDEPIS` (Meld. St. 1 (2024–2025)) | 200 |
| `STM199920000042000DDDEPIS` (St.meld. nr. 42 (1999–2000)) | 200 |
| `STM199519960001000DDDEPIS` (St.meld. nr. 1 (1995–96)) | 200, **older page structure** (below) |
| `OTP199619970001000DDDEPIS`, `OTP199819990003000DDDEPIS`, `OTP200720080003000DDDEPIS` | 200 |
| `OTP199519960001000DDDEPIS` | 404 |
| `NOU202320230001000DDDEPIS`, `NOU199919990002000DDDEPIS`, `NOU199119910001000DDDEPIS` | 200 |
| `NOU198519850001000DDDEPIS` | 404 |
| `PRP202420250001000DDDEPIS` (Prop. 1 S (2024–2025)) | **404**: budget propositions are one per ministry, with the ministry in the id: `PRP202420250001BFDDDDEPIS` (BFD) |
| `STP200320040001000DDDEPIS` (St.prp. nr. 1 (2003–2004)) | 404, presumably the same reason |

So coverage starts around 1995–96 for Storting documents and earlier for
some NOUs (1991: 1 is there, 1985: 1 is not). Earlier bills: lovdata-pro
(Ot.prp. from 1984–85) and stortinget-historisk (scans to 2005).

Prop. 1 LS is `PRP202420250001LS0DDDEPIS`: for number 1 the three digits
after the number are a sub-code. St.prp. nr. 1 is also one document per
ministry (several 1999–2000 slugs). The stortinget skill built
`…0001000DDDEPIS` for these, which 404s; fixed in stortinget 0.2.4.

### Document page

Server-rendered HTML. Metadata in Dublin Core `<meta>` tags: `unik_id`,
`DC.Title` ("Prop. 171 L (2012–2013) - Endringer i adopsjonsloven mv."),
`DC.Title.Subtitle`, `DC.Creator` (the ministry *as named at the time*:
"Barne-, likestillings- og inkluderingsdepartementet"), `DC.Date`,
`DC.Type` (Proposisjon, Stortingsmelding, NOU), `DC.Type.Status`. The body
gives the recommendation line ("Tilråding fra … 31. mai 2013, godkjent i
statsråd samme dag. (Regjeringen Stoltenberg II)"), downloads, the link to
the case on stortinget.no ("Følg proposisjonen på Stortinget") and related
documents (here NOU 2009: 21).

Downloads seen, all under `/contentassets/<hash>/…`: `no/pdfs/<id>.pdf`
(the document), `no/pdfa/` (older ones), `no/epub/`, `no/opri/` (a second
print version, Meld. St. 1 (2024–2025)), `no/rett/rettebrev….pdf` (a
**correction letter**), and loose files for old NOUs (1A, 1B appendix,
English 1E). Some documents are marked **"Foreløpig utgave"** (preliminary
edition) in lists.

### Text: HTML reading view

`<page>?ch=N`, one chapter per page (14 for Prop. 171 L). Clean markup:
`<h1 class="K-DEL-KAPITTEL">`, `<h2 class="K-DEL-SEKSJON">`, paragraphs
with stable ids (`kap3-1-p2`), `<i>` for emphasis, and the table of
contents with section anchors. **No printed page numbers.** The same
structure holds back to 1996–97 (Ot.prp. nr. 3 (1998–99): 20 chapters of
full text, *no PDF at all*). St.meld. nr. 1 (1995–96) uses an older layout:
each chapter is its own page (`/no/dokument/dep/fin/stmeld/19951996/st-meld-nr-1_1995-96/1/id133559/`).
NOU 1991: 1 has no HTML, only PDFs.

### Text: PDF

| PDF | Pages | Text layer | Printed page = PDF position? |
|---|---|---|---|
| Prop. 171 L (2012–2013), FrameMaker | 64 | yes | yes (position 33 → header "Prop. 171 L 33") |
| Ot.prp. nr. 3 (2007–2008) | 7 | yes | yes |
| St.meld. nr. 42 (1999–2000), `pdfa` | 101 | yes | yes |
| NOU 1999: 2, `pdfa` | 132 | yes | yes |
| NOU 1991: 1, Xerox scan | 212 | **none** | page labels only |

PDFs are 0.3–3.8 MB and load in under 0.3 s. Pinpoints ("s. 33") need
the PDF; the scanned ones need OCR.

### Search and listing

- **Site search is server-rendered HTML**: `/no/dokument/prop/id1753/`
  (Prop., 5,818 hits), `/no/dokument/meldst/id1754/`, `/no/dokument/nou-ar/id1767/`,
  `/no/dokument/hoyringar/id1763/`, `/no/sok/id86008/?term=…`. Each hit is
  `li.listItem` with title, link, date, type, ministry and an excerpt;
  `?page=N`. The filter parameters (ministry, session, type, period) are
  not in the static markup; to be read in the build.
- **robots.txt (2026-12-01)** disallows the search's query parameters
  (`?term`, `?q`, `?documenttype`, `?ownerid`, `?sesjon`, `?from`, `?to`,
  …), `/api/*`, `/no/dokumentarkiv/*` and some XML. `docs/stortinget.md`
  says it disallows only `/contentassets/*.xml$`: that is out of date.
- **Sitemap** (allowed): two files, 15 MB, 82,000 URLs, slugs that carry
  type, number and session (`prop-171-l-20122013`, `prop.-1-s-20242025` ×17,
  one per ministry). Counts by slug prefix: prop 2,804, stprp 1,415,
  otprp 1,271, nou 762, meld 522, stmeld 502, horing 5,283, rundskriv 531.

### Rundskriv (probed 2026-12-01)

- **1,768 rundskriv** in the list `/no/dokument/lover_regler/rundskriv/id1762/`
  (89 pages of 20, newest first; the oldest entries were put on the web in
  2003, the documents themselves go back to at least 1992).
- **No `unik_id`, so no `/id/` resolver.** Slugs are unreliable: AI-4/2026
  has the slug `instruks-ai-32024-…`; many have only a title slug
  (`reglement-om-statlige-universiteter-…`), so the sitemap cannot resolve a
  number either.
- **Numbering differs by ministry and period:** GI-08/2026, AI-4/2026,
  EI-03/2026, G-05/2025, F-01-26, F-21-03, H-25/92, G-42/00 (printed
  "G - 42/2000" in the text), KSF 2/2003, I-14/2003, Q-15/08, T-2/08; some
  have no number at all ("Inntektssystemet for kommuner og fylkeskommuner
  2004").
- **Page:** `DC.Type` "Rundskriv"; `<div class="article-info">` gives
  "Dato:", the ministry, "Mottaker:" (a list), "Nr:", "Vår referanse:"
  and, for old ones, "Opprinnelig utgitt av: Justis- og politidepartementet".
  **`DC.Date` and "Dato:" are the web date for the old ones**
  (H-25/92 shows 17.10.2003): the real date must come from the text.
- **Text:** one page, no chapters. Three kinds seen: HTML only (H-25/92,
  22,000 characters; G-42/00, F-21-03), HTML plus PDF attachments
  (F-01-26), and **PDF only** with a stub page (GI-08/2026: the body is
  just the metadata; the text is in `…-ekspedert-1.pdf`).
- **Search by number is unreliable.** In the rundskriv list,
  `?term=H-25/92`, `G-42/00`, `G-05/2025` and `AI-4/2026` put the right one
  first, but `GI-08/2026` and `GI-06/2026` give **0 hits**, `"GI-08/2026"`
  in quotes gives ten other GI rundskriv without it, and `F-01-26` gives
  1,086 hits with the right one first only by chance (newest first). A
  subject search ("advokaters adgang") finds GI-08/2026 at once. So a
  lookup by number must check the "Nr:" field or title for an exact
  match, try a second form (prefix + number without the year, e.g.
  `GI-08`), and when it still misses, say so and ask for the subject or
  ministry instead of paging through the list.
- lovdata-pro also has rundskriv (its description cites "rundskriv
  G-2019-3"): add a rundskriv task to the comparison in decision 8.

## Maintainer's decisions (2026-12-01)

1. **Route: the local route** (`device_bash`, the user's own connection),
   as lovdata-api does for Lovdata. One Python script fetches pages and
   PDFs with the honest UA. PDFs, page pinpoints, OCR and Zotero then work
   as in nbno and stortinget, and the tests are plain Python. Accepted
   cost: the mandatory connected folder, even for a quick lookup.
   (Rejected: a browser helper, which has no route for PDFs to the
   sandbox; a hybrid, which means two code bases.)
2. **Text: HTML for reading and quoting, the PDF for printed pages.** The
   HTML reading view (chapters, paragraph ids, emphasis; through
   `shared/source-text/source_text.py`) is the default text. The PDF gives
   printed pages (`pages 33-35` → text with page markers, plus the PDF
   range), as stortinget does, and the text where there is no HTML. To
   check in the build: that HTML and PDF wording match on a sample.
3. **Search vs robots.txt — decided (maintainer, 2026-12-01).** The
   skill uses the site's own search for ordinary research, although
   robots.txt disallows its query parameters (`?term`, `?q`, `?ownerid`,
   …). Known citations still go through `/id/` (and the sitemap for
   budget documents), which robots.txt allows. **The spirit of the
   robots.txt rule is kept instead: the skill must never be used for
   crawling or mass lookup.** In the build this means:
   - SKILL.md states the rule: searches and lookups serve the user's
     research question, one at a time. Claude declines requests to
     harvest, mirror or bulk-download the site (e.g. "every Prop. from
     2010–2020", "all NOUs as PDFs", walking through every page of
     results), says why, and offers a narrower search instead.
   - The script enforces it too: a cap on result pages per search and on
     documents per run, a 1 s gap between requests, and no command that
     takes a list or range of documents to fetch. Exact limits are set in
     the build.
   - No local copy or index of the site is built, beyond the sitemap
     lookup for one citation.
4. **Scope.**
   - **v1:** Prop. (L, S, LS), Meld. St., NOU, Ot.prp., St.prp.,
     St.meld., and **rundskriv** (see "Rundskriv" above); lookup by
     citation, search, metadata, chapters, pages, PDF, related
     documents, the Storting link (handing over to stortinget).
   - **v2:** høringer (consultation papers and responses). Responses name
     private people: fetched live only, nothing bundled.
   - Not planned: Lovavdelingen's statements (lovdata-pro has those),
     English translations.
5. **OCR in v2, and consider one OCR tool shared between skills.**
   Scanned PDFs exist (NOU 1991: 1); how many is unknown. Several skills
   need OCR (nbno has a chunked tesseract pipeline; stortinget-historisk
   reads page headers with tesseract; regjeringen's scanned PDFs). Before
   v2, assess moving the pipeline to `shared/` (as `shared/local-route/`):
   what each skill needs (whole documents vs. page headers, `nor` data,
   the ~170 s call limit and chunking, cloud vs. local VM), and what a
   shared copy would cost.
6. **Zotero after v1**, per `docs/zotero-ready.md`: the maintainer then
   chooses the item type and mapping.
7. **Name `regjeringen`.** Its description triggers on Prop./Meld. St./
   NOU/Ot.prp./St.prp./St.meld./rundskriv citations and regjeringen.no
   links.
8. **Routing against lovdata-pro: open until a Cowork comparison.** Both
   can give the text of a Prop. or NOU. The working assumption is
   regjeringen for the text of a government document (free, the original
   PDF with page numbers) and lovdata-pro for a law's list of preparatory
   works and bills before 1995–96. But **if lovdata-pro alone is faster
   and cheaper, prefer it**, and regjeringen covers what Pro lacks (Meld.
   St., rundskriv not in Pro, PDFs and page pinpoints if Pro lacks them).
   Decided by a Desktop/Cowork test once v1 runs: the same tasks through
   both skills (e.g. a recent Prop. L chapter, a printed-page pinpoint,
   an NOU passage, a 1998–99 Ot.prp., a Prop. 1 S), measuring time, tokens
   and correctness, one subagent per run. The descriptions of
   stortinget, lovdata-pro and kildesjekk are set after that test;
   kildesjekk wiring later.

## Pre-build checks

1. **Done 2026-12-01: local PASS, cloud BLOCKED** (every path and
   client challenged from the cloud; no mixed route). `device_bash` in
   Cowork reaches regjeringen.no with the honest UA:
   a document page, `?ch=1`, a PDF, a search page (the VM's requests may
   look different to Cloudflare than a desktop's). Protocol and
   paste-ready prompt: `docs/regjeringen-local-route-test.md` (also reruns
   every probe from the cloud sandbox).
2. ~~Probe rundskriv~~ — done 2026-12-01 ("Rundskriv" above).

## Smaller points for the build

- Surface a correction letter (`rett/`) and "Foreløpig utgave" whenever
  they are there.
- The ministry is named as at the time (`DC.Creator`); the page also shows
  today's owner. Cite the former.
- `1 s` between requests, as for stortinget.no.
- Personal data: fetched live, nothing bundled; fixtures anonymised.
- No Python dependencies beyond the PDF text library (pypdf, through
  `requirements.in` and the lock).
