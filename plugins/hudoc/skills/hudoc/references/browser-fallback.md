# Fallback: the built-in browser

For when HUDOC's Cloudflare check blocks `scripts/hudoc.py`. `{SKILL_DIR}` is the
path found under "Skill directory" in SKILL.md.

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
   comments or indentation (about 38,000 characters instead of 53,000) and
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
| `paragraph <ref> 10 --in ranzoni` | `await __hd.paragraph("001-195909", 10, 1, "ranzoni")` |
| `opinions <ref>` | `await __hd.opinions("001-195909")` — each with its `offset` for `page()` |
| `grep "phrase" judgment.txt` | `await __hd.grep("001-57619", "inhuman or degrading")` — literal; hits carry their `part` (`judgment`, `operative part`, an opinion's heading, `footnotes`) and paragraph number |
| reading the file | `await __hd.page("001-57619", offset)` — follow `next` until `null` |

Every call returns at most 45 000 characters. The text lives in the tab, not
the sandbox: quote from what `paragraph()`/`grep()`/`page()` return, and
cite `source_url` as usual. `resolve()`/`load()` answer `ambiguous` or `no_match` with `candidates` when a name
fits several cases or none; `search()` gives `next` when rows are left. `paragraph()` returns the judgment's own
paragraph (with the same `note`, `same_number` and `not_the_paragraph`) unless a fourth argument names another part, and works as the CLI
command does (**Whose paragraph is it?** in SKILL.md; the `in` value an error lists is this argument). For the dispositif,
`grep` for `FOR THESE REASONS`.

Without the browser tools (not in Cowork), tell the user HUDOC is blocking
the script right now and to try again in a few minutes.
