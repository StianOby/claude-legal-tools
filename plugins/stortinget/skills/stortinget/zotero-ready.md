# stortinget — Zotero-ready documents

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants
a Storting document **in Zotero**: "Zotero-ready", "Zotero RDF for Innst.
521 L", "add Dok. 8:269 S to my Zotero library", "legg innstillingen inn i
Zotero".

The result is one Zotero **bill** item with the document's PDF attached,
entered like the innstillinger and representantforslag in the shared group
library *Norsk henvisningsstandard for rettsvitenskapelige tekster –
eksempler*, so it cites correctly with that style.

There are two routes. Unless the user has already said which they want, ask
once: an RDF file to drag into Zotero, or straight into their library (only
offer the second when the Zoteus tools, `zotero_*`, are available).

**Whichever route, tell the user when the item ends up without its PDF**:
see **When the PDF is not attached**.

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose:
making it downloads the PDF, which is wasted when the library already has
it. Get the identifier from what you already have, never by making the item:
Code, number and session come from the citation. Without Zoteus, skip this
section.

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
   **each in double quotes**, the series without a trailing "nr." (`"Innst."
   "521 L" "2024–2025"`, `"Innst. O." "60" "1973–1974"`, `"Dokument" "8:269
   S" "2024–2025"`), `itemType: "bill || report"` (older entries are
   `report` items) and `qmode: "fields"` (every field but not the PDF text:
   under a second, also on a miss; the number is not in the title, so the
   default mode finds nothing). If that finds nothing, search again without
   the series (an item entered by hand may spell it differently), then the
   number alone in double quotes (an older item may hold the session short,
   "1998-99", or in Code Volume). If Zoteus refuses `fields` (older than
   1.26.0), use `qmode: "everything"` and leave the series out (`everything`
   also searches the PDF text, where `"Prop."` makes the search time out),
   and tell the user to update Zoteus. Every quoted part must match, but
   each may match inside a longer word (`"1"` in `521`), so read each hit
   with `zotero_get_item` (the search result does not show these fields): it
   is the same document only when series, number and session agree, allowing
   for spelling ("Ot.prop. nr.", "1998-99"). A `report` item holds them in
   Series Title or Report Type, Report Number and Date.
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

```bash
OUT_DIR=$(mktemp -d)
python3 {SKILL_DIR}/scripts/stortinget.py zotero "<ref>" --out "$OUT_DIR"
```

`<ref>` is anything `get` takes. It writes `<base>.pdf`, `<base>.rdf` and
`<base>.zotero.json`, e.g. `Innst_521_L_2024-2025.*`.

Covered: innstillinger (Innst. L/S, Innst. O./S. nr., Budsjett-innst. S.)
and Dokument 8 and 12 (representantforslag, grunnlovsforslag). Not covered
(the command says so): Lovvedtak, Besl. O., Dokumentserien, innberetninger,
debates, questions. The government's documents (Prop., Meld. St., NOU …):
the regjeringen skill's `zotero`.

What the item holds:

| Zotero field | Value | Innst. 521 L (2024–2025) |
|---|---|---|
| Title | an innstilling's title from its case ("Innstilling fra …"); a Dokument 8/12's case title ("Representantforslag fra …") | Innstilling fra næringskomiteen om Lov om mineralvirksomhet … |
| Sponsor | the committee, for an innstilling; **none for a Dokument 8/12** (the proposers are in the title, as in the group library) | Næringskomiteen |
| Code | Innst., Innst. O. nr., Innst. S. nr., Budsjett-innst. S. nr., Dokument | Innst. |
| Bill Number | the number, with L/S; `8:269 S`, `12:39` for a Dokument | 521 L |
| Legislative Body | Stortinget, or Odelstinget (Innst. O.) | Stortinget |
| Session | in full, en dash | 2024–2025 |
| Date | the date the document is signed with, at its end: the committee's "Oslo, i …komiteen, den …", the proposers' dated line | 2025-06-03 |
| URL | the document's page on stortinget.no | …/inns-202425-521l/ |
| Language | no | no |

- **No title or no date found** (exit 1 with a message): the 1990s case
  lists are often empty, and a document can lack the dated line. Read the
  title from the first page (`get REF --page 1`) or the date from the end,
  and rerun with `--title "…"` or `--date YYYY-MM-DD`. Never guess a date.
- **`CHECK:`** the case does not list the document: compare the title with
  the document's first page and correct it with `--title` if needed.
- **`NOTE: … (Trukket)`**: the proposal was withdrawn; tell the user.

## RDF route

Copy the `.pdf` and the `.rdf` (not the `.zotero.json`) to
`/mnt/user-data/outputs/` and share both. The `.rdf` finds the PDF only when
the two files sit in the same folder, so always say this with them, in
these words:

> Download both files into the same folder first, then drag the `.rdf` into
> Zotero from there. If you open the `.rdf` straight from this chat, Zotero
> imports the document without its PDF.

If the user would rather skip that step and the Zoteus tools are available,
offer the direct import below.

## Direct import with Zoteus

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<citation>* to <library / collection>?"
3. `zotero_create_items` with the `items` array from the JSON unchanged
   (add `collections` if chosen). Note the new item's key.
4. **PDF:** `zotero_attach_file` with `parent` = the key, `url` = `pdf.url`
   from the JSON (a public stortinget.no link; Zoteus downloads it), `title`
   "Full Text PDF". If that fails, attach the `.pdf` the command made:
   **Attaching a PDF that is only in the cloud** below.
5. Report what was made: library, collection, PDF yes/no.

## Attaching a PDF that is only in the cloud

Zoteus runs on the user's computer, so `zotero_attach_file` takes a file
only from a `url` it can download or a `path` on that computer. A PDF made
in the cloud sandbox gets there through the connected folder:

1. Load the tools with one ToolSearch call:
   `select:mcp__remote-devices__get_device_info,mcp__remote-devices__device_commit_files,mcp__remote-devices__device_request_folder_access`.
   If they are not there, follow **When the PDF is not attached**.
2. Copy the PDF to `/mnt/user-data/outputs/`. `device_commit_files` takes
   that path only up to 25 MiB; for a larger PDF, `SendUserFile` it first
   and pass the `fileUuid` it returns instead.
3. **Folder:** `get_device_info` → `connectedFolders` (the real path on the
   user's computer). With more than one, ask which. With none, ask the user
   which folder to connect and request exactly that one with
   `device_request_folder_access`; if they decline, follow **When the PDF is
   not attached**.
4. `device_commit_files` with `devicePath` = `<folder>\stortinget\<base>.pdf`.
5. `zotero_attach_file` with `parent` = the item key, `path` = the path the
   commit reports under `written`, `title` "Full Text PDF".
6. Do not delete the file in the connected folder; tell the user it is there
   and can be deleted.

## When the PDF is not attached

The user must always learn that an item has no PDF, so they can add it
themselves. This applies when the command prints a line starting
`PDF NOT ATTACHED:` (innstillinger from 1993–1999 have no PDF on
stortinget.no), when `zotero_attach_file` fails, and when the `.rdf` reaches
the user without the `.pdf` beside it.

Say it in the reply, not only in the log: which document, where a PDF can
be had (the printed volumes to 2005: stortinget-historisk `pages`), and how
to add it: in Zotero, drag the PDF onto the item, or right-click the item →
*Add Attachment* → *Attach Stored Copy of File*.
