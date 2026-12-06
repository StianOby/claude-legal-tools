# eea-lex — Zotero-ready EU acts in Norwegian (EØS-tillegget)

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants
the **Norwegian text of an EU act in Zotero**: "Zotero-ready", "legg
personvernforordningen i Zotero", "Zotero RDF for direktiv 2004/38 på
norsk", "add the EEA Supplement version of the GDPR to my library".

The result is one Zotero **statute** item for the act as published in the
EEA Supplement (EØS-tillegget til EU-tidende), with the Norwegian text EFTA
publishes attached as a PDF. It is entered like the EØS-tillegget items in
the shared group library *Norsk henvisningsstandard for rettsvitenskapelige
tekster – eksempler*, so it cites correctly with that style.

Only the Norwegian text. For the act in English from the Official Journal,
the item belongs to the eurlex side, which has no Zotero output yet: say so.
Icelandic is not covered.

There are two routes. Unless the user has already said which they want, ask
once: an RDF file to drag into Zotero, or straight into their library (only
offer the second when the Zoteus tools, `zotero_*`, are available).

**Whichever route, tell the user when the item ends up without its PDF** —
see **When the PDF is not attached**.

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose:
making it downloads the PDF, which is wasted when the library already has
it. Get the identifier from what you already have, never by making the item:
the act's number comes from the user's reference or `factsheet`. Without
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
3. **Duplicates:** by identifier, never by title. `zotero_search_items` with
   `q` = the act's number in double quotes (`"2016/679"`), `qmode: "fields"`
   (every field, not the PDF text) and `itemType: "statute"`; this finds
   items made here (CELEX in Extra), the English OJ item and items entered
   by hand. Read each hit with `zotero_get_item`: it is the same item only
   if its Code starts "EØS-tillegget" and Code Number and Pages agree (the
   issue and pages are in `factsheet`).
4. **No match:** make the item (below) and go on with the chosen route.
5. **A match:** show it to the user (its title; Zoteus lists a statute as
   "(untitled)", so give its Name of Act or Short Title) and library, and
   check what it lacks: an attached PDF (`zotero_get_item` with
   `include_children: true` lists its attachments), and the fields in **What
   the item holds** that apply to this document and are empty in it. Say
   what is missing. Add one line naming filled fields whose value differs
   from what this skill would enter (an older URL, a shorter Extra), as far
   as you can tell without making the item; those are replaced only if the
   user asks. Then ask:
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
python3 {SKILL_DIR}/scripts/zotero_act.py <act> --out "$OUT_DIR"
```

`<act>` is anything `factsheet` accepts (`32016R0679`, `"Regulation
2016/679"`, an EEA-Lex link). It writes `<base>.pdf`, `<base>.rdf` and
`<base>.zotero.json`, e.g. `EOS-tillegget_2018_46_6_forordning_2016-679.*`.

Exit codes: 4 = the factsheet lists no Norwegian text of the act in the EEA
Supplement yet (common for acts from the last two years: the translation
follows the JCD by a year or two; tell the user, and that the item can be
made once it is published); 3 = efta.int challenged the script (SKILL.md,
"When efta.int blocks the script"); 1 = no such act in EEA-Lex.

What the item holds, all from the factsheet's Norwegian entry:

| Zotero field | Value | GDPR |
|---|---|---|
| Name of Act | the Norwegian title, in full | Europaparlaments- og rådsforordning (EU) 2016/679 av 27. april 2016 om vern av fysiske personer … (generell personvernforordning) |
| Code | `EØS-tillegget til EU-tidende <year of the issue>` | EØS-tillegget til EU-tidende 2018 |
| Code Number | the issue | 46 |
| Pages | the pages in the issue | 6-93 |
| Date Enacted | the act's date, from the title | 2016-04-27 |
| URL | the translation PDF on efta.int | …/translated-acts/norwegian/n32016R0679.pdf |
| Short Title | `<kind> <number>` | forordning 2016/679 |
| Language | `nb-NO` or `nn-NO`, from the text | nb-NO |
| Extra | `Legislative Body: EP, CONSIL` (from the kind of act), `available-date: <date of the issue>`, `CELEX: <number>` | |

