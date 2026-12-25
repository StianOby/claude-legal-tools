---
name: untc
description: |
  Retrieve UN Treaty Collection source documents — UN Treaty Series (UNTS) treaty text or MTDSG status docs (parties, ratifications, reservations, declarations, objections) for treaties deposited with the UN Secretary-General; for treaties with another depositary (NATO, Geneva Conventions, Chicago Convention) the UNTS text only; any UN-registered treaty, bilaterals too, by title. Trigger on: a treaty by name/acronym (ICCPR, ICESCR, CAT, CRPD, CEDAW, CRC, VCLT, Genocide/Refugee Convention, Rome Statute, UNCLOS, NPT, CTBT, TPNW); an MTDSG ref like IV-4 or XXIII-1; a UNTS citation (729 UNTS 161) or volume + registration number; asks to fetch the text, what reservations did [state] make, list parties to, who ratified, when did X enter into force, add it to Zotero (RDF or Zoteus). Prefer over web search. Do NOT trigger for: Norwegian law (lovdata-api); EU law (eurlex); ECHR / Council of Europe treaties (hudoc, ets); WIPO/WTO procedure; UN resolutions, general comments (un-doc); ILC texts (ilc); contract clauses.
---

# UN Treaty Collection (UNTC) skill

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

This skill talks to `treaties.un.org` to download:

1. **MTDSG status documents** — the authoritative consolidation of the
   text-as-deposited, the participant table (signatures, ratifications,
   accessions, succession), and every state-by-state reservation,
   declaration and objection. One PDF per treaty deposited with the
   UN Secretary-General.
2. **UNTS treaty text** — the text of each registered treaty as
   published in the UN Treaty Series. This covers far more than the
   MTDSG: every treaty registered under Article 102 of the Charter,
   including thousands of bilateral treaties and multilateral treaties
   with another depositary (NPT, Geneva Conventions, ...). Those have no
   status document, only text.

## When to use

Trigger this skill whenever the user wants any of:

- The text of a multilateral or bilateral treaty registered with the UN
- The list of states parties / signatories to a UN-deposited treaty
- A specific state's reservations, declarations or objections
- Dates of signature, ratification, accession, succession
- The MTDSG reference (e.g. "IV-4") or UNTS volume / registration number
- What is in a given UNTS volume, or which treaty a citation such as
  *729 UNTS 161* refers to

## Mental model

UNTC publishes everything you actually need at predictable
`doc/Publication/...` URLs:

```
MTDSG status doc (English and French only):
  https://treaties.un.org/doc/Publication/MTDSG/Volume {I|II}/Chapter {ROMAN}/{REF}.{en|fr}.pdf
  e.g. .../Volume II/Chapter XXIII/XXIII-1.en.pdf   (Vienna Convention)

UNTS treaty text (per-treaty file, where one exists):
  https://treaties.un.org/doc/Publication/UNTS/Volume {N}/volume-{N}-I-{regNum}-{English|French|Other}.pdf
  e.g. .../Volume 1155/volume-1155-I-18232-English.pdf   (Vienna Convention)

UNTS full volume (always exists once the volume is published):
  https://treaties.un.org/doc/Publication/UNTS/Volume {N}/v{N}.pdf
```

The MTDSG status doc *contains* the UNTS volume + registration number,
so once you have the status doc the CLI derives the text URL itself.
Many recent volumes have no per-treaty files; the CLI then downloads the
full volume PDF and slices out the pages of the registration number.

Volume rule for MTDSG: **chapters I–XI → Volume I, chapters XII–XXIX → Volume II**.

## Where each step runs

| Step | Runs in |
|---|---|
| Treaty text, MTDSG status documents, volume slicing (`scripts/untc.py`) | cloud sandbox (`Bash`) |
| Reading the extracted text, quoting | cloud sandbox (`Bash`) |

Cowork runs in the cloud: `Bash` has Anthropic's IP, not the user's; only the browser pane is
sure to have the user's IP and logins. `treaties.un.org` has worked from the cloud so far; if
it answers 403/405 from `Bash`, tell the user "This source is blocked from Anthropic's cloud" rather than retrying.

