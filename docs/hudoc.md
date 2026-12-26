# hudoc: where the judgment text comes from

Since hudoc 1.3.0 (2026-10-23) the text of a judgment is converted from the
HTML of HUDOC's reading view (`/app/conversion/docx/html/body`), with the
official PDF as the fallback for items that have no HTML. Up to 1.2.x the
skill downloaded the Word file (`/app/conversion/docx/`) and extracted the
text itself; that route and the `fetch --format docx` option are gone.

## Why the change

Probes on 2026-10-23 compared both routes on Soering v. UK (001-57619),
Big Brother Watch v. UK [GC] (001-210077), a legal summary (002-14597), a
decision (001-252272) and an old item (001-1).

- **The HTML is made from the same Word file**, by HUDOC's server-side Word
  converter (the endpoint path says so), so it is not an independent source;
  but that converter handles Word features the skill's own extraction did not.
- **The home-made DOCX extraction lost text.** On Big Brother Watch:
  - auto-numbered headings lost their numbers ("I. BACKGROUND" →
    "BACKGROUND", "A.", "1.", "(a)" likewise);
  - non-breaking hyphens vanished, which corrupted references:
    "paragraphs 142‑49" → "14249", "ECHR 2006‑XI" → "2006XI";
  - line breaks inside a paragraph vanished ("GovernmentMr C. Wickremasinghe",
    the judges' list run together).
- **Everything else matched word for word**, including every judgment
  paragraph number (those are typed text in both), and Soering was identical
  apart from footnote markers.
- **Smaller download:** with gzip the HTML is about half the DOCX
  (Soering 44 KB vs 89 KB, Big Brother Watch 195 KB vs 398 KB). Uncompressed
  it is larger, so `hudoc.py` now sends `Accept-Encoding: gzip`.
- **Same availability:** an item without a DOCX (e.g. 001-253363) also has
  no HTML — the endpoint answers 204 with no body — so nothing was lost by
  dropping the DOCX route. Both endpoints get the same Cloudflare challenges.
  (001-253363 turned out to be an empty language placeholder; see below.)

## Empty language placeholders (1.5.0)

Probes on 2026-11-30 found 26,908 rows with `isplaceholder: True` and
`application: NULL`: one per judgment whose other language does not exist
(17,615 French stubs for English-only judgments, 9,300 English stubs for
French-only ones, a handful of decisions). They carry the full metadata
(articles, conclusion, ECLI, date) but have no HTML and no PDF, months later
too, so they are not a conversion lag. 001-253363, cited above as "a fresh
French judgment without HTML", is the French stub of *Gondal v. Greece*
(English only, 001-252901).

Up to 1.4.x, `resolve` ranked rows on doctype, chamber, language and date
only, so a stub in the preferred language won: `fetch "Montecuollo v.
Italy"` (French only) picked the English stub and failed with "Both HTML and
PDF extraction failed", and `--lang-pref FRE,ENG` did the same to
English-only judgments. Since 1.5.0 a stub ranks below every row with a
text, and an itemid that is a stub resolves to the version with the text
(same appno, same kind of document), with a note. Stubs also make up about
half of the judgment rows in a metadata search (196 of 466 for Article 8
v. Italy), so SKILL.md tells Claude to add `isplaceholder:False` when
counting. They match full-text searches too: a Cowork test of 1.5.0
(2026-11-30) found 10 English stubs of French-only judgments among 149 hits
for "47143/06", so the full-text recipes add `isplaceholder:False` (1.5.1).

## `:` is a contains match (1.5.2)

A Cowork test of 1.5.1 (2026-11-30) found that `article:"8"` also matches
Articles 18 and 38: Article 8 v. Italy gave 868 rows, 474 without stubs,
of which only 270 invoke Article 8 (most others are Article 38 cases).
Probes confirmed that `field:"x"` matches x inside the value on the list
and code fields (`appno:"1/10"` 100+ rows, mostly other cases such as
47821/10, against 3 with `appno="1/10"`; `itemid:"001-5761"` 11 items;
`kpthesaurus:"29"` includes 429), while `field="x"` matches one whole value
of a list (`appno="62322/14"` still finds the joined Big Brother Watch
case). Up to 1.5.1, `resolve` looked up application numbers, itemids,
ECLIs and request numbers with `:`, so a short application number could
resolve to another case; since 1.5.2 it uses `=`, and SKILL.md documents
`=` for codes and identifiers. Unquoted `=` is unreliable for long values
(`doctypebranch=GRANDCHAMBER` gives 0, `="GRANDCHAMBER"` works), so the
values are always quoted. The earlier figures in this file and in SKILL.md
that came from `:` queries (868/474/434) were corrected; the Norway
comparison (27 vs 24) holds with `violation="8"`.

The claim (from a third-party MCP server's README, pipeworx-io/mcp-hudoc)
that very new judgments have no HTML for a few days did not reproduce: on
2026-11-30 every judgment from 2026-11-26 had both HTML and PDF.

## Checked against the HUDOC user manual (1.5.0)

The Court's *HUDOC User Manual* (updated October 2022) was read on
2026-11-30 and each claim used here was probed against the API:

- **"Cited by":** the manual's "Strasbourg case-law" search is the `scl`
  field. It is filled by hand only for Key cases and levels 1–2, and
  `extractedappno` is incomplete too. A full-text search for the
  application number finds far more (Soering, English judgments and
  decisions: 337 vs 1 and 6), and for Hatton and Roman Zakharov it included
  every hit of both fields. Judgments of the former Court are often cited
  without a number, so the skill also searches the name.
- **Importance:** the API's `1`–`4` are the manual's "Key cases", 1, 2, 3.
  Level 3 (API `4`) has had no full analysis since 2007.
- **Search syntax:** `NEAR` and `?` work through the API; the manual's
  precedence braces (`{hearing conviction}`) return nothing.
- **Not reachable here:** the Judge/Court/Organisation filters (the fields
  come back empty), section search (Procedure, Facts …), and the separate
  HUDOC databases (Communicated Cases 2008–2011 at `eng-comold`, press,
  EXEC, ESC, CPT, ECRI, GRECO, GRETA, FCNM, GREVIO).
- **Timing:** judgments are added on delivery days, decisions three weeks
  and two days after delivery.
- **Codes the skill had wrong:** `doctypebranch:ADVISORYOPINIONS` and
  `RESOLUTIONS` do not exist (advisory opinions are `OPINIONS`,
  `PANELREFUSALS`, `OTHERREQUESTS`, `ARTICLE47`; resolutions `EXECUTION`,
  `MERITS`); `MERITS` holds Committee of Ministers resolutions, not
  Commission reports; `HEADV`, `INFONOTE` and `kpresources` do not exist;
  French legal summaries are `CLINF`. Advisory opinions have doctypes like
  `ADVPRO16OPENG`, shared by their legal summaries, so up to 1.4.x
  `resolve P16-2018-001` returned a press release.

## HUDOC's own page: code lists, links, sections (1.5.0)

HUDOC's search page (`/eng`, script `shared/compiled.js`) loads its setup
from `/app/odata/resources?endpoint=Configuration|Labels|Taxonomy`, filtered
by `Site[_global,_globaleng,echr,echrmain,echreng]` (the page's own site
list; `Site[ECHR]` alone gives the configuration but no keywords). Probed
2026-11-30 with the skill's honest User-Agent, no challenge.

- **Taxonomy** `and Title[<name>]` gives the code lists: "ECHR Keywords"
  (587 English keywords, the `kpthesaurus` codes; 492 is "(Art. 3)
  Torture", as in the manual's example), "Applicability" (82),
  "OriginatingBody" (19), "Importance" (1 = "Key cases", 2–4 = "1"–"3",
  which settles the offset). `keywords` and `labels` fetch them live and
  cache them for 30 days in `<cache>/taxonomy/`: one request each, so no
  checked-in snapshot.
- **Configuration** shows the engine is SharePoint search (`XRANK`
  ranking rules, `ONEAR`) and lists the indexed metadata. Its "Zoning"
  group is how the interface searches a section: `"THE LAW" ONEAR(n=1000)
  {{bodylaw}}`, and likewise for THE FACTS, PROCEDURE, COMPLAINTS, FOR THESE
  REASONS (1,000 words), SEPARATE OPINION (5,000) and APPENDIX, each with
  the French heading. Sent to `/app/query/results`, these clauses did not
  narrow anything: `"THE LAW" ONEAR(n=3) "margin of appreciation"` returned
  the same 303 Grand Chamber judgments as the phrase alone, and the heading
  phrase matches "the law" in running text. The page inserts the typed
  text into each rule and ORs the languages; `search --law` etc. send that
  same clause, so the skill's section search gives what a user of HUDOC
  gets. The maintainer chose this over a precise local search (fetching
  candidates and grepping between the heading lines `THE LAW`/`AS TO THE
  LAW`/`EN DROIT` and `FOR THESE REASONS`/`PAR CES MOTIFS`, which stand on
  lines of their own) on 2026-11-30: imperfect, but what users expect.
- The interface's own "cited by" link searches `sclappnos`
  (`#{"sclappnos":["<appno>"]}`), which finds fewer than a full-text search
  for the number (Hatton: 91 vs 167 English judgments and decisions).
- **Links:** the page reads its search from the URL hash
  (`#{"property":["value",…]}`) with `decodeURI`; the properties and their
  query types are in `window.properties`. `link` builds that hash, encoded
  as `encodeURI` would. Without `documentcollectionid2` no collection
  filter applies (the GC + Chamber default is set only for an empty hash).

## Citations (1.5.0)

`parse_scl` reads HUDOC's `scl` field. Up to 1.4.x it kept only the first
number of a list ("nos. 58170/13, 62322/14 and 24960/15") and nothing of a
French citation ("no 16225/08", "nos 69080/13 et 4 autres", "13 décembre
2016"), which is how a French judgment's `scl` is written. Old Series A
judgments are cited without an application number; HUDOC's `sclappnos`
field has the numbers (for Big Brother Watch [GC]: 24 numbers, two of them,
Klass and Malone, in no `scl` entry), and `citations` returns those as
`other_appnos`.

## Rule: as little conversion as possible

The repo-wide rule in CLAUDE.md (set 2026-10-23, from this work): take the
text out of the markup, show what the reader sees, and change nothing else.
Here, the converter never adds, normalises or replaces the Court's
characters. It writes out what the page draws (list numbers, emphasis,
superscript) and turns non-breaking spaces into plain ones (see below).
Search tolerance belongs in the search (the browser helper's `grep()`
matches a typed "-" against a non-breaking hyphen and skips emphasis
markers), not in the text.

## Quirks of the HTML, and how the converter handles them

- Some headings are `<ol start="2" type="I"><li>…</li></ol>`: the number is
  left to the browser, so the converter writes it out ("II. …").
- Word Symbol/Wingdings characters arrive as private-use code points
  (`&#xf0b7;`, `&#xf09f;` bullets; `&#xf02a;` an asterisk). The common ones
  are mapped to `•`, `▪`, `*`, …; others are left as they are.
- Footnote references are `<a href="#_ftnN">[label]</a>` and the notes are
  `<div id="_ftnN">` blocks at the end; N is Word's footnote id. The text
  uses the printed label, not the id: in old judgments that gave the
  Registry's notes a custom mark ("*"), the ids run ahead of the printed
  numbers (Soering: ids 3–13 are printed 1–11), and the 1.2.x DOCX route,
  which used the ids, gave wrong footnote numbers for citing. The label is
  used exactly as printed — Soering's two Registry notes are both `[fn *]`
  and pair with their notes in order; a missing label falls back to the id.
  In modern judgments (Big Brother Watch: 180 notes) label and id are the
  same.
- Whitespace collapses as in a browser (tabs and line breaks in the HTML
  source, runs of spaces), and paragraphs of nothing but spaces (empty
  spacers) are dropped. Every other character is kept: non-breaking hyphens
  (U+2011, as in "paragraphs 142‑49") and soft hyphens stay.

## Non-breaking spaces become plain spaces

hudoc turns non-breaking spaces (U+00A0, U+202F) into plain spaces. This
began as a hudoc exception and became the repo-wide rule (CLAUDE.md), by
the maintainer's decision (2026-10-23), for these reasons:

- **Most are layout, not text.** Big Brother Watch has 2,853. About 60 %
  imitate Word's tabs and indents: two after every paragraph number
  ("13.␣␣The applicants"), seven after a heading number, indents in old
  judgments ("␣␣␣Foreign and Commonwealth Office"). The rest are the
  Court's typography ("Rule 59 §␣1", "nos.␣58170/13", "Mr␣C. Wickremasinghe").
- **They get in the way of searching.** Claude greps the cached text in the
  sandbox, and a typed "§ 1" does not match "§␣1". Matching them needs a
  UTF-8 locale and `.` in place of the space, which is easy to get wrong.
- **Nothing a reader sees is lost.** A non-breaking space only stops a line
  break; plain text has no line wrapping to stop.

Non-breaking *hyphens* are not spaces: they are kept, and
SKILL.md tells Claude to search them with `.` in a UTF-8 locale. A
comparison of the two treatments, with excerpts, was published as an
artifact during the 1.3.0 work.

## Emphasis and superscript (1.4.0)

Italic and bold are part of a judgment's meaning (case names, Latin terms,
the operative "*Holds*", the Court's own emphasis in quotations), and an
exact citation keeps them, so the text writes them as `*italic*` and
`**bold**` (maintainer's decision, 2026-10-23; the markers follow
`shared/source-text/source_text.py`). HUDOC's Word converter never uses
`<i>` or `<b>`: it sets `font-style:italic` and `font-weight:bold` in classes
of the page's `<style>` (`.sA36B60A1 { font-family:Arial; font-style:italic }`),
on spans and on whole paragraphs (italic headings), and turns them off
inside (`font-style:normal`). The converter reads those classes and keeps a
stack of open elements, so each piece of text gets the style a browser
would give it. Raised text (`vertical-align:super`) that is not a footnote
reference becomes superscript (`1^st^`, `10⁻³`).

On Soering, Big Brother Watch and a legal summary, removing the markers
gives back the 1.3.0 text exactly (Big Brother Watch: about 1,560 marker
characters). Numbered section headings are italic or bold ("*1. Bulk
interception*"), so 52 headings in Big Brother Watch no longer pass for
the start of a judgment paragraph. `paragraph()` tests its heading pattern
on the text without markers. Underline (`text-decoration:underline`) is not
marked, and `text-transform:uppercase` is not applied: the letters stay as
typed, since the heading's style already shows that it is a heading
(maintainer's decision, 2026-10-23).

Text cached by 1.3.0 (no `judgment.format` beside it) is rebuilt from the
cached HTML on the next `fetch`, without asking HUDOC again.

## Python and browser converters

`html_to_text` in `hudoc.py` and `htmlToText` in `scripts/browser/hudoc.js`
walk the markup with the same token regex (not a DOM parser) so their output
is identical; `tests/hudoc/test_html.py` and `tests/hudoc/test_browser.js`
check both against one fixture, and the five documents above were compared
byte for byte when the converter was written.

Text cached by 1.2.x (recognised by the `judgment.docx` beside it) is
rebuilt from the HTML on the next `fetch`. A Cloudflare challenge on the
HTML request is reported as such and never triggers the PDF fallback: the
HTML exists, and the PDF's text is weaker and would stay cached.

## Parts of a judgment, and the report reference (1.6.0)

Both ideas come from a review of echr-py (github.com/niccoloridi/echr-py, MIT;
2026-12-24), a toolkit for quantitative research on HUDOC; no code was copied.

- **Whose paragraph.** Separate opinions restart their numbering: in *Strand
  Lobben* [GC], "10." starts a block in the judgment and in three opinions.
  `parts()` splits the text at the operative part and at the opinions'
  headings. Up to 1.5.4 the browser helper's `grep()` gave a hit in a dissent
  the number of "the judgment paragraph it falls in", and its `paragraph()`
  returned an opinion's paragraph when the judgment had none with that number.
- **Heading rules** were written from 53 judgments (1976–2026, English and
  French, three per period and language plus five known ones). A heading starts
  its block ("JOINT DISSENTING OPINION OF JUDGES …", "OPINION DISSIDENTE DE
  M^me^ LA JUGE …", sometimes after a bullet or over several lines) and does not
  end in punctuation; the judgment's own list of opinions starts with "(a)" or
  a dash. The split is by headings only: an appendix after the last opinion
  counts as part of it. The rules exist twice, in `hudoc.py` and `hudoc.js`,
  tested against one fixture (`tests/hudoc/fixtures/opinions.json`).
- **`publishedby`** is the report reference. Compared with the Court's list of
  case-law references (as packaged in echr-py) on key cases and older
  judgments: 546 of 574 pairings agreed; the 25 others looked at were a
  different document in the same case (decision, just satisfaction). No
  document after 20 March 2018 has one (search, 2026-12-24).
- **Not taken:** citation networks, embeddings, the judge roster, and the
  citation list itself (`www.echr.coe.int/documents/d/echr/case_law_references_eng`,
  a PDF that downloads without a challenge), which could check citation forms
  if that is ever needed. HUDOC-EXEC has a skill of its own, `hudoc-exec`
  (`docs/hudoc-exec.md`), and so have the monitoring bodies' databases,
  `coe-monitoring` (`docs/coe-monitoring.md`).
- **Cowork test of 1.6.0 (2026-12-24)**: six questions right, script and browser
  alike. 1.6.1 followed from its notes: errors list the value to pass as
  `--in`, an unnumbered opinion is said to be so, SKILL.md says how to cite one,
  and the directory lookup also finds an uploaded `.zip`.
- **The Court's own numbering (1.6.4).** Up to 1.6.3 `paragraph` returned the
  first block that starts with "n.": wrong for 362 of 16,200 paragraphs in 104
  judgments and decisions (quoted treaties and judgments, tables of contents).
  `numbering()` takes the heaviest series of numbers that rises through the
  part. HUDOC's CSS helps: the Court's paragraphs have an indented first line,
  quotations a margin, small type or a hanging indent (`_look`). The series
  alone and the series with the look differ in 3 of the 16,200. Known limits:
  an opinion whose own numbers are all set off is reported as unnumbered; two
  blocks set alike with the same number are told apart by the series only, and
  reported in `same_number`; a text from the PDF has no blocks to number.
- **A table of contents lists the opinions**, and newer judgments print
  "• FOR THESE REASONS": together these gave the whole of *Nealon and Hallam*
  [GC] to a dissent up to 1.6.3.
- **Names (1.6.4).** `choose()` stops with a list instead of guessing when a name
  fits several cases (*Hirst v. UK*, *McCann v. UK*). Unsorted result pages
  overlap and lose rows, so name searches are sorted by date.
- **Numbers that are not paragraph numbers.** The French text of *Mouvement
  raëlien suisse* has a numbered list inside Judge Pinto de Albuquerque's
  unnumbered opinion. In the 53 judgments real numbering starts after at most one
  unnumbered paragraph of more than 200 characters; the three opinions with
  three or more before the first number get a warning (`numbering_note`).
