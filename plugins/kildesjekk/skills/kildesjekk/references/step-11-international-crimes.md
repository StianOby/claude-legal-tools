# 11b) International criminal courts, and national cases on international crimes
Zotero first (§5), as for any source. The points under "For every court" in `step-11-international-courts.md` hold here too: read them first. For the rest:

| Source | Skill | Command |
|---|---|---|
| ICC, with a document number ("ICC-01/04-01/06-2842") | /icl | `number ICC-01/04-01/06-2842`, then `para <code> 45` |
| ICTY, ICTR, their Residual Mechanism (IRMCT, MICT), SCSL, STL, ECCC, the Kosovo Specialist Chambers | /icl | `search --court icty --case Tadić --type judgment`, then `para <code> 120` |
| The judgment of the International Military Tribunal at Nuremberg | /icl | `page f21343 223 --printed` |
| The proceedings at Nuremberg (*Trial of the Major War Criminals*, TMWC, IMT) | /icl | `search --court nuremberg --title "Volume VI"`, then `page <code> 278 --printed` |
| The twelve American trials at Nuremberg (*Trials of War Criminals*, TWC: Krupp, Einsatzgruppen, the Medical Case) | /icl | `search --court nmt --case Krupp`, then `page … --printed` |
| Tokyo | /icl | `page 8bef6f 49,769 --printed` |
| National courts: genocide, crimes against humanity, war crimes, torture, universal jurisdiction; Bosnia, Kosovo's ordinary courts, Bangladesh; other military trials after the Second World War | /icl-national | `search --case Eichmann`, then `para <code> 12` |

The Rome Statute and other treaties are in §12, the Security Council resolutions on the ICTY and ICTR in §11c, and genocide cases before the ICJ in §11a. **Norwegian judgments** are checked in /lovdata-pro (§8), never in /icl-national.

The reference:
	- Check court, case, number, date, chamber and title against the document's first page. The dates, names and languages in the lists are the database's, and can be wrong: a difference between them and the manuscript is not a discrepancy.
	- **Which decision:** a case has many. "IT-94-1-T" is the trial, "IT-94-1-A" the appeal, "IT-94-1-AR72" an interlocutory appeal. Trial judgment given as the appeal judgment, or the other way round, is "Wrong source", severity high. *Tadić* alone can be the decision on jurisdiction (1995), the trial judgment (1997) or the appeal judgment (1999): see "A decision cited by name only" (§1).
	- **A document number that belongs to another document** is "Citation format error", severity medium, if the right one is plain from the text, else "Wrong source", severity high.
	- **Versions:** ICC documents come corrected (`-Corr`), redacted (`-Red`) and translated (`-tENG`), at times with other paragraph numbers. The script gives the corrected one, also when you ask for the number without `-Corr`: compare with that first. If words and paragraph agree, that is enough. If not, open the version the manuscript cites by its own code (`number` lists them all) before you call anything wrong. Citing a version that `get` marks `REPLACED` is "Outdated/superseded source", severity low, or higher if the words or the numbers differ.
	- "Judgement" with an e is the spelling of the ICTY and ICTR, and no error.
	- **TWC, TMWC and LRTWC are three series:** the American trials, the International Military Tribunal, and the *Law Reports of Trials of War Criminals* by the UN War Crimes Commission. One given for another is "Citation format error", severity medium. The twelve American trials given as "the International Military Tribunal" are "Wrong source", severity high.

The pinpoint:
	- `SEVERAL NUMBERED PARTS`: an opinion in the same PDF begins again from 1. See that the paragraph comes from the part cited (`--part 2`).
	- **Nuremberg and Tokyo have no paragraph numbers:** the pinpoint is the printed page. The judgment is also printed elsewhere (Cmd. 6964, 41 AJIL 172, the French and German editions), with other pages: check a page only against the edition the manuscript names. For TMWC vols. XXV–XLII the script has no printed numbers: read them on the page image.
	- **National judgments** often have no paragraph numbers, or `get` warns about them (`FEW NUMBERS`). Then the page decides, and several copies of one judgment can have different ones: try the others before you call a page wrong.
	- **Footnotes:** `grep <code> "fn 115"` finds a note. A note marked `may be cut`, `probably footnotes` or `not recognised` is checked with `page`.

