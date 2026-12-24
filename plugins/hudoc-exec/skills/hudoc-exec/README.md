# hudoc-exec

Lets Claude find out what happened after a judgment of the European Court of
Human Rights, live from [HUDOC-EXEC](https://hudoc.exec.coe.int/), the Council of
Europe's database on the execution of judgments:

- whether a case is pending or closed, how it is supervised, and which group it
  belongs to,
- the case's whole file in date order: action plans and reports, communications
  from applicants, NGOs and national human rights institutions, the Committee of
  Ministers' decisions, the Secretariat's notes and memoranda,
- lists of cases by State, status or theme ("pending judgments against Norway"),
- full-text search in the documents,
- paragraphs and pages on request ("para. 3 of CM/Del/Dec(2025)1537/H46-24").

Quick test:

```bash
python3 scripts/hudoc_exec.py cases --state Norway --pending
python3 scripts/hudoc_exec.py case "Strand Lobben"
python3 scripts/hudoc_exec.py para "CM/Del/Dec(2025)1537/H46-24" 2
```

## Good to know

- Action plans give the State's view, and communications the sender's. Only
  decisions and resolutions are the Committee's. The skill marks each document.
- Most documents in a group of cases are filed under the leading case. The skill
  follows the link from a repetitive case.
- The text of the Committee's resolutions is in HUDOC: use the `hudoc` skill.
- Many documents exist in English or in French only.
- Zotero export is not covered yet.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$HUDOC_EXEC_CACHE_DIR` if set, else in the
user's cache folder; `cache` shows where.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `hudoc-exec` and
click **Install**.

**Alternative, as a skill zip:** download `hudoc-exec.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`hudoc` for the judgments and the resolutions, `ets` for the Convention and other
Council of Europe treaties, `lovdata-pro` for Norwegian case law that follows up a
judgment.

## Credits

How to query the database was learned from
[echr-py](https://github.com/niccoloridi/echr-py) by Niccolò Ridi (MIT). No code
is taken from it.
