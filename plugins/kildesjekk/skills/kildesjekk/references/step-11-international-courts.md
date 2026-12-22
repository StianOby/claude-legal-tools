# 11) Check case law from international courts
For case law not found in Zotero, use the skill for the court. (CJEU and General Court cases are in §9.)

| Court | Skill | Note |
|---|---|---|
| EFTA Court | /efta-court | |
| ECtHR | /hudoc | A Cloudflare challenge is not a missing source: switch to the skill's built-in-browser fallback, and never mark a row "source unavailable" because of a challenge |
| ICJ and PCIJ | /icj | The skill fetches decisions up to 16 October 2023, and all PCIJ decisions, without a browser; for later ones the user has to download the PDFs. Ask once, for all ICJ rows together |
| ITLOS | /itlos | Awards of Annex VII tribunals (*Arctic Sunrise*, *South China Sea*) are not ITLOS decisions: use /pca |
| Arbitral tribunals at the PCA | /pca | UNCLOS Annex VII, investor-state (UNCITRAL) and other arbitrations. The PCA lists only the cases it may make public, so a case that is missing from its list is "source unavailable", not an error in the manuscript. The skill stops at 40 documents an hour |
| ICSID tribunals and *ad hoc* committees | /icsid | ICSID publishes only with the parties' consent, and often lacks the award itself: then the row is "source unavailable", unless the user gives you the PDF (`--file`). Do not mix up the award, an earlier decision on jurisdiction or liability, and the annulment committee's decision |
| Awards cited to the *Reports of International Arbitral Awards* (RIAA, UNRIAA) | /unriaa | Check the volume and page with `cite`. Volumes up to XXIII are scans: look at the page image before calling a quotation wrong |

For every court:
	- A case can have several decisions (jurisdiction or preliminary objections, provisional measures, merits, just satisfaction, Chamber and Grand Chamber). Check the one cited, by its date.
	- A decision attributed to the wrong court or tribunal (an Annex VII award cited as an ITLOS decision) is "Wrong source", normally high, with checked = yes, when the named court's own list of decisions shows that it gave no such decision. Say in the description what that court did decide, which body gave the decision, and whether the decision itself was read.
	- Check quotations and pinpoints against the decision itself, not against a summary, press release or digest. If only a summary can be read, the row is "source unavailable"; say so in the description.
	- In a scanned decision, a mismatch that could be an OCR error is not a "Quotation not verbatim" finding until you have looked at the page.
	- If the decision is the right one but its report reference (*I.C.J. Reports*, *ITLOS Reports*, *EFTA Ct. Rep.*, *RIAA*, *ECHR*/*Reports*) cannot be confirmed, do not leave the row green: set discrepancy = yes, type "Assessment uncertain", severity low, and say in the description what was confirmed and what was not. If the source shows that the reference is wrong, it is an ordinary discrepancy.
	- If there is something you cannot find, write "source unavailable" in the "checked" column. Do not search the web.
