# nbno — how nb.no serves page images

Supplementary to [`SKILL.md`](SKILL.md) Step 3. `scripts/nb_pages.py` handles
everything here; read this when a result looks wrong, or before asking the
API for something by hand. Every trap gives a plausible-looking wrong answer
(HTTP 200), not an error.

## What `nb_pages.py` does

- Tries both manifest endpoints, `/catalog/v1/items/<id>/manifest` and
  `/catalog/v1/iiif/URN:NBN:no-nb_<id>/manifest`: the first returns 404 for a
  substantial share of items, plain `digibok_*` included (e.g.
  `digibok_2014050705024`).
- Takes the canvases from the manifest whatever they are called (covers,
  `_0001`, a map's `_0001_F_01` front and `_0001_B_01` back, a photo whose
  only canvas is the URN itself).
- Fetches every page at **half size** (~1100 px wide, ~145 dpi on a book
  page). Half size OCRs within 0.4 % of full size and needs a third of the
  requests (2026-10-23); `--size full` gets the scan's own size.
- Asks for each page in one request (`/full/pct:50/`) first, for every item,
  and falls back to `regionByPx` tiles scaled down by the server (2048-px
  regions returned at 1024, 4 a page) when that is refused, empty, or smaller
  than the canvas says. After a few refusals with none served, the rest go
  straight to tiles.
- Stops after the first 8 pages when all of them fail (wrong IP, or a
  legal-deposit item nb.no does not serve outside its viewer).
- Retries timeouts, dropped connections, 429 and 5xx, and gives failed pages
  a second, slower pass. A page that cannot be had keeps its place in the
  text file, marked `[PAGE NOT FETCHED: …]` (exit 3).

**No credential is sent.** nb.no's login cannot be carried over to a script
(`access.md`).

## The traps

1. **The resolver silently downsamples above its listed sizes.** Asking for
   `/full/1024,/0/default.jpg` on an item whose `info.json` lists only
   `[502, 251, …]` returns a 502-px image with HTTP 200. The listed sizes are
   the scan's full size halved again and again, and they vary per canvas
   (left and right pages, and the cover, differ). So ask for a fraction of
   each canvas (`pct:50`), not one width, and check the size that comes back.
2. **Tiles must use that canvas's own dimensions.** Content pages
   (~2336×3368) are larger than the cover (~1877×2560); one cached canvas
   size gives only the top-left corner of every content page.
3. **Edge tiles.** nb.no has answered a narrower region at the right edge
   with an empty body (2026-11-26), so the last column and row are moved back
   to overlap their neighbour, and every tile's size is checked.
4. **Canvas ids are not uniform, and `_C2` is the spine.** One book mixes
   `_C1`, `_I1`, `_0001` …, `_C3`, `_C2`. Take ids from the manifest; never
   construct them. `_C2` is a tall, narrow image of the spine: it is left out
   and is not a missing page.
5. **Small images say nothing about access.** Thumbnails
   (`/full/0,200/0/native.jpg`) and 256 px tiles are never gated, and the
   first pages are served to anyone as a preview. Only a 1024 px tile deep in
   the book shows whether this IP may read it (`geo_check.py`).
