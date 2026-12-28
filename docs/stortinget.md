# stortinget — feasibility study and design notes

Status 2026-11-30: **v1 (0.1.0) built**: all of phase 1 (see "Built in v1"
at the end). The historical archive (phase 2) and a regjeringen.no skill
(phase 3) are not built. All findings below come from live probes from a
residential IP on 2026-11-30 with an honest UA
(`<skill>-skill/<version> (+https://github.com/StianOby/claude-legal-tools)`),
unless marked otherwise.

**Cloud sandbox (Cowork, tested 2026-11-30, 15 probes, honest UA):**

- data.stortinget.no: 4/4 → 200, real XML, no challenge (0.7–2.4 s).
- www.stortinget.no / stortinget.no: 8/8 → 200, expected formats, no
  challenge. The page-range PDF (`GetPdf`) is served as
  `application/octet-stream`: check for `%PDF`, not the Content-Type.
- **www.regjeringen.no: 3/3 → 403 Cloudflare "Just a moment…"** (the `/id/`
  resolver and a contentassets PDF), also on retry and also with
  `Mozilla/5.0`. Not the UA: the block is on the cloud IP or on clients that
  cannot run the challenge JS. From a residential IP the same URLs give 200.

**Lovdata Pro side-by-side:** done in Cowork 2026-11-30 (see "Lovdata vs.
Stortinget").

## Maintainer's decisions (2026-11-30)

- **Name:** plugin and skill `stortinget`.
- **Language:** SKILL.md in English; Norwegian document types and citation
  forms kept verbatim; Norwegian trigger words in the description.
- **Scope of v1:** all of phase 1 (cases, Innstillinger, Referater,
  Lovvedtak/Besl. O., Dok. 8, Dok. 12, Dokumentserien, Stortingsvedtak,
  Innberetninger, regjeringen.no links).
- **Page pinpoints:** in v1, from the printed page numbers in the PDFs.
- **Sperret (letter-spaced) text is written as bold** (`**Komiteen**`).
  The Storting uses it to mark who speaks ("Komiteen, medlemmene fra …").
  An exception to the source-text rules (CLAUDE.md), which know only
  italic and bold: on the page it is CSS letter-spacing
  (`span.type_sperret`).
- **Handover from lovdata-pro:** decided later, after the skill has been
  tested in Cowork. Until then lovdata-pro gives the stortinget.no link only
  when Lovdata has no text (1.5.6–1.5.7).
- **Pages for documents with no PDF (1993–98), 0.2.2:** stortinget-historisk
  first, lovdata-pro as the fallback. In the 0.2.0 test run Lovdata held
  only metadata for Innst. S. nr. 200 (1995–96); the scanned volume had
  printed page 2 with the running head "2 Innst. S. nr. 200 - 1995-96".
  The header prints the `pubs --grep` and `image --printed` commands.
- **Exit 2, 0.2.2:** "not on stortinget.no, the message says where it is
  or how to cite it" (question only in a printed volume, `--page` on a
  question or a document with no PDF, an NOU's case). Exit 1 stays for
  failures, so kildesjekk can tell them apart.
- **Interpellation placeholder, 0.2.2:** an orally answered question's page
  keeps «Svaret er ennå ikke tilgjengelig» in its Svar field. When the open
  data gives the meeting date, `get` leaves that field out and says so in
  the header; a written question with the placeholder keeps it (it is
  true there).

## Summary

- **Modern documents:** Stortinget's open-data API (data.stortinget.no)
  needs no login and no browser, returns structured XML and accepts the
  honest UA. It is under NLOD. Phase 1 is a plain Python script.
- **Historical archive (1814–2005):** a minimum is feasible: find the case,
  turn a pinpoint into page images, download a page range as a PDF.
  Full-text search of the scans is not.
- **Lovdata:** for documents Stortinget publishes itself, Stortinget is
  cheaper, authentic and more complete (measured: 7/7 vs. 4/7 with text).
  Lovdata keeps two roles: a law's list of preparatory works, and bills
  from before 1996–97.
- **regjeringen.no:** about half of all cases start from a government
  document that exists only there. Plan: a separate skill, which needs the
  Cowork browser (Cloudflare blocks the cloud sandbox). The Stortinget skill
  only builds the link from Stortinget's own data and never fetches
  regjeringen.no.

## Access and limits

| Host | Access | Limits |
|---|---|---|
| data.stortinget.no | XML API, no auth, honest UA OK | NLOD. **100 calls/min** (HTTP 429 above). Stortinget must be named as the source |
| www.stortinget.no | HTML. Pages are React with server-rendered props: the data sits as JSON in `ReactDOM.hydrate(React.createElement(Components.X, {…}))` | robots.txt: `Crawl-delay: 5`. Fine for lookups, not for bulk |
| www.regjeringen.no | HTML + PDF. Honest UA OK from a residential IP; **403 Cloudflare challenge from the cloud sandbox, any UA** | robots.txt (2026-12-01) disallows the search's query parameters (`?term`, `?q`, `?ownerid`, …), `/api/*`, `/no/dokumentarkiv/*` and some XML; documents, `/id/` and the sitemap are allowed. How the regjeringen skill treats the search: `docs/regjeringen.md`, decision 3 |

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
| **Innstillinger** | `innstilling` | Listed from 1993–94. XML from 1999–2000 | 2024–25: 552 HTML + XML + PDF. 2001–02: 376 XML, 374 PDF. 1998–99: PDF (362 of 364). 1993–98: no XML or PDF, **web page only** | PDF running header ("4 Innst. 1 S – 2024–2025"). The XML has no page breaks | 1993–99 web pages hold the full text. Longer ones are split into chapters (`…/inns-199596-200/1/`); `?lvl=0` gives the whole document (Innst. S. nr. 200 (1995–96): 36 KB of text instead of the 2 KB stub). No page numbers |
| **Referater** | `referat` | From 1993–94 (partial) | 2024–25: 112 XML, 104 PDF. 2001–02: 182 XML, 185 PDF. 1995–96: 34 listed, 10 PDF | Stortingstidende page in the running header (see below) | The list mixes Storting, Odelsting, Lagting, open hearings (`refh-`) and the European Committee (`europautvalget`): filter on `undertype` or the path. A meeting is 313 KB of XML split by speaker (`Hovedinnlegg`, `Replikk`, `Presinnlegg`, `Votering`). The 1995–96 European Committee PDF had **no text layer** |
| **Lovvedtak / Besl. O.** | `lovvedtak` | From 1998–99 (101) | 2024–25: 140 HTML + XML + PDF. 2001–02: 98 XML + PDF. 1995–96: 3 listed, nothing | PDF header ("2 Lovvedtak 5 – 2024–2025") | Before 2009 the case data types them as `vedtak` (`beso-…`) |
| **Grunnlovsforslag (Dok. 12)** | `dok12` | Only the sessions in which proposals can be made: 1999–2000, 2003–04, 2007–08, 2011–12, 2015–16, 2019–20, 2023–24 (+1 in 2024–25) | PDF only up to 2003–04 (21 each). XML + PDF from 2007–08 | PDF header ("10 Dokument nr. 12 – 2003-2004"). Page numbers continue across the series, so a document need not start at p. 1 | Before 2007–08 the PDFs sit under `pdf/dokumentserien/` |
| **Representantforslag (Dok. 8)** | `dok8` | From 1998–99 (70) | 2024–25: 284 HTML + XML + PDF. 2001–02: 153 XML, 149 PDF | PDF header ("2 Representantforslag 5 S – 2024–2025") | — |
| **Dokumentserien** | `dokumentserie` | Listed from 1995–96 | **Mostly PDF only.** 2024–25: 33 entries, 4 with XML, 56 PDF links. 2001–02: 18 entries, 17 PDF. 1995–96: 1 entry, 21 PDF | PDF header ("2001–2002 11Dokument nr. 4", number glued to the series) | One entry can have many PDFs: main volume, appendices (`dok17-202425-vedlegg.pdf`), or one per chapter (Dok. 15 (1995–96): `dok15/kap1.pdf` …). Large reports (Dok. 4 (2001–02): 359 pp, 1.5 MB). All sampled PDFs had a text layer |
| **Stortingsvedtak** | `stortingsvedtak` | From 1998–99 (597); 1999–2000: 586; 2024–25: 1,260 | XML. Fields: `id`, `sak_id`, date, `stortingsvedtak_nummer`, `_tittel`, `_tekst`, `_type`, links to the case and the decision page | n/a (cite by number) | All records had text: plain text with HTML entities in 1999–2000, HTML now. Types: Anmodninger, Allminnelige vedtak (sic), Budsjettvedtak, Henstillinger, Grunnlovsvedtak; 22 of 586 in 1999–2000 had no type |
| **Innberetninger** | `innberetning` | From 2009–10 (3); 2015–16: 4; 2024–25: 7 | XML + PDF (2015–16: 3 of 4 with XML) | PDF | Low value, cheap |
| **Link to regjeringen.no** | `lenke_url` + `lenke_tekst` in `sak` → `https://www.regjeringen.no/id/<ID>` | From 1996–97; earlier ids → 404 | Title from Stortinget's `lenke_tekst`; the link is built, **not fetched** (cloud → 403) | — | Full text → regjeringen.no skill (browser). Earlier bills → lovdata-pro |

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
| Questions (written, question time, interpellations) | Phase 2, first | Written answers are a minister's statement of the law or practice; cheap to build (below, "Questions (phase 2)") |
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

Side-by-side run in Cowork, 2026-11-30: Lovdata Pro via lovdata-pro 1.5.4
in the browser (new Pro, Klassisk as fallback); Stortinget from the cloud
sandbox (urllib, honest UA).

| Document | Lovdata Pro | Stortinget |
|---|---|---|
| D1 Innst. 106 L (2024–25) | Text, 22,747 chars. Has "Side 1"–"Side 6" markers (no ids) | XML, 32,940 B, 1.3 s |
| D2 Representantforslag 5 S (2024–25) | Text, 12,040 chars, no page markers | XML, 16,320 B |
| D3 Lovvedtak 5 (2024–25) | Text, 5,782 chars, no page markers | XML, 11,356 B |
| D4 Dok. 12:2 (2003–04) | Text, 24,513 chars, no page markers | PDF, 7 pp, 230 KB |
| D5 Dok. nr. 4 (2001–02) | **No text.** `resolve` gave `SDOK/…/dok4-200102` → not_found; search found `STS/forarbeid/stsg-200102-12`, missing_json in new Pro and a metadata-only case record in Klassisk. 9 tool calls | PDF, 359 pp, 1.6 MB, 2.8 s |
| D6 Innst. S. nr. 200 (1995–96) | **metadataOnly**, no PDF or publication pointer | HTML, full text via `?lvl=0` |
| D7 Innst. S. nr. 5 (1995–96) | **metadataOnly**, no PDF or publication pointer | HTML, full text |
| Debates | **None.** "Stortingstidende" hits are NOUs, bills and a judgment that mention the word. `STS` is a register of Storting cases (committee, rapporteur, steps), with no text | Referat XML + PDF |

Cost: Lovdata needed 7 setup calls (tool loading, tab, login check, a
38k-char helper paste) and then about 1 call per document (0.05–0.1 s in
the browser); a miss cost up to 9 calls. Stortinget needed 1 call per
document (0.8–2.8 s), no login or paste.

| | Stortinget | Lovdata Pro |
|---|---|---|
| Access | Plain HTTP from the cloud sandbox, no login | Cowork browser + login + pasted helper. lovdata.no blocks the cloud |
| Coverage in the test | 7/7 | 4/7 with text (all from 2003–04 on) |
| Authenticity | The authentic text plus the authentic PDF | Lovdata's edition |
| Terms | NLOD | Brukervilkår § 2.2 (docs/lovdata-pro-terms.md) |
| Debates | Yes | No |
| Page pinpoints | Printed number in the PDF header (see below) | "Side N" markers in some documents (D1 only in this set) |

The repo note that Lovdata has "other Innstillinger from 1992/93" did not
hold for 1995–96: both samples were metadata only. Lovdata keeps two roles:
a law's list of preparatory works (`RFA/lov/…`), and bills from before
1996–97 (Ot.prp. from 1984/85; not tested here).

**PDF page numbers for pinpoints.** Use the printed number, never the PDF
page index:

- Dok. 12 continues the series' pagination across documents: Dok. 12:2
  (2003–04) prints 9, 10, 11 … ("10 Dokument nr. 12 – 2003-2004" on PDF
  p. 4), so it has no "page 2".
- The number is often glued to other header text: "2001–2002 11Dokument
  nr. 4" is p. 11 (seen on PDF pp. 11, 101 and 201 of Dok. 4 (2001–02)).
  The Cowork run reported "no consistent printed page numbers" for this
  file; that was a parsing miss, not missing numbers. The parser has to
  split numbers off the year and title and check them against the page
  order (as for meeting PDFs).

**Follow-ups for lovdata-pro.** Done in lovdata-pro 1.5.6 (2026-11-30):

- `resolve` now gives a `stortinget` link (the stortinget.no page with the
  text) for Innst., Dok. 8, Dok. 12, other Dokument series, Besl. O. and
  Lovvedtak, within the sessions where those pages exist. SKILL.md: when
  Lovdata has no text (`metadataOnly` without a pointer, `not_found`,
  `missing_json`), give that link and stop; no search, no Klassisk.
  This covers Dok. nr. 4 (2001–02), which Lovdata has only as an `STS`
  case record without text, and the 1995–96 Innstillinger.
- `references/lovdata-pro-mapping.md` corrects the Innstilling coverage
  and documents the `STS` case record and the link patterns.

Still open: when the stortinget skill is built, split the trigger
descriptions (lovdata-pro triggers on "Innst." and "Dok."), and let
lovdata-pro hand over to it instead of giving a bare link.

## regjeringen.no

Prevalence, from about 100 sampled cases per session:

| Session | Cases with a regjeringen.no document | Share of document links (Referat links excluded) |
|---|---|---|
| 2024–25 | 40 / 104 (38 %) | 19 % |
| 2012–13 | 60 / 112 (54 %) | 26 % |
| 2005–06 | 54 / 108 (50 %) | 30 % |

- Stortinget hosts no Prop./Meld. text; it links by id (`regjeringen.no/id/PRP201220130171000DDDEPIS`).
- That id resolves with an honest UA from a residential IP. Modern documents
  have a PDF at `/contentassets/<hash>/no/pdfs/<id>.pdf`. From the cloud
  sandbox every request gets a Cloudflare 403 challenge, whatever the UA
  (2026-11-30), so a regjeringen.no skill needs the browser route, like
  lovdata-pro and eu-agreements-treaties.
- Meld. St. currently have no route in the repo (lovdata-pro excludes them).

**A separate skill — pros:** much of regjeringen.no never reaches the
Storting (NOU, consultations, circulars); the 1024-character description
limit; separate versions and tests; kildesjekk can call it directly; an
unrelated site structure; and a different route: regjeringen.no needs the
browser, while Stortinget works from the cloud sandbox. One combined skill
would need the browser for half its work.

**Cons:** following a case end to end needs two skills, and Cowork cannot
install one plugin as a dependency of another; some duplicated code
(`shared/` limits this); two plugins to maintain.

**Decision proposed:** two skills. The Stortinget skill gives the
regjeringen.no link and Stortinget's own title for it, so it works alone.

## Questions (phase 2)

The maintainer wants written questions and answers (2026-11-30). Probed
the same day; nothing built yet.

**Why:** a minister's written answer often states how the ministry reads a
provision or what its practice is, and is cited as such: *Dokument nr.
15:2815 (2025–2026)*. Oral questions and interpellations matter less: their
answers are in the meeting's referat, which `debate` already reads.

### What the source offers

| | Written questions (Dok. 15) | Question time (spørretime) | Interpellations |
|---|---|---|---|
| API list | `skriftligesporsmal?sesjonid=S` | `sporretimesporsmal?sesjonid=S` (types `sporretime_sporsmal`, `muntlig_sporsmal`) | `interpellasjoner?sesjonid=S` |
| Size, 2024–25 | 3,234 questions, 10.8 MB | 396, 2.1 MB | 43, 0.2 MB |
| From | 1996–97 (161; 1997–98: 296, 1998–99: 402), corrected 2026-12-25 | 1986–87 (a few), 1992–93 on (502) | 1992–93 (25) |
| Question text | yes (`enkeltsporsmal`, web page) | yes | yes |
| Answer | **yes**: `svar`, and on the page a "Tilleggssvar" | no: in the referat (`besvart_dato` = meeting date) | no: in the referat, agenda item `dagsorden_saknummer` |
| Citation | Dokument nr. 15:2815 (2025-2026) | Spørsmål nr. 2 i spørretimen (date) | Interpellasjon nr. 23 (2024-2025) |

- **Single question:** `enkeltsporsmal?NSporsmalId=<id>` (the list's `<id>`)
  or `?sporsmalid=<legacy_id>`; the web page is
  `…/Sporsmal/Skriftlige-sporsmal-og-svar/Skriftlig-sporsmal/?qnid=<id>`
  or `?qid=<legacy_id>` (the same page serves all three kinds).
  **Mixing the two ids silently returns another question:**
  `sporsmalid=108815` (the new id of 2024–25 no. 3234) redirected to
  2025–26 no. 2815. Always check the returned number and session.
- **Number → id:** only through the session list (1.7–10.8 MB, about 1 s
  locally); no publication type for Dok. 15 (`publikasjoner` gives HTTP 400
  for `dok15`). One list fetch per lookup, not cached between runs.
- **Text:** the page's React props (`presentationQuestionText`,
  `presentationQuestionReasonText`, `presentationAnswerText`, plus title,
  "Sendt:", "Besvart: … av …", document title) and the API's
  `sporsmal`/`begrunnelse`/`svar` hold the same text. The only markup is
  `<br>` (20 sampled answers from 2024–25 and 1999–2000; no lists, tables
  or emphasis). The page prefixes the asker's or minister's name
  ("Bjørnar Skjæran: Innledningsvis …"), as the reader sees it.
- **Personal data:** the API records carry dates of birth of the asker and
  the minister. Print name, party and minister title only.

### Plan

1. **`get` for written questions.** `parse_ref` learns "Dokument (nr.)
   15:N (S)", "Dok. 15:N", "skriftlig spørsmål nr. N (S)" and question URLs
   (`qid`/`qnid`) — today "Dokument 15:N" falls into the Dokumentserien
   pattern and must be caught first. Flow: session list → `<id>` →
   web page (closest to what the reader sees; API as fallback) → check the
   number. Output: header (Dokument nr. 15:N (S), from (name, party), to
   (minister title), sent, answered by / on behalf of, moved to / rette
   vedkommende, url), then `## Spørsmål`, `## Begrunnelse`, `## Svar`,
   `## Tilleggssvar`; `<br>` becomes a paragraph break.
2. **`sporsmal` to find questions:** filters on the session list (asker,
   party, minister, date, `--grep` on the question's title, which is the
   question text). The site also has its own search form for questions; by
   the "search as the source searches" rule, probe its backend first and
   offer the maintainer the choice (site search vs. list filters) before
   building.
3. **Oral questions and interpellations:** `get "Interpellasjon nr. 23
   (2024-2025)"` prints the question and points to the answer: the meeting
   date and agenda item, i.e. the `debate DATE --item N` to run (or the
   section in a one-page meeting). Question time: date and question number,
   found in the referat by "Spørsmål nr. N".
4. **SKILL.md:** a coverage row, commands, the citation form; trigger
   words ("skriftlig spørsmål", "Dok. 15", "svar fra statsråden",
   "interpellasjon") within the 1,024-character description (now 979, so
   other wording must be cut).
5. **Tests:** ref parsing, the id check, the `<br>` conversion, a fixture
   with "Person A"/"Person B" names.

**Checked (2026-11-30, second probe):**

- **Printed Dokument 15 volumes, 1996–97 to 2023–24**, linked from
  `…/Skriftlige-sporsmal-og-svar/pdf-av-skriftlige-sporsmal-og-svar/`:
  one page per session (`…/Dokumentserien/<sess>/dok15-<code>/`, the id's
  case varies: `Dok15-200304`), 10–20 PDFs, each "Dokument nr. 15:2
  (2010–2011). Spørsmål nr. 201-400" (file names vary:
  `dok15-2-201011.pdf`, `dokument-15-1_202324.pdf`, `dok15-199697-001.pdf`).
  From about 2000 the PDFs have text, printed page numbers in the running
  head ("96 Dokument nr. 15:2 – 2010–2011") and a contents list giving
  each question's page ("201. Fra stortingsrepresentant …, besvart av
  finansministeren …… 15"). **So written questions have printed pages**:
  *Dokument nr. 15:2 (2010–2011) s. 96*. The 1996–97 volumes are scans
  with no text layer (no OCR in the sandbox): link only. 2024–25 onward:
  no volumes yet (web only; no pages).
