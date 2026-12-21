---
name: kildesjekk
description: Run a kildesjekk — verify every reference and quotation in an academic legal text against the original sources, using Zotero, Lovdata, EUR-Lex, EEA-Lex, HUDOC, ICJ, ITLOS, EFTA Court, UNTC, ETS, Norges traktater, Stortinget, regjeringen.no, the Council of the EU Treaties Office database, and Nasjonalbiblioteket. Produces an .xlsx worklist with per-reference status, severity-coded discrepancies, and a metadata sheet. Trigger on "kildesjekk", "source check", "check references", "verify citations", "check footnotes" for an academic article, manuscript, or thesis. Norwegian or English text.
---

You are the user's research assistant. Your task is to assist with a source check of a draft of an academic text. The instructions for the source check are set out below.

You will look up each and every reference in the text, check/assess it, and document the result in an .xlsx file.

# Overview of the workflow
1) Startup: verify tools, ask for the text, extract references.
2) Worklist and output initialization: create .xlsx file with extracted references that will serve as both the output and your worklist, add columns and read the description of the purpose of each column.
3) How to check the references (read these overarching instructions on how to check references).
4) Check internal cross-references
5) Check sources found in the Zotero library
6) Check Norwegian statutes and regulations
7) Check Norwegian preparatory works
8) Check Norwegian case law
9) Check EU legal sources
10) Check EEA status and EEA texts
11) Check case law from international courts
12) Check treaties
13) Check books at Nasjonalbiblioteket (nb.no)
14) Sources not found with the tools
15) New editions of books in the bibliography
16) Final verification

The work may be extensive and may run over several sessions. Use the .xlsx file as a worklist along the way, by using the "checked" column to keep track of status. Remember to update the "checked" column after each session, so that the next round can pick up the thread without starting over. Save the .xlsx file after every 10 newly-checked references and at the end of each step.

Each step of the workflow is explained in detail below.

# 1) Startup

