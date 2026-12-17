# nbno — Zotero items

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants
an nb.no book in Zotero.

`scripts/zotero_book.py` makes the item from nb.no's catalogue record, with a
Web Link attachment titled **"eBok (nb.no)"**. The Zotero **URL** field is left
blank by design: the link lives only as the Web Link attachment. Where nb.no
offers its own PDF of the item (most items out of copyright), the item gets
that PDF too; all others get only the link. The catalogue is open, so this
runs in `Bash` for every item, whatever its access class, with no login or
loan.

Two routes. Unless the user has already said which they want, and when the
Zoteus MCP tools (`zotero_*`) are available, ask once: an RDF file to drag
into Zotero, or straight into their library (**Direct import with Zoteus**).

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose. The ISBN,
surname and title are in
the catalogue record (`https://api.nb.no/catalog/v1/items/<URN>`). Without Zoteus, skip this
section.

1. `zotero_whoami`: is the Zotero desktop app reachable? If not, Zoteus
   writes through the cloud, which needs a Zotero API key; say so if it fails.
2. **Library.** The user's own library unless they name a group or a
   collection. For a group, take its numeric `library_id` from
   `zotero_groups` and pass it with `library_type: "group"`. Take collection
   keys from `zotero_list_collections` for the same library.
   In a group, ignore `canWrite: false` from `zotero_groups` (it is the
   web API key's right): through the desktop app, items and files are
   still written.
3. **Duplicates.** `zotero_search_items` with the ISBN when the item has one
   (it also finds copies entered by hand), otherwise the surname and a title
   word, with `itemType: "book"` (`"thesis"` for a thesis) and `qmode:
   "fields"` (a thesis keeps its ISBN in Extra).
4. **No match:** make the item (below) and go on with the chosen route.
5. **A match:** show it to the user (title, library), and check what it
   lacks: the Web Link "eBok (nb.no)" (`zotero_get_item` with
   `include_children: true` lists its attachments), a PDF where nb.no offers
   one (the line `nb.no's own download:` from `geo_check.py`), and empty main
   fields (author, title, year, publisher, place, ISBN). Say what is
   missing. Add one line naming filled fields whose value differs from what
   this skill would enter (an older URL, a shorter Extra), as far as you can
   tell without making the item; those are replaced only if the user asks.
   Then ask:
   - **Update the existing item** (offer this only when something is
     missing): run `zotero_book.py` as below, fill only its empty fields
     from `<basename>.zotero.json` with `zotero_update_item`, and add the
     Web Link and the PDF if missing as in the direct import, with `parent` = the existing item's key. Never overwrite a
     value the item has: where one differs from the new item, show both and
     let the user decide. Choosing this is the consent to write: no second
     "Save?" question. If the update fails, list the fields for the user to
     add by hand.
   - **Leave it as it is.**
   - **Create a new item anyway:** make it and go on with the chosen route.

   If it lacks nothing, say so (with the line on differing values, if any)
   and stop, unless the user asks for a new item or to replace a value.

## Make the item

```bash
OUT_DIR=$(mktemp -d)   # scratch; copy the .rdf and .pdf to outputs and share them
python {SKILL_DIR}/scripts/zotero_book.py --id URN:NBN:no-nb_digibok_2008051600041 --out "$OUT_DIR"
```

It writes `AUTHOR_TITLE_(YEAR).rdf`, `AUTHOR_TITLE_(YEAR).zotero.json`, the
same item for Zoteus (not for the user), and `AUTHOR_TITLE_(YEAR).pdf` where
nb.no offers a download. The name is ASCII-folded (æ ø å → ae oe aa). The PDF
is nb.no's own, the whole item at 150–200 dpi with searchable text; a long
book takes a minute or two, so ask for a long timeout. `--quality high`: the
scan's own size. `--no-pdf`: leave it out, if the user does not want it.

A `LIBRARY` item gets its PDF only on the local route, from a library's
network (SKILL.md, "When the user wants the file itself"): run the same command
there with `--library-network` and `--out "<connected folder>/nbno/<id>"`.

- Metadata: title, subtitle, creators (author, editor, translator),
  publisher, place, year, edition, series, volume, language, ISBN, number of
  pages.
- A **thesis** (nb.no's note "Avhandling (ph.d.) - Universitetet i
  Bergen, 2024", "Masteroppgave …", "Hovedoppgave …") becomes a Zotero
  **Thesis**: type "PhD-avhandling", "Doktoravhandling (dr.juris)" or the
  note's words, the university from the note, the ISBN in Extra (the
  type has no ISBN field). A book based on a thesis ("Revidert utg. av
  forfatterens avhandling …") stays a Book.
- Every other item type is exported as a Zotero **Book**, newspapers and
  journals included: Zotero has no "newspaper issue" type, and
  `newspaperArticle` / `magazineArticle` describe a single article, not a
  whole issue. A newspaper issue gets its full date (`1870-08-17`) in the
  date field and the city (`Oslo`, not nb.no's `Norge;Oslo;;Oslo;;;;`)
  as place. Tell the user to change the item type in Zotero if they
  want something else; nothing else in the record depends on it.

### RDF route

Copy the `.rdf`, and the `.pdf` if there is one (not the `.zotero.json`), to
the outputs directory (`/mnt/user-data/outputs` in cloud Cowork) and share them
with `SendUserFile`. The `.rdf` finds the PDF only when the two files sit in the
same folder, so with a PDF always say this, in these words:

> Download both files into the same folder first, then drag the `.rdf` into
> Zotero from there. If you open the `.rdf` straight from this chat, Zotero
> imports the book without its PDF.

Without a PDF, tell the user to drag the `.rdf` into Zotero.

### When the item has no PDF

**Always tell the user**, in the reply and not only in the log: the script
prints a line starting `PDF NOT ATTACHED:` with the reason. The usual one is
that nb.no offers no download of the item, and then the item has only
the link to nb.no. If they have a PDF, they add it in Zotero: drag it onto the
item, or right-click the item → *Add Attachment* → *Attach Stored Copy of File*.

### A PDF over 250 MiB

The script prints `LARGE PDF:` when the PDF is over 250 MiB, the largest size
`SendUserFile` has been tested with. Prefer the Zoteus route, where the user's
computer downloads the PDF from `pdf.url` itself. Otherwise deliver the `.rdf`
alone, and tell the user to fetch the PDF with **Last ned** on the item's page
at nb.no and add it to the item afterwards.

## Direct import with Zoteus

Make the item as above first; `<basename>.zotero.json` holds `items` (the book),
`web_link`, and `pdf` where nb.no offers a download. Then:

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<title>* (<year>) to <library / collection>?"
3. `zotero_create_items` with the `items` array from the JSON unchanged (add
   `collections` if a collection was chosen). Note the new item's key.
4. **Web link:** `zotero_create_items` again with the `web_link` object, its
   `parentItem` set to that key. If Zoteus refuses it, say so and give the
   user the nb.no link. It is not worth retrying.
5. **PDF**, if the JSON has `pdf`: `zotero_attach_file` with `parent` = the item
   key, `url` = `pdf.url` unchanged, `filename` = `pdf.filename`, `title` "Full
   Text PDF". A long book takes a minute or more. If it fails, share the PDF
   with `SendUserFile` and tell the user to drag it onto the item. A `LIBRARY`
   item has no `url`: pass `path`, the PDF in the connected folder under its
   real path on the user's computer (`get_device_info` → `connectedFolders`).
6. Report what was made: library, collection, Web Link yes/no, PDF yes/no.

## Customising the metadata

To correct the metadata (e.g. an editor that nb.no flagged as author), edit
the item in `<basename>.zotero.json`. It is Zotero's own JSON: `creators`
entries are `{creatorType, firstName, lastName}` or `{creatorType, name}`,
and field names are Zotero's (`title`, `edition`, `numPages`, `ISBN` …).
Then re-render the RDF. The Web Link is read from the JSON:

```bash
python {SKILL_DIR}/scripts/zotero_rdf.py \
  --item-json "$OUT_DIR/Author_Title_(Year).zotero.json" \
  --out "$OUT_DIR/Author_Title_(Year).rdf" \
  --pdf-filename "Author_Title_(Year).pdf"   # only if there is a PDF
```

For the Zoteus route, pass the edited `items` to `zotero_create_items`, or
fix the item afterwards with `zotero_update_item`.

## Troubleshooting

- *"Web Link" attachment shows up but the title is the URL.* You're running
  an older Zotero. Newer versions read the `dc:title` of the linked-URL
  attachment correctly. Workaround: edit the attachment title in Zotero
  after import.
- *Norwegian characters look garbled in author names.* The .rdf is always
  UTF-8; the issue is usually that the metadata source is stale. Re-run
  to refresh from the nb.no API and re-emit the .rdf.
