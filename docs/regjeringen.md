# regjeringen — plan and design notes

Phase 3 of the Stortinget plan (`docs/stortinget.md`, "regjeringen.no"):
a separate skill for the government documents that exist only on
www.regjeringen.no: Prop., Meld. St., NOU and the older Ot.prp., St.prp.
and St.meld. Status 2026-12-02: **0.1.3** ("Built in 0.1.0", "0.1.1" … "0.1.3" at the
end); tested in Cowork (0.1.0 8/8, 0.1.1 retest passed: `docs/regjeringen-v1-test.md`). Routing against lovdata-pro: regjeringen
first (decision 8, 2026-12-02).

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
| St.meld. nr. 42 (1999–2000), `pdfa` | 101 | yes | **no: web edition** (web p. 60 = printed p. 42) |
| NOU 1999: 2, `pdfa` | 132 | yes | **no: web edition** |
| NOU 1991: 1, Xerox scan | 212 | **none** | page labels only |

**`…/pdfa/` is a web edition, `…/pdfs/` the printed layout** (checked
2026-12-25 on 11 and 10 documents, 1995–2019): the first is set anew in one
column (median line 74–81 characters) with its own page numbers in the
header, the second is the printed two-column page (47–49). Compared with the
scans on nb.no: St.meld. nr. 42 (1999–2000) web p. 60 = printed p. 42; NOU
1997: 4 has 1,015 web pages, 649 printed; NOU 1996: 21 has 219 and 159. The
switch comes in 2002. "Printed page = PDF position" was first recorded from
the header number alone, which is right only for `pdfs`.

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

### Høringer (probed 2026-12-02)

13 requests with the honest UA from a residential connection; none
challenged.

- **List** `/no/dokument/hoyringar/id1763/`: 7,053 hearings, newest first,
  the same `listItem` markup as the other lists plus
  `<p class="event-details">` with "Høringsfrist: dd.mm.yyyy" and "Status:
  På høring / Under behandling / Ferdigbehandlet". Filters: topic
  (`topic=`), ministry (`ownerid=`), year (`from=01.01.2001&to=31.12.2001`;
  the oldest bucket is "1990–1999", 67 hits). No status filter. `term=`
  searches as the other lists do.
- **Hearing page:** `<h1>`, "Dato:", ministry, "Status:", "Høringsfrist:";
  "Resultat av høringen" with a link to the result once closed (the GDPR
  hearing, id2564300 → Prop. 56 LS (2017–2018)); "Høringsbrev" as HTML
  with **"Vår ref.: 17/4200 …"** (the ministry's case number: the best
  identifier); "Høringsnotat": PDFs under `/contentassets/<guid>/…pdf`
  with a text layer; "Høringsinstanser": the list of addressees as text;
  "Høringssvar" → "Se publiserte høringssvar" (`?showSvar=true&page=1`).
- **Responses:** `<ul class="link-list" data-horingssvar-list>`, 100 a
  page ("Viser 1-100 av 134 treff"), each `<li id='…'
  data-instans='<category>'>`. Two kinds:
  - a PDF uploaded by the ministry (`/contentassets/<guid>/baom.pdf`,
    "Barneombudet (PDF, 526KB)"), text layer present;
  - a form submission, `?uid=<guid>`: a page with "Dato:", "Svartype: Med
    merknad / uten merknader", `<div class="article-body">` (text typed
    into the form, often empty) and "Vedlegg" links
    `…/Download/?vedleggId=<guid>`.
  Newer hearings group respondents (`data-instans`: Kommune,
  Arbeidsgiverorganisasjon …; filter `horingssvar_filter=`); older ones
  have "Ugrupperte svar". `consterm=` filters by **respondent name** only
  ("Datatilsynet" → 1, "foreldre" → 0): there is no search in the
  responses' text.
- **Old hearings (2001):** the letter is the page body, "Høringsfrist:"
  in prose ("22. mars 2002"), "Vår ref" in a table; each attachment is a
  page of its own (`/no/dokumenter/21122001-vedlegg-1-…/id94341/`) that the
  list shows as a separate "Høring". A lookup must recognise those and
  go to their hearing.
- **Personal data:** private individuals answer hearings and are named in
  the response list. Live lookups only; anonymise any fixture.

## Maintainer's decisions on høringer (2026-12-02)

1. **Scope: consultation paper and responses.** Find a hearing, read its
   letter and consultation paper (text and printed pages, as for a
   Prop.), list its responses, and read a single response by respondent
   name. One response at a time, never all of a hearing's responses in
   bulk.
