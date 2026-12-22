# icsid

Lets Claude find and read investment arbitration cases at the International
Centre for Settlement of Investment Disputes (ICSID), live from
[icsid.worldbank.org](https://icsid.worldbank.org/cases/case-database):

- every ICSID case, pending and concluded, by party, number, treaty, arbitrator
  or sector, with tribunal, counsel, outcome and dated history,
- the awards, decisions, orders, opinions and pleadings that ICSID publishes,
- paragraphs and pages on request ("para. 55 of the annulment decision"),
- the Secretariat's tables of decisions by topic.

Quick test:

```bash
python3 scripts/icsid.py cases kingdom of norway
python3 scripts/icsid.py case ARB/03/9
python3 scripts/icsid.py para ARB/03/9 55 --match "decision on annulment"
python3 scripts/icsid.py table manifest-lack-of-legal-merit grenada
```

## Good to know

- **ICSID does not have most awards.** It publishes only with the parties'
  consent. Claude then says so and gives ICSID's link to another site, if there is
  one. Download the PDF yourself and give it to Claude, which can read it the same
  way.
- **No search in the text of awards.** ICSID's site has none. Claude can search
  within one document at a time.
- Some awards are published only as excerpts, or redacted.
- Awards from before about 2000 can be scans with recognition errors.
- After 60 documents in an hour, Claude asks before downloading more.
- ICSID allows downloads for non-commercial use, but not redistribution.
- Zotero export is not covered yet.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$ICSID_CACHE_DIR` if set, else in the
user's cache folder; `status` shows where.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `icsid` and click
**Install**.

**Alternative, as a skill zip:** download `icsid.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`pca` for cases at the Permanent Court of Arbitration, `unriaa` for the UN's
*Reports of International Arbitral Awards*, `untc` for treaty texts.
