---
name: hudoc
description: |
  Use whenever the user wants the text, metadata, or citations of a European
  Court of Human Rights judgment, decision, advisory opinion, legal summary, or
  CM resolution from HUDOC. Trigger on: an ECtHR case named X v. Y / X c. Y
  (Soering v. UK, Big Brother Watch v. UK, Strand Lobben v. Norway); a HUDOC
  itemid (001-57619); an application number (14038/88); ECLI:CE:ECHR:…; asks
  like "what did the Grand Chamber say in …", "ECtHR case on bulk surveillance
  and Article 8", "cases cited by …", "official PDF of …", "search HUDOC for
  …", "hva sa Strasbourg-domstolen i …". Use even if HUDOC isn't named: if
  answering needs the text or metadata of an ECtHR document, this is the
  tool. Do NOT use for: Norwegian law or case law (lovdata-api, lovdata-pro); EU
  law / GDPR / CJEU (eurlex); UN treaties (untc); WTO/WIPO; news about
  Strasbourg; Rule-39 / how-to-apply procedural questions; the bare Convention
  text with no case lookup; or essays needing no specific judgment.
---

# HUDOC — European Court of Human Rights case law

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

This skill talks to `hudoc.echr.coe.int` to retrieve five things:

1. **Search results** — filtered by case name, application number, article,
   respondent state, conclusion, court instance, importance, date.
2. **Structured metadata** — itemid, ECLI, doctypebranch, conclusion,
   articles invoked, Articles found violated / not violated (`violation`,
   `nonviolation`), importance level, language, date, separate opinions,
   counsel (`representedby`), domestic law at issue (`issue`), and other
   sources cited, such as Venice Commission reports (`externalsources`).
3. **The full text of a judgment** — extracted from the HTML that HUDOC's own
   reading view shows (or the PDF for PDF-only items), with paragraph breaks
   preserved so paragraph numbering ("§ 47", "paragraph 88") is searchable,
   and heading numbers ("II.", "A.") written out. Footnotes are appended under a
   `FOOTNOTES` heading and referenced in the body as `[fn N]`, so citations
   the Court puts in footnotes are greppable too. N is the label printed in
   the judgment, so cite it as it stands; a symbol note ("*", as on the
   Registry's notes in old judgments) is `[fn *]`. Where the same label
   occurs twice, the markers and the notes pair up in order. Italic and bold
   are kept as `*italic*` and `**bold**` (case names, Latin, the operative
   "*Holds*", emphasis in quotations), and raised text that is not a
   footnote as superscript (`1^st^`, `10⁻³`). The text is otherwise the
   Court's, character for character. Automatically retries on server errors
   (HTTP 500+).
4. **The official PDF** — for the user to keep, read and annotate (see
   **The user wants the PDF**).
5. **Citations** — every ECtHR case the judgment relies on, parsed from the
   `scl` (Strasbourg case-law cited) metadata field.

The skill works on any HUDOC content type: Grand Chamber and Chamber
judgments (`HEJUD`/`HFJUD`), Committee judgments, admissibility decisions
(`HEDEC`/`HFDEC`), advisory opinions, communicated cases, Case-Law
Information Note legal summaries (`CLIN`), and Committee of Ministers
EXECUTION resolutions. Both English and French (the Court's two official
languages) are supported.

## How to use

The skill is one self-contained Python CLI, `scripts/hudoc.py`, plus an
in-page helper for the built-in browser that takes over when HUDOC's
Cloudflare check blocks the CLI (see **Fallback: the built-in browser**
below). No
third-party packages for the normal HTML path — only the standard library;
`pypdf` or poppler's `pdftotext` is needed only for the rare PDF-only
documents. Run it from this skill's
directory (`{SKILL_DIR}`, below). The cache is *not* in the skill folder: it lives in
`$HUDOC_CACHE_DIR` if set, otherwise `~/.cache/hudoc/items/<itemid>/`.
Every `fetch` prints the absolute `path` of the file it wrote — use that
rather than guessing.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/hudoc}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/skills/hudoc/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1 | cut -d' ' -f2-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

## Where each step runs

| Step | Runs in |
|---|---|
| `scripts/hudoc.py` (search, metadata, fetch, citations, show) | cloud sandbox (`Bash`) |
| Same requests when HUDOC's Cloudflare check answers the script (403 / "Just a moment…" / 405) | browser pane (`scripts/browser/hudoc.js`, see **Fallback**) |
| Local shell | not used |

Cowork runs in the cloud: `Bash` has Anthropic's IP, not the user's; only the browser pane is
sure to have the user's IP and logins. If `Bash` is blocked, tell
the user "This source is blocked from Anthropic's cloud" and switch to the browser route; never suggest a VPN.

**Files for the user** go in the outputs directory (`/mnt/user-data/outputs`) and are shown with `SendUserFile`
(tested to 250 MiB per file; for a larger one, say where it is).

