---
name: stortinget
description: >
  Use when the user needs Storting documents, cases, decisions, debates or
  questions from stortinget.no (1993-94 onwards): innstillinger (Innst. 106 L
  (2024–2025), Innst. S./O. nr., Budsjett-innst.), Stortingstidende/referater (a
  meeting date, S.tid. s. 3696), Lovvedtak, Besl. O., Dok. 8, Dok. 12,
  Dokumentserien (Dokument 3 Riksrevisjonen, Dokument 4 Sivilombudet …),
  innberetninger, stortingsvedtak (anmodningsvedtak), a case's saksgang, written
  questions (Dokument nr. 15:2815, skriftlig spørsmål), interpellasjoner, Zotero items.
  Triggers: "hva sa komiteen i Innst. …", "finn debatten om …", "hva svarte
  statsråden på …", "vedtak nr. 18 (2024-2025)", a printed-page pinpoint, a
  stortinget.no link. Authentic text; printed pages from the PDFs; no login. Do NOT use first for: "forarbeidene til lov X" (lovdata-pro lists them,
  then hands the Storting documents back here); propositions, Meld. St., NOU
  (regjeringen); pre-1996 bills (lovdata-pro); statutes
  (lovdata-api); pre-1993 scans (stortinget-historisk).
---

# Stortinget — documents, cases, decisions, debates and questions

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it.

The Storting publishes its own documents on stortinget.no and their metadata
through its open data service (data.stortinget.no, NLOD licence: name
"Stortinget" as the source). This skill reads both, live, from the cloud
sandbox (`Bash`): no login, no browser, no copy.

One CLI: `scripts/stortinget.py` (`python3`, ≥ 3.10). Standard library, plus
`pypdf` for PDFs; when pypdf is missing the script installs it itself from
the pinned lock (`scripts/requirements.txt`).

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/stortinget}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/stortinget/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

## What it covers

| Material | Cited as | Text from |
|---|---|---|
| Innstillinger | Innst. 106 L (2024–2025); Innst. S./O. nr. 200 (1995–96); Budsjett-innst. S. nr. 6 (2001–2002) | 1993–94 on (1993–98: web text only, no PDF) |
| Representantforslag | Dok. 8:5 S (2024–2025), Representantforslag 5 S, Dokument nr. 8:10 (1998–99) | 1998–99 on |
| Grunnlovsforslag | Dokument 12:2 (2003–2004), Grunnlovsforslag 31 | 1999–2000 on |
| Dokumentserien | Dokument 3:5 (2010–2011), Dokument nr. 4 (2001–2002), Dokument 4:1 | 1998–99 on (a few earlier); mostly PDF only. `get "Dokument 3 (2024-2025)"` lists the parts |
| Lovvedtak / Besl. O. | Lovvedtak 5 (2024–2025); Besl. O. nr. 51 (2006–2007) | 1998–99 on |
| Innberetninger | Innberetning 3 (2024–2025) | 2009–10 on |
| Debates (referater) | a meeting date; S.tid. (2024–2025) s. 3696 | 1993–94 on (partial), fully from 1998–99 |
| Stortingsvedtak | Vedtak nr. 18 (2024–2025), anmodningsvedtak | 1998–99 on |
| Cases (saker) | sak id, or any document in the case | case data from 1986–87 |
| Written questions and answers | Dokument nr. 15:2815 (2025–2026); skriftlig spørsmål nr. 5 (2024–2025) | 1996–97 on (2004–05 nos. 994–1238: PDF link only) |
| Interpellations, question time | Interpellasjon nr. 23 (2024–2025); a question page link | question text; the answer is in the meeting's referat |

**Not covered — say so and stop:**

