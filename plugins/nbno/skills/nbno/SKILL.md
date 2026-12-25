---
name: nbno
description: >
  Use any time the user wants to find, read or cite material from
  Nasjonalbiblioteket (Norwegian National Library, nb.no). Triggers: links to
  nb.no or urn.nb.no; mentions of "Nasjonalbiblioteket", "Bokhylla", "FEIDE loan", "digibok", "digavis", "digifoto", "digitidsskrift",
  "digikart", "digimanus", "digiprogramrapport"; URN ids like
  "URN:NBN:no-nb_digibok_..."; requests like "les s. 45–60 i Eckhoff på
  nb.no", "what does p. 112 of this book say", "which edition does nb.no
  have".
  Covers books, newspapers, photos, journals, maps, manuscripts, sheet music,
  posters, programme reports: catalogue search, the text and images of given
  pages, nb.no's PDF where offered ("last ned boka").
  ALSO use for Zotero requests ("Zotero item for this nb.no book",
  "add it to my Zotero") — a Zotero RDF, or direct import via Zoteus.
  Do NOT use for: Lovdata legal texts (use lovdata-api / lovdata-pro), generic web
  scraping, or content the user has no right to access.
---

# nbno — search and read Nasjonalbiblioteket (nb.no)

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

This skill finds books, newspapers, photos, journals, maps, manuscripts,
etc. in nb.no's catalogue, reads given pages (text and page images), gets
the PDF where nb.no offers one, and makes Zotero items.

**Access:** a legal-deposit item (`NB`, FEIDE) is read only on the user's own
digital loan; ask every time (Step 2). `EVERYWHERE` and `NORWAY` items need
nothing — don't ask. No step needs a login in Claude's browser. `LIBRARY` items open only on a Norwegian library's network.

## Prerequisites

- **Skill directory (`{SKILL_DIR}`).** Use the path after "Base directory for
  this skill:" only to read files: the shell often cannot see that path.
  Always run this once before the first command and use the printed path
  literally in later commands:
  ```bash
  for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/nbno}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/nbno/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
  ```

## Where each step runs

| Step | Runs in |
|---|---|
| Catalogue search (`nb_search.py`), manifests, first `geo_check.py` probe | **`Bash`** |
| nb.no's own PDF (`nb_file.py`) — `EVERYWHERE` items | **`Bash`** |
| Zotero item (`zotero_book.py`), every item | **`Bash`** |
| Reading pages (`nb_pages.py`) — `EVERYWHERE` items | **`Bash`** |
| Reading pages (`nb_pages.py`) — `NORWAY` / `LIBRARY` / `NB` items | **local shell** (`device_bash`, the local route) |

Cowork runs in the cloud: `Bash` has Anthropic's IP; the local shell (`device_bash`) has the user's.

### Routing

nb.no serves `NORWAY` (Bokhylla) and `NB` (legal deposit) page images only to Norwegian IPs, and Anthropic's cloud is
not one. So:

| `accessAllowedFrom` | Where the pages are read | Needs |
|---|---|---|
| `EVERYWHERE` | cloud sandbox (`Bash`), as always | nothing |
| `NORWAY` | local shell (local route) | nothing |
| `LIBRARY` | local shell (local route) | the user's computer on a Norwegian library's network |
| `NB` | local shell (local route) | **the user's own digital loan** (Step 2) |

1. **Probe in `Bash`:** `python {SKILL_DIR}/scripts/geo_check.py --id <id> --cloud`. The last line is `route: …`.
   (`--cloud`: nb.no has served `NB` pages even to Anthropic's cloud; the flag keeps `NORWAY`/`LIBRARY`/`NB` items off
   the cloud route whatever nb.no serves.)
   - `route: here` → read in `Bash` (Step 3). This is every `EVERYWHERE` item.
   - `route: norwegian-ip`, `norwegian-ip+loan` or `library` → expected, not an error: use the local route
     (step 2). **First make sure it can run** (`local-route.md` §1: load the tools, find a connected folder),
     before asking the user about a loan.
   - `route: unknown` → run the probe once more (nb.no can be slow); still `unknown` → report the probe line
     and ask before going on.
   - Pages of a `NORWAY`/`LIBRARY`/`NB` item are never fetched in `Bash`. (Without `--cloud` the probe can say `here` for one; treat
     that as `norwegian-ip` and use the local route.)
