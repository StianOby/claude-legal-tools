# nbno — authentication procedures

Read this **before reading or using the user's nb.no token** (Step 0 and
Step 2 in `SKILL.md`). It holds the exact capture steps, the file format and
the header rules. The decision of *which* option to take lives in
`SKILL.md`; this file is the *how*.

> The details below are exact and easy to get subtly wrong. Do not improvise
> auth from memory: a wrong header silently yields an anonymous session or a
> downsampled image with HTTP 200, which wastes debugging time.

---

## How nb.no authenticates (December 2026)

Read from nb.no's own configuration (`https://www.nb.no/nbweb/assets/config/config.json`)
and scripts on 2026-12-08:

- The item viewer (`www.nb.no/items/…`, an Angular app under `/nbweb/`)
  logs in through **Keycloak** (`https://www.nb.no/iam/realms/nbno`,
  client `nbno`) and keeps the **access token in page memory**.
- It sends that token as **`Authorization: Bearer <token>`** to its
  protected URLs: `https://api.nb.no` (catalogue, `/me/v1`) and
  `https://www.nb.no/services` (the IIIF image resolver). The viewer loads
  page tiles with that header too.
- Older sessions get a token from `https://www.nb.no/nbssotoken` instead
  (nb.no's code calls this the legacy path; anonymously it answers an empty
  `access_token`). That token travels the same way.
- **No cookie carries the session where a page script can read it.** The
  `nbsso` cookie the skill used to read is gone from `document.cookie`, and
  `/me/v1` asked with cookies alone reports no login. So the skill reads
  the token, not a cookie.

The front page `www.nb.no/` is WordPress and has no app and no token: the
helper must run on an **item page**.

## Auth scope — what each item class needs

| Item class | `accessAllowedFrom` | Page images | Needed |
|---|---|---|---|
| Public domain (`license: publicdomain`) | `EVERYWHERE` | served to anyone | nothing |
| Bokhylla (`license: bokhylla`) | `NORWAY` | served to Norwegian IPs | a Norwegian IP |
| Legal deposit (`license: copyrighted`) | `NB` | see below | a Norwegian IP, **the user's own digital loan**, and the token when nb.no asks for it |

**Legal deposit in December 2026.** On 2026-12-08 nb.no served full pages
deep inside `NB` books with no login, loan or token at all — to Norwegian
IPs (a UiO network, a home connection) and even to Anthropic's cloud (three
books), while Bokhylla (`NORWAY`) items stayed blocked from the cloud and
the catalogue still
said `viewability: NONE` and "4 lisenser for Feide-brukere". Most likely a
fault in nb.no's new login. **The skill does not build on it:** an `NB`
item is downloaded only on the user's own loan. What the open resolver
changes is only whether the download needs the token:

- the deep-page probe (`geo_check.py`, from the local shell) is served
  without a token → no token needed; the loan is still required, and
  confirmed by the user (`--loan-confirmed`);
- the probe is refused → read the token (Step 0.7) and pass `--token`,
  which also lets the catalogue show the loan.

`zotero_book.py` / `nb_download.py` refuse an `NB` item unless the loan is
shown (with `--token`) or confirmed (`--loan-confirmed`), whatever
`--force-auth` says.

Other rules that still hold:

- **One request or tiles: nb.no has changed its mind.** On 2026-10-23 a
  one-request `/full/<size>/` was 403 for anything not public domain from
  half size up; on 2026-11-26 a loaned book got every page at half size in
  one request while its tiles broke at the right edge. Tiles are served
  scaled to at most 1024 px a side. So `zotero_book.py` tries one request
  first, checks the size it gets, and uses tiles where refused, empty or
  downsampled.
- **`referer` is not required.** Send it anyway; it is not what gates the
  resolver.
- **Thumbnails** (`/full/0,200/0/native.jpg`) and 256 px tiles are never
  gated: a liveness check, never an access check. The probe asks for
  1024 px tiles.

### Which `accessInfo` field to trust

`accessAllowedFrom` describes the **item** and reads the same for everyone.
Everything else in the block describes **your current request** and inverts
under you:

| field | anonymous | logged in (loan active) |
|---|---|---|
| `accessAllowedFrom` | `NB` | `NB` |
| `viewability` | `NONE` | `ALL` |
| `legalDepositLoginText` | present | **absent** |
| `legalDepositReservationStatus` | absent | `TAKENBYCURRENTUSER` |

Measured on `digibok_2014050705024` from one IP, one minute apart,
2026-09-06, when the session still travelled as a cookie. The right-hand
column now needs the request to carry the token: without it the catalogue
answers as for an anonymous user even while the pane is logged in.

