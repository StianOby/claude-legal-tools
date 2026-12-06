# regjeringen — Zotero-ready documents

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants
a government document **in Zotero**: "Zotero-ready", "Zotero RDF for Prop.
71 L", "add NOU 2022: 8 to my Zotero library", "legg proposisjonen inn i
Zotero".

The result is one Zotero **bill** item with the document's PDF attached,
entered like the propositions and NOUs in the shared group library *Norsk
henvisningsstandard for rettsvitenskapelige tekster – eksempler*, so it
cites correctly with that style.

There are two routes. Unless the user has already said which they want, ask
once: an RDF file to drag into Zotero, or straight into their library (only
offer the second when the Zoteus tools, `zotero_*`, are available).

**Whichever route, tell the user when the item ends up without its PDF**:
see **When the PDF is not attached**.

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose:
making it downloads the PDF and writes files, which is wasted when the
library already has it. Get the identifier from what you already have, never
by making the item: Code, number and session come from the citation. Without
Zoteus, skip this section.

1. `zotero_whoami`. If the desktop app is not reachable, Zoteus writes
   through the cloud, which needs a Zotero API key; say so if it fails.
2. **Library:** the user's own library unless they name a group or a
   collection (group: numeric `library_id` from `zotero_groups` with
   `library_type: "group"`; collection keys from `zotero_list_collections`
   for that library).
   In a group, ignore `canWrite: false` from `zotero_groups` (it is the
   web API key's right): through the desktop app, items and files are
   still written. A group without file storage takes no PDF: then tell
   the user the item has no PDF.
3. **Duplicates:** search by the citation, never the title:
   `zotero_search_items` with `q` = the series, Bill Number and Session,
   **each in double quotes**, the series without a trailing "nr." (`"Prop."
   "71 L" "2024–2025"`, `"Ot.prp." "3" "1998–1999"`; an NOU: `"NOU" "19"
   "1997"`, the year of Date), `itemType: "bill || report"` (older entries
   are `report` items) and `qmode: "fields"` (every field but not the PDF
   text: under a second, also on a miss; the number is not in the title, so
   the default mode finds nothing). If that finds nothing, search again
   without the series (an item entered by hand may spell it differently),
   then the number alone in double quotes (an older item may hold the
   session short, "1998-99", or in Code Volume). If Zoteus refuses `fields`
   (older than 1.26.0), use `qmode: "everything"` and leave the series out
   (`everything` also searches the PDF text, where `"Prop."` makes the
   search time out), and tell the user to update Zoteus. Every quoted part
   must match, but each may match inside a longer word (`"1"` in `71`), so
   read each hit with `zotero_get_item` (the search result does not show
   these fields): it is the same document only when series, number and
   session agree, allowing for spelling ("Ot.prop. nr.", "1998-99"). A
   `report` item holds them in Series Title or Report Type, Report Number
   and Date.
4. **No match:** make the item (below) and go on with the chosen route.
5. **A match:** show it to the user (title, library), and check what it
   lacks: an attached PDF (`zotero_get_item` with `include_children: true`
   lists its attachments), and the fields in **What the item holds** that
   apply to this document and are empty in it. Say what is missing. Add one
   line naming filled fields whose value differs from what this skill would
   enter (an older URL, a shorter Extra), as far as you can tell without
   making the item; those are replaced only if the user asks. Then ask:
   - **Update the existing item** (offer this only when something is
     missing): make the item as below, fill only its empty fields from
     `<base>.zotero.json` with `zotero_update_item`, and attach the PDF as
     in the **PDF** step of the direct import, with `parent` = the existing
     item's key. Never overwrite a value the item has: where one differs
     from the new item, show both and let the user decide. Choosing this is
     the consent to write: no second "Save?" question. If the update fails,
     list the fields for the user to add by hand.
   - **Leave it as it is.**
   - **Create a new item anyway:** make it and go on with the chosen route.

   If it lacks nothing, say so (with the line on differing values, if any)
   and stop, unless the user asks for a new item or to replace a value.

## Make the item

On the local route, as every regjeringen command (SKILL.md, "Where it runs"):

```bash
rg zotero "<ref>" --out <connected folder>/regjeringen   # RDF route
rg zotero "<ref>" --out <dir>/out                        # direct import, update
```

`<ref>` is anything `doc` takes (a citation, a regjeringen.no URL, an `/id/`
link). It writes `<base>.pdf`, `<base>.rdf` and `<base>.zotero.json`, e.g.
`Prop_71_L_2024-2025.*` or `NOU_2022_8.*`. On the RDF route they go into
the user's folder: they asked for the files. For a direct import, or to
update an item already in Zotero, they go into `<dir>/out`, outside the
user's folder: Zotero fetches the PDF by its URL. A budget document (Prop. 1 S, St.prp. nr. 1) is one
per ministry: pass the ministry's URL, as for `doc`.

Covered: Prop. (L, S, LS), Ot.prp., St.prp., Meld. St., St.meld., Ot.meld.
and NOU. Rundskriv are not (exit 2).

What the item holds:

| Zotero field | Value | Prop. 71 L (2024–2025) |
|---|---|---|
| Title | the page's title, with its subtitle after " – " | Lov om mineralvirksomhet og forvaltning av mineralressurser (mineralloven) |
| Short Title | the title without the subtitle, when there is one | — |
| Sponsor | the ministry as named at the time; **none for an NOU** | Nærings- og fiskeridepartementet |
| Code | the series | Prop. |
| Bill Number | the number, with L/S/LS | 71 L |
| Legislative Body | Stortinget, or Odelstinget (Ot.prp., Ot.meld.); none for an NOU | Stortinget |
| Session | in full, en dash; none for an NOU | 2024–2025 |
| Date | the "Tilråding" date; an NOU's "Avgitt" date | 2025-03-28 |
| URL | the permanent link, regjeringen.no/id/… | …/id/PRP202420250071000DDDEPIS |
| Language | no | no |

- **NOU:** the committee that wrote it is not in regjeringen.no's metadata,
  so Sponsor stays empty. Tell the user they can add it (it is named in the
  letter to the ministry, `[ch 1]`), e.g. "Minerallovutvalget".
- **Budget label dropped:** regjeringen.no's "For budsjettåret 2025 —
  Skatter og avgifter 2025" (Prop. 1 LS, Gul bok) becomes "Skatter og
  avgifter 2025", the title on the document's front page.
- **The title is regjeringen.no's**, which can differ by a word from
  Lovdata's (Ot.meld. nr. 1 (2006–2007): "tilbaketrekning", Lovdata
  "tilbaketrekking").