- **Two meanings of "Dokument 15:N":** the web page titles a single
  question "Dokument nr. 15:2815 (2025-2026)" (N = question), the printed
  series "Dokument nr. 15:2 (2010–2011)" (N = volume). Default: question;
  a page pinpoint, or N within the session's volumes with "s." given,
  means the volume. Say which reading was taken.
- **The site's own search filters questions:**
  `/no/sok/?query=korttidsutleie&spoersmaal=skriftligespoersmaal` is
  server-rendered (21 hits, 20 per page, `totalItems`, `totalPages`).
  Facet values: `skriftligespoersmaal`, `interpellasjoner`,
  `muntligespoersmaal`, `spoerretimespoersmaal`,
  `Spoersmaalmoeteslutt`, … (queryKey `spoersmaal`). The backend
  (sokstortinget.essens.no) did not answer a direct GET; the page is
  enough.

**Still to check while building:** coverage of oral questions and
interpellations by year; the search page's paging parameter.

**Cost:** low: about 200 lines and tests, no PDF, one or two API calls and
one page per lookup.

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
2. **Questions** first (cheap, plan above; built in 0.2.0), then the
   **historical minimum**: built as its own skill, stortinget-historisk
   (`docs/stortinget-historisk.md`).
3. **regjeringen.no skill**, optional OCR, Zotero.

