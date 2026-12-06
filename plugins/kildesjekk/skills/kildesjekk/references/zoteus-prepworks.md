# Zoteus lookups — Norwegian preparatory works

Preparatory works are stored without the citation number in the title; the title holds the document's own title only. Two storage models occur, and a library may contain both. Always search both item types and let the field check decide.

## Model A — `bill` items (preferred)

As entered today (the reference library, and the items the regjeringen, stortinget and stortinget-historisk skills make):

| Cited as | `code` | `billNumber` | `session` | `date` | sponsor (creator) | `legislativeBody` |
|---|---|---|---|---|---|---|
| Ot.prp. nr. 3 (1998-99) | Ot.prp. nr. | 3 | 1998–1999 | 1998-10-09 | Justis- og politidepartementet | Odelstinget |
| Prop. 71 L (2024-2025) | Prop. | 71 L | 2024–2025 | 2025-03-28 | Nærings- og fiskeridepartementet | Stortinget |
| Innst. 521 L (2024-2025) | Innst. | 521 L | 2024–2025 | 2025-06-03 | Næringskomiteen | Stortinget |
| Innst. O. nr. 60 (1973-74) | Innst. O. nr. | 60 | 1973–1974 | 1974-05-22 | Justisnemnda | Odelstinget |
| Dokument 8:269 S (2024-2025) | Dokument | 8:269 S | 2024–2025 | 2025-04-10 | *(none)* | Stortinget |
| NOU 2022: 8 | NOU | 8 | *(empty)* | 2022-07-01 | Minerallovutvalget, or *(none)* | *(empty)* |

Older entries vary: `code` spelled "Ot.prop. nr.", the session in `codeVolume` instead of `session`, written short ("1998-99") or with a hyphen, `legislativeBody` empty. Match these fields loosely and let the combination decide: "1998-99", "1998-1999" and "1998–1999" are the same session.

## Model B — `report` items (older entries)

| Cited as | `seriesTitle` | `reportNumber` | `reportType` | `date` | creator |
|---|---|---|---|---|---|
| Ot.prp. nr. 3 (1998-99) | Ot.prp. | 3 | Proposisjon | 1998-99 | Justis- og politidepartementet |
| NOU 1993: 18 | Norges Offentlige Utredninger | 18 | NOU | 1993 | *(utvalg)* |

The session or year sits in `date`.

## How the search behaves

Tested against the Zotero local API (2026-12-02) and Zoteus 1.26.0 in Cowork (2026-12-06):

- Every space-separated word in `q` must match, in any one field. A phrase in double quotes must match as a whole.
- The default mode (`titleCreatorYear`) covers title, creators and year only, so it never finds a citation number. **Use `qmode: "fields"`**: every field, tag and note, but not the PDF text. It took 0.4–0.9 s per search, hit or miss, and found everything `everything` found. `everything` adds the PDF text: 1–8 s, and `"Prop." "171 L" "2012–2013"` timed out, because `"Prop."` matches every "proposisjon" in every PDF. If Zoteus refuses `fields` (older than 1.26.0), use `everything`, leave the series out of `q`, and tell the user to update Zoteus.
- **A session written out in full matches** (`"1998–1999"`). A short one ("1998-99") never does, so older items with a short session are found only by number or year. A single year matches too: "1999" finds Ot.prp. nr. 3 (1998–1999), dated 1998.
- Quoted parts are combined: `"Ot.prp." "3" "1998–1999"` gave exactly the one item, where `"3"` alone gives many. The series caused no false hits in `fields`. Each part may still match inside a longer word (`"1"` in `71`, `"Innst."` in `Budsjett-innst.`), so step 3 still decides.
- Search results list only key, item type, title, creators and date, even with `response_format: "detailed"`. The series, number and session fields are visible only through `zotero_get_item`.

## Recipe

