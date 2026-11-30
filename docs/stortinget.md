# stortinget — feasibility study (not built yet)

Status 2026-11-30: feasibility study only. No plugin exists. All findings
below come from live probes from a residential IP on 2026-11-30 with an
honest UA (`<skill>-skill/<version> (+https://github.com/StianOby/claude-legal-tools)`),
unless marked otherwise.

**Not yet tested:**

- reachability of stortinget.no, data.stortinget.no and regjeringen.no from
  the Cowork cloud sandbox (lovdata.no blocks Anthropic's cloud by IP, so
  check before building);
- a live side-by-side with Lovdata Pro (needs the logged-in browser; the
  Lovdata side below comes from `plugins/lovdata-pro/…/references/lovdata-pro-mapping.md`).

## Summary

- **Modern documents:** Stortinget's open-data API (data.stortinget.no)
  needs no login and no browser, returns structured XML and accepts the
  honest UA. It is under NLOD. Phase 1 is a plain Python script.
- **Historical archive (1814–2005):** a minimum is feasible: find the case,
  turn a pinpoint into page images, download a page range as a PDF.
  Full-text search of the scans is not.
- **Lovdata:** for documents Stortinget publishes itself, Stortinget is
  cheaper and authentic. Lovdata keeps three roles: a law's list of
  preparatory works, bills from before 1996–97, and Innstillinger
  1991/92–1992/93.
- **regjeringen.no:** about half of all cases start from a government
  document that exists only there. Plan: a separate skill. The Stortinget
  skill resolves the link (title and PDF URL) but does not parse the text.

## Access and limits

| Host | Access | Limits |
|---|---|---|
| data.stortinget.no | XML API, no auth, honest UA OK | NLOD. **100 calls/min** (HTTP 429 above). Stortinget must be named as the source |
| www.stortinget.no | HTML. Pages are React with server-rendered props: the data sits as JSON in `ReactDOM.hydrate(React.createElement(Components.X, {…}))` | robots.txt: `Crawl-delay: 5`. Fine for lookups, not for bulk |
| www.regjeringen.no | HTML + PDF, honest UA OK | robots.txt disallows only `/contentassets/*.xml$` |

Useful API calls (`https://data.stortinget.no/eksport/…`):

- `sesjoner` — sessions, 1986–87 onwards.
- `saker?sesjonid=2024-2025` — the session's cases. The case id is the
  `<id>` at the case's own indentation; earlier `<id>`s in each record
  belong to the proposers and parties.
- `sak?sakid=N` — one case, with `publikasjon_referanse_liste` (type,
  `eksport_id`, `lenke_url`). About 7 % of calls returned HTTP 500 in
  testing (7/104 in 2024–25, 2/108 in 2005–06): fall back to the web page.
- `publikasjoner?publikasjontype=T&sesjonid=S` — list with formats and PDF
  URLs. Types that work: `innstilling`, `referat`, `dok8`, `dok12`,
  `dokumentserie`, `lovvedtak`, `innberetning`.
- `publikasjon?publikasjonid=ID` — the full document as XML
  (Innst. 106 L (2024–25): 33 KB, 0.08 s). 404 when the listing has no XML.
- `stortingsvedtak?sesjonid=S` — decisions with text. **`sakid=` is ignored
  silently** (it returns the current session): filter the session list by
  `sak_id`.
- `skriftligesporsmal`, `sporretimesporsmal`, `interpellasjoner`
  `?sesjonid=S`. The written-questions list is 10.8 MB for 2024–25
  (3,234 questions): look up single questions.

## Phase 1 sources