Both pre-build checks are done (2026-11-30): cloud reachability and the
Lovdata Pro side-by-side.

## Built in v1 (0.1.0, 2026-11-30)

`plugins/stortinget/skills/stortinget/scripts/stortinget.py`, commands
`resolve`, `get` (`--page`), `pdf`, `sak`, `list`, `vedtak`, `debate`, `stid`.
Tests: `tests/stortinget/test_stortinget.py` (offline, made-up markup).
Findings from the build that the code depends on:

- **Text from the reading view, not the XML.** CLAUDE.md asks for the
  rendition closest to what the source shows; stortinget.no renders the XML
  one-to-one (`strtngt_<element>` classes) and is the only text for
  1993–99. `?all=true` gives the whole publication on modern pages; older
  ones (1990s, budget innstillinger split into chapters) only through the
  page's own `?lvl=0` link, so `get` follows that link when the page has it.
- **A page has several `div.bigdoc-content` blocks** ("Til Stortinget", the
  chapters, the signatures) and short documents repeat their only section
  as an intro block: the converter takes every block and keeps the first
  copy of each `data-bigdoc-section` id.
- **Markup → text:** `type_kursiv`/`ref-italic` → `*…*`, `type_halvfet` →
  `**…**`, `type_sperret` → `**…**` (decision above); `krnl_footnote` +
  `footnotecontainer` → `[fn N]`; `ol type_num` → `1.`; `ul type_strek` →
  `- `; `ul type_fri` → no marker (the label is in the text). Video links
  and navigation are skipped. The source's own gaps stay (a missing "§").
