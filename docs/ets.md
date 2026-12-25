# ets — design notes

## Names and the status table (1.2.14)

- **A name is never guessed at.** Up to 1.2.13 one shared word ("convention")
  was a match and ties went to the highest number: "Macolin Convention" gave
  CETS 232, the full title of the ECHR gave Protocol No. 16. Now an exact title
  or common name wins (English or French); otherwise every distinctive word must
  be in the names. Several hits are listed, exit 1. A convention found together
  with its own protocols is taken, with a note. Only ETS 81 and 113 share a title.
- **`AbrevConsent` / `AbrevSig`** (a, su, s, r) are read from the data: in 38
  treaties every a and su row lacks a signature date, every s row has the same
  signature and consent date. The Treaty Office's legend was not checked (coe.int
  answers scripts 403).
- **`LibelleRenvoiActe`** is the footnote of a row. Greece's first period as a
  party to the ECHR (1953-1970) and Russia's exclusion stand only there.
- **Declarations** come once per article; `numero_Declaration` identifies them
  (ETS 5: 741 rows, 423 declarations).

## Extending later

The skill is intentionally modular so future capabilities slot in as
new subcommands without touching what works:

- `parties <ref> [--state X]` — structured parties query against the
  cached signatures JSON
- `compare <ref> <state-a> <state-b>` — side-by-side reservation
  comparison (CoE has a "compare declarations" page)
- `partial-agreement <num>` — partial-agreements (EUR-OPA, GRECO
  statute) at `api/AccordPartiel/GetAP`
- `recent --since YYYY-MM-DD` — newly registered acts via
  `api/actestraites/getRecent`

Add these by extending `scripts/coe.py`.
