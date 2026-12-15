#  ICJ/PCIJ skill

## What the skill does

Three things, all rooted at icj-cij.org:

1. **Case law** — ICJ contentious + advisory cases (`/list-of-all-cases`, `/pending-cases`, `/case/<N>/<section>`, `/decisions`) and PCIJ Series A/B/A/B (judgments and advisory opinions, 1922-1940). Texts and PDFs of ICJ decisions up to 16 October 2023 and of all PCIJ decisions come from Seán Fobbe's open corpora [CD-ICJ](https://doi.org/10.5281/zenodo.10030647) and [CD-PCIJ](https://doi.org/10.5281/zenodo.7051934) (CC0); only the document asked for is downloaded. Later judgment PDFs are Cloudflare-protected; read them through the Claude Cowork internal browser or, when its Cloudflare check loops (a known Claude Desktop bug), download them in your own browser (see `SKILL.md`).
2. **Jurisdiction** — the seven `/index.php/...` pages: states-entitled-to-appear, states-not-members, states-not-parties, basis-of-jurisdiction, treaties, organs-agencies-authorized, declarations.
3. **Article 36(2) declarations** — the verbatim text of every state's optional-clause declaration, accessible by name or ISO-2 code; supports `compare` for side-by-side reading.

Pleadings and verbatim records are deliberately excluded — a separate skill is better for those.

## Installing as a Claude skill

**Recommended — install as a plugin:**

- *Claude Cowork:* in Claude Desktop, go to **Customize → Plugins → Add
  marketplace**, enter `StianOby/claude-legal-tools`, find `icj` and click
  **Install**. Click **Update** on the marketplace later to get new versions.

**Alternative — upload the skill zip (Claude Desktop):**

1. Download the latest `icj.zip` from the
   [releases page](https://github.com/StianOby/claude-legal-tools/releases).
2. In Claude Desktop, go to **Customize → Skills**, click **+** →
   **Create skill** → **Upload a skill**, and upload the zip.

See [Use Skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)
for full details, including how to enable Skills on your plan.

## CLI

```
python scripts/icj.py --help
python scripts/icj.py declarations compare no fi      # the worked example
python scripts/icj.py cases search "nicaragua"
python scripts/icj.py pcij show A10                   # Lotus
python scripts/icj.py corpus search "corfu"           # case number, without icj-cij.org
python scripts/icj.py corpus list 70                  # documents in the corpus
python scripts/icj.py corpus fetch 070-19860627-JUD-01-00   # Nicaragua, merits (--pdf for the PDF)
python scripts/icj.py status                          # cache freshness
python scripts/icj.py refresh                         # update changed pages
```

Standard library only (Python 3.9+); nothing to install.

## Cache

`~/.cache/icj/` (or `$ICJ_CACHE_DIR`) holds scraped HTML keyed by URL with
a manifest tracking `fetched_at`, `Last-Modified`, `ETag`, and a SHA-256 of
the body. Nothing is written inside the skill folder.
`status` does HEAD requests against the cached jurisdiction and declaration
pages to flag changes; `refresh` re-downloads the changed ones (`--all`
re-downloads every cached page). Jurisdiction and declaration pages are
cached for 14 days; case lists and case pages for one day. The corpora's
file indexes never change and are kept.

Tests (offline) live in the repository, not the plugin: `python tests/icj/test_icj.py`.
