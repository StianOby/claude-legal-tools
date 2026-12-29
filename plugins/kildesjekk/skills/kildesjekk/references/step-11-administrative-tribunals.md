# 11f) International administrative tribunals
Zotero first (§5), as for any source. The points under "For every court" in `step-11-international-courts.md` hold here too: read them first. For the rest:

| Source | Skill | Command |
|---|---|---|
| UN Dispute Tribunal ("UNDT/2017/076") | /iat | `case UNDT/2017/076` for the data, the appeal and corrections, then `para "UNDT/2017/076" 12` |
| UN Appeals Tribunal ("2018-UNAT-843") | /iat | `case 2018-UNAT-843`, then `para "2018-UNAT-843" 64` |
| ILO Administrative Tribunal ("ILOAT Judgment 4000", TAOIT), and the League of Nations tribunal ("LON.37") | /iat, with the built-in browser | `__tx.detail("4000")`, `__tx.pdf("4000")` and `add`, then `para "ILOAT 4000" 7` |
| The former UN Administrative Tribunal, 1950–2009 ("Judgment No. 1000", "AT/DEC/1000") | /un-doc | `get "AT/DEC/1000"`; many of the later ones, from about No. 1200, are not digitised there |
| EU staff cases (the Civil Service Tribunal, "F-…", and the General Court) | /eurlex | §9 |

The tribunals of the World Bank, the IMF, the Council of Europe and others have no skill: ask the user for the PDFs, once for all rows, and read them with /iat `--file`. Otherwise "source unavailable".

The reference:
	- Compare number, year, name, date and tribunal with the first page of the judgment. Take the date from the judgment, not from the UN portal, where some are wrong.
	- **UNDT given as UNAT, or the other way round,** is "Wrong source", severity high. A number that belongs to another judgment is "Citation format error", severity medium, if the right one is plain from the text, else "Wrong source", severity high.
	- **"Judgment No. 1000" alone** can be the ILO's or the former UN tribunal's. Go by what the text says; if that does not settle it, "Ambiguous reference".
	- **Names:** the ILO tribunal now gives only initials (*R. v. WIPO*), and its old judgments are *In re Desgranges*. The UN tribunals leave some applicants anonymous. A name in the manuscript where the source now has initials is no discrepancy; never write a hidden name in the worklist yourself.
	- **Corrected versions** ("Corr.1"): check against the corrected text, and say so in the description. A missing "Corr.1" is a discrepancy only if the wording or the paragraph differs because of it.
	- **A number that does not exist:** both series are complete enough to say so when `__tx.detail` answers `not_found` (ILO), or when the script says that the number is neither on the portal nor on the UN's list of that year. Then look for a slip in the number, and use "Wrong source", severity high. Every other failure ("COULD NOT CHECK", an access check, "NOT FETCHED YET") says nothing about the reference. If only the search for an appeal fails, the row can still be closed: say in the description that no appeal was found on the UN's list, and that the search did not answer.
	- **`WRONG DOCUMENT?`:** the PDF on Triblex is not the judgment asked for. That is no error in the manuscript. Read the other language version for the claim and the pinpoint; a quotation from the missing version is "source unavailable" until the user has a copy.

The pinpoint:
	- UNDT and UNAT are cited by paragraph, the ILO tribunal by **consideration**. "Para. 7" for consideration 7 is no discrepancy.
	- **Dissents and separate opinions** at the UN tribunals number from 1 again. Words from one, given as the tribunal's, are "Wrong page/section/paragraph", severity high; say whose opinion it is.
	- **Old ILO judgments** have no numbers. The PDF on Triblex is a later copy, so its pages need not be those of the printed judgment: find the passage, and if only the page differs, use "Assessment uncertain", severity low. If the page agrees, there is no discrepancy; say in the description that it is the page in Triblex's copy. "Consideration 3" of such a judgment is the Registry's count in Triblex, not the judgment's own; the ILO entry (`__tx.detail`) shows which passage it means.

The claim:
	- **Whose words:** all these tribunals retell the parties' arguments at length, and restate them in the considerations too, where they also quote staff rules. An earlier judgment of its own that the tribunal quotes with approval counts as its view; mention the origin in the description. See the section or part that the script names, and read the paragraphs before. A claim that the tribunal held something, supported only by such a passage, is "Claim not supported", severity high; if it is a rule that the tribunal quotes and applies, severity low.
	- **UNAT retells the UNDT's judgment** before it decides. That part does not support a claim about what UNAT held.
	- **Was it appealed?** For every claim that rests on a UNDT judgment, see `case`. If UNAT vacated or reversed it on that point and the text does not say so: "Outdated/superseded source", severity high. Read UNAT's operative part and reasoning, and name its paragraph. An appeal that left the point standing is no discrepancy; mention it in the description. "No appeal is entered" does not prove that there is none, so do not report it as a finding.
	- **Summaries are not the judgment:** the UN Office's summary, and the ILO Registry's summary, extracts and keywords. Use them to find the passage, never to settle a row.
	- **"The tribunal has consistently held …", "the first case on …", a number of cases:** a search shows where words occur, not what was held, and the UN portal's can miss hits. Never report a discrepancy because a search came back empty; use "Assessment uncertain", severity low, and say what you searched.

Quotations:
	- `--text-file` takes the path that `get` prints after `Text:`.
	- **Language:** ILO judgments are in English and French, and only one of the two is authentic. Compare with the version in the language the manuscript quotes (`__tx.pdf("4000", "FR")`, then `--lang fr`). Quoting the Registry's translation is no discrepancy.
	- The text shows no italics: see "Check the emphasis too" (§3), and look at the page image.
	- Some words have a stray space in the PDF's text ("the A ppellant"). The script allows for it.

When it is not there:
	- **The UN's portal has few orders,** and no judgments of the UNRWA Dispute Tribunal. When the script says that the document is on the UN's list, in a folder closed to programs, or links another language version there, ask the user to download it, once for all rows together, and read it with `--file`. Never fetch it yourself. The same goes for a judgment of the former UN Administrative Tribunal that /un-doc lacks. Otherwise "source unavailable".
	- **Triblex** answers only the built-in browser. If an access check does not clear, ask the user to pass it. Without the browser, give the user the links that `get "ILOAT 4000"` prints, for all rows together, and read the PDFs with `--file`.
	- **Time:** both sites want ten seconds between requests, and the scripts wait. Give each call to the UN portal 170 seconds, make one browser call at a time, and take all rows that cite the same judgment together.