**Browser tools.** The built-in browser's tool prefix differs by environment (`mcp__Claude_Browser__…` in local
Cowork, `mcp__remote-devices__Claude_Browser__…` in cloud Cowork). They are often deferred: run one ToolSearch with
query `Claude_Browser` and `max_results` 64, and use whatever prefix comes back. This file names them by suffix only
(`tabs_context`, `preview_start`, `navigate`, `javascript_tool`, `get_page_text`, `read_page`, …).
`request_access` does not exist in every environment; if it is missing, go straight to `preview_start`/`navigate`.

| The user wants… | Run |
|---|---|
| The text of a known case | `python3 scripts/hudoc.py fetch "Soering v. UK" --format text` |
| The text by itemid | `python3 scripts/hudoc.py fetch 001-57619 --format text` |
| The text by appno | `python3 scripts/hudoc.py fetch 14038/88 --format text` |
| The text by ECLI | `python3 scripts/hudoc.py fetch ECLI:CE:ECHR:1989:0707JUD001403888 --format text` |
| An admissibility decision (not the later GC judgment) | `python3 scripts/hudoc.py fetch 36813/97 --doctype ADMISSIBILITY --format text` |
| The official PDF | `python3 scripts/hudoc.py fetch <ref> --format pdf -o <outputs-dir>/<name>.pdf`, then share the file; if challenged, give the user `pdf_url` (see **The user wants the PDF**) |
| Just the metadata (no full text) | `python3 scripts/hudoc.py metadata <ref>` |
| Cases cited by this judgment | `python3 scripts/hudoc.py citations <ref>` |
| Filtered search | `python3 scripts/hudoc.py search '(article="8") AND (respondent="NOR") AND (doctypebranch:GRANDCHAMBER)' -n 20` |
| Search by free-text case name | `python3 scripts/hudoc.py search 'docname:(big brother watch)' -n 5` |
| A phrase in "The Law" (HUDOC's section search) | `python3 scripts/hudoc.py search 'doctype:HEJUD' --law '"positive obligation"' --sort '' -n 20 --select itemid,docname` |
| How many judgments match | `python3 scripts/hudoc.py search 'violation="8" AND respondent="NOR" AND (doctype:HEJUD OR doctype:HFJUD)' --count-judgments` |
| Judgments whose text contains a phrase | `python3 scripts/hudoc.py search '"bulk interception" AND (doctype:HEJUD)' --sort '' -n 20 --select itemid,docname,kpdate` |
| Resolve a reference to its best row (prints full metadata) | `python3 scripts/hudoc.py resolve "Big Brother Watch v. UK"` |
| HUDOC keyword codes for a topic | `python3 scripts/hudoc.py keywords private life` → then `search 'kpthesaurus="429"'` |
| A link the user can open in HUDOC | `python3 scripts/hudoc.py link --text '"margin of appreciation"' --respondent NOR --collection GRANDCHAMBER,CHAMBER` |
| Re-print already-fetched text | `python3 scripts/hudoc.py show 001-57619` |

`<ref>` is whatever the user gave you: a case name, an application number,
an itemid, an ECLI, an advisory-opinion request number (`P16-2018-001`), or
a Lucene clause. `resolve`/`metadata`/`fetch`/
`citations` all accept the same reference forms — you don't need to disambiguate
yourself; the script picks the best matching row (judgment over press release,
GC over Chamber over Committee, English over French, most recent rehearing).

- **Application numbers** can come bare (`14038/88`), with "no."/"nos."
  (`no. 14038/88`, `nos. 58170/13, 62322/14 and 24960/15`), or inside a
  full citation (`Soering v. the United Kingdom, no. 14038/88, § 88`) —
  the number is then the lookup key, which is the most precise one. Pass
  the whole citation when you have it.
- **Case names** are matched on the applicant's name *and* the respondent
  state after "v."/"c." (English or French name, "UK", "Türkiye" …), so
  "Kurt v. Turkey" does not return Kurt v. Austria [GC]. If no row matches
  with the state, the lookup retries on the name alone. HUDOC's name
  search also matches inside words (Kurt → Özkurt, Bozkurt), so for a
  common name the lookup reads up to 300 hits and ranks titles with the
  name as a whole word first. Always check that the `docname` you got back
  is the case you meant.

## Mental model

HUDOC has no official API documentation, but these stable endpoints exist:

```
GET /app/query/results          JSON metadata + Lucene-style search.
                                Requires X-Requested-With: XMLHttpRequest
                                — the script handles this automatically.
GET /app/conversion/docx/html/body?library=ECHR&id=<itemid>
                                The HTML of HUDOC's reading view. No auth.
GET /app/conversion/pdf/?library=ECHR&id=<itemid>
                                The official PDF. No auth.
```

**Text extraction strategy:** When you request text, the script converts
the HTML of HUDOC's reading view — what a reader on hudoc.echr.coe.int
sees — and falls back to the PDF only when HUDOC has no HTML for the item.
On HTTP 5xx errors, it retries up to 3 times with exponential backoff
(1s, 2s, 4s).

## Workflow guidance

### The user names a specific case

1. `python3 scripts/hudoc.py fetch "<reference>" --format text`. This
   resolves → fetches the HTML (or the PDF if there is none) → extracts plain text
   → caches everything. Stdout shows the resolved itemid, docname, appno, date,
   court branch, and source URL. On server errors, retries automatically.
2. Read the text file (path is in the JSON output). Cite paragraph numbers
   directly — the text preserves paragraph breaks, so you can find
   "**88. Article 3 (art. 3) makes no provision...**" by grepping for
   `^88\.` or for the `§ 88` style. Numbered section headings are usually
   italic or bold ("*1. Bulk interception*") and so do not match `^1\.`;
   one that does is still a heading, not the judgment paragraph.
3. Quote sparingly and accurately, with the Court's emphasis: it is part of
   the text (a quotation that drops or adds italics is not exact). Append
   the source URL when citing.

If the user gave only a partial name and you're unsure which case they
meant, run `search` first and show 3-5 candidates before fetching.

### The user wants the PDF

Users keep PDFs on their own computer (e.g. in Zotero) to read and
annotate, so deliver the file when asked:

1. `python3 scripts/hudoc.py fetch "<reference>" --format pdf -o /mnt/user-data/outputs/<name>.pdf`,
   with a readable `<name>` such as `Soering v. the United Kingdom (14038-88)`,
   then share it with `SendUserFile`.
2. If that fails with a Cloudflare challenge, do not retry or switch to the
   browser helper for this: give the user the direct link, which the error
   message and every `fetch` output (`pdf_url`) carry — e.g.
   `https://hudoc.echr.coe.int/app/conversion/pdf/?library=ECHR&id=001-57619&filename=001-57619.pdf`.
   Opened in their own browser, HUDOC lets it through and the PDF is saved
   to their computer. If even the lookup is challenged, the browser helper's
   `resolve()`/`load()` return the same `pdf_url`.
3. "HUDOC returned no PDF" means the item has none (some decisions and
   recent judgments): say so; the text may still be available.

### The user wants filtered search

Use `search` with a Lucene-style query. The most useful filters:

```
docname:(strand lobben)            free-text title match (AND of tokens)
appno="14038/88"                   exact application number
respondent="NOR"                   ISO 3166 alpha-3 code of the respondent
                                   state: GBR, DEU, FRA, RUS, TUR, MKD …
                                   (full list: RESPONDENT_CODES in hudoc.py)
"margin of appreciation"           phrase anywhere in the document's text
article="8"                        article invoked (also when the complaint
                                   was inadmissible or not examined)
violation="8"                      violation of Art. 8 found (also "8-1", "P1-1")
nonviolation="10"                  no violation of Art. 10 found
conclusion:"Violation of Article 8"  conclusion text contains this phrase
doctypebranch:GRANDCHAMBER         GRANDCHAMBER | CHAMBER | COMMITTEE
                                   | ADMISSIBILITY | DECGRANDCHAMBER
                                   | DECCOMMISSION | ADMISSIBILITYCOM
                                   | COMMUNICATEDCASES | CLIN
                                   | OPINIONS | PANELREFUSALS | ARTICLE47
                                     (advisory opinions) | EXECUTION | MERITS
                                     (CM resolutions)
importance="1"                     1 = Key case | 2 | 3 | 4 (see below)
advopidentifier="P16-2018-001"     advisory-opinion request number
languageisocode="ENG"              ENG | FRE
kpdate:[2020-01-01T00:00:00Z TO 2024-12-31T00:00:00Z]   date range
isplaceholder:False                leave out empty language stubs (below)
```

**`=` matches exactly, `:` matches inside the value.** On HUDOC,
`field:"x"` finds x anywhere in the field: `article:"8"` also matches
Article 18 and 38, `appno:"1/10"` also 47821/10, `kpthesaurus:"29"` also 429.
Write `field="x"` (quoted) for codes, numbers and identifiers: `article="8"`,
`violation="8"`, `appno="14038/88"`, `kpthesaurus="429"`. It matches one
whole value of a list field, so `appno="62322/14"` still finds the joined
Big Brother Watch case. Keep `:` for words in names and text
(`docname:(big brother)`) and for `doctype`/`doctypebranch` combined with
other filters; use `doctypebranch="CHAMBER"` on its own, since
`doctypebranch:CHAMBER` also matches GRANDCHAMBER.

**Importance levels are numbered one off from HUDOC's interface.** The
site and the HUDOC manual call them "Key cases", 1, 2 and 3; the API codes
them 1–4. So a user's "importance level 1" is `importance="2"`, and "key
cases" is `importance="1"`. Key cases are the judgments, decisions and
advisory opinions since 1998 published in the Reports (1998–2015) or
selected as key cases (2016 on). Judgments of the former Court (Series A,
before November 1998) are never Key cases: Soering is `"2"`. Since 2007,
level 3 (API `"4"`, about 70 % of judgments) gets no full analysis, so its
`scl`, `rulesofcourt`, `applicability`, separate-opinion, domestic-law and
`externalsources` fields are often empty.

For outcomes, filter on `violation`/`nonviolation`, not on the
`conclusion` phrase: older judgments write "Violation of Art. 8", which
`conclusion:"Violation of Article 8"` misses (27 vs 24 judgments against
Norway, 2026-11).

**Empty language stubs.** Where a judgment exists in only one language,
HUDOC lists the other language too, as an empty row with
`isplaceholder: True`: full metadata, but no text and no PDF (about 27,000
rows, e.g. the English row of a French-only Committee judgment). `resolve`
and `fetch` never pick one when the real text exists. They match searches,
though, metadata and full text alike (196 of 466 Article 8 judgment rows
against Italy), so add `AND isplaceholder:False` when you count or list cases, and
read a stub row as "no text in this language".

**Full-text search.** A quoted phrase with no field name matches the
document's text (`"bulk interception"`); bare words are ANDed
(`bulk interception`). `NEAR` finds terms close together
(`"hot water" NEAR prison`), `*` replaces any number of letters
(`interception*`), `?` one letter (`violate?`), and `OR`/`NOT` work as
usual. Combine it with any filter, and pass `--sort ''` to rank by
relevance instead of date. A hit means the words occur somewhere in the
document, so fetch the text and grep it before relying on it.

**Articles.** `article`, `violation` and `nonviolation` take HUDOC's
article codes: `8`, `5-2` (Art. 5 § 2), `6-3-d` (Art. 6 § 3 (d)), `P1-2`
(Art. 2 of Protocol No. 1), `14+3` (Art. 14 taken with Art. 3).

**Keywords.** HUDOC indexes each judgment and decision under keywords from
its own thesaurus, mostly the Convention's wording ("(Art. 8-1) Respect for
private life", "(Art. 3) Torture"). `keywords <words>` looks codes up by
label (fetched live from HUDOC, cached for a month); search with
`kpthesaurus="<code>"`. A keyword finds cases on an issue whatever words the
judgment uses, so it complements a full-text search. `metadata` prints the
keywords, importance, applicability and formation as readable `labels`.

**Links for the user.** `link` gives a URL that opens HUDOC's own search
page with the same filters, so the user can browse the hits, export them
(CSV/Excel, max. 2,000) or subscribe by RSS. Options: `--text` (full text),
`--name`, `--appno`, `--respondent`, `--article`, `--violation`,
`--nonviolation`, `--keyword` (codes), `--importance`, `--lang`,
`--collection` (`GRANDCHAMBER,CHAMBER,COMMITTEE` for judgments,
`ADMISSIBILITY,DECGRANDCHAMBER` for decisions …), and the section boxes
`--law`, `--facts`, `--procedure`, `--complaints`, `--reasons`, `--opinion`,
`--appendix` (see **Sections** below).
Without `--collection` the page searches every collection.

**Sections ("as to the law").** `search` takes HUDOC's own section boxes:
`--law`, `--facts`, `--procedure`, `--complaints`, `--reasons` (the
operative part), `--opinion` (separate opinions), `--appendix`, each with
plain words or a quoted phrase, alone or with a query:

```bash
python3 scripts/hudoc.py search 'doctype:HEJUD AND respondent="NOR"' --law '"best interests"' --sort '' -n 20 --select itemid,docname,kpdate
```

It sends the query HUDOC's interface builds for the same box, so the
results are what a user searching on hudoc.echr.coe.int gets. That search
is approximate: the words must follow the heading words ("THE LAW" / "EN
DROIT") within 1,000 words, and HUDOC matches those heading words anywhere
in the text, so in practice it narrows little. Say "searched in The Law as
HUDOC does" and check the quoted passage in the fetched text before
attributing it to the Court's assessment.

**Counts are approximate.** The Court says HUDOC is not meant for
statistics (its manual points to the annual reports). A judgment that
exists in both languages is two rows (HEJUD and HFJUD), and a stub is a
third. For "how many judgments", add `--count-judgments` to the search
(browser: `{countJudgments: true}`): it reads every matching row (up to
20,000), leaves out the stubs and counts distinct `appno` + `kpdate`:

```bash
python3 scripts/hudoc.py search 'article="8" AND respondent="ITA" AND (doctype:HEJUD OR doctype:HFJUD)' --count-judgments
# {"resultcount": 466, "rows": 466, "stubs": 196, "judgments": 233, …}   (2026-11)
```

Include both `HEJUD` and `HFJUD` (or `HEDEC`/`HFDEC`), or judgments that
exist only in the other language are missed. That counts
each judgment, so a Chamber judgment and a later Grand Chamber judgment in
the same case are two (Abdi Ibrahim v. Norway), as is a separate Article 41
judgment. `article="8"` counts judgments where Article 8 was *invoked*,
including complaints declared inadmissible or not examined; for findings
use `violation="8"` / `nonviolation="8"`. When you give a number, say what
was counted and that it is a HUDOC search count, not an official figure.

**Reducing output size:** The default search output includes all metadata
fields (including `scl` and `extractedappno`, which can be very long). For a
quick scan of many results, use `--select` to request only the fields you need:

```bash
# Compact scan — just enough to identify and compare results:
python3 scripts/hudoc.py search '(article="8") AND (respondent="NOR")' -n 20 \
  --select itemid,docname,kpdate,respondent,conclusion
```

This avoids the "output too large" file-save behaviour when reviewing large
result sets.

For more on the query language and the field set, see
`references/query-fields.md`.

### The user wants citation chains

`citations <ref>` parses the `scl` field, which HUDOC populates with a
semicolon-separated list of every Strasbourg case the judgment relies on,
typically with paragraph numbers and dates. The output is:

```json
{
  "itemid": "001-210077",
  "docname": "CASE OF BIG BROTHER WATCH ...",
  "cited_count": 27,
  "cited": [
    {"raw": "Roman Zakharov v. Russia [GC], no. 47143/06, ECHR 2015",
     "name": "Roman Zakharov v. Russia [GC]",
     "appnos": ["47143/06"], "date": null},
    ...
  ],
  "other_appnos": ["5029/71", "8691/79"]
}
```

To follow a citation chain, feed any `appnos[0]` value back into
`fetch`/`metadata`. Old Series A judgments are cited by name and date only
("Klass and Others v. Germany, 6 September 1978, Series A no. 28"), so their
`appnos` is empty. `other_appnos` lists the numbers HUDOC links to the
citations that no entry shows, usually those cases (here Klass and Malone).
Match one to its entry with `search 'appno="<appno>" AND (doctype:HEJUD OR doctype:HFJUD) AND isplaceholder:False'`
and pick the row whose date matches the citation: an application number
can have several judgments, and `metadata <appno>` returns the most recent
(for Malone, 8691/79, the 1985 Article 50 judgment, not the 1984 merits
judgment cited). There's no in-bound "cited by" graph in the public API
— if the user wants that, see the next section.

### Finding cases that cite a known case (reverse lookup)

Search the **full text** for the cited case's application number: the
Court cites by number, so this finds every document that does.

```bash
# English judgments and decisions that cite Roman Zakharov v. Russia [GC] (47143/06):
python3 scripts/hudoc.py search '"47143/06" AND (doctype:HEJUD OR doctype:HEDEC) AND NOT appno="47143/06" AND isplaceholder:False' -n 50 --select itemid,docname,kpdate,doctypebranch

# Grand Chamber judgments citing it:
python3 scripts/hudoc.py search '"47143/06" AND (doctype:HEJUD) AND (doctypebranch:GRANDCHAMBER) AND isplaceholder:False' -n 20
```

Keep `isplaceholder:False`: the English stub of a French-only judgment
matches a full-text search too (Roman Zakharov: 149 hits, 139 without the
stubs), though it has no English text.

Do not rely on the fields HUDOC fills for this. `extractedappno` (numbers
machine-read from the text) and `scl` (the "Strasbourg case-law" field,
filled by hand for key cases and importance 2–3) each miss many citing
documents. English judgments and decisions citing Soering (14038/88): 337
by full text, 6 by `extractedappno`, 1 by `scl` (2026-11). The full-text
count also included every hit of the other two for Hatton and Roman Zakharov.

**Old judgments cited without a number.** Judgments of the former Court
are cited by name and date ("*Soering v. the United Kingdom*, 7 July 1989,
Series A no. 161"). Search the name as well and merge:
`"Soering v. the United Kingdom" AND (doctype:HEJUD OR doctype:HEDEC) AND isplaceholder:False`. A name search also finds a namesake, so check the hits.
For a modern case the name (`"Roman Zakharov"`) is a quick cross-check of
the number search: on 2026-11-30 both gave the same 139 documents.

Always add the `doctype` filter (`HEJUD`/`HEDEC` for English originals,
`HFJUD`/`HFDEC` for French): the collection also holds third-party
translations, legal summaries and press releases (e.g. "[Czech Translation]
summary by the Ministry of Justice"), which otherwise appear first because
the default sort is date descending. Filtering on `doctypebranch` does not
exclude them, since translations carry the branch of the original. A
full-text hit means the number occurs somewhere in the document, a table
of applications included. For how a principle developed, sort by date
(`--sort 'kpdate Ascending'`) to see the line.

### Fetching multiple cases in parallel

When fetching several cases at once, wrap each call in its own subshell so
background processes inherit the correct working directory. **Do not** use a
bare `&` after a `cd` — background subprocesses don't inherit the `cd`, so
every call after the first will fail silently with a wrong-path error:

```bash
# WRONG — only the first background process is in the right directory:
cd /path/to/skill && python3 scripts/hudoc.py fetch 001-xxx --format text &
python3 scripts/hudoc.py fetch 001-yyy --format text &   # fails: wrong cwd

# CORRECT — each call in its own subshell:
SKILL=/path/to/skill
for id in 001-xxx 001-yyy 001-zzz; do
  (cd "$SKILL" && python3 scripts/hudoc.py fetch "$id" --format text) &
done
wait
```

Alternatively, pass the full absolute path to the script; the cache is
shared through `$HUDOC_CACHE_DIR` / `~/.cache/hudoc` regardless of the
working directory.

### Searching cached text with grep

After fetching, the plain-text extraction lives at
`<cache>/items/<itemid>/judgment.txt`, where `<cache>` is `$HUDOC_CACHE_DIR`
or `~/.cache/hudoc`. This is greppable directly without re-querying HUDOC:

```bash
C=${HUDOC_CACHE_DIR:-$HOME/.cache/hudoc}
# Find paragraph numbers containing "margin of appreciation" across fetched cases:
grep -n "margin of appreciation" "$C"/items/*/judgment.txt

# Find the dispositif in all cached judgments:
grep -l "FOR THESE REASONS" "$C"/items/*/judgment.txt

# Grep for a specific paragraph number across all cached cases:
grep -n "^88\." "$C"/items/*/judgment.txt
```

The text keeps the Court's non-breaking hyphens ("paragraphs 142‑49",
"ECHR 2006‑XI"), which plain `grep` does not match with a typed "-": put
`.` in its place and run grep in a UTF-8 locale, where `.` matches the
multi-byte character (`LC_ALL=C.UTF-8 grep -n "142.49"`). Emphasis markers
can sit inside a phrase (`*see* Klass*, cited above*`), so grep for one or
two distinctive words, or allow them: `grep -nE "see\**\s+\**Klass"`. The
browser helper's `grep()` matches either hyphen and skips the markers.

This cache-then-grep workflow is much faster than re-querying HUDOC when you
already have the documents, and it avoids context-window pressure from large
search result JSON.

### The user mixes English and French

The script's default language preference is `ENG,FRE`. To prefer French
or another language pass `--lang-pref FRE,ENG`. The HUDOC parallel French
version (when published) has a different itemid from the English one but
the same `appno` + `judgementdate`, so for a French translation of an
English-only resolved case run:

```bash
python3 scripts/hudoc.py search '(appno="<appno>") AND (languageisocode="FRE") AND (isplaceholder:False)'
```

Without `isplaceholder:False` the search also returns the empty stub that
stands in for a translation that does not exist.

## ECtHR terminology — dispositif vs reasoning

When the user asks for "the operative paragraph", "the holding", "the
dispositif", or "what the Court actually decided", they mean the formal
list at the very end of the judgment, after the heading **FOR THESE
REASONS, THE COURT** (or *PAR CES MOTIFS, LA COUR* in French). It's a
numbered or lettered list of unanimous / N-to-M votes:

> FOR THESE REASONS, THE COURT
> 1. *Holds*, unanimously, that there has been a violation of Article 8
>    of the Convention as regards the section 8(4) regime;
> 2. *Holds*, by sixteen votes to one, that there has been a violation
>    of Article 10 of the Convention …
> 5. *Holds*, by twelve votes to five, that there has been no violation
>    of Article 8 of the Convention as regards the regime for receipt of
>    intelligence from foreign intelligence services …

That list **is** the operative part. The closing sentences of each
analytical section ("There has accordingly been a violation of Article 8")
are *the conclusion of the substantive reasoning*, not the dispositif —
even though they say the same thing. Quote both when relevant, but label
them correctly.

To find the dispositif in the extracted text, grep for `FOR THESE REASONS`
(English) or `PAR CES MOTIFS` (French). It's almost always near the very
end of the file.

## Citation format

Cite ECtHR cases the way the Court itself cites them in its judgments
(see the *Practical Guide on Admissibility Criteria*):

- **Modern judgment**:
  *Big Brother Watch and Others v. the United Kingdom* [GC],
  nos. 58170/13, 62322/14 and 24960/15, § 332, 25 May 2021
- **Older Chamber judgment**:
  *Soering v. the United Kingdom*, 7 July 1989, § 88, Series A no. 161
- **Decision**:
  *Senator Lines GmbH v. fifteen member States of the European Union* (dec.) [GC],
  no. 56672/00, ECHR 2004-IV

Always include the itemid or `https://hudoc.echr.coe.int/eng?i=<itemid>`
URL when sourcing in chat — the search-friendly format.

**Never paraphrase a holding from memory.** Pull the text via the script
and quote from it. ECtHR holdings are routinely revisited (Chamber → Grand
Chamber, GC overruling earlier line) and the *exact* Convention article
relied on, the precise paragraph number, and the conclusion wording (which
distinguishes "Violation" from "No violation" from "Preliminary objection
dismissed") all matter for legal accuracy.

## Cache layout

```
$HUDOC_CACHE_DIR or ~/.cache/hudoc/
  items/<itemid>/
    meta.json        Parsed metadata from /app/query/results
    judgment.html    HTML of HUDOC's reading view, from /app/conversion/docx/html/body
    judgment.pdf     Official PDF from /app/conversion/pdf/
    judgment.txt     Plain-text extraction of the HTML, or of the PDF for
                     PDF-only items (footnotes appended)
```

Files are written atomically and validated (the HTML must contain document
markup, a PDF must start with `%PDF`), so an empty answer or an error page
from HUDOC is never cached as a document.

`meta.json` is what `metadata` writes; it's the most useful starting point
for factual questions (parties, conclusion, articles, separate opinions,
list of cases cited). Read this first before extracting from the full text
when answering quick questions.

## Fallback: the built-in browser (when the script is challenged)

HUDOC sits behind Cloudflare, which often answers the script with a "Just a
moment…" page (HTTP 403) instead of data — the script then fails with
*"HUDOC answered with a Cloudflare challenge page"*. Which requests it
challenges changes from minute to minute, and the document download
(`fetch`) is hit far more often than search and metadata. **A challenge says
nothing about whether the document exists: never report a case as missing
or "source unavailable" because of one.**

In Claude Desktop with Cowork, switch to the built-in browser, which HUDOC
lets through. The helper `scripts/browser/hudoc.js` makes the same requests
as the script from inside a HUDOC tab, and converts the judgment's HTML to
the same text the script would have cached — same paragraph breaks, same
`[fn N]` footnote markers — so paragraph numbers match either way.

1. `tabs_context` — reuse a tab on `hudoc.echr.coe.int`, or `preview_start
   {url: "https://hudoc.echr.coe.int/eng"}`. If `request_access` exists and the site is not approved,
   `request_access {url: "https://hudoc.echr.coe.int/", scope: "site"}`.
2. Run `python3 {SKILL_DIR}/scripts/browser/paste.py
   {SKILL_DIR}/scripts/browser/hudoc.js` in Bash; it writes a copy without
   comments or indentation (about 34,000 characters instead of 47,000) and
   prints its path. Read that file and send **all** of it via
   `javascript_tool` (if `paste.py` fails, paste `hudoc.js` itself). Never
   trim or shorten it. Idempotent; an older helper from before a skill update is replaced
   (`__hd.VERSION` shows which one runs; it is the plugin version of the
   last change to the helper, so it can be lower than the plugin's). Loading a new page in the tab
   wipes it (a change of only the `#…` part of the URL does not): re-paste after `navigate`. If the paste is refused by a safety
   check, do not retry it: tell the user in one sentence and read the
   judgment instead by `navigate` to `https://hudoc.echr.coe.int/eng?i=<itemid>`,
   waiting a few seconds and calling `get_page_text` (or `read_page`).
   That text has no `[fn N]` markers and may be cut short on long
   judgments; check the paragraph you quote is complete.
3. `await __hd.ready()` → `{ok: true}`. `{error: "challenge"}` means the tab
   itself is on the Cloudflare page: wait a few seconds, retry, and ask the
   user to reload the tab if it persists.

Then, with the same reference forms as the CLI (name, appno, itemid, ECLI,
Lucene clause) and the same options (`{doctype: "ADMISSIBILITY"}`,
`{langPref: ["FRE", "ENG"]}`):

| CLI | Browser |
|---|---|
| `resolve <ref>` | `await __hd.resolve("Soering v. UK")` |
| `metadata <ref>` | `await __hd.metadata("14038/88")` |
| `citations <ref>` | `await __hd.citations("001-210077")` |
| `keywords private life` | `await __hd.keywords("private life")` |
| `link --respondent NOR …` | `__hd.link({respondent: "NOR", collection: "GRANDCHAMBER,CHAMBER"})` → `{url}` |
| `search '<lucene>'` | `await __hd.search('(article="8") AND (respondent="NOR")', {length: 20})` — compact fields; `{select: "full"}` for all, or a list (`{select: ["itemid", "appno", "kpdate"]}`); `{sort: ""}` ranks by relevance; `{law: '"best interests"'}` (and `facts`, `reasons`, `opinion` …) for a section |
| `fetch <ref> --format text` | `await __hd.load("Soering v. UK")` → `{itemid, totalChars, …}`; then read it: |
| `grep -n "^88\." judgment.txt` | `await __hd.paragraph("001-57619", 88)` (`, 88, 3)` for 88–90) |
| `grep "phrase" judgment.txt` | `await __hd.grep("001-57619", "inhuman or degrading")` — literal; hits carry their paragraph number |
| reading the file | `await __hd.page("001-57619", offset)` — follow `next` until `null` |

Every call returns at most 45 000 characters. The text lives in the tab, not
the sandbox: quote from what `paragraph()`/`grep()`/`page()` return, and
cite `source_url` as usual. `paragraph(n)` returns the first block starting
`n.`; separate opinions and the operative part number from 1 again, which
the result's `note` points out. For the dispositif, `grep` for `FOR THESE
REASONS`.

Without the browser tools (not in Cowork), tell the user HUDOC is blocking
the script right now and to try again in a few minutes.

## Error handling and edge cases

- **"HUDOC answered with a Cloudflare challenge page"** — see the fallback
  above. (`$HUDOC_USER_AGENT` overrides the script's agent string, for
  testing; no agent string passes reliably.)

- **Empty `scl`** — Older Commission decisions, Committee of Ministers
  resolutions, press releases, and most importance-4 judgments and
  decisions since 2007 (HUDOC does not analyse them; see **Importance
  levels**) have no Strasbourg case-law field. `citations` will return
  `cited_count: 0`, which does not mean the judgment cites nothing: grep its
  text for "no. " or "§" to find the citations.
- **A recent document is not found** — Judgments go into HUDOC on the day
  they are delivered (Tuesdays and Thursdays). Admissibility decisions go in
  three weeks and two days after delivery (on a Thursday), and single-judge
  decisions are not published. A decision from the last few weeks may
  simply not be there yet: say so rather than that it does not exist.
- **Communicated cases 2008–2011** — Most are not in the main collection
  (71 in 2009, against 1,409 in 2013) but in a separate HUDOC database,
  `https://hudoc.echr.coe.int/eng-comold`, which the script does not search.
  Point the user there for one from those years.
- **Advisory opinions** — Pass the request number (`P16-2018-001`,
  `A47-2008-001`) or the title. Their itemids start with `003-`. The legal
  summary of an opinion carries the opinion's own doctype; `resolve` tells
  them apart by title and returns the opinion.
- **Admissibility decision vs. later Grand Chamber judgment (same appno)** —
  When an application number has both an early admissibility decision *and* a
  later Grand Chamber judgment (e.g. 36813/97: decision 2003, GC judgment
  2006), `resolve` scores the GC judgment higher and returns it. To get the
  admissibility decision specifically, either pass the itemid directly or use
  `--doctype ADMISSIBILITY`:
  ```
  python3 scripts/hudoc.py fetch 36813/97 --doctype ADMISSIBILITY --format text
  ```
  If unsure which itemid to use, run `search 'appno="36813/97"'` to see all
  rows for that application number and their `doctypebranch` values.
- **CLIN items (itemid prefix `002-`)** — These are Case-Law Information Note
  legal summaries, not original judgments. Fetching a `002-` itemid gives you
  a HUDOC editorial summary, which may omit reasoning and concurring/dissenting
  opinions. For the primary judgment text always prefer the `001-` itemid.
  If you only have a `002-` itemid, run `search 'appno="<appno>"'` to find
  the corresponding `001-` judgment.
- **No match for a case name** — `resolve` builds the docname clause as an
  AND-of-tokens from the part before " v. " / " c. " / "vs.", plus
  `respondent="<ISO-3>"` for the state after it. If a name still doesn't
  resolve (or resolves to the wrong case), fall back to
  `search 'docname:(token1 token2) AND respondent="TUR"'` and inspect the
  candidates.
- **Multiple-application cases** — A single judgment can have a dozen
  applicants joined into one case (e.g. `58170/13;62322/14;24960/15`).
  Searching by any one of the constituent application numbers returns the
  joined case. The `appno` metadata field lists all of them
  semicolon-separated.
- **Judgments in one language only** — Many judgments exist only in French
  (thousands of Committee and Chamber judgments, not only against
  francophone states) or only in English. HUDOC still lists the missing
  language as an empty stub (`isplaceholder: True`, see **Empty language
  stubs**). `resolve` and `fetch` pass over it and return the text that
  exists, so with the default `ENG,FRE` preference a French-only judgment
  comes back in French: check `languageisocode` in the output and tell the
  user when it is not the language they expected. A stub's own itemid
  (e.g. 001-253363) resolves to the real version, with a note on stderr
  (browser: `note`). To check whether an English text exists:
  `search '(appno="<appno>") AND (languageisocode="ENG") AND (isplaceholder:False)'`.
  If that returns nothing, there is none.