| Source | API route | Coverage | Formats (counts per session) | Page pinpoints | Notes |
|---|---|---|---|---|---|
| **Saker** | `saker`, `sak` | From 1986–87 | XML (case data) | n/a | HTTP 500 on ~7 % → web page `Saker/Sak/?p=<id>` |
| **Innstillinger** | `innstilling` | Listed from 1993–94. XML from 1999–2000 | 2024–25: 552 HTML + XML + PDF. 2001–02: 376 XML, 374 PDF. 1993–99: no XML or PDF, **web page only** | PDF running header ("4 Innst. 1 S – 2024–2025"). The XML has no page breaks | 1993–99 web pages hold the full text. Longer ones are split into chapters (`…/inns-199596-200/1/`); `?lvl=0` gives the whole document (Innst. S. nr. 200 (1995–96): 36 KB of text instead of the 2 KB stub). No page numbers |
| **Referater** | `referat` | From 1993–94 (partial) | 2024–25: 112 XML, 104 PDF. 2001–02: 182 XML, 185 PDF. 1995–96: 34 listed, 10 PDF | Stortingstidende page in the running header (see below) | The list mixes Storting, Odelsting, Lagting, open hearings (`refh-`) and the European Committee (`europautvalget`): filter on `undertype` or the path. A meeting is 313 KB of XML split by speaker (`Hovedinnlegg`, `Replikk`, `Presinnlegg`, `Votering`). The 1995–96 European Committee PDF had **no text layer** |
| **Lovvedtak / Besl. O.** | `lovvedtak` | From 1999–2000 | 2024–25: 140 HTML + XML + PDF. 2001–02: 98 XML + PDF. 1995–96: 3 listed, nothing | PDF header ("2 Lovvedtak 5 – 2024–2025") | Before 2009 the case data types them as `vedtak` (`beso-…`) |
| **Grunnlovsforslag (Dok. 12)** | `dok12` | Only the sessions in which proposals can be made: 1999–2000, 2003–04, 2007–08, 2011–12, 2015–16, 2019–20, 2023–24 (+1 in 2024–25) | PDF only up to 2003–04 (21 each). XML + PDF from 2007–08 | PDF header ("10 Dokument nr. 12 – 2003-2004") | Before 2007–08 the PDFs sit under `pdf/dokumentserien/` |
| **Representantforslag (Dok. 8)** | `dok8` | From 1999–2000 (92) | 2024–25: 284 HTML + XML + PDF. 2001–02: 153 XML, 149 PDF | PDF header ("2 Representantforslag 5 S – 2024–2025") | — |
| **Dokumentserien** | `dokumentserie` | Listed from 1995–96 | **Mostly PDF only.** 2024–25: 33 entries, 4 with XML, 56 PDF links. 2001–02: 18 entries, 17 PDF. 1995–96: 1 entry, 21 PDF | PDF header ("2001–2002 11Dokument nr. 4", number glued to the series) | One entry can have many PDFs: main volume, appendices (`dok17-202425-vedlegg.pdf`), or one per chapter (Dok. 15 (1995–96): `dok15/kap1.pdf` …). Large reports (Dok. 4 (2001–02): 359 pp, 1.5 MB). All sampled PDFs had a text layer |
| **Stortingsvedtak** | `stortingsvedtak` | From 1999–2000 (586); 2024–25: 1,260 | XML. Fields: `id`, `sak_id`, date, `stortingsvedtak_nummer`, `_tittel`, `_tekst`, `_type`, links to the case and the decision page | n/a (cite by number) | All records had text: plain text with HTML entities in 1999–2000, HTML now. Types: Anmodninger, Allminnelige vedtak (sic), Budsjettvedtak, Henstillinger, Grunnlovsvedtak; 22 of 586 in 1999–2000 had no type |
| **Innberetninger** | `innberetning` | From 2009–10 (3); 2015–16: 4; 2024–25: 7 | XML + PDF (2015–16: 3 of 4 with XML) | PDF | Low value, cheap |
| **Link to regjeringen.no** | `lenke_url` in `sak` → `https://www.regjeringen.no/id/<ID>` | From 1996–97; earlier ids → 404 | Title + PDF link. 1996–97 Ot.prp.: web text only (`?ch=N`) | — | Link only, no parsing. Full text → regjeringen.no skill. Earlier bills → lovdata-pro |

