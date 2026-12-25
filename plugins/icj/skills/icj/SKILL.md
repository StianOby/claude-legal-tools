---
name: icj
description: |
  Use whenever the user needs ICJ or PCIJ material — case law, advisory opinions,
  jurisdictional facts, optional-clause declarations, or treaty bases. Triggers
  include named cases (Nicaragua, Lotus, Chorzów, Whaling, Bosnia Genocide, Israeli
  Wall, Chagos, etc.); ICJ case numbers or PCIJ series codes; Article 36(2) optional
  clause, compulsory jurisdiction, reservations, reciprocity; questions like "could
  state A bring B before the ICJ", "find the PCIJ Lotus judgment", "hva sa ICJ i
  Whaling-saken". Use even when the Court isn't named: if answering requires an ICJ
  or PCIJ judgment or jurisdictional text, this is the right tool. Prefer over
  training-data recall — declarations change and only icj-cij.org is authoritative.
  Do NOT use for: ECtHR/Strasbourg (hudoc); CJEU/EU law (eurlex); Norwegian domestic
  law (lovdata-api); Council of Europe treaties (ets); UN treaty status (untc); EFTA Court (efta-court); ITLOS (itlos); arbitration (pca, icsid, unriaa). Pleadings and verbatim records are out of scope.
---

# ICJ — International Court of Justice

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

This skill talks to `icj-cij.org` to find and retrieve ICJ and PCIJ case law, jurisdictional facts, and optional-clause declarations. It uses a small Python CLI that scrapes the site and caches the slow-changing parts on disk.

---

## What this skill covers

| Question type | Examples |
|---|---|
| **Case law lookup** | "what did the Court say in Nicaragua", "list pending cases", "find the PCIJ Lotus judgment" |
| **Jurisdictional analysis** | "could state A bring state B to the ICJ", "which states accept compulsory jurisdiction", "which agencies can request advisory opinions" |
| **Declaration text** | verbatim text of a state's Article 36(2) declaration, comparing reservations, checking whether a particular dispute is covered |

Pleadings, written observations, and verbatim records of hearings are deliberately **out of scope**.

---

## Where each step runs

| Step | Runs in |
|---|---|
| Cases, PCIJ, jurisdiction pages, declaration texts (`scripts/icj.py`) | cloud sandbox (`Bash`) |
| Reading the extracted text, quoting | cloud sandbox (`Bash`) |
| Judgment/opinion texts and PDFs up to 16 October 2023, all PCIJ (`corpus`) | cloud sandbox (`Bash`) |
| Later judgment/opinion PDFs (Cloudflare blocks every script) | the user's download (see **Fetching judgments**) |

Cowork runs in the cloud: `Bash` has Anthropic's IP, not the user's; only the browser pane is
sure to have the user's IP and logins. `icj-cij.org` sometimes
resets connections from the cloud: try once more, then use the `corpus` commands or the browser pane (see **Fetching judgments**).
If a page is needed that neither has, tell the user "This source is blocked from Anthropic's cloud".

**When a script fails, tell the user**, also when another route then gave the answer: the
site may have changed, and the maintainer can only fix what gets reported. This covers a reset, a
timeout, any other error, and a result that is clearly wrong (an empty case list, a state missing that the
site shows). Answer the question first, then add a short note at the end, once per session for the same error:

- the command that failed and the error line as printed (it ends with the skill's version), and today's date;
- which route you used instead, and whether the page opened in the browser pane: if it did, the fault is in the script or in the cloud's access, not the site;
- that it can be reported at https://github.com/StianOby/claude-legal-tools/issues, which is public, so nothing about the user's own work belongs there. Do not file the report yourself.

## Setup

All scripts live in `scripts/`. They are plain Python 3 (3.9+) using only the standard library — no packages to install. Run them from the skill directory (`{SKILL_DIR}`).

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/icj}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/icj/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

The CLI entry point is `scripts/icj.py`. Run `python3 scripts/icj.py --help` for the subcommand list. Cached data lives in `~/.cache/icj/` (override with `$ICJ_CACHE_DIR`) and is created on first use; the cache is never written inside the skill folder.

## Cache and freshness

Jurisdiction pages (the seven listed below) and the per-state declaration texts change over time as states deposit new declarations, terminate them, or amend reservations. The skill keeps a local cache and offers explicit freshness controls so you don't silently serve stale answers:

