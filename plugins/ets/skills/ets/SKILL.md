---
name: ets
description: |
  Retrieve Council of Europe (CoE) treaty documents — ETS (1–193)
  and CETS (194+). Fetches: (a)
  treaty text PDF; (b) Explanatory Report; (c) signatures/
  ratifications per state; (d) declarations and reservations per
  state. Trigger on: CoE convention name or acronym (ECHR, CPT,
  Istanbul Convention, Lanzarote Convention, Cybercrime/Budapest
  Convention, Oviedo Convention, Bern Convention, Anti-Doping,
  Macolin, Convention 108, Faro Convention, Warsaw Convention, FCNM,
  Tromsø Convention, European Social Charter); CETS/ETS number ("ETS No. 5",
  "CETS 210", "treaty 185"); asks like what
  reservations did [state] make to, list parties to, when did
  [treaty] enter into force,  add it to
  Zotero (RDF or Zoteus). Do NOT
  trigger for: ECtHR case law (hudoc) or its execution (hudoc-exec); EU law/GDPR/
  directives (use eurlex); UN-deposited treaties (ICCPR, CEDAW, Rome
  Statute, UNCLOS — use untc); Norwegian law (lovdata-api); WIPO/WTO; UN resolutions (un-doc); reports of monitoring bodies (coe-monitoring).
---

# Council of Europe Treaty Office (ETS / CETS) skill

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

This skill talks to the Treaty Office's React-portlet backend at
`conventions-ws.coe.int` — the same JSON API the public site
[`coe.int/en/web/conventions/full-list`](https://www.coe.int/en/web/conventions/full-list)
uses behind the scenes. Per treaty it can pull:

1. **Treaty text** — the authoritative PDF on `rm.coe.int`.
2. **Explanatory Report** — the rapporteur's report; cited as
   quasi-travaux préparatoires for CoE conventions.
3. **Chart of signatures and ratifications** — JSON table with date
   of signature, ratification/accession, entry-into-force, denunciation
   and suspension per state, per organisation.
4. **Declarations and reservations** — full text of each declaration,
   reservation, derogation, denunciation, withdrawal, and territorial
   application, organised by state.

## When to use

Trigger this skill whenever the user wants any of:

- The text of an ETS/CETS convention or one of its protocols
- The list of states parties / signatories to a CoE treaty
- A specific state's reservations or declarations under a CoE treaty
- Dates of signature, ratification, accession, entry into force,
  denunciation
- The Explanatory Report for a CoE convention
- The CETS number when given a name (or vice versa)

A name (ECHR, Istanbul Convention, CPT, Cybercrime/Budapest), a
number (ETS 5, CETS 210), or any verb like *fetch / pull / give me
the text of / what reservations did $STATE make to / what's the
status of / who's signed* is a trigger.

## Mental model

Every CoE treaty has a 3-digit CETS number (`001`–`???`). The Treaty
Office exposes a stable JSON API; the public site is a thin React
portlet on top. The backend lives at:

```
https://conventions-ws.coe.int/WS_LFRConventions/
```

A static API token (harvested from the public page source) is
required as the `token:` HTTP header. The CLI handles that for you.

The four artefacts the skill caches:

```
text          POST api/traites/search       (entire index — gives PDF URLs)
              + GET rm.coe.int/<hash>       (treaty text PDF)
report        + GET rm.coe.int/<hash>       (Explanatory Report PDF)
signatures    GET  api/signatures?NumSte=NNN
declarations  GET  api/conventions/getDeclarations?numSte=NNN&codeNature=0
```

The PDF URLs come straight out of the master `search` response, so
once `index.json` is cached every download is one HTTP hop on
`rm.coe.int`.

## Where each step runs

| Step | Runs in |
|---|---|
| Index, text, report, signatures, declarations (`scripts/coe.py`) | cloud sandbox (`Bash`) |
| Reading the extracted text, quoting | cloud sandbox (`Bash`) |

Cowork runs in the cloud: `Bash` has Anthropic's IP, not the user's; only the browser pane is
sure to have the user's IP and logins. `conventions-ws.coe.int` and `rm.coe.int` have worked from the cloud so far; if
it answers 403/405 from `Bash`, tell the user "This source is blocked from Anthropic's cloud" rather than retrying.

**Any other non-zero exit (usually 1):** read the script's stderr — never
send it to `/dev/null` — and run the same command once more before reporting;
a passing network error looks the same as a real one.

**Exit code 7, `TREATY OFFICE DATA SERVICE UNAVAILABLE`:** an outage on the Council of Europe's side. The data
service redirects to the coe.int portal (seen 2026-10-07 from every IP), and coe.int's own treaty pages, which use
the same service, stay on "Loading..." then. It is not an IP block: tell the user the Treaty Office's data service
is down and to try later. If it stays down, check whether it has moved: the treaty pages under
`coe.int/en/web/conventions/` (e.g. Full list) set `window.conventions_api_url` and `conventions_api_key`; a new
value there means `API_BASE`/`API_TOKEN` in `scripts/coe.py` must be updated. Cached treaties still work. For Norway's own status, `norges-traktater` is an alternative; for treaties
deposited with the UN, `untc`.

## How to use

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/ets}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/ets/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

