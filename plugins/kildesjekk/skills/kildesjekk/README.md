# kildesjekk — Source check for academic legal texts

A Claude skill that verifies every reference and quotation in an academic legal
text against the original sources. The skill checks sources across Zotero,
Lovdata, stortinget.no, regjeringen.no, EUR-Lex, EEA-Lex, HUDOC, ICJ, ITLOS, the international
criminal courts, PCA, ICSID, UNRIAA, the Iran–United States Claims Tribunal, UN documents,
the ILC, Council of Europe reports and recommendations, EFTA Court, ESA, UNTC, ETS, Norges traktater, the
Council of the EU Treaties Office database, and Nasjonalbiblioteket, then
produces an `.xlsx` worklist with per-reference status, severity-coded
discrepancies, and a metadata sheet.

Trigger phrases: **kildesjekk**, **source check**, **check references**,
**verify citations**, **check footnotes** — for an academic article,
manuscript, or thesis (Norwegian or English text).

## What it does

1. Extracts all references and direct quotations from the manuscript (PDF, DOCX, ODT, or a Markdown, Typst or LaTeX source).
2. Creates an `.xlsx` worklist (`Kildesjekk_<documentname>.xlsx`) with one row
   per reference and columns for status, quoted text, discrepancy, severity, and
   description.
3. Looks up each source in turn using the tools listed below.
4. Compares quotations with the original source by script, and shows the source's words beside the quotation. The worklist says how each one was compared.
5. Flags discrepancies with severity (`high` / `medium` / `low`) and a short
   label (e.g. *Quotation not verbatim*, *Wrong page/section/paragraph*,
   *Claim not supported*).
6. Colour-codes rows (green / yellow / orange / red / grey) and produces summary
   statistics in the Metadata sheet.
7. Lists the books in the bibliography (edited books too) that are out
   in a newer edition, from the joint catalogue of the Norwegian academic
   libraries. This is for information and does not count as a discrepancy.

The workflow is resumable: if a worklist file for the document already exists,
the skill picks up where it left off rather than starting over.

## Layout

```
kildesjekk/
├── SKILL.md                          # Skill manifest Claude reads
├── README.md                         # This file
├── references/
│   └── step-05-….md to step-13-….md  # The instructions for §§5–13, read when a step has rows
└── scripts/
    ├── quote_check.py                # Compares a quotation with the source's words (used by worklist.py)
    ├── word_manuscript.py            # Reads a Word manuscript: text, notes, quotations
    ├── source_text.py                # Shared text rules, used by word_manuscript.py
    ├── worklist.py                   # Makes and fills in the .xlsx worklist, checks that it is well formed
    ├── new_editions.py               # Looks for newer editions of the books cited
    ├── requirements.in               # Its direct dependency (openpyxl)
    └── requirements.txt              # The pinned lock
```

`scripts/word_manuscript.py` turns a `.docx` into text with printed heading and
footnote numbers, the Zotero item behind each citation and the target of each
cross-reference. Claude, not the script, decides what is a reference.
`scripts/worklist.py` writes results to the right row and columns, and checks the worklist's shape: permitted
values, row invariants, colours and Metadata counts. It cannot tell whether a
source was really consulted. `scripts/new_editions.py` looks books up in the
library catalogue. Everything else is orchestration: kildesjekk
delegates the source checks to the skills and MCP servers listed below.

## Dependencies

What a text needs depends on what it cites. The two MCP servers and the first group
of skills cover most Norwegian legal texts; install the rest as you need them.

**MCP servers**

