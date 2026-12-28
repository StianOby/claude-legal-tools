# icl-national: probe findings (issue #83, second step)

Built 2026-12-28 (0.1.0) on the ICC Legal Tools Database, like `icl`. The interface and its traps are in `docs/icl.md`; here is what differs for
national courts. Measured from a home connection, PDF text with poppler 24.02.

## Decisions (maintainer, 2026-12-27)

- A skill of its own, since a missing case proves nothing here.
- **Post-war military trials: in** (British, Australian, Belgian, Chinese, and American ones other than the twelve at Nuremberg, which are in `icl`).
- **Bosnia, Kosovo, Bangladesh, East Timor, Iraq, the Special Criminal Court (CAR) and the Habré case: here,** marked as internationalised where they are.
  The Kosovo Specialist Chambers, the ECCC, the SCSL and the STL are in `icl`.
- **Unrelated national cases: neither left out nor marked.** No field tells them apart. The output and SKILL.md say that the subject must be checked.
- **Norwegian cases: in,** with a pointer to `lovdata-pro` whenever Norway is searched.
- Nothing from the database is kept in the repo; the tests use invented entries. No link from kildesjekk, no Zotero export.

## Finding national cases

- **`courtType` is not enough.** `ordinary_jurisdiction` and `military_jurisdiction` give 6,350 entries, but the field is empty for Barbie (`41b0a0`), Touvier (`5dd6bd`),
  Scilingo (`d042b3`), one Munyaneza appeal (`0e54db`) and 97 judgments of the Supreme Court of the Federation of Bosnia and Herzegovina. The collection "National Criminal Jurisdictions" lacks
  every judgment of the Court of Bosnia and Herzegovina.
- **`organisation` works.** All judicial documents have 292 values there; a list of 240 in one query was accepted. `live_values()` reads them at every search (kept a day), and
  `countries_of()` sorts them by rules, not by a fixed list: a new court with a country's name in it is found, any other is named in a `[WARNING]`.
- `or`, `nin`, `neq` and "is null" give HTTP 400. So the **684 entries without an organisation** (Demjanjuk, Calley, much of Spain; ECtHR cases too) are picked out of
  the answers to a second query in the collection for national courts.
- **Papers before international courts** stand under countries too (Belgium's memorial in *Belgium v. Senegal*). They are left out by source, case number and collection, and the output says how many.
- **The twelve American trials** are entered under at least five organisations, some as plain "United States of America" (`7d2135`), so they are left out by name and date as well.
- **Names:** the title search takes a phrase and tells accents apart (`Habré` 8, `Habre` 1). `1 StE 9/19,` with a comma after it is not found in titles, but is by the general search in quotation
  marks; `accusedDefendant` and `abstract` cannot be searched. Hence the five or so requests of `--case`.
- `match_phrase` on `source` finds a court whose name is written in two ways ("Koblenz Higher Regional Court", "Higher Regional Court Koblenz").
- `phaseOfCases` (trial, appeal) can be included, and is often empty.
- **`isOriginalLanguage` is unreliable:** false for the French Barbie and Touvier judgments, true for English ones from Sarajevo. So a document is called a translation when its
  language is not one of the country's; the field decides only where that cannot.

## Live test in Cowork (2026-12-28, 0.1.0)

All nine questions were answered, and `icl` took over for Krupp. Fixed in 0.1.1:

- **An appeal shown as a trial** (`6quk89x0`, The Hague 2024, entered as "Trial"): the court's name now overrules that field.
- **Votes apart from their judges** (`188d4b`, paras. 149-163): `columns.py` took the table for two columns of text. Now there are no columns where the left side has only labels
  (`_true_columns`). Tables of damages (`48c424`) and tables of contents (`5xohjyhg`) also come out in rows. Of 34 documents, 11 changed, all but `9d2707` on a few pages.
- **A stamp up the margin** ("2014 QCCA 906 (CanLII)", `9d2707`) became a footnote 906: such words now come last on the page, as `[in the margin: ...]`.
- **"side / 315."** at the foot of a page was taken for the page's number (`_ends_sentence`). `icl.py` has the same `_own_notes` without this.
- Dates in the title that differ from the database's are shown in the lists; `get` quotes what the document says about its translation; entries without a PDF
  are remembered for a day; a server error is no longer mistaken for one; shorter notes; hits without a country are left out when nothing in them points to the one asked for.
- "PAGES WITHOUT TEXT: 7 of 7" was read as all seven, and meant page 7: reworded.

## Documents

30 documents were fetched in the first round: 22 had text, 6 were scans without any (4 of them marked as searchable on the site), 2 had no PDF. Of 8 from the post-war military courts, one had text.

- **`pdf_proccessed: false` does not mean unreadable:** Munyaneza, Eichmann's appeal, Koblenz and others have good text.
- **Paragraph numbers in the margin** (German and Norwegian judgments): `_PARA` is widened for this skill. Found before and after: Federal Court of Justice `p6dy4qb8` 35 and 67 of 67, Repak
  `7ef8a0` 143 and 164 of 164, Frankfurt `8c79bc` 596 and 786 of 817. `columns.py` puts the first number of a page in the running head there. A number alone on its line counts only
  when it is neither first nor last on its page: else Koblenz (`5xohjyhg`, no numbers) got its page numbers as paragraphs. The other 24 documents were the same before and after.
- Whole without that: Munyaneza `1f99ef` 1-2093, Mugesera `f2cf94` 1-180, Bosnia `we2h4x` 1-539, Bangladesh `9736a4` 1-436, Oslo `74aff8` 1-295.
- **None:** the Koblenz translation, the Dutch and Belgian judgments tried and the Colombian one. In the Dutch ones numbered lists of victims look like paragraphs: hence `FEW NUMBERS`.
- **Split words are not repaired,** as in `icl`: `_mended` changed almost only dotted lines in tables of contents, and joined 759 words in the Arabic text.
- **Arabic:** `-bbox-layout` gives the words from left to right, so such documents are read with `-layout`; `grep` allows for the Persian letters that the font gives.
- **Machine-read text** has spaces inside words (`cc8524`: "popu latio n", 3 hits of 6), so `grep` looks a second time without regard to spaces. The test for `BROKEN WORDS` is
  only for scans, since one-letter words are ordinary in Bosnian.
- `_own_notes` (footnotes) is a copy of the one in `icl.py`. If a third skill needs it, move it to `shared/`.
