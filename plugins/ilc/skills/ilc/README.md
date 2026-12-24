# ilc

Lets Claude find, read and check the work of the UN International Law Commission,
live from [legal.un.org/ilc](https://legal.un.org/ilc/):

- articles, conclusions, principles and guidelines with their commentaries, by
  article and paragraph, with footnotes and printed page,
- annual reports, Special Rapporteurs' reports and other documents, by topic,
- the Yearbook, by volume and page.

Quick test:

```bash
python3 scripts/ilc.py topic state responsibility
python3 scripts/ilc.py article 9_6 4 --para 3
```

## Good to know

- Yearbooks before 1998 are scans with recognition errors. Claude checks
  quotations from them against the image of the page.
- A few of the site's PDFs have unreadable text. Claude then uses the annual
  report of the same year, which prints the same text.
- There is no full-text search across documents.
- The UN allows downloads for personal, non-commercial use. The skill fetches at
  most 40 documents an hour.
- Zotero export is not covered yet.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$ILC_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `ilc` and click
**Install**.

**Alternative, as a skill zip:** download `ilc.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`un-doc` for other UN documents, `icj` for the International Court of Justice,
`untc` for treaties and their status.
