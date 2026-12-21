# itlos

Lets Claude find, read and search the case law of the International Tribunal
for the Law of the Sea (ITLOS), live from [itlos.org](https://www.itlos.org):

- every case with its judgments, orders, advisory opinions, separate opinions,
  pleadings and verbatim records, in English and French,
- full-text search through the Tribunal's own document search, with passages
  and paragraph numbers,
- paragraphs on request ("para. 110 of the 2011 advisory opinion") with the
  printed page for an *ITLOS Reports* pinpoint,
- the Registry's *Digest of Jurisprudence* by topic, as a way into the case law,
- pending cases and the schedule of hearings,
- declarations under UNCLOS articles 287 and 298, and the agreements that
  confer jurisdiction on the Tribunal,
- "could State A bring State B before the Tribunal?": both States' declarations side by
  side, and a step-by-step analysis of jurisdiction, exclusions and other routes.

Quick test:

```bash
python3 scripts/itlos.py cases --pending
python3 scripts/itlos.py para 17 110
python3 scripts/itlos.py search "genuine link" --excerpts 3
python3 scripts/itlos.py digest due diligence
python3 scripts/itlos.py jurisdiction Norway Iceland
```

## Good to know

- The search matches a phrase exactly as written, as on itlos.org. It looks in
  decisions and opinions unless you ask for pleadings and hearing records too.
- Judgments from before about 2002 are scans with some recognition errors, so
  quotations from them need a check against the PDF.
- There is no citation index. Claude can search for later decisions that
  mention a case by name.
- The analysis of whether one State could sue another is Claude's assessment, to be checked
  like any other. The answer keeps the sources, the suggested interpretation and what is
  uncertain apart. It is best with the
  `untc` skill installed, which checks parties and withdrawn declarations with the UN.
- Annex VII arbitrations are not covered (see the `pca` skill), nor are webcasts
  and Zotero export.
- itlos.org allows downloads for personal, non-commercial use such as academic
  research. The printed *Reports* are the official version.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF
text. Downloaded documents are kept in `$ITLOS_CACHE_DIR` if set, else in the
user's cache folder; `status` shows where. After 60 PDFs in an hour the skill
asks before fetching more.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `itlos` and click
**Install**.

**Alternative, as a skill zip:** download `itlos.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`pca` for Annex VII arbitrations, `icj` for the International Court of Justice, `untc` for UNCLOS itself, its
parties and the official declarations.
