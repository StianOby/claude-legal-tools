---
name: iacthr
description: |
  Use whenever the user needs the case law of the Inter-American Court of
  Human Rights (IACtHR, IACHR Court, Corte IDH, Corte Interamericana de
  Derechos Humanos, Den interamerikanske menneskerettsdomstolen,
  corteidh.or.cr): judgments (Series C), advisory opinions (Series A),
  provisional measures, orders on compliance, separate opinions. Triggers:
  "Series C No. 172", "OC-23/17", "OC-32/25", a case name (Saramaka v.
  Suriname, Velásquez Rodríguez, Atala Riffo, Lhaka Honhat, Street Children),
  "the American Convention, Article 21", "the Inter-American Court on climate,
  indigenous peoples, forced disappearance, amnesties", "control de
  convencionalidad". Gives full-text search (in Spanish), paragraphs with
  footnotes in Spanish or English, who said what, and what followed the
  judgment. Prefer it over recall. Do NOT use for: reports and precautionary
  measures of the Inter-American Commission (another body); the European Court
  (hudoc); the African Court; UN treaty bodies (un-doc); the ICJ (icj).
---

# Inter-American Court of Human Rights

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/iacthr.py` (stdlib and `pdftotext`), reads the Court's own case-law database live, and its English PDFs.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/iacthr}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/iacthr/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/iacthr.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/iacthr.py <command>` in `Bash` (the
cloud sandbox). Give the first call on a long decision 170 seconds.

**The database is in Spanish.** Search in Spanish. The Court's English versions are
PDFs, read with `--lang en`; not every decision has one.

## Recipes

| User asks | Run |
|---|---|
| "Saramaka v. Suriname, para. 134" | `case Saramaka`, then `para "C 172" 134 --lang en` |
| "What did OC-32/25 say about the right to a healthy climate?" | `grep "OC-32/25" clima sano`, then `para "OC-32/25" 300-303` |
| "Cases on free, prior and informed consent" | several searches, see "A list of cases on a subject" |
| "Judgments against Brazil since 2020" | `search --type judgment --state Brazil --since 2020 --sort date` |
| "Has Suriname complied with Saramaka?" | `case "C 172"`, then `get` the newest order on compliance and read its operative part (`--part`) |
| "Judge Vio Grossi's opinion in Lhaka Honhat" | `case "C 400"` gives its id, then `get 883977847` |
| The user has the PDF | `para --file x.pdf 12` |

## Commands

Name a document `"C 172"` (or "Series C No. 172"), `"OC-23/17"`, or by the id that
`case` and `search` show. Put it in quotation marks.

- **`case <number or name>`**: with a number, the decision's date, State,
  separate opinions, official summary, and the case's other documents:
  interpretation, compliance, provisional measures. With a name, all documents that
  have it in the title. The titles are in Spanish and use the victims' names: one
  surname is safest. A popular name may be missing ("Street Children" is Villagrán Morales).
  The judges it names are not the bench: that is on the decision's first page (`page "C 63" 1`).
- **`search <words>`**: the full text. `--type judgment|advisory|provisional|compliance`,
  `--state`, `--since`, `--until` (`2018` or `2018-06-30`), `--title`, `--sort
  score|date|date_asc`, `--page 2`. All the words are required; `--phrase "..."` takes exact
  words (it can be repeated); `OR` and `NOT` work. Accents make no difference, but
  singular and plural do: try both. It gives no excerpts, so go on with `grep`.
- **`get`**: the text file, the paragraph range and the sections.
- **`para "C 400" 201-203`**, **`page "C 400" 71`**, **`grep "C 400" <words>`**. A document
  has several runs of numbers from 1, and `get` lists them with what each is. In a judgment
  or opinion: the paragraphs, then the operative paragraphs (puntos resolutivos, `--part 2`),
  then separate opinions. In an order: the preamble (Visto, `--part 1`), the reasoning
  (Considerando, read without `--part`), the operative paragraphs (`--part 3`). Say which
  when you cite: "operative para. 5", "considerando 32".