- `python3 scripts/icj.py status` — for every cached jurisdiction and declaration page: when it was last fetched, the server's `Last-Modified` header (if any), and whether a HEAD request now reports it as changed. Then one line on the other cached pages (case lists, case pages, PCIJ pages).
- `python3 scripts/icj.py refresh` — re-fetch the jurisdiction and declaration pages that have changed. `refresh --all` re-fetches every cached page, case pages included.
- Jurisdiction and declaration pages are cached for 14 days, then re-fetched on the next read.
- Case lists (`list-of-all-cases`, `pending-cases`, `decisions`) and case pages are cached for **one day**, so a new order in a pending case, or a case moving from pending to concluded, shows up the next day. For something from today, pass `--force-refresh`.

When the user asks a question that hinges on the *current* state of jurisdiction (e.g., "does Iceland still accept compulsory jurisdiction"), run the command itself with `--force-refresh` before answering: the Court's server gives no dates, so `status` shows such pages as `UNKNOWN` and cannot tell whether they have changed. If the site cannot be reached from `Bash` (a reset or a timeout), do not retry: open the page in the browser pane and read the current position there (`https://www.icj-cij.org/declarations/<the Court's country code>` for one state's declaration, `/declarations` for the list, `/states-entitled-to-appear`, `/treaties`), and tell the user that the script failed (see **When a script fails, tell the user**). If the browser fails too, say that the current position could not be checked; never give a cached copy as the current position without its fetch date, and never answer from memory. When the question is about historical facts (e.g., what the Lotus judgment said), the cache age does not matter — case-law PDFs at `icj-cij.org` are immutable.

## Subcommands

The CLI groups functionality by data type. Each subcommand prints either machine-friendly JSON (with `--json`) or a short human-readable summary. PDFs are referenced by URL. Direct HTTP download of icj-cij.org PDFs is blocked by Cloudflare — see **Fetching judgments** below for how to read them anyway.

### `cases` — ICJ contentious + advisory cases

- `cases list [--pending] [--year YYYY] [--country "Norway"] [--advisory] [--contentious]` — list the Court's cases. The site's `list-of-all-cases` page holds only *concluded* cases (with years and type); pending cases live on `pending-cases` with title only. The default merges both (pending entries carry `"pending": true`, blank years, and a case type inferred from the title); `--pending` shows only the pending ones. Because they have no year, `--year` leaves them out, and says how many.
- `cases show <case_id>` — show a case: title and links to all judgments / orders / advisory opinions / summaries / press releases / institution documents, grouped by section. The documents are read from the per-section subpages (`/case/<N>/orders`, `/judgments`, `/press-releases`, `/institution-proceedings`, `/summaries`, `/other-documents`, and for advisory cases `/request-advisory-opinion`, `/advisory-opinions`) — the case page itself only lists "latest developments". **Pleadings and oral proceedings are intentionally omitted** unless you pass `--include-pleadings` (see "Out of scope" below).
- `cases recent [--limit N]` — the latest decisions across all cases (mirrors the `/decisions` page).
- `cases search "query"` — word search over case titles: every word must start a word of the title, in any order, ignoring accents and case, so `"Bosnia Genocide"`, `"Ukraine v. Russia"` (Russian Federation), `"Gabcikovo"` and `"Nicaragua v. USA"` all work. Common nicknames whose words are not in the title (`"Israeli Wall"`, `"Tehran hostages"`, `"Yerodia"`, `"Rohingya"`, `"Bakassi"`, `"Cumaraswamy"`, `"Mortished"`, `"Habré"`, `"Nicaragua"` for Military and Paramilitary Activities) put that case first. `CERD` is read as "racial discrimination", and "Yugoslavia" falls back to "Serbia and Montenegro", the name the Court now uses in those titles. Word order is ignored, so "USA v Iran" lists every United States/Iran case — check the parties in the title. PCIJ cases (Lotus, Chorzów) are not here — use `pcij list`.

### `pcij` — Permanent Court of International Justice (1922-1946)

- `pcij list [--series a|b|ab]` — list PCIJ cases in Series A (Judgments 1923-1930), Series B (Advisory Opinions 1923-1930), or Series A/B (from 1931). Default: all three.
- `pcij show <code or name>` — show a PCIJ case (e.g. `A10` or `lotus`, `B04` for Nationality Decrees in Tunis and Morocco, `A/B53` for Eastern Greenland). Lists judgment, dissenting opinions, declarations, orders, annexes — each with its PDF URL.

PCIJ Series C (pleadings/oral arguments), Series D (organisational acts), Series E (annual reports) and Series F (indexes) are listed in `references/pcij-series.md` for completeness but are not exposed as commands — the same hearing-documents-out-of-scope rule applies.

### `corpus` — judgment texts and PDFs (ICJ to 16 October 2023, PCIJ)

- `corpus search "<words>"` — find a case number without the Court's site: the parties (`"Nicaragua Colombia"`), words of the corpora's short case names (`"Corfu"`, `"Lotus"`; not the full titles), or the nicknames `cases search` knows (`"Israeli Wall"`).
- `corpus list <case>` — the judgments, orders, advisory opinions and appended opinions of one case, with their ids. `<case>` is an ICJ case number (`70`) or a PCIJ code (`A10`, `A/B53`).
- `corpus fetch <id or PDF URL> [...] [--opinions] [--pdf] [--lang fr] [--out <folder>]` — save documents as text, or with `--pdf` as the Court's own PDF. Takes the ids from `corpus list`, or the `icj-cij.org` PDF URLs that `cases show` prints. `--opinions` also saves every declaration and opinion appended to the decision.

See **Fetching judgments** for when and how to use it.

### `jurisdiction` — the seven jurisdictional pages

- `jurisdiction states [--with-declaration]` — the table of all 193 UN members plus historical entries, with admission date and (where applicable) the date their Article 36(2) declaration was deposited. `--with-declaration` keeps only the states that have one. For states that are not UN members, use `non-un` and `non-parties`. Source: `/states-entitled-to-appear`.
- `jurisdiction non-un` — text of `/states-not-members` (states that became party to the Statute without being UN members).
- `jurisdiction non-parties` — text of `/states-not-parties` (states not party to the Statute to which the Court may be open under Art. 35(2) and SC Resolution 9 (1946)).
- `jurisdiction basis` — text of `/basis-of-jurisdiction` (the Court's own description of how jurisdiction can be founded: special agreement, treaty clause, optional clause, forum prorogatum, Article 35).
- `jurisdiction treaties [--year YYYY] [--search QUERY]` — the table of treaties that confer jurisdiction on the Court (year, date, place, title and clause, contracting parties). `--search` matches title and parties; note the page lists treaties *notified to the Registry*, so a compromissory clause may be missing — check the convention itself via `untc` or `ets`. A search for a State finds bilateral treaties only: multilateral ones are listed without their parties (`--search Multilateral`).
- `jurisdiction organs` — text of `/organs-agencies-authorized` (UN organs and specialized agencies entitled to request advisory opinions, with the list of opinions each has requested).

### `declarations` — Article 36(2) optional-clause declarations

- `declarations list` — every state currently shown on `/declarations`, with the Court's own country code and date of deposit.
- `declarations show <state>` — full text of one state's declaration. `<state>` may be the Court's country code (`no`, `fi`, `gb`; mostly the ISO-2 code, but `cg` is the DR Congo) or a unique name prefix (`Norway`, `United Kingdom`). Prefer the name.
- `declarations compare <state1> <state2> [<stateN> ...]` — print the texts side by side. Useful for deciding whether two states' declarations would intersect over a given subject matter (see workflow below).

## Workflow: "Could states X and Y litigate dispute Z at the ICJ?"

This is the headline use case the user described — e.g. *would Norway's and Finland's Article 36(2) declarations allow an ICJ case concerning a territorial dispute between them*. The analysis has a fixed shape:

1. **Confirm both states are parties to the Statute.** Run `jurisdiction states` and check both are listed (all UN members are; otherwise check `non-un` or `non-parties`).
2. **Confirm both have made a declaration under Article 36(2).** Run `declarations list` — if either is missing, compulsory jurisdiction under the optional clause is unavailable and you must look for a treaty basis (`jurisdiction treaties`) or special agreement (`jurisdiction basis`).
3. **Pull both texts.** `declarations compare no fi`. Read the full text — the date the declaration came into force, its duration / termination clause, and crucially the *reservations*.
4. **Apply reciprocity.** Under Article 36(2) and the Court's case law (Norwegian Loans, Interhandel), each state can invoke the other's reservations against it. So a dispute is covered by the optional clause only if it falls outside *both* states' reservations. Reciprocity covers scope and substance, not the formal conditions of a declaration's creation, duration or extinction (*Nicaragua*, 1984, para. 62).
5. **Map reservations to the dispute.** Common reservation categories: disputes covered by another method of settlement; disputes arising before a date X; disputes with members of the Commonwealth; disputes concerning the law of the sea (e.g. Norway and Iceland, which apply the UNCLOS limits and their own UNCLOS declarations to such disputes: read those too, with `itlos`); disputes concerning national defence or military activities; disputes that the state notifies in advance.
6. **Conclude.** Either the dispute fits within both declarations (compulsory jurisdiction available); or it does not, in which case the parties would need a special agreement or another jurisdictional treaty.

Always quote the relevant reservation language verbatim from the declaration text — paraphrasing reservations changes their legal effect. The text keeps the Court's emphasis as `*italic*` and `**bold**` (e.g. "*ipso facto*"); it is part of the text, so keep it in quotations. A plain `grep` for a phrase can miss it across a marker: grep for a single word.

## How to ground answers

When answering substantive questions:

- For **case law**, link to the official PDF on `icj-cij.org` (the URLs returned by `cases show` / `pcij show` are the canonical ones). To read or quote a judgment, follow **Fetching judgments** below.
- For **jurisdictional facts**, cite the page name (e.g. "States entitled to appear before the Court") and the date the cache was last refreshed. Always check `status` first if the user's question is about the current legal position.
- For **declarations**, quote the deposit date and the relevant clause exactly as it appears in the cached text. The skill stores the canonical English version published by the Court.

## Fetching judgments

Which route depends on the decision's date:

- **ICJ decisions up to 16 October 2023, and all PCIJ decisions:** the `corpus` commands. No browser and no user action needed.
- **Later ICJ decisions:** **From the Court's site** below. Do not look for third-party copies.

If `corpus` fails (a document is missing, or Zenodo cannot be reached after the script's own retries), use **From the Court's site** for that decision too.

### From the corpora

The open research corpora CD-ICJ and CD-PCIJ (Seán Fobbe, on Zenodo, CC0) hold the Court's own documents. The script reads only the document asked for, not the whole archive; it takes from a few seconds to half a minute. The first command of a session also reads the corpus index from Zenodo, which can take several minutes when Zenodo is slow: give it a long timeout (170 s), and if it is cut off, run the same command again before turning to another route.

These commands do not need `icj-cij.org`. If the other commands fail because the site resets connections, do not retry them: find the case with `corpus search`, and for a case that began later, open `https://www.icj-cij.org/pending-cases` or `/list-of-all-cases` in the internal browser. Do not take a case number from memory without checking it against one of these.