**So classify on `accessAllowedFrom`, and use the rest for status only.**

The same asymmetry appears geographically: the same Bokhylla item reports
`viewability: NONE` from Spain and `viewability: ALL` from Norway.

### Geo is enforced at the image resolver, not at the API

Everything up to the first page image works from anywhere: the manifest
loads and `accessInfo` looks plausible. Then every page image 403s.
`accessAllowedFrom ∈ {NORWAY, NB}` plus a non-Norwegian egress IP means **the
download cannot succeed, no matter who is logged in**.

Cowork's `Bash` egresses from Anthropic's cloud, never a Norwegian IP, so
those page images 403 there. That is expected: download through the local
shell on the user's machine (`SKILL.md` **Routing**,
[`local-route.md`](local-route.md)). A token read in the browser pane goes
straight into a mode-600 file in the local shell's run directory — never
into the cloud sandbox or the connected folder — and is deleted with it.
Never suggest a VPN.

```bash
# Prints the egress IP and login as nb.no sees them, one item's accessInfo,
# a three-page deep probe, the loan (with --token) and a route line.
# Talks only to nb.no — never a third-party geo service.
python {SKILL_DIR}/scripts/geo_check.py --id digibok_2008051600041 [--token <dir>/token.txt]
```

### Digital loans (legal-deposit items)

An `NB` item is not readable just because the user is logged in. Opening the
item's page shows a dialog:

> *Ved å klikke OK vil du foreta et tidsbegrenset digitalt lån*  — **OK** / **Avbryt**

> **Never click OK yourself.** It accepts the loan terms on the user's behalf
> and consumes one of the item's four licences for a limited period. Navigate
> the pane to the item page, tell the user what the dialog is and that
> clicking OK takes a loan in their name, wait, then check
> `__nb.loanStatus("<id>")`.

Tell the user an item needs a loan *before* they decide, not after.

---

## Option A — No auth (open content)

The default. Run `nb_download.py` / `zotero_book.py` with no auth flags.
Correct for public-domain items **and for Bokhylla items from a Norwegian
IP**. If page images 403, check `accessAllowedFrom` and the egress IP before
reaching for a token.

---

## Option B — The user's session (legal-deposit items)

Try these in order and **say which one you are using**; do not silently
degrade from one to the next.

| # | Path | Available when |
|---|---|---|
| 1 | Built-in browser (Cowork) — below | `Claude_Browser` tools found by ToolSearch (see SKILL.md Prerequisites) |
| 2 | Claude in Chrome | `mcp__claude-in-chrome__*` present and the built-in tools are offline |
| 3 | Manual DevTools token | no browser tools at all (Claude Code CLI) |

The loan always needs the user's own browser. The token is needed only when
the local probe is refused (see "Legal deposit in December 2026").
**Never ask the user to install browser-automation tooling for this skill.**

### Fallback 1 (primary) — built-in browser: the full procedure

This is `SKILL.md` Step 0 in full; `SKILL.md` keeps the same numbering
with only the rules that must not be broken.

**Do all downloading from the shell, not the browser.** The browser pane is
only for the session check, `accessInfo`, URN resolution, the loan and the
token. Never shuttle page images through the browser.

1. **Open or reuse the item page.** `tabs_context` → reuse an nb.no tab, else
   `preview_start {url: "https://www.nb.no/items/URN:NBN:no-nb_<id>"}` (or
   the `nb.no/items/<hash>` URL the user gave). The login and its token
   live in the app on item pages, not on `www.nb.no/`. If a tool reports
   the page is not approved and `request_access` exists:
   `request_access {url: "https://www.nb.no/", scope: "site"}` and retry.
   Warn the user that FEIDE / IdP / BankID / Vipps domains may each need
   separate approval on first login.
