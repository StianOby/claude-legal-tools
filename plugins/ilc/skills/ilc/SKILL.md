---
name: ilc
description: |
  Use whenever the user needs the work of the UN International Law Commission
  (ILC, CDI, Folkerettskommisjonen, legal.un.org/ilc): draft articles,
  conclusions, principles and guidelines with their commentaries, annual
  reports to the General Assembly, Special Rapporteurs' reports, comments by
  governments and the Yearbook (YILC). Triggers: "ARSIWA", "Articles on State
  Responsibility", "statsansvarsartiklene", "commentary to article 4, para.
  3", "ILC draft conclusions on customary international law", jus cogens,
  subsequent practice, "draft articles on diplomatic protection" or on
  responsibility of international organizations, the 1966 draft articles on
  the law of treaties (travaux to the Vienna Convention), "A/56/10",
  "A/CN.4/507", "Yearbook 2001, vol. II (Part Two), p. 40", "what did the ILC
  say about". Gives an article with its commentary, by paragraph and printed
  page, with footnotes. Prefer it over recall. Do NOT use for: other UN
  documents and resolutions (un-doc); treaty status (untc); ICJ (icj).
---

# International Law Commission

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/ilc.py` (stdlib and `pdftotext`), reads the ILC's own site,
legal.un.org/ilc, live.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/ilc}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/ilc/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/ilc.py` works in `Bash`.


Run everything as `python3 {SKILL_DIR}/scripts/ilc.py <command>` in `Bash`
(the cloud sandbox). The Yearbooks are large: give the first call on one 120
seconds.

## Recipes

| User asks | Run |
|---|---|
| "ARSIWA art. 4, commentary para. 3" | `article 9_6 4 --para 3` |
| "The text of draft article 25 on State responsibility" | `article 9_6 25` |
| "What does the ILC say on opinio juris?" | `article A/73/10 9` lists that report's four, so `article A/73/10 9 --nth 2 --para 2`; or `grep A/73/10 opinio juris` |
| "Travaux to article 31 VCLT" | `article 1_1 27` (the numbers of 1966 differ), then the reports: `topic 1_1 --docs interpretation` |
| "Yearbook 2001, vol. II (Part Two), p. 40" | `page "Yearbook 2001 vol II part 2" 40 --printed` |
| "Crawford's third report" | `topic 9_6 --docs "crawford third"`, then `get`/`para` with the link or number |
| "Has the ILC worked on X?" | `topic <words>`; `topic` alone lists every topic |
| The user has the PDF | `article --file x.pdf 4`, `para --file x.pdf 12` |

## Commands

A document is a topic (`9_6`, or its words), a report (`A/56/10`), a document
(`A/CN.4/507`), a Yearbook, or a link from `topic`. Quote it if it has spaces.
A topic stands for its final text with commentaries.

- **`topic [words]`**: the topics; for one, its final texts. `--docs WORDS` lists
  its reports, comments by governments and other papers.
- **`article <document> <N>`**: the article, conclusion, principle or guideline.
  `--para 3` or `1-5` gives paragraphs of its commentary with their footnotes,
  `--full` all of it.
- **`get`**, **`para <document> 77`**, **`page <document> 34`** (`--printed` for the
  numbers on the pages), **`grep <document> <words>`**. `--lang fr` for French.

**An annual report can hold several texts,** and so several articles 1: the script
lists them, and `--nth N` chooses. Check the title before you quote. It also lists
those printed without a commentary ("State crimes", article 19 in A/51/10): read
them with `page`.

**`UNREADABLE TEXT`:** a few of the site's PDFs (customary international law 2018,
diplomatic protection 2006) hold scrambled letters. Do as the message says: the
annual report of that year prints the same text.

**In the text**, `[fn 102]` is a footnote marker, with the notes at the foot of each
page. Line-end hyphens are kept as printed ("juris-" / "diction"): join the word when
quoting. A plain `grep` in the text file can miss a phrase across lines; the
`grep` command does not.

## Using what you find

- **Article or commentary?** Say which you quote. The articles were adopted by
  the Commission, and the General Assembly usually only took note of them; they
  bind no one as such. Whether a rule is custom is another question.
- **First or second reading?** Annual reports and Yearbooks also hold provisional texts, adopted
  on first reading or by the Drafting Committee. Do not give those as final.
  `article` quotes the report's own sentence on this when it finds one, and warns
  for a Yearbook when it does not: check before you call the text final.
- **A Special Rapporteur's report** is that person's view, not the Commission's.
- **Draft numbers differ from the treaty's:** draft article 27 of 1966 became
  article 31 of the Vienna Convention.
- **Cite** the commentaries by the Yearbook or the report, with the printed page:
  *Yearbook of the International Law Commission*, 2001, vol. II (Part Two), p. 40,
  commentary to article 4, para. (3). Which pages a PDF of commentaries prints
  differs: the Yearbook's (1966, 2001; also reports taken from the Yearbook, such as
  A/56/10: `PAGE NUMBERS ARE THE YEARBOOK'S`), the report's (jus cogens 2022), or only its
  own (2026). The script says so for the last kind: take the page from the report
  then (`article A/81/10 7`), never "A/81/10, p. 11" from the separate PDF.
- **`OLD PRINT`:** Yearbooks before 1998 and the 1966 text are scans. The columns
  come out right, but letters and small footnote numbers can be misread: check a
  quotation against the page image before you give it as exact.