The library's own items sometimes shorten a long title (leaving out "om
endring av … og om oppheving av …") or use a popular short title
("personvernforordningen"). The script does neither; mention that the user
can do it in Zotero.

**`CONSOLIDATED TEXT:`** For some acts EFTA links its consolidated
Norwegian text (with later corrections and amendments, e.g. the GDPR as of
3.3.2022) instead of the Supplement pages. The PDF is attached all the same,
but tell the user that it is not the text as printed in the issue the item
cites, and give the date.

`[note] … dateEnacted is empty`: the Norwegian title had no date; tell the
user to add it.

## RDF route

Copy the `.pdf` and the `.rdf` (not the `.zotero.json`) to the outputs
directory and share both. The `.rdf` finds the PDF only when the two files
sit in the same folder, so always say this with them, in these words:

> Download both files into the same folder first, then drag the `.rdf` into
> Zotero from there. If you open the `.rdf` straight from this chat, Zotero
> imports the act without its PDF.

If the user would rather skip that step and the Zoteus tools are available,
offer the direct import below.

## Direct import with Zoteus

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<short title>* (EØS-tillegget <year> nr.
   <N>) to <library / collection>?"
3. `zotero_create_items` with the `items` array from the JSON unchanged (add
   `collections` if chosen). Note the new item's key.
4. **PDF:** `zotero_attach_file` with `parent` = the key and `url` = `pdf.url`
   from the JSON (a public efta.int link; Zoteus downloads it), `title`
   "Full Text PDF". If efta.int refuses Zoteus, attach the `.pdf` the
   script made instead: **Attaching a PDF that is only in the cloud** below.
5. Report what was made: library, collection, PDF yes/no.

## Attaching a PDF that is only in the cloud

Zoteus runs on the user's computer, so `zotero_attach_file` takes a file only
from a `url` it can download or a `path` on that computer. A PDF the script
made in the cloud sandbox gets there through the connected folder:

1. Load the tools with one ToolSearch call:
   `select:mcp__remote-devices__get_device_info,mcp__remote-devices__device_commit_files,mcp__remote-devices__device_request_folder_access`.
   If they are not there, follow **When the PDF is not attached**.
2. Copy the PDF to `/mnt/user-data/outputs/`. `device_commit_files` takes
   that path only up to 25 MiB (above it: `HTTP 400 fetching session
   file`). For a larger PDF, `SendUserFile` it first and pass the
   `fileUuid` it returns instead (tested to 250 MiB, 2026-11-27).
3. **Folder:** `get_device_info` → `connectedFolders`, which gives the real
   path on the user's computer. With more than one, ask which. With none,
   ask the user which folder to connect and request exactly that one with
   `device_request_folder_access`; if they decline, follow **When the PDF is
   not attached**.
4. `device_commit_files` with `devicePath` = `<folder>\eea-lex\<base>.pdf`
   (the folder as `connectedFolders` spells it; the subfolder is created).
5. `zotero_attach_file` with `parent` = the item key, `path` = the path the
   commit reports under `written`, `title` "Full Text PDF".
6. Zotero stores its own copy, so the file in `<folder>\eea-lex\` is no
   longer needed. Do not delete it (deleting in the connected folder is off
   unless the user turns it on): tell the user it is there and can be
   deleted.

## When the PDF is not attached

The user must always learn that an item has no PDF, so they can add it
themselves. This applies when the script prints a line starting
`PDF NOT ATTACHED:`, when `zotero_attach_file` fails, and when the `.rdf`
reaches the user without the `.pdf` beside it. If the user says the item
came in without its PDF, the usual cause is a `.rdf` opened straight from
the chat.

Say it in the reply, not only in the log: which act, where the PDF is (the
outputs folder, or its efta.int link), and how to add it: in Zotero, drag
the PDF onto the item, or right-click the item → *Add Attachment* →
*Attach Stored Copy of File*.
