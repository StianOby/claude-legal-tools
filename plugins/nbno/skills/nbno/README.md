# nbno — search and read Nasjonalbiblioteket (nb.no)

A Claude skill for working with books, newspapers, photos, journals, maps and
manuscripts at [Nasjonalbiblioteket](https://nb.no) (the Norwegian National
Library): find an item and the right edition, read given pages, and make a
Zotero item. [`NBNO.py`](https://github.com/Lanjelin/NBNO.py) by Lanjelin
showed the way through nb.no's API.

## What it can do

- Find an item from author, title and year, or by topic and period.
- Resolve URN identifiers (`URN:NBN:no-nb_digibok_...`) to canonical IDs.
- Read printed pages of any nb.no item type: books (`digibok`), newspapers
  (`digavis`), photos and posters (`digifoto`), journals (`digitidsskrift`),
  maps (`digikart`), manuscripts and letters (`digimanus`), programme reports
  (`digiprogramrapport`), and legal-deposit material (`pliktmonografi`,
  `pliktperiodika`). The text comes from nb.no's own OCR or Tesseract, with
  the page images beside it.
- Read in-copyright legal-deposit content on your own digital loan, taken in
  nb.no's viewer (FEIDE/BankID/Vipps) — checked from the Cowork built-in
  browser where available.
- Get nb.no's own searchable PDF of an item, or of a page range, where nb.no
  offers a download.
- Make a Zotero item, as an `.rdf` file or straight into your library with
  Zoteus, with that PDF attached where there is one.

## Layout

```
nbno/
├── SKILL.md                   # the skill manifest Claude reads (lean router)
├── auth.md                    # login and loan procedures
├── reading-ocr.md             # text, images and OCR
├── iiif.md                    # how nb.no serves page images, and its traps
├── zotero-ready.md            # Zotero items
├── troubleshooting.md         # caveats and troubleshooting
├── local-route.md             # shared: running steps on the user's computer (cloud Cowork)
├── README.md                  # you are here
├── scripts/
│   ├── nb_search.py           # find an item id from author/title/year (open catalogue)
│   ├── nb_pages.py            # read pages: text and images
│   ├── nb_file.py             # nb.no's own PDF, where it offers one
│   ├── alto_text.py           # nb.no's own OCR (ALTO)
│   ├── geo_check.py           # egress IP + accessInfo + a page-tile probe (is this IP allowed?)
│   ├── zotero_book.py         # Zotero item from the catalogue record, with nb.no's PDF if offered
│   ├── zotero_rdf.py          # Zotero RDF + item JSON (copy of shared/zotero-rdf/)
│   └── browser/
│       ├── nbno_auth.js       # in-page helper for the built-in browser
│       └── nbno_resolve.js    # add-on: nb.no/items/<hash> link to ID
```

Offline tests live in the repository at `tests/nbno/`, not in the plugin (they
do not ship to users): `python tests/nbno/test_*.py` (needs Pillow).

## Requirements

- **Python 3** — `nb_pages.py` installs Pillow on first use, with the pinned
  version in `scripts/requirements.txt` (kept current by Dependabot).
- **Tesseract** for the text of items whose OCR nb.no does not serve; without
  it you get the page images.

## Quickstart

```bash
# find the id from a reference (edition = year; "Utdrag av" hits are excerpts)
python scripts/nb_search.py "Eckhoff Rettskildelære" --year 2001

OUT=$(mktemp -d)
# printed pages 5-6: text in $OUT/<name>.txt, images in $OUT/<name>/
python scripts/nb_pages.py --id "digibok_2008051600041" --out "$OUT" --pages 5-6

# the title page and its verso (four pages from where nb.no marks the title page)
python scripts/nb_pages.py --id "digibok_2008051600041" --out "$OUT" --title-page

# a legal-deposit item, after you have taken the digital loan
python scripts/nb_pages.py --id "digibok_2014050705024" --out "$OUT" --pages 45-46 --loan-confirmed

# nb.no's own PDF, where it offers one
python scripts/nb_file.py --id "digibok_2008091603027" --out "$OUT" --pages 5-20

# a Zotero item
python scripts/zotero_book.py --id "digibok_2009010704007" --out "$OUT"
```

The flags are in `SKILL.md`, Step 3. `nb_pages.py` exits with `0` done, `3` some
pages could not be fetched, `5` images but no text, `1` any other error. What
it has fetched stays in `--out`, so re-running the same command gets only the
rest.

## Authentication

| Item class | `accessAllowedFrom` | Needed |
|---|---|---|
| Open (public domain, CC-licensed and a few others) | `EVERYWHERE` | **nothing** |
| Bokhylla | `NORWAY` | **a Norwegian IP** |
| Library item ("Tilgang i norske bibliotek") | `LIBRARY` | **a Norwegian library's network** |
| Legal deposit (`license: copyrighted`) | `NB` | a Norwegian IP + **your own digital loan** |

Geo is enforced at the **image resolver**, not the API: from a non-Norwegian
IP the manifest and `accessInfo` return 200 and every page image returns 403,
no matter who is logged in. Check first:

```bash
python scripts/geo_check.py --id digibok_2008051600041
```

Legal-deposit items need a **digital loan**, taken by you in a browser (the
dialog reads *"Ved å klikke OK vil du foreta et tidsbegrenset digitalt
lån"*). It is time-limited and consumes one of the item's licences, so the
skill never clicks OK on your behalf. The script refuses a legal-deposit item
unless the loan is confirmed (`--loan-confirmed`, after it was seen in the
browser or you have said you hold it). In December 2026 nb.no served these
pages to any Norwegian IP without a login, most likely a fault; the skill
does not build on that. When nb.no closes that hole, the skill can no
longer read legal-deposit books: nb.no's login cannot be carried over
to a script (below).

### Your loan (legal-deposit items only)

nb.no's login (Keycloak since December 2026) stays in its viewer: its
tokens are DPoP-bound to your browser, so neither a token nor a cookie can
be handed to a script, and the page requests carry no login. In Claude
Desktop/Cowork the skill checks your login and loan in the **built-in
browser** (`SKILL.md` Step 0, `scripts/browser/nbno_auth.js`), from what
nb.no tells its own viewer. Without it, log in to nb.no in your own
browser, open the item, take the loan, and pass `--loan-confirmed`.

## Identifying items

IDs have the form `<type>_<key>`, e.g. `digibok_2008051600041`.
The key may itself contain underscores — newspaper issues are
`digavis_aftenposten_morgen_1_20150107_156_7_2`, journals
`digitidsskrift_2021052683055_001`.

- **URN** — `URN:NBN:no-nb_digibok_2008051600041` → strip `URN:NBN:no-nb_` → `digibok_2008051600041`. The scripts do this automatically.
- **Items URL** — `https://www.nb.no/items/<opaque-hash>` — the hash is not the ID. Click "Referere/Sitere" on nb.no to get the URN.
- **Already canonical** — use directly.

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

Then in Cowork: paste an nb.no URN or describe the task ("what does
p. 45 of this book say?") and the trigger description in `SKILL.md` will activate the
skill automatically.

## Caveats

- **Geo-restriction.** Items with `accessAllowedFrom: NORWAY` or `NB` serve
  page images only to Norwegian IPs, and no login changes that. The skill
  cannot bypass it. In a cloud Cowork session the shell runs in Anthropic's
  cloud (not a Norwegian IP), so the skill reads such items through the
  sandboxed local shell on your own computer instead (the Claude desktop app
  must be open, with a folder connected). See `local-route.md`.
- **Files.** The skill gets a PDF only where nb.no itself offers one ("Last
  ned" on the item page), above all for items out of copyright. Free to read is not always free to reuse:
  the skill shows nb.no's licence for the item.
- **Copyright.** Access to Bokhylla is granted to individuals under a
  specific agreement and does not permit redistribution. The built-in
  browser keeps a persistent profile, so a later session can read under
  your FEIDE identity without a fresh login — the same agreement still
  applies.
- **Content search API.** The nb.no content search API does not work for
  `pliktmonografi` items even when authenticated — read the pages directly
  instead.
