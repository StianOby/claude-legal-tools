# nbno — caveats and troubleshooting

Supplementary to [`SKILL.md`](SKILL.md). Read it when a command fails or a
result looks wrong; the three rules that prevent most wasted time are also
at the end of `SKILL.md`.

## Caveats — surface these to the user when relevant

- **Geo-restriction is real, and `accessAllowedFrom` decides it.** Check that
  field *first*, before auth or URL format:
  - `EVERYWHERE` → pages are served to anyone with no login. A 403 here
    really is a URL-format or width problem.
  - `NORWAY` / `NB` → **page images 403 from a non-Norwegian IP no matter who
    is logged in.** The manifest, `accessInfo` and `/me/v1` all keep working,
    so nothing looks wrong until the first image fails. Do not debug headers;
    check the IP.

  Cowork's `Bash` egresses from Anthropic's cloud, never from a
  Norwegian IP, so these items are blocked there (see `SKILL.md` **Routing**). Never suggest a VPN. `python {SKILL_DIR}/scripts/geo_check.py --id <id>` prints
  the egress IP and `accessInfo`, and probes 1024 px tiles of three pages
  deep in the book. It talks
  only to nb.no, never a third-party geo service. Thumbnails
  (`/full/0,200/0/native.jpg`) and small tiles (256 px) are never gated. A
  legal-deposit item served them anonymously, so they show that nb.no is
  reachable but say nothing about auth or geo. Only a 1024 px tile does.
- **The image resolver has traps that all return plausible-looking
  wrong results**, not errors: it silently downsamples requests above its
  listed sizes (HTTP 200, half-size image); tiling with a cached canvas size
  leaves page bottoms black; and canvas ids are not uniform. `nb_pages.py`
  handles them. If you are driving the API by hand, read
  [`iiif.md`](iiif.md) first — these are slow to debug
  precisely because nothing fails loudly.
- **One request, else tiles.** nb.no has at times refused a single image
  above 1/4 size for anything not public domain, and at times served it
  (a loaned NB book, 2026-11-26); `regionByPx` requests scaled to at most
  1024 px a side have been allowed throughout. The script tries one
  request first and falls back to tiles on 403, an empty answer or a
  silent downsample. `--tiles always` forces tiles, `--tiles never` one
  request only (try it if tiles fail).
- **`PageImageError`: "empty response" or
  "came back WxH, expected …".** nb.no answered a tile with no body or at
  the wrong size. The page is reported as not fetched rather than pasted
  wrong (pages showing only their top-left quarter, 2026-11-26). Re-run
  with `--tiles never`; if that is refused too, report the message.
- **"the first 8 pages all failed".** The run stopped early: the IP
  is not Norwegian, or (legal deposit) nb.no has stopped serving the pages
  outside its viewer. `geo_check.py` tells you which; see the next point.
- **Legal-deposit pages served without a login.** In December 2026 nb.no
  served `NB` items' pages with no login or loan to Norwegian IPs and even
  to Anthropic's cloud (most likely a fault in its new login).
  `geo_check.py --cloud` still routes them to the user's machine. Not permission: the scripts still
  refuse an `NB` item without `--loan-confirmed`, and the skill asks the user for their loan.
- **Legal-deposit pages refused from the user's Norwegian machine (403,
  `route: norwegian-ip+loan`).** nb.no has closed that hole: it now serves
  legal-deposit pages only to its own viewer, whose login (DPoP-bound
  tokens, `auth.md`) cannot be carried over to a script. The skill cannot
  read the book. Tell the user, point them to the item in nb.no's
  viewer, and tell them the skill's maintainer wants to hear about it (the
  question is to be revisited then; the honest route would be a login
  client registered with nb.no). Do not copy tokens or keys, forge DPoP
  proofs or fetch pages through the browser.
- **Copyright.** Most twentieth-century books are in copyright; access via
  Bokhylla is granted to individuals under a specific agreement and does
  not permit redistribution. The user is responsible for using the
  content in line with that agreement. Don't help redistribute clearly
  in-copyright material.
- **Rate limiting.** Requests are multi-threaded. The script retries 429/5xx
  and timeouts itself and tries failed pages again more slowly; if pages are
  still missing (exit status 3), re-run the same command with the same
  `--out` and fewer `--workers`: what is already there is not fetched again.
- **Content search API does not work for pliktmonografi items.** The nb.no
  content search API (`https://api.nb.no/catalog/v1/contentsearch/{item_id}/search?q=...`)
  returns empty results for `pliktmonografi` items even when the user is
  authenticated via FEIDE. It may work for `digibok` items. Do not rely on
  it for legal-deposit material — read the pages directly instead.

