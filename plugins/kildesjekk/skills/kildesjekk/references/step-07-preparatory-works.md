# 7) Check Norwegian preparatory works
Norwegian preparatory works (Ot.prp., Prop. L/S, St.prp., St.meld., NOU, Innst.) are stored in Zotero without the citation number in the title field — the title is the document's own title (e.g. "Om lov om styrking av menneskerettighetenes stilling i norsk rett (menneskerettsloven)"). Two storage models occur, and a library may contain both:
- **`bill` items** (the preferred model): series in `code` ("Ot.prp. nr.", "Prop.", "NOU", "Innst."; spelling varies), number in `billNumber` ("3", "71 L", "521 L"), session in `session` ("1998–1999", "2024–2025"; older items: `codeVolume`, "1998-99"; empty for NOUs), the document date in `date`, and the ministry, committee or *utvalg* as sponsor.
- **`report` items** (older entries): series in `seriesTitle` ("Ot.prp.", "Norges Offentlige Utredninger"), document number in `reportNumber` ("3", "18"), kind in `reportType` ("Proposisjon", "NOU"), session in `date` ("1998-99"), and the ministry, committee or *utvalg* as creator.

How the `bill` items hold the different series:

| Cited as | `code` | `billNumber` | `session` | sponsor |
|---|---|---|---|---|
| Ot.prp. nr. 3 (1998–99) | Ot.prp. nr. | 3 | 1998–1999 | the ministry |
| Prop. 71 L (2024–2025) | Prop. | 71 L | 2024–2025 | the ministry |
| Innst. O. nr. 60 (1973–74) | Innst. O. nr. | 60 | 1973–1974 | the Storting committee |
| Dokument 8:269 S (2024–2025) | Dokument | 8:269 S | 2024–2025 | *(none)* |
| NOU 2022: 8 | NOU | 8 | *(empty)* | the *utvalg*, or none |

Lookup recipe:
1. `zotero_search_items` with `itemType: "bill || report"`, `qmode: "fields"` (the default mode never reaches the number) and `q` = series, number and session, **each in double quotes**: `"Ot.prp." "3" "1998–1999"`, `"Prop." "71 L" "2024–2025"`; an NOU with its year: `"NOU" "8" "2022"`.
2. No hit: loosen the search one step at a time, since older items are filled in differently (another spelling of the series, "Ot.prop. nr."; the session short, "1961-62", which a full one does not match, or in `codeVolume`; `report` items):
	- number and session, without the series;
	- the number alone in double quotes (`"71 L"`; `limit: 100` for a short number);
	- one year of the session, then the other, with a distinctive word from the title (`1998 menneskerettsloven`);
	- last, the citation as printed (`Ot.prp. nr. 3 (1998-99)`) in the text: `qmode: "everything"`, no `itemType`. The hits are attachments (§5), and every document that merely cites the one you want is among them.

	A timeout is not a miss: try again with fewer parts.
3. Call `zotero_get_item` on each candidate: the search result lists only key, type, title, creators and date, so the series, number and session are visible nowhere else. Confirm that they reproduce the cited number. The parts match inside longer ones (`"1"` in "71"), so the number must be exactly the one cited; for an NOU, so must the year of `date` (NOU 2021: 8 can turn up for NOU 2022: 8). Match spellings loosely: "Ot.prp. nr." and "Ot.prop. nr.", "1998-99", "1998-1999" and "1998–1999".
4. Verify by reading the first page (`zotero_get_fulltext` with `page_range: "1-1"`) that the document carries the cited number before treating the source as found in Zotero. The typeset cover often drops the punctuation ("Ot prp nr 3 (1998-99)"), so compare the numbers, not the exact string.

**For Norwegian preparatory works *not* found in Zotero**, split by who published them:

- **Storting documents** (Innst., Innst. S./O., Budsjett-innst., Lovvedtak, Besl. O., Dok. 8 and Dok. 12, the Dokument series, Innberetning, Stortingstidende/referater, stortingsvedtak, written questions and answers in Dokument 15 and interpellations), 1993–94 onwards: use the /stortinget skill. It gives the authentic text from stortinget.no and the printed pages from the PDF.
	- **Pinpoint:** `get REF --page N` gives the printed page N (`[s. N]`); check that the quotation and the claim are on that page. To find the page of a quotation with no pinpoint or a wrong one, use `get REF --page 1-999` and search it. *S.tid.* pages: `stid --session S --page N`. Written questions (*Dokument nr. 15:N (session)*) are cited by number and have no page: `get REF`.
	- **Verbatim and emphasis:** compare the quotation with the web text (`get REF`, which keeps italics and bold), not the `--page` text: PDF text has no emphasis and keeps line-end hyphens and running heads. Words broken at a line end count as joined.
	- **No printed pages on stortinget.no** (the header says `pages: none on stortinget.no`, or `NOTE: … PDF page numbers`): for `pages: none`, take the page from /stortinget-historisk (scans to 2004–05; the header gives the two commands to run). For the `NOTE`, or if the scan is not there or the skill is not installed, use /lovdata-pro, whose text marks the printed pages as "Side N" where Lovdata has them. Keep checking the wording against stortinget's text. If neither has the page, a cited page cannot be verified: do not leave the row green, but set discrepancy = yes, type "Assessment uncertain", severity low, and say so in the description (a more serious discrepancy in the same row keeps its own type and severity).
	- **Before 1993–94:** use /stortinget-historisk (page images, 1814 onwards): find the document, open the cited printed page and read the quotation off the image, which also shows the emphasis. Follow that skill's rules for making sure that it is the printed page and not a position in the scan. Only if it is not installed or does not have the document, use /lovdata-pro, which often has only metadata for documents this old.
	- Without /stortinget (not installed), use /lovdata-pro for documents from 1993–94 onwards.
- **Government documents** (NOU, Prop., Ot.prp., St.prp., St.meld., Meld. St., rundskriv): use the /regjeringen skill, the first stop since a comparison with /lovdata-pro (2026-12-01). It runs in the **local shell** (see **Local shell** in SKILL.md, §1): set up its run directory once and reuse it for every row; one `doc`, `text` or `pages` call per reference, never a sweep of the site (its script stops at a cap, exit 4). If the user declined a connected folder, check these rows in /lovdata-pro instead ("Side N" markers for pages; Lovdata lacks Meld. St.: those rows are "source unavailable"), and say so in the description.
	- **The document:** `doc REF` gives the title, the ministry as named at the time, the date, the files and the contents. Check the manuscript's title and ministry against it. A NOTE that a Prop. letter differs ("Prop. 70 (2023–2024) is Prop. 70 LS, not S") means the manuscript's letter is wrong: "Citation format error", with the right letter in the description. **Prop. 1 S / St.prp. nr. 1** is one document per ministry (exit 3): take the ministry the manuscript names; if it names none, check the passage in the likely one and flag "Ambiguous reference", saying which ministry's volume holds the passage.
	- **Verbatim and emphasis:** compare the quotation with the reading view (`text REF --section N` or `--ch N`, which keeps italics and footnote markers), not the PDF text.
	- **Pinpoint:** `pages REF N` gives printed page N (`[s. N]`) from the official PDF; check that the quotation and the claim are on that page. `[web-PDF p. N]` with a NOTE is another edition: its numbers are not those of the printed book, so never report a "Wrong page" from them; check the section instead, or take the printed page from /lovdata-pro or /stortinget-historisk. To find the page of a quotation with no pinpoint or a wrong one, `pages REF 1-999` gives the whole PDF text (a long one goes to a file in the run directory, and the command says where); search it for single words (line ends and hyphens break phrases).
	- **Rundskriv:** check a cited date against the date the rundskriv itself carries ("date in the rundskriv itself" in the header), not regjeringen.no's web date ("date:"). A cited date that matches only the web date is a "Citation format error"; give the rundskriv's own date in the description.
	- **Notes the script prints:** a quotation from a "Foreløpig utgave" (preliminary edition) or a passage a correction letter (rettebrev) changes: check the final text or the rettebrev (`pages REF N --file M`) and say in the description which version the manuscript follows. "No text layer (a scan)": the wording cannot be checked there; take it from /lovdata-pro or /stortinget-historisk as below, or mark "source unavailable".
	- **No PDF on regjeringen.no** (about 1996–2000; `doc` says so) or a document regjeringen.no does not have (bills before about 1995–96): take the text or the page from /lovdata-pro ("Side N" markers), or the printed page from /stortinget-historisk (scans to 2005).
	- A law's list of preparatory works: /lovdata-pro. Without /regjeringen (not installed): /lovdata-pro for all of these. stortinget only links them.

If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.
