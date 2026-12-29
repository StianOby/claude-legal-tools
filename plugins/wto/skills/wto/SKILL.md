---
name: wto
description: |
  Use whenever the user needs WTO law (World Trade Organization, WTO, OMC,
  Verdens handelsorganisasjon, wto.org): panel and Appellate Body reports,
  arbitration awards and decisions, a dispute's parties, status and dates,
  GATT 1947 panel reports, and the text of the WTO agreements as amended.
  Triggers: a DS number ("DS58", "WT/DS58/AB/R"), a short title ("US –
  Shrimp", "EC – Seal Products", "EC – Hormones", "Tuna/Dolphin"), "GATT
  Article XX", "SPS art. 5.7", TRIPS, TBT, SCM, GATS, DSU, Anti-Dumping
  Agreement, "Appellate Body para. 144", MPIA, "which cases has Norway brought
  in the WTO", "WTO case law on Article XXI", "Handelstvistløsning i WTO".
  Gives paragraphs with footnotes, the WTO's own citation (with DSR), and the
  Analytical Index's case law by article. Prefer it over recall. Do NOT use
  for: investment arbitration (icsid, pca); ICJ (icj); ratification status of
  treaties (untc); EU trade acts (eurlex); documents of WTO councils and
  committees, or members' tariff schedules.
---

# WTO dispute settlement and agreements

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/wto.py` (stdlib and `pdftotext`), reads www.wto.org live, and single reports it lacks from docs.wto.org.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/wto}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/wto/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/wto.py` works in `Bash`.


Run everything as `python3 {SKILL_DIR}/scripts/wto.py <command>` in `Bash`
(the cloud sandbox). Panel reports can be several hundred pages: give the first
call on one 170 seconds.

## Recipes

| User asks | Run |
|---|---|
| "What is DS58 about, and how did it end?" | `case DS58 --summary` |
| "US – Shrimp, Article 21.5, AB report, para. 144" | `para "DS58 AB 21.5" 144` |
| "What did the panel in Russia – Transit say on self-judging?" | `grep "DS512 panel" self-judging`, then `para "DS512 panel" 7.102-7.104` |
| "How do I cite the Appellate Body in EC – Seal Products?" | `case "EC - Seal Products"` |
| "Which cases has Norway brought?" | `search --complainant Norway` |
| "Disputes on TRIPS Article 27" | `search --agreement TRIPS --article 27` |
| "WTO case law on Article XXI GATT" | `caselaw GATT XXI`, then `grep "<link>" <words>`, then the reports |
| "SPS Article 5.7" | `agreement SPS 5.7` |
| "Tuna/Dolphin I" | `gatt tuna`, then `para "<link>" 5.27` |
| The user has the PDF | `para --file x.pdf 7.53` |

## Commands

Name a report by its symbol (`WT/DS58/AB/R`), by number and kind (`"DS58 AB"`,
`"DS58 panel"`, `"DS58 AB 21.5"`, `"DS246 arbitration"`), or by short title and
kind (`"US - Shrimp panel"`). A link to a PDF on www.wto.org works too. Several
matches give a list: choose from it by the symbol.

- **`case <DS or title>`**: parties, third parties, status, dates, provisions
  invoked, and every report and award with the WTO's own citation. `--summary`
  adds the Secretariat's summary.
- **`search [words]`** with `--complainant`, `--respondent`, `--third`,
  `--agreement` (`--article`), `--since`, `--until`, `--reports`: the WTO's case
  data, not the texts of the reports.
- **`get`** (paragraph ranges by part of the report), **`para <report> 7.53`** or
  `7.53-7.60`, **`page <report> 34`** (`page <report> 21 --printed` for the number on the page),
  **`grep <report> <words>`**. Put the report in quotation marks.
- **`agreement <name> <article>`**: the article with its footnotes, and for GATT
  its Ad Article. `GATT "XX(h)"` gives the whole article, as its opening words
  apply to each item. The name alone gives the text file; `--find PHRASE` searches
  it. `agreement` alone lists the agreements.
- **`caselaw <agreement> <article>`**: the link to the Analytical Index.
- **`gatt [words]`**: the GATT 1947 reports, with adopted or unadopted.

**Reports from docs.wto.org.** www.wto.org lacks many reports from before 2001 and
a few later ones. The script then takes the report from the WTO's document
database, and says so. That site asks automated clients to stay out, so this is for
single reports that the user's question needs, at most ten an hour: never go
through a list of reports there, and never fetch from it by any other route. For
other documents there (ministerial declarations, papers of councils and committees, requests
for consultations), or when the script stops, give the user the link and read
the PDF they download with `--file`. Never fill the gap from memory.

**In the text**, `[fn 144]` is a footnote marker, with the notes at the foot of
each page. In the agreements, `[editorial note 3]` is the WTO Secretariat's, and
an asterisk in GATT points to the Ad Article. A plain `grep` in the text file can
miss a phrase across lines; the `grep` command does not.

## Using what you find

- **Whose words are they?** Panel reports, and the Appellate Body's, first set out
  what the parties and third parties argued, and in newer reports they do so inside
  "FINDINGS" too. The script names the part, and in reports with numbered headings
  the section ("under 7.5.1 Main arguments of the parties"). Quote only the panel's
  or the Appellate Body's own view as theirs, and check in the paragraph itself.
- **Italics are not shown** in text from PDFs. Before an exact quotation, look at the
  page (`pdftoppm -r 110 -png -f N -l N`; for a report in several files, `page` names the file and its page) and put them in, or say that they are
  left out.
- **Was it appealed?** Before relying on a panel report, look at its citation in
  `case`: "as modified by" or "reversed by" means that the Appellate Body's report
  must be read too. Say so in the answer.
- **Was it adopted?** Only adopted reports bind the parties. Since December 2019
  the Appellate Body has had too few members to hear appeals, so a report appealed
  since then stays unadopted ("appeal into the void"). Appeals can go to arbitration under
  Article 25 of the DSU instead (MPIA). Unadopted GATT reports have no legal
  status, though a panel can find useful guidance in them.
- **`search --agreement` shows what the complainant invoked**, not what was
  decided, and not defences such as GATT Articles XX and XXI. Use `caselaw` for
  rulings.
- **The Analytical Index and the summaries are the Secretariat's**, not
  authorities. Use them to find the paragraph, then read and cite the report.
- **Joined disputes** can have one document for several reports, with the same
  paragraphs, or reports of their own: use the symbol the script shows.
- **Cite** with the WTO's own citation from `case`, and the paragraph: Appellate
  Body Report, *US – Shrimp (Article 21.5 – Malaysia)*, para. 144. The first
  Appellate Body reports (1996-1997) can lack paragraph numbers: cite the page.
- **The agreements** are the WTO's web edition, as amended (TRIPS with Article
  31*bis*, the 2012 Agreement on Government Procurement). The site says that it
  lacks the legal standing of the original documents. `untc` has the original
  texts and the parties.
- **The list of reports has a date**, which the script prints. A newer report is
  not on it: `case` says when one has been circulated.
