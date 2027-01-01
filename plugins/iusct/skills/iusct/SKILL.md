---
name: iusct
description: |
  Use whenever the user needs the case law of the Iran-United States Claims
  Tribunal (IUSCT, Iran-US Claims Tribunal, Voldgiftsdomstolen Iran-USA,
  iusct.com), set up by the Algiers Accords of 1981: awards, partial,
  interlocutory and interim awards, awards on agreed terms, decisions,
  dissenting and concurring opinions. Triggers: "Award No. 429-370-1", "ITL
  32-24-1", "DEC 32-A18-FT", "Case A15", "Case B1", a citation of the Reports
  ("16 Iran-U.S. C.T.R. 112", "Iran-US CTR"), a case name (Starrett Housing,
  Amoco International Finance, Tippetts/TAMS-AFFA, Sedco, Phelps Dodge, Yeager,
  Ebrahimi, Case A/18 on dual nationality), "the Tribunal on expropriation,
  expulsion, force majeure". Finds the award behind a volume and page, searches
  the full text, gives numbered paragraphs, opinions and corrections. Prefer it
  over recall. Do NOT use for: ICSID (icsid) or PCA cases (pca); awards in the
  UN's RIAA (unriaa); the ICJ (icj); the 1955 Treaty of Amity
  as a treaty (untc).
---

# Iran-United States Claims Tribunal

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/iusct.py` (stdlib and `pdftotext`). Everything is read live from the Tribunal's own site, some 1,400 documents from 1982 on.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/iusct}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/iusct/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/iusct.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/iusct.py <command>` in `Bash` (the cloud
sandbox). `case`, `ctr` and `search` open many pages, one a second: give them 170 seconds.

**After 100 downloaded documents in an hour the skill stops.** `get`, `para`, `page` and `grep` take one for each new document, `--check N` up to N. Ask the user before
going on, saying how many more and why; when they agree, rerun with `--bulk`. Never use `--bulk` unasked. Without it, `case`, `ctr` and `search` without `--check` still
work, and `get` still shows a document's parties, author and corrections.

## Recipes

| User asks | Run |
|---|---|
| "16 Iran-U.S. C.T.R. 112" | `ctr "16 Iran-U.S. C.T.R. 112"`, then `get` with the id it gives |
| "Where is Starrett printed in the Reports?" | `ctr Starrett` |
| "Award No. 429-370-1, para. 134" | `para 429-370-1 134` |
| "All documents in Starrett Housing" | `case Starrett` |
| "Case A18 on dual nationality" | `case A18` |
| "The Tribunal on expulsion" | `search expulsion`, then `grep` and `para` in the hits |
| "Where does it say 'effective control'?" | `search "effective control" --check 8` |
| The same, in one case or on one subject | `search Starrett control --phrase "effective control" --check 5` |
| "Who dissented?", also after `ctr` | `case <number>`: every opinion with its author, also those filed later |
| The same, only in the Tribunal's own awards | `search effective control --type award --check 8` |
| "Judge Mosk's opinions up to 1983" | `search --arbitrator Mosk --type opinion --until 1983` |
| The user has the PDF | `para --file x.pdf 12` |

## Commands

Name a document by its award number in quotation marks, or by the id that the other commands show.

- **Numbers.** Awards (`429-370-1`: award 429, case 370, Chamber One; `FT` is the Full Tribunal), interlocutory
  awards (`ITL`), interim awards (`ITM`) and decisions (`DEC`) are each counted from 1. "43" can
  therefore fit three documents, and you get a list. An opinion has the number of its award.
  `ANOTHER CHAMBER`: the number asked for ends in another chamber than the site's. Tell the user.
- **`ctr <citation or name>`**: from volume and page to the document, or from a name to its places.
- **`case <number or name>`**: every award, opinion and correction in a case, with the parties. A
  bare number is an award: write `"Case 370"` for the case.
- **`search <words>`**: the full text, ten hits at a time, `--page 2`. `--check N` downloads the first N
  and shows where the words stand together, as one phrase; with `--phrase "..."` it looks for that instead.
- **`search` without words**: the site's own data: `--party`, `--claimant`, `--respondent`, `--arbitrator`,
  `--chamber 1|2|3|full`, `--type award|final|partial|interlocutory|interim|agreed|decision|opinion|correction`,
  `--since`, `--until` (`1986` or `1986-06-30`). With words too, the full-text hits are gone through until ten fit
  or time runs out: the output says which hits were read, and `--page` goes on from there.
- **`get`**: the text file, the paragraph range, opinions and corrections that belong to it, and a suggested place in the Reports.
- **`para 429-370-1 41-44`** (award 605 numbers by chapter: `para 605 5.565`), **`page 429-370-1 7`** (`--printed` for the printed number), **`grep 429-370-1 <words>`**.