2. **Local route** — follow [`local-route.md`](local-route.md) (it decides whether `device_bash` and a connected folder
   are available and has the fixed messages if not). **Check for a connected folder first** (`ls -d "$HOME"/mnt/*/`
   in `device_bash`; if none, ask for one as `local-route.md` §1 says) — `device_bash` refuses to run without one.
   For nbno, once `READY <dir>` is printed:
   - Get the Python once (`local-route.md` §3): `test -f <dir>/.ready || exit 4; bash <dir>/scripts/local_python.sh <dir>`
     prints `<py>`, a Python 3.13 (exit 1 → use `python3` and say newer packages may not install).
   - **Probe from the user's machine before asking about a loan:**
     `test -f <dir>/.ready || exit 4; PYTHONUTF8=1 <py> <dir>/scripts/geo_check.py --id <id>`.
     It asks nb.no for pages deep in the book.
     - `route: norwegian-ip` → the user's IP is not Norwegian; tell them and stop.
     - `route: library` → nb.no does not count the user's network as a library's. Tell them the item can be read
       in a Norwegian library (some university networks count too), and stop.
     - `route: here` → the pages are served to this machine. For `NORWAY` and `LIBRARY` items, go on. For `NB` items the loan
       is still required: Step 2, then read with `--loan-confirmed`.
     - `route: norwegian-ip+loan` (`NB`) → nb.no no longer serves this book's pages outside its own viewer (in
       December 2026 it still did; `access.md`). The skill cannot read it: tell the user, point them to
       the item in nb.no's viewer, and stop. Never try to carry a browser login over to the script.
   - Read pages with the same command as in Step 3, by absolute path (`PYTHONUTF8=1 <py> <dir>/scripts/nb_pages.py …`)
     with `--out <dir>/out`, plus `--loan-confirmed` for `NB`. The script refuses an `NB` item without it.
   - Text: the local VM has had tesseract 4.1.1 with `eng`/`osd` only (2026-09-30); the script fetches `nor` itself.
     `cat` the text file in the same shell. Exit **5** (no tesseract) → look at the images, as in Step 3.
   - If the device drops mid-run ("not connected to the bridge"), wait for it to reconnect and re-run the same
     command: `<dir>` survives and the run resumes (2026-11-26).
   - Keep `<dir>` for further pages in this conversation (`local-route.md` §2.4); when you are done with
     nb.no, `rm -rf <dir>`.

Never fall back silently to the cloud sandbox for a `NORWAY`/`LIBRARY`/`NB` item, never debug headers after a geo 403, and never
suggest a VPN.

---

## Step 1 — Identify the media ID

The scripts need an ID of the form `<type>_<key>`, e.g. `digibok_2008051600041`
(keys may contain underscores: `digavis_aftenposten_morgen_1_20150107_156_7_2`).

1. **URN** `URN:NBN:no-nb_digibok_…` → the scripts strip the prefix; pass
   either form.
2. **`nb.no/items/<hash>` URL** → pass the link to any script's `--id`: it looks
   the item up in the catalogue and prints `[id] <hash> = URN…: <title>`. The
   hash is not the ID; never guess one from it.
3. **Canonical ID** → use as-is.
4. **Only a reference** (author, title, year):
   `python {SKILL_DIR}/scripts/nb_search.py "Eckhoff Rettskildelære" --year 2001`.
   A newspaper issue: `"Aftenposten" --type avis --date 1940-04-09`.
   Use surname + one title word and narrow with `--year`. Pick the hit whose
   **year matches the reference** (another year is another edition, or another
   printing, "opplag", of the same one: the verso of the title page tells;
   "Utdrag av …" is an excerpt). `[NEWEST of the hits shown]` marks the latest
   edition when the hits span several years (books only: volumes and issues are not editions); add `--max 30` if more hits
   exist than are shown. `--type tidsskrift` / `avis` / `kart` / `foto` /
   `plakat` / `noter` / `manus` / `programrapport`, `--json`.
   **By topic or period** (no specific reference): `--year 1850-1899`
   takes a range, and `--access everywhere|norway|nb` keeps only
   digitised items readable that way (free / Bokhylla / FEIDE loan).
   A hit marked `not digitised` has no pages to read.

