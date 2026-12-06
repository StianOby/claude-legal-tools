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

## Make the item

On the local route, as every regjeringen command (SKILL.md, "Where it runs"):

```bash
rg zotero "<ref>" --out <connected folder>/regjeringen
```

`<ref>` is anything `doc` takes (a citation, a regjeringen.no URL, an `/id/`
link). It writes `<base>.pdf`, `<base>.rdf` and `<base>.zotero.json`, e.g.
`Prop_71_L_2024-2025.*` or `NOU_2022_8.*`, into the user's folder: they
asked for the files. A budget document (Prop. 1 S, St.prp. nr. 1) is one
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
   `zotero_search_items` with `q` = Code, Bill Number and Session, **each in
   double quotes** (`"Prop." "71 L" "2024–2025"`; an NOU: `"NOU" "19"
   "1997"`, the year of Date), `itemType: "bill"` and `qmode: "fields"`
   (every field but not the PDF text: under a second, also on a miss; the
   number is not in the title, so the default mode finds nothing). If that
   finds nothing, search once more without the Code: an item entered by hand
   may spell it differently. If Zoteus refuses `fields` (older than 1.26.0),
   use `qmode: "everything"` and leave the Code out (`everything` also
   searches the PDF text, where `"Prop."` makes the search time out), and
   tell the user to update Zoteus. Every quoted part must match, but each
   may match inside a longer word (`"1"` in `71`), so a hit is the same
   document only when its Code, Bill Number and Session match exactly. The
   search result does not show Code, Bill Number or Session: read each hit
   with `zotero_get_item`. If it is, show it and ask: add the PDF to it, or
   create a new item.
4. **Ask before writing:** "Save *<citation>* to <library / collection>?"
5. Read `<base>.zotero.json` (`cat` in `device_bash`) and call
   `zotero_create_items` with its `items` array unchanged (add
   `collections` if chosen). Note the new item's key.
6. **PDF:** `zotero_attach_file` with `parent` = the key, `title` "Full Text
   PDF", and `url` = `pdf.url` from the JSON (Zotero on the user's computer
   downloads it; regjeringen.no serves it there). If that fails, attach the
   file the command saved: `path` = the same file under the folder's real
   path from `get_device_info` → `connectedFolders`
   (`<folder>\regjeringen\<base>.pdf`).
7. Report what was made: library, collection, PDF yes/no, and for an NOU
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