| MCP | Purpose |
|---|---|
| [`eurlex`](https://github.com/Honeyfield-Org/eurlex-mcp-server) | EU case law and legislation |
| [`zoteus`](https://github.com/oscardvs/zoteus) | Zotero library (literature, case law, preparatory works) |

_Zoteus_ reads your personal Zotero library through the Zotero desktop app.
For the skill to work you need:

- Zotero desktop running, _with_ **Settings → Advanced → "Allow other
  applications on this computer to communicate with Zotero"** _enabled_.
- Zotero's own PDF full-text indexing complete for the library (Settings →
  General → Full-text indexing). Needed for searching *inside* the fulltext of library items — e.g. for a quotation.
- Optional: a Zoteus semantic index built with `ZOTEUS_INDEX_FULLTEXT=true`.
  The skill uses semantic search only as a secondary lookup and works without
  it.

**Skills that most texts need**

| Skill | Purpose |
|---|---|
| [`eurlex`](../../../eurlex/skills/eurlex/README.md) | Usage guide for the eurlex MCP (case numbers to CELEX, paragraph paging, consolidated versions) |
| [`hudoc`](../../../hudoc/skills/hudoc/README.md) | ECtHR case law |
| [`lovdata-api`](../../../lovdata-api/skills/lovdata-api/README.md) | Norwegian statutes and regulations |
| [`lovdata-pro`](../../../lovdata-pro/skills/lovdata-pro/README.md) | Norwegian case law, and a law's list of preparatory works and older preparatory works |
| [`nbno`](../../../nbno/skills/nbno/README.md) | Books at Nasjonalbiblioteket, Norwegian ones above all |
| [`norges-traktater`](../../../norges-traktater/skills/norges-traktater/README.md) | Treaties to which Norway is a party |
| [`regjeringen`](../../../regjeringen/skills/regjeringen/README.md) | The government's documents (Prop., Meld. St., NOU, rundskriv) with printed pages, from regjeringen.no |
| [`stortinget`](../../../stortinget/skills/stortinget/README.md) | Storting documents (Innst., Lovvedtak, Dok. 8, debates …) with printed pages, from stortinget.no |
| [`untc`](../../../untc/skills/untc/README.md) | UN treaty database (UNTC/UNTS) |

**Skills to install if your texts cite these sources**

| Skill | Purpose |
|---|---|
| [`african-courts`](../../../african-courts/skills/african-courts/README.md) | The African Court on Human and Peoples' Rights, the ECOWAS Court, the East African Court of Justice and the COMESA Court |
| [`coe-docs`](../../../coe-docs/skills/coe-docs/README.md) | The Venice Commission, and the Committee of Ministers' recommendations |
| [`coe-monitoring`](../../../coe-monitoring/skills/coe-monitoring/README.md) | CPT, ECRI, GRECO, GRETA, GREVIO, the minorities and languages committees, and the European Committee of Social Rights |
| [`eea-lex`](../../../eea-lex/skills/eea-lex/README.md) | What EUR-Lex lacks on the EEA side: an act's EEA status and EEA dates, Joint Committee Decisions not yet in the OJ, the current EEA annexes, Art. 103, and the Norwegian/Icelandic text of EU acts |
| [`efta-court`](../../../efta-court/skills/efta-court/README.md) | EFTA Court decisions |
| [`esa`](../../../esa/skills/esa/README.md) | Decisions and cases of the EFTA Surveillance Authority, and its database of how EEA acts are implemented |
| [`ets`](../../../ets/skills/ets/README.md) | Council of Europe treaty database (CETS/ETS) |
| [`eu-agreements-treaties`](../../../eu-agreements-treaties/skills/eu-agreements-treaties/README.md) | EU-side status of agreements concluded by or with the EU (signature, ratification, entry into force, declarations) from the Council of the EU Treaties Office database |
| [`iacthr`](../../../iacthr/skills/iacthr/README.md) | The Inter-American Court of Human Rights: judgments, advisory opinions and orders |
| [`iat`](../../../iat/skills/iat/README.md) | International administrative tribunals: the UN Dispute Tribunal, the UN Appeals Tribunal and the ILO Administrative Tribunal |
| [`icj`](../../../icj/skills/icj/README.md) | ICJ and PCIJ case law |
| [`icl`](../../../icl/skills/icl/README.md) | The international criminal courts: ICC, ICTY, ICTR, SCSL, STL, ECCC, KSC, Nuremberg and Tokyo |
| [`icl-national`](../../../icl-national/skills/icl-national/README.md) | National courts' judgments on international crimes |
| [`icsid`](../../../icsid/skills/icsid/README.md) | Awards and decisions in investment arbitrations at ICSID |
| [`ilc`](../../../ilc/skills/ilc/README.md) | The International Law Commission: articles with commentaries, reports, Yearbooks |
| [`itlos`](../../../itlos/skills/itlos/README.md) | ITLOS case law |
| [`iusct`](../../../iusct/skills/iusct/README.md) | The Iran–United States Claims Tribunal: awards, decisions and opinions, also from a citation of the Reports (Iran-U.S. C.T.R.) |
| [`pca`](../../../pca/skills/pca/README.md) | Awards in cases at the Permanent Court of Arbitration, such as UNCLOS Annex VII and investor-state arbitrations |
| [`stortinget-historisk`](../../../stortinget-historisk/skills/stortinget-historisk/README.md) | Storting documents before 1993–94, and scanned printed pages to 2005 |
| [`un-doc`](../../../un-doc/skills/un-doc/README.md) | UN resolutions, general comments, and views of the human rights treaty bodies |
| [`unriaa`](../../../unriaa/skills/unriaa/README.md) | Awards in the UN's Reports of International Arbitral Awards (RIAA) |
| [`wto`](../../../wto/skills/wto/README.md) | WTO and GATT panel reports, Appellate Body reports, WTO arbitration awards, and the text of the WTO agreements |

All skills are available in this repository (see below). You do not need all of
them: kildesjekk reads the text first, and then names only the missing skills that
this text needs, with the references they affect. You can install them, or go on
without them. Those references are then marked "source unavailable", and can be
checked later with the same worklist.

**Optional, not required:** niche skills such as
[`nem-vedtak`](../../../nem-vedtak/skills/nem-vedtak/README.md) (NEM's research-ethics decisions).
Kildesjekk does not use them by itself. If the text cites such a source, the
end-of-run report says which skill could check those references, and it is
used only if you ask.

`eu-agreements-treaties` and the `lovdata-pro` fallbacks need Claude
Desktop's built-in browser, so those steps of the source check run only in
Cowork.

## How to use

Trigger the skill by describing the task in plain language (e.g. *"run a
kildesjekk on this manuscript"*), then upload or point to the manuscript file.
The skill will:

1. Extract all references and report the totals.
2. Say what it needs from you, including any missing skill that this text needs.
3. Work through the source check category by category.

For large manuscripts the work may span multiple sessions. Re-upload the same
document and existing worklist file; the skill resumes from the last saved
state.

## Installing as a Claude skill

**Recommended — install as a plugin:**

- *Claude Cowork:* in Claude Desktop, go to **Customize → Plugins → Add
  marketplace**, enter `StianOby/claude-legal-tools`, find `kildesjekk` and click
  **Install**. Also install the skills above that your texts need —
  Cowork does not install them automatically. Click **Update** on the
  marketplace later to get new versions.

**Alternative — upload the skill zip (Claude Desktop):**

1. Download the latest `kildesjekk.zip` from the
   [releases page](https://github.com/StianOby/claude-legal-tools/releases).
2. In Claude Desktop, go to **Customize → Skills**, click **+** →
   **Create skill** → **Upload a skill**, and upload the zip.
3. Repeat for the skills above that your texts need.

See [Use Skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)
for full details, including how to enable Skills on your plan.

Then describe the task in Cowork and the trigger description in `SKILL.md`
will activate the skill automatically.
