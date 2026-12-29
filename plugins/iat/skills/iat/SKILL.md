---
name: iat
description: |
  Use whenever the user needs case law of the UN's administrative tribunals:
  the UN Dispute Tribunal (UNDT, TCANU) and the UN Appeals Tribunal (UNAT,
  TANU), which decide disputes between UN staff and the organisation
  (international administrative law, international civil service, FNs interne
  rettssystem, tjenestetvister i internasjonale organisasjoner). Triggers: a
  number ("UNDT/2017/076", "2018-UNAT-843", "Order No. 117 (NY/2024)"), a case
  name ("Kozul-Wright", "Sanwidi v. Secretary-General"), "CaseLaw Portal",
  un.org/internaljustice; "UNAT on waiver of immunity", "proportionality of
  disciplinary measures in the UN", "was this UNDT judgment appealed?",
  "UNRWA staff appeal". Gives full-text search, appeals and corrections, and
  paragraphs with footnotes. Prefer it over recall. Do NOT use for: the former
  UN Administrative Tribunal's AT/DEC judgments and other UN documents
  (un-doc); the EU staff cases (eurlex); the ILO Administrative Tribunal,
  which is not covered yet; the ICJ's review of such judgments (icj).
---

# UN Dispute Tribunal and UN Appeals Tribunal

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/iat.py` (stdlib and `pdftotext`), reads the UN's CaseLaw Portal live.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/iat}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/iat/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/iat.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/iat.py <command>` in `Bash` (the
cloud sandbox). The UN asks for ten seconds between requests, and the script waits:
a command can take 10-60 seconds. Give each call 170 seconds, run one at a time, and
never work around the wait.

## Recipes

| User asks | Run |
|---|---|
| "What is UNDT/2017/076 about, and was it appealed?" | `case UNDT/2017/076` |
| "2018-UNAT-843, para. 64" | `para "2018-UNAT-843" 64` |
| "The Sanwidi judgment" | `case Sanwidi` lists those with the name; then use the number |
| "What has UNAT said on waiver of immunity?" | `search --phrase "waiver of immunity" --tribunal unat`, then `grep` and `para` |
| "UNDT cases on ST/AI/2000/12 since 2015" | `search --phrase "ST/AI/2000/12" --tribunal undt --since 2015` |
| "Where does the judgment discuss proportionality?" | `grep "2010-UNAT-084" proportionality` |
| The user has the PDF | `para --file x.pdf 12` |

## Commands

- **`case <number or name>`**: parties, judge, outcome, provisions, the appeal, a
  correction, and the summary by the UN's Office of Administration of Justice.
- **`search <words>`**: the full text of the judgments and the summaries, as the
  portal searches them. `--tribunal undt|unat`, `--type judgment|order`, `--since`,
  `--until` (`2018` or `2018-06-30`), `--page 2`.
  - **Words side by side mean ANY of them.** Use `--all` for all of them,
    `--phrase "..."` for a phrase (it can be repeated). The portal's operators work too:
    `AND`, `OR`, `NOT`, `WITHIN:5`, brackets, and quotation marks inside single
    ones: `search '"waiver of immunity" AND comity'`.
  - **Other forms of the words count too**, also in a phrase: "waiver of immunity" finds
    "waiver of immunities". `grep` is exact, so confirm a phrase with it in each judgment
    before you say that the judgment uses it, or how many do.
  - The hits come in the portal's own order of relevance.
- **`get <number>`**: the text file, the paragraph range and the judgment's sections.
- **`para <number> 63-65`**, **`page <number> 17`**, **`grep <number> <words>`**. Put the
  number in quotation marks. `--part 2` reads a dissent, which counts from 1 again.

A plain `grep` in the text file can miss a phrase across lines; the `grep` command
does not.

## Using what you find

- **Whose words are they?** Both tribunals set out what the parties argued before
  they decide. `get` and `para` print the sections: paragraphs under "Submissions"
  are the parties'. An unusual heading can be missed, and its paragraphs then count under the one before. In "Considerations" too the tribunal often restates an argument
  first. Quote only its own view as the tribunal's.
- **UNAT sums up the UNDT's judgment** in "Facts and Procedure". Do not cite that as
  UNAT's own finding.
- **Dissents** stand after the judgment and have paragraph numbers of their own.
  Name the judge when you quote one.
- **Was it appealed?** Run `case` before relying on a UNDT judgment. "APPEALED" gives
  the UNAT judgment: read its operative part (the last paragraphs) and say what became
  of the UNDT's judgment. "No appeal is entered" is not proof that there is none.
- **The Office's summary is not the judgment.** It is no official record. Use it to find
  the paragraph, and cite the judgment itself. A search hit marked "Full Judgment
  (PDF)" is from the judgment; the other labels are from the summary.
- **Corrected versions:** when the script says that the PDF is a "Corr.", cite it so.
- **Long lists are not complete:** the portal's order can shift between result pages, and a
  hit can fall out. Narrow the search (tribunal, years) until all hits fit on one page.
- **Dates:** the portal's are sometimes wrong, and for UNAT they can be the date of
  publication. Take the date from the judgment, and do not rest a complete list on
  `--since` and `--until` alone.
- **Cite** as the tribunals do: *Kozul-Wright v. Secretary-General of the United
  Nations*, Judgment No. 2018-UNAT-843, para. 64; *Kozul-Wright*, UNDT/2017/076,
  para. 12. Some applicants are anonymous (*AAZ*, *Applicant*): leave it so.
- **Italics are not shown** in text from PDFs. Before an exact quotation, look at the
  page (`pdftoppm -r 110 -png -f N -l N`), or say that they are left out.
- **What the portal lacks:** nearly all orders, and the UNRWA Dispute Tribunal's own
  judgments (UNAT's judgments on appeal from it are there). When the script says that the UN
  closes a folder to automated programs, give the user the page and read the PDF they
  download with `--file`. Never fetch it by another route, and never fill the gap from
  memory.
- **Other tribunals:** the former UN Administrative Tribunal (1950-2009, `AT/DEC/...`)
  is in the un-doc skill, as far as the UN has digitised it. For the ILO Administrative
  Tribunal give the user <https://webapps.ilo.org/dyn/triblex/triblexmain.showList>.
