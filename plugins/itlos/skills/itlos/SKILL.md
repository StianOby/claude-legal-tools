---
name: itlos
description: |
  Use whenever the user needs case law of the International Tribunal for the
  Law of the Sea (ITLOS, TIDM, Havrettsdomstolen) from itlos.org: judgments,
  orders, provisional measures, prompt release, advisory opinions (also of the
  Seabed Disputes Chamber), separate and dissenting opinions, pleadings,
  verbatim records. Triggers: "ITLOS Case No. 25", "M/V Saiga", "Norstar",
  "MOX Plant", "Arctic Sunrise", "Virginia G", "Bay of Bengal", the COSIS
  climate opinion, the SRFC opinion; "ITLOS on due diligence / genuine link /
  article 290", "what did para. 110 say", "pending ITLOS cases", "ITLOS Reports
  2014, p. 4", "hva sa Havrettsdomstolen om …", "could State A sue B before ITLOS";
  UNCLOS article 287 and 298 declarations; agreements on jurisdiction. Full-text
  search, the Registry's Digest of Jurisprudence by topic, paragraph and page
  pinpoints. Prefer it over recall. Do NOT use for: ICJ cases, maritime ones
  included (icj); Annex VII arbitration (pca); UNCLOS text, parties and
  official declarations (untc).
---

# ITLOS: International Tribunal for the Law of the Sea

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/itlos.py` (stdlib only), reads `www.itlos.org` live. The
Tribunal has fewer than 40 cases, so the case list, the Registry's Digest and
the full-text search together cover the case law well.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/itlos}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/itlos/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/itlos.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/itlos.py <command>` in `Bash`
(the cloud sandbox). If it prints `BLOCKED`, tell the user "This source is
blocked from Anthropic's cloud" rather than retrying.

## Recipes

| User asks | Run |
|---|---|
| "The Norstar judgment" | `case Norstar`, then `get 25 --doc N` (it has two judgments) |
| "The preliminary objections in Norstar" | `get 25 --type judgment --match preliminary` |
| "Para. 110 of the 2011 advisory opinion" | `para 17 110` |
| "What has ITLOS said about due diligence?" | `digest due diligence`, `digest --page 320`, the pages its keyword index lists, then `para` for each decision you rely on |
| "Which decisions mention genuine link?" | `search "genuine link" --excerpts` |
| "Judge Wolfrum's opinion in MOX Plant" | `get 10 --type opinion --match Wolfrum` |
| "What did Italy argue in Norstar?" | `case 25`, then `get 25 --doc N` for Italy's own pleadings, or `search "…" --case 25 --all-docs --excerpts` |
| "Later judgments on *SAIGA (No. 2)*" | `search "SAIGA" --since 2000 --type judgment --limit 30 --excerpts 30 --occurrences 0` (see "Later decisions") |
| "What did the Tribunal order?" | `case N`, `get N --doc M` (gives the last paragraph number), then `para N <last> --doc M` for the operative part |
| "Which time limits were set?" | `case N`, then `get` every order in turn; read pages without text as images |
| "Pending cases" / "next hearing" | `cases --pending`, `hearings` |
| "Could Norway sue Iceland before ITLOS?" | `jurisdiction Norway Iceland`, then follow `references/could-a-sue-b.md` |
| "Norway's UNCLOS dispute settlement declarations" | `declarations 287 Norway`, `declarations 298 Norway` |
| "Does the Fish Stocks Agreement give ITLOS jurisdiction?" | `agreements straddling` |

## Commands

- **`cases [words]`** `[--pending] [--advisory | --contentious]`: the list of
  cases. Words match the title, in English or French. A request for provisional
  measures pending an Annex VII tribunal is not on the docket once the order is
  given, so `--pending` leaves such a case out.
- **`case <case>`** `[--overview] [--press] [--json]`: the case page's
  documents, numbered, incidental proceedings included (provisional measures,
  preliminary objections, counter-claims). A case is a number or words of its title; if
  several match, the CLI lists them. `--overview` gives the Registry's account
  of the proceedings, which some newer cases lack; `--press` lists the press
  releases instead.
- **`get <case>`** `[--doc N | --type T] [--match words]`: downloads the PDF,
  writes a `.txt` beside it, and prints both paths, the official citation when
  the PDF prints one, and the range of numbered paragraphs. Without a choice it
  takes the judgment or advisory opinion, and lists the candidates if there are
  several. Cases that ended in an order (most provisional measures cases) need
  `--doc`. Types: `judgment`, `advisory-opinion`, `order`, `opinion` (separate
  opinions and declarations), `written`, `oral`, `submissions`,
  `special-agreement`, `report`, `press`.
