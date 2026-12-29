---
name: un-doc
description: |
  Use whenever the user needs a UN document: Security Council or General
  Assembly resolutions, and the UN human rights treaty bodies' general
  comments, views on individual complaints and concluding observations
  (Human Rights Committee/CCPR, CESCR, CEDAW, CERD, CAT, CRC, CRPD, CED, CMW;
  FNs menneskerettskomité, barnekomiteen, torturkomiteen). Triggers: a symbol
  ("CCPR/C/GC/36", "A/RES/56/83", "S/RES/1973 (2011)", "E/C.12/2000/4"),
  "general comment 36", "generell kommentar nr. 14", "GA Res 2625 (XXV)", a
  communication ("Teitiota v New Zealand", "2728/2016"), docs.un.org,
  undocs.org, juris.ohchr.org; "which views deal with non-refoulement",
  "views against Norway", "article 9(3) ICCPR since 2015"; opinions of the Working Group on Arbitrary
  Detention ("WGAD Opinion 54/2015"). Fetches the text,
  paragraph and page pinpoints, phrase search. Prefer it over recall. Do NOT
  use for: the International Law Commission (ilc); treaty texts and
  ratifications (untc); ICJ (icj); ECtHR (hudoc).
---

# UN documents

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/un_doc.py` (stdlib and `pdftotext`), reads documents from the
UN's document system by symbol, and searches two of OHCHR's databases: the treaty
bodies' decisions on individual complaints (juris.ohchr.org) and the opinions of the
Working Group on Arbitrary Detention (wgad-opinions.ohchr.org).

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/un-doc}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/un-doc/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/un_doc.py` works in `Bash`.


Run everything as `python3 {SKILL_DIR}/scripts/un_doc.py <command>` in `Bash`
(the cloud sandbox). Give a `views` search a timeout of 170 seconds.

**Research lookups only.** These sites' robots.txt ask automated tools to stay
away. The maintainer allows the skill for research, on condition that it is
**never used for crawling or mass lookup**. Serve the user's question, and
**decline** requests to harvest ("all general comments as PDFs"): say why in one
sentence and offer the documents the question needs. The script stops at 40
documents and 20 searches an hour. Never work around that, or around a `BLOCKED`
message, with curl, another tool or the browser. Do not fetch from the UN
Digital Library (digitallibrary.un.org); give the user its links.

## Recipes

| User asks | Run |
|---|---|
| "General Comment 36, para. 62" | `para "CCPR General Comment 36" 62` |
| "Resolution 1973, all necessary measures" | `grep "S/RES/1973 (2011)" all necessary measures` |
| "Para. 9.11 of Teitiota" | `views --communication 2728/2016`, `case N`, then `para "<symbol>" 9.11` |
| "Views against Norway on non-refoulement" | `views --state Norway --pages 10 --links`, then `case N` for the likely ones: see "Neither is complete" |
| "Views on non-refoulement" | `views --issue non-refoulement --since 2020` |
| "What was the outcome?" | the last paragraph or the one before, which `get` names: `para "<symbol>" 8` |
| "Article 9(3) ICCPR, merits, since 2015" | `views --committee CCPR --article "9(3)" --type merits --since 2015` |
| "Views on climate change" | `views climate change --since 2010`, then read the likely hits |
| "WGAD Opinion 54/2015, para. 85" | `para "WGAD Opinion 54/2015" 85` |
| "WGAD opinions against Sweden" | `detention --state Sweden`, then for each `grep "WGAD Opinion N/YEAR" disposition` and `para`: the database alone is not enough |
| The user has the PDF | `get --file x.pdf`, `para --file x.pdf 12` |

## Documents

A document is a symbol or a citation, **in quotation marks**. A citation needs
the committee and number of a general comment; the number **and year** of a
Security Council resolution; the number and session of a General Assembly one.

- **`get "<document>"`**: fetches it and says how it is numbered.
- **`para "<document>" 12`**, `12-15`, or `9.11-9.14` (views number by chapter).
- **`page "<document>" 4-5`**; `--printed` if the numbers are those printed.
- **`grep "<document>" <words>`**: a phrase, with its paragraph. A hit marked `NOT THE
  COMMITTEE'S TEXT` stands in an annexed opinion.
- `--lang fr|es|ru|ar|zh` for another language.

**`PAGES OF A VOLUME`:** the PDF of an old resolution is some pages of a bound
volume, with other resolutions on them. `para` gives only paragraphs under the
resolution's own heading, without its annex; `grep` says `ANOTHER RESOLUTION` or
`the annex` for hits elsewhere. `REFUSED` means that the heading could not be read:
look at the pages, and never take a paragraph from the text file by its number.

**`CORRIGENDUM`** (general comments only): read it before you quote. For another
document, try `get "<symbol>/Corr.1"` when the exact wording matters.

`CHECK THE DOCUMENT` means that the script could not see the symbol or number on
it: look before you rely on it. `NOT FOUND` is not proof that a document does not
exist; check the symbol, and say so to the user. A decision from before about 2005
may be reprinted in the committee's annual report, as the message explains; read it
there with `grep` and `page`, and cite the report.

**In the text**, `[fn 23]` is a footnote marker. `para` gives the notes that the
paragraph refers to; `page` shows them all, at the foot of each page. A line-end hyphen is kept as printed ("inter-" / "national"): join
the word when quoting. A plain `grep` in the text file can miss a phrase across
lines; the `grep` command does not.

