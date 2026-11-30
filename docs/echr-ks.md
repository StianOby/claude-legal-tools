# ECHR-KS: considered, deferred

The Court's Knowledge Sharing platform (https://ks.echr.coe.int/web/echr-ks)
holds the Registry's case-law guides and key themes. A skill for it was
considered on 2026-11-30 and deferred by the maintainer:

- The guides and key themes are not authentic documents. They are the
  Registry's commentary, closer to legal literature than to a source.
- A semantic search over this material is better provided by the Court
  itself.

## If it is revived

The preferred design is a separate `echr-ks` skill (not part of hudoc):
single documents fetched live, and search across all guides through a local
copy in a folder the user connects (the corpus rule in CLAUDE.md, as in
nem-vedtak). Documents would be refreshed only when their "Last updated"
date changes, and an export of the PDFs into a folder would let users load
them into NotebookLM. Open decisions: which languages (English only, or
French too), which material (guides and key themes, or also the case-law
overviews and the selection of key cases), and whether to add a Zotero route.

Two lighter alternatives were rejected: commands in the hudoc skill (no room
in its description for the triggers) and a separate skill with live lookups
only (a search across all guides would download them all again in every
session).

## Probe findings (2026-11-30)

Probed from a residential connection with an honest User-Agent; not yet
tested from the cloud sandbox.

- **Access:** Liferay site, no Cloudflare challenge. The Liferay APIs are
  closed (`/o/headless-delivery/...` 403, `/api/jsonws/...` 404), so the
  catalogue is the HTML index pages: `/web/echr-ks/all-case-law-guides`,
  `/web/echr-ks/all-key-themes`, and one page per Article
  (`/web/echr-ks/article-8`) listing its guide and key themes with dates.
  robots.txt disallows only the site's own search.
- **Guides:** 41 in English, at `/documents/d/echr-ks/guide_art_8_eng` and
  similar (Articles, Protocols, and transversal themes such as data
  protection, environment and immigration); about 22 MB in total by the
  server's reported sizes, which may undercount. The Article 8 guide has
  191 pages. French and other translations sit beside them.
- **Key themes:** about 70 in English (137 documents with translations),
  short PDFs (7–9 pages) on one issue, e.g.
  `/documents/d/echr-ks/end-of-life-situations`.
- **Format:** born-digital PDFs with clean text and a "Last updated" date
  (28/02/2026 on those checked).
- **Link to HUDOC:** every cited case is a link to its HUDOC itemid
  (`http://hudoc.echr.coe.int/eng?i=001-57506`). The Article 8 guide links
  1,252 distinct judgments, the end-of-life key theme 17, so a skill could
  hand them to hudoc for the judgment text.