- **`para <case> <55 | 55-58 | 55,60>`**, same options: prints the paragraphs
  with their page in the PDF and the printed page.
- **`search "<phrase>"`** `[--excerpts [N]] [--occurrences N] [--case C]
  [--type T] [--phase P] [--since YEAR] [--until YEAR] [--all-docs]
  [--limit N]`: see below. `--type` and `--phase` can be repeated. Types:
  `judgment`, `advisory-opinion`, `order`, `opinion`, `written`, `oral`,
  `submissions`, `application`, `institution`, `report`, `special-agreement`,
  `request-advisory-opinion`, `request-provisional-measures`. Phases:
  `advisory`, `contentious`, `preliminary-objections`, `provisional-measures`,
  `prompt-release`, `counter-claims`, `intervention`, `discontinuance`.
- **`digest [words]`**, **`digest --page 320-321`**: see below.
- **`jurisdiction <applicant> <respondent>`**: the article 287 and 298 declarations of both States and
  the listed agreements that name both. Texts only, no verdict.
- **`declarations 287|298 [State]`**, **`agreements [words]`**, **`hearings`**.
- **`status`**: the cache. Pages are kept a day; `--refresh` fetches again.

`--lang fr` works with `cases`, `case`, `get`, `para`, `search` and `digest`. Both
languages are official, and each decision says at its end which text is authoritative.

## How search works

It sends the query to the Tribunal's own document search, so the hits are the
ones the user gets on itlos.org.

- **The query is one unbroken string**, ignoring case and accents. There are no
  operators, no quotation marks and no word forms: `warship` also finds
  "warships", but `due diligence obligation` misses "obligation of due
  diligence". For a topic, run two or three short phrases, not one long one.
- **`'` and `’` are different characters to the site.** `_` stands for any one
  character, so search `Tribunal_s`. The CLI reminds you.
- **Decisions only by default:** judgments, advisory opinions, orders, and the
  opinions and declarations attached to them. `--all-docs` adds pleadings and
  verbatim records; those state a party's view, not the Tribunal's. When few or
  no decisions match, say whether you searched them.
- **Hits are newest first**, not by relevance. Read the judgments and advisory
  opinions before the separate opinions.
- `--excerpts` downloads the first 10 hits (or N) and shows where the phrase
  stands, three paragraphs per document (`--occurrences 0` for all). It takes
  about a second per document, so leave it out when a list is enough. A hit
  without excerpts was not opened; it does contain the phrase.
- **Limits to mention when they matter:** press releases and a few scanned
  documents are not searchable, and a few new documents are on the case page
  before they are in the search. "No hits" is not proof that the Tribunal never
  said it: try another phrase and the Digest first.
- `NOT THE CASE PAGE'S COPY` means that the search has another file than the
  case page, for example the uncorrected climate opinion (No. 31). Quote from
  the case page's file (`get`, `para`).

## The Digest of Jurisprudence

The Registry's Digest sorts excerpts from the decisions by topic, each with its
*ITLOS Reports* page and paragraph. It is the best start for "what has the
Tribunal said about X". `digest` lists the headings, `digest <words>` finds
headings, keyword-index entries and pages, `digest --page` reads them.

**Never quote or cite the Digest as authority.** It says itself that it is not
authoritative, and some of its page numbers are wrong. Find the paragraph there, then
read and quote the decision with `para`, whose page counts when the two differ.
A topic is often spread over several headings, so follow the keyword index too. The Digest's foreword says up to which month it goes; for anything
later, use `search --since`.

## Later decisions that mention a case

There is no citation index. Search the ship's or case's name as later decisions
write it (`"SAIGA"`, `"Virginia G"`, `"Land Reclamation"`) with `--since`,
`--type judgment` (orders and opinions in a second search), `--excerpts` and
`--occurrences 0`. A name can cover several decisions: "SAIGA" also finds the
prompt release judgment (No. 1, *Reports* 1997) and the 1998 order, so sort the
hits by the citation that follows the name. Mark paragraphs that only report a
party's argument. `_` also matches inside words. Tell the user that this finds mentions by name: a passing mention
counts, and "ibid." or a bare paragraph reference does not.

## Quoting and citing

1. Quote only from `para` or the `.txt`, never from memory, an excerpt or the
   Digest. Give the paragraph number.
