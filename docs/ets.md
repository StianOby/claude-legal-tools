# ets — design notes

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