- **Prop., Ot.prp., St.prp., Meld. St., St.meld., NOU** are the government's,
  published on regjeringen.no. `get` on one says so and gives its
  regjeringen.no link; `sak "Prop. 95 L (2023-2024)"` finds the Storting case
  it went to (Innstilling, debates, decision). The budget (Prop. 1 S, St.prp.
  nr. 1) is one document per ministry and goes to many cases: `sak` lists
  them, and the link is regjeringen.no's search for the ministries' documents. Never fetch regjeringen.no
  from this skill (it blocks Anthropic's cloud). **For the text, use the
  regjeringen skill** (if installed: sections, chapters, printed pages from
  the PDF; first stop since the 2026-12-01 comparison). **lovdata-pro** for a
  law's list of preparatory works, bills before 1995–96, and printed pages
  of a document regjeringen.no has no PDF for (about 1996–2000). Without
  the regjeringen skill: lovdata-pro, or give the user the link.
- **"Forarbeidene til lov X"** (a law's preparatory works): start with
  **lovdata-pro**, which has Lovdata's list of them and the law's LOV id
  and in-force date (the NOU and Prop. text: regjeringen skill if
  installed, else lovdata-pro); it hands the Storting
  documents (Innst., Lovvedtak, debates) back to this skill for their
  text and printed pages. Without lovdata-pro (not installed, no login):
  `sak "Prop. … L (…)"` gives the Storting's part, and say that the law's
  LOV id and in-force date are not checked in Lovdata.
- **Before 1993–94** the Storting's documents are scans in the historical
  archive (Stortingsforhandlinger, 1814–2005): use **stortinget-historisk**
  (registers, cases, page images and PDFs). It also has 1993–2005 as scans,
  including the government's documents of those years, when the printed
  page image is wanted.

## Commands

```bash
S={SKILL_DIR}/scripts/stortinget.py
python3 $S resolve "Innst. 106 L (2024-2025)"           # id and URL (offline)
python3 $S get "Innst. 106 L (2024-2025)" --out /mnt/user-data/outputs
python3 $S get "Innst. 106 L (2024-2025)" --page 4      # printed page 4 (or 4-6)
python3 $S get "Innst. 503 S (2020-2021)" --page '2*'   # page 2* of an appended hearing
python3 $S pdf "Dokument nr. 4 (2001-2002)"             # the PDF link(s)
python3 $S sak "Innst. 106 L (2024-2025)"               # the case: saksgang, documents, committee
python3 $S sak 97340                                    # by sak id
python3 $S sak "Prop. 95 L (2023-2024)"                 # the case a government document went to
python3 $S get "Dokument nr. 15:2815 (2025-2026)"       # a written question and the minister's answer
python3 $S get "Interpellasjon nr. 23 (2024-2025)"      # question text + where the debate is
python3 $S sporsmal "korttidsutleie"                    # search written questions as stortinget.no does
python3 $S sporsmal "korttidsutleie" --sort newest      # the same, newest first
python3 $S debate 2025-05-15 --out /mnt/user-data/outputs           # a Storting meeting
python3 $S debate 2002-02-19 --chamber odelstinget --out /mnt/user-data/outputs
python3 $S debate 2005-12-12 --agenda                   # older meeting: the items with titles only
python3 $S debate s051212 --item 3                      # older meeting: item 3 (and 3k)
python3 $S stid --session 2024-2025 --page 3696         # Stortingstidende page → meeting + page text
python3 $S vedtak --session 2024-2025 --number 18
python3 $S vedtak --session 2024-2025 --grep "korttidsutleie" --type ANMOD
python3 $S list innstilling --session 2024-2025 --grep "^inns-202425-10"
python3 $S zotero "Innst. 521 L (2024-2025)" --out "$(mktemp -d)"   # a Zotero item + PDF: zotero-ready.md
```

REF can be a citation in any of the forms above (en dash or hyphen, `nr.`
or not), a Stortinget id (`inns-202425-106l`, `dok4-200102`, `s051212`) or a
stortinget.no URL.

### Reading the text

- `get` and `debate` print a short header (title, id, url, sak, pdf) and
  then the text. **Text over 40,000 characters goes to a file** in `--out`
  (use `/mnt/user-data/outputs`), and the answer prints only the headings.
  Shorter text is printed whole, and with `--out` also written to the
  file: read the file rather than fetching again.
  Read the parts you need with `grep -n` and `sed -n`; do not print the file
  whole. A whole Storting meeting is often 400,000+ characters.
- The text is what the stortinget.no reading view shows, written out by
  these rules, which are part of the text: keep them in quotations.
  - `#`/`##`/`###` headings; paragraphs separated by blank lines.
  - *italic* and **bold** as on the page. **Letter-spaced ("sperret") text
    is written as bold**: the Storting uses it for who speaks
    ("**Komiteen**, medlemmene fra …", "**Presidenten**").
  - Footnotes: `[fn 1]` in the text and `[fn 1] …` before the note.
  - Numbered lists as drawn (`1.`, `2.`), dash lists as `- `.
  - Tables: one row per line, cells separated by ` | `.
  - Soft hyphens (U+00AD) stay ("handels­departementet"). A plain `grep`
    for the word misses them: search a stem, or `grep -P 'handels\x{AD}?departementet'`.
  - PDF text prints letter-spaced names with spaces ("D i s s e
    m e d l e m m e r"): `grep` for a word in the sentence instead.
- Documents with no web text (most of Dokumentserien), and every `--page`
  answer, come from the PDF: the header says `source: PDF text`, with
  `[s. N]` before each page. PDF text has no emphasis, and keeps the printed
  lines: words broken at a line end keep their hyphen ("fort-\nsatt", and
  often with a space before it: "prø -\nveordning"), and
  the running head (page number, date, title, often run together:
  "3696 202515. mai – …") is part of the page. When quoting, join a word
  broken at a line end and leave out the running head; if unsure whether a
  hyphen belongs to the word (EØS-avtalen), check the web text with `get`.
- The source's own quirks stay: if the page lacks a "§" or has a typo, so
  does the text.

### Page pinpoints

The web text has no page numbers. For "Innst. 106 L (2024–2025) s. 4" use
`get REF --page 4`; it reads the printed page numbers from the PDF, so the
page is the printed one, not the PDF's page count:

- **One PDF can hold several numberings.** Kontrollkomiteen's innstillinger
  often end with hearing transcripts (pages `1*`, `2*` …), a chamber debate
  (its Stortingstidende pages) and letters; Riksrevisjonen's Dokument 3 has
  the document's pages and then "Rapport 1, 2 …". `--page 2` gives the
  document's own page 2; a `NOTE:` names the other pages with that number,
  and `--page '2*'`, `--page 'Rapport 11'` or `--page 'PDF 34'` gets them.
  Cite an appended page as such ("Innst. 503 S (2020–2021), vedlagt referat
  fra åpen høring, s. 2*"), never as the innstilling's page. Pages marked
  `[PDF p. N: no printed number]` have none.
- A title or contents page prints no number; its `[s. 1]` is counted back
  from the next page.
- Dokument 12 continues the series' numbering: Dokument 12:2 (2003–2004)
  starts at page 7, and has no page 2.
- **No printed pages here → stortinget-historisk, then lovdata-pro.**
  1993–98 documents have no PDF (the header says `pages: none on
  stortinget.no`). The scanned Stortingsforhandlinger hold them up to
  2004–05: load **stortinget-historisk** and run the two commands the
  header gives (`pubs … --grep …` finds the innstilling's link, ~30 s;
  `image LINK --printed N` shows the page, its number checked against the
  page header). Keep quoting from this skill's text; take only the page
  from the scan. If the scan is not there, or a PDF here has no readable
  numbers (`NOTE: … PDF page numbers`), use **lovdata-pro**: its text marks
  the printed pages as "Side N" lines where Lovdata has them. If Lovdata
  has no page markers (or only metadata), say so and cite the section;
  never cite PDF page numbers as printed ones.

For a Stortingstidende page (S.tid. 2024–2025 s. 3696), use `stid`. It finds
the meeting whose PDF holds the page (a few PDF downloads: 5–60 s) and
prints the meeting's date and link, the page's running head (the date and
the agenda item's title; older PDFs shorten it) and the page. To get the
item's number, run `debate` with that date: its outline lists each
"Sak nr. N" with its title, so match the running head's title there.

### Debates

- `debate DATE` reads one meeting. From about 2017 a meeting is one page,
  and the outline lists its agenda items with their titles
  (`## Sak nr. 1 [10:01:06] — Innstilling fra …`): find the item by subject
  there, then read its section in the file.
- Older meetings are one page per agenda item. **Start with
  `debate DATE --agenda`**: it lists the items with their titles (and the
  documents they concern) and fetches nothing more; pick the item by subject,
  then fetch it with `--item`. Without `--item` every item is fetched, each
  as `## [item]`.
  An item with `k` (`3k`) is the same item continued in a later (evening)
  meeting ("videre behandling av sak nr. 1, 2 og 3"): the debate runs over
  both, so read both. Several items are often debated together ("Sakene 1-3
  ble behandlet i samme debatt, se referat fra sak nr. 3"): read that item
  and its `k`. `--item 3` fetches item 3 and 3k only.
- Speakers appear as "Name (Party) :" (a space before the colon, as on the
  page) or with a time, "Name (Party) [10:03:38]:"; the president as
  "Presidenten [hh:mm:ss]:"; ministers and members of the presidency with a
  title instead of a party. To find a party's speakers, grep for "(Sp)"
  alone, then read the names.
- To find the debate on a document, run `sak` on it: the case lists the
  meetings (`referat` lines) where it was debated and voted on.

### Questions

- **Written questions** (*Dokument nr. 15:N (session)*, N = the question's
  number): `get` prints the question, the asker's reasons ("Begrunnelse")
  and the minister's answer ("Svar", and any "Tilleggssvar"), each
  beginning with the speaker's name as on the page. The script checks that
  stortinget.no returned that number and session (its two id series are
  easily mixed up) and refuses otherwise.
- **Not on the question pages:** 2004–05 nos. 994–1238 exist
  only in the printed Dokument 15 volumes (PDFs; the 1996–98 ones are
  scans). `get` then names the volume and gives its link: pass the link
  on, do not read the PDF. Questions are cited by number, not page.
- **Interpellations and question time:** `get` prints the question; the
  answer and debate are in the meeting's referat: the header names the
  date and agenda item, so run `debate DATE` (with `--item N` for older
  meetings). A page link to any question (`?qnid=…` or `?qid=…`) works
  with `get` too.
- **Finding questions by subject:** `sporsmal "TEXT"` runs stortinget.no's
  own search with its question filter (`--type skriftlige` default,
  `interpellasjoner`, `muntlige`, `sporretime`, `alle`;
  `--from-session`/`--to-session`; `--page N`, 20 hits a page), so the hits
  match what the user sees on the site. It is the site's relevance search,
  not an exact phrase search: say so if the user needs every question that
  uses a word. For the newest (or oldest) questions on a subject use
  `--sort newest` (`oldest`), the site's own "Nyeste"/"Eldste" order; do
  not page through relevance hits and sort them yourself.

### Cases and decisions

- The `sak:` in a header is the case that the open data's case list ties
  to the document. When the stortinget.no page links another case (it
  sometimes does), a `NOTE:` says so; trust the `sak:` line.
- `sak` shows the case's title, committee, status, proposers (name and
  party only), the short summary of the decision ("vedtak i korthet") and
  every document in it, in order: the government's (`regjering`, link
  only), the Innstilling, the debates and the votes, and the Lovvedtak.
- `vedtak` lists Stortingsvedtak (including anmodningsvedtak) by the
  session in which they were **made**. A law case ends in a Lovvedtak, not a
  Stortingsvedtak: use `get "Lovvedtak N (session)"` for it.
- `list` lists one type's publications in a session. Titles there are
  citations only ("Innst. 106 L (2024–2025)"), so `--grep` matches numbers
  and ids, not subjects. To find a document by subject, search the web for
  it on stortinget.no or ask the user for the citation.
- `--grep` (in `vedtak` and `list`) is a Python regular expression,
  case-insensitive: `--grep "korttidsutleie|utleie av bolig"`.

### Zotero

For "Zotero-ready", "add Innst. … to my Zotero", "legg den inn i Zotero":
read [`zotero-ready.md`](zotero-ready.md) first. `zotero` writes an
innstilling or a Dokument 8/12 as a Zotero bill item (`.rdf` + the PDF);
with the Zoteus tools (`zotero_*`) it can go straight into the library
instead. **If the item ends up without its PDF, tell the user.**

## Errors

- **Exit 2** means "not on stortinget.no, and the message says where it is
  or how to cite it" (a question only in a printed volume, `--page` on a
  question or on a document with no PDF, an NOU's case): that message is
  the answer, so pass it on. Exit 1 is a real failure.
- `not found on stortinget.no` → check the number and session. A document
  from before 1993–94 is in the historical archive: use stortinget-historisk.
- HTTP 403 or a Cloudflare page from stortinget.no or data.stortinget.no →
  say "This source is blocked from Anthropic's cloud" and stop.
- `pypdf is not available` → run
  `pip install -c {SKILL_DIR}/scripts/requirements.txt pypdf` and retry.

## Citing

Cite the Storting's own form, with session and page where there is one:
*Innst. 106 L (2024–2025) s. 4*, *Dokument 8:5 S (2024–2025)*, *Lovvedtak
31 (2024–2025)*, *S.tid. (2024–2025) s. 3696*, *Innst. S. nr. 200
(1995–96) punkt 2*. Give the stortinget.no URL; to link a page pinpoint
to the PDF, copy the `page link:` line that `get REF --page N` prints
(it starts `https://www.stortinget.no/globalassets/…`; for a range, `the other
pages:` has the number for each). Its `#page=`
counts PDF pages, which can differ from printed ones (a cover, Dokument
12's continued numbering), so never type the printed number into
`#page=` yourself. Quote verbatim, with the
emphasis markers as printed: copy the quotation from the tool output, do
not retype it from memory.
