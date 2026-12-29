# un-doc: findings and decisions

UN documents by symbol, and the treaty bodies' decisions on complaints. Built
2026-12-23/24. The ILC has its own skill (`docs/ilc.md`): another site, another way
of reading, and no room for its triggers in one description.

## Access: decided (maintainer, 2026-12-23)

- **Research lookups only, never crawling or mass lookup**, with the caps of
  `docs/pca.md`: 1 s between requests, 40 documents an hour, no bulk command,
  no way past them. The script never works around a block.
- **documents.un.org**, by symbol
  (`/api/symbol/access?s=<symbol>&l=en&t=pdf`): robots.txt disallows `/api`,
  `/doc` and `/access`. An unknown symbol gives a 200 HTML page, not a 404. The
  UN's own viewer (docs.un.org) loads its PDFs from the same path.
- **juris.ohchr.org** and **docstore.ohchr.org** (its files): `Disallow: /`.
  Searches are allowed with a cap above one at a time: 20 an hour, at most 10
  decisions opened from each.
- **wgad-opinions.ohchr.org** (maintainer, 2026-12-28): also `Disallow: /`. Allowed, with the searches counted in the
  same 20 an hour as those on juris.ohchr.org.
- **UN Digital Library:** links only. Its terms are reported to bar automated
  downloads without the Library's approval (seen in a search summary; the page
  itself is behind a challenge).
- **Terms:** the UN's general terms allow downloading for personal,
  non-commercial use, not redistribution or compilation. So no UN documents or
  indexes in the repo. Views also name individuals.

The cloud sandbox reached all of these hosts on 2026-12-23. The first
cloud test of the search failed on timing, not on a block (see the pitfalls); the
second passed (seven searches, all counts right, 16-47 s).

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
  428/2010). In the Desktop test (2026-12-24) it had 6 of 11 non-refoulement cases
  against Norway, without *Eftekhary* (CAT 312/2007), the only one where return would
  breach the Convention. Hence SKILL.md lists all of a small State's cases.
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

## Opinions of the Working Group on Arbitrary Detention (0.2.0, #142)

`wgad.py`. The old address, unwgaddatabase.org, redirects to Thomson Reuters; OHCHR now runs the database itself. An
ordinary form (ASP.NET), 0.2-2 s a search, 1,852 opinions on 2026-12-28. Probed from a home connection only.