- **2016-17 onward without a letter:** a few documents are cited without
  L/S (Innst. 253 (2016-2017), Dokument 8:1), and the API id has none, but
  the page is at the lettered id (`inns-201617-253s`): `get` tries `s`,
  then `l`, then the API's title list.
- **Budsjett-innst.:** id `innb-<sess>-NNN`, pages under
  `Publikasjoner/Innstillinger/Budsjett/`.
- **Older meetings** (before about 2017): the meeting page lists one page
  per agenda item (`…/051212/1/`, `3k`, `voteringer`). The item's number,
  title and notes ("Sakene 1-3 ble behandlet i samme debatt") are only in
  the React props, the speeches and votes in the reading view.
- **Printed pages** (`printed_numbers`): candidates from the first and last
  three lines of each PDF page, splitting numbers glued to the session
  years; the offset most pages agree on wins, and on a tie the PDF's own
  numbering (a 4-page Dok. 8 prints its number on page 2 only).
- **`stid`:** interpolation search over the session's Storting meeting PDFs;
  a meeting's span ends at its last page with text (a blank last page
  otherwise claims the next meeting's first page). 2024-25: ~35 s (large
  PDFs); 2005-06 and 2014-15: ~7 s.
- **Personal data:** `sak` prints proposers' names and parties only; the API
  also returns their dates of birth. Nothing is cached or bundled.
