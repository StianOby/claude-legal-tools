# 11h) Iran–United States Claims Tribunal
Zotero first (§5), as for any source. The points under "For every court" in `step-11-international-courts.md` hold here too, except the one on report references, which is replaced by "The Reports" below: read that list first, not the rest of the file. For the rest, everything is in /iusct:

| The text cites | Command |
|---|---|
| An award number ("Award No. 429-370-1", "ITL 32-24-1", "DEC 32-A18-FT") | `get "429-370-1"` for the parties, date, opinions and corrections, then `para "429-370-1" 134`, or `page "141-7-2" 10 --printed` when there are no numbered paragraphs |
| Volume and page ("16 Iran-U.S. C.T.R. 112") | `ctr "16 Iran-U.S. C.T.R. 112"`, then `get` with the id |
| A case ("Case A18", "Case No. 24") or a name (*Starrett Housing*) | `case A18`, `case "Case 24"`, `case Starrett`: all awards, opinions and corrections, with their dates |
| A quotation or claim without a usable pinpoint | `grep "<award>" <words>` |

**Not in /iusct:** procedural orders, pleadings, the Tribunal Rules, and the Algiers Accords (the General Declaration and the Claims Settlement Declaration). The Accords and the 1955 Treaty of Amity are treaties: §12. For the others, ask the user for the PDF, once for all rows. Otherwise "source unavailable".

The reference:
	- **The number has three parts:** award, case, chamber (1, 2, 3, or FT for the Full Tribunal). Awards, interlocutory awards (ITL), interim awards (ITM) and decisions (DEC) are each counted from 1, so "No. 43" can be three documents. If ITL, ITM or DEC is missing and the name or date shows which one is meant, "Citation format error", severity low; if nothing shows it, "Ambiguous reference". Compare all three parts with the number that `get` prints: it finds the award in spite of a wrong chamber (`ANOTHER CHAMBER`; iusct before 0.1.3 does not say so). If a full number gives nothing, try the award number alone and the case. A wrong case or chamber is "Citation format error", severity medium. The site writes some numbers without the prefix or the space; that is no discrepancy.
	- **Several awards in one case:** interlocutory, partial and final awards decide different things. In *Starrett Housing*, the interlocutory award of 1983 (ITL 32-24-1) found the taking, and the final award of 1987 (314-24-1) set the compensation. The right case with the wrong award is "Wrong source", severity high, if the claim or quotation stands in another award than the one cited; "Citation format error", severity medium, if only the number or the date is wrong. A later award often retells or quotes an earlier one: if the cited passage does so, that is no discrepancy unless the text says that the later award decided the point; name the earlier award in the description. "Case A15" alone covers many awards over nearly forty years: without a number, date or part (A15 (II:A)), it is "Ambiguous reference".
	- **Another tribunal:** an award of this Tribunal given as an award of ICSID or the PCA, or as a decision of the ICJ, or the other way round, is "Wrong source", severity high.
	- **Names** are shortened in many ways (*Tippetts*, *TAMS-AFFA*), and the respondents are often a long list. A short form is no discrepancy if it shows the case. Take the parties and the date from the document's own first pages, not from the list, which has errors (`THE SITE DISAGREES WITH ITSELF`, `CHECK THE DOCUMENT`).
	- **Not found is not wrong:** some awards are missing from the site. Look for a slip in the number, by the case and the parties. A number that belongs to another case is a discrepancy; one that turns up nowhere is "source unavailable", with what you searched in the description.