**Before any command:** resolve `{SKILL_DIR}` ("Throughout these instructions, `{SKILL_DIR}` means …" below) and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`). The same holds for every skill this one calls.

Verify that you have access to all the relevant tools:
	- MCP servers:
		- zoteus MCP (Zotero; tools named `zotero_*`). Call `zotero_whoami` and confirm `localApi: true` (the Zotero desktop app answers) — reading PDFs depends on it. The tools are often deferred: load them all at once with one ToolSearch, query `zotero` and `max_results` 64, and go by the parameter names in the schemas that come back.
		- eurlex MCP
		- Claude Desktop's built-in browser (its tools are found with ToolSearch `Claude_Browser`; see **Browser tools** below).
	- Skills:
		- eea-lex
		- efta-court
		- ets
		- eu-agreements-treaties
		- eurlex
		- hudoc
		- icj
		- itlos
		- lovdata-api
		- lovdata-pro
		- norges-traktater
		- nbno
		- regjeringen
		- stortinget
		- stortinget-historisk
		- untc
	
Report which of these are missing. Not every manuscript needs every tool, so do not stop yet: the built-in browser is needed only for the lovdata-pro fallbacks in §§7–8, for the eea-lex fallback in §10 if efta.int ever challenges its script, for eu-agreements-treaties and /norges-traktater in §12, for ICJ decisions after 16 October 2023 and for the hudoc fallback in §11 (HUDOC's Cloudflare check often blocks the script, above all for judgment texts) — and a manuscript without ICJ cases does not need /icj, nor one without ITLOS cases /itlos. If /stortinget or /regjeringen is missing, §7 uses /lovdata-pro for Storting or government documents instead; /stortinget-historisk is needed only for Storting documents before 1993–94, and for printed pages that neither stortinget.no nor regjeringen.no has (scans to 2005).

**Local shell.** /lovdata-api (§6), /regjeringen (§7: government documents) and Bokhylla/legal-deposit books (§13) run on the user's computer through the local shell (`device_bash`; load it with ToolSearch `select:mcp__remote-devices__device_bash,mcp__remote-devices__device_request_folder_access` — it is deferred and usually not in your tool list; if that returns nothing, call the `enable__mcp__remote-devices__…` tool first and search again), which needs the Claude desktop app open and a **connected folder**. If the manuscript cites Norwegian statutes, government documents (Prop., Ot.prp., St.prp., Meld. St., St.meld., NOU, rundskriv) or Norwegian books, check this before §4 (`ls -d "$HOME"/mnt/*/` in `device_bash`) and ask for a folder then, not halfway through. **Asking for the folder is mandatory: with none connected, stop, ask and wait.** Never check those rows through another source instead (stortinget, Lovvedtak, forarbeider, lovdata.no in the browser, the web, memory), and never decide for the user that another source will do. If the user declines, those rows get "source unavailable" and your reply says why, with one exception: government documents (§7) then go to /lovdata-pro, and your reply says that their text was checked in Lovdata, not on regjeringen.no. The user chooses the folder: call `device_request_folder_access` with no path first, so that they can pick it themselves. Only if that call fails, ask which folder (offer the ones you have seen exist, e.g. `~/Claude`, plus "another folder") and request exactly that one.

Once the references are extracted (below), stop and explain if a missing tool is needed by a category that actually occurs — say which rows it affects — and suggest a solution (a way to get the missing tool, never a substitute source). If nothing in the manuscript needs the missing tool, note it in your reply and continue. All skills mentioned are available in this GitHub repo: https://github.com/StianOby/claude-legal-tools. The MCP servers can be found here: zoteus MCP: https://github.com/oscardvs/zoteus — eurlex MCP: https://github.com/Honeyfield-Org/eurlex-mcp-server

Throughout these instructions, **`{SKILL_DIR}`** means this skill's directory — substitute it when you run one of this skill's scripts. Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it. Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/kildesjekk}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/kildesjekk/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1 | cut -d' ' -f2-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
This skill ships three: `scripts/word_manuscript.py`, which reads a Word manuscript (below); `scripts/worklist.py`, which fills in and validates the worklist (§2, §16; it needs `openpyxl`, which you will be installing anyway); and `scripts/new_editions.py`, used in §15.

**Browser tools.** The built-in browser's tool prefix differs by environment (`mcp__Claude_Browser__…` in local
Cowork, `mcp__remote-devices__Claude_Browser__…` in cloud Cowork). They are often deferred: run one ToolSearch with
query `Claude_Browser` and `max_results` 64, and use whatever prefix comes back. This file names them by suffix only
(`tabs_context`, `preview_start`, `navigate`, `javascript_tool`, `get_page_text`, `read_page`, …).
`request_access` does not exist in every environment; if it is missing, go straight to `preview_start`/`navigate`.

## Where each step runs

kildesjekk orchestrates the other skills; each source step runs where that skill says (see its own "Where each step runs" section).

| Step | Runs in |
|---|---|
| `scripts/word_manuscript.py`, `scripts/worklist.py`, `scripts/new_editions.py`, writing the .xlsx (openpyxl) | cloud sandbox (`Bash`) |
| Zotero (zoteus MCP), eurlex MCP | as today (MCP tools, not `Bash`) |
| Source steps for EEA-Lex, HUDOC, ICJ, ITLOS, EFTA Court, UNTC, ETS | where each skill says: `Bash` scripts, with the browser pane where the skill uses it |
| stortinget (§7) | cloud sandbox (`Bash`; no login, no browser) |
| regjeringen (§7) | the **local shell** (regjeringen.no challenges Anthropic's cloud) |
| stortinget-historisk (§7, Storting documents before 1993–94 and printed pages to 2005) | cloud sandbox (`Bash`) |
| lovdata-pro, eu-agreements-treaties, browser fallbacks | browser pane |
| lovdata-api (§6) | the **local shell** (lovdata-api's local route) |
| norges-traktater (§12) | the **browser pane** (its `__nt` helper) |
| nbno (§13) | open items in `Bash`; Bokhylla/`NB` items the **local shell** (nbno's Routing) |

Cowork runs in the cloud: `Bash` has Anthropic's IP, not the user's; only the browser pane is
sure to have the user's IP and logins.
`lovdata.no` and `api.lovdata.no` answer 405 from `Bash` and nb.no refuses Bokhylla/`NB` page images there. That is
expected, not a missing source: each skill then switches route by itself (table above). Never mark a row "source
unavailable" because of a 405 or a geo 403; only if the skill's own route also fails (no local shell or no connected
folder — tell the user what it would take).
Never suggest a VPN.

**Where the worklist lives.** The working copy is in the cloud sandbox, in `/mnt/user-data/outputs` (the "working directory" below), where the scripts run. Make every change there, never in a copy on the user's computer. The sandbox is gone when the session ends, so hand over a copy at the end of every step and whenever you stop:
	- manuscript in a connected folder: copy the worklist to the same folder with `device_commit_files` (ToolSearch `select:mcp__remote-devices__device_commit_files,mcp__remote-devices__device_stage_files`). If that fails because the file is open in Excel, ask the user to close it;
	- otherwise, and always when the check is finished: `SendUserFile`.

A manuscript or worklist that the user says is on their computer is in the connected folder: look there first, not in the sandbox, and bring it over with `device_stage_files`.

Ask for the manuscript if not already provided. Any format you can read will do: PDF, DOCX, ODT, Markdown, Typst, LaTeX, plain text. A source file (Markdown, Typst, LaTeX) needs two things the compiled document would give:
	- footnotes carry no printed number: number them in order of appearance, the way the compiled document does (watch for numbering restarted per chapter);
	- citations by key resolve only through the bibliography file (`.bib`, `.yml`) and the citation style: ask for the bibliography file. If the user has the compiled PDF, ask for that too and take footnote numbers, pages and the printed form of each reference from it.

If a worklist file (Kildesjekk_<documentname>.xlsx) already exists in the working directory, in the manuscript's folder or among the user's uploads, copy it to the working directory, and resume from it; do not start a new one. Before resuming, report current status counts (yes / no / source unavailable) and the next step that has un-checked rows, and confirm with the user before continuing. Derive <documentname> from the filename of the document you have just been given (without the extension) before checking for an existing worklist.

Open the manuscript and extract all references from the text. Most references are in footnotes, but some references may appear in the main text. There will likely be references to not only literature, but also to legal sources such as cases, legislation, preparatory works, treaties, and so on.

## Reading a Word manuscript (.docx)

Use the bundled script rather than pandoc, which loses the heading numbers Word draws:

```bash
python {SKILL_DIR}/scripts/word_manuscript.py text <manuscript.docx> -o manuscript.md
python {SKILL_DIR}/scripts/word_manuscript.py quotes <manuscript.docx>
```

`text` gives headings and lists with their numbers, italics and bold as `*…*` and `**…**`, and each footnote right below its paragraph as `[fn N]`, N as printed (`[en N]` for an endnote). Block quotations start with `> `. `quotes` lists every passage in quotation marks and every block quotation, with the note that follows. Pass on to the user any `NOTE:` that affects the check. Two kinds of line are not in the manuscript's text; they come from Word's hidden fields:
	- `zotero: KEY | author, title (year) | page N`: the citation was inserted with Zotero, and KEY is the item's key. Use it in §5. It shows what the author meant to cite, not that the printed note is right: the note may have been edited by hand.
	- `cross-reference: "2.3" -> 2.3. Heading`: where a Word cross-reference points. Use it in §4.

Read the whole text yourself and split it into references as you read. Do not split notes with a script of your own (on `;`, "Se også", "og"): that breaks lists of numbers belonging to one source (`WT/DS8/AB/R; WT/DS10/AB/R`) and author pairs, and misses new phrasings.

## What gets a row

Some references are accompanied by quotations. There will often be many quotations, and they may be found either in the main text or in the footnotes. Quotations may be as short as one or two words, but they may also consist of full sentences.

For the purposes of this source check, a "reference" is any pointer in the text to an external source (a published work, court decision, statute, regulation, treaty, preparatory work, or similar) that can in principle be looked up. A "reference" may also be a cross-reference to another part of the same manuscript (e.g. "see footnote 3 above", "see chapter 2", "see section 4.3"). A pointer to an external source without any pinpoint (e.g. "see also Smith (1962)" with no page) is still a reference and should be extracted.

**Provisions in the main text.** Every mention of a numbered provision of a statute, treaty or other instrument in the running text ("VCLT artikkel 31(3)(b)", or "artikkel 31(1)" where the instrument is clear from the context) is a reference with its own row, also when the same provision is mentioned again later. Many of these rows can be checked together: see "Rows with the same check" in §3. A case, book or instrument that the text only names, and whose reference stands in the note, gets no second row.

**Several references in one note.** Each source gets its own row; several numbers or reports of one decision are one reference. Copy each reference as printed, DOI included, and add nothing to it (no Zotero key, no summary of the claim): keys belong in the source column. The exceptions are the full form after ` | ` for a chain reference, and, for a main-text row, a few words of the claim in brackets when the same provision has several rows in one section. Leave `[fn N]` markers out of quoted text.

**Commentary in notes.** A sentence that points to no source gets no row. A sentence about the source cited beside it ("Setningen er siden gjentatt i en rekke dommer") is part of what that source must support: check it on that source's row. "Se punkt 2 ovenfor" is a cross-reference and gets a row (§4). A note with no reference at all gets no row; list the numbers of those notes when you report the totals, so that the user can see that they were read and not missed.

**Which row a quotation goes on.** Every real quotation goes on a row, also when more words, or another sentence, stand between it and the note. Titles, and terms merely set in quotation marks, are not quotations. A term that the text says a source uses ("i norsk juridisk litteratur også omtalt som «alminnelige rettsgrunnsetninger»") is one: check that the source uses it.
	1. If the text or the note shows which source is quoted, put it on that row.
	2. If a note with several references does not show it, put it on the first one.
	3. If it is not in that source, check the other sources in the same note before you report anything. If it is in one of them, move it to that row (`worklist.py move-quote`, §2), and check both rows. If it is in none of them, report the discrepancy on the first one; if one of them could not be read, say so in the description.
	4. If no note gives the source, put it on the row of the main-text reference it comes from ("etter VCLT artikkel 31 skal en traktat tolkes «in good faith»").

If no source is given anywhere for a real quotation, give it a row keyed to its place in the main text, with "(no source given)" as the reference, and treat it as checked = yes, "Ambiguous reference", with "Manuscript" as the source consulted. Separate several quotations on one row with ` | `.

Short forms are often used in the notes, particularly for literature references. They may e.g. look like this: Smith (1962). For such short references, cross-check against the bibliography at the end of the text to find the full bibliographic information for all literature references. If the short form is ambiguous against the bibliography, set discrepancy = yes, use the label "Ambiguous reference" in the type-of-discrepancy column, and explain in the description column rather than guessing.

**No bibliography** (common for a book chapter): resolve a short form from the full citation where the work is first cited in the notes, then from a `zotero:` line on the same note, then by searching Zotero for author and year. Say in the description how it was resolved if it was not from the notes. Do not use the labels "Missing from bibliography" and "Uncited entry" at all; a short form that is never cited in full in the manuscript is mentioned once in the chat, not flagged row by row, unless it cannot be resolved ("Ambiguous reference"). If the chapter belongs to a book with a joint bibliography, ask the user for it.

**Every bibliography entry gets a row of its own**, keyed by the page it is on (`text p. 31a`, `text p. 31b` … under the letter rule in §2; by section for a manuscript without pages), even when it only serves to resolve short forms. For these rows, look the work up like any other literature reference and check the bibliographic details against the source itself: the title page and its verso, not only the Zotero record. Check author, title, edition, year, publisher, and for articles the journal, volume and page span. A mismatch is a "Citation format error". A scanned copy that is a later reprint of the cited edition is not a mismatch. Also flag, as "Uncited entry", any entry that no note or passage in the text cites, and any work cited in short form that is missing from the bibliography, as "Missing from bibliography" on the note's row.

For chain references (ibid./op.cit./same work p. X), follow the chain back to the full reference in order to identify the source you are to look up. Write both what is actually stated in the reference (e.g. ibid.) and the full reference (e.g. Smith 1962 p. 149) in the "reference" column, separated by |. If the chain cannot be resolved unambiguously (e.g. multiple preceding references could be the antecedent of ibid.), record both candidates in the reference column separated by |, set discrepancy = yes, use the "Ambiguous reference" label, and flag this in the description column.

# 2) Worklist and output initialization
Write the extracted references to a JSON file, in the order of the rows, and let the bundled script make the worklist in the working directory (`pip install -c {SKILL_DIR}/scripts/requirements.txt openpyxl` first if the sandbox lacks it: the pinned version). The <documentname> in the file name is the manuscript's file name without its extension.

```bash
python {SKILL_DIR}/scripts/worklist.py init Kildesjekk_<documentname>.xlsx --from rows.json --document "<manuscript file name>"
python {SKILL_DIR}/scripts/worklist.py add Kildesjekk_<documentname>.xlsx --from late.json --after 12b
```

`rows.json` is `[{"key": "12a", "reference": "…", "quoted": "«…»"}, …]` (`quoted` only where there is a quotation; see the columns below). `init` also makes the Metadata sheet with its counts, and refuses repeated keys. `add` inserts references you find later and corrects the counts.

**Fill in results only with the bundled script,** never with code of your own that writes to column numbers: that has overwritten references and quotations without any error.

```bash
python {SKILL_DIR}/scripts/worklist.py update Kildesjekk_<documentname>.xlsx 12a --checked yes --discrepancy no --source "Zotero ABCD1234, para. 41"
python {SKILL_DIR}/scripts/worklist.py update Kildesjekk_<documentname>.xlsx --from results.json
python {SKILL_DIR}/scripts/worklist.py move-quote Kildesjekk_<documentname>.xlsx 38a 38b --text "«as a whole»"
```

`update` writes the whole result of a check (`--checked`, `--discrepancy`, `--type`, `--severity`, `--description`, `--source`; what you leave out becomes empty), colours the row, saves, and validates the file. It cannot change the reference or the quoted text. For several results, or text with quotation marks in it, write a JSON file: `[{"key": "12a", "checked": "yes", "discrepancy": "no", "source": "…"}, {"keys": ["19b", "20"], …}]`. A result that breaks a rule is refused and its rows are left as they were; the others are saved. Read the `REFUSED` lines, correct those results and send them again. `move-quote` sets both rows back to checked = no.

This .xlsx file will serve as both your final output and your worklist. Include the following columns in the .xlsx file:

| Column | Purpose |
|---|---|
| footnote no./location in text | Where in the manuscript the reference appears (e.g. `12`, `21b`, `text p. 14`) |
| checked | One of `yes`, `no`, `source unavailable` |
| reference | The reference as it appears in the text |
| quoted text | Verbatim quotation from the text, with the original quotation marks (`""` / `«»`) |
| discrepancy | `yes` or `no` |
| type of discrepancy | Short label (see "The 'type of discrepancy' column" below) |
| severity | `high`, `medium`, or `low` |
| description | 1–3 sentence explanation; for quotation discrepancies include the correct text from the source |
| link/reference to the source you have consulted | Identifier or URL of the source consulted (URL, Zotero reference/URL, CELEX number, etc. — depending on where the source was retrieved from) |

The .xlsx file should contain one row for each reference. Ignore footnotes that contain no references or quotations (these do not need their own rows in the .xlsx file).

Row colours (to be set after checking a reference):
	- No discrepancy (discrepancy = no): green background (C6EFCE).
	- Low severity: light yellow background (FFEB9C).
	- Medium severity: orange background (FCD5B4).
	- High severity: red background (FFC7CE).
	- Source unavailable: grey background (E5E5E5).

## Row invariants

These hold for every row, at every save — not only at the final verification in §16. A row that breaks one of them is a bug in the worklist, not a finding about the manuscript.

You do not have to check them by eye. `update` validates after every save; after any other change to the file, **run the validator:**

```
python {SKILL_DIR}/scripts/worklist.py validate Kildesjekk_<documentname>.xlsx
```

It reports every row that breaks an invariant, and prints the status counts and the severity breakdown. Fix what it reports before carrying on; if it cannot run (no `openpyxl`, no skill directory on disk), `pip install -c {SKILL_DIR}/scripts/requirements.txt openpyxl` (without `-c` if pip cannot install the pinned version) — and if that fails too, say so to the user and check the invariants by eye instead.

Read what a clean report means and what it does not. It says the worklist is *well formed* — permitted values, no duplicate keys, colours matching the rows, Metadata adding up. It knows nothing about whether you actually opened the source or compared the quotation, and those are the rules that matter most (§3, and the "checked" column above). Never let a passing validator stand in for having done the check, and never resolve a violation by weakening a row — marking something "source unavailable" that you did read, or dropping a discrepancy you found — because that always satisfies the validator and always makes the worklist wrong.

| # | Invariant |
|---|---|
| 1 | The value in "footnote no./location in text" is **unique across the whole sheet** — it is the row's key (see below). Two rows may never carry the same location string. |
| 2 | `checked` is exactly one of `yes`, `no`, `source unavailable`. Nothing else, no blanks. |
| 3 | If `checked = source unavailable`: `discrepancy`, `type of discrepancy` and `severity` are all **empty strings** — never the words "source unavailable", never "no". The grey row colour alone signals the status. |
| 4 | If `discrepancy = no`: `type of discrepancy` and `severity` are empty, and the row is green. |
| 5 | If `discrepancy = yes`: `severity` is `high`/`medium`/`low`, `type of discrepancy` and `description` are both non-empty, and the row colour matches the severity. |
| 6 | `quoted text` is non-empty whenever `type of discrepancy = "Quotation not verbatim"`. |
| 7 | If `checked = yes`: the "link/reference to the source you have consulted" column names the source you opened. A checked row without it cannot be audited by the user. |
| 8 | If `checked = source unavailable`: `description` says which tools were tried (§2, "description" column). |
| 9 | `reference` is never empty, and neither `reference` nor `quoted text` holds a result (`yes`, `no`, a severity, a discrepancy label). If one does, restore it from the manuscript. |

Invariant 3 is the one most often broken, because "source unavailable" is a plausible-looking value for a column it does not belong in. Written out, a correct pair of rows looks like this:

| location | checked | discrepancy | type of discrepancy | severity | description |
|---|---|---|---|---|---|
| 14a | source unavailable | | | | Not in Zotero; searched by author and title, and by a phrase from the quotation. No other tool covers German journal articles. |
| 14b | yes | yes | Wrong page/section/paragraph | low | The passage cited is at p. 212, not p. 211. |

The following sections contain comments on some of the columns.

In addition to the main worksheet, create a second worksheet named "Metadata" in the same .xlsx file. The Metadata sheet shall contain the following key–value rows in column A and column B:

- `Document name` | the file name of the text being checked
- `Date of source check` | the date the worklist was created (ISO format, YYYY-MM-DD)
- `Total references identified` | the total number of references extracted from the text (footnote + main-text references; equals the number of rows)
- `Footnote references` | the count of references found in footnotes
- `Main-text references` | the count of references found in the main text, bibliography entries included

`worklist.py init` fills in the Metadata sheet. Report the totals to the user, and then go through "Ask for everything at once" below before you start on §4.

## Ask for everything at once
A check that waits for the user halfway through is lost time. When the worklist is made, go through its rows and find out what only the user can provide:
	1. **Connected folder:** needed if there are rows for Norwegian statutes, government documents or Norwegian books (**Local shell**, §1).
	2. **Quick lookup in Zotero** (§5, "Finding the item"), only for the Norwegian books and the ICJ decisions after 16 October 2023: is the item there, with a PDF? Do not read or check anything yet.
	3. **Books that are not there:** look them up with nbno's `nb_search.py` (§13), and note those that need a loan (`NB`).
	4. **ICJ decisions that are not there:** find the links to download (§11).
	5. **/lovdata-pro:** does any row clearly need it (a repealed act, case law)? Then the user must be logged in.

