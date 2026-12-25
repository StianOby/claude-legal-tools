---
name: efta-court
description: |
  Use whenever the user needs case law or procedural texts from the
  EFTA Court — the court that interprets the EEA Agreement for Norway, Iceland
  and Liechtenstein. Triggers: case numbers like E-1/94, E-08/26, names like
  "Holship", "Finanger", "Restamark", advisory opinions, ESA infringement
  actions v an EFTA State, actions against ESA; "find EFTA Court cases on Y",
  "which judgments cite E-9/97", "what did Norway argue in E-25/24" (written
  observations), "pending EFTA Court cases", "next hearings", "hva sa
  EFTA-domstolen om Z"; the Court's Rules of Procedure, Statute, Guidance for
  Counsel, or the Surveillance and Court Agreement (SCA). Full-text search of
  case documents; works with the EFTA Court MCP if installed. Use even when
  eftacourt.int isn't named, and prefer it over training-data recall: only
  eftacourt.int has current text. Do NOT use for: CJEU case law (eurlex);
  EEA status of EU acts, EEA JCDs (eea-lex);
  Norwegian Høyesterett (lovdata-pro); Norwegian statutes (lovdata-api); ECHR
  (hudoc).
---

# EFTA Court — case law and procedural texts

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/efta_court.py` (stdlib only), over the open JSON API
behind eftacourt.int. It loads every case and document record in about two
seconds and caches them for an hour, so filters see every case. Full-text
search runs on the Court's server and covers the text of nearly all published
judgments, hearing reports, requests and orders. **Not searched:** written
observations, and some 35 scanned documents (mostly requests and orders). So
no hit in those is no proof: `get` the document and read it.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/efta-court}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/efta-court/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

Run everything as `python3 {SKILL_DIR}/scripts/efta_court.py <command>` in
`Bash` (the cloud sandbox). If the API answers 403/405 from `Bash`, tell the
user "This source is blocked from Anthropic's cloud" rather than retrying.

## If the EFTA Court MCP is installed

An optional extra route; the CLI alone must and does answer everything.

**Detect it.** It counts as installed if the tool list has tools whose
names contain `EFTA_Court` (from a server named like "EFTA Court", at
`https://mcp.eftacourt-search.org/mcp`) and end in `semantic_search`,
`get_paragraphs` or `search_text`. Match on that pattern, not on a full
prefix: the server name may change. Tools listed only as deferred count
too: load them all in one `ToolSearch` call. If there are none, skip this
section silently and use the CLI as below. Don't tell the user the MCP is
missing unless they ask.

**Routing when it is installed:**

| Task | Use |
|---|---|
| What the Court held, conditions, interpretation (doctrine) | MCP: `semantic_search`, then `get_paragraphs` around the hits, then `search_text` with the Court's own key wording, as the MCP's instructions say |
| Which judgments cite case X, with paragraph | MCP `search_text` with the case number and the short name, any match (it searches numbered paragraphs only); cross-check with CLI `cited-by X --judgments` |
| Verbatim quote or paragraph check | MCP `get_paragraphs`, cited with its `cite_as` value |
| Case record, diary, who submitted observations and when, language of the case, document list | CLI `case` |
| Pending cases, hearings, deadlines | CLI `list --pending`, `calendar` (the MCP has no pending cases) |
| Written observations, report for the hearing, request, non-English versions | CLI `get` (the MCP has none of these) |
| Rules of Procedure, Statute, SCA, Guidance | CLI `texts` (the MCP has none of these) |
| Counts and lists (by referring court, infringement actions v a State, observer) | CLI `list` with filters, then cross-check with the MCP where the two could differ |

**Cross-check rule.** For any count or list of cases, check it against the
other tool and report differences in one line, with the likely reason:
orders vs judgments, miscited case numbers, or site data errors.

**MCP pitfalls:**

- `section_category` is unreliable: the Court's account of a party's
  submissions can be labelled `holdings` (E-25/24 para 35), and operative
  parts are `holdings` too. Never filter on `holdings` without reading the
  paragraph.
- No infringement type: ESA v State actions are typed DA. Identify them by
  the parties (ESA as applicant) or with CLI `--procedure INF`.
- Output size: always pass a small `limit` to `actor_profile` and
  `find_cases` (output can exceed 100k characters). `search_text` truncates
  paragraphs per case (compare `n_paragraphs` with `paragraphs_shown`): call
  it again for that one case to get all its paragraphs.
- `actor_profile` leaves out the parties to the main proceedings and gives
  no dates: use CLI `case` for observations.
- No referring-court filter: use CLI `list --court`. A text search for
  "Supreme Court of Norway" gives false positives.
- Case URLs: hyphenless slugs like `/cases/e-1226/` can open the wrong case
  (E-13/26 opened E-12/26). Give the user the CLI's `Case page:`
  (`/cases/c-wp-…`) instead.
