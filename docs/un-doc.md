# un-doc: findings and decisions

UN documents: resolutions, treaty body material, the ILC. In progress
(started 2026-12-23): the search of the treaty bodies' views comes first.

## Access: decided (maintainer, 2026-12-23)

- **Research lookups only, never crawling or mass lookup**, with the caps of
  `docs/pca.md`: 1 s between requests, 40 documents an hour, no bulk command,
  no way past them. The script never works around a block.
- **legal.un.org** (ILC): no robots.txt.
- **documents.un.org**, by symbol
  (`/api/symbol/access?s=<symbol>&l=en&t=pdf`): robots.txt disallows `/api`,
  `/doc` and `/access`. An unknown symbol gives a 200 HTML page, not a 404. The
  UN's own viewer (docs.un.org) loads its PDFs from the same path.
- **juris.ohchr.org** and **docstore.ohchr.org** (its files): `Disallow: /`.
  Searches are allowed with a cap above one at a time: 20 an hour, at most 10
  decisions opened from each.
- **UN Digital Library:** links only. Its terms are reported to bar automated
  downloads without the Library's approval (seen in a search summary; the page
  itself is behind a challenge).
- **Terms:** the UN's general terms allow downloading for personal,
  non-commercial use, not redistribution or compilation. So no UN documents or
  indexes in the repo. Views also name individuals.

The cloud sandbox reached all of these hosts on 2026-12-23, one request each.
The first cloud test of the search failed on timing, not on a block (see the
pitfalls); the fix is not yet tested there.

## The search on juris.ohchr.org

There is no search API. The site is a Blazor Server app with WebSockets off:
the form lives on the server, and the browser talks to it over long-polling HTTP
on `/_blazor` (SignalR, MessagePack, binary render batches). `blazor.py` is a
client for that; `juris.py` drives the advanced form. Measured 2026-12-23:

| Search | Hits | Time |
|---|---|---|
| Full text: refoulement | 644 | 27-33 s |
| The same, committee CCPR | 188 | 21 s |
| Full text: climate change | 39 | 7 s (with start-up) |
| Subject index: non-refoulement | 939 | 2 s |
| Page 2 of a result | 10 | 0.2-1.4 s |

- **Load:** the cost is the full-text search itself, not the pages. So all pages
  are read in one session, results are cached for 24 hours, and SKILL.md should send
  Claude to the subject index first. A search takes 40-80 small requests, with
  all filters about 125.
- **The index is incomplete:** some decisions have no subjects or articles (CAT
  428/2010).
- **Full text** joins the words with AND, anywhere in the document.

Pitfalls, each met in testing:

- **Calls that need a real answer.** `initMediaQuery` (true or false) and
  `getLocationHost` (a string): otherwise the server ends the session.
  `supportsTouchEvents` (false): otherwise the page rebuilds itself for ever
  (354 requests in 20 s). `console.error` therefore stops the client, and
  `MAX_REQUESTS` is a backstop.
- **A silence is not "ready".** The form's filters are registered some messages
  after the form is drawn. The first version waited for 0.7 s of silence, which
  worked at home and failed in the cloud; delaying each request by 0.8 s
  reproduced it. Each step now waits for the server's confirmation
  (`JS.EndInvokeDotNet`) and for its visible effect. Checked live with delays of
  0.8 s (all filters: 104 s) and 1.5 s.
- **Refused calls** come back as `EndInvokeDotNet` with `false`. Ignoring them hid
  a call that never worked, so they now stop the search.
- **A list closes after each choice** and is opened again for the next. The
  field's `aria-controls` names its own list.
- **Event handlers are replaced** after the first render. An event sent to an
  old one is ignored silently, and the search runs without its words. So the
  result is trusted only when the site repeats the words and filters under
  "SEARCH DETAILS".
- **"0 results found"** stands on the page while the search runs. It is a
  result only when the page's own loading marker is gone; the results table has
  a second marker, always there and hidden.
- **In a real browser** the first visit crashes until a reload: the Telerik
  script (5.7 MB) arrives after the page has started.
- Document links hold a token that differs from session to session.

- **Dates:** with only one end given, the site leaves the date out of the
  search details (not checked whether it also ignores it), so both ends are
  always sent. The dates are those of adoption.
- **Articles:** the tree is there only once a committee is chosen, and its
  branches load when opened. Ticking an article ticks the paragraphs below it.
  Ticked articles are joined with OR (CAT, Norway: article 3 gives the hits of
  3(1) and one more).
- **Case pages:** the download link's `id` in a result row (`download2731`) is the
  case's number: `/casedetails/2731/en-US`, an ordinary HTML page with the UN symbol,
  articles and subjects.
- **Search details are cut short** for long lists ("Articles 3,3 (1) AND 1
  more"); the check allows for that.
- **"listcount"** in the results is the site's placeholder for a decision on
  several communications.

Not built: sorting, regions, sessions, exact phrase.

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
- **A control character (U+0007)** stands for a tab in some of the PDFs
  ("(ii)", "is"), also behind two note numbers; it becomes a space.
- **The gap is looked for between words, not lines:** in the scan, poppler joins
  a left and a right line on about 40 pages.
- **Small type at the foot of a column** is also used for quotations. It counts as
  notes only when it begins with a marker, stands right above one that does, or
  goes on from a note left unfinished in the column or page before.
- Scans: the text layer has errors ("1.C.J.", wrong note numbers), so
  quotations must be checked against the page.
