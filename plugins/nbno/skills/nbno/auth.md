# nbno — login and loan procedures

Read this **before Step 0 and Step 2 in `SKILL.md`** for a legal-deposit
(`NB`) item. It holds the exact steps and the reasons behind them. The
decision of *which* option to take lives in `SKILL.md`; this file is the
*how*.

> The details below are exact and easy to get subtly wrong. Do not improvise
> from memory: an anonymous answer looks like a normal one, and a refused
> page can come back as a small image with HTTP 200.

---

## How nb.no authenticates (December 2026)

Read from nb.no's configuration (`https://www.nb.no/nbweb/assets/config/config.json`),
its scripts and its answers on 2026-12-08:

- The item viewer (`www.nb.no/items/…`, an Angular app under `/nbweb/`)
  logs in through **Keycloak** (`https://www.nb.no/iam/realms/nbno`,
  public client `nbno`, Feide / ID-porten / Google / Microsoft).
- Its access tokens are **DPoP-bound** (RFC 9449): each request carries
  `Authorization: DPoP <token>` and a `DPoP` proof signed by a key the
  browser keeps. `api.nb.no` ignores a plain `Authorization: Bearer`
  header and answers as to anyone. **So no token or cookie can be carried
  over to a script**: a token copied out of the browser counted as
  anonymous (Cowork test, 2026-12-08). The client accepts only nb.no's own
  redirect addresses and has no device login, so a script cannot log in by
  itself either.
- What the skill uses the browser for is therefore only what the app
  itself is told: who is logged in (`/me/v1`) and the item's record with
  the user's loan. The helper reads those answers from the app's own
  requests (below). The page requests themselves carry no login.

