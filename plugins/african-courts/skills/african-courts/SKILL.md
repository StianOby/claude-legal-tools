---
name: african-courts
description: |
  Use whenever the user needs the case law of the African Court on Human and
  Peoples' Rights (AfCHPR, Cour africaine, Den afrikanske
  menneskerettsdomstolen, african-court.org), the ECOWAS Community Court of
  Justice (ECOWAS Court, CCJ, CEDEAO) or the East African Court of Justice
  (EACJ, eacj.org), and the COMESA Court of Justice: judgments, rulings, advisory opinions, provisional
  measures, separate opinions. Triggers: "Application No. 006/2012",
  "ECW/CCJ/JUD/06/08", "EACJ Reference No. 1 of 2007", a case name (Ogiek,
  Ajavon, Ally Rajabu, Hadijatou Mani Koraou, SERAP v. Nigeria, Katabazi,
  Polytol), "the African Charter, Article 7", "African Court
  on the death penalty", "EAC Treaty, Article 6(d)". Gives search by words,
  article, finding, subject and State, paragraphs with footnotes, who said
  what, and which language is authoritative. Prefer it over recall. Do NOT use
  for: the African Commission's decisions; the Inter-American Court (iacthr);
  the European Court (hudoc); UN treaty bodies (un-doc); the ICJ (icj).
---

# African Court, ECOWAS Court, East African Court and COMESA Court

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/african_courts.py` (stdlib and `pdftotext`). The African Court is read live from its own database. IHRDA, an NGO, has a Case Law Analyser that searches the full text of these two and is the only source for the ECOWAS Court. The East African Court of Justice (EACJ) and the COMESA Court are read from their own sites.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/african-courts}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/african-courts/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill (then a path such as `/mnt/skills/...` is right), provided that `ls <it>/scripts/african_courts.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/african_courts.py <command>` in `Bash` (the
cloud sandbox). The first call that needs a court's list fetches it, and the first EACJ `case` by number takes over
two minutes: give both 170 seconds.

## Recipes

| User asks | Run |
|---|---|
| "The Ogiek case, on Article 21" | `search Ogiek --court african`, then with the id it shows: `grep 5 indigenous`, `para 5 103-113` |
| "Ally Rajabu, para. 98" | `para "007/2015" 98` |
| "African Court on the mandatory death penalty" | `search mandatory death penalty` (without `--phrase`), then `--phrase` with two or three other wordings, then `grep` and `para` in each hit |
| "Violations of Article 7 by Tanzania" | `search --article 7 --finding violation --state Tanzania` |
| "ECOWAS Court on slavery" | `search --phrase slavery --court ecowas` |
| "Koraou v. Niger" | `case Koraou`, then `para "ECW/CCJ/JUD/06/08" 75-89` |
| "The East African Court on the rule of law" | `search rule of law --court eacj` (with `--state Uganda`), then other words for the subject, then `case <id>`, then the judgment |
| "Katabazi" | `case Katabazi`, then `page "EACJ Reference No. 1 of 2007" 14-23` (three entries: the taxation of costs, and the judgment twice; the number picks the right one) |
| "The COMESA Court in Polytol" | `case Polytol`, then `get <id>` |
| "COMESA Court cases on Mauritius" | `search --state Mauritius --court comesa` |
| "Advisory opinions on elections" | `search --type advisory` |
| The user has the PDF | `para --file x.pdf 12` |

## Commands

Name a document by its number in quotation marks, `"007/2015"`, `"ECW/CCJ/JUD/06/08"` or `"EACJ Reference
No. 1 of 2007"` (always with EACJ: "Application No. 16 of 2020" alone is the African Court's), or by the
id that `case` and `search` show. A case with several decisions gives a list: choose by the id.

- **`case <number or name>`**: parties, status, articles and findings, every decision
  and separate opinion with its languages. The names are the applicants': "Ogiek" and
  other popular names are not there, so `search` for them. An application for review
  or interpretation has a number of its own; `case` lists it under the same applicant.
