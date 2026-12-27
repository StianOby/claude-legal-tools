# icl: probe findings (issue #83)

Built 2026-12-27 (0.1.0). First probed from the Cowork sandbox (the maintainer, 2026-12-26), then from a home connection, with the honest
User-Agent and the same results. PDF text tested with poppler 24.02.

## Decisions (maintainer, 2026-12-27)

- One skill for ten courts: ICC, ICTY, ICTR, IRMCT, SCSL, STL, ECCC, KSC, Nuremberg, Tokyo.
- **It is fine to read whole documents from legal-tools.org.** The question was the site's `robots.txt`: `Content-Signal: search=yes,
  ai-train=no, use=reference`, with no value for `ai-input` ("neither grants nor restricts"), and a list of training crawlers shut out, `ClaudeBot`
  among them. The skill is not on it: it fetches single documents at a user's request. CILRAP has not been asked.
- National courts (19,712 entries, 616 judgments, a very uneven selection) come as a second step, best as a skill of their own (`icl-national`), since
  a missing case proves nothing there. `scripts/legal_tools.py` is kept free of court names so that it can move to `shared/`.
- Left out: the Rome Statute's drafting history (9,092 papers; too niche), the UN War Crimes Commission's archive, human rights courts, the ICJ, publications.
- Not linked from kildesjekk, and no Zotero export.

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

## Documents

- 14 documents were read with `shared/un-documents/columns.py`. Of the 11 with numbered paragraphs, every number was found in nine (Lubanga 1-1364 with both opinions apart,
  KSC-CA-2024-03 1-938, ECCC F28 1-717), 293 of 301 in the STL's decision on terrorism (a scan), and about half in a badly scanned part of Taylor. It tells opinions apart better than `-layout`.
- **Split words are not repaired** (`_mended` in `columns.py`, `docs/un-doc.md`). In `41e5x6xp` (KSC-CA-2024-03) real spaces go down to 0.07 of the type size, often
  in a line with wide ones, and the repair joined 13,664 words. The other eleven documents tried gained nothing from it.
- **Taylor** has 6,994 paragraphs: `pdf_text.py` stopped at 4,000 until then. `8075e7` is whole; 51 "parts" of the revised judgment are bad scans with broken words.
- **Nuremberg** `f21343`: printed page = PDF page + 170, checked on images of pages 1, 53, 120 and 199. The OCR lacks the numbers.
- **The twelve American trials** (`nmt`, 0.2.0, maintainer's decision 2026-12-27: here, not in `icl-national`). Three organisation names hold 54 documents, all
  15 volumes of the Green Series among them; other files on the same trials are entered under other names or none, and High Command has no judgment
  there but reports of it. So the way in is `TRIALS` in `icl.py`: the volume and pages of each judgment with its separate opinions, found by the headings in the volume's
  text (the next one is the confirmation of sentences) and the printed numbers. `grep` searches the judgment apart from the rest, which is mostly the parties' papers. Printed numbers are in the text of seven volumes; `595f3c` (II) and `a7608a` (III) lack them, so `PAGES_FROM` has offsets read from
  page images. In vol. II the offset goes from 5 to 9 at four pages of photographs.
- **Tokyo** `8bef6f`: retyped, with the transcript's pages in braces, {48,413} to {49,858}.