Types: `digibok`, `digavis`, `digifoto`, `digitidsskrift`, `digikart`,
`digimanus`, `digiprogramrapport`, `pliktmonografi`, `pliktperiodika`.
**Canvas ids are not page numbers and not uniform** (`_C1`, `_I1`, `_0001`,
`_C2` …): take them from the manifest, never construct them.

---

## Step 2 — The loan (`NB` items only)

Everything else is decided by `accessAllowedFrom` and the egress IP: skip this
step. For an `NB` item, only after **Routing** has shown that the pages can be
read (`route: here` from the user's machine):

1. **Ask whether they hold the digital loan for this item**, unless they have
   already said so. If not, tell them how, in their own browser: log in at nb.no
   (Feide), open `https://www.nb.no/items/URN:NBN:no-nb_<id>`, tick the box that
   declares research or documentation use, and click OK. Say that this takes a
   time-limited loan in their name, one of the few the item has.
2. **Wait for their answer.** Yes → read with `--loan-confirmed`. No → stop, and
   say what they can do (the loan, or nb.no's own viewer).

**Never take the loan for them**, tick the box or click OK, and never ask for or
type credentials. Never pass `--loan-confirmed` on your own assumption: nothing
checks it but the user's word.

**nb.no serves legal-deposit pages too freely at the moment** (any Norwegian
IP, no login, December 2026; most likely a fault): never treat a served page
as permission. Background and the other access classes: [`access.md`](access.md).

---

## Step 3 — Read pages

**Fetch only what you need.** Page numbers the user gives ("sidene 27–76",
"pp. 45–60") are printed pages unless they say otherwise; with no page
given, start from the table of contents or ask.

Create the scratch dir once (`mktemp -d`, in its own call) and write its
printed path into every later command: a shell variable does not survive
between Bash calls. Use one `--out` for every call in a task.

```bash
python {SKILL_DIR}/scripts/nb_pages.py --id "digibok_2008051600041" --out /tmp/tmp.Ab12Cd \
  --pages 5-7 [--loan-confirmed]
```

It writes `<out>/<base>.txt`, the text with each page under a line
`=== printed p. 27 (canvas …_0027, page_0001.jpg) ===`, and the page images in
`<out>/<base>/`. `cat` the text file; cite by the printed page in the line
above the text. A line `=== scan 451, printed page not known … ===` gives no
page to cite: nb.no only counts the scans of that item (journals above all).
Read the printed number on the image, then re-run with `--pages` and
`--page-offset`. The offset can change within a volume: check it for each range.

| flag | purpose |
| --- | --- |
| `--pages A-B` | printed pages, by nb.no's page numbers. `--page-offset K` overrides them: canvas number = page + K |
| `--title-page` | the page nb.no marks as the title page and the three after it: the mark is sometimes on the half-title, with the real title page and its verso (edition, year, ISBN) two pages on |
| `--start N` / `--stop N` | canvas range (1-based manifest positions, covers included), for front matter and items without page numbers |
| `--loan-confirmed` | `NB` items only: the user has said they hold the loan (Step 2) |
| `--ocr auto\|nb\|tesseract\|none` | where the text comes from; `auto`: nb.no's own OCR where the item serves it, else Tesseract |
| `--size full` | the scan's own size (default half, ~145 dpi on a book page); for maps and small print |

A single-image item (a photo, a map, a poster) needs no range.

**The `[pages]` line.** With `--pages`, the script goes by the page numbers
in nb.no's manifest (the log says `by nb.no's page numbers`), or, where the
manifest has none, by the canvas numbers (`_0027` for p. 27), which can be
off. Either way it checks the first and last page:
- `[pages] checked: …` → the range is right.
- `[pages] WARNING: printed p. 45 was not read …` with a `--page-offset`
  hint → the numbers are off: re-run with that offset.
- `… almost no readable text` → probably a cover, an endpaper or a picture:
  look at the page image.
- A warning without a hint (a chapter's first page often has no number),
  or `no tesseract here` → look at the page image before citing it.

**Look at the image** when the text is garbled, for tables, figures and
footnote numbers, and before quoting anything that matters word for word:
OCR misreads characters. In the cloud, Read the image. On the local route,
copy the one page you need to `<connected folder>/nbno/<id>/`, tell the user,
and `device_stage_files` it (`local-route.md` §3). More on reading:
[`reading-ocr.md`](reading-ocr.md).

- **Exit codes:** 0 done; 3 some pages could not be fetched (named in the log
  and in the text file: say so, never cite around them silently); 5 no text,
  only images; 1 any other error.
- **Timeouts:** request a long bash timeout (600000 ms) but plan for ~170 s
  per call. Tesseract reads a page in a few seconds. A run cut off keeps
  what it has: re-run the same command with the same `--out`.
  **Never `nohup … &`**: the process dies when the call returns.
- **What you give the user:** the answer, with printed page numbers. A page
  image only if they ask for one.

### When the user wants the file itself

nb.no offers its own PDF of many items, above all those out of copyright:
the scans with nb.no's OCR as searchable text. `nb_file.py` fetches that PDF,
and only that: it stops where nb.no offers no download.

```bash
python {SKILL_DIR}/scripts/nb_file.py --id "digibok_2008091603027" --out /tmp/tmp.Ab12Cd [--pages 45-60]
```

- `--pages A-B` (printed pages), or `--start N --stop N` (positions, covers
  included); without them, the whole item. Where nb.no's page numbers are
  ambiguous (a book with two page 4s), the script stops and lists the
  positions. **Ask the user which pages they mean**, saying what each set is
  (the foreword, the main text: look with `nb_pages.py --start N --stop N`),
  unless their request already settles it. Then use `--start`/`--stop`, and
  name the printed pages when you deliver: the file name has the positions.
- `--quality high` gives the scan's own size, about four times the file; only
  on request.
- It runs in `Bash` for `EVERYWHERE` items. A whole 800-page book takes about
  80 s: ask for a long timeout. A run cut off starts over.
- Copy the PDF to `/mnt/user-data/outputs/` and share it with `SendUserFile`
  (tested to 250 MiB; larger: give the pages in parts, or the link below).
- Mention the licence if it is not `publicdomain`: `cc…` sets terms for reuse.
- Exit **4**, `NO DOWNLOAD: …` → nb.no offers no file. Say so, and offer to
  read the pages they need. Do not build a PDF from page images instead. For
  Bokhylla (`NORWAY`) and legal-deposit (`NB`) items the answer is final: do not
  try again from the user's computer.
- If the script fails otherwise, the user can fetch the same file with **Last
  ned** on `https://www.nb.no/items/URN:NBN:no-nb_<id>`.
- A `LIBRARY` item: only on the local route, after `route: here` from the user's
  machine, with `--library-network`; put the PDF in
  `<connected folder>/nbno/<id>/`.

Go by nb.no's marking: `EVERYWHERE` means free to read, not out of copyright
(many newspapers are `ccbyncnd`, some books `copyrighted`). An old book nb.no
still treats as protected is read under its access class; do not work
out from the author's dates that it is free.

---

## Zotero items

For "Zotero item", "RDF", "put it in my Zotero library": read
[`zotero-ready.md`](zotero-ready.md) first. `zotero_book.py` makes the item
from the catalogue record (an `.rdf` to drag into Zotero, and the same item
as JSON for the Zoteus tools, `zotero_*`), with nb.no's page as a link, and
attaches nb.no's own PDF where nb.no offers one. It runs in `Bash` for every
item and needs no loan.

```bash
python {SKILL_DIR}/scripts/zotero_book.py --id URN:NBN:no-nb_digibok_2008051600041 --out "$OUT_DIR"
```

---

## Caveats and troubleshooting

Read [`troubleshooting.md`](troubleshooting.md) when something fails or
looks wrong. The three rules that prevent most wasted time:

- **Geo first.** Page images 403 while the manifest, `accessInfo` and
  `/me/v1` look fine → it is the IP (`NORWAY`/`NB`), not auth: follow
  **Routing**. Never suggest a VPN.
- **Silent wrong results.** The image resolver downsamples and answers with
  wrong sizes without an error; use the script rather than hand-rolled
  requests ([`iiif.md`](iiif.md) has the traps).
- **Copyright.** Bokhylla and FEIDE access is personal and does not permit
  redistribution; don't help redistribute in-copyright material.
