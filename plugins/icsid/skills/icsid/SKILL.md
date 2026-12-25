---
name: icsid
description: |
  Use whenever the user needs investment arbitration cases at ICSID (CIADI,
  CIRDI, icsid.worldbank.org): awards, decisions on jurisdiction, liability,
  provisional measures or annulment, procedural orders, dissents, pleadings,
  and case data (parties, treaty, tribunal, status, outcome, dates). Triggers:
  "ICSID Case No. ARB/03/9", "ARB(AF)/99/1", "UNCT/14/2", "CMS v Argentina",
  "Salini", "Philip Morris v Uruguay", "Metalclad", "Micula", "Churchill
  Mining"; "was the award annulled", "who sat on the tribunal", "pending
  ICSID cases against Norway", "ICSID cases under the Energy Charter Treaty",
  "what does para. 55 of the annulment decision say", "decisions on manifest
  lack of legal merit". Paragraph and page pinpoints. Prefer it over recall. Do
  NOT use for: investor-state cases at the PCA (pca); awards in the UN's
  reports (unriaa); ICJ (icj); ITLOS (itlos); ICC or SCC cases; treaty texts
  (untc).
---

# ICSID: investment arbitration

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/icsid.py` (stdlib only), reads ICSID's case list, case pages
and documents live.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/icsid}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/icsid/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/icsid.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/icsid.py <command>` in `Bash`
(the cloud sandbox).

## What ICSID has, and what it lacks

- **Every case is listed, but most awards are not on ICSID's site.** ICSID
  publishes only with the parties' consent. About half of the cases have some
  document there, and far fewer have the award.
- **`NO AWARD on ICSID's site` does not mean that there is no public award.** Say
  that ICSID has not published it, and give the link that the CLI prints, if any.
  Many are on italaw. Do not fetch from italaw or Jus Mundi yourself: their terms
  restrict automated access. Offer to read the PDF the user downloads (`--file`).
- **There is no search in the text of awards.** "Which tribunals discuss necessity?"
  cannot be answered by this skill. Say so, and offer what is possible: cases by
  treaty or party, the Secretariat's topic tables, and `grep` in awards that the
  user or the literature names. Never present cases you remember as the result of a
  search; as candidates to check they are fine, if you say where they come from.

## Recipes

| User asks | Run |
|---|---|
| "The annulment decision in *Continental Casualty*" | `case ARB/03/9`, then `get ARB/03/9 --doc N` |
| "What does para. 55 of it say?" | `para ARB/03/9 55 --doc N` |
| "Was the *CMS* award annulled?" | `table annulment CMS` for the result, then `case "CMS Gas"` and the committee's decision for the grounds |
| "Pending cases against Norway" | `cases kingdom of norway --pending` |
| "Cases under the Energy Charter Treaty" | `cases --data "Energy Charter Treaty"` |
| "Cases where Veeder was arbitrator" | `cases --data Veeder`, then `case` to see the role: counsel and others match too |
| "Decisions on manifest lack of legal merit" | `table manifest-lack-of-legal-merit` |
| "Where does the award deal with fair and equitable treatment?" | `grep ARB/15/22 fair and equitable`, then `para` |
| "What did the claimant argue?" | `case N --docs pleading`, then `get --doc N`; or the award's account of it |
| The user has the PDF | `get --file award.pdf`, `para --file award.pdf 55-58` |

## Commands

- **`cases [words]`** `[--data WORDS] [--pending] [--since YEAR] [--until YEAR]
  [--limit N]`: the case list, newest first. Words are looked for in the parties'
  names. `--data` is ICSID's own keyword search in the case data (treaty,
  arbitrator, counsel, nationality, sector, type of proceeding); a case must have all the
  words. Treaties are written "BIT Germany - Argentina 1991". The years are those of
  registration.
- **`case <case>`** `[--full] [--history] [--docs TYPE|all] [--json]`: case data,
  each proceeding with its tribunal and outcome, and the documents. A case is a
  number in any form or words of the parties' names. `--full` adds counsel and
  replaced arbitrators, `--history` the dated steps.
- **`get <case>`** `[--doc N | --type T] [--match words] [--lang es]`: downloads
  the PDF, writes a `.txt`, prints both paths and the numbered paragraphs. Without a
  choice it takes the award; if there is none, it lists the decisions.
- **`para <case> <55 | 55-58 | 55,60>`** `[--part N]`, same options: paragraphs with
  PDF page and printed page. A PDF can hold several documents that each start from
  para. 1: see "Several numbered parts" below. Awards numbered by chapter: `para ARB/07/22 4.12`, one at a time.