- **Notes the command prints, to pass on:** `Foreløpig utgave` (the PDF is
  the preliminary edition), a correction letter that is not attached, and
  a `NOTE` when the date is regjeringen.no's own rather than the
  document's.

## RDF route

The `.pdf` and the `.rdf` are already together in
`<connected folder>/regjeringen/`. Say: "Drag the `.rdf` into Zotero from
`<that folder>`; the PDF next to it is attached automatically." Never copy
only the `.rdf` somewhere else: Zotero finds the PDF only beside it.

If the user would rather skip that step and the Zoteus tools are available,
offer the direct import below.

## Direct import with Zoteus

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<citation>* to <library / collection>?"
3. Read `<base>.zotero.json` (`cat` in `device_bash`) and call
   `zotero_create_items` with its `items` array unchanged (add
   `collections` if chosen). Note the new item's key.
4. **PDF:** `zotero_attach_file` with `parent` = the key, `title` "Full Text
   PDF", and `url` = `pdf.url` from the JSON (Zotero on the user's computer
   downloads it; regjeringen.no serves it there). If that fails, copy the
   PDF into the user's folder (`mkdir -p <connected folder>/regjeringen &&
   cp <dir>/out/<base>.pdf <connected folder>/regjeringen/`) and attach it:
   `path` = that file under the folder's real path from `get_device_info` →
   `connectedFolders` (`<folder>\regjeringen\<base>.pdf`).
5. Report what was made: library, collection, PDF yes/no, and for an NOU
   that Sponsor is empty.

## When the PDF is not attached

The user must always learn that an item has no PDF, so they can add it
themselves. This applies when the command prints a line starting
`PDF NOT ATTACHED:` (most documents from about 1996–2000 have no PDF on
regjeringen.no) and when `zotero_attach_file` fails.

Say it in the reply, not only in the log: which document, where a PDF can
be had (stortinget-historisk has the printed volumes to 2005; lovdata-pro),
and how to add it: in Zotero, drag the PDF onto the item, or right-click the
item → *Add Attachment* → *Attach Stored Copy of File*.
