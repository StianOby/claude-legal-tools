# 11) Check case law from international courts
For case law not found in Zotero, use the skill for the court. (CJEU and General Court cases are in §9.)

| Court | Skill | Note |
|---|---|---|
| EFTA Court | /efta-court | |
| ECtHR | /hudoc | A Cloudflare challenge is not a missing source: switch to the skill's built-in-browser fallback, and never mark a row "source unavailable" because of a challenge |
| ICJ and PCIJ | /icj | The skill fetches decisions up to 16 October 2023, and all PCIJ decisions, without a browser; for later ones the user has to download the PDFs. Ask once, for all ICJ rows together |
| ITLOS | /itlos | Awards of Annex VII tribunals (*Arctic Sunrise*, *South China Sea*) are not ITLOS decisions: use /pca |
| Arbitral tribunals at the PCA | /pca | UNCLOS Annex VII, other inter-state and many investor-state (UNCITRAL) cases |
| ICSID tribunals and *ad hoc* committees | /icsid | Case numbers such as ARB/03/9, ARB(AF)/99/1 and UNCT/14/2 |
| Awards cited to the *Reports of International Arbitral Awards* (RIAA, UNRIAA) | /unriaa | Check the volume and page with `cite` |

For every court:
	- A case can have several decisions (jurisdiction or preliminary objections, provisional measures, merits, just satisfaction, Chamber and Grand Chamber). Check the one cited, by its date.
	- A decision attributed to the wrong court or tribunal (an Annex VII award cited as an ITLOS decision) is "Wrong source", normally high, with checked = yes, when the named court's own list of decisions shows that it gave no such decision. Say in the description what that court did decide, which body gave the decision, and whether the decision itself was read.
	- Check quotations and pinpoints against the decision itself, not against a summary, press release or digest. If only a summary can be read, the row is "source unavailable"; say so in the description.
	- In a scanned decision, a mismatch that could be an OCR error is not a "Quotation not verbatim" finding until you have looked at the page.
	- If the decision is the right one but its report reference (*I.C.J. Reports*, *ITLOS Reports*, *EFTA Ct. Rep.*, *RIAA*, *ECHR*/*Reports*) cannot be confirmed, do not leave the row green: set discrepancy = yes, type "Assessment uncertain", severity low, and say in the description what was confirmed and what was not. If the source shows that the reference is wrong, it is an ordinary discrepancy.
	- If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.

For arbitral awards:
	- **Not on the site is not the same as wrong.** The PCA lists only the cases it may make public, so a case that is missing there is "source unavailable", not an error in the manuscript. ICSID lists all its cases but has published only some of the awards: check the case number, parties and date against the case page, but the row is "source unavailable" until the award itself has been read. If ICSID has no case with that number, or it belongs to another case, that is an ordinary discrepancy.
	- **Awards that the skill lacks:** ask the user once, for all of them together, to download the PDFs, with the links the skill prints, and read them with `--file` (/pca, /icsid). Do not fetch them from italaw, Jus Mundi or other sites yourself. ICC, SCC and other awards that no skill covers go the same way; without a PDF they are "source unavailable".
	- **An award in both the RIAA and the PCA's files** can be read in either, and one is enough for the wording and for paragraph numbers. The pages differ: check a RIAA page in /unriaa, never in the PCA's PDF.
	- **Which document:** one PDF can hold the award, a dissent and annexed decisions, each numbered from 1. See that the paragraph comes from the one cited. If the skill says that the document's own paragraph numbers are not in the text, find the paragraph on the page image before you call a pinpoint wrong.
	- **Whose view:** awards give the parties' arguments at length. A claim that the tribunal held something, supported by a paragraph that only reports a party's argument, is "Claim not supported".
	- **Hourly limits:** /pca stops at 40 documents an hour, with no way round it: go on with other rows, and come back. /icsid and /unriaa stop at 60, and go on with `--bulk` if the user agrees.
