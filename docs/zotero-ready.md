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
`http://127.0.0.1:23119/api/users/0/items?q=…&qmode=everything&format=json`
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
  see Mappings); not yet tested in Cowork.
- **nbno**: done and live-tested 2026-10-21; theses and `nb-NO`/`nn-NO`
  added 2026-12-03 (not yet tested in Cowork). Tested: the RDF import, the
  Zoteus route (the Web Link as a `linked_url` child, PDF attachment, and on
  a duplicate, an offer to add the PDF to the existing item) and the
  local-route folder choice.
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
    Cellar writes 1001-01-01 for unknown and 9999-12-31 for open). One not
    yet in force (no entry into force in the Council database) keeps the
    dated line "status: not in force (as of …; EU perspective, Council
    Treaties Office)". Never both.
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
- Duplicates: `q` = bill number and session, each quoted
  (`"1 LS" "2024–2025"`; NOU: the year of the date), with `qmode:
  "everything"`, then confirm code, number and session. The code was in
  `q` until 2026-12-02 and is left out until Zoteus accepts `qmode:
  "fields"` (the TODO under "Still open"): `"Prop."` matches inside PDF
  words and made the search time out. Tested against the
  group library 2026-12-02: the default `titleCreatorYear` finds nothing;
  quoted parts are ANDed but match substrings; the quoted number alone
  (`"1"`) hit 22 bills (Cowork test), the three parts 1 each (8 cases); the
  session is searched, and `"2024-2025"` also finds `2024–2025`.
  Cowork test of the interim check, 2026-12-02 (personal library, Zoteus
  1.25.3, nothing imported): Ot.prp. nr. 3 (1998–99) `"3" "1998–1999"`
  ~4 s, the one item; Prop. 171 L (2012–2013) ~5 s, none; NOU 2012: 2
  `"2" "2012"` <1 s, the NOU plus a loose hit (Dokument 16 (2011–2012))
  rightly rejected; Innst. 521 L (2024–2025) ~2 s, none. No timeouts,
  no series in `q`, searches one at a time. Zoteus's `detailed` search
  result lacks `code`, `billNumber` and `session`, so each hit needs
  `zotero_get_item` (now said in the three skills' step 3).

## Still open

- **TODO: identifier searches in `qmode: "fields"` across all skills**
  (2026-12-02). Every Zoteus lookup by identifier (duplicate checks in each
  skill's `zotero-ready.md`, kildesjekk §5 and §7, `zoteus-prepworks.md`,
  `zoteus-caselaw.md`) runs in `everything` mode, set explicitly or through
  Zoteus's automatic retry of an empty default search. That also scans the
  PDF text: slow, slowest on a miss (the usual outcome of a duplicate check),
  and a common word matches inside PDF words. `"Prop." "171 L"
  "2012–2013"` took 30 s on the maintainer's library and timed out in
  Zoteus; the bill duplicate checks in regjeringen, stortinget and
  stortinget-historisk did the same (series left out since 2026-12-02,
  like kildesjekk). Zotero's local
  API accepts `qmode=fields` ("All Fields & Tags": every field, tags,
  notes, creators, no full text; `server_localAPI.js` passes `qmode` on as
  `quicksearch-<qmode>`): 0.3–0.4 s for the same queries, same hits. Zoteus
  1.25.3 allows only `titleCreatorYear | everything`, so this waits on an
  upstream change: oscardvs/zoteus#127
  (https://github.com/oscardvs/zoteus/issues/127, posted 2026-12-02). When a Zoteus release
  accepts `fields`: switch every identifier search to it, keep the series
  in `q` again, and keep `everything` only as a last resort for items whose
  identifier is in the PDF alone. Until then, kildesjekk 1.7.13 leaves the
  series out of `q` (number and session, 4–6 s).

- How international cases (ECtHR, CJEU, EFTA Court, ICJ) are entered. The
  group library has no examples, and the maintainer has not yet developed
  style support for them or decided whether it is feasible, so no field
  mappings exist.
