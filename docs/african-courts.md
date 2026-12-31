# african-courts: how the skill is built

Issue #86, after iacthr. Probed and built 2026-12-30 (0.1.0, PR #162); live test the same day; fixes, and less load on the servers, in 0.1.1; the East
African Court of Justice in 0.2.0; live test of that, better searches and the COMESA Court in 0.2.1; live test
of that 2026-12-31, State and spelling for COMESA in 0.2.2, small fixes from kildesjekk's live test in 0.2.3. Linked from kildesjekk since 1.25.0 (step 11g); no
Zotero route.

## Decisions (maintainer, 2026-12-30)

- Live search in the African Court's own data and in IHRDA's Case Law Analyser; no local
  copy of the texts. IHRDA is only for finding the African Court's decisions, which are read from the
  Court's own PDFs.
- The skill is called `african-courts` and covers the ECOWAS Court too, there with IHRDA as the source
  of the texts as well.

A complete local copy of the African Court's judgments and rulings was measured, in case it is
wanted later: 298 English PDFs, 650 MB, some 15 MB as text, about 25 minutes.

## Sources

Tested with the honest User-Agent from a home connection, and in the Cowork cloud sandbox
(live test 2026-12-30): both databases answer there.

| Site | State |
|---|---|
| ajudata.african-court.org | Open. No robots.txt (404), no terms found |
| caselaw.ihrda.org | Open (Uwazi). robots.txt closes only filtered library pages; no licence or terms found on the front, About or Help pages. IHRDA is the Institute for Human Rights and Development in Africa, Banjul |
| www.eacj.org | Open, no robots.txt (404). Its Terms of Use are a link to eac.int/terms, which did not answer on 2026-12-30, so they are **not read**. Answers in the Cowork cloud sandbox (live test 2026-12-30) |
| comesacourt.org | Open (robots.txt closes only /wp-admin/). Answers in the cloud sandbox (live test 2026-12-31) |
| courtecowas.org | **Not used:** robots.txt disallows ClaudeBot, anthropic-ai and Claude-Web. Its judgments are mostly scans |
| africanlii.org | **Not used:** the same robots.txt; pages are challenged too |

## The African Court's database

- `apidata/decisions?start=0&length=150` (150 at most): decisions with cases, files in each
  language, separate opinions, corrigenda. 497 on 2026-12-30. No advisory opinions.
- `apidata/all?start=0` (50 at a time, `length` is ignored): cases with articles and a finding for
  each, subjects, status. `full_search=` searches these data, not the texts; it finds a case number.
- Advisory proceedings are only in the pages `advisory-finalised` and `advisory-pending` (15 and 5), with
  the files on `details-advisory/<number>`. An advisory proceeding and a case can have the same number.
- The site says that its treaties and subjects are a "provisional classification under review", so
  the script says so with every use. Articles are given for 253 of 262 finalised cases, subjects for 170.
- The records have fields for applicants' addresses. The script does not read them.
- Wrong names occur: 014/2026 is listed as FIDH v. Mali, and its file is *Lourenco v. Malawi*. Hence
  CHECK THE DOCUMENT, which compares the State and the number with the first pages. The list also has the
  file's own name, and `case` and `search` compare its State with the list's (6 of 497 differ), so that nothing need be fetched.
- Wrong tags occur as well (live test): *Noriega* (013/2018) is tagged "no violation" of Article 7, while its operative part
  finds two. So a search by finding says how many more have the article with another finding.

### The load on the servers (measured 2026-12-30)

- A session fetches the lists once and keeps them a day: 6 requests to the African Court, 8 more for a
  search by article, finding or subject; 2 or 3 to IHRDA. The Court's server takes 2-3 seconds for a page of
  150 decisions, and ignores `full_search` there, so one case cannot be asked for alone.
- Since 0.1.1 the answers come compressed: 1.1 MB becomes 0.14 (a page of decisions), 2.0 becomes 0.4 (the ECOWAS list).
  A search in one court fetches that court's list only.
- The lists name applicants, so they are not kept in the repo.

## The African Court's PDFs

28 sampled. From about 2020 they have real text and every paragraph number; the older ones are machine-read
scans, where up to a fifth of the numbers are lost.

- **"***"** parts the parties' submissions from the Court's reasoning in most judgments from 2018 on. A
  stretch is named only if a heading stands before it, and the Court's ends at a paragraph that opens as a
  submission ("The Applicant submits"). Of the paragraphs that show by their opening whose words they are,
  7 of 591 looked to be on the wrong side, and some of those were right.