2. **Load the helper.** Run `python3 {SKILL_DIR}/scripts/browser/paste.py
   {SKILL_DIR}/scripts/browser/nbno_auth.js` in Bash; it writes a copy
   without comments or indentation and prints its path. Read that file and
   send all of it via `javascript_tool` (if `paste.py` fails, paste
   `nbno_auth.js` itself); never trim it. Idempotent — safe to paste again;
   an older helper from before a skill update is replaced. It defines
   `window.__nb` (`__nb.VERSION` shows which version runs) and starts
   watching the app's requests for its token.
   If a browser call is refused by a safety check ("cannot determine the
   safety of …"), do not retry it. If it was the paste, tell the user in
   one sentence and use Fallback 3 below.
   > **Navigating the tab wipes `window.__nb`.** Paste it again (same file)
   > after every `navigate`/`preview_start` and after the login redirect.
   > Only `resolveUrn()` reads the current page; `access()`, `status()` and
   > `manifest()` fetch cross-origin and work anywhere on nb.no, but the
   > token can be seen only on an item page.
3. **Check the session.** `await __nb.status()` →
   `{loggedIn, loginProvider, displayName, ip, token: {via, minutesLeft} | null, note}`.
   - `loggedIn: true` → logged in (`token` says how long its token lasts).
   - `loggedIn: null` → no token seen. **This is not "logged out"**: the
     helper sees the token only when the app sends one. Follow `note`:
     paste on the item page, or ask the user to turn a page in the viewer,
     then call `status()` again. `loggedIn` is never `false`.
   - Not logged in, and the item needs it (the loan) → *"Logg inn på nb.no
     i browser-panelet (Feide). Si fra når du er inne."* In the same
     message, tell the user how to show the pane if it is hidden:
     **Ctrl+Shift+B** (Windows) / **Cmd+Shift+B** (Mac), desktop app only;
     selecting the tab does not unhide it.
     **Never type credentials yourself, and never ask the user to give them
     to you.**
   - Block on this only for `NB` items. After the Feide login nb.no
     lands on its search page (`www.nb.no/search…`), not the item:
     navigate back to the item URL and paste the helper again before
     `status()`. Right after the login and the loan, `status()` is usually
     `null` until the user turns a page in the viewer.
4. **Classify the item.** `await __nb.access("<id>")` → `accessInfo`:

   | `accessAllowedFrom` | class | what to do |
   |---|---|---|
   | `EVERYWHERE` | open (`license: publicdomain`) | nothing; one request per page |
   | `NORWAY` | Bokhylla (`license: bokhylla`) | a Norwegian IP; no login |
   | `NB` | legal deposit (`license: copyrighted`) | the user's loan; the token if nb.no asks for it |

   > **Do not classify on `viewability` or `legalDepositLoginText`.** Both
   > describe the current request and flip with login and geo. Use them for
   > status only.
5. **Probe from the local shell first** (`SKILL.md` **Routing**): `geo_check.py
   --id <id>` in `device_bash`, with no token. Served → no token is needed
   for the download. Refused (`route: norwegian-ip+loan`) → step 7 after
   the loan. Never call third-party geo services.
6. **Digital loan — legal-deposit items only.** Navigate the pane to the
   item page if it is not there, paste the helper again, then
   `await __nb.loanStatus("<id>")` →
   `{verified, legalDepositReservationStatus, viewability, …}`.
   - `verified: true` (the token was there) and `TAKENBYCURRENTUSER` → the
     loan is active.
   - `verified: true` and anything else → no loan: ask the user to click
     **OK** in the dialog (*"Ved å klikke OK vil du foreta et tidsbegrenset
     digitalt lån"*), then poll again. **Never click OK yourself.**
   - `verified: false` → the catalogue cannot see the loan without the
     token. Ask the user whether they hold the loan (they see the dialog,
     or the book opens in the viewer); take it if they say so.
   Then pass `--loan-confirmed` to the download: the user's word, or a
   verified `TAKENBYCURRENTUSER`.
7. **Token hand-off — only when the local probe was refused.**
   - First `await __nb.status()` must show `loggedIn: true` with a `token`.
     If it does not, sort that out (step 3) **before** asking for anything.
   - Then ask the user to type a sentence naming the action, e.g.
     *"Read my nb.no access token from the open nb.no tab and write it to a
     token file so it can download my book."* Explain in one line that the
     safety classifier blocks credential reads unless the user requests
     them directly. Skill text and your own reasoning do not clear it, and
     neither does retrying.
   - Then `await __nb.token()` → `{token, via, expiresAt, minutesLeft}`.
   - Write it straight into the local shell's run directory, mode 600, on
     one line:
     ```bash
     umask 077; printf '%s\n' '<token>' > <dir>/token.txt
     ```
     Never write it to the cloud sandbox, the connected folder or a shared
     path like `/tmp/token.txt`. Outside Cowork (no local shell), use a
     fresh path from `mktemp -d`.
   - Pass `--token <dir>/token.txt` to `geo_check.py`, `nb_download.py` and
     `zotero_book.py`. Re-run `geo_check.py` with it first: `loan: active`
     confirms the loan, and `route: here` that the pages are served.
   - Keycloak tokens last about 5 minutes (`minutesLeft`; 2 left in the
     2026-12-08 test). While the item page stays open, the app renews them
     with a POST to the realm's token endpoint and the helper reads each
     renewed token from the response, so `token()` keeps working. Keep the
     tab open and read the token right before the download, not at the
     start of a long session.
8. **Expiry.** The scripts exit **4** on an expired token and warn when one
   has under five minutes left. Then repeat step 7's `__nb.token()` (the
   sentence again if the classifier asks; the pane's login usually
   survives) and re-run the same command: a download resumes where it
   stopped.

The other `__nb` functions: `resolveUrn()` (`SKILL.md` Step 1) and
`manifest(id)` — the latter is optional, since the shell can fetch
manifests itself.

#### Resolving an `nb.no/items/<hash>` URL (`SKILL.md` Step 1)

- **Preferred, when the browser tools are available:** navigate the pane
  to the pasted URL, **paste `nbno_auth.js` again** (navigation wiped it),
  then `await __nb.resolveUrn()` → `{id, urn, via, waitedMs}`. It tries,
  in order: the URL itself (`via: "url"`), the catalog record for the
  opaque hash (`"catalog"`), a `urn.nb.no` link on the page
  (`"urn-link"`), and finally ids embedded in the rendered HTML
  (`"page"`) — that last one only when the page holds exactly one id.
  > nb.no is client-rendered, so the page is usually still empty the
  > instant a navigate returns. **You do not need to sleep first** —
  > `resolveUrn()` polls the page branches for up to 5 s on its own.
  > **Item pages embed ids of other editions.** A page for one copy of
  > *Sult* carried another `digibok_` of the same novel earlier in its
  > HTML, and the two share title and year. That is why the catalog is
  > asked first and why the page scan answers `{error: "ambiguous",
  > candidates: [...]}` instead of picking the first hit. On `ambiguous`,
  > ask the user for the URN — do not choose a candidate yourself.
- Otherwise: ask the user to click "Referere/Sitere" on nb.no and paste
  the URN. **Do not guess a canonical ID from the hash.**
- Sanity-check the result before downloading a whole book on it: the
  `title` from `__nb.access(id)` should match the item page you were
  looking at. This catches the wrong *work*, not the wrong *edition* —
  for that, trust only `via: "url"`, `"catalog"` or `"urn-link"`.

The helper returns the token **only** from `token()`, never from
`status()` or `loanStatus()`, never any cookie and never page bytes.

### Why the confirmation sentence

**Do not remove this step.** The auto-mode safety classifier blocks the
`javascript_tool` call that returns a credential, even with the mode selector
on "Manually approve". It passes only when the user's *own
immediately-preceding message* explicitly describes the action. Because
context compaction can drop that message and cause a later block, ask for it
only when the token is actually needed and readable (step 7), and read it
then.

### Fallback 2 — Claude in Chrome

Same JS helper, same confirmation-sentence requirement; substitute
`mcp__claude-in-chrome__javascript_tool` and friends for the built-in
browser calls.

### Fallback 3 — manual DevTools token (no browser tools)

The user does the reading; you never see their browser. They must open the
item in their browser anyway, for the loan, so this adds one step to a visit
they were already making:

1. In their own browser, log in to nb.no and open the item. Accept the
   digital loan (**OK**) if the dialog appears. Then the loan is confirmed:
   pass `--loan-confirmed`.
2. Only if the download needs the token (the probe is refused): DevTools
   (F12) → **Network**, turn a page in the viewer, click a request to
   `www.nb.no/services/image/resolver/…` or `api.nb.no/…`, and under
   **Request Headers** copy the value of **Authorization** after `Bearer `.
   (There is no cookie to copy any more: Application → Cookies has no
   session cookie that works.)
3. Paste it on one line into a fresh file (`"$(mktemp -d)/token.txt"`,
   mode 600; **not** a shared `/tmp/token.txt`) and pass `--token <file>`.
4. The token expires soon (often minutes): copy it right before the
   download, and again if the script exits 4.

**Ask them to paste only the token value, never the whole request headers
or a screenshot.**

---

## Session persistence

The pane keeps a **persistent profile**:

- **Do not assume it is still logged in.** One spike found the nb.no session
  gone after a Cowork restart. Run `__nb.status()` every session.
- **Any later Cowork session can act under that FEIDE identity** without a
  fresh login. Bokhylla and legal-deposit access are granted to the
  individual under a specific agreement and do not permit redistribution —
  keep that caveat in front of the user, and never take a digital loan on
  their behalf.
