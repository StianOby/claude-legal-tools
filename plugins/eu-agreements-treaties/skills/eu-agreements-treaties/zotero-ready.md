# eu-agreements-treaties — Zotero-ready agreements

Supplementary to [`SKILL.md`](SKILL.md). Load this file when the user wants
an agreement from the Council's Treaties Office database **in Zotero**:
"Zotero-ready", "Zotero RDF for the EEA Agreement", "add 2016032 to my Zotero
library".

The result is one Zotero **statute** item with the English text as published
in the Official Journal attached as a PDF. It is entered like the Dublin and
Schengen items in the shared group library *Norsk henvisningsstandard for
rettsvitenskapelige tekster – eksempler*, which follow the EUR-Lex
translator: `code` "OJ 2001 L", `codeNumber` "93", `pages` "40-47",
`event-date` (the OJ date) in Extra, the ELI as URL. The Norsk
henvisningsstandard style needs `event-date` together with `codeNumber` to
cite it as "OJ 2001 L 93/40".

An ELI with a sequence suffix, such as `…/2016/837(1)/oj` (the first
agreement published with Council Decision 2016/837), lands on "No results
found" in EUR-Lex (seen 2026-10-22), although EUR-Lex shows that ELI on the
agreement's own page. It is EUR-Lex's bug, and the item keeps the ELI. If
the user reports the link as broken, say so and give the EUR-Lex address by
CELEX (`https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:<CELEX>`,
the CELEX is in Extra) as a working link for now.

There are two routes. Unless the user has already said which they want, ask
once: an RDF file to drag into Zotero, or straight into their library (only
offer the second when the Zoteus tools, `zotero_*`, are available).

**Whichever route, tell the user when the item ends up without its PDF or
its OJ citation** — see **When the PDF is not attached**.

## Check Zotero first

If the Zoteus tools (`zotero_*`) are available, look for the document in the
user's library **before making the item**, whichever route the user chose:
making it downloads the PDF, which is wasted when the library already has
it. Get the identifier from what you already have, never by making the item:
the Consilium ID is known at once, so search it first; the CELEX and ELI
come out of making the item, so if the Consilium ID finds nothing, search
those too once the item is made, before writing. Without Zoteus, skip this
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
3. **Duplicates:** search by an identifier, not the title: titles of
   agreements are generic and a full-text search for one gives hundreds of
   hits. `zotero_search_items` with `q` = the Consilium ID (`2016032`),
   `qmode: "fields"` and `itemType: "statute"`; once the item is made, also
   the CELEX without its sequence (`22016A0528`). Both found exactly the
   item in a real library (2026-10-22). An item entered by hand or saved with the EUR-Lex
   translator has neither, so if both find nothing, search the ELI
   (`agree_internation/2016/837`) and a distinctive title word. Confirm a
   hit by the `Consilium:` line in its Extra, or (once the item is made) by
   its Code, Code Number and Pages, before calling it a duplicate; an older
   item may have the earlier form "EUT 2016 L" + "141/3".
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

Two steps, because the database answers only the browser tab and the rest
comes from the EU Publications Office (Cellar), which the cloud sandbox
reaches:

1. In the tab (Step 0 of SKILL.md done), `await __cs.zotero("2016032")`. It
   returns `{b64, title, is_proces_verbal}`. A Procès-Verbal of
   Rectification is a correction to language versions, not an agreement: say
   so and make the item for the agreement it corrects instead.
2. In `Bash`, pass the `b64` string unchanged (it is base64, so quotes in
   titles cannot break the command):

   ```bash
   OUT_DIR=$(mktemp -d)
   python3 {SKILL_DIR}/scripts/zotero_agreement.py --record-b64 '<b64>' --out "$OUT_DIR"
   ```

It writes `<base>.pdf`, `<base>.rdf` and `<base>.zotero.json`, e.g.
`OJ_2016_L_141_3_Agreement_between_the_European_Union_Iceland_the.*`.
About a second or two per agreement; Cellar answers 503 now and then, which
the script retries.

What the item holds:

