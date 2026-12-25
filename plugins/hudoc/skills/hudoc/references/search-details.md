# HUDOC: links, section search and counts

**Links for the user.** `link` gives a URL that opens HUDOC's own search
page with the same filters, so the user can browse the hits, export them
(CSV/Excel, max. 2,000) or subscribe by RSS. Options: `--text` (full text),
`--name`, `--appno`, `--respondent`, `--article`, `--violation`,
`--nonviolation`, `--keyword` (codes), `--importance`, `--lang`,
`--collection` (`GRANDCHAMBER,CHAMBER,COMMITTEE` for judgments,
`ADMISSIBILITY,DECGRANDCHAMBER` for decisions …), and the section boxes
`--law`, `--facts`, `--procedure`, `--complaints`, `--reasons`, `--opinion`,
`--appendix` (see **Sections** below).
Without `--collection` the page searches every collection.

**Sections ("as to the law").** `search` takes HUDOC's own section boxes:
`--law`, `--facts`, `--procedure`, `--complaints`, `--reasons` (the
operative part), `--opinion` (separate opinions), `--appendix`, each with
plain words or a quoted phrase, alone or with a query:

```bash
python3 scripts/hudoc.py search 'doctype:HEJUD AND respondent="NOR"' --law '"best interests"' --sort '' -n 20 --select itemid,docname,kpdate
```

It sends the query HUDOC's interface builds for the same box, so the
results are what a user searching on hudoc.echr.coe.int gets. That search
is approximate: the words must follow the heading words ("THE LAW" / "EN
DROIT") within 1,000 words, and HUDOC matches those heading words anywhere
in the text, so in practice it narrows little. Say "searched in The Law as
HUDOC does" and check the quoted passage in the fetched text before
attributing it to the Court's assessment.

**Counts are approximate.** The Court says HUDOC is not meant for
statistics (its manual points to the annual reports). A judgment that
exists in both languages is two rows (HEJUD and HFJUD), and a stub is a
third. For "how many judgments", add `--count-judgments` to the search
(browser: `{countJudgments: true}`): it reads every matching row (up to
10,000), leaves out the stubs and counts distinct `appno` + `kpdate`:

```bash
python3 scripts/hudoc.py search 'article="8" AND respondent="ITA" AND (doctype:HEJUD OR doctype:HFJUD)' --count-judgments
# {"resultcount": 466, "rows": 466, "stubs": 196, "judgments": 233, …}   (2026-11)
```

Include both `HEJUD` and `HFJUD` (or `HEDEC`/`HFDEC`), or judgments that
exist only in the other language are missed. That counts
each judgment, so a Chamber judgment and a later Grand Chamber judgment in
the same case are two (Abdi Ibrahim v. Norway), as is a separate Article 41
judgment. `article="8"` counts judgments where Article 8 was *invoked*,
including complaints declared inadmissible or not examined; for findings
use `violation="8"` / `nonviolation="8"`. When you give a number, say what
was counted and that it is a HUDOC search count, not an official figure.
