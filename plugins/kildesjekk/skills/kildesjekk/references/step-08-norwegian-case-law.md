# 8) Check Norwegian case law
Norwegian court judgments are stored in Zotero as item type `case`. Many libraries hold both of these, so a search must find either:
- **Filled in properly:** `caseName` (shown as the title) is the identifier with the popular name or the parties: "HR-2016-2554-P (Holship Norge mot Norges Transportarbeiderforbund)", "Rt. 2000 s. 1811 (Finanger I)", "LG-2008-135938 (Tomt i LNF-område)". For Rt. and RG cases `reporter` / `reporterVolume` / `firstPage` hold "Rt." / "2000" / "1811". `docketNumber` holds the HR or lower-court number, or the court's own number for older cases ("Sak nr. 55/1999"); `court`, `dateDecided` and `shortTitle` speak for themselves; `history` may hold the HR number of an Rt. case and the lower courts' numbers.
- **Filled in loosely:** often only a title, in Lovdata's form ("Rt-1997-337 (…)"), or only the parties' names, with the other fields empty.

**Search:** `zotero_search_items` with `itemType: "case"`, `qmode: "fields"` and `q`:

| Reference | `q` |
|---|---|
| Rt. 2000 s. 1811 | `"Rt" "2000" "1811"`: the three parts, each in double quotes, no full stop after Rt. The citation as written misses every item titled "Rt-2000-1811" |
| RG 1966 s. 1 | `"RG" "1966" "1"` |
| HR-2016-2554-P, LG-2008-135938 | the number as written |

No hit: search the popular name ("Holship"), then the parties' names, then the HR number if the reference gives one for an Rt. case.

**Confirm** with `zotero_get_item`. The parts match inside longer numbers ("1" also hits page 12 or 1811), so year and first page must be exactly those cited, in `reporterVolume` and `firstPage` or in the title. An empty field is not a mismatch; a field with something else in it is. Do not rely on the creator field: it is usually the court, but some items name the judges. Then read the first page to make sure that it is the right case: a Supreme Court PDF has the HR number in its header, and for older cases the Rt. citation too. Lower-court items may hold a web page instead of a PDF; `zotero_get_fulltext` reads both.

**A case cited only inside another judgment, or a quotation:** search the text, without `itemType` and with `qmode: "everything"`; the hits are attachments (§5). Rt. citations cannot be found that way: use the case name.

**For Norwegian case law *not* found in Zotero**, use the /lovdata-pro skill. English manuscripts give the pinpoint in English ("HR-2016-2554-P para. 77", "Rt. 2000 p. 1811 at p. 1827"); pass the reference as written to `lovdata_ref.py resolve`, which separates the pinpoint and returns it in `pinpoint`. A "para." in a modern Supreme Court judgment is its *avsnitt*. Quotations go to `checkQuotes`, and its receipts into the worklist (§3). If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.