## How to use

The skill is a single self-contained CLI: `scripts/untc.py` (Python
3.8+, needs `pypdf`; `pdftotext` is only a fallback). Run it with
`python3` from anywhere, with the full path under `{SKILL_DIR}` (below). Everything it downloads goes to
`~/.cache/untc/` (or `$UNTC_CACHE_DIR`), never into the skill folder.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/untc}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/untc/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

Concrete invocations Claude should use:

| User says | Run |
|---|---|
| "get me the ICCPR" / "fetch the Vienna Convention text" | `python3 scripts/untc.py fetch "ICCPR"` |
| "what's the ratification status of CEDAW" | `python3 scripts/untc.py status IV-8` (the status doc has the parties table) |
| "show me reservations to the ICCPR by France" | `python3 scripts/untc.py status IV-4`, then `grep -niE '^france' <status_txt>` and read on from each hit (step 4) |
| "I have ref XXIII-1, give me everything" | `python3 scripts/untc.py fetch XXIII-1` |
| "the Optional Protocol to CAT" / "OPCAT" | `python3 scripts/untc.py fetch OPCAT` (or `status IV-9-b`) |
| "I need the French version" | add `--lang fr` (`status`/`fetch`, `text`) |
| "the Spanish / Arabic / Norwegian text" | `text … --lang es` / `ar` / `norwegian` |
| "the NPT" / a treaty not deposited with the SG | `python3 scripts/untc.py fetch NPT` → text only, with a note that there is no status doc |
| "729 UNTS 161" / "vol. 999 p. 171" | `python3 scripts/untc.py text --vol 729 --page 161` |
| "registration No. 14668 in vol. 999" | `python3 scripts/untc.py text --vol 999 --reg 14668` |
| "what treaties are in UNTS volume 2404?" | `python3 scripts/untc.py volume 2404 [--search geneva]` |

Available subcommands (`python3 scripts/untc.py --help` shows all):

- `lookup <query>` — find a treaty by title or acronym, in four steps:
  1. **MTDSG index** (from the skill's repository, refreshed monthly; ~675 treaties deposited with the UN
     Secretary-General). Known acronyms (ICCPR, OPCAT, CRPD-OP, UNCLOS,
     Paris Agreement, ...) resolve directly; UNTS-only treaties in the
     built-in list (NPT, Geneva Conventions, NATO, Chicago Convention, ...)
     are reported with their volume/registration number. A hit gives an
     MTDSG ref, and so a status document.
  2. **No hit → live UNTS Online title search** over every treaty
     registered with the UN (bilaterals and treaties with other
     depositaries: tens of thousands). Hits are printed as
     `No title in the MTDSG index … Registered in the UNTS`, each with its
     registration number, dates, type and `untc.py unts-details <objid>`.
     A hit with `MTDSG <ref>` under it has a status document after all (the
     words asked for were not in its title as typed): use that ref. The
     others have none under that title; before telling the user that a
     multilateral treaty has no status document, look at its depositary with
     `unts-details`. One more case the script guards
     against: a treaty deposited with the Secretary-General *after* the
     index was built. So when a multilateral hit was concluded after the
     index date and the index is older than 70 days, `lookup` rebuilds the
     index first and reports the MTDSG entry if there is one. If it could
     not rebuild, the hit carries a `CAUTION` line: check its depositary
     with `unts-details` before telling the user it has no status
     document.
  3. **Both miss → the index is rebuilt** if older than 70 days (about a
     minute; this is the case of a treaty newly deposited with the
     Secretary-General and not yet in force, which is not yet registered
     in the UNTS), then searched again.
  4. **Still no hit → the Secretary-General's depositary notifications of
     the last six months** (about 3.5 s). A treaty deposited since the index
     was made shows up there from its first action (adoption, signature),
     before it is in the index or the UNTS. A hit is printed as `Not in the
     MTDSG index …, but in the Secretary-General's depositary
     notifications`, with its ref, its latest notification and
     `untc.py status <ref>`: use that ref from then on (`fetch` by name will
     not find it until the index has it).
  `NO MATCH` means none of these found it; it names the index date and
  says whether the notifications were searched (if their page could not
  be read, stderr says so: then a treaty deposited since the index date
  may be missing — tell the user).
  Any titles listed under it merely share a word. If stderr has a
  `COVERAGE WARNING` (the rebuild failed), tell the user that treaties
  deposited after that date may be missing — never present an old index's
  NO MATCH as "not deposited".
