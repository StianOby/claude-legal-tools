# untc — Zotero-ready treaties

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants a
UN treaty **in Zotero**: "Zotero-ready", "Zotero RDF for the ICCPR", "add the
VCLT to my Zotero library", "import the NPT into Zotero".

The result is one Zotero **statute** item with the English UNTS text attached
as a PDF. It is entered like the UNCLOS item in the shared group library
*Norsk henvisningsstandard for rettsvitenskapelige tekster – eksempler*, so it
cites correctly with that style ("1833 UNTS 3").

There are two routes. Unless the user has already said which they want, ask
once: an RDF file to drag into Zotero, or straight into their library (only
offer the second when the Zoteus tools, `zotero_*`, are available).

**Whichever route, tell the user when the item ends up without its PDF** —
see **When the PDF is not attached**.

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose:
making it downloads the PDF (for a treaty in a volume, a whole volume to
cut), which is wasted when the library already has it. Get the identifier
from what you already have, never by making the item: for a treaty deposited
with the Secretary-General the registration number is in its status document
(`untc.py status <ref>`, a small download; `lookup` prints only the ref);
for another treaty, take it from the UNTS record you found it by. Without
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
3. **Duplicates:** search by the registration number, not the title: titles
   of treaties are generic and a full-text search for one gives hundreds of
   hits. `zotero_search_items` with `q` = the number **without its series**
   (`18232`, not `I-18232`: the one-letter prefix makes Zotero miss it) and
   `itemType: "statute"` and `qmode: "fields"`. That also finds items
   entered by hand, whose UNTS PDF link carries the number (UNCLOS: `31363`;
   tested against a real library 2026-10-22). A League of Nations treaty's
   number is too short to search on: use the short title or a distinctive
   title word instead. Confirm a hit by its UNTS volume and page before
   calling it a duplicate.
   **No registration number** (the status document has no REGISTRATION line:
   the Charter, the ICJ Statute, treaties not in force): search
   `zotero_search_items` with `q` = a distinctive phrase of the title
   (`International Court of Justice`, not `Statute`), `itemType:
   "statute"`, `qmode: "fields"`. Libraries often hold **combined items**
   ("Charter of the United Nations and Statute of the International Court
   of Justice"): a hit whose title contains this treaty's title alongside
   another instrument is a related item, not a duplicate. Show it to the
   user as such, and ask whether to make a separate item or keep the
   combined one; do not treat it as a match in step 5.
4. **No match:** make the item (below) and go on with the chosen route.
5. **A match:** show it to the user (its title) and library, and check
   what it lacks: an attached PDF (`zotero_get_item` with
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

Treaties deposited with the Secretary-General — an MTDSG ref or an alias:

```bash
OUT_DIR=$(mktemp -d)
python3 {SKILL_DIR}/scripts/zotero_treaty.py XXIII-1 --out "$OUT_DIR"   # or ICCPR, UNCLOS …
```

Any other treaty registered in the UNTS (NPT, Geneva Conventions, Chicago
Convention, bilaterals) — the `objid` from `untc.py lookup` or `unts-search`:

```bash
python3 {SKILL_DIR}/scripts/zotero_treaty.py --objid 08000002801d56c5 --out "$OUT_DIR"
```

For a name, run `untc.py lookup "<name>"` first and pass the ref or objid it
gives. It writes `<base>.pdf`, `<base>.rdf` and `<base>.zotero.json`, e.g.
`UNTS_1155_331_VCLT.*`. A line starting `NOTE:` names a field the UN's
records could not supply; pass it on.

What the item holds:

| Zotero field | Value | VCLT |
|---|---|---|
| Name of Act | the title as the MTDSG index or the UNTS gives it (not the capitals of the status document) | Vienna Convention on the Law of Treaties |
| Code / Code Number / Pages | `UNTS` / volume / first page; `LNTS` / volume for League of Nations treaties (no page in the UN's records) | UNTS / 1155 / 331 |
| Date Enacted | entry into force (the definitive one); **empty when not in force**, only applied provisionally, or not given by the source (then a `NOTE:` says so) | 1980-01-27 |
| Short Title | only a well-known abbreviation (ICCPR, VCLT, UNCLOS, NPT …) | VCLT |
| History | protocols, amendments, annexes and regulations: `Parent treaty: <title> (MTDSG IV-9)` | — |
| URL | the treaty's page on treaties.un.org | MTDSG details page |
| Language | English | English |
| Extra | `type: treaty`, `available-date: <conclusion>`, `provisional application: <date>`, `status: …` when the source says the treaty is not (definitively) in force (never inferred from a missing line), `MTDSG: <ref>`, `depositary: …`, `UN registration no.: I-18232` (series I, II, or A for an entry recorded under its parent; League treaties: `League of Nations registration no.`) | type: treaty / available-date: 1969-05-23 / MTDSG: XXIII-1 / depositary: Secretary-General of the United Nations / UN registration no.: I-18232 |

What to say when you deliver it:

- **Not in force** (or only provisionally applied): the status line is dated
  and goes stale when the treaty enters into force.
- **No UNTS citation** (a `NOTE:` says so): some treaties in force were never
  published in the UNTS, such as the UN Charter (MTDSG I-1) and the ICJ
  Statute (I-3). Their item gets the UN's certified true copy of the
  Charter, with the Statute annexed, as its PDF; say that the PDF holds both.
- **A `NOTE:` on entry into force or on the date**: the status document did
  not settle it; pass the note on with the link it gives.
- **No UNTS page yet** (recent volumes, e.g. the TPNW in vol. 3370): the
  citation lacks the page until the volume is printed.
- **League of Nations treaties**: the LNTS page must be added by hand if the
  user cites it.
- **The PDF holds the registration note and the English text** (with any
  protocol registered under the same number), not the other languages,
  signatures or reservations printed at registration. `[pdf] left out:`
  lines name what was dropped. Where English is not authentic, the PDF
  holds the authentic texts and the UN's English translation; say so.
- **`[pdf] scanned pages`**: the text in the PDF is a scan without a text
  layer, so Zotero cannot search it. Say so.

## RDF route

Copy the `.pdf` and the `.rdf` (not the `.zotero.json`) to the outputs
directory and share both. The `.rdf` finds the PDF only when the two files
sit in the same folder, so always say this with them, in these words:

> Download both files into the same folder first, then drag the `.rdf` into
> Zotero from there. If you open the `.rdf` straight from this chat, Zotero
> imports the treaty without its PDF.

If the user would rather skip that step and the Zoteus tools are available,
offer the direct import below.

### A PDF over 250 MiB

The script prints `LARGE PDF:` when the PDF is over 250 MiB, the largest
size `SendUserFile` and `device_commit_files` have been tested with. The PDF then cannot leave the
cloud sandbox, so:

**A per-treaty file** (the JSON's `pdf` has a `url` on treaties.un.org):

1. **Prefer the Zoteus route** if its tools are available: Zotero downloads
   the PDF itself from `pdf.url`, whatever its size.
2. Otherwise put both files in the connected folder, the PDF fetched from
   the user's own computer (not yet tested in Cowork):
   - copy the `.rdf` there as in **Attaching a PDF that is only in the
     cloud**, steps 1 and 3–5 (the folder `<folder>\untc\`);
   - load `device_bash` (ToolSearch `select:mcp__remote-devices__device_bash`)
     and download the PDF into the same folder, under the name the `.rdf`
     expects:
     `curl -fsSL -o "$HOME/mnt/<folder name>/untc/<base>.pdf" "<pdf.url>"`
     (`$HOME/mnt/<folder name>/` is the connected folder as the local shell
     sees it; `ls -d "$HOME"/mnt/*/` lists it);
   - tell the user to drag the `.rdf` into Zotero from that folder.
3. If neither works, deliver the `.rdf` alone, give the PDF link
   (`pdf.url`), and say the PDF must be downloaded into the same folder as
   the `.rdf` before the import, or added to the item afterwards.

**A cut PDF** (the output says `[pdf] … pages … of the UNTS volume PDF`,
`… of the per-treaty PDF` or `… of the registration's own PDF`) has no link of its own, and Zoteus cannot help. Deliver the
`.rdf` alone and give the user the source PDF's link and the page ranges the
output printed, so they can save those pages as a PDF next to the `.rdf`
(any PDF viewer's "print to PDF" with a page range does it) or attach them
to the item afterwards. Say that the cut is too large to hand over.

## Direct import with Zoteus

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<title>* (<citation>) to <library /
   collection>?"
3. `zotero_create_items` with the `items` array from the JSON unchanged (add
   `collections` if chosen). Note the new item's key.
4. **PDF:** if the JSON's `pdf` has a `url` (a per-treaty file on
   treaties.un.org), `zotero_attach_file` with `parent` = the key and that
   `url`, `title` "Full Text PDF". A cut PDF (from a volume, or a
   per-treaty file trimmed to the English text) has no `url` of its own:
   it exists only as the `.pdf` file, so attach it through
   **Attaching a PDF that is only in the cloud** below. Do the same if
   Zoteus cannot download the `url`.
5. Report what was made: library, collection, PDF yes/no.

## Attaching a PDF that is only in the cloud

Zoteus runs on the user's computer, so `zotero_attach_file` takes a file only
from a `url` it can download or a `path` on that computer. A PDF the script
made in the cloud sandbox gets there through the connected folder (verified
2026-10-21 with a 22 MB UNTS slice):

1. Load the tools with one ToolSearch call:
   `select:mcp__remote-devices__get_device_info,mcp__remote-devices__device_commit_files,mcp__remote-devices__device_request_folder_access`.
   If they are not there, follow **When the PDF is not attached**.
2. **Over 250 MiB → stop here** and follow **When the PDF is not attached**:
   no larger file has been tested.
3. Copy the PDF to `/mnt/user-data/outputs/`. `device_commit_files` takes
   that path only up to 25 MiB (above it: `HTTP 400 fetching session
   file`). For a larger PDF, `SendUserFile` it first and pass the
   `fileUuid` it returns instead (tested to 250 MiB, 2026-11-27).
4. **Folder:** `get_device_info` → `connectedFolders`, which gives the real
   path on the user's computer (e.g. `C:\Users\…\Claude-legal-work`). With
   more than one, ask which. With none, ask the user which folder to connect
   (offer the folders you have seen exist, plus "another folder") and request
   exactly that one with `device_request_folder_access`; if they decline,
   follow **When the PDF is not attached**.
5. `device_commit_files` with `devicePath` = `<folder>\untc\<base>.pdf`
   (the folder as `connectedFolders` spells it; the subfolder is created).
6. `zotero_attach_file` with `parent` = the item key, `path` = the path the
   commit reports under `written`, `title` "Full Text PDF".
7. Zotero stores its own copy, so the file in `<folder>\untc\` is no
   longer needed. Do not delete it (deleting in the connected folder is off
   unless the user turns it on): tell the user it is there and can be
   deleted.

## When the PDF is not attached

The user must always learn that an item has no PDF, so they can add it
themselves. This applies when the script prints a line starting
`PDF NOT ATTACHED:` (its reason says why: no UNTS registration found, volume
not published, League of Nations treaty …), when `zotero_attach_file` fails or
is skipped, and when the `.rdf` reaches the user without the `.pdf` beside
it. If the user says the item came in without its PDF, the usual cause is a
`.rdf` opened straight from the chat.

Say it in the reply, not only in the log: which treaty, where the text is
(the outputs folder, the link the reason gives, or the treaty's page), and
how to add it: in Zotero, drag the PDF onto the item, or right-click the
item → *Add Attachment* → *Attach Stored Copy of File*.
