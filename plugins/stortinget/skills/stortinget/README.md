# Stortinget

Lets Claude read the Norwegian Parliament's own documents, cases, decisions,
debates and questions from [stortinget.no](https://www.stortinget.no/no/Saker-og-publikasjoner/)
and its open data service ([data.stortinget.no](https://data.stortinget.no/),
under the Norwegian Licence for Open Government Data, NLOD):

- **Innstillinger** (committee recommendations), 1993–94 on
- **Debates** (Stortingstidende / referater), with Stortingstidende page
  lookups
- **Lovvedtak** and **Besl. O.**, **representantforslag** (Dok. 8),
  **grunnlovsforslag** (Dok. 12), **Dokumentserien** (Riksrevisjonen,
  Sivilombudet …), **innberetninger**
- **Stortingsvedtak**, including anmodningsvedtak, 1998–99 on
- **Cases**: committee, status and every document in the case's progress
- **Written questions and answers** (Dokument 15), 1996–97 on;
  **interpellations** and question time, pointing to the debate; search as
  on stortinget.no
- **Search** of the whole site, as on stortinget.no: publications, transcripts,
  hearings and submissions, cases, news; and the printed page of a passage

The text is what the stortinget.no reading view shows (the authentic text),
with italics, bold, footnotes, list numbers and tables written out. Page
pinpoints ("Innst. 106 L (2024–2025) s. 4") come from the printed page
numbers in the official PDFs.

Everything is fetched live, from Anthropic's cloud: no login, no browser,
no local copy.

**Not covered:** the government's documents (propositions, Meld. St., NOU),
which are published on regjeringen.no (the skill gives their link), and the
historical archive before 1993–94 (Stortingsforhandlinger, scanned).
For a law's list of preparatory works and older bills, use `lovdata-pro`.

## Quick test

```bash
python3 scripts/stortinget.py get "Innst. 106 L (2024-2025)"
python3 scripts/stortinget.py get "Innst. 106 L (2024-2025)" --page 4
python3 scripts/stortinget.py sak "Innst. 106 L (2024-2025)"
python3 scripts/stortinget.py stid --session 2024-2025 --page 3696
python3 scripts/stortinget.py vedtak --session 2024-2025 --number 18
python3 scripts/stortinget.py get "Dokument nr. 15:2815 (2025-2026)"
python3 scripts/stortinget.py sporsmal "korttidsutleie"
python3 scripts/stortinget.py search '"Karantenelovutvalget"'
python3 scripts/stortinget.py get "Dokument 21 (2023-2024)" --find "Historisk kommentarutgave"
```

## Layout

```
stortinget/
├── SKILL.md
├── README.md
└── scripts/
    ├── stortinget.py       # the CLI
    ├── source_text.py      # shared text rules (copy of shared/source-text/)
    ├── requirements.in     # pypdf
    └── requirements.txt    # the lock (pip-compile, Python 3.13)
```

Design notes, coverage probes and decisions: `docs/stortinget.md` in the
repository.
