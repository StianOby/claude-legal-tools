# icl-national

Lets Claude find, read and check national courts' cases on international crimes:

- prosecutions and appeals for genocide, crimes against humanity, war crimes and torture,
  also under universal jurisdiction (Eichmann, Barbie, Munyaneza, the Koblenz trials),
- constitutional, civil, extradition and refugee exclusion cases on the same crimes,
- mixed courts: Bosnia and Herzegovina, Kosovo, East Timor, Iraq, Bangladesh, the Special Criminal Court in the
  Central African Republic, and the Habré case in Senegal,
- military trials after the Second World War, except the twelve American trials at Nuremberg (see `icl`).

The documents come live from the [ICC Legal Tools Database](https://www.legal-tools.org/).
Claude searches by country, court, case, date and words, and reads by paragraph or page.

Quick test:

```bash
python3 scripts/icl_national.py search --case Eichmann
python3 scripts/icl_national.py para f204ef 12
```

## Good to know

- **It is a selection, not a register.** Some countries have hundreds of documents, most have few or none.
  A case that is not found may well exist.
- Many judgments are only there in translation, often an unofficial one, or in the original
  language. Claude says which.
- A trial judgment may have been reversed on appeal without the database showing it.
- German, Dutch and Norwegian judgments hide the names, so a search for the accused can fail: a court, date or
  case number works better.
- Many older documents are scans without text. Claude then reads the page as an image, which takes longer.
- Legal Tools asks for ten seconds between requests, and Claude keeps to that. A question can take some minutes.
- Its [terms of use](https://www.legal-tools.org/footer/terms-of-use) allow non-commercial use, and ask you to
  give the permanent link of the documents you cite. The skill fetches at most 40 documents an hour.
- For Norwegian judgments, `lovdata-pro` is the better source.
- Zotero export is not covered yet.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$ICL_NATIONAL_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `icl-national` and click
**Install**.

**Alternative, as a skill zip:** download `icl-national.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`icl` for the international criminal courts, `lovdata-pro` for Norwegian case law, `hudoc` for the European
Court of Human Rights, `icj` for the International Court of Justice.
