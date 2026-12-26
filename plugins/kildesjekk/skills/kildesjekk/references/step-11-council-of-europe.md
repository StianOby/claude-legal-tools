# 11) Council of Europe: monitoring bodies, the Venice Commission, recommendations
Zotero first (§5), as for any source. For the rest:

| Source | Skill | Command |
|---|---|---|
| CPT, ECRI, GRECO, GRETA, GREVIO; the Advisory Committee on the Framework Convention for National Minorities; the Committee of Experts on the Language Charter | /coe-monitoring | `para "CPT/Inf (2019) 1" 58`; without a number: `reports --state Norway --body ecri` |
| European Committee of Social Rights: decisions on complaints | /coe-monitoring | `complaint 198/2021`, then `para` |
| The same Committee's conclusions ("Conclusions 2023, Norway, Article 7§1") | /coe-monitoring | `conclusions --state Norway --article 7-1`, then `get` |
| Venice Commission ("CDL-AD(2016)007") | /coe-docs | `para "CDL-AD(2016)007" 44` |
| Recommendations of the Committee of Ministers ("CM/Rec(2010)5", "No. R (97) 20") and their explanatory memoranda | /coe-docs | `get` first (is it replaced?), then `para "Rec(2006)2-rev" 60.6.a` |

The conventions and their explanatory reports are treaties (§12). ECtHR judgments and resolutions on their execution are in the file on courts.

The reference:
	- Check the number, State, body, year and title against the document's first page. The search files some papers under a wrong number: `THE FIRST PAGE HAS ANOTHER NUMBER` is not an error in the manuscript. Compare the manuscript with the first page.
	- A number that belongs to another document is "Citation format error", severity medium, if the right one is plain from the text, else "Wrong source", severity high. "R (87) 3" and "Rec(87)3" are the same, and so are "CDL-AD(2016)007" and "CDL-AD(2016)7".
	- **The date:** a CPT report has three (visit, adoption, publication), often a year or more apart. A year that fits one of them is not an error unless the manuscript says that it is another. Never use "in the database from".
	- **Report and reply:** a government's reply is a document of its own, sometimes with the report's number. See which of them the reference means.

The pinpoint:
	- `[UNCERTAIN: a line numbered …]`, `ANOTHER SERIES`, or a number that is `not recognised`: look at the page image before you call a pinpoint right or wrong.
	- **Recommendations** number their operative points, and then the appendix from 1 again, often anew under each heading (`OCCURS 3 TIMES`). If the manuscript's "para. 2" fits only one of them, and the text makes clear which, it is right. If the reader cannot tell which, it is "Ambiguous reference", severity low: give the place.
	- **Checklists:** the questions have no paragraph numbers (`NO PARAGRAPH NUMBER`). A question cited with the number of the comment above or below it is "Wrong page/section/paragraph", severity low: give the benchmark, such as II.F.1.iii.
	- **Conclusions** have no paragraph numbers. Cycle, State and article are the pinpoint.
	- A page is checked with `page`, in the PDF. Word texts have no pages: use the link that `get` prints.

The claim:
	- **Whose view:** reports retell what the authorities, NGOs and prisoners said, decisions on complaints give the parties' submissions first, and replies are the State's. A claim that the body found something, supported only by such a passage, is "Claim not supported", severity high. Read `Whose text` and the heading in `[under: …]`.
	- **The body or the Committee of Ministers:** a resolution or recommendation that follows a report is the Committee of Ministers', and can be milder. One given as the other is "Wrong source", severity high.
	- **Strength:** GREVIO "urges", "strongly encourages", "encourages", "invites"; the CPT "recommends", "comments", "requests information"; GRECO "implemented satisfactorily", "partly implemented", "not implemented". A claim that raises the grade is "Claim not supported", severity high; that holds also when the wrong word stands in quotation marks. Norwegian verbs count too: "pålegger" and "krever" are stronger than "recommends".
	- **Not binding:** reports, opinions, decisions on complaints and recommendations do not bind as a judgment or a treaty does. "Norway is obliged by the recommendation to …" is "Claim not supported", severity medium. Look at the verb: "regulates", "requires", "pålegger", "forplikter". Say so also when the row has another discrepancy, such as a replaced recommendation.
	- **Violation or non-conformity:** the Committee of Social Rights finds "non-conformity" in conclusions and "violation" in decisions. "Deferred" is neither. The labels in the lists are the database's: read the decision's conclusion. An article can be under both labels, for different points.
	- **Venice Commission:** only CDL-AD is an adopted text. A claim about "the Commission" that rests on a CDL-REF (the law it was asked about), a CDL-PI compilation or a draft is "Wrong source", severity high; look for the opinion itself (`list --state … --drafts`) and give it. An opinion assesses the draft it was shown: a claim about the law in force needs the law itself.
	- **Explanatory memorandum:** a passage from it given as the recommendation's own is "Wrong page/section/paragraph", severity high.

Is it still current?
	- **A recommendation:** `get` says if a later one replaces it (`REPLACED`) and if there is a revised version (`OTHER VERSIONS OF THIS NUMBER`). Given as current: "Outdated/superseded source", severity high; cited without saying that it is replaced: medium. If the manuscript describes the law at an earlier time, the older text is the right one. The absence of a message is not proof.
	- **Follow-up:** "Norway has not implemented the recommendation" is checked against the newest compliance or evaluation report (`reports --state Norway --body greco`, also under `ONLY IN THE GENERAL SEARCH`). Give the report and its date in the description.
	- The Rule of Law Checklist was updated in 2025 (CDL-AD(2025)002). A reference to the one from 2016 is not wrong in itself.

Quotations:
	- `--text-file` takes the `.txt` that `get` prints. Use the HUDOC document where there is one (`doc` without `rm:`): it has the emphasis, and no page breaks.
	- **Whole paragraphs in bold or italics** (recommendations of the CPT and ECRI, the comments in the 2016 Checklist): that is layout. If the quotation leaves it out, settle it with `--explained`, and report no discrepancy. Emphasis on single words is part of the text.
	- `[fn N]` and a raised number are the source's footnote marks. Leaving them out is not a discrepancy.
	- Text from PDFs shows no italics: for a quotation with emphasis, look at the page image.
	- **Two official wordings:** the PDF on the Venice Commission's site can differ from the text /coe-docs reads (the 2025 Checklist does). Before you report a misquotation, compare the PDF that `get` links to: a quotation that fits it is right.
	- A quotation in Norwegian: see if there is a translation (`--lang nor`). Many are unofficial; a translation of the author's own is not compared word for word.

When it is not there:
	- **Not found is not wrong.** Look for a slip in the number or year first. Many government replies to the CPT are missing, all of Norway's among them: "source unavailable".
	- `SCAN WITHOUT TEXT`: read the page as an image (`--by-eye`). `NOT PUBLIC`: "source unavailable". `BLOCKED` or `COULD NOT CHECK`: try once more later, then ask the user for the PDFs, for all rows together, and read them with `--file`. Do not search the web.
	- **MONEYVAL, the Commissioner for Human Rights, the Lanzarote Committee and the Parliamentary Assembly's resolutions** are in no skill. With a link to rm.coe.int, `/coe-docs get <link>` opens the document. Otherwise "source unavailable".
