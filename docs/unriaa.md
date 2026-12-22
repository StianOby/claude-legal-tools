# unriaa: maintainer notes

Built as 0.1.0 (2026-12-22). Issue
[#63](https://github.com/StianOby/claude-legal-tools/issues/63) was closed the
same day, with full-text search still missing; reopen it when the UN's search is
back (see "The UN's full-text search"). The decisions below were made by the
maintainer on 2026-12-22, before the build.

## What it is for

The UN's *Reports of International Arbitral Awards* (UNRIAA, RIAA, *Recueil des
sentences arbitrales*): find an award by name, party or citation, read it by
page or paragraph, and cite it by volume and page. It is the standard source for
the classic awards (*Island of Palmas*, *Trail Smelter*, *Rainbow Warrior*, the
claims commissions), and for many modern inter-state ones (*South China Sea*).

The companion skill `pca` (`docs/pca.md`) covers cases at the PCA, including
investor-state and pending ones, with their pleadings and orders.

## Probe findings (2026-12-22, residential IP, honest User-Agent)

The Cowork cloud sandbox gets the same answers (one volume page, two PDFs).

- **Access:** legal.un.org/riaa answers 200 with no challenge, and has no
  robots.txt. All 40 sampled PDFs and 10 downloads worked.
- **Structure:** one static page per volume (`vol_1.shtml` to `vol_34.shtml`)
  with a table of contents. No page or API lists everything, but the 34 pages
  are small. `states/` lists awards by party (updated August 2022);
  `tables.shtml` lists cases for volumes I-XXX only.
- **The files:** 1,269 PDFs besides the forewords. Links go to a language page
  (`docs/?path=../riaa/cases/…`); the PDF is at `/riaa/cases/vol_XXXIV/1-123.pdf`.
  `vol_XVI/273-296.pdf` is dead: a GET redirects to un.org's 404 page (a HEAD
  answers 200).
- **Every file opens with a cover page** added by the UN: title, date, volume and
  page range. In about 50 sampled files the range equalled the file name's, and
  every printed page was where the range puts it, except one file that lacks its
  last page. So the range decides, and the number read on the page only
  confirms it (a footnote number was once mistaken for p. 39).
- **File names** begin with the first page, mostly with the last too
  (`829-871.pdf`, `17-27_Lynch.pdf`, `138_neer.pdf`, `xvii-29.pdf`).
- **Files overlap:** a whole part (`vol_IV/1-769.pdf`, 19 MB) stands beside the
  single awards in it, and several awards can share a page.
- **Table layouts:** numbered rows with "b. Idem" below (I-III), headings with
  indented awards (IV-X, XIII-XIV), an award with rows for its parts (IX-XVI), and
  English and French titles in rows that share one page cell by `rowspan`
  (XVIII on). Volume XXII lists each Eritrea/Yemen file and the award in it as two
  rows on one level; the parser puts the second under the first. One parser reads them all; it finds every file on the 34 pages.
- **Volumes I-XXIII are scans** (an image on every page), XXIV on are typeset.
- **Text:** all 10 samples, volumes II to XXXII, have a text layer. Older volumes
  are OCR with errors ("xxxvm." for XXXVIII). Paragraph numbers are common in
  modern awards and often absent in older ones, where the page is the pinpoint.
- **Search:** the site's own full-text search is out of service; see the next
  section.
- **Period:** decisions from 1798 to 2018. Volume XXXIV was published in 2022.
- **Languages:** the original, English or French. Headnotes may be in the other.
- **UN terms of use:** downloading and copying for personal, non-commercial use
  is allowed; redistributing, compiling and derivative works are not. So nothing
  from the site is checked in, not even an index of titles.

## The UN's full-text search

