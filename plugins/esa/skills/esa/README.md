# esa

Lets Claude find and read the documents of the EFTA Surveillance Authority (ESA),
live from [eftasurv.int](https://www.eftasurv.int/):

- the public document database: College decisions, letters of formal notice,
  reasoned opinions, closures and correspondence, 1994 to now,
- all documents in one case, in order of date,
- the state aid register, with OJ references and EFTA Court cases,
- ESA's state aid guidelines, with the way to each text,
- the competition cases that ESA presents on its site,
- the implementation status of EEA acts in Norway, Iceland and Liechtenstein,
- paragraphs and pages on request ("para. 40 of decision 160/22/COL").

Quick test:

```bash
python3 scripts/esa.py decision 068/25/COL
python3 scripts/esa.py find --type reasoned-opinion --country NO --since 2025
python3 scripts/esa.py para 160/22/COL 99-100
python3 scripts/esa.py acts 32004L0038
python3 scripts/esa.py guidelines regional
```

## Good to know

- ESA's site searches titles and case names, not the text of the documents. So
  does the skill.
- The database holds what ESA has published or released after requests for
  access. A document that is missing may still exist, and you can ask ESA for it.
- Many documents are letters *to* ESA, from governments and complainants. The
  skill marks them, so that they are not cited as ESA's view.
- The implementation status is what the States have notified, not ESA's
  assessment of whether the implementation is right.
- Many guidelines, and some decisions, are only in the Official Journal. Claude reads those with
  the `eurlex` skill and its MCP server (version 2.7.0 or newer), if you have installed them.
- Zotero export is not covered yet.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$ESA_CACHE_DIR` if set, else in the
user's cache folder; `cache` shows where.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `esa` and click
**Install**.

**Alternative, as a skill zip:** download `esa.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`efta-court` for the EFTA Court, `eea-lex` for whether an EU act is part of the
EEA Agreement, `eurlex` for the EU act itself, `lovdata-api` for Norwegian law.
