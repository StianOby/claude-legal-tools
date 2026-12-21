# pca: draft spec

Status: **draft, not built** (2026-12-22). Issue
[#43](https://github.com/StianOby/claude-legal-tools/issues/43). All
four decisions were made by the maintainer on 2026-12-22.

## What it is for

Cases administered by the Permanent Court of Arbitration (PCA): find a case,
read its metadata and document list, read an award by paragraph, and cite it.
The gap showed in itlos, which sends users to the PCA for UNCLOS Annex VII
arbitrations (*South China Sea*, *Arctic Sunrise*, *Chagos*, *Enrica Lexie*).

## Probe findings (2026-12-22, residential IP, honest User-Agent)

**Not tested yet:** the Cowork cloud sandbox. The paths that robots.txt
disallows were requested only after decision 1: one award and one search.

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
  237 for `diligence` alone), in any order. The case number and case type
  filters work together with the text.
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
  hour, and no command that takes a list or range of documents. Exact limits
  are set in the build. There is no `--bulk` switch, unlike itlos.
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

- **Case number is the key** (`2013-19`, also "PCA Case No. 2013-19").
- **Search phrases go in quotation marks.** Without them the PCA returns every
  document with any of the words. SKILL.md says so, and the script reminds
  Claude when a query of several words has none. Hits carry no excerpt: read the
  document before relying on it.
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
- **kildesjekk:** a row in step 11, and `pca` in its list of skills.
- **unriaa:** the volume and page of an inter-state award.
- **Zotero:** waits, like itlos, for the open question on international cases
  in `docs/zotero-ready.md`.

## Before building

1. Probe pca-cpa.org, `files.pca-cpa.org` and pcacases.com from the cloud
   sandbox. If any is refused there, users need the `--file` route.
2. Compare poppler's `-layout` and `-raw` on a sample, including a scanned
   early award.
3. Find out how the search treats accents, apostrophes and word forms, whether
   scanned documents are in it, and say in SKILL.md where it falls short.

New skill, so a Desktop test with a `.zip` before the merge (CLAUDE.md).