---

## Troubleshooting

- *Page images 403 but `/me/v1` shows a FEIDE login.* **This is geo, not
  auth.** Check `accessInfo.accessAllowedFrom`: `NORWAY` or `NB` from a
  non-Norwegian IP 403s every page image no matter who is logged in, while
  the manifest and `accessInfo` keep returning 200. Run
  `python {SKILL_DIR}/scripts/geo_check.py --id <id>`. Its image probe
  answers the question: a 403 on a `NORWAY` item means the IP is not
  Norwegian. Tell the user. The one non-geo case that looks similar is a
  legal-deposit item nb.no no longer serves outside its viewer (above).
- *`__nb.status()` says `loggedIn: null` although the user is logged in.*
  The helper sees only the app's signed requests after the paste
  (Keycloak, December 2026; no token or cookie is readable). Turning pages
  does not help: page images carry no login. Make sure the helper was
  pasted after the last navigation, then reopen the item by an in-app
  search (`auth.md`, Fallback 1 step 3; no reload) and call `status()`
  again. It never answers `false`; if it stays
  `null`, ask the user whether they are logged in rather than telling them
  they are not.
- *No pages fetched.* For `digibok` / Bokhylla content this
  is almost always a geo issue (check `accessAllowedFrom` first) or, for
  FEIDE-licensed items, a missing digital loan — go to `SKILL.md` Step 0, or `SKILL.md` Step 2 if
  the browser tools are unavailable.
  For `pliktmonografi_*` / `pliktperiodika_*` items, GET the catalog
  response and inspect `accessInfo.accessAllowedFrom` — `NB` means FEIDE
  auth plus a digital loan is required (see [`auth.md`](auth.md), "Which `accessInfo` field to trust").
  `nb_pages.py` does this automatically; pass `--force-auth` to override.
- *"this is a legal-deposit item: it may be read only on the user's
  own digital loan".* The script refuses an `NB` item without
  `--loan-confirmed`. Ask the user about the loan (`SKILL.md` Step 0 step
  6); never pass `--loan-confirmed` on your own assumption.
- *Pages that used to work now fail with HTTP 403.* For a legal-deposit
  item, run `geo_check.py --id <id>` from the user's machine: a refused
  probe means nb.no has closed its open pages (above). The loan has a time
  limit too (8 hours): check `__nb.loanStatus()`. Details in
  [`auth.md`](auth.md).
- *The call was cut off.* The bash call hit its timeout. Re-run the same
  command with the same `--out` and an explicit long timeout: the pages and
  texts already there are kept, so each call gets further. Backgrounding
  with `nohup … &` does **not** work: the process dies when the call returns.
- *User pasted a `nb.no/items/<hash>` URL.* That hash is opaque. Resolve
  it with `__nbresolve()` (`nbno_resolve.js`) as in `SKILL.md` Step 1; only when the browser tools
  are unavailable, or it answers `ambiguous`, ask for the Referere/Sitere
  string (URN). Don't guess an ID from the hash.
- *User mentions `pliktavlevering` content.* ID prefix will be
  `pliktmonografi_...` or `pliktperiodika_...`. **Check `accessInfo` first**
  rather than guessing — some pliktmonografi items are open, some are FEIDE-
  licensed (`accessAllowedFrom: NB`). `nb_pages.py`
  does this automatically. The content search API will not work
  for these items regardless of auth; read the pages directly.
- *"left out by design: …_C2 (the spine, not a page)".* The last canvas,
  `_C2`, is the book's spine (a tall, narrow image; `digibok_2026030948010`,
  2026-12-08), which earlier Bokhylla books also served only with a 403.
  It is left out and not counted: not a missing page.
- *Manifest URL returns 404 (pliktmonografi item).* nb.no exposes two
  endpoints — `/items/<id>/manifest` (works for digibok) and
  `/iiif/URN:NBN:no-nb_<id>/manifest` (required for some pliktmonografi).
  `nb_pages.py` tries both; if you're driving the API by hand, fall
  back to the second on 404.
- *OCR text looks scrambled / wrong characters.* The page image was
  silently downsampled by the IIIF resolver. Re-run with `--tiles
  always` and a new `--out`. Also check the log for `falling back to eng`: that
  means the `nor` model could be neither found nor fetched. (More in [`reading-ocr.md`](reading-ocr.md).)
