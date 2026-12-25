---
name: stortinget-historisk
description: >
  Use when the user needs the Storting's historical proceedings, Stortingsforhandlinger
  1814-2005, from the scanned archive on stortinget.no: a case in the main registers
  (hovedregistrene), its documents (Kongelige Propositioner, Indstillinger,
  Stortingstidende, Odelstingstidende, Dokumenter), a speaker's contributions
  (talerregisteret), topics, PDFs or images of printed page ranges, Zotero items. Triggers:
  "St.forh. 1911", "S.tid. 1911 s. 425", "Indst. O. II", "innst. S. nr. 73 (1911)",
  "Storthingsforhandlinger 1830 Marts 225", "hva sa Stortinget om … i 1905", "hvem talte
  om … i 1880", a Stortingsforhandlinger/Lesevisning or Saksside link. Page images only
  (no text): Claude reads the pages by looking at them; printed page numbers are checked
  against the page header. Do NOT use for: Storting documents with text from 1993-94 on
  (stortinget: Innst., debates, Lovvedtak, written questions), except their printed page
  images and the scanned Ot.prp./St.prp./St.meld. of 1993-2005; statutes (lovdata-api).
---

# Stortinget historisk — Stortingsforhandlinger 1814–2005 (scans)

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it.

The Storting's printed proceedings (Stortingsforhandlinger), 1814–2005, are
scanned on stortinget.no with their printed registers: page images, no text.
This skill searches the registers, lists a case's documents, and fetches
page ranges as PDFs or single pages as images, live, from the cloud sandbox
(`Bash`): no login, no browser, no copy.