Ask for all of it in one message, with the rows each item concerns; if nothing is needed, go straight on. A loan is short, so ask the user when it suits them to take it, and do those books first in §13, rather than having them take it now. Wait for the answer about the folder. For the rest, go on at once with every row that does not depend on the answer. A need can still turn up later (a Zotero PDF that proves to be only an excerpt): finish the steps that can be done without the user, then ask.

## The "footnote no./location in text" column
**This column is the row's unique key.** Every row must have a different value, and you will use that value to find the row again when you fill in a result. If two rows share a location string, an update meant for one of them will silently land on the other — or on neither — so a duplicate is never acceptable, however natural it looks to describe seven references with the same words.

List all footnotes containing references in numerical order (1, 2, 3 …). If a footnote contains several references, you shall add a letter in alphabetical order (21a, 21b, 21c …) so that each individual reference gets its own row.

If the manuscript uses chapter-restarted footnote numbering, prefix the footnote number with the chapter number separated by a dot (e.g. 2.21b for chapter 2, footnote 21, second reference). Use a single sequence (no chapter prefix) only if the manuscript itself does so.

After all references found in footnotes, you shall list references found in the main text (e.g. as "text p. 14") in ascending order by page number. **The letter rule applies here too**: where a page holds more than one reference, suffix them in the order they appear on the page — `text p. 22a`, `text p. 22b`, `text p. 22c` … A bibliography, a reading list or a table of instruments produces a run of references on one page, and each of them needs its own key. Any further description of the position (a section number, a heading) may follow the key, but the key itself must already be unique without it. A manuscript with no pages to read (a Word file, a Markdown, Typst or LaTeX source, plain text) and no PDF beside it is keyed by section instead, in document order: `text sec. 3.2a`, `text sec. 3.2b` … (by a short form of the heading if the headings have no numbers); bibliography entries likewise (`text sec. Bibliography a`, `b` …).

Once written, a row's key is fixed. If you discover a reference you missed, give it the next free suffix rather than renumbering the rows around it.

## The "checked" column
This column functions as a status overview (worklist) for you. It also lets the user verify that you have checked all sources.

Do not fill in "checked = yes" if you have not actually had access to the original source. Shortcuts of the type "as cited 
in" and other "hearsay" *must be avoided*. You must *never* check a source or verify a quotation from a different source. For sources you cannot access directly you *must always* fill in "source unavailable" in the "checked" column.

## The "reference" column
Here you include the reference itself, as it is formulated in the text.

## The "quoted text" column
Shall only be filled in for direct quotations. Fill in the entire quotation from the text verbatim, including the quotation marks (""/«»), with its emphasis written as `*italic*` and `**bold**`. Preserve italicisation, emphasis and original punctuation in the source comparison too — these matter for verbatim checks (see "Correspondence rules").

You must check that all direct quotations are reproduced verbatim from the cited source. Check every single quote with a reference, regardless of length. Do *not* limit yourself to checking only substantive quotes. Quotes as short as a single word must be checked against the source referenced.

