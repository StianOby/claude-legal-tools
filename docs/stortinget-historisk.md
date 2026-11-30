# stortinget-historisk — design notes

The Storting's historical archive (Stortingsforhandlinger 1814–2005,
scanned) on stortinget.no. The feasibility study and the first mapping of
the endpoints are in `docs/stortinget.md` ("Historical archive (phase 2)").

## Maintainer's decisions (2026-11-30)

- **A separate skill, not part of stortinget.** The archive differs in
  almost everything: scanned page images instead of text, HTML pages
  instead of the open data API, different citation forms by period,
  position vs. printed page, PDFs and image crops as output. stortinget's
  description was full (1023/1024). The two skills point to each other:
  stortinget for text from 1993–94, stortinget-historisk for the scans.
- **Name `stortinget-historisk`.** "Stortingsforhandlinger" is the whole
  series, which continues (the archive still compiles session registers),
  so it would suggest current material; the site calls this part
  "Historiske dokumenter (1814–2005)".

## What v0.1.0 does

`find` (main registers), `case`, `topic` (keyword JSON), `list` (a topic's
cases), `speaker` (talerregisteret), `pubs` (a session's publications by
type), `pages` (printed range → PDF), `image` (one page → JPEG for Claude to
read). Not built: `hist-cite` (pinpoint → case via the printed registers'
OCR PDFs), full-page OCR.

## Facts the code relies on (probed 2026-11-30)

- **Search pages are server-rendered HTML** (component `SiteLayout` only):
  `id="list"` holds the count ("(1 - 20 av 102)"), then `h2` session
  groups and `li > a` case links. Paging: `page=N`. The speaker register
  nests `h2` speaker, `h3` session, `h4` publication, then `li` entries
  with page links.
- **Case pages** (`Saksside`): content starts at `page-wrapper-react`;
  `h1` title, `h2` topic and session, `h3` document groups, `li > a` with
  the printed reference as label ("beh. S.tid. 424—29.") and a Lesevisning
  link to that page (`pgid`), then "Fra hovedregister:" (the register
  entry, repeating the links).
- **Topic case lists** (`Saksliste`) keep their data as JSON:
  `"digiProceedingListPageProccedings"` (sic) → `resultGroups` →
  `groupHeaderText`, `items[{href, text}]`.
- **Keyword search:** `/DigiStartside/LiveSearch?s=…&pid=&m=` → JSON.
- **Publications of a session:** `?tab=Publication&pid=<period>&p=<session>&ptid=<type>`;
  the type codes differ by period, so they are read from the
  `"labelText":"Velg publikasjonstype"` dropdown; session values differ in
  form ("1989-90", "2001-2002", "1911"), read from "Velg sesjon"; the
  periods from "Fra hovedregisterperiode" (17, "1900-10" among them).
- **Reading view** (`Lesevisning`): `"pageListIds"` (the publication's
  images, across volumes), `"publicationTitleLink"`, `"volumeId"`. Without
  `psid` the list is empty.
- **Position vs. printed page:** S.tid. 1911 (DIVL634): position =
  printed (a_0563 is position 425, printed 425). S.tid. 1989–90 (DIVL14):
  printed 3687 at position 3664 (−23). O.tid. 1999–2000: link pairs show an
  offset of 4. 1830 (month pagination): "Marts 225" anchors by `--at`.
- **GetPdf** positions are 1-based positions in `pageListIds`: verified by
  reading the headers of a 5-page PDF (425 … 429). 3 pages: 1.45 MB, 1.2 s.
- **Header crops** (top 12 %, bottom 10 %) are legible to Claude; the
  1830 Fraktur header needed more than the first 9 %. tesseract is not on
  the maintainer's machine; Cowork's sandbox has it (eng + osd), untested
  for this skill yet.

## Personal data

Registers and case entries name private people (petitioners, estates).
Everything is fetched live; nothing is bundled; test fixtures use "Person A".