### Stortingstidende pages in meeting PDFs

Every Storting meeting PDF sampled (2002–03, 2005–06, 2009–10, 2014–15,
2017–18, 2020–21, 2024–25) carries the Stortingstidende page in the
running header, so debate pinpoints can be resolved. The page number is
often glued to the year, and the order varies:

| Example (pypdf text) | Meaning |
|---|---|
| `3696 2025` | p. 3696 |
| `2005746`, `2005 747` | p. 746, 747 |
| `15532010`, `1554 2010` | p. 1553, 1554 |
| `2021 5155` | p. 5155 |

Split it using the sequence: page numbers rise by one per PDF page.
1999–2000 was not checked (the sample position had no Storting PDF).

## Not in phase 1

| Item | Where | Why |
|---|---|---|
| Historical archive (1814–2005) | Phase 2 | Undocumented endpoints; page numbers must be checked per volume; citation forms change over time |
| Questions (written, question time, interpellations) | Phase 2 | Low–medium value for law; lookup by id |
| Full text of Prop., Meld. St., Ot.prp., St.prp., NOU | regjeringen.no skill (phase 3) | Hosted only there |
| Bills before 1996–97 | lovdata-pro | regjeringen.no → 404; Lovdata has Ot.prp. from 1984/85 |
| A law's list of preparatory works | lovdata-pro (`RFA/lov/…`) | No equivalent at Stortinget |
| OCR of historical pages | Phase 3, optional | Language data must be downloaded; Fraktur gives more errors |
| Zotero output | Phase 3 | Maintainer decides the mappings (docs/zotero-ready.md) |
| Vedtak i korthet, Statsbudsjettet pages, Saker ventet fra regjeringen, Tema A–Å | Dropped | Summaries or navigation, not sources |
| Full-text search of the historical archive | Dropped | Would need OCR of the whole series |
| Bulk or local copies of the modern archive | Not planned | Crawl-delay 5 s; live lookups are cheap |
| Committee hearings and written input | Not assessed | Not on the main page; not probed |

## Lovdata vs. Stortinget