- **`search <words>`**: the full text of the African Court and the ECOWAS Court, through IHRDA,
  and the EACJ's case pages. All words are required, but common ones ("of", "de") are left out;
  `--phrase "..."` takes exact words (it can be repeated); `OR` and `NOT` work. `--state`,
  `--since`, `--until` (`2018` or `2018-06-30`), `--court african|ecowas|eacj|comesa`, `--sort date`, `--page 2`.
  `--lang fr` or `pt` searches the French or Portuguese texts, with words in that language.
- **`search` without words**: the databases' own data. `--article 7` (of the African
  Charter), `--finding violation|none|undecided`, `--subject "fair trial"`, `--type
  judgment|provisional|advisory`, `--state`, `--since`, `--until`. The EACJ can only be filtered by
  State, dates, `--division first|appeal` and the site's keywords (`--subject "rule of law"`); `--pending` lists its cases without a date of delivery.
- **`get`**: the text file, the paragraph range, and whose words stand where.
- **`para "007/2015" 98-101`**, **`page`**, **`grep "007/2015" <words>`**. `--part 2`
  reads the next run of numbers from 1.
- **`--lang fr|pt|ar`** on these reads the version in that language.

A plain `grep` in the text file can miss a phrase across lines; the `grep` command
does not.

## What a search does not see

- **IHRDA lacks many of the African Court's decisions,** above all from 2020 to 2022. Every
  text search ends with NOT SEARCHED and the number: tell the user. `--unsearched` lists
  them. For a complete answer, narrow it with `--state` or dates and `grep` those too, within
  the 40 documents an hour.
- **ECOWAS:** IHRDA's list is not the Court's own. The text of nearly all decisions after 2022 is
  not searchable, since they are scans. Search them by `--article`, `--subject` and `--state`
  as well, and say that the text was not searched.
- **IHRDA has only the press summary** of the 2026 judgments against Tanzania. Such hits are marked, and
  counted under NOT SEARCHED.
- **A hit is not yet a case on the subject.** The words can stand far apart in a document ("à peine" and "mort"), so never give the
  number of hits as the number of cases.
- **A phrase misses other wordings.** The leading case on the mandatory death penalty, *Ally Rajabu*, says
  "mandatory imposition of the death penalty". Search the words without `--phrase` first, then two
  or three phrases.
- **Tags miss cases too.** Some judgments that find a violation of an article are tagged "none" or
  "undecided". The output says how many others are tagged with the article.
- **EACJ:** no search sees the judgments themselves, only the title, the site's own summary and its
  keywords, which many cases lack. For common words the site cuts its hits off, and the output says so. So search a subject with
  several words (for the rule of law also `contempt`, `infringement`, `independence of the judiciary`), and open `case`
  on what looks central. For one State, `search --court eacj --state Uganda` without words lists every case (*Mohochi*, on
  Articles 6(d) and 7(2), is found only so): go through all its pages when the answer must be complete. "The EACJ has not said anything on X" can never be concluded.
  Its list gives no number for most decided cases: when a number is not found, search the parties.
- **"All cases on X":** use both ways, words and tags. Then plan for the limit of 40 documents an hour, where each PDF counts, in all courts and in each
  language, but `case` and `search` do not: first the operative part of the tagged judgments, then those
  under `--unsearched` (alone or with `--state` and dates), then the other findings. When the limit stops
  you, say which decisions you did not check.
- Never say that a decision does not exist because a search did not find it.

## Using what you find

- **IHRDA is for finding.** Its excerpts, page numbers and summaries are not for quoting:
  read the African Court's own PDF with `para`. For the ECOWAS Court, IHRDA's copy is all there
  is: say where the text is from, and ask the user to compare an exact quotation with the
  Court's PDF.
- **A finding or a remark?** A court can repeat a view in its reasoning without a finding in the case: three judgments
  against Tanzania (ids 522, 537, 543) say that the mandatory death penalty violates the right to life, but find no such violation in
  the operative part. Keep the two apart. A search hit is never enough: open each decision before you list it.
- **The COMESA Court:** a list of some 40 decisions, mostly on trade and staff. Only names and numbers can be searched,
  with `--state` (either party) and years, and most are scans. One party can be spelt in several ways (Agiliss, Agillis): the output
  marks SPELT OTHERWISE.