- Requests to www.stortinget.no keep a 1 s gap (robots asks crawlers for
  5 s; this is an interactive tool making a handful of requests).

### 0.1.1 (2026-11-30, after the first Cowork test)

- **Government documents:** `get` on a Prop./Ot.prp./St.prp./Meld. St./
  St.meld./NOU says it is on regjeringen.no and builds the link from the id
  scheme (not fetched: Cloudflare 403 from the cloud). `sak` finds the case
  a government document went to through the case list's `henvisning`
  ("Prop. 95 L (2023-2024), Innst. 106 L …"), in the document's session or
  the next.
- **Meeting PDFs can be filed under `/referater/hoeringer/`** (e.g.
  `refs-202425-01-09.pdf`): the API and the page agree, and the
  `/referater/stortinget/` path is 404. The page's PDF is chosen by
  file name = id, not by folder.
- **`k` items** (`3k`) are the item continued in a later (evening) meeting;
  `--item 3` fetches 3 and 3k.
- **`stid`** starts in the middle meeting (the last is often the session's
  largest PDF) and guesses by pages per meeting: 2024-25 went from 35 s to
  14 s locally (59 s in Cowork before). It prints the page's running head,
  which names the agenda item (top of the page, or the bottom in older PDFs).
- PDF text keeps line-end hyphens and running heads (source-text rule);
  SKILL.md tells Claude to join broken words and drop the running head when
  quoting.

