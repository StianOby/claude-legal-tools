---
name: eurlex
description: |
  Load before calling any *__eurlex_* tool, even for one known CELEX or paragraph. Use for CJEU/General Court judgments, orders, AG opinions; EU regulations, directives, decisions; their preparatory works (COM proposals, explanatory memoranda, impact assessments, EP and Council positions); Commission guidelines, notices, communications. Triggers: CELEX (32016R0679, 62012CJ0131), ECLI, case number (C-131/12), case name (Schrems II), act name (GDPR, AI Act), "COM(2021) 206", "forarbeidene til direktivet"; quoting/verifying a paragraph, case law on an article, full-text case-law search, pending cases, literature on a judgment, consolidated versions, transposition. Prefer over web search and EUR-Lex/Curia websites. Guide to the user-installed eurlex MCP server, plus a search script. Do NOT use for: EFTA Court (efta-court); EEA status of EU acts, JCDs (eea-lex); ECtHR (hudoc); Council of Europe treaties (ets); Norwegian law (lovdata-api/lovdata-pro); Norway's treaty register (norges-traktater); UN treaties (untc).
---

# eurlex — using the EUR-Lex MCP well

Everything is done with the eurlex MCP server, except full-text search of case
law, which it lacks and `scripts/case_law_search.py` provides. The server
([Honeyfield-Org/eurlex-mcp-server](https://github.com/Honeyfield-Org/eurlex-mcp-server))
is installed by the user separately (the `eurlex` plugin does not bundle it).

## First: check that the server is there

Do this before any other step, also before the script.

Its tools are the ones whose names end in `__eurlex_<tool>` (pattern
`*__eurlex_*`, e.g. `mcp__eurlex__eurlex_fetch`). The prefix before `__eurlex_`
varies by client (cloud Cowork adds `mcp__remote-devices__`) and by the name the user gave the
server, so never assume one. The tools are often deferred: run one ToolSearch
with query `eurlex` and `max_results` 20, and use the names that come back. If
it returns none and an `enable__mcp__remote-devices__…` tool is present, call
that first and search again.

**If no `*__eurlex_*` tools are present, stop and tell the user at once,
before doing any of the work.** Do not work around it: no direct requests to
Cellar, its SPARQL endpoint or publications.europa.eu, no
`case_law_search.py` in its place, no web search, even if the data would be
the same. Tell the user:

- it needs **Node.js 20 or newer** on the computer, with `npx` on the PATH
  (nodejs.org; without admin rights: the `.zip` for Windows, unpacked into the
  user's own folders, that folder added to the *user* PATH, then Claude Desktop
  restarted);
- the server has to be added in Claude Desktop under **Settings → Developer →
  Edit Config** (`claude_desktop_config.json`, under `mcpServers`), then the
  app restarted:

  ```json
  "eurlex": { "command": "npx", "args": ["-y", "eurlex-mcp-server"] }
  ```

- the server runs on the user's own computer: a cloud session reaches it only
  while the Claude desktop app is open on that computer, so if it is already
  installed, that is the thing to check.

If the user reports that the server failed to start, with `spawn npx ENOENT`
or "'npx' is not recognized" in Claude Desktop's MCP log, Node.js is missing
or not on the PATH.

Do not go on without the server, not even if the user asks you to: this skill
works only with it. Help the user get it running, and continue once the
tools are there.

## Which tool when

The tools' own descriptions say what each does and which parameters it takes.
In addition:

- **`eurlex_fetch` and `eurlex_consolidated`:** pass `format: "plain"` (the
  default is `xhtml`).
- **`eurlex_metadata`:** `null` means "not recorded". **Its dates are those of
  the act as adopted: later amendments are not shown, and nothing warns of them**
  (AI Act: high-risk rules postponed in 2026, old dates still given). For when an
  act or a part of it applies, or its transposition deadline, read the final and
  transitional articles in the text from `eurlex_consolidated`. Use the metadata
  dates only for an act that has not been amended, and then `dates_effect` (staged
  application), not only `date_application`. For a judgment, see "About a case"
  below.
- **`eurlex_case_law`:** use `type: "JUDG"` when you want the judgment itself.
  `query` matches titles only; for words inside judgments see "Full-text search"
  below.
- **`eurlex_summary`:** never a source for a quotation.

**Do not use web search, the EUR-Lex or Curia websites, the browser, or your
own requests to Cellar** to find or read EU acts, preparatory works, guidelines and case law, unless the user
asks for it. If neither the
MCP server nor the script gives the answer, say so and let the user choose.

EUR-Lex has no Norwegian text of EU acts or judgments (its Norwegian material
is the 1972 accession treaty, Norwegian court decisions under the
Lugano Convention, and EU publications). For Norwegian users fetch `ENG`
(what Norwegian legal writing cites) and, when wording matters, the language
of the case (see "Authentic language" below). The Norwegian text of an EU act
incorporated into the EEA Agreement (the EEA translation, authentic for the
EEA once published in the EEA Supplement) comes from `eea-lex`.

## Identifiers: getting to a CELEX

- **Case number:** pass it as `query` to `eurlex_case_law` (`"C-131/12"`). The
  result gives the CELEX and ECLI of the judgment, orders and AG opinion.
- **Case name only** ("Schrems II", "Bauer"): `query` in `eurlex_case_law`
  matches the *title*, so search a party name, not the nickname, with
  `type: "JUDG"`. If that fails, use `related_celex` with the act the case
  interprets.
- **Treaty or Charter article:** `12016E267` (Article 267 TFEU), `12016M006`
  (Article 6 TEU), `12016P047` (Article 47 of the Charter), in `eurlex_fetch`.
- **Commission document number:** `5` + year + code + four digits.
  COM(2021) 206 is `52021PC0206` if it is a proposal, otherwise `DC`
  (COM(2020) 65 is `52020DC0065`); if one is not found, try the other. SWD and
  SEC take `SC`, JOIN takes `JC`. Some have a suffix, `51990PC0314(01)`.
- **OJ C series since October 2023:** C/2024/3014 is `52024XC03014` if it is a
  Commission notice (five digits). Older notices
  (`52016XC0719(05)`) cannot be worked out from the OJ page: search the title.

## Cases on a particular article

Cellar records which provision a decision cites or interprets, and in which of
its paragraphs (`N 49`).

**An article of a regulation, directive or decision:** `eurlex_case_law` with
`related_celex`, `provision` (`"12(5)"`, `"3(2)"`, `"recital 39"`) and
`limit: 50`; add `type: "JUDG"` for judgments only. It returns the rulings that
interpret or only cite the provision, ranked by relevance, with the citing
paragraphs.

- **`total_matched` larger than the number of results** means there are more.
  Give the user the number. For the full list, repeat the call for successive
  periods with `date_from` and `date_to` until each
  returns all its matches.
- Decisions are often tagged only with the article, so for a paragraph also run
  the article alone (`"12"`) and look at the paragraphs it lists.

**A Treaty or Charter article:** `eurlex_sparql`, here for Article 4(3) TEU.

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX annot: <http://publications.europa.eu/ontology/annotation#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?case ?how ?prov ?paras WHERE {
  VALUES ?act { "12008M004"^^xsd:string "12010M004"^^xsd:string "12012M004"^^xsd:string "12016M004"^^xsd:string }
  VALUES (?rel ?ann ?how) {
    (cdm:work_cites_work annot:fragment_cited_target "cites")
    (cdm:case-law_interpretes_resource_legal annot:reference_to_modified_location "interprets")
  }
  ?t cdm:resource_legal_id_celex ?act .
  ?a owl:annotatedTarget ?t ; owl:annotatedProperty ?rel ; owl:annotatedSource ?w ; ?ann ?prov .
  ?w cdm:resource_legal_id_celex ?case .
  FILTER(REGEX(STR(?prov), "^P3([^0-9]|$)"))
  FILTER(REGEX(STR(?case), "^6....([CT]J|CV)"))
  OPTIONAL { ?a annot:fragment_citing_source ?paras }
} ORDER BY DESC(?case) LIMIT 100
```

- **The article** has a CELEX per edition of the Treaties, and cases are spread
  over them, so put all in `VALUES ?act`: TFEU `12008E267`, `12010E267`,
  `12012E267`, `12016E267` (TEU likewise with `M004`); Charter `12007P047`,
  `12010P047`, `12012P047`, `12016P047`.
- **The paragraph** is the code in the `?prov` filter: `P3` paragraph 3, `L2` an
  unnumbered second paragraph (Article 47 of the Charter). Many decisions
  are tagged only with the article, so search that too: replace `; ?ann ?prov .`
  with `.` and the `?prov` filter with `OPTIONAL { ?a ?ann ?prov }`.
- **Case types:** `[CT]J` is judgments and `CV` Opinions of the Court (2/13);
  use `([CT][JCO]|C[VP])` to add AG opinions, AG views and orders.
- **100 rows, or `truncated: true`** (100 is the tool's maximum) means there are
  more: narrow the years in the `?case` filter (`^6202[0-9]([CT]J|CV)`) and repeat.
  One case can have several rows.

Then, for any article:

- **Older cases** may be tagged with the article's former number or the
  predecessor act; search those too when they matter.
- **Recent judgments are missing:** for several months after delivery they have
  no article tags at all, and some of the later ones never get any. So after that
  list, unless the user only asks about older cases, run **one**
  full-text search for the article and the act, from four years before today,
  **in French**, the Court's working language (unpublished judgments are usually
  not translated into English):
  `'"article 12, paragraphe 5" "2016/679"' --language FR --type judgment --from <date> --newest --size 50`.
  Use the paragraph if the user asked for one, otherwise `"article 12"`. The
  French forms are `article 5 bis` (5a), `article 267 TFUE`, `article 47 de la
  Charte`, `article 4, paragraphe 3, TUE`. Other wordings are missed (`article 3,
  paragraphes 1 et 2`; `paragraphe 3, premier alinéa, TUE`).
  Look only at hits not already in the list. Many concern the same number in
  another act or only mention the article: drop a hit without fetching it only when
  the snippet shows the article itself, in another act (it is one passage of several,
  so an act's name alone proves nothing), and fetch the others before relying on them
  (`FRA` if there is no `ENG`). Say which search found a case. If there are more than 50
  hits, give the number and say that only the newest 50 were listed.
- **No full-text search for cases older than that**, nor for the provision's
  wording, unless the user asks; there the tags are good. They are still not
  complete, so do not say that the list has every case.

## About a case: language, national courts, literature

One `eurlex_sparql` call gives the language of the case, the Advocate General
and the opinion, the judge-rapporteur, the formation, the national courts'
decisions and the literature on the judgment (here Schmidberger):

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?what ?value WHERE {
  ?w cdm:resource_legal_id_celex "62000CJ0112"^^xsd:string .
  { ?w cdm:case-law_uses_procedure_language ?value . BIND("a language of the case" AS ?what) }
  UNION { ?w cdm:case-law_delivered_by_advocate-general/cdm:agent_name ?value . BIND("b Advocate General" AS ?what) }
  UNION { ?w cdm:case-law_has_conclusions_opinion_advocate-general/cdm:resource_legal_id_celex ?value . BIND("c opinion" AS ?what) }
  UNION { ?w cdm:case-law_delivered_by_judge/cdm:agent_name ?value . BIND("d judge-rapporteur" AS ?what) }
  UNION { ?w cdm:case-law_delivered_by_court-formation ?value . BIND("e formation" AS ?what) }
  UNION { ?w cdm:case-law_national-judgement ?value . BIND("f national courts" AS ?what) }
  UNION { ?w cdm:case-law_article_journal_related ?value . BIND("g literature" AS ?what) }
} ORDER BY ?what ?value LIMIT 100
```

- **National courts:** `*A9*` is the decision that referred the case, `*P1*`,
  `*P2*` … are later national decisions, normally the one applying the ruling.
  Later decisions are recorded for a minority of cases: if there is none, say
  that none is recorded, not that the case was not followed up.
- **Literature** is the Court's own list of case notes and articles, in many
  languages (`(EN)`, `(NO)` at the end). For most judgments since about 2016 the
  list is empty, and it is never complete: offer it as a starting point. The number in
  front is the list's own, not part of the reference. You have not read these
  works: do not say what they argue. **100 rows** means there are more: repeat with
  `OFFSET 100` after `LIMIT 100`.
- Leave out the lines the user did not ask for.

## Preparatory works of an act

One `eurlex_sparql` call lists an act's preparatory documents (here the GDPR):

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?celex ?type ?date WHERE {
  ?act cdm:resource_legal_id_celex "32016R0679"^^xsd:string .
  { ?act cdm:resource_legal_adopts_resource_legal ?x }
  UNION { ?act cdm:work_part_of_dossier ?d . ?x cdm:work_part_of_dossier ?d }
  UNION {
    VALUES ?rel { cdm:work_related_to_work cdm:resource_legal_influences_resource_legal cdm:resource_legal_amends_resource_legal
      cdm:resource_legal_contains_ep_opinion_on_resource_legal cdm:resource_legal_contains_eesc_opinion_on_resource_legal
      cdm:resource_legal_contains_cor_opinion_on_resource_legal }
    ?act cdm:resource_legal_adopts_resource_legal ?p . ?x ?rel ?p }
  UNION { ?act cdm:resource_legal_adopts_resource_legal ?p . ?p cdm:work_related_to_work ?x }
  ?x cdm:resource_legal_id_celex ?celex .
  OPTIONAL { ?x cdm:work_has_resource-type ?type }
  OPTIONAL { ?x cdm:work_date_document ?date }
} ORDER BY ?date LIMIT 100
```

- **What the codes mean:** `PC` Commission proposal (also amended proposals,
  and its opinions on the other institutions' positions), `SC` staff working
  document (`IMPACT_ASSESS` the impact assessment, `_SUM` its summary), `AP`
  Parliament's position, `AG` the Council's (common) position, with its statement
  of reasons, `AE`/`AC` Economic and Social Committee, `AR`/`IR` Committee of the
  Regions, `AB` ECB, `XX` often the EDPS.
- **The explanatory memorandum** is the start of the proposal's own text, before
  the recitals. The outline from `eurlex_structure` begins at the articles, so
  read the memorandum with `eurlex_fetch` from offset 0. It often comments on
  the articles one by one. In older proposals the outline can lack most articles.
- **To trace a provision,** compare the proposal, Parliament's and the Council's
  positions and the adopted act, each fetched. Article numbers usually shift on the way, so
  match by content.
- **The list is not complete.** Council working documents, trilogue
  papers and Parliament's committee reports and debates are not in it: say so when
  the question turns on them. For an act without a proposal in the list, look
  for its COM number in the act's preamble or text.
- Proposals say what the Commission wanted, not what was adopted. Do not
  present one as the law, and say when the adopted text departs from it.

## Commission guidelines, notices and communications

**On a known act,** run both searches, since each misses documents the other
finds (neither guidance document on Directive 2004/38 is linked to it). First
the links:

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?celex ?date ?title WHERE {
  ?act cdm:resource_legal_id_celex "32003L0088"^^xsd:string .
  { ?x cdm:resource_legal_based_on_resource_legal ?act } UNION { ?x cdm:resource_legal_related_to_resource_legal ?act }
  ?x cdm:resource_legal_id_celex ?celex .
  FILTER(REGEX(STR(?celex), "^5....(XC|DC)"))
  OPTIONAL { ?x cdm:work_date_document ?date }
  OPTIONAL { ?e cdm:expression_belongs_to_work ?x ; cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> ; cdm:expression_title ?title }
} ORDER BY DESC(?date) LIMIT 100
```

**Then, and for any other topic, by title** (the phrase in lower case; try the
act's number, `2004/38`, and its subject, `free movement of eu citizens`):

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?celex ?date ?title WHERE {
  VALUES ?kind { "XC"^^xsd:string "DC"^^xsd:string }
  ?w cdm:resource_legal_type ?kind ; cdm:resource_legal_id_celex ?celex .
  ?e cdm:expression_belongs_to_work ?w ; cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> ; cdm:expression_title ?title .
  FILTER(CONTAINS(LCASE(STR(?title)), "notion of state aid"))
  OPTIONAL { ?w cdm:work_date_document ?date }
} ORDER BY DESC(?date) LIMIT 50
```

- Use this rather than `eurlex_search`, which has no filter for these documents
  and times out on them unless the dates are narrow.
- `XC` is notices and guidelines in the OJ C series, `DC` other COM documents
  (communications, reports, white and green papers).
- **Check for a newer version.** Guidelines are replaced, and the old ones stay
  in the results (horizontal co-operation: 2011 and 2023). Use the
  newest unless the user asks about an earlier time, and say which one it is.
- Notices usually have no outline: read on by offset, and cite their own
  numbered paragraphs.
- Guidelines do not bind the Court. Never present them as the law itself.
- **Not covered:** guidelines from the European Data Protection Board and EU
  agencies, and Commission documents never published in the OJ or as COM, SWD
  or JOIN. Say so, and let the user choose.

## Full-text search of case law

Use the script **only when the search has to look inside the texts**:

| Need | Tool |
|---|---|
| CELEX, ECLI, case number, case or party name | MCP only |
| Cases interpreting or citing a known act, no particular wording in mind | MCP only (`eurlex_case_law` with `related_celex`, `eurlex_citations`) |
| Where a phrase stands in a known judgment | MCP only: fetch the text and look |
| Cases on a doctrine, phrase or concept, where the question is not about a particular article | script |
| Cases citing or interpreting a particular article | MCP, then one script search (see "Cases on a particular article") |
| Pending cases on an act, article or topic | script with `--pending` (see "Pending cases") |
| A name or nickname the title search does not find | script, after the MCP search |
| Text, quotation, metadata | always MCP, also for the script's hits (their CELEX and ECLI may be used as printed) |

An MCP timeout is no reason to run the script: retry the MCP call.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first search, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands, and never guess it:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/eurlex}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/eurlex/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

Run the script in the cloud sandbox (Python standard library only), one search at a
time; never loop through pages or queries to collect material in bulk:

```bash
python3 {SKILL_DIR}/scripts/case_law_search.py '"abuse of rights" tax' --type judgment --court C --from 2015-01-01
```

- Words must all occur; `"…"` is an exact phrase. `OR` does not keep phrases
  exact, so search alternative phrases separately. **Quote
  phrases:** `abuse of rights` unquoted finds the words anywhere (4,700 hits,
  against 382 quoted). A common phrase is best narrowed with a second term.
- `--type judgment|opinion|order`, `--court C|T|F` (Court of Justice, General
  Court, Civil Service Tribunal), `--from`/`--to`, `--newest`, `--page`,
  `--size`, `--language`. The result also says how many hits there are in all.
- Only texts in `--language` (default `EN`) are searched. Not every decision
  has been translated, so repeat the search in French (`--language FR` with the
  French term) before calling something absent.
- A hit only shows that the words occur, perhaps in a party's argument. The
  snippet is for choosing what to read: fetch the hit's CELEX with
  `eurlex_fetch` before relying on it, and quote from that, never from the
  snippet. If a hit has no CELEX, look the case number up with
  `eurlex_case_law`, and say so if the text cannot be fetched.
- **Type codes:** `ARRET` judgment, `ARRET_EXT` judgment published in extracts, `AVIS` Opinion of the Court (listed with
  `--type judgment`), `CONCL` AG opinion, `PPO_AG` AG view, `ORD` order; `_NP` marks
  a decision not published in the Reports. **`_DR` is only a summary notice of
  such a decision.** The search has then matched the notice, not the text. The
  full text exists under the same CELEX, usually only in French and the
  language of the case: if `ENG` is not found, fetch `FRA`, and search again
  with `--language FR`.
- A blank case name is not in the data. Take it from `eurlex_case_law`, or
  leave it out.
- **`SEARCH FAILED` (exit 1) is not a negative result.** The service is
  undocumented and may change or refuse. Retry once, then tell the user that
  full-text search is unavailable, and go on with the MCP tools.
- Tell the user that the hits come from a full-text search of InfoCuria, and
  with which query. If you add a case that the search did not return, say so
  and why, and read it like the others.

## Pending cases

`--pending` searches the cases that InfoCuria lists as pending, and the documents
in them: requests for a preliminary ruling, OJ notices, AG opinions, orders.

```bash
python3 {SKILL_DIR}/scripts/case_law_search.py '"2016/679" "article 6"' --pending --size 50
```

- Give the act's number as a phrase (`"2016/679"`, `"93/13"`), and the article as
  another. `--from`, `--to` and `--newest` go by the date the case was lodged.
  `--type` does not apply.
- **A hit only shows that the words occur somewhere in the case's documents.**
  Judge from the passages whether the case is about the provision, and leave
  out or list separately those that only mention it.
- **The questions referred** are in the OJ notice: fetch the CELEX the script
  prints with `eurlex_fetch`. It usually comes two to four months after the
  case was lodged. If it is not found, say so, and give the link
  `https://curia.europa.eu/juris/liste.jsf?num=C-323%2F26&language=EN`, where the
  request itself often is.
- **The newest cases are missed.** Until a document is published, two to three
  months after lodging, a case is found only by its name. Tell the user this
  whenever you list pending cases, with the date of the search.
- A pending case decides nothing. If there is an AG opinion, say that it does not
  bind the Court.

## Quoting a paragraph of a judgment or opinion

Find the paragraph's `offset` with `eurlex_structure`, and fetch from there as
plain text in the same language; do not page from the start. Beyond the 300
entries the outline can hold, go on by offset and read the paragraph numbers in
the text.

**Check the outline before using it.** It should run to about the end of the
text, with each number once. It can take a section heading for a paragraph
("4. Rules in other Member States" as paragraph 4 of the AG's opinion in Bosman)
or a table cell. So check that the fetched passage begins with N and reads as a
paragraph, not a heading, and that N-1 or N+1 is next to it.

Quote verbatim with the paragraph number, keeping the source's characters (curly
quotes, non-breaking hyphens). Never reconstruct a paragraph from memory; if
the fetched text does not contain it, say so.

The same goes for describing a case: state its facts and reasoning, and cite
paragraphs, only from text you have fetched. Mark anything from memory as such,
case names included. If a document could not be fetched, say that; do not guess
why.

**No outline, or paragraph N is not in it.** Common: most judgments before 2010,
some from 2026 and some AG opinions have the number at the start of the paragraph's
own line ("75 That provision …", in old texts "8IN THE ABSENCE …"), which the
outline misses, whatever the tool's note says. Fetch the text (`max_chars` 50000,
then on by offset) and find N between N-1 and N+1. In a few old texts the numbers
stand inside running text ("… INVALID . 15 ON THE OTHER HAND"). Numbers in quoted
legislation ("1. Member States …") and in the summary are not paragraphs. Only
if the grounds carry no numbers (Van Gend en Loos, 61962CJ0026) quote the
passage and cite the case by its report page.

## Consolidated versions

`eurlex_consolidated` returns the version that applies today, or with `date` the
one that applied on that day.

- **Before the act's first consolidation** there is an error naming its date:
  use the OJ text, and say so.
- **`upcoming_consolidation_date`** means that a later version is already
  published. Mention it if the wording matters.
- **"No consolidated version available"** does not show that the act is
  unamended: check with `eurlex_citations`.
- Report `consolidation_date` with every quotation. Consolidated text has no
  legal effect; where exact wording is decisive, check the OJ text too.

## Authentic language

Judgments are authentic only in the language of the case (usually the
referring court's). If the user's argument turns on exact wording, fetch
that language too and quote both. The query under "About a case" gives the
language; it is also in a footnote at the very end of the judgment.

## When something is missing

- **"Document not found" for a CELEX ending in `(01)`, `(02)` …** (most
  notices before October 2023, Council positions, Opinions of the Court such as
  1/17 and 1/20, some AG opinions): a known fault in the server up to
  2.5.4, not a missing document. The text is on EUR-Lex: give the user the link
  (`https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:52016XC0719(05)`),
  say that you have not read it, and offer to work from the PDF if they
  attach it.
- **"Ambiguous alternatives (HTTP 300)":** a fault in fetching, not a missing
  document. Try `FRA`, then another language; if all fail, give the EUR-Lex link
  as above.
- **"Document not found" otherwise:** check the CELEX with `eurlex_case_law` or
  `eurlex_search`, and try another language (`FRA` is the most complete for case
  law). If the document exists, perhaps only as PDF, give the user the EUR-Lex
  link.
- **A timeout is not a negative result.** Any tool that queries Cellar can
  time out, also on a good query, `eurlex_search` most often. Retry the same
  call; if a search fails again, reword it (drop a term, use the party name, add
  `resource_type` or dates). Never report a source as absent because of a timeout.
- **Truly absent from Cellar** (some early orders, unpublished AG opinions,
  material from before electronic publication): say so and give the
  InfoCuria search URL for the user to check manually:
  `https://curia.europa.eu/juris/liste.jsf?num=C-131%2F12&language=EN`.
  Do not guess text.

## Citing

- Case law: *Case C‑131/12 Google Spain, ECLI:EU:C:2014:317, para 80.* Give
  the ECLI (from `eurlex_case_law`, or the script's hit) and the EUR-Lex URL
  `https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:62012CJ0131`.
- Legislation: article + paragraph + the act's full title once, then short
  title; for consolidated text add "as consolidated on <consolidation_date>".
- Preparatory works and guidelines: number, title or type, and section, paragraph
  or page: *COM(2021) 206 final, explanatory memorandum, section 5.2.2*;
  *Commission Notice on the notion of State aid, OJ C 262, 19.7.2016, p. 1, para 7.*
- Match the user's language in your reply but keep quotes in the language
  fetched, with your own translation after if the user writes Norwegian.

## Scope boundaries

EEA law as applied by the EFTA Court → `efta-court`. Whether and when an EU
act was incorporated into the EEA Agreement, EEA Joint Committee Decisions
not yet in the OJ, EFTA's consolidated EEA annexes → `eea-lex` (it gives the
CELEX of a JCD that is in the OJ; quote that here). ECHR case law → `hudoc`.
Council of Europe treaties → `ets`. Norwegian implementation of EU/EEA acts
→ `lovdata-api` / `lovdata-pro`; Norway's treaty commitments → `norges-traktater`.