```bash
python3 {SKILL_DIR}/scripts/icj.py corpus list 70
python3 {SKILL_DIR}/scripts/icj.py corpus fetch 070-19860627-JUD-01-00 --out /tmp/icj
```

- In an id, the last number is the document: `00` is the decision itself, `01`, `02` … the appended declarations and opinions. The list does not name their authors. To find out who wrote what, run `corpus fetch <id ending in 00> --opinions`: the `begins:` line for each one shows its heading. A few declarations are printed inside the decision itself and are not listed (Judge Hackworth's in *Fisheries*, 1951, stands at the end of the judgment).
- A case often has several judgments and orders. Pick by date, and check it against what the user cites.
- `corpus list` shows nothing after 16 October 2023. For a case still pending then, check `cases show` for later decisions before saying what the Court decided.
- **The text** of scanned decisions (ICJ up to 2004, PCIJ) is machine-read: good, but single characters can be wrong, and it cannot show italics. Before giving a verbatim quotation from one, or calling a user's quotation wrong, check the passage in the PDF (`--pdf`; render the page with `pdftoppm -r 100 -png -f <p> -l <p>` and read the image). Emphasis can only be checked there too.
- **Finding a passage:** lines are broken as printed and words can be hyphenated across them, so `grep` for a short phrase or a paragraph number (`grep -n "^ *176\."`).
- **Page pinpoints:** use the page number in the header at the top of the page ("92 MILITARY AND PARAMILITARY ACTIVITIES (JUDGMENT)"; in later ones in lower case, "674 territorial and maritime dispute (judgment)"), which is the page in the I.C.J. Reports. A bare number at the foot of a page ("82") is the separate print's own numbering, and the position in the file is neither; cite neither of them. To list the headers: `grep -niE "\((judgment|order|advisory opinion|[a-z]+\. op\.|decl\.)[^)]*\)" <file>`. The oldest have other forms ("THE CORFU CHANNEL CASE (MERITS) 5"; PCIJ: "JUDGMENT No. 9.—THE CASE OF THE S.S. "LOTUS" 18"), and the machine reading gets some wrong ("ro" for 10): check against the pages beside it.
- PCIJ texts hold the English pages only; the PDFs are bilingual. `--lang fr` gives the French text.
- In the answer, cite the Court's decision and link to its PDF on `icj-cij.org` as usual, and say once that the text was read from CD-ICJ or CD-PCIJ (the `source:` line). If the site cannot be reached, so that `cases show` gives no PDF URL, link to the case page `https://www.icj-cij.org/case/<N>` for an ICJ case, and to the corpus's DOI for a PCIJ case; do not construct a PDF URL yourself.

### From the Court's site

Cloudflare answers every script that asks `icj-cij.org` for a PDF with a 403 challenge page, whatever the User-Agent, and normally stops the internal browser too. The HTML pages are not affected in the browser. So the normal route is that the **user downloads the PDF** in their own browser, which passes the check:

1. **Get the PDF URL** from `cases show <N>`. If the CLI cannot reach the site, open `https://www.icj-cij.org/case/<N>/judgments` in the internal browser (or `/orders`, `/advisory-opinions`) and read the links with page JavaScript:
   ```javascript
   [...document.querySelectorAll('main a[href$=".pdf"]')].map(a => a.textContent.trim() + ' | ' + a.href)
   ```
   The same works for case numbers on `/pending-cases`, with `main a[href*="/case/"]`.
2. **Look in the connected folder first:** the file may already be there, under the name in the URL (`192-20240126-ord-01-00-en.pdf`).
3. **Ask the user** to open the PDF URL in their own browser and save it into the connected folder. Give the link, and say in one sentence why: the Court's site blocks automated downloads. If several documents are needed, ask for all of them at once.
4. Copy the file to the cloud side with `device_stage_files` (load it with ToolSearch `select:mcp__remote-devices__device_stage_files`); it appears read-only under `/mnt/user-data/uploads/<folder>/`. Read it with `pdftotext -layout`.

**Pinpoints in recent decisions:** cite the paragraph. Until a decision is printed in the I.C.J. Reports, the page numbers in the Court's PDF are those of the separate print, not of the Reports; do not give them as Reports pages.

**If the user cannot download it,** try the internal browser once: open the case page, then the PDF URL. If the PDF opens, read and quote from it there. If a "Verify you are human" box appears, ask the user to tick it **once**; the check often comes back however many times they tick it, a known bug in Claude Desktop's browser. If it does, or the page only says "Performing security verification", give the user the PDF URL and stop.

Do not use the Court's summary or press release in place of the judgment, or reconstruct its text from memory. Do not change the pane's user agent or otherwise disguise the browser.

## Out of scope (deliberately)

This skill does not expose:

- **Pleadings, written observations, counter-memorials, or verbatim records of oral hearings.** Even when present in a case page, they are filtered out of `cases show` output.
- **PDF download from icj-cij.org via simple HTTP.** It is blocked by Cloudflare; see **Fetching judgments** above.
- **Translation.** Documents are surfaced in English by default. French URLs are noted when present but not parsed.
- **Live-scraping every request.** Jurisdiction data is cached for 14 days, case lists and case pages for one day. The user-facing freshness contract is described above.

## File layout

```
icj/
├── SKILL.md
├── scripts/
│   ├── icj.py            # CLI entry point; thin dispatcher to the modules below
│   ├── _common.py        # HTTP (urllib), cache manifest, freshness, country codes
│   ├── _html.py          # minimal DOM over html.parser (no BeautifulSoup needed)
│   ├── jurisdiction.py   # the 7 jurisdiction pages
│   ├── declarations.py   # /declarations and /declarations/<cc>
│   ├── cases.py          # /list-of-all-cases, /pending-cases, /case/<N>/<section>, /decisions
│   ├── pcij.py           # /pcij-series-{a,b,ab}
│   └── corpus.py         # judgment texts and PDFs from CD-ICJ / CD-PCIJ on Zenodo
├── references/
│   ├── url-patterns.md       # all URLs, PDF naming, doc-type codes
│   ├── jurisdiction-overview.md  # Statute Articles 34-36, optional clause, reciprocity
│   ├── declaration-analysis.md   # how to compare two declarations (Norway-Finland worked example)
│   ├── pcij-series.md            # Series A/B/A/B/C/D/E/F overview
│   └── data-codes.md             # ISO-2 codes, document-type codes used in PDF filenames
                                  # runtime cache: ~/.cache/icj/ (or $ICJ_CACHE_DIR)
```

When a question maps to one of the reference files, read the relevant file before answering — they encode case-law nuance the SKILL.md keeps short.
