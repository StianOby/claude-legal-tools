# 11g) Courts of the Americas and Africa
Zotero first (§5), as for any source. The points under "For every court" in `step-11-international-courts.md` hold here too: read that list first, not the rest of the file. For the rest:

| Source | Skill | Command |
|---|---|---|
| Inter-American Court of Human Rights, judgments ("Series C No. 172", "Serie C No. 172") | /iacthr | `case "C 172"` for the data and what followed, then `para "C 172" 134 --lang en` |
| The same, advisory opinions ("OC-23/17", "Series A No. 23") | /iacthr | `para "OC-23/17" 59 --lang en` |
| The same, orders on compliance and provisional measures | /iacthr | `case <the main judgment>` gives the id, then `get <id>` and `para <id> 32` |
| African Court on Human and Peoples' Rights ("Application No. 006/2012") | /african-courts | `case "006/2012"` for the decisions and their ids, then `para <id> 107` |
| ECOWAS Court of Justice ("ECW/CCJ/JUD/06/08") | /african-courts | `case "ECW/CCJ/JUD/06/08"`, then `para "ECW/CCJ/JUD/06/08" 75` |
| East African Court of Justice ("Reference No. 1 of 2007") | /african-courts | `case "EACJ Reference No. 1 of 2007"`, always with EACJ before the number, then `page … 16` or `para` |
| COMESA Court of Justice | /african-courts | `case Polytol`, then `get <id>` |

**The two commissions are other bodies, and no skill has them:** the Inter-American Commission ("Report No. 40/04", "Case 12.053", precautionary measures) and the African Commission ("Communication 155/96", *SERAC v. Nigeria*). Ask the user for the PDFs, once for all rows, and read them with `--file`. Otherwise "source unavailable". A Commission decision that the text gives as the Court's is different: that shows without the PDF (next point).

The reference:
	- **The wrong body:** a Commission report or communication given as a judgment of the Court, or the other way round, is "Wrong source", severity high, with checked = yes, when `case` or `search` for the parties and the number shows no such judgment of the Court. Say in the description that the Commission's text was not read. So is an application number of the African Court given as the European Court's.
	- **"Series A" and "Series C"** are used by other courts too: Series A by the European Court and the PCIJ. Go by the court that the text names. If it names none, and the case name does not settle it, "Ambiguous reference".
	- **Several decisions in one case:** preliminary objections, merits, reparations and interpretation can be separate judgments with numbers of their own (*Velásquez Rodríguez* is Series C Nos. 1, 4, 7 and 9). In the African Court, all decisions in a case share the application's number, and the one meant is known by its date and stage; an application for review or interpretation can have a new number or keep the old one. The right case with the number or date of another of its judgments is "Citation format error", severity medium, if quotation and claim show which one is meant; if the claim rests on the wrong one, "Wrong source", severity high. A date that fits no decision in the case is also "Citation format error", severity medium.
	- **Names differ, and that alone is no discrepancy:** titles in Spanish or English, "I/A Court H.R." or "Corte IDH", popular names (*Street Children* is *Villagrán Morales*; *Ogiek* is *African Commission v. Kenya*). Compare with the first page of the decision in the language cited, not with the list.
	- **Take date, parties and kind of decision from the first page.** The lists have errors: `THE PARTIES ARE DOUBTFUL` and `CHECK THE DOCUMENT` (African Court), and names, dates and "judgment" for ruling or order in the EACJ's. An error in the list is none in the manuscript. The EACJ's division is sometimes only on its site (`case`), as for *Katabazi*: check a division that the text names against it, and do not ask for one that the text leaves out.
	- **Not found is not wrong.** The Inter-American Court's database lacks a few judgments and gets new ones late, IHRDA's list of ECOWAS decisions is not the Court's own, and the EACJ's gives most decided cases no number. Search by the parties, and look for a slip in the number. A number that belongs to another case is a discrepancy; one that turns up nowhere is "source unavailable", with what you searched in the description.

