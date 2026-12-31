# eurlex: what the skill adds to the MCP server

Last reviewed against: eurlex-mcp-server **3.0.0** (2026-12-31).

The skill covers only what the eurlex MCP server's own tool descriptions and
instructions do not. Parameters are left to the server, so they cannot go
stale here.

Why a skill is still needed: since 2.5.0 the server sends `instructions`
(under 2,048 characters: which tool when, how CELEX numbers are built) and
has an `eurlex_guide` tool with the CDM cheat sheet. Whether Cowork passes
the instructions to Claude is untested. The skill adds triggering,
installation help, quoting by paragraph, citation, authentic language,
routing to the other skills, full-text search, and the traps below.

## Traps, as tested on 3.0.0 (2026-12-31)

Open:

- **Outline of old AG opinions:** many have no paragraph numbers, and the outline can then list
  section numbers (61975CC0033, 61983CC0013). SKILL.md warns.
- **Summaries in place of the text:** for an untranslated judgment Cellar can serve the English
  summary notice under the judgment's own CELEX (62009CJ0363: 1,226 characters, in French 9,738;
  62010CJ0023: 4,161 and 48,017). Cellar's data, so SKILL.md warns. Not reported.
- **`eurlex_metadata`** gives the dates as adopted, also when they have been amended
  (32024R1689, by 32026R1744; 32024L1760): Cellar's data, so SKILL.md warns. Not reported.

Really without numbers in the grounds: Van Gend en Loos, 61962CJ0026, and Costa v ENEL,
61964CJ0006 (only the summary points carry numbers).