| Zotero field | Value | 2016032 |
|---|---|---|
| Name of Act | the database's title without its editorial insertions ("- See 2014013 (EEA Agreement)", "(BG/ES/…)", "(Deposited with …)", "(including …)") | Agreement between the European Union, Iceland, the Principality of Liechtenstein and the Kingdom of Norway on an EEA Financial Mechanism 2014-2021 |
| Code | `OJ <OJ year> <series>`; `OJ L` in the act-by-act OJ (since October 2023) | OJ 2016 L |
| Code Number | the OJ issue; empty in the act-by-act OJ | 141 |
| Pages | `<first>-<last page>`; `<year>/<act number>` in the act-by-act OJ | 3-10 |
| Date Enacted | the agreement-level entry into force; **empty when the database gives no date** | 2017-09-01 |
| URL | the ELI; the EUR-Lex address by CELEX for older agreements without one | http://data.europa.eu/eli/agree_internation/2016/837(1)/oj |
| Language | the language of the attached text: `en`, or `fr`/`de`/`it`/`nl` when Cellar has no English text (agreements from before 1973) | en |
| Extra | `type: treaty`, `available-date: <signature>`, `event-date: <OJ date>` (left out when unknown), `provisional application: <date>`, `status: not in force` when Cellar gives a past end date (as the EUR-Lex translator), else `status: no entry-into-force date in the Council's database (as of …)` when it gives none, `CELEX: …`, `Consilium: <id>`, `depositary: …` | type: treaty / available-date: 2016-05-03 / event-date: 2016-05-28 / provisional application: 2016-08-01 / CELEX: 22016A0528(01) / Consilium: 2016032 |

How the OJ publication is found: the database lists every OJ reference of an
agreement — its text, but also Council decisions, notices of entry into
force, corrigenda and amendments, and sometimes with a wrong date. The script
looks up every act in those issues, and the agreements signed that day, and
picks the agreement itself by signature date and title. When that finds
nothing, it reads every act published in the OJ issues themselves: that
finds conventions numbered after their decision (Lugano 1988) and primary
law such as the 1994 Accession Treaty, whose whole text (`11994N/TXT`) it
takes over the treaty's separately catalogued parts; a primary-law match is
always reported as one to check. In a probe of 34 agreements from 1972 to
2026 it found 32, all correctly. It left two without a citation, rightly:
an exchange of letters not published on its own, and the 1972 Accession
Treaty, whose signature date Cellar has wrong (1970-04-22). It prefers no
citation to a wrong one.

Agreements from before 1973, when English became an official language,
often have no English version in Cellar. Then the script takes the French
text, else German, Italian or Dutch: the PDF is in that language and so is
Language, while the title stays the database's English one. Pages come from
any language's copy (the language editions of the OJ share their page
numbers). With no English title to compare, an agreement is matched on its
signature date: it must be the only one without English signed that day,
or the only one of the same kind (Convention, Agreement, Protocol …) as the
database's title, and the match is always reported as one to check. Before
1968 the OJ had no series, so Code is "OJ 1964", without "L".

Lines starting `NOTE:` are for the user; pass them on:

- **"the OJ publication of the agreement could not be identified"**: the
  item has no `code`/`pages`, its URL is the Treaties Office record, and the
  note lists the OJ references the database gives. Say the citation must be
  added by hand.
- **"matched to CELEX … on a weak title match"**: the signature date could
  not confirm the match. Show the user the matched title and ask whether it
  is the same agreement.
- **"matched to CELEX … on its signature date and kind of instrument
  alone"**: Cellar has the agreement only in other languages; show the
  matched (e.g. French) title and ask whether it is the same agreement.
- **"Cellar has no English text"**: say which language the PDF is in, and
  that Language says so while the title is English.
- **"the database lists this record as a bundle"**: the item describes the
  main agreement only.
- **"no ELI …"** / **"the pages … are not in Cellar"** / **"the OJ date is
  not in Cellar or the database"**: say which field is missing. Without the
  OJ date (`event-date`), the Norsk henvisningsstandard style cites the
  agreement in the wrong form, so say that it should be added.

