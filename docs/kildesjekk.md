# kildesjekk: decisions

## Group libraries: deferred (2026-12-01)

kildesjekk searches only the user's personal Zotero library (SKILL.md §5:
"do not pass `library_type` or `library_id`"). Zoteus itself handles group
libraries: pass `library_type: "group"` with the numeric `library_id` from
`zotero_groups`. In current releases (checked 2026-12-01), `zotero_semantic_search` also takes
`libraries: "all"` or a list such as `["user", "group:4308632"]`.

Support was drafted and withdrawn before it was committed. **Why deferred:** a
user may belong to many groups, and most of them will hold nothing useful
for a given manuscript. Searching each group for every reference that the
personal library misses would cost many tool calls for little gain. The
shared Norsk henvisningsstandard group (id 4308632) also holds metadata
only, no PDFs, so it can confirm a citation but cannot verify a quotation.

The draft, should this be taken up again:

- Call `zotero_groups` once at the start of §5. Search the personal library
  first, and fall back to each group only when the source is missing or has
  no full text.
- Item keys are unique only within a library: `zotero_get_item` and
  `zotero_get_fulltext` must get the same library arguments as the search
  that found the key.
- Name the group, with the item key, in the "link/reference to the source
  you have consulted" column.
- A group item without an attachment confirms details only; look for the
  same work elsewhere before leaving the row as checked = no.

A cheaper variant to weigh: let the user name the groups worth searching
(or none) at the start, instead of trying them all.

## Preparatory works: search by number; regjeringen wired in (2026-12-02, 1.7.9)

**Zotero lookup.** Bill items now keep the session in `session` with an en
dash ("1998–1999"), as the reference library and the regjeringen,
stortinget and stortinget-historisk Zotero items do. The old recipe searched
the session as cited ("1998-99") and relied on Zoteus's broadened search
reaching `codeVolume`. Probes on the local API (2026-12-02): a short
session ("1998-99") never matches; a full one ("1998–1999", also typed
"1998-1999") does in `everything` mode, as does a single year; the quoted
number (`"71 L"`) finds the item. 1.7.9 first said no session ever matches;
corrected in 1.7.10 after testing the group library. §7 and
`references/zoteus-prepworks.md` now search series, number and session
together, each quoted (`"Ot.prp. nr." "3" "1998–1999"`: 1 hit; the number
alone: many), then the number alone, then one year of the session, and
still accept `codeVolume` and short sessions in older items.
1.7.13 (2026-12-02, after a Cowork timeout): the series is left out of the
query. Matching is inside words and covers PDF text, so `"Prop."` hits
every "proposisjon": `"Prop." "171 L" "2012–2013"` took 30 s on the
maintainer's library (Zoteus times out at 25 s), `"171 L" "2012–2013"`
6 s. Number and session first; the series is checked with
`zotero_get_item`. Also from the test (Run A): Zotero searches one
call at a time in §5; four parallel searches timed out together.