**Kept short on purpose (maintainer's decision, 2026-12-11):** the server's
developers answer bug reports quickly, so report a bug rather than build on a
workaround, and remove the workaround when the fix is released. Dropped in 1.4.1
because the server now says or does the same, or the case is rare: building
CELEX numbers by hand, ECLI and ELI lookups, `_RES` documents (a case-number
lookup no longer lists them, and their CELEX is refused), the slow lookup of
the second number of joined cases (C-594/12: 75 s, right result), retries with
`xhtml` for an empty text, offsets in consolidated text, and consolidated versions
that Cellar lists but answers 404 for (32003L0088; the message says so). The
warning that `eurlex_summary` gives another case's summary was wrong: the one
for 62012CJ0131 covers both C-507/17 and C-131/12.

Fixed in 2.5.0 and dropped from SKILL.md: dated consolidations and outlines
of consolidated text (#86: `date` on `eurlex_consolidated`, consolidated CELEX
and dated ELI in `eurlex_fetch` / `eurlex_structure`; GDPR Art. 2 lands
exactly), slow case-number lookups (#97: C-131/12, C-311/18, C-252/21, 26/62
in about 0.1 s), the guide only as a prompt (#88).

Fixed in 2.5.1: `provision` dropped rulings whose tags sit on a second,
single-language Cellar work of the same CELEX (#104). Retested: GDPR Art. 6(1)
37 = 37 by the skill's SPARQL query (C-667/21 now in), Art. 82 18 = 18
(C-340/21 in), InfoSoc Art. 3(1) 49 = 49, each in about 0.6 s.

Fixed in 2.5.2, both reported from here:

- [#107](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/107):
  `provision` with dates dropped rulings inside the window. The server now
  filters by date itself. Retested: GDPR Art. 6 to 2023-06-30 18 (was 13 or 14),
  from 2023-07-01 24, undated 42; Directive 93/13 Art. 6: five periods together
  give all 137.
- [#108](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/108):
  `eurlex_metadata` timed out (2 of 7 calls on 2.5.1, 3 of 3 on 2.5.0). Exact
  CELEX, ECLI and ELI lookups now match typed literals, in all tools. Retested:
  27 of 27 uncached calls ok, 25 in under 2 s, the others 24 and 31 s (one
  timeout or slow answer, then ok). Cellar itself can still be slow, so SKILL.md
  keeps the rule that a timeout is not a negative result.

Fixed in 2.5.3, both reported from here (closed 2026-12-16):

- [#112](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/112):
  no paragraph outline for some judgments and for AG opinions (CRLF line
  endings; opinions number with `1.`). Retested: 62012CJ0131 100 paragraphs,
  62012CC0131 138, 62021CC0252 78, 62021CC0579 98, 62024CC0312 107, all from 1
  with no gaps, no CR left in the plain text, and the offset of paragraph 20
  lands on "20" in each. 62000CJ0112 (Schmidberger), which lacked paragraph 1,
  now has 1-97. SKILL.md drops the estimate-by-offset routine.
- [#113](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/113):
  undecoded HTML entities in plain text. Retested: none left in 62000CJ0112 or
  62024CC0312 (or the five others above). SKILL.md drops the note.

2.5.3 also caches documents and identifiers (a repeated fetch of the same text
answers in a few ms), accepts treaty CELEX `12016E/TXT`, EUR-Lex `/eli/` links
and HTTPS EuroVoc URIs, deduplicates EuroVoc hits, and joins multipart
proposals with their annexes. The server's descriptions and instructions say
so; nothing in SKILL.md depended on the old behaviour.

Fixed in 2.5.4, reported from here (closed 2026-12-20):
[#123](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/123):
plain text kept the source's line breaks inside sentences in legacy
`text/html` documents, so an exact phrase across a break was not found by a
plain search. It was never in SKILL.md (in the Cowork test of 2026-12-18 Claude
joined the lines when quoting without being told). Retested: 62000CJ0112 at
offset 6900 has paragraph 1 on one line; the paragraph numbers in 62000CJ0112
and 62012CJ0131 still stand on their own lines. Otherwise 2.5.4 has only
dependency bumps; tool names and descriptions are unchanged.

Fixed in 2.6.0, all from here (closed), and used by the skill since 1.7.0:

- [#126](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/126): CELEX numbers
  with a parenthesis suffix can be fetched. Retested: 52016XC0719(05), 52022XC0629(04),
  52016AG0006(01), Opinions 1/17 (62017CV0001(02), outline to paragraph 245) and 1/20
  (62020CV0001(01)). 51990PC0314(01) is still not found; it may exist only as PDF.
- [#127](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/127):
  `eurlex_preparatory`, the skill's own query built in. Compared for 20 acts: the same
  documents for 19, in 0.1-0.2 s. For the DSA it lacks a Commission statement
  (32022C1027(01)), since it keeps only sector 5. Its default limit is 20, so SKILL.md
  asks for 100; the most seen was 11.
- [#128](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/128): `case_details` in
  `eurlex_metadata`. Nine judgments tried, from C-415/93 to C-205/25, three of them from the General Court: all with data; the number of works
  for C-131/12 is 148, as by SPARQL. It shows 20 works, and nothing for Opinions of
  the Court (its pattern is `6....[CTF]J`), so a short query for the literature stays.

Fixed in 2.7.0, all from here (closed 2026-12-29), and used by the skill since 1.8.0. The published
package was run beside 2.6.0 on the cases below:

- [#130](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/130): sector E. Text, metadata
  and outline of E2006C1221(04), E2017C0003 and E2007C0660. Not in Cellar under the expected number:
  E2007C0721 (721/07/COL). The esa skill still says that E-numbers are refused; to be changed with
  issue #101 in this repo.
- [#132](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/132): outlines when the number stands on
  the paragraph's own line. Complete, and the offsets land on the number, for Francovich (48),
  Laval (121), Bosman (147; the opinion 287), 62025CJ0205 (70), 62000CJ0003 (129), Opinion 2/13 (258) and
  Cassis de Dijon (16); Kadi has 380, of which 300 are shown. No change for the seven that worked before. In a
  sample of 119 judgments and opinions from 1968-2025, no judgment outline had gaps or stopped early,
  apart from the cap of 300.
- [#133](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/133): extracts. 62024TJ0414, 62023TJ0295 and
  62024TJ0455 come as `_EXT` with a `note`, in English, French and German alike. Some
  come under the ordinary number, also with the note (62021TJ0360).
- [#134](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/134): HTTP 300. 62011TJ0237 and 62012TJ0003, in
  English and French.
- [#136](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/136): `case_details` for Opinions 2/13, 3/15,
  1/17 and 1/20. `procedure_languages` lists 22-24 languages for them. Still 20 works at most (98 for
  2/13), so the literature query stays.

Also new: `celex_id` in `eurlex_case_law` takes only sector 6; the skill already used `related_celex` for
acts. The tool names are the same as in 2.6.0, so SKILL.md recognises an older server by the description of
`eurlex_fetch`, which mentions `_EXT` from 2.7.0.

Fixed in 3.0.0, reported from here (closed), and used by the skill since 1.8.2. The published
package was run beside 2.7.0:

- [#141](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/141): empty outlines of
  judgments numbered "1. Text", mostly from 2006-2008. 62008CJ0075 now has 67 paragraphs and
  62007CJ0303 77. Of 126 random English texts from 2006-2008, 45 were only summary notices. Of the
  other 81, 2.7.0 gave no or almost no paragraphs for 15; 3.0.0 gave all without gaps, apart from the cap of 300. In five of the repaired judgments every offset lands on
  its number. False headings from quoted acts are gone too. In 74 judgments and opinions from
  1995-2026 nothing got worse.

Also new in 3.0.0:

- Unknown arguments are refused instead of ignored (`type` on `eurlex_search`, where the name is
  `resource_type`). The argument names in SKILL.md are right.
- Plain text writes powers with `^`: `m^3`, `min^–1`, `10^25` (AI Act, Article 51; the tag was simply dropped
  before). SKILL.md says how to quote them. None in the nine judgments and opinions looked at.
- `eurlex_metadata` finds transposition deadlines (32015L2366: 2018-01-13, before null) and lists all of them
  and the end dates. It still gives the dates as adopted for 32024R1689.
- A later number in a joined case gives the judgment too (C-415/05: Kadi, before only the opinion).
- `truncated` per direction in `eurlex_citations`, the chosen concept in `eurlex_by_eurovoc`: the
  server's descriptions explain them, so SKILL.md does not.

Unchanged: the skill's four SPARQL queries (same number of rows), `provision` on GDPR Art. 6(1) and 82,
and timeouts in `eurlex_search` for guidelines by title. The tool names are the same, so SKILL.md
recognises an older server by the description of `eurlex_metadata`, which mentions `dates_transposition` from 3.0.0.

**Live test in Desktop** (2026-12-26, skill 1.7.0, five questions): all answered, no failed
calls. Fixed after it (1.7.1): the literature query sorted as text (1, 10, 100), so the
second page was not the end of the list. It now sorts by the list's own number: nine cases
with 31 to 180 entries came out in order, without gaps. SKILL.md also says that national decisions
come without their outcome, and that the `- ` lines among them are notes on the decision
above (Bosman, Laval), not faulty entries.

**Updates reach users by a restart.** `npx -y eurlex-mcp-server`, without a version, replaced
a cached 2.5.4 with 2.6.0 at the next start (npm 11.17, tested 2026-12-26). So
`@latest` is not needed in the config, and the skill asks for a restart when
the server is older than it needs.

**The `provision` route (skill 1.4.0, maintainer's decision 2026-12-09).** With
#104 fixed, SKILL.md sends cases on an article of an act to `eurlex_case_law`
with `provision`, as the server's instructions do. It ranks by relevance, gives
the citing paragraphs and parses `3(2)` itself (no zero-padding). It
returns at most 50 results, with no offset. Since
2.5.2 a longer list is fetched by periods, with the date parameters (skill
1.4.1). There is no SPARQL fallback for `truncated` (maintainer's decision
2026-12-11): the server's caps are 5,000 rulings or 10,000 rows, counted before
the date filter, and the largest known set is about 2,200 rulings. Treaty
and Charter articles stay on the SPARQL query: `provision` takes one
`related_celex`, and their cases are spread over four editions, tagged from
the paragraph down.

## Preparatory works and Commission guidelines (1.5.0, 2026-12-22)

The server fetches sector 5 documents, but its tools do not lead to them:
`eurlex_citations` has no relation from an act to its proposal, and
`eurlex_search` has no filter for these types (its `any` search timed out).
Hence three SPARQL queries in SKILL.md. Measured 2026-12-22 (the first, act to
proposal and onwards, has been the server's `eurlex_preparatory` since 2.6.0; the two for
guidelines remain):

- **Act to proposal:** `cdm:resource_legal_adopts_resource_legal`. Of the
  regulations and directives of Parliament and Council, 815 of 821 have it (all
  acts from 1995, 1998, 2001, 2004, 2007, 2010, 2013, 2016, 2019, 2022, 2024 and
  2026). `work_part_of_dossier` alone is not enough: in 16 well-known acts it
  gave the documents for two (AI Act, Data Act). It stays in the query
  because it adds a few, such as the ECB opinion on the AI Act.
- **Proposal to the rest:** the opinion relations, `influences`, `related_to`
  and `amends`, all pointing at the proposal. The query gave 3 to 9 documents for
  each of the 16 acts, in 0.1-0.3 s. `work_cites_work` is left out: it
  brings in unrelated documents (76 rows for the AI Act, against 9).
- **Impact assessments, both directions (1.5.1, 2026-12-23):** `work_related_to_work`
  usually points from the impact assessment to the proposal, but for some acts
  from the proposal to the assessment, so the query follows it both ways. Of 20
  acts tried, that added the assessment and its summary for three (32016R0679,
  32011L0083, 32013R0604) and the amended proposal for one (32014R0596), with
  nothing irrelevant and no loss of speed.
- **Guidelines by link:** `based_on` / `related_to`, limited to `XC` and `DC`:
  precise, but not complete (nothing for Directive 2004/38, whose guidance is
  52009DC0313 and 52023XC01392). `work_cites_work` is mostly noise there.
  A `VALUES` for the relation, together with one for the document type, gave 0
  rows for every act; the `UNION` works.
- **Guidelines by title:** filtering on `cdm:resource_legal_type` makes the
  title scan feasible (1.4-11 s).
- **No XHTML or HTML** for some old proposals (51992PC0422).
- **EDPB guidelines:** no document with the EDPB as author was found in Cellar.

## About a case, and pending cases (1.6.0, 2026-12-23)

The idea came from [cjeu-py](https://github.com/niccoloridi/cjeu-py) (MIT), a
toolkit for empirical research on the CJEU. Only the Cellar properties and the
name of the InfoCuria tab were taken from it, no code.

**About a case:** one SPARQL query; the letters in `?what` keep the literature
last, so that the 100-row limit cuts only that (C-131/12 has 148 entries,
Bosman 180). Share of the Court of Justice's judgments (CELEX `CJ`) with data, by
date of judgment, measured 2026-12-23:

| Year | Judgments | Literature | Later national decision | Language |
|---|---|---|---|---|
| 1995 | 172 | 133 | 56 | 172 |
| 2005 | 281 | 218 | 76 | 281 |
| 2012 | 637 | 322 | 122 | 637 |
| 2016 | 791 | 376 | 162 | 791 |
| 2019 | 1414 | 378 | 228 | 1414 |
| 2022 | 1366 | 359 | 167 | 1366 |
| 2024 | 1434 | 377 | 143 | 1434 |
| 2025 | 1282 | 338 | 114 | 1248 |

Proposed upstream as fields of `eurlex_metadata` on 2026-12-23,
[#128](https://github.com/Honeyfield-Org/eurlex-mcp-server/issues/128). If it is
built, drop the query from SKILL.md. Built in 2.6.0, dropped in skill 1.7.0.

Not used: the case-law directory (`fd_578`), which about a third of the judgments
since 2012 have, and whose labels take 7-20 s to search.

**Pending cases:** the script's search on InfoCuria's cases tab (`tabName`
`affair`) with `affairStateCode` = `ENC`. As probed 2026-12-23:

| Point | Evidence |
|---|---|
| States | `ENC` pending 3,237, `CLOTPUB` closed 56,784 |
| Filter fields differ from the case-law tab | `jurisdiction`, `introductionDate`, `natureCode`; `affairJurisdictionCode` gives 0 |
| Sort by lodging date | `INTRODUCTION_DATE`; `DOC_DATE` does not sort cases |
| Searches the case's documents, in all languages | `innerHits.document`; French, English and Swedish phrases for personal data 126, 116, 121, all with `language` EN |
| Which documents | 50 GDPR hits: 30 requests (PDF), 22 OJ notices of requests, 13 orders, 11 opinions, 8 other notices |
| Recall by article | every pending case tagged in Cellar with GDPR Art. 6, 15, 82, InfoSoc Art. 3, 5, 93/13 Art. 4, 6 was found by act number + article, among the cases found by the act number |
| The OJ notice follows the case by two to four months | C-1113/26: 14 Oct to 14 Dec 2026; C-829/26: 28 July to 16 Nov |
| New cases have no documents | pending references with "article" in a document, by month lodged in 2026: December 0/73, second half of November 0/41, first half 7/48, October 41/87, September 29/79, July 112/134 |

Cellar alone cannot do this: it has the OJ notices (`CN`), tagged by article, but
no state of the case. Judging it by a missing judgment (`CJ`/`CO` under the
same number) is wrong for joined cases: for InfoSoc 13 open, against 10 in
InfoCuria.

## Full-text search of case law (1.3.0, 2026-11-24)

**Why:** the server works on Cellar, whose SPARQL endpoint holds metadata; the
texts are separate files. `eurlex_search` and `eurlex_case_law` match titles.
The server's other possible source, the EUR-Lex SOAP web service, has full-text
search but needs registration and has a daily limit; the EUR-Lex site's search
page answered an empty 202 to the honest UA.

**What:** `scripts/case_law_search.py` sends one POST to InfoCuria's backend,
`https://infocuriaws.curia.europa.eu/elastic-connector/search`. It is found in
the site's `assets/config/config.prod.json`, undocumented, and needs no login
or cookie. The honest UA got 200 from a residential IP and from the cloud
sandbox.

**Maintainer's decision (2026-11-24):** rely on it, as long as it is used only
when full-text search is needed. Hence the "Need / Tool" table in SKILL.md, and
the rule against web search and the websites (Claude Desktop had been
improvising with both). Terms: the copyright page
(`https://curia.europa.eu/site/jcms/d2_5167/en/copyright`) permits reproduction
of case law with the source acknowledged; no clause on automated access was
found, but the terms were seen only as search excerpts (WebFetch got 403 from
curia.europa.eu). `robots.txt` on infocuria.curia.europa.eu: `Allow: /`.

Behaviour, as probed:

| Point | Evidence |
|---|---|
| Quoted = exact phrase; unquoted = the words | 382 / 4,707 |
| Only straight quotes make a phrase; curly and Norwegian ones are ignored (1,512 against 126 hits), so the script changes them (2026-12-25) | `“abuse of rights”` |
| Hits beyond the first 10,000 give HTTP 400 (2026-12-25) | page 200 of 50 works, 201 does not |
| Terms are ANDed; `OR` breaks quoted phrases | `A` 62 hits, `A OR A` 389 |
| `isSearchExact` had no effect on an unquoted query | 4,707 either way |
| Filters go in `filtersValue`, as `{field, values}`; dates as two values | `docTypeCode`, `affairJurisdictionCode`, `docDate` |
| An unknown filter field gives 0 hits, no error | hence the control searches on every 0 |
| `advancedFiltersValue` with `docTypeCode` replaced the query | 68,750 hits; not used |
| `pageNumber` is zero-based | page 2 differs from page 1 |
| A joined-case document comes once per case | same ECLI; deduplicated |
| `_DR` = summary notice (site label "Judgment (Information)"); full text is an `_NP` document under the same CELEX | T-196/19: notice in 23 languages, judgment in DE and FR; Cellar serves the FR text (`text/html`), 404 for EN |
| Index name ends in a date (30-06-2026) that is not its cut-off | newest hit 2026-11-19 |
| About 320 KB for 20 hits | the script prints a few lines per hit |

Not used: the `citationsMotif`, `citationsDispositif` and `citationsConclusion`
facets (acts and provisions cited, e.g. `12008M004-P3`). Cellar has the same
data with citing paragraphs, so cases on an article go through the MCP
(`provision`, or `eurlex_sparql`). Both lack some tags (C-307/22 for Article 12(5) GDPR).

Judgments (Court of Justice and General Court) with no article tag on any
`cdm:work_cites_work` relation, by date of judgment, measured 2026-11-24:
2018-21 22/3813, 2022 41/934, 2023 32/953, 2024 69/1021, 2025 111/927, 2026
498/814. By month in 2026: January 5/71, April 11/74, July 83/83, September
131/131, November 94/94 (the others not sampled). In 172 preliminary rulings
(case years 2005-2024), the article named in the operative part was tagged in
all judgments that had tags but one (62010CJ0256, Article 16); exact paragraphs
in about 82 % (untagged judgments included), so search the whole article too.

The maintainer therefore decided (2026-11-24) on one full-text search, limited
to the last four years, after the SPARQL query, and none for older cases. Measure
again before changing this.

Why four years (14 provisions, French search, measured 2026-11-24): judgments
naming the article in the operative part that SPARQL does not return, by window:
2 to 3 years 7, 3 to 4 years 3, 4 to 5 years 0; all ten lack article tags. Three
of them (Charter 47 twice, 108(3) TFEU) lie beyond the 50 listed hits. For the 11
narrower provisions the average is 14 / 22 / 30 / 36 hits for 2 / 3 / 4 / 5 years;
of the 80 hits in years 2-5 that SPARQL lacks, 8 are such judgments.

That search runs in French. Compared on 2026-11-24 (last two years): the same 3,
19 and 16 hits as in English for Articles 12(5) and 15 GDPR and 3 InfoSoc; 47
against 34 for Article 108(3) TFEU, all the extra ones but one `_NP`; 305 against
229 for Article 47 of the Charter. French misses `paragraphes 1 et 2` (C-579/24,
Article 3(1) InfoSoc) and a subparagraph inside a Treaty reference (`article 4,
paragraphe 3, premier alinéa, TUE`; 8 of 50 English hits missed, the cause seen
in 3 of the 4 checked). `OR` is no remedy:
the backend does not keep quoted phrases exact around it (`A` 62 hits, `A OR A`
389), so SKILL.md says to search alternatives separately.

If it breaks, look at the request the site itself sends and compare.

## Reviewing a new release

1. Compare the source with the last reviewed version (`git diff v3.0.0..` in
   a clone of the server's repository). If nothing under `src/` changed, go
   to step 5.
2. List the tools of the new version and compare their names and descriptions
   with "Which tool when" in SKILL.md, and check whether the server now sends
   `instructions`.
3. Rerun the calls for any open traps under "Traps" (and spot-check the
   fixed ones) and check the linked issues. Remove a trap from SKILL.md and
   from "Traps" once its fix is released; add new ones there, with evidence
   and the upstream issue.
4. If SKILL.md changed, bump the plugin. If kildesjekk's EU section (§9)
   relies on what changed, update it too.
5. Update "Last reviewed against" at the top.
6. If the server gains full-text search, consider dropping the script.