- `unts-search "<title>" [--words [--any]] [--limit N] [--json]` — the
  live UNTS Online title search on its own. Default: the exact phrase
  (the first 100 characters of it), falling back to all its words; exact
  title matches first. `--words` matches all words (`--any`: any word).
  At most 500 records per search; narrow the words if `record_count` says
  `500+`. Treaties are registered only once in force. Several hits can
  share a title (the Montreal Protocol amendments are all "Amendment to the
  Montreal Protocol …"): pick by conclusion date. Annexes, UN vehicle
  regulations and many amendments are registered under their parent
  agreement (an `A-` number), so the hit may be "Amendments to …" the
  instrument asked for.
- `unts-details <objid> | --reg N [--series II] [--participants]` — the
  UNTS record of a search hit, or of a registration number: registration
  number, title, place and date of conclusion, entry into force,
  depositary, authentic texts, publication format, UNTS volume and page,
  the text PDFs, the certificate of registration, and a ready
  `text --vol N --page P` command. `"mtdsg": true` means the depositary
  is the UN Secretary-General: the treaty has an MTDSG status document
  after all, so run `lookup "<title>"` for its ref and then `status`.
  `--participants` adds the actions registered with the UN (signature,
  ratification, accession, withdrawal …, with dates), for treaties with
  no status document; see step 6 for the caveat that goes with it.
- `status <ref> [--lang en|fr]` — download + parse the MTDSG status doc.
  Writes `meta.json` with title, place/date, entry into force,
  registration date + number, UNTS volume + page, signatories, parties,
  and the treaty's `details_url` on treaties.un.org. Two dates tell you
  how current it is: `status_date` is when the UN generated the status
  document (the date its participant list reflects), `fetched_utc` when
  this copy was downloaded. A cached status document older than 7 days
  is downloaded again; `--force` does it now.
- `text [<ref>] [--vol N --reg M | --vol N --page P] [--lang L] [--full]`
  — download the UNTS treaty text. With a ref, the volume/registration
  are read from the cached status doc (fetched first if needed). With
  `--page`, the cited page is mapped to a registration number from the
  running headers printed in the volume itself, with the parsed contents
  as a cross-check. Where the text layer has no page numbers (vols. 2173,
  2187, 2237, 2349 …), the page is worked out from the contents
  (`"via": "contents-offset"`); if that fails, or the volume has no such
  page, the command exits 1 rather than guess: find the registration number
  with `lookup` or in the status document, and use `--reg`. Falls back to slicing the full volume PDF when there
  is no per-treaty file (the output then says `"via": "volume-pdf"` and
  gives both the PDF page range and the `printed_pages` those pages
  carry). `--from-volume` slices the volume PDF even when a per-treaty
  file exists (see step 7).
  By default the text (`text_txt`) and the PDF (`text_pdf`) hold only the
  registration note and the text in `--lang`, including every instrument
  registered under the same number (the ICCPR's Optional Protocol). The
  other parts are left out: the other languages, the signatures, and the
  parties and reservations as they stood at registration. `parts` in the
  output lists every part with its PDF and printed pages and whether it
  was kept. `--lang` takes the UN languages as `en` (default), `fr`, `ar`,
  `zh`, `ru`, `es`, or any other language by its English name as `parts`
  shows it (`--lang norwegian`, `--lang dutch`). If the registration has
  no text in that language, the error lists the languages it has. `--full`
  gives the whole registration.
- `volume <N> [--search STR] [--json]` — list a UNTS volume's table of
  contents: registration number, first page, title (Annex A entries,
  i.e. later actions on earlier treaties, are flagged).
- `fetch <name-or-ref> [--no-text]` — combo: resolve a name (or accept a
  ref), grab the status doc, then the text. If a name fits several treaties
  equally well ("Vienna Convention", "Convention on Road Traffic") the
  command lists the candidates and exits; re-run with the ref. A convention
  whose title is part of the others' titles (its protocols) is taken.
- `show <ref> [--kind status|text] [--lang ..]` / `show --vol N --reg M`
  — print a previously cached extracted-text file.
- `index [--refresh]` — rebuild the chapter index (about 35 page
  fetches, 1–2 min). Not needed for normal use: the index (about 680
  treaties incl. optional protocols and all of chapter XI) is fetched from
  the skill's GitHub repository, where it is refreshed monthly, and built
  from treaties.un.org only when GitHub cannot be reached. It holds the
  chapter pages' lists plus the treaties those pages leave out (found in
  the full list of refs; their titles come from their status documents).

## Cache layout

```
~/.cache/untc/index.json                             # title -> ref index (from the repository, refreshed monthly)
~/.cache/untc/treaties/<chapter>/<ref>/meta.json     # parsed metadata (English; meta.fr.json for French)
~/.cache/untc/treaties/<chapter>/<ref>/status.en.pdf
~/.cache/untc/treaties/<chapter>/<ref>/status.en.txt
~/.cache/untc/treaties/<chapter>/<ref>/text.en.pdf     # per-treaty file as downloaded
~/.cache/untc/treaties/<chapter>/<ref>/text.en.txt     # registration note + English text
~/.cache/untc/treaties/<chapter>/<ref>/text.en.cut.pdf # the same pages as a PDF
~/.cache/untc/treaties/<chapter>/<ref>/text.full.txt   # --full (text.en.full.txt from a per-treaty file)
~/.cache/untc/unts/v<vol>-I-<reg>/text.en.*          # texts fetched by --vol/--reg or --page
~/.cache/untc/unts/volumes/v<vol>.pdf                # full volume PDFs (+ v<vol>.pages.json)
```

`status.en.txt` is the most useful file: the table of participants with
the signature and ratification/accession dates
(`Norway ....... 20 Mar 1968 13 Sep 1972`), followed by the full text of
every declaration, reservation and objection, organised by state, and the
numbered notes. A long name is split over two lines ("United States of" /
"America ....").

**Reading the table.** Get this right before saying who is a party:
- Two dates: signature, then consent. **One date without a letter is a
  signature only** (`China4,5,6 …… 5 Oct 1998` under the ICCPR: signed, not a
  party); one date with a letter is consent without signature.
- `a` accession, `d` succession, `A` acceptance, `AA` approval, no letter
  ratification. The head of the table prints the letters that treaty uses.
- **Square brackets: the state has withdrawn**, `[13 Jan 1999 ] [21 Sep 2004 ]`;
  the note has the dates.
- A small number after the name is a note at the end of the document
  (`Norway36`): withdrawn reservations, predecessor states, territorial
  extent. Read it.
- The table has no entry into force per state. `entry_into_force` in
  `meta.json` is the treaty's own; for a later party, work it out from the
  treaty's final clauses, or for Norway use `norges-traktater`.

`meta.json` holds the parsed bits. Read this first when answering quick
factual questions (parties count, entry into force, registration number)
to avoid re-reading the PDF text.

## MTDSG ref format

Refs are written exactly as UNTC writes them (the CLI also accepts
`iv-11b`, `IV.11.b` and normalises them):

| Form | Example | When used |
|---|---|---|
| `ROMAN-N` | `IV-4`, `XXIII-1` | Standard treaties |
| `ROMAN-N-x` | `IV-11-b`, `IV-9-b`, `XXVII-7-d` | Optional protocols and amendments (`a`, `b`, ... in adoption order — `IV-11-a` is an *amendment* to the CRC, the protocols are `IV-11-b/c/d`) |
| `ROMAN-L-N` | `XI-B-16`, `XI-A-1` | Chapter XI (transport) is split into sub-chapters A–E |
| `ROMAN-L-N-N` | `XI-B-16-1` | The UN vehicle Regulations annexed to the 1958 Agreement |

`status`, `text`, and `fetch` resolve refs directly from the
predictable `doc/Publication` URL — **no index needed** when the ref
is known. The index is only used for name-based `lookup` / `fetch`.

## Workflow guidance

1. **If the ref is already known** (e.g. "IV-4", "IV-11-b") call
   `status` or `fetch` directly.
2. **If only a name is given**, use `fetch "<name>"` or `lookup
   "<name>"`. Acronyms resolve through the alias table; other names
   through the MTDSG index. If `fetch` reports the name as ambiguous,
   pick the right ref from its candidate list.
3. **Prefer reading `meta.json` for factual questions** (parties count,
   entry into force, registration number) — it's already parsed.
4. **For "what reservations did $STATE make"** open
   `status.<lang>.txt` and find **every** heading of the state:
   `grep -niE '^norway'`. The headings are in capitals with note numbers
   attached (`FRANCE[fn 21][fn 22]`), so a search for the exact name misses them, and
   long names break over two lines ("UNITED KINGDOM OF GREAT BRITAIN AND
   NORTHERN" / "IRELAND[fn 43]"). A state can have several: reservations and
   declarations, objections, and sections of the treaty's own (for the
   ICCPR: article 41 declarations, derogations). Then read the numbered notes
   on the heading and on the state's row in the table: a withdrawn reservation
   may be recorded only there. "[See chapter IV.3.]" sends you to
   another status document (`status IV-3`): read that one too.
5. **For the actual treaty text** open `text_txt` from the output
   (`text.<lang>.txt`): the registration note and the text in that
   language, with a header naming the parts left out. Where English is
   not an authentic language (most bilaterals), the `en` file holds the
   authentic texts and the UN Secretariat's English translation; say that
   the English is a translation. Run `text` again with another `--lang`
   (`fr`, `es`, `norwegian`, …) or `--full` when the question needs another language
   version (comparing authentic texts, VCLT art. 33) or what was printed
   at registration: the signatures, or the parties and reservations as
   they stood then. Current parties and reservations come from the
   status doc (step 4), not from the volume.
   - **`warning` naming scanned pages:** in volumes printed from about
     2010 (vol. ~2400 on), the UN reproduces the authentic texts "as
     submitted for registration by a party", i.e. as scans of the copy
     the party sent; the CRPD's are among them. Their text
     layer holds only the running head, so `text_txt` lacks their text.
     Read those pages of `text_pdf` as images (Read with `pages`), tell
     the user the text came from a scan, and never fill a gap from
     memory.
   - **`not_published`:** the UN registered the treaty but did not print
     its text (article 12(2) of the GA regulations; "Limited Publication"
     in the record), so the volume holds only the registration note. Tell
     the user, and look for the text elsewhere, e.g. a party's own treaty
     series. **`partial_publication`:** parts (often long annexes) were
     left out of the printed text; say so when the question may turn on
     them.
   - **`record`:** `text` looks up the treaty's UNTS record first (cached
     7 days). Its authentic languages decide what is an authentic text
     and what a translation; its file list says which file to take: the
     per-treaty file, the registration's own file in the volume
     (`"via": "part-pdf"`, much smaller than the volume), or, for a
     volume not yet published, the UN's own file of the registration
     (`"via": "no-volume-pdf"`). That file numbers its own pages, so its
     `printed_pages` are not UNTS pages: cite the volume as not yet
     published. `record.related` lists later actions recorded against the
     treaty (protocols, amendments, corrections: `A-` numbers). If the
     record could not be reached, `record_error` says so and the text
     comes from the PDF alone.
