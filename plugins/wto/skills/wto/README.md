# wto

Lets Claude find, read and check WTO law, live from
[www.wto.org](https://www.wto.org/english/tratop_e/dispu_e/dispu_e.htm):

- every dispute since 1995: parties, status, dates, provisions invoked, and the
  WTO's own citation of each report,
- panel and Appellate Body reports and arbitral awards, by paragraph, with
  footnotes,
- the GATT 1947 reports,
- the WTO agreements as amended, by article, with footnotes and the Ad Articles
  of GATT,
- the WTO Analytical Index: the case law on an article.

Quick test:

```bash
python3 scripts/wto.py case DS58
python3 scripts/wto.py para "DS58 AB 21.5" 144
python3 scripts/wto.py agreement SPS 5.7
```

## Good to know

- www.wto.org lacks many reports from before 2001. The skill takes those from the
  WTO's document database, [docs.wto.org](https://docs.wto.org). That site asks
  automated tools to stay out, so the skill fetches only single reports that you
  ask about, at most ten an hour. For its other documents, Claude gives you the
  link; download the PDF, and Claude can read it.
- The WTO's list of reports, which the citations come from, is updated a few
  times a year. Claude tells you its date.
- The search covers the WTO's data on the disputes, not the full text of the
  reports.
- Requests for consultations, submissions, and documents of the WTO's councils
  and committees are not covered.
- The skill fetches at most 40 documents an hour.
- Zotero export is not covered yet.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$WTO_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `wto` and click
**Install**.

**Alternative, as a skill zip:** download `wto.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`untc` for the original treaty texts and the parties, `icsid` and `pca` for
investment arbitration, `eurlex` for the EU's trade acts.