2. **No Zotero route for now.** Build the lookup first; decide a mapping
   later (the duplicate check would use "Vår ref.").
3. **kildesjekk is not wired to hearings.** It keeps its current handling.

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
   need OCR (nbno reads pages with tesseract; stortinget-historisk
   reads page headers with tesseract; regjeringen's scanned PDFs). Before
   v2, assess moving the OCR to `shared/` (as `shared/local-route/`):
   what each skill needs (whole documents vs. page headers, `nor` data,
   the ~170 s call limit and chunking, cloud vs. local VM), and what a
   shared copy would cost. **Assessed 2026-12-03: `docs/ocr.md`** (no
   shared tool; regjeringen's scans are some NOUs before 1994).
6. **Zotero after v1**, per `docs/zotero-ready.md`: the maintainer then
   chooses the item type and mapping.
7. **Name `regjeringen`.** Its description triggers on Prop./Meld. St./
   NOU/Ot.prp./St.prp./St.meld./rundskriv citations and regjeringen.no
   links.
8. **Routing against lovdata-pro: decided 2026-12-02, regjeringen first** (`docs/regjeringen-lovdata-pro-comparison.md`; lovdata-pro +24.5 % tokens, +92 % wall time; it keeps a law's list of preparatory works, bills before 1995–96 and printed pages where regjeringen.no has no PDF). Before the test: Both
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
   kildesjekk wiring later. Protocol, decision rule and orchestrator
   prompt: `docs/regjeringen-lovdata-pro-comparison.md`.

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

## Built in 0.1.0 (2026-12-01)

One script, `scripts/regjeringen.py`, on the local route only (exit 6 on
a Cloudflare challenge, i.e. when run in the cloud by mistake):

- `doc REF`: metadata (Dublin Core tags; ministry as named at the time),
  the article-info lines, files (correction letters flagged), the Storting
  link, related documents, and the table of contents with `[ch N]`.
- `text REF --ch N | --section 3.1 | --all`: the reading view through
  `source_text.py`. `--section` takes the section's div and its
  subsections' (`kap11-3`, `kap11-3-…`) plus the chapter's footnotes the
  section cites. Single pages (rundskriv, old layouts) from
  `div.article-body`; the 1995–96 layout's chapter pages as `[ch N]`.
- `pages REF 33-35`: PDF text with `[s. N]` markers (printed numbers voted
  from the page edges, as in stortinget), `--file N` for another PDF; a
  scan without a text layer is reported (no OCR in v1).
- `pdf REF --out DIR [--pages A-B]`: the whole PDF or a printed range.
- `search TEXT --type prop|meld|nou|rundskriv|all`: the site's search.
- REF: citations (the `/id/` scheme, budget documents by search, exit 3
  with the ministries' documents), rundskriv numbers, URLs.
- Anti-crawling (decision 3): `MAX_REQUESTS` 60 per run (one long
  document read in full is ~15–25), `MAX_SEARCH_PAGE` 5, a 1 s gap, no
  command that takes a list; SKILL.md tells Claude to decline harvesting.
- pypdf installs on first use into `<dir>/pylib` with the lock as
  constraints (falls back to unpinned, and says so).

Facts found while building (2026-12-01):

- **No whole-document view** (`?ch=all` gives the front page); the table
  of contents is only on the chapter pages (`a[data-longdoc-hash]`). A
  14-chapter Prop. reads in ~15 s.
- **`[ch N]` is the site's page, not the chapter number:** NOU 2023: 1
  `[ch 12]` is chapter 11 (`[ch 1]` is the preface). SKILL.md says to
  prefer `--section`.
- **Footnote references** are `span.krnl_footnote > a` (no `<sup>`); the
  notes sit at the chapter's end in `div.footnotecontainer` under a
  "Fotnoter" heading, each `a.footnoteitem` then a `<p>`.
- **List markers come from the site's CSS** (read from its stylesheet):
  `ul.krnl_list_line` draws "- " (the number in "- 1. Loven gjelder …" is
  typed in the text), `krnl_list_lower-alpha-parenthesis` draws "a) ",
  `krnl_list_none` nothing, and `krnl_list_decimal`, `lower-alpha`,
  `lower-roman` … are CSS list styles. `ul_style()` maps them.
- **Headings:** chapter classes (`K-DEL-KAPITTEL`, `-VEDLEGG`, `-VEDTAK`,
  `-TILRSTAD`, `O-TIT-KAPITTEL`) are `#`; numbered headings by the
  number's depth; unnumbered ones (`K-TIT-MUTIT`, box titles) one level
  below the last numbered heading.
- The list pages show **50 hits a page**, the general search 20; a term
  search is sorted by best match (`sortby=0`, "Beste treff"); `sortby=1`
  ("Dato") gives newest first.
- **Rundskriv by number:** the search, then prefix + number without the
  year, then the "Nr:" field of the first three hits, then (for this
  year or last) the first two pages of the newest-first list. GI-08/2026
  is found only by the last step.
- "Opprinnelig utgitt av" is a `span.date` in the article-info.
- Some download links put `title` before `href` (NOU 1991: 1): the link
  patterns accept any attribute order.

## 0.1.1 (2026-12-01, after the first Cowork test)

The first Cowork test (`docs/regjeringen-v1-test.md`) passed 8/8 and
found 9 issues, all handled in 0.1.1: `cryptography` in the lock (the
PDFs are AES-encrypted), `EXIT n` printed for non-zero exits, the PDF
packages installed once per run directory, pypdf's warnings silenced,
`doc` numbering files as `--file` counts them, the original edition
(`/opri/`, "Opprinnelig utgave") marked and never taken as the main PDF,
long text written to `<dir>/out/` instead of needing `--out`, `--out` into
the user's folder only on request, and a "no PDF" NOTE in `doc`.

## 0.1.2 (2026-12-01, after the retest)

The retest of 0.1.1 passed every observable check
(`docs/regjeringen-v1-test.md`). One change: the first PDF command in a
run directory prints `[pylib] installing pypdf and cryptography …`, so a
later call without that line shows the packages were reused.

## 0.1.3 (2026-12-02, after the comparison with lovdata-pro)

A rundskriv's own date from its text ("date in the rundskriv itself"),
regjeringen.no's date labelled as the web date; `pages` on an HTML-only
rundskriv no longer points to stortinget-historisk; SKILL.md on PDF text
that the page does not show. Details:
`docs/regjeringen-lovdata-pro-comparison.md`.

## 0.2.2 (2026-12-02)

L, S and LS share one number series per session and the `/id/` link has
no letter, so `doc "Prop. 70 S (2023–2024)"` opened Prop. 70 LS without a
word. `load` now prints `NOTE: Prop. 70 (2023–2024) is Prop. 70 LS, not S`
and uses the page's own citation from there on (the Zotero item already
took it from the page's `<h1>`).

## 0.3.0 (2026-12-03): høringer

Built on the probe and the decisions above.

- `search --type horing` uses the hearings list; each hit shows its
  deadline and status.
- A hearing is found by URL or by its case number (`doc "høring
  17/4200"`, also "Vår ref. 17/4200 …"): the hearings list is searched
  with the number (it finds 17/4200 and 25/4381 as the only hit) and the
  hit is accepted only if its page's "Vår ref." starts with it.
- `doc` on a hearing prints status, deadline, case number, the result
  (the Prop. that followed), the consultation paper's PDFs (`pages` and
  `pdf` read them as for a Prop.), an old hearing's attachment pages, and
  whether responses are published. The date is DC.Date, the day it was
  sent out.
- An old attachment page ("21.12.2001 Vedlegg 1 …", typed as a hearing)
  has no link to its hearing; `doc` finds it in the hearings list on the
  same date (the filter needs `to` = date + 1: from = to gives nothing),
  same ministry, not itself an attachment.
- `responses HEARING` lists the responses (100 a page, `--page`, capped
  like search); `--name` filters by respondent name as the page's own
  filter does, takes an exact match (ignoring "(uten merknader)") or a
  single hit, lists several (exit 3), and reads **one**: a PDF, or a
  form response's page (date, Svartype, typed text, up to 3 attachments).
  Response PDFs get `[s. N]` when printed page numbers are found (the
  same detection as for a Prop.; Datatilsynet's 102-page response to the
  GDPR hearing: s. 1–102), else `[PDF p. N]`.
- `zotero` refuses a hearing (exit 2): no mapping yet (decision 2).
- kildesjekk is unchanged (decision 3).
- **No Cowork test yet** (maintainer, 2026-12-03): hearings are niche and
  may see little use, so testing is deferred until they are used. Tested
  so far: offline tests, and the commands run live from a residential
  connection (GDPR hearing 17/4200, its 134 responses, Datatilsynet and
  Barneombudet read, the 2001 revisorloven hearing and its attachment page).