- **The site keeps the last search in the session**, and answers a form without criteria with it. Hence a new
  session for every search, and `check_repeated`: the results page repeats the filters in hidden fields (dates only when they are
  not the form's own), and a result that does not is refused.
  It writes those dates now as `01 Jan 2020`, now as `2020-01-01`.
- **Dates alone give 0.** All six regions are ticked then, which gave 1,852 opinions for the whole period.
- Words are joined with AND and search the entry, not the opinion; quotation marks make a phrase. Ticked States are joined with OR
  (China 123, Sweden 3, both 126).
- **Checked against the annual reports:** 60 of 60 opinions of 2013; 77 of 77 of 2023, one of them (72/2023) dated February 2024.
- **It lags:** on 2026-12-28 the newest was of 6 February 2026, while the document system had 5/2026. The end date that the
  form proposes is that of the newest opinion, and the `COVERAGE WARNING` gives it.
- **Symbols:** each entry links to its document, the newest ones excepted. From 2011 on the symbol follows from the number
  (checked: 1, 30 and 59-68/2011, and some of 2012-2026). 2010 is mixed: 1/2010 is in A/HRC/16/47/Add.1, 31/2010 has its own.
- **Names:** one entry of 2025 gives a name that the opinion withholds. The script cannot tell, so SKILL.md has a rule.
- **Its categories are not the result** (live test, 2026-12-29): several States can each get the categories of the whole opinion
  (57/2013: Sweden, whose matter was filed; 76/2023). It is so in the page's own HTML. Hence a note, and the rule in SKILL.md.
- **Collections** (before 2011): `place` cuts out one opinion by the headings, in capitals or followed by "Communication ...". Compared with
  the opinions that the database places in each of 13 collections of 1994-2010 (those among the first 100 of a search): all told apart but
  those whose document lacks them, since the database names the wrong one (E/CN.4/1995/31/Add.1 for 31-42/1993, which are in E/CN.4/1994/27; E/CN.4/1999/63/Add.1 for 16-21/1997, which are in
  E/CN.4/1998/44). `RIGHT_PLACE` has these two; the script goes there only if the first lacks the opinion's heading and the second
  has it (live test of 0.2.1, 2026-12-29: 31/1993 could not be reached by its number). 6, 7, 19, 29 and 37/1993 were only filed:
  a line in annex III of E/CN.4/1994/27, no text. The shared
  `pdf_text.py` missed opinions under 15 paragraphs and let `--part` run on into the next, so `para` refuses a collection's symbol without `--opinion`.
  `get` saves the opinion alone in a text file of its own (the pages keep their numbers), because kildesjekk's quotation check found
  the Working Group's stock phrases in another opinion of the same collection (live test, 2026-12-29).
- The site writes `house arrest` back as it was or as `house AND arrest`; the hits are the same. `bare` accepts both.
- **Annual reports rejected as a source:** their tables come out of the PDF with the columns apart from their rows, and
  one has a misprinted number.

## Documents by symbol

- `symbols.py` turns a citation into symbols to try; the script then looks for the
  symbol, and a general comment's number, on the first two pages. The symbols of
  general comments older than the `/GC/N` series are a table in that file. Tried
  live: CCPR 31 and 36, CESCR 14, CEDAW 35, CRC 14. The rest rest on that check.
- Text comes from `columns.py` (see `docs/ilc.md`), which marks footnotes; numbered
  paragraphs from the shared `pdf_text.py`. General Comment 36: 70 of 70
  paragraphs; S/RES/1973: 29 of 29; views by chapter (9.11).
- **Split words** (0.1.11): poppler splits a word at a gap of 0.1 of the type size ("Securi t y Council"). In PDFs
  made by Word the false gaps are 0.09-0.13, real spaces 0.16 or more, so `_mended` in `columns.py` puts words together under
  0.14. Tightly set lines (the ILC's commentaries of 2001) and scans (S/RES/687, S/RES/827, Yearbook 1966 II) have real
  spaces that narrow, hence the limit relative to the line and the exception for `is_ocr()`. Poppler invents these
  spaces, so removing them does not alter the source's text. A `grep` blind to spaces was rejected: "States" would match "State solution".
  Checked on the modern PDFs in the local caches (one general comment, 21 Council of Europe documents): no words wrongly joined in the text the
  skills show. **It fails on a Kosovo Specialist Chambers PDF** (`docs/icl.md`), so `icl` turns it off. If joined words turn up
  here ("inthe"), that is the first place to look. coe-docs and coe-monitoring carry the file but do not use the repair.
- **Old resolutions** (0.1.5): the PDF is some pages of a bound volume. `own_part` in
  `symbols.py` cuts it to the resolution, from its heading to the next; the opening
  words tell the contents list and the French column from the text. Without a
  heading `para` refuses. `in_turn` reads the numbers, since a resolution can have
  one or two. Before, resolution 678 para. 3 gave resolution 668's. Checked on 21
  resolutions of 1950-1993: 17 read, 4 refused (among them 418, 1962 (XVIII), 3281 (XXIX)).
- **Corrigenda:** `/Corr.1` of a general comment is asked for once a month.
- **No such document:** the system answers with an HTML page, or with a one-page PDF
  that says so (CAT/C/23/D/121/1998). Both count as not found.
- Views number by chapter, with whole numbers between (2.10, 3, 4.1 ... 9.14, 10), and
  annexed opinions start again. `units` in `reader.py` follows the numbers in turn;
  the shared `pdf_text.py`, made for long awards, let 9.14 of *Teitiota* run on into a
  dissent and saw no numbers in short decisions (found in the live test, 2026-12-24).
- `grep` names the paragraph the same way, and marks a hit in an annexed opinion: it
  had placed Muhumuza's dissent in *Teitiota* under the Committee's paragraph 10.
- Old decisions missing from the system are reprinted in the committees' annual
  reports: *S.H. v. Norway* (CAT 121/1998) in A/55/44.
- A/56/10 is not in the document system; ILC documents are sent to `ilc`.
- `reader.py` and `columns.py` are shared with `ilc` (`shared/un-documents/`).

kildesjekk uses the skill in its step 11 since 1.18.0 (`docs/kildesjekk.md`).

Not built: Zotero items, topic search outside the views.

## A paragraph's own footnotes (2026-12-29)

`para` cut the text at the next paragraph, so the notes at the foot of a page came with the page's last paragraph, whoever they belonged to: note 26 of the *Teitiota* views stood under
para. 9.12, and was missing under 9.11. `own_notes()` in the shared `reader.py` (un-doc, ilc, wto) now fetches the notes a paragraph refers to, names the ones it leaves out, and says where
a note stands that is not at the foot of the page. In 151 WTO texts, 52,195 of 52,390 references get their note (9,707 before), and no note is shown under another paragraph
(42,533 before). In the UN texts tried, all 1,653 outside three documents with endnotes. icl and icl-national have a way of their own (`shared/legal-tools/notes.py`).

A case number of the Aarhus Convention Compliance Committee (`ACCC/C/2008/32`) is no document symbol; `get` says so instead of "NOT FOUND" (#140).