- **`page <case> <40-42>`**, same options: pages counted as in the PDF, at most 20.
- **`grep <case> <phrase>`** `[--limit N]`, same options: passages in one document.
  `[under: ...]` is the nearest heading above, guessed from the layout. When there are
  more hits than shown, they are spread over the headings, with the number under
  each. Before you say what the tribunal thinks, rerun with a higher `--limit` and
  look for the headings of its own analysis.
- **`table <topic> [words]`**: the Secretariat's tables: `manifest-lack-of-legal-merit`,
  `disqualification`, `provisional-measures`, `ndp` (non-disputing parties),
  `place-of-arbitration`, `annulment` (with the result). A dash or `_` means
  that the table gives no result.
- **`status`**: the version, the cache, and whether both of ICSID's hosts answer.
  Pages are kept a day; `--refresh` fetches again.

Types: `award`, `decision`, `opinion`, `order`, `pleading`, `transcript`, `other`.
ICSID gives none, so the CLI reads them from the title: if something is missing,
look at `--docs all`.

**Several numbered parts.** An award's PDF often holds a dissent, an annexed
decision or a second language too, each numbered from 1. The CLI then lists the
parts and says which one it used. Check that it is the document you mean, and use
`--part N` for another. `THE DOCUMENT'S OWN PARAGRAPH NUMBERS ARE NOT IN THE TEXT` means
that only an annex has readable numbers: never cite those as the award's.

**When the page has numbers that the text lacks** (they can be images): try the
other language with `--lang`, to see roughly where the paragraph stands. To find it by
number, OCR the left margin of a page in the middle (`pdftoppm`, then `tesseract`),
see whether its numbers are too high or too low, and halve again. Then look at the
page image, and take the number from there.

## Quoting and citing

1. Quote only from `para`, `page` or the `.txt`, never from memory, a `grep`
   passage or the case page. Give the paragraph number, or the page if there is none.
2. **Name the right body.** The tribunal decides, and in annulment the *ad hoc*
   committee; ICSID is the registry. Never "ICSID held".
3. **Say which decision it is:** jurisdiction, liability, award, rectification,
   annulment. `LATER PROCEEDINGS` lists what followed the award. If there was an
   annulment proceeding, find out whether the award, or the part you cite, was
   annulled: the outcome line often says only that a decision was issued, but
   `table annulment <party>` gives the result. A case that is not in the table may
   be too new: read the decision, or say that you could not check.
4. **Tell the tribunal's reasoning from the parties' arguments,** which awards give at
   length. Read upwards to the heading before you attribute a passage.
5. **`EXCERPTS ONLY` and redacted awards** are not the full text: say so. In
   excerpts, missing paragraph numbers are usually left out by ICSID.
6. **Paragraph numbers can be missing from the PDF's text** though the page shows
   them, and awards from before about 2000 can be scans of a journal in two
   columns, with the lines mixed up. If the text looks wrong or has no numbers, read
   the page as an image (`pdftoppm -r 110 -png -f N -l N`) before quoting or citing.
7. Prefer the original language; several can be original. A file marked
   `Translated` is not. Mark your own translations.
8. The text keeps the PDF's lines. Join lines when you quote, and drop a hyphen that
   only divides a word. **A bare number after a word or full stop is a footnote
   mark:** leave it out. `[PDF page N]` marks, running heads and footnotes are not
   part of the sentence. PDF text has no italics. Some PDFs give `―`, `‖` and `‗` where
   the page has quotation marks and apostrophes: write what the page shows.
9. **Citing:** *Continental Casualty Company v. Argentine Republic*, ICSID Case No.
   ARB/03/9, Decision on Annulment, 16 September 2011, para. N. Take the title and
   date from the document itself if they differ from the case page.
10. The case data are the Secretariat's. "Pending" also covers a case where the award
    is rendered and an annulment is pending: look at `case`. Give the date you looked. The topic tables are summaries, not the decisions.

## Many documents

After 60 PDFs in an hour the CLI stops with `STOPPED`. Ask the user before going
on, saying how many and why; then rerun with `--bulk`. ICSID allows downloads for
non-commercial use, not redistribution, so decline to mirror the collection.

`BLOCKED`: tell the user that ICSID's site refused the script, give the link, and
offer to read the PDF they download. If a command says that the site has
changed, tell the user that the skill needs an update.

## Not covered

Cases at the PCA (`pca`), in the UN's reports (`unriaa`), ICC and SCC cases;
unpublished awards; videos of hearings. There is no Zotero export yet.
