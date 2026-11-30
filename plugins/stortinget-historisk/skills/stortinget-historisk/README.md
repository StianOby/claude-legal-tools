# Stortinget historisk

Lets Claude work with the Norwegian Parliament's historical proceedings,
**Stortingsforhandlinger 1814–2005**, as scanned on
[stortinget.no](https://www.stortinget.no/no/Saker-og-publikasjoner/Stortingsforhandlinger/):

- **Main registers** (hovedregistrene): find a case by word and years
- **Cases**: the documents that belong to a case (royal propositions,
  innstillinger, Stortingstidende …), each with its printed reference, and
  the register entry
- **Topics and keywords**, also in the period's spelling
- **Speaker register** (talerregisteret): a member's contributions, page by page
- **Publications** of a session (Stortingstidende 1911, Lover 1989–90 …)
- **PDFs** of printed page ranges (up to 250 pages) and **page images**

The archive holds page images only, no text: Claude reads a page by looking
at its image. The site counts pages by their position in a volume, not by
the printed page number; the skill maps printed pages to positions, from a
known page on a case page or by checking the number in the page header
(with tesseract when available, otherwise by showing Claude a crop).

Everything is fetched live, from Anthropic's cloud: no login, no browser,
no local copy.

**Not covered:** Storting documents with text from 1993–94 onwards (use the
`stortinget` skill, which also has their printed pages), and OCR of whole
pages.

## Quick test

```bash
python3 scripts/historisk.py find "karantene" --from 1900 --to 1930
python3 scripts/historisk.py pubs --session 1911 --type Stortingstidende
python3 scripts/historisk.py pages "https://www.stortinget.no/no/Saker-og-publikasjoner/Stortingsforhandlinger/Lesevisning/?p=1911&paid=7&wid=a&psid=DIVL634&pgid=a_0562" --printed 425-429 --at 424
```

## Layout

```
SKILL.md                  instructions for Claude
scripts/historisk.py      the CLI
scripts/requirements.in   direct dependencies (Pillow)
scripts/requirements.txt  the pinned lock (pip-compile, Python 3.13)
```

Data: Stortinget (stortinget.no).