**regjeringen in §7.** Listed among the skills; its rows need the local
shell and a connected folder, asked for up front like lovdata-api's; one
call per reference. Added checks: ministry and title against `doc`, a wrong
Prop. letter (regjeringen 0.2.2's NOTE) as a citation format error,
Prop. 1 S without a ministry as an ambiguous reference, finding a
quotation's page with `pages REF 1-999`, a rundskriv's own date over the
web date, and preliminary editions and correction letters.

## No connected folder: government documents go to lovdata-pro (2026-12-02, 1.7.11)

Maintainer's decision: when the user declines a connected folder, the
government-document rows (Prop., Ot.prp., St.prp., St.meld., NOU, rundskriv)
are checked in lovdata-pro, as when regjeringen is not installed, and the
reply says the text is Lovdata's. Meld. St. (not in the lovdata-pro skill)
stays "source unavailable". Statutes and Bokhylla books keep the strict rule.

## One step for international courts (2026-12-15, 1.9.0)

The steps for the EFTA Court (11), the ICJ and ITLOS (13) and the ECtHR (14)
are one step 11: a table of courts with their skills, and common rules. The
separate steps repeated each other, and 1.8.0's ITLOS text repeated the itlos
skill, with one error (the Digest does not give first pages). What is special to
a court belongs in its own skill; the table only notes what a source check can
get wrong. CJEU cases stay in §9, since they use the same MCP as EU legislation.
A report reference (§11) or a Storting page (§7) that cannot be confirmed
is at least yellow ("Assessment uncertain", low), never green (maintainer).
The Cowork test (8 references, 2026-12-15) found every planted error; it led to
the rules for a decision attributed to the wrong court, for asking for ICJ PDFs
once (how to reach them is in the icj skill), and for a verbatim quotation at the wrong pinpoint.
A new court needs one row. Books are now §13, "not found" §14, the final
verification §15; step numbers in older notes and commits are the old ones.

## Arbitral awards: pca, icsid and unriaa (2026-12-22, 1.17.0, issue #70)

Three rows in the table of step 11, and a short list of rules for awards. The rules
cover what a source check can get wrong: a case missing from the PCA's list is not
an error, while an unknown ICSID case number is one, since ICSID lists every case;
ICSID lacks many awards, so the user is asked for those PDFs at the start, together
with the ICJ ones; RIAA pages are checked in unriaa only; and a paragraph that
reports a party's argument does not support "the tribunal held". (pca and unriaa
were linked in 1.14.0 and 1.15.0 and taken out in 1.16.0: linking is a separate step.)

## UN documents and the ILC: un-doc and ilc (2026-12-24, 1.18.0)

Step 11 has a second file, `step-11-un-documents.md`, read only when a text cites these
sources. They are neither court decisions nor treaties, and a step of their own would
have renumbered all the later ones. The rules cover what a check can get wrong: an
individual opinion or a party's argument given as the Committee's, a Special
Rapporteur's view or a first-reading draft given as the ILC's, article against
commentary, and pages of the Yearbook against those of the report. `NOT FOUND` is
never an error in the manuscript by itself. Since the PDFs' text has no italics,
emphasis is settled on the page image.

**Live test (2026-12-24):** a manuscript of 13 notes with nine planted errors. All nine
were found with the right correction, the four correct notes passed, and the claim in
the text behind note 11 got a row of its own. A provision in the
text keeps its own row also when the note cites it (maintainer: two rows are better than
a more complex rule). Changes in 1.18.1: a replaced general comment has a type and a
severity, and the four skills missing from `dependencies` were added.

## Council of Europe: coe-monitoring and coe-docs (2026-12-26, 1.21.0)

Step 11 has a third file, `step-11-council-of-europe.md`, read only when a text cites these sources. The rules cover what a check can get wrong: a view that a
report only retells, a State's reply or the Committee of Ministers given as the expert body, a grade raised ("invites" to "urges"), a replaced
recommendation, the repeated numbers in a recommendation, checklist questions without a number, a wrong number in the search, and the
two official wordings of the 2025 Checklist.

quote_check.py was run on 613 passages of 10-60 words from 17 real texts of the two skills (2026-12-26): 593 exact, page breaks and columns included. 19 differed in emphasis
only, 18 of them in the 2016 Checklist, whose comments are in italics throughout; hence the rule about whole paragraphs. One failed at a running head
("Opinion No. 1294/2026"), and says so.