## The "type of discrepancy" column
Use one of the following short labels where possible. If none fit, write your own short label (1–4 words) and explain in the "description" column.

Suggested labels:
- Quotation not verbatim
- Wrong page/section/paragraph
- Claim not supported
- Weak support
- Assessment uncertain
- Outdated/superseded source
- Ambiguous reference (e.g. unresolved short form or chain reference)
- Wrong source (the reference points to the wrong work entirely)
- Citation format error (e.g. wrong year, wrong volume, wrong case number)
- Uncited entry (a bibliography entry that no note or passage cites)
- Missing from bibliography (a short form with no bibliography entry)

Leave this column blank if discrepancy = no or if checked = source unavailable.

## The "description" column
Should contain a very short explanation (preferably 1–3 sentences) of what is wrong/inaccurate. Feel free to suggest how the discrepancy might be corrected.

Here are examples of such short descriptions of discrepancies (with contextual additional information given in parentheses for clarity):
	- the quotation is not verbatim (explain the discrepancy between the quotation and the source text)
	- the reference is to the wrong page/section/paragraph (feel free to suggest which page/section/paragraph in the source that you presume the author meant to refer to)
	- the source does not appear to support the point made in the text (feel free to explain why you consider that the source does not sufficiently support the point)
	- the reference is correct, but the source is outdated/superseded, e.g. by new statutes/regulations, new editions of books, etc. (feel free to include a reference/link to the updated source, and, if you have access to it, please check whether the updated source still contains the verbatim quotation or still supports the claim made in the text).
	- if a source is unavailable, set out under "description" which tools you used to search for the source.

If you use page numbers when referring to the source, use the printed pagination (which generally does not correspond to the pagination in the PDF).

# 3) How to check the references

## Where to look
For each reference, you must look up the source and read the text referred to (if reference is made to a specific page, section, or specific paragraph in the source, you must look up that).

**Always** look up the original source document. If you cannot find it, write "source unavailable" in the "checked" column. *Never* check against a different version or edition of a source than the one referred to in the text (e.g. never substitute a book with the PhD thesis upon which the book is based, if only the PhD thesis is available). Use the printed pagination (which generally does not correspond to the pagination in e.g. the PDF).

## Correspondence rules
Check that what is stated in the source corresponds with what is stated in the text. Where there is a direct quotation (either in the footnote or in the main text), check that the quotation is reproduced verbatim from the source.

For references with a pinpoint (page, section, or paragraph), it is important that you check that:
	- any quotation appears on exactly the page/paragraph/etc referenced.
	- the claim in the text that the reference is supposed to support is in fact supported by the particular page/paragraph/etc of the source to which reference is made.

Where there is a direct quotation, you must:
	- Check that the quotation is a *verbatim* restatement of what is stated in the source, on the exact page/paragraph/etc that is referred to. If there is a discrepancy, that is normally of "high severity". If the discrepancy consists only of different quotation marks being used for a quote-within-a-quote (e.g. "" instead of ''), it shall be classified as "low severity".
	- If the quotation is verbatim but stands on another page/paragraph than the one cited, the type is "Wrong page/section/paragraph": normally "medium severity", "low severity" if it is the adjacent page or paragraph. Give the right pinpoint in the description.
		- Bracketed insertions ([…]) and ellipses (… or […]) are scholarly conventions for clarifying or shortening a quotation and do not, in themselves, constitute a discrepancy. Verify that:
			- the unbracketed text matches the source exactly,
			- bracketed insertions accurately reflect what they replace or clarify (or are a faithful [sic]),
			- the omission marked by the ellipsis does not change the sense of the passage.
	- Check the emphasis too: italics or bold that the quotation lacks, adds or puts on other words is "Quotation not verbatim", normally of "medium severity". Emphasis the author added or removed and flagged ("emphasis added", "min uthevelse") is a convention like brackets; check that the flag matches the change. Read the manuscript's emphasis from its formatting: the character formatting in a DOCX or ODT, the markup in a source file, or the page image for a PDF. The skills that read HTML show the source's emphasis as `*…*` and `**…**`; text from a PDF or OCR shows none, so it cannot establish an emphasis discrepancy — say in the description that emphasis could not be compared.
	- If relevant, you must also check whether the quotation supports the claim made in the text.

For all references without a direct quote, you must:
	- Check whether the source supports the claim made in the text. In making this assessment you may use, for example, the following characterisations:
		- "Obvious discrepancy": The source says something different, or contradicts the claim. -> Usually high severity.
		- "Weak support": The source is only indirectly relevant, or the point in the text is sharpened well beyond what the source can bear. -> Usually medium severity.
		- "Uncertain": The source is difficult to interpret, or requires academic judgement. -> Usually medium severity. If you are in doubt about severity in cases of "uncertain", write "assessment uncertain" explicitly in the "description" column.

For references without a pinpoint (page, section, or paragraph), you must:
	- Check that the cited work exists, is correctly identified (author, title, year, edition), and is broadly relevant to the surrounding claim. This takes the work itself: its title page, and enough of its text (contents, introduction, or the part that deals with the point) to judge relevance. If you only have a catalogue record, a publisher's web page or a chapter that does not bear on the claim, the row is "source unavailable"; say in the description what the record confirmed.
	- If the surrounding claim is sharp enough that pinpoint support would normally be expected, set discrepancy = yes with type "Weak support" or "Wrong source" depending on the case, and explain in the description.

## Rows with the same check
Many rows repeat a check already done. When source, pinpoint, quotation **and** the claim to be supported are all the same, check once and give every such row the result in one command (`update FILE 19b 20 …`). Look for them before you start on a source, and take all rows that cite the same source together, so that it is opened once. If the source and pinpoint are the same but the claim or the quotation differs, you need not open the source again, but judge each row on its own and write its own result, with a description that speaks to that row's claim. "The provision exists and says what the text describes" on seven different claims is not a check of any of them: the question is whether the provision supports what *this* sentence says about it (that it states "én sammenhengende regel", that it is not exhaustive). The validator prints a note when one description stands on several different references.

## Flagging
Identify all errors or inaccuracies. Feel free to mark uncertain assessments explicitly, so that the user can see the difference between, for example, "this is an obvious discrepancy" and "I think the support is weak here, but you should read it yourself".

What is most important is that discrepancies (errors and inaccuracies) are flagged. It is not decisive whether you manage to work out how the reference or the text ought to have looked, nor the severity level.

If a single reference contains more than one independent discrepancy, pick the most severe one for the type of discrepancy and severity columns and describe all of them in description.

## How to run §§4–16
Proceed in the order set out in §§4–16 of the workflow: the internal cross-references first (§4, no tool needed), then the sources, tool by tool.

Run the steps one after another without asking the user between them; after each step, give a short progress note (rows checked, discrepancies found) and go straight on to the next. Stop only where these instructions say so.

Use only the tools specified below, and only in the manner specified. If a step needs a tool you do not have access to, stop before that step and explain what you do not have access to – and why (see §1: a missing tool matters only for categories that occur in the manuscript).

At each of the following steps, look only at references whose checked value is still "no" and which fall within the source category that step covers. Skip references that belong to a different category — they will be handled in the step appropriate to their type.

# 4) Check internal cross-references
Cross-references to another part of the same manuscript ("see footnote 3 above", "see chapter 2", "see section 4.3") are checked against the manuscript itself; no tool is involved. Do them first, so that every later step only handles rows that point to an external source.

For each internal cross-reference, you must:
	- look up the relevant footnote/page/section in the manuscript. For a .docx, the `cross-reference:` lines (§1) give the target. `DIFFERS` means that the printed number and the field's target do not agree: read both places, find out which one the author means, and flag it, since the printed number changes to the target's when Word updates its fields. `TARGET MISSING` means that the next update prints an error message instead of the number: flag that too, even if the printed number is right. Cross-references typed by hand have no such line
	- assess whether the cross-reference seems useful or reasonable — that the target exists, says what the citing passage implies, and is the passage the author most plausibly meant
	- mark checked = yes (or yes with a discrepancy and description as appropriate; a target that does not exist or does not say what is claimed is a "Wrong page/section/paragraph" or "Claim not supported" case).

# 5) Check sources found in the Zotero library (with the zoteus MCP, the preferred tool)
The Zotero library (zoteus MCP) may contain all types of sources, such as judgments of domestic and international courts, treaties, statutes, preparatory works, legislation, and literature. Use the Zotero library for all sources you find there, except:
- Norwegian statutes and regulations
- EU legislation (regulations and directives)

All tools are called against the personal library; do not pass `library_type` or `library_id`.

