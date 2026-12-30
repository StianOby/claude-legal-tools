# 10) Documents of the EFTA Surveillance Authority (ESA)
Zotero first (§5): one search for all of these rows, `"Surveillance Authority"` with `qmode: "fields"`, instead of one per number. For what is not there, /esa:

| Source | Command | Note |
|---|---|---|
| College decisions, state aid decisions included ("Decision No 160/22/COL") | `decision`, then `para 160/22/COL 100` | The register gives the type of decision and the OJ reference |
| Letters of formal notice, reasoned opinions, closures, correspondence | `case 91314`, `find`, then `page` | Mostly without paragraph numbers |
| Competition cases | `competition`, `case` | |
| State aid guidelines | `guidelines <words of the name>` | See "State aid guidelines" in /esa: some links lead only to the adopting decision or an amendment. Check that the version cited is the one that applied at the time in question |
| Whether a State has implemented an act, according to ESA | `acts 32004L0038 --country NO` | |
| Press releases | `news` | Only when the manuscript cites the press release itself |

EFTA Court cases are in §11a, EEA status and dates in the other file of this step. For the national rules themselves, see §§6–7.

The reference:
	- Check the decision number, date, case number and addressee against the document's first page. The database's date, country and title can be wrong (`CHECK THE DOCUMENT`, `TITLE AND DATABASE DISAGREE`), and its document number can differ from the printed one: none of that is an error in the manuscript.
	- A number that belongs to another decision is "Citation format error" if the right one is plain from the text, else "Wrong source".
	- **A corrigendum, amendment or consolidated version** that `get` or `para` lists: check whether it changes the passage. If the manuscript quotes the old wording as current, say so in the description.
	- **OJ reference:** compare it with the register's. If the register's text and its link disagree, the link is not proof either: "Assessment uncertain", low, unless the OJ itself has been read.
	- **`NO NUMBERED PARAGRAPHS`:** a "para. 3" in the manuscript is then a section, a question or nothing. If the passage is there, the type is "Wrong page/section/paragraph"; give the section or question and the page. Severity low if the passage is there, otherwise as for any wrong pinpoint.

The claim:
	- **Whose view:** decisions report the arguments of the State, the complainant and the recipient at length before ESA's assessment. A claim that ESA held something, supported only by such a paragraph, is "Claim not supported", severity high. Read upwards to the heading before you decide.
	- **Whose document:** the same goes for a document tagged `NOT ESA'S VIEW`. If the tag is `author not given`, read the head and the signature first.
	- **The stage:** a letter of formal notice and a decision to open a state aid investigation are provisional, and a reasoned opinion is ESA's position. A claim that one of them established a breach or unlawful aid is "Claim not supported": only the EFTA Court establishes a breach, and only a final decision settles the aid. A closure does not by itself mean that ESA found no breach.
	- **A later step:** if the manuscript gives a case's status as current, look at the last documents in `case N`, and at the EFTA Court (§11a) if it was referred there. An outcome that the manuscript misses belongs in the description.
	- **Implementation status** is what the State has notified. `FUL` supports "Norway has notified full implementation", not "Norway has implemented the directive correctly". A claim that goes further is "Claim not supported", severity high. **Never stop at `FUL`:** search for EFTA Court judgments on the act (§11a), and give one that found a breach in the description, with its paragraph. Give the date of the lookup too.

When it is not there:
	- **Not found is not wrong.** ESA's database holds only what ESA has published or released. Look for a slip in the number or year first; otherwise the row is "source unavailable". A press release about a document that is not public does not replace it. If the claim goes further than the stage allows (above), open the description with "Visible without the source:" and say so.
	- **No PDF, only a reference to the *Official Journal*:** read the text there with /eurlex; `decision` and `get` say how (a CELEX or OJ number for `eurlex_fetch`, or a query that finds it). Make sure that it is the right decision: number, or date, State and aid. Check quotations with `quote_check.py --found`.
	- **The *Official Journal* often has only a notice** of a few lines. It can confirm the number, date, State, aid and outcome, and a wrong one is an error as usual. For a claim about the reasoning, a quotation or a pinpoint that the notice does not have, the row is "source unavailable", and the description says that only the notice was read.
	- **/eurlex is missing or does not have the text:** ask the user for the PDFs, for all of these rows together (§2, last paragraph of "Ask for everything at once"), and read them with `--file`. Without them the rows are "source unavailable".
	- `BLOCKED`: ask for the PDFs in the same way. Do not search the web.
