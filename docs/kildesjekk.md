# kildesjekk: decisions

## Group libraries: deferred (2026-12-01)

kildesjekk searches only the user's personal Zotero library (SKILL.md §5:
"do not pass `library_type` or `library_id`"). Zoteus itself handles group
libraries: pass `library_type: "group"` with the numeric `library_id` from
`zotero_groups`. In current releases (checked 2026-12-01), `zotero_semantic_search` also takes
`libraries: "all"` or a list such as `["user", "group:4308632"]`.

Support was drafted and withdrawn before it was committed. **Why deferred:** a
user may belong to many groups, and most of them will hold nothing useful
for a given manuscript. Searching each group for every reference that the
personal library misses would cost many tool calls for little gain. The
shared Norsk henvisningsstandard group (id 4308632) also holds metadata
only, no PDFs, so it can confirm a citation but cannot verify a quotation.

The draft, should this be taken up again:

- Call `zotero_groups` once at the start of §5. Search the personal library
  first, and fall back to each group only when the source is missing or has
  no full text.
- Item keys are unique only within a library: `zotero_get_item` and
  `zotero_get_fulltext` must get the same library arguments as the search
  that found the key.
- Name the group, with the item key, in the "link/reference to the source
  you have consulted" column.
- A group item without an attachment confirms details only; look for the
  same work elsewhere before leaving the row as checked = no.

A cheaper variant to weigh: let the user name the groups worth searching
(or none) at the start, instead of trying them all.
