# iat

Lets Claude find, read and check the case law of international administrative
tribunals, which decide disputes between international organisations and their staff:

- the UN Dispute Tribunal (UNDT) and the UN Appeals Tribunal (UNAT), from 2009 on, live from the UN's
  [CaseLaw Portal](https://www.un.org/internaljustice/oaj/en),
- the ILO Administrative Tribunal (ILOAT), which serves some 60 organisations, and its League of Nations
  predecessor, from [Triblex](https://wwwex.ilo.org/dyn/triblex/triblexmain.advancedSearch?p_lang=en),
- full-text search, by tribunal, organisation and date,
- a judgment's data, its appeal and its corrected version,
- paragraphs with their footnotes, and whether they stand under the parties'
  submissions, the tribunal's considerations or a dissent.

Quick test:

```bash
python3 scripts/iat.py case UNDT/2017/076
python3 scripts/iat.py para "2018-UNAT-843" 64
```

## Good to know

- The UN asks for ten seconds between requests, and the skill waits. Some answers
  take up to a minute.
- The portal has only a few of the tribunals' orders.
- The summaries on the portal are the UN Office of Administration of Justice's,
  not the tribunals'. Claude cites the judgments.
- The former UN Administrative Tribunal (`AT/DEC/...`) is covered in part by `un-doc`.
- Triblex answers only a browser, so for the ILO Administrative Tribunal Claude works in the built-in browser of
  Claude Desktop. If a security check appears there, you may have to pass it.
- The ILO publishes its databases and publications from May 2023 on under
  [CC BY 4.0](https://www.ilo.org/rights-and-permissions) unless marked otherwise. The UN allows downloads for personal, non-commercial use. The skill fetches at
  most 40 judgments an hour.
- Zotero export is not covered.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in
`$IAT_CACHE_DIR` if set, else in the user's cache folder.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins →
Add marketplace**, enter `StianOby/claude-legal-tools`, find `iat` and click
**Install**.

**Alternative, as a skill zip:** download `iat.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then
**Customize → Skills → + → Create skill → Upload a skill**.

## Related skills

`un-doc` for other UN documents, `icj` for the International Court of Justice,
`eurlex` for EU staff cases.