The skill is a single self-contained CLI: `scripts/coe.py`. Run it
via `python3` from this skill directory (`{SKILL_DIR}`, above). Every command prints the
absolute paths of the files it wrote — read those rather than
guessing the cache location.

Concrete invocations:

| User says | Run |
|---|---|
| "get me the ECHR" / "fetch the European Convention on Human Rights" | `python3 scripts/coe.py fetch ECHR` |
| "pull CETS 210" / "Istanbul Convention text" | `python3 scripts/coe.py fetch 210` |
| "what reservations did Türkiye make to the ECHR?" | `python3 scripts/coe.py declarations 005 --state Türkiye` (the state's English name; also on `signatures`) |
| "ratification status of the Cybercrime Convention" | `python3 scripts/coe.py signatures 185` |
| "Explanatory Report to the Lanzarote Convention" | `python3 scripts/coe.py report 201` |
| "I just want the text of CETS 108" | `python3 scripts/coe.py text 108` |
| "list everything we have on the Anti-Doping Convention" | `python3 scripts/coe.py fetch 135` |
| "search the index for 'data protection'" | `python3 scripts/coe.py lookup 'data protection'` |

Available subcommands (`python3 scripts/coe.py --help` shows all):

- `index [--refresh]` — the full index of all CoE treaties (~230
  records). It is fetched live on the first lookup in a session (one
  POST; nothing ships with the skill), refreshed when more than 7 days
  old, and once more whenever a number or a name matches nothing, so new
  treaties are always found. `--refresh` forces it. If a refresh fails, stderr has a
  `COVERAGE WARNING` naming the index used: tell the user that treaties
  added after it may be missing. Signatures, ratifications and
  declarations are always fetched live.
- `lookup <query>` — fuzzy-search the cached index by name or number.
- `text <ref>` — download + extract the treaty text (PDF, or HTML
  for the few translations that rm.coe.int publishes as web pages).
  A cached document is reused only while the index still points to
  the same URL; when the Treaty Office publishes a new PDF (e.g. a
  consolidated text after an amending protocol) it is downloaded
  again. The same holds for `report`.
- `report <ref>` — download + extract the Explanatory Report.
- `signatures <ref>` — fetch + flatten the signature/ratification
  table to plain text.
- A `closed` field in the output: nobody can join this protocol any more
  (ECHR Protocols 9 and 11). Tell the user, and read the treaty it amended.
- `declarations <ref>` — fetch + flatten the declarations and
  reservations to plain text.
- `fetch <ref-or-name>` — combo: resolve a name to a number, then
  download all four artefacts. Use this whenever the user gives just
  a name or a single number.
- `show <ref> --kind text|report|signatures|declarations|meta` —
  cat a previously cached extracted-text file.

`<ref>` accepts: a 1–3 digit CETS number (`5`, `005`, `210`; `12A`), a
prefixed form (`ETS 5`, `CETS 210`, `treaty 185`), an alias
(`ECHR`, `ECHR Protocol 1`, `Istanbul`, `Cybercrime`, `Convention 108`,
`FCNM`, `Tromsø`, …), or a title or common name in English or French, whole
or in part. A name that fits several treaties is not guessed at: the command
lists them and exits 1; run it again with the right number. If a name fits a
convention and its protocols, the convention is taken and stderr lists the
protocols. Check the `title` in the output against what the user asked for.

"Warsaw Convention" resolves to CETS 198 (money laundering and
financing of terrorism), as the Council of Europe uses the name, with
a note on stderr: CETS 196 (Prevention of Terrorism) and CETS 197
(Trafficking in Human Beings) were opened in Warsaw the same day. If
the user's context points to one of those, use its number.

GRECO (the Group of States against Corruption) is set up by a partial
agreement, not a convention, so there is no GRECO treaty text here.
The skill can fetch the conventions GRECO monitors: the Criminal Law
Convention on Corruption (173), its Additional Protocol (191) and the
Civil Law Convention on Corruption (174).

The reports of the monitoring bodies are not here either (CPT, ECRI, GRECO, GRETA,
GREVIO, minorities, languages, the European Committee of Social Rights): use the
`coe-monitoring` skill, if installed, or say so. Give the convention (126 for
the CPT) only if that is what the user wants. The Venice Commission's opinions and
the Committee of Ministers' recommendations are in the `coe-docs` skill.

## Cache layout

The skill folder is usually read-only (installed as a plugin), so
nothing is written there. The cache lives in a user directory:
`$ETS_CACHE_DIR` if set, otherwise `~/.cache/ets`. Every command
prints the absolute paths of the files it wrote; `show` prints a
cached text file to stdout so you never need the path at all. Files
are UTF-8 and written atomically, so an interrupted download never
leaves a truncated file behind that later looks cached.

```
<cache>/index.json                              # entire treaty list (fetched live on first use)
<cache>/treaties/<NNN>/meta.json                # promoted-fields meta
<cache>/treaties/<NNN>/text.en.pdf              # or text.<lang>.html when only a web page exists
<cache>/treaties/<NNN>/text.en.txt              # extracted plain text
<cache>/treaties/<NNN>/text.en.url              # the URL it came from (re-downloaded when the index changes)
<cache>/treaties/<NNN>/report.en.pdf
<cache>/treaties/<NNN>/report.en.txt
<cache>/treaties/<NNN>/signatures.en.json       # raw API response
<cache>/treaties/<NNN>/signatures.en.txt        # flattened, grep-friendly
<cache>/treaties/<NNN>/declarations.en.json
<cache>/treaties/<NNN>/declarations.en.txt
```

Text taken from HTML (declarations, and treaty texts that exist only as a
web page) keeps the source's emphasis as `*italic*` and `**bold**`; it is
part of the text, so keep it in quotations. A plain `grep` for a phrase can
miss it across a marker: grep for a single word or the state name.

`signatures.en.txt` is a plain table. Each row carries the dates
plus a small flag tag — `R` (state has filed reservations), `D`
(declarations), `O` (objections to other states' reservations),
`T` (territorial application), `C` (communications), `A` (authorities):

```
=== Member states ===
  Albania                                  [D ] sig=1995-07-13 rat=1996-10-02 eif=1996-10-02
  Austria                                  [RD] sig=1957-12-13 rat=1958-09-03 eif=1958-09-03
  Greece                                   [RD] sig=1950-11-28 rat=1974-11-28 eif=1974-11-28
      note (Greece): Ratification 28/03/1953 - Denunciation with effect on 13/06/1970.
  …
```

- `rat=` ratification (or acceptance or approval), `acc=` accession, `succ=`
  succession, `def.sig=` signature without reservation as to ratification.
  The last three are our reading of the Treaty Office's codes a, su and s;
  its own legend has not been checked. Another code is printed as it is,
  e.g. `sig(r)=`.
- `eif=` entry into force **for that state**.
- `end=` the day the state ceased to be a party, `end-notified=` the date
  recorded for the notice. The reason need not be a denunciation: Russia's exclusion
  from the ECHR is recorded the same way. The note says which.
- `note (…)`: the Treaty Office's own footnote to the row: earlier periods as
  a party, dates taken over from a predecessor state, suspended signatures,
  why a state ceased to be a party. **Read it and pass on what it says.**
- `[not in force for it yet]`, `[no longer a party]`, `(no action)`: worked
  out from the dates on the day of the run. `(no action)` is a state listed
  without any date, e.g. one only invited to accede.

The command's JSON has `counts_today`: `parties`, `consented` (not in force
for them yet), `signed_only`, `former`, `no_action`.

`declarations.en.txt` groups every declaration / reservation /
derogation / withdrawal under its state, with article number and
effective date:

```
=== Albania ===
  [Declaration] art. Ex-25  effect=1996-10-02  until=1998-10-31
      The Republic of Albania declares that it recognizes the competence …
```

`until=` is the end of its effect, whatever the reason: withdrawal, expiry,
renewal in a new entry, or an amending protocol. Read the text (and the
state's next entry) before calling a declaration withdrawn.
`[reworded later …]` marks a text that was modified after `effect=`: give the
date of the modification, which stands in the text's first line, too.

`meta.json` holds the promoted-fields summary (`Numero_traite`,
`Libelle_titre_ENG`, `Date_ste`, `Date_vigueur_ste`, the four PDF
URLs, the `coe.int` source URL). Read this first when answering
quick factual questions to avoid re-parsing the index.

## Workflow guidance

1. **Always start with `fetch` or `lookup`** when the user gives a
   name. If a CETS number is already given, `text` / `signatures` /
   `declarations` resolve it directly — no `lookup` needed.
2. **Prefer reading `meta.json`** for the treaty's own entry-into-force
   date, treaty parent, UN registration number — they're already parsed.
   The place of signature is only a code there; read it at the end of the text.
3. **For "what reservations did $STATE make to $TREATY"** open
   `declarations.en.txt` and search for the state name. Every entry
   under each state heading is one declaration with the articles it
   relates to and its effective dates.
4. **For "is $STATE a party to $TREATY"** open `signatures.en.txt`
   and read the state's row with its note. It is a party today if `eif=`
   is past and there is no past `end=`. Only `sig=` means signed, not
   ratified (and the note may say the signature is suspended). For a past
   date, compare that date with `eif=` and `end=`, and check the note for
   an earlier period as a party.
5. **Some treaties have no Explanatory Report** (mostly the older
   ETS conventions). `report` will print a warning and exit
   gracefully — don't treat that as a failure.
6. **Languages.** The `--lang` flag accepts `en|fr|de|it|ru`. Most
   CoE PDFs are published EN+FR; some conventions also have DE/IT/RU
   versions, which are usually *non-official* translations and are
   sometimes served as HTML pages rather than PDFs (the CLI handles
   both and reports `"format": "pdf"` or `"html"`). If the requested
   language does not exist the CLI says so on stderr, falls back to
   English and names the files `*.en.*` — so a `text.de.txt` never
   silently contains English. Only EN and FR are authentic texts;
   quote those for anything that turns on wording.

## Zotero-ready treaties

For "Zotero-ready", "Zotero RDF for the ECHR", "add CETS 210 to my Zotero
library": read [`zotero-ready.md`](zotero-ready.md) first.
`scripts/zotero_treaty.py <ref> --out DIR` writes the treaty as a Zotero
statute item (`.rdf` + the English text as `.pdf`). With the Zoteus tools
(`zotero_*`), the item can go straight into the library instead. **If the
item ends up without its PDF, tell the user** (`zotero-ready.md`, "When the
PDF is not attached").

## Citation

Always cite the Treaty Office source URL. The CLI writes
`source_url` into every JSON output. Format:

> *Council of Europe Treaty Office, [Title], CETS No. [number]*
> *Treaty status as of [today]: [signatures-source-url]*
> *Reservations and Declarations: [declarations-source-url]*

Per-document URL templates (the CLI fills these in):

```
Detail page:   https://www.coe.int/en/web/conventions/full-list?module=treaty-detail&treatynum=NNN
Signatures:    https://www.coe.int/en/web/conventions/full-list?module=signatures-by-treaty&treatynum=NNN
Declarations:  https://www.coe.int/en/web/conventions/full-list?module=declarations-by-treaty&numSte=NNN
Treaty PDF:    https://rm.coe.int/<hash>     (recorded in meta.json as Lien_pdf_traite_ENG)
```