The front page `www.nb.no/` is WordPress and has no app: the helper must
run on an **item page** (or the app's search page).

## Auth scope — what each item class needs

| Item class | `accessAllowedFrom` | Page images | Needed |
|---|---|---|---|
| Open (`license: publicdomain`, `cc…`, a few `copyrighted`) | `EVERYWHERE` | served to anyone | nothing |
| Bokhylla (`license: bokhylla`) | `NORWAY` | served to Norwegian IPs | a Norwegian IP |
| Library item (`license: copyrighted`; seen on newspapers and pictures) | `LIBRARY` | served on a Norwegian library's network | such a network; no login or loan |
| Legal deposit (`license: copyrighted`) | `NB` | see below | a Norwegian IP and **the user's own digital loan** |

**Open is not the same as out of copyright.** In a sample of about 2,500
digitised books, newspapers and journals (2026-12-17), more than half of the
`EVERYWHERE` items were CC-licensed and a few `copyrighted`. `license` and
`isPublicDomain` say which. nb.no's own download is a third question:
`accessInfo.actions` in the single-item record (not in search results) holds
`download` where nb.no offers one, and the item page shows its **Last ned**
button on the same items. The file is at the manifest's `rendering` address
(`api.nb.no/catalog/v1/generate?urn=…`), which answers 401 for every other
item; `nb_file.py` fetches it. All public-domain and CC items sampled had it; the
`EVERYWHERE` books marked `copyrighted`, Bokhylla and legal deposit did not.

**Library items.** nb.no labels `LIBRARY` "Tilgang i norske bibliotek". Its
catalogue answers `viewability: ALL` on a network it accepts (seen on a
university network, 2026-12-17). The scripts read such an item only on that
answer, and never from the cloud.

**Legal deposit in December 2026.** On 2026-12-08 nb.no served full pages
deep inside `NB` books with no login or loan at all — to Norwegian IPs (a
UiO network, a home connection) and even to Anthropic's cloud, while
Bokhylla (`NORWAY`) items stayed blocked from the cloud and the catalogue
still said `viewability: NONE` and "4 lisenser for Feide-brukere". Most
likely a fault in nb.no's new login. **The skill does not build on it:** an
`NB` item is read only on the user's own loan, from the user's
machine, and `nb_pages.py` refuses one without
`--loan-confirmed`, whatever `--force-auth` says.

**When nb.no closes the hole**, the deep-page probe from the user's machine
answers 403 (`route: norwegian-ip+loan`) and the skill cannot read
legal-deposit books at all: their pages will then be served only to nb.no's
own viewer. Tell the user so, and point them to the viewer. Do not look
for ways around it (copying tokens or keys, forging DPoP proofs, fetching
pages in the browser): the maintainer decided on 2026-12-08 to revisit the
question then (`troubleshooting.md`).

Other rules that still hold:

- **One request or tiles: nb.no has changed its mind.** On 2026-10-23 a
  one-request `/full/<size>/` was 403 for anything not public domain from
  half size up; on 2026-11-26 a loaned book got every page at half size in
  one request while its tiles broke at the right edge. Tiles are served
  scaled to at most 1024 px a side. So `nb_pages.py` tries one request
  first, checks the size it gets, and uses tiles where refused, empty or
  downsampled.
- **`referer` is not required.** Send it anyway; it is not what gates the
  resolver.
- **Thumbnails** (`/full/0,200/0/native.jpg`) and 256 px tiles are never
  gated: a liveness check, never an access check. The probe asks for
  1024 px tiles.

### Which `accessInfo` field to trust

`accessAllowedFrom` describes the **item** and reads the same for everyone.
Everything else in the block describes **the current request** and inverts
under you:

| field | anonymous | logged in (loan active) |
|---|---|---|
| `accessAllowedFrom` | `NB` | `NB` |
| `viewability` | `NONE` | `ALL` |
| `legalDepositLoginText` | present | **absent** |
| `legalDepositReservationStatus` | absent | `TAKENBYCURRENTUSER` |

Measured on `digibok_2014050705024` from one IP, one minute apart,
2026-09-06. The right-hand column now shows only in the app's own
(DPoP-signed) answer, which the helper reads (`loanStatus()`); a script's
request always gets the left-hand column.

**So classify on `accessAllowedFrom`, and use the rest for status only.**

The same asymmetry appears geographically: the same Bokhylla item reports
`viewability: NONE` from Spain and `viewability: ALL` from Norway.

### Geo is enforced at the image resolver, not at the API

Everything up to the first page image works from anywhere: the manifest
loads and `accessInfo` looks plausible. Then every page image 403s.
`accessAllowedFrom ∈ {NORWAY, NB}` plus a non-Norwegian egress IP means **the
pages cannot be had, no matter who is logged in**.

Cowork's `Bash` egresses from Anthropic's cloud, never a Norwegian IP. That
is expected: read through the local shell on the user's machine
(`SKILL.md` **Routing**, [`local-route.md`](local-route.md)). Never suggest
a VPN.

```bash
# Prints the egress IP as nb.no sees it, one item's accessInfo, a
# three-page deep probe and a route line. Talks only to nb.no — never a
# third-party geo service.
python {SKILL_DIR}/scripts/geo_check.py --id digibok_2008051600041
```

### Digital loans (legal-deposit items)

An `NB` item is not readable just because the user is logged in. Opening the
item's page shows a dialog:

> *Ved å klikke OK vil du foreta et tidsbegrenset digitalt lån*  — **OK** / **Avbryt**

Since December 2026 the dialog also has a checkbox that must be ticked
before OK works: *"Jeg bekrefter med dette at min bruk er til forsknings- og
dokumentasjonsformål"* (the user declares research or documentation use,
under §§ 1-10a/1-10b of the regulation to the copyright act).

> **Never tick the box or click OK yourself.** The box is the user's own
> declaration, and OK accepts the loan terms on their behalf and consumes
> one of the item's four licences for a limited period. Navigate the pane
> to the item page, tell the user what the dialog is, that the box declares
> research or documentation use and that OK takes a loan in their name,
> wait, then check `__nb.loanStatus("<id>")`.

Tell the user an item needs a loan *before* they decide, not after.

---

## Option A — No auth (open content)

The default. Run `nb_pages.py` with no auth flags.
Correct for public-domain items **and for Bokhylla items from a Norwegian
IP**. If page images 403, check `accessAllowedFrom` and the egress IP.

---

## Option B — The user's loan (legal-deposit items)

The page requests need no login, only the loan's confirmation
(`--loan-confirmed`): seen in the browser, or said by the user. Try these
in order and **say which one you are using**; do not silently degrade from
one to the next.