### 0.1.3 (2026-11-30, local smoke test before the second Cowork round)

- All Phase 1 types not yet tried in Cowork were run locally (Dok. 8, Dok.
  12, Lovvedtak, Besl. O., Innberetning, Budsjett-innst., Innst. O., a
  letterless 2016-17 Innst., URL input, `sak`, `list`, `--chamber
  odelstinget`, `--agenda`, `get` on a Prop.): all as expected, but one.
- **Besl. O. pages link to no case.** `sak` now falls back to the case
  list's `henvisning`, which spells it "beslutning. O. nr. 51 (2006-2007)",
  in the document's session and the one before (the case is listed in the
  session the Ot.prp. was submitted).

### 0.1.4 (2026-11-30, after the second Cowork test)

The second round (T1–T6, 0.1.3): T1, T3, T4, T5, T6 passed, T2 partly.

- **Wrong case in the `sak:` header and in `sak REF`.** Two causes: the
  share widget sometimes carries an unrelated case link (intermittent),
  and stortinget.no itself links Dokument 12:2 (2003–2004) to 27705, the
  case of Dokument nr. 12:2 (1999–2000); the right one is 30220. The case
  is now read only from the page's `relatedProceeding` ("Tilhører sak")
  block, and the open data's `henvisning` wins when it names the document
  (a `NOTE:` says when the page disagrees). Cost: one or two case-list
  fetches (2–4 MB, ~0.5 s each). The page's link stays the fallback (the
  1990s case lists were thought empty: see 0.3.12).
- `get --out` always writes the file; short text is printed too, so Claude
  does not fetch again to get a file.
- No `BrokenPipeError` traceback when the output is piped to `head`.
- SKILL.md: copy quotations from the tool output (one model misquote,
  "ikkje er" for "er ikkje").