The pinpoint:
	- **Numbers that start again:** the operative part of an Inter-American judgment, and every separate opinion, count from 1 again; its orders have three runs (Visto, Considerando, the operative paragraphs). `para` gives the main run; `--part` the others. An African Court judgment carries its operative part in the last numbered paragraph, with roman numerals. Words from another run than the one cited are "Wrong page/section/paragraph".
	- **Paragraph numbers agree between the languages, pages do not.** A page reference is checked in the version cited.
	- **EACJ judgments** from the first years have no paragraph numbers: the page of the PDF is the pinpoint.

The claim:
	- **Whose words:** these judgments set out at length what the parties and the Commission argued. The scripts name the section (Inter-American Court) or the side of the line "***" (African Court since about 2018). Older African Court judgments, and those of the ECOWAS Court, the EACJ and the COMESA Court, have no such help: read the paragraphs around. A claim that the court held something, supported only by a party's argument, is "Claim not supported", severity high.
	- **A separate opinion** given as the Court's view: "Claim not supported", severity high, or "Wrong page/section/paragraph" if the Court says the same elsewhere. Name the judge.
	- **A violation** must stand in the operative part. The tags of the databases for articles and findings, the official summaries, IHRDA's summaries and the EACJ site's "verdict" only help you to find the passage. A court can also repeat its view of a rule without finding a violation in the case: the text must not say more than that.
	- **What followed:** `case` lists interpretation, review, reparations and orders on compliance. A claim that a State has or has not complied needs the newest order, not the judgment. If a later decision changed the point the text rests on, and the text does not say so: "Outdated/superseded source", severity high.
	- **"The first case …", "the Court has consistently held …", a number of cases:** no search sees everything. The full-text search of the African Court and the ECOWAS Court lacks many decisions, and that of the EACJ sees no judgments at all. Never report a discrepancy because a search came back empty; use "Assessment uncertain", severity low, and say what you searched.

Quotations:
	- `--text-file` takes the path that the scripts print after `Text:`.
	- **Language:** compare with the version in the language quoted. /iacthr reads the database's Spanish unless you give `--lang en`; /african-courts takes `--lang fr`, `pt` or `ar`. The line `LANGUAGE` says which text the decision itself calls authentic. Quoting another official version is no discrepancy. An English quotation from a decision with no English version is the author's translation: compare the meaning (§3, "Translations").
	- **The Inter-American Court's database** is a copy. When a quotation differs from it, compare with the Court's own PDF (`--pdf`) before you record a discrepancy. That works for Series A and C only.
	- **ECOWAS judgments are IHRDA's copies.** Lines that begin with "×" (`TEXT INSERTED BY IHRDA`) are not the judgment. If they alone support a quotation, it is not confirmed. Say in the description that the text is IHRDA's copy. IHRDA can also have a scan of the signed judgment, as for *Koraou*: `case` and `get` name the other record. When a quotation differs, look there before you record a discrepancy.
	- **Scans:** most African Court judgments before 2020 are machine-read, so look at the page before you call a difference an error. EACJ judgments since about 2015, most COMESA decisions and ECOWAS decisions since 2022 mostly have no text at all: find the place as the script says, read the page image, and use `--by-eye` with `--found`. That is access to the source, so the row can be closed.
	- The text shows no italics: see "Check the emphasis too" (§3), and look at the page image.

When it is not there:
	- **`COULD NOT CHECK`** says nothing about the reference. The Inter-American Court's site gives the same answer when an English version does not exist and when it stops the script: ask the user to open the link, once for all rows, and read the PDFs with `--file`.
	- **courtecowas.org and africanlii.org** ask Claude's programs to stay away. Never fetch from them; give the user the link.
	- **Time:** each skill stops at 40 documents an hour, with no way round it. Go on with other rows, and take all rows that cite the same decision together. `case` and `search` do not count.