| # | Path | Available when |
|---|---|---|
| 1 | Built-in browser (Cowork) — below | `Claude_Browser` tools found by ToolSearch (see SKILL.md Prerequisites) |
| 2 | Claude in Chrome | `mcp__claude-in-chrome__*` present and the built-in tools are offline |
| 3 | The user's own browser | no browser tools at all (Claude Code CLI), or the helper paste is refused |

**Never ask the user to install browser-automation tooling for this skill.**

### Fallback 1 (primary) — built-in browser: the full procedure

This is `SKILL.md` Step 0 in full; `SKILL.md` keeps the same numbering
with only the rules that must not be broken.

**Fetch pages from the shell, not the browser.** The browser pane is
only for the session check, `accessInfo`, URN resolution and the loan.
Never shuttle page images through the browser.

1. **Open or reuse the item page.** `tabs_context` → reuse an nb.no tab, else
   `preview_start {url: "https://www.nb.no/items/URN:NBN:no-nb_<id>"}` (or
   the `nb.no/items/<hash>` URL the user gave). The login lives in the app
   on item pages, not on `www.nb.no/`. If a tool reports the page is not
   approved and `request_access` exists:
   `request_access {url: "https://www.nb.no/", scope: "site"}` and retry.
   Warn the user that FEIDE / IdP / BankID / Vipps domains may each need
   separate approval on first login.
2. **Load the helper.** Run `python3 {SKILL_DIR}/scripts/browser/paste.py
   {SKILL_DIR}/scripts/browser/nbno_auth.js` in Bash; it writes a copy
   without comments or indentation and prints its path. Read that file and
   send all of it via `javascript_tool` (if `paste.py` fails, paste
   `nbno_auth.js` itself). It holds only what the login and loan checks
   need, so send it whole on every paste: no dropped functions, no
   shortened messages. Idempotent — safe to paste again;
   an older helper from before a skill update is replaced. It defines
   `window.__nb` (`__nb.VERSION` shows which version runs) and starts
   watching the answers nb.no gives the app.
   If a browser call is refused by a safety check ("cannot determine the
   safety of …"), do not retry it. If it was the paste, tell the user in
   one sentence and use Fallback 3 below.
   > **Navigating or reloading the tab wipes `window.__nb`.** Paste it again
   > (same file) after every `navigate`/`preview_start` and after the login
   > redirect. `access()` works anywhere on nb.no; `status()`
   > and `loanStatus()` see only what the app asks **after** the paste.
3. **Check the session.** `await __nb.status()` →
   `{loggedIn, loginProvider, displayName, ip, seenMinutesAgo, note}`.
   - `loggedIn: true` → logged in: the app has sent a signed request to
     nb.no's API since the paste (it signs them only for a logged-in
     user). `loginProvider` and `displayName` are usually `null`: the app asks
     `/me/v1` only when it starts, before any paste.
   - `loggedIn: null` → no signed request seen since the paste. **This is
     not "logged out"**: turning pages does not make the app ask (page
     images carry no login). Reopen the item by an in-app search (below),
     then call `status()` again. Still `null` after that → the user is
     most likely not logged in: ask them to log in. `loggedIn` is never
     `false`. If the user has already said they are logged out, skip the
     search and ask for the login.
   - **In-app search — do it yourself, not the user.** With the pane's
     click and type tools, type the title, plus the author if known, in the site's own
     search field, press Enter, and click the hit that is the item (check
     year and edition; `loanStatus("<id>")` with `source: "app"` confirms
     it was the right one). Never `navigate` to a search or item URL, and
     never reload: both wipe the helper, and the app sends its signed
     requests while the page loads, before you can paste again. Searching
     and opening an item take no loan; if the loan dialog appears, leave it
     to the user (step 6). Ask the user to do the search only if the
     clicks fail or are refused.
   - Not logged in, and the item needs it (the loan) → *"Logg inn på nb.no
     i browser-panelet (Feide). Si fra når du er inne."* In the same
     message, tell the user how to show the pane if it is hidden:
     **Ctrl+Shift+B** (Windows) / **Cmd+Shift+B** (Mac), desktop app only;
     selecting the tab does not unhide it.
     **Never type credentials yourself, and never ask the user to give them
     to you.**
   - Block on this only for `NB` items. After the Feide login nb.no
     lands on its search page (`www.nb.no/search…`), not the item: paste
     the helper there, then open the item by an in-app search.