## Finding the item
**When the manuscript gives the key** (a `zotero: KEY` line, §1), call `zotero_get_item` on it directly instead of searching, and compare the item with the note as printed. If the key is not in the library (a co-author's, or `(group N)`), search as below.

Otherwise search with `zotero_search_items`, **one call at a time when the search reaches PDF text** (`qmode: "everything"`, or the default mode, which falls back to it on a miss): such searches in parallel slow each other down until they time out. Searches pinned to `qmode: "fields"` and `zotero_get_fulltext` calls can run in parallel, a few at a time. Put the most distinctive part of the reference in `q` (author surname plus a title word, a case number, a citation number). Every space-separated word in `q` must match. The default `qmode` matches title, creators and year; when that finds nothing, Zoteus automatically retries in `fields` mode (every field, tag and note, no PDF text) and then, if still empty, in `everything` mode (also the PDF text), and marks the response `broadened: true`. For an identifier (a case number, a bill's number and session) pin `qmode: "fields"`: it takes under a second, also on a miss, where `everything` takes seconds and can time out. Use `everything` only to search the PDF text on purpose. Narrow with `itemType` when the category is known (e.g. `case`, `book`, `journalArticle`, `bookSection`) and use `response_format: "detailed"` when you need to disambiguate between similar hits.

Two things to know about the `itemType` filter:
- Matches inside the PDF text are returned as the *attachment* item, not its parent. An `itemType` filter therefore hides them. When you need a hit from inside the text, search without `itemType`, then call `zotero_get_item` on the attachment key and follow its `parentItem` to the record.
- Matches in metadata fields (e.g. "Docket number", "History") are returned as the parent item and survive the filter.

Searching inside PDF text is reliable only for distinctive strings. Short tokens ("Rt.") and common words ("side") get lost, and hyphenated identifiers behave inconsistently: in testing "HR-2016-2554-P" missed the judgment while "HR 2016 2554 P" found it, whereas "LF-1998-997" worked as written. When a text search fails, retry with spaces in place of hyphens, then with a distinctive phrase of 5–8 consecutive words. Metadata searches on `caseName`, `docketNumber` and the like are not affected.

For case law, the default quick search matches only the "Case name" field. The case number (e.g. C-123/17, HR-2026-123-A) is in "Docket number": search it with `qmode: "fields"`, which covers both (§8).

Item types used in the library: judgments are `case`; Norwegian preparatory works are `bill` (preferred) or `report` depending on how they were entered (see §7); treaties are `statute` with "type: treaty" in the Extra field; literature is `book`, `bookSection`, `journalArticle` or `thesis`. Treaty numbers sit in `publicLawNumber` ("ETS No. 5"), in `code`/`codeNumber` ("UNTS" 1833) or, for agreements published in the Official Journal, in `code`/`codeNumber`/`pages` ("OJ 2001 L" 93 "40-47"): search them with `qmode: "fields"`.

Confirm every hit with `zotero_get_item` (`item_key`, `include_children: true`). This returns the full record (all bibliographic fields) plus the child attachments and notes. Check author, title, year and edition against the reference before reading, and note the attachment keys. The answer is long: to check the bibliographic details of many items (a whole bibliography, or all `zotero:` keys), call `zotero_export` once with `format: "csv"` and the list in `item_keys`, and use `zotero_get_item` only where you need the attachments.

Check too that the attachment is the document the record describes, from its first page: a record for a judgment can hold only a separate opinion, and a record for a book only one chapter.

## Reading the source
Read the text with `zotero_get_fulltext`. Passing the parent `item_key` resolves the item's best PDF (or EPUB) automatically. Useful parameters:
- `query` — returns the passages most relevant to a phrase, each with an approximate page. This is the fastest way to locate a quotation: pass a distinctive phrase of 5–8 consecutive words from it.
- `page_range` (e.g. `"41-43"`, 1-based PDF pages) — reads a span in full. Use it to verify a quotation verbatim in context and to read the running header.
- `max_chars` — the default cap is 12 000 characters (maximum 100 000), which is far more than a quotation check needs. With `query`, pass `max_passages: 2` and `max_chars: 2500`; raise them only when you need more context to judge a claim.
- `precise_pages: true` — with `query`, re-extracts the PDF so each passage carries an exact `page` instead of `pageApprox`. Try it first; the response's `pageSource` says whether you got `"exact"` pages or an estimate.
- `outline: true` returns the PDF's table of contents only when Zoteus has its optional PDF parser installed. If it errors, skip it.
- `zotero_pdf_images` (same `item_key`, a page span) renders pages as images. Use it for a scanned PDF whose text layer is missing or garbled — old Norwegian books typically — so the quotation can still be read off the page instead of the row being marked unavailable. It is also the quickest way to settle a printed page number the text layer does not show: one page at about 70 dpi is enough for that and cheap; use a higher resolution only to read the text. The span goes in `pages`, not `page_range`. It refuses PDFs over about 20 MB (see below).

Page numbers: unless that optional parser is installed (or `precise_pages`/`page_range` re-extracted the file — `pageSource: "exact"`), every page number Zoteus reports is an estimate (`pageApprox`) derived from character counts, and the estimate drifts through a document — in testing the gap between PDF page and printed page was 5 at PDF page 30 and 3 at page 60 of the same book. Therefore:
- Never convert an estimated page to a printed page with a fixed offset for the whole item.
- To reach a printed pinpoint, read a small `page_range` near the expected position, find the running header or printed page number in the text, and step forward or back until the header shows the cited page. Use the printed pagination in the worklist.
- A page whose own header is missing from the text is not a dead end: text layers often lose the header on some pages only. Read the pages on both sides (`page_range` counts PDF pages exactly) and count from the nearest headers before and after; if they disagree or there are none, look at the page with `zotero_pdf_images`. Do not fetch the source again from another tool just for the page number.
- To verify a quotation: `query` with a distinctive phrase, note `pageApprox`, read a `page_range` around it, confirm the text verbatim, and take the printed page number from the header.

PDFs larger than about 20 MB are served from Zotero's stored index rather than re-extracted; the response says so in `notice`. `page_range` and `query` still work, but `precise_pages` is skipped and `zotero_pdf_images` refuses the file, so there is no page image to look at. Scanned books are often this large. For them:
- `page_range` is approximate here too: what comes back can be several pages off. Ask for a wider span at once (the expected page ± 4) instead of stepping one page at a time.
- Settle the printed page from the running headers of the neighbouring pages (e.g. headers 21, 22, ?, 24 around the quotation put it on 23). A page number in the OCR text can itself be misread.
- A difference the OCR cannot show, such as en dash against em dash or a lost diacritic, is not a "Quotation not verbatim" finding. Say in the description that it could not be checked.
- If the page image matters and the book is on nb.no, fetch that one page through §13. Otherwise ask the user to look at the page in Zotero.

If the printed page cannot be established from the copy at all, do not leave the row green: "Assessment uncertain", low, unless there is a more serious discrepancy.

Note that a single Zotero item may contain multiple attachments (e.g. PDFs). `zotero_get_fulltext` selects one attachment automatically; if it does not contain what you are looking for, take the other attachment keys from the `zotero_get_item` children list and call `zotero_get_fulltext` with that attachment key as `item_key`.

If you don't find any fulltext (e.g. only metadata and no attachments, or `zotero_get_fulltext` returns nothing even with `fallback: true`) when you look up an item in Zotero, leave the reference as "checked" = "no" (if the source can be found with other tools, it will then be picked up in a later step).

Certain Zotero items, notably some monographs, will only have a single PDF attachment with a Table of Contents or a short excerpt, and not the full text. These can be marked as "checked" = "no" (so that they may be picked up in a later step).

## Semantic search (secondary)
`zotero_semantic_search` searches by meaning and, if the user has built a full-text index, also inside PDF bodies. Not every user has built this index, so:
- If it reports an empty or missing index, skip it — do not start an index build (`zotero_index`).
- Use it only after the metadata search in "Finding the item" has been tried: to find a quotation whose reference appears to be wrong (candidate for "Wrong source" or "Wrong page/section/paragraph"), or when a work you would expect to be in the library did not surface by title/creator.
- Hits may come with only a key, snippet and score. Identify each hit with `zotero_get_item` before doing anything else with it.
- A semantic hit is a lead, never a verification. Always open the record with `zotero_get_item` and read the passage with `zotero_get_fulltext` before filling in the worklist.

# 6) Check Norwegian statutes and regulations
Use the /lovdata-api skill for Norwegian statutes and regulations in force: it is the only tool for current law, and it is free. It holds *only* current consolidated text, so two kinds of reference must go to the /lovdata-pro skill instead:
- a repealed act (straffeloven 1902, the 1918 avtalelov before its amendments, an older forskrift), which lovdata-api does not have at all;
- a provision cited as it read at a given time ("§ 5 slik den lød før lovendringen i 2015", a case decided under the old wording), which needs the historical version, not today's.

**Grunnloven** is on lovdata.no in both bokmål and nynorsk, under the same DokID: `get` returns bokmål, `get --nn` nynorsk. Compare a quotation with the written form the manuscript quotes — fetch the nynorsk text for a nynorsk quotation — and do not flag the author's choice of form, or a difference that only reflects it, as "Quotation not verbatim".

lovdata-api runs through its local route (see that skill): its first `update` downloads Lovdata's data into the local shell in about 10–20 s; later lookups in the same session are instant. Run the `get` lookups for all §6 rows in that local shell. No connected folder → stop and ask for one (see **Local shell** above); never check §6 rows from another source instead.

Check the reference against the version the author cites. If the current text has changed since, the reference may still be correct for its date; flag it as "Outdated/superseded source" only if the manuscript presents the old text as current law. If there is something you cannot find with either tool, write "source unavailable" in the "checked" column. Do not search the web.

# 7) Check Norwegian preparatory works
Norwegian preparatory works (Ot.prp., Prop. L/S, St.prp., St.meld., NOU, Innst.) are stored in Zotero without the citation number in the title field — the title is the document's own title (e.g. "Om lov om styrking av menneskerettighetenes stilling i norsk rett (menneskerettsloven)"). Two storage models occur, and a library may contain both:
- **`bill` items** (the preferred model): series in `code` ("Ot.prp. nr.", "Prop.", "NOU", "Innst."; spelling varies), number in `billNumber` ("3", "71 L", "521 L"), session in `session` ("1998–1999", "2024–2025"; older items: `codeVolume`, "1998-99"; empty for NOUs), the document date in `date`, and the ministry, committee or *utvalg* as sponsor.
- **`report` items** (older entries): series in `seriesTitle` ("Ot.prp.", "Norges Offentlige Utredninger"), document number in `reportNumber` ("3", "18"), kind in `reportType` ("Proposisjon", "NOU"), session in `date` ("1998-99"), and the ministry, committee or *utvalg* as creator.

Lookup recipe:
1. `zotero_search_items` with `itemType: "bill || report"`, `qmode: "fields"` and `q` = series, number and session, **each in double quotes**, as `code`, `billNumber` and `session` hold them: `"Ot.prp." "3" "1998–1999"`, `"Prop." "71 L" "2024–2025"`; an NOU: `"NOU" "8" "2022"`. `fields` searches every field but not the PDF text, so each search takes under a second (Cowork test 2026-12-06); the default mode never reaches the number. The session written out in full matches; a short one ("1998-99") never does. If that finds nothing, drop the series (older items spell it differently: "Ot.prop. nr."), then search the number alone in double quotes (`"3"`; older items: the session short or in `codeVolume`, `report` items), then one year of the session (`"1999"` for 1998–99), plus a distinctive word from the title when the reference gives one.
2. Call `zotero_get_item` on each candidate: the search result lists only key, type, title, creators and date, even with `response_format: "detailed"`, so the series, number and session fields are visible nowhere else. Confirm that they reproduce the cited number in whichever model applies. Match loosely: series spellings differ ("Ot.prp. nr." and "Ot.prop. nr." both occur), numbers may carry an "L"/"S" suffix, and sessions may be written "1998-99", "1998-1999" or "1998–1999".
3. Verify by reading the first page (`zotero_get_fulltext` with `page_range: "1-1"`) that the document carries the cited number before treating the source as found in Zotero. The typeset cover often drops the punctuation ("Ot prp nr 3 (1998-99)"), so compare the numbers, not the exact string.

Worked examples for both models, covering Ot.prp./Prop./St.prp., NOU and Innst., plus the fallback when the number is too common, are in `references/zoteus-prepworks.md`. Read that file before searching.

**For Norwegian preparatory works *not* found in Zotero**, split by who published them:

- **Storting documents** (Innst., Innst. S./O., Budsjett-innst., Lovvedtak, Besl. O., Dok. 8 and Dok. 12, the Dokument series, Innberetning, Stortingstidende/referater, stortingsvedtak, written questions and answers in Dokument 15 and interpellations), 1993–94 onwards: use the /stortinget skill. It gives the authentic text from stortinget.no and the printed pages from the PDF.
	- **Pinpoint:** `get REF --page N` gives the printed page N (`[s. N]`); check that the quotation and the claim are on that page. To find the page of a quotation with no pinpoint or a wrong one, use `get REF --page 1-999` and search it. *S.tid.* pages: `stid --session S --page N`. Written questions (*Dokument nr. 15:N (session)*) are cited by number and have no page: `get REF`.
	- **Verbatim and emphasis:** compare the quotation with the web text (`get REF`, which keeps italics and bold), not the `--page` text: PDF text has no emphasis and keeps line-end hyphens and running heads. Words broken at a line end count as joined.
	- **No printed pages on stortinget.no** (the header says `pages: none on stortinget.no`, or `NOTE: … PDF page numbers`): for `pages: none`, take the page from /stortinget-historisk (scans to 2004–05; the header gives the two commands to run). For the `NOTE`, or if the scan is not there or the skill is not installed, use /lovdata-pro, whose text marks the printed pages as "Side N" where Lovdata has them. Keep checking the wording against stortinget's text. If neither has the page, a cited page cannot be verified: do not leave the row green, but set discrepancy = yes, type "Assessment uncertain", severity low, and say so in the description (a more serious discrepancy in the same row keeps its own type and severity).
	- **Before 1993–94:** use /stortinget-historisk (page images, 1814 onwards): find the document, open the cited printed page and read the quotation off the image, which also shows the emphasis. Follow that skill's rules for making sure that it is the printed page and not a position in the scan. Only if it is not installed or does not have the document, use /lovdata-pro, which often has only metadata for documents this old.
	- Without /stortinget (not installed), use /lovdata-pro for documents from 1993–94 onwards.
- **Government documents** (NOU, Prop., Ot.prp., St.prp., St.meld., Meld. St., rundskriv): use the /regjeringen skill, the first stop since a comparison with /lovdata-pro (2026-12-01). It runs in the **local shell** (see **Local shell** above): set up its run directory once and reuse it for every row; one `doc`, `text` or `pages` call per reference, never a sweep of the site (its script stops at a cap, exit 4). If the user declined a connected folder, check these rows in /lovdata-pro instead ("Side N" markers for pages; Lovdata lacks Meld. St.: those rows are "source unavailable"), and say so in the description.
	- **The document:** `doc REF` gives the title, the ministry as named at the time, the date, the files and the contents. Check the manuscript's title and ministry against it. A NOTE that a Prop. letter differs ("Prop. 70 (2023–2024) is Prop. 70 LS, not S") means the manuscript's letter is wrong: "Citation format error", with the right letter in the description. **Prop. 1 S / St.prp. nr. 1** is one document per ministry (exit 3): take the ministry the manuscript names; if it names none, check the passage in the likely one and flag "Ambiguous reference", saying which ministry's volume holds the passage.
	- **Verbatim and emphasis:** compare the quotation with the reading view (`text REF --section N` or `--ch N`, which keeps italics and footnote markers), not the PDF text.
	- **Pinpoint:** `pages REF N` gives printed page N (`[s. N]`) from the official PDF; check that the quotation and the claim are on that page. To find the page of a quotation with no pinpoint or a wrong one, `pages REF 1-999` gives the whole PDF text (a long one goes to a file in the run directory, and the command says where); search it for single words (line ends and hyphens break phrases).
	- **Rundskriv:** check a cited date against the date the rundskriv itself carries ("date in the rundskriv itself" in the header), not regjeringen.no's web date ("date:"). A cited date that matches only the web date is a "Citation format error"; give the rundskriv's own date in the description.
	- **Notes the script prints:** a quotation from a "Foreløpig utgave" (preliminary edition) or a passage a correction letter (rettebrev) changes: check the final text or the rettebrev (`pages REF N --file M`) and say in the description which version the manuscript follows. "No text layer (a scan)": the wording cannot be checked there; take it from /lovdata-pro or /stortinget-historisk as below, or mark "source unavailable".
	- **No PDF on regjeringen.no** (about 1996–2000; `doc` says so) or a document regjeringen.no does not have (bills before about 1995–96): take the text or the page from /lovdata-pro ("Side N" markers), or the printed page from /stortinget-historisk (scans to 2005).
	- A law's list of preparatory works: /lovdata-pro. Without /regjeringen (not installed): /lovdata-pro for all of these. stortinget only links them.

If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 8) Check Norwegian case law
Norwegian court judgments are stored in Zotero as item type `case` with this pattern:
- **`caseName`** (shown as the title) holds the identifier and, in parentheses, the popular name or the parties: "HR-2016-2554-P (Holship Norge mot Norges Transportarbeiderforbund)", "Rt. 2000 s. 1811 (Finanger I)", "RG 1966 s. 1", "LG-2008-135938 (Tomt i LNF-område)". Some items, especially unpublished lower-court decisions, carry only the party names.
- **`docketNumber`** holds the case number: modern cases as `HR-YYYY-NNNN-X` or `LG-YYYY-NNNNNN`; older Supreme Court cases as the court's own number ("Sak nr. 55/1999"). May be empty.
- **`reporter`**, **`reporterVolume`** and **`firstPage`** hold the print citation for Rt. and RG cases ("Rt.", "2000", "1811").
- **`court`** holds the court, **`dateDecided`** the date, **`shortTitle`** the popular name ("Finanger I", "Holship"), and **`history`** may hold the HR number of an Rt. case and the lower-court case numbers.

Search the metadata first: `zotero_search_items` with `itemType: "case"`, `qmode: "fields"` and `q` set to the identifier as written in the reference or to the popular name. `fields` covers `caseName`, `docketNumber`, `history` and the other fields in one fast search. To search inside the judgment text (for a case cited only in the body, or for a quotation), repeat the search *without* `itemType` and with `qmode: "everything"` — text hits are returned as attachment items — and follow `parentItem` from `zotero_get_item`. Do not rely on the author/creator field: it is usually the court, but some items name the judges instead. Confirm with `zotero_get_item` that identifier, court and date match, and read the first page of the judgment to make sure it is the right case.

Example calls for modern HR cases, older Rt. cases and RG cases, plus the non-breaking-hyphen pitfall, are in `references/zoteus-caselaw.md`. Read that file before searching.

**For Norwegian case law *not* found in Zotero**, use the /lovdata-pro skill. English manuscripts give the pinpoint in English ("HR-2016-2554-P para. 77", "Rt. 2000 p. 1811 at p. 1827"); pass the reference as written to `lovdata_ref.py resolve`, which separates the pinpoint and returns it in `pinpoint`. A "para." in a modern Supreme Court judgment is its *avsnitt*. If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 9) Check EU legal sources
Use the /eurlex skill — a guide to the eurlex MCP tools (case number/ECLI to CELEX, paging long judgments by paragraph offset, consolidated versions) — for all EU legislation (regulations, directives, decisions: never from Zotero, see §5) and for EU case law that was not found in Zotero. When the reference is to an act as it stood on a date, or to an article since amended, check the version the author cites (see "Consolidated versions" in /eurlex; if you cannot read that version, say so in the row); a reference that is only right for the current text is a "Outdated/superseded source" or "Wrong page/section/paragraph" case, not a match.