| | Stortinget (measured) | Lovdata Pro (repo notes) |
|---|---|---|
| Access | Plain HTTP, no login, works without a browser | Cowork browser + login + pasted helper. lovdata.no blocks the cloud |
| Size and speed | Innst. 106 L: 33 KB XML, 0.08 s | Preparatory works often 1–3 MB |
| Authenticity | The authentic text plus the authentic PDF | Lovdata's edition |
| Terms | NLOD | Brukervilkår § 2.2 (docs/lovdata-pro-terms.md) |
| Debates | Yes | No (Lovdata's Storting types: NOU, PROP, INNST, REPFOR, GLFOR, SDOK, LOVVED, OTMELD, PRE) |
| Page pinpoints | From the PDF | Page anchors in the text (`s1827`) |
| Coverage gaps it fills | 1993–99 Innst. as web text | Ot.prp. 1984/85–1995/96; Innst. from 1991/92 |

When building, split the trigger descriptions: lovdata-pro currently
triggers on "Innst." and "Dok.".

## regjeringen.no

Prevalence, from about 100 sampled cases per session:

| Session | Cases with a regjeringen.no document | Share of document links (Referat links excluded) |
|---|---|---|
| 2024–25 | 40 / 104 (38 %) | 19 % |
| 2012–13 | 60 / 112 (54 %) | 26 % |
| 2005–06 | 54 / 108 (50 %) | 30 % |

- Stortinget hosts no Prop./Meld. text; it links by id (`regjeringen.no/id/PRP201220130171000DDDEPIS`).
- That id resolves with an honest UA. Modern documents have a PDF at
  `/contentassets/<hash>/no/pdfs/<id>.pdf`.
- Meld. St. currently have no route in the repo (lovdata-pro excludes them).

**A separate skill — pros:** much of regjeringen.no never reaches the
Storting (NOU, consultations, circulars); the 1024-character description
limit; separate versions and tests; kildesjekk can call it directly; an
unrelated site structure.

**Cons:** following a case end to end needs two skills, and Cowork cannot
install one plugin as a dependency of another; some duplicated code
(`shared/` limits this); two plugins to maintain.

**Decision proposed:** two skills. The Stortinget skill resolves regjeringen.no
ids to title and PDF link, so it works alone.

## Historical archive (phase 2)

Entry: `/no/Saker-og-publikasjoner/Stortingsforhandlinger/` (component
`DigiStartside`). Every page puts its data in the React props.

### Search (all server-side, scriptable)

Query keys: `tab` (`Index` | `Topic` | `Publication` | `Speaker`), `s`
(text), `y`/`yw` (from/to year), `pid` (main-register period, e.g.
`1945-1954`), `p` (session, e.g. `1951`, `1989-90`), `ptid` (publication
type), `page`.

- **Main registers** (`tab=Index&s=…&y=1814&yw=2005`): cases grouped by
  session → `Saksside/?pid=…&mtid=…&vt=a&did=DIVL…`.
- **Keywords and topics:** `GET /DigiStartside/LiveSearch?s=<≥3 chars>&pid=&m=`
  returns plain JSON (topic → `Saksliste` links per register period). Use it
  for historical spelling (Gageringsvæsen → Lønnsvesen; Grundloven →
  Grunnloven).
- **Publication titles** (`tab=Publication&pid=…&p=…&ptid=…&s=…`): a list of
  documents, linked straight to the reading view. **The `ptid` codes differ
  by period**: for 1989–93, 3 = Stortingstidende and 4 = Register; for
  1945–54, 4 = Stortingstidende; 1814–70 has nine types. Read
  `publicationTypeDropDown` from the page first.
- **Speaker register** (`tab=Speaker&s=…`): a speaker's contributions with
  printed pages linked to image ids.

Register periods: 1814-1870, 1871-1891, 1892-1900, 1900-10, 1911-1924,
1925-1934, 1935-1945, 1945-1954, 1955-1961, 1961-1970, 1970-1981,
1981-1985, 1985-1989, 1989-1993, 1993-1997, 1997-2001, 2001-2005.

### Case page and reading view

- `Saksside` (component `DigiSaksside`) lists the case's documents by group
  (e.g. "Innstillinger og Beslutninger", "Stortingstidende"). Each link
  pairs a printed reference with a page image, e.g. `S.tid. 3687-3691` →
  `Lesevisning/?p=1989-90&paid=7&wid=a&psid=DIVL14&pgid=c_0629`.
  `proceedingIndexPageLink` is the scanned main-register page.
- `Lesevisning` (component `DigiLesevisning`): `p` = session, `paid` = part
  (Del: 6 Innst., 7 S.tid., 8 O.tid./L.tid./Lover, 9 Register in 1989–90),
  `wid` = volume letter (`a`, `aI`, `c`, `O`), `psid` = publication,
  `pgid` = image. Props: `pageListIds` (the publication's images in order;
  one Innst. = 3 images, S.tid. 1989–90 = 4,633 across volumes a–c),
  `pageImageParameters`, `digiPublicationOverview` (chapter navigation, e.g.
  the meetings in S.tid.), `digiProceedingLinkList` (cases in the
  publication). Without `psid` the page list is empty.

### Images and PDF

- Image: `GET /DigiLesevisningImage/Get?pageId=<pgid>&indexPeriodId=&periodId=<p>&partId=<paid>`
  → JPEG, 90–360 KB, ~0.1 s (1814: 1552×2621; 1990: 2842×4154, greyscale).
- PDF: `GET /api/DigiLesevisningApi/GetPdf?fromPage=A&toPage=B&indexPeriodId=&periodId=<p>&partId=<paid>&volumeId=<wid>&divId=<psid>&fileName=<x>`.
  `fromPage`/`toPage` are **1-based positions in `pageListIds`**, not image
  numbers. **At most 250 images.** 7 pages: 680 KB, 0.6 s. **No text layer**
  (iTextSharp, images only).
- No session or cookie needed for either.

### Printed page vs. position

The site's "side N" (alt text, page selector) is the **position in
`pageListIds`, not the printed page.** Checked against page headers:

| Volume | Position | Image | Printed page |
|---|---|---|---|
| 1814, Det 1. overordentlige Storthing | 116 | `O_0118` | 116 |
| S.tid. 1989–90 | 3664 | `c_0629` | 3687 |

The offset differs by volume (front matter, plates, volume breaks). To
resolve a pinpoint: guess a position, fetch the image, read the header (a
crop of the top 12 % is enough; modern headers are crisp), correct.
Usually 1–3 fetches. Links on case pages and in the speaker register give
known printed-page → image pairs for free.

### Printed main registers (reverse lookup)

The stortingsarkivet page "Registre til stortingsforhandlinger" links the
printed main registers as OCR'd PDFs
(`/globalassets/pdf/stortingsarkivet/hovedregister_1814-1891_…pdf`,
`…/historiske-registre/hovedregister_<period>_…_ocr_opt.pdf`), 1814–2001.
1945–1954: 18.3 MB, 806 pages, with a usable text layer
("[innst.] S. nr. 196, S.tid. 2157. Jfr. O.tid. 681-83"). Searching one
period's register for a page reference ("S.tid. 2157") finds the case
that cites it. Download only the period needed (a single known item,
fetched live; CLAUDE.md "Corpora").

### Difficulties

1. No printed-page metadata (above).
2. Citation forms change: 1814–1842 month + page; 1845–54 a transition;
   then Del/volume and document number ("St.forh. 1951 D. 3a",
   "S.tid. 1989-90 s. 3687", "Innst. O. II"). Needs a parser; map `paid`
   and `wid` per period, and read `ptid` live.
3. Documents (Prop., Innst.) start at page 1 each; S.tid. runs on. A
   pinpoint into a document needs the document first (title search).
4. No text. Early volumes are Fraktur. OCR needs language data (the sandbox
   has eng + osd only; nbno already downloads tessdata). Optional, per
   page range.
5. Undocumented endpoints (props, `/DigiLesevisningImage/Get`,
   `/api/DigiLesevisningApi/GetPdf`): fixtures plus a live smoke check.
6. Cryptic registers: abbreviations (Andr., Indst., Oth. Besl., D.) and old
   spelling. LiveSearch helps.
7. Personal data: registers name private people (petitioners, estates).
   Live lookups only; no bundled index; anonymise fixtures.
8. nb.no is no shortcut: it holds Stortingsforhandlinger volumes (2,263
   catalogue hits), but the sampled volumes (1871, 1885, 1963) were
   limited to the library itself or Norwegian IPs, and no sampled item was
   marked public domain, so no ALTO text.

### Minimum commands

- `hist-find` — search registers, keywords, titles, speakers → case and
  documents with page links.
- `hist-pages` — volume or document + printed page range → check the
  offset → PDF (≤ 250 images) to outputs.
- `hist-cite` — pinpoint → that period's printed register → case.

## Phases

1. **Modern core:** the phase 1 sources table above, as one Python script.
   Text follows the source-text rules (`shared/source-text/`); page
   pinpoints come from PDFs. Hand over to lovdata-pro for a law's list of
   preparatory works and for pre-1996–97 bills.
2. **Historical minimum** (above) and questions.
3. **regjeringen.no skill**, optional OCR, Zotero.

Before building: test all three hosts from the Cowork cloud sandbox, and run
a side-by-side with Lovdata Pro in Cowork.
