# 11c) UN documents and the International Law Commission
Zotero first (§5), as for any source. For the rest:

| Source | Skill | Note |
|---|---|---|
| Resolutions of the Security Council and the General Assembly; other documents with a UN symbol | /un-doc | `para "S/RES/1973 (2011)" 4` |
| General comments and recommendations of the human rights treaty bodies | /un-doc | `para "CCPR General Comment 36" 62` |
| Views and decisions on individual complaints; concluding observations | /un-doc | A decision cited without a symbol: `views --communication 2728/2016`, then `case N` |
| Opinions of the Working Group on Arbitrary Detention | /un-doc | By number, also when the manuscript gives only the symbol of a collection (before 2011), where every opinion starts again from para. 1: `para "WGAD Opinion 36/1999" 11`. No number in the manuscript: `detention --state X --until YEAR --summaries` |
| The International Law Commission: articles, conclusions and guidelines with commentaries, annual reports (A/56/10), A/CN.4/ documents, the Yearbook | /ilc | `article 9_6 4 --para 3`; a Yearbook page: `page "Yearbook 2001 vol II part 2" 40 --printed` |

The conventions themselves are treaties (§12); awards in the RIAA are in §11a.

For all of them:
	- **The reference:** check the symbol, number, year or session, date and title against the document's first page. A symbol, a number or a year that belongs to another document is "Citation format error", severity medium, if the right document is plain from the text, else "Wrong source", severity high.
	- **`NOT FOUND` does not show that the reference is wrong.** Look for a slip in the symbol or year first. If a neighbouring one is clearly the document cited, that is the discrepancy. Otherwise the row is "source unavailable". For an old decision on a complaint, try the committee's annual report, as the message says.
	- **`CHECK THE DOCUMENT`:** open its first page before you use the text.
	- **Emphasis:** these texts come from PDFs and show no italics, which resolutions and commentaries use often. If the manuscript's quotation has emphasis, or the words probably do (case names, Latin), look at the page image before you report or accept it.
	- Words broken at a line end count as joined, and `[fn N]` is the source's footnote marker, not part of a quotation. Leaving the marker out is not a discrepancy.
	- **`OLD PRINT`:** settle a mismatch on the page image.
	- **Limits:** each skill stops at 40 documents an hour, and /un-doc at 20 searches, with no way round it. Take the rows that cite the same document together, use `views` only for decisions without a symbol, and go on with other rows if you are stopped.
	- If a site refuses the script, give the user the links once, for all rows together, and read the PDFs with `--file`. Do not fetch from digitallibrary.un.org or search the web.

Resolutions:
	- "Para. 4" is an operative paragraph. The preamble has no numbers; a preambular statement cited as an operative one is "Wrong page/section/paragraph".
	- Read the verb. A claim that the Council *decided* or *demanded*, where it *called upon* or *urged*, is "Claim not supported".

Treaty bodies:
	- **Whose words:** a decision reports the author's claims and the State's observations at length before the Committee's own part ("Consideration of the merits", "Issues and proceedings before the Committee"). A claim that the Committee held something, supported by a paragraph that only reports a party, is "Claim not supported".
	- **Individual opinions** follow in the same PDF, often numbered from 1 again. Words from an opinion given as the Committee's are "Wrong page/section/paragraph", severity high; say whose opinion it is. `para` gives the Committee's paragraphs, `page` the opinions.
	- **Outcome:** take it from the Committee's last paragraphs, never from the database's "type of decision".
	- **General comments** are replaced over time (No. 36 replaced Nos. 6 and 14 on the right to life). Check the one cited; if the text presents a replaced one as current, it is "Outdated/superseded source", severity high; if it only cites it without saying that it is replaced, medium. A comment without a document of its own is in the compilation that the skill names.
	- A page of the compilation HRI/GEN/1/Rev.9 is not a page of the comment itself: check the page in the publication cited.

The Working Group on Arbitrary Detention:
	- **Quotations from a collection:** the Working Group repeats its phrases from opinion to opinion. Give `--text-file` the path that `get "WGAD Opinion 18/1997"` prints, which holds that opinion alone, never the whole collection's.
	- **Some early cases were only filed**, with a line in a list and no text of their own. A claim about what the Working Group found in such a case is "Claim not supported".
	- **Outcome:** take it from the opinion's disposition, for each State and each period, never from the database's category. In No. 57/2013 the database gives Sweden categories I and III, but the opinion filed the matter concerning Sweden. What "the source" (whoever brought the case) or the Government says is not the Working Group's finding.

The ILC:
	- **Article or commentary, and which paragraph:** "article 4 (3)" and "commentary to article 4, para. (3)" are different places. A quotation from the commentary given as the article's text is "Wrong page/section/paragraph".
	- **Whose view:** a Special Rapporteur's report is not the Commission's view, and a draft adopted on first reading or by the Drafting Committee is not its final text. A claim that "the ILC" held something, supported only by those, is "Claim not supported".
	- **Numbers change** between first reading, second reading and the treaty: draft article 27 of 1966 became article 31 of the Vienna Convention. Before you call a number wrong, see which text the reference means.
	- **Pages:** check a page in the publication cited. The Yearbook, the annual report and the ILC's own PDF of a text can have different ones.
	- **`UNREADABLE TEXT`:** use the annual report that the message names; it prints the same text. Name it as the source consulted.
