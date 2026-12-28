# icl: probe findings (issue #83)

Built 2026-12-27 (0.1.0). First probed from the Cowork sandbox (the maintainer, 2026-12-26), then from a home connection, with the honest
User-Agent and the same results. PDF text tested with poppler 24.02.

## Decisions (maintainer, 2026-12-27)

- One skill for ten courts: ICC, ICTY, ICTR, IRMCT, SCSL, STL, ECCC, KSC, Nuremberg, Tokyo.
- **It is fine to read whole documents from legal-tools.org.** The question was the site's `robots.txt`: `Content-Signal: search=yes,
  ai-train=no, use=reference`, with no value for `ai-input` ("neither grants nor restricts"), and a list of training crawlers shut out, `ClaudeBot`
  among them. The skill is not on it: it fetches single documents at a user's request. CILRAP has not been asked.
- National courts (19,712 entries, 616 judgments, a very uneven selection) come as a second step, best as a skill of their own (`icl-national`), since
  a missing case proves nothing there. Built as `icl-national` (`docs/icl-national.md`); the interface to the database is `shared/legal-tools/legal_tools.py`.
- Left out: the Rome Statute's drafting history (9,092 papers; too niche), the UN War Crimes Commission's archive, human rights courts, the ICJ, publications.
- Linked from kildesjekk in its 1.22.0 (2026-12-28). No Zotero export.

## Sources

| Site | State |
|---|---|
| legal-tools.org | Open JSON search, PDFs at `/doc/<code>/pdf/`. `crawl-delay: 10`. Terms: non-commercial use, give the PURL, no redistribution or compilation: so nothing is kept in the repo |
| cld.irmct.org | Open. Extracts from Appeals Chamber decisions (2,580 on 2026-12-27). Its PDFs are there, at unictr.irmct.org (open too) or at ucr |
| www.icc-cpi.int | 403 to scripts and to the built-in browser |
| ucr.irmct.org | "Under Maintenance" 2026-12-26 and 27, with status 200 for every address, PDFs too; needs a login |

## The Legal Tools interface

`GET https://legal-tools.org/api/ltddocs/search?filter={JSON}&term=...`; `clddocs` instead of `ltddocs` for the ICC Case Law Database.
Filter: `from`, `limit`, `where` (exact values, a list means any of them), `match_phrase` (one value), `sort`, `include`, `highlight`.

- **Long judgments vanish.** The server cannot highlight texts of over a million characters and drops them: `total: 2`, no results. Highlights in the title
  only (`"highlight": {"fields": {"title": {}}}`) bring them back. The script also compares `total` with what came.
- **`term`:** a phrase in quotation marks works. Several words mean any of them. `AND`, `OR`, `+` and `|` do not do what they say (ICC judgments: superior 22,
  causation 19, both words 28, with `OR` 214, with `+` between 40), and `+` gives HTTP 500 in `clddocs`. The script takes them out.
- **`pdf_proccessed: false`** (their spelling) means that the text is not searchable: `866e17` (Tadić 1995) is not found by its own words, `80x1an` (the same decision) is. It cannot
  be filtered on. Share among the first 1,000 English judgments and decisions by title: SCSL 7 %, STL 11 %, ICC 17 %, ICTY 17 %, KSC 36 %, ICTR 48 %, IRMCT
  49 %, ECCC 58 %. Since 2023: ICC 26 of 41, IRMCT 86 of 126, KSC 360 of 628.
- **Names:** "Tadic" and "Tadić" are different (217 and 1,630 documents). `term=caseName_en:Tadi?` takes both, but cannot be combined with words, and a word with many `?`
  gives nothing. So a case is first turned into its case numbers through the facets. The facet for names lists ten at most.
- KSC has "Thaҫi" with a Cyrillic letter. ECCC cases are "002/19-09-2007-ECCC/TC", "002/02" and "2", and 79,301 of its entries have no number.
- `match_phrase` on `externalId.search` gives a number's whole family; `where` on `externalId` misses `-Corr`. Tribunals' entries often hold an internal number or
  "Not applicable" there.