- `find_cases` country filters mix in other cases (`country=Iceland` also
  gives actions by Icelandic companies against ESA, and removal orders).

## The Court's business

| Code | Type | Started by | Example |
|---|---|---|---|
| AO | Advisory opinion | a national court of NO/IS/LI | E-14/15 *Holship* |
| INF | Infringement action | ESA v an EFTA State | E-3/26 ESA v Norway |
| DA | Direct action | a party v ESA (annulment, failure to act) | E-4/26 Fitness Group Nordic v ESA |

Judgments and orders are in English, often with a version in the language of
the case. Requests for an advisory opinion come in the referring court's
language. The original is authoritative; the English version is a translation.

## Recipes

| User asks | Run |
|---|---|
| "Holship judgment" / "E-14/15" | `case E-14/15`, then `get E-14/15 --type judgment` |
| "Norwegian version of the request in E-8/26" | `get E-8/26 --type request --lang NO` |
| "What did Norway argue in E-25/24?" | `get E-25/24 --type observations --party Norway` |
| "Cases on collective action" | `search '"collective action"'` |
| "State aid judgments since 2020 from Iceland" | `search '"state aid"' --type judgment --since 2020 --country IS`; read the `[note]` too: it names matching actions against ESA, which have no State in the data |
| "Which judgments cite Restamark / E-1/94?" | `cited-by E-1/94 --judgments` (see "Citing judgments" below) |
| "Advisory opinions since 2022" | `list --procedure AO --since 2022` |
| "Pending cases" / "ESA v Norway cases" | `list --pending`, `list --procedure INF --country NO` |
| "Cases where Liechtenstein submitted observations" | `list --observer Liechtenstein`; nearly nothing before 2015, so add the MCP's `actor_profile` |
| "Referrals from Høyesterett" | `list --court Høyesterett` |
| "What subject areas?" | `subjects` (takes the same filters) |
| "Next hearings / judgment dates" | `calendar` (`--days 180`, `--past 30`) |
| "Rules of Procedure, Art. 97" | `texts get "rules of procedure"`, then grep the `.txt` |
| "What do the procedural texts say about remote hearings?" | `texts search "remote"`, then `texts search '"video conference"'` |

## Commands

- **`case <case>`** (alias `fetch`): parties, status, AO/INF/DA, country,
  referring court, language of the case, subject matter, keywords, dates,
  the full diary (lodging, observations received, deadlines, hearing), the
  case page, and a numbered document list. `--json` for machine use.
  **Language of the case:** the site's field says English for many older
  advisory opinions referred in Norwegian, Icelandic or German. The CLI
  takes the language from the case's non-English document versions when
  there are any, and says so. If it prints "unverified", read the
  "Language of the request" line at the top of the judgment before stating
  it. Recent cases referred in English (e.g. by Borgarting lagmannsrett)
  really are English. A component of joined cases shows the judgment date
  "on Joined Cases …". **Status `Withdrawn (site says Decided)`** means the
  case ended without a judgment (from the procedure or the diary); the
  date is then "Order ending the case", never a judgment. Pass on any note
  after a date: "from the judgment's first page" (the record had none),
  "date unverified: check the document", or a `[warn]` that the
  description names another referring court. `case` accepts any form of a case number (`E-14/15`, `e14-15`, `14/15`,
  `E-08/26`), or an exact ref for a side record (`"E-9/04 COSTS"`,
  `"E-2/12 INT"`).
- **`get <case> [--type T] [--lang L] [--doc N] [--party P]`**: downloads
  the PDF and writes a `.txt` next to it. With no `--type`/`--doc` it
  prints the document list. Types: `judgment` (advisory opinions too),
  `report` (Report for the Hearing), `request`, `notification`, `order`
  (both kinds; or `order-court`, `order-president`), `information-note`,
  `decision`, `observations`. `--lang` defaults to EN. If that language is
  missing, the CLI falls back to EN and says so on stderr: tell the user
  which language you quote. When two documents share a type and language,
  the CLI notes it; pick with `--doc N`.
- **Written observations** (`--type observations`): the observations of
  the parties, the EFTA States, ESA and the Commission, published for cases
  from about 2021 on. Pick one with `--party Norway` /
  `--party Commission` / `--doc N`. The diary in `case` shows who submitted
  observations from about 2015 on, even where the text is not published. For
  older cases, see the judgment's first pages or the MCP's `actor_profile`.
  Observations are in the submitter's language; the list shows `--` for
  their language because the site does not record it.
- **`search "<query>"`**: matches the case details (ref, parties,
  keywords, subject matter, referring court) and the full text of the
  case documents (server; not scans or written observations). It prints matching cases, newest first, with the
  document types hit and a snippet. Filters: everything `list` takes, plus
  `--type` (hits in that document type only) and `--lang EN|NO|IS|DE`;
  `--meta-only` skips the full text; `--oldest`, `--limit`, `--json`.
