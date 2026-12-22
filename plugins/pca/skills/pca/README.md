# pca

Lets Claude find, read and search the cases of the Permanent Court of
Arbitration (PCA), live from [pca-cpa.org](https://pca-cpa.org/en/cases/):

- the public cases, inter-state, investor-state and contract-based, pending and
  concluded, with parties, treaty, rules, arbitrators, counsel and dates,
- awards, procedural orders, separate opinions, pleadings and transcripts,
- paragraphs and pages on request ("para. 278 of the *South China Sea* award"),
- full-text search through the PCA's own document search, with passages and
  paragraph numbers.

Quick test:

```bash
python3 scripts/pca.py cases --pending --type inter-state
python3 scripts/pca.py case 2014-02
python3 scripts/pca.py para 2014-02 197-198 --match merits
python3 scripts/pca.py search historic rights --excerpts 2
```

## Good to know

- **For research, not for bulk downloads.** The PCA asks automated tools to
  leave its document downloads and search alone (robots.txt). The skill uses
  them for single lookups only: Claude declines requests to download whole
  groups of cases, and the script stops at 40 documents an hour.
- The PCA lists a case only when the parties allow it, and many listed cases
  have no published documents. A case that is missing may still exist.
- The PCA's document search is sometimes out of order. Claude then says so, and
  can search the documents of a case one at a time instead.
- The search finds exact words only: accents count, and singular and plural are
  different words.
- If the site refuses the script, download the PDF yourself and give it to
  Claude, which can read it the same way.
- Zotero export is not covered yet.
- The PCA's content is under its copyright and may not be used commercially
  without permission.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$PCA_CACHE_DIR` if set, else in the
user's cache folder; `status` shows where.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `pca` and click
**Install**.

**Alternative, as a skill zip:** download `pca.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`icsid` for investment cases at ICSID, `unriaa` for the UN's *Reports of International Arbitral Awards*, `itlos` for
the Law of the Sea Tribunal, `icj` for the International Court of Justice.
