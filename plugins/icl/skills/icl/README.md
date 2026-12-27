# icl

Lets Claude find, read and check the case law of the international criminal
courts and tribunals:

- the ICC, the ICTY, the ICTR and their Residual Mechanism (IRMCT),
- the Special Court for Sierra Leone, the Special Tribunal for Lebanon, the
  Extraordinary Chambers in the Courts of Cambodia and the Kosovo Specialist Chambers,
- the Nuremberg and Tokyo tribunals, and the twelve American trials at Nuremberg that
  followed (Krupp, Einsatzgruppen, the Medical Case and the others).

It reads judgments, decisions, separate opinions, indictments and other public
filings by paragraph or page, and finds what the ICC and the Appeals Chambers of the
ICTY, ICTR and IRMCT have held on a topic. For ICC documents it picks the corrected version.

The documents come live from the [ICC Legal Tools Database](https://www.legal-tools.org/),
the findings from its ICC Case Law Database and the tribunals'
[case law database](https://cld.irmct.org/).

Quick test:

```bash
python3 scripts/icl.py search --court icty --case Tadić --type judgment
python3 scripts/icl.py para 8efc3a 120
```

## Good to know

- Legal Tools asks for ten seconds between requests, and Claude keeps to that. A
  question can take a minute or two.
- The database cannot search the text of many documents (about half for the ICTR, for
  example), so Claude also searches by case, title and topic.
- Some documents are scans with recognition errors. Claude checks quotations from them
  against the image of the page.
- Its [terms of use](https://www.legal-tools.org/footer/terms-of-use) allow
  non-commercial use, and ask you to give the permanent link of the documents you cite. The
  skill fetches at most 40 documents an hour.
- National courts' cases, and other trials after the Second World War, are in the skill `icl-national`.
  The drafting history of the Rome Statute is not covered.
- Zotero export is not covered yet.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$ICL_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `icl` and click
**Install**.

**Alternative, as a skill zip:** download `icl.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`icj` for the International Court of Justice, `un-doc` for Security Council
resolutions, `ilc` for the International Law Commission, `untc` for the Rome Statute's parties.
