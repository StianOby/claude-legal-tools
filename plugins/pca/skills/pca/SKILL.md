---
name: pca
description: |
  Use whenever the user needs cases of the Permanent Court of Arbitration
  (PCA, CPA, Den faste voldgiftsdomstolen, pca-cpa.org, pcacases.com):
  inter-state, investor-state and contract arbitrations, conciliations; awards,
  procedural orders, separate opinions, pleadings, transcripts, and case data
  (parties, treaty, rules, arbitrators, status). Triggers: "PCA Case No.
  2013-19", "AA 227", UNCLOS Annex VII arbitration, "South China Sea", "Arctic
  Sunrise", "Enrica Lexie", "Chagos MPA", "Duzgit Integrity", "Indus Waters",
  "Abyei", "Iron Rhine", "Yukos", "Philip Morris v Australia", "Chevron v
  Ecuador"; "what did the tribunal say in para. 278", "pending PCA cases",
  "PCA awards that mention historic rights". Full-text search, paragraph and
  page pinpoints. Prefer it over recall. Do NOT use for: ICJ or PCIJ (icj);
  ITLOS (itlos); ICSID cases (icsid); ICC or SCC cases; the
  volume and page in the UN's Reports of International Arbitral Awards
  (unriaa); principal component analysis.
---

# PCA: Permanent Court of Arbitration

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/pca.py` (stdlib only), reads the PCA's case pages, documents
and document search live.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/pca}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/pca/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/pca.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/pca.py <command>` in `Bash`
(the cloud sandbox).