- `fields` makes the answer smaller, but then `languages` comes empty and `caseName` is missing.
- Dates and languages can be wrong: `4c16e9` (STL, terrorism) is dated 2010 for 2011; `46c84d` is French, entered as English.

## Live test in Cowork (2026-12-27, 0.1.0)

All 13 questions were answered. Fixed in 0.2.1:

- **Paging lost documents** in relevance order (4 of 44 Nuremberg volumes came twice, 4 never): every search now ends its sort with `slug.keyword`.
- **KSC:** 2,842 documents have the case name "To be determined", among them the newest judgments; `--case` now lists those too.
- **Footnotes:** `para` gives those the paragraph refers to, by the marks of `columns.py` (`_own_notes`; the shared `_tidy` lost Lubanga's note 109, whose
  page of similar notes looked like a running foot). Every seventh paragraph of seven documents: 1,142 of 1,165 notes found, and the output says when one is not.
- **`findings`** at cld.irmct.org: quotation marks gave next to nothing ("material ability" 0 of 49) and are taken out; extracts with the words together come first.
- **Nuremberg volumes:** `--printed` works for vols. I-XXIV (second report).
- `get` gives the dates on the first page (a wrong date in the database, a corrected version) and the names of opinions bound in; page breaks are shown on
  transcript pages; the warning for scans says that whole lines can be missing (Akayesu appeal, PDF p. 137).

Not fixed: a KSC case has no name until the database enters it; `findings` misses leading cases that it only cites (Čelebići).

## Second live test (2026-12-28, 0.2.1)

26 questions; 25 answered in full. Fixed in 0.2.3:

- **`f21343` was two pages too high from p. 302 on** (68 pages, the sentences among them): pp. 300-301 are scanned twice, and the offset had been checked on four pages
  only. Now read on every page, like vols. I-XXIV.
- **Paging still lost documents:** the site's score for a document changes from one request to the next, so no sort key helps. `documents()` now asks for a
  hundred at a time and cuts the pages out of that answer, which is kept for a day. Past the hundredth hit the script warns.
- **Footnotes** are now read by `shared/legal-tools/notes.py`, also in `icl-national`: a note that goes on on the next page is followed, a number alone on the last line
  stays, and notes without marks are labelled instead of standing inside the paragraph. In 3,000 notes from six judgments, 28 were not recognised, and the
  output says so for each. Taylor's trial judgment has the most unmarked ones.
- **American trials:** rulings outside the judgment have a part of their own in `grep`. A search by headings in the nine volumes found those in Krupp and one in the Medical Case (p. 122).
  A range of printed pages names the ones that are missing (TWC IV, pp. 330-331), in every document.
- `grep` takes out quotation marks; ranges of Tokyo pages; the index of names gives entries first, and never lets a missing one pass for "no"; all extracts are fetched
  before sorting when there are at most a hundred; dates in figures; no alarm for dates that are only earlier; a warning for the old Yugoslav font code (^elebi}i);
  a pointer to `icl-national` or `untc` for questions outside the scope; a failing site is not "not found".

From `icl-national`'s session: the number on the last line, and phrases inside one argument (`words_query`). Its fixes for votes in tables and stamps in the margin stay there,
since neither has been seen in a document of these courts.

## Third live test (2026-12-28, 0.2.3)

25 questions. All 76 printed page numbers checked against images were right; of 62 notes one was cut in silence. Fixed in 0.2.4 (icl-national 0.1.4):

- **Tadic, note 167**, goes on on a page without a note of its own. The database's link at the foot of every page took the mark for a continued note: it is now
  removed before the page is read, and the last block of such a page is taken for the note when the text above it goes on on the next page. In six judgments (4,300
  pages) that is this one place.
- **Notes from 10,000 on** (Taylor) are linked: `columns.py` looks for four digits, and `notes.py` raises that for these two skills. All labels "probably footnotes" in Taylor went away.
- **Index of names:** a running head stood as an entry (Quisling, Cappelen). A name now needs a comma or a bracket after it, and the entry says whether it has "Testimony of witness".
- **Dates** with one digit ("4/12/2026"), and the Kosovo court's own labels.
- **What several words mean:** with a phrase among them the list is shorter ("command responsibility" 216, Afghanistan 8, both 6), without one it is longer.
- **`grep` in the Nuremberg judgment** says whom the passage is about, from a table of the parts on each defendant. In other scans the heading is called the last that could be read.
- Common names of cases, a wrong page count in the database, Tokyo's braces in the warning for letters, hits in notes labelled as such, English and French columns that are mixed.

