---
name: iat
description: |
  Use whenever the user needs case law of international administrative
  tribunals, which decide disputes between international organisations and
  their staff: the UN Dispute Tribunal (UNDT), the UN Appeals Tribunal
  (UNAT), and the ILO Administrative Tribunal (ILOAT, TAOIT, Triblex), with
  jurisdiction over WHO, EPO, FAO, CERN, WIPO and some 60 others, and its
  League of Nations predecessor. Also: FNs interne rettssystem,
  tjenestetvister i internasjonale organisasjoner.
  Triggers: "UNDT/2017/076", "2018-UNAT-843", "Order No. 117 (NY/2024)",
  "ILOAT Judgment No. 4000", "LON.37", a case name ("Sanwidi"), CaseLaw
  Portal; "UNAT on waiver of immunity", "ILOAT cases against the EPO on
  abuse of authority", "was this UNDT judgment appealed?". Gives full-text
  search, appeals, corrections, and paragraphs or considerations. Prefer it
  over recall. Do NOT use for: the former UN Administrative Tribunal
  (AT/DEC) and other UN documents (un-doc); EU staff cases (eurlex); the
  ICJ's review of such judgments (icj).
---

# International administrative tribunals

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

- **UNDT and UNAT:** the CLI `scripts/iat.py` (stdlib and `pdftotext`) reads the UN's CaseLaw Portal live.
- **ILOAT:** Triblex answers only a browser. Search there through a helper in the built-in browser, and bring the
  PDFs to the same CLI. See "The ILO Administrative Tribunal".

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/iat}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/iat/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/iat.py` works in `Bash`.

Run the CLI as `python3 {SKILL_DIR}/scripts/iat.py <command>` in `Bash` (the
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
| "ILOAT Judgment 4000, consideration 7" | `para "ILOAT 4000" 7`, after `__tx.pdf("4000")` and `add` |
| "ILOAT on abuse of authority at the EPO" | `__tx.search('"abuse of authority"', {org: "EPO"})` |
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

## The ILO Administrative Tribunal

Works in the browser of Claude Desktop, with the user's own access. If Triblex shows a
check that does not clear, ask the user to pass it. Never look for a way around it.

1. **Browser tools:** their prefix varies, and they are often deferred: run ToolSearch once with the query
   `Claude_Browser` and `max_results` 64. Below they are named by their ending (`tabs_context`, `javascript_tool`). If there are none, see "Without the helper".
2. **A tab on Triblex's search form:** `navigate` a Triblex tab that is open, else `preview_start` (or `tabs_create` and `navigate`, when another
   skill's tab is open), to `https://wwwex.ilo.org/dyn/triblex/triblexmain.advancedSearch?p_lang=en`. Stay on that page: the helper reads the list of keywords from it.
3. **The helper:** run `python3 {SKILL_DIR}/scripts/browser/paste.py {SKILL_DIR}/scripts/browser/triblex.js`,
   read the file it names, and send ALL of it through `javascript_tool`. Paste it again after the tab has navigated or reloaded.
4. Call the functions with `await`, one in each `javascript_tool` call: each waits until ten seconds after the one before, and a call is cut off after 45 seconds.

| Call | Gives |
|---|---|
| `await __tx.search('"abuse of authority"', {org: "EPO", year: 2018, page: 2})` | judgments with summary and the words found; with `keyword`, also the extracts with that keyword. Options: `org`, `keyword` (one or a list of up to six), `session`, `year`, `extractsOnly`, `match: "OR"` (any of the filters), `snippets`, `page` |
| `await __tx.lists("keyword", "abuse")` | Triblex's own terms, with their number of extracts; also `"org"`, `"session"`, `"year"` |
| `await __tx.detail("4000")` | organisation, date, original language, judges, decision, summary, and extracts by consideration |
| `await __tx.pdf("4000", "EN")` | the judgment's PDF (or `"FR"`), as text for the next step |

**Reading a judgment.** The result of `__tx.pdf` is far too long for the chat, so it is saved as a file, and the
message says where. It calls this an "Error" and can tell you to read the whole file: this is as intended, so do not read it. Run `iat.py add <that file>`, then `get`, `para`, `page` and `grep` with `"ILOAT 4000"` (`--lang fr` for the French). `add` checks the
PDF. Fetch one judgment at a time, and never type or copy the text yourself. If no file was saved, do not try again: use the user's
own download.

**Without the helper:** give the user the link that `get "ILOAT 4000"` prints, and read their PDF with `--file`.
If only the pasting is refused, open `.../triblexmain.detail?p_judgment_no=4000` or
`.../triblexmain.showList?p_lang=en&p_and_or=AND&p_advanced=Y&p_word=WORDS` in the tab and read the page.

- **Words side by side mean ALL of them** on Triblex, the opposite of the UN portal. `"Quotation marks"` make a phrase.
  Singular and plural are separate searches (immunity, immunities). Words with accents are refused.
- **A count** covers every judgment where the words occur, also in a party's pleas or a quoted rule. It is no count of what the Tribunal held.
- **"Since 2018":** `year` takes one year. The newest judgments come first, so read page after page until they are older.
- **Before "Considerations"** stand the facts and what each party pleaded. Only the considerations and the decision are the
  Tribunal's, and there too it restates pleas and quotes staff rules and manuals: those are not its own words. Cite by consideration: *R. v. WIPO*, ILOAT Judgment No. 4000 (2018), consideration 7.
  Old judgments are named after the complainant and have no numbers, so cite the page: *In re Desgranges*, ILOAT Judgment No. 11 (1953), p. 2 (the pages of Triblex's PDF).
- **The authentic text** is English in some judgments and French in others: `get` says when it is a translation.
- **Extracts and keywords are the Registry's choice**, and many judgments have none. Find with them, but quote the judgment. In old judgments they
  count considerations that the judgment itself does not number.
- **Later history:** Triblex does not say whether a judgment was reviewed or interpreted later. Search for its number: `__tx.search('"Judgment 4000"')`.
- **An organisation's bodies can be listed apart:** PAHO and "ICC (WHO)" are not under WHO.
- **League of Nations tribunal** (1929-1946): `"LON.37"`; `{session: 0}` lists them.

## Using what you find

These points are about UNDT and UNAT; most hold for ILOAT too.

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
- **Another tribunal:** the former UN Administrative Tribunal (1950-2009, `AT/DEC/...`)
  is in the un-doc skill, as far as the UN has digitised it.