- **`--lang en`**: the Court's English PDF. **`--pdf`**: its Spanish PDF.

**A list of cases on a subject.** One phrase never finds them all, since the Court varies its
words. For consent, search at least `--phrase "consentimiento libre, previo e informado"`,
`"consentimiento previo, libre e informado"`, `"consentimiento libre e informado"`, `"consulta previa, libre e
informada"`, each with `--type judgment`. Then `grep` every hit and sort it by who speaks and
on what: the words can stand in a party's argument, a footnote or a separate opinion, or
concern something else (consent to sterilisation, not indigenous land). Tell the user which
phrases you searched, and that the list may lack cases.

A plain `grep` in the text file can miss a phrase across lines; the `grep` command
does not.

## Using what you find

- **Whose words are they?** The Court sets out what the Commission, the
  representatives and the State argued before it decides. `get` and `para` name the
  section: quote only "Consideraciones de la Corte" ("Considerations of the Court")
  as the Court's, and check in the paragraph itself: also there, and in the reasoning of an
  order, the Court reports what the State, the representatives or the Commission said. A
  paragraph that the script puts in no section can be anyone's words: read it before you quote.
- **Separate opinions** (votos) are the judge's own. Name the judge when you quote one.
- **The official summary** (Resumen) is not the judgment. Cite the judgment.
- **Which language?** `--lang en` for an English quotation. When there is no English
  text, quote the Spanish and mark any translation as your own. The paragraph numbers
  nearly always agree between the languages, the pages do not. "LANGUAGE" in the script's
  output is the decision's own words on its languages: in *Saramaka* the English text is
  the authentic one, so there the database's Spanish is a translation. "In the Spanish language" means that
  Spanish is the original. Without a LANGUAGE line, do not say which text is authentic:
  see whether the other version states it (`--pdf`, `--lang en`). Orders often say nothing of
  it: leave the question open.
- **When the script cannot get the English PDF,** that does not show that there is none.
  Give the user the link: it opens in their browser. If they download it, read it with
  `--file`. Never fetch it by another route, and never write an "official" English text
  from memory.
- **An exact quotation from the database:** compare it with the Court's PDF (`--pdf`)
  first. In links to other cases the database sometimes lacks a space ("SerieC"). A few
  documents have garbled passages, which the script reports. Only Series A and C can be
  compared: for an order (compliance, provisional measures) `--pdf` and `--lang en` do not
  work, so quote the database, say that it was not compared with the Court's PDF, and give the link.
- **Italics are not shown.** Look at the page of the PDF
  (`pdftoppm -r 110 -png -f N -l N`), or say that they are left out.
- **What followed?** Before relying on a judgment, look in `case` for a later judgment
  of interpretation and, on reparations, the orders on compliance. Corrections
  (Rectificación) are listed there too.
- **Dates** in the lists are from the titles. `--since` and `--until` go by the database's
  own dates, which are sometimes wrong or missing, so do not rest a complete list on them alone.
- **What the database lacks:** a few judgments, and the newest can come months late.
  Never say that a judgment does not exist because it is not there.
- **Cite** as the Court does. English: I/A Court H.R., *Case of the Saramaka People v.
  Suriname*, Preliminary Objections, Merits, Reparations, and Costs, Judgment of November 28,
  2007, Series C No. 172, para. 134. Take the English name from the English PDF's
  first page. Spanish: the title that the script prints, with "párr. 134".
  An order: I/A Court H.R., *Case of the Saramaka People v. Suriname*, Monitoring Compliance with
  Judgment, Order of the Court of September 26, 2018, considerando 32 (or "Visto 3", "operative
  para. 1"); in Spanish "Considerando 27", "Visto 3", "punto resolutivo 1". Orders by the
  President alone say so in the title.
- **The Inter-American Commission** is another body, and its reports are not here. For
  them give the user <https://www.oas.org/en/iachr/>.