**Live test (2026-12-26, 1.21.0):** a Markdown manuscript of 12 notes with nine planted errors. All nine were found with the right correction, and the three correct notes
passed. Missed: a recommendation described as binding ("reguleres") in a row that already had another discrepancy. Changes in 1.21.1: a rule for rows with
more than one fault, severities for wrong numbers and grades, the language of the descriptions (the user's), `coverage` for Markdown, and a paragraph hint that knows
rules (60.6.a, not 59) and says when the numbers begin again ("1, in a list, under a heading or in a separate opinion after 100").

## International crimes: icl and icl-national (2026-12-28, 1.22.0)

Step 11 has a fourth file, `step-11-international-crimes.md`, read only when a text cites these sources. The rules cover what a check can get wrong: trial for
appeal, a holding reversed on appeal, a party's words or an opinion given as the court's, the three series on the post-war trials (TMWC, TWC, LRTWC), pages of an
edition the manuscript does not cite, and faults in the PDFs' letters. A search without hits is never a discrepancy: neither skill can show that something does not exist.
Norwegian judgments stay with lovdata-pro.

**quote_check.py and footnotes.** Of 570 passages of 10-60 words from eleven judgments, 502 were exact and most of the others failed at a page break: the marks `[fn N]` were
taken out first, so the notes at the foot of the page looked like text left out by the author. The script now remembers where the notes stand. Of 354 passages laid across a page
break with footnotes, 350 are exact (the other four are faults of the test), and a quotation that leaves out the last words above the notes is still refused.
The paragraph hint passes over notes, and no longer takes the page number in a footer ("12 Case No.: ...") for a paragraph. 720 passages from other skills'
texts got the same verdict before and after.

**Live test (2026-12-28, 1.22.1):** a manuscript of 10 notes with seven planted errors. All were found with the right correction, and so were a lost italic, a replaced version of an ICC
document and a quotation cut before an alternative, none of them planted. Changes in 1.22.2: `quote_check.py` says how the source's sentence goes on after a longer quotation, and
names words that are often in italics when the source's text has lost them; missing italics on foreign words and case names are "low"; rules for quotations cut short, for translations
nobody cites, and for which version of an ICC document to compare with. A rule for users who do not want Zotero was left out as unnecessary (maintainer).

**Parts of step 11 (maintainer, 2026-12-28, 1.22.1):** 11a courts, 11b international criminal law, 11c UN and ILC, 11d Council of Europe, one file each. Not split into
case law and documents: `coe-monitoring`, `un-doc` and `icl` all have both, so one skill would belong to two steps, and steps 12-16 would have to be renumbered.

## WTO law: wto (2026-12-29, 1.23.0)

Step 11 has a fifth file, `step-11-wto.md` (11e), read only when a text cites these sources. It also covers the text of the WTO agreements, which would otherwise belong in
step 12: one skill has both, and /untc keeps the UNTS pages, parties and dates. The rules cover what a check can get wrong: panel for Appellate Body, a party's argument inside
"FINDINGS", a panel finding reversed on appeal, a report never adopted, a page in the DSR (which the PDFs lack), and documents only on docs.wto.org, which the user downloads.
Zotero export of WTO reports is deferred, as for the other case law skills (maintainer, 2026-12-29).

**quote_check.py and marks inside a quotation.** The script accepted other quotation marks inside a quotation, and a quotation across a page break, but not both at once. WTO reports
quote so often that it mattered: of 427 passages across a page break in 151 cached WTO texts, with the inner marks changed, 138 were refused. Now 426 pass, as "marks" where the marks differ
(the last has "[i]f" beside the break). With the marks unchanged 426 passed both before and after, and so did 1,101 of 1,102 passages within a page.

**Live test (2026-12-29, 1.23.0):** a manuscript of nine notes, seven of them with an error or a document the skill lacks. All ten rows were right. Changes in 1.23.1: a word left out at the
edge of a quotation is reported as left out, not as another word; where the words occur several times, the script says how the sentence goes on at each place (at most four); WTO documents the
user must download are on the list of what to ask for at the start; and a rule for which text to compare with on a "Wrong source" row. wto 0.1.6 says that a ministerial declaration is
not covered, and names the file and page of a report that is in several files.

## International administrative tribunals: iat (2026-12-29, 1.24.0)

Step 11 has a sixth file, `step-11-administrative-tribunals.md` (11f), read only when a text cites these tribunals. The rules cover what a check can get wrong: a UNDT judgment
vacated on appeal, UNDT for UNAT, a party's argument or a quoted staff rule given as the tribunal's words, UNAT's account of the judgment below, a dissent, considerations and pages in old
ILO judgments, the Registry's extracts, and which language is authentic. The former UN Administrative Tribunal goes to un-doc, EU staff cases to eurlex.

`quote_check.py` needed no change: of 101 passages laid across a page break in 20 cached texts, 101 were exact, and 239 of 240 within a page.

**Live test (2026-12-29, 1.24.0):** a manuscript of eleven notes, eight with an error and one judgment the skills lack. All eleven rows were right. Changes in 1.24.1: rules for a pinpoint that
carries only part of the claim ("Wrong page/section/paragraph", low), a number that does not exist (high), a tribunal quoting its own case law, a failed search for an appeal, and judgments
un-doc lacks; `quote_check.py` says that a number can belong to a separate opinion, and stops at the end of a sentence that ends in a bracket.

**Incomplete references (maintainer, 2026-12-29):** a reference that is right but lacks what a reader needs to find the source is "Citation format error", severity low, for every kind of
source. The live test of 1.22.3 had shown that there was no rule.

## Courts of the Americas and Africa: iacthr and african-courts (2026-12-31, 1.25.0)

Step 11 has a seventh file, `step-11-regional-courts.md` (11g), read only when a text cites these courts. The rules cover what a check can get wrong: a Commission's report given
as the Court's judgment, "Series A" that is also the European Court's and the PCIJ's, one of several judgments in a case, paragraph runs that start again, a party's argument given as the
Court's, a database tag taken for a finding, articles that IHRDA inserted, scans, and which language is authentic. "Not found" is never a finding, as none of the lists is complete.
The two Commissions have no skill: the user gives the PDFs.

`quote_check.py` needed no change: of 472 passages in cached texts from both skills, 154 of them across a page break, 467 were found; the other five were cut in the middle of a footnote marker by the test.

**Live test (2026-12-31, 1.25.0):** a manuscript of nine notes, seven with an error. All nine rows were right. 1.25.1: when a Commission's decision given as the Court's is settled without the
PDF, the severity of a date that fits no decision, the EACJ's divisions, and IHRDA's second record; the skills print the text file's path with `para` too.

## Iran–United States Claims Tribunal: iusct (2027-01-01, 1.26.0)

Step 11 has an eighth file, `step-11-iran-us-claims-tribunal.md` (11h), and not a section in 11a: the rules are many, and few texts need them. They cover what a check can get
wrong: four series that each count from 1, several awards in one case, an opinion or a party's contention given as the Tribunal's view, awards on agreed terms cited for the law, and scans.

**The Reports (Iran-U.S. C.T.R.)** are in no skill, so 11h replaces 11a's rule on report references. A first page that Cambridge's table of cases gives for the named case counts as confirmed. A page
inside an award cannot be confirmed: "Assessment uncertain", severity low, but only when it is the text's only pinpoint. A green row with a note was tried in 1.26.2 and taken back in 1.26.3 (maintainer, 2027-01-01). iusct's way of estimating a page from later decisions is left out, as it
costs many downloads for each row and proves nothing.

`quote_check.py` needed no change: of 247 passages from eleven texts (scans, opinions, and award 604 with real text), 123 of them across a page break, 239 were found. The other eight were
altered by the test itself (brackets, footnote markers and headings at a page break).

**Live test (2027-01-01, 1.26.0):** ten notes, eight with an error. All ten rows were right. 1.26.2: one rule instead of two for words from an opinion, `grep` in the opinions too, and lost accents in scans;
iusct 0.1.3 and 0.1.4 say when the chamber differs, when words after a number were passed over, and when the table has a similar name on another page.

**Live test of 1.26.3 (2027-01-01):** five notes and three iusct commands, all as expected. 1.26.4: a lost accent is "Quotation not verbatim", low, also when the text cites the Reports (maintainer);
the run had found two rules that fitted. iusct 0.1.5 has four small fixes from the same run (`docs/iusct.md`).

## ESA: esa (2026-12-24, 1.19.0)

Step 10 has a second file, `step-10-esa.md`, read only when a text cites the EFTA
Surveillance Authority. It is in step 10, not 11, since ESA is not a court. The rules cover what a check can get wrong: the State's or complainant's
argument given as ESA's, a provisional step given as a finding, `FUL` given as
correct implementation, section or question numbers cited as paragraphs, and errors in ESA's
own database. Decisions that are only in the Official Journal are read with /eurlex since 1.24.2
(2026-12-30; esa 0.2.0 and eurlex-mcp-server 2.7.0, `docs/esa.md`); before that the user downloaded the PDFs.
The OJ often has only a notice, which cannot show what the decision's reasoning says.

**Asked up front (maintainer, 2026-12-30, 1.24.2):** only the folder, the quick Zotero lookup and missing skills. The list had grown to nine
points, with lookups at nb.no, the ICJ, ESA, the WTO and the tribunals before the check began, and so done twice. What single
sources need from the user is now collected during the steps and asked for in one message.

A Desktop run of 1.18.1 (not 1.19.0) on seven ESA references found all the planted errors by using
/esa outside the instructions. Its other findings went into 1.19.0: "Visible without the source:" in
the description of a "source unavailable" row whose error shows anyway (the discrepancy columns stay
empty, so invariant 3 and the statistics hold), what to do when `localApi` is `false`, a name for
pasted text, and one final validation (`finish`) instead of two.

The live test of 1.19.0 got all seven rows right. 1.19.1 took in its remarks: a search for EFTA Court judgments
behind `FUL`, severities, OJ-only decisions in "Ask for everything at once", where to note what was found on a "source unavailable"
row, one Zotero search for all ESA rows, and loading only the Zotero tools that are used.

## Only the skills a text needs (2026-12-22, 1.17.0)

Maintainer: few manuscripts cite ITLOS or arbitral awards, so the demand for every
skill should be softened. kildesjekk now sorts the extracted references with a table
of what citations look like (§1, "Which skills this text needs"), names only the
missing skills that the text needs, and lets the user install them or go on without.
Those rows are "source unavailable" with a fixed wording ("Not checked: needs /…,
which is not installed"), so that a later session finds them again. The README has a
core group and an as-needed group. A detection script was not made: Claude reads every
reference anyway. A new skill needs a row in the table as well as in its step.

## New editions of books (2026-12-15, 1.10.0, issue #34)

The maintainer wanted a brief check of the bibliography at the very end, not a
check per reference. So §15 runs once, just before the final verification (now §16), and its
result is a separate sheet: an older edition can be cited on purpose, and the
discrepancy statistics stay as they were.

**Source:** the SRU search of the Norwegian academic libraries' union catalogue
(`bibsys.alma.exlibrisgroup.com/view/sru/47BIBSYS_NETWORK`): open, no key, under
2 s per search, with edition statements, editors and foreign books. nb.no's
catalogue was not used because it mainly covers Norwegian books. Works from a home
connection and from Cowork's cloud (test 2026-12-15: six books in 2.7 s, all as
expected).

Found in the probes, and handled in `new_editions.py`:

- `alma.title="…"` matches a phrase; `alma.title all "…"` matches the words.
- `alma.creator` covers editors as well as authors.
- E-book records often carry their own edition count (Graver's *Alminnelig
  forvaltningsrett*: an e-book from 2023 marked "1. utgave", the print book's
  5th being from 2019). A later record counts only if its number is above those
  already out in the cited year, and e-books are used only when there is no
  later print record.
- A title can take up the author's name (*Brownlie's Principles …*).