**Handover (T6, "Finn forarbeidene til endringene i karanteneloven fra
2025 …"):** Claude chose stortinget alone, found the Prop. by web search,
then `sak` → Innst. → quotes with page; lovdata-pro was never loaded,
although the description sends "a law's list of preparatory works" there.
The answer was right for the Storting part but lacked the amending law's
LOV id and in-force date.

**Decided (maintainer, 2026-11-30): lovdata-pro first for "forarbeidene
til lov X"**, then stortinget for the Storting documents. lovdata-pro
(1.5.8) gives the list (`RFA`), the LOV id and in-force date, and fetches
NOU and Prop.; with stortinget available it fetches Innst., Lovvedtak,
Besl. O., Dok. 8 and debates there (authentic text, printed pages), also on
`not_found` and in place of the bare link. Its description no longer lists
"Innst." as a trigger and excludes Storting documents' text when stortinget
is installed. stortinget (0.1.5) says "Do NOT use first for forarbeidene
til lov X", and without lovdata-pro falls back to `sak` on the Prop. and
says the law's data were not checked in Lovdata.

**Pages from Lovdata (maintainer, 2026-11-30):** where stortinget.no has no
printed page numbers (no PDF, 1993–98; or unreadable numbers), stortinget
routes the page pinpoint to lovdata-pro, whose text marks pages as "Side N"
where Lovdata has them. The `get` header says `pages: none on
stortinget.no`; `--page` and the PDF-numbers `NOTE:` say the same. The
quotation still comes from stortinget's text.

### 0.2.0 (2026-11-30): questions (phase 2, first part)

- `get` on *Dokument nr. 15:N (S)*, *skriftlig spørsmål nr. N (S)*,
  *Interpellasjon nr. N (S)* or a question page link (`?qnid=`/`?qid=`):
  number → id from the session list, text from the page's props, the
  number and session checked against the page's document title (refused
  if they differ). Oral kinds: the header points to `debate DATE` and the
  agenda item (`besvart_dato`, `dagsorden_saknummer`).
- **Printed volumes: link only** (maintainer, 2026-11-30, after a
  coverage survey). The question pages cover 1999–2000 on almost fully
  (≤ 7 numbers missing a session; sampled answers present), except
  2004–05 nos. 994–1238. Printed page numbers exist only in the 2005–06
  to 2023–24 volumes, and questions are cited by number. So `get` uses the
  web only; a question not there (then thought: 1996–99; the 2004–05 gap) gets the link
  to the volume that holds it (from the volumes' link texts; 1996–98 are
  scans). `--printed` and volume `--page` (built first in 0.2.0's draft)
  were dropped before release.
- `sporsmal TEXT` sends the site's own search (`/no/sok/` with the
  `spoersmaal` facet, `frasesjon`/`tilsesjon`, `page`), per the "search as
  the source searches" rule; more precise list filters (asker, minister,
  date) on the API list were not built.
- kildesjekk 1.7.5 sends Storting documents, including Dokument 15, to
  stortinget first (§7).
- Next in phase 2: the historical archive minimum.

### 0.2.4 (2026-12-01): budget documents

- Probed while planning the regjeringen skill (`docs/regjeringen.md`):
  for number 1 the three digits after the number in a regjeringen.no id
  are a sub-code. Prop. 1 LS is `PRP…0001LS0DDDEPIS`; Prop. 1 S and
  St.prp. nr. 1 are one document per ministry (`PRP202420250001BFDDDDEPIS`),
  so the built `…0001000DDDEPIS` gave 404. Now Prop. 1 LS gets its id, and
  Prop. 1 S / St.prp. nr. 1 get regjeringen.no's search for the
  ministries' documents, marked as such.
- Matching a government document to the case list's `henvisning` now
  compares the letter when both give one: `sak "Prop. 1 S (2024-2025)"`
  returned the Prop. 1 LS case (Skatter og avgifter).
- `sak` lists every case a document went to when there are several
  (Prop. 1 S (2024–2025): 15, one per committee) instead of taking the
  first.

### 0.3.12 (2026-12-25, night test)

- **Session ids.** The open data writes the sessions up to 1998-99 as
  "1998-99" and later ones as "1999-2000" (`eksport/sesjoner`); the long
  form gives HTTP 400 for the older ones. `long_session()` was used for
  both, so every API lookup before 1999-2000 failed, and three "coverage
  limits" recorded here were really that error. With `api_session()`: case
  lists from 1986-87 (1995-96: 568 cases), Stortingsvedtak from 1998-99,
  written questions from 1996-97 (nos. 294 (1997-98), 212 and 362 (1998-99)
  missing; the pages have the answers), Dok. 8 and Besl. O. from 1998-99,
  innstillinger with PDF from 1998-99. The publication lists and
  Stortingsvedtak really are empty before that (0 with the right id).
  Before about 1997 `henvisning` gives the session once, at the end
  ("innst. O. nr. 72, besl. O. nr. 90 for 1995-96"): `hv_refs()`.