6. **For a treaty with no MTDSG entry** (bilateral treaties, treaties
   with another depositary such as the NPT, NATO or the Geneva
   Conventions): there is no status doc, so parties and reservations must
   come from the depositary. `unts-details --reg N --participants` lists
   the actions registered with the UN, which is often the only list at
   hand. **It is not a status list, and you must say so whenever you use
   it:** an action is there only if the depositary or a party registered
   it with the UN, often years late and sometimes never, so it can be
   incomplete or out of date, and it holds no reservations or
   declarations. Pass on `participants_caveat` from the output, name the
   depositary, and point to its own record for anything that matters
   (e.g. whether a state is bound today). The text is still in the UNTS, and is often
   the best source for it: use `fetch NPT` / `fetch NATO` for the
   built-in ones; otherwise `lookup "<title>"` (or `unts-search`) finds
   it by title, `unts-details <objid>` gives volume and page, and
   `text --vol N --page P` the text. With a citation, go straight to
   `text --vol N --page P`, or `volume N --search ...` to find the
   registration number. For a Norwegian bilateral, norges-traktater's
   metadata often carries the UNTS citation.
7. **Check the pages you were given before quoting a sliced text.** The
   output of `text` carries `instruments_note` when the text holds
   several instruments under one number (IV-5: the whole Covenant comes
   before the Optional Protocol, so "article 5" is there twice), `printed_pages` — the folios the slice
   actually holds — and `resolved_from.entry` when a `--page` citation
   was mapped to a registration number. If either carries a `warning`,
   or the printed pages do not contain the page cited, the contents of
   that volume were mis-parsed: run `volume N --search <title words>`
   and confirm the registration number before reading. The early volumes
   are OCR'd, and their contents page column is the first thing to go.
   `printed_pages` does not catch a page that is present but cropped:
   some per-treaty PDFs have a page shorter than the rest, with text cut
   off (the NATO treaty's p. 246 loses the second paragraph of Article
   5). `text` then returns `short_pages` and a `warning`; re-run with
   `--from-volume` and quote the named printed page from that slice.