## Fourth live test (2026-12-28, 0.2.4)

11 questions. Fixed in 0.2.5 (icl-national 0.1.5):

- **A false "no" to "did X testify?"**, made by 0.2.4: a name that runs over two lines ended its own entry. The script no longer says no at all. The entries are fitted
  to the alphabet all at once, and all 114 places with "Testimony of witness" in the index now stand in an entry of their own (Streicher's has two).
  A defendant gets a verdict of their own, and ö, ä, ü are looked for as oe, ae, ue, as the index has them.
- **The page's number in a note** that goes on on the next page ("at para 141 [next page:] 50"): the printed number is now known when the foot is cut.
- **Notes without marks** in several blocks (Adam v. The Queen) are labelled, and a paragraph above them says that the page has some.
- Every page with a hit in the Nuremberg judgment is shown; the Kosovo court's label when the time stands between; `|` in `icl-national` is explained.

From kildesjekk's live test (2026-12-28), fixed in 0.2.6 (icl-national 0.1.7): the last page of the Bemba trial judgment (`edb0cf`), with the verdict, has two texts on top of
each other, so words come twice. `notes.twice` names such pages (`TEXT TWICE`); it marks that one and no other among 23,406 pages in 31 documents. The text is not repaired.

Lesson: a script that reads a scan must never print a verdict that something is not there.

## Documents

- 14 documents were read with `shared/un-documents/columns.py`. Of the 11 with numbered paragraphs, every number was found in nine (Lubanga 1-1364 with both opinions apart,
  KSC-CA-2024-03 1-938, ECCC F28 1-717), 293 of 301 in the STL's decision on terrorism (a scan), and about half in a badly scanned part of Taylor. It tells opinions apart better than `-layout`.
- **Split words are not repaired** (`_mended` in `columns.py`, `docs/un-doc.md`). In `41e5x6xp` (KSC-CA-2024-03) real spaces go down to 0.07 of the type size, often
  in a line with wide ones, and the repair joined 13,664 words. The other eleven documents tried gained nothing from it.
- **Taylor** has 6,994 paragraphs: `pdf_text.py` stopped at 4,000 until then. `8075e7` is whole; 51 "parts" of the revised judgment are bad scans with broken words.
- **Nuremberg** `f21343`: printed page = PDF page + 170, checked on images of pages 1, 53, 120 and 199. The OCR lacks the numbers.
- **The other Nuremberg volumes** (0.2.1, second report of the live test): all 42 lack page numbers in their text. In vols. I-XXIV the number was read on every page: cropped
  from the image below the text and given to Windows' OCR with the word "page" in front, which it needs. A number counted when it agreed with its neighbours, and 91 % of
  all pages did. Every change of offset was looked at. Sampling would have missed that p. 76 of vol. II stands after p. 79, that vol. XVII lacks
  p. 659, and that vols. I and III have two pages twice. Vols. XXV-XLII (documents) are not done, and the script says so.
- **The twelve American trials** (`nmt`, 0.2.0, maintainer's decision 2026-12-27: here, not in `icl-national`). Three organisation names hold 54 documents, all
  15 volumes of the Green Series among them; other files on the same trials are entered under other names or none, and High Command has no judgment
  there but reports of it. So the way in is `TRIALS` in `icl.py`: the volume and pages of each judgment with its separate opinions, found by the headings in the volume's
  text (the next one is the confirmation of sentences) and the printed numbers. `grep` searches the judgment apart from the rest, which is mostly the parties' papers. Printed numbers are in the text of seven volumes; `595f3c` (II) and `a7608a` (III) lack them, so `PAGES_FROM` has offsets read from
  page images. In vol. II the offset goes from 5 to 9 at four pages of photographs.
- **Tokyo** `8bef6f`: retyped, with the transcript's pages in braces, {48,413} to {49,858}.
