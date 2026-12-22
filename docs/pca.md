# pca: maintainer notes

Built as 0.1.0 (2026-12-22). Issue
[#43](https://github.com/StianOby/claude-legal-tools/issues/43). The decisions
below were made by the maintainer on 2026-12-22, before the build.

## What it is for

Cases administered by the Permanent Court of Arbitration (PCA): find a case,
read its metadata and document list, read an award by paragraph, and cite it.
The gap showed in itlos, which sends users to the PCA for UNCLOS Annex VII
arbitrations (*South China Sea*, *Arctic Sunrise*, *Chagos*, *Enrica Lexie*).

## Probe findings (2026-12-22, residential IP, honest User-Agent)

The Cowork cloud sandbox gets the same answers: 200 for the list, a case page,
an award on `sendAttach`, the search and `files.pca-cpa.org` (one request each,
no challenge, poppler 24.02).

- **pca-cpa.org** answers 200 with no challenge. `/en/cases/` lists 297 cases,
  and `/en/cases/<id>/` has labelled metadata (parties, case number, type,
  status, treaty, rules, seat, arbitrators, counsel, dates) and the documents
  with type, date and language. robots.txt disallows only `/wp-admin/`. The
  internal id is not the case number (`7` is 2013-19), so read the list live.
- **pcacases.com** is the database behind it. `/web/view/7` redirects to
  pca-cpa.org. Its robots.txt disallows `/web/sendAttach/` (document
  downloads), `/web/api/` and `/web/search` for every agent. It repeats this for
  `ChatGPT-User`, which fetches on a user's request, so the rule is not only
  aimed at crawlers. A Cloudflare block adds `ai-train=no, use=reference` and
  shuts out `ClaudeBot` and `anthropic-ai` entirely.
- **Where the documents are:** 3,774 of 4,286 are on `sendAttach`. 506 are on
  `files.pca-cpa.org` (no robots.txt), but mostly video, audio and pleadings.
  **Of 423 awards and other decisions, 422 are on `sendAttach`**; the exception
  is the *Chagos* award.
- **Search:** the site's form calls `pcacases.com/web/api/cases/search…` from
  the browser. That is the only full-text search, and it is disallowed. It
  returns JSON with every hit at once (`due diligence`: 975 documents, 390 KB,
  5 s): case, title, date, language, type and link, but no excerpt.
- **How the search matches** (8 queries): quotation marks give the exact phrase
  (`"due diligence"`: 198); without them any of the words counts (975, against
  237 for `diligence` alone), in any order. Case and hyphens do not matter.
  Accents do (`"competence du tribunal"` 0, `"compétence du tribunal"` 31), and
  so does the apostrophe (`Tribunal's jurisdiction`: 6 with `'`, 334 with `’`).
  No word forms (`"low-tide elevation"` 21, `"low-tide elevations"` 35).
- **The search breaks down silently** (2026-12-22, a few hours after it worked): every query,
  even `tribunal`, got 200 with an empty list after 120-125 s, from the cloud
  and from a residential IP. It normally answers in about 5 s. So the script gives up
  after 60 s, treats an empty answer after 30 s as a failure, and tests any other
  empty answer with a phrase that must be found (`CONTROL`). Never raise the timeout
  above 120 s: the error would become a false "no hits".
- **`sendAttach`** gives the honest User-Agent the PDF (*Arctic Sunrise*,
  merits: 200, 861 KB, text layer, numbered paragraphs).
- **Terms of use:** the content is under the PCA's copyright and may not be
  used, translated or adapted for commercial purposes without permission. They
  say nothing about automated access.
- **UNRIAA** (legal.un.org/riaa) publishes inter-state awards, volumes I-XXXIV
  online, one PDF per award. The honest User-Agent gets them. The `docs/?path=`
  links open an HTML page; the PDF is at `/riaa/cases/vol_XXXIV/1-123.pdf`. It has
  *Guyana v. Suriname*, *Abyei* (XXX), *Kishenganga*, *Chagos* (XXXI), *Bay of
  Bengal*, *Arctic Sunrise* (XXXII) and *South China Sea* (XXXIII).
  It gives the usual citation too. Its own full-text search is down.
- **Text:** the *Chagos* award and an UNRIAA award both have a text layer with
  numbered paragraphs. Measured only with Xpdf; poppler remains to be checked.

| Type of case | Cases | Without documents | Awards and other decisions |
|---|---|---|---|
| Inter-state (arbitration, conciliation, other) | 74 | 13 | 181 |
| Investor-state | 164 | 84 | 220 |
| Contract-based | 54 | 48 | 5 |
| Other | 5 | 2 | 17 |

The PCA lists only cases whose parties allow it, so "not listed" never means
"no such case". The skill must say so.

## Decisions

### 1. Access: fetch, for research only (maintainer, 2026-12-22)

The skill downloads documents from `sendAttach` and uses the site's own search,
although robots.txt disallows both. The condition is the one set for regjeringen
(`docs/regjeringen.md`, 2026-12-01): **never crawling or mass lookup.**

- SKILL.md states the rule. Claude serves the user's research question, one
  document or search at a time, and declines to harvest or mirror ("all
  investor-state awards as PDFs"), offering a narrower search instead.
- The script enforces it: a 1 s gap between requests, a cap on documents per
  hour (40), at most 10 opened by one search, and no command that takes a list
  or range of documents. There is no `--bulk` switch, unlike itlos.
- No local copy or index of the documents is built.
- If the PCA refuses the script, the skill gives the link and reads the PDF the
  user downloads (`--file`). It never works around a block.

Considered and not chosen: allowed sources only (with or without asking the PCA
for permission), and waiting for the PCA's answer. The argument against
fetching was that this rule, unlike regjeringen's, covers the documents
themselves and is repeated for `ChatGPT-User`.

### 2-4. Decided (maintainer, 2026-12-22)

- **Cases:** all cases the PCA lists, not only inter-state ones.
- **Documents:** all listed documents, awards first. `case` lists everything;
  `get` and `para` default to awards and decisions, and pleadings, orders and
  transcripts must be asked for. As in itlos.
- **UNRIAA:** a separate skill (`docs/unriaa.md`). Since the PCA's own PDFs can
  be fetched, `pca` does not read UNRIAA itself; for the volume and page of an
  inter-state award, SKILL.md sends Claude to `unriaa`.

## Fixed parts

Plugin and skill `pca`, one stdlib-only script `scripts/pca.py`, starting from
itlos.py (cache, paragraph finder, page marks).

| Command | Does |
|---|---|
| `cases [words] [--type T] [--pending]` | the live case list, by title or case number |
| `case <number or words>` | metadata and numbered document list |
| `get <case> [--doc N] [--file PDF]` | the text of a document, or of a PDF the user downloaded |
| `para <case> <55-58> [--doc N] [--file PDF]` | numbered paragraphs with their page |
| `search "<phrase>"` `[--type T] [--case C] [--limit N]` | the site's own full-text search, sent as its form sends it; awards and decisions first, the total always shown |

- **`grep`** searches one document and shows the nearest heading above each
  passage, a guess from the layout, to help tell the tribunal's view from a
  party's. Added in 0.2.0, also as the way to work while the search is down.
- **Case number is the key** (`2013-19`, also "PCA Case No. 2013-19").
- **Searches are sent as a phrase:** the script adds the quotation marks, since
  the shell eats those Claude types, and prints what it sent. `--any` leaves them
  out. It sends one form of the apostrophe and reminds Claude of the other.
- **Paragraph numbers are the pinpoint.** UNRIAA page numbers come only from the
  UNRIAA file, never from the PCA's PDF.
- **Say what the PCA's role was.** It is a registry, not a court: the tribunal
  decides. Cite "Annex VII Tribunal" or the like, never "the PCA held".
- **Case metadata is the PCA's summary**, not a source to quote as authority.
- **Personal data:** investor-state cases name private people. Everything is
  read live, nothing is bundled, and test fixtures are anonymised.
- **No snapshot:** the case list is one page.
- **Languages:** documents as published (357 of the 423 decisions in English,
  37 Spanish, 13 French).
- **Not covered:** other institutions' cases (ICSID, SCC), ITLOS and ICJ
  (itlos, icj), UNCLOS declarations (untc), videos and audio.

## Links to the other skills

- **itlos:** replace the pointers to the PCA's site with `pca`.
- **kildesjekk:** not linked; a separate step, when the maintainer asks. It was linked
  in 1.14.0 and taken out in 1.16.0 (2026-12-22); the text is in commit f3d0f59.
- **unriaa:** the volume and page of an inter-state award.
- **Zotero:** waits, like itlos, for the open question on international cases
  in `docs/zotero-ready.md`.

## Text (measured with poppler 24.02 on about 25 awards)

- `-layout`, as in itlos. A simple count of numbers at line starts finds fewer
  than with `-raw` (*Arctic Sunrise*: 419 against 448) only because the page break
  stands on the same line as a paragraph that opens a page. The script allows for
  that and finds all 401 paragraphs.
- Paragraph numbers were complete in all but four of the awards checked, up to
  1,888 (*Yukos*). Missing ones sit on pages without a text layer (*Philip Morris*:
  70 of 590) or were garbled (2019-17: 11 of 800). In *PV Investors* the Spanish text
  layer has no paragraph numbers at all, only footnotes; the script then says that it
  found none.
- Numbers without a full stop count only when they are not footnotes (a mark
  higher up the page) and not a transcript's line numbers. Even then the script
  says CHECK THE NUMBERS.
- Some tribunals number by chapter (*Chevron v. Ecuador*, 7.12): `para` takes that.
- Footnote marks come out as plain numbers after the word; SKILL.md tells Claude
  to leave them out of a quotation.

## Not done

- A treaty filter for the case list (it would need all 297 case pages).
- Following links in the case description.
- Excerpts for transcripts by page and line.

## To do: test the search

The PCA's document search was down on 2026-12-22 (see "The search breaks down
silently"), so `search` in 0.2.0 has only been tested offline. To check:

```bash
curl -s -m 60 -A 'pca-skill (+https://github.com/StianOby/claude-legal-tools)' \
  'https://pcacases.com/web/api/cases/searchByCaseProfileAndDocumentContent?text=%22nine-dash+line%22&resultOrder=date' | head -c 300
```

Results within seconds: it is back. A timeout or `[]`: still down. By hand: "Full
text document search" at <https://pca-cpa.org/en/cases/>.

When it is back, run `search historic rights --excerpts 2`, the same with `--case
2013-19`, and a phrase that no document has (must give "0 documents", not `SEARCH
FAILED`). Then the maintainer runs this in Cowork:

```
Use the pca skill only, not memory or the web.

1. Which PCA awards mention "historic rights"? Show passages from two of them, and say whether each is the tribunal's own reasoning or a party's argument.
2. Search for "historic rights" within case 2013-19 only.
3. Search for a phrase that no award is likely to contain, such as "purple bicycle treaty". What does the skill report?

List the commands you ran, how long each search took, and anything that failed or was unclear.
```

When it has passed, remove this section and the one in CLAUDE.md.