- **`cited-by <case>`**: later cases whose judgments, orders or decisions
  mention the case number. `--judgments` restricts it to judgments (use it
  for "which judgments cite …"); `--all` includes any document, e.g.
  hearing reports. Each comes with a snippet. It also tallies the *EFTA Court Report* references
  that the citing documents give for the cited case (see Citing). By
  default it then runs a **fallback** (server search only, no downloads):
  spaced forms of the number (`E- 1/94`, `E -1/94` …) and the case's short
  name as citations write it (`Restamark`, `Karlsson`, `"Fokus Bank"`;
  override with `--name`, skip with `--no-fallback`). Extra rows are marked
  `[found as 'E- 4/01']` or `[name match: verify]`; the count line adds "N
  more by name/spacing fallback". Hits where the name is only an agent's
  or party's on the cover page are dropped and named (E-4/21, E-10/14);
  `[possible cover-page hit]` means the snippet could not tell.
- **`list`**: every case, filtered, one line each under a header (case,
  lodged, judgment, status, procedure, State, parties, subject matter).
  Takes `--year`, `--since`/`--until` (year of the case number),
  `--country NO|IS|LI` (for ESA actions, the State sued),
  `--procedure AO|INF|DA`, `--pending`/`--decided`/`--status withdrawn`,
  `--subject`, `--court`, `--party`, `--language`, `--limit`, `--json`.
  `--observer Liechtenstein` matches the Government of Liechtenstein, not
  the University of Liechtenstein. Give a body by its name
  (`--observer "European Commission"`).
- **`calendar`**: hearings, judgment deliveries and deadlines for written
  observations, in the next 90 days (`--days`, `--past`; `--all` adds
  conferences and talks).
- **`texts list | get <N|title words> [--lang] | search "<query>"`**: the
  Court's procedural texts. These are the Statute, the Rules of Procedure
  (EN/DE/NO/IS, plus the previous Rules), Guidance for Counsel, Guidance on
  Requests for Advisory Opinions, the Court's decisions on procedural issues,
  the collected *EFTA Court Texts*, the e-EFTACourt user guide, and the
  Surveillance and Court Agreement (SCA) with Protocols 2–5 and 7. The SCA
  is the Court's web-page copy, not an official consolidation: say so when
  you quote it.
- **`update`** re-fetches the data now; **`status`** shows the cache.