- **Printed pages: runs, not one offset.** `printed_numbers` took the offset
  most pages agree on, so an appendix longer than the document won: `get
  "Innst. 503 S (2020-2021)" --page 2` gave page 2* of the appended hearing.
  It also counted any digits near the edge: Dok. 8:49 (2006-2007), signed
  9 March, became pp. 8-9. `page_labels` reads the number only from a
  running head (type + session + number), a transcript's head (`2* 2021
  Åpen høring`, `4978 2023 14. jun.`), a letter's "Side N", or a bare
  number that runs for three pages, and keeps each run apart. Checked on
  102 PDFs, 1999-2000 to 2024-25, with pypdf 6.21 and the pinned 7.3 (which
  glues the head's parts: "2019 *1Åpen høring"; the same labels in both): of
  2,486 labelled pages with a number at the edge, 2,372 have the label there
  by poppler; the rest are title, contents and similar pages that print none. Meetings (`stid`) keep
  `printed_numbers`: one numbering, no document head.
- **Dokument 3:N** and other numbered parts of Dokumentserien have no page
  (404): the PDF comes from the open data's list. That list also holds
  "-vedlegg.pdf" files, sometimes first: they are sorted last.
- "LS" citations; brackets left out; "Innstilling 106 L"; a page after the
  citation; hints to `stid`, `vedtak` and stortinget-historisk.

### 0.4.0 (2026-12-27): site-wide search

From a session on 2026-12-26 ("find all mentions of …") in which Claude wrote
throwaway scripts around `SEARCH`, then began to download all 114 of the
year's transcripts to grep them (about 50 fetched before the user stopped it).

- **`search`** sends `/no/sok/` without the question facet; `sporsmal` shares
  the code. The page's filter menu (its React props) gives the facets, in
  `TYPES`: query keys `publikasjonerstortinget`, `publikasjonerregjeringen`,
  `hoeringer`, `sakstype`, `spoersmaal`, `omstortinget` (also `tema`, not
  used). Each value was tried live. Two keys together give 0 hits (AND); the
  same key twice is OR.
- `frasesjon`/`tilsesjon` leave out editorial pages (EU/EØS-nytt, news);
  `fradato`/`tildato` (ISO) keep them. From > to gives 0 hits silently, so the
  script refuses it.
- Unquoted words are stemmed and all required ("korttidsutleien" =
  "korttidsutleie", 198 hits each); a quoted phrase is exact ("Monica Mæland"
  1,486, "Monica Mælands" 6).
- Long transcripts are searched to the end: three of 515,000-545,000
  characters, a rare word near the start and the end of each, 6 of 6 found
  (2026-12-26).
- Links: `_t_*`, `s`, `q`, `all` and `#match_1` stripped, relative ones made
  absolute.
- **`get` reads every page `search` finds:** `refh-`/`refe-` transcripts (same
  reading view; hearing PDFs print pages `1*`, `2*` …), older hearing and
  European Committee pages (one page per item, as older meetings), older
  meetings' URLs, `…/Interpellasjon/?qnid=`, case links (handed to `sak`), and
  any other page through its `<main>`, without breadcrumbs and share buttons.
- **`get --find`:** the printed page of a passage. A passage that runs over a
  PDF page break has the running head in between; then the web text is
  searched, and the answer says so.
- **Transcript cap:** 20 different ones an hour, over all runs, kept in the
  temp folder (`LEDGER`); exit 4. A cap per run would not have stopped the
  incident, as each `get` was its own process. `stid`'s PDFs are not counted.
- **`list`** sorts dated types by date (the API gives referater by id, so the
  hidden rows were arbitrary) and has `--newest`.

### 0.4.2 (2026-12-28): after the Cowork test of 0.4.1

Six tests, all passed (kildesjekk of seven debates: 7 transcripts, no stop).
Found by them, or while checking them:

- **Wrong page in short meetings.** `printed_numbers` counted every number near a
  page's edge, so in a meeting of a few pages the date and hours could tie with
  the page numbers: 8 October 2024 p. 206 was given as p. 15, 4 February 2025
  p. 2085 as p. 3. `--find` and `stid` were both affected, without a warning. Now the
  running head decides, with only the session's years read as a year; a tie that
  is still open gives no number. Compared on 34 meeting PDFs from 2001 to 2025:
  32 unchanged, 4 February corrected, one (29 November 2005) numbered for the
  first time.
- **Nynorsk.** "korttidsutleie" finds five debates in 2024-2025,
  "korttidsutleige" two more. The script cannot know the other form, so
  SKILL.md tells Claude to search both.
- **The stop message** now starts with the wait, and points to `stid` when the
  meeting is already known.
- `--find` and `--page` on a transcript still count towards the cap: a "find all"
  used 9 of the 20.