**Last checked: 2026-12-22, down.** Check about once a month (CLAUDE.md, "unriaa
waits for the UN's search"):

```bash
curl -s -A 'unriaa-skill (+https://github.com/StianOby/claude-legal-tools)' \
  https://legal.un.org/riaa/ | grep -i 'full-text search'
```

It is still down while the link that is not commented out goes to
`search_unavailable.shtml` ("Due to technical issues the search feature is
temporarily unavailable"). Then just update the date above. When the link
changes, try a search by hand, tell the maintainer and reopen #63.

**Down since the summer of 2025** (Wayback Machine): on 1 June 2025 the RIAA page
still linked to the form; the notice was first archived on 11 July 2025; by
5 August 2025 the RIAA page linked to the notice. The dates show when the link
changed, so the search may have failed earlier. Not every copy since then was
checked.

**The old form still loads** (2026-12-22):
<https://legal.un.org/riaa/dtSearch/Search_Forms/dtSearch.html>, a frameset around
`dtSearch_form.html` in the same folder. A search for "necessity" with the form's
own fields gives HTTP 500, and so does the endpoint without a query, so the fault
is on the server. If the same system comes back, the form sends
`POST https://legal.un.org/dtSearch/dtisapi6.dll` with:

| Field | Value |
|---|---|
| `request` | the query, at most 200 characters |
| `index` | `D:\sites\legal\riaa\dtSearch\Indexes\RIAACases` ("Vols I-XXXIV") |
| `searchType` | `phrase` (default), `anywords`, `allwords`, `bool` |
| `stemming` | `Yes` (on by default) |
| `fuzzy` | `Yes` (off by default) |
| `maxFiles` | 10 (default), 25, 50, 100, 200, 500, 1000 |
| `cmd` | `search` |
| `SearchForm` | `%%SearchForm%%` |
| `OrigSearchForm` | `D:\sites\legal\riaa\dtSearch\Search_Forms\dtSearch_form.html` |
| `fuzziness`, `autoTermWeight`, `autoStopLimit` | `4`, `yes`, `5000` |

What the results look like is unknown, since no search has succeeded.

**To do when it is back:**

- Add a `search` command that sends the query as the site's own form does.
- Remove the note in `SKILL.md` that the skill cannot search the text of the
  awards.

## Decisions (maintainer, 2026-12-22)

1. **Full-text search: build it as soon as the site's own search is back.**
   Until then the skill finds awards by title, party and citation only, and
   SKILL.md says that it cannot answer "which awards discuss X".
   - The search counts as back when the volume pages' "Full-text Search" link no
     longer goes to `search_unavailable.shtml`. The script reads those pages
     anyway, so it prints a note when the link changes.
   - Then send the query as the site's form sends it (CLAUDE.md, "Prefer
     searching as the source searches").
   - Not chosen: search over a local copy (up to about 450 MB, and it needs a
     closer reading of the UN's terms).
2. **Claims commissions are included, but listed last.** Volumes IV-X hold more
   than half of the files, mostly short awards. A name search shows ordinary
   arbitrations first. Leaving them out would lose *Neer* and other much-cited
   awards.
3. **`pca` is built first** (#43): uniform pages, and much of itlos can be reused.

## Fixed parts

Plugin and skill `unriaa`, one stdlib-only script `scripts/unriaa.py`, with the
cache, paragraph finder and page marks from itlos.py.

| Command | Does |
|---|---|
| `find <words>` `[--volume V]` | awards by title, in English or French |
| `cite "<citation>"` | what begins at that volume and page; is the pinpoint inside it |
| `party <State>` | the site's own list for a State |
| `volume <V>` `[--all]` | a volume's contents |
| `get <V> <page>` `[--pick N]` | downloads the narrowest PDF with that page |
| `page <V> <831-833>` | the text of printed pages |
| `para <V> <page> <55-58>` | paragraphs of the award or opinion that begins on that page |
| `grep <V> <page> <phrase>` | passages in one award |

- **Key:** volume and first page. Volumes as Roman or Arabic numerals.
- **Index read live:** the 34 pages are fetched on first use, a few at a time,
  and cached for the session. No snapshot.
- **Citation:** *Island of Palmas (Netherlands/USA)* (1928) 2 RIAA 829, 831, or
  the user's style. Names and dates come from the volume page.
- **The printed page counts,** not the PDF page. The script says when a page's
  number could not be confirmed.
- **An award and its dissent** often share a file and both number from 1 (Ecuador v.
  United States): `para` keeps to the row that begins on the page given.
- **OCR:** check a quotation against the page image (`pdftoppm`), and say when
  an error was corrected.
- **Headnotes and syllabi are the editors',** not the tribunal's. Never quote
  them as the award.
- **"Not in UNRIAA" is not "no such award":** it leaves out awards between a
  State and a private party, and is years behind. For PCA cases, try `pca`.
- **Limits:** 60 documents an hour, then `--bulk` with the user's word, as in itlos.
- **Not covered:** investor-state and commercial awards; ICJ and PCIJ (icj);
  ITLOS (itlos); pleadings.

## Links to the other skills

- **pca:** each sends to the other, `pca` for documents and recent cases,
  `unriaa` for the volume and page.
- **kildesjekk:** not linked; a separate step, when the maintainer asks. It was linked
  in 1.15.0 and taken out in 1.16.0 (2026-12-22); the text is in commit 0cae61c.
  `cite` checks a RIAA reference directly.
- **Zotero:** waits for the open question on international cases in
  `docs/zotero-ready.md`.

## Not done

- Full-text search (decision 1). The script prints a note, with a pointer to #63,
  when the site's search link stops going to `search_unavailable.shtml`.
- Short names that are not in the title (*Naulilaa*) are not found; SKILL.md says so.