Known gaps: an edition with a new title, or one that no longer names the person
searched for.

## Extraction and worklist script (2026-12-16, 1.11.0)

From a live setup on a 97-note Word chapter without a bibliography. The maintainer's
decisions:

- **Every mention** of a numbered provision in the main text gets a row (one row
  per provision per section was offered as the cheaper alternative). The cost is
  kept down by checking identical rows once.
- **Quotations** go on the source the text points to, else on the first
  reference in the note, and move if they turn out to come from another one there.
- **`word_manuscript.py` extracts and does not split.** The session's own splitter (on
  `;`, "Se også", "og") cut a list of WT/DS numbers in three and a pair of
  references in the wrong place, and needed a hard-coded list of phrases and
  skipped notes. Its quotation search took only passages with the note marker
  right after them: 22 of 65.

What a .docx holds beyond its text, and the script writes out: Zotero citation
fields carry the item key (38 citations in that chapter), and `REF` fields carry
the target of a cross-reference. One of the chapter's fields printed another number than its
target's. Heading numbers are computed from `numbering.xml`, as pandoc drops them.
Pages are not in the file (only Word's last layout), so rows are keyed by section.

Emphasis set by a paragraph style is not marked: it is the layout of a whole
paragraph (a block quotation in italics), not the author's emphasis.

`worklist.py update` exists because a helper script wrote results to the wrong
columns and overwrote the reference and quotation on 16 rows without an error.
The working copy stays in the cloud, where the validator runs; the folder on the
user's computer gets copies. Running the validator in the local shell was the
alternative, but needs the local route's packing and a pip install there.

## Findings from the first full run on 1.11 (2026-12-16, 1.12.0)

174 rows, 30 discrepancies, 9 sources unavailable. `word_manuscript.py` missed no
quotation: every passage that stood on no row was a term or a title.

- **nbno guessed printed pages from file names**, though nb.no's manifest gives
  them as canvas labels and marks the title page ("Tittelside"). For all three
  books in the run the labels agree with the offsets found by trial. `--pages` now
  goes by the labels, and `--title-page` is new (nbno 2.3.0). The page check had also
  passed a marbled endpaper as p. 1: Tesseract reads stray digits in it. A
  number now counts only on a page with readable words.
- **One description on seven different claims.** Two groups of provision rows in the
  main text got the same "provision exists and says what the text describes".
  The validator prints a note for this.
- `worklist.py` got `init`, `add` and `finish`, since the first sheet was still
  written by hand and the closing statistics never reached the Metadata sheet.
  A batch `update` saves the good results and lists the refused ones; it was
  all or nothing in 1.11, and one bad entry sent 40 results back.
- **Not done:** a smaller nbno helper for pasting again after the login
  redirect. The run trimmed it by hand to save tokens, and it worked.

## One file per source step (2026-12-21, 1.13.0)

SKILL.md had grown to 85,000 characters, all loaded at the start of every check.
§§5–13 are now in `references/step-NN-….md`, moved word for word, and SKILL.md
says to read a step's file when the step has rows. Step numbers are unchanged, so
"§12" in any file still means that step. This has nothing to do with the withdrawn
subagent design (`kildesjekk-subagents.md`): one conversation still does everything.
To watch for in a test: a step done without its file having been read.

**Cowork test, 2026-12-21 (1.13.1):** a 20-note text with nine planted errors; all
nine found. By the session's own account it read all nine step files in full before
the first check, but all at the start, and it printed several files at once: the
output was cut off, so `zoteus-caselaw.md` was read only in part and
`zoteus-prepworks.md` not at all. Hence the rule in 1.13.2: one file per command,
read the rest if the output is cut off, and each step's file when the step begins.

The two files are gone since 1.13.2: they mostly repeated §§5, 7 and 8, and what only
they had is now in steps 7 and 8. (Mentions of them above are from before that.)

**Rt. searches (1.13.2).** Measured on the maintainer's library through Zotero's local
API: most Rt. judgments there are older entries with only a title in Lovdata's form
("Rt-1997-337 (…)") and no `reporter`, and other users' libraries are probably alike.
On eight items, five of that kind and three filled in properly:

| `q` (`fields`, `case`) | "Rt-…" titles | "Rt. … s. …" titles |
|---|---|---|
| `Rt. 1997 s. 337` (as cited; the old recipe) | 0 of 5 | 3 of 3 |
| `"Rt." "1997" "337"` | 0 of 5 | 3 of 3 |
| `"Rt" "1997" "337"` | 5 of 5 | 3 of 3 |
| `Rt-1997-337` | 5 of 5 | 0 of 3 |

The third is the recipe now: one to five hits, settled by year and first page.

## ECtHR: the Court's paragraph or a judge's (2026-12-24, 1.17.1)

hudoc 1.6.0 added `paragraph`, `opinions` and `publishedby`; step 11 now uses
them. A separate opinion's words given as the Court's are severity high, although
a wrong paragraph is normally medium: the reader is told that the Court said what
a judge, often in dissent, said. The rule also covers judgments read in Zotero
(step 5), since the PDF there has the same restarted numbering.

## Quotations compared by a script (2026-12-25, 1.20.0)

`update` refuses "no discrepancy" on a row with a quotation until
`scripts/quote_check.py` has found the quotation in the source's words, or the row
says why a script could not compare. It grew out of 1.7.0's script (commit 7e2d69a,
`docs/kildesjekk-subagents.md`), without the subagents, batches and evidence files.

