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

## 0.1.1 (2026-11-30, after the first Cowork test, H1-H7)

All seven tasks routed right and ended correct, but the automatic page
check was wrong twice: tesseract (5.3.4, eng) read the small bold "425" of
S.tid. 1911 as 426, the script "corrected" by -1 even against an exact
`--at` anchor, and the second "off" was mislabelled "Pillow unavailable".
Now:

- A number counts only at the start or end of a header line, or alone on a
  footer line (body text in the footer strip gave a false "checked" on a
  title page). Strips are upscaled 2x before OCR.
- A reading counts only when the next page shows the next number
  (`judge`): one misread digit cannot move a range. A correction is
  applied once, and only if the corrected page then reads right; else
  CHECK with crops.
- An `--at` anchor is never moved; a disagreement prints a note and the
  position stays.
- `pages` also checks the range's last page.
- Statuses are explicit (ok, single, off, look, outside, nopil).
- `image` prints the page view link; `image --here` shows the link's own
  page (to read the first printed number of a document whose label has
  none, e.g. "innst. S. nr. 73", which starts at 122 in 1911).
- `pubs --heads` saves the top of an early page of each publication: the
  1814-1842 volumes share one title and have no chapter list, and only the
  running head names the month.
- The site's own case list gives bare numbers ("759 786"); their
  descriptor is only in the register entry, so the output points there.
- The register search matches whole words (SKILL.md); `pubs` examples with
  `--type`/`--grep`; the result pager's "1", "2" are no longer printed.
- The description says the 1993-2005 exception (page images, scanned
  Ot.prp./St.prp./St.meld.) where routing happens.
- The test's H5 premise was wrong (1830 Marts 225 is not the Bergen law,
  which is at Aug. 836/863); fix it in the next round.

## 0.1.2 (2026-12-01, after the re-test R1-R7)

No wrong page in any run: the 0.1.0 misread (bold 425 read as 426) now
ends in CHECK, and both corrections (-23 in S.tid. 1989-90, -2 in the 1830
August volume) were right. Fixed:

- `header_numbers` uses only the running head (the strip's first two
  lines) and drops edge words without letters or digits: a column rule or
  speck read as "|", ":" or "~" hid clear numbers (Innst. p. 123, S.tid.
  p. 424), and body lines in the strip gave candidates ("6 825.00").
  `footer_numbers` uses only the strip's last two lines.
- The last page of a range is read also when the first needs a look (it
  never confirms the first page).
- A page with no number at all (a title page) says so in the CHECK.
- `pubs --grep` reads every result page, and any early stop says how much
  was read (the SKILL.md example missed Ot.prp. nr. 57 at item 200+).
- `image --here` on a link without pgid (from `pubs`) opens position 1.
- SKILL.md: register spelling varies; try both.

## 0.1.4 (2026-12-01, from the regjeringen Cowork test)

Two side findings of the regjeringen test (`docs/regjeringen-v1-test.md`,
R6), where an agent went on to stortinget-historisk for printed pages:

- `pubs --grep "Ot.prp. nr. 3\b"` found nothing: the archive's titles drop
  the dots and use a long dash ("Ot prp nr 3 (1998—99)"). `--grep` now
  tries the regex as given, then on a folded title and pattern (a dot read
  as a space, every dash as "-"); an invalid regex stops with a message.
- `image --positions 2` was rejected: `pages` takes `--positions A-B`,
  `image` only `--position N`. `image` now accepts `--positions` as the
  same option; SKILL.md names both forms.

## 0.2.11 (2026-12-25, night test)

- `pubs --session` took the first session that starts with the year, so
  1898-99, 1945-46 and 1959-60 opened 1898, 1945 and 1959. Two years must now
  both match; a bare year that is in two sessions prints a `NOTE:`.
- `--type` searches every matching type, not the first.
- `case` on an entry without documents reads the page's `digiProceedingItem`
  (title, topic, register page) instead of printing only the site's
  "gammel nettleser" notice.
- `--at` on a link without `pgid` stops; it was ignored in silence.