One CLI: `scripts/historisk.py` (`python3`, ≥ 3.10). Standard library, plus
Pillow for page crops; when Pillow is missing the script installs it itself
from the pinned lock (`scripts/requirements.txt`). `tesseract`, if present,
reads page numbers; without it the script saves crops for you to read.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/stortinget-historisk}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/stortinget-historisk/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```

## Which skill

- **From 1993–94 on, use stortinget** for Storting documents: it has their
  text (Innst., debates, Lovvedtak, Dok. 8, written questions) and printed
  pages. This skill covers the same years only as scans: use it for
  1993–2005 when the user wants the printed page image, or the government's
  documents (Ot.prp., St.prp., St.meld.) of those years, which the archive
  holds as part of Stortingsforhandlinger.
- Before 1993–94 everything is here.

## Commands

```bash
H={SKILL_DIR}/scripts/historisk.py
python3 $H find "karantene" --from 1900 --to 1930     # main registers: cases by session
python3 $H case "<Saksside link>"                      # a case: its documents with printed references
python3 $H topic "grunnlov"                            # topics and keywords (old spellings too)
python3 $H list "<Saksliste link>"                     # a topic's cases in one register period
python3 $H speaker "Michelsen" --from 1868 --to 1873   # talerregisteret: printed pages per speaker
python3 $H pubs --session 1911 --type Stortingstidende # the session's publications (links)
python3 $H pubs --session 1999-2000 --type "Proposisjoner" --grep "Ot.prp. nr. 57\b"
python3 $H pubs --session 1830 --heads --out /mnt/user-data/outputs   # 1814-1842: which month each volume holds
python3 $H pages "<Lesevisning link>" --printed 425-429 --at 424 --out /mnt/user-data/outputs
python3 $H image "<Lesevisning link>" --printed 425 --out /mnt/user-data/outputs
python3 $H image "<Lesevisning link>" --here --head      # the page the link opens (not for a 1993– innstilling: see below)
python3 $H zotero "<Lesevisning link>" --cite "…" --title "…" --date YYYY-MM-DD --sponsor "…"   # zotero-ready.md
```

`find`, `speaker` and `case` print links. A **Lesevisning link** opens a
publication (Stortingstidende 1911, an Innstilling …) at one page; pass it
to `pages` or `image`. Search results come 20 a page: `--page N` for more.
`pubs` lists up to 10 result pages (200 publications); with `--grep` it reads
them all (a big session such as 1999–2000, 764 publications, takes ~15 s with
`--type`). If it stops early it says how many it read. The archive's titles
often drop the dots and use a long dash ("St prp nr 40 (1998—99)"); `--grep`
allows for that (a dot matches a space, any dash a dash), so write the
citation as usual.

## Finding a case

1. `find "WORD"` with `--from`/`--to` years: the registers' case titles,
   grouped by session. The registers use the period's spelling and
   abbreviations (Indst., Oth. Besl., bev., kgl. prp.): if a modern word
   finds nothing, try `topic` (it maps "grunnlov" to GRUNNLOVEN, Grunnloven.
   and the period's topics) and then `list` on a period's link. The search
   matches whole words, not stems: "Bygningsvæsen" misses "Bygningsvæsenet";
   use the full inflected form or a place or person name. The registers'
   spelling varies (the 1911 entry reads "medisinalvesen", not
   "medicinalvæsen"; later registers often modernise): try both spellings.
2. `case "<Saksside link>"`: the case's documents in groups (propositions,
   innstillinger, Stortingstidende …), each with its printed reference as
   label ("innst. S. nr. 73", "beh. S.tid. 424—29.", "Marts 225") and a
   link, then the register entry ("Fra hovedregister"), which summarises
   the case and its outcome. A bare number in the list ("759 786") belongs
   to the document the register entry names before it.

An entry with no linked documents is often a cross-reference: `case` says so
and gives the scanned register page.

For a speaker: `speaker "SURNAME"`; the entries name the matter and link
each printed page. **No hit does not mean that the person did not speak**:
the register has gaps (none for Statsminister Michelsen in 1904–05, though
he speaks on S.tid. 1904–05 s. 2545). Then go by the case (`find`, `case`).
The search also matches similar names (Hansen, Hanssen), and one person can
stand under two headings: read the heading.

**Sessions.** `pubs --session` takes the site's session: "1911", "1989-90".
A bare year can be in two (7 June 1905 is in 1904–05, not 1905–06; 1898,
1945 and 1959 each start two): a `NOTE:` names the other. An empty `--type`
does not mean the volume is missing: run it again without `--type`.

## Pages: printed page vs. position

The site's page selector counts **positions** in the publication's image
list, not printed pages; the two differ (S.tid. 1989–90: printed 3687 is at
position 3664). `pages` and `image` take printed pages and map them:

- **With an anchor (best):** a link from `case` or `speaker` opens a known
  printed page: its label says which ("S.tid. 425" → `--at 425`, "beh.
  S.tid. 424—29." → `--at 424`). Then `--printed` is exact near that page,
  and the script never moves an anchored position: if the header seems to
  disagree it says so and leaves the position for you to check.
- **A label without a page number** ("innst. S. nr. 73", "St.prp. nr. 1")
  opens the document's first page, whose printed number may be anything
  (an 1911 Innst. starts at 122: the volume runs on). Read it with
  `image LINK --here --head`, then anchor with `--at` that number.
- **Without an anchor** (a link from `pubs`), the first guess is position
  = printed page, checked against the page header (and the next page, and
  the range's last page):
  - with tesseract, a wrong guess is corrected once, and only when the
    corrected page then reads right;
  - otherwise the output says `CHECK:` and names crop images (top and
    bottom of the page). Look at them and read the printed page number. If
    it is not the one asked for, rerun with `--shift D` (D = asked − shown,
    e.g. asked 3687, shown 3710 → `--shift -23`), and check again.
  - **From 1993–94, an innstilling from `pubs`** (the route stortinget's
    `pages: none` header gives) has its own pages from 1, and its first page
    is an unnumbered title page. Skip `--here --head` and ask straight for
    `image LINK --printed N`: the guess corrects itself (Budsjett-innst. S.
    nr. 6 (1997–98): one position off, corrected and checked). An early page
    such as a contents page may carry no number; then `CHECK:` is expected.
  - A `CHECK:` about the **last** page means the numbering jumps inside
    the range (a plate, a new volume): look, and shorten or split it.
- **1814–1842 are paginated by month** ("Marts 225", "Mai 269"): page
  numbers restart each month, and the session's volumes share one title.
  Anchor with `--at` from a link in the same month. Without a link, run
  `pubs --session YEAR --heads`: it saves the top of an early page of each
  volume; look at them to see which month each holds ("Odelsthinget 2den
  August"), then use that volume's link.
- `pages … --positions A-B` and `image … --position N` take positions
  directly (no mapping); `image` takes one position.

Never cite a position as a page number. Say "printed page" only when the
output says `checked:`, the position rests on an `--at` anchor, or you have
read the number on the page yourself. A title page has no printed number:
look at it rather than trusting a check.

## Reading the pages

The scans have no text layer. To read a page, run `image … --printed N`
and look at the saved image; quote only what you can read clearly, and say
that the text is read from a scan. Pages before about 1900 are often in
Fraktur. For many pages, give the user the PDF from `pages` (at most 250
pages per PDF; split longer ranges) instead of reading them all.

## Citing

Cite the printed series and page as the register does: *S.tid. 1911 s.
425*, *Innst. S. nr. 73 (1911)*, *O.tid. 1999–2000 s. 457*,
*Storthingsforhandlinger 1830, Marts s. 225*. Give the `page view` link the
output prints (`pages` and `image` both print one): it opens that page, not
the volume. Say "Stortinget" is the source.

## Zotero

For "Zotero-ready", "add Ot.prp. nr. 23 (1961–62) to my Zotero": read
[`zotero-ready.md`](zotero-ready.md) first. You read the title, date and
sponsor off the page images; `zotero` makes the Zotero bill item (`.rdf` +
the page images as a PDF). With the Zoteus tools (`zotero_*`) it can go
straight into the library instead. **If the item ends up without its PDF,
tell the user.**

## Errors

- `the link has no publication (psid=…)` → use a document link from `case`,
  `speaker` or `pubs`, not a case or search link.
- `… outside this publication` → the printed page is not in that
  publication (another volume or part): check the link and `--at`.
- HTTP 403 or a Cloudflare page → say "This source is blocked from
  Anthropic's cloud" and stop.
- `Pillow … could not be installed` or `unchecked: Pillow is not available`
  → run `pip install -c {SKILL_DIR}/scripts/requirements.txt pillow` and
  retry. (Other `CHECK:` lines are not about Pillow: look at the crops.)