The claim:
	- **Whose words:** judgments retell the parties' submissions and the trial chamber's findings at length. The heading does not show it: "Intent and knowledge" can open with the defence's view. Read the whole paragraph and those before it, never only the hit from `grep`, also for what you write in the description yourself. A claim that the court held something, supported only by such a passage, is "Claim not supported", severity high. So is one that rests on an indictment, a submission or, in the American volumes, on what stands `ELSEWHERE IN THE VOLUME`: that is mostly the parties' papers.
	- **Court or judge:** words from a separate or dissenting opinion given as the court's are "Wrong page/section/paragraph", severity high; say whose opinion it is. A claim about what the court held that only the opinion supports is "Claim not supported", severity high.
	- **Which chamber:** a trial chamber's view given as the Appeals Chamber's, or as "the ICTY's" settled view, is "Claim not supported", severity medium, or high if the Appeals Chamber held otherwise.
	- **Is it still good law?** For every claim that rests on a trial judgment, look for the appeal (`search --case … --type judgment --sort newest`). If the holding or the conviction was reversed and the text does not say so: "Outdated/superseded source", severity high. Name the appeal judgment and its paragraph. For national cases the database seldom shows a later judgment: if you have not seen the last instance, say in the description that a later one could not be ruled out.
	- **The crime and the outcome:** check who was convicted, of what, and in which capacity (committing, aiding and abetting, superior responsibility), in the disposition and not in the summary. A mistake here concerns a real person: severity high.
	- **"X testified", "the court never dealt with …", "the first judgment to …":** neither skill can disprove such a claim. The site cannot search the text of many documents, the index of names at Nuremberg is a scan, and the national cases are a random selection. Never report a discrepancy because a search came back empty; if you find nothing, use "Assessment uncertain", severity low, and say what you searched.

Quotations:
	- `--text-file` takes the path that `get` prints after `Text:`. The file has the whole PDF, opinions included: compare the page the script gives with the pinpoint.
	- **`WRONG LETTERS`** (ICTY judgments from around 2000: "^elebi}i"): the fault is in the PDF. If the difference is only that, use `--explained`, and report no discrepancy.
	- **`SCANNED PAGES`** (Nuremberg, Tokyo, older judgments of the ICTR): look at the page image before you report a misquotation, and before you say that a passage is not there. Whole lines can be missing.
	- **`TEXT TWICE`**, often on the page with the verdict, and **`SCAN WITHOUT TEXT`, `UNREADABLE TEXT`, `COLUMNS`** in national cases: read the page as an image, and use `--by-eye` with the words you read there.
	- These texts show no italics. Look at the page image for a quotation with emphasis, with "(emphasis added)" or "(emphasis in original)", and for one without emphasis that holds foreign words (*de facto*, *vis-à-vis*) or case names: see "Check the emphasis too" (§3).
	- **Translations** (§3): say in the description if the only English text is unofficial.

When it is not there:
	- **Not found is not wrong**, least of all in /icl-national: "not in this database", never "no such case". Look for a slip in the number, name or year first; German, Dutch and Norwegian judgments stand there without names, so search by court, date and case number. Otherwise "source unavailable".
	- The ICC's own site refuses scripts, and the tribunals' record site needs a login. Do not try them, and do not search the web, though /icl-national suggests it for other tasks. Ask the user once, for all rows together, for the PDFs, and read them with `--file`.
	- **Time:** legal-tools.org asks for ten seconds between requests, and each skill stops at 40 documents an hour, with no way round it. Take all rows that cite the same judgment together, give each call 180 seconds (300 for the first one on a Nuremberg volume), and go on with other rows if you are stopped.
	- If only one of the two skills is installed, the other's cases are "source unavailable": they do not stand in for each other.

**People:** where a national court has hidden a name, do not add it in the worklist. If the manuscript names the person, leave it at that.
