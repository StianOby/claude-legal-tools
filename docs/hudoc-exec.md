# hudoc-exec: probe findings (issue #88)

Built 2026-12-24 (0.1.0). All probes ran from a home connection with the honest
User-Agent; none was challenged. The Cowork cloud sandbox was not challenged
either (maintainer's Desktop test, 2026-12-24), so there is no browser fallback. The word
counts below come from Xpdf 4.06; the skill itself was tested with poppler 24.02.

The query form comes from [echr-py](https://github.com/niccoloridi/echr-py)
(MIT; `docs/execution-acquisition.md`), credited in the README.

## Endpoints (`https://hudoc.exec.coe.int`)

- Search: `/app/query/results` with `query`, `select`, `sort`, `start`,
  `length`, `rankingModelId=44444444-b0a6-44c9-bb6b-5886b928f985`. Base query:
  `((contentsitename:EXEC) OR (contentsitename:ECHR AND
  (execdocumenttype:EXECUTION OR execdocumenttype:MERITS)))`.
- Code lists: `/app/odata/resources?endpoint=Taxonomy`, as in `hudoc.py`
  (`select` and `order` are needed, otherwise 404), with
  `Site[_global,_globaleng,exec,execmain,execeng]`. Useful lists: Document
  Type, Supervision, Status, ShortStatusExecution, APStatus, Type, Class
  Indicator, ThemeDomain, ViolationCodes, CMMeetingNumber (with dates).
- Text: `/app/conversion/docx/html/body?library=EXEC&id=<execcontentstoreid>`;
  PDF: `/app/conversion/pdf/?library=EXEC&id=…`. The id is
  `execcontentstoreid`, not `execidentifier`; for a case record it includes
  `.docx`.

## Size (rows; English and French are separate rows)

| Collection | All | ENG | FRE |
|---|---|---|---|
| `CEC` case records | 70,394 | 35,197 | 35,197 |
| `acp` action plans | 4,169 | 3,516 | 654 |
| `acr` action reports | 7,160 | 5,666 | 1,496 |
| `obs` communications | 7,225 | 6,414 | 849 |
| `CMDEC` decisions | 3,778 | 2,208 | 2,206 |
| `CMNOT` notes | 3,539 | 1,769 | 1,770 |
| `HEXEC` memoranda | 290 | 147 | 142 |
| `CMINF` information documents | 237 | 122 | 116 |
| `res` resolutions | 21,964 | 11,093 | 10,871 |

`obs` divides into `apo`, `gvo`, `ngo`, `nhri`, `igo`, `eo`, `nto` (UNHCR),
`oorg`, `oo`. English case records: 6,780 pending (`execisclosed="False"`).

## Which text to use

Decided by `execcontentstoretype`:

- **DOCX** (`CEC`, `CMDEC`, `CMNOT`, `HEXEC`, `CMINF`): the HTML is clean and
  close to the PDF's word count.
- **PDF** (action plans, reports, communications; 3 exceptions in 2,000+ rows):
  use the PDF's text. The converted HTML holds embedded data that looks like
  words (10,036 "words" against 2,776 in the PDF), can run to 10 MB, and is
  missing (204) for some of the newest documents.
- **Scans:** rare as whole documents, but there are partial ones: a six-page
  NGO communication (0912594880258d01) has text on pages 1-2 only. Report
  empty pages by number.
- **Resolutions** have no text here (204); `hudoc` fetches them by itemid.

## Traps

- **Documents hang on the leading case.** *R.O. v. Norway* (49452/18) finds
  only its case record and a resolution; the group's action plans, decisions
  and notes are under *Strand Lobben* (37283/13). Follow
  `execprecedentcases` / `execmastergroupid`, and say so in the answer.
- **A closed group can have an open case.** *Strand Lobben* is closed, but
  *L.L. and P.L.* (31423/22), in the same group, is pending with its own action
  report of 2026-12-11. A leading case's status is not the group's.
- **Use `=`, not `:`,** for codes and numbers: `execappno:"1/10"` gives 729
  rows, `execappno="1/10"` 5. The same as in `hudoc`.
- **Themes are the exception.** `execthemedomain` is the only list stored with
  `"; "` between the values, and the site treats it as one string: `="39"`
  misses "39; 76", and `:"5"` finds "45". So `--theme` asks with `:` and
  compares the codes itself (`by_theme`). `exectype`, `execclassindicator` and
  `execappno` use `";"`, and `=` works on them.
- **Friendly settlements have two codes,** `FS` and `FSU` (with undertakings).
- **`execpublisheddate` is not the document's date.** Decisions and Notes bear
  the date of the meeting's last day (88 of 90 sampled; two Notes were a day later), while the database can
  be a day or more earlier. Of some 9,000 plans, reports and communications, 277 were
  published more than 30 days after the date in their title (median 3-7 days).
  `own_date` reads the title. Sorting and `--since` in `docs` still use the database's.
- **A closed case may have no resolution.** *A.L. and Others v. Norway*
  (45889/18) is closed, its record refers to a final resolution, and none is
  listed (2026-12-24); 4 of 47 closed Norwegian cases are like that. `case` says so.
- **`execcmmeetingnumber`** on a case record lists the meetings the case was on the
  agenda of; the newest is the best clue when a resolution is missing (*A.L.*: 1575,
  18 November 2026).
- **Old cases can lack a case record** (*E. v. Norway*, 11701/85: a violation, and
  resolution DH (91) 16, but no `CEC` row). `case` then looks for a resolution.
- **A single letter matches inside words** (`exectitle:"E"`), so names made of
  initials are compared here, party by party (`same_words`).
- **In Notes, bold headings tell whose part it is** ("Status of execution",
  "Analysis by the Secretariat", also "of the"), italic ones the subject.
  `grep` shows both; footnotes come last and are marked as such.
- **Two languages:** pair rows on `execidentifier` without its final `E`/`F`
  (`-ENG`/`-FRE` for memoranda; strip trailing spaces). Case records have
  consecutive numbers instead (004-54045/004-54046): pair on `execappno`.
  Default to English, and fall back to French for documents that exist only
  in French; do not just filter on English.
- **The firewall refuses a query that contains `Exec(`** (403, twice out of two;
  the same query as `Exec 2022 15` passes). So `H/Exec(2022)15` is found by
  listing the memoranda, and brackets are dropped from search words.
- **References come in several forms.** The identifier of a decision can be
  `CM/Del/Dec(2025)1537/H46-24E` or `CMDelDec(2026)1577_H46-10E`; the stable form
  is in `execdocumentreference`. Resolution numbers end in `;` and can carry
  "(Interim Resolution)" before or after the number.
- **Metadata on documents ages.** A memorandum in *Strand Lobben* still says
  `ENHA`, not closed. Take the status from the case record only.
- **A repetitive case's record can be a stub** that only points to the leading
  case.
- Who wrote it matters: action plans and `gvo` are the State's view, `apo` and
  `ngo` the submitter's; only `CMDEC` and `res` are the Committee's
  decisions. `CMNOT` and `HEXEC` are Secretariat texts.

## Decisions

- **A skill of its own** (maintainer, 2026-12-24): `hudoc`'s description has no room.
- **Live only,** no snapshot. Communications name applicants and children, so
  nothing is checked in, and the test fixtures are invented.
- **`coe_html.py`** is `hudoc.py`'s HTML converter plus table rows. `hudoc` keeps
  its own, since its browser helper must give the same text. The other HUDOC
  databases use the same Word converter, so `coe-monitoring` shares this one
  (canonical copy: `shared/coe-html/`).
- **Paragraph numbers** are offered for decisions, for memoranda and information
  documents with five or more, and for PDFs where the numbers are dense enough
  and cover enough of the text (`dense`). Case records and Notes quote numbered
  decisions, so their numbers are never offered. Checked on 36 PDFs, six of each
  type.
- **Language:** English, plus the French rows of what others send in, which mostly
  exists in one language. A pair is shown once.
- **kildesjekk only mentions the skill** in its ECtHR step (maintainer, 2026-12-24):
  these documents are rarely cited, so there is no step or table row for them.
- Not built: Zotero items.