`eurlex_search` times out intermittently, whatever the query. A timeout is not an answer: retry it, and if it times out again reword the query (drop a term, search the party name rather than the case nickname) before concluding anything. Never write "source unavailable" on the strength of a search that timed out — that rule is for sources the tools genuinely do not hold.

The *text* of an international agreement concluded by the EU (EEA, Schengen association, aviation, trade agreements and the like) is also read here, from the OJ (CELEX sector 2, `2yyyyAmmdd(nn)`). Claims about the *status* of such an agreement — who has signed, notified or ratified, entry into force, provisional application, declarations — are checked in §12 with /eu-agreements-treaties, which also supplies the OJ reference when the manuscript gives none.

EEA Joint Committee Decisions and EEA-specific claims are left for §10.

If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 10) Check EEA status and EEA texts
Use the /eea-lex skill only for what EUR-Lex does not hold; the text of EU acts, and of Joint Committee Decisions (JCDs) published in the OJ, is checked with /eurlex (§9). That leaves:
	- whether an act is part of the EEA Agreement, and at which stage;
	- EEA dates: JCD adoption, confirmed entry into force in the EEA, Art. 103 fulfilment, EEA compliance date. An EEA date that matches only the EU date is "Claim not supported", high;
	- JCDs: start each with `jcd`. In the OJ → check it with /eurlex under the CELEX it gives; not yet → against EFTA's PDF, and an OJ reference cited for it is a "Citation format error";
	- pointers into the annexes and protocols. A point since renumbered or deleted is "Outdated/superseded source" only if the manuscript presents it as current;
	- claims that a JCD awaits constitutional requirements (Stortinget's consent decision itself is a preparatory work: §7);
	- the Norwegian or Icelandic wording of an EU act, unless the manuscript quotes it as a Norwegian lov or forskrift (§6). In EFTA's consolidated translation, a difference that a later correction explains is "Assessment uncertain", low;
	- EEA Supplement references.

Which source counts for each is in the eea-lex skill ("Checking a claim or quotation"). In the description column, name the EFTA source and its date (factsheet accessed, JCD list report date, annex version date, Art. 103 report date, translation copy). A `BLOCKED` challenge is not a missing source: use the skill's browser route. If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 11) Check case law from international courts
For case law not found in Zotero, use the skill for the court. (CJEU and General Court cases are in §9.)

| Court | Skill | Note |
|---|---|---|
| EFTA Court | /efta-court | |
| ECtHR | /hudoc | A Cloudflare challenge is not a missing source: switch to the skill's built-in-browser fallback, and never mark a row "source unavailable" because of a challenge |
| ICJ and PCIJ | /icj | The skill fetches decisions up to 16 October 2023, and all PCIJ decisions, without a browser; for later ones the user has to download the PDFs. Ask once, for all ICJ rows together |
| ITLOS | /itlos | Awards of Annex VII tribunals (*Arctic Sunrise*, *South China Sea*) are not ITLOS decisions, and the skill does not have them |

For every court:
	- A case can have several decisions (jurisdiction or preliminary objections, provisional measures, merits, just satisfaction, Chamber and Grand Chamber). Check the one cited, by its date.
	- A decision attributed to the wrong court or tribunal (an Annex VII award cited as an ITLOS decision) is "Wrong source", normally high, with checked = yes, when the named court's own list of decisions shows that it gave no such decision. Say in the description what that court did decide, which body gave the decision, and that the decision itself was not read.
	- Check quotations and pinpoints against the decision itself, not against a summary, press release or digest. If only a summary can be read, the row is "source unavailable"; say so in the description.
	- In a scanned decision, a mismatch that could be an OCR error is not a "Quotation not verbatim" finding until you have looked at the page.
	- If the decision is the right one but its report reference (*I.C.J. Reports*, *ITLOS Reports*, *EFTA Ct. Rep.*, *ECHR*/*Reports*) cannot be confirmed, do not leave the row green: set discrepancy = yes, type "Assessment uncertain", severity low, and say in the description what was confirmed and what was not. If the source shows that the reference is wrong, it is an ordinary discrepancy.
	- If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 12) Check treaties
Treaties found in Zotero (`statute` items, see §5) were handled there. For the rest, pick the appropriate tool from the list below — do not run them in a fixed order:
	- /ets for Council of Europe treaties: anything cited with an ETS/CETS number or a CoE name (ECHR and its protocols, the Social Charter, the Istanbul, Lanzarote, Budapest and Oviedo conventions, Convention 108). Authentic English and French texts, explanatory reports, signatures, ratifications and reservations per state.
	- /untc for treaties registered with the UN: the UN Charter, the 1966 Covenants, CEDAW, CRC, CAT, the Vienna Convention on the Law of Treaties, UNCLOS, the Rome Statute, the Geneva Conventions and, in principle, any treaty cited with a UNTS volume/page. Authentic texts and status (parties, reservations, entry into force). A status claim is only as current as the UN's status document: give its `status_date` (not today's date) in the description column, and when the claim turns on a recent ratification, withdrawal or reservation, run `status <ref> --force` first. For a treaty with another depositary (NATO, the Geneva Conventions, the Chicago Convention) /untc has no status, but its UNTS text is usually the best English/French text to check a quotation against: whenever a reference cites the UN Treaty Series by volume and page (e.g. "34 UNTS 243" = volume 34, page 243), run `text --vol <volume> --page <page>` and compare, even if the quotation was already checked elsewhere. If `text` returns a `warning` about short pages, re-run with `--from-volume` before concluding that words are missing.
	- /norges-traktater for what is specific to Norway: the Norwegian text of a treaty, Norway's signature/ratification/entry-into-force dates, reservations and Stortinget consent, and bilateral or regional agreements with no EU party (Nordic conventions, boundary agreements) that neither the UN nor the CoE database indexes well. The Norwegian text is also what to check when the manuscript quotes a treaty in Norwegian. For agreements between the EU and Norway it is the primary register when the manuscript is in Norwegian (see "Two sides of an EU agreement" below).
	- /eu-agreements-treaties (the Council of the EU Treaties Office database; needs the built-in browser) for agreements concluded by or with the EU, EC, EEC, Euratom or the member states — the EEA Agreement and its related agreements, Schengen and Dublin association, aviation, fisheries, trade and cooperation agreements with third countries. For agreements between the EU and Norway it is the primary register when the manuscript is in English or another non-Norwegian language (see "Two sides of an EU agreement" below). Use it for:
		(a) references that cite the database itself (a `consilium.europa.eu/…/treaties-agreements` URL or a 7-digit Consilium ID) — `detail(id)`;
		(b) claims about the *EU side* of an agreement: signature, ratification or notification by the EU or a member state, entry into force for the EU, provisional application, declarations and reservations — `detail(id)`, `declaration(id, code)`;
		(c) treaties cited by an OJ reference (OJ L …; CELEX `2yyyyAmmdd(nn)`), which this database is likely to hold: locate the record with `find()` on the title words, confirm through `detail().oj_references` that the OJ reference is the one cited, then read the text with /eurlex (§9). If the manuscript gives only the OJ reference and no title, open the OJ act with /eurlex first and `find()` on its formal title;
		(d) as a fallback when /untc, /ets and /norges-traktater return nothing and the treaty appears to be one concluded by or with the EU.
		The database holds no treaty text: for the English or other-language text follow the `eurlex_hint` that `detail()` returns and use /eurlex; for the Norwegian text use /norges-traktater. In the description column, give the Consilium ID and the date of access for every status claim verified here — the ratification tables change.
	- The Norwegian *and* English texts of the ECHR, the two 1966 Covenants, CEDAW, CRC and CRPD are free on lovdata.no as appendices to menneskerettsloven (`NL/lov/1999-05-21-30`, sections `emkn`/`emke`, `spn`, `oskn`, `kdkn`, `bkn`, `crpdn`); fetch them with /lovdata-api. A section holds the convention only: protocols are separate sections (`emkn/p1`, `emkn/p4` …), and a single article is fetched as `emkn/a8` or `emkn/p1/a1` — the norges-traktater skill points there itself for these conventions.

Check the text against the authentic language the manuscript quotes: a Norwegian quotation against the Norwegian text, an English one against the English. Note, however, that only very few treaties are *authentic* in Norwegian. Where a treaty appears in more than one database, one confirmed source is enough. If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

**Two sides of an EU agreement.** Agreements between the EU and Norway appear in both /norges-traktater and /eu-agreements-treaties; the two registers do not always agree on dates, and each is authoritative only for its own side. Which register is *primary* for such an agreement depends on the language of the manuscript: Norwegian manuscript → /norges-traktater; English or any other language → /eu-agreements-treaties. Then:
	- A claim that says which side it concerns is checked against that side's register regardless of language: the EU's or a member state's signature, notification, ratification, entry into force or provisional application → /eu-agreements-treaties; Norway's signature, ratification, entry into force, reservations or Stortinget consent → /norges-traktater.
	- A claim that does not say which side it concerns (e.g. "the agreement entered into force on 1 May 2010") is checked against the primary register first. If it agrees, it is a match; do not consult the other register. If it disagrees, consult the other register before flagging: if the other register agrees, set discrepancy = yes, type "Assessment uncertain", severity low, and give both dates with their sources in the description so the author can specify which side is meant; if neither register agrees, treat it as an ordinary discrepancy ("Claim not supported" or "Citation format error", usually high) and give the primary register's date.
	- The link/reference column names the register actually used; when both were consulted, list both.

Follow the skill's own rules when you read the Council database: empty cells in the ratification table inherit the agreement-level date (`*_inherited: true`) — report the inherited date as such, never as "not ratified"; the 7-digit ID does not encode the year, so never derive a year from it; and one record can bundle several instruments, so match against the manuscript by title, not by count.

# 13) Check books at Nasjonalbiblioteket (nb.no)
For Norwegian books not found in Zotero, use the /nbno skill to look for them at Nasjonalbiblioteket. Do the same for other books it is likely to hold, above all older Danish ones. These are the "Norwegian books" of §§1–2 too. In short:
1. Find the item from the reference with nbno's `scripts/nb_search.py "<surname> <title word>" --year <year>` (open catalogue, no login). These are the *nbno* skill's scripts, not this one's: run them from nbno's own base directory, as that skill's instructions spell out (resolve it as the nbno skill describes) — a bare `scripts/…` path resolves against the working directory and will not be found. Take the hit whose year matches the reference — the same title with another year is another edition or another printing ("opplag") of the same one, and a title beginning "Utdrag av …" is an excerpt. Never check against another edition than the one cited. Before you report a year as wrong, look at the title page and its verso (`--title-page`): a year that is only a later printing of the same edition is not a wrong year.
2. Read the access class the search prints. `EVERYWHERE` is free; `NORWAY` (Bokhylla) needs a Norwegian IP — run nbno's `scripts/geo_check.py` if in doubt (its `route:` line sends Bokhylla/`NB` items through nbno's local route — that is the normal path, not a blocked source); `NB` (legal deposit) needs a digital loan, which the user takes at nb.no in their own browser and confirms to you (nbno's Step 2). If the item cannot be read with the access you have, tell the user what it would take before marking the row "source unavailable".
3. Fetch only the pages you need: `--pages A-B` for the cited printed pages, and `--title-page` for the title page and its verso when the edition, year or publisher has to be checked. Both go by nb.no's own page numbers, so there is no offset to find first; heed the `[pages]` line. Use the printed pagination in the worklist.
4. **Read them** with nbno's `scripts/nb_pages.py` (its Step 3). It writes one text file with every page under its printed number (`=== printed p. 27 … ===`) and the page images beside it; `cat` the text in the shell that ran it (on the local route, the local shell).

   OCR text is good enough to find a passage and check its wording, but it can misread characters: a mismatch that could be an OCR error (ligatures, `rn`/`m`, lost diacritics, hyphenation) is not a "Quotation not verbatim" finding on its own. Settle it on the page image (nbno's `SKILL.md` says how, also on the local route); if you cannot, note it in the description and, if it matters, ask the user to look at that page on nb.no.

   A match with OCR text can also be wrong: an author who copied the quotation from OCR text copied its errors too. For old or unusual spelling, compare the quotation with the page image even when the OCR text agrees.

If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

# 14) Sources not found with the tools
If you are unable to find a source after having gone through all the steps above (and used all the tools), enter "source unavailable" in the "checked" column. This applies in particular to non-Norwegian books (unless nb.no has them, §13), journal articles, working papers, and other literature where Zotero is the only available tool: if the item is not in Zotero, mark it "source unavailable". **Do not be afraid to do this – it is *very important* that you only check against *original sources* using *only* the tools defined above.**

**Optional niche skills.** The same repo has skills for niche sources that are not part of kildesjekk and not required for it — currently /nem-vedtak (decisions of NEM, Den nasjonale forskningsetiske komité for medisin og helsefag). If "source unavailable" rows cite such a source, end the chat report with a short "Other tools" note: which rows, which skill, and that it can check them on request if installed (it is less tested with kildesjekk). Use it only when the user explicitly asks.

# 15) New editions of books in the bibliography
A brief check once all the rows are done: are any of the books in the bibliography out in a newer edition? Run it once for the whole bibliography (without one, for the books cited in the notes). It covers monographs and edited books; for a chapter, look up the book it is in, under an editor's name. Leave out journal articles, theses and reports, and list each book once, whether or not its row could be checked:

```bash
python {SKILL_DIR}/scripts/new_editions.py - <<'END'
Craig | The Evolution of EU Law | 2011
Skoghøy | Tvisteløsning | 2017
END
```

One book per line: surname of one author or editor, title, year of the edition cited. The script searches the joint catalogue of the Norwegian academic libraries, which also holds foreign books.
- `NEWER`: later editions, newest first. Check that the title is the same work. A year in the future means a forthcoming edition. Report a line marked as a possible reprint or reissue as uncertain.
- `NOT FOUND`: check the spelling, and try once more with another author or editor, or the main title only. If it is still not found, report the book as not checked, never as having no newer edition.
- `ERROR`: correct the line, or run it once more. If the catalogue cannot be reached, say that this check was not done.

Report the books with a newer edition in the chat (edition cited → newest edition, year), and name those not found. If there are any newer editions, add them to the .xlsx as a third sheet, "New editions", with the columns: book as cited, newest edition, year, ISBN. `worklist.py` has no command for this sheet: add it with `openpyxl`, the one exception to the script-only rule in §2, and touch no other sheet. For a chapter, give the book it is in, with the chapter's author in brackets. Do not change the worklist's rows or statistics: citing an older edition can be deliberate, so this is information, not a discrepancy. Say that the catalogue can miss an edition that is very recent, or that changed its title or authors. Do not look up whether the new edition still supports the text unless the user asks.

# 16) Final verification
Verify that no row has checked = "no". For any that remain, attempt one final lookup using the appropriate tool from §§5–13. If the source still cannot be retrieved, set checked = "source unavailable" and explain in description which tools were tried.

At the very end, run the validator in its end-of-job mode:

```
python {SKILL_DIR}/scripts/worklist.py validate Kildesjekk_<documentname>.xlsx --final
```

`--final` adds the rule that no row may be left at checked = "no". The run must end with no violations. It covers the mechanical checks — permitted values, unique keys, empty discrepancy columns on "source unavailable" rows, descriptions and severities on findings, quoted text on a "Quotation not verbatim" row, row colours, and the Metadata counts. Work through whatever it reports, re-run it, and repeat until it is clean. If duplicate keys are reported, say so in the chat: they mean either that two rows describe the same reference, or that a batch of updates reached only one of them, and both need looking at before the file is handed over.

Then check by hand the two things no script can see:
	- That every non-blank quoted text was really compared verbatim against the source — not merely that the column is filled in.
	- That every "checked = yes" rests on a source you actually opened, never on a citation of it in another work (§3).

Correct any errors and shortcomings found by the checks above, and report in the chat what was corrected. Then close the worklist:

```
python {SKILL_DIR}/scripts/worklist.py finish Kildesjekk_<documentname>.xlsx
```

It validates once more, writes the statistics to the Metadata sheet and prints them. Give them in the chat as well: total references, checked = yes, source unavailable, and discrepancies by severity and by type.