**Where the source's words come from,** best evidence first: a receipt from
lovdata-pro, a text file, a passage Claude copies. A better one is never overruled by
a copied passage that happens to match. Files work for every skill that runs in
`Bash`. The local shell's files must be saved in the connected folder and staged;
Zotero and eurlex give their text only to the conversation.

**The weakness is the copied passage.** Claude may type the manuscript's word. What
limits it: the passage must hold at least three words more than the quotation (so the
quotation itself cannot be pasted back), SKILL.md says why it matters, and `finish`
counts these quotations by themselves. It cannot be ruled out.

**Receipts** (lovdata-pro 1.6.0; the maintainer chose this over leaving `checkQuotes` as it
was). The worklist script cannot see the browser tab. `checkQuotes` therefore returns,
for a quotation it finds, `LP1|path|pages|note|code`, where the code (FNV-1a) covers
the path, the pages and the quotation with its emphasis. The script computes it again
from the quotation in the row, so a receipt for other words, or a skipped check, does
not pass. It guards against carelessness, not against a forged code. The helper (JavaScript) and
`quote_check.py` implement the same rules; `tests/kildesjekk/receipts.json` runs
through both. The helper is stricter in one thing: it gives no receipt for a quotation with
emphasis from a document without any, since Lovdata's text would have shown it.

