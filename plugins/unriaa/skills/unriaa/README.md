# unriaa

Lets Claude find, read and check awards in the UN's *Reports of International
Arbitral Awards* (UNRIAA or RIAA), live from
[legal.un.org/riaa](https://legal.un.org/riaa/):

- awards by title, party or citation, in all volumes online (I-XXXIV),
- what a reference such as "2 RIAA 829, 838" points to, and what the page says,
- text by printed page, and by paragraph where the award has numbered ones,
- every award the UN lists for a State.

Quick test:

```bash
python3 scripts/unriaa.py find palmas
python3 scripts/unriaa.py cite "2 RIAA 829, 838"
python3 scripts/unriaa.py page II 838
python3 scripts/unriaa.py party Norway
```

## Good to know

- **No full-text search yet.** The UN's own search is out of service, so Claude
  can search titles, but cannot find "all awards that discuss X". It will be
  added when the UN's search is back.
- Volumes I-XXIII are scans with recognition errors. Claude checks quotations
  from them against the image of the page.
- The Reports hold decisions between States and of claims commissions, not
  investor-state awards, and are some years behind. For cases at the Permanent
  Court of Arbitration, use the `pca` skill.
- The UN allows downloads for personal, non-commercial use.
- Zotero export is not covered yet.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$UNRIAA_CACHE_DIR` if set, else in the
user's cache folder; `status` shows where. After 60 PDFs in an hour the skill
asks before fetching more.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `unriaa` and click
**Install**.

**Alternative, as a skill zip:** download `unriaa.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`pca` for cases at the Permanent Court of Arbitration, `icj` for the
International Court of Justice, `itlos` for the Law of the Sea Tribunal.
