# coe-monitoring

Lets Claude find and quote what the Council of Europe's monitoring bodies have said about a State or a
subject, live from the bodies' own databases and from the Council's general search:

| Body | About |
|---|---|
| CPT | detention, torture and ill-treatment |
| ECRI | racism and intolerance |
| GRECO | corruption |
| GRETA | trafficking in human beings |
| GREVIO | violence against women (Istanbul Convention) |
| FCNM | national minorities (Advisory Committee) |
| ECRML | regional or minority languages (Committee of Experts) |
| ESC | the European Social Charter: collective complaints and conclusions |

It can

- list everything on a State, newest first, with the government's replies and the Committee of Ministers'
  resolutions,
- search the full text, by body, State, round and date,
- give paragraphs on request ("para. 58 of CPT/Inf (2019) 1"),
- show how a State has fared on each article of the Social Charter, and collect all documents in a complaint.

Quick test:

```bash
python3 scripts/coe_monitoring.py reports --state Norway --body cpt
python3 scripts/coe_monitoring.py para "CPT/Inf (2019) 1" 58
python3 scripts/coe_monitoring.py conclusions --state Norway --article 7-1
```

## Good to know

- Some of the databases are far behind: in December 2026 the CPT's and GRECO's ended in 2024. The skill
  therefore also asks the general search, and marks what was found only there.
- The general search reads only the first part of long reports. The skill names the reports that it could not
  search to the end, and can read them one by one.
- Governments' comments and NGOs' submissions lie beside the bodies' own reports. The skill marks whose text
  each document is.
- The Venice Commission and MONEYVAL are not covered, and there is no Zotero export yet.

## Requirements

Python 3.9 or newer, and `pdftotext` (poppler) or `pip install pypdf` for PDF text. Downloaded documents are
kept in `$COE_MONITORING_CACHE_DIR` if set, else in the user's cache folder; `cache` shows where.

## Installing

**Recommended, as a plugin:** in Claude Desktop, go to **Customize → Plugins → Add marketplace**, enter
`StianOby/claude-legal-tools`, find `coe-monitoring` and click **Install**.

**Alternative, as a skill zip:** download `coe-monitoring.zip` from the
[releases page](https://github.com/StianOby/claude-legal-tools/releases), then **Customize → Skills → + →
Create skill → Upload a skill**.

## Related skills

`hudoc` for the European Court of Human Rights, `hudoc-exec` for the execution of its judgments, `ets` for the
conventions these bodies monitor, `un-doc` for the UN's treaty bodies.
