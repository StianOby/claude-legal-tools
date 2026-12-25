# HUDOC query field reference

The `/app/query/results` endpoint speaks a Lucene-flavoured query language.
This file documents every field worth indexing on, plus the document type
codes you'll see in results.

## Query syntax cheatsheet

```
"phrase"                       phrase anywhere in the document's text
word1 word2                    words anywhere in the text (AND)
interception*                  wildcard
field="value"                  exact: one whole value (codes, numbers, ids)
field:value                    contains: matches inside the value
                               (article:"8" also finds 18, 38)
field:"phrase match"           exact phrase, single-token boundary
field:(tokA tokB)              AND-of-tokens within field
NOT field:value                exclusion
clause1 AND clause2            boolean AND
clause1 OR clause2             boolean OR
field:[A TO B]                 range (dates, numeric)
field:*                        any value present
```

The script always wraps your clause in `(contentsitename=ECHR) AND (...)`
to limit results to the public Court collection. The default sort is
`kpdate Descending`; an empty sort (`--sort ''`) ranks by relevance, which
suits a full-text search. A field-qualified free-text phrase
(`conclusion="freedom of expression"`) finds nothing: put the phrase on its
own. Pass a raw clause to
`search`, `resolve`, `fetch`, or `metadata`.

## Identification fields

| Field | Description | Example |
|---|---|---|
| `itemid` | HUDOC's stable internal id. NNN-NNNNNN(-NNNNNN). | `001-57619` (Soering) |
| `appno` | Application number (one or several). | `14038/88`, `58170/13;62322/14;24960/15` |
| `extractedappno` | All appnos referenced anywhere in the document, including in citations. | (used to find "cited by") |
| `docname` | Indexed case title. The full form is "CASE OF X v. Y" / "AFFAIRE X c. Y". | |
| `ecli` | European Case Law Identifier. | `ECLI:CE:ECHR:2018:0904JUD000622114` |

## Filter fields

| Field | Description | Common values |
|---|---|---|
| `respondent` | ISO-3 country code of the respondent state. | `NOR`, `GBR`, `FRA`, `RUS`, `TUR`, `POL`, `DEU`, `ITA`, `ESP` … |
| `article` | Convention article(s) invoked. Includes sub-paragraphs. | `8`, `8-1`, `8-2`, `P1-1` (Protocol 1, art 1) |
| `conclusion` | Free-text conclusion. Older judgments write "Art. 8", so prefer `violation` for outcomes. | `"Violation of Article 8"`, `"No violation"`, `"Inadmissible"`, `"Strike out"`. |
| `violation` | Articles found violated, with sub-paragraphs. | `8`, `8-1`, `10`, `P1-1` |
| `nonviolation` | Articles found not violated. A judgment can have both for one Article (different complaints). | `8`, `10` |
| `isplaceholder` | `True` for an empty stub standing in for a language version that does not exist: metadata only, no HTML, no PDF. | `False` to leave them out |
| `kpdate` | Decision/publication date in ISO. | `[2020-01-01T00:00:00Z TO 2024-12-31T00:00:00Z]` |
| `judgementdate` | Same as kpdate for judgments. | `04/09/2018 00:00:00` form on output |
| `importance` | 1 = Key case (Reports 1998–2015, key cases since 2016), 2/3/4 = the interface's levels 1/2/3 (high, medium, low). Never 1 for the former Court. | `1`, `2`, `3`, `4` |
| `advopidentifier` | Advisory-opinion request number. | `"P16-2018-001"`, `"A47-2008-001"` |
| `languageisocode` | Language version. | `ENG`, `FRE` (and a few translations: `BUL`, `RUS`, `TUR`, `UKR` …) |
| `originatingbody` | Internal id of the chamber/court. Number, not name — see HUDOC user manual. | `7` (4th Section), `8` (Grand Chamber), … |
| `kpthesaurus` | Keyword codes from HUDOC's thesaurus (`hudoc.py keywords` for labels). | `"429"` (Art. 8-1 Respect for private life), `"492"` (Art. 3 Torture) |

## Document type fields

`doctypebranch` is the most useful filter. Combined values give you the
"is this a judgment?" question in one filter.

| `doctypebranch` | Meaning |
|---|---|
| `GRANDCHAMBER` | Grand Chamber judgment (17 judges) |
| `CHAMBER` | Chamber judgment (7 judges) |
| `COMMITTEE` | Committee judgment / decision (3 judges) |
| `ADMISSIBILITY` | Court admissibility decision |
| `DECGRANDCHAMBER` | Grand Chamber decision (as opposed to judgment) |
| `DECCOMMISSION` | Old Commission decision |
| `ADMISSIBILITYCOM` | Committee admissibility decision (3 judges; the old Commission is `DECCOMMISSION`) |
| `COMMUNICATEDCASES` | Case communicated to the respondent state (2008–2011 mostly in the separate `eng-comold` database) |
| `OPINIONS` | Protocol No. 16 advisory opinion (and its legal summary) |
| `PANELREFUSALS` | Panel decision refusing a Protocol No. 16 request |
| `OTHERREQUESTS` | Other Protocol No. 16 documents |
| `ARTICLE47` | Article 47 advisory opinion |
| `CLIN` | Legal summary (Case-Law Information Note) |
| `EXECUTION` | Committee of Ministers resolution on the execution of a judgment |
| `MERITS` | Committee of Ministers resolution on the merits (former Article 32, to 2004) |

To get all advisory opinions, use `documentcollectionid2:ADVISORYOPINIONS`
(a collection, not a `doctypebranch`). Their itemids start with `003-`.

`doctype` is the underlying file kind. Useful when you need to *exclude*
press releases or news.