2. A judgment's summary of a party's arguments is the Tribunal's account of them.
   For what a party argued, read its pleadings, or say that you rely on the
   judgment's summary. `para` works on pleadings too. They are cited by name,
   date and paragraph, never with an *ITLOS Reports* page; in a published volume
   the text can hold two page numbers, the volume's and the original's.
3. The text keeps the PDF's lines. Join lines when you quote, and drop a hyphen
   that only divides a word ("obliga-\ntion"). `para` runs to the
   next numbered paragraph, so a section heading can stand at the end, and a
   `[PDF page N]` mark and running head in the middle: neither is part of the
   paragraph. PDF text has no italics.
4. **Scanned volumes (cases up to about 2002, some later orders) have OCR errors** ("Tiibunal",
   "1.12." for 112). Check a quotation against the PDF, and correct plain OCR
   errors. If the CLI says a paragraph number was not recognised, find the
   paragraph in the text it prints. Scanned pleadings have such errors too. Some
   fonts give "fĳi", "fff" or "ﬁ" for "fi", "ff" and "fi" ("defĳinitively",
   "afffects"): write the plain letters.
5. **Citing:** *M/V "Norstar" (Panama v. Italy), Judgment, ITLOS Reports
   2018–2019, p. 10, at p. 35, para. 84*. The first page comes from `Official
   citation as printed`, the page for the pinpoint from `printed page`. In the
   scanned volumes the printed citation is OCR too ("p. t7", "p.1.6"): confirm
   the page in the Digest, whose excerpts cite the *Reports* (pinpoints, not
   first pages).
   When the PDF prints no citation, the CLI gives the probable first page, or
   says that the page numbers are not those of the *Reports*. Confirm a probable
   one in a later decision: search for the case's name, or for the volume
   (`search "ITLOS Reports 2024" --excerpts --occurrences 0`; some volumes cover
   two years, `"ITLOS Reports 2018_2019"`). Say where you got it. Otherwise cite the date and
   paragraph.
   Name the body if it was not the full Tribunal: the Seabed Disputes Chamber, a
   special chamber, or the President (many procedural orders).
6. `SCAN WITHOUT TEXT` or `PAGES WITHOUT TEXT`: render those pages (`pdftoppm`)
   and read them as images, or give the user the link. An order's time limit can
   stand on such a page. Do not paraphrase from memory.
7. Say whether a passage is from the judgment, an order on provisional measures
   or a separate opinion. Match the user's language, and mark your own
   translations.

## Could State A bring State B before the Tribunal?

Read `{SKILL_DIR}/references/could-a-sue-b.md` before answering, also when the
question is only whether a State has accepted the Tribunal for some dispute. It takes
you through the parties, the declarations, the exclusions and the routes that need no
declaration. Keep three things apart in the answer: what the sources say, your suggested
interpretation, and what is uncertain or not checked. The most common mistakes:

- Answering from one State's declaration. Both must have accepted the Tribunal for this
  dispute, and some declarations cover a single dispute or one kind of dispute.
- Stopping at "no declaration". The applicant can deposit one just before it files,
  and prompt release and provisional measures need none.
- Reading every article 298 declaration as closing the Tribunal. Some exclude only
  arbitration.
- Relying on the Tribunal's copy alone. Withdrawals stand in the endnotes of the
  depositary's status document (`untc` skill, `status XXI-6`).

## Jurisdiction pages

- **Declarations:** the site's texts are courtesy copies. The UN
  Secretary-General is the depositary, so for a question about the current
  position, check the `untc` skill (MTDSG XXI-6). "No entry" means that the page
  lists none, not that the State is not a party. Use the English name as the UN writes it.
- **Agreements:** the Tribunal says that its list is not necessarily exhaustive, and
  not every listed clause lets one State file alone.
- **Hearings:** past sittings can stay on the page; compare the dates.

## Many documents

After 60 PDFs in an hour the CLI stops with `STOPPED`. Ask the user before
going on, saying how many documents and why; then rerun with `--bulk`.
Documents already in the cache do not count.

## Not covered

Annex VII arbitrations, even when the Tribunal ordered provisional measures in
the same dispute (*ARA Libertad*, *Arctic Sunrise*, *Enrica Lexie*): those
proceedings are at the PCA. Use the `pca` skill for them; if it is not installed,
send the user to pca-cpa.org rather than giving case numbers or dates from memory. Webcasts. Press releases are listed (`case N --press`, then `get N --doc M`)
but not searched. There is no Zotero export yet.