8. **If a download fails**, the CLI says whether the status doc, the
   per-treaty file or the whole volume is missing. The newest volumes
   (e.g. vol. 3370, the TPNW) are not yet published as PDFs; `text` then
   takes the UN's own file of the registration from the record, and only
   if there is none does the error give the treaty's details page, where
   the certified true copy is linked. Never reconstruct treaty text from
   memory.

## Zotero-ready treaties

For "Zotero-ready", "Zotero RDF for the ICCPR", "add the VCLT to my Zotero
library": read [`zotero-ready.md`](zotero-ready.md) first.
`scripts/zotero_treaty.py <ref> --out DIR` (or `--objid <id>` for a treaty
not deposited with the Secretary-General) writes the treaty as a Zotero
statute item (`.rdf` + the English UNTS text as `.pdf`). With the Zoteus
tools (`zotero_*`), the item can go straight into the library instead. **If
the item ends up without its PDF, tell the user** (`zotero-ready.md`, "When
the PDF is not attached").

## Citation

Always cite the source URL UNTC uses. `status` and `text` both write
their `source_url` into the JSON output. Format:

> *MTDSG status as of [status_date], UN Treaty Collection, [source_url]*
>
> *UNTS [volume] p. [page], registration No. [reg], [source_url]*

For a status, use `status_date` from the JSON, not today's date: the participant list
is only as current as the document the UN last generated. If the
question turns on a very recent ratification, run `status <ref> --force`
and check the treaty's `details_url` page as well.

For a text cut from a volume PDF, cite the volume PDF URL and the
printed page — `printed_pages` in the output, or the running header on
the page you quote — not the PDF page index. Do not take the page from
the parsed contents alone; in the OCR'd early volumes that column is
unreliable.

## Out of scope

- Depositary notifications (CN feed) and structured JSON extraction of
  the parties table / reservations — the status text has them and is
  greppable.
- League of Nations Treaty Series (LNTS) and the "filed and recorded"
  series II are not indexed; `text --series II --vol --reg` builds the
  URL if you have the numbers.
- Council of Europe treaties (use `ets`), EU law (`eurlex`), ICJ
  jurisdiction declarations (`icj`).
