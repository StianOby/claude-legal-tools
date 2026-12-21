# unriaa: draft spec

Status: **draft, not built** (2026-12-22). Issue
[#63](https://github.com/StianOby/claude-legal-tools/issues/63). Decided by the
maintainer on 2026-12-22; `pca` is built first.

## What it is for

The UN's *Reports of International Arbitral Awards* (UNRIAA, RIAA, *Recueil des
sentences arbitrales*): find an award by name, party or citation, read it by
page or paragraph, and cite it by volume and page. It is the standard source for
the classic awards (*Island of Palmas*, *Trail Smelter*, *Rainbow Warrior*, the
claims commissions), and for many modern inter-state ones (*South China Sea*).

The companion skill `pca` (`docs/pca.md`) covers cases at the PCA, including
investor-state and pending ones, with their pleadings and orders.

## Probe findings (2026-12-22, residential IP, honest User-Agent)

**Not tested yet:** the Cowork cloud sandbox.

- **Access:** legal.un.org/riaa answers 200 with no challenge, and has no
  robots.txt. All 40 sampled PDFs and 10 downloads worked.
- **Structure:** one static page per volume (`vol_1.shtml` to `vol_34.shtml`)
  with a table of contents. No page or API lists everything, but the 34 pages
  are small. `states/` lists awards by party (updated August 2022);
  `tables.shtml` lists cases for volumes I-XXX only.
- **The files:** about 1,250 PDFs, estimated at 450 MB. Links go to a
  language page (`docs/?path=../riaa/cases/…`); the PDF is at
  `/riaa/cases/vol_XXXIV/1-123.pdf`.
- **The file name is the page range** in most cases (`vol_II/829-871.pdf`
  form), so "RIAA vol. III p. 1460" can be resolved from the names alone. 384
  files are named differently, such as `vol_IV/138_neer.pdf`: a start page, and
  sometimes a case name.
- **Files overlap:** a whole part (`vol_IV/1-769.pdf`, 19 MB) stands beside the
  single awards in it. Take the narrowest file that has the page.
- **Table layouts differ:** one row per award (I), nested rows for protocol and
  award (IX), English and French titles in separate rows sharing one link
  (XXVIII, XXXII), commission sections (IV). The parser needs a test per layout.
- **Text:** all 10 samples, volumes II to XXXII, have a text layer. Older volumes
  are OCR with errors ("xxxvm." for XXXVIII). Paragraph numbers are common in
  modern awards and often absent in older ones, where the page is the pinpoint.
- **Search:** the site's own full-text search is out of service. The menu links
  to `/cod/search_unavailable.shtml`; the old dtSearch form is commented out.
- **Period:** decisions from 1798 to 2018. Volume XXXIV was published in 2022.
- **Languages:** the original, English or French. Headnotes may be in the other.
- **UN terms of use:** downloading and copying for personal, non-commercial use
  is allowed; redistributing, compiling and derivative works are not. So nothing
  from the site is checked in, not even an index of titles.

## Decisions (maintainer, 2026-12-22)

1. **Full-text search: build it as soon as the site's own search is back.**
   Until then the skill finds awards by title, party and citation only, and
   SKILL.md says that it cannot answer "which awards discuss X".
   - The search counts as back when the volume pages' "Full-text Search" link no
     longer goes to `search_unavailable.shtml`. The script reads those pages
     anyway, so it prints a note when the link changes. Check it by hand too
     when the build starts and whenever the skill is worked on.
   - Then send the query as the site's form sends it (CLAUDE.md, "Prefer
     searching as the source searches").
   - Not chosen: search over a local copy (up to about 450 MB, and it needs a
     closer reading of the UN's terms).
2. **Claims commissions are included, but listed last.** Volumes IV-X hold more
   than half of the files, mostly short awards. A name search shows ordinary
   arbitrations first. Leaving them out would lose *Neer* and other much-cited
   awards.
3. **`pca` is built first** (#43): uniform pages, and much of itlos can be reused.

## Fixed parts

Plugin and skill `unriaa`, one stdlib-only script `scripts/unriaa.py`, with the
cache, paragraph finder and page marks from itlos.py.

| Command | Does |
|---|---|
| `find <words>` `[--volume V] [--party STATE]` | awards by title, in English or French, with volume, page and date |
| `volume <V>` | a volume's contents |
| `cite "<RIAA III 1905>"` | the award at that volume and page |
| `get <V> <page>` | downloads the narrowest PDF with that page; prints text and citation |
| `page <V> <831-833>` | the text of printed pages |
| `para <V> <page> <55-58>` | numbered paragraphs, where the award has them |

- **Key:** volume and first page. Volumes as Roman or Arabic numerals.
- **Index read live:** the 34 pages are fetched on first use, a few at a time,
  and cached for the session. No snapshot.
- **Citation:** *Island of Palmas (Netherlands/USA)* (1928) 2 RIAA 829, 831, or
  the user's style. Names and dates come from the volume page.
- **The printed page counts,** not the PDF page. The script checks the number
  printed on the page against the one it worked out, and warns if they differ.
- **OCR:** check a quotation against the page image (`pdftoppm`), and say when
  an error was corrected.
- **Headnotes and syllabi are the editors',** not the tribunal's. Never quote
  them as the award.
- **"Not in UNRIAA" is not "no such award":** it leaves out awards between a
  State and a private party, and is years behind. For PCA cases, try `pca`.
- **Limits:** a cap on documents per hour, as in itlos.
- **Not covered:** investor-state and commercial awards; ICJ and PCIJ (icj);
  ITLOS (itlos); pleadings.

## Links to the other skills

- **pca:** each sends to the other, `pca` for documents and recent cases,
  `unriaa` for the volume and page.
- **kildesjekk:** a row in step 11. `cite` checks a RIAA reference directly.
- **Zotero:** waits for the open question on international cases in
  `docs/zotero-ready.md`.

## Before building

1. Probe legal.un.org from the cloud sandbox.
2. Map every table layout in the 34 pages, and the 384 irregular file names.
3. Compare poppler's `-layout` and `-raw` on old and new volumes.
4. Measure how often the printed page can be read from the text.

New skill, so a Desktop test with a `.zip` before the merge (CLAUDE.md).