| `doctype` | Meaning |
|---|---|
| `HEJUD` | English-language judgment |
| `HFJUD` | French-language judgment |
| `HEDEC` | English decision |
| `HFDEC` | French decision |
| `ADVPRO16OPENG` / `ADVPRO16OPFRE` | Protocol No. 16 opinion (EN / FR; `…OPGER` etc. for translations). Its legal summary has the same doctype, told apart by the title "Legal summary" / "Résumé juridique". |
| `ADVPRO16REFENG` / `ADVPRO16OTHENG` | Panel refusal / other request document |
| `ADVART47ENG` / `ADVART47FRE` | Article 47 opinion |
| `CLIN` / `CLINF` | Legal summary (EN / FR) |
| `HERES54` / `HFRES54` | EXECUTION resolutions |
| `HERES32` / `HFRES32` | Merits resolutions (former Article 32) |
| `PR` | Press release |

## Citation field

| Field | Description |
|---|---|
| `scl` | "Strasbourg case-law" — semicolon-separated list of cited ECtHR cases, with paragraph numbers and dates; filled by hand, for Key cases and importance 2–3 (often empty for importance 4). The best list of what *one* judgment cites. |
| `sclappnos` | The application numbers of the cases in `scl`. |
| `extractedappno` | Application numbers machine-read from the document; incomplete. |

For "which cases cite X", search the full text for X's application number
(`"14038/88"`) instead of these fields: on Soering it finds 337 English
judgments and decisions, `extractedappno` 6 and `scl` 1 (2026-11).

## Other useful fields

| Field | Description |
|---|---|
| `separateopinion` | `TRUE` if there are concurring or dissenting opinions. |
| `publishedby` | Report reference of this document: `A161` (Series A no. 161), `Reports 1996-II`, `Reports of Judgments and Decisions 2003-VIII` (cited as ECHR 2003-VIII). `Recueil des arrêts et décisions 2018` on French rows. Empty when not reported, and on everything after 20 March 2018. |
| `representedby` | Counsel / agent who represented the applicant. |
| `issue` | Domestic legal instrument the case turns on, when noted. |
| `externalsources` | Other sources the judgment cites: Venice Commission and other CoE reports, UN texts, domestic reports; semicolon-separated. |
| `sclappnos` | Application numbers of the cases in `scl`, including old Series A judgments cited without a number. |
| `rulesofcourt` | Rules of Court relied on (e.g. `17`). |
| `kpthesaurus` | HUDOC keyword codes; `hudoc.py keywords <words>` finds them by label, `metadata` shows the labels. |
| `application` | `MS WORD` when HUDOC holds a Word original (HTML and PDF), `ACROBAT` for a PDF-only item, `NULL` for a placeholder. |
| `applicability` | Applicability of a provision, when discussed (numeric codes in the API). |
| `documentcollectionid2` | Hierarchy tag, e.g. `CASELAW;JUDGMENTS;GRANDCHAMBER;ENG`. |

## Recipes

### "Latest 10 GC judgments finding a violation of Article 10"

```
(violation="10") AND (doctypebranch="GRANDCHAMBER") AND
(languageisocode="ENG") AND (isplaceholder:False)
```
Sort: `kpdate Descending`.

### "Judgments that discuss bulk interception, most relevant first"

```
"bulk interception" AND (doctype:HEJUD)
```
Sort: empty (`--sort ''`), i.e. relevance.

### "Strand Lobben line of cases against Norway, child welfare"

```
(respondent="NOR") AND (article="8") AND (importance="1" OR importance="2")
```

### "All Article 6 admissibility decisions from 2023"

```
(article="6") AND (doctypebranch="ADMISSIBILITY" OR doctypebranch="ADMISSIBILITYCOM") AND
(kpdate:[2023-01-01T00:00:00Z TO 2023-12-31T00:00:00Z])
```

### "Every case that cites Soering"

```
("14038/88" OR "Soering v. the United Kingdom") AND NOT (appno="14038/88")
AND (doctype:HEJUD OR doctype:HEDEC) AND (isplaceholder:False)
```

A full-text search: the number, plus the name for a judgment of the
former Court, which is often cited without its number. Without the
`doctype` clause the hits include third-party translations, legal
summaries and press releases, which sort first by date. Use
`HFJUD`/`HFDEC` for French originals ("Soering c. Royaume-Uni").

### "French-language version of a known case"

```
(appno="15379/16") AND (languageisocode="FRE") AND (isplaceholder:False)
```

## What's *not* available via the public API

- There is no "cited by" field. Search the full text for the cited case's
  number (see the Soering recipe).
- The interface's Judge, Court and Organisation filters: `judges`,
  `courts` and `organisations` come back empty.
- There is no section field. The interface's section search is a
  proximity query, `("THE LAW" ONEAR(n=1000) <terms> OR "EN DROIT"
  ONEAR(n=1000) <terms>)` (its "Zoning" configuration), which `search --law`
  sends as is; the heading words match anywhere in the text, so it narrows
  little.
- Keyword labels are not in the search API; `hudoc.py keywords` reads them
  from `/app/odata/resources?endpoint=Taxonomy`, as HUDOC's page does.
- The other Council of Europe HUDOC databases (Press Collection,
  Communicated Cases 2008–2011, HUDOC-EXEC, -ESC, -CPT, -ECRI, -GRECO,
  -GRETA, -FCNM, -GREVIO) are separate sites.
- Translations into Russian, Turkish, Ukrainian etc. exist on HUDOC but
  the metadata is sparse; use `languageisocode` to filter and accept
  that some fields will be empty.
- Pinpoint paragraph anchors inside the rendered HTML view are not in
  the JSON API. Use the extracted text and grep for `^N\.` to find
  paragraph N.
