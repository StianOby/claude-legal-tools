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

Tested against the Zotero local API (2026-12-02):

- Every space-separated word in `q` must match, in any one field. A phrase in double quotes must match as a whole.
- The default mode (`titleCreatorYear`) covers title, creators and year only, so it never finds a citation number. `qmode: "everything"` covers all fields and the PDF text. Without `qmode`, Zoteus retries in all fields by itself when nothing is found and marks the response `broadened: true`; pass `qmode: "everything"` from the start.
- **A session written out in full matches** in `everything` mode (`"1998–1999"`; `"1998-1999"` finds it too). A short one ("1998-99") never does, so older items with a short session are found only by number or year. A single year matches too: "1999" finds Ot.prp. nr. 3 (1998–1999), dated 1998.
- Quoted parts are combined: `"3" "1998–1999"` gave exactly the one item, where `"3"` alone gives many.
- **Never put the series in `q`.** Matching is inside words and covers the PDF text, so `"Prop."` matches every "proposisjon" in every PDF: on a personal library `"Prop." "171 L" "2012–2013"` took 30 s (a timeout in Zoteus), `"171 L" "2012–2013"` 6 s, `"171 L"` 3 s (2026-12-02). The series is checked in step 3. Each part may still match inside a longer word (`"1"` in `71`, `"Innst."` in `Budsjett-innst.`), so step 3 still decides.
- The PDF text is searched too, so a year or a number also finds documents that merely mention it.
- Search results list only key, item type, title, creators and date, even with `response_format: "detailed"`. The series, number and session fields are visible only through `zotero_get_item`.

## Recipe

1. **Search number and session**, each in double quotes, as model A holds them: `q` = `"71 L" "2024–2025"`, `"3" "1998–1999"`, `"8:269 S" "2024–2025"`; an NOU: `"8" "2022"` (the year of `date`). No series (see above). Always with `qmode: "everything"` and `itemType: "bill || report"`.
2. **No hit, or a timeout?** A timeout is not a miss: `everything` searches the PDF text too, and a common word such as `"Prop."` makes the search exceed the time limit (a Cowork run, 2026-12-02: `"Prop." "171 L" "2012–2013"` timed out twice, `"171 L"` alone answered at once). Older items differ (session short or in `codeVolume`, "Ot.prop. nr.", model B), so search the number alone in double quotes, as it stands in `billNumber`/`reportNumber` (`"3"`, `"71 L"`). A short number matches many items; step 3 decides. Still nothing: one year of the session (`"1999"` for 1998–99), plus one distinctive word from the title when the reference gives one; try the other year if needed.
3. **Confirm** each candidate with `zotero_get_item`. Model A: `code`, `billNumber`, and `session` (or `codeVolume`); for NOUs the session is empty, so use `code` = "NOU", `billNumber` and the year of `date`. Model B: `seriesTitle` or `reportType` gives the series, `reportNumber` the number, `date` the session.
4. **Read the first page** with `zotero_get_fulltext` and `page_range: "1-1"`: the citation number is printed there, often without punctuation ("Ot prp nr 3 (1998-99)"), so compare the numbers rather than the exact string. Do not treat the source as found in Zotero until it matches. If the item has no attachment, leave the reference as checked = no. Very large PDFs (over about 20 MB) are served from Zotero's stored index; the first page still comes back.

### Ot.prp. / Prop. / St.prp. / Meld. St. (ministry-authored), e.g. Ot.prp. nr. 3 (1998-99)

```json
{"tool": "zotero_search_items", "q": "\"3\" \"1998–1999\"", "qmode": "everything", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"3\"", "qmode": "everything", "itemType": "bill || report", "limit": 100}
```

Fallback by year, with a title word (the menneskerettsloven bill):

```json
{"tool": "zotero_search_items", "q": "1998 menneskerettsloven", "qmode": "everything", "itemType": "bill || report", "limit": 25}
```

Then `zotero_get_item` on the candidates whose creator is a ministry (*…departementet*). Model A: `code` starts with "Ot.prp"/"Ot.prop", `billNumber` = "3", session 1998–99 in `session` or `codeVolume`. Model B: `seriesTitle` starts with "Ot.prp", `reportNumber` = "3", `date` = "1998-99".

### NOU (committee-authored), e.g. NOU 2022: 8

```json
{"tool": "zotero_search_items", "q": "\"8\" \"2022\"", "qmode": "everything", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"8\"", "qmode": "everything", "itemType": "bill || report", "limit": 100}
{"tool": "zotero_search_items", "q": "2022 minerallov", "qmode": "everything", "itemType": "bill || report", "limit": 25}
```

Model A: `code` = "NOU", `billNumber` = "8", `date` in 2022. Model B: `reportType` = "NOU" (or `seriesTitle` = "Norges Offentlige Utredninger"), `reportNumber` = "8". The creator is the *utvalg* or missing, never a ministry, so do not filter on "departement".

### Prop. and Innst. of the same session, e.g. Prop. 71 L (2024-2025) and Innst. 521 L (2024-2025)

```json
{"tool": "zotero_search_items", "q": "\"71 L\" \"2024–2025\"", "qmode": "everything", "itemType": "bill || report", "limit": 25}
{"tool": "zotero_search_items", "q": "\"521 L\" \"2024–2025\"", "qmode": "everything", "itemType": "bill || report", "limit": 25}
```

Model A: `code` = "Prop." with `billNumber` = "71 L", and `code` = "Innst." with `billNumber` = "521 L", both with session 2024–2025. The Innst. creator is a Storting committee (*…komiteen*).

## Fallback when the number is too common

Search for the citation string as printed on the document's first page, **without** an `itemType` filter. The search covers all fields and the PDF text; hits from inside a PDF are returned as the attachment item, so call `zotero_get_item` on each hit and follow `parentItem` to the record. This route is noisy — any document whose text merely cites the one you want will also match — so step 4 (first-page check) is mandatory after it.

```json
{"tool": "zotero_search_items", "q": "Ot.prp. nr. 3 (1998-99)", "qmode": "everything", "limit": 25}
{"tool": "zotero_search_items", "q": "NOU 2022: 8", "qmode": "everything", "limit": 25}
```