Case law and procedural texts are kept apart: `search` never lists
procedural texts, and `texts search` never lists case documents. Each ends
with one line counting the other kind's hits, e.g. `(also 4 hit(s) in
procedural texts: texts search "…")`. Mention it only if it matters to the
user's question.

## How search works

The server's rules, which the local case-details match also follows:

- Whole words, and every word must match: `collect` does not find
  "collective", and `"trade union"` misses "trade unions". For topic
  searches use a prefix: `"trade union*"` or `union*`.
- `"a phrase"` matches the words in sequence, also across a line break in
  the PDF. `+`, `-` and `OR` are not operators. Run two searches instead.
- Diacritics count: `Høyesterett`, not `Hoyesterett`.
- Case numbers work as search terms (`"E-9/97"`), and the order of the parts
  matters.
- **The server returns at most 1000 documents.** The CLI warns when it hits
  the cap. Narrow the query then (a phrase, more words, `--lang EN`).
- The snippets are for orientation only. **Never quote from a snippet.**
  `get` the document and quote from its `.txt`.

The `.txt` keeps the PDF's lines as printed, hyphens at line ends included
("non-\nprofit"). A plain `grep` for a phrase misses one that is split
across lines. Grep for one distinctive word, or use
`grep -iPzo 'state\s+aid'`.

## Citing judgments (with or without the MCP)

`cited-by` searches for the case number, so on its own it misses judgments
that miscite it. Known misses: E-1/06 para 31 writes "E-1/04 Restamark";
E-6/12 writes "E- 4/01"; E-5/16 EN writes "E- 1/94"; E-2/02 writes
"E -9/97". The fallback (on by default) catches these; report its extra
hits with their marks, and say that `[name match: verify]` rows are
unverified until you have read the paragraph.

**Giving the citing paragraph without the MCP** means downloading each
judgment and grepping it. The bulk rule applies right here: for more than
about 20 judgments, **ask the user first** (see "Bulk downloads"). If they
don't agree, give the list with "paragraph not checked". A paragraph taken
from a search snippet must be labelled "from a search snippet, not
checked", never presented as verified.

## Doctrine with the CLI alone

One `search` gives the leading cases; don't stop there. Read the leading
judgments, follow the cases they cite to the second line of authority
(`get` those, or `cited-by` them), and search again with the Court's own
key phrases from the paragraphs you read. Cases agents have missed this
way: E-8/00 *LO* for collective action; the judicial-function requirement
and E-23/24 for "court or tribunal"; the Article 6 EEA / Article 3(2) SCA
framework for homogeneity.

## Bulk downloads: warn and ask first

A bulk download (documents for many cases, up to the whole corpus, to search
or analyse them offline) is fine when the user wants it, but never start one
on your own, not even when the server's search seems to miss something.
Before fetching more than about 20 documents for one question, **ask the
user**, and say:

- how many documents, and roughly how long (`--bulk` takes 2 s each);
- why, and what a narrower route would be (other words, a prefix,
  `--meta-only`/`list` filters, `get` for a few likely candidates);
- that fetching this much loads the Court's server and **could get the
  connection rate-limited, blocked or blacklisted** by eftacourt.int.

If the user agrees, fetch with `get … --bulk`. The documents stay in the
cache for offline analysis. In a cloud session the cache is lost when the
session ends; if the user has a connected folder, set
`EFTA_COURT_CACHE_DIR` to a folder there so the copy is not fetched again.
Documents the user asked for one by one, or the cases cited in a text under
kildesjekk, are not bulk.

The CLI enforces the question: after 60 downloads in an hour, `get` stops
with `STOPPED: …`. Do not work round it: ask as above, and rerun with
`--bulk` once the user agrees (or when they asked for exactly these
documents). Cached documents never count.

## Presenting a case

1. Give the **case number** and the **parties** (the case title).
2. Quote from the `.txt` only, never from memory or a snippet, and keep the
   paragraph numbers (*Holship*, para 90). Text from 1990s PDFs can split
   words at odd letter spacing ("statut ory", "intr a-EEA"): join such
   fragments when quoting, and check the PDF if a word is unclear. When
   quoting across a line break, join the lines. Keep a line-end hyphen
   where the word has one ("non-profit"), and drop it where it only splits
   the word ("recognition"). PDF text has no italics.
3. **Citing:** *Case E-14/15 Holship Norge AS v Norsk
   Transportarbeiderforbund, judgment of 19 April 2016, para X*; in
   Norwegian *Sak E-14/15 Holship, avsnitt X*. Legal citations carry no URL.
   The data has no *EFTA Court Report* volume or page. `cited-by` shows the
   references later documents give, and they sometimes disagree (e.g.
   `[1994-1995] EFTA Ct. Rep. 15` ×13 vs `… 17` ×3 for E-1/94). Add a
   Reports reference only if the user wants one. Give the majority form,
   say it comes from later citing documents, and mention any disagreement.
4. **Links:** when the user wants a link to a case or to any of its
   documents, give the **case page** (`Case page:` in the output,
   `https://eftacourt.int/cases/<id>`), where the user finds the documents
   themselves. For a procedural text, give its `Page:`. Never give the
   PDF's storage URL.
5. A **pending** case has no judgment yet. Say so, and say what the diary
   shows (observations, hearing date).
6. Match the user's language. If the user writes Norwegian and the judgment
   is English, quote the English and add your own translation.

## Pitfalls

- **Joined cases:** the judgment is on the joined record ("Joined Cases E-31/24
  and E-32/24"), not on the component cases. `case`/`get` with either
  component number include the joined record's documents, marked
  `[Joined Cases …]`.
- **Side records:** costs orders, interpretation and revision cases have their
  own refs (`E-9/04 COSTS`, `E-2/12 INT`, `E-6/94r`). `case` lists them as
  "Related record"; pass the full ref to open one.
- **Site data errors** the CLI cannot fix, only flag: wrong referring
  court (E-16/20 is really Oslo tingrett, E-17/20 Héraðsdómur Reykjavíkur,
  both listed as Borgarting lagmannsrett, so `list --court` and the country
  column are wrong for them; `case` warns and `list --court` marks the
  row); side-record dates (E-2/12 INT is lodged 11 Oct 2012 on the site,
  11 Oct 2013 in the order). Wrong judgment dates are corrected from the
  judgment's first page, and `case` says so. Where the CLI marks a date or court, check
  the document before stating it.
- **Before the Court:** ESA's letters of formal notice, reasoned opinions and
  decisions, and cases that ended with ESA, are in the `esa` skill, if installed.
- **Not case law?** The EEA status of an EU act, or Joint Committee Decisions
  → `eea-lex`.
- **Text not extracted** (no `pdftotext`/`pypdf`, or a scanned PDF): give the
  case page, say the text could not be read, and don't paraphrase from memory.
- **Cache:** `status` shows where it is (`$EFTA_COURT_CACHE_DIR`, else the
  user cache dir). The data refreshes itself hourly. If the API cannot be
  reached, the CLI uses the cached data and says how old it is: pass that on.