4. **Classify the item.** `await __nb.access("<id>")` → `accessInfo`:

   | `accessAllowedFrom` | class | what to do |
   |---|---|---|
   | `EVERYWHERE` | open (see `license`) | nothing; one request per page |
   | `NORWAY` | Bokhylla (`license: bokhylla`) | a Norwegian IP; no login |
   | `LIBRARY` | library item | a Norwegian library's network; no login or loan |
   | `NB` | legal deposit (`license: copyrighted`) | a Norwegian IP and the user's loan |

   > **Do not classify on `viewability` or `legalDepositLoginText`.** Both
   > describe the current request and flip with login and geo. Use them for
   > status only.
5. **Probe from the local shell first** (`SKILL.md` **Routing**):
   `geo_check.py --id <id>` in `device_bash`. Served (`route: here`) → go
   on to the loan. Refused (`route: norwegian-ip+loan`) → nb.no no longer
   serves the pages outside its viewer (or the IP is not Norwegian): tell
   the user, and stop. Never call third-party geo services.
6. **Digital loan — legal-deposit items only.** With the helper pasted on
   the item page, `await __nb.loanStatus("<id>")` →
   `{verified, source, legalDepositReservationStatus, viewability, …}`.
   It waits up to 5 s for the app to read the item.
   - `verified: true` and `TAKENBYCURRENTUSER` → the loan is active.
   - `verified: true` (`source: "app"`) and anything else → no loan: ask
     the user to tick the research-use box and click **OK** in the dialog
     (*"Ved å klikke OK vil du foreta et tidsbegrenset digitalt lån"*), then
     poll again; the app reads the item again when the loan is taken.
     **Never tick the box or click OK yourself.**
   - `verified: false` → the app has not read the item since the paste.
     Reopen it by an in-app search (step 3) and check again. Still
     `false` → ask the user whether they hold the loan (they see the
     dialog, or the book opens in the viewer), and take their word.
   Then pass `--loan-confirmed` to `nb_pages.py`.

Resolving an `items/<hash>` URL is a separate small file,
`nbno_resolve.js` (below). The helper returns no token, no cookie and no page bytes.

#### Resolving an `nb.no/items/<hash>` URL (`SKILL.md` Step 1)

- **Preferred, when the browser tools are available:** navigate the pane
  to the pasted URL, **paste `nbno_auth.js` again** (navigation wiped it),
  then `nbno_resolve.js` (both through `paste.py`; the second uses the
  first), then `await __nbresolve()` → `{id, urn, via, waitedMs}`. It tries,
  in order: the URL itself (`via: "url"`), the catalog record for the
  opaque hash (`"catalog"`), a `urn.nb.no` link on the page
  (`"urn-link"`), and finally ids embedded in the rendered HTML
  (`"page"`) — that last one only when the page holds exactly one id.
  > nb.no is client-rendered, so the page is usually still empty the
  > instant a navigate returns. **You do not need to sleep first** —
  > `__nbresolve()` polls the page branches for up to 5 s on its own.
  > **Item pages embed ids of other editions.** A page for one copy of
  > *Sult* carried another `digibok_` of the same novel earlier in its
  > HTML, and the two share title and year. That is why the catalog is
  > asked first and why the page scan answers `{error: "ambiguous",
  > candidates: [...]}` instead of picking the first hit. On `ambiguous`,
  > ask the user for the URN — do not choose a candidate yourself.
- Otherwise: ask the user to click "Referere/Sitere" on nb.no and paste
  the URN. **Do not guess a canonical ID from the hash.**
- Sanity-check the result before relying on it: the
  `title` from `__nb.access(id)` should match the item page you were
  looking at. This catches the wrong *work*, not the wrong *edition* —
  for that, trust only `via: "url"`, `"catalog"` or `"urn-link"`.

### Fallback 2 — Claude in Chrome

Same JS helper; substitute `mcp__claude-in-chrome__javascript_tool` and
friends for the built-in browser calls.

### Fallback 3 — the user's own browser (no browser tools)

The user does it; you never see their browser. In their own browser they
log in to nb.no, open the item and accept the digital loan (**OK**) if the
dialog appears. When they say they hold the loan, pass `--loan-confirmed`.
Nothing is copied out of the browser.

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
