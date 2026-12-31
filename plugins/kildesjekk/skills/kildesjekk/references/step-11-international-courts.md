# 11a) International courts and arbitral tribunals
For case law not found in Zotero, use the skill for the court. (CJEU and General Court cases are in §9.)

| Court | Skill | Note |
|---|---|---|
| EFTA Court | /efta-court | |
| ECtHR | /hudoc | A Cloudflare challenge is not a missing source: switch to the skill's built-in-browser fallback, and never mark a row "source unavailable" because of a challenge |
| Inter-American Court of Human Rights, African Court, ECOWAS Court, East African Court of Justice, COMESA Court | /iacthr, /african-courts | See §11g |
| ICJ and PCIJ | /icj | The skill fetches decisions up to 16 October 2023, and all PCIJ decisions, without a browser; for later ones the user has to download the PDFs. Ask once, for all ICJ rows together |
| ITLOS | /itlos | Awards of Annex VII tribunals (*Arctic Sunrise*, *South China Sea*) are not ITLOS decisions: use /pca |
| Arbitral tribunals at the PCA | /pca | UNCLOS Annex VII, other inter-state and many investor-state (UNCITRAL) cases |
| ICSID tribunals and *ad hoc* committees | /icsid | Case numbers such as ARB/03/9, ARB(AF)/99/1 and UNCT/14/2 |
| Iran–United States Claims Tribunal | /iusct | See §11h |
| ICC, ICTY, ICTR and the other international criminal courts; national judgments on international crimes | /icl, /icl-national | See §11b |
| WTO and GATT panels, the Appellate Body, WTO arbitrators | /wto | See §11e |
| UNDT, UNAT, the ILO Administrative Tribunal | /iat | See §11f. The ICJ's advisory opinions on their judgments are in /icj |
| Awards cited to the *Reports of International Arbitral Awards* (RIAA, UNRIAA) | /unriaa | Check the volume and page with `cite` |

For every court:
	- A case can have several decisions (jurisdiction or preliminary objections, provisional measures, merits, just satisfaction, Chamber and Grand Chamber). Check the one cited, by its date.
	- A decision attributed to the wrong court or tribunal (an Annex VII award cited as an ITLOS decision) is "Wrong source", normally high, with checked = yes, when the named court's own list of decisions shows that it gave no such decision. Say in the description what that court did decide, which body gave the decision, and whether the decision itself was read.
	- Check quotations and pinpoints against the decision itself, not against a summary, press release or digest. If only a summary can be read, the row is "source unavailable"; say so in the description.
	- In a scanned decision, a mismatch that could be an OCR error is not a "Quotation not verbatim" finding until you have looked at the page.
	- If the decision is the right one but its report reference (*I.C.J. Reports*, *ITLOS Reports*, *EFTA Ct. Rep.*, *RIAA*, *ECHR*/*Reports*) cannot be confirmed, do not leave the row green: set discrepancy = yes, type "Assessment uncertain", severity low, and say in the description what was confirmed and what was not. If the source shows that the reference is wrong, it is an ordinary discrepancy.
	- If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

For the ECtHR (also when the judgment itself was found in Zotero):
	- **The Court or a judge:** separate opinions and the operative part number their paragraphs from 1 again, so "§ 10" can be the Court's paragraph or a dissenter's. Look a pinpoint up with /hudoc `paragraph REF N`, which gives the Court's own paragraph; `also_in` in the output lists the opinions that have the same number. For a reference to a separate opinion, add `--in` with the judge's name. If the command does not exist, the user has a hudoc older than 1.6.0: find the opinions by their headings in the text instead, and suggest an update.
	- **A quotation that is not in the cited paragraph:** search the judgment text for it and compare the line with the list from `opinions REF`. If the words stand in a separate opinion but the manuscript gives them as the Court's, set type "Wrong page/section/paragraph", severity high, and say in the description whose opinion it is, with its paragraph. A claim about what the Court held that only a separate opinion supports is "Claim not supported", severity high.
	- **Opinions without paragraph numbers:** a `note` in the output says so, or warns that the numbers may be a list or a quotation. Look at the text before you accept or reject a "§". If the opinion has no paragraph numbers, the "§" is "Wrong page/section/paragraph"; give the section heading instead.
	- **Report references** (*Series A*, *Reports*, *ECHR*): compare with `publishedby` in `metadata REF`. `A161` is Series A no. 161, `Reports 1996-II` is *Reports* 1996-II, and `Reports of Judgments and Decisions 2003-VIII` is ECHR 2003-VIII. If it differs, first check by date that it is the document cited: a decision, a merits judgment and a just satisfaction judgment in the same case each have their own. If it is, the type is "Citation format error". If the field is empty, the reference is not confirmed, and the rule above applies; HUDOC has no report reference for anything after 20 March 2018, so say that for a later judgment.
	- **Execution of a judgment** (rarely cited): action plans and reports, communications ("DH-DD(2025)726"), decisions and Notes of the Committee of Ministers ("CM/Del/Dec(2025)1537/H46-24"), H/Exec memoranda, and claims that a judgment has or has not been executed are not in HUDOC. Use /hudoc-exec if it is installed; otherwise the row is "source unavailable". The text of resolutions ("CM/ResDH(2025)259") is in /hudoc.

For arbitral awards:
	- **Not on the site is not the same as wrong.** The PCA lists only the cases it may make public, so a case that is missing there is "source unavailable", not an error in the manuscript. ICSID lists all its cases but has published only some of the awards: check the case number, parties and date against the case page, but the row is "source unavailable" until the award itself has been read. If ICSID has no case with that number, or it belongs to another case, that is an ordinary discrepancy.
	- **Awards that the skill lacks:** ask the user once, for all of them together, to download the PDFs, with the links the skill prints, and read them with `--file` (/pca, /icsid). Do not fetch them from italaw, Jus Mundi or other sites yourself. ICC, SCC and other awards that no skill covers go the same way; without a PDF they are "source unavailable".
	- **An award in both the RIAA and the PCA's files** can be read in either, and one is enough for the wording and for paragraph numbers. The pages differ: check a RIAA page in /unriaa, never in the PCA's PDF.
	- **Which document:** one PDF can hold the award, a dissent and annexed decisions, each numbered from 1. See that the paragraph comes from the one cited. If the skill says that the document's own paragraph numbers are not in the text, find the paragraph on the page image before you call a pinpoint wrong.
	- **Whose view:** awards give the parties' arguments at length. A claim that the tribunal held something, supported by a paragraph that only reports a party's argument, is "Claim not supported".
	- **Hourly limits:** /pca stops at 40 documents an hour, with no way round it: go on with other rows, and come back. /icsid and /unriaa stop at 60, and go on with `--bulk` if the user agrees.
