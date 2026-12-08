# nbno — download from Nasjonalbiblioteket (nb.no)

A self-contained Claude skill for downloading books, newspapers, photos,
journals, maps, and manuscripts from [Nasjonalbiblioteket](https://nb.no)
(the Norwegian National Library). It fetches page images from nb.no's IIIF
API and assembles them into a PDF, with OCR and a Zotero item on request.
Until version 2.0 it wrapped the [`nbno`](https://github.com/Lanjelin/NBNO.py)
CLI tool by Lanjelin, whose work showed the way through nb.no's API.

## What it can do

- Resolve URN identifiers (`URN:NBN:no-nb_digibok_...`) to canonical IDs.
- Download any nb.no item type: books (`digibok`), newspapers (`digavis`),
  photos and posters (`digifoto`), journals (`digitidsskrift`), maps
  (`digikart`), manuscripts and letters (`digimanus`), programme reports
  (`digiprogramrapport`), and legal-deposit material (`pliktmonografi`,
  `pliktperiodika`).
- Authenticate with nb.no via FEIDE/BankID/Vipps to access in-copyright
  legal-deposit content — from the Cowork built-in browser where available,
  otherwise DevTools.
- Download partial page ranges to keep batches fast, and resume a download
  that was cut off.
- Assemble all pages into a single PDF (optionally keeping the page images).

## Layout

```
nbno/
├── SKILL.md                   # the skill manifest Claude reads (lean router)
├── auth.md                    # authentication procedures (referenced by SKILL.md)
├── reading-ocr.md             # page reading, OCR, and PDF-shrink procedures
├── zotero-ready.md            # full Zotero-ready (PDF + OCR + RDF) workflow
├── iiif-download.md           # the downloader, inline IIIF recipe, resolver gotchas
├── troubleshooting.md         # caveats and troubleshooting
├── local-route.md             # shared: running steps on the user's computer (cloud Cowork)
├── README.md                  # you are here
├── scripts/
│   ├── nb_download.py         # download any item as a PDF
│   ├── nb_search.py           # find an item id from author/title/year (open catalogue)
│   ├── geo_check.py           # egress IP + accessInfo + a page-tile probe (is this IP allowed?)
│   ├── zotero_book.py         # orchestrator: download → text layer → shrink → Zotero RDF
│   ├── alto_text.py           # nb.no's own OCR (ALTO) as the PDF text layer
│   ├── zotero_rdf.py          # Zotero RDF + item JSON (copy of shared/zotero-rdf/)
│   ├── ocr_chunked.py         # resumable, sandbox-friendly OCR
│   ├── shrink_pdf.py          # recompress an OCRed PDF (bitonal G4 / grey / JPEG)
│   └── browser/
│       └── nbno_auth.js       # in-page helper for the built-in browser
```

Offline tests live in the repository at `tests/nbno/`, not in the plugin (they do not ship to users): `python tests/nbno/test_*.py` (needs Pillow; pypdf for the page-size test; pikepdf and numpy for the shrink tests).

SKILL.md is kept deliberately lean — it routes to `auth.md`,
`reading-ocr.md`, `iiif-download.md`, `zotero-ready.md`, `troubleshooting.md`
and `local-route.md` so only the
procedures relevant to a given task are loaded into Claude's context.

## Requirements

- **Python 3** — the scripts install what they need (Pillow, img2pdf, and
  for OCR and shrinking ocrmypdf, pikepdf, numpy) on first use, with the
  pinned versions in `scripts/requirements.txt` (kept current by Dependabot).
- **Nothing else.** The login and token use the Cowork built-in browser
  where available; everywhere else you copy the token from DevTools.

## Quickstart

```bash
# find the id from a reference (edition = year; "Utdrag av" hits are excerpts)
python scripts/nb_search.py "Eckhoff Rettskildelære" --year 2001

# open content (no login needed) — e.g. a pre-1900 book
OUT=$(mktemp -d)   # scratch dir; copy the finished PDF to outputs afterwards
python scripts/nb_download.py --id "digibok_2008051600041" --out "$OUT"

# printed pages 5-6 (numbered canvases carry the page numbers; the download checks the first and last)
python scripts/nb_download.py --id "digibok_2008051600041" --out "$OUT" --pages 5-6

# specific canvas range (1-based manifest positions, covers included)
python scripts/nb_download.py --id "digibok_2008051600041" --out "$OUT" --start 10 --stop 16

# legal-deposit content, after you have taken the digital loan
python scripts/nb_download.py --id "digibok_2014050705024" --out "$OUT" --loan-confirmed
```

## Download flags

| Flag | Purpose |
|---|---|
| `--id <ID>` | Canonical nb.no ID or full URN (required) |
| `--out <dir>` | Output directory for the PDF (required) |
| `--loan-confirmed` | Legal-deposit items: you hold the digital loan |
| `--token <file>` | Legal-deposit items: your nb.no access token (auth.md) |
| `--pages A-B` [`--page-offset K`] | Printed pages, where canvas `_0027` is p. 27 (+ K); the file gets a `_p<A>-<B>` suffix |
| `--start N` / `--stop N` | Canvas range (1-based, inclusive); the file gets a `_c<N>-<M>` suffix |
| `--size half\|full` | Half size (default, ~145 dpi on a book page) or the scan's own size |
| `--keep-images` | Also keep the page images in `<out>/<basename>_images/` |
| `--shrink` | Recompress the page images (see `reading-ocr.md`) |

The PDF is named `AUTHOR_TITLE_(YEAR).pdf`. Exit codes: `0` success, `3` some
pages could not be downloaded (placeholder pages in their place, each named
in the log with the reason), `4` token file empty or token expired, `1` any
other error (including a legal-deposit item without a confirmed loan). The pages
downloaded so far stay in `<out>/_pages/` until the PDF is complete:
re-running the same command with the same `--out` fetches only the rest.

`zotero_book.py` takes the same flags and adds OCR, shrinking and the Zotero
RDF (see `zotero-ready.md`).

## Authentication

Access divides by item class:

| Item class | `accessAllowedFrom` | Needed | Image requests |
|---|---|---|---|
| Public domain | `EVERYWHERE` | **nothing** | single-shot or tiles |
| Bokhylla | `NORWAY` | **a Norwegian IP** | single-shot first, else tiles |
| Legal deposit (`license: copyrighted`) | `NB` | a Norwegian IP + **your own digital loan**; your nb.no token when nb.no asks for it | single-shot first, else tiles |

Geo is enforced at the **image resolver**, not the API: from a non-Norwegian
IP the manifest and `accessInfo` return 200 and every page image returns 403,
no matter who is logged in. Check first:

```bash
python scripts/geo_check.py --id digibok_2008051600041 [--token <file>]
```

Legal-deposit items need a **digital loan**, taken by you in a browser (the
dialog reads *"Ved å klikke OK vil du foreta et tidsbegrenset digitalt
lån"*). It is time-limited and consumes one of the item's licences, so the
skill never clicks OK on your behalf. The scripts refuse a legal-deposit item
unless the loan is confirmed (`--loan-confirmed`, after you have said you
hold it) or shown by the catalogue (`--token`). In December 2026 nb.no
served these pages to any Norwegian IP without a login, most likely a fault;
the skill does not build on that.

### Option A — No auth (open content, and Bokhylla from Norway)

Run with no auth flags. If page images 403, check `accessAllowedFrom` and
your IP first.

### Option B — Your session (legal-deposit items only)

nb.no's login (Keycloak since December 2026) keeps an access token in the
item viewer and sends it as `Authorization: Bearer`; no cookie carries the
session any more. In Claude Desktop/Cowork the skill reads it from the
**built-in browser** (`SKILL.md` Step 0, `scripts/browser/nbno_auth.js`),
and only when nb.no will not serve the pages without it. Because the safety
classifier blocks credential reads that Claude initiates on its own, it will
ask you to type a sentence naming the action first — that is expected.

Without the built-in browser: Claude in Chrome, or DevTools by hand:

1. Log in to nb.no in your own browser, open the item and take the loan.
2. If the token is needed: DevTools (F12) → **Network**, turn a page, open a
   request to `www.nb.no/services/image/resolver/…`, and copy the
   **Authorization** header's value after `Bearer ` into a fresh file.
3. Use `--token <file>`.

Tokens are short-lived (often minutes): copy one right before the download.
The scripts exit 4 on an expired token, and a re-run resumes the download.

## Identifying items

IDs have the form `<type>_<key>`, e.g. `digibok_2008051600041`.
The key may itself contain underscores — newspaper issues are
`digavis_aftenposten_morgen_1_20150107_156_7_2`, journals
`digitidsskrift_2021052683055_001`.

- **URN** — `URN:NBN:no-nb_digibok_2008051600041` → strip `URN:NBN:no-nb_` → `digibok_2008051600041`. The scripts do this automatically.
- **Items URL** — `https://www.nb.no/items/<opaque-hash>` — the hash is not the ID. Click "Referere/Sitere" on nb.no to get the URN.
- **Already canonical** — use directly.

## Page range and performance notes

`--start`/`--stop` refer to positions in the item's IIIF manifest (1-based,
covers included), not printed page numbers. On a first run, download
canvases 1–7 and inspect the page footer to determine the offset between
canvas numbers and printed pages.

In a Cowork bash session the bash timeout defaults to 120 s. Pass an
explicit long timeout, but expect a call to be cut off at about 170 s
whatever you ask for. A full book still downloads in one call (424 pages
in about 105 s); whole-book OCR does not (use `ocr_chunked.py`). A download
that is cut off resumes when re-run. Write output to a scratch directory
(`mktemp -d`) and copy the finished PDF to the outputs directory afterwards.

## Installing as a Claude skill

**Recommended — install as a plugin:**

- *Claude Cowork:* in Claude Desktop, go to **Customize → Plugins → Add
  marketplace**, enter `StianOby/claude-legal-tools`, find `nbno` and click
  **Install**. Click **Update** on the marketplace later to get new versions.

**Alternative — upload the skill zip (Claude Desktop):**

1. Download the latest `nbno.zip` from the
   [releases page](https://github.com/StianOby/claude-legal-tools/releases).
2. In Claude Desktop, go to **Customize → Skills**, click **+** →
   **Create skill** → **Upload a skill**, and upload the zip.

See [Use Skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)
for full details, including how to enable Skills on your plan.

Then in Cowork: paste an nb.no URN or describe the task ("download this
book from nb.no") and the trigger description in `SKILL.md` will activate the
skill automatically.

## Caveats

- **Geo-restriction.** Items with `accessAllowedFrom: NORWAY` or `NB` serve
  page images only to Norwegian IPs, and no login changes that. The skill
  cannot bypass it. In a cloud Cowork session the shell runs in Anthropic's
  cloud (not a Norwegian IP), so the skill downloads such items through the
  sandboxed local shell on your own computer instead (the Claude desktop app
  must be open, with a folder connected); results land in
  `<connected folder>/nbno/<id>/`. See `local-route.md`.
- **Copyright.** Access to Bokhylla is granted to individuals under a
  specific agreement and does not permit redistribution. The built-in
  browser keeps a persistent profile, so a later session can download under
  your FEIDE identity without a fresh login — the same agreement still
  applies.
- **Rate limiting.** Downloads are multi-threaded and retry rate limits and
  server errors. Pages that still fail become placeholder pages (exit 3);
  re-run the same command with the same `--out` to fill them in.
- **Content search API.** The nb.no content search API does not work for
  `pliktmonografi` items even when authenticated — download and read pages
  directly instead.