The Reports (Iran-U.S. C.T.R.), which no skill has:
	- **First page:** if the text names the case, `ctr` finds that case on this very page (`In the table of cases on this very page`), and the document's date and content fit, the volume and page are confirmed by the publisher's table of cases. This holds under `NOT CERTAIN` too, when the text's award number, date or content shows which document on the list it is. No discrepancy; say in the description that it was checked in the table, not in the Reports.
	- **A page inside an award** ("6 Iran-U.S. C.T.R. 219, 225"): check the claim and the quotation in the award itself. The page cannot be confirmed. If the text also gives a paragraph, or the page of the award itself, and that is right, there is no discrepancy; mention the page in the description. If the page of the Reports is the only pinpoint: "Assessment uncertain", severity low, with the paragraph or page of the award where the passage stands. Do not estimate the page from other decisions.
	- **Never look for a page of the Reports in the PDF:** its pages are the Tribunal's own typescript, counted from 1.
	- **The table gives another case there:** see whether the named case is elsewhere (`ctr <name>`). If so, volume or page is wrong: "Citation format error", severity medium. A page after the next case begins is wrong in the same way. But opinions are printed after their award, so a page that seems late can be right for an opinion.
	- **No answer from the table** (`NOT MATCHED`, `MISSING FROM THE LIST`, volumes 38 and 40), or a `NOT CERTAIN` that the text does not settle, says nothing about the reference. If the text also gives an award number or a name, check the award by that, and record the volume and page as "Assessment uncertain", severity low. If the volume and page are all there is, and the text around does not settle which award it is, "source unavailable".

The pinpoint:
	- **Many documents have no numbered paragraphs,** and in scans some numbers are lost. `number … not recognised` and `No numbered paragraphs in the PDF's text` are about the machine-read text: look at the page image before you call a paragraph wrong. `there is no para. 400` is a discrepancy when the last pages show that the numbering ends before it.
	- **An opinion has the award's number and paragraphs of its own.** If the words are not in the award, `grep` the opinions too. For the type, see "Opinions are frequent" below.

The claim:
	- **Whose words:** the awards give the parties' contentions at length before the Tribunal's findings, often under headings of their own. A claim that the Tribunal held something, supported only by a contention, is "Claim not supported", severity high.
	- **Opinions are frequent,** also statements by arbitrators on why they did not sign, and many were filed months later. Words from one, given as the Tribunal's or cited to the award, are "Claim not supported", severity high; if the award says the same, or the text makes clear that it is an opinion, "Wrong page/section/paragraph", severity medium. Name the author.
	- **Chamber or Full Tribunal:** most awards are by a Chamber of three. "The Tribunal held" is right for these too. A claim that the Full Tribunal decided, or that the matter was settled for all Chambers, needs a document with FT: otherwise "Claim not supported", severity medium.
	- **Awards on agreed terms** record a settlement. Cited for what the law is, or for what the Tribunal found, they are "Claim not supported", severity high.
	- **Corrections:** when `get` lists one to this very text (`CORRECTION`, not `CORRECTION TO AN OPINION`), read it before you close a row on a figure, a date or the operative part. If it changed what the text says: "Outdated/superseded source", severity high.
	- **"The Tribunal has consistently held …", "the first award …", a number of awards:** the site's search finds words, not phrases, and misses misread ones. Never report a discrepancy because a search came back empty; use "Assessment uncertain", severity low, and say what you searched.

Quotations:
	- `--text-file` takes the path that `get` prints after `Text:`.
	- **Nearly everything before 2009 is a machine-read scan.** When the script reports a difference, look at the page (the `pdftoppm` command is in the output) before you record it. If the page agrees with the manuscript, use `--explained`; if the text there is too garbled to compare, `--by-eye` with `--found`.
	- **Accents are often lost in the scans** ("Chorzow" for "Chorzów"), so "exact" says nothing about them: look at the page for foreign names and words. An accent that the page has and the quotation lacks is "Quotation not verbatim", severity low, also when the text cites the Reports.
	- The text shows no italics or underlining: see "Check the emphasis too" (§3), and look at the page image. Underlining in the typescript that is printed as italics is no discrepancy.
	- **The wording of the Reports can differ** from the Tribunal's own text in small things (spelling, punctuation, corrected slips). If the text quotes from the Reports and only such a thing differs (other than an accent), use "Assessment uncertain", severity low, not "Quotation not verbatim".

When it is not there:
	- **An error from the site** says nothing about the reference: try again later in the check. Do not fetch awards from italaw, Jus Mundi or other sites. A PDF from the user is read with `--file`.
	- **Hourly limit:** the skill stops at 100 downloaded documents an hour, and goes on with `--bulk` if the user agrees. `case`, `ctr` and `search` without `--check` do not count. Take all rows that cite the same award together.