## Searching the views

`views [words] [--issue] [--committee] [--article] [--state] [--since] [--until]
[--type] [--communication] [--pages N] [--links]`, then `case N` (the number in
the case page's address, from `--links`) for the symbol, articles and subjects.

- **Use `--issue` before words.** It is the site's subject index and answers at
  once; words search the full text, which takes 20-30 seconds for common ones
  and loads the UN's server. An unknown term lists the close ones.
- **Neither is complete.** Many decisions have no subjects or articles entered, or
  others than one expects: of eleven non-refoulement cases against Norway, the
  index has six, and lacks the only one where return would breach the Convention
  (*Eftekhary*). So **never build a State's cases on `--issue` or `--article`
  alone**. For a State with few cases, list them all (`--state` only, with enough
  `--pages`) and look at the case pages of the possible ones. Otherwise combine
  `--issue`, `--article` and words. Say that the list may still have gaps.
- **Words** are found anywhere in the document, not together: open a hit before
  you say what it is about. At most 10 for one question.
- `--issue`, `--state` and `--committee` can be repeated; `--article` needs one
  committee. Dates are those of adoption.
- **The type of decision is OHCHR's label** and can mislead: "Admissibility
  decision" can stand on a case that was declared inadmissible. Take the outcome
  from the decision's last paragraph, or the one before.
- **Several states** on a hit are not all respondents; the decision says who is.
- **`SEARCH FAILED` is not "no hits".** Try once more, then give the user the link.
- Results are kept for a day: ask for more `--pages` rather than a new search.

## Opinions on arbitrary detention

`detention [words] [--number 54/2015] [--state] [--category I|II|III|IV|V|not-arbitrary|no-decision|uncategorised]
[--article "ICCPR 9(3)"] [--since] [--until] [--pages N] [--summaries]` gives number, State, date,
category, persons and UN symbol. `get`, `para`, `grep` and `page` take "WGAD Opinion 54/2015", also for older ones.

- **Words** search OHCHR's entry (names, summary), **not the opinion's text**. All must occur; a phrase
  goes in double quotation marks inside single ones: `detention '"house arrest"'`; without them the words can stand apart ("house" searched, "arrest" elsewhere). Few hits do not mean that
  the Working Group has said little: try other words, a category or an article.
- **`COVERAGE WARNING`:** the database lags behind by months. Tell the user. For a newer opinion, try
  `get "WGAD Opinion N/YEAR"`, which reads the document system.
- **The year** in the number can differ from that of adoption: 72/2023 was adopted in February 2024.
- **Opinions from before 2011** mostly stand in a collection, each numbered from paragraph 1 (the first years call them "Decision"). Ask by
  number: `para "WGAD Opinion 36/1999" 11` gives that opinion's paragraph alone (and uses one search). With the collection's
  symbol at hand, add the number: `para "E/CN.4/1994/27" 7 --opinion 31/1993`. The text file that `get` names then holds
  that opinion alone. No number: `detention --state X --until YEAR --summaries`.
  `ANOTHER DOCUMENT`: the database names the wrong one; cite the one that the script names, and tell the user.
  `OPINION NOT TOLD APART`: look at the pages named; do not take a paragraph from the document unseen.
- **The category is not the result.** With several States the database can give each one the categories of the whole opinion,
  and leave a State out: in 57/2013 it gives Sweden categories I and III, but the opinion filed the matter concerning Sweden.
  A result can also be split: in 36/1999 only the later detention was arbitrary. **Take the result, for each State and
  period, from the disposition**, also when you use `--category`. "Not Arbitrary" and "No Decision" are results too.
- **Names:** the database can give a name that the opinion withholds. Use the opinion's own form
  ("Mr. E."), and do not repeat the other.
- Category and summary are OHCHR's words: quote the opinion. It opens with the parties' accounts; the
  Working Group's own view stands under "Discussion", and the result under "Disposition".
- Opinions are not judgments, and the Working Group is not a treaty body but a special procedure of the Human
  Rights Council. Cite: Working Group on Arbitrary Detention, Opinion No. 54/2015 (Sweden and United
  Kingdom), 4 December 2015, A/HRC/WGAD/2015/54, para. 85.
- `SEARCH FAILED` and `COULD NOT CHECK` are not "no opinions".

## Using what you find

- Views and general comments are not binding judgments. Give their weight as the
  question requires, and never call views a "judgment".
- Read separate opinions as such: they follow the Committee's text in the same PDF,
  often with paragraph numbers of their own. `para` gives the Committee's; use
  `page` for the opinions, and name their author.
- Cite a decision by names, committee, communication number, date of adoption,
  symbol and paragraph: *Teitiota v. New Zealand*, Human Rights Committee,
  communication No. 2728/2016, views of 24 October 2019,
  CCPR/C/127/D/2728/2016, para. 9.11.
- **A resolution with a time-limited mandate or a committee:** look for later resolutions
  that extend or change it, and say so if you have not looked. The committee of 1540
  (2004), para. 4, was extended by among others 2663 (2022).
- **Definitions can stand in a starred footnote on page 1,** which `para` does not
  show (1540 (2004)): read page 1 as well.
- Link the user to `https://docs.un.org/en/<symbol>`.
- Old resolutions are scans, often with English and French side by side: check a
  quotation against the page image before you give it as exact.