- The closing formula says which language is authoritative; it was found in all 28.
- The operative part is the last numbered paragraph, with roman numerals.

## IHRDA

- `api/search?types=["<id>"]&searchTerm=...&limit=300&from=0`. The language goes by the header
  `Accept-Language`, which chooses the index as well.
- **Words are joined with OR**, so the script puts AND between them. The English index reduces words to their stem.
- **Common words spoil it:** "mandatory AND death AND penalty" gave 35, with "of" 5; "peine AND de AND mort AND obligatoire" none, without "de" 28. The
  script leaves out common English, French and Portuguese words and says so. In phrases they do no harm.
- Records are matched to the Court's decisions by case number and date (5 days' leeway), else the only judgment
  or ruling in the case. Numbers are written in many ways ("13/11", "007 12").
- **Press summaries:** 11 records, the judgments of 2026 against Tanzania, hold only the Court's "JUDGMENT SUMMARY" of 5-9 pages, and are called
  judgments. The script finds them by those words on the first pages, and counts them as not searched.
- **Insertions:** *Koraou* (id mu1dun...) has the text of each cited article set in after a "×", 23 times. Where such a text ends cannot be told with
  certainty, so it is not removed, only announced.
- **Coverage of the African Court** is counted live after each search in English. On 2026-12-30: 169 of 313.
- **ECOWAS:** 394 records. Text could be searched in 222 (counted with "court", "cour" and "tribunal"): all or most of
  2010-2020, 4 of 27 for 2021, 16 of 21 for 2022, 1 of 120 since. These figures stand in the script, dated, as
  counting them takes too many requests.
- For a scan IHRDA gives the language "other"; the script then goes by the file's name.

## The East African Court of Justice (`eacj.py`, 0.2.0)

- The Case Search page (`?page_id=4821`) runs on FacetWP, whose filters work in the address: `&fwp_textsearch=`,
  `fwp_countrydropdown=uganda`, `fwp_courttype=appellate-court`, `fwp_yeardropdown=`, with `fwp_per_page=100&fwp_paged=2`. 947 cases on
  2026-12-30, 413 of them with a date of delivery; most others are pending. The skill asks with the filters, and fetches the
  whole list (10 requests) only for a number or an id from another session.
- **`fwp_textsearch`** sees the title and the summary, not the keywords, the verdict or the PDFs. All words are required, in any order, and quotation marks give nothing.
- **It keeps its 200 best hits,** drafts included, and applies the other filters afterwards: "attorney" stands in 780 titles and gives 200 hits. So
  "rule of law" with Uganda lacked *Katabazi*. From 100 hits on, the script takes the search as cut off, searches the titles itself (the filters
  without words are not cut off) and says so.
- **Keywords** have pages of their own, `?keywords=rule-of-law&paged=2`, five cases on each. The script asks for the one that is named as the words searched.
- **`fwp_caseno` is of no use:** it does not find Reference No. 1 of 2007 (*Katabazi*). 621 of 947 cases have their number in the title or in the
  page's address, but only 87 of the 413 decided ones. So a number is looked for there; then a pending entry's
  parties lead to the judgment; then up to 12 decided cases from the same three years are opened. What was not opened is said.
- The ids are the first 8 characters of a hash of the page's address, as the site shows no short one.
- A case's page has the number, a summary, treaty articles, keywords, the "verdict" in words, and the PDF, for first instance and
  appeal. Of 38 pages sampled, 23 had a summary. Pending cases can be free text.
- **Text:** 6 of 6 judgments sampled from 2007-2013 have it; none of 25 from 2015-2026.

## The COMESA Court (`comesa.py`, 0.2.1)

One table on one page, with name, number, year and PDF: 39 decisions, 2000-2025. Of 7 sampled, only the newest had text. Built at the maintainer's
wish as names, numbers and reading only.

- **`--state` (0.2.2)** looks for the State in the case name, on either side, as the table has no column for it. So Malawi gives Malawi Mobile Limited too.
- **Spelling:** the table has both Agiliss and Agillis (one party), Martin and Marting Ogang. Names that differ by a letter or two are shown and marked SPELT
  OTHERWISE (`difflib`, 0.85, words of five letters or more; "Gambia" does not give "Zambia").
- The order against Zambia (Ref. No. 1 of 2010) stands there twice, with two addresses of the same file: shown once, so 38 decisions.

## Not built

- The African Commission (366 records in IHRDA), the SADC Tribunal.
- Text recognition by the script: Claude is given the `tesseract` command, and reads the page images.
