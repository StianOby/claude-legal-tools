# Zotero-ready output — maintainer notes

Read this before any work on a skill's Zotero-ready output. The short rules
are in CLAUDE.md ("Zotero-ready output"); this file has the rest: how it is
built, how a new skill is added, the mapping decisions, testing, and status.

## How it is built

Zotero-ready output is an RDF file to drag into Zotero, or a direct import
through the Zoteus MCP (`zotero_*` tools in Claude Desktop). The shared
builder `shared/zotero-rdf/zotero_rdf.py` turns one item in Zotero's own JSON
into RDF that matches Zotero's own export translator, and also writes
`<base>.zotero.json` for `zotero_create_items`. Plugins carry copies
(`.github/scripts/check-shared.py`). `tests/zotero-rdf/` compares its output
with Zotero's own export of the example items in the shared group library
*Norsk henvisningsstandard for rettsvitenskapelige tekster – eksempler*
(group 4308632), which is also the reference for every mapping decision.

**The group library is the canonical source for how items are saved:**
<https://www.zotero.org/groups/4308632/norsk_henvisningsstandard_for_rettsvitenskapelige_tekster_-_eksempler>.
Check a mapping against the live library, not only the fixture: the fixture
is a snapshot (`tests/zotero-rdf/fixtures/`), and the library grows.
`python tests/zotero-rdf/refresh_fixtures.py` refreshes it (every book, case,
statute, bill and thesis outside the international case-law collection, no
tags; 58 items on 2026-12-03); check new items for personal data (the Oslo
tingrett case's private party is anonymised by the script). It is
public, so `https://api.zotero.org/groups/4308632/items?format=json&limit=100`
reads it without a key.

Each skill has a script that builds the item (`zotero_book.py`,
`zotero_treaty.py`, `zotero_agreement.py`, `zotero_act.py`; a `zotero` subcommand in
regjeringen, stortinget and stortinget-historisk) and a `zotero-ready.md` that
Claude loads only for Zotero requests, so the main SKILL.md stays short.

## Handing files over in Cowork

- **RDF route:** the `.rdf` references the PDF by filename, and Zotero's
  import never downloads a URL path (a URL becomes a link, not a file). So
  the two files must sit in one folder, and every `.rdf` comes with a fixed
  message saying so. Opening the `.rdf` straight from the chat imports the
  item without its PDF.
- **Zoteus route:** `zotero_attach_file` takes a URL it can download or a
  path on the user's computer. A PDF made in the cloud sandbox goes to the
  connected folder with `device_commit_files` (source under
  `/mnt/user-data/outputs/`), and is attached by the path it reports;
  `get_device_info.connectedFolders` gives the real host path. The copy is
  left in the folder: nothing in the connected folder is ever deleted.
  Verified 2026-10-21 with a 22 MB UNTS slice.
- **Group libraries:** `zotero_groups` may report `canWrite: false` (the
  web API key's rights); through the desktop app's local API, Zoteus still
  creates items and attaches files. A group without file storage takes no
  attached file, so the PDF is missing there and the usual "no PDF" message
  applies (Cowork test 2026-12-02).
- **250 MiB:** the largest size `SendUserFile` and `device_commit_files`
  have been tested with (2026-11-27); `device_commit_files` takes an
  outputs path only up to 25 MiB, a `fileUuid` from `SendUserFile` above it.
  The builder prints `LARGE PDF:` above it. Then Zoteus by URL; else the
  local shell downloads the PDF straight into the connected folder beside the
  `.rdf` (not yet tested); else the `.rdf` with the PDF link. rm.coe.int
  refuses `curl`'s default request and serves the ets skill's user agent.
- **Duplicates:** by identifier, never by title (a full-text title search for
  a treaty gave 296 hits). Tested against a real library 2026-10-22:
  `22016A0528` and the Consilium ID find exactly the item; `"ETS No. 5"`
  needs the quotes (20 hits without, 2 with); `I-31363` finds nothing, the
  bare `31363` finds it.
- **Check Zotero first** (every skill's `zotero-ready.md`, since
  2026-12-06, maintainer's decision): when Zoteus is available, on either
  route, the duplicate check runs before the item is made, with the
  identifier from the citation or a cheap lookup, so a document already in
  the library costs no download (regjeringen: no files in
  the user's folder; its direct route writes to `<dir>/out` and copies the
  PDF into the folder only when Zotero cannot fetch the URL). On a match
  Claude says what the existing item lacks (PDF, empty fields from the
  skill's field table) and offers to update it (only empty fields filled,
  `zotero_update_item`; differing values shown, the user decides), to leave
  it, or to create a new item. eu-agreements-treaties searches the
  Consilium ID first and the CELEX once the item is made. Filled fields
  whose value differs (an older URL, a shorter Extra) are named in one line
  and replaced only on request (maintainer's choice, 2026-12-06). Choosing
  "update" is the consent to write. Cowork test 2026-12-06 (regjeringen,
  untc, stortinget): every check ran before any download or file write; the
  update filled only empty fields and attached the PDF; the connected
  folder was untouched. `zotero_update_item` takes no `version` (Zoteus
  fetches it, and retries once after a stale one); an update on an item
  that reads `version: 0` (older items) is untested. Statutes and cases
  were listed as "(untitled)" before Zoteus 1.26.2 (oscardvs/zoteus#134,
  PR #136, 2026-12-07); the skills no longer work around it and assume
  the latest Zoteus (maintainer's decision, 2026-12-07).

## Adding a skill

1. Ask the maintainer which skill is next; they pick the order.
2. Probe the source broadly before mapping: all records when there are few
   (ets: all 234 treaties), otherwise a sample across eras and kinds plus the
   special cases (untc: 99 records; eu-agreements-treaties: 37, captured in
   Cowork because the site answers only a browser). Look for fields that
   vary, are missing, or mean something other than their name.
3. Compare with the group library's examples of the same kind, and put the
   open choices to the maintainer, with suggested extra fields.
4. Build the item script and `zotero-ready.md` from an existing skill;
   register the builder copy in `check-shared.py`. Test every variation the
   probe found offline (`tests/<name>/`), and keep a live check where the
   matching depends on a remote source.
5. Give the maintainer Cowork test prompts; update the status below.

## Testing against Zotero

When Zotero is open on the computer Claude Code runs on, its local API
answers from the shell, e.g.
`http://127.0.0.1:23119/api/users/0/items?q=…&qmode=fields&format=json`
(header `Zotero-API-Version: 3`; `/items/top` for parent items only,
`/connector/ping` returns 200 when Zotero is up). Zoteus searches through
the same API, so its search behaviour can be checked here against the real
library, including the `0_TEST` collection that Cowork tests write to. Use
it read-only: never write to the library from here. The maintainer can
always open Zotero on request.

## Status (2026-12-02)

- **regjeringen, stortinget, stortinget-historisk**: built and tested in
  Cowork 2026-12-02 (Zoteus into a group library's collection: new items,
  duplicates found, an NOU, a budget Prop., a withdrawn Dok. 8, a historisk
  Innst. O. read off the scans). Every library `bill` from these sources is
  reproduced (`tests/zotero-rdf/test_norwegian_bill.py`; live runs gave the
  same fields apart from URL, the NOU sponsor and one word of regjeringen's
  Ot.meld. title).
- **eea-lex** (Norwegian text in EØS-tillegget): built 2026-12-03, live
  check against the library's five EØS-tillegget items (identical apart
  from the CELEX line, the full title and the short title, all as decided,
  see Mappings). Live-tested 2026-12-15 (492/2011 in Nynorsk through Zoteus,
  the GDPR by RDF): every field as expected, PDFs attached.
- **nbno**: done and live-tested 2026-10-21; theses and `nb-NO`/`nn-NO`
  added 2026-12-03, live-tested 2026-12-15 (a Nynorsk hovedoppgave and a
  ph.d. through Zoteus, a dr. juris by RDF). Tested: the RDF import and the
  Zoteus route (the Web Link as a `linked_url` child). The item links to
  nb.no, and gets nb.no's own PDF only where nb.no offers a download
  (`accessInfo.actions`; maintainer's decision 2026-12-17). Zoteus fetches it
  from nb.no's public address: live-tested 2026-12-17 (Jyske lov 1850, 161
  pages, 26 MiB, attached at the first try).
- **ets**: done and live-tested 2026-10-21.
- **untc**: done and live-tested 2026-10-21 (VCLT, Paris Agreement, NPT).
- **eu-agreements-treaties**: done and live-tested 2026-10-22 (2016032,
  2024009, the 1972 Accession Treaty). Cellar is reached from the cloud
  sandbox.
- **Deferred by the maintainer (2026-10-22); don't propose these until they
  raise them:**
  - norges-traktater: may be solved in lovdata-zotero (if it exposes the
    treaty metadata) rather than here.
  - hudoc, eurlex (case law), efta-court, icj: blocked on the open question
    below.
  - nem-vedtak: niche, and how NEM decisions are entered in Zotero is
    undecided.
- Not candidates: lovdata-api and lovdata-pro (Lovdata, out of scope);
  kildesjekk (reads Zotero rather than producing items for it).

## Mappings

Books (nbno): Zotero `book`, all nb.no item types included, except theses
(Zotero `thesis`, as the library's "Delegering"; 2026-12-03): found by a
catalogue note that begins "Avhandling (…)", "Masteroppgave" or
"Hovedoppgave", or the genre `theses`; `thesisType` "PhD-avhandling" for
ph.d., "Doktoravhandling (dr.juris)" etc. for the older doctorates, else the
note's words; the university from the note; ISBN in Extra. Language
`nb-NO`/`nn-NO` for bokmål/nynorsk, as in the library (`no` stays `no`).
The nb.no link as a Web Link attachment "eBok (nb.no)", URL field empty.
A title with a subtitle gets the main title as short title ("Delegering"):
nb.no's subtitle field first, the main title then taken as it stands;
without one, a split at the first colon + space, else at a spaced dash with
two words or more before it and no number on either side ("Krigens
folkerett - eksempler fra historien"; maintainer's decisions 2026-12-03).
`volume` from nb.no's part number, from its first digit ("B. 1" → "1", as
the library's Frihagen; theses have no volume field); the user tidies odd
forms ("4 B"). A cataloguer-supplied place loses its brackets ("[Bergen]" → "Bergen",
"[Oslo?]" kept), both as in the library (Cowork test 2026-12-03). Known
differences from the library, left as nb.no catalogues them: a subtitle
keeps its lower-case first letter ("Delegering: et kritisk …"; maintainer's
decision 2026-12-03: keep the source's form, the user corrects it), an older
record's publisher may be abbreviated ("Fagbokforl."), and a thesis has
only its year.

`numPages` is the printed page count in the catalogue's extent ("VIII, 150 s."
→ 150); nb.no's `pageCount` counts scans, covers included, and is used only
when the extent gives no single number (maintainer's decision 2026-12-17).

Treaties (Zotero `statute`):

- The treaty number follows each source's pattern in the group library:
  `publicLawNumber` "ETS No. 5" (CoE, no leading zeros),
  `code`/`codeNumber`/`pages` (UNTS), `code`/`pages` (OJ).
- Not in force: leave `dateEnacted` empty and add a dated "status:" line in
  Extra.
- Parent treaty in History.
- URL field: the source's treaty page (ets, untc), not a Web Link
  attachment; eu-agreements-treaties uses the ELI (below).
- Registration number with its series (I-/II-/A-/LoN-) in Extra.
- untc:
  - UNTS volume/page in `code`/`codeNumber`/`pages`; LNTS and volume for
    League treaties.
  - Definitive entry into force only; a provisional date goes in Extra.
  - MTDSG reference and depositary in Extra.
- eu-agreements-treaties:
  - Flow: `__cs.zotero(id)` in the browser gives a base64 record, and
    `zotero_agreement.py --record-b64` matches it to the OJ publication in
    Cellar (publications.europa.eu/webapi/rdf/sparql).
  - OJ reference as the EUR-Lex translator saves treaties
    (zotero/translators#3721, followed by the group library and read by
    the style since citation-style-language/styles#8420, 2026-11): `code`
    "OJ <OJ year> L", `codeNumber` the issue, `pages` "<first>-<last>",
    and `event-date: <OJ date>` in Extra. The style recognises an OJ
    treaty by `event-date` together with `codeNumber` and prints
    "OJ 2001 L 93/40". For act-by-act OJ (from October 2023): `code`
    "OJ L" with `pages` "<year>/<number>", no `codeNumber`. "OJ", not
    "EUT" (changed 2026-11-09; earlier items have "EUT 2001 L" +
    "93/40"). Before 1968 (and the ECSC's OJ) there was no series:
    `code` "OJ 1964", as in the translator.
  - `event-date` only when the OJ date is known (Cellar's act or OJ
    issue, else the database's OJ reference); never a guess. Like the
    translator, act-by-act agreements get it too.
  - No English version in Cellar (agreements before 1973; maintainer's
    decisions 2026-11-09): the text in French, else German, Italian,
    Dutch; `language` is the language of the attached text (`fr` …),
    while the title stays the database's English one; pages from any
    language's copy. Matching then rests on the signature date: the only
    agreement without English signed that day, or the only one of the
    same kind of instrument (English title's "Convention"/"Agreement"/…
    against the French title's first word), always reported as a match
    to check. Yaoundé 1963: the Convention and an ECSC products Accord
    were signed the same day.
  - Cross-checked with the translator's code (PR head abf9ae71,
    2026-11-09). Deliberate differences: `dateEnacted` and
    `available-date` come from the Council database, not Cellar/ELI (the
    translator can take provisional application for entry into force,
    e.g. CETA); Extra adds CELEX, Consilium ID, provisional application
    and depositary.
  - Status: an agreement with a past end of validity in Cellar gets the
    translator's `status: not in force`, word for word (real dates only:
    Cellar writes 1001-01-01 for unknown and 9999-12-31 for open). One
    without a date of entry into force in the Council database gets the
    dated line "status: no entry-into-force date in the Council's database
    (as of …)", never "not in force": the PEM Convention (2010035) has been in
    force since 2012 and has no date there (maintainer, 2026-12-25). Never both.
  - URL is the ELI, or EUR-Lex by CELEX when there is no ELI.
  - `dateEnacted` is the agreement-level entry into force.
  - ELIs with an "(n)" suffix don't resolve on EUR-Lex. That is a bug in
    EUR-Lex's resolver: keep the ELI and don't work around it. (A pre-2023
    agreement borrows the number of the Council decision it was published
    with; "(n)" is its position among the instruments of that type under
    the decision.)
  - Matching the OJ publication: exact CELEX lookups for every act the
    record's OJ issues and signature date allow, then agreements signed
    that day, then every act in the OJ issues themselves (sector-4
    conventions, primary law: the whole `…/TXT`). A conflicting signature
    date or party name rules a candidate out. 32 of a 34-agreement probe
    found, all correctly (`tests/eu-agreements-treaties/live_cellar_match.py`).
  - Cellar traps: exact `VALUES ?celex {…}` lookups take 0.1 s, but pattern
    filters take seconds to minutes; long queries need POST (GET gives HTTP
    414); it answers 503 now and then, so retry. EUR-Lex itself blocks
    scripts (an empty 202).

EU acts in Norwegian (eea-lex, Zotero `statute`; built 2026-12-03 after
the library's five EØS-tillegget items; maintainer's decisions the same day):

- All from the EEA-Lex factsheet's Norwegian entry, whose link label "EEA
  Suppl. No 46, 19.7.2018, p. 6-93" had one form in a 60-act probe
  (1994–2026): `code` "EØS-tillegget til EU-tidende <year of the issue>",
  `codeNumber` the issue, `pages`, `available-date: <issue date>` in Extra.
- `nameOfAct` the Norwegian title in full; `dateEnacted` its "av 27. april
  2016"; `Legislative Body: EP, CONSIL` in Extra from the kind of act
  (europaparlament → EP, råd → CONSIL, kommisjon → COM), as the library and
  the EUR-Lex translator.
- `shortTitle` "<kind> <number>" ("direktiv 2004/38", "forordning 1/2003"),
  the library's pattern; the number from the CELEX when the title has none.
- `language` `nb-NO`/`nn-NO` from the text (words only one standard uses).
- URL: the translation PDF, redirects resolved (the GDPR's `solr/` link
  lands on the library's `translated-acts/` URL).
- Decided: (1) Extra adds `CELEX: …` for duplicate checks, though the
  library items lack it; (2) the full Norwegian title is kept, as the
  EUR-Lex translator (zotero/translators#3721) keeps it; the library's
  shorter titles are trimmed by hand; (3) the derived short title stands;
  some short titles are set by hand ("personvernforordningen"), and that is
  expected; (4) where EFTA links its consolidated text (GDPR, 3.3.2022) the
  PDF is attached with a `CONSOLIDATED TEXT:` warning, though the item cites
  the Supplement pages. Icelandic and JCDs are not covered.
- About 40 % of a 60-act probe had no Norwegian entry yet (mostly acts from
  2020 on): exit 4, nothing to make.

Norwegian preparatory works and Storting documents (Zotero `bill`;
regjeringen, stortinget, stortinget-historisk; maintainer's decisions
2026-12-02):

- One shared module, `shared/zotero-rdf/norwegian_bill.py`, turns the
  citation into `code` + `billNumber` + `legislativeBody` + `session`, as in
  the library: `Prop.` + `71 L`, `Ot.prp. nr.` + `3`, `NOU` + `8` (no body,
  no session), `Innst.` + `450 S`, `Innst. O. nr.` + `60`, `Dokument` +
  `8:269 S`. Session in full with an en dash (`1998–1999`). Odelstinget for
  Ot.prp., Ot.meld. and Innst. O.; Stortinget otherwise. An NOU in parts
  keeps its letter (`NOU 2001: 32 A` → `32 A`).
- **Kept in step with lovdata-zotero** (the maintainer's private mapping of
  Lovdata's metadata to the same `bill` items; compared 2026-12-02): the
  same code, number, body and session for every series both cover, the
  same sponsor rules apart from the NOU (below), and a final period
  stripped from titles. Deliberate differences: lovdata-zotero names an
  NOU's committee and turns Lovdata's `nb`/`nn` into `nb-NO`/`nn-NO`
  (Lovdata's richer metadata should be imported as it is); the URL is each
  source's own. Check that mapping when changing this one.
- Scope: the library's series plus the same-shape ones without an example
  (St.prp., Meld. St., St.meld., Prop. S/LS, Innst. S. nr., Budsjett-innst.
  S.). Not: rundskriv, Lovvedtak/Besl. O., Dokumentserien, debates,
  questions; Statsrådsforedrag and NUT (Lovdata only).
- `language` is always `no` (the library was changed to `no` throughout).
- URL: the source's permanent link (regjeringen.no `/id/…`; the stortinget.no
  document page, which is its `og:url`; the historisk publication's
  Lesevisning link without `pgid`).
- Date: the date the document carries, never a publication date:
  - regjeringen: the "Tilråding fra … av <date>" line; an NOU's "Avgitt til
    … <date>" (regjeringen.no's `DC.Date` can be earlier: NOU 1997: 19,
    16 vs 27 May).
  - stortinget: the signed line at the document's end ("Oslo, i
    …komiteen, den …", the proposers' dated line); the API's `dato` is empty
    and `tilgjengelig_dato` is the web date. None found → the script stops
    and asks for `--date`.
  - stortinget-historisk: read off the scan by Claude.
- Sponsor: the ministry; the committee for an innstilling (from the case
  API). **None for an NOU** (the committee is not in regjeringen.no's
  metadata; a guess from the letter was declined: style output does not
  use it, the user may add it; kept after the lovdata-zotero comparison).
  None for Dokument 8/12, as in the library.
- Title: regjeringen's page header `<h2>` + " – " + `<h3>` subtitle (the
  `<h2>` as short title when there is a subtitle). A budget label before
  an em dash in the `<h2>` is dropped ("For budsjettåret 2025 — Skatter og
  avgifter 2025" → "Skatter og avgifter 2025", the front page's and
  Lovdata's title; Prop. 1 LS 2010–11 and from 2016–17, Gul bok,
  Svalbardbudsjettet; found in a Cowork test 2026-12-02); "For
  budsjettåret 2025 under …" + `<h3>` is kept. Stortinget's case API
  (`innstillingstekst` for an innstilling, `tittel` for Dok. 8/12, a trailing
  "(Trukket)" dropped and reported). A final period is dropped unless it
  ends an abbreviation ("mv.", "m.m.", an initial), as in lovdata-zotero.
- stortinget-historisk is thin on purpose: the scans have no text, so Claude
  passes the citation, title, date and sponsor it reads; parsing the
  archive's publication titles across 1814–2005 was judged too flimsy. A
  bound volume (Dok. 8 before 1993) needs `--positions` or `--no-pdf`.
- Duplicates: `q` = series (the code without a trailing "nr."), bill
  number and session, each quoted (`"Prop." "1 LS" "2024–2025"`,
  `"Ot.prp." "3" "1998–1999"`; NOU: the year of the date), with `qmode:
  "fields"` and `itemType: "bill || report"` (older entries are `report`
  items), then without the series (spelling variants), then the number
  alone (a short session or one in Code Volume); then confirm series,
  number and session with `zotero_get_item` (Zoteus's `detailed` search
  result lacks them). The same recipe as kildesjekk §7 since 2026-12-06.
  History: the default `titleCreatorYear` finds nothing; `everything`
  searches the PDF text too, where `"Prop."` matches inside every
  "proposisjon" and the search timed out, so from 2026-12-02 to 2026-12-06
  the code was left out of `q`. Quoted parts are ANDed but match
  substrings: the quoted number alone (`"1"`) hit 22 bills, the three parts
  1 each (group library, 2026-12-02); `"2024-2025"` also found `2024–2025`
  in `everything` (not retested in `fields`).

## Identifier searches use `qmode: "fields"` (since 2026-12-06)

Every Zoteus lookup by identifier pins `qmode: "fields"` (Zotero's "All
Fields & Tags": every field, tags, notes, annotations, creators, no
attachment full text): the duplicate checks in each skill's
`zotero-ready.md`, kildesjekk's "Finding the item" (also treaty numbers), §7 and §8.
`everything` is kept only
where the PDF text is searched on purpose (kildesjekk: a case cited only in
another judgment's text, the citation string from a first page). Zoteus
added `fields` in 1.26.0 at our request (oscardvs/zoteus#127, PR #132);
before that only `titleCreatorYear | everything` were allowed, and
`everything` scanned the PDF text on every miss. The skills assume the
latest Zoteus and carry no fallback for older releases (maintainer's
decision, 2026-12-07; until then each skill fell back to `everything`
without the series).

Zoteus 1.26.0 behaviour (PR #132, confirmed in Cowork 2026-12-06):
- `fields` works only through the desktop local API. Through the cloud Web
  API Zoteus runs it as `everything` and says so in the response's `qmode`;
  the cloud's `everything` does not reach every field (a DOI was missed).
  In the Cowork probe every `fields` request came back as `fields`, in the
  personal library and in group 4308632.
- An unpinned search that finds nothing now broadens to `fields`, then to
  `everything`.
- A `fields` miss says: "No match in any field, tag, note or annotation.
  Attachment full text was not searched; qmode "everything" searches it
  too, more slowly."

Cowork probe 2026-12-06 (Zoteus 1.26.0, one search at a time): `fields`
0.4–0.9 s per search, hit or miss; `everything` 0.9–7.6 s, and `"Prop."
"171 L" "2012–2013"` timed out at Zoteus's 25 s budget. `"Ot.prp." "3"
"1998–1999"`, `"NOU" "2" "2012"` and `"Innst." "521 L" "2024–2025"` found
the right item (or rightly nothing) in both libraries; the series words
gave no false hits, and `fields` missed nothing that `everything` found.
An NOU item has no session, so its year matched the date. HR-2016-2554,
Rt. 2000 s. 1811 and HR-2000-49-B (in `history` only) were found in
`fields`.

## Still open

- How international cases (ECtHR, CJEU, EFTA Court, ICJ) are entered. The
  group library has no examples, and the maintainer has not yet developed
  style support for them or decided whether it is feasible, so no field
  mappings exist.