**Decisions**
- Two columns beside the quotation, "source's words" and "quotation check". Older
  worklists get them at the end, with the first quotation compared; what was checked
  before says "not recorded (earlier version)" and is no violation.
- A final full stop or comma inside the closing mark that the source lacks passes, with
  a note (maintainer, 2026-12-25). Straight and curly forms of a mark are the same.
  Another kind of mark inside the quotation is refused: §3 makes it a low discrepancy.
- An image: the row can be green, with the reason (`--by-eye`) and the words Claude
  read (`--found`), which are compared like any others.
- `--explained` accepts a difference that is settled, and keeps both in the row. It
  cannot turn "not found" into a match.
- A row with a discrepancy is saved without a comparison, and says "not compared".

**Live test in Desktop** (2026-12-26, 13 notes): all quotations settled at the first
answer, no wrong refusals, and receipts worked in a logged-in Lovdata Pro tab. Two extra
tool calls in all. Claude found both misquotations itself and recorded them, so no
refusal was seen live. Fixed after it (1.20.1): the hint "last paragraph number before
it" read "22. juli" as paragraph 22, and missed the EFTA Court's numbers, which have no
full stop. Such numbers count only in an unbroken run of at least 25 from 1, so that
chapter numbers are not taken for paragraphs.

**Quotations from a collection** (live test of 1.22.3, 2026-12-29): a phrase that differed was placed in another opinion of the
same file, and the script did not say that a second place was as close. Since 1.22.4 it names the others (`nearest`, by the
number of words that differ), and un-doc gives a text file with the one opinion.

**Measured** on real texts with poppler 24.02 (twelve texts from efta-court, esa, ets,
hudoc, ilc, un-doc, stortinget and regjeringen):
- Runs of 1 to 60 words from the same text: no false alarms in about 5,000. The same runs with
  a word changed, dropped or in other capitals, or a sign added: all caught, except a dropped page number
  or running head at a page break, which is meant to pass.
- Quotations from the web text of Prop. 154 L (2016–2017), looked up in its PDF: 98–99 %
  pass, across page breaks too. Some of the rest are real differences between the two.
- Innst. 409 L (2020–2021), whose PDF text has spaces inside words ("tru ffet"): 97 %,
  after a rule for this. Before it, 43 %. The space is ignored only if the whole word stands
  elsewhere in the source, or a piece of it is no word there.
- A comparison takes 10–100 ms, also in an 800-page text.

A line left out at a page break is told in the output and in the row ("lines skipped
there: …"). Lines are skipped only there, and only when they look like a running head,
a page number or footnotes: not when they start with a small letter.
