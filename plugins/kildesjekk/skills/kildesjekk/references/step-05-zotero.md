# 5) Check sources found in the Zotero library (with the zoteus MCP, the preferred tool)
The Zotero library (zoteus MCP) may contain all types of sources, such as judgments of domestic and international courts, treaties, statutes, preparatory works, legislation, and literature. Use the Zotero library for all sources you find there, except:
- Norwegian statutes and regulations
- EU legislation (regulations and directives)

All tools are called against the personal library; do not pass `library_type` or `library_id`.

## Finding the item
**When the manuscript gives the key** (a `zotero: KEY` line, §1), call `zotero_get_item` on it directly instead of searching, and compare the item with the note as printed. If the key is not in the library (a co-author's, or `(group N)`), search as below.

Otherwise search with `zotero_search_items`, **one call at a time when the search reaches PDF text** (`qmode: "everything"`, or the default mode, which falls back to it on a miss): such searches in parallel slow each other down until they time out. Searches pinned to `qmode: "fields"` and `zotero_get_fulltext` calls can run in parallel, a few at a time. Put the most distinctive part of the reference in `q` (author surname plus a title word, a case number, a citation number). Every space-separated word in `q` must match. The default `qmode` matches title, creators and year; when that finds nothing, Zoteus automatically retries in `fields` mode (every field, tag and note, no PDF text) and then, if still empty, in `everything` mode (also the PDF text), and marks the response `broadened: true`. For an identifier (a case number, a bill's number and session) pin `qmode: "fields"`: it takes under a second, also on a miss, where `everything` takes seconds and can time out. Use `everything` only to search the PDF text on purpose. With `localApi: false` (§1), `fields` can be answered as `everything` without saying so: expect more hits, attachments among them, and check each against the record. Narrow with `itemType` when the category is known (e.g. `case`, `book`, `journalArticle`, `bookSection`) and use `response_format: "detailed"` when you need to disambiguate between similar hits.

Two things to know about the `itemType` filter:
- Matches inside the PDF text are returned as the *attachment* item, not its parent. An `itemType` filter therefore hides them. When you need a hit from inside the text, search without `itemType`, then call `zotero_get_item` on the attachment key and follow its `parentItem` to the record.
- Matches in metadata fields (e.g. "Docket number", "History") are returned as the parent item and survive the filter.

Searching inside PDF text is reliable only for distinctive strings. Short tokens ("Rt.") and common words ("side") get lost, and hyphenated identifiers behave inconsistently: in testing "HR-2016-2554-P" missed the judgment while "HR 2016 2554 P" found it, whereas "LF-1998-997" worked as written. When a text search fails, retry with spaces in place of hyphens, then with a distinctive phrase of 5–8 consecutive words. Metadata searches on `caseName`, `docketNumber` and the like are not affected.

For case law, the default quick search matches only the "Case name" field. The case number (e.g. C-123/17, HR-2026-123-A) is in "Docket number": search it with `qmode: "fields"`, which covers both (§8).

Item types used in the library: judgments are `case`; Norwegian preparatory works are `bill` (preferred) or `report` depending on how they were entered (see §7); treaties are `statute` with "type: treaty" in the Extra field; literature is `book`, `bookSection`, `journalArticle` or `thesis`. Treaty numbers sit in `publicLawNumber` ("ETS No. 5"), in `code`/`codeNumber` ("UNTS" 1833) or, for agreements published in the Official Journal, in `code`/`codeNumber`/`pages` ("OJ 2001 L" 93 "40-47"): search them with `qmode: "fields"`.

Confirm every hit with `zotero_get_item` (`item_key`, `include_children: true`). This returns the full record (all bibliographic fields) plus the child attachments and notes. Check author, title, year and edition against the reference before reading, and note the attachment keys. The answer is long. For a single judgment whose search hit already shows the right title and number, `zotero_get_fulltext` on the item (page 1 first) is enough: skip `zotero_get_item`. To check the bibliographic details of many items (a whole bibliography, or all `zotero:` keys), call `zotero_export` with `format: "csv"` and the list in `item_keys`, **at most 50 keys at a time** (it returns no more, without saying so), count the records that come back against the keys you sent, and use `zotero_get_item` only where you need the attachments.

Check too that the attachment is the document the record describes, from its first page: a record for a judgment can hold only a separate opinion, and a record for a book only one chapter. In a judgment with separate opinions, see that the cited paragraph is the court's and not a judge's; for the ECtHR, use the /hudoc commands in `step-11-international-courts.md` ("For the ECtHR").

## Reading the source
Read the text with `zotero_get_fulltext`. Passing the parent `item_key` resolves the item's best PDF (or EPUB) automatically. Useful parameters:
- `query` — returns the passages most relevant to a phrase, each with an approximate page. This is the fastest way to locate a quotation: pass a distinctive phrase of 5–8 consecutive words from it.
- `page_range` (e.g. `"41-43"`, 1-based PDF pages) — reads a span in full. Use it to verify a quotation verbatim in context and to read the running header.
- `max_chars` — the default cap is 12 000 characters (maximum 100 000), which is far more than a quotation check needs. With `query`, pass `max_passages: 2` and `max_chars: 2500`; raise them only when you need more context to judge a claim.
- `precise_pages: true` — with `query`, re-extracts the PDF so each passage carries an exact `page` instead of `pageApprox`. Try it first; the response's `pageSource` says whether you got `"exact"` pages or an estimate.
- `outline: true` returns the PDF's table of contents only when Zoteus has its optional PDF parser installed. If it errors, skip it.
- `zotero_pdf_images` (same `item_key`, a page span) renders pages as images. Use it for a scanned PDF whose text layer is missing or garbled — old Norwegian books typically — so the quotation can still be read off the page instead of the row being marked unavailable. It is also the quickest way to settle a printed page number the text layer does not show: one page at about 70 dpi is enough for that and cheap; so is it for the italics of a quotation, which the text layer never shows, in Lovdata's PDFs either; use a higher resolution only to read the text. The span goes in `pages`, not `page_range`. It refuses PDFs over about 20 MB (see below).

Page numbers: unless that optional parser is installed (or `precise_pages`/`page_range` re-extracted the file — `pageSource: "exact"`), every page number Zoteus reports is an estimate (`pageApprox`) derived from character counts, and the estimate drifts through a document — in testing the gap between PDF page and printed page was 5 at PDF page 30 and 3 at page 60 of the same book. Therefore:
- Never convert an estimated page to a printed page with a fixed offset for the whole item.
- To reach a printed pinpoint, read a small `page_range` near the expected position, find the running header or printed page number in the text, and step forward or back until the header shows the cited page. Use the printed pagination in the worklist.
- A page whose own header is missing from the text is not a dead end: text layers often lose the header on some pages only. Read the pages on both sides (`page_range` counts PDF pages exactly) and count from the nearest headers before and after; if they disagree or there are none, look at the page with `zotero_pdf_images`. Do not fetch the source again from another tool just for the page number.
- To verify a quotation: `query` with a distinctive phrase, note `pageApprox`, read a `page_range` around it, copy the passage from the answer into `--found` (§3, "The script compares the quotation"), and take the printed page number from the header.

PDFs larger than about 20 MB are served from Zotero's stored index rather than re-extracted; the response says so in `notice`. `page_range` and `query` still work, but `precise_pages` is skipped and `zotero_pdf_images` refuses the file, so there is no page image to look at. Scanned books are often this large. For them:
- `page_range` is approximate here too: what comes back can be several pages off. Ask for a wider span at once (the expected page ± 4) instead of stepping one page at a time.
- Settle the printed page from the running headers of the neighbouring pages (e.g. headers 21, 22, ?, 24 around the quotation put it on 23). A page number in the OCR text can itself be misread.
- A difference the OCR cannot show, such as en dash against em dash or a lost diacritic, is not a "Quotation not verbatim" finding. Say in the description that it could not be checked.
- If the page image matters and the book is on nb.no, fetch that one page through §13. Otherwise ask the user to look at the page in Zotero.

If the printed page cannot be established from the copy at all, do not leave the row green: "Assessment uncertain", low, unless there is a more serious discrepancy.

Note that a single Zotero item may contain multiple attachments (e.g. PDFs). `zotero_get_fulltext` selects one attachment automatically; if it does not contain what you are looking for, take the other attachment keys from the `zotero_get_item` children list and call `zotero_get_fulltext` with that attachment key as `item_key`.

If you don't find any fulltext (e.g. only metadata and no attachments, or `zotero_get_fulltext` returns nothing even with `fallback: true`) when you look up an item in Zotero, leave the reference as "checked" = "no" (if the source can be found with other tools, it will then be picked up in a later step).

Certain Zotero items, notably some monographs, will only have a single PDF attachment with a Table of Contents or a short excerpt, and not the full text. These can be marked as "checked" = "no" (so that they may be picked up in a later step).

## Semantic search (secondary)
`zotero_semantic_search` searches by meaning and, if the user has built a full-text index, also inside PDF bodies. Not every user has built this index, so:
- If it reports an empty or missing index, skip it — do not start an index build (`zotero_index`).
- Use it only after the metadata search in "Finding the item" has been tried: to find a quotation whose reference appears to be wrong (candidate for "Wrong source" or "Wrong page/section/paragraph"), or when a work you would expect to be in the library did not surface by title/creator.
- Hits may come with only a key, snippet and score. Identify each hit with `zotero_get_item` before doing anything else with it.
- A semantic hit is a lead, never a verification. Always open the record with `zotero_get_item` and read the passage with `zotero_get_fulltext` before filling in the worklist.