Also say, when it applies: a "no entry-into-force date in the Council's database (as of …)" line does
**not** say that the agreement is not in force: pass on the script's NOTE with the parties'
dates (for Norway's own entry into force, `norges-traktater` is authoritative); a plain "status: not in force" means
the agreement has ended (its end of validity in EUR-Lex has passed); and an
act-by-act OJ citation has no page.

## RDF route

Copy the `.pdf` and the `.rdf` (not the `.zotero.json`) to the outputs
directory and share both. The `.rdf` finds the PDF only when the two files
sit in the same folder, so always say this with them, in these words:

> Download both files into the same folder first, then drag the `.rdf` into
> Zotero from there. If you open the `.rdf` straight from this chat, Zotero
> imports the agreement without its PDF.

If the user would rather skip that step and the Zoteus tools are available,
offer the direct import below.

### A PDF over 250 MiB

The script prints `LARGE PDF:` when the PDF is over 250 MiB, the largest
size `SendUserFile` and `device_commit_files` have been tested with. The PDF then cannot leave the cloud sandbox, so:

1. **Prefer the Zoteus route** if its tools are available: Zotero downloads
   the PDF itself from `pdf.url`, whatever its size.
2. Otherwise put both files in the connected folder, the PDF fetched from
   the user's own computer (not yet tested in Cowork):
   - copy the `.rdf` there as in **Attaching a PDF that is only in the
     cloud**, steps 1 and 3–5 (the folder `<folder>\eu-agreements-treaties\`);
   - load `device_bash` (ToolSearch `select:mcp__remote-devices__device_bash`)
     and download the PDF into the same folder, under the name the `.rdf`
     expects:
     `curl -fsSL -o "$HOME/mnt/<folder name>/eu-agreements-treaties/<base>.pdf" "<pdf.url>"`
     (`$HOME/mnt/<folder name>/` is the connected folder as the local shell
     sees it; `ls -d "$HOME"/mnt/*/` lists it);
   - tell the user to drag the `.rdf` into Zotero from that folder.
3. If neither works, deliver the `.rdf` alone, give the PDF link
   (`pdf.url`), and say the PDF must be downloaded into the same folder as
   the `.rdf` before the import, or added to the item afterwards.

## Direct import with Zoteus

1. **Check Zotero first** (above) is done: the library is chosen, and
   there is no duplicate or the user wants a new item.
2. **Ask before writing:** "Save *<title>* (<code> <code number>/<first
   page>) to <library / collection>?"
3. `zotero_create_items` with the `items` array from the JSON unchanged (add
   `collections` if chosen). Note the new item's key.
4. **PDF:** `zotero_attach_file` with `parent` = the key and `url` = `pdf.url`
   from the JSON (a public https link on publications.europa.eu; Zoteus
   downloads it), `title` "Full Text PDF". If Zoteus cannot download it,
   attach the `.pdf` the script made: **Attaching a PDF that is only in the
   cloud** below.
5. Report what was made: library, collection, OJ citation yes/no, PDF yes/no.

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
5. `device_commit_files` with `devicePath` = `<folder>\eu-agreements-treaties\<base>.pdf`
   (the folder as `connectedFolders` spells it; the subfolder is created).
6. `zotero_attach_file` with `parent` = the item key, `path` = the path the
   commit reports under `written`, `title` "Full Text PDF".
7. Zotero stores its own copy, so the file in `<folder>\eu-agreements-treaties\`
   is no longer needed. Do not delete it (deleting in the connected folder is
   off unless the user turns it on): tell the user it is there and can be
   deleted.

## When the PDF is not attached

The user must always learn that an item has no PDF, so they can add it
themselves. This applies when the script prints a line starting
`PDF NOT ATTACHED:` (no OJ publication identified, no English PDF in Cellar,
download failed), when `zotero_attach_file` fails or is skipped, and when
the `.rdf` reaches the user without the `.pdf` beside it. If the user says
the item came in without its PDF, the usual cause is a `.rdf` opened
straight from the chat.

Say it in the reply, not only in the log: which agreement, where the text is
(the outputs folder, or the OJ reference to open with the `eurlex` skill),
and how to add it: in Zotero, drag the PDF onto the item, or right-click the
item → *Add Attachment* → *Attach Stored Copy of File*.
