# iacthr

Lets Claude find, read and check the case law of the Inter-American Court of Human
Rights, live from the Court's own
[case-law database](https://jurisprudencia.corteidh.or.cr):

- judgments (Series C), advisory opinions (Series A), orders on provisional measures
  and on compliance, separate opinions and official summaries,
- full-text search in Spanish, by type, State and date,
- a case's documents in one list, with what followed the judgment,
- paragraphs with their footnotes, and whether they stand under the parties'
  arguments or the Court's considerations,
- the Court's English PDFs, where they can be fetched.

Quick test:

```bash
python3 scripts/iacthr.py case Saramaka
python3 scripts/iacthr.py para "C 172" 134 --lang en
```

## Good to know

- The database is in Spanish, so Claude searches in Spanish.
- The Court's website sometimes asks for a browser before it gives out a PDF. Claude
  then gives you the link: open it, download the file, and Claude can read it.
- The database lacks a few judgments, and new ones can take months to appear.
- Its text can lack a word or a space in citations of other cases. For an exact
  quotation Claude compares with the Court's PDF.
- The Inter-American Commission's reports are not covered.
- The skill fetches at most 40 documents an hour.
- Zotero export is not covered.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$IACTHR_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `iacthr` and click
**Install**.

**Alternative, as a skill zip:** download `iacthr.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`hudoc` for the European Court of Human Rights, `un-doc` for the UN treaty bodies,
`icj` for the International Court of Justice.