- **The EACJ's date, names and labels** can be wrong or misspelt: take them from page 1 of the PDF, also whether it is a judgment, a
  ruling or an order.
- **The EACJ's summary and verdict** are the site's texts. They help you choose a case and find the place, but
  quote the judgment. A case can stand there two or three times (the reference, an appeal, the taxation of costs, or the
  same judgment twice): open the one you mean. Its judgments since about 2015 are nearly all scans.
- **Tags are not findings.** The African Court says that its tags for articles and
  subjects are provisional and under review, and those of ECOWAS decisions are IHRDA's. Many
  decisions have none. Confirm a violation in the operative part before you state it. If the
  operative part and the reasoning disagree (*Reuben Juma*, 015/2017, para. 94 and para. 119 (vii)), compare
  with the other language and report both.
- **THE PARTIES ARE DOUBTFUL, CHECK THE DOCUMENT:** the list and the file disagree. Take the parties and
  the number from the PDF's first page, and never from the list.
- **TEXT INSERTED BY IHRDA** (in *Koraou*, for one): lines that begin with "×" hold articles that IHRDA
  added. They are not the judgment. Quote from the scan of the signed judgment where there is one.
- **Whose words are they?** Judgments of the African Court from about 2018 on set out what
  the parties submit under each heading, then a line "***", then the Court's reasoning. `get`,
  `para` and `grep` say on which side a paragraph stands. Where they say nothing, and in all older and
  ECOWAS judgments, read the paragraph and those around it before you call it the Court's.
- **The operative part** of an African Court judgment is its last numbered paragraph, with
  roman numerals: cite "para. 171 (iii)". Look at who voted for what.
- **Separate opinions** are the judge's own. Name the judge when you quote one. The list can
  lack one: the last page of the decision names those appended.
- **Which language?** LANGUAGE in the output is the judgment's own words on which text is
  authoritative; it is often the French one. Then an English quotation is from a version that is
  not authoritative: say so where the wording matters, and compare with `--lang fr`. When no clause
  was recognised, look at the last page as an image: a stamp can cover it.
- **MACHINE-READ SCAN:** most African Court judgments before 2020. Letters are misread ("1g7" for
  197), above all in footnotes and document symbols, and paragraph numbers missing. Look at the page before you quote it, and correct only what the page shows:
  `pdftoppm -r 110 -png -f N -l N <pdf> page`.
- **SCAN WITHOUT TEXT:** read the pages as images in the same way. Begin with the first pages and
  the last ones (the operative part), and tell the user which pages you read. For a long one, find the place
  with OCR (`tesseract page-07.png - -l fra`, if `tesseract --list-langs` has the language), then quote
  from the image, not from the OCR.
- **Italics are not shown.** Look at the page, or say that they are left out.
- **What followed?** Look in `case` for a later judgment on reparations, an application for review or
  interpretation, and an order on compliance.
- **Cite** the African Court: *African Commission on Human and Peoples' Rights v. Republic of
  Kenya* (Merits), AfCHPR, Application No. 006/2012, Judgment of 26 May 2017, para. 107. The ECOWAS
  Court: *Hadijatou Mani Koraou v. Republic of Niger*, ECOWAS Court of Justice, Judgment No.
  ECW/CCJ/JUD/06/08 of 27 October 2008, para. 75. The EACJ: *James Katabazi and 21 Others v. Secretary
  General of the East African Community and Attorney General of Uganda*, EACJ, Reference No. 1 of 2007, Judgment of
  1 November 2007, p. 16 (older judgments have no paragraph numbers); name the division, First Instance or
  Appellate. Take the parties' names from the first
  page. An advisory opinion can have the same number as a case: say which it is.
- **The sites:** never fetch from courtecowas.org or africanlii.org. Their robots.txt asks
  Claude's crawlers to stay away. Give the user the link instead.
- **The African Commission** is another body, and its decisions are not here. For them give the
  user <https://achpr.au.int/en/category/decisions-communications>.
