# un-doc

Lets Claude find, read and check UN documents, live from the UN's own sites:

- Security Council and General Assembly resolutions, general comments, views,
  concluding observations and other documents, by symbol or ordinary citation,
- pinpoints by paragraph and page, and phrase search in a document,
- decisions on individual complaints to the human rights treaty bodies, by
  subject, committee, article, state, date and full text (juris.ohchr.org),
- opinions of the Working Group on Arbitrary Detention, by number, state, category,
  article, date and words of OHCHR's summary (wgad-opinions.ohchr.org).

Quick test:

```bash
python3 scripts/un_doc.py para "CCPR General Comment 36" 62
python3 scripts/un_doc.py views --issue non-refoulement --state Norway
python3 scripts/un_doc.py detention --state Sweden
```

## Good to know

- **For research lookups only.** The UN's sites ask automated tools to stay away
  from some of the addresses used. The skill therefore fetches at most 40
  documents and makes at most 20 searches an hour, and refuses bulk downloads.
- The database of views has gaps in its index of subjects and articles, so a
  list can miss relevant decisions. Claude checks more than the index, but ask it
  how complete a list is.
- The database of opinions on arbitrary detention lags behind by some months, and
  its search covers OHCHR's summaries, not the opinions' text.
- Full-text searches take 20-50 seconds.
- Old resolutions are scans with recognition errors.
- The UN allows downloads for personal, non-commercial use.
- Zotero export is not covered yet.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$UN_DOC_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `un-doc` and click
**Install**.

**Alternative, as a skill zip:** download `un-doc.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`ilc` for the International Law Commission, `untc` for treaties and their status,
`hudoc` for the European Court of Human Rights, `icj` for the International Court
of Justice.