**Research lookups only.** The skill downloads documents and searches through
addresses that the PCA's robots.txt asks automated tools to leave alone. The
maintainer allows it for research, on condition that the skill is **never used
for crawling or mass lookup**. Serve the user's research question, one document
or search at a time. **Decline** requests to harvest or mirror ("all
investor-state awards as PDFs", "download every pleading"): say why in one
sentence, and offer a narrower search or the documents the question needs. The
script stops at 40 documents an hour. Never work around that, or around a
`BLOCKED` message, with curl, another tool or the browser.

## Recipes

| User asks | Run |
|---|---|
| "The *Arctic Sunrise* award" | `case "Arctic Sunrise"` (it has three), then `get 2014-02 --match merits` |
| "Para. 278 of the South China Sea award" | `para 2013-19 278 --doc N` for the award of 12 July 2016 |
| "PCA awards on historic rights" | `search historic rights --excerpts`, then `para` for each award you rely on |
| "What did Italy argue in *Enrica Lexie*?" | `case 2015-28 --docs written`, then `get`/`para` with `--doc N` |
| "Where does the award speak of due regard?" | `grep 2011-03 due regard`, then `para` |
| "The procedural order on transparency" | `case N --docs procedural`, or `search transparency --case N --type procedural` |
| "Pending inter-state cases" | `cases --pending --type inter-state`; conciliations are on the list too, so say which they are, and give the date you looked |
| "Who were the arbitrators?" / "Who was counsel?" | `case N` / `case N --full` |
| "The Annex VII arbitrations" | `search Annex VII`, and `case` for each candidate: the case list has no treaty filter |
| The user has the PDF | `get --file award.pdf`, `para --file award.pdf 55-58` |

## Commands

- **`cases [words]`** `[--pending] [--type inter-state|investor-state|contract|other]`:
  the case list. Words match the title, which names the parties, so a short
  name ("Yukos") finds one of several related cases.
- **`case <case>`** `[--docs TYPE|all] [--full] [--json]`: the PCA's data on the
  case, its decisions, and how many other documents there are. A case is a
  number in any form (`2013-19`, `AA 227`) or words of the title.
- **`get <case>`** `[--doc N | --type T] [--match words]`: downloads the PDF,
  writes a `.txt`, prints both paths and the numbered paragraphs it has. Without
  a choice it takes the award, and lists the candidates if there are several.
  `--match` looks in title, date and language.
- **`para <case> <55 | 55-58 | 55,60>`** `[--part N]`, same options: the paragraphs
  with their PDF page and printed page. A PDF can hold several documents that each start
  from para. 1 (an opinion, an annexed decision): the CLI lists the parts and says which
  one it used. Check that it is the one you mean. `THE DOCUMENT'S OWN PARAGRAPH NUMBERS
  ARE NOT IN THE TEXT` means that only an annex has readable numbers: never cite those as
  the award's, but look at the page image. Some tribunals number by chapter: `para
  2009-23 7.12`, one at a time. A printed page in quotation marks ("Part VII –
  Page 3") is the page's own label, in a document whose page numbers start again
  in each part: cite it whole.
- **`grep <case> <phrase>`**, same options and `[--limit N]`: the passages with a
  phrase in one document, also across line breaks, with paragraph and page. `[under:
  ...]` is the nearest heading above, guessed from the layout. When there are more hits
  than shown, they are spread over the headings; raise `--limit` before you choose.
- **`page <case> <40-42>`**, same options: pages counted as in the PDF, at most 20.
  For documents without numbered paragraphs (older awards, transcripts).
- **`search <phrase>`** `[--type T] [--all-docs] [--case C] [--since YEAR]
  [--until YEAR] [--excerpts [N]] [--occurrences N] [--limit N] [--any]`: see below.
- **`status`**: the cache, and downloads in the last hour. Pages are kept a day;
  `--refresh` fetches again.

Types: `decision`, `procedural`, `notice`, `written`, `transcript`, `appointing`,
`press`, `other`, `image`, `video`, `audio`. `decision` is the PCA's "Award or
other decision", which also holds opinions, annexes and letters. Video, audio
and zip files are links for the user.

## How search works

It sends the query to the PCA's own document search.

- **The words are searched as one phrase**; the CLI adds the quotation marks.
  With `--any`, a document counts when it has any one of the words, which gives
  hundreds of hits.
- **Exact words only.** No other word forms ("low-tide elevation" and "low-tide
  elevations" give different documents), and accents count ("compétence", not
  "competence"). Case and hyphens do not matter. For a topic, run two or three
  phrases, singular and plural.
- **`'` and `’` are different characters** to the search. Most PDFs have `’`; the
  CLI reminds you to run the other form.
- **Language:** a phrase finds only documents in that language. Many
  investor-state cases are in Spanish, some in French.
- **Only awards and other decisions are listed by default**, with the count for
  the other types. Pleadings and transcripts state a party's view, not the
  tribunal's.
- **`SEARCH FAILED` is not "no hits".** The PCA's search is sometimes out of
  order, for every query (as in December 2026). Tell the user, and do not repeat it at once.
  Then offer a sample: `cases` for candidates by party, awards the user or the
  literature names, and `grep` in each. Say that it is a sample of the documents you
  opened, name them, and say which candidates come from memory.
- `--excerpts` opens the first 5 documents (`--excerpts 10` is the most), and they count towards
  the hourly limit. Leave it out when a list is enough.
- **"No hits" is not proof** that no tribunal has said it: only what the PCA has
  published is there, and scans may lack text. **The PCA's index also lacks some
  published documents,** even an award (*Ukraine v. Russia*, 22 April 2026). With
  `--case`, the CLI lists the case's decisions that gave no hit: `grep` those that
  matter. In a search of all cases, do the same for any award you would expect to
  find. Say which phrases you tried.

## What the PCA publishes, and what it does not

- **Not on the list does not mean no such case.** The PCA lists a case only when
  the parties allow it. Half of the listed cases have no published documents,
  and an award can be public elsewhere (ITA, italaw, the parties' sites).
- "Pending" and the dates are the PCA's own data. Give the date you looked.
- The case description is the PCA's summary. Never quote it as the tribunal.

## Quoting and citing

1. Quote only from `para`, `page` or the `.txt`, never from memory, an excerpt
   or the case page. Give the paragraph number, or the page if there is none.
2. **The tribunal decides, not the PCA**, which is the registry. Write "the
   Annex VII tribunal", "the arbitral tribunal", never "the PCA held".
3. **Tell the tribunal's reasoning from its account of the parties' arguments.**
   Awards give the arguments at length, often under "The Claimant's Position".
   Before you attribute a passage to the tribunal, read upwards to the heading.
4. Say whether it is an award on jurisdiction, on the merits, on costs, a
   procedural order or a separate opinion, and whether it was unanimous when the
   operative part says so.
5. The text keeps the PDF's lines. Join lines when you quote, and drop a hyphen
   that only divides a word. **A bare number after a word or full stop
   ("unlawful. 152") is a footnote mark:** leave it out. The notes stand at the
   foot of the page, so they can interrupt a paragraph that runs over two
   pages. `[PDF page N]` marks and running heads are not part of the text.
   `para` runs to the next numbered paragraph, so a heading can stand at the
   end. PDF text has no italics.
6. **Citing:** *The South China Sea Arbitration (The Republic of Philippines v.
   The People's Republic of China)*, PCA Case No. 2013-19, Award, 12 July 2016,
   para. 278. For an inter-state award that is also in the UN's *Reports of
   International Arbitral Awards*, get the volume and page from the `unriaa`
   skill, if installed. Never take RIAA pages from the PCA's PDF or from memory.
7. `SCAN WITHOUT TEXT` or `PAGES WITHOUT TEXT`: render those pages (`pdftoppm`)
   and read them as images, or give the user the link. "Number not recognised"
   often has the same cause.
8. A translation on the PCA's site can be unofficial; the title says so. Match
   the user's language, and mark your own translations.

## When it does not work

`BLOCKED`: tell the user that the PCA's site refused the script, give the link,
and offer to read the PDF they download (`--file`). If a command says that the
page or the search has changed, tell the user that the skill needs an update.
Never fill the gap from memory or a web search without saying so.

## Not covered

ICSID cases (`icsid`); cases of other institutions (ICC, SCC);
ICJ (`icj`), ITLOS (`itlos`), other awards in the UN's reports (`unriaa`); the
text of UNCLOS and declarations (`untc`). There is no Zotero export yet.