A plain `grep` in the text file misses a phrase that runs across lines or has a footnote mark inside it; the `grep` command finds both. It shows each hit from the start of
its sentence, and one in a footnote as `fn 189, to para. 197`: cite the note. In some scans it can only say `IN A FOOTNOTE`, or take a note for the paragraph above it.

## Citations of the Reports (Iran-U.S. C.T.R.)

The Tribunal's site does not give the Reports' volume and page. `ctr` infers them: Cambridge's published table of cases gives the case
for a volume and page, and the volume's period tells which of its documents it is.

- **PROBABLE MATCH** was right in all 124 cases tested. Still open the document, and see that the parties, the date and the
  point cited fit, before you call it the one cited. Say that the match is inferred.
- **POSSIBLE MATCH:** the page lies inside a decision (a pinpoint), so you get the case that begins before it. It was wrong in 2 of 13
  tested, one of them because the citation itself had the wrong volume. Look for the passage in the text.
- **THE PAGE CAN BELONG TO AN OPINION:** opinions are printed after their award, also when they were filed months later. An opinion is not the Tribunal's view, so say which it is.
- **To place a page**, look for later decisions that cite the same award with a page and a paragraph: `search "Watkins-Johnson C.T.R. 218"` (the name and the page where the case begins), then
  `grep` with only the page, `218`, in the hits dated after the award (they write "C.T.R. 218", "C.T.R., 218 at 243"). Two known points show about where the page lies; say that it is an estimate. That a passage fits the subject is not enough: it can stand on quite another page.
- **NOT CERTAIN** gives a short list, sometimes with `IN THE TABLE ON ANOTHER PAGE` for a document that belongs to a similar name: choose by date, by what the citation calls it (award, interlocutory award, opinion), and by the text.
- **NOT MATCHED** or **MISSING FROM THE LIST** says nothing about whether the citation is right. Tell the user that it could not be checked.
- The Reports' page numbers are not those of the PDF: find a passage by its paragraph or its words.
- Volumes 38 (2004-2009) and 40 (2019-2020) have no open table: you get the documents of those years.
- When you write a citation of the Reports yourself, take volume and page from a later decision that cites the
  award ("reprinted in ..."), or say that they come from the table of cases and are not checked in the Reports.

## What a search does not see

- **The site does not search for phrases**, with or without quotation marks: most hits only have the words somewhere. Use `--check`.
- The older texts are machine-read scans, so a misread word is not found. Try other words too.
- Some awards are missing from the site. **Never say that a document does not exist** because it was not found.
- A few pages lack the parties, so `--party` misses them. `case` with the number finds them.

## Using what you find

- **MACHINE-READ SCAN** (nearly everything before 2009): figures and letters are misread ("12 O" for 120), and paragraph numbers go missing. Look at the page before you
  quote it, and correct only what the page shows: `pdftoppm -r 110 -png -f N -l N <pdf> page`. The first page is often a form, with the award's own first page after it.
  Words can also stand in the wrong order within a line or two, and underlined words ("e.g.", case names) are often lost.
- **A table of contents can point to paragraphs, not pages.** In award 429 it runs to 135, and the PDF has 58 pages: it is complete.
- **No numbered paragraphs:** many opinions and shorter awards have none. Cite the page printed on the document.
- **Whose words?** An opinion is its author's own: name the author when you quote it. In an award, the parties' contentions come before the Tribunal's findings, often under
  headings of their own: read the paragraphs around the passage before you call it the Tribunal's.
- **Awards on agreed terms** record a settlement. Do not cite them for what the law is.
- **Corrections:** `get` lists them, and says when one corrects an opinion and not the award. Look at one before you quote a figure or the operative part.
- **THE SITE DISAGREES WITH ITSELF** and **CHECK THE DOCUMENT:** go by the PDF's own first pages. **CHECK THE DATE:** the site gives a correction an earlier date than its award; take the date from the filing stamp.
- **Language:** English and Farsi are both the Tribunal's languages. The skill reads the English text.
- **Italics are not shown.** Look at the page, or say that they are left out.
- **Cite:** *Watkins-Johnson Company v. Islamic Republic of Iran*, Award No. 429-370-1 (28 July 1989), para. 134, reprinted in 22 Iran-U.S. C.T.R. 218.
  Take the parties' names from the document. For the cases between the two States: *Islamic Republic of Iran v. United States of America*, Case No. A18, Decision No. DEC 32-A18-FT (6 April 1984).
- **Not here:** procedural orders, the parties' pleadings, and the texts of the Reports themselves.
