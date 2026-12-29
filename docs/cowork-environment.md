# The Cowork environment: facts the skills build on

Measured in cloud Cowork sessions, mostly 2026-09-30 and 2026-10-07 (Windows 11,
desktop app 2.26454.0). Cowork has been cloud-only since 6 October 2026, so the
skills do not tell cloud and local sessions apart. How a skill uses the local
shell is in `shared/local-route/local-route.md`.

## Where things run

| | Tool | Egress IP | Skill files | Notes |
|---|---|---|---|---|
| Cloud sandbox | `Bash` | Anthropic's | yes, under `/root/.claude/plugins/` | hostname `vm`; `/mnt/user-data/{outputs,uploads,working}` |
| Browser pane | `mcp__remote-devices__Claude_Browser__*` | the user's | n/a | persistent profile with the user's logins |
| Local shell | `mcp__remote-devices__device_bash` | the user's, no logins | no | Ubuntu 22.04 VM (Hyper-V and bubblewrap, unprivileged; a user's computer has also reported `platform: linux`, 2026-12-26); can answer "Workspace still downloading" for some minutes, also mid-session; needs a connected folder, seen at `$HOME/mnt/<folder>/` |

- `$CLAUDE_SKILL_DIR` and `$CLAUDE_PLUGIN_ROOT` are empty in `Bash`: hence the
  "Skill directory" snippet.
- Plugin MCP servers run on the user's device (`mcp__remote-devices__plugin_…`).
- The `mcp__remote-devices__…` tools are deferred and load only with ToolSearch
  `select:…`; a keyword search can miss them. "It is in the tool list" is not a
  usable test. The browser tools do come with a search for `Claude_Browser`.
- `request_access` is missing in some environments.

## Moving files

- **Local to cloud:** `device_stage_files` copies a file from the connected
  folder to `/mnt/user-data/uploads/<folder>/<path>`, read-only, at most 400 MB a
  file and 500 MB a call. Without it the cloud sees nothing of the folder.
- **Cloud to local:** `device_commit_files`; **to the user:** `SendUserFile`.
  Tested sizes are in `docs/zotero-ready.md`. `present_files` does not exist in
  cloud sessions.
- **Scripts to the local shell:** `pack_for_local.sh` prints a list of sha256 sums,
  and the local shell downloads the files from GitHub and checks them. A base64
  copy through the chat is only the fallback: the model has to type it all.
- **Browser to cloud, for a file:** a result of `javascript_tool` that is too long for the chat is saved as a file in the
  cloud workspace, and Claude is told the path. Seen once, in a cloud session on 2026-12-29: 133,000 characters of base64, with checksums that
  matched. An earlier measurement was an error above some 49,000 characters, so the helpers still keep their answers under 45,000. Not
  documented by Anthropic. `iat` uses it for PDFs: fill short results up, send size and SHA-256, check both, and have the
  user's download as the fallback. It may suit hudoc (the official PDF, when the script is challenged) and eu-agreements-treaties (long
  declarations). It does not help icj, where the browser pane itself is not let through, nor lovdata-pro, where storing
  Lovdata's text as files must first be held against its terms (`docs/lovdata-pro-terms.md`).
- A browser helper is pasted, never fetched and `eval`ed: the safety check blocks
  that as "Code from External" (2026-09-30).

## The local VM's tools (2026-10-07)

Python 3.10.12 (`local_python.sh` gets 3.13), pip 25.3, venv, tesseract 4.1.1
(`eng` and `osd` only), jq 1.6, curl 7.81, qpdf, gs, pdftoppm; pypdf, pikepdf,
reportlab, Pillow and img2pdf. No PyMuPDF. 5.3 GB free on `/sessions`.

## Which hosts answer the cloud sandbox (2026-10-07)

| Answer | Hosts |
|---|---|
| 200 | hudoc and icj (front page only; documents and PDFs got 403), eftacourt, treaties.un.org, api.zotero.org, nb.no, api.nb.no, the Publications Office's SPARQL endpoint |
| 403 (Cloudflare) | rm.coe.int, coe.int/conventions, consilium |
| 405 (Varnish) | lovdata.no, api.lovdata.no |
| 202 (AWS WAF challenge) | eur-lex |

A host can also judge the User-Agent: see "Honest User-Agent" in `CLAUDE.md`,
with later results for rm.coe.int. **Telling a block by the site from one by the
sandbox:** the site's comes after the proxy has answered `200 Connection
Established`; the sandbox's own allowlist gives `000` with `connect_rejected`.

## If the local shell ever disappears

The fallback considered was a small local MCP server in a plugin, packaged as the
eurlex plugin's is: fixed tools only, hard-coded hosts and output paths, no
generic fetch or exec, Node or `uv` rather than the Microsoft Store Python (it
redirects `AppData`). It would run unsandboxed on Windows, so it must stay small.