1. **Search series, number and session**, each in double quotes, as model A holds them: `q` = `"Prop." "71 L" "2024–2025"`, `"Ot.prp." "3" "1998–1999"`, `"Dokument" "8:269 S" "2024–2025"`; an NOU: `"NOU" "8" "2022"` (the year of `date`). Always with `qmode: "fields"` and `itemType: "bill || report"`.
2. **No hit?** Older items differ ("Ot.prop. nr.", session short or in `codeVolume`, model B), so drop the series and search number and session, then the number alone in double quotes, as it stands in `billNumber`/`reportNumber` (`"3"`, `"71 L"`). A short number matches many items; step 3 decides. Still nothing: one year of the session (`"1999"` for 1998–99), plus one distinctive word from the title when the reference gives one; try the other year if needed. A timeout is not a miss: retry with fewer parts.
3. **Confirm** each candidate with `zotero_get_item`. Model A: `code`, `billNumber`, and `session` (or `codeVolume`); for NOUs the session is empty, so use `code` = "NOU", `billNumber` and the year of `date`. Model B: `seriesTitle` or `reportType` gives the series, `reportNumber` the number, `date` the session.
4. **Read the first page** with `zotero_get_fulltext` and `page_range: "1-1"`: the citation number is printed there, often without punctuation ("Ot prp nr 3 (1998-99)"), so compare the numbers rather than the exact string. Do not treat the source as found in Zotero until it matches. If the item has no attachment, leave the reference as checked = no. Very large PDFs (over about 20 MB) are served from Zotero's stored index; the first page still comes back.

### Ot.prp. / Prop. / St.prp. / Meld. St. (ministry-authored), e.g. Ot.prp. nr. 3 (1998-99)

```json
{"tool": "zotero_search_items", "q": "\"Ot.prp.\" \"3\" \"1998–1999\"", "qmode": "fields", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"3\"", "qmode": "fields", "itemType": "bill || report", "limit": 100}
```

Fallback by year, with a title word (the menneskerettsloven bill):

```json
{"tool": "zotero_search_items", "q": "1998 menneskerettsloven", "qmode": "fields", "itemType": "bill || report", "limit": 25}
```

Then `zotero_get_item` on the candidates whose creator is a ministry (*…departementet*). Model A: `code` starts with "Ot.prp"/"Ot.prop", `billNumber` = "3", session 1998–99 in `session` or `codeVolume`. Model B: `seriesTitle` starts with "Ot.prp", `reportNumber` = "3", `date` = "1998-99".

### NOU (committee-authored), e.g. NOU 2022: 8

```json
{"tool": "zotero_search_items", "q": "\"NOU\" \"8\" \"2022\"", "qmode": "fields", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"8\"", "qmode": "fields", "itemType": "bill || report", "limit": 100}
{"tool": "zotero_search_items", "q": "2022 minerallov", "qmode": "fields", "itemType": "bill || report", "limit": 25}
```

Model A: `code` = "NOU", `billNumber` = "8", `date` in 2022. Model B: `reportType` = "NOU" (or `seriesTitle` = "Norges Offentlige Utredninger"), `reportNumber` = "8". The creator is the *utvalg* or missing, never a ministry, so do not filter on "departement".

### Prop. and Innst. of the same session, e.g. Prop. 71 L (2024-2025) and Innst. 521 L (2024-2025)

```json
{"tool": "zotero_search_items", "q": "\"Prop.\" \"71 L\" \"2024–2025\"", "qmode": "fields", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"Innst.\" \"521 L\" \"2024–2025\"", "qmode": "fields", "itemType": "bill || report", "limit": 25}
```

Model A: `code` = "Prop." with `billNumber` = "71 L", and `code` = "Innst." with `billNumber` = "521 L", both with session 2024–2025. The Innst. creator is a Storting committee (*…komiteen*).

## Fallback when the number is too common

Search for the citation string as printed on the document's first page, **without** an `itemType` filter and with `qmode: "everything"`, which covers all fields and the PDF text (slower, and it may time out); hits from inside a PDF are returned as the attachment item, so call `zotero_get_item` on each hit and follow `parentItem` to the record. This route is noisy — any document whose text merely cites the one you want will also match — so step 4 (first-page check) is mandatory after it.

```json
{"tool": "zotero_search_items", "q": "Ot.prp. nr. 3 (1998-99)", "qmode": "everything", "limit": 25}
{"tool": "zotero_search_items", "q": "NOU 2022: 8", "qmode": "everything", "limit": 25}
```
