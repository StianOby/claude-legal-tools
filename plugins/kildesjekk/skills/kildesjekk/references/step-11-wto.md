# 11e) WTO law
Zotero first (§5), as for any source. The points under "For every court" in `step-11-international-courts.md` hold here too: read them first. For the rest, /wto:

| Source | Command |
|---|---|
| Panel or Appellate Body report ("WT/DS58/AB/R", "*US – Shrimp*, para. 144") | `case DS58` for the citation, then `para "DS58 AB" 144` |
| Compliance reports and awards (Article 21.5, 21.3(c), 22.6, 25) | `case DS58`, then the symbol it lists |
| GATT 1947 panel reports (*Tuna/Dolphin*) | `gatt tuna`, then `para "<link>" 5.27` |
| The agreements (GATT, GATS, TRIPS, SPS, TBT, SCM, DSU …) | `agreement SPS 5.7` |
| A dispute's parties, dates and status | `case DS58` |

The reference:
	- Compare title, symbol, date of adoption, and volume and page of the *Dispute Settlement Reports* (DSR) with the WTO's own citation in `case`. The article after the short title is part of it: *US – Shrimp* and *US – Shrimp (Article 21.5 – Malaysia)* are different reports. "EC –" for "European Communities –", hyphen for dash, and one symbol given for a joined report are no errors.
	- **Panel or Appellate Body:** a panel report given as the Appellate Body's, or the other way round, is "Wrong source", severity high. `/R` is the panel, `/AB/R` the Appellate Body, `/RW` and `/AB/RW` compliance proceedings.
	- **A DS number that belongs to another dispute** is "Citation format error", severity medium, if the right one is plain from the text, else "Wrong source", severity high.
	- The list of citations has a date, which the script prints. A report that is missing there may be newer: see the dates in `case`.

The pinpoint:
	- Reports are cited by paragraph. A page in the DSR cannot be checked, since the PDFs have the report's own pages: check the paragraph, and if the manuscript gives only a DSR page, find the passage and use "Assessment uncertain", severity low, with the paragraph in the description.
	- **The first Appellate Body reports** (1996–1997) are cited by page: `page "DS8 AB" 21 --printed`.
	- **Footnotes:** `grep "DS58 AB" "fn 98"` finds a note.
	- **Reports in several files** are read as one, and "PDF page" then counts through all of them. Use the printed page or the paragraph in the description.

The claim:
	- **Whose words:** reports retell the arguments of the parties and third parties at length, in newer ones also inside "FINDINGS". Look at the section the script names ("under 7.5.1 Main arguments of the parties") and read the paragraph itself and those before it. A claim that the panel or the Appellate Body held something, supported only by such a passage, is "Claim not supported", severity high. The Appellate Body also retells the panel's findings before it judges them.
	- **Was it appealed?** For every claim that rests on a panel report, see `case`: "modified by" or "reversed by" in the citation means that the Appellate Body's report must be read on that point. If the finding was reversed or declared moot and the text does not say so: "Outdated/superseded source", severity high. Name the Appellate Body's paragraph. If only other findings were changed, it is no discrepancy.
	- **Was it adopted?** Unadopted reports bind nobody. That holds for some GATT reports (both *Tuna/Dolphin* reports) and for WTO reports whose appeal was never heard, as the Appellate Body has had too few members since December 2019 (the citation in `case` then says "appealed", and gives no date of adoption). One given as settled law, or as adopted, is "Claim not supported", severity medium; one used only as an example of reasoning is no discrepancy.
	- **One member's separate view** in a report, given as the panel's or the Appellate Body's, is "Claim not supported", severity high.
	- **"The first case on …", "no panel has …":** /wto cannot search all reports. Never report a discrepancy because a search came back empty; use "Assessment uncertain", severity low, and say what you searched. `search --agreement` shows what the complainant invoked, not what was decided.
	- The Analytical Index (`caselaw`) and the one-page summaries are the Secretariat's. Use them to find the paragraph, never as the source that settles a row, unless the manuscript cites them.

Quotations:
	- `--text-file` takes the path that `get` prints after `Text:`. For an agreement, use the path that `agreement SPS` prints without an article.
	- The PDFs' text shows no italics, and reports set case names, Latin words and their own emphasis in italics: see "Check the emphasis too" (§3), and look at the page image.
	- **`OLD PRINT`, and reports without paragraph numbers in the text:** look at the page image before you report a misquotation or a wrong pinpoint.
	- Words that the report itself quotes from an agreement or an earlier report are that source's. If the manuscript gives them as the panel's own, say so: "Claim not supported", severity low.

The agreements:
	- A quotation is checked in /wto. **GATT 1994** has its articles in the text of GATT 1947 (`agreement GATT XX`), so either name is right for them.
	- The text is the current one. TRIPS got Article 31*bis* and an annex in 2017, and the *Agreement on Government Procurement* a new text in 2014: for a manuscript that cites the older one, use /untc.
	- UNTS volume and page, the parties and entry into force: /untc (§12). The Norwegian text, and Norway's ratification: /norges-traktater.

When it is not there:
	- /wto does not cover requests for consultations, panel requests, parties' submissions, annexes to reports, or documents of councils and committees ("G/SPS/…", "WT/GC/…", "WT/MIN(01)/DEC/1"). Ask the user once, for all rows together, to download them from docs.wto.org, and read reports with `--file`. Otherwise "source unavailable". Do not fetch them yourself.
	- Many reports from before 2001 are only on docs.wto.org. /wto takes them from there by itself, at most ten an hour: go on with other rows when it stops. Never go round the limit.
	- **Time:** give the first call on a report 170 seconds, and take all rows that cite the same report together.
